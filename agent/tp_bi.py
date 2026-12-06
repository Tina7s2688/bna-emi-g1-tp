"""TP-BI: five-year financial KPIs (FY2022–FY2026, company-wide) from SEC XBRL company facts.

Output: data/tp_bi.json, data/tp_bi_check.md

Rules
  - Only full-year (350–380 day) USD facts from 10-K filings.
  - For each fiscal year all line items come from ONE filing: the most recent 10-K that reports that year
    (so restated years stay consistent). We record that filing's accession and URL.
  - Ratios are our own calculations and are labelled as such. Starbucks does not report "gross margin";
    we define it as (revenue − product and distribution costs) / revenue.
  - Check: revenue − total operating expenses + income from equity investees (+ gain from sale of assets) must equal operating income
    (within $1M). Any failure stops the script.
"""
from __future__ import annotations

import json
import sys
from datetime import date

from fetch_sec import AGENT_DIR

DATA = AGENT_DIR / "data"
RAW = DATA / "raw"
CIK = 829224
CONCEPTS = {
    "revenue": "Revenues",
    "pdc": "ProductionAndDistributionCosts",
    "total_opex": "CostsAndExpenses",
    "other_opex": "OtherCostAndExpenseOperating",
    "dna": "DepreciationAndAmortization",
    "gna": "GeneralAndAdministrativeExpense",
    "restructuring": "RestructuringSettlementAndImpairmentProvisions",
    "op_income": "OperatingIncomeLoss",
    "equity_income": "IncomeLossFromEquityMethodInvestments",
    "labor": "LaborAndRelatedExpense",
    "asset_gain": "GainLossOnDispositionOfAssets1",  # FY2023 gain from sale of assets, inside operating income
}
YEARS = ["FY2022", "FY2023", "FY2024", "FY2025", "FY2026"]


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    facts = json.loads((RAW / "companyfacts.json").read_text(encoding="utf-8"))["facts"]["us-gaap"]
    sub = json.loads((RAW / "submissions.json").read_text(encoding="utf-8"))["filings"]["recent"]
    docs = {a: d for f, a, d in zip(sub["form"], sub["accessionNumber"], sub["primaryDocument"]) if f == "10-K"}

    def full_year(r):
        return r.get("form") == "10-K" and "start" in r and             350 <= (date.fromisoformat(r["end"]) - date.fromisoformat(r["start"])).days <= 380

    # pick ONE filing per fiscal year: the latest 10-K that reports that year's revenue
    pick: dict[str, dict] = {}
    for r in facts["Revenues"]["units"]["USD"]:
        fy = f"FY{r['end'][:4]}"
        if full_year(r) and fy in YEARS and (fy not in pick or r["filed"] > pick[fy]["filed"]):
            pick[fy] = r
    vals: dict[str, dict[str, float]] = {y: {} for y in YEARS}
    src: dict[str, dict] = {}
    for fy, rr in pick.items():
        acc = rr["accn"]
        url = (f"https://www.sec.gov/Archives/edgar/data/{CIK}/{acc.replace('-', '')}/{docs[acc]}"
               if acc in docs else f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={CIK}&type=10-K")
        src[fy] = {"accession": acc, "filed": rr["filed"], "period_end": rr["end"], "url": url}
        for key, concept in CONCEPTS.items():
            for r in facts.get(concept, {}).get("units", {}).get("USD", []):
                if full_year(r) and r["accn"] == acc and r["end"] == rr["end"]:
                    vals[fy][key] = round(r["val"] / 1e6, 1)

    rows, problems = [], []
    for i, fy in enumerate(YEARS):
        v = vals[fy]
        need = ["revenue", "pdc", "total_opex", "op_income"]
        miss = [k for k in need if k not in v]
        if miss:
            problems.append(f"{fy}: missing {miss}")
            continue
        rev = v["revenue"]
        gap = round(rev - v["total_opex"] + v.get("equity_income", 0) + v.get("asset_gain", 0) - v["op_income"], 1)
        if abs(gap) > 1:
            problems.append(f"{fy}: revenue − opex + equity income − operating income = {gap}")
        opex_ex = round(v["total_opex"] - v["pdc"], 1)
        store = round(v["total_opex"] - sum(v.get(k, 0) for k in ("pdc", "other_opex", "dna", "gna", "restructuring")), 1)
        prev = vals[YEARS[i - 1]].get("revenue") if i else None
        rows.append({
            "fy": fy, **v,
            "store_opex": store, "opex_ex_pdc": opex_ex,
            "growth": round((rev / prev - 1) * 100, 1) if prev else None,
            "gross_margin": round((rev - v["pdc"]) / rev * 100, 1),
            "opex_ratio": round(opex_ex / rev * 100, 1),
            "store_ratio": round(store / rev * 100, 1),
            "labor_ratio": round(v["labor"] / rev * 100, 1) if "labor" in v else None,
            "op_margin": round(v["op_income"] / rev * 100, 1),
            "check_gap": gap, "source": src.get(fy),
        })
    # FY2021 revenue is needed only for FY2022 growth
    if rows and rows[0]["growth"] is None:
        r21 = [r for r in facts["Revenues"]["units"]["USD"] if r.get("form") == "10-K" and r["end"].startswith("2021")
               and "start" in r and 350 <= (date.fromisoformat(r["end"]) - date.fromisoformat(r["start"])).days <= 380]
        if r21:
            r21 = max(r21, key=lambda r: r["filed"])
            rows[0]["growth"] = round((rows[0]["revenue"] / (r21["val"] / 1e6) - 1) * 100, 1)

    out = {"_note": "Company-wide consolidated, USD millions. Ratios are calculated by us. Gross margin = (revenue − product and distribution costs) / revenue; operating-expense ratio = (total operating expenses − product and distribution costs) / revenue.",
           "years": [r["fy"] for r in rows], "rows": rows, "problems": problems}
    (DATA / "tp_bi.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = ["# TP-BI automatic check", "", "| FY | Revenue | Growth | Gross margin | Opex ratio | Op. margin | Check gap | 10-K |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['fy']} | {r['revenue']:,.1f} | {r['growth']}% | {r['gross_margin']}% | {r['opex_ratio']}% | {r['op_margin']}% | {r['check_gap']} | {r['source']['accession'] if r['source'] else ''} |")
    lines += ["", "Problems: " + ("; ".join(problems) if problems else "none")]
    (DATA / "tp_bi_check.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
