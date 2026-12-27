import asyncio
import sys
from app.core.lmstudio_client import LMStudioClient
from app.core.orchestrator import MultiAgentOrchestrator

async def main():
    print("1. Vérification connexion LM Studio...")
    client = LMStudioClient()
    health = await client.check_health()
    print(f"   Connecté: {health.get('connected')}")
    print(f"   Modèles en VRAM: {health.get('loaded_models')}")

    print("\n2. Récupération des modèles <= 5B...")
    models = await client.list_models()
    small_models = [m['id'] for m in models if m.get('is_under_5b')]
    print(f"   Modèles légers détectés ({len(small_models)}): {small_models[:5]}")

    print("\n3. Test du pipeline multi-agent (Mode Éco)...")
    orchestrator = MultiAgentOrchestrator(client)
    test_prompt = "Comment inverser une liste en Python en une seule ligne ?"

    active_model = health.get('loaded_models', [None])[0] or "qwen2.5-3b-instruct-uncensored-i1"
    print(f"   Modèle utilisé: {active_model}")

    events_received = []
    async for event in orchestrator.run_pipeline(
        user_prompt=test_prompt,
        eco_mode=True,
        general_model=active_model,
        max_tokens_override={"planner": 100, "specialist": 250, "critic": 250}
    ):
        evt_type = event.get("event")
        stage = event.get("stage")
        if evt_type == "stage_start":
            print(f"   -> [Démarrage] Agent: {stage} ({event.get('title')})")
        elif evt_type == "stage_done":
            print(f"   -> [Succès] Agent: {stage} terminé en {event.get('duration')}s")
        elif evt_type == "pipeline_complete":
            print(f"   -> [Pipeline Complet] Temps total: {event.get('total_duration')}s")
            print("\n=== RÉPONSE FINALE SYNTHÉTISÉE ===")
            print(event.get("final_answer"))
            print("==================================\n")
        events_received.append(evt_type)

    await client.close()
    if "pipeline_complete" in events_received:
        print("✓ Test de bout en bout validé avec succès !")
    else:
        print("✗ Échec : Le pipeline n'a pas atteint la complétion.")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())
