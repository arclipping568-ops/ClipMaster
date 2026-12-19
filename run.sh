#!/usr/bin/env bash
# Lance ClipMaster (Mac / Linux). Installe les dépendances au premier lancement.
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
pip install -q -r requirements.txt
python app.py
