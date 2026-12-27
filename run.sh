#!/usr/bin/env bash
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd)"
cd "$DIR"

echo "=========================================================="
echo "  Démarrage Interface Multi-Agent LM Studio (Modèles ≤ 5B)"
echo "=========================================================="

# Vérification de l'environnement virtuel
if [ ! -d ".venv" ]; then
    echo "Création de l'environnement virtuel (.venv)..."
    python3 -m venv .venv
    ./.venv/bin/pip install --upgrade pip
    ./.venv/bin/pip install -r requirements.txt
fi

# Vérification LM Studio
if curl -s http://127.0.0.1:1234/v1/models >/dev/null 2>&1; then
    echo "✓ LM Studio est actif sur http://127.0.0.1:1234"
else
    echo "LM Studio n'est pas actif sur le port 1234. Tentative de démarrage automatique..."
    if command -v lms >/dev/null 2>&1; then
        lms server start --port 1234 --cors >/dev/null 2>&1 || true
        sleep 1
    fi

    if curl -s http://127.0.0.1:1234/v1/models >/dev/null 2>&1; then
        echo "✓ LM Studio démarré avec succès sur http://127.0.0.1:1234"
    else
        echo "⚠️  Attention : LM Studio n'a pas répondu sur http://127.0.0.1:1234"
        echo "   Pensez à démarrer le serveur local dans l'application LM Studio ou via 'lms server start --port 1234 --cors'."
    fi
fi

echo "Lancement du serveur web sur http://127.0.0.1:8000 ..."
exec ./.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
