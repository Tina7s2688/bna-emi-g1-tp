"""Build the W13 website (GitHub Pages) as ONE self-contained index.html.

Inputs (all local, already checked by earlier pipeline steps):
  content/w13_sections.json   reviewed bilingual content (AI draft + team handoffs)
  data/evidence.json          evidence store (quotes + links)
  data/performance.json, content/rs_cs.json, content/bmc.json, data/na_segment.csv   (W12 financials / BMC)
  data/news_trend_quarterly.csv, data/news_tag_quarterly.csv, data/news_log.json, data/news_log_meta.json  (GDELT)
  data/sec_8k_log.json        (SEC 8-K topic trend)
Chart helpers and base CSS are reused from build_spa.py (W12) so both sites look the same.
Output: W13_TEST/site/index.html
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
import os
import re
import sys
from datetime import datetime, timezone

import build_spa
import daily_update
import news_trends
from fetch_sec import AGENT_DIR

DATA = AGENT_DIR / "data"
CONTENT = AGENT_DIR / "content"
OUT = Path(os.environ["SITE_OUT"]) if os.environ.get("SITE_OUT") else AGENT_DIR.parent / "W13_TEST" / "site" / "index.html"


def jl(p, default=None):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def rows(p):
    return list(csv.DictReader(p.open(encoding="utf-8-sig"))) if p.exists() else []


def main() -> int:
    sec = jl(CONTENT / "w13_sections.json")
    ev_all = {e["id"]: e for e in jl(DATA / "evidence.json")["items"]}
    used = set(re.findall(r"[\"'](E\d{3})[\"']", json.dumps(sec) + (CONTENT / "aq.json").read_text(encoding="utf-8")
                          + Path(__file__).read_text(encoding="utf-8")))  # IDs cited directly in the page code
    missing = sorted(used - set(ev_all))
    if missing:
        print("ERROR: evidence IDs not in store:", missing, file=sys.stderr)
        return 2
    no_url = sorted(i for i in used if not ev_all[i].get("url"))
    if no_url:
        print("ERROR: evidence without a link:", no_url, file=sys.stderr)
        return 2
    evidence = {i: {"title": ev_all[i]["title"], "date": ev_all[i]["date"], "url": ev_all[i]["url"],
                    "text": ev_all[i]["text"][:420]} for i in sorted(used)}
    news_log = daily_update.home_log(jl(DATA / "news_log.json", []))
    gtags = []
    for q in sorted({a["quarter"] for a in news_log}):
        arts = [a for a in news_log if a["quarter"] == q]
        for k in news_trends.TAGS:
            n = sum(k in a["tags"] for a in arts)
            gtags.append({"quarter": q, "tag": k, "articles_in_sample": n, "sample_size": len(arts), "share": round(n / len(arts), 3)})
    daily, base = jl(DATA / "daily_brief.json"), daily_update.baseline()
    for t in (daily or {}).get("tags", []):
        t["base"] = base.get(t["tag"], t["base"])
    payload = {
        "sec": sec, "ev": evidence,
        "perf": jl(DATA / "performance.json"), "rscs": jl(CONTENT / "rs_cs.json"), "bmc": jl(CONTENT / "bmc.json"),
        "na": rows(DATA / "na_segment.csv"),
        "gdelt": rows(DATA / "news_trend_quarterly.csv"), "gtags": gtags,
        "glog": [{k: a[k] for k in ("quarter", "date", "title", "url", "domain", "tags")} for a in news_log],
        "gmeta": jl(DATA / "news_log_meta.json", {}),
        "k8": jl(DATA / "sec_8k_log.json", []),
        "aq": jl(CONTENT / "aq.json"), "bi": jl(DATA / "tp_bi.json"),
        "tmedia": {p.stem: {"v": p.with_suffix(".mp4").exists(), "i": p.with_suffix(".jpg").exists()} for p in (AGENT_DIR.parent / "media" / "team").glob("*.*")},
        "journey": jl(CONTENT / "journey.json", {}),
        "tyt": jl(CONTENT / "team_videos.json", {}),
        "rx": {"inv": daily_update.INVEST, "sites": sorted(daily_update.INVEST_SITES), "abroad": daily_update.ABROAD, "home": daily_update.HOME, "foreign": daily_update.FOREIGN_RX.pattern},
        "briefs": [(lambda b, p: {"f": p.name, "run": b["run_tw"], "period": b["period"], "n": len(b["headlines"])})(jl(p), p) for p in sorted((DATA / "briefs").glob("*.json"), reverse=True)],
        "weekly": [jl(p) for p in sorted((DATA / "weekly").glob("*.json"))],
        "audio": sorted(p.stem for p in (AGENT_DIR.parent / "media" / "audio").glob("*.mp3")),
        "daily": daily, "dhist": jl(DATA / "daily_history.json", []),
        "rules": {k: v[3] for k, v in news_trends.TAGS.items()}, "tagmap": daily_update.TAG_MAP,
        "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }
    t = build_spa.TEMPLATE
    css = t[t.index("<style>") + 7:t.index("</style>")]
    js = t[t.index("const esc="):t.index("const sections=[];")]
    js = js.replace("const D=JSON.parse(document.getElementById('payload').textContent),T=D.text||{},R=D.rscs||{},P=D.perf||{};", "")
    blob = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    html = PAGE.replace("/*BASE_CSS*/", css).replace("/*DARK_CSS*/", dark_css()).replace("/*W12_HELPERS*/", js).replace("__DATA__", blob)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html, encoding="utf-8")
    print(f"Wrote {OUT} ({OUT.stat().st_size:,} bytes); evidence {len(evidence)}; "
          f"GDELT headlines {len(news_log)}; 8-K {len(payload['k8'])}")
    return 0


# Dark-theme look (2026-12-16, scheme A green-gold): deeper green background with a soft glow, a gold
# line under the header, the current page filled in green in the side menu, gradient page titles, lit
# section cards, and each section's key line in gold with a highlighter band. It also replaces light-theme
# colours that had no dark version (impact tags, red/amber KPI numbers, the B source badge, negative bars). {D} stands for the dark root; dark_css() writes the rules
# once for the theme button and once for a device set to dark when the visitor has not chosen.
DARK_CSS = r"""{D}{--bg:#08100c;--card:#1b2823;--line:#30433a;--ink:#eef4f1;--muted:#aebdb6;--green:#4bc08f}
{D} body{background:radial-gradient(1100px 560px at 88% -80px,rgba(0,150,96,.50),transparent 70%) no-repeat fixed,radial-gradient(900px 520px at -8% 108%,rgba(203,162,88,.16),transparent 70%) no-repeat fixed,linear-gradient(180deg,#0d1c16 0%,#08100c 70%) fixed}
{D} header{background:linear-gradient(90deg,#0a221b 0%,#1e3932 45%,#0d6343 100%)!important;box-shadow:0 2px 0 rgba(203,162,88,.8),0 12px 28px -12px rgba(0,0,0,.95)}
{D} header button{background:rgba(255,255,255,.07);border-color:rgba(255,255,255,.22)}
{D} #side{background:linear-gradient(180deg,#112620 0%,#0b1511 55%,#08100c 100%);border-right:1px solid rgba(75,192,143,.18)}
{D} #side a.on{background:linear-gradient(90deg,#00704a,#18905f);color:#fff;box-shadow:0 8px 18px -8px rgba(0,150,96,.9),inset 0 1px 0 rgba(255,255,255,.18)}{D} #side a.on .n{color:rgba(255,255,255,.85)}
{D} #side .grp,{D} .crumb{color:#e2bf6b}{D} #side .grp{letter-spacing:.08em}
@media screen{{D} h1.ph{width:fit-content;max-width:100%;background:linear-gradient(90deg,#ffffff 0%,#c4f0db 45%,#5fd3a1 100%);-webkit-background-clip:text;background-clip:text;color:transparent}}
{D} .hero,{D} section:where(:not(#timeline,#trends)){background:linear-gradient(160deg,#22392f 0%,#15251e 40%,#0e1814 100%);border-color:rgba(75,192,143,.26);border-top-color:rgba(130,225,182,.45);border-radius:20px;box-shadow:inset 0 1px 0 rgba(255,255,255,.08),0 0 0 1px rgba(0,0,0,.35),0 26px 50px -26px rgba(0,0,0,1)}
{D} .hero{border-top-color:var(--green)}
{D} section>h2{position:relative;padding-left:16px}{D} section>h2::before{content:"";position:absolute;left:0;top:.14em;bottom:.14em;width:5px;border-radius:3px;background:linear-gradient(180deg,#e2bf6b,#00704a);box-shadow:0 0 12px rgba(75,192,143,.6)}
{D} p.take{color:#e2bf6b}
{D} :is(.xc,.chart,.kpi,.rival,.side,.wkc,.aq,.c),{D} section details{background:var(--card)}
{D} :is(button.member,.gcard,.bmc .cell,.dhc):hover{box-shadow:0 0 0 1px rgba(75,192,143,.55),0 10px 26px -12px rgba(0,150,96,.7)}
{D} .vid video{box-shadow:0 0 0 1px rgba(75,192,143,.26),0 22px 44px -22px #000}
{D} .lt.red{background:rgba(228,126,120,.16);color:#f3a7a1}{D} .lt.yellow{background:rgba(228,180,103,.16);color:#efc985}{D} .lt.green{background:rgba(75,192,143,.16);color:#86dcb6}
{D} .nt.down{border-top-color:var(--red)}{D} .nt.down b{color:var(--red)}{D} .nt.warn{border-top-color:var(--gold)}{D} .nt.warn b,{D} .kc.warn b.cu{color:var(--gold)}
{D} .src.sB b{background:#3f6c96}{D} rect[fill="#c0392b"]{fill:var(--red)}"""


def dark_css():
    pick = DARK_CSS.replace("{D}", ':root[data-theme="dark"]')
    auto = DARK_CSS.replace("{D}", ':root:not([data-theme="light"])')
    return pick + "\n@media (prefers-color-scheme:dark){" + auto + "}"


PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="color-scheme" content="light dark"><style>:root{color-scheme:light}:root[data-theme="dark"]{color-scheme:dark}@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){color-scheme:dark}}</style>
<title>Daily Grind · Starbucks</title><link rel="icon" href="data:image/svg+xml,%3Csvg%20viewBox%3D%220%200%20200%20200%22%20xmlns%3D%22http%3A//www.w3.org/2000/svg%22%3E%3Ccircle%20cx%3D%2286%22%20cy%3D%2286%22%20r%3D%2256%22%20fill%3D%22%23f6efe2%22%20stroke%3D%22%231e3932%22%20stroke-width%3D%2216%22/%3E%3Cpath%20d%3D%22M128%20128l40%2040%22%20stroke%3D%22%231e3932%22%20stroke-width%3D%2224%22%20stroke-linecap%3D%22round%22/%3E%3Cg%20transform%3D%22rotate%2825%2086%2086%29%22%3E%3Cellipse%20cx%3D%2286%22%20cy%3D%2286%22%20rx%3D%2226%22%20ry%3D%2236%22%20fill%3D%22%236b3f22%22/%3E%3Cpath%20d%3D%22M86%2052c-9%2011%209%2020%200%2034s9%2022%200%2034%22%20fill%3D%22none%22%20stroke%3D%22%23f6efe2%22%20stroke-width%3D%226%22%20stroke-linecap%3D%22round%22/%3E%3C/g%3E%3C/svg%3E">
<meta name="description" content="BNA G1 Daily Grind — Starbucks North America: PESTEL, BMC, value chain, KPIs and two-year news trends.">
<!-- Link preview card (LINE, Discord, Facebook, Teams …). The image is media/share_card.png, 1200×630, with no figures so it never goes out of date.
     Keep the words inside the middle 630×630 (LINE desktop crops a centered square). After replacing the image, raise ?v= so apps fetch the new one. -->
<meta property="og:type" content="website"><meta property="og:site_name" content="Daily Grind">
<meta property="og:title" content="Daily Grind｜每天讀懂北美的星巴克">
<meta property="og:description" content="Daily Grind 是一個 AI Agent：每天讀北美星巴克的新聞、對照財報，整理成看得懂的商業分析。每個數字旁邊都標出來源。">
<meta property="og:url" content="https://tina7s2688.github.io/bna-emi-g1-tp/">
<meta property="og:image" content="https://tina7s2688.github.io/bna-emi-g1-tp/media/share_card.png?v=2"><meta property="og:image:type" content="image/png"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta property="og:image:alt" content="Daily Grind：每天讀懂北美的星巴克">
<meta property="og:locale" content="zh_TW"><meta property="og:locale:alternate" content="en_US">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#1e3932">
<style>
/*BASE_CSS*/
:where(a){color:var(--green)}
@media(max-width:700px){.tbar.tbar{grid-template-columns:minmax(0,7.5em) minmax(0,1fr)}.tbar.tbar>.small{grid-column:1/-1;margin-bottom:8px}}
table.fy .ml{display:none}@media(max-width:700px){table.fy thead{display:none}table.fy,table.fy tbody{display:block}table.fy tr{display:grid;grid-template-columns:1fr 1fr;gap:4px 12px;border:1px solid var(--line);border-radius:10px;padding:10px 12px;margin:8px 0}table.fy td{display:block;border:0;padding:0}table.fy td:first-child,table.fy td:last-child{grid-column:1/-1}table.fy td:first-child{font-weight:700}table.fy .ml{display:inline;color:var(--muted)}}
.kpis{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:12px 0}.kpi{border:1px solid var(--line);border-left:5px solid var(--muted);border-radius:10px;padding:11px;min-width:0}.kpi.red{border-left-color:var(--red)}.kpi.yellow{border-left-color:var(--next)}.kpi.green{border-left-color:var(--done)}.kpi .v{font-size:20px;font-weight:750;margin:3px 0}
.tabs{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0 12px}.tabs button[aria-selected="true"]{background:var(--green);color:#fff;border-color:var(--green)}
.pt{margin:9px 0;padding-left:11px;border-left:3px solid var(--line)}.pt.inference{border-left-color:var(--purple)}.cite{font-size:12px;margin-left:4px}.cite a{color:var(--blue)}
.persona{display:grid;grid-template-columns:90px minmax(0,1fr);gap:14px;align-items:start;border:1px solid var(--line);border-radius:12px;padding:14px;margin:12px 0}.avatar{width:90px;height:90px;border-radius:50%;background:color-mix(in srgb,var(--green) 18%,var(--card));display:grid;place-items:center;font-size:34px;color:var(--green);font-weight:700}
.tip{text-decoration:underline dotted;text-underline-offset:3px;cursor:help;position:relative}.tip:hover::after,.tip:focus::after{content:attr(data-tip);position:absolute;left:0;top:calc(100% + 4px);z-index:30;background:#1e3932;color:#fff;padding:6px 10px;border-radius:8px;font-size:12px;font-weight:400;line-height:1.4;width:max-content;max-width:240px;white-space:normal;box-shadow:0 4px 12px rgba(0,0,0,.2)}table.cmp{border-collapse:collapse;width:100%;max-width:640px;font-size:14px}table.cmp th,table.cmp td{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:middle}table.cmp tr.me{background:rgba(0,112,74,.08)}table.cmp .bar{display:inline-block;height:10px;border-radius:5px;background:#00704a;margin-right:8px;vertical-align:middle}.sides{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.verdict{font-size:22px;margin:6px 0 2px;color:var(--green)}.big1{font-size:19px}h4.sub{margin:14px 0 4px;font-size:14px;color:var(--muted)}.side{border:1px solid var(--line);border-radius:12px;padding:12px;min-width:0;display:grid;grid-row:span var(--n,3);grid-template-rows:subgrid;align-content:start;row-gap:8px}.side>.pt{margin:0}.side h3{margin-bottom:4px}
.aqcore{font-size:clamp(18px,2.4vw,24px);font-weight:800;color:var(--green);margin:4px 0 12px}.aqgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px}.aq{border:1px solid var(--line);border-radius:12px;padding:14px;display:flex;flex-direction:column;gap:6px;border-top:4px solid var(--green)}.aq .id{font-weight:800;color:var(--green);font-size:13px}.aq .q{font-weight:700}.aq .big{font-size:26px;font-weight:800;line-height:1.1}.aq a.go{margin-top:auto;font-weight:700;text-decoration:none}.aqtag{display:inline-block;background:var(--green);color:#fff;border-radius:6px;padding:1px 8px;font-size:12px;font-weight:700;margin-right:6px}.bil{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px}
.tbar{display:grid;grid-template-columns:minmax(90px,140px) minmax(120px,1fr) minmax(0,1.4fr);gap:8px;align-items:center;margin:5px 0;font-size:14px}.tbar .tb{height:10px;border-radius:5px;background:var(--line);position:relative;overflow:hidden}.tbar .tb i{position:absolute;inset:0 auto 0 0;background:var(--green)}.tbar .tb b{position:absolute;top:0;bottom:0;width:2px;background:var(--ink)}.hot{color:var(--red);font-weight:700}.heads{padding-left:22px;font-size:14px}.heads li{margin:3px 0}.jump{cursor:pointer}.livebtn{font-weight:700}.dh{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}.dhc{min-width:74px;padding:6px 8px;border:1px solid var(--line);border-radius:8px;text-align:center;font-size:12px;background:var(--card);color:var(--ink)}.dhc b{display:block;font-size:14px}.dhc.today{outline:2px solid var(--ink)}.dhc.fail{background:transparent;color:var(--muted);border-style:dashed}.notice{background:var(--warnbg);color:var(--warn);border-radius:8px;padding:6px 10px;font-size:13px;display:inline-block}
.bmc .cell{cursor:pointer;transition:outline .15s}.bmc .cell:focus,.bmc .cell.sel{outline:3px solid var(--green);outline-offset:1px}.bmc .cell.dim{opacity:.45}.bmc .cell.sel{opacity:1!important}.bmc .cs.aud{border:2px solid var(--purple);background:color-mix(in srgb,var(--purple) 8%,var(--card))}
.chain{display:flex;gap:8px;list-style:none;padding:0;margin:10px 0;flex-wrap:wrap}.chain li{flex:1 1 140px;border:1px solid var(--line);border-radius:10px;padding:9px;font-size:14px;min-width:0}.chain li.big{border-color:var(--red);font-weight:650}
.rivals{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.rival{border:1px solid var(--line);border-radius:10px;padding:11px;font-size:14px;min-width:0}
.tl{list-style:none;margin:10px 0;padding:0 0 0 18px;border-left:2px solid var(--line)}.tl li{position:relative;margin:0 0 10px;font-size:14px}.tl li:before{content:"";position:absolute;left:-24px;top:6px;width:10px;height:10px;border-radius:50%;background:var(--muted)}.tl li.closures:before{background:var(--red)}.tl li.leadership:before{background:var(--purple)}.tl li.earnings:before{background:var(--green)}.tl li.deals:before{background:var(--gold)}
.filters{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0}select,input[type=search]{font:inherit;border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:8px;padding:6px 9px;min-height:36px;max-width:100%}
.loglist{list-style:none;padding:0;margin:0}.loglist li{border-bottom:1px solid var(--line);padding:7px 0;font-size:14px}
.team{display:grid;grid-template-columns:repeat(auto-fit,minmax(165px,1fr));gap:10px}.member{border:1px solid var(--line);border-radius:12px;padding:12px;min-width:0}button.member{background:var(--card);color:var(--ink);font:inherit;text-align:left;cursor:pointer;display:block;width:100%}button.member:hover{border-color:var(--green)}.mgo{display:inline-block;margin-top:8px;font-size:13px;font-weight:700;color:var(--green)}#mdlg{width:min(560px,92vw);max-height:88vh;border:1px solid var(--line);border-radius:14px;background:var(--card);color:var(--ink);padding:18px}#mdlg::backdrop{background:rgba(0,0,0,.55)}.mclose{float:right;border:0;background:none;color:var(--ink);font-size:20px;cursor:pointer}.mhead{display:flex;gap:12px;align-items:center;margin-bottom:10px}.mhead .ava{margin:0;flex:none}#mdlg video,#mdlg iframe,#mdlg .ytb{width:100%;aspect-ratio:16/9;border:0;border-radius:10px;display:block;margin:6px 0}.member .r{font-size:24px;font-weight:800;color:var(--green)}
.take{font-size:clamp(18px,2.2vw,22px);font-weight:800;color:var(--green);margin:2px 0 10px}
header .bar{flex-wrap:nowrap!important;gap:10px}
#nav{display:flex!important;flex-wrap:nowrap!important;overflow-x:auto;scrollbar-width:none;gap:4px;flex:1 1 auto;min-width:0}
#nav::-webkit-scrollbar{display:none}
#nav a{white-space:nowrap;padding:6px 12px;border-radius:20px;text-decoration:none;font-weight:600}
#nav a:hover{background:color-mix(in srgb,var(--green) 12%,transparent)}
.brand{display:inline-flex;align-items:center;gap:6px;font-weight:800;color:var(--green);text-decoration:none;white-space:nowrap}
.brand .logo{display:inline-grid;place-items:center;width:30px;height:30px;border-radius:50%;background:var(--green);color:#fff;font-size:16px}
a.ev{display:inline-grid;place-items:center;width:15px;height:15px;border-radius:50%;font-size:11px;line-height:1;text-decoration:none;color:var(--muted);vertical-align:super;margin-left:1px}
a.ev:hover{color:#fff;background:var(--blue)}
.aqgrid{grid-template-columns:repeat(4,minmax(0,1fr))!important;align-items:stretch}
.aq .q{min-height:4.6em}.aq .big{min-height:1.2em}.aq .small{min-height:2.8em}
.aq details.ans{font-size:14px}.aq details.ans summary{cursor:pointer;color:var(--blue);font-weight:600}
ul.keys{list-style:none;padding:0;margin:0 0 10px;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}
ul.keys li{border:1px solid var(--line);border-radius:10px;padding:8px 10px;font-size:14px;font-weight:600;background:var(--card)}
.fid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:8px 0}
.fid .h{font-weight:800;padding:4px 2px}
.fid .c{border:1px solid var(--line);border-radius:10px;padding:10px;font-size:14px;border-top:4px solid var(--green)}
.fid .c.i{border-top-color:#b8862b}.fid .c.d{border-top-color:var(--blue);font-weight:600}
@media (max-width:760px){.aqgrid{grid-template-columns:repeat(2,minmax(0,1fr))!important}ul.keys{grid-template-columns:1fr}.fid{grid-template-columns:1fr}.fid .h{display:none}#audioBtn .zh,#audioBtn .en{display:none}}
.dflow{list-style:none;padding:0;margin:6px 0 14px;display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:8px;counter-reset:none}.dflow li{position:relative;border:1px solid var(--line);border-radius:12px;padding:10px;background:var(--card);display:flex;flex-direction:column;gap:2px;font-size:14px}.dflow li:not(:last-child):after{content:'→';position:absolute;right:-12px;top:40%;color:var(--green);font-weight:900}.dflow .ic{font-size:22px}#today section{border:none;box-shadow:none;padding:6px 0;margin:0}h3.rec{margin-top:18px}@media (max-width:760px){.dflow{grid-template-columns:1fr}.dflow li:after{display:none}}
.vid{margin:12px 0 4px}.vid video{width:100%;aspect-ratio:16/9;border-radius:12px;background:#1e3932;display:block}.vid figcaption{margin-top:4px}
.aq .id{font-size:15px!important}
.nums{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:2px 0 10px}
.nt{border:1px solid var(--line);border-radius:14px;padding:12px 14px;background:var(--card);border-top:5px solid var(--muted)}
.nt b{display:block;font-size:clamp(22px,3vw,32px);font-weight:900;color:var(--ink);line-height:1.15}
.nt span{font-size:13px;color:var(--muted);font-weight:600}
.nt.up{border-top-color:var(--green)}.nt.up b{color:var(--green)}.nt.down{border-top-color:#c0392b}.nt.down b{color:#c0392b}.nt.warn{border-top-color:#d68910}.nt.warn b{color:#b9770e}
.fid{display:flex!important;flex-direction:column;gap:10px}
.frow{display:grid;grid-template-columns:1fr auto 1fr auto 1.2fr;gap:6px;align-items:stretch}
.frow .arr{align-self:center;font-size:22px;font-weight:900;color:var(--green)}
.frow .c small{display:block;font-weight:800;margin-bottom:4px;color:var(--muted)}
.lt{display:inline-block;margin-top:6px;font-size:12px;font-weight:700;border-radius:20px;padding:2px 8px;border:1px solid var(--line)}
.lt.red{background:#fdecea;color:#a93226}.lt.yellow{background:#fef5e7;color:#9a6a00}.lt.green{background:#e9f7ef;color:#1e7e4a}
.lgd{display:flex;flex-wrap:wrap;gap:12px;align-items:center;margin:6px 0 10px;font-size:14px}.lgd .note{flex-basis:100%}details.note{margin:4px 0;border:0;background:none;padding:0}details.note>summary{font-size:13px;color:var(--muted);cursor:pointer;list-style:none;display:inline}details.note>summary::-webkit-details-marker{display:none}details.note[open]>summary{color:var(--ink)}.aitag{display:inline-block;font-size:12px;padding:2px 8px;border-radius:999px;background:var(--warnbg);color:var(--warn);cursor:help}
.glc{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:10px}
.gcard{border:1px solid var(--line);border-left:5px solid var(--green);border-radius:12px;padding:10px 12px;background:var(--card)}
.gcard b{color:var(--green)}.gcard p{margin:4px 0 0;font-size:14px}
@media (max-width:760px){.nums{grid-template-columns:1fr}.frow{grid-template-columns:1fr}.frow .arr{transform:rotate(90deg);justify-self:center}}
details.more>summary{cursor:pointer;color:var(--blue);font-weight:600;margin:4px 0}
.video{aspect-ratio:16/9;border:2px dashed var(--line);border-radius:12px;display:grid;place-items:center;text-align:center;color:var(--muted);padding:16px}
dl.gl{display:grid;grid-template-columns:minmax(0,220px) minmax(0,1fr);gap:6px 14px;margin:0}dl.gl dt{font-weight:650}dl.gl dd{margin:0;color:var(--muted)}
.listen{font-size:13px;min-height:30px;padding:3px 9px;margin-left:auto}.listen[aria-pressed="true"]{background:var(--green);color:#fff}
.sig{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin:14px 0}.sig>div{border:1px solid var(--line);border-left:6px solid var(--muted);border-radius:12px;padding:14px;background:var(--card);min-width:0}.sig .ok{border-left-color:var(--done)}.sig .no{border-left-color:var(--red)}.sig .q{font-weight:700}.sig .a{font-size:22px;font-weight:800;margin:4px 0}.sig .ok .a{color:var(--done)}.sig .no .a{color:var(--red)}
.who{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:10px 0}.who>div{border:1px solid var(--line);border-radius:10px;padding:10px;font-size:14px;min-width:0}.who b{display:block}
.skip{position:absolute;left:-999px}.skip:focus{left:10px;top:10px;z-index:9;background:var(--card);padding:8px}
@media(max-width:820px){.kpis,.sides,.rivals,.sig,.who{grid-template-columns:minmax(0,1fr)}.persona{grid-template-columns:minmax(0,1fr)}dl.gl{grid-template-columns:minmax(0,1fr)}dl.gl dd{margin-bottom:8px}}
/* Chart text stays readable at any width, also inside an iframe: sized by the chart's own width, not the screen. Two charts side by side only if each gets 520px; a chart narrower than 520px scrolls sideways with larger text; a wide chart stops at 760px. */
.chart-grid{grid-template-columns:repeat(auto-fit,minmax(min(100%,520px),1fr))}
.svgx{container-type:inline-size;max-width:760px;margin:0 auto;overflow-x:auto}.svgx svg{overflow:visible}@media(max-width:600px){.svgx:before{content:"← 左右滑動看完整圖表 →";display:block;position:sticky;left:0;font-size:12px;color:var(--muted);margin-bottom:4px}body[data-lang="en"] .svgx:before{content:"← Swipe to see the whole chart →"}}@media(max-width:560px){.aqgrid{grid-template-columns:1fr!important}}header .bar button{flex:0 0 auto}#themeBtn,#menuBtn{min-width:34px}header .brand{min-width:0;overflow:hidden;text-overflow:ellipsis}:root[data-theme="dark"] .listen[aria-pressed="true"],:root[data-theme="dark"] .tabs button[aria-selected="true"],:root[data-theme="dark"] #run .livebtn{color:#0d1a14}@media(prefers-color-scheme:dark){:root:not([data-theme="light"]) .listen[aria-pressed="true"],:root:not([data-theme="light"]) .tabs button[aria-selected="true"],:root:not([data-theme="light"]) #run .livebtn{color:#0d1a14}}
@container (max-width:519px){.svgx svg{min-width:520px;max-width:none!important;margin-left:10px}.svgx svg text{font-size:14px}}
/* Footer appendix: the course rubric asks for AI-use disclosure, data sources and the learning journey as appendices, so they sit together as A, B and C. */
#appendix{margin:14px 0 12px;padding:14px 16px 12px;border:1px solid var(--line);border-left:4px solid var(--green);border-radius:12px;background:var(--card)}#appendix h2{font-size:15px;margin:0 0 2px;color:var(--ink)}#appendix .lead{font-size:13px;color:var(--muted);margin:0 0 2px}
#appendix details,#appendix .jl{border:1px solid var(--line);border-radius:10px;padding:8px 12px;margin:8px 0 0}#appendix summary,#appendix .jl a{display:flex;align-items:center;gap:8px;cursor:pointer;font-weight:600;color:var(--ink);text-decoration:none;min-height:26px}#appendix .bd{display:inline-flex;flex:none;width:24px;height:24px;border-radius:6px;background:var(--green);color:var(--card);font-size:12.5px;font-weight:700;align-items:center;justify-content:center}#appendix .jl .go{color:var(--green);margin-left:auto}

header{background:#1e3932!important;border-bottom:0!important;color:#fff}
header .bar{max-width:none!important}
header a.brand{color:#fff!important}
header a.brand svg{background:#f6efe2;border-radius:50%}
header .bar button{color:#fff!important;background:transparent!important;border:1px solid rgba(255,255,255,.35)!important}
header .bar button:hover{background:rgba(255,255,255,.12)!important}
.hspacer{flex:1 1 auto}
#menuBtn{display:none;font-size:18px;padding:4px 10px}
#side{position:fixed;left:0;bottom:0;width:224px;overflow:auto;padding:12px 10px 24px;background:color-mix(in srgb,var(--ink) 4%,var(--bg));border-right:1px solid var(--line);z-index:4}
#side .grp{font-size:12px;color:var(--muted);margin:16px 10px 4px;letter-spacing:.04em}
#side a{display:flex;gap:10px;align-items:baseline;padding:8px 10px;border-radius:8px;text-decoration:none;color:var(--ink);font-size:15px}
#side a .n{color:var(--muted);font-size:12px;font-variant-numeric:tabular-nums;min-width:18px}
#side a:hover{background:color-mix(in srgb,var(--green) 8%,transparent)}
#side a.on{background:color-mix(in srgb,var(--green) 15%,transparent);color:var(--green);font-weight:700}
#app,#foot{margin-left:224px!important;padding-left:24px;padding-right:24px}
.page[hidden]{display:none!important}
.crumb{font-size:13px;color:var(--muted);margin:22px 0 4px}
h1.ph{font-size:clamp(24px,3.2vw,32px);line-height:1.3;margin:0 0 8px}
.srcleg{font-size:13px;color:var(--muted);display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;margin:4px 0 18px;padding:8px 12px;border:1px dashed var(--line);border-radius:10px}
.srcleg a{color:var(--muted)}
.src{display:inline-flex;align-items:center;gap:5px;font-size:12px;line-height:1.2;padding:2px 8px 2px 2px;border-radius:999px;border:1px solid var(--line);text-decoration:none!important;color:var(--muted)!important;margin:0 2px 0 4px;vertical-align:1px;white-space:nowrap;background:var(--card)}
.src b{display:inline-grid;place-items:center;width:17px;height:17px;border-radius:50%;color:#fff;font-size:10px;font-weight:700}
.src.sA b{background:#00704a}.src.sB b{background:#547da5}.src.sC b{background:#a65b0a}
.src:hover{color:var(--ink)!important;border-color:var(--muted)}
.qlabel{font-size:13px;color:var(--muted);margin:14px 0 2px}
.coreq{font-size:clamp(20px,2.6vw,26px);margin:0 0 10px}
.pnav{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:8px}
.pnav a{display:block;padding:14px 16px;border:1px solid var(--line);border-radius:12px;background:var(--card);text-decoration:none;color:var(--ink)}
.pnav a b{display:block;font-size:16px;margin-bottom:4px}.pnav a span{font-size:13px;color:var(--muted)}
.pnav a:hover{border-color:var(--green)}
.gate{margin:10px 0;padding:12px 14px;border:1px solid var(--line);border-radius:10px;background:var(--card)}.gate label{display:block;font-weight:600;margin-bottom:8px}.gate div{display:flex;gap:8px;flex-wrap:wrap}.gate input{flex:1;min-width:160px;padding:8px 10px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--ink);font:inherit}.gate button{padding:8px 16px;border-radius:8px;border:0;background:var(--green);color:#fff;font-weight:600;cursor:pointer}.nextp{display:flex;flex-wrap:wrap;gap:10px;justify-content:space-between;margin:28px 0 8px}.nextp a:not(.prevp){margin-left:auto}.nextp a.prevp{font-weight:500;color:var(--muted)}
.nextp a{padding:10px 16px;border-radius:10px;border:1px solid var(--line);background:var(--card);text-decoration:none;font-weight:600}
header .bar button{white-space:nowrap}
@media(max-width:480px){header .bar{gap:6px!important;padding-left:10px;padding-right:10px}header .bar button{padding:5px 8px!important;font-size:13px}#audioBtn .zh,#audioBtn .en{display:none!important}}
@media(max-width:900px){#menuBtn{display:inline-block}#side{transform:translateX(-102%);transition:transform .2s;width:260px;box-shadow:4px 0 16px rgba(0,0,0,.15)}#side.open{transform:none}#app,#foot{margin-left:0!important;padding-left:16px;padding-right:16px}.pnav{grid-template-columns:minmax(0,1fr)}}
.rt{border-collapse:collapse;width:100%;font-size:14px;table-layout:fixed}.rt th,.rt td{padding:9px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top;word-break:break-word}.rt thead th{font-size:15px}.rt tbody th{width:15%;color:var(--muted);font-weight:600;font-size:13px}.rt .me{background:color-mix(in srgb,var(--green) 8%,transparent)}.rt thead th.me{color:var(--green)}
.rt .cite,.rcard .cite{display:block;margin-top:4px}.rt .src,.rcard .src{margin:2px 0;white-space:normal;max-width:100%}
.sd{display:grid;grid-template-columns:1fr 1fr;gap:12px}.sdc{border:1px solid var(--line);border-radius:12px;padding:12px 14px;background:var(--card)}.sdc h3{margin:0}.sdc.dem{border-top:4px solid var(--blue)}.sdc.sup{border-top:4px solid var(--green)}.sdc ul{margin:6px 0;padding-left:18px}.sdc li{margin:4px 0}
.bridge{max-width:720px}.br{display:grid;grid-template-columns:7.5em 1fr 3em minmax(0,1.4fr);gap:8px;align-items:center;margin:6px 0}.bt{background:var(--line);border-radius:6px;height:14px;overflow:hidden}.bt i{display:block;height:100%;border-radius:6px}.bt i.up{background:var(--green)}.bt i.dn{background:var(--red)}.bt i.mu{background:var(--muted)}b.up{color:var(--green)}b.dn{color:var(--red)}b.mu{color:var(--muted)}
@media(max-width:640px){.sd{grid-template-columns:1fr}.br{grid-template-columns:6.5em 1fr 3em}.br .small{grid-column:1/-1;margin-top:-4px}}
details.srcleg{display:block;padding:0;font-size:13px}details.srcleg summary{display:flex;flex-wrap:nowrap;align-items:center;gap:8px;padding:8px 12px;cursor:pointer;list-style:none;white-space:nowrap}details.srcleg summary::-webkit-details-marker{display:none}.srcleg .src{margin:0}.srcleg .how{margin-left:auto;text-decoration:underline}.srcleg .how:after{content:' ▾'}.srcleg[open] .how:after{content:' ▴'}.srcleg ul{margin:0;padding:4px 14px 12px 30px}.srcleg li{margin:3px 0}@media(max-width:420px){details.srcleg summary{gap:5px;padding:8px}.srcleg .src{font-size:11px;padding-right:6px}.srcleg summary>span:first-child{display:none}}
button.src.gb{cursor:pointer;font:inherit;font-size:12px;font-weight:700;min-height:0;padding:0 7px 0 0;height:19px;gap:4px}#srcpop{position:fixed;z-index:60;display:flex;flex-direction:column;gap:6px;padding:10px;background:var(--card);border:1px solid var(--line);border-radius:12px;box-shadow:0 6px 24px rgba(0,0,0,.18);max-width:min(320px,calc(100vw - 12px))}#srcpop[hidden]{display:none}#srcpop .src{margin:0;white-space:normal}
.hook{font-size:clamp(20px,2.8vw,28px);font-weight:800;line-height:1.35;margin:14px 0 10px}.hook b{color:var(--green)}.hook span span{display:inline}.hook>span:last-child{display:block;font-size:15px;font-weight:600;color:var(--muted)}
.kn2{display:grid;grid-template-columns:1fr 1fr;gap:12px}.kc{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.15fr);gap:8px;align-items:center;border:1px solid var(--line);border-top:4px solid var(--muted);border-radius:14px;padding:14px;background:var(--card)}.kc.up{border-top-color:var(--green)}.kc.warn{border-top-color:#d68910}.kc b.cu{display:block;font-size:clamp(26px,3.6vw,38px);line-height:1.15;font-weight:900;color:var(--green);font-variant-numeric:tabular-nums}.kc.warn b.cu{color:#b9770e}.kd{font-size:13px;font-weight:600}.sp{width:100%;height:auto}.st{font-size:13px;font-weight:700;fill:var(--muted)}.st.on{fill:var(--ink)}.sy{font-size:12px;fill:var(--muted)}@media(max-width:700px){.kn2{grid-template-columns:minmax(0,1fr)}}
@media(prefers-reduced-motion:no-preference){.wait .gbar{transform:scaleY(0)}.wait.go .gbar{transform:none;animation:gy .8s backwards cubic-bezier(.2,.8,.2,1)}.wait .gln{stroke-dasharray:1;stroke-dashoffset:1}.wait.go .gln{stroke-dashoffset:0;transition:stroke-dashoffset 1.1s}.wait .gw{transform:scaleX(0)}.wait.go .gw{transform:none;transition:transform .9s}}@keyframes gy{from{transform:scaleY(0)}}
.pv{font-size:17px;font-weight:800}.pb{display:block;height:10px;border-radius:6px;background:var(--line);margin-top:7px;overflow:hidden}.pb i{display:block;height:100%;border-radius:6px;background:#547da5;transform-origin:left}.me .pb i{background:var(--green)}.dots4{display:inline-flex;gap:4px;vertical-align:middle}.dots4 i{width:15px;height:15px;border-radius:50%;border:2px solid #547da5;box-sizing:border-box}.dots4 i.on{background:#547da5}.me .dots4 i{border-color:var(--green)}.me .dots4 i.on{background:var(--green)}.rt td.me,.rt th.me{background:color-mix(in srgb,var(--green) 8%,var(--card))}
.bi{margin-right:5px}.bmc .cell{transition:transform .18s,box-shadow .18s,opacity .18s}.bmc .kp,.bmc .ka,.bmc .kr,.bmc .co{background:color-mix(in srgb,#c79a4b 13%,var(--card))}.bmc .cr,.bmc .ch,.bmc .cs,.bmc .rs,.bmc .cs.aud{background:color-mix(in srgb,var(--green) 10%,var(--card))}.bmc .cs.aud{border:1px solid var(--line)}.bmc .vp{background:#1e3932;color:#fff;border-color:#1e3932}.bmc .vp .small,.bmc .vp .keypt{color:#e6efe9}.bmc .cell:hover{transform:translateY(-3px);box-shadow:0 8px 20px rgba(0,0,0,.16)}.bmc .cell.rel{box-shadow:0 0 0 3px #d9a441}.bmc .cell.far{opacity:.5}@media(prefers-reduced-motion:reduce){.bmc .cell{transition:none}.bmc .cell:hover{transform:none}}
#prOnly{display:none}@media print{body.pl>*:not(#prOnly){display:none!important}body.pl{background:#fff!important}body.pl #prOnly{display:block;font:12pt/1.5 system-ui,sans-serif}#prOnly *{color:#000!important;background:transparent!important;box-shadow:none!important}#prOnly a{color:#0645ad!important}#prOnly .badge,#prOnly .lt{border:1px solid #888!important}}.expbar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0}.expbar button{border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:999px;padding:6px 14px;font:inherit;font-size:14px;cursor:pointer}.expbar button:hover{border-color:var(--green)}
#run{border:2px solid var(--green);background:color-mix(in srgb,var(--green) 7%,var(--card))}.runbox{display:flex;gap:18px;align-items:center;justify-content:space-between;flex-wrap:wrap}.runbox>div{flex:1 1 260px}.runt{font-size:20px;font-weight:800;margin:0 0 4px}#run .livebtn{font-size:19px;font-weight:800;padding:14px 28px;border-radius:999px;background:var(--green);color:#fff;border:0;cursor:pointer;box-shadow:0 4px 14px rgba(0,112,74,.3)}#run .livebtn:disabled{opacity:.6}.two{display:flex;flex-wrap:wrap;gap:4px 24px;margin-bottom:0}.two b{color:var(--green)}
.fb{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:8px 0 12px}.fb>div{border:1px solid var(--line);border-top:4px solid var(--green);border-radius:12px;padding:12px;background:var(--card)}.fb b{font-size:17px}.fb p{margin:4px 0 8px;font-size:14px}@media(max-width:900px){.fb{grid-template-columns:1fr 1fr}}@media(max-width:480px){.fb{grid-template-columns:minmax(0,1fr)}}
a.src.dot{padding:0;gap:0;width:18px;height:18px;justify-content:center;margin:0 1px 0 3px}a.src.dot b{margin:0}a.src.dot .sl{display:none}.sig a.src.dot,#sd a.src.dot,#kpi a.src.dot{width:auto;padding:2px 8px 2px 2px;gap:5px}.sig a.src.dot .sl,#sd a.src.dot .sl,#kpi a.src.dot .sl{display:inline}
#tipbox{position:fixed;z-index:999;max-width:280px;padding:6px 9px;border-radius:8px;background:#1e3932;color:#fff;font-size:12.5px;line-height:1.4;pointer-events:none;box-shadow:0 4px 14px rgba(0,0,0,.2)}
.knum{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}.knum>div{border:1px solid var(--line);border-radius:12px;padding:10px 12px;background:var(--card)}.knum b{font-size:24px}.knum .up{color:var(--green);font-weight:700}@media(max-width:640px){.knum{grid-template-columns:repeat(2,minmax(0,1fr))}}.wk{list-style:none;padding:0;margin:0}.wk li{padding:8px 0;border-bottom:1px solid var(--line)}
.xa{border:1px solid var(--line);border-radius:12px;padding:10px 14px;margin:10px 0}.xa summary{cursor:pointer}.xh{padding-left:0;list-style:none}.xh li{margin:6px 0}.xg{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}.xc{border:1px solid var(--line);border-radius:10px;padding:10px}.xc .badge{margin:6px 4px 0 0}.xi{border-left:3px solid var(--gold);padding-left:10px}.ava{width:64px;height:64px;border-radius:50%;object-fit:cover;display:grid;place-items:center;background:var(--green);color:#fff;font-size:26px;font-weight:800;margin-bottom:8px}.member video,.member iframe,.ytb{width:100%;aspect-ratio:1;border:0;border-radius:10px;margin-top:8px;object-fit:cover;display:block}.ytb{background:var(--green) center/cover;cursor:pointer;padding:0}.ytb span{display:inline-grid;place-items:center;width:56px;height:56px;border-radius:50%;background:rgba(0,0,0,.6);color:#fff;font-size:22px}.gtool{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:12px}.gtool input{padding:8px 12px;border:1px solid var(--line);border-radius:10px;background:var(--card);color:inherit;font:inherit}.gf{border-left:3px solid var(--green);padding-left:8px}@media(max-width:640px){.xg{grid-template-columns:1fr}}
.qr h4{margin:10px 0 6px}.qi{border:1px solid var(--line);border-left:3px solid var(--green);border-radius:10px;padding:10px 12px;margin:8px 0}.qi dl{display:grid;grid-template-columns:120px 1fr;gap:4px 10px;margin:6px 0 0}.qi dt{font-size:13px;color:var(--muted)}.qi dd{margin:0}@media(max-width:640px){.qi dl{grid-template-columns:1fr}}.es{display:grid;grid-template-columns:110px 1fr;gap:10px 14px;margin:0}.es dt{font-weight:700;color:var(--green)}.es dd{margin:0}.es ol{margin:0;padding-left:20px}.k3{grid-template-columns:repeat(3,minmax(0,1fr))}.rlist{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:8px;margin-bottom:12px}.rlist button{display:flex;flex-direction:column;align-items:flex-start;gap:2px;text-align:left;padding:10px 12px;border:1px solid var(--line);border-radius:10px;background:var(--card);color:inherit;font:inherit;cursor:pointer}.rlist button[aria-pressed=true]{border-color:var(--green);box-shadow:inset 3px 0 0 var(--green)}.wkc{border:1px solid var(--line);border-left:4px solid var(--green);border-radius:12px;padding:12px 16px;margin:12px 0}.wkc h3{margin:0 0 6px}.wkc .rlist{margin-top:10px}.jt{list-style:none;padding:0;margin:0}.jt .jl{grid-column:3;color:var(--green);font-size:13px;font-weight:600}.jt li{display:grid;grid-template-columns:56px 170px 1fr;gap:10px;padding:8px 0;border-bottom:1px solid var(--line)}@media(max-width:640px){.es{grid-template-columns:1fr;gap:4px}.es dd{margin-bottom:8px}.k3{grid-template-columns:1fr}.jt li{grid-template-columns:52px 1fr}.jt li>span:not(.small){grid-column:2}}
.rt-cards{display:none}.rcard{border:1px solid var(--line);border-radius:12px;padding:12px;background:var(--card);margin-bottom:10px}.rcard.me{border-color:var(--green)}.rcard h4{margin:0 0 6px}.rcard dl{margin:0}.rcard dt{font-size:12px;color:var(--muted);margin-top:6px}.rcard dd{margin:0;font-size:14px}
@media(max-width:760px){.rt-wide{display:none}.rt-cards{display:block}}
.pos{display:grid;grid-template-columns:minmax(0,1.6fr) minmax(0,1fr);gap:14px;align-items:start}.posmap{position:relative;height:360px;border:1px solid var(--line);border-radius:12px;padding:8px;background:var(--card)}.poscard{border:1px solid var(--line);border-left:4px solid var(--green);border-radius:12px;padding:12px 14px;background:var(--card)}.poscard h4{margin:6px 0 2px;font-size:18px}.poscard .quad{color:var(--green);font-weight:700;margin:0 0 6px}
@media(max-width:760px){.pos{grid-template-columns:minmax(0,1fr)}.posmap{height:300px}}
.qwrap{position:relative;height:260px;max-width:760px}
/*DARK_CSS*/
</style>
<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js" defer></script>
</head>
<body data-lang="en">
<a class="skip" href="#app">Skip to content</a>
<header><div class="bar"><button id="menuBtn" type="button" aria-label="Menu" aria-controls="side" aria-expanded="false">☰</button><a class="brand" href="#overview" onclick="if(location.hash==='#overview'||!location.hash){window.scrollTo({top:0,behavior:'instant'});return false}" aria-label="Overview"><svg viewBox="0 0 200 200" width="30" height="30" aria-hidden="true"><circle cx="86" cy="86" r="56" fill="#f6efe2" stroke="#1e3932" stroke-width="16"/><path d="M128 128l40 40" stroke="#1e3932" stroke-width="24" stroke-linecap="round"/><g transform="rotate(25 86 86)"><ellipse cx="86" cy="86" rx="26" ry="36" fill="#6b3f22"/><path d="M86 52c-9 11 9 20 0 34s9 22 0 34" fill="none" stroke="#f6efe2" stroke-width="6" stroke-linecap="round"/></g></svg>Daily Grind</a><span class="hspacer"></span><button id="audioBtn" type="button" aria-pressed="false">🔊 <span class="zh">語音導覽</span><span class="en">Audio guide</span></button><button id="langBtn" type="button">English</button><button id="themeBtn" type="button" aria-label="Toggle light/dark mode"><span lang="zh-Hant" aria-hidden="true">◐</span></button></div></header>
<aside id="side" aria-label="Pages"></aside><main id="app"></main><footer id="foot"></footer>
<script id="payload" type="application/json">__DATA__</script>
<script>
const D=JSON.parse(document.getElementById('payload').textContent),S=D.sec,R=D.rscs||{},P=D.perf||{};
/*W12_HELPERS*/
const EV=D.ev;
const DOCN={'10K-FY2026':['年報 FY2026','Annual report FY2026'],N2:['財報新聞稿 Q4 FY2026','Results release Q4 FY2026'],N3:['財報新聞稿 Q4 FY2025','Results release Q4 FY2025'],'S8K-20260729':['財報新聞稿 Q3 FY2026','Results release Q3 FY2026']};
const DNAME=t=>{let m=t.match(/FY(\d{4}) Form 10-K/);if(m)return['年報 FY'+m[1],'Annual report FY'+m[1]];m=t.match(/Q(\d)\s*(?:&|and)?\s*(?:Full )?(?:Fiscal Year |FY)(\d{4}).*results/i)||t.match(/Q(\d) FY(\d{4}) results/i);if(m)return['財報新聞稿 Q'+m[1]+' FY'+m[2],'Results release Q'+m[1]+' FY'+m[2]];return[t,t]};
const TIERN={A:['A 官方','A official'],B:['B 媒體／對手','B media / rival'],C:['C 其他','C other']};
const TIER=u=>/sec\.gov\/Archives\/edgar\/data\/0*829224\/|starbucks\.com/i.test(u)?'A':/sec\.gov|reuters|apnews|bloomberg|wsj\.com|cnbc|nytimes|restaurantdive|yahoo|finviz|businesswire|prnewswire|globenewswire|mcdonalds\.com|inspirebrands|rbi\.com|dutchbros|timhortons|ft\.com/i.test(u)?'B':'C';
const TN={A:['官方','Official'],B:['媒體／對手','Media / rival'],C:['其他網站，僅供參考','Other site, reference only']};
const chip=(t,url,zh,en,tip)=>`<a class="src dot s${t}" href="${esc(/^https?:/i.test(url||'')?url:'#')}" target="_blank" rel="noopener" data-zh="${esc(`${t}｜${TN[t][0]}：${PZ(zh)}`)}" data-en="${esc(`${t} | ${TN[t][1]}: ${PE(en)}`)}" aria-label="${esc(`Source ${t}: ${en}`)}"><b>${t}</b><span class="sl">${L(zh,en)}</span></a>`;
const cite=(ids=[],urls=[])=>{const seen=new Set(),a=[];(ids||[]).forEach(i=>{const e=EV[i];const dk=e&&(e.doc||e.url);if(!e||seen.has(dk))return;seen.add(dk);const n=DOCN[e.doc]||DNAME(e.title);a.push(chip(TIER(e.url),e.url,n[0],n[1],i+' · '+e.title+' — '+e.text))});(urls||[]).forEach(u=>{const t=TIER(u.url);a.push(chip(t,u.url,u.label,u.label,u.label))});const by={};a.forEach(x=>{const t=x.match(/src dot s([ABC])/)[1];(by[t]=by[t]||[]).push(x)});return `<span class="cite">${['A','B','C'].filter(t=>by[t]).map(t=>by[t].length===1?by[t][0]:`<span class="srcg"><button type="button" class="src gb s${t}" aria-haspopup="true" aria-label="${by[t].length} sources, grade ${t}"><b>${t}</b>${by[t].length}</button><span class="gl" hidden>${by[t].join('')}</span></span>`).join('')}</span>`};
const LEG=`<details class="srcleg"><summary><span>${L('來源','Sources')}</span><span class="src sA"><b>A</b>${L('官方','official')}</span><span class="src sB"><b>B</b>${L('媒體／對手','media / rival')}</span><span class="src sC"><b>C</b>${L('其他','other')}</span><span class="how">${L('說明','More')}</span></summary><ul><li><b>A</b> ${L('星巴克財報、SEC 申報、政府資料','Starbucks filings, SEC, government')}</li><li><b>B</b> ${L('主流媒體、研究報告、對手自己的資料','major media, research, rivals’ own materials')}</li><li><b>C</b> ${L('其他網站，僅供參考','other sites, for reference only')}</li><li>${L('滑過或點一下標籤看文件名，再點開原文。標籤旁有數字，代表有幾份文件；沒有標籤是團隊整理。','Hover or tap a label for the document name, then open it. A number next to a label is the count of documents; no label means a team summary.')} <a href="#tiers">${L('怎麼分級？→','How are they graded? →')}</a></li></ul></details>`;
const TYPE={fact:['事實','Fact','ok'],inference:['推論','Inference','ai'],calc:['計算','Calculation','next']};
const BL={key_partners:['關鍵合作夥伴','Key Partners'],key_activities:['關鍵活動','Key Activities'],key_resources:['關鍵資源','Key Resources'],value_propositions:['價值主張','Value Propositions'],customer_relationships:['顧客關係','Customer Relationships'],channels:['通路','Channels'],customer_segments:['目標客群','Customer Segments'],cost_structure:['成本結構','Cost Structure'],revenue_streams:['收入來源','Revenue Streams']};
const pt=p=>{const ty=TYPE[p.t]||TYPE.fact;return `<div class="pt ${esc(p.t)}"><span class="badge ${ty[2]}">${L(ty[0],ty[1])}</span> ${L(p.zh,p.en)}${cite(p.ev,p.url)}${(p.bmc||[]).length?`<div class="tags">${p.bmc.map(b=>`<span class="badge">BMC: ${L(...BL[b])}</span>`).join('')}</div>`:''}</div>`};
const TAKE={
audience:['10-K 沒定義客群；重點是第三空間與會員','No defined segments in the 10-K; focus is the third place and loyalty'],
bmc:['點任一格，看它連到哪些分析和證據','Tap any block to see its analysis and evidence'],
pestel:['北美來客數回升：+3.6%（FY2026 全年）','North America transactions are back: +3.6% (FY2026 full year)'],
chain:['最大成本是門市營運：占北美營收 51.5%','Biggest cost is store operations: 51.5% of North America revenue'],
kpi:['北美營業利益率 19.8% → 12.0%（FY2024→FY2026）','North America operating margin 19.8% → 12.0% (FY2024→FY2026)'],
bi:['營收在長，但費用率升、利益率降','Revenue grows, but cost ratio rises and margin falls'],
insight:['用短期利益率，換回服務和顧客','Trading short-term margin for service and customers'],
today:['每天早上自動更新北美新聞（AI 產出）','North America news, updated every morning (AI output)'],
trends:['媒體熱度在改革初期最高，之後下降','Media attention peaked early in the plan, then fell'],
timeline:['先換高層，再關店重組（SEC 8-K）','Leadership first, then store closures (SEC 8-K)'],
agent:['抓資料 → AI 起草 → 程式檢查 → 自動發布（季度財務數字由維護者登錄）','Collect → AI draft → code check → auto-publish (quarterly financial figures entered by the maintainer)'],
team:['第 1 組・五人分工','Group 1 · five members'],
glossary:['看不懂的詞都在這','Every term explained']};
const KEY={
audience:[['10-K 沒有定義人口統計區隔','The 10-K defines no demographic segments'],['Rewards 會員是成長主力','Rewards members drive growth'],['重點：第三空間體驗','Focus: the third-place experience']],
pestel:[['北美同店銷售 +6.6%（FY2026 全年）','North America comparable sales +6.6% (FY2026 full year)'],['來客 +3.6%、客單價 +3.0%','Transactions +3.6%, ticket +3.0%'],['6 個面向，各附證據','Six factors, each with evidence']],
chain:[['門市營運 51.5%（占北美營收）','Store operations 51.5% of North America revenue'],['產品與配送 28.7%','Product & distribution 28.7%'],['自營門市 11,018 → 10,902 家','Company stores 11,018 → 10,902']],
bi:[['營收 FY2023→FY2026 +5.4%','Revenue FY2023→FY2026 +5.4%'],['毛利率穩定約 68%','Gross margin steady at ~68%'],['營業費用率 53.1% → 58.8%','Operating expense ratio 53.1% → 58.8%']],
trends:[['媒體熱度：改革初期最高','Media attention peaked early'],['8-K：先換高層，再關店重組','8-K: leadership first, then closures'],['員工與工會：持續的壓力','Labor and unions: ongoing pressure']],
timeline:[['紅＝關店重組・紫＝高層・綠＝財報','Red = closures · purple = leaders · green = results'],['可依季度、主題篩選','Filter by quarter and topic'],['每則新聞都附原始連結','Every headline links to its source']],
agent:[['每天執行一次，排定 07:17；失敗會補跑最多 3 次','Runs once a day, scheduled 07:17 Taiwan time; up to 3 backups if it fails'],['AI 只根據抓到的證據起草','AI drafts only from collected evidence'],['紅燈要有 A 級來源或 2 個獨立來源（C 級不算），否則降為黃燈','Red needs an A-grade source or 2 independent sources (C does not count), else it drops to yellow']]};
const NUMS={
pestel:[['+6.6%','北美同店銷售（FY2026 全年）','North America comparable sales (FY2026 full year)','up'],['+3.6%','來客數','Transactions','up'],['+3.0%','客單價','Average ticket','up']],
chain:[['51.5%','門市營運費用占北美營收','Store opex share of North America revenue','warn'],['28.7%','產品與配送','Product & distribution',''],['11,018 → 10,902','自營門市家數','Company-operated stores','down']],
bi:[['+5.4%','營收 FY2023→FY2026','Revenue FY2023→FY2026','up'],['~68%','毛利率（穩定）','Gross margin (steady)',''],['53.1% → 58.8%','營業費用率','Operating expense ratio','warn']]};
const OPEN={has:()=>true};
const NAV=[],AQTAG={};const sec=(id,zh,en,body,lead)=>{NAV.push([id,zh,en]);return `<section id="${id}" data-say-zh="${esc(lead?.zh||'')}" data-say-en="${esc(lead?.en||'')}"><h2>${L(zh,en)}<button class="listen" type="button" data-say="${id}" aria-label="Listen">🔊</button></h2>${TAKE[id]?`<p class="take">${L(...TAKE[id])}</p>`:''}${NUMS[id]?`<div class="nums">${NUMS[id].map(([v,z,e,c])=>`<div class="nt ${c}"><b class="cu" data-v="${esc(v)}">${esc(v)}</b><span>${c==='up'?'▲ ':c==='down'?'▼ ':c==='warn'?'⚠ ':''}${L(z,e)}</span></div>`).join('')}</div>`:''}${KEY[id]&&!NUMS[id]?`<ul class="keys">${KEY[id].map(k=>`<li>${L(...k)}</li>`).join('')}</ul>`:''}${OPEN.has(id)?body:`<details class="more"><summary>${L('看細節','Details')}</summary>${body}</details>`}</section>`};
const ALL=[];S.pestel.factors.forEach(f=>f.points.forEach(p=>ALL.push({...p,from:[`PESTEL ${f.zh}`,`PESTEL ${f.en}`]})));
[['audience','目標客群','Target audience'],['value_chain','價值鏈','Value chain'],['competition','競爭','Competition'],['insight','洞察','Insight']].forEach(([k,zh,en])=>S[k].points.forEach(p=>ALL.push({...p,from:[zh,en]})));
[...S.focus.right,...S.focus.left].forEach(p=>ALL.push({...p,from:['改革焦點','Plan focus']}));
let out='';
// ---------- hero ----------
const margin=[19.8,11.5,12.0];
out+=`<div class="hero"><div class="muted">${L('BNA 第 1 組 Daily Grind · 星巴克北美','BNA Group 1 Daily Grind · Starbucks North America')}</div><p>${L('Daily Grind 是一個 AI Agent：每天讀北美星巴克的新聞、對照財報，整理成看得懂的商業分析。每個數字旁邊都標出來源。','Daily Grind is an AI agent that reads Starbucks North America news and filings every day and turns them into plain business analysis. Every number shows its source.')}</p><p class="hook">${L('顧客回來了，利潤卻沒跟上。','Customers came back. Profit did not keep up.')} <b>${L('為什麼？','Why?')}</b><span>${L('花 2 分鐘看影片，找到答案 ↓','Watch the 2-minute video to find out ↓')}</span></p><figure class="vid"><video controls preload="none" playsinline poster="media/intro_poster.jpg" aria-label="Daily Grind 2-minute intro"><source src="media/intro.mp4" type="video/mp4"></video><figcaption class="small">▶ ${L('2 分鐘看懂這個 Agent（英文旁白・中英字幕）','This agent in 2 minutes (English narration, EN/中文 subtitles)')}</figcaption></figure><p class="small"><a href="#keynum">${L('跳過影片，直接看 ↓','Skip the video ↓')}</a></p>
<p class="qlabel">${L('本站要回答的問題','The question this site answers')}</p><h2 class="coreq">${L('北美星巴克現在的經營狀況如何？','How is Starbucks North America doing right now?')}</h2>
<div class="sig" aria-label="兩個訊號 Two signals"><div class="ok"><div class="q">${L('① 顧客回來了嗎？','① Are customers back?')}</div><div class="a">✅ ${L('回來了','Yes')}</div><div class="small">${L('北美來客數 −4%（FY2025）→ +3.6%（FY2026 全年）','North America transactions −4% (FY2025) → +3.6% (FY2026 full year)')}${cite(['E070','E091'])} <a href="#pestel">→ ${L('看分析','See analysis')}</a></div></div><div class="no"><div class="q">${L('② 利潤回來了嗎？','② Is profit back?')}</div><div class="a">❌ ${L('還沒有','Not yet')}</div><div class="small">${L('北美營業利益率 19.8%（FY2024）→ 12.0%（FY2026）','North America operating margin 19.8% (FY2024) → 12.0% (FY2026)')}${cite(['E091'])} <a href="#kpi">→ ${L('看數字','See figures')}</a></div></div></div>
<p class="small">${L('資料期間的快照，不代表因果。答案變了，「每日 Agent」會先看到。','A snapshot of the data period, not cause and effect. If the answer changes, “Daily Agent” shows it first.')}</p>

</div><!--BMC-->`;
// ---------- audience ----------
const A=S.audience,pe=A.persona;
// ---------- AQ (analysis questions) ----------
const AQ=D.aq||{items:[]};AQTAG.pestel='AQ1';AQTAG.bmc='AQ2';AQTAG.trends='AQ4';
const AQT={AQ1:['👥','顧客需求','Customer demand'],AQ2:['🧩','商業模式','Business model'],AQ3:['💰','獲利邏輯','Profit logic'],AQ4:['🧭','未來方向','Where it is heading']};
out+=sec('aq','四個關鍵問題','Four key questions',`<div class="aqgrid">${AQ.items.map(a=>`<div class="aq"><span class="id">${AQT[a.id]?AQT[a.id][0]+' '+L(AQT[a.id][1],AQT[a.id][2]):''}</span><span class="q">${L(a.q_zh,a.q_en)}</span><span class="big">${a.big?esc(a.big):L(a.big_zh_text,a.big_en_text)}</span><span class="small">${L(a.big_zh,a.big_en)}</span><details class="ans"><summary>${L('完整回答','Full answer')}</summary>${L(a.a_zh,a.a_en)} ${cite(a.ev)}</details><a class="go" href="#${esc(a.link)}">→ ${L(a.go_zh,a.go_en)}</a></div>`).join('')}</div>`,{zh:'分析問題。核心問題是北美獲利回來了嗎？答案是顧客回來了，但獲利還沒有。'+AQ.items.map(a=>a.id+'，'+a.q_zh+a.a_zh).join(''),en:'Analysis questions. Core question: is North America profit back? Answer: customers are back, but profit is not yet. '+AQ.items.map(a=>a.id+'. '+a.q_en+' '+a.a_en).join(' ')});
out+=sec('audience','目標客群與人物誌','Target audience & persona',`<p>${L(A.summary.zh,A.summary.en)}</p>${A.points.map(pt).join('')}<div class="persona"><div class="avatar" aria-hidden="true">DL</div><div><h3>${L(pe.name.zh,pe.name.en)} <span class="badge ai">${L('推論・示意','Inference · illustrative')}</span></h3><ul>${pe.traits.map(t=>`<li>${L(t.zh,t.en)}${cite(t.ev)}</li>`).join('')}</ul><p class="small">${L(pe.note.zh,pe.note.en)}</p></div></div>`,{zh:'目標客群。'+A.summary.zh+' 示意人物：數位常客。'+pe.note.zh,en:'Target audience. '+A.summary.en+' Illustrative persona: the Digital Loyalist. '+pe.note.en});
// ---------- BMC ----------
const F=S.focus,BMCK=Object.keys(BL),area={key_partners:'kp',key_activities:'ka',key_resources:'kr',value_propositions:'vp',customer_relationships:'cr',channels:'ch',customer_segments:'cs',cost_structure:'co',revenue_streams:'rs'};
const LEFT=['key_partners','key_activities','key_resources','cost_structure'],RIGHT=['value_propositions','customer_relationships','channels','customer_segments','revenue_streams'];
const TMAP=D.tagmap||{};
const LIGHT0={key_resources:['red','🔴','重大事件','Major event','關店重組：自營門市 11,018 → 10,902','Closures: company stores 11,018 → 10,902'],key_activities:['yellow','🟡','特定變化','Specific change','服務模式與門市改造','Service model and store redesign'],cost_structure:['yellow','🟡','特定變化','Specific change','門市營運費用占自營門市營收 56.4%，和 FY2025 持平','Store opex 56.4% of company-operated revenue, flat vs FY2025'],value_propositions:['green','🟢','一般更新','General update','第三空間與服務重新強調','Third place and service re-emphasized'],customer_relationships:['green','🟢','一般更新','General update','Rewards 會員持續經營','Rewards loyalty continued'],revenue_streams:['green','🟢','一般更新','General update','北美營收回升','North America revenue recovering']};
const RXI=new RegExp(D.rx.inv,'i'),RXA=new RegExp(D.rx.abroad,'i'),RXH=new RegExp(D.rx.home,'i'),RXF=new RegExp(D.rx.foreign,'i'),keepNA=h=>!(RXI.test(h.title)||D.rx.sites.includes(h.domain)||RXF.test(h.domain||'')||(h.c&&!['United States','Canada'].includes(h.c))||(RXA.test(h.title)&&!RXH.test(h.title)));
const RED=Object.fromEntries(Object.entries(LIGHT0).filter(([k,v])=>v[0]==='red'));
const TIERH=h=>TIER(h.via?'https://'+h.domain+'/':h.url);const isRed=(p,H)=>{const hh=(p.headlines||[]).map(i=>H[i-1]).filter(h=>h&&TIERH(h)!=='C');return !!p.major&&(hh.some(h=>TIERH(h)==='A')||new Set(hh.map(h=>h.domain)).size>=2)};
const AUTO={};{const db=D.daily,hs=(db&&!db.stale?db.headlines:[]).filter(keepNA);hs.forEach(h=>new Set(h.tags.flatMap(t=>(TMAP[t]||[[]])[0])).forEach(b=>{(AUTO[b]=AUTO[b]||{n:0,y:0}).n++}));if(db&&!db.stale&&db.ai&&db.ai.stance!=='unrelated')db.ai.points.forEach(p=>{const ok=isRed(p,db.headlines);(p.bmc||[]).forEach(b=>{const o=(AUTO[b]=AUTO[b]||{n:0,y:0,r:null});o.y++;if(ok&&!o.r)o.r=p})})}
const LIGHT={};BMCK.forEach(k=>{if(RED[k])LIGHT[k]=RED[k];else if(AUTO[k]?.r)LIGHT[k]=['red','🔴','重大事件','Major event',AUTO[k].r.zh,AUTO[k].r.en];else if(AUTO[k]?.y)LIGHT[k]=['yellow','🟡','特定變化','Specific change','AI 判斷本週新聞牽動這一格','The AI found this week\u2019s news affects this block'];else if(AUTO[k]?.n)LIGHT[k]=['green','🟢','一般更新','General update',`本週 ${AUTO[k].n} 則相關新聞`,`${AUTO[k].n} related headlines this week`]});
const LDATE='2026-12-08';
const BIC={key_partners:'🤝',key_activities:'⚙️',key_resources:'🏬',value_propositions:'☕',customer_relationships:'💚',channels:'📱',customer_segments:'👥',cost_structure:'💸',revenue_streams:'💰'};
const BREL=Object.fromEntries(BMCK.map(k=>[k,BMCK.filter(x=>x!==k).map(x=>[x,ALL.filter(p=>(p.bmc||[]).includes(k)&&(p.bmc||[]).includes(x)).length]).filter(x=>x[1]).sort((a,b)=>b[1]-a[1]).slice(0,3).map(x=>x[0])]));
const bmcCells=BMCK.map(k=>{const key=D.bmc?.keys?.[k],n=ALL.filter(p=>(p.bmc||[]).includes(k)).length;return `<div class="cell ${area[k]}${k==='customer_segments'?' aud':''}" tabindex="0" role="button" data-block="${k}" aria-label="${esc(BL[k][1])}"><b><span class="bi">${BIC[k]}</span>${L(...BL[k])}${k==='customer_segments'?` <span class="badge ai">${L('團隊推論','Our inference')}</span>`:''}</b>${key?`<div class="keypt">${L(key.zh,key.en)}</div>`:''}<div class="small">${L(`${n} 則相關分析`,`${n} linked points`)}</div>${LIGHT[k]?`<span class="lt ${LIGHT[k][0]}" title="${esc(LIGHT[k][4])}">${LIGHT[k][1]} ${L(LIGHT[k][2],LIGHT[k][3])}</span>`:''}</div>`}).join('');
const bmcLegend=`<div class="lgd"><span>🟢 ${L('一般更新','General')}</span><span>🟡 ${L('特定變化','Specific change')}</span><span>🔴 ${L('重大事件','Major event')}</span><details class="note"><summary>${L('ⓘ 燈號怎麼來的','ⓘ How lights are set')}</summary><ul class="small"><li>${L('🟢 本週有相關新聞','🟢 Related news this week')}</li><li>${L('🟡 AI 判斷本週新聞牽動這一格','🟡 The AI found this week\u2019s news affects this block')}</li><li>${L('🔴 要有 A 級來源或 2 個獨立來源（C 級不算）','🔴 Needs an A-grade source or 2 independent sources (C does not count)')}</li><li>${L('全部由 Agent 自動標；沒有燈＝本週沒有相關消息，燈號不代表好壞。','All set by the Agent; no light = no related news. Lights show change, not good or bad.')}</li></ul></details></div>`;
const bmcHtml=sec('bmc','互動式商業模式圖（BMC）','Interactive Business Model Canvas',`${bmcLegend}<p class="small">${L(D.bmc?.scope?.zh||'',D.bmc?.scope?.en||'')} ${L('點一格看分析與證據。','Click a block for analysis and evidence.')}</p><div class="tabs" role="group" aria-label="focus side"><button type="button" data-side="all" aria-pressed="true">${L('全部','All')}</button><button type="button" data-side="left">${L('左側：效率／基礎設施','Left: efficiency / infrastructure')}</button><button type="button" data-side="right">${L('右側：顧客／價值','Right: customer / value')}</button></div><div class="bmc" id="bmcGrid">${bmcCells}</div><div id="bmcDetail" class="chart" aria-live="polite"><p class="muted">${L('← 選一格查看細節','← Select a block for details')}</p></div><h3 style="margin-top:16px">${L('改革焦點在哪一側？','Which side does the plan focus on?')}</h3>${(()=>{const sp=t=>{const i=t.search(/[：:]/);return i>0?[t.slice(0,i),t.slice(i+1).trim()]:[t,'']},z=sp(F.verdict.zh),e=sp(F.verdict.en);return `<p class="verdict"><b>${L(z[0],e[0])}</b></p><p class="small">${L(z[1],e[1])}${cite(F.verdict_ev,F.verdict_src)}</p>`})()}<div class="sides" style="--n:${Math.max(F.left.length,F.right.length)+2}"><div class="side"><h3>⚙️ ${L('左側：效率','Left: efficiency')}</h3><p class="small">${L('把門市跑得更省、更快','Run stores leaner and faster')}</p>${F.left.map(p=>pt({...p,bmc:[]})).join('')}</div><div class="side"><h3>❤️ ${L('右側：顧客','Right: customers')}</h3><p class="small">${L('讓顧客想回來','Give customers a reason to come back')}</p>${F.right.map(p=>pt({...p,bmc:[]})).join('')}</div></div>`,{zh:'商業模式圖。'+F.verdict.zh,en:'Business Model Canvas. '+F.verdict.en});
// ---------- PESTEL ----------
const pf=S.pestel.factors;
out+=sec('pestel','PESTEL 外部環境','PESTEL external environment',`<p>${L(S.pestel.intro.zh,S.pestel.intro.en)}</p><div class="tabs" role="tablist">${pf.map((f,i)=>`<button type="button" role="tab" aria-selected="${i===0}" data-tab="${i}">${esc(f.key)} · ${L(f.zh,f.en)}</button>`).join('')}</div>${pf.map((f,i)=>`<div class="tabpanel" data-panel="${i}" ${i?'hidden':''}><p class="keyline"><b>${L(f.summary.zh,f.summary.en)}</b></p>${f.points.map(pt).join('')}</div>`).join('')}`,{zh:'PESTEL 外部環境。'+pf.map(f=>f.zh+'：'+f.summary.zh).join(' '),en:'PESTEL. '+pf.map(f=>f.en+': '+f.summary.en).join(' ')});
// ---------- value chain & competition ----------
const V=S.value_chain,C=S.competition;
out+=sec('chain','價值鏈：錢花在哪一段？','Value chain: where does the money go?',`<p class="keyline"><b>${L(V.summary.zh,V.summary.en)}</b></p><ol class="chain">${V.chain.map((c,i)=>`<li class="${i===3?'big':''}">${i+1}. ${L(c.zh,c.en)}</li>`).join('')}</ol>${V.points.map(pt).join('')}`,{zh:'價值鏈。'+V.summary.zh,en:'Value chain. '+V.summary.en});
const RIV=[
{n:'Starbucks',me:1,sc:['想坐下來，或想喝客製化飲品','To sit down, or for a customized drink'],adv:['第三空間、客製化','Third place, customization'],adv_ev:['E083'],price:5.47,pz:['$5.47','$5.47'],purl:'https://starbucksmenuprice.us/',fmt:['座位多，可久坐','Lots of seating; stay as long as you like'],press:['（比較基準）','(baseline)'],sp:[1,1,1,1],d:['主打「第三空間」的門市氛圍、客製化飲品與會員體驗，用空間和品質撐起較高的價格。','Sells the third-place atmosphere, customized drinks and loyalty, using space and quality to support a higher price.']},
{n:"Dunkin\u2019",sc:['早晨通勤，順路買咖啡和早餐','Morning commute: coffee and breakfast on the way'],adv:['速度快、早餐組合','Speed, breakfast combos'],price:4.29,pz:['$4.29','$4.29'],purl:'https://www.dountsmenu.com/',fmt:['有座位，以外帶為主','Some seating, mostly takeout'],press:['搶早晨通勤客','Competes for morning commuters'],sp:[1,0,1,0],d:['以速度和早餐組合搶通勤客，門市以外帶為主。','Wins commuters with speed and breakfast combos; stores are mostly takeout.']},
{n:'Tim Hortons',sc:['日常平價咖啡配烘焙輕食','Everyday low-price coffee and baked goods'],adv:['平價、社區據點','Low prices, neighborhood stores'],price:4.4,pz:['約 $4.2–4.6','about $4.2–4.6'],purl:'https://alltimhortonsmenu.com/tim-hortons-usa-menu/',fmt:['社區型門市，有座位','Neighborhood stores with seating'],press:['在美國規模較小，壓力主要在加拿大','Small in the U.S.; the pressure is mainly in Canada'],sp:[1,1,1,0],d:['平價的社區咖啡店，有座位但不主打久坐；在加拿大是星巴克的主要對手。','A low-price neighborhood coffee shop with seating; Starbucks\u2019 main rival in Canada.']},
{n:'Dutch Bros',sc:['開車經過，買冰飲或能量飲','Drive-by iced or energy drinks'],adv:['熱情服務、冷飲選擇多','Friendly service, many cold drinks'],price:5.20,pz:['$5.20','$5.20'],purl:'https://dutch-bros-menu.com/',fmt:['純得來速小店，無座位','Drive-thru only, no seating'],press:['搶年輕冰飲客，展店快（單季新開 48 家）','Competes for young iced-drink buyers; opened 48 shops in one quarter'],pressRiv:0,sp:[0,0,0,0],d:['價格接近星巴克，但幾乎沒有座位，靠得來速、冷飲和服務成長，展店很快。','Priced close to Starbucks but with almost no seating; grows fast through drive-thru, cold drinks and service.']},
{n:'McCaf\u00e9',sc:['在麥當勞點餐時順便加購','An add-on while ordering at McDonald\u2019s'],adv:['價格低、據點多','Low prices, many locations'],price:4.39,pz:['$4.39','$4.39'],purl:'https://mcdomenuusa.com/menu/mccafe-coffees/',fmt:['速食店座位，翻桌快','Fast-food seating, quick turnover'],press:['搶價格敏感客','Competes for price-sensitive buyers'],sp:[1,0,1,0],d:['靠麥當勞的據點和低價，吸引只想買杯平價咖啡的人。','Uses McDonald\u2019s reach and low prices to win people who just want a cheap coffee.']}];
const SPN=[['有內用座位','Indoor seating'],['座位區是門市主體','Seating is the main space'],['免費 Wi-Fi 或插座','Free Wi-Fi or outlets'],['品牌主打久坐或社交','Brand promotes staying or socializing']];
const spc=r=>r.sp.reduce((a,b)=>a+b,0);
const QUAD=r=>{const hp=r.price>=5,hs=spc(r)>=3;return hp&&hs?['第三空間型','Third-place type']:!hp&&hs?['社區型','Neighborhood type']:!hp&&!hs?['快速低價型','Fast and cheap']:['得來速型','Drive-thru type']};
const pChip=r=>chip('C',r.purl,'價格參考','price reference',r.purl);
const ROWS=[['主要消費情境','Main use case',r=>L(...r.sc)],['核心優勢','Core strength',r=>L(...r.adv)+(r.adv_ev?cite(r.adv_ev):'')],['價格（美國中杯熱拿鐵）','Price (U.S. tall hot latte)',r=>`<span class="pv">${L(...r.pz)}</span>${pChip(r)}<span class="pb"><i class="gw" style="width:${(r.price/6*100).toFixed(0)}%"></i></span>`],['空間體驗（團隊預估）','Space experience (team estimate)',r=>`<span class="dots4" role="img" aria-label="${spc(r)} / 4">${[0,1,2,3].map(i=>`<i class="${i<spc(r)?'on':''}"></i>`).join('')}</span> <span class="small">${spc(r)}/4</span>`],['門市形態','Store format',r=>L(...r.fmt)],['對星巴克的壓力（推論）','Pressure on Starbucks (inference)',r=>L(...r.press)+(r.pressRiv!=null?cite([],C.rivals[r.pressRiv].url.slice(0,1)):'')]];
const rivTable=`<div class="rt-wide"><table class="rt"><thead><tr><th></th>${RIV.map(r=>`<th class="${r.me?'me':''}">${r.me?'★ ':''}${esc(r.n)}</th>`).join('')}</tr></thead><tbody>${ROWS.map(([z,e,f])=>`<tr><th>${L(z,e)}</th>${RIV.map(r=>`<td class="${r.me?'me':''}">${f(r)}</td>`).join('')}</tr>`).join('')}</tbody></table></div><div class="rt-cards">${RIV.map(r=>`<div class="rcard ${r.me?'me':''}"><h4>${r.me?'★ ':''}${esc(r.n)}</h4><dl>${ROWS.map(([z,e,f])=>`<dt>${L(z,e)}</dt><dd>${f(r)}</dd>`).join('')}</dl></div>`).join('')}</div>`;
const posBlock=`<div class="pos"><div class="posmap"><canvas id="posMap" role="img" aria-label="Positioning map: price vs space"></canvas><p id="posFallback" class="small" hidden></p></div><div id="posCard" class="poscard" aria-live="polite"></div></div><details class="ans"><summary>${L('位置怎麼判斷？','How is the position decided?')}</summary><p class="small">${L('橫軸是價格：美國中杯熱拿鐵，以 $5 為左右分界（價格來自非官方菜單網站，C 級，僅供參考）。縱軸是空間體驗：以典型門市為準，每符合一項加 1 分，3–4 分＝高空間，0–2 分＝低空間。','Horizontal: price of a U.S. tall hot latte, split at $5 (prices from unofficial menu sites, C grade, reference only). Vertical: space experience for a typical store, 1 point per item; 3–4 = high space, 0–2 = low space.')}</p><ol class="small">${SPN.map(s=>`<li>${L(...s)}</li>`).join('')}</ol><p class="small">${L('空間分數是團隊依門市形態的預估，屬於推論。','Space scores are the team\u2019s estimate from store formats, so they are inferences.')}</p></details>`;
const posCard=i=>{const r=RIV[i],q=QUAD(r);return `<span class="badge ai">${L('推論','Inference')}</span><h4>${esc(r.n)}</h4><p class="quad">${L(...q)}</p><p>${L(...r.d)}</p><p class="small"><b>${L('判斷依據','Basis')}</b></p><ul class="small"><li>${L('價格','Price')}${L('：',': ')}${L(...r.pz)}${pChip(r)}</li><li>${L('空間','Space')}${L('：',': ')}${spc(r)} / 4 ${L('分（預估）','(estimate)')}<br>${SPN.map((s,k)=>`${r.sp[k]?'✓':'✗'} ${L(...s)}`).join('　')}</li></ul>`};

out+=sec('comp','競爭者分析','Competitor analysis',`<h3>${L('一、五個品牌比一比','1. Five brands side by side')}</h3>${rivTable}<p class="small">${L('消費情境、核心優勢、門市形態是團隊依公開資訊整理，沒有引用單一資料。','Use case, core strength and store format are the team’s summary of public information, not cited data.')}</p><h3 style="margin-top:18px">${L('二、市場定位圖：點品牌看解讀','2. Positioning map: tap a brand')}</h3>${posBlock}<h3 style="margin-top:18px">${L('三、同店銷售比一比','3. Same-store sales side by side')}</h3><div style="overflow-x:auto"><table class="cmp"><thead><tr><th>${L('品牌','Brand')}</th><th>${L('同店銷售','Same-store sales')}</th><th>${L('期間','Period')}</th></tr></thead><tbody>${[['星巴克北美','Starbucks North America',7.9,'FY2026 Q4（2026/6/29–9/27）','Q4 FY2026 (Jun 29–Sep 27, 2026)',cite(['E063'])],['Dutch Bros','Dutch Bros',5.4,'2026 Q3（2026 年 7–9 月）','Q3 2026 (Jul–Sep 2026)',''],['Tim Hortons（加拿大＋美國）','Tim Hortons (Canada & U.S.)',1.5,'2026 Q3（2026 年 7–9 月）','Q3 2026 (Jul–Sep 2026)','']].map(([z,e,v,pz,pe,c],i)=>`<tr${i?'':' class="me"'}><td>${L(z,e)}${c}</td><td><span class="bar" style="width:${v*12}px"></span><b>+${v}%</b></td><td class="small">${L(pz,pe)}</td></tr>`).join('')}</tbody></table></div><details class="note"><summary>${L('ⓘ 比較說明','ⓘ About this comparison')}</summary><p class="small">${L('三家大致都是 2026 年 7–9 月的數字；各家「同店銷售」定義略有不同。Dunkin’ 未上市、McCafé 未單獨揭露，所以不列入。','All three cover roughly Jul–Sep 2026; each company defines same-store sales slightly differently. Dunkin’ is private and McCafé is not reported separately, so they are not listed.')}</p></details><div class="pt inference"><span class="badge">${L('推論','Inference')}</span> ${L('星巴克本季同店銷售成長，領先列出的對手；但 Dutch Bros 單季新開 48 家、快速展店。對手若用更低價搶客，星巴克可能要多做促銷，利潤更難回來。','Starbucks’ same-store sales grew faster than the listed rivals’ this quarter, but Dutch Bros opened 48 shops in one quarter. If rivals compete on lower prices, Starbucks may need more promotions, making profit harder to recover.')}${cite(['E065'])}<div class="tags"><span class="badge">BMC: ${L(...BL.cost_structure)}</span><span class="badge">BMC: ${L(...BL.customer_segments)}</span></div></div><h3 style="margin-top:18px">${L('四、競爭對手最新動態','4. Latest rival news')}</h3><div class="rivals">${C.rivals.map(r=>`<div class="rival"><h3>${esc(r.name)}</h3><div>${L(r.zh,r.en)}</div>${cite([],r.url)}</div>`).join('')}</div><details class="ans"><summary>${L('年報怎麼描述競爭','What the annual report says about competition')}</summary><p>${L(C.summary.zh,C.summary.en)}</p>${C.points.map(pt).join('')}</details>`,{zh:'競爭分析。'+C.summary.zh,en:'Competition. '+C.summary.en});
// ---------- financial performance + KPI ----------

const marginNA=years.map(y=>{const g=m=>D.na.find(x=>(x.metric||x['指標'])===m&&(x.period||x['期間'])===y);const rev=g('revenue'),op=g('operating_income');return rev&&op?Number(op.value||op['數值'])/Number(rev.value||rev['數值'])*100:null});
const IND={green:['綠｜一般更新','Green | routine update'],yellow:['黃｜特定變化','Yellow | specific change'],red:['紅｜重大事件','Red | major event']};
out+=sec('kpi','財務表現與 KPI 儀表板','Financial performance & KPI dashboard',`<p class="small">${L('燈號代表「更新類型」，不是表現好壞（依 PRD 定義）。數字來源：FY2026 10-K 附註 17。','Colors show the type of update, not good/bad performance (PRD definition). Source: FY2026 10-K Note 17.')}</p><div class="kpis">${S.kpis.map(k=>`<div class="kpi ${k.color}"><div class="small">${L(k.zh,k.en)} · ${esc(k.period)}</div><div class="v">${esc(k.value)}</div><span class="badge ${k.color}">${L(...IND[k.color])}</span><div class="small">${L(k.note.zh,k.note.en)}</div></div>`).join('')}</div><div class="chart-grid"><div class="chart"><h3>${L('北美營業利益率','North America operating margin')}</h3>${lineChart(marginNA,years,{event:{zh:'Back to Starbucks',en:'Back to Starbucks'},aria:'North America operating margin'})}<p class="chart-caption">${L('來源：FY2026 10-K 附註 17','Source: FY2026 10-K Note 17')}</p></div><div class="chart"><h3>${L('北美利益率變動拆解（FY25→FY26）','North America margin change by cost (FY25→FY26)')}</h3>${waterfall()}<p class="chart-caption">${L('依未四捨五入的比率計算，所以可能和卡片上的數字差 0.1。','Calculated from unrounded ratios, so it can differ from the cards by 0.1.')}</p></div></div>`,{zh:'財務表現。北美營業利益率從 FY2024 的 19.8% 降到 FY2025 的 11.5%，FY2026 回升到 12.0%。門市營運費用占北美營收升到 51.5%。',en:'Financial performance. North America operating margin fell from 19.8% in FY2024 to 11.5% in FY2025 and recovered to 12.0% in FY2026. Coffeehouse operating expenses rose to 51.5% of North America revenue.'});
// ---------- insight ----------
const I=S.insight;
// ---------- TP-BI: five-year financial KPIs + RS/CS ----------
const BI=D.bi||{rows:[]},by=BI.rows.map(r=>r.fy),bv=k=>BI.rows.map(r=>r[k]);
const jb=(ks)=>`<div class="bil">${ks.map(k=>`<span class="badge jump" data-jump="${k}">BMC: ${L(...BL[k])}</span>`).join('')}</div>`;
const toNews=(zh,en)=>`<p class="small">📰 ${L('對照新聞','News check')}${L('：',': ')}${L(zh,en)} <a href="#trends">→ ${L('新聞趨勢','News trends')}</a></p>`;
const revChart=bars(by,[{n:'Revenue',v:bv('revenue'),c:'var(--green)'}],{top:true,aria:'Company revenue FY2022-FY2026 (USD millions)'});
const mChart=lines(by,[{n:'Gross margin',v:bv('gross_margin'),c:'var(--green)'},{n:'Operating-expense ratio',v:bv('opex_ratio'),c:'var(--red)'},{n:'Operating margin',v:bv('op_margin'),c:'var(--blue)'},{n:'Labor cost / revenue',v:bv('labor_ratio'),c:'var(--purple)'}],'Margins FY2022-FY2026');
const MLEG={a:['毛利率（計算值）','Gross margin (calc.)','var(--green)'],b:['營業費用率','Operating-expense ratio','var(--red)'],c:['營業利益率','Operating margin','var(--blue)'],d:['人力成本占營收','Labor cost / revenue','var(--purple)']};
const RSs=(R.rs||[])[0],RSt=(R.rs||[])[2],CSn=(R.cs||[])[0],ry=R.years||[];
const pal=['var(--green)','var(--gold)','var(--blue)','var(--muted)','var(--purple)','var(--red)','var(--teal)'];
const shareChart=(t,aria)=>t?bars(ry,t.rows.map((r,i)=>({n:r.en,v:r.shares,c:pal[i%pal.length]})),{aria,max:100,fmt:v=>v.toFixed(0)+'%'}):'';
const leg=t=>t?`<div class="legend">${t.rows.map((r,i)=>`<span><i style="background:${pal[i%pal.length]}"></i>${L(r.zh,r.en)}</span>`).join('')}</div>`:'';
const naOM=(D.na||[]).filter(x=>x.metric==='operating_income').sort((a,b)=>a.period.localeCompare(b.period)),naRev=(D.na||[]).filter(x=>x.metric==='revenue');
const csRows=CSn?{...CSn,rows:[...CSn.rows,{zh:'營業利益',en:'Operating income',shares:ry.map(y=>{const o=naOM.find(x=>x.period===y),r=naRev.find(x=>x.period===y);return o&&r?Math.round(o.value/r.value*1000)/10:0})}]}:null;
const fmtM=v=>'$'+Math.round(v).toLocaleString()+'M';
const bg=BI.rows,bFirst=bg[0],bLast=bg[bg.length-1],r23=bg.find(r=>r.fy==='FY2023')||bFirst,grow5=bFirst&&bLast?((bLast.revenue/bFirst.revenue-1)*100).toFixed(1):'',grow23=r23&&bLast?((bLast.revenue/r23.revenue-1)*100).toFixed(1):'';
out+=sec('bi','TP-BI：五年財務趨勢與收入／成本結構','TP-BI: five-year financial trends, revenue & cost structure',`<p><b>${L(`營收 FY2023→FY2026 成長 ${grow23}%（FY2022 起 5 年為 ${grow5}%），毛利率穩定在約 68%，但營業費用率從 ${r23.opex_ratio}% 升到 ${bLast.opex_ratio}%，營業利益率從 ${r23.op_margin}% 降到 ${bLast.op_margin}%。獲利壓力來自門市與人力，不是產品成本。`,`Revenue grew ${grow23}% from FY2023 to FY2026 (${grow5}% over five years from FY2022) and gross margin held near 68%, but the operating-expense ratio rose from ${r23.opex_ratio}% to ${bLast.opex_ratio}% and operating margin fell from ${r23.op_margin}% to ${bLast.op_margin}%. The pressure comes from stores and labor, not product costs.`)}</b></p><details class="note"><summary>${L('ⓘ 資料來源與檢查','ⓘ Data source and checks')}</summary><p class="small">${L('全公司數字取自 SEC XBRL（每年都用最新一份 10-K），程式檢查：營收 − 營業費用 + 權益法投資收益 ＝ 營業利益，5 年誤差皆為 0。毛利率為我們的計算值（營收 − 產品與配送成本），星巴克未官方揭露。','Company-wide figures from SEC XBRL (latest 10-K for each year). Code check: revenue − operating expenses + equity-investee income = operating income, gap 0 for all five years. Gross margin is our calculation (revenue − product and distribution costs); Starbucks does not report it.')}</p></details>
<div class="chart-grid"><div class="chart"><h3>${L('① 營收與年增率（全公司）','① Revenue and growth (company)')}</h3>${revChart}<details class="note"><summary>${L('ⓘ 每年年增率','ⓘ Yearly growth')}</summary><p class="chart-caption">${bg.map(r=>`${r.fy} ${r.growth>0?'+':''}${Number(r.growth).toFixed(1)}%`).join(' · ')}</p></details><p class="small">${L('成長從 FY2023 的 +11.6% 放緩到 FY2024–FY2026 的 +0.6%～+2.8%。','Growth slowed from +11.6% in FY2023 to +0.6% to +2.8% in FY2024–FY2026.')}</p>${jb(['revenue_streams','customer_segments'])}${toNews('媒體熱度在 2024Q4 改革啟動時最高，正是成長放緩之後。','Media attention peaked in 2024Q4 when the turnaround started, right after growth slowed.')}</div>
<div class="chart"><h3>${L('② 毛利率、營業費用率與營業利益率','② Gross margin, operating-expense ratio, operating margin')}</h3>${mChart}<div class="legend">${Object.values(MLEG).map(([zh,en,c])=>`<span><i style="background:${c}"></i>${L(zh,en)}</span>`).join('')}</div><p class="small">${L(`毛利率幾乎不變；營業費用率在 FY2025 跳到 ${(bg.find(r=>r.fy==='FY2025')||{}).opex_ratio}%，人力成本占營收從 ${r23.labor_ratio}% 升到 ${bLast.labor_ratio}%。`,`Gross margin barely moved; the operating-expense ratio jumped to ${(bg.find(r=>r.fy==='FY2025')||{}).opex_ratio}% in FY2025, and labor cost rose from ${r23.labor_ratio}% to ${bLast.labor_ratio}% of revenue.`)}</p>${jb(['cost_structure','key_resources'])}${toNews('員工與工會新聞在 2025Q2 最多；8-K 關店與重組公告集中在 2025Q3 之後。','Workers & union headlines peaked in 2025Q2; SEC filings on closures and restructuring cluster after 2025Q3.')}</div>
<div class="chart"><h3>${L('③ 收入來源 RS：各部門占全公司營收','③ Revenue streams: segment share of revenue')}</h3>${shareChart(RSs,'Revenue by segment, % of total')}${leg(RSs)}<p class="small">${L(`北美占全公司營收 ${RSs?RSs.rows[0].shares.at(-1):''}%；北美營收中自營門市占 ${RSt?RSt.rows[0].shares.at(-1):''}%（FY2026）。收入高度依賴北美自營門市。`,`North America is ${RSs?RSs.rows[0].shares.at(-1):''}% of revenue, and company-operated stores are ${RSt?RSt.rows[0].shares.at(-1):''}% of North America revenue (FY2026). Revenue depends heavily on North American company-operated stores.`)}</p>${jb(['revenue_streams','channels','key_resources'])}${toNews('「財報與業績」與「產品與菜單」是標題最常見的主題。','"Earnings" and "Products & menu" are the most common headline topics.')}</div>
<div class="chart"><h3>${L('④ 成本結構 CS：北美各項成本占北美營收','④ Cost structure: North America costs as % of revenue')}</h3>${shareChart(csRows,'North America costs, % of revenue')}${leg(csRows)}<p class="small">${L('分母是整個北美營收（含授權門市）；商業模式頁只看自營門市，所以是 56.4%。門市營運費用從 46.2% 升到 51.5%，是營業利益率下降的主因；重組與減損 FY2025 占 2.4%、FY2026 占 1.7%。','The base is all North America revenue, including licensed stores; the business model page covers company-operated stores only, so it shows 56.4%. Store operating costs rose from 46.2% to 51.5% and explain most of the margin drop; restructuring and impairments were 2.4% in FY2025 and 1.7% in FY2026.')}</p>${jb(['cost_structure','key_activities'])}${toNews('8-K 時間軸上的紅點（關店／重組）對應重組費用出現的年度。','The red dots (closures / restructuring) on the 8-K timeline match the years with restructuring charges.')}</div></div>
<details><summary>${L('看 5 年數字表與來源','Show the five-year table and sources')}</summary><div style="overflow-x:auto"><table class="small fy"><thead><tr><th>FY</th><th>${L('營收','Revenue')}</th><th>${L('年增率','Growth')}</th><th>${L('毛利率','Gross margin')}</th><th>${L('營業費用率','Opex ratio')}</th><th>${L('人力成本率','Labor ratio')}</th><th>${L('營業利益率','Op. margin')}</th><th>10-K</th></tr></thead><tbody>${bg.map(r=>`<tr><td>${r.fy}</td>${[['營收','Revenue',fmtM(r.revenue)],['年增率','Growth',r.growth+'%'],['毛利率','Gross margin',r.gross_margin+'%'],['營業費用率','Opex ratio',r.opex_ratio+'%'],['人力成本率','Labor ratio',r.labor_ratio+'%'],['營業利益率','Op. margin',r.op_margin+'%']].map(([z,e,v])=>`<td><span class="ml">${L(z,e)} </span>${v}</td>`).join('')}<td>${r.source?`<a href="${esc(/^https?:/i.test(r.source.url||'')?r.source.url:'#')}" target="_blank" rel="noopener">${esc(r.source.accession)}</a>`:''}</td></tr>`).join('')}</tbody></table></div><p class="small">${L('營業費用率 ＝（營業費用合計 − 產品與配送成本）／營收。FY2023 營業利益含出售資產利益 $91.3M。RS／CS 為北美 FY2024–FY2026（10-K 附註 17，C 核對、A 驗算）。','Operating-expense ratio = (total operating expenses − product and distribution costs) / revenue. FY2023 operating income includes a $91.3M gain from sale of assets. RS / CS are North America FY2024–FY2026 (10-K Note 17; checked by C, sums verified by A).')}</p></details>`,{zh:'TP-BI 五年財務趨勢。營收五年成長，毛利率穩定在約百分之六十八，但營業費用率上升，營業利益率下降。獲利壓力來自門市與人力成本。',en:'TP-BI five-year trends. Revenue grew over five years and gross margin held near 68 percent, but the operating-expense ratio rose and operating margin fell. The pressure comes from store and labor costs.'});
out+=sec('summary','執行摘要','Executive summary',`<dl class="es"><dt>${L('公司與範圍','Company and scope')}</dt><dd>${L('星巴克北美（美國與加拿大），FY2024–FY2026，會計年度到 9 月底。','Starbucks North America (U.S. and Canada), FY2024–FY2026; fiscal years end in September.')}</dd><dt>${L('核心問題','Core question')}</dt><dd>${L('北美星巴克現在的經營狀況如何？','How is Starbucks North America doing right now?')}</dd><dt>${L('主要發現','Main findings')}</dt><dd><ol><li>${L('顧客回來了：來客數從 −4%（FY2025）轉為 +3.6%（FY2026）。','Customers are back: transactions went from −4% (FY2025) to +3.6% (FY2026).')}${cite(['E070','E091'])}</li><li>${L('利潤只回來一點：營業利益率 19.8% → 11.5% → 12.0%（FY2024–FY2026）。','Profit is only slightly back: operating margin 19.8% → 11.5% → 12.0% (FY2024–FY2026).')}${cite(['E091'])}</li><li>${L('壓力在門市：FY2026 銷售成長帶來約 2.9 個百分點，人力投資用掉約 1.8 個。','The pressure is in the stores: in FY2026 sales growth added about 2.9 points of margin, and labor investment used about 1.8.')}${cite(['E091'])}</li></ol></dd><dt>${L('怎麼做的','How we did it')}</dt><dd>${L('財報（SEC）＋兩年新聞＋每日 AI Agent，用 BMC、PESTEL 和價值鏈分析。','SEC filings, two years of news and a daily AI agent, analysed with BMC, PESTEL and the value chain.')}</dd></dl>`,{zh:'執行摘要。我們研究星巴克北美，2024 到 2026 會計年度。我們有三個發現。第一，顧客回來了，來客數從下滑百分之四，轉為成長百分之三點六。第二，利潤只回來一點，營業利益率從百分之十九點八降到十一點五，再回到十二。第三，壓力在門市，銷售成長帶來的利潤，有一大部分用在人力投資。',en:'Executive summary. We study Starbucks North America, fiscal 2024 to 2026. We have three findings. First, customers are back: transactions went from minus four percent to plus three point six percent. Second, profit is only slightly back: operating margin fell from nineteen point eight to eleven point five, then reached twelve percent. Third, the pressure is in the stores: much of the margin gained from sales growth was spent on labor.'});
out+=sec('conclusion','結論','Conclusion',`<p class="keyline"><b>${L('改革先換回了顧客，還沒換回利潤。','The plan has won back customers first, but not yet profit.')}</b>${cite(['E091'])}</p><p>${L('推論：星巴克正用短期利潤換服務和來客。這筆投資值不值得，要看銷售成長能不能持續超過門市成本。','Inference: Starbucks is trading short-term profit for service and traffic. Whether it pays off depends on sales growing faster than store costs.')}</p><h3>${L('接下來看三個數字','Three numbers to watch next')}</h3><div class="knum k3">${[['營業利益率','Operating margin','12.0%','回到 19.8% 才算完全恢復','19.8% would be a full recovery'],['門市營運費用占北美營收','Store operating costs / North America revenue','51.5%','要開始下降','Needs to start falling'],['來客數','Transactions','+3.6%','要維持成長','Needs to keep growing']].map(([z,e,v,a,b])=>`<div><div class="small">${L(z,e)}</div><b>${v}</b><div class="small">${L(a,b)}</div></div>`).join('')}</div><p class="small">${L('北美，FY2026 全年。','North America, FY2026 full year.')}</p><details class="note"><summary>${L('ⓘ 限制','ⓘ Limits')}</summary><p class="small">${L('財報沒有證明人力投資「造成」來客回升；新聞只看標題。','The filings do not prove that labor investment caused the traffic recovery, and news is read by headline only.')}</p></details>`,{zh:'結論。改革先換回了顧客，還沒換回利潤。接下來看三個數字：營業利益率、門市營運費用占比，和來客數。',en:'Conclusion. The plan has won back customers first, but not yet profit. Three numbers to watch next: operating margin, store operating cost ratio, and transactions.'});
const FY3=['FY24','FY25','FY26'];
const spBars=(v,f)=>{const mx=Math.max(...v,0),mn=Math.min(...v,0),H=64,k=H/(mx-mn),z=20+mx*k;return `<svg class="sp" viewBox="0 0 200 118" aria-hidden="true"><line x1="6" x2="194" y1="${z}" y2="${z}" stroke="var(--line)"/>${v.map((n,i)=>{const h=Math.max(2,Math.abs(n)*k),x=18+i*60,y=n>=0?z-h:z;return `<rect class="gbar" style="transform-origin:0 ${z}px;animation-delay:${i*.15}s" x="${x}" y="${y}" width="44" height="${h}" rx="4" fill="${n<0?'#c0392b':i===2?'var(--green)':'color-mix(in srgb,var(--green) 38%,var(--card))'}"/><text x="${x+22}" y="${n>=0?y-5:y+h+13}" text-anchor="middle" class="st${i===2?' on':''}">${f(n)}</text><text x="${x+22}" y="115" text-anchor="middle" class="sy">${FY3[i]}</text>`}).join('')}</svg>`};
const spLine=(v,f,lo,hi)=>{const y=n=>24+60*(1-(n-lo)/(hi-lo)),x=i=>28+i*72;return `<svg class="sp" viewBox="0 0 200 118" aria-hidden="true"><polyline class="gln" pathLength="1" points="${v.map((n,i)=>x(i)+','+y(n)).join(' ')}" fill="none" stroke="var(--green)" stroke-width="3" stroke-linejoin="round"/>${v.map((n,i)=>`<circle cx="${x(i)}" cy="${y(n)}" r="${i===2?6:4}" fill="${i===2?'var(--green)':'var(--card)'}" stroke="var(--green)" stroke-width="2"/><text x="${x(i)}" y="${i===1&&n<v[0]&&n<=v[2]?y(n)+19:y(n)-11}" text-anchor="middle" class="st${i===2?' on':''}">${f(n)}</text><text x="${x(i)}" y="115" text-anchor="middle" class="sy">${FY3[i]}</text>`).join('')}</svg>`};
const KN=[['北美營收','North America revenue','$28.9B',L('比前一年 +5.6%','+5.6% vs last year'),'up',spBars([27.0,27.4,28.9],n=>'$'+n.toFixed(1)+'B')],['北美營業利益率','North America operating margin','12.0%',L('還沒回到 FY2024 的 19.8%','Still below 19.8% in FY2024'),'warn',spLine([19.8,11.5,12.0],n=>n.toFixed(1)+'%',8,20)],['北美同店銷售','North America comparable sales','+6.6%',L('前一年 −2%','−2% last year'),'up',spBars([-2,-2,6.6],n=>(n>0?'+':'−')+Math.abs(n)+'%')],['北美自營門市','North American company-operated stores','10,902',L('比前一年少 116 家','116 fewer than last year'),'',spLine([11161,11018,10902],n=>n.toLocaleString('en-US'),10850,11200)]];
out+=sec('keynum','關鍵數字','Key numbers',`<p class="small">${L('北美，FY2026 全年（2025 年 10 月–2026 年 9 月）；小圖是 FY2024–FY2026','North America, FY2026 full year (Oct 2025–Sep 2026); small charts show FY2024–FY2026')}${cite(['E091','E070'])}</p><div class="kn2">${KN.map(([z,e,v,d,c,g])=>`<div class="kc ${c}"><div><div class="small">${L(z,e)}</div><b class="cu" data-v="${v}">${v}</b><div class="kd">${d}</div></div>${g}</div>`).join('')}</div>`,{zh:'關鍵數字，北美 2026 會計年度。營收兩百八十九億美元，成長百分之五點六。營業利益率百分之十二。同店銷售成長百分之六點六。自營門市一萬零九百零二家。',en:'Key numbers, North America, fiscal 2026. Revenue was twenty-eight point nine billion dollars, up five point six percent. Operating margin was twelve percent. Comparable sales grew six point six percent. There were ten thousand nine hundred and two company-operated stores.'});
const sdBar=(lab,v,cls,note)=>`<div class="br"><span class="bl">${lab}</span><span class="bt"><i class="${cls}" style="width:${Math.abs(v)/3*100}%"></i></span><b class="${cls}">${v>0?'+':''}${v.toFixed(1)}</b><span class="small">${note}</span></div>`;
out+=sec('sd','供給 × 需求：生意回來了，利潤呢？','Supply × demand: sales are back — what about profit?',`<div class="sd"><div class="sdc dem"><h3>${L('需求面：顧客','Demand: customers')}</h3><p class="small">${L('誰在買、買多少','Who buys, and how much')}</p><ul><li>${L('來店次數 +3.6%','Transactions +3.6%')}</li><li>${L('每次花的錢 +3.0%（外送、漲價、多點餐點）','Spend per visit +3.0% (delivery, pricing, food add-ons)')}</li></ul><p class="small">${L('北美自營門市，FY2026 全年','North America company stores, FY2026')}${cite(['E091'])} · <a href="#audience">${L('看目標客群 →','Audience →')}</a></p></div><div class="sdc sup"><h3>${L('供給面：星巴克','Supply: Starbucks')}</h3><p class="small">${L('怎麼把咖啡送到顧客手上','How the coffee reaches customers')}</p><ul><li>${L('美國自營門市員工約 214,000 人','About 214,000 staff in U.S. company stores')}${cite(['E024'])}</li><li>${L('持續關閉表現不達標的北美門市','Still closing underperforming North America stores')}${cite(['E038'])}</li><li>${L('門市營運費用占北美營收 51.5%（前一年 51.0%）','Store operating costs 51.5% of North America revenue (51.0% last year)')}${cite(['E091'])}</li></ul><p class="small"><a href="#bmc">${L('看供應商與門市（BMC）→','Suppliers & stores (BMC) →')}</a></p></div></div>
<h3 style="margin-top:16px">${L('兩邊交會：北美營業利益率 11.5% → 12.0%','Where they meet: North America operating margin 11.5% → 12.0%')}</h3><div class="bridge">${sdBar(L('需求增加帶動','Higher sales'),2.9,'up',L('百分點，顧客回來，固定成本被攤薄','pts: more sales spread fixed costs'))}${sdBar(L('加人手的投資','Labor investment'),-1.8,'dn',L('百分點，Back to Starbucks 增加門市人力','pts: Back to Starbucks staffing'))}${sdBar(L('其他','Other'),-0.6,'mu',L('百分點，由前兩項推算','pts: derived from the two above'))}</div><details class="note"><summary>${L('ⓘ 怎麼算的','ⓘ How it is calculated')}</summary><p class="small">${L('前兩項是年報原文的約略數字；「其他」是我們用 12.0 − 11.5 − 2.9 + 1.8 算出來的。','The first two are the annual report’s approximate figures; “Other” is our calculation: 12.0 − 11.5 − 2.9 + 1.8.')}${cite(['E091'])}</p></details>${pt({t:'inference',zh:'顧客回來了，利潤也小幅回升；但需求帶來的 2.9 個百分點，有 1.8 個被星巴克拿去加人手，所以利益率離 FY2024 的 19.8% 還很遠。接下來要看：加人手能不能讓來客繼續成長。',en:'Customers are back and profit edged up, but 1.8 of the 2.9 points from higher sales went into more staff, so margin is still far below 19.8% in FY2024. Next: whether the extra staff keeps traffic growing.',ev:['E091']})}`,{zh:'供給與需求。顧客回來了，來客和客單價都成長。但星巴克把一大部分成果用在人力，所以利潤只回升一點。',en:'Supply and demand. Customers are back, and both visits and spending per visit grew. But Starbucks spent much of the gain on labor, so profit recovered only slightly.'});
out+=sec('insight','商業洞察與建議','Business insight & recommendations',`<div class="fid">
${[[['北美來客數 +3.6%（FY2026 全年）','North America transactions +3.6% (FY2026 full year)'],['E091'],['顧客開始回來','Customers are coming back'],['分析師：如果下一季交易數仍成長，就把「改革有效」從推論升級為事實','Analyst: if transactions grow again next quarter, upgrade "the plan works" from inference to fact']],
[['北美營業利益率 19.8% → 12.0%（FY2024→FY2026）','North America operating margin 19.8% → 12.0% (FY2024→FY2026)'],['E091'],['公司用短期利益率換服務','The company trades short-term margin for service'],['分析師：如果費用率連兩季沒降，就不要預期利潤回到 FY2024 水準','Analyst: if the cost ratio does not fall for two quarters, do not expect FY2024-level profit']],
[['門市營運費用占北美營收 51.5%（FY2026）','Store operating expense 51.5% of North America revenue (FY2026)'],['E091'],['人力投資是利潤壓力的主因','Labor investment is the main profit pressure'],['學生／研究者：研究改革成本，先看門市營運費用','Students/researchers: to study the cost of the plan, start with store operating expense']],
[['北美客單價 +3.0%、來客數 +3.6%（FY2026 全年）','North America average ticket +3.0%, transactions +3.6% (FY2026 full year)'],['E091'],['成長主要靠顧客回來；外送、定價和加點食物也推高客單價','Growth came mainly from customers returning; delivery, pricing and food attach also lifted ticket'],['分析師：之後如果客單價成長大於來客數，代表成長靠「買得多」而不是「來得多」','Analyst: if ticket later grows faster than transactions, growth comes from customers spending more, not from more customers']]].map(([f,ev,i,d])=>`<div class="frow"><div class="c f"><small>📌 ${L('事實','Fact')}</small>${L(...f)}${cite(ev)}</div><span class="arr">→</span><div class="c i"><small>💭 ${L('推論','Inference')}</small>${L(...i)}</div><span class="arr">→</span><div class="c d"><small>🎯 ${L('你可以這樣判斷','How to decide')}</small>${L(...d)}</div></div>`).join('')}</div>
<p class="small">${L('決定欄是給讀者的判斷規則，不是投資建議。','The decision column is a reading rule, not investment advice.')}</p><details class="more"><summary>${L('看細節','Details')}</summary><p class="keyline"><b>${L(I.summary.zh,I.summary.en)}</b></p>${I.points.map(pt).join('')}<h3>${L('建議（下一步追蹤）','Recommendations (what to track next)')}</h3><ol>${I.recs.map(r=>`<li>${L(r.zh,r.en)}</li>`).join('')}</ol></details>`,{zh:'商業洞察。'+I.summary.zh,en:'Business insight. '+I.summary.en});
// ---------- news trends ----------
const G=D.gdelt.filter(r=>r.tag==='all'),gq=G.map(r=>r.quarter),gv=G.map(r=>Number(r.articles));
const TAG8={earnings:['財報','Earnings','var(--green)'],leadership:['高層異動','Leadership','var(--purple)'],closures:['關店／重組','Closures / restructuring','var(--red)'],deals:['重大合約','Deals','var(--gold)'],governance:['公司治理','Governance','var(--blue)'],announcements:['其他公告','Other announcements','var(--muted)']};
const q8=[...new Set([...gq,...D.k8.map(x=>x.quarter)])].sort();
function bars(labels,series,opts={}){const W=640,H=300,p={l:44,r:12,t:22,b:46},stack=labels.map((_,i)=>series.reduce((s,x)=>s+(x.v[i]||0),0)),TK=opts.max?{min:0,max:opts.max,step:opts.max/4,n:4}:niceT(0,Math.max(1,...stack)*1.05,5,opts.fmt?0:1),max=TK.max,bw=(W-p.l-p.r)/labels.length;let g='';for(let i=0;i<=TK.n;i++){const v=TK.step*i,y=H-p.b-(H-p.t-p.b)*i/TK.n;g+=`<line x1="${p.l}" x2="${W-p.r}" y1="${y}" y2="${y}" stroke="var(--line)"/><text x="${p.l-6}" y="${y+4}" text-anchor="end" font-size="11" fill="var(--muted)">${opts.fmt?opts.fmt(v):Math.round(v).toLocaleString()}</text>`}labels.forEach((lab,i)=>{let acc=0;series.forEach(s=>{const v=s.v[i]||0,h=(H-p.t-p.b)*v/max,x=p.l+bw*i+bw*.18,y=H-p.b-(H-p.t-p.b)*(acc+v)/max;if(v)g+=`<rect x="${x}" y="${y}" width="${bw*.64}" height="${h}" fill="${s.c}" ${opts.partial?.(i)?'opacity=".45"':''}><title>${esc(lab)} ${esc(s.n)}: ${opts.fmt?opts.fmt(v):v.toLocaleString()}</title></rect>`;acc+=v});if(opts.top)g+=`<text x="${p.l+bw*i+bw*.5}" y="${H-p.b-(H-p.t-p.b)*acc/max-5}" text-anchor="middle" font-size="11" fill="var(--ink)">${opts.fmt?opts.fmt(acc):acc.toLocaleString()}</text>`;g+=`<text x="${p.l+bw*i+bw*.5}" y="${H-24}" text-anchor="middle" font-size="11" fill="var(--muted)">${esc(lab)}</text>`;if(opts.partial?.(i))g+=`<text x="${p.l+bw*i+bw*.5}" y="${H-10}" text-anchor="middle" font-size="10" fill="var(--warn)">${opts.partialLabel||'partial'}</text>`});return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(opts.aria||'bar chart')}">${g}</svg>`}
const lastQ=gq[gq.length-1];
const volChart=bars(gq,[{n:'articles',v:gv,c:'var(--blue)'}],{top:true,aria:'GDELT news volume per quarter',partial:i=>gq[i]===lastQ,partialLabel:'QTD'});
const k8series=Object.entries(TAG8).map(([k,[zh,en,c]])=>({n:en,c,v:q8.map(q=>D.k8.filter(x=>x.quarter===q&&x.tags.includes(k)).length)}));
const k8Chart=bars(q8,k8series,{top:true,aria:'SEC 8-K filings per quarter by topic',partial:i=>q8[i]===lastQ,partialLabel:'QTD'});
const GT={labor:['員工與工會','Workers & union','var(--purple)'],menu:['產品與菜單','Products & menu','var(--gold)'],strategy:['高層與策略','Leadership & strategy','var(--blue)'],earnings:['財報與業績','Earnings','var(--green)'],closures:['關店與裁員','Closures & layoffs','var(--red)'],digital:['數位與會員','Digital & rewards','var(--muted)']};
const missingQ=D.gmeta?.missing_quarters||[];
const gqT=gq.filter(q=>!missingQ.includes(q)&&D.gtags.some(x=>x.quarter===q));
function lines(labels,series,aria){const W=640,H=300,p={l:44,r:28,t:16,b:40},TK=niceT(0,Math.max(5,...series.flatMap(s=>s.v)),5,1),max=TK.max,x=i=>p.l+(W-p.l-p.r)*(labels.length===1?.5:i/(labels.length-1)),y=v=>p.t+(H-p.t-p.b)*(1-v/max);let g='';for(let i=0;i<=TK.n;i++){const v=TK.step*i;g+=`<line x1="${p.l}" x2="${W-p.r}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)"/><text x="${p.l-6}" y="${y(v)+4}" text-anchor="end" font-size="11" fill="var(--muted)">${v.toFixed(0)}%</text>`}series.forEach(s=>{g+=`<polyline points="${s.v.map((v,i)=>`${x(i)},${y(v)}`).join(' ')}" fill="none" stroke="${s.c}" stroke-width="2.5"><title>${esc(s.n)}</title></polyline>`;s.v.forEach((v,i)=>g+=`<circle cx="${x(i)}" cy="${y(v)}" r="3.5" fill="${s.c}"><title>${esc(labels[i])} ${esc(s.n)}: ${v.toFixed(0)}%</title></circle>`)});labels.forEach((l,i)=>g+=`<text x="${x(i)}" y="${H-14}" text-anchor="middle" font-size="11" fill="var(--muted)">${esc(l)}</text>`);return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(aria)}">${g}</svg>`}
const tagChart=lines(gqT,Object.entries(GT).map(([k,[zh,en,c]])=>({n:en,c,v:gqT.map(q=>{const r=D.gtags.find(x=>x.quarter===q&&x.tag===k);return r?Number(r.share)*100:0})})),'Share of headlines by topic');
const legend=o=>`<div class="legend">${Object.values(o).map(([zh,en,c])=>`<span><i style="background:${c}"></i>${L(zh,en)}</span>`).join('')}</div>`;
const peak=gq[gv.indexOf(Math.max(...gv.slice(0,-1)))];
// ---------- today (plan C: daily AI brief) + live (plan A: browser fetch, keyword tags) ----------
const DB=D.daily,TM=D.tagmap||{},RX=Object.fromEntries(Object.entries(D.rules||{}).map(([k,v])=>[k,new RegExp(v,'i')]));
const tagOf=t=>Object.keys(RX).filter(k=>RX[k].test(t.toLowerCase()));
const STN={supports:['✅ 新聞支持目前的答案','✅ News supports the current answer','green'],challenges:['⚠️ 新聞和目前的答案相反','⚠️ News goes against the current answer','red'],mixed:['🔀 有支持、也有相反','🔀 Some for, some against','yellow'],unrelated:['⚪ 和答案無關','⚪ Not related to the answer','']};
const PL={P:['政治','Political'],E:['經濟','Economic'],S:['社會','Social'],T:['科技','Technological'],L:['法律','Legal']};
const BASE=Object.fromEntries((DB?.tags||[]).map(t=>[t.tag,t.base]));
const tagRows=(heads,top=9)=>{const n=heads.length||1;return Object.keys(GT).map(k=>{const c=heads.filter(h=>h.tags.includes(k)).length,sh=c/n,b=BASE[k]??0,hot=c>=2&&sh>b*1.5;return {k,c,sh,b,hot}}).sort((a,b)=>b.c-a.c).slice(0,top).map(r=>`<div class="tbar"><span>${L(GT[r.k][0],GT[r.k][1])}</span><span class="tb" title="${(r.sh*100).toFixed(0)}% vs ${(r.b*100).toFixed(0)}%"><i style="width:${(r.sh*100).toFixed(1)}%;background:${GT[r.k][2]}"></i><b style="left:${(r.b*100).toFixed(1)}%"></b></span><span class="small">${r.c} ${r.hot?`<span class="hot">↑ ${L('高於兩年平均','above 2-yr avg')}</span>`:''} ${(TM[r.k]?.[0]||[]).map(bk=>`<span class="badge jump" data-jump="${bk}">BMC: ${L(...BL[bk])}</span>`).join('')}${TM[r.k]?.[1]?` <span class="badge">PESTEL: ${L(...PL[TM[r.k][1]])}</span>`:''}</span></div>`).join('')+`<p class="small">${L('長條＝這批標題的主題占比；黑線＝過去兩年平均。點 BMC 標籤可跳到該格。','Bar = topic share in this batch; black line = two-year average. Click a BMC tag to jump to that block.')}</p>`};
const tw=(u,bare)=>{const m=/^(\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d) UTC$/.exec(u||'');return m?new Date(Date.UTC(m[1],m[2]-1,m[3],+m[4]+8,m[5])).toISOString().slice(0,16).replace('T',' ')+(bare?'':L('（台灣時間）',' (Taiwan time)')):esc(u)};
const ct=s=>String(s||'').replace(/\s+([.,%!?;:')])/g,'$1').replace(/(\d)\.\s+(\d)/g,'$1.$2').replace(/(\d), (\d{3})\b/g,'$1,$2').replace(/(\w) - (\w)/g,'$1-$2').replace(/([($])\s+/g,'$1');
const headList=hs=>`<ol class="heads">${hs.map(h=>`<li><span class="small">${esc((h.date||'').replace(/^(\d{4})(\d{2})(\d{2}).*/,'$1-$2-$3'))} · ${esc(h.domain)}</span> <a href="${esc(/^https?:/i.test(h.url||'')?h.url:'#')}" target="_blank" rel="noopener">${esc(ct(h.title))}</a> ${h.tags.map(t=>GT[t]?`<span class="badge">${L(GT[t][0],GT[t][1])}</span>`:'').join('')}</li>`).join('')}</ol>`;
let todayHtml;
if(!DB){todayHtml=`<p class="muted">${L('每日分析尚未執行。','The daily brief has not run yet.')}</p>`}else{const ai=DB.ai,st=STN[ai?.stance]||null;todayHtml=`<p class="small">${L('更新時間','Updated')}${L('：',': ')} ${tw(DB.run)} · ${L(`${DB.headlines.length} 則近 7 天提到星巴克的標題`,`${DB.headlines.length} Starbucks headlines from the last 7 days`)}${DB.stale?` · <span class="hot">${L('今天抓取失敗，顯示上次結果','today\'s fetch failed; showing the last result')}</span>`:''}</p>${ai?`<p><span class="badge ${st?st[2]:''}">${st?L(st[0],st[1]):''}</span> ${ai.stance==='unrelated'?`<b>${L('本週新聞與我們的答案無關，答案不變。','News this week does not touch our answer; it stays the same.')}</b></p><details><summary>${L('看 AI 說明','Show the AI note')}</summary><p class="small">${L(ai.summary_zh,ai.summary_en)}</p>`:`<b>${L(ai.summary_zh,ai.summary_en)}</b></p>`}<ul>${ai.points.slice(0,3).map(p=>`<li>${L(p.zh,p.en)} <span class="small">[${p.headlines.map(i=>`<a href="${esc(DB.headlines[i-1].url)}" target="_blank" rel="noopener">#${i}</a>`).join(' ')}]</span> ${p.bmc.filter(b=>BL[b]).map(b=>`<span class="badge jump" data-jump="${b}">BMC: ${L(...BL[b])}</span>`).join('')}</li>`).join('')}</ul>${ai.stance==='unrelated'?'</details>':''}<p class="notice">${L(`AI 產生（${esc(DB.model)}）・程式已檢查引用編號・未經人工複核`,`AI-generated (${esc(DB.model)}) · citations checked by code · not reviewed by a person`)}</p>`:`<p class="notice">${L('今天沒有 AI 解讀，只顯示規則分類。','No AI reading today; rule-based tags only.')}</p>`}<h3>${L('主題分布 → BMC','Topics → BMC')}</h3>${tagRows(DB.headlines,3)}<details><summary>${L('看全部標題','Show all headlines')}</summary>${headList(DB.headlines)}</details>`}
const DH=(D.dhist||[]).slice(-30);
const histHtml=DH.length?`<h3 style="margin-top:16px">${L('答案變化紀錄（最近 30 天）','How the answer changes (last 30 days)')}</h3><p class="small">${L(`Agent 從 ${esc(DH[0].date)} 開始每日追蹤，每格是一天：AI 判斷當天新聞是「支持」還是「相反於」目前的答案（顧客回來、獲利還沒）。這不是新聞對星巴克好或壞。`,`The Agent has tracked this every day since ${esc(DH[0].date)}. Each box is one day: the AI says whether that day's news supports or goes against the current answer (customers back, profit not yet). It is not whether the news is good or bad for Starbucks.`)}</p><div class="dh">${DH.map((h,i)=>{const s=h.stance==='failed'?['抓取失敗','Fetch failed','']:STN[h.stance];return `<div class="dhc${i===DH.length-1?' today':''}${h.stance==='failed'?' fail':''}"><b>${esc(h.date.slice(5))}</b><span class="badge ${s?s[2]:''}">${s?L(s[0],s[1]):L('無 AI 解讀','No AI reading')}</span><div class="small">${h.stance==='failed'?L('沿用前次','kept last'):L(`${h.n} 則`,`${h.n} headlines`)}</div></div>`}).join('')}</div><details><summary>${L('看每天的摘要','Show each day\'s summary')}</summary><ul class="heads">${DH.slice().reverse().map(h=>`<li><b>${esc(h.date)}</b> ${L(h.summary_zh||'—',h.summary_en||'—')}</li>`).join('')}</ul></details>`:'';
out+=sec('run','自己執行一次 Agent','Run the Agent yourself',`<div class="runbox"><div><p class="runt">${L('按一下，看最近 24 小時發生什麼、影響哪裡','One click: what happened in the last 24 hours, and what it affects')}</p><p class="small" id="liveMsg"></p></div><button type="button" class="livebtn" id="liveBtn">▶ ${L('執行 Agent','Run the Agent')}</button></div><div id="liveBox" class="chart" aria-live="polite" hidden></div><div id="liveExp" class="expbar" hidden><span class="small">${L('匯出這次結果：','Export this result:')}</span><button type="button" id="expMd">⬇ Markdown</button><button type="button" id="expPdf">🖨 ${L('列印／存成 PDF','Print / save as PDF')}</button></div><p class="small two"><span><b>${L('自己按','You run it')}</b> ${L('最近 24 小時・固定規則','last 24 hours · fixed rules')}</span><span><b>${L('每天自動跑','Runs daily by itself')}</b> ${L('近 7 天・AI 寫分析 →','last 7 days · AI writes the analysis →')} <a href="#today">${L('看今天的','See today’s')}</a></span></p>`,{zh:'自己執行一次 Agent。按一下按鈕，看最近二十四小時發生什麼，影響哪裡。',en:'Run the Agent yourself. Press the button to see what happened in the last twenty-four hours, and what it affects.'});
out+=sec('today','今日動態：Agent 每日分析','Today: the Agent\'s daily brief',`<div class="chart">${todayHtml}</div><details><summary>${L('這份分析怎麼來的？','How is this made?')}</summary><ol class="dflow">${[['🕖','07:17 抓新聞','07:17 collect news','北美媒體・近 7 天','North American outlets · last 7 days'],['🏷️','分主題','Tag topics','程式依規則','Rule-based code'],['✍️','AI 整理重點','AI sums up','只用抓到的新聞','Only collected news'],['✔️','程式檢查','Code checks','格式與連結','Format & links'],['🌐','發布','Publish','失敗 13:17 補跑','Retry 13:17 if failed']].map(([i,z,e,dz,de],k)=>`<li><span class="ic">${i}</span><b>${k+1}. ${L(z,e)}</b><span class="small">${L(dz,de)}</span></li>`).join('')}</ol><p class="small">${L('Agent 每天早上自動抓取近 7 天標題提到星巴克的北美新聞（美國、加拿大媒體），用關鍵字規則分類，再由 AI 判斷這些新聞是支持還是挑戰我們的結論。正式的 KPI、BMC 與洞察仍須人工複核才會更新。','Every morning (Taiwan time) the Agent fetches the last 7 days of North American headlines (US and Canadian media) that name Starbucks, tags them with keyword rules, and asks AI whether they support or challenges our conclusion. The official KPIs, BMC and insight change only after a team review.')}</p></details>${histHtml?`<details><summary>${L('答案每天怎麼變？','How does the answer change each day?')}</summary>${histHtml}</details>`:''}<h3 class="rec">${L('過去兩年的紀錄','The two-year record')}</h3><!--HIST-->`,{zh:'今日動態。Agent 每天自動抓取新聞並分析。',en:'Today. The Agent fetches and reads the news every day, and code checks the result.'});
const trendsHtml=sec('trends','近兩年季度新聞趨勢','Two-year quarterly news trends',`<p class="small">${L('三條資料線：GDELT 新聞量（媒體熱度）、SEC 8-K 主題（公司正式公告）、GDELT 標題主題分類（關鍵字規則）。最後一季到今天為止（QTD）。','Three data lines: GDELT news volume (media attention), SEC 8-K topics (official company filings), and GDELT headline topics (keyword rules). The last quarter is quarter-to-date (QTD).')}</p><div class="chart-grid"><div class="chart"><h3>${L('媒體報導量（GDELT，英文新聞）','Media coverage (GDELT, English news)')}</h3>${volChart}<p class="chart-caption">${L('每季提到 Starbucks 的全球英文新聞篇數（未篩選地區）。','English articles worldwide mentioning Starbucks per quarter (not filtered by region).')} ${L('來源','Source')}${L('：',': ')} <a href="https://api.gdeltproject.org/api/v2/doc/doc" target="_blank" rel="noopener">GDELT DOC 2.0 API</a></p></div><div class="chart"><h3>${L('公司公告主題（SEC 8-K）','Company filing topics (SEC 8-K)')}</h3>${k8Chart}${legend(TAG8)}<p class="chart-caption">${L(`依 SEC 規定的 Item 代碼分類，共 ${D.k8.length} 份。`,`Classified by official SEC item codes; ${D.k8.length} filings.`)} ${L('來源','Source')}${L('：',': ')} <a href="https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0000829224&type=8-K" target="_blank" rel="noopener">SEC EDGAR</a></p></div></div><div class="chart" style="margin-top:12px;max-width:760px"><h3>${L('新聞標題主題占比（GDELT 抽樣）','Headline topic share (GDELT sample)')}</h3>${tagChart}${legend(GT)}<p class="chart-caption">${L(`每季從最相關的約 180 則標題中，只留美國、加拿大媒體，並去掉海外和股價新聞，剩下 101–153 則，再用關鍵字規則分類（一則可屬多類）。${missingQ.length?`${missingQ.join('、')} 因 GDELT 流量限制尚未取得，之後自動補上。`:''}`,`From about 180 of the most relevant headlines per quarter, we keep US and Canadian outlets and remove overseas and stock-price news, leaving 101–153; these are tagged by keyword rules (one headline can have several tags).${missingQ.length?` ${missingQ.join(', ')} not yet available due to GDELT rate limits; will be filled automatically.`:''}`)}</p></div><h3 style="margin-top:16px">${L('趨勢解讀 → 對 BMC 的意義','Interpreting the trends → what they mean for the BMC')}</h3><div class="fb">${[['媒體熱度下降','Media attention fell',`${peak} 最高，之後整體走低`,`Peaked in ${peak}, then trended down`,'value_propositions'],['先換人，後關店','People first, then stores','高層異動在前，2025Q3 起才關店重組','Leadership changes came first; closures followed from 2025Q3','cost_structure'],['工會新聞在 2025 年底最多','Union news peaked in late 2025','2025Q4 最高，占 46%；2026 年降到 8–25%','Peaked at 46% in 2025Q4; 8–25% in 2026','key_resources'],['產品最常是主角','Products usually lead','8 季中有 6 季是最大主題（1 季並列）','Top topic in 6 of 8 quarters (one tie)','value_propositions']].map(([z,e,dz,de,k])=>`<div><b>${L(z,e)}</b><p>${L(dz,de)}</p><span class="badge jump" data-jump="${k}">→ ${L(...BL[k])}</span></div>`).join('')}</div><details><summary>${L('看完整說明','Full explanation')}</summary><ul><li>${L(`媒體熱度在改革初期最高（${peak}），之後整體走低：改革從「新聞事件」變成「日常經營」。`,`Media attention peaked early in the turnaround (${peak}) and then trended down: the plan moved from headline news to routine execution.`)} <span class="badge">BMC: ${L('價值主張','Value Propositions')}</span></li><li>${L('8-K 顯示先「換人」後「關店」：高層異動集中在 2024Q4–2025Q3，關店／重組公告從 2025Q3 開始出現。對應左側的關鍵活動、關鍵資源與成本結構。','8-Ks show "people first, then stores": leadership changes cluster in 2024Q4–2025Q3, closure/restructuring filings start in 2025Q3. This maps to the left side: Key Activities, Key Resources, Cost Structure.')} <span class="badge">BMC: ${L('成本結構','Cost Structure')}</span></li><li>${L('員工與工會的標題占比在 2025Q4 最高（46%），其次是 2025Q2（45%），2026 年降到 8–25%。這與 10-K 揭露的工會化（約 6% 門市）與人力投資一致，是成本結構的壓力來源。','Workers & union headlines peaked in 2025Q4 (46%), then 2025Q2 (45%), and fell to 8–25% in 2026. This is consistent with the 10-K union disclosure (~6% of stores) and labor investment: a Cost Structure pressure.')} <span class="badge">BMC: ${L('關鍵資源','Key Resources')}</span></li><li>${L('產品與菜單在 8 季中有 6 季是最大的新聞主題（2026Q1 與高層策略並列），顯示媒體眼中的星巴克仍以產品與體驗（右側）為主。','Products & menu is the largest headline topic in 6 of 8 quarters (tied with leadership & strategy in 2026Q1): in the media, Starbucks is still mainly about product and experience (right side).')} <span class="badge">BMC: ${L('價值主張','Value Propositions')}</span></li></ul><p class="small">${L('限制：新聞量反映媒體關注，不等於營運表現；主題分類為關鍵字規則，未經人工逐則確認。','Limits: news volume reflects media attention, not performance; topic tags are keyword rules, not checked one by one.')}</p></details>`,{zh:'近兩年季度新聞趨勢。媒體熱度在改革初期最高，之後下降。8-K 顯示先換高層、後關店重組。員工與工會新聞在 2025 年第四季最多。',en:'Two-year news trends. Media attention peaked early in the turnaround, then declined. 8-K filings show leadership changes first, then store closures and restructuring. Workers and union news peaked in the fourth quarter of 2025.'});
// ---------- timeline + log ----------
const tlN=5;const tlItems=D.k8.slice().sort((a,b)=>b.date.localeCompare(a.date)).filter(x=>!x.tags.every(t=>t==='announcements'||t==='governance')||x.tags.length===0).map(x=>{const main=['closures','leadership','deals','earnings'].find(t=>x.tags.includes(t))||'announcements',[zh,en]=TAG8[main];return `<li class="${main}"><b>${esc(x.date)}</b> · ${L(zh,en)} <span class="small">(Item ${esc(x.items.join(', '))})</span> <a href="${esc(/^https?:/i.test(x.url||'')?x.url:'#')}" target="_blank" rel="noopener">8-K</a></li>`});
const qs=[...new Set(D.glog.map(a=>a.quarter))].sort();
const tlHtml=sec('timeline','新聞時間軸與標記新聞紀錄','News timeline & tagged news log',`<div class="chart-grid"><div><h3>${L('公司重大公告時間軸（SEC 8-K）','Company filing timeline (SEC 8-K)')}</h3><ul class="tl">${tlItems.slice(0,tlN).join('')}</ul><details class="plain"><summary>${L(`顯示其餘 ${tlItems.length-tlN} 則`,`Show ${tlItems.length-tlN} more`)}</summary><ul class="tl">${tlItems.slice(tlN).join('')}</ul></details></div><div><h3>${L(`標記新聞紀錄（GDELT，${D.glog.length} 則）`,`Tagged news log (GDELT, ${D.glog.length} headlines)`)}</h3><div class="filters"><select id="fq" aria-label="quarter"><option value="" data-zh="全部季度" data-en="All quarters">全部季度</option>${qs.map(q=>`<option>${q}</option>`).join('')}</select><select id="ft" aria-label="tag"><option value="" data-zh="全部主題" data-en="All topics">全部主題</option>${Object.entries(GT).map(([k,[zh,en]])=>`<option value="${k}" data-zh="${zh}" data-en="${en}">${zh}</option>`).join('')}</select><input id="fs" type="search" placeholder="搜尋標題" data-zh-ph="搜尋標題" data-en-ph="Search headlines" aria-label="search headlines"></div><p class="small" id="fcount"></p><ul class="loglist" id="loglist"></ul><button type="button" id="more">${L('顯示更多','Show more')}</button><p class="small">${L('標題與連結來自 GDELT；內容版權屬原媒體，本站只列標題與連結。','Headlines and links via GDELT; content belongs to the original publishers. We list headlines and links only.')}</p></div></div>`,{zh:'新聞時間軸。紅點是關店與重組，紫點是高層異動，綠點是財報。右邊可以依季度和主題篩選新聞。',en:'News timeline. Red dots are closures and restructuring, purple dots are leadership changes, green dots are earnings. On the right you can filter headlines by quarter and topic.'});
// ---------- agent workflow ----------
const flow=[['抓資料','Collect','財報：SEC。新聞：GDELT，失敗時改用 Google News、餐飲業媒體 RSS','Filings: SEC. News: GDELT, then Google News or trade-media RSS if it fails','done'],['存證據','Store evidence','保留原文段落和連結','Keep source passages and links','done'],['AI 起草','AI draft','Gemini 只根據抓到的資料寫','Gemini writes only from collected data','done'],['程式檢查','Code checks','檢查引用編號、格式、來源等級','Citation IDs, format, source grade','done'],['自動發布','Auto-publish','每天更新網站，不需人工核准','Site updates daily, no manual approval','done'],['留下紀錄','Keep a log','成功或失敗都記在執行紀錄','Success or failure goes into the run log','done']];
out+=sec('agent','Agent 工作流程','Agent workflow',`<ol class="flow">${flow.map(([zh,en,dz,de,st])=>`<li><span class="badge ${st}">${L(...(st==='done'?['已完成','Done']:st==='human'?['人工','Human']:['下一期','Next']))}</span><div><b>${L(zh,en)}</b></div><div class="small">${L(dz,de)}</div></li>`).join('')}</ol><p class="small">${L('分析規則：每句話要有證據、事實與推論分開、單一事件不算趨勢、證據不足就說證據不足。','Rules: every claim needs evidence, facts are separated from inferences, one event is not a trend, and missing evidence is stated.')}</p>`,{zh:'Agent 工作流程：抓資料、存證據、AI 起草、程式檢查、自動發布、留下紀錄。',en:'Agent workflow: collect, store evidence, AI draft, code checks, auto-publish, keep a log.'});
// ---------- team + video ----------
{const JM=Object.fromEntries((D.journey?.members||[]).filter(m=>m.learned_zh&&m.learned_en).map(m=>[m.role,m])),RQ=[['difficulty','困難與解決','Challenge and solution'],['ai','怎麼用 AI、改正了什麼','How I used AI, and what I corrected'],['learned','學到什麼','What I learned']];
const vid=m=>D.tmedia?.[m.role]?.v?`<video controls preload="none" playsinline${D.tmedia[m.role].i?` poster="media/team/${m.role}.jpg"`:''} src="media/team/${m.role}.mp4" aria-label="${esc(m.nick)}"></video>`:D.tyt?.[m.role]?`<button type="button" class="ytb" data-yt="${esc(D.tyt[m.role])}" aria-label="Play ${esc(m.nick)}"${D.tmedia?.[m.role]?.i?` style="background-image:url(media/team/${m.role}.jpg)"`:''}><span>▶</span></button>`:`<p class="muted">${L('影片準備中','Video coming soon')}</p>`;
const ava=m=>D.tmedia?.[m.role]?.i?`<img class="ava" src="media/team/${m.role}.jpg" alt="${esc(m.nick)}" loading="lazy">`:`<div class="ava">${esc(m.nick[0])}</div>`;
out+=sec('team','團隊與分工','Team & group ID',`<p><b>${L('組別：第 1 組（G1）Daily Grind','Group: G1 Daily Grind')}</b> · ${L('研究對象：星巴克北美','Case: Starbucks North America')}</p><p class="small">${L('點成員卡片，看自我介紹影片和心得。','Tap a member to see their video and reflection.')}</p><div class="team">${S.team.map(m=>`<button type="button" class="member mopen" data-m="${m.role}">${ava(m)}<div><b>${esc(m.zh_name)}</b> ${esc(m.nick)}</div><div class="small">${esc(m.dept||'—')}</div><div class="small">${L(m.work.zh,m.work.en)}</div><span class="mgo">${L('▶ 影片與心得','▶ Video & reflection')}</span></button><template id="mp-${m.role}"><div class="mhead">${ava(m)}<div><b>${esc(m.zh_name)}</b> ${esc(m.nick)}<div class="small">${L(m.work.zh,m.work.en)}</div></div></div>${vid(m)}${JM[m.role]?RQ.map(([k,z,e])=>`<h4 class="sub">${L(z,e)}</h4><p>${L(JM[m.role][k+'_zh'],JM[m.role][k+'_en'])}</p>`).join(''):`<p class="muted">${L('心得準備中','Reflection coming soon')}</p>`}</template>`).join('')}</div><dialog id="mdlg" aria-label="member"><button type="button" class="mclose" aria-label="Close">✕</button><div id="mbody"></div></dialog><h3 style="margin-top:14px">${L('協作方式','How we collaborated')}</h3><p>${L(S.collab.zh,S.collab.en)}</p>`,{zh:'團隊與分工。'+S.collab.zh,en:'Team. '+S.collab.en});}
out+=sec('tiers','來源怎麼分級？','How are sources graded?',`<div class="tablewrap"><table class="cmp"><thead><tr><th>${L('標籤','Label')}</th><th>${L('包含哪些來源','What it includes')}</th><th>${L('可以怎麼用','How we use it')}</th></tr></thead><tbody><tr><td><span class="src sA"><b>A</b>${L('官方','official')}</span></td><td>${L('星巴克財報、SEC 申報、投資人關係公告、政府與法規原文','Starbucks filings, SEC filings, investor relations, government and legal texts')}</td><td>${L('可以單獨支持數字與結論','Can support numbers and conclusions on its own')}</td></tr><tr><td><span class="src sB"><b>B</b>${L('媒體／對手','media / rival')}</span></td><td>${L('主流媒體、研究報告；競爭對手自己的財報與官網（是對手的說法，所以不算 A）','Major media and research; rivals\u2019 own filings and websites (their own claims, so not A)')}</td><td>${L('可以支持判斷，重要結論最好有第二個來源','Can support a judgement; key conclusions should have a second source')}</td></tr><tr><td><span class="src sC"><b>C</b>${L('其他','other')}</span></td><td>${L('社群媒體、非官方網站（例如非官方的菜單價格網站）','Social media and unofficial sites (e.g. unofficial menu-price sites)')}</td><td>${L('僅供參考，不能單獨支持結論，也不能觸發紅燈','Reference only; cannot support a conclusion or a red light on its own')}</td></tr></tbody></table></div><p class="small">${L('等級由程式依網站網域自動判定，AI 不能自己改等級。每個數字旁的標籤點下去，就是原文。','Grades are set by code from the website domain; the AI cannot change them. Tap any label next to a number to open the original.')}</p>`,{zh:'來源分成 A 官方、B 媒體與對手、C 其他三級。',en:'Sources are graded A official, B media and rivals, C other.'});
out+=sec('qtrend','每季新聞趨勢','Quarterly news trend',`<p class="small">${L('季度以日曆年計算（第 4 季＝10–12 月），和星巴克的會計年度不同。新聞依「主要影響星巴克生意的哪一部分」分類，一則可屬多類。','Quarters are calendar quarters (Q4 = Oct–Dec), not Starbucks\u2019 fiscal quarters. Headlines are grouped by which part of the business they mainly affect; one headline can be in several groups.')}${missingQ.length?' '+L(`尚未收錄：${missingQ.join('、')}（新聞來源 GDELT 流量限制，之後補上）。`,`Not yet collected: ${missingQ.join(', ')} (GDELT rate limits; to be filled later).`):''}</p><label class="small">${L('選擇季度','Choose a quarter')} <select id="qSel"></select></label><p id="qText"></p><div class="qwrap"><canvas id="qChart" role="img" aria-label="Headlines by topic, this quarter vs last quarter"></canvas></div><p id="qZero" class="small"></p>`,{zh:'每季新聞趨勢。',en:'Quarterly news trend.'});
const PF6={political:['政治','Political'],economic:['經濟','Economic'],social:['社會','Social'],technological:['科技','Technological'],environmental:['環境','Environmental'],legal:['法律','Legal']},PLT={P:'political',E:'economic',S:'social',T:'technological'};
const FINM={revenue_streams:'rev',channels:'comp',value_propositions:'comp',customer_relationships:'comp',customer_segments:'comp',cost_structure:'cost',key_resources:'cost',key_activities:'cost',key_partners:'rev'};
const FINT={rev:['北美營收：$28.9B（+5.6%）','North America revenue: $28.9B (+5.6%)'],comp:['同店銷售：+6.6%','Comparable sales: +6.6%'],cost:['營業利益率：12.0%','Operating margin: 12.0%']};
{const db=D.daily,H=db?.headlines||[],ai=db?.ai,ps=ai&&ai.stance!=='unrelated'?ai.points.slice(0,5):[],hd=h=>`${h.date.slice(4,6)}-${h.date.slice(6)}`;
const lamp=p=>isRed(p,H)?`<span class="lt red">🔴 ${L('重大事件','Major event')}</span>`:`<span class="lt yellow">🟡 ${L('特定變化','Specific change')}</span>`;
const none=`<p class="muted">${L('本週沒有影響北美星巴克經營的新聞。','No news this week that affects Starbucks North America’s business.')}</p>`;
const when=db?`<p class="small">${L('更新','Updated')}${L('：',': ')}${tw(db.run)}${db.stale?` · <span class="hot">${L('今天抓取失敗，顯示上次結果','today’s fetch failed; showing the last result')}</span>`:''}</p>`:'';
out+=sec('week','本週重點','This week',`${when}${ps.length?`<ul class="wk">${ps.map(p=>`<li>${lamp(p)} ${L(p.zh,p.en)}</li>`).join('')}</ul><p class="small"><a href="#cross">${L('看每則影響了哪裡 →','See what each one affects →')}</a></p>`:none}`,{zh:'本週重點，由 Agent 每天更新。每一則都標出燈號，點連結可以看它影響了哪裡。',en:'This week, updated daily by the Agent. Each item has a light, and the link shows what it affects.'});
const col=(n,zh,en,href,items)=>`<div class="xc"><div class="small">${n} <a href="${href}">${L(zh,en)} →</a></div>${items.length?items.map(x=>`<span class="badge">${L(x[0],x[1])}</span>`).join(''):`<span class="small muted">${L('沒有直接關聯','No direct link')}</span>`}</div>`;
const card=(p,k)=>{const hs=p.headlines.map(i=>H[i-1]).filter(Boolean),pe=p.pestel?p.pestel:[...new Set(hs.flatMap(h=>(h.tags||[]).map(t=>PLT[(TMAP[t]||[])[1]]).filter(Boolean)))],bm=(p.bmc||[]).filter(b=>BL[b]),fi=[...new Set(bm.map(b=>FINM[b]).filter(Boolean))];
return `<details class="xa"${k===0?' open':''}><summary>${lamp(p)} <b>${L(p.zh,p.en)}</b></summary><ul class="xh">${hs.map(h=>`<li>${chip(TIERH(h),h.url,h.domain,h.domain,h.title)} <a href="${esc(/^https?:/i.test(h.url||'')?h.url:'#')}" target="_blank" rel="noopener nofollow">${esc(ct(h.title))}</a> <span class="small">${esc(h.domain)} · ${hd(h)}</span></li>`).join('')}</ul><div class="xg">${col('①','外部環境','External environment','#environment',pe.map(x=>PF6[x]).filter(Boolean))}${col('②','商業模式','Business model','#business-model',bm.map(b=>BL[b]))}${col('③','財務表現','Financials','#financials',fi.map(x=>FINT[x]))}</div>${p.infer_zh?`<p class="xi"><b>${L('Agent 解讀（推論）','Agent’s reading (inference)')}</b> ${L(p.infer_zh,p.infer_en)}</p>`:''}</details>`};
out+=sec('cross','本週重點：影響了哪裡？','This week: what does it affect?',`${ps.length?`<p class="small">${L('點一則，看它依序牽動外部環境、商業模式和財務的哪個部分。財務數字是 FY2026 全年，不是這則新聞造成的結果。','Open one to see which part of the environment, business model and financials it touches. Financial figures are FY2026 full year, not a result of the news.')}</p>${ps.map(card).join('')}<p><span class="aitag" tabindex="0" title="${esc(db.model)} · 程式已檢查引用・未經人工審核 / citations checked by code · not reviewed by a person">${L('AI 產生 ⓘ','AI-generated ⓘ')}</span></p>`:none}`,{zh:'本週重點影響了哪裡。',en:'What this week’s news affects.'});}
// ---------- run log ----------
{const tw=u=>{const m=/(\d{4}-\d\d-\d\d) (\d\d:\d\d)/.exec(u||'');if(!m)return null;const t=new Date(Date.parse(m[1]+'T'+m[2]+':00Z')+288e5).toISOString();return t.slice(5,10)+' '+t.slice(11,16)},BYN={main:['主排程','Main run'],backup:['補跑','Backup run'],manual:['手動','Manual']};
const by=Object.fromEntries((D.dhist||[]).map(h=>[h.date,h])),ds=Object.keys(by).sort(),days=[];if(ds.length)for(let t=Date.parse(ds[0]);t<=Date.parse(ds[ds.length-1]);t+=864e5)days.push(new Date(t).toISOString().slice(0,10));
const ok=h=>h&&h.stance!=='failed'&&h.n>0,last=[...ds].reverse().find(d=>ok(by[d]));
out+=sec('runlog','執行紀錄','Run log',`${last?`<p><b>${L(`最近一次成功更新：${tw(by[last].done)||tw(D.daily?.date===last?D.daily.run:'')||last}（台灣時間）`,`Last successful update: ${tw(by[last].done)||tw(D.daily?.date===last?D.daily.run:'')||last} (Taiwan time)`)}</b></p>`:''}<div class="dh">${days.slice(-30).map(d=>{const h=by[d],st=ok(h)?['✅','完成','Done']:h?['⚠️',h.n===0&&h.stance!=='failed'?'沒有新聞':'抓取失敗',h.n===0&&h.stance!=='failed'?'No news':'Fetch failed']:['—','沒有紀錄','No record'];return `<div class="dhc${ok(h)?'':' fail'}"><b>${d.slice(5)}</b><span>${st[0]} ${L(st[1],st[2])}</span><div class="small">${h?L(`${h.n} 則新聞`,`${h.n} headlines`):''}${h?.by?`<br>${L(...BYN[h.by])} ${tw(h.done).slice(6)}`:''}${h?.source?`<br>${esc(h.source)}`:''}</div></div>`}).join('')}</div><p class="small">${L('每格是一天。排定時間是 07:17，沒成功的話 13:17、16:17、19:17 各補跑一次；GitHub 免費排程常會延後，所以以實際完成時間為準。','One box per day. Scheduled for 07:17 with backups at 13:17, 16:17 and 19:17 if it has not succeeded; GitHub’s free scheduler often starts late, so the actual finish time is shown.')}</p>`,{zh:'執行紀錄。每格是一天，成功或失敗都會記下來。',en:'Run log. One box per day, and both successes and failures are recorded.'});}
// ---------- past reports ----------
{const add=(d,n)=>new Date(Date.parse(d)+n*864e5).toISOString().slice(0,10),md=d=>d.slice(5).replace('-','/'),mon=d=>add(d,-((new Date(d).getUTCDay()+6)%7)),W={};
(D.briefs||[]).forEach(b=>{const m=mon(b.run.slice(0,10));(W[m]=W[m]||{d:[]}).d.push(b)});(D.weekly||[]).forEach(w=>{(W[w.week[0]]=W[w.week[0]]||{d:[]}).w=w});
const ms=Object.keys(W).sort().reverse();
const cmp=w=>{if(!w.prev)return `<p class="small muted">${L('這是第一份週報，還沒有上一週可以比較。','This is the first weekly report, so there is no earlier week to compare.')}</p>`;const ch=Object.keys(GT).map(k=>[k,w.topics[k]||0,w.prev.topics[k]||0]).filter(x=>x[1]!==x[2]).sort((a,b)=>Math.abs(b[1]-b[2])-Math.abs(a[1]-a[2])).slice(0,3),few=Math.min(w.prev.n,w.headlines.length)<10;if(few)return `<p class="small muted">${L(`前一週 ${w.prev.n} 則，這週 ${w.headlines.length} 則。有一週少於 10 則，所以不做比較。`,`${w.prev.n} headlines the week before, ${w.headlines.length} this week. One week has fewer than 10, so we do not compare them.`)}</p>`;return `<p><b>${L('和前一週比','Compared with the week before')}</b><br>${ch.length?ch.map(([k,a,b])=>`<span class="badge">${L(GT[k][0],GT[k][1])} ${b} → ${a} ${a>b?'▲':'▼'}</span>`).join(' '):L('各主題則數沒有變化。','No change in topic counts.')}</p><p class="small">${L(`前一週 ${w.prev.n} 則，這週 ${w.headlines.length} 則。`,`${w.prev.n} headlines the week before, ${w.headlines.length} this week.`)}</p>`};
const days=x=>`<details class="wdays"><summary>${L(`看這週的 ${x.d.length} 份日報`,`Show the ${x.d.length} daily report${x.d.length>1?'s':''}`)}</summary><div class="rlist">${x.d.map(b=>`<button type="button" data-rep="${esc(b.f)}"><b>${tw(b.run)}</b><span class="small">${L(`涵蓋 ${b.period[0].slice(5)} 到 ${b.period[1].slice(5)}・${b.n} 則`,`Covers ${b.period[0].slice(5)} to ${b.period[1].slice(5)} · ${b.n} headlines`)}</span></button>`).join('')}</div><div class="chart repbox" aria-live="polite" hidden></div></details>`;
const card=(m,k)=>{const x=W[m],w=x.w,su=add(m,6),H=w?.headlines||[],open=!w&&k===0;return `<article class="wkc"><h3>${L('週報','Week')} ${md(m)}–${md(su)}${open?` <span class="badge yellow">${L('本週進行中','In progress')}</span>`:''}</h3>${w?`<p class="small">${L('產生時間','Written')}${L('：',': ')}${tw(w.run)} · ${L(`${H.length} 則新聞，整理自 ${w.days.length} 天的日報`,`${H.length} headlines, from ${w.days.length} day${w.days.length>1?'s':''} of reports`)}</p>${H.length<3||!w.ai?`<p class="muted">${L('少於 3 則新聞，不足以看出趨勢，所以只列標題，不下結論。','Fewer than 3 headlines is not enough to show a trend, so we only list them.')}</p><ul>${H.map(h=>`<li><a href="${esc(/^https?:/i.test(h.url||'')?h.url:'#')}" target="_blank" rel="noopener">${esc(h.title)}</a> <span class="small">${esc(h.domain)}</span></li>`).join('')}</ul>`:`<p><span class="badge">${L('AI 推論','AI inference')}</span> <b>${L(w.ai.summary_zh,w.ai.summary_en)}</b></p><ul>${w.ai.points.slice(0,3).map(p=>`<li>${L(p.zh,p.en)} <span class="small">[${p.headlines.filter(i=>H[i-1]).map(i=>`<a href="${esc(H[i-1].url)}" target="_blank" rel="noopener">#${i}</a>`).join(' ')}]</span></li>`).join('')}</ul>${cmp(w)}<p class="notice">${L(`AI 產生（${esc(w.model)}）・則數由程式計算・未經人工審核`,`AI-generated (${esc(w.model)}) · counts by code · not reviewed by a person`)}</p>`}`:`<p class="muted">${open?L('這週結束後，Agent 會整理成週報。現在可以先看日報。','The Agent writes the weekly report after the week ends. For now, see the daily reports.'):L('這週的週報還沒產生，Agent 下次執行時會補上。','This weekly report is not written yet; the Agent will add it on its next run.')}</p>`}${days(x)}</article>`};
out+=sec('reports','歷史報告','Past reports',`<p class="small">${L('每週一份週報，日報收在裡面。舊報告都會保留，不會覆蓋。','One report per week, with the daily reports inside. Old reports are kept and never overwritten.')}</p>${ms.map(card).join('')}`,{zh:'歷史報告。每週一份週報，日報收在裡面，舊報告都會保留。',en:'Past reports. There is one report per week, with the daily reports inside. Old reports are always kept.'});}
// ---------- learning journey ----------
{const J=(D.journey?.members||[]).filter(m=>m.learned_zh&&m.learned_en),nm=r=>S.team.find(m=>m.role===r)||{};
const ST=[['12/06','每日 Agent 上線','Daily Agent goes live','開始每天自動抓新聞、產出簡報','It starts collecting news and writing a brief every day','自動化要先有固定規則，AI 才不會亂寫','Automation needs fixed rules first, or the AI writes whatever it likes'],['12/08','答案放到最前面','Answer first','加入介紹影片，把長文收進重點','Added the intro video and cut long text to key points','讀者先看結論，細節留給想深入的人','Readers want the answer first; details are for those who dig deeper'],['12/10','改成 9 頁','Rebuilt as 9 pages','依組員建議重排，並把來源分成 A／B／C 三級','Reordered from a teammate’s suggestions; sources graded A/B/C','來源可信度要讓讀者一眼看出','Readers should see at a glance how reliable a source is'],['12/11','新聞來源失效','News source failed','來源限流，加入備用來源並留下失敗紀錄','The source limited our requests, so we added backups and logged failures','免費資料來源一定要有備案','A free data source always needs a backup'],['12/12','收緊紅燈規則','Stricter red lights','發現 C 級來源會誤觸紅燈，改為不採計','C-grade sources could trigger a red light by mistake, so they no longer count','寧可少報，也不要誤報','Better to miss an alert than to raise a false one']];
out+=sec('journey','學習歷程','Learning journey',`<ol class="jt">${ST.map(([d,z,e,a,b,lz,le])=>`<li><span class="small">${d}</span><b>${L(z,e)}</b><span>${L(a,b)}</span>${lz?`<span class="jl">${L('學到：'+lz,'Learned: '+le)}</span>`:''}</li>`).join('')}</ol>`,{zh:'學習歷程。從每日 Agent 上線、網站改版，到新聞來源失效後加入備用來源。',en:'Learning journey. From launching the daily Agent and rebuilding the site, to adding backup sources when the news source failed.'});}
// ---------- glossary ----------
const GC={fin:['財務','Financial'],biz:['商業分析','Business'],data:['資料與技術','Data & tech']};
out+=sec('glossary','名詞解釋','Glossary',`<div class="gtool"><input id="gq" type="search" placeholder="🔍 利益率 / margin" aria-label="Search terms 搜尋名詞"><span class="tabs" id="gcat"><button type="button" data-c="" aria-pressed="true">${L('全部','All')}</button>${Object.entries(GC).map(([k,v])=>`<button type="button" data-c="${k}" aria-pressed="false">${L(...v)}</button>`).join('')}</span></div><div class="glc">${[...S.glossary].sort((a,b)=>(b.c==='fin')-(a.c==='fin')).map(g=>`<div class="gcard" data-c="${g.c||''}" data-q="${esc([g.zh,g.en,g.d_zh,g.d_en].join(' ').toLowerCase())}"><b>${L(g.zh,g.en)}</b><p>${L(g.d_zh,g.d_en)}</p>${g.f_zh?`<p class="gf"><span class="small">${L('公式','Formula')}</span><br>${L(g.f_zh,g.f_en)}</p><p class="small">${L('例','Example')}${L('：',': ')}${L(g.x_zh,g.x_en)}${cite(/FY2025 −4%/.test(g.x_zh)?['E070','E091']:['E091'])}</p>`:''}</div>`).join('')}</div><p class="muted" id="gnone" hidden>${L('找不到這個名詞。','No matching term.')}</p>`,{zh:'名詞解釋。可以搜尋或分類，財務名詞附公式和星巴克的實際數字。',en:'Glossary. Search or filter the terms. Financial terms come with a formula and real Starbucks numbers.'});
out=out.replace('<!--BMC-->',bmcHtml).replace('<!--HIST-->',trendsHtml+tlHtml);{const i=NAV.findIndex(n=>n[0]==='bmc');NAV.unshift(...NAV.splice(i,1));}
document.getElementById('app').innerHTML=out;
document.querySelectorAll('.chart svg[role="img"]').forEach(s=>{const w=document.createElement('div');w.className='svgx';s.before(w);w.appendChild(s)});
const PAGES=[['overview','01','總覽','Overview','每天讀懂北美的星巴克','Your daily read on Starbucks in North America',['hero','summary','keynum','sd','insight','week','aq','conclusion']],
['environment','02','外部環境','External environment','北美星巴克面對哪些外部壓力？','What outside pressures does Starbucks North America face?',['pestel']],
['competition','03','競爭分析','Competition','星巴克的競爭對手有哪些？','Who does Starbucks compete with?',['comp']],
['business-model','04','商業模式','Business model','星巴克怎麼創造價值，又怎麼把價值送到顧客手上？','How does Starbucks create value and deliver it to customers?',['bmc','audience']],
['financials','05','財務表現','Financials','星巴克北美的錢從哪裡來、花到哪裡去？','Where does Starbucks North America’s money come from, and where does it go?',['kpi','bi','chain']],
['updates','06','最新動態','Latest updates','最近發生了什麼，又牽動了哪裡？','What happened recently, and what did it affect?',['run','cross','today','reports','qtrend']],
['how-it-works','07','運作方式','How it works','這個網站怎麼每天自己更新？','How does this site update itself every day?',['agent','runlog','tiers']],
['team','08','團隊分工','Team','團隊分工','Team',['team','journey']],
['glossary','09','名詞解釋','Glossary','名詞解釋','Glossary',['glossary']]];
const GROUPS=[[null,['overview']],[['分析','Analysis'],['environment','competition','business-model','financials']],[['動態','Updates'],['updates']],[['關於本站','About this site'],['how-it-works','team','glossary']]];
{const app=document.getElementById('app'),hero=app.querySelector('.hero'),pg={};
PAGES.forEach(([id,n,zh,en,qz,qe,secs],k)=>{const d=document.createElement('div');d.className='page';d.dataset.page=id;d.innerHTML=`<div class="crumb">${n} ／ ${L(zh,en)}</div><h1 class="ph">${L(qz,qe)}</h1>${['team','glossary'].includes(id)?'':LEG}`;secs.forEach(sid=>{const el=sid==='hero'?hero:document.getElementById(sid);if(el)d.appendChild(el)});pg[id]=d});
const left=[...app.children];app.innerHTML='';PAGES.forEach(p=>app.appendChild(pg[p[0]]));left.forEach(e=>pg.overview.appendChild(e));
pg.overview.insertAdjacentHTML('beforeend',`<section id="pages"><h2>${L('各頁導覽','Explore the pages')}</h2><div class="pnav">${PAGES.slice(1,6).map(p=>`<a href="#${p[0]}"><b>${p[1]} ${L(p[2],p[3])} →</b><span>${L(p[4],p[5])}</span></a>`).join('')}</div></section>`);
PAGES.forEach((p,k)=>{const pv=PAGES[k-1],nx=PAGES[k+1];if(pv||nx)pg[p[0]].insertAdjacentHTML('beforeend',`<div class="nextp">${pv?`<a class="prevp" href="#${pv[0]}">← ${L('上一頁','Previous')}${L('：',': ')}${pv[1]} ${L(pv[2],pv[3])}</a>`:''}${nx?`<a href="#${nx[0]}">${L('下一頁','Next')}${L('：',': ')}${nx[1]} ${L(nx[2],nx[3])} →</a>`:''}</div>`)});}
const side=document.getElementById('side');side.innerHTML=GROUPS.map(([g,ids])=>`${g?`<div class="grp">${L(...g)}</div>`:''}${ids.map(id=>{const p=PAGES.find(x=>x[0]===id);return `<a href="#${id}" data-p="${id}"><span class="n">${p[1]}</span>${L(p[2],p[3])}</a>`}).join('')}`).join('');
const placeSide=()=>{const h=document.querySelector('header').getBoundingClientRect().height;side.style.top=h+'px'};placeSide();addEventListener('resize',placeSide);
const menuBtn=document.getElementById('menuBtn');menuBtn.onclick=()=>{const o=side.classList.toggle('open');menuBtn.setAttribute('aria-expanded',o)};
let curPage='overview';
const showPage=(h,keep)=>{const isP=PAGES.some(p=>p[0]===h),t=isP?null:(h&&document.getElementById(h)),page=isP?h:(t&&t.closest('.page')?.dataset.page)||'overview';curPage=page;
document.querySelectorAll('.page').forEach(d=>d.hidden=d.dataset.page!==page);side.querySelectorAll('a').forEach(a=>{a.classList.toggle('on',a.dataset.p===page);if(a.dataset.p===page)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current')});
const p=PAGES.find(x=>x[0]===page);document.title=(document.body.dataset.lang==='en'?p[3]:p[2])+'｜Daily Grind';side.classList.remove('open');menuBtn.setAttribute('aria-expanded','false');
if(keep)return;if(t){let a=t.closest('details');while(a){a.open=true;a=a.parentElement.closest('details')}requestAnimationFrame(()=>t.scrollIntoView({block:'start'}))}else window.scrollTo({top:0,behavior:'instant'})};
addEventListener('hashchange',()=>{try{stopSpeak()}catch(e){}showPage(decodeURIComponent(location.hash.slice(1)))});
showPage(decodeURIComponent(location.hash.slice(1)));
document.getElementById('langBtn').addEventListener('click',()=>setTimeout(()=>showPage(curPage,true),0));
{const io=new IntersectionObserver(es=>es.forEach(e=>{if(!e.isIntersecting)return;io.unobserve(e.target);const el=e.target,v=el.dataset.v,m=v.match(/[\d,.]+/);if(!m||matchMedia('(prefers-reduced-motion: reduce)').matches)return;const tgt=parseFloat(m[0].replace(/,/g,'')),dec=(m[0].split('.')[1]||'').length,com=m[0].includes(','),t0=performance.now();const f=t=>{const k=Math.min(1,(t-t0)/900),x=tgt*(1-Math.pow(1-k,3));let n=x.toFixed(dec);if(com)n=Number(n).toLocaleString('en-US');el.textContent=v.replace(m[0],n);if(k<1&&t-t0<1200)requestAnimationFrame(f);else el.textContent=v};requestAnimationFrame(f);setTimeout(()=>{el.textContent=v},1300)}),{threshold:.6});document.querySelectorAll('.cu').forEach(el=>io.observe(el));const io2=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){e.target.classList.add('go');io2.unobserve(e.target)}}),{threshold:.2});document.querySelectorAll('.kn2,.rt-wide,.rt-cards').forEach(el=>{el.classList.add('wait');io2.observe(el)})}
const SHORT={pestel:['PESTEL','PESTEL'],audience:['目標客群','Audience'],bmc:['BMC','BMC'],chain:['價值鏈與競爭','Value chain'],kpi:['財務與 KPI','KPIs'],aq:['AQ','AQ'],bi:['TP-BI','TP-BI'],today:['今日動態','Today'],trends:['新聞趨勢','News trends'],timeline:['時間軸','Timeline'],insight:['洞察','Insight'],agent:['Agent','Agent'],team:['團隊','Team'],glossary:['名詞','Glossary']};
(document.getElementById('nav')||{}).innerHTML=[['aq','總覽','Overview'],['bmc','生意模式','Business'],['pestel','顧客與環境','Customers'],['kpi','利潤','Profit'],['today','每日 Agent','Daily Agent'],['agent','可信度','Trust']].map(([id,zh,en])=>`<a href="#${id}">${L(zh,en)}</a>`).join('');
// footer
const evRows=Object.entries(EV).map(([i,e])=>`<tr><td>${esc(i)}</td><td><a href="${esc(/^https?:/i.test(e.url||'')?e.url:'#')}" target="_blank" rel="noopener">${esc(e.title)}</a></td><td>${esc(e.date)}</td></tr>`).join('');
{const box=document.getElementById('liveBox'),bar=document.getElementById('liveExp');if(box&&bar){new MutationObserver(()=>{bar.hidden=box.hidden||!box.querySelector('h3')||!!box.querySelector('.notice:only-child')}).observe(box,{childList:true,subtree:true,attributes:true});const stamp=()=>new Date(Date.now()+288e5).toISOString().slice(0,16).replace('T','_').replace(':','');const INAPP=/Line\/|FBAN|FBAV|FB_IAB|Instagram|MicroMessenger|; wv\)/i.test(navigator.userAgent),MOB=/Android|iPhone|iPad|iPod/i.test(navigator.userAgent),zhL=()=>document.body.dataset.lang==='zh';const note=(z,e)=>{let m=document.getElementById('expMsg');if(!m){m=document.createElement('p');m.id='expMsg';m.className='small';m.setAttribute('role','status');bar.appendChild(m)}m.textContent=zhL()?z:e};const INAPPMSG=['這個 App 內建的瀏覽器不能下載或列印。請點右上角選單，選「用瀏覽器開啟」（Chrome 或 Safari）。','This in-app browser cannot download or print. Use the menu to open the page in Chrome or Safari.'];document.getElementById('expMd').onclick=()=>{box.querySelectorAll('details').forEach(d=>d.open=true);const links=[...box.querySelectorAll('a[href^="http"]')].map((a,i)=>`${i+1}. [${a.textContent.trim()}](${a.href})`);const md=`# Daily Grind Agent run\n\n${box.innerText.trim()}\n\n## Links\n\n${links.join('\n')}\n\n---\nSource: ${location.origin+location.pathname} · exported ${stamp()} (Taiwan time)\n`;if(INAPP){note(...INAPPMSG);return}const fn=`daily-grind-agent-${stamp()}.md`;if(MOB&&navigator.canShare){try{const f=new File([md],fn,{type:'text/markdown'});if(navigator.canShare({files:[f]})){navigator.share({files:[f],title:fn}).catch(()=>{});note('已開啟分享選單，可以存到檔案或傳給自己。','Share menu opened: save to Files or send it to yourself.');return}}catch(e){}}const u=URL.createObjectURL(new Blob([md],{type:'text/markdown;charset=utf-8'}));const a=document.createElement('a');a.href=u;a.download=`daily-grind-agent-${stamp()}.md`;document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000)};document.getElementById('expPdf').onclick=()=>{if(INAPP){note(...INAPPMSG);return}box.querySelectorAll('details').forEach(d=>d.open=true);const pr=document.createElement('div');pr.id='prOnly';pr.innerHTML=box.innerHTML;document.body.appendChild(pr);document.body.classList.add('pl');const done=()=>{document.body.classList.remove('pl');pr.remove();window.removeEventListener('afterprint',done)};window.addEventListener('afterprint',done);window.print();setTimeout(()=>{if(!matchMedia('print').matches&&document.getElementById('prOnly'))done()},60000)}}}
document.getElementById('foot').innerHTML=`<p><b>${L('第 1 組 Daily Grind・課程：Business News and Analysis（BNA）・指導教授：駱世民','Group 1 Daily Grind · Course: Business News and Analysis (BNA) · Instructor: Prof. Shihmin Lo')}</b></p><section id="appendix" aria-labelledby="appx-h"><h2 id="appx-h">${L('附錄','Appendix')}</h2><p class="lead">${L('AI 使用揭露、資料來源與引用、學習歷程。','AI-use disclosure, data sources and citations, learning journey.')}</p><details><summary><span class="bd">A</span>${L('附錄 A｜AI 使用揭露','Appendix A · AI-use disclosure')}</summary><p>${L('本站初稿由 Google Gemini（gemini-3.1-flash-lite）依證據庫撰寫，網站程式由 Claude 與 Codex 協助撰寫。所有分析點都由程式檢查引用，並由負責組員用 ChatGPT、Gemini 或 Claude 對照原文複核。推論均標示為「推論」。首屏介紹影片由 Claude Code 協助製作，旁白為 Microsoft Edge 神經語音（透過非官方 edge-tts 套件產生），內容由組員查核。語音導覽的英文為 Microsoft Edge 英國男聲 Ryan，中文為 Windows 內建台灣女聲 Yating，都是合成語音。每日簡報由 Gemini 產生，未經人工審核。團隊頁的成員自我介紹影片用 D-ID 製作（AI 虛擬人像與語音），內容由成員本人撰寫。','First drafts were written by Google Gemini (gemini-3.1-flash-lite) from the evidence store; site code was written with help from Claude and Codex. Every point was checked automatically for citations and reviewed by the responsible member against the sources using ChatGPT, Gemini or Claude. Inferences are labeled. The intro video was made with help from Claude Code; its narration is a Microsoft Edge neural voice generated through the unofficial edge-tts package, and the team checked its content. The audio guide uses synthetic voices: Microsoft Edge Ryan (British male) and Windows Yating (Taiwan female). The daily brief is written by Gemini and is not reviewed by a person. Members\u2019 self-introduction videos on the Team page were made with D-ID (AI avatar and voice); each member wrote their own script.')}</p></details><details><summary><span class="bd">B</span>${L(`附錄 B｜資料來源與引用（${Object.keys(EV).length} 筆證據）`,`Appendix B · Data sources and citations (${Object.keys(EV).length} evidence items)`)}</summary><div class="tablewrap"><table><thead><tr><th style="width:70px">ID</th><th>${L('文件','Document')}</th><th style="width:110px">${L('日期','Date')}</th></tr></thead><tbody>${evRows}</tbody></table></div><p>${L('另引用：GDELT DOC 2.0 API、SEC EDGAR、Dutch Bros／RBI／Inspire Brands／McDonald\'s 官方資料。框架：Osterwalder & Pigneur (2010) Business Model Generation；Aguilar (1967) PESTEL；Porter (1985) Competitive Advantage。','Also: GDELT DOC 2.0 API, SEC EDGAR, official Dutch Bros / RBI / Inspire Brands / McDonald\'s releases. Frameworks: Osterwalder & Pigneur (2010) Business Model Generation; Aguilar (1967) PESTEL; Porter (1985) Competitive Advantage.')}</p></details><div class="jl"><a href="#journey"><span class="bd">C</span>${L('附錄 C｜學習歷程（在 08 團隊分工）','Appendix C · Learning journey (on 08 Team)')}<span class="go" aria-hidden="true">→</span></a></div></section><p>${L('版權聲明：Starbucks 及其他公司名稱與商標屬各自所有人；財報資料來自 SEC 公開申報；新聞內容版權屬原媒體。本站為課程作業，非商業用途。','Copyright: Starbucks and other names and trademarks belong to their owners; financial data are public SEC filings; news content belongs to the original publishers. Course project, non-commercial.')}</p><p>${L('資料建置時間','Data built')}${L('：',': ')} ${esc(D.built_at)}</p>`;
// interactions
document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>{document.querySelectorAll('[data-tab]').forEach(x=>x.setAttribute('aria-selected',x===b));document.querySelectorAll('[data-panel]').forEach(p=>p.hidden=p.dataset.panel!==b.dataset.tab)});
const det=document.getElementById('bmcDetail');
{let gc='';const gq=document.getElementById('gq'),run=()=>{let q=gq.value.trim().toLowerCase().replace(/[营业润门销额费运资产务财报价单数长来会员结构计获净毛]/g,c=>({营:'營',业:'業',润:'潤',门:'門',销:'銷',额:'額',费:'費',运:'運',资:'資',产:'產',务:'務',财:'財',报:'報',价:'價',单:'單',数:'數',长:'長',来:'來',会:'會',员:'員',结:'結',构:'構',计:'計',获:'獲',净:'淨',毛:'毛'})[c]);[['利潤率','利益率'],['獲利率','利益率'],['淨利率','利益率'],['來客','來客數'],['客單','客單價'],['同店銷售額','同店銷售']].forEach(([x,y])=>{if(q.includes(x)&&!q.includes(y))q=q.split(x).join(y)});let n=0;document.querySelectorAll('#glossary .gcard').forEach(c=>{const on=(!gc||c.dataset.c===gc)&&(!q||c.dataset.q.includes(q));c.hidden=!on;n+=on});document.getElementById('gnone').hidden=n>0};gq.oninput=run;document.querySelectorAll('#gcat button').forEach(b=>b.onclick=()=>{gc=b.dataset.c;document.querySelectorAll('#gcat button').forEach(x=>x.setAttribute('aria-pressed',x===b));run()})}
const relate=k=>document.querySelectorAll('#bmcGrid .cell').forEach(c=>{const b=c.dataset.block;c.classList.toggle('rel',!!k&&BREL[k].includes(b));c.classList.toggle('far',!!k&&b!==k&&!BREL[k].includes(b))});

const pick=cell=>{document.querySelectorAll('#bmcGrid .cell').forEach(c=>c.classList.toggle('sel',c===cell));const k=cell.dataset.block,b=D.bmc?.blocks?.[k],ps=ALL.filter(p=>(p.bmc||[]).includes(k));const ky=D.bmc?.keys?.[k];det.innerHTML=`<h3><span class="bi">${BIC[k]}</span>${L(...BL[k])}</h3>${ky?`<p class="keyline big1"><b>${L(ky.zh,ky.en)}</b></p>`:''}${b?`<details class="note"><summary>${L('ⓘ 年報原文怎麼說','ⓘ What the annual report says')}</summary><p class="small">${L(b.zh,b.en)}${(b.src||[]).map(x=>chip(TIER(x.url),x.url,x.zh,x.en,x.url)).join('')}</p></details>`:''}${ps.length?`<h4 class="sub">${L('重點','Key points')}</h4>`:''}${ps.length?ps.slice(0,3).map(p=>pt({...p,bmc:[]})).join('')+(ps.length>3?`<details class="more"><summary>${L(`其餘 ${ps.length-3} 則`,`${ps.length-3} more`)}</summary>${ps.slice(3).map(p=>pt({...p,bmc:[]})).join('')}</details>`:''):`<p class="muted">${L('尚無連結的分析','No linked points yet')}</p>`}`;{const g=document.getElementById('bmcGrid');if(cell.offsetWidth>g.offsetWidth*0.8){const r=det.getBoundingClientRect();if(r.top>innerHeight-120||r.top<60)det.scrollIntoView({behavior:'smooth',block:'start'})}}};
document.querySelectorAll('#bmcGrid .cell').forEach(c=>{c.onclick=()=>pick(c);c.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();pick(c)}}});
document.querySelectorAll('[data-side]').forEach(b=>b.onclick=()=>{document.querySelectorAll('[data-side]').forEach(x=>x.setAttribute('aria-pressed',x===b));const s=b.dataset.side;document.querySelectorAll('#bmcGrid .cell').forEach(c=>c.classList.toggle('dim',s!=='all'&&!(s==='left'?LEFT:RIGHT).includes(c.dataset.block)))});
const SYN=[['earnings',['財報','財務報表','財務報告','季報','營收','獲利','業績','financial report','financial','earnings','revenue','results','profit','sales']],['closures',['關店','關閉','裁員','重組','store closures','closures','closure','closing','close','layoff','layoffs','restructuring']],['labor',['工會','罷工','員工','勞工','union','unions','strike','workers','worker','barista','baristas','labor']],['menu',['菜單','產品','新品','飲品','價格','menu','drink','drinks','price','prices','launch']],['digital',['數位','會員','點餐','app','rewards','digital','mobile order','loyalty']],['strategy',['高層','執行長','策略','ceo','niccol','executive','strategy','leadership']],['intl',['國際','中國','海外','china','international','global']],[null,['競爭','對手','competitor','competitors','rival','rivals','dunkin','dutch bros','tim hortons','mcdonald']]];
const matchQ=(a,s)=>{const t=a.title.toLowerCase();const g=SYN.find(([k,ws])=>ws.includes(s));if(!g)return s.split(/\s+/).every(w=>t.includes(w));return (g[0]&&a.tags.includes(g[0]))||g[1].filter(x=>/^[a-z ]+$/.test(x)).some(x=>new RegExp('\\b'+x+'\\b').test(t))};
let shown=5;const renderLog=()=>{const q=fq.value,t=ft.value,s=fs.value.trim().toLowerCase(),list=D.glog.filter(a=>(!q||a.quarter===q)&&(!t||a.tags.includes(t))&&(!s||matchQ(a,s))).sort((a,b)=>b.date.localeCompare(a.date));fcount.textContent=`${list.length} / ${D.glog.length}`;loglist.innerHTML=list.slice(0,shown).map(a=>`<li><span class="small">${esc(a.date.slice(0,4)+'-'+a.date.slice(4,6)+'-'+a.date.slice(6))} · ${esc(a.domain)}</span><br><a href="${esc(/^https?:/i.test(a.url||'')?a.url:'#')}" target="_blank" rel="noopener nofollow">${esc(ct(a.title))}</a> ${a.tags.map(k=>`<span class="badge">${L(GT[k][0],GT[k][1])}</span>`).join(' ')}</li>`).join('');more.hidden=list.length<=shown};
const fq=document.getElementById('fq'),ft=document.getElementById('ft'),fs=document.getElementById('fs'),fcount=document.getElementById('fcount'),loglist=document.getElementById('loglist'),more=document.getElementById('more');[fq,ft].forEach(x=>x.onchange=()=>{shown=5;renderLog()});fs.oninput=()=>{shown=5;renderLog()};more.onclick=()=>{shown+=10;renderLog()};renderLog();
// today / live handlers
document.addEventListener('click',e=>{const j=e.target.closest('[data-jump]');if(!j)return;const c=document.querySelector(`#bmcGrid .cell[data-block="${j.dataset.jump}"]`);if(c){location.hash='bmc';pick(c)}});
document.querySelectorAll('[data-rep]').forEach(b=>b.onclick=async()=>{const box=b.closest('.wdays').querySelector('.repbox');document.querySelectorAll('[data-rep]').forEach(x=>x.setAttribute('aria-pressed',x===b));box.hidden=false;box.innerHTML=`<p class="muted">${L('載入中…','Loading…')}</p>`;try{const r=await fetch('agent/data/briefs/'+b.dataset.rep);if(!r.ok)throw 0;const d=await r.json(),H=d.headlines,ai=d.ai,st=STN[ai?.stance];box.innerHTML=`<h3>${L('報告','Report')} ${esc(d.run_tw)}</h3><p class="small">${L('執行時間（台灣）','Run (Taiwan time)')}${L('：',': ')}${esc(d.run_tw)} · ${L('涵蓋期間','Period')}${L('：',': ')}${esc(d.period[0])} – ${esc(d.period[1])} · ${L('來源','Source')}${L('：',': ')}${esc(H[0]?.via||'GDELT')}</p>${ai?`<p>${st?`<span class="badge ${st[2]}">${L(st[0],st[1])}</span> `:''}<b>${L(ai.summary_zh,ai.summary_en)}</b></p><ul>${ai.points.map(p=>`<li>${L(p.zh,p.en)} <span class="small">[${p.headlines.filter(i=>H[i-1]).map(i=>`<a href="${esc(H[i-1].url)}" target="_blank" rel="noopener">#${i}</a>`).join(' ')}]</span></li>`).join('')}</ul><p class="notice">${L(`AI 產生（${esc(d.model||'')}）・未經人工審核`,`AI-generated (${esc(d.model||'')}) · not reviewed by a person`)}</p>`:`<p class="notice">${L('這次沒有 AI 解讀。','No AI reading in this run.')}</p>`}<details><summary>${L(`看 ${H.length} 則標題`,`Show ${H.length} headlines`)}</summary>${headList(H)}</details>`}catch(e){box.innerHTML=`<p class="notice">${L('這份報告暫時打不開，請稍後再試。','This report could not be opened. Please try again later.')}</p>`}});
{const dl=document.getElementById('mdlg');if(dl){document.querySelectorAll('.mopen').forEach(b=>b.onclick=()=>{document.getElementById('mbody').innerHTML=document.getElementById('mp-'+b.dataset.m).innerHTML;dl.showModal()});const cl=()=>{document.getElementById('mbody').innerHTML='';dl.close()};dl.querySelector('.mclose').onclick=cl;dl.onclick=e=>{if(e.target===dl)cl()};dl.addEventListener('cancel',()=>{document.getElementById('mbody').innerHTML=''})}}
document.addEventListener('click',e=>{const b=e.target.closest&&e.target.closest('.ytb');if(!b)return;const f=document.createElement('iframe');f.src='https://www.youtube-nocookie.com/embed/'+b.dataset.yt+'?autoplay=1&rel=0';f.allow='autoplay; encrypted-media; picture-in-picture; fullscreen';f.allowFullscreen=true;f.title=b.getAttribute('aria-label');b.replaceWith(f)});
const liveBtn=document.getElementById('liveBtn'),liveMsg=document.getElementById('liveMsg'),liveBox=document.getElementById('liveBox');let liveAt=0;
// quick reading: the team's fixed text per topic [meaning zh, en, watch zh, en, evidence]
const QR={earnings:['營收在成長，但利潤還沒完全回來：營業利益率 12.0%，FY2024 是 19.8%。','Sales are growing, but profit may take longer to return: operating margin is 12.0%, against 19.8% in FY2024.','下一季營業利益率有沒有高於 12.0%','Whether operating margin rises above 12.0% next quarter',['E091']],
closures:['關掉表現差的店，可能讓利益率變好，但也可能流失部分營收。','Closing weak stores could lift margin, but could also cost some sales.','自營門市數（現在 10,902 家）和同店銷售','Company-operated store count (now 10,902) and comparable sales',['E038']],
labor:['人力是改革的最大投資，FY2026 用掉約 1.8 個百分點的利益率；勞資條件改變，可能再推高成本。','Labor is the plan’s biggest investment and used about 1.8 points of margin in FY2026; new labor terms could raise costs further.','門市營運費用占北美營收有沒有超過 51.5%','Whether store operating costs go above 51.5% of North America revenue',['E091','E024']],
menu:['新品可能帶動顧客多點、多來；FY2026 客單價 +3.0%、來客數 +3.6%。','New products could bring more visits and bigger orders; in FY2026 average ticket rose 3.0% and transactions 3.6%.','下一季客單價和來客數能不能一起成長','Whether ticket and transactions both keep growing next quarter',['E091']],
digital:['外送和數位點餐讓購買更方便，可能推高客單價；年報提到外送是 FY2026 客單價成長的原因之一。','Delivery and digital ordering make buying easier and could lift ticket; the annual report lists delivery among the reasons ticket grew in FY2026.','外送成長有沒有帶來利潤，而不只是營收','Whether delivery growth adds profit, not just sales',['E091']],
intl:['這是北美以外的消息，對北美門市的直接影響可能不大。','This is news from outside North America, so the direct effect on North American stores may be small.','有沒有影響全公司的投資方向','Whether it changes where the company invests',[]],
strategy:['高層或策略變動，可能改變 Back to Starbucks 的做法和速度。','Leadership or strategy changes could alter the direction or pace of Back to Starbucks.','公司有沒有正式公告（SEC 8-K）','Whether the company files an official notice (SEC 8-K)',[]]};
const showLive=(raw,okFetch)=>{let hs=raw.filter(keepNA),saved=false;if(!hs.length&&DB?.headlines?.length){saved=true;hs=DB.headlines.filter(keepNA)}
const now=new Date().toLocaleString(body.dataset.lang==='zh'?'zh-TW':'en-GB'),cnt=Object.keys(GT).map(k=>[k,hs.filter(h=>h.tags.includes(k)).length]).filter(x=>x[1]).sort((a,b)=>b[1]-a[1]),top=cnt[0],ks=cnt.slice(0,2).map(x=>x[0]),uniq=a=>[...new Set(a)],bl=uniq(ks.flatMap(k=>(TMAP[k]||[[]])[0])),pe=uniq(ks.map(k=>PLT[(TMAP[k]||[])[1]]).filter(Boolean)),fi=uniq(bl.map(b=>FINM[b]).filter(Boolean)),tagged=hs.filter(h=>h.tags.length).length;
const bd=(a,f)=>a.length?a.map(x=>`<span class="badge">${L(...f(x))}</span>`).join(''):`<span class="small muted">${L('沒有直接關聯','No direct link')}</span>`;
liveBox.hidden=false;liveBox.innerHTML=`<h3>${L('本次執行結果','Result of this run')}</h3><p class="small">${L('執行時間','Run at')}${L('：',': ')}${esc(now)} · ${saved?L(`涵蓋期間：Agent 保存的新聞（台灣時間 ${tw(DB.run,1)} 更新，近 7 天）`,`Period: the Agent’s saved news (updated ${tw(DB.run,1)} Taiwan time, last 7 days)`):L('涵蓋期間：最近 24 小時','Period: last 24 hours')}</p>${saved?`<p class="notice">${okFetch?L('最近 24 小時沒有新的經營新聞，改為分析 Agent 已保存的新聞。','No new business headlines in the last 24 hours, so this run analyses the Agent’s saved news.'):L('即時來源現在沒有回應，改為分析 Agent 已保存的新聞。','The live source did not respond, so this run analyses the Agent’s saved news.')}</p>`:''}<p class="keyline"><b>${top?L(`${hs.length} 則新聞中，最多的是「${GT[top[0]][0]}」（${top[1]} 則）`,`Of ${hs.length} headlines, the top topic is “${GT[top[0]][1]}” (${top[1]})`):L(`${hs.length} 則新聞都和經營主題無關，答案不變。`,`None of the ${hs.length} headlines match a business topic; the answer stays the same.`)}</b></p>${top?`<div class="qr"><h4>${L('快速解讀','Quick reading')}</h4>${ks.map(k=>{const q=QR[k],hh=hs.filter(h=>h.tags.includes(k));return `<div class="qi"><b>${L(GT[k][0],GT[k][1])}</b><dl><dt>${L('發生什麼','What happened')}</dt><dd>${hh.slice(0,2).map(h=>`<a href="${esc(/^https?:/i.test(h.url||'')?h.url:'#')}" target="_blank" rel="noopener nofollow">${esc(ct(h.title))}</a>`).join('<br>')}${hh.length>2?` <span class="small">${L(`等 ${hh.length} 則`,`and ${hh.length-2} more`)}</span>`:''}</dd><dt>${L('可能代表','What it may mean')}</dt><dd>${L(q[0],q[1])}${cite(q[4])}</dd><dt>${L('接下來看','What to watch')}</dt><dd>${L(q[2],q[3])}</dd></dl></div>`}).join('')}${DB?.ai&&DB.ai.stance!=='unrelated'?`<p class="xi"><b>${L(`Agent 最近一次 AI 分析（${esc(DB.date)}）`,`The Agent’s latest AI analysis (${esc(DB.date)})`)}</b> ${L(DB.ai.summary_zh,DB.ai.summary_en)}</p>`:''}</div><p class="small"><b>${L('影響了哪裡','What it affects')}</b></p><div class="xg"><div class="xc"><div class="small">① <a href="#environment">${L('外部環境','External environment')} →</a></div>${bd(pe,x=>PF6[x])}</div><div class="xc"><div class="small">② <a href="#business-model">${L('商業模式','Business model')} →</a></div>${bd(bl,x=>BL[x])}</div><div class="xc"><div class="small">③ <a href="#financials">${L('財務表現','Financials')} →</a></div>${bd(fi,x=>FINT[x])}</div></div><p class="small">${L(`${tagged} 則對應到經營主題，其餘 ${hs.length-tagged} 則多為優惠或生活新聞。財務數字是 FY2026 全年，不是這些新聞造成的結果。`,`${tagged} headlines match a business topic; the other ${hs.length-tagged} do not. Financial figures are FY2026 full year, not a result of this news.`)}</p>`:''}<details><summary>${L('看標題','Show headlines')}</summary>${headList(hs)}</details><p class="notice">${L('新聞由程式依關鍵字分類，未經人工查證；「可能代表」是團隊預先寫好的推論，不是 AI 即時產生。','Headlines are tagged by keyword rules and not checked by a person. “What it may mean” is an inference written in advance by the team, not live AI.')}</p>`};
const GATE='https://dg-gate.tina7s2688.workers.dev/';/* Cloudflare Worker URL; empty = no lock */
if(GATE&&localStorage.getItem('dgGate')!=='1'){const rb=liveBtn.closest('.runbox'),zh=()=>body.dataset.lang==='zh';const g=document.createElement('div');g.className='gate';g.hidden=true;g.innerHTML=`<label for="gateId">🔒 ${L('修課同學請輸入學號；老師請輸入教職員編號','Students: enter your student ID. Teacher: enter your staff ID')}</label><div><input id="gateId" autocomplete="off" inputmode="text" maxlength="20"><button type="button" id="gateGo">${L('解鎖','Unlock')}</button></div><p class="small" id="gateMsg">${L('只用來確認是否為修課成員，不會儲存。','Used only to check course membership; not stored.')}</p>`;rb.after(g);
const go=async()=>{const id=gateId.value.trim();if(!id)return;gateMsg.textContent=zh()?'確認中…':'Checking…';let ok=null;try{const r=await fetch(GATE,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id})});ok=(await r.json()).ok===true}catch(e){ok=null}
if(ok===false){gateMsg.textContent=zh()?'不在修課名單中，請確認學號。':'Not on the course list. Please check your ID.';return}
if(ok)localStorage.setItem('dgGate','1');g.remove();rb.removeEventListener('click',cap,true);liveBtn.click()};
const cap=e=>{if(!e.target.closest('#liveBtn'))return;e.stopPropagation();e.preventDefault();g.hidden=false;gateId.focus()};rb.addEventListener('click',cap,true);gateGo.onclick=go;gateId.onkeydown=e=>{if(e.key==='Enter')go()}}
liveBtn.onclick=async()=>{if(Date.now()-liveAt<10000){liveMsg.textContent=body.dataset.lang==='zh'?'請稍等 10 秒再試（GDELT 限制每 5 秒一次）。':'Please wait 10 seconds (GDELT allows one request every 5 seconds).';return}liveAt=Date.now();liveBtn.disabled=true;liveMsg.textContent=body.dataset.lang==='zh'?'抓取中…':'Fetching…';
try{const u='https://api.gdeltproject.org/api/v2/doc/doc?'+new URLSearchParams({query:'starbucks sourcelang:english',mode:'artlist',maxrecords:'150',timespan:'24h',sort:'datedesc',format:'json'});const get=async()=>{const ac=new AbortController(),tm=setTimeout(()=>ac.abort(),8000);try{const r=await fetch(u,{signal:ac.signal});if(!r.ok)throw new Error('HTTP '+r.status);return JSON.parse(await r.text())}finally{clearTimeout(tm)}};let j;try{j=await get()}catch(e1){liveMsg.textContent=body.dataset.lang==='zh'?'GDELT 忙碌中，6 秒後自動重試…':'GDELT is busy; retrying in 6 seconds…';await new Promise(r=>setTimeout(r,6000));j=await get()}const seen=new Set(),hs=[];for(const a of j.articles||[]){const t=(a.title||'').trim();if(!t||seen.has(t.toLowerCase())||!/starbucks/i.test(t))continue;seen.add(t.toLowerCase());hs.push({title:t,url:a.url,domain:a.domain,c:a.sourcecountry||'',date:a.seendate||'',tags:tagOf(t)})}
showLive(hs,true)}
catch(err){showLive([],false)}finally{liveBtn.disabled=false;liveMsg.textContent=''}};
// language + theme
const body=document.body,langBtn=document.getElementById('langBtn'),setLang=l=>{body.dataset.lang=l;document.documentElement.lang=l==='zh'?'zh-Hant':'en';langBtn.textContent=l==='zh'?'English':'中文';try{localStorage.setItem('dg-lang',l)}catch(e){}};langBtn.onclick=()=>{stopSpeak();setLang(body.dataset.lang==='zh'?'en':'zh')};try{setLang(localStorage.getItem('dg-lang')||'en')}catch(e){setLang('en')}
document.getElementById('themeBtn').onclick=()=>{const root=document.documentElement,dark=root.dataset.theme?root.dataset.theme==='dark':matchMedia('(prefers-color-scheme: dark)').matches;root.dataset.theme=dark?'light':'dark';try{localStorage.setItem('dg-theme',root.dataset.theme)}catch(e){}};try{document.documentElement.dataset.theme=localStorage.getItem('dg-theme')||'light'}catch(e){document.documentElement.dataset.theme='light'}
// audio guide (Web Speech API): EN British male, zh Taiwan Yating
const synth=window.speechSynthesis,audioBtn=document.getElementById('audioBtn');let queue=[],speaking=false;
const voiceFor=l=>{const vs=synth?synth.getVoices():[];if(l==='zh')return vs.find(v=>/yating/i.test(v.name))||vs.find(v=>/zh[-_]TW/i.test(v.lang)&&/hanhan|hsiao|yu|female|mei/i.test(v.name))||vs.find(v=>/zh[-_]TW/i.test(v.lang));return vs.find(v=>/en[-_]GB/i.test(v.lang)&&/\bmale|george|ryan|daniel|thomas|arthur/i.test(v.name)&&!/female/i.test(v.name))||vs.find(v=>/en[-_]GB/i.test(v.lang))||vs.find(v=>/^en/i.test(v.lang))};
// recorded voice first (same voice on every device); browser voice only if the text has no recording
const AUD=new Set(D.audio||[]),hsh=t=>{let h=5381;for(let i=0;i<t.length;i++)h=(h*33+t.charCodeAt(i))>>>0;return h.toString(16)},player=new Audio();
const stopSpeak=()=>{queue=[];speaking=false;player.onended=player.onerror=null;player.pause();if(synth)synth.cancel();audioBtn.setAttribute('aria-pressed','false');document.querySelectorAll('.listen').forEach(b=>b.setAttribute('aria-pressed','false'))};
const speakTts=(t,l)=>{if(!synth){sayNext();return}const u=new SpeechSynthesisUtterance(t);u.lang=l==='zh'?'zh-TW':'en-GB';const v=voiceFor(l);if(v)u.voice=v;u.rate=l==='zh'?1:0.95;u.onend=()=>{if(speaking)sayNext()};synth.speak(u)};
const sayNext=()=>{if(!queue.length){stopSpeak();return}const s=queue.shift(),l=body.dataset.lang,t=s.dataset[l==='zh'?'sayZh':'sayEn'],f=l+'_'+hsh(t);s.scrollIntoView({behavior:'smooth'});if(!AUD.has(f)){speakTts(t,l);return}let done=false;const fb=()=>{if(!done&&speaking){done=true;player.onended=player.onerror=null;speakTts(t,l)}};player.onended=()=>{done=true;sayNext()};player.onerror=fb;player.src='media/audio/'+f+'.mp3';player.play().catch(fb)};
const start=list=>{stopSpeak();queue=list.filter(x=>x.dataset.sayZh);speaking=true;sayNext()};
audioBtn.onclick=()=>{if(speaking){stopSpeak();return}audioBtn.setAttribute('aria-pressed','true');start([...document.querySelectorAll('section[data-say-zh]')].filter(x=>!x.closest('.page[hidden]')))};
document.querySelectorAll('.listen').forEach(b=>b.onclick=()=>{if(b.getAttribute('aria-pressed')==='true'){stopSpeak();return}start([document.getElementById(b.dataset.say)]);b.setAttribute('aria-pressed','true')});
if(synth)synth.onvoiceschanged=()=>{};
// ---- charts (Chart.js, loaded from cdnjs) ----
const cssv=n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim()||'#888';
let posChart=null,qChart=null;
const drawPos=()=>{const cv=document.getElementById('posMap');if(!cv)return;if(!window.Chart){const f=document.getElementById('posFallback');f.hidden=false;f.textContent=document.body.dataset.lang==='en'?'The chart library did not load. See the table above.':'圖表元件沒有載入，請看上方比較表。';return}
if(posChart)posChart.destroy();const en=document.body.dataset.lang==='en',ink=cssv('--ink'),mu=cssv('--muted'),ln=cssv('--line'),gr=cssv('--green');
const quad={id:'quad',beforeDatasetsDraw(c){const{ctx,chartArea:a,scales:{x,y}}=c,X=x.getPixelForValue(5),Y=y.getPixelForValue(2.5);ctx.save();ctx.strokeStyle=mu;ctx.setLineDash([5,5]);ctx.beginPath();ctx.moveTo(X,a.top);ctx.lineTo(X,a.bottom);ctx.moveTo(a.left,Y);ctx.lineTo(a.right,Y);ctx.stroke();ctx.setLineDash([]);ctx.fillStyle=mu;ctx.font='12px sans-serif';const T=(t,px,py,al)=>{ctx.textAlign=al;ctx.fillText(t,px,py)};const sm=a.right-a.left<520;if(sm)ctx.font='11px sans-serif';const q=sm?(en?['Neighborhood','Third place','Fast & cheap','Drive-thru']:['社區型','第三空間型','快速低價型','得來速型']):en?['Neighborhood: low price × high space','Third place: high price × high space','Fast & cheap: low price × low space','Drive-thru: high price × low space']:['社區型｜低價 × 高空間','第三空間型｜高價 × 高空間','快速低價型｜低價 × 低空間','得來速型｜高價 × 低空間'];T(q[0],a.left+6,a.top+14,'left');T(q[1],a.right-6,a.top+14,'right');T(q[2],a.left+6,a.bottom-8,'left');T(q[3],a.right-6,a.bottom-8,'right');ctx.restore()},
afterDatasetsDraw(c){const{ctx}=c,m=c.getDatasetMeta(0);ctx.save();ctx.font='bold 13px sans-serif';ctx.fillStyle=ink;m.data.forEach((p,i)=>{ctx.textAlign=RIV[i].price>5.3?'right':'left';ctx.fillText(RIV[i].n,p.x+(RIV[i].price>5.3?-12:12),p.y+4)});ctx.restore()}};
posChart=new Chart(document.getElementById('posMap'),{type:'scatter',data:{datasets:[{data:RIV.map(r=>({x:r.price,y:spc(r)+(r.n==='McCaf\u00e9'?-0.2:r.n.startsWith('Dunkin')?0.2:0)})),pointRadius:RIV.map(r=>r.me?11:8),pointHoverRadius:RIV.map(r=>r.me?13:10),backgroundColor:RIV.map(r=>r.me?gr:'#547da5'),borderColor:'#fff',borderWidth:2}]},
options:{maintainAspectRatio:false,animation:{duration:600},plugins:{legend:{display:false},tooltip:{callbacks:{label:c=>`${RIV[c.dataIndex].n}: ${en?'price':'價格'} ${RIV[c.dataIndex].pz[en?1:0]}, ${en?'space':'空間'} ${spc(RIV[c.dataIndex])}/4`}}},
scales:{x:{min:3.9,max:5.8,title:{display:true,text:en?'← cheaper    Price (U.S. tall hot latte, split at $5)    pricier →':'← 價格低　　價格（美國中杯熱拿鐵，分界 $5）　　價格高 →',color:mu},ticks:{callback:v=>'$'+Number(v).toFixed(1),color:mu},grid:{color:ln}},y:{min:-0.6,max:4.6,title:{display:true,text:en?'Space experience (0–4)':'空間體驗（0–4 分）',color:mu},ticks:{stepSize:1,color:mu},grid:{color:ln}}},
onClick:(e,els)=>{if(els.length)pickRiv(els[0].index)}},plugins:[quad]})};
const pickRiv=i=>{const c=document.getElementById('posCard');if(c)c.innerHTML=posCard(i)};
// quarterly trend
const QS=[...new Set(D.glog.map(a=>a.quarter))].sort();
const qSel=document.getElementById('qSel');if(qSel){qSel.innerHTML=QS.map(q=>`<option value="${q}">${q.replace('Q',' Q')}</option>`).join('');qSel.value=QS[QS.length-1];qSel.onchange=()=>drawQ()}
const drawQ=()=>{if(!qSel)return;const en=document.body.dataset.lang==='en',q=qSel.value,k=QS.indexOf(q),pq=QS[k-1],cnt=qq=>Object.fromEntries(Object.keys(GT).map(t=>[t,D.glog.filter(a=>a.quarter===qq&&a.tags.includes(t)).length])),c=cnt(q),p=pq?cnt(pq):{},n=D.glog.filter(a=>a.quarter===q).length;
const keys=Object.keys(GT).filter(t=>c[t]||p[t]).sort((a,b)=>c[b]-c[a]),zero=Object.keys(GT).filter(t=>!c[t]&&!p[t]);
const top=keys[0],up=keys.filter(t=>pq).sort((a,b)=>(c[b]-(p[b]||0))-(c[a]-(p[a]||0)))[0];
document.getElementById('qText').innerHTML=`<span class="badge next">${L('計算','Calculation')}</span> ${top?L(`${q.replace('Q',' 第 ')} 季共 ${n} 則；最多的是「${GT[top][0]}」（${c[top]} 則）${pq&&up?`；比上一季增加最多的是「${GT[up][0]}」（${c[up]-(p[up]||0)>=0?'+':''}${c[up]-(p[up]||0)}）`:''}。`,`${q}: ${n} headlines; the largest topic is ${GT[top][1]} (${c[top]})${pq&&up?`; the biggest rise vs last quarter is ${GT[up][1]} (${c[up]-(p[up]||0)>=0?'+':''}${c[up]-(p[up]||0)})`:''}.`):L('這一季沒有新聞。','No headlines this quarter.')}${n<10?` <span class="hot">${L(`本季只有 ${n} 則新聞，數量偏少，趨勢僅供參考。`,`Only ${n} headlines this quarter, so read the trend with care.`)}</span>`:''}`;
document.getElementById('qZero').textContent=zero.length?(en?'No headlines in either quarter: ':'本季與上一季都沒有新聞的類別：')+zero.map(t=>GT[t][en?1:0]).join(en?', ':'、'):'';
if(!window.Chart)return;if(qChart)qChart.destroy();const mu=cssv('--muted'),ln=cssv('--line');
qChart=new Chart(document.getElementById('qChart'),{type:'bar',data:{labels:keys.map(t=>{const d=c[t]-(p[t]||0);return `${GT[t][en?1:0]}  ${pq?(d>0?'▲'+d:d<0?'▼'+(-d):'＝'):''}`}),datasets:[{label:pq?(en?'Previous quarter ':'上一季 ')+pq:'',data:keys.map(t=>p[t]||0),backgroundColor:'#b9c4bf'},{label:(en?'This quarter ':'本季 ')+q,data:keys.map(t=>c[t]),backgroundColor:cssv('--green')}]},options:{indexAxis:'y',maintainAspectRatio:false,plugins:{legend:{labels:{color:mu}}},scales:{x:{ticks:{color:mu,precision:0},grid:{color:ln},title:{display:true,text:en?'Headlines':'新聞則數',color:mu}},y:{ticks:{color:mu},grid:{display:false}}}}});
document.getElementById('qChart').parentElement.style.height=Math.max(160,keys.length*44+70)+'px'};
const drawAll=()=>{drawPos();drawQ()};
if(document.readyState==='complete')drawAll();else addEventListener('load',drawAll);
document.getElementById('langBtn').addEventListener('click',()=>setTimeout(drawAll,0));
document.getElementById('themeBtn').addEventListener('click',()=>setTimeout(drawAll,50));{const syncOpt=()=>{const en=document.body.dataset.lang==='en';document.querySelectorAll('option[data-zh]').forEach(o=>o.textContent=en?o.dataset.en:o.dataset.zh);document.querySelectorAll('[data-zh-ph]').forEach(i=>i.placeholder=en?i.dataset.enPh:i.dataset.zhPh)};syncOpt();document.getElementById('langBtn').addEventListener('click',()=>setTimeout(syncOpt,0))}
pickRiv(0);

{const sp=document.createElement('div');sp.id='srcpop';sp.hidden=true;document.body.appendChild(sp);let cur=null;const close=()=>{sp.hidden=true;cur=null};document.addEventListener('click',e=>{const b=e.target.closest&&e.target.closest('button.gb');if(!b){if(!sp.contains(e.target))close();return}e.preventDefault();if(cur===b){close();return}cur=b;sp.innerHTML=[...b.nextElementSibling.querySelectorAll('a')].map(a=>`<a class="${a.className.replace('dot','')}" href="${a.getAttribute('href')}" target="_blank" rel="noopener">${a.innerHTML}</a>`).join('');sp.hidden=false;const r=b.getBoundingClientRect(),x=Math.min(Math.max(6,r.left),innerWidth-sp.offsetWidth-6);let y=r.bottom+6;if(y+sp.offsetHeight>innerHeight-6)y=r.top-sp.offsetHeight-6;sp.style.left=x+'px';sp.style.top=y+'px'});document.addEventListener('keydown',e=>{if(e.key==='Escape')close()});addEventListener('scroll',close,{passive:true})}
{const tb=document.createElement('div');tb.id='tipbox';tb.hidden=true;document.body.appendChild(tb);const show=e=>{const a=e.target.closest&&e.target.closest('a.src.dot');if(!a)return;tb.textContent=a.dataset[document.body.dataset.lang==='en'?'en':'zh'];tb.hidden=false;const r=a.getBoundingClientRect(),w=tb.offsetWidth,h=tb.offsetHeight;let x=Math.min(Math.max(6,r.left+r.width/2-w/2),innerWidth-w-6),y=r.top-h-6;if(y<50)y=r.bottom+6;tb.style.left=x+'px';tb.style.top=y+'px'};const hide=e=>{if(e.target.closest&&e.target.closest('a.src.dot'))tb.hidden=true};let armed=null;document.addEventListener('click',e=>{const a=e.target.closest&&e.target.closest('a.src.dot');if(!a||!matchMedia('(hover: none)').matches)return;if(armed!==a){e.preventDefault();armed=a;show({target:a});setTimeout(()=>{if(armed===a){armed=null;tb.hidden=true}},4000)}else{armed=null;tb.hidden=true}},true);document.addEventListener('mouseover',show);document.addEventListener('focusin',show);document.addEventListener('mouseout',hide);document.addEventListener('focusout',hide);addEventListener('scroll',()=>tb.hidden=true,{passive:true})}
{const tw=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT),ns=[];let n;while(n=tw.nextNode()){if(/10-K|8-K/.test(n.nodeValue)&&!n.parentElement.closest('script,style,code'))ns.push(n)}
for(const n of ns){const p=n.parentElement;if(p.closest('.zh'))n.nodeValue=PZ(n.nodeValue);else if(p.closest('.en'))n.nodeValue=PE(n.nodeValue);else{const s=document.createElement('span');s.innerHTML=`<span class="zh">${esc(PZ(n.nodeValue))}</span><span class="en">${esc(PE(n.nodeValue))}</span>`;n.replaceWith(s)}}
document.querySelectorAll('[title]').forEach(e=>{if(/10-K|8-K/.test(e.title))e.title=document.documentElement.lang.startsWith('zh')?PZ(e.title):PE(e.title)})}
</script>
<style>#dgq{--q-edge:transparent;--q-ink:#1f2a26;--q-muted:#5f6d67;--q-bg:#ffffff;--q-card:#f4f7f5;--q-line:#e1e8e4;--q-head:#1e3932;--q-accent:#00704a;--q-soft:#e8f1ec;position:fixed;right:20px;bottom:20px;z-index:60;font:inherit}
:root[data-theme="dark"] #dgq{--q-ink:#eef3f0;--q-muted:#b3c2bb;--q-bg:#202b27;--q-card:#2a3833;--q-line:#3d4f48;--q-head:#24594a;--q-accent:#86dcb4;--q-soft:#2f453c;--q-edge:rgba(134,220,180,.55)}
@media(prefers-color-scheme:dark){:root:not([data-theme="light"]) #dgq{--q-ink:#eef3f0;--q-muted:#b3c2bb;--q-bg:#202b27;--q-card:#2a3833;--q-line:#3d4f48;--q-head:#24594a;--q-accent:#86dcb4;--q-soft:#2f453c;--q-edge:rgba(134,220,180,.55)}}
#dgq .dgq-fab{width:56px;height:56px;border-radius:50%;border:none;background:#00704a;box-shadow:0 6px 18px rgba(0,0,0,.24);cursor:pointer;display:flex;align-items:center;justify-content:center;transition:transform .15s}
#dgq .dgq-fab:hover{transform:scale(1.06)}
#dgq.dgq-open .dgq-fab{display:none}
#dgq .dgq-panel{display:none;position:absolute;right:0;bottom:0;width:350px;max-width:calc(100vw - 24px);height:auto;max-height:min(480px,calc(100vh - 110px));background:var(--q-bg);color:var(--q-ink);border-radius:20px 20px 6px 20px;box-shadow:0 18px 44px rgba(0,0,0,.26),0 0 0 1px rgba(0,0,0,.04);flex-direction:column;overflow:hidden}
#dgq.dgq-open .dgq-panel{display:flex}
#dgq .dgq-head{display:flex;align-items:center;gap:10px;padding:13px 12px 12px 16px;background:var(--q-head);color:#fff}
#dgq .dgq-head div{flex:1;min-width:0}
#dgq .dgq-title{display:block;font-size:15px;font-weight:800;letter-spacing:.02em;color:#fff}
#dgq .dgq-note{display:block;font-size:11.5px;color:rgba(255,255,255,.72);margin-top:1px}
#dgq .dgq-x{flex:none;border:none;background:rgba(255,255,255,.14);border-radius:50%;font-size:13px;cursor:pointer;color:#fff;width:30px;height:30px}
#dgq .dgq-x:hover{background:rgba(255,255,255,.26)}
#dgq .dgq-body{flex:1 1 auto;min-height:0;overflow-y:auto;padding:12px;display:flex;flex-direction:column;gap:8px}
#dgq details,#dgq summary{all:unset;display:block;box-sizing:border-box}
#dgq .dgq-body>*{flex:none}
#dgq .dgq-hi{margin:0 2px 2px;font-size:13px;color:var(--q-muted)}
#dgq .dgq-cat{background:var(--q-card);border:1px solid var(--q-line);border-radius:12px;overflow:hidden}
#dgq .dgq-cat>summary{list-style:none;cursor:pointer;display:flex !important;justify-content:space-between;align-items:center;padding:10px 12px;font-size:14px;font-weight:800;color:var(--q-accent)}
#dgq .dgq-cat>summary::-webkit-details-marker,#dgq .dgq-qa>summary::-webkit-details-marker{display:none}
#dgq .dgq-cat>summary span{font-size:11px;font-weight:700;color:var(--q-muted);background:var(--q-soft);border-radius:999px;padding:1px 8px}
#dgq .dgq-qa{border-top:1px solid var(--q-line)}
#dgq .dgq-qa>summary{list-style:none;cursor:pointer;padding:9px 12px 9px 30px;font-size:13.5px;line-height:1.5;position:relative}
#dgq .dgq-qa>summary::before{content:"Q";position:absolute;left:12px;top:9px;font-size:11px;font-weight:800;color:var(--q-accent)}
#dgq .dgq-qa>summary:hover{background:var(--q-soft)}
#dgq .dgq-qa[open]>summary{font-weight:700;background:var(--q-soft)}
#dgq .dgq-a{padding:8px 12px 12px 30px;font-size:13.5px;line-height:1.7;background:var(--q-soft)}
#dgq .dgq-back{align-self:flex-start;border:none;background:none;color:var(--q-accent);font:inherit;font-size:13px;font-weight:700;cursor:pointer;padding:2px 0}
#dgq .dgq-msg{max-width:92%;padding:9px 12px;border-radius:14px;font-size:13.5px;line-height:1.7}
#dgq .dgq-bot{background:var(--q-card);border:1px solid var(--q-line);align-self:flex-start;border-bottom-left-radius:4px}
#dgq .dgq-me{background:var(--q-head);color:#fff;align-self:flex-end;border-bottom-right-radius:4px}
#dgq .dgq-chips{display:flex;flex-direction:column;gap:6px;margin-top:8px}
#dgq .dgq-chip{text-align:left;border:1px solid var(--q-line);background:var(--q-soft);color:var(--q-ink);border-radius:10px;padding:6px 10px;font:inherit;font-size:13px;cursor:pointer}
#dgq .dgq-go{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}
#dgq .dgq-go a{font-size:12px;font-weight:700;padding:3px 10px;border-radius:999px;text-decoration:none;color:var(--q-accent);border:1px solid var(--q-accent);background:transparent}
#dgq .dgq-ref{font-size:11.5px;color:var(--q-muted)}
#dgq .dgq-tag{display:inline-block;font-size:11px;font-weight:700;border:1px solid currentColor;border-radius:999px;padding:0 7px;margin:0 4px 2px 0;color:var(--q-muted)}
#dgq .dgq-form{display:flex;gap:8px;padding:10px 12px;border-top:1px solid var(--q-line);background:var(--q-card)}
#dgq .dgq-in{flex:1;min-width:0;border:1px solid var(--q-line);border-radius:999px;padding:8px 14px;font:inherit;font-size:16px;background:var(--q-bg);color:var(--q-ink)}
#dgq .dgq-in:focus{outline:2px solid var(--q-accent);outline-offset:-1px}
#dgq .dgq-send{flex:none;width:40px;height:40px;border:none;border-radius:50%;background:var(--q-head);color:#fff;cursor:pointer;display:flex;align-items:center;justify-content:center}
#foot{padding-bottom:84px}
@media(max-width:700px){#dgq{right:12px;bottom:12px}#dgq .dgq-panel{position:fixed;right:10px;bottom:10px;left:auto;width:min(360px,calc(100vw - 20px));max-height:min(70vh,520px)}}
@media print{#dgq{display:none}}

#dgq a{color:var(--q-accent)}
#dgq .dgq-go a{color:var(--q-accent)}
#dgq .dgq-panel{box-shadow:0 18px 44px rgba(0,0,0,.22)}

#dgq .dgq-panel{border:1.5px solid var(--q-edge)}#dgq .dgq-fab{border:2px solid var(--q-edge)}
:root[data-theme="dark"] #dgq .dgq-panel{box-shadow:0 0 0 4px rgba(134,220,180,.10),0 18px 44px rgba(0,0,0,.55)}
@media(prefers-color-scheme:dark){:root:not([data-theme="light"]) #dgq .dgq-panel{box-shadow:0 0 0 4px rgba(134,220,180,.10),0 18px 44px rgba(0,0,0,.55)}}
:root[data-theme="dark"] #dgq .dgq-me,:root[data-theme="dark"] #dgq .dgq-send{background:var(--q-accent);color:#10241d}
</style>
<script>/* Daily Grind 導覽小幫手 Site Guide (preview) — rule-based Q&A from this site's own content; no AI call, no API key */
(function () {
  var PG = {
    overview: ['01 總覽', '01 Overview'], environment: ['02 外部環境', '02 External environment'], competition: ['03 競爭分析', '03 Competition'],
    'business-model': ['04 商業模式', '04 Business model'], financials: ['05 財務表現', '05 Financials'], updates: ['06 最新動態', '06 Latest updates'],
    'how-it-works': ['07 運作方式', '07 How it works'], team: ['08 團隊分工', '08 Team'], glossary: ['09 名詞解釋', '09 Glossary']
  };
  var K10 = ['A 年報 FY2026', 'A Annual report FY2026', 'https://www.sec.gov/Archives/edgar/data/829224/000082922426000162/sbux-20260927.htm'];
  function byIdRaw(id) { return QA.filter(function (x) { return x.id === id; })[0]; }

  /* live answers computed from the site's own data, so they stay current after each Agent run */
  var CAT = { labor: ['員工', '工會', '勞工', '勞資', '罷工', 'union', 'labor', 'worker', 'strike', 'barista'], menu: ['產品', '菜單', '新品', '飲品', '飲料', 'menu', 'product', 'drink'],
    strategy: ['高層', '策略', '執行長', '主管', 'ceo', 'leadership', 'strategy', 'executive'], earnings: ['財報', '業績', 'earnings', 'results'],
    closures: ['關店', '裁員', '關閉', 'closure', 'layoff', 'closing'], digital: ['數位', '會員', 'app', 'rewards', 'digital', 'loyalty'] };
  var CATW = [].concat.apply([], Object.keys(CAT).map(function (k) { return CAT[k]; }));
  function gt(k) { try { return GT[k] ? [GT[k][0], GT[k][1]] : [k, k]; } catch (e) { return [k, k]; } }
  function nm(k, i) { return '「' + gt(k)[i] + '」'; }
  function nmE(k) { return '"' + gt(k)[1] + '"'; }
  function data() { try { return D; } catch (e) { return null; } }
  function brief() { try { return DB; } catch (e) { return null; } }
  function recent() { var b = brief(); if (!b || !b.headlines) return []; try { return b.headlines.filter(keepNA); } catch (e) { return b.headlines; } }
  function countLog() { var d = data(), c = {}; (d && d.glog || []).forEach(function (a) { a.tags.forEach(function (t) { c[t] = (c[t] || 0) + 1; }); }); return c; }
  function rank(c) { return Object.keys(c).sort(function (a, b) { return c[b] - c[a]; }); }
  function lastQ() { var d = data(), byQ = {}; (d && d.gtags || []).forEach(function (r) { (byQ[r.quarter] = byQ[r.quarter] || {})[r.tag] = r.articles_in_sample; }); var qs = Object.keys(byQ).sort(); var q = qs[qs.length - 1]; return q ? { q: q, c: byQ[q] } : null; }
  function topTied(c) { var r = rank(c); return r.filter(function (k) { return c[k] === c[r[0]]; }); }
  function whichCat(text) { var t = norm(text), best = null, bl = 0; Object.keys(CAT).forEach(function (k) { CAT[k].forEach(function (w) { if (t.indexOf(w) >= 0 && w.length > bl) { bl = w.length; best = k; } }); }); return best; }
  function topNews() {
    var d = data(); if (!d || !d.glog) return ['目前讀不到新聞資料，請到「06 最新動態」查看。', 'News data is not available right now; see "06 Latest updates".'];
    var c = countLog(), r = rank(c), n = d.glog.length, lq = lastQ(), rc = {}, rh = recent();
    rh.forEach(function (h) { (h.tags || []).forEach(function (t) { rc[t] = (rc[t] || 0) + 1; }); });
    var zh = '近兩年的標記新聞紀錄（' + n + ' 則）中，最多的是 <b>' + nm(r[0], 0) + '（' + c[r[0]] + ' 則）</b>，其次是' + nm(r[1], 0) + '（' + c[r[1]] + ' 則）、' + nm(r[2], 0) + '（' + c[r[2]] + ' 則）。';
    var en = 'Across the two-year tagged news log (' + n + ' headlines), the most common topic is <b>' + nmE(r[0]) + ' (' + c[r[0]] + ')</b>, followed by ' + nmE(r[1]) + ' (' + c[r[1]] + ') and ' + nmE(r[2]) + ' (' + c[r[2]] + ').';
    if (lq) { var t = topTied(lq.c), r2 = rank(lq.c);
      zh += '最近一季（' + lq.q + '）最多的是' + t.map(function (k) { return nm(k, 0); }).join('和') + '（' + lq.c[t[0]] + ' 則）' + (t.length === 1 && r2[1] ? '，其次是' + nm(r2[1], 0) + '（' + lq.c[r2[1]] + ' 則）' : '') + '。';
      en += ' In the latest quarter (' + lq.q + '), the top topic is ' + t.map(nmE).join(' and ') + ' (' + lq.c[t[0]] + ')' + (t.length === 1 && r2[1] ? ', then ' + nmE(r2[1]) + ' (' + lq.c[r2[1]] + ')' : '') + '.'; }
    if (rh.length && Object.keys(rc).length) { var t3 = topTied(rc);
      zh += '最近 7 天 Agent 保存的 ' + rh.length + ' 則新聞中，最多的是' + t3.map(function (k) { return nm(k, 0); }).join('和') + '（' + rc[t3[0]] + ' 則）。';
      en += ' Among the ' + rh.length + ' headlines the Agent saved in the last 7 days, the top topic is ' + t3.map(nmE).join(' and ') + ' (' + rc[t3[0]] + ').'; }
    return [zh + '<br><span class="dgq-ref">分類是程式依關鍵字自動標記，一則新聞可以屬於多個類別。</span>', en + '<br><span class="dgq-ref">Topics are tagged automatically by keyword rules; one headline can have several topics.</span>'];
  }
  function catCount(text) {
    var k = whichCat(text), d = data(); if (!k || !d || !d.glog) return topNews();
    var c = countLog(), n = d.glog.length, byQ = {}, rc = 0;
    d.glog.forEach(function (a) { if (a.tags.indexOf(k) >= 0) byQ[a.quarter] = (byQ[a.quarter] || 0) + 1; });
    var pq = rank(byQ)[0]; recent().forEach(function (h) { if ((h.tags || []).indexOf(k) >= 0) rc++; });
    var pct = Math.round((c[k] || 0) / n * 100);
    return ['近兩年' + nm(k, 0) + '新聞共 <b>' + (c[k] || 0) + ' 則</b>（占 ' + n + ' 則的 ' + pct + '%）' + (pq ? '，最多的一季是 ' + pq + '（' + byQ[pq] + ' 則）' : '') + '。最近 7 天 Agent 保存的新聞中有 ' + rc + ' 則。',
            'There are <b>' + (c[k] || 0) + '</b> ' + nmE(k) + ' headlines in the two-year log (' + pct + '% of ' + n + ')' + (pq ? '; the busiest quarter was ' + pq + ' (' + byQ[pq] + ')' : '') + '. Headlines in this topic among those saved in the last 7 days: ' + rc + '.'];
  }
  function lastWeekly() { var d = data(); if (!d || !d.weekly) return null; var w = d.weekly.filter(function (x) { return x.ai && x.ai.summary_zh && x.ai.stance !== 'unrelated'; }); return w[w.length - 1] || null; }
  function latestNews() {
    var b = brief(), r = recent();
    if (!b || !b.ai || b.ai.stance === 'unrelated') return ['到「06 最新動態」看本週重點和每天的 Agent 分析；也可以按「執行 Agent」看最近 24 小時的消息。', 'See "06 Latest updates" for this week\'s key news and the daily Agent analysis, or press "Run the Agent" for the last 24 hours.'];
    return ['Agent 最近一次分析（' + b.date + '，' + r.length + ' 則新聞）：' + b.ai.summary_zh + '<br><span class="dgq-ref">AI 產生，未經人工審核。</span>',
            'The Agent\'s latest analysis (' + b.date + ', ' + r.length + ' headlines): ' + b.ai.summary_en + '<br><span class="dgq-ref">AI-generated, not reviewed by a person.</span>'];
  }
  function busyQuarter() {
    var d = data(); if (!d || !d.gdelt) return null;
    var rows = d.gdelt.filter(function (x) { return x.tag === 'all'; }), top = rows.slice().sort(function (a, b) { return b.articles - a.articles; })[0];
    return ['近兩年媒體報導量最多的一季是 <b>' + top.quarter + '</b>（約 ' + (+top.articles).toLocaleString('en-US') + ' 篇提到 Starbucks 的英文新聞），也就是 Back to Starbucks 改革剛開始的時候，之後整體走低。',
            'The quarter with the most coverage in the last two years was <b>' + top.quarter + '</b> (about ' + (+top.articles).toLocaleString('en-US') + ' English articles mentioning Starbucks), right as Back to Starbucks began; coverage then trended down.'];
  }

  /* ---- direct answers for named things on the site: glossary terms, PESTEL factors, BMC blocks, rivals, team, key questions ---- */
  function sec() { try { return S; } catch (e) { return null; } }
  function pz(t) { try { return PZ(t); } catch (e) { return t; } }
  function pe(t) { try { return PE(t); } catch (e) { return t; } }
  var DEFQ = ['是什麼', '什麼是', '甚麼', '意思', '定義', '指的是', '怎麼算', '公式', 'what is', 'what are', 'what does', 'mean', 'define', 'definition', 'formula'];
  function isDef(q) { if (/what (is|are) the /.test(q)) return false; return DEFQ.some(function (w) { return q.indexOf(w) >= 0; }); }
  function names(t) { var o = []; String(t).toLowerCase().split(/[（）()／\/]/).forEach(function (x) { x = x.trim(); if (x.length >= 2) { o.push(x); if (/ store /.test(x)) o.push(x.replace(' store ', ' ')); } }); return o; }
  var RIVX = { "Dunkin'": ['dunkin', ['早晨通勤，順路買咖啡和早餐', 'Morning commute: coffee and breakfast on the way'], ['速度快、早餐組合', 'Speed and breakfast combos'], '$4.29', ['搶早晨通勤客', 'Competes for morning commuters']],
    'Tim Hortons': ['tim hortons', ['日常平價咖啡配烘焙輕食', 'Everyday low-price coffee with baked snacks'], ['平價、社區據點', 'Low prices and neighbourhood locations'], '約 $4.2–4.6', ['在美國規模較小，壓力主要在加拿大', 'Small in the U.S.; pressure is mainly in Canada'], ['tims', 'rbi']],
    'Dutch Bros': ['dutch', ['開車經過，買冰飲或能量飲', 'Drive-by iced drinks or energy drinks'], ['熱情服務、冷飲選擇多', 'Friendly service, many cold drinks'], '$5.20', ['搶年輕冰飲客，展店快（單季新開 48 家）', 'Competes for young iced-drink buyers; opening fast (48 new shops in a quarter)']],
    "McDonald's McCafé": ['mccaf', ['在麥當勞點餐時順便加購', 'Add-on while ordering at McDonald\'s'], ['價格低、據點多', 'Low prices, many locations'], '$4.39', ['搶價格敏感客', 'Competes for price-sensitive buyers'], ['麥當勞', 'mcdonald']] };
  var PESTW = { P: ['政治', '關稅', '貿易', '地緣', 'political', 'politics', 'tariff', 'trade'], E: ['經濟', '通膨', '升息', '景氣', '原物料', '咖啡價格', 'economic', 'economy', 'inflation', 'interest rate'], S: ['社會', '健康', 'social', 'society', 'health'], T: ['科技', '資安', '數位平台', '人工智慧', 'technolog', 'tech', 'cyber'], En: ['環境', '氣候', '乾旱', '野火', '塑膠', '碳排', 'environmental', 'climate', 'drought'], L: ['法律', '法規', '訴訟', '隱私', '合規', 'legal', 'law', 'lawsuit', 'privacy'] };
  function entities(q) {
    var out = [], x = sec(), d = data(), def = isDef(q);
    if (x && x.glossary) x.glossary.forEach(function (g) {
      names(g.zh).concat(names(g.en)).concat(names(pz(g.zh))).forEach(function (n) { n = norm(n); if (q.indexOf(n) >= 0) out.push({ s: 12 + n.length + (def ? 25 : -20), go: ['glossary'], a: [
        '<b>' + pz(g.zh) + '</b>：' + pz(g.d_zh) + (g.f_zh ? '<br>公式：' + g.f_zh : '') + (g.x_zh ? '<br>例：' + g.x_zh : ''),
        '<b>' + pe(g.en) + '</b>: ' + pe(g.d_en) + (g.f_en ? '<br>Formula: ' + g.f_en : '') + (g.x_en ? '<br>Example: ' + g.x_en : '')] }); });
    });
    if (x && x.pestel) x.pestel.factors.forEach(function (f) {
      (PESTW[f.key] || []).forEach(function (w) { if (q.indexOf(w) >= 0) out.push({ s: 50 + w.length, go: ['environment'], a: [
        '<b>PESTEL ' + f.zh + '</b>：' + pz(f.summary.zh) + '<br>' + f.points.slice(0, 3).map(function (p) { return '・' + pz(p.zh); }).join('<br>'),
        '<b>PESTEL ' + f.en + '</b>: ' + pe(f.summary.en) + '<br>' + f.points.slice(0, 3).map(function (p) { return '• ' + pe(p.en); }).join('<br>')] }); });
    });
    try { Object.keys(BL).forEach(function (k) {
      [BL[k][0], BL[k][1].toLowerCase(), BL[k][1].toLowerCase().replace(/s$/, '')].forEach(function (n) { n = norm(n); if (n.length >= 2 && q.indexOf(n) >= 0) { var ky = d && d.bmc && d.bmc.keys && d.bmc.keys[k], bk = d && d.bmc && d.bmc.blocks && d.bmc.blocks[k];
        out.push({ s: 13 + n.length, go: ['business-model'], a: [
          '<b>BMC ' + BL[k][0] + '</b>：' + (ky ? ky.zh + '。' : '') + (bk ? '<br>' + pz(bk.zh) : ''),
          '<b>BMC ' + BL[k][1] + '</b>: ' + (ky ? ky.en + '. ' : '') + (bk ? '<br>' + pe(bk.en) : '')] }); } });
    }); } catch (e) {}
    if (x && x.competition) x.competition.rivals.forEach(function (r) { var m = RIVX[r.name]; if (m && [m[0]].concat(m[5] || []).some(function (w) { return q.indexOf(w) >= 0; })) out.push({ s: 30 + m[0].length, go: ['competition'], a: [
      '<b>' + r.name + '</b>：' + m[1][0] + '；核心優勢是' + m[2][0] + '；美國中杯熱拿鐵 ' + m[3] + '（C 級參考）；對星巴克的壓力（推論）：' + m[4][0] + '。<br>最新動態：' + r.zh,
      '<b>' + r.name + '</b>: ' + m[1][1] + '; strength: ' + m[2][1] + '; U.S. tall hot latte ' + m[3].replace('約 ', 'about ') + ' (tier C); pressure on Starbucks (inference): ' + m[4][1] + '.<br>Latest: ' + r.en] }); });
    if (x && x.team) x.team.forEach(function (t) { [t.zh_name, t.nick.toLowerCase()].forEach(function (n) { if (q.indexOf(norm(n)) >= 0) out.push({ s: 14 + n.length, go: ['team'], a: [
      '<b>' + t.zh_name + ' ' + t.nick + '</b>（' + t.dept + '）負責：' + t.work.zh + '。', '<b>' + t.nick + ' (' + t.zh_name + ')</b>, ' + t.dept + ', works on: ' + t.work.en + '.'] }); }); });
    if (d && d.aq && d.aq.items) d.aq.items.forEach(function (a) { var hit = 0; bigrams(norm(a.q_zh)).forEach(function (b) { if (q.indexOf(b) >= 0) hit++; }); if (hit >= 4) out.push({ s: 10 + hit * 2, go: [], a: [
      '<b>' + a.q_zh + '</b><br>' + pz(a.a_zh) + '（' + (a.big || a.big_zh_text || '') + ' ' + (a.big_zh || '') + '）', '<b>' + a.q_en + '</b><br>' + pe(a.a_en) + ' (' + (a.big || a.big_en_text || '') + ' ' + (a.big_en || '') + ')'] }); });

    if (x && x.audience && x.audience.persona && ['人物誌', '數位常客', 'persona', 'digital loyalist', '目標客群', '顧客是誰', '客群', 'target audience', 'customer segment'].some(function (w) { return q.indexOf(w) >= 0; })) {
      var pe2 = x.audience.persona;
      out.push({ s: 30, go: ['business-model'], a: [
        '<b>目標客群</b>（團隊推論）：以 Rewards 會員為核心、重視便利與門市體驗的常客。年報沒有用年齡或收入定義顧客。<br><b>人物誌「' + pe2.name.zh + '」</b>（推論・示意）：' + pe2.traits.map(function (t) { return t.zh; }).join('、') + '。',
        '<b>Target audience</b> (team inference): regular customers built around Rewards members who value convenience and the store experience. The annual report does not define customers by age or income.<br><b>Persona "' + pe2.name.en + '"</b> (inference, illustrative): ' + pe2.traits.map(function (t) { return t.en; }).join('; ') + '.'] });
    }
    if (x && x.kpis) x.kpis.forEach(function (k) {
      var syn = { 6: ['重組', '減損', 'restructur', 'impairment'], 2: ['門市營運費用', '營運費用占', 'store operating', 'opex'], 5: ['拆解', 'bridge'] }[k.id] || [];
      if (syn.some(function (w) { return q.indexOf(w) >= 0; })) out.push({ s: 28, go: ['financials'], a: [
        '<b>' + k.zh + '</b>（' + k.period + '）：<b>' + k.value + '</b>。' + pz(k.note.zh) + '。', '<b>' + k.en + '</b> (' + k.period + '): <b>' + k.value + '</b>. ' + pe(k.note.en) + '.'] });
    });
    out.sort(function (a, b) { return b.s - a.s; });
    return out[0] || null;
  }
  /* ---- last resort: search every sentence on the site and quote the best match ---- */
  var STOP = ['為什麼', '什麼', '甚麼', '怎麼', '怎樣', '如何', '哪些', '哪個', '請問', '星巴克', '北美', '一下', '可以', '告訴', '是不是', '有沒有', '嗎', '呢', '的', '了', '是', '有', '我', '你', '在', '和', '與', '跟', '嗎', '？', '?', '，', '。', '!', '！'];
  var STOPE = ['the', 'what', 'which', 'how', 'does', 'did', 'are', 'is', 'was', 'about', 'and', 'for', 'starbucks', 'north', 'america', 'with', 'this', 'that', 'there', 'can', 'you', 'tell', 'why', 'who', 'when', 'where', 'much', 'many', 'its'];
  function bigrams(t) { var o = []; for (var i = 0; i < t.length - 1; i++) { var b = t.substr(i, 2); if (/^[一-鿿]{2}$/.test(b)) o.push(b); } return o; }
  function lcs(a, b) { var m = 0; for (var i = 0; i < a.length; i++) for (var j = i + m + 1; j <= a.length; j++) { if (b.indexOf(a.slice(i, j)) >= 0) m = j - i; else break; } return m; }
  var IDX = null;
  function buildIdx() {
    IDX = []; var seen = {};
    document.querySelectorAll('.page p, .page li, .page .pt, .page dd, .page .kpi, .page .rival, .page details.ans, .page h3, .page .verdict, .page td, #foot p, #foot li').forEach(function (el) {
      if (el.closest('#dgq') || el.querySelector('p, li, .pt')) return;
      var pg = el.closest('.page'), pid = pg ? pg.dataset.page : 'overview';
      ['zh', 'en'].forEach(function (l) {
        var c = el.cloneNode(true); c.querySelectorAll(l === 'zh' ? '.en' : '.zh').forEach(function (n) { n.remove(); }); c.querySelectorAll('button, .gl, .src, .tags, .badge').forEach(function (n) { n.remove(); });
        var t = c.textContent.replace(/\s+/g, ' ').trim(); if (t.length < 6 || t.length > 420 || seen[l + t]) return; seen[l + t] = 1;
        IDX.push({ l: l, t: t, n: norm(t), p: pid });
      });
    });
  }
  function searchSite(text) {
    if (!IDX) buildIdx();
    var l = qlang(text) || (en() ? 'en' : 'zh'), q = norm(text), keys;
    STOP.forEach(function (w) { q = q.split(w).join(' '); });
    keys = bigrams(q.replace(/\s+/g, '|'));
    var words = q.split(/[^a-z0-9.%$+-]+/).filter(function (w) { return w.length > 2 && STOPE.indexOf(w) < 0; });
    if (!keys.length && !words.length) return null;
    var best = IDX.filter(function (e) { return e.l === l || !/[一-鿿]/.test(text) === (e.l === 'en'); }).map(function (e) {
      var s = 0; keys.forEach(function (b) { if (e.n.indexOf(b) >= 0) s += 2; }); words.forEach(function (w) { if (e.n.indexOf(w) >= 0) s += 3; });
      return { e: e, s: s / (1 + e.t.length / 500) };
    }).filter(function (x) { return x.s > 0; }).sort(function (a, b) { return b.s - a.s; });
    var tot = keys.length * 2 + words.length * 3, need = Math.max(1.6, tot * 0.45);
    if (!best.length || best[0].s < need) return null;
    var picks = [best[0]]; for (var i = 1; i < best.length && picks.length < 2; i++) if (best[i].s >= best[0].s * 0.75 && best[i].e.t !== best[0].e.t) picks.push(best[i]);
    var pages = []; picks.forEach(function (x) { if (pages.indexOf(x.e.p) < 0 && PG[x.e.p]) pages.push(x.e.p); });
    return { lcs: lcs(norm(text), best[0].e.n), go: pages, a: [ '網站上相關的內容：<br>' + picks.map(function (x) { return '・' + esc(x.e.t); }).join('<br>'), 'From the site:<br>' + picks.map(function (x) { return '• ' + esc(x.e.t); }).join('<br>') ] };
  }

  function gStance(k) { try { var v = STN[k]; return v ? [v[0], v[1]] : null; } catch (e) { return null; } }
  function gAiView() {
    var b = brief(), w = lastWeekly(), zh = [], en = [];
    if (b && b.ai && b.ai.stance !== 'unrelated') { var st = gStance(b.ai.stance), pts = (b.ai.points || []).slice(0, 3);
      zh.push('<b>AI 每日分析（' + b.date + '）</b>' + (st ? '　' + st[0] : '') + '<br>' + b.ai.summary_zh + (pts.length ? '<br>' + pts.map(function (p) { return '・' + p.zh + (p.infer_zh ? '<br>　→ 可能代表（推論）：' + p.infer_zh : ''); }).join('<br>') : ''));
      en.push('<b>AI daily analysis (' + b.date + ')</b>' + (st ? ' ' + st[1] : '') + '<br>' + b.ai.summary_en + (pts.length ? '<br>' + pts.map(function (p) { return '• ' + p.en + (p.infer_en ? '<br>&nbsp;&nbsp;→ May mean (inference): ' + p.infer_en : ''); }).join('<br>') : '')); }
    if (w) { zh.push('<b>AI 最新週報（' + w.week[0] + '–' + w.week[1] + '）</b><br>' + w.ai.summary_zh); en.push('<b>Latest AI weekly report (' + w.week[0] + ' to ' + w.week[1] + ')</b><br>' + w.ai.summary_en); }
    if (!zh.length) return null;
    return ['<span class="dgq-tag">AI 產生・未經人工審核</span>' + zh.join('<br>'), '<span class="dgq-tag">AI-generated, not reviewed</span>' + en.join('<br>')];
  }
  function gInsight() {
    var x = sec(); if (!x || !x.insight) return null; var I = x.insight;
    var tg = function (t, l) { return '<span class="dgq-tag">' + (t === 'inference' ? (l ? 'Inference' : '推論') : (l ? 'Fact' : '事實')) + '</span>'; };
    return ['<b>商業洞察：用短期利益率，換回服務和顧客。</b><br>' + pz(I.summary.zh) + '<br>' + I.points.map(function (p) { return tg(p.t, 0) + pz(p.zh); }).join('<br>') + '<br><b>結論</b>：改革先換回了顧客，還沒換回利潤。推論：這筆投資值不值得，要看銷售成長能不能持續超過門市成本。',
            '<b>Business insight: trading short-term margin for service and customers.</b><br>' + pe(I.summary.en) + '<br>' + I.points.map(function (p) { return tg(p.t, 1) + pe(p.en); }).join('<br>') + '<br><b>Conclusion</b>: the plan has won customers back, but not yet profit. Inference: whether it pays off depends on sales growth staying ahead of store costs.'];
  }
  function gFuture() {
    var x = sec(), d = data(), recs = x && x.insight ? x.insight.recs : [], a4 = d && d.aq ? d.aq.items.filter(function (a) { return a.id === 'AQ4'; })[0] : null, w = lastWeekly();
    return ['<span class="dgq-tag">推論・不是投資建議</span>網站沒有替星巴克做決定，但分析指出方向和接下來要看的重點：' + (a4 ? '<br><b>方向</b>：' + pz(a4.a_zh) : '') +
      '<br><b>關鍵取捨</b>：星巴克正用短期利潤換服務和來客；值不值得，要看銷售成長能不能持續超過門市成本。' +
      '<br><b>接下來看三個數字</b><br>・營業利益率 12.0%：回到 19.8% 才算完全恢復<br>・門市營運費用占北美營收 51.5%：要開始下降<br>・來客數 +3.6%：要維持成長' +
      (recs.length ? '<br><b>網站建議追蹤</b><br>' + recs.map(function (r) { return '・' + pz(r.zh); }).join('<br>') : '') +
      (w ? '<br><b>AI 最新週報</b>：' + w.ai.summary_zh + '<span class="dgq-ref">（AI 產生）</span>' : '') +
      '<br>能不能回到 FY2024 的 19.8% 利益率，目前證據還無法確定。',
      '<span class="dgq-tag">Inference, not investment advice</span>The site does not decide for Starbucks, but the analysis points to a direction and what to watch:' + (a4 ? '<br><b>Direction</b>: ' + pe(a4.a_en) : '') +
      '<br><b>The trade-off</b>: Starbucks is trading short-term profit for service and traffic; it pays off only if sales growth keeps outrunning store costs.' +
      '<br><b>Three numbers to watch</b><br>• Operating margin 12.0%: back to 19.8% means full recovery<br>• Store operating costs 51.5% of North America revenue: need to start falling<br>• Transactions +3.6%: need to keep growing' +
      (recs.length ? '<br><b>What the site recommends tracking</b><br>' + recs.map(function (r) { return '• ' + pe(r.en); }).join('<br>') : '') +
      (w ? '<br><b>Latest AI weekly report</b>: ' + w.ai.summary_en + '<span class="dgq-ref"> (AI-generated)</span>' : '') +
      '<br>Whether margin can return to FY2024\'s 19.8% is still uncertain on the evidence.'];
  }
  var MARGIN = ['利益率', '利潤率', '獲利率', '利潤', '獲利', '賺', 'margin', 'profit'];
  var NEWSW = ['新聞', '報導', '標題', '消息', 'news', 'headline', 'coverage', 'media'];
  var QA = [
    { id: 'prof', q: ['指導教授是誰？', 'Who is the instructor?'], k: [['教授', '老師', '指導', 'professor', 'teacher', 'instructor', 'lecturer']],
      a: ['指導教授是<b>駱世民老師</b>（Prof. Shihmin Lo），課程是 Business News and Analysis（BNA）。', 'The instructor is <b>Prof. Shihmin Lo</b> (駱世民), for the Business News and Analysis (BNA) course.'], go: ['team'] },
    { id: 'fail', q: ['新聞來源失效怎麼辦？', 'What happens if the news source fails?'], k: [['失效', '失敗', '限流', '抓不到', '壞掉', '備用', 'fail', 'fails', 'failure', 'down', 'rate limit', 'backup', 'broken', 'source fails', 'source fail', 'news source']],
      a: ['12/11 主要新聞來源 GDELT 限流，抓不到新聞。之後 Agent 加入<b>備用來源</b>：GDELT 失敗時改用 Google News RSS，再不行用餐飲業媒體 RSS；每次成功或失敗都寫進執行紀錄。排定 07:17 失敗的話，13:17、16:17、19:17 會自動補跑。', 'On 12/11 the main news source, GDELT, rate-limited the Agent. The Agent then added <b>backup sources</b>: if GDELT fails it uses Google News RSS, then restaurant-trade RSS feeds, and every success or failure is written to the run log. If the 07:17 run fails, it retries at 13:17, 16:17 and 19:17.'], go: ['how-it-works'] },
    { id: 'ceo', q: ['星巴克的執行長是誰？', 'Who is Starbucks\' CEO?'], k: [['執行長', 'ceo', 'niccol', 'brian', '老闆', '總裁']],
      a: ['星巴克執行長是 <b>Brian Niccol</b>，2024 年起推動「Back to Starbucks」改革：加人手改善服務、改造門市座位、關閉表現不佳的門市。', 'Starbucks\' CEO is <b>Brian Niccol</b>, who has led the "Back to Starbucks" plan since 2024: more staff for better service, remodeled stores and closing weak stores.'], go: ['glossary', 'overview'] },
    { id: 'about', q: ['這個網站是做什麼的？', 'What is this website for?'],
      k: [['網站', '這個站', '本站', '這網頁', '這個agent', 'daily grind', 'site', 'website', 'this page'], ['幹嘛', '做什麼', '幹什麼', '網站是什麼', '是什麼網站', '目的', '用途', '介紹', '用來', '在講', '功能', 'purpose', 'what is this', 'what does this', 'about this', 'what is daily grind', 'is for', 'site about', 'about the site', 'website about', 'what do you do']],
      a: ['<b>Daily Grind 是一個 AI Agent</b>：每天讀北美星巴克的新聞、對照財報，整理成看得懂的商業分析，每個數字旁邊都標出來源。<br><b>它要回答的問題</b>：北美星巴克現在的經營狀況如何？<br><b>怎麼做的</b>：財報（SEC）＋兩年新聞＋每日 AI Agent，用 BMC、PESTEL 和價值鏈分析。<br><b>目前的答案</b>：顧客回來了，利潤還沒跟上。<br>這是 BNA 課程第 1 組的期末專題。',
          '<b>Daily Grind is an AI agent</b> that reads Starbucks North America news and filings every day and turns them into plain business analysis, with a source next to every number.<br><b>Its question</b>: how is Starbucks North America doing right now?<br><b>How</b>: SEC filings + two years of news + a daily AI agent, analysed with the BMC, PESTEL and the value chain.<br><b>Current answer</b>: customers are back, profit has not caught up.<br>It is Group 1\'s final project for the BNA course.'],
      go: ['overview', 'how-it-works'] },
    { id: 'future', q: ['星巴克接下來可以怎麼做？', 'What should Starbucks do next?'],
      k: [['之後', '未來', '接下來', '下一步', '建議', '該怎麼', '可以怎麼', '應該', '方向', '前景', '展望', '往哪', '會回來', '能不能恢復', '會恢復', '可以幹嘛', '要幹嘛', '要做什麼', '可以做什麼', 'next', 'future', 'recommend', 'should', 'outlook', 'will profit', 'going forward', 'heading']],
      a: function () { return gFuture(); }, go: ['overview', 'updates'] },
    { id: 'insight', q: ['網站的分析和洞察是什麼？', 'What is the site\'s main insight?'],
      k: [['洞察', '結論', '分析結果', '重點', '主要發現', '總結', '摘要', '一句話', 'insight', 'conclusion', 'finding', 'takeaway', 'summary', 'bottom line']],
      a: function () { return gInsight(); }, go: ['overview'], src: K10 },
    { id: 'aiview', q: ['AI 最近怎麼分析星巴克？', 'What does the AI say lately?'],
      k: [['ai', 'agent', '人工智慧', 'gemini'], ['分析', '怎麼看', '看法', '觀點', '解讀', '認為', '洞察', '週報', '日報', '說了', 'analysis', 'think', 'view', 'say', 'insight', 'report']],
      a: function () { return gAiView(); }, go: ['updates'] },
    { id: 'strength', q: ['星巴克的優勢是什麼？', 'What are Starbucks\' strengths?'],
      k: [['優勢', '強項', '長處', '競爭力', '贏在', '特色', 'strength', 'advantage', 'edge', 'good at']],
      a: ['星巴克主打<b>「第三空間」和客製化</b>：座位多、可久坐，用空間體驗和品質撐起較高的價格（中杯熱拿鐵 $5.47，比列出的對手都貴）。價值主張是「星巴克體驗」：服務、便利、第三空間；加上 Rewards 會員和 App 點餐。最新一季北美同店銷售 +7.9%，領先列出的對手（Dutch Bros +5.4%、Tim Hortons +1.5%）。',
          'Starbucks leads with <b>the "third place" and customization</b>: plenty of seating and room to stay, using experience and quality to support higher prices (tall hot latte $5.47, the highest of the listed brands). Its value proposition is the Starbucks Experience: service, convenience and the third place, plus Rewards and app ordering. Latest-quarter North America comparable sales were +7.9%, ahead of the listed rivals (Dutch Bros +5.4%, Tim Hortons +1.5%).'],
      go: ['competition', 'business-model'] },
    { id: 'risk', q: ['星巴克現在的風險和挑戰是什麼？', 'What are the main risks?'],
      k: [['風險', '挑戰', '問題', '威脅', '困難', '隱憂', '壓力', 'risk', 'challenge', 'threat', 'problem', 'pressure', 'weakness']],
      a: ['主要有四個：<br>・<b>利潤</b>：營業利益率 12.0%，離 FY2024 的 19.8% 還很遠，門市營運費用占北美營收升到 51.5%。<br>・<b>人力與工會</b>：人力投資用掉約 1.8 個百分點的利益率；約 6% 美國自營門市已成立工會。<br>・<b>對手</b>：Dutch Bros 單季新開 48 家、快速展店；對手若用更低價搶客，星巴克可能要多做促銷（推論）。<br>・<b>外部環境</b>：關稅、通膨和氣候變遷推高咖啡與營運成本。',
          'Four main ones:<br>• <b>Profit</b>: operating margin is 12.0%, far below 19.8% in FY2024, and store operating costs rose to 51.5% of North America revenue.<br>• <b>Labor and unions</b>: labor investment used about 1.8 points of margin; about 6% of U.S. company-operated stores are unionized.<br>• <b>Rivals</b>: Dutch Bros opened 48 shops in one quarter; if rivals compete on price, Starbucks may need more promotions (inference).<br>• <b>Outside forces</b>: tariffs, inflation and climate change push up coffee and operating costs.'],
      go: ['overview', 'environment', 'competition'], src: K10 },
    { id: 'evid', q: ['網站引用了幾筆資料？', 'How many sources does the site cite?'], k: [['幾筆', '證據', '引用了', '多少來源', '幾個來源', 'evidence', 'citations', 'how many sources']],
      a: function () { var n = 0; try { n = Object.keys(EV).length; } catch (e) {} return ['網站頁尾的引用來源共有 <b>' + n + ' 筆證據</b>，主要是星巴克年報、財報新聞稿和 SEC 申報；另外也引用 GDELT 新聞資料、SEC EDGAR 和對手的官方資料。每個數字旁邊的 A／B／C 標籤可以點開原文。', 'The footer lists <b>' + n + ' evidence items</b>, mainly Starbucks\' annual report, earnings releases and SEC filings; the site also uses GDELT news data, SEC EDGAR and rivals\' official releases. Tap an A/B/C label next to a number to open the source.']; }, go: ['how-it-works'] },
    { id: 'hello', q: ['你好', 'Hello'], k: [['你好', '哈囉', '嗨', '您好', 'hello', 'hi ', 'hey']],
      a: ['你好！我可以回答這個網站上的內容，例如北美營收、利潤、競爭對手、BMC、PESTEL、名詞解釋或最新新聞。直接問就可以。', 'Hi! I can answer anything on this site: North America revenue and profit, competitors, the BMC, PESTEL, terms, or the latest news. Just ask.'], go: [] },
    { id: 'pages', q: ['網站有幾頁？', 'How many pages does the site have?'], k: [['幾頁', '哪些頁', '頁面', '網站內容', '目錄', 'pages', 'sections', 'what is on']],
      a: ['網站共 <b>9 頁</b>：01 總覽、02 外部環境、03 競爭分析、04 商業模式、05 財務表現、06 最新動態、07 運作方式、08 團隊分工、09 名詞解釋。', 'The site has <b>9 pages</b>: 01 Overview, 02 External environment, 03 Competition, 04 Business model, 05 Financials, 06 Latest updates, 07 How it works, 08 Team, 09 Glossary.'], go: ['overview'] },
    { id: 'gm', q: ['毛利率多少？', 'What is the gross margin?'], k: [['毛利率', '毛利', 'gross margin']],
      a: ['全公司毛利率（我們的計算值：營收 − 產品與配送成本）近 5 年穩定在<b>約 68%</b>；真正上升的是營業費用率（FY2023 53.1% → FY2026 58.8%），所以全公司營業利益率從 16.3% 降到 9.7%。', 'Company-wide gross margin (our calculation: revenue − product and distribution costs) has held at <b>about 68%</b> for five years; what rose is the operating-expense ratio (53.1% in FY2023 → 58.8% in FY2026), so company operating margin fell from 16.3% to 9.7%.'], go: ['financials'], src: K10 },
    { id: 'staff', q: ['門市員工有多少人？', 'How many store employees are there?'], k: [['員工', '店員', '人力', 'employee', 'staff', 'partner'], ['多少', '幾個', '人數', 'how many', 'number']],
      a: ['美國自營門市員工約 <b>214,000 人</b>；約 6% 的美國自營門市已成立工會（截至 2026/9/27）。FY2026 人力投資用掉約 1.8 個百分點的利益率。', 'About <b>214,000</b> people work in U.S. company-operated stores; about 6% of U.S. company-operated stores are unionized (as of Sep 27, 2026). Labor investment used about 1.8 points of margin in FY2026.'], go: ['overview', 'environment'], src: K10 },
    { id: 'union', q: ['有多少門市成立工會？', 'How many stores are unionized?'], k: [['工會', 'union'], ['比例', '多少', '幾家', '幾%', 'how many', 'share', 'percent', '%']],
      a: ['截至 2026/9/27，約 <b>6%</b> 的美國自營門市已成立工會。年報把工會化列為成本、文化與營運彈性的風險。', 'As of Sep 27, 2026, about <b>6%</b> of U.S. company-operated stores are unionized. The annual report lists this as a cost, culture and flexibility risk.'], go: ['environment'], src: K10 },
    { id: 'ai', q: ['網站用什麼 AI？', 'Which AI does the site use?'], k: [['模型', 'claude', 'chatgpt', 'model', '哪個ai', '什麼ai', 'which ai', 'what ai'], ['什麼', '哪個', '用', 'which', 'what', 'use', 'ai']],
      a: ['每日簡報由 <b>Google Gemini（gemini-3.1-flash-lite）</b>依證據庫撰寫，沒有人工審核；網站程式由 Claude 與 Codex 協助撰寫。組員用 ChatGPT、Gemini 或 Claude 對照原文複核。這個小幫手不是 AI，答案來自網站已整理的內容。', 'Daily briefs are written by <b>Google Gemini (gemini-3.1-flash-lite)</b> from the evidence store and not reviewed by a person; the site code was written with help from Claude and Codex. Members checked content with ChatGPT, Gemini or Claude. This guide is not AI: its answers come from the site\'s content.'], go: ['how-it-works'] },
    { id: 'delivery', q: ['外送有影響嗎？', 'Does delivery matter?'], k: [['外送', 'delivery']],
      a: ['有。FY2026 北美客單價 +3.0%，年報提到外送、漲價和多點餐點是原因；外送和數位點餐讓購買更方便。接下來要看外送成長有沒有帶來利潤，而不只是營收。', 'Yes. FY2026 North America average ticket rose 3.0%, and the annual report cites delivery, pricing and attached food; delivery and digital ordering make buying easier. The next question is whether delivery growth adds profit, not just sales.'], go: ['overview', 'business-model'], src: K10 },
    { id: 'topnews', q: ['哪一類新聞最多？', 'Which news topic is the most common?'],
      k: [['哪一', '哪類', '哪種', '哪個', '類別', '種類', '主題', '最多', '最常', '排名', 'which', 'most', 'top', 'category', 'topic', 'kind'], NEWSW],
      a: function () { return topNews(); }, go: ['updates'] },
    { id: 'catcount', q: ['工會新聞有多少？', 'How many union headlines are there?'],
      k: [CATW, ['多少', '幾則', '幾篇', '數量', '幾條', 'how many', 'count', 'number'], NEWSW.concat(['則', '篇'])], a: function (t) { return catCount(t); }, go: ['updates'] },
    { id: 'busyq', q: ['哪一季新聞最多？', 'Which quarter had the most news?'],
      k: [['哪一季', '哪季', '季度', '哪個季', 'which quarter', 'quarter'], NEWSW.concat(['最多', '熱度', 'most', 'busiest'])], a: function () { return busyQuarter(); }, go: ['updates'] },
    { id: 'core', q: ['北美星巴克現在經營得好嗎？', 'How is Starbucks North America doing right now?'],
      k: [['經營', '狀況', '現在', '好嗎', '表現', '整體', '回來', '成功', 'doing', 'overall', 'performance', 'how is', 'back', 'working', 'succeed']],
      a: ['總覽頁的答案是：<b>顧客回來了，利潤還沒跟上</b>。FY2026 北美來客數 +3.6%（FY2025 是 −4%），同店銷售 +6.6%；但營業利益率 12.0%，還沒回到 FY2024 的 19.8%。',
          'The Overview\'s answer: <b>customers are back, profit has not caught up</b>. In FY2026, North America transactions rose 3.6% (−4% in FY2025) and comparable sales 6.6%, but operating margin was 12.0%, still below 19.8% in FY2024.'],
      go: ['overview', 'financials'], src: K10 },
    { id: 'margin', q: ['北美營業利益率這幾年怎麼變化？', 'How has the North America operating margin changed?'],
      k: [MARGIN], a: ['北美營業利益率：FY2024 19.8% → FY2025 11.5% → FY2026 <b>12.0%</b>。大幅下滑後小幅回升。',
          'North America operating margin: FY2024 19.8% → FY2025 11.5% → FY2026 <b>12.0%</b>. A big drop, then a small recovery.'],
      go: ['financials'], src: K10 },
    { id: 'why', q: ['顧客回來了，為什麼利潤沒跟上？', 'Customers are back — why hasn\'t profit followed?'],
      k: [['為什麼', '原因', '沒跟上', '怎麼會', 'why', 'reason'], MARGIN.concat(['成本', '費用', '人力', '回來', 'cost', 'expense', 'labor', 'low', 'back'])],
      a: ['FY2026 營收成長讓利益率多了約 <b>2.9 個百分點</b>，但其中約 <b>1.8 個</b>用在 Back to Starbucks 增加的門市人力，所以利益率只從 11.5% 升到 12.0%。最大的成本是門市營運費用，占北美營收 51.5%。',
          'In FY2026, higher sales added about <b>2.9 points</b> of margin, but about <b>1.8</b> went into extra store labor under Back to Starbucks, so margin only rose from 11.5% to 12.0%. The biggest cost is store operating expenses, 51.5% of North America revenue.'],
      go: ['overview', 'financials'], src: K10 },
    { id: 'cost', q: ['最大的成本是什麼？', 'What is the biggest cost?'], k: [['成本', '費用', '人力', 'cost', 'expense', 'labor']], a: null, go: ['financials'], src: K10 },
    { id: 'rev', q: ['北美營收有多少？成長多少？', 'How much is North America revenue?'],
      k: [['營收', '收入', '營業額', '銷售額', 'revenue', 'sales']],
      a: ['FY2026 北美營收 <b>$28,897.8M（約 289 億美元）</b>，比前一年 +5.6%。FY2024 是 $27,009.5M、FY2025 是 $27,373.1M。',
          'FY2026 North America revenue was <b>$28,897.8M</b>, up 5.6% from the year before. FY2024: $27,009.5M; FY2025: $27,373.1M.'],
      go: ['financials'], src: K10 },
    { id: 'comp', q: ['同店銷售是成長還是衰退？', 'Are comparable store sales growing?'],
      k: [['同店', '來客', '客單', 'comparable', 'comp', 'same-store', 'same store', 'transaction', 'traffic', 'ticket']],
      a: ['FY2026 北美同店銷售 <b>+6.6%</b>（來客數 +3.6%、客單價 +3.0%），FY2024 和 FY2025 都是 −2%。最新一季（FY2026 Q4）是 +7.9%。',
          'FY2026 North America comparable sales were <b>+6.6%</b> (transactions +3.6%, ticket +3.0%), after −2% in both FY2024 and FY2025. The latest quarter (Q4 FY2026) was +7.9%.'],
      go: ['financials', 'competition'], src: K10 },
    { id: 'stores', q: ['北美有幾家自營門市？', 'How many company-operated stores are there?'],
      k: [['門市數', '幾家', '多少家', '店數', '關店', 'store count', 'how many stores', 'closure', 'closing']],
      a: ['北美自營門市：FY2024 11,161 家 → FY2025 11,018 家 → FY2026 <b>10,902 家</b>（比前一年少 116 家），對應公司關閉表現不佳門市的重組。',
          'North America company-operated stores: FY2024 11,161 → FY2025 11,018 → FY2026 <b>10,902</b> (116 fewer), reflecting the closure of underperforming stores.'],
      go: ['financials', 'business-model'], src: K10 },
    { id: 'rivals', q: ['星巴克的競爭對手有哪些？', 'Who are Starbucks\' competitors?'],
      k: [['競爭', '對手', 'dunkin', 'tim hortons', 'dutch', 'mccaf', '麥當勞', 'competitor', 'rival']],
      a: ['網站比較四家：<b>Dunkin\'、Tim Hortons、Dutch Bros、McCafé</b>。「03 競爭分析」有比較表、市場定位圖和同店銷售比較；星巴克屬於「第三空間型」，用空間和品質撐起較高的價格。',
          'The site compares four brands: <b>Dunkin\', Tim Hortons, Dutch Bros and McCafé</b>. "03 Competition" has a comparison table, a positioning map and same-store sales; Starbucks is the "third place" type, using space and quality to support higher prices.'],
      go: ['competition'] },
    { id: 'price', q: ['星巴克比對手貴多少？', 'How much more expensive is Starbucks?'],
      k: [['價格', '多少錢', '貴', '便宜', '拿鐵', 'price', 'latte', 'expensive', 'cheap']],
      a: ['美國中杯熱拿鐵：Starbucks <b>$5.47</b>、Dutch Bros $5.20、McCafé $4.39、Dunkin\' $4.29、Tim Hortons 約 $4.2–4.6。價格是 C 級參考資料，只適合比較高低。',
          'U.S. tall hot latte: Starbucks <b>$5.47</b>, Dutch Bros $5.20, McCafé $4.39, Dunkin\' $4.29, Tim Hortons about $4.2–4.6. Prices are tier-C references, good only for relative comparison.'],
      go: ['competition'] },
    { id: 'pestel', q: ['外部環境（PESTEL）在看什麼？', 'What does the PESTEL page show?'],
      k: [['pestel', '外部環境', '外部壓力', 'external', 'environment']],
      a: function () { var x = sec(); if (!x || !x.pestel) return null; return [
        '外部環境用 PESTEL 六個面向看：<br>' + x.pestel.factors.map(function (f) { return '・<b>' + f.zh + '</b>：' + pz(f.summary.zh); }).join('<br>'),
        'The six PESTEL factors:<br>' + x.pestel.factors.map(function (f) { return '• <b>' + f.en + '</b>: ' + pe(f.summary.en); }).join('<br>')]; },
      go: ['environment'] },
    { id: 'bmc', q: ['商業模式畫布（BMC）怎麼看？', 'How do I read the Business Model Canvas?'],
      k: [['bmc', '商業模式', '畫布', '價值主張', '目標客群', '人物誌', 'canvas', 'business model', 'value proposition', 'persona']],
      a: ['左邊說明星巴克怎麼<b>創造價值</b>（效率與基礎設施），右邊說明怎麼把價值<b>傳遞給顧客</b>，中間是價值主張「星巴克體驗」：服務、便利、第三空間。點任一格可以看分析和證據；頁面最下面有目標客群與人物誌「數位常客」。',
          'The left side shows how Starbucks <b>creates value</b> (efficiency and infrastructure); the right side shows how it <b>delivers value</b> to customers. In the middle is the value proposition, the "Starbucks Experience": service, convenience and the third place. Tap any block for analysis and evidence; the persona "Digital Loyalist" is at the bottom of the page.'],
      go: ['business-model'] },
    { id: 'light', q: ['BMC 上的紅黃綠燈是什麼意思？', 'What do the red, yellow and green lights mean?'],
      k: [['燈', '紅燈', '黃燈', '綠燈', 'light', 'signal']],
      a: ['燈號由 Agent 每週自動標示：🟢 一般更新、🟡 特定變化、🔴 重大事件；沒有燈＝本週沒有相關消息。紅燈要有 A 級來源或 2 個獨立來源（C 級不算）。<b>燈號代表有什麼變化，不代表好壞</b>。',
          'The Agent sets the lights automatically: 🟢 general update, 🟡 specific change, 🔴 major event; no light = no related news this week. Red needs an A-grade source or two independent sources (C does not count). <b>Lights show change, not good or bad.</b>'],
      go: ['business-model', 'how-it-works'] },
    { id: 'rewards', q: ['Rewards 會員是什麼？', 'What is Starbucks Rewards?'],
      k: [['rewards', 'reward', '會員', '集點', '星星', 'loyalty', 'member', 'stars']],
      a: ['<b>Starbucks Rewards</b> 是星巴克的會員計畫：用 App 點餐或付款可以累積「星星」兌換飲料或餐點。FY2026 第二季起，美國與加拿大改為分級制（Green、Gold、Reserve），用來提高來店頻率。',
          '<b>Starbucks Rewards</b> is Starbucks\' loyalty program: members earn Stars when they order or pay in the app and redeem them for drinks or food. From Q2 FY2026 it became tiered (Green, Gold, Reserve) in the U.S. and Canada to raise visit frequency.'],
      go: ['business-model', 'glossary'], src: K10 },
    { id: 'news', q: ['最近有什麼重要新聞？', 'What is the key news lately?'],
      k: [['新聞', '消息', '本週', '這週', '頭條', '最近發生', '發生什麼', '最新', 'news', 'headline', 'this week', 'latest', 'happening']],
      a: function () { return latestNews(); },
      go: ['updates'] },
    { id: 'search', q: ['怎麼找以前的新聞？', 'How do I find older news?'],
      k: [['搜尋', '查', '找', '篩選', '關鍵字', '以前', '趨勢', 'search', 'find', 'filter', 'keyword', 'trend', 'older']],
      a: ['「06 最新動態」下方的<b>標記新聞紀錄</b>可以依季度、主題篩選，也可以輸入關鍵字搜尋；上面的<b>近兩年季度新聞趨勢</b>可以看每一季新聞集中在哪些主題。',
          'In "06 Latest updates", the <b>tagged news log</b> can be filtered by quarter and topic or searched by keyword; the <b>two-year quarterly news trends</b> above show which topics each quarter focused on.'],
      go: ['updates'] },
    { id: 'how', q: ['網站多久更新？怎麼運作？', 'How often is the site updated?'],
      k: [['更新', '多久', '運作', '自動', 'agent', '流程', 'update', 'how does', 'work', 'automatic', 'often']],
      a: ['Agent <b>每天早上 07:17</b>（台灣時間）自動執行：抓資料 → 存證據 → AI 起草 → 程式檢查 → 自動發布 → 留下紀錄。失敗會在 13:17、16:17、19:17 補跑。季度財務數字由維護者登錄。',
          'The Agent runs <b>every morning at 07:17</b> (Taiwan time): collect data → store evidence → AI draft → code checks → publish → log. If it fails, it retries at 13:17, 16:17 and 19:17. Quarterly financial figures are entered by the maintainer.'],
      go: ['how-it-works'] },
    { id: 'tier', q: ['A、B、C 來源標籤是什麼意思？', 'What do the A, B, C source labels mean?'],
      k: [['來源', '等級', '可信', '引用', 'abc', 'citation', 'source', 'tier', 'reliable', 'trust']],
      a: ['<b>A</b>＝官方（星巴克財報、SEC 申報、政府資料），可以單獨支持數字與結論；<b>B</b>＝主流媒體、研究報告或對手自己的資料；<b>C</b>＝其他網站，只供參考。點標籤可以打開原文。每日簡報由 AI 產生、沒有人工審核，推論都會標示「推論」。',
          '<b>A</b> = official (Starbucks filings, SEC, government), enough on its own; <b>B</b> = major media, research or rivals\' own materials; <b>C</b> = other sites, reference only. Tap a label to open the source. Daily briefs are AI-written and not reviewed by a person; inferences are always labeled.'],
      go: ['how-it-works'] },
    { id: 'term', q: ['看不懂名詞（例如 bps、同店銷售）怎麼辦？', 'I don\'t understand a term (e.g., bps).'],
      k: [['名詞', '看不懂', '術語', 'bps', '基點', '意思', 'term', 'jargon', 'define', 'glossary', 'mean']],
      a: ['「09 名詞解釋」可以搜尋所有名詞，財務名詞附公式和實際數字。例如 <b>bps</b>＝基點，100 bps＝1 個百分點；<b>同店銷售</b>＝開業滿一段時間的門市，銷售比去年多或少。',
          '"09 Glossary" lets you search every term; financial terms include a formula and real numbers. For example, <b>bps</b> = basis points, 100 bps = 1 percentage point; <b>comparable sales</b> = whether established stores sold more or less than last year.'],
      go: ['glossary'] },
    { id: 'team', q: ['這個網站是誰做的？', 'Who made this website?'],
      k: [['組員', '團隊', '誰做', '作者', '分工', '幾個人', '幾位', '做網站', '誰負責', 'team', 'who made', 'member', 'author']],
      a: ['BNA 課程第 1 組 Daily Grind 的 5 位組員，指導教授是駱世民老師。「08 團隊分工」有每位組員的分工和自我介紹影片。',
          'The five members of Group 1, Daily Grind, in the BNA course, taught by Prof. Shihmin Lo. "08 Team" shows each member\'s role and intro video.'],
      go: ['team'] },
    { id: 'start', q: ['第一次來，應該從哪裡開始看？', 'First time here — where should I start?'],
      k: [['開始', '第一次', '新手', '從哪', '怎麼看', '順序', 'start', 'first time', 'begin', 'where']],
      a: ['建議先看「01 總覽」的 2 分鐘影片和核心問題，再依序看 02 外部環境 → 03 競爭分析 → 04 商業模式 → 05 財務表現（由外到內），最後看 06 最新動態了解最近的變化。',
          'Start with the 2-minute video and core question on "01 Overview", then 02 External environment → 03 Competition → 04 Business model → 05 Financials (outside in), and finally 06 Latest updates for recent changes.'],
      go: ['overview', 'environment'] },
    { id: 'tools', q: ['怎麼切換英文、深色模式或語音導覽？', 'How do I switch language, dark mode or audio?'],
      k: [['英文', '中文', '語言', '深色', '暗', '語音', '朗讀', '聲音', 'english', 'chinese', 'language', 'dark', 'audio', 'read aloud']],
      a: ['都在右上角：<b>English／中文</b> 切換語言、<b>◐</b> 切換明亮／深色、<b>🔊</b> 語音導覽（再按一次停止）。每個區塊右上角的 🔊 可以只聽那一段。',
          'All in the top-right corner: <b>English / 中文</b> switches language, <b>◐</b> switches light/dark, <b>🔊</b> plays the audio guide (press again to stop). The 🔊 on each section plays just that part.'],
      go: [] }
  ];
  byIdRaw('cost').a = byIdRaw('why').a;
  var SUGGEST = ['about', 'core', 'why', 'future', 'aiview', 'topnews'];
  var S2T = '營营 業业 獲获 門门 競竞 爭争 對对 價价 聞闻 趨趋 勢势 銷销 數数 費费 運运 財财 報报 員员 組组 詞词 釋释 燈灯 級级 來来 時时 間间 會会 麼么 為为 這这 裡里 讀读 環环 經经 濟济 實实 論论 尋寻 語语 潤润 長长 億亿 萬万 體体 題题 關关 稅税 務务 應应 該该 從从 問问 嗎吗 麥麦 當当 勞劳 幾几 開开 現现 進进 態态 績绩 設设 計计 說说 個个 點点 還还 沒没 變变 誰谁 團团 隊队 與与 錢钱 貴贵 鐵铁 畫画 紅红 黃黄 綠绿 確确 動动 頁页 順顺 換换 聲声 標标 準准 誌志 擬拟 篩筛 選选 員员 歡欢 據据 證证 線线'.split(' ');
  var T = {}; S2T.forEach(function (p) { if (p.length === 2 && p[0] !== p[1]) T[p[1]] = p[0]; });
  function norm(s) { return s.toLowerCase().replace(/[一-鿿]/g, function (c) { return T[c] || c; }); }
  function score(it, q) {
    var tot = 0;
    for (var g = 0; g < it.k.length; g++) {
      var hit = 0; it.k[g].forEach(function (w) { if (has(q, w)) hit = Math.max(hit, w.length); });
      if (!hit) return 0; tot += 10 + hit;
    }
    return tot;
  }
  function has(q, w) { if (/^[a-z]{1,3}$/.test(w)) return new RegExp('(^|[^a-z])' + w + '([^a-z]|$)').test(q); return q.indexOf(w) >= 0; }
  function find(q) { q = norm(q); var best = null, bs = 0; QA.forEach(function (it) { var s = score(it, q); if (s > bs) { bs = s; best = it; } }); return best; }
  function strip(t) { return norm(t).replace(/[\s?？!！。.,，、:：'’"「」—-]/g, ''); }
  function resolve(text) {
    var sq = strip(text), ex = QA.filter(function (it) { return strip(it.q[0]) === sq || strip(it.q[1]) === sq; })[0];
    if (ex) return ex;
    var q = norm(text), it = find(text), rs = it ? score(it, q) : 0, ent = entities(q);
    if (ent && (!it || ent.s > rs)) return ent;
    var hit = 0; if (it) it.k.forEach(function (g) { g.forEach(function (w) { if (has(q, w)) hit = Math.max(hit, w.length); }); });
    var ss = (!it || hit <= 3) ? searchSite(text) : null;
    if (ss && (!it || ss.lcs >= hit + 3)) return ss;
    return it || ss;
  }
  var root, body, input, opened = false, lastLang = null, mode = 'faq';
  var FAQ = [
    { t: ['關於這個網站', 'About this site'], ids: ['about', 'start', 'pages', 'how', 'tier', 'evid', 'ai', 'team'] },
    { t: ['北美經營表現', 'How North America is doing'], ids: ['core', 'why', 'margin', 'rev', 'comp', 'stores', 'gm', 'staff'] },
    { t: ['策略、洞察與未來', 'Strategy, insight and what\'s next'], ids: ['insight', 'future', 'bmc', 'light', 'rivals', 'price', 'delivery', 'ceo'] },
    { t: ['新聞與 AI 分析', 'News and AI analysis'], ids: ['aiview', 'news', 'topnews', 'busyq', 'search'] },
    { t: ['名詞與操作', 'Terms and how to use'], ids: ['term', 'rewards', 'union', 'tools'] }
  ];
  var FL = null;
  function qlang(t) { return /[一-鿿]/.test(t) ? 'zh' : (/[a-z]/i.test(t) ? 'en' : null); }
  function en() { return FL ? FL === 'en' : document.body.dataset.lang === 'en'; }
  function L(p) { return en() ? p[1] : p[0]; }
  function esc(s) { return s.replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function byId(id) { return QA.filter(function (x) { return x.id === id; })[0]; }
  function chips(ids) { return '<div class="dgq-chips">' + ids.map(function (id) { return '<button type="button" class="dgq-chip" data-q="' + id + '">' + esc(L(byId(id).q)) + '</button>'; }).join('') + '</div>'; }
  function ansHtml(it) {
    var av = typeof it.a === 'function' ? it.a(it._t || '') : it.a; if (!av) { av = ['目前讀不到這項資料，請到「06 最新動態」查看。', 'This data is not available right now; see "06 Latest updates".']; }
    var h = '<div>' + L(av) + (it.src ? ' <a class="dgq-ref" href="' + it.src[2] + '" target="_blank" rel="noopener">[' + (en() ? it.src[1] : it.src[0]) + ']</a>' : '') + '</div>';
    if (it.go && it.go.length) h += '<div class="dgq-go">' + it.go.map(function (p) { return '<a href="#' + p + '">' + (en() ? 'Go to → ' : '去看 → ') + L(PG[p]) + '</a>'; }).join('') + '</div>';
    return h;
  }
  function add(html, who) { var d = document.createElement('div'); d.className = 'dgq-msg dgq-' + who; d.innerHTML = html; body.appendChild(d); body.scrollTop = body.scrollHeight; }
  function chatMode() {
    if (mode === 'chat') return; mode = 'chat';
    body.innerHTML = '<button type="button" class="dgq-back">' + (en() ? '← Back to FAQ' : '← 回到常見問題') + '</button>';
  }
  function ask(text, it) {
    FL = qlang(text);
    try {
    chatMode();
    add(esc(text), 'me');
    it = it || resolve(text);
    if (it) { it._t = text; add(ansHtml(it), 'bot'); }
    else add((en() ? 'Sorry, the site has nothing on that. I can only answer from this site\'s content. Try rephrasing, or one of these:' : '抱歉，網站上找不到這個問題的資料。我只能回答這個網站的內容，可以換個說法，或試試：') + chips(['about', 'core', 'future']), 'bot');
      } finally { FL = null; }
  }

  function faq() {
    mode = 'faq';
    body.innerHTML = '<p class="dgq-hi">' + (en() ? 'Tap a question to see the answer, or type your own below.' : '點一個問題就能看到答案，也可以在下面直接輸入。') + '</p>' +
      FAQ.map(function (g, gi) {
        return '<details class="dgq-cat"><summary>' + esc(L(g.t)) + '<span>' + g.ids.length + '</span></summary>' +
          g.ids.filter(byId).map(function (id) { return '<details class="dgq-qa" data-q="' + id + '"><summary>' + esc(L(byId(id).q)) + '</summary><div class="dgq-a"></div></details>'; }).join('') + '</details>';
      }).join('');
  }
  function labels() {
    root.querySelector('.dgq-title').textContent = en() ? 'Site Guide · FAQ' : '導覽小幫手・常見問題';
    root.querySelector('.dgq-note').textContent = en() ? 'Answers come from this site, not live AI' : '答案來自本站內容，不是即時 AI';
    input.placeholder = en() ? 'Ask a question…' : '輸入問題…';
    root.querySelector('.dgq-send').setAttribute('aria-label', en() ? 'Ask' : '送出');
    root.querySelector('.dgq-fab').setAttribute('aria-label', en() ? 'Open site guide' : '開啟導覽小幫手');
    root.querySelector('.dgq-x').setAttribute('aria-label', en() ? 'Close' : '關閉');
  }
  function sync() { if (!root) return; labels(); var l = en(); if (l !== lastLang) { lastLang = l; faq(); } }
  function build() {
    root = document.createElement('div'); root.id = 'dgq';
    root.innerHTML = '<button type="button" class="dgq-fab"><svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 5h16v11H9l-5 4z"/><path d="M9.5 9.2a2.5 2.5 0 1 1 3.3 2.4c-.5.2-.8.6-.8 1.1v.3"/><circle cx="12" cy="15" r=".6" fill="#fff"/></svg></button>' +
      '<div class="dgq-panel" role="dialog" aria-modal="false"><div class="dgq-head"><div><strong class="dgq-title"></strong><span class="dgq-note"></span></div><button type="button" class="dgq-x">✕</button></div><div class="dgq-body" aria-live="polite"></div>' +
      '<form class="dgq-form"><input type="text" class="dgq-in" autocomplete="off" enterkeyhint="send"><button type="submit" class="dgq-send"><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg></button></form></div>';
    document.body.appendChild(root);
    body = root.querySelector('.dgq-body'); input = root.querySelector('.dgq-in');
    root.querySelector('.dgq-fab').addEventListener('click', function () { opened = true; root.classList.add('dgq-open'); sync(); });
    root.querySelector('.dgq-x').addEventListener('click', function () { opened = false; root.classList.remove('dgq-open'); });
    var composing = false;
    input.addEventListener('compositionstart', function () { composing = true; });
    input.addEventListener('compositionend', function () { composing = false; });
    root.querySelector('.dgq-form').addEventListener('submit', function (e) { e.preventDefault(); if (composing) return; var v = input.value.trim(); if (!v) return; input.value = ''; ask(v); });
    body.addEventListener('toggle', function (e) { var d = e.target; if (!d.classList || !d.classList.contains('dgq-qa') || !d.open) return; var a = d.querySelector('.dgq-a'); if (!a.innerHTML) { var it = byId(d.getAttribute('data-q')); it._t = L(it.q); a.innerHTML = ansHtml(it); } }, true);
    body.addEventListener('click', function (e) {
      if (e.target.closest('.dgq-back')) { faq(); return; }
      var c = e.target.closest('.dgq-chip'); if (c) { var it = byId(c.getAttribute('data-q')); ask(L(it.q), it); return; }
      var a = e.target.closest('a[href^="#"]'); if (a && window.innerWidth <= 700) { opened = false; root.classList.remove('dgq-open'); }
    });
    new MutationObserver(sync).observe(document.body, { attributes: true, attributeFilter: ['data-lang'] });
    sync();
  }
  window.DGGuide = { find: function (q) { var it = resolve(q); return it ? (it.id || (it.a && it.a[0] ? String(it.a[0]).replace(/<[^>]+>/g, '').slice(0, 60) : 'entity')) : null; } };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', build); else build();
})();
</script></body></html>"""


if __name__ == "__main__":
    sys.exit(main())
