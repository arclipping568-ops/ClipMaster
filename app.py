"""ClipMaster : interface web (Gradio). Lancer avec :  python app.py"""
import html
import os
import re
import zipfile
from pathlib import Path

import gradio as gr

from clipmaster import analyze, campaign, config, editor, ingest, media, project, transcribe
from clipmaster.config import ROOT
from clipmaster.editor import EditOptions
from clipmaster.subtitles import STYLES

CTYPES = list(analyze.HINTS.keys())
TARGETS = {"30 secondes": 30, "1 minute": 60, "90 secondes": 90, "2 minutes": 120, "3 minutes": 180, "5 minutes": 300, "Automatique": 0}

# ───────────────────────────── Apparence premium ─────────────────────────────
THEME = gr.themes.Base(
    primary_hue=gr.themes.colors.violet, secondary_hue=gr.themes.colors.cyan, neutral_hue=gr.themes.colors.slate,
    font=[gr.themes.GoogleFont("Inter"), "ui-sans-serif", "system-ui", "sans-serif"], radius_size=gr.themes.sizes.radius_lg,
).set(
    body_background_fill="#090B12", body_background_fill_dark="#090B12",
    body_text_color="#E8EBF5", body_text_color_dark="#E8EBF5",
    block_background_fill="#11141E", block_background_fill_dark="#11141E",
    block_border_color="#232A3D", block_border_color_dark="#232A3D",
    input_background_fill="#0C0F17", input_background_fill_dark="#0C0F17",
    button_primary_background_fill="linear-gradient(135deg,#7C5CF6,#22D3EE)",
    button_primary_background_fill_dark="linear-gradient(135deg,#7C5CF6,#22D3EE)",
    button_primary_background_fill_hover="linear-gradient(135deg,#8E72FF,#4FE0F5)",
    button_primary_background_fill_hover_dark="linear-gradient(135deg,#8E72FF,#4FE0F5)",
    button_primary_text_color="white", button_primary_text_color_dark="white",
    body_text_color_subdued="#B4BDD6", body_text_color_subdued_dark="#B4BDD6",
    block_label_text_color="#DCE2F2", block_label_text_color_dark="#DCE2F2",
    block_label_background_fill="#161B29", block_label_background_fill_dark="#161B29",
    block_title_text_color="#F2F4FA", block_title_text_color_dark="#F2F4FA",
    input_border_color="#3A4466", input_border_color_dark="#3A4466",
    input_placeholder_color="#8A94B3", input_placeholder_color_dark="#8A94B3",
    checkbox_label_background_fill="#1A2033", checkbox_label_background_fill_dark="#1A2033",
    checkbox_label_background_fill_hover="#242C47", checkbox_label_background_fill_hover_dark="#242C47",
    checkbox_label_background_fill_selected="#4C3BB5", checkbox_label_background_fill_selected_dark="#4C3BB5",
    checkbox_label_text_color="#F2F4FA", checkbox_label_text_color_dark="#F2F4FA",
    checkbox_label_text_color_selected="#FFFFFF", checkbox_label_text_color_selected_dark="#FFFFFF",
    checkbox_label_border_color="#3A4466", checkbox_label_border_color_dark="#3A4466",
    checkbox_background_color="#0C0F17", checkbox_background_color_dark="#0C0F17",
    checkbox_border_color="#5A668F", checkbox_border_color_dark="#5A668F",
    button_secondary_background_fill="#1E2540", button_secondary_background_fill_dark="#1E2540",
    button_secondary_text_color="#F2F4FA", button_secondary_text_color_dark="#F2F4FA",
    background_fill_secondary="#11141E", background_fill_secondary_dark="#11141E",
    border_color_primary="#2D3552", border_color_primary_dark="#2D3552",
)
# Le mode clair prend exactement les mêmes couleurs que le mode sombre : l'application est toujours sombre et lisible.
for _n in [n for n in vars(THEME) if n.endswith("_dark")]:
    if getattr(THEME, _n) is not None:
        setattr(THEME, _n[:-5], getattr(THEME, _n))
