#!/usr/bin/env python3
"""Write fixtures/grounding/demo_population.csv: a SYNTHETIC test population (not real survey data).

Real runs must use real distributions (public survey microdata where licences allow, or the owner's interview notes);
the sidecar .meta.json marks this file as synthetic-fixture so every report built on it says so.
"""
import csv
import json
import random
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "fixtures" / "grounding" / "demo_population.csv"
rng = random.Random(20261208)
ROLES = ["ml_platform_lead", "ai_product_lead", "ml_engineer", "researcher", "leisure_traveller", "student"]
SIZES = ["none", "1-50", "51-500", "500+"]
rows = []
for i in range(120):
    role = ROLES[i % len(ROLES)]
    rows.append({
        "id": f"p{i:03d}",
        "age_band": rng.choice(["18-24", "25-34", "35-44", "45-54", "55+"]),
        "region": rng.choice(["NA", "EU", "APAC", "LATAM"]),
        "role": role,
        "company_size": "none" if role in ("leisure_traveller", "student") else rng.choice(SIZES[1:]),
        "income_band": rng.choice(["low", "mid", "high"]),
        "travel_trips_per_year": str(rng.choice([0, 1, 2, 4, 8])),
        "tech_adoption": rng.choice(["laggard", "mainstream", "early"]),
        "price_sensitivity": rng.choice(["low", "mid", "high"]),
    })
OUT.parent.mkdir(parents=True, exist_ok=True)
with OUT.open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
OUT.with_suffix(".meta.json").write_text(json.dumps({
    "fidelity": "synthetic-fixture", "source": "scripts/make_demo_population.py (seeded random, not real data)",
    "licence": "Apache-2.0 (generated)"}, indent=2) + "\n")
print(OUT)
