"""Run the reconciliation bot end to end.

    python -m rpa_bot.cli                       # spin up the bundled mini-ERP + reconcile
    python -m rpa_bot.cli --url http://host     # point at an already-running target
    python -m rpa_bot.cli --headed              # watch it drive the browser

Exit code is non-zero when discrepancies are found — so it doubles as a CI gate.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .framework import BotConfig, RpaBot
from .reconcile import load_expected, reconcile
from .target_app import TargetApp
from .workflow import scrape_records

ROOT = Path(__file__).resolve().parent.parent.parent
EXPECTED = ROOT / "data" / "expected.csv"


def run(base_url: str | None, headless: bool, expected_csv: Path) -> dict:
    bot = RpaBot(BotConfig(base_url=base_url or "", headless=headless))
    with bot.session():
        scraped = scrape_records(bot)
    report = reconcile(scraped, load_expected(expected_csv))
    (bot.config.artifacts_dir / "report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    bot.log.emit("reconciled", **{k: v for k, v in report.items() if k != "discrepancies"})
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="rpa-bot")
    ap.add_argument("--url", help="target base URL (default: bundled mini-ERP)")
    ap.add_argument("--headed", action="store_true", help="show the browser")
    ap.add_argument("--expected", type=Path, default=EXPECTED)
    args = ap.parse_args(argv)

    if args.url:
        report = run(args.url, not args.headed, args.expected)
    else:
        with TargetApp() as app:
            report = run(app.base_url, not args.headed, args.expected)

    print(json.dumps(report, indent=2))
    return 1 if report["discrepancies"] else 0


if __name__ == "__main__":
    sys.exit(main())