HEAD = ("<script>document.addEventListener('DOMContentLoaded',()=>{document.body.classList.add('dark');"
        "document.documentElement.classList.add('dark')});</script>")
CSS = """
.gradio-container{max-width:1180px !important;margin:auto;background:
 radial-gradient(900px 420px at 12% -8%,rgba(124,92,246,.18),transparent),
 radial-gradient(800px 380px at 100% 0%,rgba(34,211,238,.12),transparent),#090B12 !important}
.hero{padding:34px 8px 10px}
.hero .logo{font-size:44px;font-weight:800;letter-spacing:-1.2px;background:linear-gradient(120deg,#A78BFA,#22D3EE);
 -webkit-background-clip:text;background-clip:text;color:transparent}
.hero .tag{font-size:17px;color:#9AA4BF;margin-top:4px}
.hero .chips{margin-top:14px;display:flex;gap:8px;flex-wrap:wrap}
.hero .chips span{font-size:12.5px;padding:6px 12px;border-radius:999px;background:#151a28;border:1px solid #2a3350;color:#B9C2DC}
button[role=tab]{font-weight:600 !important;font-size:15px !important}
button[role=tab][aria-selected=true]{color:#fff !important;border-bottom:2px solid #7C5CF6 !important}
button.primary{font-weight:700 !important;letter-spacing:.2px;box-shadow:0 8px 28px rgba(124,92,246,.35);transition:transform .15s}
button.primary:hover{transform:translateY(-1px)}
.card-info{background:linear-gradient(160deg,#151a2b,#10131d);border:1px solid #2a3350;border-radius:16px;padding:16px 18px;margin:6px 0}
.card-info h4{margin:0 0 6px;font-size:17px;color:#fff}
.card-info .meta{color:#9AA4BF;font-size:13.5px;line-height:1.6}
.pill{display:inline-block;padding:3px 10px;border-radius:999px;font-size:12px;font-weight:600;margin-right:6px;background:#1c2340;color:#C4B5FD}
.pill.ok{background:#0f2b22;color:#6EE7B7}.pill.warn{background:#33250f;color:#FCD34D}
.clip-row{border-top:1px solid #232A3D;padding:10px 0}
.clip-row:first-of-type{border-top:none}
.cap{background:#0C0F17;border:1px dashed #2a3350;border-radius:10px;padding:8px 10px;margin-top:6px;font-size:13px;color:#C9D1E8;user-select:all}
.gradio-container label span,.gradio-container .block-title,.gradio-container .label-text{color:#E8ECF8 !important;font-weight:600}
.gradio-container .info,.gradio-container .prose p,.gradio-container .prose li{color:#C3CBE3 !important}
.gradio-container input,.gradio-container textarea,.gradio-container select{color:#F2F4FA !important}
.gradio-container .upload-container,.gradio-container .file-preview,.gradio-container [data-testid=file-upload]{color:#E8ECF8 !important}
.gradio-container .wrap .or,.gradio-container .center,.gradio-container .md{color:#DCE2F2 !important}
footer{display:none !important}
"""
HERO = """<div class="hero"><div class="logo">▶ ClipMaster</div>
<div class="tag">Colle un lien ou importe une vidéo : l'IA trouve les meilleurs moments et prépare tes clips, sous-titrés et prêts à poster.</div>
<div class="chips"><span>① Source</span><span>② Résumé</span><span>③ Clips viraux</span><span>④ Éditeur</span><span>⑤ Recherche</span><span>⑥ Style</span></div></div>"""


# ───────────────────────────── Aides ─────────────────────────────
def card(title, body, pills=()):
    p = "".join(f'<span class="pill {c}">{html.escape(t)}</span>' for t, c in pills)
    return f'<div class="card-info"><h4>{html.escape(title)}</h4>{p}<div class="meta">{body}</div></div>'


