"""Moteur de montage : découpe, recadrage intelligent, effets, sous-titres, musique, export."""
import shutil
import subprocess
import uuid
from dataclasses import dataclass, fields
from pathlib import Path

import cv2
import numpy as np

from . import media, project, subtitles
from .config import ROOT, ffmpeg_bin


@dataclass
class EditOptions:
    aspect: str = "9:16"          # 9:16 | 1:1 | 16:9
    layout: str = "suivi"         # suivi (recadrage intelligent) | centre | flou (image entière sur fond flou)
    quality: str = "1080p"        # aperçu | 720p | 1080p
    subtitles: bool = True
    sub_style: str = "Viral"
    sub_words: int = 3
    sub_pos: str = "bas"
    sub_size: float = 1.0
    zoom: str = "léger"           # aucun | léger | fort (zoom sur les pics sonores)
    color: str = "aucun"
    fade: bool = True
    progress_bar: bool = False
    cut_silences: bool = False
    speed: float = 1.0
    music: str = ""
    music_volume: float = 0.15
    orig_volume: float = 1.0
    logo: str = ""
    logo_pos: str = "haut-droite"

    @classmethod
    def from_values(cls, values: list):
        return cls(**{f.name: v for f, v in zip(fields(cls), values)})


COLOR_FILTERS = {
    "vibrant": "eq=saturation=1.35:contrast=1.08",
    "cinéma": "eq=contrast=1.12:saturation=0.92,colorbalance=rs=-.05:bs=.06:rh=.06:bh=-.05",
    "sport punchy": "eq=contrast=1.1:saturation=1.25:brightness=0.02,unsharp=5:5:0.6",
    "noir & blanc": "hue=s=0,eq=contrast=1.15",
    "chaud": "colorbalance=rm=.08:bm=-.08,eq=saturation=1.1",
    "froid": "colorbalance=rm=-.06:bm=.08",
}


def out_size(aspect: str, quality: str) -> tuple[int, int]:
    short = {"aperçu": 360, "720p": 720, "1080p": 1080}.get(quality, 1080)
    even = lambda v: int(round(v / 2) * 2)  # noqa: E731
    if aspect == "1:1":
        return short, short
    if aspect == "16:9":
        return even(short * 16 / 9), short
    return short, even(short * 16 / 9)


def remap_words(words, segs, speed):
    out, off = [], 0.0
    for s, e in segs:
        for w in words:
            if s <= (w["s"] + w["e"]) / 2 < e:
                out.append({"w": w["w"], "s": (off + max(w["s"], s) - s) / speed, "e": (off + min(w["e"], e) - s) / speed})
        off += e - s
    return out


def silence_segments(words, a, b, gap=0.55, pad=0.12):
    ws = [w for w in words if a <= (w["s"] + w["e"]) / 2 < b]
    if len(ws) < 8:
        return [(a, b)]
    segs, cs, ce = [], max(a, ws[0]["s"] - 0.2), ws[0]["e"]
    for w in ws[1:]:
        if w["s"] - ce > gap:
            segs.append((cs, min(b, ce + pad)))
            cs = max(a, w["s"] - pad)
        ce = w["e"]
    segs.append((cs, min(b, ce + 0.3)))
    return segs


def retime_words(orig: list[dict], new_text: str) -> list[dict]:
    """Applique le texte corrigé par l'utilisateur en conservant au mieux les temps d'origine."""
    new = new_text.split()
    if not orig or not new:
        return orig
    if len(new) == len(orig):
        return [{"w": n, "s": o["s"], "e": o["e"]} for n, o in zip(new, orig)]
    t0, t1 = orig[0]["s"], orig[-1]["e"]
    total = sum(len(x) + 1 for x in new)
    out, acc = [], 0
    for x in new:
        a = t0 + (t1 - t0) * acc / total
        acc += len(x) + 1
        out.append({"w": x, "s": a, "e": t0 + (t1 - t0) * acc / total})
    return out


