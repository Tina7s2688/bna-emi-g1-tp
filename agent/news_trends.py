"""Two-year quarterly news trends for Starbucks from GDELT (free, no key).

Outputs
  data/news_trend_quarterly.csv  quarter x tag: raw article counts and share of all GDELT coverage
  data/news_log.json             tagged article list (title, url, domain, date, tags)
  data/news_trend_check.md       automatic check report

Rules
  - GDELT asks for at most one request every 5 seconds; we wait 6 s.
  - Counts are "articles GDELT indexed that mention Starbucks", not all news.
  - Tags come from keyword rules on the headline (no AI), so every tag is reproducible.
"""
from __future__ import annotations

import csv
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parent
DATA = AGENT_DIR / "data"
API = "https://api.gdeltproject.org/api/v2/doc/doc"
UA = "Mozilla/5.0 (course research script; GDELT DOC API)"
START, END = "20241001000000", None  # 8 full quarters 2024Q4–2026Q3, plus the current partial quarter
BASE = 'starbucks sourcelang:english'

# tag id: (zh, en, GDELT query add-on, headline regex)
TAGS = {
    "earnings":   ("財報與業績", "Earnings & results", '(earnings OR revenue OR profit OR "same-store")',
                   r"earning|revenue|profit|quarter|sales|results|comparable|same-store|guidance|outlook|stock|shares|investor"),
    "closures":   ("關店與裁員", "Closures & layoffs", '(closures OR closing OR layoffs OR restructuring)',
                   r"clos|layoff|lay off|job cut|cuts? jobs|restructur|shutter|shut down"),
    "labor":      ("員工與工會", "Workers & union", '(union OR strike OR baristas OR workers)',
                   r"union|strike|barista|worker|staff|labor|labour|wage|employee|walkout"),
    "menu":       ("產品與菜單", "Products & menu", '(menu OR drink OR latte OR matcha)',
                   r"menu|drink|latte|matcha|frappuccino|beverage|cold brew|refresher|holiday cup|red cup|pumpkin|food|protein|cup"),
    "digital":    ("數位與會員", "Digital & rewards", '(app OR "mobile order" OR rewards OR delivery)',
                   r"\bapp\b|mobile order|rewards|loyalty|delivery|digital|\bai\b|technology|ordering"),
    "intl":       ("中國與國際", "China & international", '(china OR international OR "joint venture")',
                   r"china|chinese|international|india|japan|korea|joint venture|boyu|overseas|global"),
    "strategy":   ("高層與策略", "Leadership & strategy", '(niccol OR ceo OR "back to starbucks" OR turnaround)',
                   r"niccol|\bceo\b|\bcfo\b|executive|back to starbucks|turnaround|strategy|plan|leadership|board"),
}


CACHE = DATA / "gdelt_cache"
CACHE_ONLY = os.environ.get("GDELT_CACHE_ONLY") == "1"  # build from cached calls only, no network
PAUSE = int(os.environ.get("GDELT_PAUSE", "240"))  # seconds between GDELT calls (it throttles hard)


def get(params: dict) -> dict:
    """GDELT call with a disk cache (so reruns skip finished calls) and slow backoff."""
    import hashlib
    url = API + "?" + urllib.parse.urlencode(params)
    CACHE.mkdir(parents=True, exist_ok=True)
    cf = CACHE / (hashlib.sha1(url.encode()).hexdigest()[:16] + ".json")
    if cf.exists():
        return json.loads(cf.read_text(encoding="utf-8"))
    if CACHE_ONLY:
        raise RuntimeError("not cached (GDELT_CACHE_ONLY=1)")
    for attempt in range(5):
        time.sleep(PAUSE if attempt == 0 else max(PAUSE, 300) * attempt)
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                body = r.read().decode("utf-8", "replace")
            if body.lstrip().startswith("{"):
                d = json.loads(body)
                cf.write_text(json.dumps(d), encoding="utf-8")
                return d
            print(f"  not JSON (try {attempt+1}): {body[:80]!r}", file=sys.stderr)
        except Exception as e:  # network hiccup or 429
            print(f"  error (try {attempt+1}): {e}", file=sys.stderr)
    raise RuntimeError(f"GDELT failed: {params.get('query')} {params.get('mode')}")


def quarter(d: str) -> str:
    y, m = int(d[:4]), int(d[4:6])
    return f"{y}Q{(m - 1) // 3 + 1}"


def timeline(query: str, end: str) -> dict:
    """Return {quarter: (raw_count, total_monitored)} from timelinevolraw."""
    d = get({"query": query, "mode": "timelinevolraw", "startdatetime": START,
             "enddatetime": end, "format": "json"})
    out = defaultdict(lambda: [0, 0])
    for x in d["timeline"][0]["data"]:
        q = quarter(x["date"])
        out[q][0] += int(x["value"])
        out[q][1] += int(x.get("norm", 0))
    return out


