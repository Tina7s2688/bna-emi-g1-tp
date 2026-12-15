# Daily Grind · BNA G1 — Starbucks North America

**Website:** `index.html` (GitHub Pages)

An AI agent that tracks, every day, whether Starbucks' "Back to Starbucks" comeback is working in North America.
每天追蹤「星巴克北美改革有沒有成功」的 AI Agent 與網站。

## What is here
| Path | What |
|---|---|
| `index.html` | The website (rebuilt automatically every day) |
| `KB.md` | Knowledge base: every checked fact with its evidence ID |
| `agent/` | Agent code: SEC filings, GDELT news trends, TP-BI, daily brief |
| `agent/content/`, `agent/data/` | Checked content and data used by the site |
| `.github/workflows/daily.yml` | Daily run at 07:17 Taiwan time, with backups later in the day: news → tags → Gemini reading → code check → rebuild site |

## Team
A 林庭伃 Tina · B Devina · C 冠宇 KuanYu · D Ann · E Tony

## AI use
Built with Claude Code and Codex; daily reading by Google Gemini (free tier); audio guide and video narration by Microsoft synthetic voices (Windows and Edge). People chose the question, checked every number, and made the final judgments. Data: SEC EDGAR (10-K, 8-K), GDELT DOC API. See KB.md §12.
