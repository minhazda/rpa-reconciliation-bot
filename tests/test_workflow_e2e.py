"""End-to-end browser test against the bundled mini-ERP.

Skips cleanly if Playwright or its Chromium build isn't installed, so the logic
suite stays green on any machine; CI installs the browser and runs it for real.
"""

from pathlib import Path

import pytest

playwright = pytest.importorskip("playwright.sync_api")

from rpa_bot.framework import BotConfig, RpaBot  # noqa: E402
from rpa_bot.reconcile import load_expected, reconcile  # noqa: E402
from rpa_bot.target_app import TargetApp  # noqa: E402
from rpa_bot.workflow import scrape_records  # noqa: E402

EXPECTED = Path(__file__).resolve().parent.parent / "data" / "expected.csv"


def _browser_available() -> bool:
    try:
        with playwright.sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            b.close()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _browser_available(), reason="Chromium not installed (run: playwright install chromium)"
)


def test_full_workflow_scrapes_and_reconciles(tmp_path):
    with TargetApp() as app:
        bot = RpaBot(BotConfig(base_url=app.base_url, headless=True, artifacts_dir=tmp_path))
        with bot.session():
            scraped = scrape_records(bot)

    assert len(scraped) == 5
    assert scraped[0]["id"] == "INV-1001"

    report = reconcile(scraped, load_expected(EXPECTED))
    assert len(report["discrepancies"]) == 3
    # Framework wrote a structured log.
    assert (tmp_path / "run.jsonl").exists()


def test_bad_login_screenshots_and_raises(tmp_path):
    # Wrong creds -> the records table never appears -> the framework's retry
    # exhausts and a Playwright timeout propagates.
    with TargetApp() as app:
        bot = RpaBot(BotConfig(base_url=app.base_url, headless=True, artifacts_dir=tmp_path))
        with pytest.raises(playwright.Error):
            with bot.session():
                scrape_records(bot, username="admin", password="wrong")
    # A failure screenshot was captured by the framework.
    assert list(tmp_path.glob("failure-*.png"))