def _proj(pid):
    try:
        return project.load(pid)
    except FileNotFoundError as e:
        raise gr.Error(str(e))


def _sub(progress, a, b):
    last = [a]

    def f(frac, desc=""):
        if frac is not None:
            last[0] = a + (b - a) * frac
        progress(last[0], desc=desc)
    return f


def _camp(p) -> campaign.Campaign:
    return campaign.Campaign.from_dict(p.get("campaign"))


def _opts(vals, p) -> tuple[EditOptions, bool]:
    vals = [("" if v is None else v) if i in (13, 17) else v for i, v in enumerate(vals[:19])]
    o = EditOptions.from_values(vals)
    if not o.logo:
        o.logo = _camp(p).logo
    return o, bool(vals[19]) if len(vals) > 19 else True


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower())[:30].strip("-") or "clip"


def _label(key, i, m):
    return f"#{i + 1} · ⭐ {m['score']} · {media.fmt(m['start'])}–{media.fmt(m['end'])} · {m['title']}"


def _moments_ui(p, key):
    ms = p["found"].get(key, [])
    d = project.folder(p)
    gal = []
    for i, m in enumerate(ms):
        th = d / f"th_{key}_{i}.jpg"
        try:
            media.thumbnail(d / "preview.mp4" if (d / "preview.mp4").exists() else d / p["source"], (m["start"] + m["end"]) / 2, th)
            gal.append((str(th), _label(key, i, m)))
        except Exception:
            pass
    choices = [(_label(key, i, m), i) for i, m in enumerate(ms)]
    return gal, gr.update(choices=choices, value=[c[1] for c in choices[:5]])


def _pick_choices(p):
    ch = []
    for key, name in (("clips", "Clip"), ("search", "Recherche")):
        for i, m in enumerate(p["found"].get(key, [])):
            ch.append((f"{name} {_label(key, i, m)}", f"{key}:{i}"))
    return gr.update(choices=ch)


def _project_outputs(p, note=""):
    d = project.folder(p)
    pills = [(media.fmt(p["duration"]), ""), (f"{len(p['words'])} mots transcrits", "ok" if p["words"] else "warn")]
    if p.get("language"):
        pills.append((f"langue : {p['language']}", ""))
    if not p.get("has_audio", True):
        pills.append(("sans son", "warn"))
    return (p["id"], card(p["title"], note or "Vidéo prête. Choisis un mode dans les onglets suivants.", pills),
            str(d / "preview.mp4"), str(d / "preview.mp4"), _pick_choices(p))


# ───────────────────────────── Actions ─────────────────────────────
VIDEOS = ROOT / "videos"


def videos_choices():
    VIDEOS.mkdir(exist_ok=True)
    files = sorted(f.name for f in VIDEOS.iterdir() if f.suffix.lower() in ingest.VIDEO_EXT)
    return gr.update(choices=files, value=files[0] if files else None)


def on_source(url, upload, folder_video, cookies, ctype, lang, wmodel, do_tr, c_min, c_max, c_tags, c_forbid, c_notes, c_logo, progress=gr.Progress()):
    if cookies:
        import shutil
        shutil.copyfile(cookies, config.WORK / "cookies.txt")
    local = upload or (str(VIDEOS / folder_video) if folder_video and not (url or "").strip() else None)
    try:
        p = ingest.ingest(url, local, _sub(progress, 0, 0.25))
    except Exception as e:
        raise gr.Error(str(e))
    d = project.folder(p)
    p["ctype"] = ctype
    p["campaign"] = {"min_s": c_min or 15, "max_s": c_max or 60, "hashtags": campaign.split_list(c_tags),
                     "forbidden": campaign.split_list(c_forbid), "notes": c_notes or "", "logo": c_logo or ""}
    note = ""
    if do_tr and p["has_audio"]:
        try:
            p["words"], p["language"] = transcribe.transcribe(d / "audio.wav", p["duration"], transcribe.LANGS[lang],
                                                              transcribe.MODELS[wmodel], _sub(progress, 0.25, 0.98))
        except Exception as e:
            note = f"⚠️ Transcription impossible ({html.escape(str(e)[:120])}). Les sous-titres ne seront pas disponibles."
    project.save(p)
    return _project_outputs(p, note)


