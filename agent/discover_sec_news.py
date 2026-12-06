"""Find new Starbucks 8-K filings on SEC EDGAR and add them to the news input automatically.

Replaces the manual step "D finds SEC news". Media news (non-SEC) is still added by people.

Input : data/raw/submissions.json (from fetch_sec.py), data/news_input.json
Output: new items appended to data/news_input.json, full text in data/news_text/<id>.txt
Run   : python discover_sec_news.py [--days 120] [--max 5]

Rules (PRD 4.4, kept simple and deterministic):
- Only 8-K items that can affect demand, operations, revenue or cost are taken:
  2.02 results, 2.05 restructuring/exit costs, 5.02 executive changes, 7.01/8.01 announcements, 1.01 agreements.
  Shareholder-vote-only filings (5.07) are skipped.
- Only filings from the last N days, at most M new items per run (keeps model calls inside the cap).
- Already-listed filings (same accession number) are never added twice.
"""
import argparse
import json
import re
import sys
from datetime import date, timedelta

from fetch_filing_text import html_to_text
from fetch_sec import AGENT_DIR, fetch, load_dotenv
import os

DATA = AGENT_DIR / "data"
CIK = "829224"
ITEMS = {
    "1.01": "Material agreement 重大合約",
    "2.02": "Results of operations 財務結果",
    "2.05": "Exit / restructuring costs 退出或重組成本",
    "5.02": "Executive change 主管異動",
    "7.01": "Regulation FD disclosure 公開揭露",
    "8.01": "Other events 其他事件",
}


def pick_document(acc_nodash, primary, ua):
    """Prefer the press-release exhibit (e.g. EX-99.1); fall back to the 8-K itself."""
    idx = json.loads(fetch(f"https://www.sec.gov/Archives/edgar/data/{CIK}/{acc_nodash}/index.json", ua))
    names = [i["name"] for i in idx["directory"]["item"]]
    exhibits = [n for n in names if n.endswith(".htm") and n != primary
                and not re.match(r"R\d+\.htm$", n) and "index" not in n]
    doc = exhibits[0] if exhibits else primary
    return f"https://www.sec.gov/Archives/edgar/data/{CIK}/{acc_nodash}/{doc}", bool(exhibits)


def headline(text, is_exhibit, fallback):
    if is_exhibit:
        for line in text.splitlines():
            line = line.strip()
            if "Starbucks" in line and 15 < len(line) < 200:
                return line
    return fallback


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=120)
    ap.add_argument("--max", type=int, default=5)
    args = ap.parse_args()
    load_dotenv()
    ua = os.environ.get("SEC_USER_AGENT")
    if not ua:
        sys.exit("SEC_USER_AGENT is not set (see .env.example)")

    recent = json.loads((DATA / "raw" / "submissions.json").read_text(encoding="utf-8"))["filings"]["recent"]
    input_path = DATA / "news_input.json"
    items = json.loads(input_path.read_text(encoding="utf-8"))
    known = {re.sub(r"\D", "", m) for it in items for m in re.findall(r"/(\d{18})/", it.get("url", ""))}

    latest = max(recent["filingDate"])
    since = (date.fromisoformat(latest) - timedelta(days=args.days)).isoformat()
    added = []
    for i, form in enumerate(recent["form"]):
        if form != "8-K" or recent["filingDate"][i] < since:
            continue
        codes = [c for c in recent["items"][i].split(",") if c in ITEMS]
        acc = recent["accessionNumber"][i].replace("-", "")
        if not codes or acc in known:
            continue
        if len(added) >= args.max:
            print(f"LIMIT reached ({args.max}); older filings left for the next run")
            break
        url, is_exhibit = pick_document(acc, recent["primaryDocument"][i], ua)
        text = html_to_text(fetch(url, ua).decode("utf-8", "replace"))
        filed = recent["filingDate"][i]
        item_id = f"S8K-{filed.replace('-', '')}"
        (DATA / "news_text" / f"{item_id}.txt").write_text(text, encoding="utf-8")
        desc = "; ".join(ITEMS[c] for c in codes)
        items.append({
            "id": item_id,
            "title": headline(text, is_exhibit, f"Starbucks Form 8-K: {desc}"),
            "date": filed,
            "source": f"Starbucks Form 8-K ({', '.join(codes)}), SEC EDGAR — found automatically",
            "url": url,
            "market": "Company-wide (SEC filing)",
            "text_file": f"news_text/{item_id}.txt",
            "origin": "auto_sec",
        })
        added.append(f"{item_id} [{', '.join(codes)}] {items[-1]['title'][:70]}")

    input_path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"SEC 8-K filings since {since}: {len(added)} new item(s) added")
    for a in added:
        print("  +", a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
