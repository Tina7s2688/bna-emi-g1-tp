# 自動比對報告｜Automatic 10-K check
- 負責人 Owner：A（程式 script `check_10k.py`）｜抽查 Spot-check：B
- 產生時間 Generated：2026-11-24T10:18:08+00:00 (UTC)
- 比對對象 Compared with：https://www.sec.gov/Archives/edgar/data/829224/000082922426000162/sbux-20260927.htm（10-K 損益表 Consolidated Statements of Earnings）

**結果 Result：53 / 54 相符 match；0 不符 mismatch；1 刻意留空 blank on purpose**


## 疑點確認｜Open questions resolved
1. 門市營運費用（推算）= 10-K「Coffeehouse operating expenses」：FY2024 15,286.5、FY2025 17,058.9、FY2026 17,189.8。The derived line equals the 10-K line.
2. 營收 − 營業費用合計 − 營業利益 的差額 Revenue − total opex − operating income：FY2024 -301.2、FY2025 -247.8、FY2026 -294.8；10-K「Income from equity investees（權益法投資收益）」：FY2024 301.2、FY2025 247.8、FY2026 294.8。差額正好等於權益法投資收益（符號相反）。The gap is exactly income from equity investees.

## 限制｜Limits
- 本程式比對的是同一份 10-K 的兩種格式（XBRL 資料 vs 文件本身），可抓出 Agent 抓錯科目、年度或計算錯誤；若 10-K 本身有誤則無法發現。It compares two formats of the same 10-K, so it catches wrong tags, years or formulas, not errors in the filing itself.
- 請 B 抽查幾格（例如營收、營業利益）確認程式讀對。Please ask B to spot-check a few cells.