def on_load_project(choice):
    if not choice:
        raise gr.Error("Choisis un projet.")
    return _project_outputs(_proj(choice))


def on_summary(pid, target, instr, *vals, progress=gr.Progress()):
    p = _proj(pid)
    o, _ = _opts(vals, p)
    c = _camp(p)
    moments, warn = analyze.find(p, "highlights", ctype=p.get("ctype", "Autre"), extra=f"{instr}\n{c.notes}", progress=_sub(progress, 0, 0.35))
    secs = TARGETS[target] or min(480, max(45, p["duration"] * 0.1))
    chosen = analyze.select_for_duration(moments, secs, p["duration"])
    if not chosen:
        raise gr.Error("Aucun moment fort détecté. Essaie avec un autre type de contenu ou une vidéo plus longue.")
    out = project.folder(p) / f"resume_{int(secs)}s.mp4"
    editor.render(p, [(m["start"], m["end"]) for m in chosen], o, out, progress=_sub(progress, 0.35, 1.0))
    p["found"]["highlights"] = moments
    project.save(p)
    rows = [[media.fmt(m["start"]), f"{m['end'] - m['start']:.0f} s", m["type"], m["title"], m["score"]] for m in chosen]
    body = f"{len(chosen)} moments · durée finale ≈ {sum(m['end'] - m['start'] for m in chosen):.0f} s"
    return str(out), str(out), rows, card("Résumé prêt", body + (f"<br>⚠️ {html.escape(warn)}" if warn else ""), [("✓ terminé", "ok")])


def on_find(pid, key, query, n, progress=gr.Progress()):
    p = _proj(pid)
    if key == "search" and not (query or "").strip():
        raise gr.Error("Écris ce que tu cherches (ex. « tous les dunks »).")
    c = _camp(p)
    ms, warn = analyze.find(p, key, query=query or "", n=int(n), min_s=c.min_s, max_s=c.max_s, ctype=p.get("ctype", "Autre"),
                            extra=c.notes, progress=_sub(progress, 0, 0.9))
    p["found"][key] = ms
    project.save(p)
    if not ms:
        raise gr.Error("Aucun moment trouvé. Reformule ta demande ou ajoute ta clé Gemini dans Réglages.")
    gal, chk = _moments_ui(p, key)
    note = card(f"{len(ms)} moments trouvés", "Coche ceux que tu veux, puis clique sur « Exporter ».", [("✓ analyse terminée", "ok")])
    if warn:
        note += card("Information", html.escape(warn), [("mode de secours", "warn")])
    return gal, chk, _pick_choices(p), note


def on_export(pid, key, picks, *vals, progress=gr.Progress()):
    p = _proj(pid)
    if not picks:
        raise gr.Error("Coche au moins un clip.")
    o, auto_hook = _opts(vals, p)
    c, d = _camp(p), project.folder(p)
    ms = p["found"].get(key, [])
    files, rows, caps = [], "", []
    for k, i in enumerate(picks):
        m = ms[int(i)]
        out = d / f"clip_{k + 1:02d}_{_slug(m['title'])}.mp4"
        editor.render(p, [(m["start"], m["end"])], o, out, hook=m["hook"] if auto_hook else "", progress=_sub(progress, k / len(picks), (k + 1) / len(picks)))
        files.append(str(out))
        text = " ".join(w["w"] for w in p["words"] if m["start"] <= w["s"] <= m["end"])
        tags = " ".join(dict.fromkeys(m["hashtags"] + c.hashtags))
        cap = f"{m['caption'] or m['title']} {tags}".strip()
        caps.append(f"{out.name}\n{cap}\n")
        warns = campaign.check(c, m["end"] - m["start"], text, cap)
        pills = "".join(f'<span class="pill warn">{html.escape(w)}</span>' for w in warns) or '<span class="pill ok">✓ conforme à la campagne</span>'
        rows += (f'<div class="clip-row"><b>{html.escape(m["title"])}</b> · ⭐ {m["score"]} · {m["end"] - m["start"]:.0f} s<br>{pills}'
                 f'<div class="cap">{html.escape(cap)}</div></div>')
    (d / "legendes.txt").write_text("\n".join(caps), encoding="utf-8")
    zp = d / "clips.zip"
    with zipfile.ZipFile(zp, "w") as z:
        for f in files + [str(d / "legendes.txt")]:
            z.write(f, Path(f).name)
    return files[0], files + [str(zp), str(d / "legendes.txt")], f'<div class="card-info"><h4>{len(files)} clip(s) prêt(s)</h4>{rows}</div>'


