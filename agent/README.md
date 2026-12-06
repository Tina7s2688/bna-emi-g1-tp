# Daily Grind Agent（W12 最小版｜minimal version）

手動觸發，依序執行。Manual trigger, run in order. Python 3.12, standard library only.

## 設定｜Setup
1. 複製 Copy `.env.example` → `.env`，填入 fill in `SEC_USER_AGENT` 與 and `GEMINI_API_KEY`。
2. `.env` 不可上傳、不可貼進聊天。Never commit or paste `.env`.

## 一鍵執行｜One command（SEC 全自動 SEC fully automated）
```
python run_all.py          # 全部 everything
python run_all.py --no-ai  # 不呼叫 Gemini skip Gemini
```
依序 In order：抓財報 fetch → KPI → 對照 10-K check → 讀部門數字 segments → 找新 8-K discover → AI 分析 analyze → 網頁 website。
任一檢查失敗就停止，不更新網頁。If any check fails, the run stops and the website is not rebuilt.

## 個別執行｜Run steps one by one
| 步驟 Step | 指令 Command | 輸出 Output |
|---|---|---|
| 1 抓財報 Fetch SEC data | `python fetch_sec.py` | `data/raw/` |
| 2 KPI 表 Build KPIs | `python build_kpi.py` | `data/kpi_table.csv`, `data/performance.json` |
| 3 取新聞全文（SEC 文件）Fetch filing text | `python fetch_filing_text.py <sec.gov URL> <ID>` | `data/news_text/<ID>.txt` |
| 4 新聞分析 Analyze news | 編輯 edit `data/news_input.json` → `python analyze_news.py` | `data/news_analysis.md`, `.json` |
| 對照 10-K Check vs 10-K | `python check_10k.py` | `data/check_table_auto.csv`, `data/check_report.md` |
| 部門數字 Segments | `python parse_segments.py` | `data/segments.csv`, `data/na_segment.csv` |
| 找新 8-K Discover 8-Ks | `python discover_sec_news.py` | 新項目加入 new items in `data/news_input.json` |
| 測試 Test | `python test_gemini.py` | T1 |

## 新聞輸入格式｜News input format（`data/news_input.json`）
```json
{"id": "N1", "title": "...", "date": "2026-11-20", "source": "...", "url": "...",
 "market": "North America", "text_file": "news_text/N1.txt"}
```
沒有 `text_file` 就當成「僅依標題」。Without `text_file` the item is treated as headline-only.
非 SEC 來源的全文：由 D 把可公開引用的摘要／段落存成 `data/news_text/<ID>.txt`。
For non-SEC sources, D saves a quotable excerpt as `data/news_text/<ID>.txt`.

## 規則｜Rules
- 每則新聞一次模型呼叫，未變動不重送；每次最多 10 次呼叫。One call per item, unchanged items skipped, max 10 calls per run.
- 發布判定由 Python 決定，不由模型決定。Python, not the model, decides publication routing.
- 測試紀錄見 See `TEST_LOG.md`。
