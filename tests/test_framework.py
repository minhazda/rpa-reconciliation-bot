import pytest

from rpa_bot.framework import RetryConfig, retry


def test_retry_succeeds_after_transient_failures():
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise RuntimeError("transient")
        return "ok"

    result = retry(flaky, RetryConfig(attempts=5, base_delay=0), sleep=lambda _: None)
    assert result == "ok"
    assert calls["n"] == 3


def test_retry_raises_after_exhausting_attempts():
    def always_fails():
        raise ValueError("nope")

    with pytest.raises(ValueError):
        retry(always_fails, RetryConfig(attempts=3, base_delay=0), sleep=lambda _: None)


def test_retry_backoff_is_exponential():
    delays = []
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        retry(
            flaky,
            RetryConfig(attempts=4, base_delay=1.0, jitter=0.0),
            sleep=delays.append,
        )
    # 3 sleeps between 4 attempts, doubling each time.
    assert delays == [1.0, 2.0, 4.0]


def test_on_retry_callback_fires_per_retry():
    seen = []
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise RuntimeError("x")
        return 1

    retry(
        flaky,
        RetryConfig(attempts=5, base_delay=0),
        on_retry=lambda a, e: seen.append(a),
        sleep=lambda _: None,
    )
    assert seen == [1, 2]
