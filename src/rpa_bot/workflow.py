"""The concrete reconciliation workflow, built on the RpaBot framework.

Logs into the mini-ERP, reads the records table (each read wrapped in the
framework's retry so a slow render doesn't fail the run), and returns the rows.
Every step is timed and, on failure, screenshotted by the framework.
"""

from __future__ import annotations

from .framework import RpaBot


def login(bot: RpaBot, username: str, password: str) -> None:
    page = bot.page
    with bot.step("login"):
        page.goto(f"{bot.config.base_url}/")
        page.fill("#username", username)
        page.fill("#password", password)
        page.click("#login")
        # A logged-out response has no records table — retry the assertion so a
        # slow post-login render is tolerated rather than treated as auth failure.
        bot.retry(lambda: page.wait_for_selector("#records", timeout=2000), name="await_records")


def read_records(bot: RpaBot) -> list[dict]:
    page = bot.page
    with bot.step("read_records"):
        bot.retry(lambda: page.wait_for_selector("tr.record", timeout=2000), name="await_rows")
        rows = page.query_selector_all("tr.record")
        out = []
        for row in rows:
            out.append(
                {
                    "id": row.query_selector(".id").inner_text().strip(),
                    "item": row.query_selector(".item").inner_text().strip(),
                    "qty": row.query_selector(".qty").inner_text().strip(),
                    "amount": row.query_selector(".amount").inner_text().strip(),
                }
            )
        return out


def scrape_records(bot: RpaBot, username: str = "admin", password: str = "secret") -> list[dict]:
    """Full browser flow: login, then read the records table."""
    login(bot, username, password)
    return read_records(bot)
