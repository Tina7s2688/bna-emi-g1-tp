"""Run the whole SEC pipeline with one command (manual trigger now; GitHub Actions later).

    python run_all.py            full run
    python run_all.py --no-ai    everything except the Gemini news analysis

Steps, in order. A failed CHECK step stops the run before the website is rebuilt, so
unverified numbers are never published.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
STEPS = [
    # (script, args, kind)  kind: "data" = must succeed, "check" = must pass, "soft" = may fail, run continues
    ("fetch_sec.py", [], "data"),           # 1 download SEC filings list + XBRL facts
    ("build_kpi.py", [], "data"),           # 2 KPI table
    ("check_10k.py", [], "check"),          # 3 compare KPI table with the 10-K document
    ("parse_segments.py", [], "check"),     # 4 read segment figures from the 10-K (Note 17)
    ("discover_sec_news.py", [], "data"),   # 5 find new 8-K filings, fetch their text
    ("analyze_news.py", [], "soft"),        # 6 Gemini analysis + Python checks (model errors are queued)
    ("build_spa.py", [], "data"),           # 7 rebuild the website
]


def main() -> int:
    no_ai = "--no-ai" in sys.argv
    start = time.time()
    results = []
    for script, args, kind in STEPS:
        if no_ai and script == "analyze_news.py":
            results.append((script, "skipped (--no-ai)"))
            continue
        print(f"\n=== {script} ===", flush=True)
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}  # Windows consoles default to cp950
        code = subprocess.run([sys.executable, str(HERE / script), *args], cwd=HERE, env=env).returncode
        if code == 0:
            results.append((script, "ok"))
            continue
        results.append((script, f"exit {code}"))
        if kind in ("data", "check"):
            print(f"\nSTOP: {script} failed ({kind} step). Website NOT rebuilt; previous version kept.")
            break
    print("\n=== Summary ===")
    for script, status in results:
        print(f"  {script:<22} {status}")
    print(f"  time: {time.time() - start:.0f}s")
    return 0 if all(s in ("ok", "skipped (--no-ai)") for _, s in results) and len(results) == len(STEPS) else 1


if __name__ == "__main__":
    sys.exit(main())
