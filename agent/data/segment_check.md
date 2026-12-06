# 部門數字自動讀取檢查｜Segment parsing check

- 來源 Source：https://www.sec.gov/Archives/edgar/data/829224/000082922426000162/sbux-20260927.htm（Note 17 Segment Reporting）
- 年度 Years：FY2024, FY2025, FY2026；讀取 150 個數字 150 figures parsed
- 自我檢查 Self-check：各部門加總 = 合計；營收 − 營業費用 + 權益法收益 = 營業利益 → **通過 Pass**

## 與 B 手動登錄比對｜vs B's manual entries

| 指標 Metric | 年度 Year | 程式 Agent | B 手動 Manual | 結果 |
|---|---|---|---|---|
| revenue | FY2026 | 28,897.8 | 28,897.8 | ✅ |
| operating_income | FY2026 | 3,454.2 | 3,454.2 | ✅ |
| revenue | FY2025 | 27,373.1 | 27,373.1 | ✅ |
| operating_income | FY2025 | 3,156.7 | 3,156.7 | ✅ |
| revenue | FY2024 | 27,009.5 | 27,009.5 | ✅ |
| operating_income | FY2024 | 5,355.3 | 5,355.3 | ✅ |
