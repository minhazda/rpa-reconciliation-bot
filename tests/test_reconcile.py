from pathlib import Path

from rpa_bot.reconcile import load_expected, reconcile

EXPECTED = Path(__file__).resolve().parent.parent / "data" / "expected.csv"


def _scraped_from_app():
    from rpa_bot.target_app import RECORDS

    return [dict(r) for r in RECORDS]


def test_finds_the_three_planted_discrepancies():
    report = reconcile(_scraped_from_app(), load_expected(EXPECTED))
    kinds = {(d["id"], d["type"]) for d in report["discrepancies"]}
    assert ("INV-1003", "amount_mismatch") in kinds  # 999.00 vs ledger 225.00
    assert ("INV-1005", "missing_in_expected") in kinds  # in system, not ledger
    assert ("INV-1006", "missing_in_scraped") in kinds  # in ledger, not system
    assert len(report["discrepancies"]) == 3
    assert report["clean"] is False


def test_clean_when_system_matches_ledger():
    expected = load_expected(EXPECTED)
    scraped = [dict(v) for v in expected.values()]
    report = reconcile(scraped, expected)
    assert report["clean"] is True
    assert report["discrepancies"] == []
    assert report["matched"] == len(expected)


def test_amount_normalisation_ignores_formatting():
    expected = {"INV-1": {"id": "INV-1", "item": "x", "qty": "1", "amount": "1,200.00"}}
    scraped = [{"id": "INV-1", "item": "x", "qty": "1", "amount": "$1200.00"}]
    report = reconcile(scraped, expected)
    assert report["clean"] is True
