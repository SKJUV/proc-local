import json
import logging
import re
from typing import AsyncGenerator, Dict, Any, List, Optional
import httpx

from app.config import LMSTUDIO_BASE_URL

logger = logging.getLogger(__name__)

class StreamChunk(str):
    """Token de streaming compatible str, transportant le finish_reason de LM Studio."""
    finish_reason: Optional[str] = None

    def __new__(cls, content: str = "", finish_reason: Optional[str] = None):
        obj = super().__new__(cls, content)
        obj.finish_reason = finish_reason
        return obj

class LMStudioClient:
    def __init__(self, base_url: str = LMSTUDIO_BASE_URL):
        self.base_url = base_url.rstrip("/")
        self.client = httpx.AsyncClient(timeout=httpx.Timeout(360.0, connect=15.0))

    async def close(self):
        await self.client.aclose()

    async def check_health(self) -> Dict[str, Any]:
        """Vérifie si le serveur LM Studio est accessible et retourne son état."""
        try:
            r = await self.client.get(f"{self.base_url}/api/v0/models")
            if r.status_code == 200:
                data = r.json().get("data", [])
                loaded = [
                    m.get("id") for m in data
                    if m.get("state") == "loaded"
                    and "phonon" not in m.get("id", "").lower()
                    and m.get("publisher") != "model-extension-pack"
                    and m.get("type") not in ("embeddings", "audio")
                ]
                return {
                    "connected": True,
                    "url": self.base_url,
                    "loaded_models": loaded,
                    "total_models": len(data),
                }
            # Fallback sur /v1/models
            r2 = await self.client.get(f"{self.base_url}/v1/models")
            return {
                "connected": r2.status_code == 200,
                "url": self.base_url,
                "loaded_models": [],
                "total_models": len(r2.json().get("data", [])) if r2.status_code == 200 else 0,
            }
        except Exception as e:
            logger.warning(f"LM Studio non joignable: {e}")
            return {
                "connected": False,
                "url": self.base_url,
                "error": str(e),
                "loaded_models": [],
                "total_models": 0,
            }

    async def list_models(self) -> List[Dict[str, Any]]:
        """Liste tous les modèles disponibles en extrayant les métadonnées riches (Uncensored, Codex, taille, VRAM)."""
        models: List[Dict[str, Any]] = []
        raw_models: List[Dict[str, Any]] = []

        try:
            r = await self.client.get(f"{self.base_url}/api/v0/models")
            if r.status_code == 200:
                raw_models = r.json().get("data", [])
        except Exception as e:
            logger.warning(f"Erreur API v0: {e}, tentative avec API v1")

        if not raw_models:
            try:
                r = await self.client.get(f"{self.base_url}/v1/models")
                if r.status_code == 200:
                    raw_models = r.json().get("data", [])
            except Exception as e:
                logger.error(f"Erreur API v1: {e}")

        for m in raw_models:
            model_id = m.get("id", "")
            m_type = m.get("type", "llm")
            lower_id = model_id.lower()

            # Ignore audio, extension pack, et embeddings pour les agents conversationnels
            if (
                m_type in ("embeddings", "audio")
                or "whisper" in lower_id
                or "embed" in lower_id
                or "vox" in lower_id
                or "phonon" in lower_id
                or m.get("publisher") == "model-extension-pack"
            ):
                continue

            param_size = self._estimate_param_size(model_id, m)
            is_under_5b = param_size is not None and param_size <= 5.2
            is_uncensored = "uncensored" in lower_id or "ludacris" in lower_id
            is_codex = "codex" in lower_id or "code" in lower_id
            is_loaded = m.get("state") == "loaded"

            # Construction des tags pour l'interface
            tags = []
            if is_loaded:
                tags.append("vram")
            if is_uncensored:
                tags.append("uncensored")
            if is_codex:
                tags.append("codex")
            if is_under_5b:
                tags.append("under5b")
            else:
                tags.append("large")

            # Nom d'affichage nettoyé
            display_name = model_id.split("/")[-1]

            models.append({
                "id": model_id,
                "display_name": display_name,
                "arch": m.get("arch", "standard"),
                "quantization": m.get("quantization", "GGUF"),
                "state": m.get("state", "not-loaded"),
                "is_loaded": is_loaded,
                "is_under_5b": is_under_5b,
                "is_uncensored": is_uncensored,
                "is_codex": is_codex,
                "param_size": param_size,
                "tags": tags,
                "max_context": m.get("max_context_length", 32768),
            })

        # Trier en mettant d'abord les modèles chargés en VRAM, puis les modèles <= 5B
        models.sort(key=lambda x: (not x["is_loaded"], not x["is_under_5b"], x["display_name"]))
        return models

    def _estimate_param_size(self, model_id: str, raw: Dict[str, Any]) -> Optional[float]:
        """Estime le nombre de milliards de paramètres."""
        text = model_id.lower()
        match = re.search(r"(\d+(\.\d+)?)b", text)
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                pass
        if "codex" in text and "1.5" in text:
            return 1.5
        if "qwen2.5codex" in text:
            return 1.5
        if "e2b" in text:
            return 2.0
        if "e4b" in text:
            return 4.0
        return None

    async def stream_chat(
        self,
        model: str,
        messages: List[Dict[str, str]],
        temperature: float = 0.3,
        max_tokens: int = -1,
    ) -> AsyncGenerator[StreamChunk, None]:
        """Envoie une requête de chat en streaming vers LM Studio et yield chaque token avec son finish_reason."""
        url = f"{self.base_url}/v1/chat/completions"
        effective_tokens = -1 if max_tokens <= 0 else max_tokens
        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": effective_tokens,
            "stream": True,
        }

        async with self.client.stream("POST", url, json=payload, timeout=360.0) as response:
            if response.status_code != 200:
                err_body = await response.aread()
                raise RuntimeError(
                    f"Erreur LM Studio ({response.status_code}): {err_body.decode('utf-8', errors='ignore')}"
                )

            async for line in response.aiter_lines():
                line = line.strip()
                if not line:
                    continue
                if line.startswith("data: "):
                    data_str = line[6:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                        choices = chunk.get("choices", [])
                        if choices:
                            delta = choices[0].get("delta", {})
                            content = delta.get("content") or ""
                            finish_reason = choices[0].get("finish_reason")
                            if content or finish_reason:
                                yield StreamChunk(content, finish_reason=finish_reason)
                    except json.JSONDecodeError:
                        continue

    async def chat(
        self,
        model: str,
        messages: List[Dict[str, str]],
        temperature: float = 0.3,
        max_tokens: int = 1000,
    ) -> Dict[str, Any]:
        """Appel non-streaming classique."""
        url = f"{self.base_url}/v1/chat/completions"
        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        res = await self.client.post(url, json=payload, timeout=120.0)
        res.raise_for_status()
        return res.json()
