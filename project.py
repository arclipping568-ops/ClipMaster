"""Projets : un dossier par vidéo, avec un fichier project.json."""
import json
import time
import uuid
from pathlib import Path

from .config import WORK


def new(title: str) -> dict:
    pid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    (WORK / pid).mkdir(parents=True, exist_ok=True)
    return {"id": pid, "title": title or "Sans titre", "created": time.time(), "words": [], "energy": [], "hop": 0.5,
            "cuts": [], "found": {}, "campaign": {}}


def folder(p: dict) -> Path:
    d = WORK / p["id"]
    d.mkdir(parents=True, exist_ok=True)
    return d


def save(p: dict) -> None:
    (folder(p) / "project.json").write_text(json.dumps(p, ensure_ascii=False))


def load(pid: str) -> dict:
    f = WORK / pid / "project.json"
    if not pid or not f.exists():
        raise FileNotFoundError("Aucun projet chargé. Commence par l'onglet « Source ».")
    return json.loads(f.read_text())


def listing() -> list[dict]:
    out = []
    for f in sorted(WORK.glob("*/project.json"), reverse=True):
        try:
            p = json.loads(f.read_text())
            out.append({"id": p["id"], "title": p["title"], "duration": p.get("duration", 0)})
        except Exception:
            continue
    return out
