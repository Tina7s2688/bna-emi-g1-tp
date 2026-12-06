"""Read segment figures automatically from the 10-K (Note 17, Segment Reporting).

The SEC XBRL API has no segment data, so these figures used to be copied by hand (B).
This script reads the segment tables printed in the 10-K instead.

Input : the 10-K URL in data/kpi_table.csv (same filing as the KPI table)
Output: data/segments.csv      all segments x all lines x three fiscal years
        data/na_segment.csv    North America revenue and operating income (read by build_spa.py)
        data/segment_check.md  comparison with B's manual entries (data/na_segment_manual.csv), if present
Run   : python parse_segments.py
"""
import csv
import os
import re
import sys

from fetch_filing_text import html_to_text
from fetch_sec import AGENT_DIR, fetch, load_dotenv

DATA = AGENT_DIR / "data"
SEGMENTS = ["North America", "International", "Channel Development", "Corporate and Other", "Total"]
LINES = {  # 10-K row label -> short metric id
    "Total net revenues": "revenue",
    "Product and distribution costs": "product_and_distribution_costs",
    "Coffeehouse operating expenses": "store_operating_expenses",
    "Other operating expenses": "other_operating_expenses",
    "Depreciation and amortization expenses": "depreciation_and_amortization",
    "General and administrative expenses": "general_and_administrative",
    "Restructuring and impairments": "restructuring_and_impairments",
    "Total operating expenses": "total_operating_expenses",
    "Income from equity method investees": "income_from_equity_investees",
    "Operating income/(loss)": "operating_income",
}
NUM = r"\$?\s?\(?\$?[\d,]+\.\d\)?|—"


def to_num(s):
    s = s.replace("$", "").replace(",", "").replace(" ", "")
    if s == "—":
        return 0.0
    return -float(s.strip("()")) if s.startswith("(") else float(s)


def parse(text):
    note = text.index("Note 17: Segment Reporting")
    rows = []
    for m in re.finditer(r"^Fiscal (20\d\d)$", text[note:], re.M):
        fy = f"FY{m.group(1)}"
        block = text[note + m.end(): note + m.end() + 2500]
        block = block[: block.find("Earnings before income taxes")]
        found = set()
        for line in block.splitlines():
            for label, metric in LINES.items():
                if line.startswith(label):
                    nums = re.findall(NUM, line[len(label):])
                    if len(nums) != 5:
                        raise SystemExit(f"{fy} {label}: expected 5 numbers, got {nums}")
                    found.add(metric)
                    for seg, v in zip(SEGMENTS, nums):
                        rows.append({"fiscal_year": fy, "segment": seg, "metric": metric, "value": to_num(v), "note": ""})
        # A row the 10-K leaves out (e.g. no restructuring in FY2024) is recorded as 0 and labeled.
        for metric in set(LINES.values()) - found:
            for seg in SEGMENTS:
                rows.append({"fiscal_year": fy, "segment": seg, "metric": metric, "value": 0.0,
                             "note": "row not shown in 10-K for this year; recorded as 0"})
    return rows


def self_check(rows):
    """Segments must add up to Total, and revenue - opex + equity income = operating income."""
    errs = []
    get = {(r["fiscal_year"], r["segment"], r["metric"]): r["value"] for r in rows}
    years = sorted({r["fiscal_year"] for r in rows})
    for fy in years:
        for metric in LINES.values():
            s = sum(get[(fy, seg, metric)] for seg in SEGMENTS[:-1])
            if abs(s - get[(fy, "Total", metric)]) > 0.15:
                errs.append(f"{fy} {metric}: segments sum {s:.1f} != total {get[(fy, 'Total', metric)]:.1f}")
        for seg in SEGMENTS:
            calc = (get[(fy, seg, "revenue")] - get[(fy, seg, "total_operating_expenses")]
                    + get[(fy, seg, "income_from_equity_investees")])
            if abs(calc - get[(fy, seg, "operating_income")]) > 0.15:
                errs.append(f"{fy} {seg}: revenue - opex + equity income != operating income")
    return years, errs


def main() -> int:
    load_dotenv()
    ua = os.environ.get("SEC_USER_AGENT")
    if not ua:
        sys.exit("SEC_USER_AGENT is not set (see .env.example)")
    url = next(csv.DictReader(open(DATA / "kpi_table.csv", encoding="utf-8-sig")))["source_url"]
    if not url.startswith("https://www.sec.gov/"):
        sys.exit("Only sec.gov sources are allowed")
    rows = parse(html_to_text(fetch(url, ua).decode("utf-8", "replace")))
    years, errs = self_check(rows)
    if errs:
        print("SELF-CHECK FAILED:\n  " + "\n  ".join(errs))
        return 1

    with open(DATA / "segments.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["fiscal_year", "segment", "metric", "value", "unit", "note", "source_url"])
        w.writeheader()
        for r in rows:
            w.writerow({**r, "unit": "USD millions", "source_url": url})

    na = [r for r in rows if r["segment"] == "North America" and r["metric"] in ("revenue", "operating_income")]
    with open(DATA / "na_segment.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["metric", "period", "value", "unit", "scope", "source_url", "entered_by", "checked_by"])
        w.writeheader()
        for r in na:
            w.writerow({"metric": r["metric"], "period": r["fiscal_year"], "value": r["value"], "unit": "USD millions",
                        "scope": "North America segment", "source_url": url,
                        "entered_by": "Agent (10-K Note 17)", "checked_by": "self-check; vs B's manual entries"})

    # Compare with B's manual entries, kept as the reference answer.
    manual_path = DATA / "na_segment_manual.csv"
    report = ["# 部門數字自動讀取檢查｜Segment parsing check", "",
              f"- 來源 Source：{url}（Note 17 Segment Reporting）",
              f"- 年度 Years：{', '.join(years)}；讀取 {len(rows)} 個數字 {len(rows)} figures parsed",
              "- 自我檢查 Self-check：各部門加總 = 合計；營收 − 營業費用 + 權益法收益 = 營業利益 → **通過 Pass**", ""]
    mism = 0
    if manual_path.exists():
        manual = {(r["metric"], r["period"]): float(r["value"]) for r in csv.DictReader(open(manual_path, encoding="utf-8"))}
        report += ["## 與 B 手動登錄比對｜vs B's manual entries", "", "| 指標 Metric | 年度 Year | 程式 Agent | B 手動 Manual | 結果 |", "|---|---|---|---|---|"]
        for r in na:
            mv = manual.get((r["metric"], r["fiscal_year"]))
            ok = mv is not None and abs(mv - r["value"]) <= 0.05
            mism += not ok
            report.append(f"| {r['metric']} | {r['fiscal_year']} | {r['value']:,.1f} | {'' if mv is None else f'{mv:,.1f}'} | {'✅' if ok else '❌'} |")
    (DATA / "segment_check.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"{len(rows)} segment figures for {', '.join(years)}; self-check pass; "
          f"{'manual comparison: ' + str(mism) + ' mismatch' if manual_path.exists() else 'no manual file to compare'}")
    return 1 if mism else 0


if __name__ == "__main__":
    sys.exit(main())
