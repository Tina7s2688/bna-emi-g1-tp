# Daily Grind (BNA Group 1): rules for Claude

Live site: https://tina7s2688.github.io/bna-emi-g1-tp/ (GitHub Pages, branch `main`). A push to `main` changes the live site within about a minute.

## Before you start
1. `git pull --ff-only`. A bot commits a "Daily brief" several times a day.
2. Only one person edits at a time. Ask the user whether they told the group chat.

## Where to edit
- **Never edit `index.html` by hand.** It is generated and will be overwritten.
- Layout, page text, styles: `agent/build_w13.py` (`L(zh, en)` holds both languages).
- Content: `agent/content/*.json`. Every text has Chinese and English; change both.
- Member photo and video: `media/team/<role>.jpg` and `.mp4` (A Tina, B Devina, C KuanYu, D Ann, E Tony). Reflections: `agent/content/journey.json`, in the member's own words.
- Do not change without Tina's OK: financial figures, `agent/data/`, `agent/daily_update.py`, `.github/workflows/`.

## Rebuild
Python 3.12, from the `agent/` folder:

    SITE_OUT="../index.html" PYTHONIOENCODING=utf-8 python build_w13.py

PowerShell: `$env:SITE_OUT="../index.html"; $env:PYTHONIOENCODING="utf-8"; python build_w13.py`

If you change the spoken `{zh:…, en:…}` text of a section, its narration must be made again: run `python make_audio.py` (needs `edge-tts` and ffmpeg), then rebuild.

## Writing style
- Little text, plain words, easy to understand at a glance.
- Give every number a period and scope (for example "FY2026 full year, North America") and a source.
- In English write "North America" in full, never "NA".
- The scope is Starbucks in North America. Leave out overseas and stock-price news.
- Never invent numbers, quotes or sources.

## Before you push
1. Check the page at phone (375 px) and desktop width, in Chinese and English, in light and dark mode.
2. Show the user screenshots and ask before every push. Tina should see them first.
3. If the bot pushed meanwhile: `git checkout -- index.html`, `git pull --ff-only`, rebuild, then commit.
4. Add files by name. Never commit keys, `.env` files or private data, and never print a key.
5. After pushing, open the live site and confirm the change is there.
