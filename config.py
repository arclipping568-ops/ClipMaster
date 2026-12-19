"""Configuration : clés, modèles, dossiers."""
import os
import shutil
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env"
load_dotenv(ENV_FILE)

WORK = ROOT / "workspace"
WORK.mkdir(exist_ok=True)

# Modèles Gemini essayés dans l'ordre (tous disponibles gratuitement avec une clé AI Studio).
GEMINI_FALLBACKS = ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite"]


def gemini_key() -> str:
    return os.getenv("GEMINI_API_KEY", "").strip()


def gemini_models() -> list[str]:
    first = os.getenv("GEMINI_MODEL", "").strip()
    models = ([first] if first else []) + GEMINI_FALLBACKS
    return list(dict.fromkeys(models))


def save_key(key: str) -> None:
    """Enregistre la clé dans .env (fichier ignoré par git)."""
    key = key.strip()
    os.environ["GEMINI_API_KEY"] = key
    lines = []
    if ENV_FILE.exists():
        lines = [l for l in ENV_FILE.read_text().splitlines() if not l.startswith("GEMINI_API_KEY=")]
    lines.append(f"GEMINI_API_KEY={key}")
    ENV_FILE.write_text("\n".join(lines) + "\n")


def ffmpeg_bin() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    import imageio_ffmpeg  # binaire inclus : aucune installation manuelle

    return imageio_ffmpeg.get_ffmpeg_exe()