def quarter_bounds(end: str):
    y, q = int(START[:4]), (int(START[4:6]) - 1) // 3 + 1
    while True:
        sm = (q - 1) * 3 + 1
        s = f"{y}{sm:02d}01000000"
        ny, nq = (y, q + 1) if q < 4 else (y + 1, 1)
        e = f"{ny}{(nq - 1) * 3 + 1:02d}01000000"
        s = max(s, START)
        if s >= end:
            return
        yield f"{y}Q{q}", s, min(e, end)
        y, q = ny, nq


def tag_title(title: str) -> list[str]:
    t = title.lower()
    return [k for k, v in TAGS.items() if re.search(v[3], t)]


def main() -> None:
    end = END or datetime.now(timezone.utc).strftime("%Y%m%d000000")
    DATA.mkdir(exist_ok=True)

    print("1/3 total volume")
    try:
        total = timeline(BASE, end)
    except RuntimeError as ex:  # keep the last good total-volume file
        print(f"  total volume not refreshed ({ex}); keeping existing news_trend_quarterly.csv")
        total = {}
    quarters = sorted(total)
    if total:
      with open(DATA / "news_trend_quarterly.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["quarter", "tag", "articles", "all_gdelt_articles", "share_per_100k"])
        for q in quarters:
            norm = total[q][1]
            w.writerow([q, "all", total[q][0], norm, round(total[q][0] / norm * 1e5, 2) if norm else ""])
    if not quarters:
        quarters = [r["quarter"] for r in csv.DictReader(open(DATA / "news_trend_quarterly.csv", encoding="utf-8-sig"))]

    print("3/3 article lists")
    seen, log, missing = set(), [], []
    for q, s, e in quarter_bounds(end):
        try:
            d = get({"query": BASE, "mode": "artlist", "maxrecords": 250, "sort": "hybridrel",
                     "startdatetime": s, "enddatetime": e, "format": "json"})
        except RuntimeError as ex:  # rate-limited or not cached: publish what we have, mark the gap
            print(f"  {q}: article list missing ({ex})")
            missing.append(q)
            continue
        for a in d.get("articles", []):
            if quarter(a["seendate"][:8]) != q:  # API end bound is inclusive; drop the next quarter's first day
                continue
            key = re.sub(r"\W+", " ", a.get("title", "").lower()).strip()
            if not key or a["url"] in seen or key in seen:
                continue
            seen.update([a["url"], key])
            log.append({"quarter": q, "date": a["seendate"][:8], "title": a["title"].strip(),
                        "url": a["url"], "domain": a.get("domain", ""),
                        "country": a.get("sourcecountry", ""), "tags": tag_title(a["title"]),
                        "source": "GDELT DOC 2.0 API"})
    log.sort(key=lambda x: x["date"])
    (DATA / "news_log_meta.json").write_text(json.dumps({"missing_quarters": missing,
        "run": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")}), encoding="utf-8")
    (DATA / "news_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---- automatic checks ----
    problems = []
    lo, hi = START[:8], end[:8]
    for a in log:
        if not (lo <= a["date"] <= hi):
            problems.append(f"date out of range: {a['date']} {a['url']}")
        if not a["url"].startswith(("http://", "https://")):
            problems.append(f"bad url: {a['url']}")
        if quarter(a["date"]) != a["quarter"]:
            problems.append(f"quarter mismatch: {a['date']} vs {a['quarter']}")
        if "starbucks" not in a["title"].lower():
            a["mentions_in_title"] = False
    # tag share per quarter, from the article sample
    with open(DATA / "news_tag_quarterly.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["quarter", "tag", "tag_zh", "tag_en", "articles_in_sample", "sample_size", "share"])
        for q in sorted(per_q_all := Counter(a["quarter"] for a in log)):
            n = per_q_all[q]
            for k, v in TAGS.items():
                c = sum(1 for a in log if a["quarter"] == q and k in a["tags"])
                w.writerow([q, k, v[0], v[1], c, n, round(c / n, 3) if n else ""])
    tagged = sum(1 for a in log if a["tags"])
    no_sbux = sum(1 for a in log if a.get("mentions_in_title") is False)
    per_q = Counter(a["quarter"] for a in log)
    rep = [
        "# News trend check", "",
        f"- Run: {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC; range {lo}–{hi}",
        f"- Quarters: {', '.join(quarters)}",
        f"- Article log: {len(log)} unique articles; {tagged} tagged ({tagged/len(log):.0%}); "
        f"{no_sbux} do not say 'Starbucks' in the headline" if log else "- Article log: 0",
        f"- Articles per quarter: {dict(sorted(per_q.items()))}",
        f"- Quarters without an article list (rate-limited; retry later): {missing or 'none'}",
        f"- Problems: {len(problems)}",
        *[f"  - {p}" for p in problems[:50]],
    ]
    (DATA / "news_trend_check.md").write_text("\n".join(rep) + "\n", encoding="utf-8")
    print("\n".join(rep))
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
