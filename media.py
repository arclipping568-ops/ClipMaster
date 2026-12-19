"""Outils vidéo/audio de base (FFmpeg, énergie sonore, vignettes)."""
import re
import subprocess
import wave
from pathlib import Path

import numpy as np

from .config import ffmpeg_bin


class MediaError(RuntimeError):
    pass


def run(cmd: list[str], cwd=None) -> None:
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, cwd=cwd)
    if r.returncode != 0:
        tail = "\n".join(r.stderr.strip().splitlines()[-6:])
        raise MediaError(f"FFmpeg a échoué :\n{tail}")


def probe(path) -> dict:
    r = subprocess.run([ffmpeg_bin(), "-hide_banner", "-i", str(path)], capture_output=True, text=True)
    m = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr)
    if not m:
        raise MediaError("Impossible de lire cette vidéo (fichier invalide ou corrompu).")
    dur = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    return {"duration": dur, "has_audio": "Audio:" in r.stderr}


def fmt(t: float) -> str:
    t = max(0, int(round(t)))
    h, m, s = t // 3600, (t % 3600) // 60, t % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def parse_ts(v) -> float:
    """'1:02:03', '02:15', '135.5' ou nombre -> secondes."""
    if isinstance(v, (int, float)):
        return float(v)
    v = str(v).strip().replace(",", ".")
    if not v:
        raise ValueError("temps vide")
    parts = [float(p) for p in v.split(":")]
    sec = 0.0
    for p in parts:
        sec = sec * 60 + p
    return sec


def extract_audio(video, wav) -> None:
    run([ffmpeg_bin(), "-y", "-loglevel", "error", "-i", video, "-vn", "-ac", "1", "-ar", "16000", wav])


def audio_energy(wav, hop: float = 0.5) -> list[float]:
    """Énergie sonore normalisée (0-1) par tranche de `hop` secondes : repère les pics (public, cris, commentateur)."""
    with wave.open(str(wav), "rb") as w:
        sr = w.getframerate()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    n = max(1, int(sr * hop))
    k = len(data) // n
    if k == 0:
        return []
    rms = np.sqrt((data[: k * n].reshape(k, n) ** 2).mean(axis=1) + 1e-10)
    db = 20 * np.log10(rms + 1e-9)
    lo, hi = np.percentile(db, 10), np.percentile(db, 99)
    return [round(float(x), 3) for x in np.clip((db - lo) / max(hi - lo, 1e-6), 0, 1)]


def energy_peaks(energy: list[float], hop: float, start: float, end: float, k: int, min_gap: float) -> list[float]:
    """Temps (s) des `k` plus forts pics d'énergie dans [start, end], espacés d'au moins `min_gap`."""
    i0, i1 = int(start / hop), min(len(energy), int(end / hop) + 1)
    if i1 <= i0:
        return []
    seg = np.array(energy[i0:i1])
    # lissage sur ~1 s
    w = max(1, int(1 / hop))
    sm = np.convolve(seg, np.ones(w) / w, mode="same")
    picks: list[float] = []
    for idx in np.argsort(-sm):
        t = start + idx * hop
        if sm[idx] < 0.5:
            break
        if all(abs(t - p) >= min_gap for p in picks):
            picks.append(t)
        if len(picks) >= k:
            break
    return sorted(picks)


def mean_energy(energy: list[float], hop: float, start: float, end: float) -> float:
    i0, i1 = int(start / hop), max(int(start / hop) + 1, int(end / hop))
    seg = energy[i0:i1]
    return float(np.mean(seg)) if seg else 0.0


def thumbnail(video, t: float, out, width: int = 480) -> None:
    run([ffmpeg_bin(), "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", video, "-frames:v", "1",
         "-vf", f"scale={width}:-2", "-q:v", "4", out])


def make_preview(src, out) -> None:
    """Version légère pour le lecteur de l'application (le fichier original reste intact)."""
    run([ffmpeg_bin(), "-y", "-loglevel", "error", "-i", src, "-t", "7200", "-vf", "scale=-2:480", "-r", "24",
         "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30", "-c:a", "aac", "-b:a", "64k", "-ac", "2",
         "-movflags", "+faststart", out])
