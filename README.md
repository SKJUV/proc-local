# Interface Multi-Agent Locale pour LM Studio (≤ 5B)

Interface web réactive, ultra-légère et haute efficacité pour orchestrer des agents locaux avec vos modèles GGUF via **LM Studio** (`http://127.0.0.1:1234`).

Conçue spécifiquement pour des modèles **$\le$ 5 milliards de paramètres** et optimisée pour votre carte graphique **NVIDIA Quadro P620 (4 Go VRAM)**.

---

## 🎯 Architecture : Micro-Pipeline Déterministe

Contrairement aux frameworks lourds (CrewAI, AutoGen) qui multiplient les boucles de bavardage et provoquent des déchargements intempestifs de VRAM, cette architecture s'appuie sur une chaîne séquentielle optimisée :

```
[Requête Utilisateur]
       ↓
[1. Planificateur] ──> Découpe la requête en 2 à 4 étapes concises et contraintes techniques
       ↓
[2. Spécialiste]   ──> Rédige le code ou la réponse technique détaillée
       ↓
[3. Synthétiseur]  ──> Relit, corrige les failles et formule la réponse finale prête à l'emploi
```

### ⚡ Mode Éco (Recommandé - 0s de latence entre agents)
- **1 seul modèle en VRAM** (ex: `qwen2.5-3b-instruct-uncensored-i1` ou `qwen3-4b`).
- Chaque étape utilise un *persona spécialisé* par prompt système ciblé.
- **Latence de rechargement = 0 seconde**.
- **Consommation VRAM = ~2 Go**, laissant 2 Go de marge de sécurité.

### 🔀 Mode Multi-Modèles (Spécialisation avancée)
- Permet d'affecter un modèle GGUF différent par rôle (ex: `qwen2.5codex` pour le code, `llama-3.2-3b` pour la planification).
- Transition gérée automatiquement via l'API LM Studio.

---

## 🚀 Démarrage Rapide

### 1. Prérequis
- Avoir LM Studio lancé avec le serveur local activé sur le port par défaut (`http://127.0.0.1:1234`).

### 2. Lancement
Dans un terminal :
```bash
cd proc-local
./run.sh
```

Ouvrez ensuite votre navigateur sur :
👉 **http://127.0.0.1:8000**

---

## 🛠️ Modèles Recommandés Détectés sur Votre Machine

| Modèle | Paramètres | Poids VRAM | Spécialité |
|---|---|---|---|
| `qwen2.5-3b-instruct-uncensored-i1` | 3B | ~1.83 Go | **Polyvalent / Éco par excellence** (rapide, précis) |
| `qwen2.5codex` | 1.5B | ~986 Mo | **Génération de code ultra-rapide** |
| `llama-3.2-3b-instruct-uncensored` | 3B | ~2.24 Go | **Explication, analyse et raisonnement** |
| `qwen3-4b` | 4B | ~2.50 Go | **Raisonnement complexe tout en restant sous 4 Go** |

---

## 📂 Structure des Fichiers

```
proc-local/
├── .venv/                      # Environnement virtuel Python
├── run.sh                      # Script de lancement en 1 clic
├── requirements.txt            # Dépendances (fastapi, uvicorn, httpx, pydantic)
├── app/
│   ├── config.py              # Configuration des agents, prompts et presets
│   ├── main.py                # Serveur FastAPI + streaming SSE
│   ├── core/
│   │   ├── lmstudio_client.py # Client asynchrone HTTP vers LM Studio
│   │   └── orchestrator.py    # Moteur d'orchestration multi-agent
│   └── static/
│       ├── index.html         # Interface utilisateur moderne
│       ├── style.css          # Styles sombres et animations du pipeline
│       └── app.js             # Logique cliente et streaming en temps réel
└── README.md
```