def on_use_moment(pid, choice):
    if not choice:
        raise gr.Error("Choisis un moment dans la liste.")
    p = _proj(pid)
    key, i = choice.split(":")
    m = p["found"][key][int(i)]
    return media.fmt(m["start"]), media.fmt(m["end"]), m["hook"]


def _window(p, a, b):
    try:
        a, b = media.parse_ts(a), media.parse_ts(b)
    except Exception:
        raise gr.Error("Temps invalide. Écris par exemple 1:25 ou 85.")
    if b <= a or a < 0 or a >= p["duration"]:
        raise gr.Error("La fin doit être après le début (et dans la vidéo).")
    return a, min(b, p["duration"])


def on_load_text(pid, a, b):
    p = _proj(pid)
    a, b = _window(p, a, b)
    return " ".join(w["w"] for w in p["words"] if a <= (w["s"] + w["e"]) / 2 < b)


def on_edit(pid, a, b, text, hook, preview, *vals, progress=gr.Progress()):
    p = _proj(pid)
    a, b = _window(p, a, b)
    o, _ = _opts(vals, p)
    if preview:
        o.quality = "aperçu"
    orig = [w for w in p["words"] if a <= (w["s"] + w["e"]) / 2 < b]
    words = editor.retime_words(orig, text) if text.strip() and orig else orig
    out = project.folder(p) / ("apercu.mp4" if preview else f"edit_{int(a)}_{int(b)}.mp4")
    r = editor.render(p, [(a, b)], o, out, hook=hook or "", words=words, progress=_sub(progress, 0, 1))
    c = _camp(p)
    warns = campaign.check(c, r["duration"], text, "")
    pills = [(f"{r['duration']:.0f} s · {r['size_mb']:.1f} Mo", "ok")] + [(w, "warn") for w in warns if "Hashtags" not in w]
    return str(out), str(out), card("Aperçu prêt" if preview else "Export prêt", "Télécharge le fichier ci-dessous.", pills)


def on_save_key(key):
    if not key.strip():
        raise gr.Error("Colle ta clé.")
    config.save_key(key)
    return card("Clé enregistrée", "L'analyse IA complète est activée.", [("✓ ok", "ok")])


def projects_choices():
    return gr.update(choices=[(f"{x['title']} · {media.fmt(x['duration'])}", x["id"]) for x in project.listing()])


