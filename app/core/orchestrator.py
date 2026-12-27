import asyncio
import json
import logging
import re
import time
from typing import AsyncGenerator, Dict, Any, List, Optional

from app.config import DEFAULT_CONFIG
from app.core.lmstudio_client import LMStudioClient
from app.core.model_manager import ModelManager

logger = logging.getLogger(__name__)

class MultiAgentOrchestrator:
    def __init__(self, client: LMStudioClient, model_manager: Optional[ModelManager] = None):
        self.client = client
        self.model_manager = model_manager or ModelManager()

    async def _ensure_model_loaded(self, target_model: str, stage_name: str) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Vérifie si le modèle cible est déjà chargé en mémoire VRAM.
        S'il n'est pas chargé, décharge le modèle précédent et charge le nouveau via la CLI lms,
        évitant le crash 400 Out of Memory sur GPU 4 Go.
        """
        health = await self.client.check_health()
        loaded = health.get("loaded_models", [])

        # Si le modèle cible est déjà en VRAM, rien à faire (0s de délai)
        if target_model in loaded:
            return

        display_name = target_model.split("/")[-1]
        logger.info(f"Basculement VRAM pour l'étape {stage_name} vers {target_model}...")

        yield {
            "event": "model_switching",
            "stage": stage_name,
            "target_model": target_model,
            "display_name": display_name,
            "message": f"Basculement VRAM vers '{display_name}'...",
        }

        # Décharge l'ancien modèle et charge le nouveau proprement
        load_res = await self.model_manager.load_model(target_model, gpu="max", auto_unload_previous=True)

        if not load_res.get("success"):
            err_msg = load_res.get("error") or "Erreur inconnue lors du chargement VRAM"
            logger.error(f"Échec chargement {target_model}: {err_msg}")
            raise RuntimeError(f"Échec du chargement VRAM de '{display_name}': {err_msg}")

        dur = load_res.get("duration", 0)
        yield {
            "event": "model_switched",
            "stage": stage_name,
            "target_model": target_model,
            "duration": dur,
            "message": f"Modèle '{display_name}' prêt en VRAM ({dur}s).",
        }

    def _is_text_truncated(self, text: str) -> bool:
        """Détecte avec précision si une réponse de modèle a été coupée prématurément."""
        if not text:
            return True
        stripped = text.strip()

        # 1. Bloc de code Markdown non fermé (nombre impair de ```)
        if stripped.count("```") % 2 == 1:
            return True

        # 2. Terminaison sur une syntaxe manifestement incomplète
        last_line = stripped.split("\n")[-1].strip()
        unfinished_endings = (
            ",", "(", "[", "{", "=", "+", "-", "*", "/", "&&", "||", "->", ":",
            "public", "private", "protected", "return", "def", "class", "import",
            "//", "/*", "...", "and", "or", "new", "throws", "void", "String", "int",
            "boolean", "Long", "double", "float"
        )
        if any(last_line.endswith(tok) for tok in unfinished_endings):
            return True

        # 3. Fin abrupte au milieu d'un mot ou sans ponctuation/accolade de clôture
        valid_closings = (".", "!", "?", "}", "]", ")", "`", ";", ">", '"', "'")
        if not stripped.endswith(valid_closings):
            return True

        return False

    def _stitch_continuation(self, prev_text: str, next_chunk: str) -> str:
        """Nettoie et concatène proprement la continuation de génération."""
        if not next_chunk:
            return prev_text

        cleaned = next_chunk
        fences_prev = prev_text.count("```")
        in_code_block = (fences_prev % 2 == 1)

        # Si le texte précédent était dans un bloc de code non fermé et que la suite le réouvre
        if in_code_block:
            cleaned = re.sub(r"^\s*```[a-zA-Z0-9_\-\.]*\s*\n?", "", cleaned)

        # Élimination d'un éventuel chevauchement exact (overlap)
        tail = prev_text[-60:].strip()
        if tail and len(tail) > 10:
            for overlap_len in range(min(len(tail), len(cleaned)), 8, -1):
                sub = tail[-overlap_len:]
                if cleaned.startswith(sub):
                    cleaned = cleaned[len(sub):]
                    break

        return prev_text + cleaned

    async def _stream_stage_with_continuation(
        self,
        model: str,
        initial_messages: List[Dict[str, str]],
        stage: str,
        temperature: float = 0.3,
        max_tokens: int = -1,
        max_continuations: int = 8,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Exécute la génération pour un agent donné en activant la boucle de poursuite automatique (auto-continuation)
        si la limite de tokens est atteinte ou si le code/texte a été tronqué avant d'être complètement terminé.
        """
        accumulated_text = ""
        current_messages = list(initial_messages)
        continuation_count = 0

        while continuation_count <= max_continuations:
            turn_output = ""
            last_finish_reason = None
            in_code_block = (accumulated_text.count("```") % 2 == 1)

            # Filtre de token pour les tours suivants (strip d'une réouverture de code ```)
            buffer_fence = ""
            fence_checked = not (continuation_count > 0 and in_code_block)

            async for token_chunk in self.client.stream_chat(
                model=model,
                messages=current_messages,
                temperature=temperature,
                max_tokens=max_tokens,
            ):
                fr = getattr(token_chunk, "finish_reason", None)
                if fr:
                    last_finish_reason = fr

                raw_token = str(token_chunk)
                if not raw_token:
                    continue

                if not fence_checked:
                    buffer_fence += raw_token
                    if "\n" in buffer_fence or len(buffer_fence) >= 20:
                        fence_checked = True
                        cleaned_token = re.sub(r"^\s*```[a-zA-Z0-9_\-\.]*\s*\n?", "", buffer_fence)
                        if cleaned_token:
                            turn_output += cleaned_token
                            yield {"event": "token", "stage": stage, "text": cleaned_token}
                else:
                    turn_output += raw_token
                    yield {"event": "token", "stage": stage, "text": raw_token}

            if not fence_checked and buffer_fence:
                cleaned_token = re.sub(r"^\s*```[a-zA-Z0-9_\-\.]*\s*\n?", "", buffer_fence)
                if cleaned_token:
                    turn_output += cleaned_token
                    yield {"event": "token", "stage": stage, "text": cleaned_token}

            if continuation_count == 0:
                accumulated_text = turn_output
            else:
                accumulated_text = self._stitch_continuation(accumulated_text, turn_output)

            # Vérification si la génération doit continuer
            truncated = (last_finish_reason == "length") or self._is_text_truncated(accumulated_text)

            if not truncated:
                # La génération s'est achevée normalement et le code est complet
                break

            continuation_count += 1
            if continuation_count > max_continuations:
                logger.warning(f"Limite maximale d'auto-continuations atteinte ({max_continuations}) pour {stage}")
                break

            logger.info(f"Auto-continuation déclenchée pour {stage} (tour {continuation_count}, raison={last_finish_reason})")
            yield {
                "event": "stage_continuing",
                "stage": stage,
                "iteration": continuation_count,
                "message": f"⚡ Poursuite automatique du code en cours (dépassement de tokens résolu, tour {continuation_count})...",
            }

            continuation_prompt = (
                "Tu as été interrompu par la limite de tokens avant d'avoir terminé. "
                "Continue IMMÉDIATEMENT et EXACTEMENT là où tu t'es arrêté. "
                "DIRECTIVES STRICTES :\n"
                "1. Ne répète AUCUNE ligne déjà écrite ci-dessus.\n"
                "2. Ne ré-ouvre pas de bloc de code si un bloc était déjà en cours.\n"
                "3. N'écris aucune formule d'introduction, de politesse ni salutations.\n"
                "4. Rédige directement la suite du code et des explications jusqu'à l'accolade fermante et la fin complète."
            )

            current_messages = list(initial_messages)
            current_messages.append({"role": "assistant", "content": accumulated_text})
            current_messages.append({"role": "user", "content": continuation_prompt})

        yield {"event": "stage_output_consolidated", "stage": stage, "output": accumulated_text}

    async def run_pipeline(
        self,
        user_prompt: str,
        eco_mode: bool = True,
        general_model: str = "qwen2.5-3b-instruct-uncensored-i1",
        planner_model: Optional[str] = None,
        specialist_model: Optional[str] = None,
        critic_model: Optional[str] = None,
        max_tokens_override: Optional[Dict[str, int]] = None,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Exécute le pipeline séquentiel déterministe avec gestion intelligente de la VRAM :
        1. Planificateur -> Découpage & Contraintes
        2. Spécialiste -> Exécution technique / Rédaction / Code
        3. Critique -> Relecture, correction & Synthèse finale
        """
        start_time = time.time()
        max_tokens_map = max_tokens_override or {}

        # Résolution des modèles selon le mode
        m_planner = general_model if eco_mode else (planner_model or general_model)
        m_specialist = general_model if eco_mode else (specialist_model or general_model)
        m_critic = general_model if eco_mode else (critic_model or general_model)

        stats = {
            "eco_mode": eco_mode,
            "models_used": {
                "planner": m_planner,
                "specialist": m_specialist,
                "critic": m_critic,
            },
            "durations": {},
            "token_counts": {},
        }

        yield {
            "event": "pipeline_start",
            "eco_mode": eco_mode,
            "models": stats["models_used"],
        }

        planner_output = ""
        specialist_output = ""
        final_output = ""

        # =========================================================================
        # ÉTAPE 1 : LE PLANIFICATEUR
        # =========================================================================
        stage_start = time.time()
        cfg_plan = DEFAULT_CONFIG["planner"]
        tokens_plan = max_tokens_map.get("planner", cfg_plan["max_tokens"])

        yield {
            "event": "stage_start",
            "stage": "planner",
            "title": cfg_plan["name"],
            "model": m_planner,
            "description": cfg_plan["description"],
        }

        # Sécurisation VRAM avant l'appel d'inférence
        try:
            async for switch_evt in self._ensure_model_loaded(m_planner, "planner"):
                yield switch_evt
        except Exception as e:
            yield {
                "event": "stage_error",
                "stage": "planner",
                "message": f"Échec de l'agent Planificateur (VRAM) : {str(e)}",
            }
            return

        planner_messages = [
            {"role": "system", "content": cfg_plan["system_prompt"]},
            {
                "role": "user",
                "content": (
                    f"Demande de l'utilisateur :\n{user_prompt}\n\n"
                    "Formule un plan d'action concis en 2 à 4 étapes directes et relève les contraintes techniques indispensables."
                ),
            },
        ]

        try:
            async for evt in self._stream_stage_with_continuation(
                model=m_planner,
                initial_messages=planner_messages,
                stage="planner",
                temperature=cfg_plan["temperature"],
                max_tokens=tokens_plan,
                max_continuations=2,
            ):
                if evt.get("event") == "token":
                    planner_output += evt["text"]
                    yield evt
                elif evt.get("event") == "stage_continuing":
                    yield evt
                elif evt.get("event") == "stage_output_consolidated":
                    planner_output = evt["output"]
            
            dur_plan = round(time.time() - stage_start, 2)
            tok_plan = max(1, len(planner_output) // 4)
            speed_plan = round(tok_plan / dur_plan, 1) if dur_plan > 0 else 0
            stats["durations"]["planner"] = dur_plan
            stats["token_counts"]["planner"] = tok_plan
            stats["speeds"] = stats.get("speeds", {})
            stats["speeds"]["planner"] = f"{speed_plan} t/s"
            yield {
                "event": "stage_done",
                "stage": "planner",
                "duration": dur_plan,
                "token_count": tok_plan,
                "speed": f"{speed_plan} t/s",
                "output": planner_output.strip(),
            }
        except Exception as e:
            logger.error(f"Erreur étape Planificateur: {e}")
            yield {
                "event": "stage_error",
                "stage": "planner",
                "message": f"Échec de l'agent Planificateur : {str(e)}",
            }
            return

        # =========================================================================
        # ÉTAPE 2 : LE SPÉCIALISTE EXÉCUTANT
        # =========================================================================
        stage_start = time.time()
        cfg_spec = DEFAULT_CONFIG["specialist"]
        tokens_spec = max_tokens_map.get("specialist", cfg_spec["max_tokens"])

        yield {
            "event": "stage_start",
            "stage": "specialist",
            "title": cfg_spec["name"],
            "model": m_specialist,
            "description": cfg_spec["description"],
        }

        # Sécurisation VRAM avant l'appel d'inférence (change de modèle si nécessaire)
        try:
            async for switch_evt in self._ensure_model_loaded(m_specialist, "specialist"):
                yield switch_evt
        except Exception as e:
            yield {
                "event": "stage_error",
                "stage": "specialist",
                "message": f"Échec de l'agent Spécialiste (VRAM) : {str(e)}",
            }
            return

        specialist_messages = [
            {"role": "system", "content": cfg_spec["system_prompt"]},
            {
                "role": "user",
                "content": (
                    f"Demande de l'utilisateur :\n{user_prompt}\n\n"
                    f"Plan d'action de l'architecte :\n{planner_output.strip()}\n\n"
                    "INSTRUCTIONS D'EXÉCUTION OBLIGATOIRES :\n"
                    "1. Exécute la demande en fournissant une solution TECHNIQUE COMPLÈTE et PARFAITEMENT DÉVELOPPÉE.\n"
                    "2. Si tu écris du code (Java, Python, C++, TypeScript...), écris l'INTÉGRALITÉ des classes et méthodes de la première à la dernière ligne, "
                    "sans JAMAIS abréger, sans coupure et sans commentaires d'élision du type '// ... getters and setters' ou '// ... reste'. "
                    "Chaque constructeur, méthode et getter/setter doit être entièrement rédigé jusqu'à l'accolade fermante.\n"
                    "3. Fournis une explication technique structurée et rigoureuse."
                ),
            },
        ]

        try:
            async for evt in self._stream_stage_with_continuation(
                model=m_specialist,
                initial_messages=specialist_messages,
                stage="specialist",
                temperature=cfg_spec["temperature"],
                max_tokens=tokens_spec,
                max_continuations=8,
            ):
                if evt.get("event") == "token":
                    specialist_output += evt["text"]
                    yield evt
                elif evt.get("event") == "stage_continuing":
                    yield evt
                elif evt.get("event") == "stage_output_consolidated":
                    specialist_output = evt["output"]

            dur_spec = round(time.time() - stage_start, 2)
            tok_spec = max(1, len(specialist_output) // 4)
            speed_spec = round(tok_spec / dur_spec, 1) if dur_spec > 0 else 0
            stats["durations"]["specialist"] = dur_spec
            stats["token_counts"]["specialist"] = tok_spec
            stats["speeds"]["specialist"] = f"{speed_spec} t/s"
            yield {
                "event": "stage_done",
                "stage": "specialist",
                "duration": dur_spec,
                "token_count": tok_spec,
                "speed": f"{speed_spec} t/s",
                "output": specialist_output.strip(),
            }
        except Exception as e:
            logger.error(f"Erreur étape Spécialiste: {e}")
            yield {
                "event": "stage_error",
                "stage": "specialist",
                "message": f"Échec de l'agent Spécialiste : {str(e)}",
            }
            return

        # =========================================================================
        # ÉTAPE 3 : LE CRITIQUE & SYNTHÉTISEUR
        # =========================================================================
        stage_start = time.time()
        cfg_crit = DEFAULT_CONFIG["critic"]
        tokens_crit = max_tokens_map.get("critic", cfg_crit["max_tokens"])

        yield {
            "event": "stage_start",
            "stage": "critic",
            "title": cfg_crit["name"],
            "model": m_critic,
            "description": cfg_crit["description"],
        }

        # Sécurisation VRAM avant l'appel d'inférence
        try:
            async for switch_evt in self._ensure_model_loaded(m_critic, "critic"):
                yield switch_evt
        except Exception as e:
            yield {
                "event": "stage_error",
                "stage": "critic",
                "message": f"Échec de l'agent Critique (VRAM) : {str(e)}",
            }
            return

        critic_messages = [
            {"role": "system", "content": cfg_crit["system_prompt"]},
            {
                "role": "user",
                "content": (
                    f"Demande initiale de l'utilisateur :\n{user_prompt}\n\n"
                    f"Production du spécialiste :\n{specialist_output.strip()}\n\n"
                    "INSTRUCTIONS DE LIVRAISON FINALE :\n"
                    "1. Vérifie la rigueur et perfectionne le travail du spécialiste.\n"
                    "2. Fournis la version finale DÉFINITIVE et TOTALEMENT COMPLÈTE du code sans AUCUNE coupure ni omission "
                    "(implémente tous les constructeurs, getters, setters, méthodes jusqu'à la fermeture de la classe, sans aucun raccourci).\n"
                    "3. Ajoute ensuite une analyse technique cohérente, propre et approfondie détaillant les choix d'architecture, "
                    "la robustesse et les bonnes pratiques appliquées."
                ),
            },
        ]

        try:
            async for evt in self._stream_stage_with_continuation(
                model=m_critic,
                initial_messages=critic_messages,
                stage="critic",
                temperature=cfg_crit["temperature"],
                max_tokens=tokens_crit,
                max_continuations=8,
            ):
                if evt.get("event") == "token":
                    final_output += evt["text"]
                    yield evt
                elif evt.get("event") == "stage_continuing":
                    yield evt
                elif evt.get("event") == "stage_output_consolidated":
                    final_output = evt["output"]

            dur_crit = round(time.time() - stage_start, 2)
            tok_crit = max(1, len(final_output) // 4)
            speed_crit = round(tok_crit / dur_crit, 1) if dur_crit > 0 else 0
            stats["durations"]["critic"] = dur_crit
            stats["token_counts"]["critic"] = tok_crit
            stats["speeds"]["critic"] = f"{speed_crit} t/s"
            yield {
                "event": "stage_done",
                "stage": "critic",
                "duration": dur_crit,
                "token_count": tok_crit,
                "speed": f"{speed_crit} t/s",
                "output": final_output.strip(),
            }
        except Exception as e:
            logger.error(f"Erreur étape Critique: {e}")
            yield {
                "event": "stage_error",
                "stage": "critic",
                "message": f"Échec de l'agent Critique : {str(e)}",
            }
            return

        # =========================================================================
        # FIN DU PIPELINE
        # =========================================================================
        total_duration = round(time.time() - start_time, 2)
        total_tokens = sum(stats["token_counts"].values())
        stats["total_duration"] = total_duration
        stats["total_tokens"] = total_tokens
        stats["overall_speed"] = f"{round(total_tokens / total_duration, 1)} t/s" if total_duration > 0 else "0 t/s"

        yield {
            "event": "pipeline_complete",
            "total_duration": total_duration,
            "total_tokens": total_tokens,
            "overall_speed": stats["overall_speed"],
            "stats": stats,
            "final_answer": final_output.strip(),
        }
