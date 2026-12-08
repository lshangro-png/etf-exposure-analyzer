"""Download the official iShares holdings files listed in data/sources.json.

Usage:
    python scripts/fetch_holdings.py            # all funds in the manifest
    python scripts/fetch_holdings.py IVV ITOT   # only these funds

Each file is saved unchanged as data/raw/<TICKER>_holdings.csv, and
data/raw/fetch_log.json records the URL, download time (UTC), byte size,
SHA-256 and the "Fund Holdings as of" date for reproducibility.
One request is made per fund, with a pause between requests.
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from etf_analyzer.loader import load_ishares_csv  # noqa: E402

RAW_DIR = ROOT / "data" / "raw"
USER_AGENT = "Mozilla/5.0 (educational SI 507 project; one request per fund)"


def fetch(ticker: str, url: str) -> dict:
    """Download one fund file, validate that it parses, and return a log entry."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = resp.read()
    if body.lstrip()[:15].lower().startswith(b"<!doctype html"):
        raise RuntimeError(f"{ticker}: server returned an HTML page, not a CSV")
    out = RAW_DIR / f"{ticker}_holdings.csv"
    out.write_bytes(body)
    etf = load_ishares_csv(out, ticker)  # fails loudly if the format changed
    return {
        "ticker": ticker,
        "url": url,
        "downloaded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "bytes": len(body),
        "sha256": hashlib.sha256(body).hexdigest(),
        "as_of": etf.as_of.isoformat(),
    }


def main(argv: list[str]) -> int:
    manifest = json.loads((ROOT / "data" / "sources.json").read_text())
    wanted = {a.upper() for a in argv}
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    log_path = RAW_DIR / "fetch_log.json"
    log = json.loads(log_path.read_text()) if log_path.exists() else {}
    for fund in manifest["funds"]:
        if wanted and fund["ticker"] not in wanted:
            continue
        url = manifest["download_url_template"].format(portfolio_id=fund["portfolio_id"])
        entry = fetch(fund["ticker"], url)
        log[fund["ticker"]] = entry
        print(f"{entry['ticker']:5s} as of {entry['as_of']}  {entry['bytes']:>9,d} bytes  -> data/raw/{fund['ticker']}_holdings.csv")
        time.sleep(1.0)
    log_path.write_text(json.dumps(log, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
