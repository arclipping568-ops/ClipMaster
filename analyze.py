"""Analyse IA : détection des moments forts.

Fusion de 4 signaux : vidéo + son compris par Gemini, transcription, pics sonores, changements de plan.
Sans clé Gemini (ou si le quota est atteint), un mode de secours basé sur le son et la transcription prend le relais.
"""
import json
import re
import time

from . import media, project, scenes
from .config import ffmpeg_bin, gemini_key, gemini_models

CHUNK, OVERLAP = 600, 30  # analyse par blocs de 10 min avec 30 s de recouvrement


class AnalysisError(RuntimeError):
    pass


HINTS = {
    "Sport (basket)": "paniers (dunks, 3 points, buzzer-beaters), contres, interceptions, passes décisives, remontées de score, "
                      "fin de match serrée, bagarres/fautes importantes, célébrations, réactions du public et des commentateurs.",
    "Sport (foot)": "buts, occasions franches, arrêts du gardien, penaltys, cartons, gestes techniques, célébrations, "
                    "réactions du public et des commentateurs.",
    "Sport (autre)": "actions décisives, points marqués, exploits, chutes/fails, célébrations, réactions du public et des commentateurs.",
    "Podcast / interview": "punchlines, révélations, anecdotes, moments drôles, désaccords, conseils concrets, phrases marquantes, "
                           "histoires avec un début et une fin.",
    "Stream / gaming": "clutchs, fails, réactions fortes, moments drôles, victoires, rages, interactions avec le chat.",
    "Autre": "les moments les plus marquants, drôles, surprenants, émouvants ou informatifs.",
}

SYSTEM = ("Tu es un monteur vidéo expert en contenus courts viraux (TikTok, Reels, Shorts) et en résumés de vidéos. "
          "Tu analyses l'image ET le son. Tu réponds uniquement en JSON valide, en français.")


def parse_ts(v) -> float:
    try:
        return media.parse_ts(v)
    except Exception:
        m = re.search(r"(\d+):(\d+)(?::(\d+))?", str(v))
        return media.parse_ts(m[0]) if m else 0.0


def _transcript_block(words, a, b, cap=9000) -> str:
    lines, cur, t0 = [], [], None
    for w in words:
        if w["s"] < a or w["s"] > b:
            continue
        if t0 is None:
            t0 = w["s"]
        cur.append(w["w"])
        if len(cur) >= 14:
            lines.append(f"[{media.fmt(t0 - a)}] {' '.join(cur)}")
            cur, t0 = [], None
    if cur:
        lines.append(f"[{media.fmt(t0 - a)}] {' '.join(cur)}")
    return "\n".join(lines)[:cap]


def _task(kind, query, n, min_s, max_s, ctype, extra) -> str:
    hint = HINTS.get(ctype, HINTS["Autre"])
    if kind == "highlights":
        t = (f"Repère TOUS les moments importants de ce passage pour un résumé complet. Type de contenu : {ctype}. À chercher : {hint} "
             "Chaque moment dure 5 à 30 secondes : inclus le début de l'action ET la réaction qui suit. Ne coupe jamais en pleine action ou phrase.")
    elif kind == "clips":
        t = (f"Trouve jusqu'à {n} clips à fort potentiel viral dans ce passage. Type de contenu : {ctype}. À chercher : {hint} "
             f"Chaque clip doit être compréhensible sans contexte, durer entre {min_s:.0f} et {max_s:.0f} secondes, avoir une accroche forte dans "
             "les 3 premières secondes, et commencer/finir proprement (jamais au milieu d'une phrase ou d'une action).")
    else:
        t = (f"Trouve les passages qui correspondent à la demande suivante : « {query} ». Type de contenu : {ctype}. "
             "Chaque passage dure 5 à 45 secondes avec son contexte. Le score mesure la pertinence par rapport à la demande.")
    if extra.strip():
        t += f"\nConsignes supplémentaires de l'utilisateur : {extra.strip()}"
    return t


