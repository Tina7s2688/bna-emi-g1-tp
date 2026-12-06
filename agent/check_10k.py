"""Automatic check: compare the Agent's KPI table with the 10-K document itself.

The Agent's numbers come from the SEC XBRL API (companyfacts). This script reads the
income statement printed in the 10-K HTML (a different path to the same filing) and
compares every figure, then recomputes every ratio from the 10-K figures.

Input : data/kpi_table.csv (from build_kpi.py)
Output: data/check_table_auto.csv, data/check_report.md
Run   : python check_10k.py
"""
import csv
import os
import re
import sys
from datetime import datetime, timezone

from fetch_filing_text import html_to_text
from fetch_sec import AGENT_DIR, fetch, load_dotenv

DATA = AGENT_DIR / "data"
YEARS = ["FY2026", "FY2025", "FY2024"]  # column order in the 10-K income statement
TOL = 0.05  # USD millions (figures are printed with one decimal)

# 10-K income statement label -> KPI table metric
LABELS = {
    "Total net revenues": "Total net revenues",
    "Product and distribution costs": "Product and distribution costs",
    "Coffeehouse operating expenses": "Store operating expenses (derived)",
    "Other operating expenses": "Other operating expenses",
    "Depreciation and amortization expenses": "Depreciation and amortization",
    "General and administrative expenses": "General and administrative expenses",
    "Restructuring and impairments": "Restructuring and impairments",
    "Total operating expenses": "Total operating expenses",
    "Income from equity investees": None,  # not in the KPI table; used to explain the gap
    "Operating income": "Operating income",
}
NUM = r"\(?\$?\s?[\d,]+\.\d\)?|—"


def to_num(s):
    s = s.replace("$", "").replace(",", "").strip()
    if s == "—":
        return 0.0
    return -float(s.strip("()")) if s.startswith("(") else float(s)


def parse_income_statement(text):
    start = text.index("CONSOLIDATED STATEMENTS OF EARNINGS\n(in millions")
    block = text[start:text.index("Earnings per share", start)]
    out = {}
    for line in block.splitlines():
        for label in LABELS:
            if line.startswith(label):
                nums = re.findall(NUM, line[len(label):])
                if len(nums) == 3:
                    out[label] = dict(zip(YEARS, map(to_num, nums)))
    missing = [l for l in LABELS if l not in out]
    if missing:
        raise SystemExit(f"Could not find in 10-K: {missing}")
    return out


def main() -> int:
    load_dotenv()
    ua = os.environ.get("SEC_USER_AGENT")
    if not ua:
        sys.exit("SEC_USER_AGENT is not set (see .env.example)")
    rows = list(csv.DictReader(open(DATA / "kpi_table.csv", encoding="utf-8-sig")))
    url = rows[0]["source_url"]
    if not url.startswith("https://www.sec.gov/"):
        sys.exit("Only sec.gov sources are allowed")
    text = html_to_text(fetch(url, ua).decode("utf-8", "replace"))
    fs = parse_income_statement(text)

    agent = {(r["metric_en"], r["fiscal_year"]): r for r in rows}
    filing = {(m, y): fs[l][y] for l, m in LABELS.items() if m for y in YEARS}
    rev = {y: fs["Total net revenues"][y] for y in YEARS}

    def ratio(metric, y):  # recompute each KPI ratio from 10-K figures
        f = lambda m: filing[(m, y)]
        if metric == "Revenue growth":
            prev = {"FY2025": "FY2024", "FY2026": "FY2025"}.get(y)
            return None if not prev else (rev[y] / rev[prev] - 1) * 100
        if metric == "Gross margin":
            return (rev[y] - f("Product and distribution costs")) / rev[y] * 100
        if metric == "Operating margin":
            return f("Operating income") / rev[y] * 100
        if metric.endswith(" % of revenue"):
            return f(metric[: -len(" % of revenue")]) / rev[y] * 100
        return None

    out = []
    for r in rows:
        key = (r["metric_en"], r["fiscal_year"])
        av = float(r["value"]) if r["value"] != "" else None
        if key in filing:
            fv, tol, how = filing[key], TOL, "10-K income statement figure"
        else:
            fv, tol, how = ratio(*key), 0.005, "Recomputed from 10-K figures with the same formula"
            fv = None if fv is None else round(fv, 2)
        if av is None and fv is None:
            match = "N/A (blank on purpose)"
        elif av is None or fv is None:
            match = "N"
        else:
            match = "Y" if abs(av - fv) <= tol else "N"
        out.append({"Metric": r["metric_en"], "Period": r["fiscal_year"], "Unit": r["unit"],
                    "agent_value": r["value"], "filing_value": "" if fv is None else fv,
                    "Match": match, "How": how})

    with open(DATA / "check_table_auto.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)

    n_y = sum(o["Match"] == "Y" for o in out)
    bad = [o for o in out if o["Match"] == "N"]
    gap = {y: rev[y] - filing[("Total operating expenses", y)] - filing[("Operating income", y)] for y in YEARS}
    eq = fs["Income from equity investees"]
    md = [
        "# 自動比對報告｜Automatic 10-K check",
        "- 負責人 Owner：A（程式 script `check_10k.py`）｜抽查 Spot-check：B",
        f"- 產生時間 Generated：{datetime.now(timezone.utc).isoformat(timespec='seconds')} (UTC)",
        f"- 比對對象 Compared with：{url}（10-K 損益表 Consolidated Statements of Earnings）",
        "",
        f"**結果 Result：{n_y} / {len(out)} 相符 match；{len(bad)} 不符 mismatch；"
        f"{len(out) - n_y - len(bad)} 刻意留空 blank on purpose**",
        "",
    ]
    for o in bad:
        md.append(f"- ❌ {o['Metric']} {o['Period']}：Agent {o['agent_value']} vs 10-K {o['filing_value']}")
    md += [
        "",
        "## 疑點確認｜Open questions resolved",
        "1. 門市營運費用（推算）= 10-K「Coffeehouse operating expenses」：" + "、".join(
            f"{y} {filing[('Store operating expenses (derived)', y)]:,.1f}" for y in reversed(YEARS))
        + "。The derived line equals the 10-K line.",
        "2. 營收 − 營業費用合計 − 營業利益 的差額 Revenue − total opex − operating income："
        + "、".join(f"{y} {gap[y]:,.1f}" for y in reversed(YEARS))
        + "；10-K「Income from equity investees（權益法投資收益）」："
        + "、".join(f"{y} {eq[y]:,.1f}" for y in reversed(YEARS))
        + "。" + ("差額正好等於權益法投資收益（符號相反）。The gap is exactly income from equity investees."
                 if all(abs(gap[y] + eq[y]) <= TOL for y in YEARS) else "⚠️ 差額與權益法投資收益不符 Gap does not match."),
        "",
        "## 限制｜Limits",
        "- 本程式比對的是同一份 10-K 的兩種格式（XBRL 資料 vs 文件本身），可抓出 Agent 抓錯科目、年度或計算錯誤；"
        "若 10-K 本身有誤則無法發現。It compares two formats of the same 10-K, so it catches wrong tags, years or formulas, not errors in the filing itself.",
        "- 請 B 抽查幾格（例如營收、營業利益）確認程式讀對。Please ask B to spot-check a few cells.",
    ]
    (DATA / "check_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"{n_y}/{len(out)} match, {len(bad)} mismatch -> data/check_table_auto.csv, data/check_report.md")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
