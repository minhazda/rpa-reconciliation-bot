"""Reusable RPA framework primitives.

The point of this module is everything that makes browser automation survive
contact with reality: retries with exponential backoff for flaky loads,
per-step timing, structured JSON logs you can grep, and a screenshot captured
the moment a step throws. None of it is specific to the reconciliation
workflow — that lives in ``workflow.py``.

Playwright is imported lazily so the retry/backoff/logging logic can be unit
tested with no browser installed.
"""

from __future__ import annotations

import json
import random
import time
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TypeVar

T = TypeVar("T")


@dataclass
class RetryConfig:
    attempts: int = 3
    base_delay: float = 0.2
    max_delay: float = 5.0
    jitter: float = 0.1


def retry(
    fn: Callable[[], T],
    config: RetryConfig | None = None,
    *,
    on_retry: Callable[[int, Exception], None] | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> T:
    """Call `fn`, retrying on exception with exponential backoff + jitter.

    Pure and browser-free so it can be tested deterministically (inject a fake
    `sleep`). Raises the last exception if every attempt fails.
    """
    cfg = config or RetryConfig()
    last: Exception | None = None
    for attempt in range(1, cfg.attempts + 1):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 — a runner retries on anything
            last = exc
            if attempt == cfg.attempts:
                break
            if on_retry:
                on_retry(attempt, exc)
            delay = min(cfg.base_delay * 2 ** (attempt - 1), cfg.max_delay)
            delay += random.uniform(0, cfg.jitter)
            sleep(delay)
    assert last is not None
    raise last


class JsonLogger:
    """Structured JSON-lines logger — one event per line, to stdout and a file."""

    def __init__(self, path: Path | None = None):
        self.path = path
        self.events: list[dict] = []

    def emit(self, event: str, **fields) -> None:
        record = {
            "ts": datetime.now(UTC).isoformat(),
            "event": event,
            **fields,
        }
        self.events.append(record)
        line = json.dumps(record)
        print(line)
        if self.path:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(line + "\n")


@dataclass
class BotConfig:
    base_url: str
    headless: bool = True
    artifacts_dir: Path = field(default_factory=lambda: Path("artifacts"))
    retry: RetryConfig = field(default_factory=RetryConfig)


class RpaBot:
    """Drives a Playwright page with retries, step timing, and failure capture."""

    def __init__(self, config: BotConfig):
        self.config = config
        self.config.artifacts_dir.mkdir(parents=True, exist_ok=True)
        self.log = JsonLogger(self.config.artifacts_dir / "run.jsonl")
        self.page = None  # set inside session()

    @contextmanager
    def session(self):
        """Open a browser + page for the duration of the workflow."""
        from playwright.sync_api import sync_playwright

        self.log.emit("session_start", base_url=self.config.base_url, headless=self.config.headless)
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=self.config.headless)
            try:
                self.page = browser.new_page()
                yield self
            finally:
                browser.close()
                self.page = None
                self.log.emit("session_end")

    @contextmanager
    def step(self, name: str):
        """Time a named step; on failure, screenshot before re-raising."""
        self.log.emit("step_start", step=name)
        start = time.monotonic()
        try:
            yield
        except Exception as exc:
            self.log.emit("step_error", step=name, error=str(exc), type=type(exc).__name__)
            self._screenshot(name)
            raise
        else:
            self.log.emit("step_ok", step=name, ms=round((time.monotonic() - start) * 1000))

    def retry(self, fn: Callable[[], T], name: str = "op") -> T:
        return retry(
            fn,
            self.config.retry,
            on_retry=lambda attempt, exc: self.log.emit(
                "retry", op=name, attempt=attempt, error=str(exc)
            ),
        )

    def _screenshot(self, name: str) -> None:
        if self.page is None:
            return
        safe = "".join(c if c.isalnum() else "-" for c in name)
        path = self.config.artifacts_dir / f"failure-{safe}.png"
        try:
            self.page.screenshot(path=str(path))
            self.log.emit("screenshot", step=name, path=str(path))
        except Exception:  # noqa: BLE001 — never mask the original error
            pass
