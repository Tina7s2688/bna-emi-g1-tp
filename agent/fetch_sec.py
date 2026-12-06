"""Fetch Starbucks filings metadata and XBRL company facts from SEC EDGAR.

Daily Grind Agent - step 1 (T2).
Uses only the Python standard library. Raw responses are saved under
agent/data/raw/ so later steps (and reviewers) can trace every number.

SEC requires a User-Agent that identifies the requester. Put it in agent/.env
(copy .env.example; .env is git-ignored) or set the environment variable
SEC_USER_AGENT, e.g.  "Daily Grind G1 someone@example.com".
The value is never printed or written to any output file.
"""

import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

CIK = "0000829224"  # Starbucks Corp (verified against the "name" field below)
URLS = {
    "submissions": f"https://data.sec.gov/submissions/CIK{CIK}.json",
    "companyfacts": f"https://data.sec.gov/api/xbrl/companyfacts/CIK{CIK}.json",
}
AGENT_DIR = Path(__file__).resolve().parent
RAW_DIR = AGENT_DIR / "data" / "raw"


def load_dotenv(path: Path = AGENT_DIR / ".env") -> None:
    """Minimal .env loader (KEY=VALUE lines); existing env vars win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def fetch(url: str, user_agent: str) -> bytes:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": user_agent, "Accept-Encoding": "identity"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def main() -> int:
    load_dotenv()
    user_agent = os.environ.get("SEC_USER_AGENT", "").strip()
    if not user_agent:
        print("ERROR: set SEC_USER_AGENT first (name + contact email).", file=sys.stderr)
        return 2

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    manifest = {"fetched_at_utc": fetched_at, "files": {}}

    for name, url in URLS.items():
        body = fetch(url, user_agent)
        data = json.loads(body)
        out = RAW_DIR / f"{name}.json"
        out.write_bytes(body)
        manifest["files"][name] = {"url": url, "path": str(out.name), "bytes": len(body)}
        if name == "submissions":
            manifest["entity_name"] = data.get("name")
        print(f"OK  {name:<13} {len(body):>10,} bytes  -> {out.name}")
        time.sleep(0.5)  # stay well under SEC's request-rate limit

    if manifest.get("entity_name", "").upper().find("STARBUCKS") < 0:
        print(f"ERROR: CIK {CIK} returned {manifest.get('entity_name')!r}, not Starbucks.", file=sys.stderr)
        return 3

    (RAW_DIR / "fetch_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Entity: {manifest['entity_name']}  fetched at {fetched_at}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
