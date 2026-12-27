import json
import logging
import os
from contextlib import asynccontextmanager
from typing import Dict, Any, Optional

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.config import DEFAULT_CONFIG, PRESETS, LMSTUDIO_BASE_URL
from app.core.lmstudio_client import LMStudioClient
from app.core.orchestrator import MultiAgentOrchestrator
from app.core.model_manager import ModelManager
from app.core.chat_manager import ChatManager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)

lm_client = LMStudioClient(LMSTUDIO_BASE_URL)
model_manager = ModelManager()
chat_manager = ChatManager()
orchestrator = MultiAgentOrchestrator(lm_client, model_manager=model_manager)

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Démarrage de l'Interface Multi-Agent LM Studio 2.5...")
    yield
    logger.info("Arrêt et nettoyage...")
    await lm_client.close()

app = FastAPI(
    title="LM Studio Multi-Agent Interface",
    description="Interface SaaS locale avec gestion intégrée des modèles et historique SQLite",
    version="2.5.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -----------------------------------------------------------------------------
# MODÈLES PYDANTIC
# -----------------------------------------------------------------------------
class ChatRequest(BaseModel):
    prompt: str = Field(..., min_length=1)
    conversation_id: Optional[str] = None
    eco_mode: bool = True
    general_model: str = "qwen2.5-3b-instruct-uncensored-i1"
    planner_model: Optional[str] = None
    specialist_model: Optional[str] = None
    critic_model: Optional[str] = None
    max_tokens_override: Optional[Dict[str, int]] = None

class LoadModelRequest(BaseModel):
    model_id: str
    gpu: str = "max"
    auto_unload_previous: bool = True

class UpdateChatTitleRequest(BaseModel):
    title: str

# -----------------------------------------------------------------------------
# ENDPOINTS STATIQUES ET SANTÉ
# -----------------------------------------------------------------------------
@app.get("/favicon.ico")
async def get_favicon():
    svg_icon = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
        '<rect width="32" height="32" rx="8" fill="#4f46e5"/>'
        '<circle cx="16" cy="16" r="6" fill="#38bdf8"/>'
        '<path d="M16 6v4M16 22v4M6 16h4M22 16h4" stroke="#ffffff" stroke-width="2.5" stroke-linecap="round"/>'
        '</svg>'
    )
    return Response(content=svg_icon, media_type="image/svg+xml")

@app.get("/api/health")
async def health_check():
    status = await lm_client.check_health()
    vram = model_manager.get_vram_info()
    status["vram"] = vram
    return status

@app.get("/api/vram")
async def get_vram():
    """Retourne l'état précis de la mémoire vidéo GPU."""
    return model_manager.get_vram_info()

@app.get("/api/models")
async def get_models():
    models = await lm_client.list_models()
    vram = model_manager.get_vram_info()
    return {"models": models, "vram": vram}

@app.get("/api/presets")
async def get_presets():
    return {"presets": PRESETS, "default_config": DEFAULT_CONFIG}

# -----------------------------------------------------------------------------
# CONTRÔLE VRAM & MOTEUR DE CHANGEMENT DE MODÈLE VIA L'API
# -----------------------------------------------------------------------------
@app.post("/api/models/load")
async def load_model_endpoint(req: LoadModelRequest):
    """Charge un modèle en VRAM depuis l'interface web (lms load)."""
    res = await model_manager.load_model(
        model_id=req.model_id,
        gpu=req.gpu,
        auto_unload_previous=req.auto_unload_previous,
    )
    return res

@app.post("/api/models/unload")
async def unload_models_endpoint():
    """Décharge tous les modèles de la VRAM pour libérer le GPU."""
    res = await model_manager.unload_all()
    return res

# -----------------------------------------------------------------------------
# GESTION DES CHATS & HISTORIQUE SQLITE
# -----------------------------------------------------------------------------
@app.get("/api/chats")
async def list_chats():
    """Liste toutes les conversations enregistrées."""
    return {"chats": chat_manager.list_conversations()}

