import asyncio
import logging
import shutil
import time
from pathlib import Path
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

class ModelManager:
    """Gestionnaire de chargement et déchargement des modèles en VRAM via la CLI LMS."""

    def __init__(self):
        self.lms_path = shutil.which("lms") or str(Path.home() / ".lmstudio" / "bin" / "lms")

    def get_vram_info(self) -> Dict[str, Any]:
        """Récupère les métriques GPU détaillées (VRAM, Température, Utilisation) via nvidia-smi."""
        try:
            cmd = ["nvidia-smi", "--query-gpu=name,driver_version,temperature.gpu,memory.used,memory.total,utilization.gpu", "--format=csv,noheader,nounits"]
            proc = shutil.which("nvidia-smi")
            if not proc:
                return {
                    "name": "NVIDIA GPU", "driver": "N/A", "temperature": 0, "utilization": 0,
                    "used_mb": 0, "total_mb": 4096, "used_percent": 0.0, "formatted": "N/A"
                }

            import subprocess
            out = subprocess.check_output(cmd, timeout=3).decode("utf-8").strip()
            parts = [p.strip() for p in out.split(",")]
            gpu_name = parts[0]
            driver_ver = parts[1]
            temp_c = int(parts[2])
            used_mb = int(parts[3])
            total_mb = int(parts[4])
            util_gpu = int(parts[5])

            pct = round((used_mb / total_mb) * 100, 1) if total_mb > 0 else 0
            formatted = f"{round(used_mb / 1024, 2)} / {round(total_mb / 1024, 1)} Go"

            return {
                "name": gpu_name,
                "driver": driver_ver,
                "temperature": temp_c,
                "utilization": util_gpu,
                "used_mb": used_mb,
                "total_mb": total_mb,
                "used_percent": pct,
                "formatted": formatted,
            }
        except Exception as e:
            logger.warning(f"Impossible de lire la VRAM: {e}")
            return {
                "name": "NVIDIA Quadro P620",
                "driver": "N/A",
                "temperature": 0,
                "utilization": 0,
                "used_mb": 0,
                "total_mb": 4096,
                "used_percent": 0.0,
                "formatted": "0 / 4 Go",
            }

    async def unload_all(self) -> Dict[str, Any]:
        """Décharge tous les modèles de la VRAM pour libérer le GPU."""
        start = time.time()
        logger.info("Déchargement de tous les modèles de la VRAM...")
        try:
            proc = await asyncio.create_subprocess_exec(
                self.lms_path, "unload", "-a",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await proc.communicate()
            elapsed = round(time.time() - start, 2)
            vram = self.get_vram_info()
            return {
                "success": proc.returncode == 0,
                "duration": elapsed,
                "message": "Tous les modèles ont été déchargés de la VRAM.",
                "vram": vram,
                "raw_output": stdout.decode("utf-8", errors="ignore").strip()
            }
        except Exception as e:
            logger.error(f"Erreur lors du déchargement: {e}")
            return {
                "success": False,
                "error": str(e),
                "duration": round(time.time() - start, 2),
                "vram": self.get_vram_info()
            }

    async def load_model(self, model_id: str, gpu: str = "max", auto_unload_previous: bool = True, context_length: int = 8192) -> Dict[str, Any]:
        """
        Charge un modèle spécifique en VRAM avec un contexte étendu de 8192 tokens.
        Sur un GPU 4 Go, auto_unload_previous=True décharge d'abord le modèle actuel
        pour éviter le débordement de mémoire vidéo.
        """
        start = time.time()
        logger.info(f"Chargement du modèle {model_id} (gpu={gpu}, context={context_length})...")

        if auto_unload_previous:
            await self.unload_all()

        try:
            # Commande lms load <model_id> -y --gpu <gpu> -c <context_length>
            proc = await asyncio.create_subprocess_exec(
                self.lms_path, "load", model_id, "-y", "--gpu", gpu, "-c", str(context_length),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=60.0)
            elapsed = round(time.time() - start, 2)
            out_text = stdout.decode("utf-8", errors="ignore").strip()
            err_text = stderr.decode("utf-8", errors="ignore").strip()

            vram = self.get_vram_info()

            if proc.returncode == 0:
                return {
                    "success": True,
                    "model_id": model_id,
                    "duration": elapsed,
                    "message": f"Modèle '{model_id}' chargé avec succès en VRAM ({elapsed}s).",
                    "vram": vram,
                }
            else:
                return {
                    "success": False,
                    "model_id": model_id,
                    "duration": elapsed,
                    "error": err_text or out_text,
                    "vram": vram,
                }
        except asyncio.TimeoutError:
            return {
                "success": False,
                "model_id": model_id,
                "error": "Délai de chargement dépassé (60s).",
                "vram": self.get_vram_info(),
            }
        except Exception as e:
            logger.error(f"Erreur chargement modèle {model_id}: {e}")
            return {
                "success": False,
                "model_id": model_id,
                "error": str(e),
                "vram": self.get_vram_info(),
            }
