"""Sous-titres animés mot par mot (format ASS, incrustés par FFmpeg) + texte d'accroche."""

STYLES = {
    # nom: police, couleur, surbrillance, contour, épaisseur contour (x taille), majuscules, boîte, couleurs cycliques
    "Viral": dict(color="FFFFFF", hl="FFE600", outline="000000", ow=0.10, upper=True, box=False, pop=True),
    "Hormozi": dict(color="FFFFFF", hl="00E676", outline="000000", ow=0.12, upper=True, box=False, pop=True,
                    cycle=["00E676", "FFEB3B", "FF5252"]),
    "Néon": dict(color="FFFFFF", hl="00F0FF", outline="0A2A5C", ow=0.09, upper=True, box=False, pop=True),
    "Karaoké": dict(color="FFFFFF", hl="3DFF8F", outline="000000", ow=0.09, upper=False, box=False, pop=False),
    "Boîte": dict(color="FFFFFF", hl="FFD60A", outline="000000", ow=0.20, upper=False, box=True, pop=False),
    "Minimal": dict(color="FFFFFF", hl="FFFFFF", outline="000000", ow=0.06, upper=False, box=False, pop=False),
}
FONT = "Montserrat"


def bgr(hex_rgb: str) -> str:
    return hex_rgb[4:6] + hex_rgb[2:4] + hex_rgb[0:2]


def ts(t: float) -> str:
    t = max(0.0, t)
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def esc(s: str) -> str:
    return s.replace("{", "(").replace("}", ")").replace("\\", "")


def group_words(words: list[dict], n: int, max_chars: int) -> list[list[dict]]:
    groups, cur = [], []
    for w in words:
        too_long = cur and len(" ".join(x["w"] for x in cur + [w])) > max_chars
        if cur and (len(cur) >= n or too_long or w["s"] - cur[-1]["e"] > 0.9 or cur[-1]["w"][-1:] in ".?!…"):
            groups.append(cur)
            cur = []
        cur.append(w)
    if cur:
        groups.append(cur)
    return groups


def build_ass(words: list[dict], hook: str, o, size: tuple[int, int], duration: float, path) -> bool:
    """Écrit le fichier .ass. Retourne False s'il n'y a rien à afficher."""
    tw, th = size
    portrait = th > tw
    base = min(tw, th) * (0.075 if portrait else 0.055)
    fs = max(18, int(base * o.sub_size))
    st = STYLES.get(o.sub_style, STYLES["Viral"])
    align, mv = {"bas": (2, th * (0.22 if portrait else 0.08)), "milieu": (5, 0), "haut": (8, th * 0.12)}.get(o.sub_pos, (2, th * 0.2))
    mlr = int(tw * 0.07)
    outline = int(fs * st["ow"])
    if st["box"]:
        outc, bs = "&H70000000", 3
    else:
        outc, bs = f"&H00{bgr(st['outline'])}", 1
    head = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {tw}\nPlayResY: {th}\nWrapStyle: 0\nScaledBorderAndShadow: yes\n\n"
            "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
            "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            f"Style: Sub,{FONT},{fs},&H00{bgr(st['color'])},&H00{bgr(st['hl'])},{outc},&H80000000,1,0,0,0,100,100,0,0,{bs},{outline},{max(1, fs // 28)},"
            f"{align},{mlr},{mlr},{int(mv)},1\n"
            f"Style: Hook,{FONT},{int(fs * 0.95)},&H00FFFFFF,&H00FFFFFF,&H00F65C7C,&H80000000,1,0,0,0,100,100,0,0,3,{int(fs * 0.22)},0,8,"
            f"{mlr},{mlr},{int(th * 0.11)},1\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    ev = []
    if hook.strip():
        ev.append(f"Dialogue: 1,{ts(0.0)},{ts(min(3.2, duration))},Hook,,0,0,0,,{{\\fad(180,300)}}{esc(hook.strip().upper())}")
    if o.subtitles and words:
        groups = group_words(words, max(1, int(o.sub_words)), 20 if portrait else 38)
        cyc = st.get("cycle")
        k = 0
        for gi, g in enumerate(groups):
            nxt = groups[gi + 1][0]["s"] if gi + 1 < len(groups) else duration
            for i, w in enumerate(g):
                a = w["s"]
                b = g[i + 1]["s"] if i + 1 < len(g) else min(w["e"] + 0.3, nxt)
                if b - a < 0.06:
                    b = a + 0.06
                hl = cyc[k % len(cyc)] if cyc else st["hl"]
                k += 1
                pop = "\\fscx82\\fscy82\\t(0,90,\\fscx110\\fscy110)" if st["pop"] else ""
                parts = []
                for j, x in enumerate(g):
                    txt = esc(x["w"].upper() if st["upper"] else x["w"])
                    parts.append(f"{{\\c&H{bgr(hl)}&{pop}}}{txt}{{\\r}}" if j == i else txt)
                ev.append(f"Dialogue: 0,{ts(a)},{ts(b)},Sub,,0,0,0,,{' '.join(parts)}")
    if not ev:
        return False
    path.write_text(head + "\n".join(ev) + "\n", encoding="utf-8")
    return True
