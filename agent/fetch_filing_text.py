"""Download one SEC filing document and save it as plain text for news analysis.

Usage:  python fetch_filing_text.py <SEC document URL> <output name>
Example: python fetch_filing_text.py https://www.sec.gov/Archives/edgar/data/829224/.../sbux-20260922.htm N1
Saves data/news_text/<output name>.txt (plain text, scripts/styles removed).
"""

import os
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

from fetch_sec import AGENT_DIR, fetch, load_dotenv

OUT_DIR = AGENT_DIR / "data" / "news_text"


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self._skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "head"):
            self._skip += 1
        elif tag in ("p", "div", "br", "tr", "li", "h1", "h2", "h3", "table"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "head") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    p = _Text()
    p.feed(html)
    text = "".join(p.parts).replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    url, name = sys.argv[1], sys.argv[2]
    if not url.startswith("https://www.sec.gov/"):
        print("ERROR: only sec.gov documents are allowed here.", file=sys.stderr)
        return 2
    load_dotenv()
    ua = os.environ.get("SEC_USER_AGENT", "").strip()
    if not ua:
        print("ERROR: set SEC_USER_AGENT in agent/.env", file=sys.stderr)
        return 2
    text = html_to_text(fetch(url, ua).decode("utf-8", "replace"))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"{name}.txt"
    out.write_text(f"SOURCE_URL: {url}\n\n{text}\n", encoding="utf-8")
    print(f"OK  {len(text):,} chars -> {out.relative_to(AGENT_DIR)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