FORMAT = ('Réponds avec {"moments":[{"start":"MM:SS","end":"MM:SS","type":"...","title":"titre accrocheur (max 8 mots)",'
          '"description":"1 phrase","score":0-100,"hook":"texte d\'accroche court à afficher (max 8 mots)",'
          '"caption":"légende TikTok avec emojis","hashtags":["#...","#..."]}]}. '
          "Les temps sont relatifs au début de la vidéo fournie. Score : 90+ = exceptionnel, 70 = bon, <50 = faible. Trie par temps croissant.")


def _get_client():
    from google import genai

    return genai.Client(api_key=gemini_key())


def _retry_delay(msg: str) -> float:
    m = re.search(r"retry(?:Delay)?[^0-9]{0,12}(\d+(?:\.\d+)?)\s*s", msg, re.I)
    return float(m[1]) + 1 if m else 0.0


def _generate(client, contents, progress=None) -> dict:
    from google.genai import types

    last = ""
    for model in gemini_models():
        base = dict(system_instruction=SYSTEM, temperature=0.3, response_mime_type="application/json")
        try:
            cfg = types.GenerateContentConfig(media_resolution=types.MediaResolution.MEDIA_RESOLUTION_LOW, **base)
        except Exception:
            cfg = types.GenerateContentConfig(**base)
        for attempt in range(6):
            try:
                resp = client.models.generate_content(model=model, contents=contents, config=cfg)
                txt = (resp.text or "").strip()
                txt = re.sub(r"^```(?:json)?|```$", "", txt).strip()
                return json.loads(txt)
            except json.JSONDecodeError:
                last = "Réponse IA illisible"
                continue
            except Exception as e:  # noqa: BLE001
                s = str(e)
                last = s[:200]
                if "404" in s or "NOT_FOUND" in s:
                    break  # modèle indisponible -> suivant
                if "API_KEY_INVALID" in s or "API key not valid" in s or "PERMISSION_DENIED" in s or "403" in s:
                    raise AnalysisError("Clé Gemini invalide ou refusée. Vérifie-la dans l'onglet Réglages.") from e
                if "429" in s or "RESOURCE_EXHAUSTED" in s:
                    if re.search(r"per ?day|PerDay", s):
                        raise AnalysisError("Quota gratuit Gemini du jour atteint. Réessaie demain ou utilise le mode de secours.") from e
                    wait = min(75, _retry_delay(s) or 20 * (attempt + 1))
                    if progress:
                        progress(None, f"Limite gratuite Gemini atteinte, pause de {int(wait)} s…")
                    time.sleep(wait)
                    continue
                if any(k in s for k in ("500", "502", "503", "UNAVAILABLE", "DEADLINE", "overloaded")):
                    time.sleep(5 * (attempt + 1))
                    continue
                raise AnalysisError(f"Erreur Gemini : {s[:200]}") from e
    raise AnalysisError(f"Gemini n'a pas répondu correctement ({last}).")


