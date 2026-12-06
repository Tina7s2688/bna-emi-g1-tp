"""Build the evidence store (simple RAG retrieval) — see ANALYSIS_PLAYBOOK.md §4 step 1.

Corpus: FY2026 10-K text + SEC 8-K earnings/restructuring releases (+ GDELT headlines if available).
Passages are matched by section keywords and saved to data/evidence.json.

The store is APPEND-ONLY: a passage keeps its ID forever (keyed by content hash);
re-runs only add new passages and update `last_checked`. Nothing is deleted.
N1.txt (copyrighted media text) is excluded on purpose.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parent
DATA = AGENT_DIR / "data"
STORE = DATA / "evidence.json"
K10_URL = "https://www.sec.gov/Archives/edgar/data/829224/000082922426000162/sbux-20260927.htm"

DOCS = [  # (doc_id, file, title, date, url)
    ("10K-FY2026", DATA / "raw/10k_FY2026.txt", "Starbucks FY2026 Form 10-K", "2026-11", K10_URL),
    ("N2", DATA / "news_text/N2.txt", "Q4 & FY2026 results release (8-K Ex.99.1)", "2026-10-29", None),
    ("N3", DATA / "news_text/N3.txt", "Q4 & FY2025 results release (8-K Ex.99.1)", "2025-10-29", None),
    ("S8K-20260729", DATA / "news_text/S8K-20260729.txt", "Q3 FY2026 results release (8-K Ex.99.1)", "2026-07-29", "https://www.sec.gov/Archives/edgar/data/829224/000082922426000129/sbux-06282026xearningsrele.htm"),
    ("S8K-20260924", DATA / "news_text/S8K-20260924.txt", "8-K: restructuring / store closures", "2026-09-24", "https://www.sec.gov/Archives/edgar/data/829224/000082922426000145/sbux-20260922.htm"),
]

# section -> keyword regexes (case-insensitive). Score = number of distinct patterns hit.
SECTIONS = {
    "pestel_political": [r"tariff", r"trade polic", r"government", r"china", r"geopolit", r"political", r"sanction", r"conflict"],
    "pestel_economic": [r"inflation", r"commodit", r"coffee prices?|green coffee", r"wage", r"consumer spending|discretionary", r"interest rate", r"foreign currency|exchange rate", r"economic"],
    "pestel_social": [r"consumer (preference|behavior|habit)", r"third place", r"health|wellness", r"demographic|generation", r"union|collective bargaining", r"community", r"partners?\b.*(culture|experience)", r"customer (experience|connection)"],
    "pestel_technological": [r"digital", r"mobile order", r"\bapp\b|application", r"technolog", r"automation|equipment", r"artificial intelligence|\bai\b", r"cyber", r"loyalty|rewards"],
    "pestel_environmental": [r"climate", r"sustainab", r"weather", r"environment", r"packaging|waste|recycl", r"water", r"emission|carbon"],
    "pestel_legal": [r"\blaw\b|laws\b|legislation", r"regulat", r"litigation|lawsuit|legal proceeding", r"privacy", r"food safety", r"labor (law|relations)", r"\btax"],
    "target_audience": [r"customer", r"rewards|loyalty", r"members?\b", r"guests?\b", r"frequency|visits", r"segment", r"demograph", r"third place"],
    "bmc_focus": [r"back to starbucks", r"green apron", r"coffeehouse experience|customer experience", r"service", r"remodel|uplift|seating", r"smart queue|throughput", r"labor hours|staffing", r"closure|closing"],
    "value_chain": [r"sourc(e|ing)", r"roast", r"distribut", r"supply chain", r"supplier", r"licens", r"coffeehouse operat", r"logistic"],
    "competition": [r"compet", r"specialty coffee", r"quick-service", r"ready-to-drink", r"price|pricing", r"market share", r"prime (retail )?locations"],
    "insight": [r"operating margin", r"restructuring", r"comparable (store )?sales", r"transactions?", r"average ticket", r"labor", r"store operating expenses|coffeehouse operating", r"outlook|guidance"],
}
TOP_K = 12
NOISE = re.compile(r"http://fasb\.org|xbrl|^\W*$|^[\d\s,.$()%—–-]+$", re.I)


def doc_url(path: Path, given: str | None) -> str:
    if given:
        return given
    first = path.read_text(encoding="utf-8", errors="replace").splitlines()[0]
    return first.split("SOURCE_URL:", 1)[1].strip() if first.startswith("SOURCE_URL:") else ""


def passages(path: Path):
    """Split text into passages of roughly 150–1,000 characters (paragraph-based)."""
    buf = ""
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or NOISE.search(line) or line.startswith("SOURCE_URL:"):
            if len(buf) >= 150:
                yield buf
            buf = "" if len(buf) >= 150 else buf
            continue
        buf = f"{buf} {line}".strip() if buf else line
        if len(buf) >= 1000:
            yield buf[:1200]
            buf = ""
    if len(buf) >= 150:
        yield buf


def main() -> None:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    store = json.loads(STORE.read_text(encoding="utf-8")) if STORE.exists() else {"items": []}
    by_hash = {e["hash"]: e for e in store["items"]}
    next_n = max([int(e["id"][1:]) for e in store["items"]] or [0]) + 1

    corpus = []
    for doc_id, path, title, date, url in DOCS:
        if not path.exists():
            print(f"skip missing {path.name}")
            continue
        u = doc_url(path, url)
        for i, p in enumerate(passages(path)):
            corpus.append({"doc": doc_id, "title": title, "date": date, "url": u, "pos": i, "text": p})
    print(f"corpus: {len(corpus)} passages from {len({c['doc'] for c in corpus})} documents")

    added = 0
    hits_per_section = {}
    for sec, pats in SECTIONS.items():
        rx = [re.compile(p, re.I) for p in pats]
        scored = []
        for c in corpus:
            s = sum(1 for r in rx if r.search(c["text"]))
            if s >= 2:  # at least two distinct keywords
                scored.append((s, -len(c["text"]), c))
        scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
        top = [c for _, _, c in scored[:TOP_K]]
        hits_per_section[sec] = len(top)
        for c in top:
            h = hashlib.sha256(c["text"].encode()).hexdigest()[:16]
            e = by_hash.get(h)
            if e is None:
                e = {"id": f"E{next_n:03d}", "hash": h, "doc": c["doc"], "title": c["title"],
                     "date": c["date"], "url": c["url"], "pos": c["pos"], "text": c["text"],
                     "sections": [], "first_seen": now}
                next_n += 1
                added += 1
                store["items"].append(e)
                by_hash[h] = e
            if not e.get("url") and c["url"]:  # fill a missing link without changing the evidence text
                e["url"] = c["url"]
            if sec not in e["sections"]:
                e["sections"].append(sec)
            e["last_checked"] = now

    store.update({"_note": "Append-only evidence store. See ANALYSIS_PLAYBOOK.md.", "updated": now})
    STORE.write_text(json.dumps(store, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"evidence: {len(store['items'])} items ({added} new)")
    for s, n in hits_per_section.items():
        print(f"  {s:22s} {n}")


if __name__ == "__main__":
    main()
