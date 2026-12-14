"""Fill only the quarters missing from data/news_log.json (GDELT was rate-limited earlier).

Same query, rules and tags as news_trends.py. Quarters already saved are not touched.
Waits GDELT_PAUSE seconds (default 240) before each call; stops asking for a quarter after the normal retries.
"""
import csv, json, re, sys
from collections import Counter
from datetime import datetime, timezone
import news_trends as nt

D = nt.DATA


def main() -> None:
    end = datetime.now(timezone.utc).strftime("%Y%m%d000000")
    log = json.loads((D / "news_log.json").read_text(encoding="utf-8"))
    have = {a["quarter"] for a in log}
    seen = {a["url"] for a in log} | {re.sub(r"\W+", " ", a["title"].lower()).strip() for a in log}
    missing = []
    for q, s, e in nt.quarter_bounds(end):
        if q in have:
            continue
        try:
            d = nt.get({"query": nt.BASE, "mode": "artlist", "maxrecords": 250, "sort": "hybridrel",
                        "startdatetime": s, "enddatetime": e, "format": "json"})
        except RuntimeError as ex:
            print(q, "missing:", ex, flush=True)
            missing.append(q)
            continue
        n = 0
        for a in d.get("articles", []):
            key = re.sub(r"\W+", " ", a.get("title", "").lower()).strip()
            if nt.quarter(a["seendate"][:8]) != q or not key or a["url"] in seen or key in seen:
                continue
            seen.update([a["url"], key])
            n += 1
            r = {"quarter": q, "date": a["seendate"][:8], "title": a["title"].strip(), "url": a["url"],
                 "domain": a.get("domain", ""), "country": a.get("sourcecountry", ""),
                 "tags": nt.tag_title(a["title"]), "source": "GDELT DOC 2.0 API"}
            if "starbucks" not in r["title"].lower():
                r["mentions_in_title"] = False
            log.append(r)
        print(q, "added", n, flush=True)
        if not n:
            missing.append(q)
    log.sort(key=lambda x: x["date"])
    (D / "news_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
    (D / "news_log_meta.json").write_text(json.dumps({"missing_quarters": missing,
        "run": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")}), encoding="utf-8")
    with open(D / "news_tag_quarterly.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["quarter", "tag", "tag_zh", "tag_en", "articles_in_sample", "sample_size", "share"])
        for q, n in sorted(Counter(a["quarter"] for a in log).items()):
            for k, v in nt.TAGS.items():
                c = sum(a["quarter"] == q and k in a["tags"] for a in log)
                w.writerow([q, k, v[0], v[1], c, n, round(c / n, 3)])
    print("done; still missing:", missing)


if __name__ == "__main__":
    main()
