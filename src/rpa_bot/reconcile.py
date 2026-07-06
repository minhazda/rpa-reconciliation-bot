"""Reconcile records scraped from the app against the expected ledger (CSV).

Pure functions, no browser — this is where the automation earns its keep, and
it's fully unit tested. Reports three kinds of discrepancy: a record present in
the system but not in the ledger, one in the ledger but missing from the
system, and one whose amount doesn't match.
"""

from __future__ import annotations

import csv
from pathlib import Path


def load_expected(csv_path: Path) -> dict[str, dict]:
    with open(csv_path, encoding="utf-8") as f:
        return {row["id"]: row for row in csv.DictReader(f)}


def reconcile(scraped: list[dict], expected: dict[str, dict]) -> dict:
    scraped_by_id = {r["id"]: r for r in scraped}
    discrepancies: list[dict] = []

    for rid, row in scraped_by_id.items():
        exp = expected.get(rid)
        if exp is None:
            discrepancies.append(
                {"id": rid, "type": "missing_in_expected", "detail": "in system, not in ledger"}
            )
        elif _norm(row["amount"]) != _norm(exp["amount"]):
            discrepancies.append(
                {
                    "id": rid,
                    "type": "amount_mismatch",
                    "detail": f"system {row['amount']} vs ledger {exp['amount']}",
                }
            )

    for rid in expected:
        if rid not in scraped_by_id:
            discrepancies.append(
                {"id": rid, "type": "missing_in_scraped", "detail": "in ledger, not in system"}
            )

    matched = sum(
        1
        for r in scraped
        if r["id"] in expected and _norm(r["amount"]) == _norm(expected[r["id"]]["amount"])
    )
    discrepancies.sort(key=lambda d: d["id"])
    return {
        "system_records": len(scraped),
        "ledger_records": len(expected),
        "matched": matched,
        "discrepancies": discrepancies,
        "clean": not discrepancies,
    }


def _norm(amount: str) -> str:
    return str(amount).replace(",", "").replace("$", "").strip()
