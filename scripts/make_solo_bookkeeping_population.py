#!/usr/bin/env python3
"""Write the model check's grounding table: a SYNTHETIC population (not real survey data).

Its columns pick out the one buyer the model check's task names, self-employed people in the United States who work
alone (work_status self_employed_solo), and what shapes their bookkeeping: who keeps the books and how, the time it
takes, the business type, the monthly transactions and whether they collect sales tax. Every business column is
not_applicable for employees and only for them, so no value stands for two kinds of people. One market, so the
offers' US dollar prices and tax categories mean the same thing in every row.

Usage: make_solo_bookkeeping_population.py [OUT.csv]   (default fixtures/grounding/solo_bookkeeping_population.csv;
the .meta.json sidecar is written next to it)
"""
import csv
import json
import random
import sys
from pathlib import Path

DEFAULT = Path(__file__).resolve().parent.parent / "fixtures" / "grounding" / "solo_bookkeeping_population.csv"
NA = "not_applicable"
SOLO, OWNER, EMPLOYEE = "self_employed_solo", "business_owner_with_2_to_10_staff", "employee"
STATUS_CYCLE = [SOLO, SOLO, SOLO, SOLO, OWNER, OWNER, EMPLOYEE, EMPLOYEE]  # half solo, a quarter each of the others
SELF, PAID = "self", "paid_accountant_or_bookkeeper"
BUSINESS = ["creative_services", "consulting", "skilled_trades", "online_selling"]


def _business(rng: random.Random, status: str) -> dict:
    if status == EMPLOYEE:
        return dict.fromkeys(["business_type", "business_books_kept_by", "bookkeeping_method",
                              "hours_on_books_per_month", "monthly_business_transactions", "collects_sales_tax"], NA)
    kind = rng.choice(BUSINESS)
    books = rng.choice([SELF, SELF, SELF, PAID] if status == SOLO else [SELF, PAID, PAID])
    if status == SOLO:
        volume = rng.choice(["under_30", "under_30", "30_to_100", "30_to_100", "over_100"])
    else:
        volume = rng.choice(["30_to_100", "over_100", "over_100"])
    if books == PAID:
        method, hours = "accountant_does_it", rng.choice(["under_2", "under_2", "2_to_5"])
    else:
        method = rng.choice(["spreadsheet", "spreadsheet", "accounting_software", "paper_receipts_and_bank_statements"])
        hours = rng.choice(["under_2", "2_to_5", "2_to_5", "over_5"])
    sales_tax = "yes" if kind == "online_selling" or (kind == "skilled_trades" and rng.random() < 0.5) else "no"
    return {"business_type": kind, "business_books_kept_by": books, "bookkeeping_method": method,
            "hours_on_books_per_month": hours, "monthly_business_transactions": volume, "collects_sales_tax": sales_tax}


def build(rng: random.Random, n: int = 160) -> list[dict]:
    rows = []
    for i in range(n):
        status = STATUS_CYCLE[i % len(STATUS_CYCLE)]
        rows.append({
            "id": f"s{i:03d}",
            "age_band": rng.choice(["18-24", "25-34", "35-44", "45-54", "55+"]),
            "us_region": rng.choice(["northeast", "midwest", "south", "west"]),
            "work_status": status,
            **_business(rng, status),
            "income_band": rng.choice(["low", "mid", "high"]),
            "tech_adoption": rng.choice(["laggard", "mainstream", "early"]),
            "price_sensitivity": rng.choice(["low", "mid", "high"]),
        })
    return rows


def main(argv: list[str]) -> int:
    out = Path(argv[0]) if argv else DEFAULT
    rows = build(random.Random(20261215))
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    out.with_suffix(".meta.json").write_text(json.dumps({
        "fidelity": "synthetic-fixture",
        "source": "scripts/make_solo_bookkeeping_population.py (seeded random, not real data)",
        "licence": "Apache-2.0 (generated)"}, indent=2) + "\n")
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
