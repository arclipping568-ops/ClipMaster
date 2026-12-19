"""Détection des changements de plan (sert à couper proprement)."""


def detect_cuts(path, max_minutes: int = 90) -> list[float]:
    try:
        from scenedetect import ContentDetector, detect

        scenes = detect(str(path), ContentDetector(threshold=27, min_scene_len=12), end_time=max_minutes * 60.0)
        return [round(s.get_seconds(), 2) for s, _ in scenes[1:]]
    except Exception:
        return []
