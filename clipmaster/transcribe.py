"""Transcription locale et gratuite (faster-whisper) avec horodatage mot par mot."""
from pathlib import Path

LANGS = {"Automatique": None, "Français": "fr", "English": "en", "Español": "es", "Deutsch": "de",
         "Italiano": "it", "Português": "pt", "العربية": "ar"}
MODELS = {"Rapide": "base", "Équilibré": "small", "Précis": "medium"}


def transcribe(audio: Path, duration: float, language: str | None, size: str, progress=None) -> tuple[list[dict], str]:
    from faster_whisper import WhisperModel

    try:
        model = WhisperModel(size, device="auto", compute_type="auto")
    except Exception:
        model = WhisperModel(size, device="cpu", compute_type="int8")
    segments, info = model.transcribe(str(audio), language=language, word_timestamps=True, vad_filter=True,
                                      beam_size=1 if size == "base" else 3)
    words = []
    for seg in segments:
        for w in seg.words or []:
            txt = w.word.strip()
            if txt:
                words.append({"w": txt, "s": round(w.start, 2), "e": round(w.end, 2)})
        if progress and duration:
            progress(min(0.99, seg.end / duration), f"Transcription… {int(seg.end * 100 / duration)}%")
    return words, info.language
