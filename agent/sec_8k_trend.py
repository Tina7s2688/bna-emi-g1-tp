"""Quarterly trend of Starbucks 8-K filings by topic (SEC EDGAR, no rate-limit issues).

Each 8-K lists official "Item" codes. We map item codes to topics, so tags are rule-based and reproducible:
  2.02 results -> earnings | 2.05 exit/restructuring, 2.06 impairments -> closures
  5.02 officers/directors -> leadership | 1.01/1.02 material agreements -> deals
  5.07 shareholder vote, 5.03 bylaws -> governance | 7.01 Reg FD, 8.01 other events -> other announcements
Outputs: data/sec_8k_log.json, data/sec_8k_quarterly.csv, data/sec_8k_check.md
"""
from __future__ import annotations

import csv
import json
import os
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from fetch_sec import AGENT_DIR, fetch, load_dotenv

DATA = AGENT_DIR / "data"
CIK = "0000829224"
START = date(2024, 10, 1)  # 2024Q4 onward = two years
ITEM_TAGS = {
    "2.02": "earnings", "2.05": "closures", "2.06": "closures",
    "5.02": "leadership", "1.01": "deals", "1.02": "deals",
    "5.07": "governance", "5.03": "governance", "7.01": "announcements", "8.01": "announcements",
}
TAG_LABELS = {
    "earnings": ("財報", "Earnings results"), "closures": ("關店／重組／減損", "Closures, restructuring, impairments"),
    "leadership": ("高層異動", "Leadership changes"), "deals": ("重大合約", "Material agreements"),
    "governance": ("公司治理", "Governance"), "announcements": ("其他公告", "Other announcements"),
}


def cal_quarter(d: str) -> str:
    y, m = int(d[:4]), int(d[5:7])
    return f"{y}Q{(m - 1) // 3 + 1}"


def main() -> int:
    load_dotenv()
    ua = os.environ.get("SEC_USER_AGENT", "").strip()
    if not ua:
        sys.exit("SEC_USER_AGENT is not set (see .env.example)")
    sub = json.loads(fetch(f"https://data.sec.gov/submissions/CIK{CIK}.json", ua))
    r = sub["filings"]["recent"]
    log = []
    for i, form in enumerate(r["form"]):
        if form != "8-K":
            continue
        fd = r["filingDate"][i]
        if date.fromisoformat(fd) < START:
            continue
        items = [x.strip() for x in (r["items"][i] or "").split(",") if x.strip()]
        tags = sorted({ITEM_TAGS[x] for x in items if x in ITEM_TAGS})
        acc = r["accessionNumber"][i].replace("-", "")
        log.append({"date": fd, "quarter": cal_quarter(fd), "items": items, "tags": tags,
                    "url": f"https://www.sec.gov/Archives/edgar/data/829224/{acc}/{r['primaryDocument'][i]}",
                    "source": "SEC EDGAR submissions API"})
    log.sort(key=lambda x: x["date"])
    (DATA / "sec_8k_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")

    quarters = sorted({x["quarter"] for x in log})
    with open(DATA / "sec_8k_quarterly.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["quarter", "tag", "tag_zh", "tag_en", "filings"])
        for q in quarters:
            w.writerow([q, "all", "全部", "All 8-Ks", sum(1 for x in log if x["quarter"] == q)])
            for t, (zh, en) in TAG_LABELS.items():
                w.writerow([q, t, zh, en, sum(1 for x in log if x["quarter"] == q and t in x["tags"])])

    problems = []
    for x in log:
        if not x["items"]:
            problems.append(f"{x['date']} has no item codes")
        elif not x["tags"]:
            problems.append(f"{x['date']} items {x['items']} not mapped to a tag")
    unknown = Counter(i for x in log for i in x["items"] if i not in ITEM_TAGS)
    rep = ["# SEC 8-K trend check", "",
           f"- 8-K filings since {START}: {len(log)} across {len(quarters)} quarters",
           f"- Per quarter: {dict(Counter(x['quarter'] for x in log))}",
           f"- Per tag: {dict(Counter(t for x in log for t in x['tags']))}",
           f"- Unmapped item codes (exhibits etc., fine): {dict(unknown)}",
           f"- Problems: {len(problems)}", *[f"  - {p}" for p in problems]]
    (DATA / "sec_8k_check.md").write_text("\n".join(rep) + "\n", encoding="utf-8")
    print("\n".join(rep))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
