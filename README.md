# ▶ ClipMaster

Application gratuite pour clippers : colle un lien ou importe une vidéo, l'IA repère les meilleurs moments et prépare des clips sous-titrés, recadrés en vertical et prêts à poster.

## Les modes
| Onglet | Ce qu'il fait |
|---|---|
| ① Source | Lien (YouTube, Twitch, TikTok, X, Instagram…) ou fichier, type de contenu, fiche campagne |
| ② Résumé | Un résumé complet de la vidéo (30 s à 5 min) avec les meilleurs moments dans l'ordre |
| ③ Clips viraux | Plusieurs clips notés sur 100, avec accroche, légende et hashtags |
| ④ Éditeur | Choisis un passage, corrige les sous-titres, accroche, effets, export |
| ⑤ Recherche | « tous les dunks », « quand il parle d'argent »… |
| ⑥ Style | Format 9:16 / 1:1 / 16:9, 6 styles de sous-titres, zoom auto, filtres, musique, logo |

## Lancer dans GitHub Codespaces (sans rien installer)
1. Sur GitHub : **Code → Codespaces → Create codespace on main**. L'installation est automatique (2 à 3 minutes).
2. Dans le terminal du Codespace : `python app.py`
3. Clique sur « Ouvrir dans le navigateur » quand la fenêtre apparaît (port 7860).
4. Onglet **⚙️ Réglages** : colle ta clé Gemini gratuite (https://aistudio.google.com/apikey), puis **Enregistrer**.

> Tu peux aussi définir la clé comme secret Codespaces nommé `GEMINI_API_KEY` (Settings → Codespaces → Secrets).

## Lancer sur ton ordinateur
Installe Python 3.11+ puis double-clique sur `run.bat` (Windows) ou lance `./run.sh` (Mac/Linux). Ouvre http://localhost:7860.

## Grosses vidéos et liens bloqués
- Glisse ta vidéo dans le dossier `videos/` (explorateur de fichiers du Codespace), puis dans l'onglet Source ouvre « Grosse vidéo ou lien bloqué ? », clique sur **Actualiser** et choisis-la. Aucune limite de taille.
- YouTube bloque les serveurs comme Codespaces. Sur ton PC (`run.bat`), les liens fonctionnent en général.

## Astuces
- **Lien refusé** (YouTube bloque parfois les serveurs) : télécharge la vidéo, puis utilise « Importer une vidéo ».
- **Quota gratuit Gemini atteint** : l'application attend, puis passe en mode de secours (pics sonores + transcription).
- **Vidéos longues** : la première analyse prend du temps (transcription + IA). Choisis la précision « Rapide » pour gagner du temps.
- **Polices** : dépose des fichiers `.ttf` dans `assets/fonts/` pour utiliser ta propre police de sous-titres (nom : Montserrat par défaut).
- Utilise uniquement des vidéos que tu as le droit de découper (contenus fournis par ta campagne).

## Technologies (toutes gratuites)
Python, Gradio, FFmpeg, faster-whisper (transcription locale), Google Gemini (analyse vidéo + audio), OpenCV et PySceneDetect (recadrage intelligent, changements de plan), yt-dlp.
