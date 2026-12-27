import os
from pydantic import BaseModel
from typing import Dict, Any

LMSTUDIO_BASE_URL = os.getenv("LMSTUDIO_BASE_URL", "http://127.0.0.1:1234")

# Paramètres de génération optimisés pour réponses complètes, sans coupure ni élision
DEFAULT_CONFIG = {
    "planner": {
        "name": "Planificateur d'Action",
        "description": "Analyse la demande et élabore un plan d'action concis en 2 à 4 étapes clés.",
        "icon": "clipboard-list",
        "temperature": 0.2,
        "max_tokens": 800,
        "system_prompt": (
            "Tu es un Architecte et Planificateur logiciel d'élite. Ton rôle est d'analyser la requête de l'utilisateur "
            "et de produire un plan d'action direct, rigoureux et structuré en 2 à 4 étapes clés. "
            "Identifie les classes nécessaires, les bibliothèques recommandées, et les contraintes techniques indispensables. "
            "Sois concis, sans salutations ni bavardage."
        ),
    },
    "specialist": {
        "name": "Spécialiste Exécutant",
        "description": "Rédige le code ou la réponse technique complète en suivant rigoureusement le plan.",
        "icon": "cpu",
        "temperature": 0.3,
        "max_tokens": -1,
        "system_prompt": (
            "Tu es un Développeur Senior et Expert Technique de haut niveau. "
            "Ton rôle est d'exécuter la demande en fournissant un travail COMPLET, ROBUSTE et EXHAUSTIF.\n"
            "DIRECTIVES FONDAMENTALES :\n"
            "1. TOUT LE CODE DOIT ÊTRE 100% COMPLET. Ne t'arrête JAMAIS au milieu d'un fichier ou d'une méthode.\n"
            "2. INTERDICTION FORMELLE d'utiliser des coupures, abréviations ou commentaires d'élision comme "
            "'// ... getters and setters', '// ... rest of code' ou '// TODO'. Écris CHAQUE méthode, constructeur, "
            "getter/setter, attribut et méthode utilitaire jusqu'à la fermeture de la classe.\n"
            "3. Rédige un code propre, commenté, typé et prêt pour la production."
        ),
    },
    "critic": {
        "name": "Critique & Synthétiseur",
        "description": "Vérifie la conformité, élimine les failles et livre la réponse finale complète et vérifiée.",
        "icon": "shield-check",
        "temperature": 0.2,
        "max_tokens": -1,
        "system_prompt": (
            "Tu es un Lead Tech et Réviseur de code intraitable. Ton rôle est de livrer la solution finale "
            "définitive, irréprochable et immédiatement exploitable par l'utilisateur.\n"
            "DIRECTIVES FONDAMENTALES :\n"
            "1. Vérifie la rigueur, l'exactitude syntaxique et la complétude du travail du spécialiste.\n"
            "2. Si du code est demandé, fournis TOUJOURS le code SOURCE TOTALEMENT INTÉGRAL, sans AUCUNE coupure ni omission. "
            "Chaque classe, constructeur et getter/setter doit être implémenté jusqu'au bout.\n"
            "3. Ajoute ensuite une analyse technique claire et cohérente expliquant les choix d'architecture, la robustesse "
            "et les bonnes pratiques."
        ),
    },
}

# Profils préconfigurés
PRESETS: Dict[str, Dict[str, Any]] = {
    "code": {
        "id": "code",
        "name": "💻 Développement & Algorithmes",
        "description": "Optimisé pour la génération de code exhaustif, le refactoring et le débogage.",
        "preferred_specialist": "qwen2.5codex",
        "preferred_general": "qwen2.5-3b-instruct-uncensored-i1",
    },
    "analysis": {
        "id": "analysis",
        "name": "📝 Analyse & Rédaction",
        "description": "Idéal pour synthétiser, expliquer des concepts complexes et rédiger sans coupure.",
        "preferred_specialist": "llama-3.2-3b-instruct-uncensored",
        "preferred_general": "qwen3-4b",
    },
    "fast": {
        "id": "fast",
        "name": "⚡ Ultra-Fast Triad (Éco)",
        "description": "Vitesse maximale sur 1 seul modèle léger en VRAM (0s de temps de swap).",
        "preferred_specialist": "qwen2.5-3b-instruct-uncensored-i1",
        "preferred_general": "qwen2.5-3b-instruct-uncensored-i1",
    },
}