# ───────────────────────────── Interface ─────────────────────────────
def style_tab():
    gr.Markdown("### 🎨 Style de rendu\nCes réglages s'appliquent au résumé, aux clips, à l'éditeur et à la recherche.")
    with gr.Row():
        with gr.Column():
            aspect = gr.Radio(["9:16", "1:1", "16:9"], value="9:16", label="Format (9:16 = TikTok / Reels / Shorts)")
            layout = gr.Radio(["suivi", "centre", "flou"], value="suivi", label="Cadrage : suivi = l'IA suit l'action · flou = image entière sur fond flou")
            quality = gr.Radio(["720p", "1080p"], value="1080p", label="Qualité (720p = plus rapide)")
            zoom = gr.Radio(["aucun", "léger", "fort"], value="léger", label="Zoom automatique sur les temps forts")
            color = gr.Dropdown(["aucun"] + list(editor.COLOR_FILTERS), value="aucun", label="Filtre couleur")
            fade = gr.Checkbox(True, label="Fondu d'entrée et de sortie")
            bar = gr.Checkbox(False, label="Barre de progression en haut")
            sil = gr.Checkbox(False, label="Supprimer les silences (podcasts / interviews)")
            speed = gr.Slider(0.5, 2.0, value=1.0, step=0.05, label="Vitesse (0,5 = ralenti)")
        with gr.Column():
            subs = gr.Checkbox(True, label="Sous-titres animés mot par mot")
            st = gr.Dropdown(list(STYLES), value="Viral", label="Style des sous-titres")
            words = gr.Slider(1, 6, value=3, step=1, label="Mots affichés en même temps")
            pos = gr.Radio(["bas", "milieu", "haut"], value="bas", label="Position")
            size = gr.Slider(0.6, 1.6, value=1.0, step=0.05, label="Taille")
            auto_hook = gr.Checkbox(True, label="Texte d'accroche automatique (clips)")
            music = gr.File(label="Musique (facultatif)", file_types=["audio"], type="filepath")
            mvol = gr.Slider(0, 1, value=0.15, step=0.05, label="Volume de la musique")
            ovol = gr.Slider(0, 1.5, value=1.0, step=0.05, label="Volume de la vidéo d'origine")
            logo = gr.Image(label="Logo (facultatif, PNG)", type="filepath", height=110)
            lpos = gr.Radio(["haut-gauche", "haut-droite", "bas-gauche", "bas-droite"], value="haut-droite", label="Position du logo")
    # ordre = champs de EditOptions, puis l'accroche automatique
    return [aspect, layout, quality, subs, st, words, pos, size, zoom, color, fade, bar, sil, speed, music, mvol, ovol, logo, lpos, auto_hook]