def _ff(cmd, cwd=None):
    media.run([ffmpeg_bin(), "-y", "-loglevel", "error", *cmd], cwd=cwd)


def _cut(src, segs, speed, out, has_audio):
    cmd, n = [], len(segs)
    for s, e in segs:
        cmd += ["-ss", f"{s:.3f}", "-t", f"{e - s:.3f}", "-i", src]
    parts = []
    for i in range(n):
        parts.append(f"[{i}:v]setpts=PTS-STARTPTS,fps=30,scale=trunc(iw/2)*2:trunc(ih/2)*2,setsar=1[v{i}]")
        if has_audio:
            parts.append(f"[{i}:a]aresample=44100,asetpts=PTS-STARTPTS[a{i}]")
    if has_audio:
        parts.append("".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[v][a]")
    else:
        parts.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[v]")
    vl, al = "[v]", "[a]"
    if speed != 1:
        parts.append(f"[v]setpts=PTS/{speed}[v2]")
        vl = "[v2]"
        if has_audio:
            parts.append(f"[a]atempo={speed}[a2]")
            al = "[a2]"
    if not has_audio:
        cmd += ["-f", "lavfi", "-t", f"{sum(e - s for s, e in segs) / speed:.3f}", "-i", "anullsrc=r=44100:cl=stereo"]
        al = f"[{n}:a]"
    _ff(cmd + ["-filter_complex", ";".join(parts), "-map", vl, "-map", al, "-c:v", "libx264", "-preset", "veryfast",
               "-crf", "17", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", out])


def _focus_path(video, fps, n, layout) -> np.ndarray:
    """Centre d'intérêt horizontal (0-1) à chaque image : visages, sinon zones de mouvement (joueurs, ballon)."""
    if layout != "suivi":
        return np.full(n, 0.5)
    cap = cv2.VideoCapture(str(video))
    try:
        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        if cascade.empty():
            cascade = None
    except Exception:
        cascade = None
    step = max(1, int(round(fps / 4)))
    idx, xs, prev = [], [], None
    for i in range(n):
        if not cap.grab():
            break
        if i % step:
            continue
        ok, fr = cap.retrieve()
        if not ok:
            continue
        sw = 320
        small = cv2.resize(fr, (sw, int(fr.shape[0] * sw / fr.shape[1])))
        gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5, 5), 0)
        cx = None
        faces = cascade.detectMultiScale(gray, 1.15, 5, minSize=(18, 18)) if cascade is not None else []
        if len(faces):
            x, _, w, _ = max(faces, key=lambda f: f[2] * f[3])
            cx = (x + w / 2) / sw
        elif prev is not None:
            mask = cv2.threshold(cv2.absdiff(gray, prev), 22, 255, cv2.THRESH_BINARY)[1]
            col = mask.sum(axis=0).astype(np.float64)
            if col.sum() > 255 * 40:
                cx = float((col * np.arange(sw)).sum() / col.sum() / sw)
        prev = gray
        idx.append(i)
        xs.append(cx)
    cap.release()
    if not idx or all(x is None for x in xs):
        return np.full(n, 0.5)
    last = next(x for x in xs if x is not None)
    for k, x in enumerate(xs):  # trous : on garde la dernière position connue
        if x is None:
            xs[k] = last
        last = xs[k]
    path = np.interp(np.arange(n), idx, xs)
    win = max(3, int(fps * 1.3))
    pad = np.pad(path, (win, win), mode="edge")
    return np.convolve(pad, np.ones(win) / win, mode="same")[win:-win]


def _reframe(cut, out, size, layout, zoom_times, amp, progress):
    cap = cv2.VideoCapture(str(cut))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    tw, th = size
    tar, sar = tw / th, W / H
    cap.release()
    focus = _focus_path(cut, fps, n, layout)
    if sar > tar:
        cw, ch = H * tar, float(H)
    else:
        cw, ch = float(W), W / tar
    blur_mode = layout == "flou" and sar > tar
    cap = cv2.VideoCapture(str(cut))
    proc = subprocess.Popen([ffmpeg_bin(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{tw}x{th}",
                             "-r", f"{fps:.3f}", "-i", "-", "-i", str(cut), "-map", "0:v", "-map", "1:a:0", "-c:v", "libx264",
                             "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "copy", "-shortest", str(out)],
                            stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    def zoom_at(t):
        z = 0.0
        for tk in zoom_times:
            d = t - tk
            if 0 <= d < 0.8:
                z = max(z, d / 0.1 if d < 0.1 else 1 - (d - 0.1) / 0.7)
        return 1 + amp * z

    i = 0
    try:
        while True:
            ok, fr = cap.read()
            if not ok:
                break
            z = zoom_at(i / fps) if zoom_times else 1.0
            if blur_mode:
                x0 = int((W - ch * tar) / 2)
                bgsrc = fr[:, x0:x0 + int(ch * tar)] if sar > tar else fr
                small = cv2.resize(bgsrc, (max(16, tw // 10), max(16, th // 10)), interpolation=cv2.INTER_AREA)
                small = cv2.GaussianBlur(small, (0, 0), 2.2)
                canvas = cv2.convertScaleAbs(cv2.resize(small, (tw, th), interpolation=cv2.INTER_LINEAR), alpha=0.55)
                rw, rh = W / z, H / z
                rx, ry = (W - rw) / 2, (H - rh) / 2
                fg = fr[int(ry):int(ry + rh), int(rx):int(rx + rw)]
                fh = min(th, int(round(tw * fg.shape[0] / fg.shape[1])))
                fg = cv2.resize(fg, (tw, fh), interpolation=cv2.INTER_AREA if fg.shape[1] > tw else cv2.INTER_LINEAR)
                y = (th - fh) // 2
                canvas[y:y + fh] = fg
            else:
                cwz, chz = cw / z, ch / z
                x0 = min(max(focus[min(i, n - 1)] * W - cwz / 2, 0), W - cwz)
                y0 = (H - chz) / 2
                crop = fr[int(y0):int(y0 + chz), int(x0):int(x0 + cwz)]
                canvas = cv2.resize(crop, (tw, th), interpolation=cv2.INTER_AREA if cwz > tw else cv2.INTER_LINEAR)
            proc.stdin.write(canvas.tobytes())
            i += 1
            if progress and i % 45 == 0:
                progress(min(0.99, i / n))
        proc.stdin.close()
        err = proc.stderr.read().decode(errors="ignore")
        if proc.wait() != 0:
            raise media.MediaError("Erreur pendant le recadrage :\n" + err[-400:])
    finally:
        cap.release()
        if proc.poll() is None:
            proc.kill()


def _finish(reframed, ass, has_ass, out, o, size, dur, tmp: Path):
    tw, th = size
    vf = []
    if o.color in COLOR_FILTERS:
        vf.append(COLOR_FILTERS[o.color])
    if o.fade:
        vf.append(f"fade=t=in:st=0:d=0.25,fade=t=out:st={max(0.0, dur - 0.35):.2f}:d=0.35")
    if has_ass:
        fonts = [f for f in (ROOT / "assets" / "fonts").glob("*") if f.suffix.lower() in (".ttf", ".otf")]
        for f in fonts:
            shutil.copy(f, tmp / f.name)
        vf.append("ass=sub.ass" + (":fontsdir=." if fonts else ""))
    cmd, fc, idx = ["-i", str(reframed)], [], 1
    fc.append("[0:v]" + (",".join(vf) if vf else "null") + "[v0]")
    cur = "[v0]"
    if o.progress_bar:
        cmd += ["-f", "lavfi", "-t", f"{dur:.2f}", "-i", f"color=c=0x7C5CF6:s={tw}x{max(6, th // 190)}:r=30"]
        fc.append(f"{cur}[{idx}:v]overlay=x='-w+w*t/{dur:.2f}':y=0[vb]")
        cur, idx = "[vb]", idx + 1
    if o.logo and Path(o.logo).exists():
        m = int(tw * 0.04)
        pos = {"haut-gauche": f"{m}:{int(th * 0.06)}", "haut-droite": f"W-w-{m}:{int(th * 0.06)}",
               "bas-gauche": f"{m}:H-h-{int(th * 0.2)}", "bas-droite": f"W-w-{m}:H-h-{int(th * 0.2)}"}.get(o.logo_pos, f"W-w-{m}:{m}")
        cmd += ["-i", o.logo]
        fc.append(f"[{idx}:v]scale={int(tw * 0.16)}:-1[lg]")
        fc.append(f"{cur}[lg]overlay={pos}[vl]")
        cur, idx = "[vl]", idx + 1
    fc.append(f"[0:a]volume={o.orig_volume}[a0]")
    acur = "[a0]"
    if o.music and Path(o.music).exists():
        cmd += ["-stream_loop", "-1", "-i", o.music]
        fc.append(f"[{idx}:a]aresample=44100,volume={o.music_volume}[m]")
        fc.append("[a0][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[am]")
        acur = "[am]"
    af = "loudnorm=I=-14:TP=-1.5:LRA=11"
    if o.fade:
        af += f",afade=t=in:st=0:d=0.2,afade=t=out:st={max(0.0, dur - 0.35):.2f}:d=0.35"
    fc.append(f"{acur}{af}[ao]")
    _ff(cmd + ["-filter_complex", ";".join(fc), "-map", cur, "-map", "[ao]", "-t", f"{dur:.2f}", "-c:v", "libx264", "-preset", "medium",
               "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)], cwd=tmp)


def render(p: dict, segments, o: EditOptions, out_path, *, hook: str = "", words=None, progress=None) -> dict:
    """Crée une vidéo à partir d'un ou plusieurs passages de la source. `segments` : [(début, fin), ...] en secondes."""
    d = project.folder(p)
    src = d / p["source"]
    prog = progress or (lambda *a, **k: None)
    size = out_size(o.aspect, o.quality)
    segs = [(max(0.0, s), min(p["duration"], e)) for s, e in segments if e - s > 0.3]
    if not segs:
        raise ValueError("Passage vide ou invalide.")
    all_words = words if words is not None else p["words"]
    speed = min(2.0, max(0.5, float(o.speed or 1)))
    if o.cut_silences:
        segs = [x for s, e in segs for x in silence_segments(all_words, s, e)]
    if o.quality == "aperçu":  # aperçu rapide : 6 premières secondes seulement
        left, short = 6.0 * speed, []
        for s, e in segs:
            if left <= 0:
                break
            short.append((s, min(e, s + left)))
            left -= e - s
        segs = short
    tmp = d / f"tmp_{uuid.uuid4().hex[:6]}"
    tmp.mkdir()
    try:
        prog(0.02, "Découpe des passages…")
        cut = tmp / "cut.mp4"
        _cut(src, segs, speed, cut, p.get("has_audio", True))
        dur = sum(e - s for s, e in segs) / speed
        new_words = remap_words(all_words, segs, speed)
        zt = []
        if o.zoom != "aucun" and p["energy"]:
            off = 0.0
            for s, e in segs:
                zt += [(off + t - s) / speed for t in media.energy_peaks(p["energy"], p["hop"], s, e, 2, 5)]
                off += e - s
            zt = sorted(zt)[:8]
        reframed = tmp / "reframed.mp4"
        _reframe(cut, reframed, size, o.layout, zt, {"léger": 0.06, "fort": 0.12}.get(o.zoom, 0.0),
                 lambda f: prog(0.15 + 0.65 * f, "Recadrage intelligent et effets…"))
        prog(0.82, "Sous-titres, musique et finitions…")
        has_ass = subtitles.build_ass(new_words, hook, o, size, dur, tmp / "sub.ass")
        _finish(reframed, tmp / "sub.ass", has_ass, out_path, o, size, dur, tmp)
        prog(1.0, "Terminé")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return {"path": str(out_path), "duration": dur, "size_mb": Path(out_path).stat().st_size / 1e6}