def _ask_gemini(p, kind, query, n, min_s, max_s, ctype, extra, progress) -> list[dict]:
    from google.genai import types

    d = project.folder(p)
    src, dur = d / p["source"], p["duration"]
    client = _get_client()
    starts = [0.0] if dur <= CHUNK + 60 else [i * (CHUNK - OVERLAP) for i in range(int((dur - OVERLAP) // (CHUNK - OVERLAP)) + 1)]
    out: list[dict] = []
    fps = 2 if ctype.startswith("Sport") or ctype.startswith("Stream") else 1
    for i, a in enumerate(starts):
        b = min(dur, a + CHUNK)
        if b - a < 8:
            continue
        if progress:
            progress(0.15 + 0.6 * i / len(starts), f"Analyse IA… partie {i + 1}/{len(starts)}")
        proxy = d / f"chunk_{i}.mp4"
        media.run([ffmpeg_bin(), "-y", "-loglevel", "error", "-ss", f"{a:.2f}", "-t", f"{b - a:.2f}", "-i", src,
                   "-vf", "scale=-2:360", "-r", "6", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "33",
                   "-c:a", "aac", "-b:a", "48k", "-ac", "1", proxy])
        up = None
        try:
            up = client.files.upload(file=str(proxy))
            while up.state and up.state.name == "PROCESSING":
                time.sleep(2)
                up = client.files.get(name=up.name)
            if up.state and up.state.name == "FAILED":
                raise AnalysisError("Gemini n'a pas pu lire la vidéo.")
            try:
                part = types.Part(file_data=types.FileData(file_uri=up.uri, mime_type=up.mime_type),
                                  video_metadata=types.VideoMetadata(fps=fps))
            except Exception:
                part = types.Part.from_uri(file_uri=up.uri, mime_type=up.mime_type)
            peaks = media.energy_peaks(p["energy"], p["hop"], a, b, 12, 8) if p["energy"] else []
            prompt = _task(kind, query, n, min_s, max_s, ctype, extra)
            tr = _transcript_block(p["words"], a, b)
            if tr:
                prompt += "\n\nTranscription (temps relatifs) :\n" + tr
            if peaks:
                prompt += "\n\nPics sonores (public, cris, commentateur) à : " + ", ".join(media.fmt(t - a) for t in peaks)
            prompt += "\n\n" + FORMAT
            data = _generate(client, [part, prompt], progress)
            for m in data.get("moments", []):
                try:
                    out.append({**m, "start": a + parse_ts(m.get("start", 0)), "end": a + parse_ts(m.get("end", 0))})
                except Exception:
                    continue
        finally:
            if up is not None:
                try:
                    client.files.delete(name=up.name)
                except Exception:
                    pass
            proxy.unlink(missing_ok=True)
    return out


def _fallback(p, kind, query, n) -> list[dict]:
    """Mode de secours sans IA : pics sonores + transcription."""
    dur, words = p["duration"], p["words"]
    out = []
    toks = [t.lower() for t in re.findall(r"\w+", query or "") if len(t) > 2]
    if kind == "search" and toks:
        for w in words:
            if any(t in w["w"].lower() for t in toks):
                out.append({"start": w["s"] - 6, "end": w["s"] + 10, "type": "Mot trouvé", "score": 60})
    else:
        for t in media.energy_peaks(p["energy"], p["hop"], 0, dur, max(n * 3, 12), 12):
            out.append({"start": t - 7, "end": t + 9, "type": "Pic sonore", "score": 55})
    for m in out:
        near = [w["w"] for w in words if m["start"] <= w["s"] <= m["end"]][:8]
        m["title"] = ("« " + " ".join(near) + "… »") if near else f"Moment fort à {media.fmt(m['start'] + 7)}"
        m.update(description="", hook="", caption="", hashtags=[])
    return out


def _sentence_bounds(words):
    starts, ends = [], []
    for i, w in enumerate(words):
        prev = words[i - 1] if i else None
        nxt = words[i + 1] if i + 1 < len(words) else None
        if prev is None or prev["w"][-1:] in ".?!…" or w["s"] - prev["e"] > 0.8:
            starts.append(w["s"])
        if nxt is None or w["w"][-1:] in ".?!…" or nxt["s"] - w["e"] > 0.8:
            ends.append(w["e"])
    return starts, ends


def _snap(t, cuts, tol=0.7):
    near = [c for c in cuts if abs(c - t) <= tol]
    return min(near, key=lambda c: abs(c - t)) if near else t


def _postprocess(p, raw, kind, min_s, max_s) -> list[dict]:
    dur, words, cuts = p["duration"], p["words"], p.get("cuts", [])
    ss, se = _sentence_bounds(words)
    res = []
    for m in raw:
        s, e = max(0.0, float(m["start"])), min(dur, float(m["end"]))
        if e - s < 2:
            continue
        cand = [x for x in ss if s - 3.0 <= x <= s + 0.5]
        s = max(cand) if cand else s
        cand = [x for x in se if e - 0.5 <= x <= e + 3.0]
        e = min(cand) if cand else e
        s, e = _snap(s, cuts), _snap(e, cuts)
        s, e = max(0.0, s - 0.15), min(dur, e + 0.25)
        if kind == "clips":
            if e - s > max_s:
                cand = [x for x in se if s + min_s <= x <= s + max_s]
                e = max(cand) if cand else s + max_s
            if e - s < min_s:
                e = min(dur, s + min_s)
                s = max(0.0, e - min_s)
        if e - s < 2:
            continue
        llm = max(0, min(100, int(float(m.get("score", 50) or 50))))
        energy = media.mean_energy(p["energy"], p["hop"], s, e) if p["energy"] else 0.5
        res.append({"start": round(s, 2), "end": round(e, 2), "type": str(m.get("type", ""))[:40],
                    "title": str(m.get("title", "")).strip() or f"Moment à {media.fmt(s)}",
                    "description": str(m.get("description", "")), "hook": str(m.get("hook", "")),
                    "caption": str(m.get("caption", "")),
                    "hashtags": [h if h.startswith("#") else "#" + h for h in (m.get("hashtags") or []) if h],
                    "score": int(round(min(100, llm * 0.85 + energy * 15)))})
    res.sort(key=lambda x: -x["score"])
    kept: list[dict] = []
    for m in res:  # supprime les doublons (recouvrement entre blocs ou moments proches)
        if all(min(m["end"], k["end"]) - max(m["start"], k["start"]) < 0.4 * min(m["end"] - m["start"], k["end"] - k["start"])
               for k in kept):
            kept.append(m)
    return kept


def find(p: dict, kind: str, *, query="", n=8, min_s=15.0, max_s=60.0, ctype="Autre", extra="", progress=None):
    """kind : 'highlights' (résumé), 'clips' (clips viraux) ou 'search' (recherche). Retourne (moments, avertissement)."""
    warn = ""
    if not p.get("cuts_done"):
        if progress:
            progress(0.08, "Détection des changements de plan…")
        p["cuts"] = scenes.detect_cuts(project.folder(p) / p["source"])
        p["cuts_done"] = True
        project.save(p)
    raw: list[dict] = []
    if gemini_key():
        try:
            raw = _ask_gemini(p, kind, query, n, min_s, max_s, ctype, extra, progress)
        except AnalysisError as e:
            warn = f"{e} Mode de secours utilisé (pics sonores + transcription)."
    else:
        warn = "Aucune clé Gemini : détection simplifiée (pics sonores + transcription). Ajoute ta clé gratuite dans Réglages pour l'analyse IA complète."
    if not raw:
        raw = _fallback(p, kind, query, n)
    moments = _postprocess(p, raw, kind, min_s, max_s)
    if kind == "clips":
        moments = [m for m in moments if m["score"] >= 35][: max(n, 1)]
    elif kind == "search":
        moments = moments[: max(n, 1)]
    return moments, warn


def select_for_duration(moments: list[dict], target: float, total: float) -> list[dict]:
    """Choisit les meilleurs moments pour tenir dans `target` secondes, en couvrant toute la vidéo, dans l'ordre chronologique."""
    if not moments:
        return []
    k = max(3, round(target / 20))
    chosen: list[dict] = []
    used = 0.0

    def fits(m):
        return used + (m["end"] - m["start"]) <= target * 1.08

    def free(m):
        return all(min(m["end"], c["end"]) - max(m["start"], c["start"]) <= 0 for c in chosen)

    for i in range(k):  # un meilleur moment par tranche de la vidéo
        lo, hi = total * i / k, total * (i + 1) / k
        pool = [m for m in moments if lo <= m["start"] < hi and m["score"] >= 40 and free(m) and fits(m)]
        if pool:
            best = max(pool, key=lambda m: m["score"])
            chosen.append(best)
            used += best["end"] - best["start"]
    for m in sorted(moments, key=lambda m: -m["score"]):
        if m not in chosen and free(m) and fits(m):
            chosen.append(m)
            used += m["end"] - m["start"]
    return sorted(chosen, key=lambda m: m["start"])
