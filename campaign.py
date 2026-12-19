"""Fiche campagne : règles à respecter et vérification de chaque clip."""
from dataclasses import dataclass, field


@dataclass
class Campaign:
    min_s: float = 15
    max_s: float = 60
    hashtags: list = field(default_factory=list)
    forbidden: list = field(default_factory=list)
    notes: str = ""
    logo: str = ""

    @classmethod
    def from_dict(cls, d: dict) -> "Campaign":
        d = d or {}
        return cls(min_s=float(d.get("min_s") or 15), max_s=float(d.get("max_s") or 60), hashtags=d.get("hashtags", []),
                   forbidden=d.get("forbidden", []), notes=d.get("notes", ""), logo=d.get("logo", ""))


def split_list(text: str) -> list[str]:
    return [x.strip() for x in (text or "").replace("\n", ",").replace(";", ",").split(",") if x.strip()]


def check(c: Campaign, duration: float, transcript: str, caption: str) -> list[str]:
    warns = []
    if duration < c.min_s - 0.5:
        warns.append(f"Trop court ({duration:.0f}s < {c.min_s:.0f}s)")
    if duration > c.max_s + 0.5:
        warns.append(f"Trop long ({duration:.0f}s > {c.max_s:.0f}s)")
    low = (transcript + " " + caption).lower()
    for w in c.forbidden:
        if w.lower() in low:
            warns.append(f"Mot interdit détecté : « {w} »")
    missing = [h for h in c.hashtags if h.lower() not in caption.lower()]
    if missing:
        warns.append("Hashtags à ajouter dans la légende : " + " ".join(missing))
    return warns