with gr.Blocks(title="ClipMaster") as demo:
    pid = gr.State("")
    gr.HTML(HERO)
    with gr.Tabs():
        with gr.Tab("① Source"):
            with gr.Row():
                with gr.Column(scale=3):
                    url = gr.Textbox(label="Lien de la vidéo", placeholder="https://www.youtube.com/watch?v=…  (YouTube, Twitch, TikTok, X, Instagram…)")
                    up = gr.File(label="… ou importe une vidéo (MP4, MOV, MKV, WEBM) · max. conseillé : 200 Mo", file_types=["video"], type="filepath")
                    with gr.Accordion("📁 Grosse vidéo ou lien bloqué ? Utilise le dossier « videos »", open=False):
                        gr.Markdown("Glisse ta vidéo dans le dossier **videos** de l'explorateur de fichiers (à gauche), puis clique sur **Actualiser** et choisis-la ici. Aucune limite de taille.")
                        with gr.Row():
                            folder_dd = gr.Dropdown(label="Vidéos du dossier « videos »", choices=[], scale=4)
                            folder_refresh = gr.Button("Actualiser", scale=1)
                        cookies_up = gr.File(label="cookies.txt (facultatif, pour les liens qui demandent une connexion)", type="filepath")
                    with gr.Row():
                        ctype = gr.Dropdown(CTYPES, value="Sport (basket)", label="Type de contenu")
                        lang = gr.Dropdown(list(transcribe.LANGS), value="Automatique", label="Langue parlée")
                    with gr.Row():
                        wmodel = gr.Radio(list(transcribe.MODELS), value="Équilibré", label="Précision de la transcription")
                        do_tr = gr.Checkbox(True, label="Transcrire la parole (sous-titres)")
                    with gr.Accordion("📋 Fiche campagne (facultatif)", open=False):
                        with gr.Row():
                            c_min = gr.Number(15, label="Durée min. d'un clip (s)")
                            c_max = gr.Number(60, label="Durée max. d'un clip (s)")
                        c_tags = gr.Textbox(label="Hashtags / mentions obligatoires", placeholder="#nba, @compte")
                        c_forbid = gr.Textbox(label="Mots interdits", placeholder="mot1, mot2")
                        c_notes = gr.Textbox(label="Consignes de la campagne (copier-coller)", lines=3)
                        c_logo = gr.Image(label="Logo imposé par la campagne", type="filepath", height=90)
                    go = gr.Button("🚀 Analyser la vidéo", variant="primary", size="lg")
                with gr.Column(scale=2):
                    src_info = gr.HTML(card("En attente", "Colle un lien ou importe une vidéo, puis clique sur « Analyser ».", [("étape 1", "")]))
                    src_video = gr.Video(label="Aperçu", interactive=False)

        with gr.Tab("② Résumé"):
            gr.Markdown("Un **résumé complet** : l'IA repère les meilleurs moments de toute la vidéo et les assemble dans l'ordre.")
            with gr.Row():
                s_target = gr.Dropdown(list(TARGETS), value="1 minute", label="Durée du résumé")
                s_instr = gr.Textbox(label="Précisions (facultatif)", placeholder="ex. garde surtout les actions du 4e quart-temps")
            s_btn = gr.Button("✨ Créer le résumé", variant="primary", size="lg")
            s_info = gr.HTML()
            with gr.Row():
                s_video = gr.Video(label="Résumé", interactive=False)
                s_table = gr.Dataframe(headers=["Début", "Durée", "Type", "Moment", "Note"], interactive=False, wrap=True)
            s_file = gr.File(label="Télécharger")

        with gr.Tab("③ Clips viraux"):
            gr.Markdown("L'IA propose les **meilleurs clips** avec une note, une accroche, une légende et des hashtags.")
            k_n = gr.Slider(3, 15, value=8, step=1, label="Nombre de clips à chercher")
            k_btn = gr.Button("🔥 Trouver les meilleurs clips", variant="primary", size="lg")
            k_info = gr.HTML()
            k_gal = gr.Gallery(label="Moments trouvés", columns=4, height=320, object_fit="cover")
            k_pick = gr.CheckboxGroup(label="Clips à exporter", choices=[])
            k_exp = gr.Button("🎬 Exporter la sélection", variant="primary", size="lg")
            k_res = gr.HTML()
            with gr.Row():
                k_video = gr.Video(label="Premier clip", interactive=False)
                k_files = gr.File(label="Télécharger (clips + ZIP + légendes)", file_count="multiple")

        with gr.Tab("④ Éditeur"):
            gr.Markdown("Choisis un **passage**, corrige les sous-titres, puis exporte. Les effets se règlent dans l'onglet « Style ».")
            e_src = gr.Video(label="Vidéo source (repère les temps)", interactive=False)
            with gr.Row():
                e_a = gr.Textbox(label="Début", placeholder="1:25", scale=1)
                e_b = gr.Textbox(label="Fin", placeholder="1:58", scale=1)
                e_pick = gr.Dropdown(label="… ou reprendre un moment trouvé", choices=[], scale=3)
                e_use = gr.Button("Utiliser", scale=1)
            e_hook = gr.Textbox(label="Texte d'accroche (affiché 3 s en haut)", placeholder="Il n'a pas vu ça venir 😳")
            e_load = gr.Button("📝 Charger la transcription du passage")
            e_text = gr.Textbox(label="Sous-titres (modifiables)", lines=4)
            with gr.Row():
                e_prev = gr.Button("👁 Aperçu rapide (6 s)")
                e_go = gr.Button("🎬 Exporter", variant="primary")
            e_info = gr.HTML()
            with gr.Row():
                e_video = gr.Video(label="Résultat", interactive=False)
                e_file = gr.File(label="Télécharger")

        with gr.Tab("⑤ Recherche"):
            gr.Markdown("Décris ce que tu veux et l'IA retrouve les passages : *« tous les dunks »*, *« quand il parle d'argent »*…")
            q_text = gr.Textbox(label="Que cherches-tu ?", placeholder="tous les dunks et les contres")
            q_n = gr.Slider(3, 20, value=8, step=1, label="Nombre de résultats")
            q_btn = gr.Button("🔎 Chercher", variant="primary", size="lg")
            q_info = gr.HTML()
            q_gal = gr.Gallery(label="Résultats", columns=4, height=320, object_fit="cover")
            q_pick = gr.CheckboxGroup(label="Passages à exporter", choices=[])
            q_exp = gr.Button("🎬 Exporter la sélection", variant="primary", size="lg")
            q_res = gr.HTML()
            with gr.Row():
                q_video = gr.Video(label="Premier résultat", interactive=False)
                q_files = gr.File(label="Télécharger", file_count="multiple")

        with gr.Tab("⑥ Style"):
            S = style_tab()

        with gr.Tab("⚙️ Réglages"):
            gr.Markdown("### Clé Gemini (gratuite)\nCrée-la sur **aistudio.google.com/apikey** (connexion Google, aucune carte bancaire), puis colle-la ici.")
            key_in = gr.Textbox(label="Clé Gemini", type="password", value=config.gemini_key())
            key_btn = gr.Button("Enregistrer la clé", variant="primary")
            key_info = gr.HTML()
            gr.Markdown("### Anciens projets")
            proj_dd = gr.Dropdown(label="Projets", choices=[(f"{x['title']} · {media.fmt(x['duration'])}", x["id"]) for x in project.listing()])
            with gr.Row():
                proj_refresh = gr.Button("Actualiser la liste")
                proj_load = gr.Button("Ouvrir ce projet", variant="primary")

    # ── câblage ──
    src_out = [pid, src_info, src_video, e_src, e_pick]
    go.click(on_source, [url, up, folder_dd, cookies_up, ctype, lang, wmodel, do_tr, c_min, c_max, c_tags, c_forbid, c_notes, c_logo], src_out)
    folder_refresh.click(videos_choices, None, [folder_dd])
    demo.load(videos_choices, None, [folder_dd])
    proj_load.click(on_load_project, [proj_dd], src_out)
    proj_refresh.click(projects_choices, None, [proj_dd])
    key_btn.click(on_save_key, [key_in], [key_info])
    s_btn.click(on_summary, [pid, s_target, s_instr, *S], [s_video, s_file, s_table, s_info])
    k_btn.click(lambda *a: on_find(a[0], "clips", "", a[1]), [pid, k_n], [k_gal, k_pick, e_pick, k_info])
    k_exp.click(lambda *a: on_export(a[0], "clips", a[1], *a[2:]), [pid, k_pick, *S], [k_video, k_files, k_res])
    q_btn.click(lambda *a: on_find(a[0], "search", a[1], a[2]), [pid, q_text, q_n], [q_gal, q_pick, e_pick, q_info])
    q_exp.click(lambda *a: on_export(a[0], "search", a[1], *a[2:]), [pid, q_pick, *S], [q_video, q_files, q_res])
    e_use.click(on_use_moment, [pid, e_pick], [e_a, e_b, e_hook])
    e_load.click(on_load_text, [pid, e_a, e_b], [e_text])
    e_prev.click(lambda *a: on_edit(a[0], a[1], a[2], a[3], a[4], True, *a[5:]), [pid, e_a, e_b, e_text, e_hook, *S], [e_video, e_file, e_info])
    e_go.click(lambda *a: on_edit(a[0], a[1], a[2], a[3], a[4], False, *a[5:]), [pid, e_a, e_b, e_text, e_hook, *S], [e_video, e_file, e_info])

if __name__ == "__main__":
    demo.queue(default_concurrency_limit=2).launch(
        server_name="0.0.0.0", server_port=int(os.getenv("PORT", "7860")), theme=THEME, css=CSS, head=HEAD,
        show_error=True, allowed_paths=[str(config.WORK)],
    )