@app.post("/api/chats")
async def create_chat(model_name: str = "qwen2.5-3b-instruct-uncensored-i1", eco_mode: bool = True):
    """Crée une nouvelle session de conversation."""
    conv_id = chat_manager.create_conversation(title="Nouveau chat", model_name=model_name, eco_mode=eco_mode)
    return {"id": conv_id, "title": "Nouveau chat"}

@app.get("/api/chats/{chat_id}")
async def get_chat(chat_id: str):
    """Récupère une conversation avec tous ses messages et traces multi-agents."""
    conv = chat_manager.get_conversation(chat_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation non trouvée.")
    return conv

@app.patch("/api/chats/{chat_id}")
async def update_chat_title(chat_id: str, req: UpdateChatTitleRequest):
    """Renomme une conversation."""
    ok = chat_manager.update_title(chat_id, req.title)
    if not ok:
        raise HTTPException(status_code=404, detail="Conversation non trouvée.")
    return {"success": True, "id": chat_id, "title": req.title}

@app.delete("/api/chats/{chat_id}")
async def delete_chat(chat_id: str):
    """Supprime une conversation."""
    ok = chat_manager.delete_conversation(chat_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Conversation non trouvée.")
    return {"success": True, "id": chat_id}

# -----------------------------------------------------------------------------
# STREAMING DU PIPELINE & PERSISTANCE AUTOMATIQUE
# -----------------------------------------------------------------------------
@app.post("/api/chat")
async def stream_chat(req: ChatRequest, request: Request):
    """Exécute le pipeline multi-agent en streaming SSE et enregistre la session."""
    if not req.prompt.strip():
        raise HTTPException(status_code=400, detail="Le prompt ne peut pas être vide.")

    # ID de conversation garanti
    conv_id = req.conversation_id or chat_manager.create_conversation(
        title="Nouveau chat",
        model_name=req.general_model if req.eco_mode else "Multi-Modèles",
        eco_mode=req.eco_mode
    )

    async def event_generator():
        stages_data = {
            "planner": {"output": "", "duration": 0},
            "specialist": {"output": "", "duration": 0},
            "critic": {"output": "", "duration": 0},
        }
        final_answer = ""

        try:
            # Émet d'abord l'ID de conversation
            yield f"data: {json.dumps({'event': 'conversation_assigned', 'conversation_id': conv_id})}\n\n"

            async for event in orchestrator.run_pipeline(
                user_prompt=req.prompt,
                eco_mode=req.eco_mode,
                general_model=req.general_model,
                planner_model=req.planner_model,
                specialist_model=req.specialist_model,
                critic_model=req.critic_model,
                max_tokens_override=req.max_tokens_override,
            ):
                if await request.is_disconnected():
                    logger.info("Client déconnecté, arrêt du streaming.")
                    break

                evt_type = event.get("event")
                stage = event.get("stage")

                # Accumulation pour la persistance
                if evt_type == "stage_done" and stage in stages_data:
                    stages_data[stage]["output"] = event.get("output", "")
                    stages_data[stage]["duration"] = event.get("duration", 0)
                    stages_data[stage]["token_count"] = event.get("token_count", 0)
                    stages_data[stage]["speed"] = event.get("speed", "")

                elif evt_type == "pipeline_complete":
                    final_answer = event.get("final_answer", "")
                    stages_data["metrics"] = event.get("stats", {})
                    # Enregistrement en base SQLite
                    chat_manager.add_turn(
                        conv_id=conv_id,
                        user_prompt=req.prompt,
                        final_answer=final_answer,
                        stages=stages_data,
                        model_name=req.general_model if req.eco_mode else "Multi-Modèles"
                    )

                yield f"data: {json.dumps(event)}\n\n"

        except Exception as e:
            logger.error(f"Erreur streaming pipeline: {e}")
            err_event = {"event": "stage_error", "message": str(e)}
            yield f"data: {json.dumps(err_event)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )

static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.exists(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    @app.get("/")
    async def serve_index():
        return FileResponse(os.path.join(static_dir, "index.html"))
