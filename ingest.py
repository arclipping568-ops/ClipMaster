"""Import d'une vidéo : lien (YouTube, TikTok, Twitch, Instagram, X...) ou fichier."""
import os
import shutil
from pathlib import Path

from . import media, project
from .config import WORK, ffmpeg_bin

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".flv", ".ts"}


def _download(url: str, dest: Path, progress=None) -> tuple[Path, str]:
    import yt_dlp

    def hook(d):
        if progress and d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            if total:
                progress(min(0.99, d["downloaded_bytes"] / total), f"Téléchargement… {d['downloaded_bytes'] * 100 // total}%")

    opts = {
        "format": "bv*[height<=1080]+ba/b[height<=1080]/b",
        "outtmpl": str(dest / "source.%(ext)s"),
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "retries": 5,
        "progress_hooks": [hook],
        "ffmpeg_location": ffmpeg_bin(),
    }
    cookies = os.getenv("YTDLP_COOKIES", "").strip() or str(WORK / "cookies.txt")
    if Path(cookies).exists():
        opts["cookiefile"] = cookies
    opts["js_runtimes"] = {"deno": {}, "node": {}}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
    except Exception as e:
        msg = str(e)
        if any(k in msg.lower() for k in ("sign in", "bot", "cookies", "403", "login", "confirm you")):
            raise RuntimeError(
                "YouTube bloque les téléchargements depuis ce serveur (Codespaces). Ce n'est pas ton compte ni ta vidéo.\n"
                "Solution : télécharge la vidéo sur ton ordinateur, puis mets-la dans le dossier « videos » "
                "(ouvre « Grosse vidéo ou lien bloqué ? » dans l'onglet Source). "
                "Ou lance ClipMaster sur ton PC avec run.bat : les liens y fonctionnent en général.") from e
        raise RuntimeError(f"Impossible de télécharger ce lien.\n({msg[:200]})") from e
    files = sorted(dest.glob("source.*"))
    if not files:
        raise RuntimeError("Téléchargement terminé mais aucun fichier trouvé.")
    return files[0], (info.get("title") if isinstance(info, dict) else None) or "Vidéo"


def ingest(url: str, file_path: str | None, progress=None) -> dict:
    """Crée un projet à partir d'un lien ou d'un fichier, prépare l'aperçu et le fichier audio."""
    url = (url or "").strip()
    if not url and not file_path:
        raise ValueError("Colle un lien ou importe une vidéo.")
    p = project.new("Vidéo")
    d = project.folder(p)
    if file_path:
        src = Path(file_path)
        if src.suffix.lower() not in VIDEO_EXT:
            raise ValueError("Format non reconnu. Utilise un fichier MP4, MOV, MKV ou WEBM.")
        dst = d / f"source{src.suffix.lower()}"
        if progress:
            progress(0.02, "Copie du fichier…")
        try:
            os.link(src, dst)  # instantané, sans copier les gros fichiers
        except OSError:
            shutil.copyfile(src, dst)
        p["title"] = src.stem[:80]
    else:
        dst, p["title"] = _download(url, d, progress)
    info = media.probe(dst)
    p.update(source=dst.name, duration=info["duration"], has_audio=info["has_audio"])
    if progress:
        progress(0.9, "Préparation de l'aperçu…")
    media.make_preview(dst, d / "preview.mp4")
    if info["has_audio"]:
        media.extract_audio(dst, d / "audio.wav")
        p["energy"] = media.audio_energy(d / "audio.wav", p["hop"])
    project.save(p)
    return p
