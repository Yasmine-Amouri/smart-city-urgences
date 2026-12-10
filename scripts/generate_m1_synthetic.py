"""Generate M1's synthetic investment portfolio over the real Tunisia zones.

The geography, population, and risk come from data/base/nodes.csv. Project
costs and reduction scores are deterministic teaching assumptions, not
observed public-investment data. One candidate project is generated per
zone and M1 category; regional pages/pipeline runs select their 40-zone slice.
"""

import csv
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
NODES = ROOT / "data" / "base" / "nodes.csv"
OUTPUT = ROOT / "data" / "synthetic" / "m1_projets.csv"

# catégorie, coût de base, supplément par 1 000 habitants, supplément par point de risque au-dessus de 6	
# coefficient d’impact (concerne le calcul de la réduction du risque)

PROJECT_TYPES = [
    ("capteurs", 4_000, 8, 150, 35),
    ("bases", 6_500, 15, 250, 25),
    ("energie", 4_500, 10, 180, 24),
    ("recharge", 3_000, 7, 120, 16),
    ("protection", 7_500, 20, 300, 50),
]


def round_to_100(value: float) -> int:
    return int(round(value / 100) * 100)


def main() -> None:
    with NODES.open(newline="", encoding="utf-8") as source:
        nodes = [
            row for row in csv.DictReader(source)
            if row["type"].strip().lower() == "zone"
            and not row["nom"].startswith("Gouvernorat ")
            and row["zone"].strip()
        ]

    rows = []
    for node in nodes:
        population = max(0.0, float(node["population"]))
        risk = float(node["risque"])
        priority = population / 1_000 * risk / 10
        for category, base_cost, cost_per_1k, risk_cost, impact_factor in PROJECT_TYPES:
            cost = round_to_100(
                base_cost + population / 1_000 * cost_per_1k + max(0, risk - 6) * risk_cost
            )
            reduction = round(priority * impact_factor, 1) # un chiffre après la virgule
            rows.append({
                "projet": f"P{len(rows) + 1:06d}",
                "categorie": category,
                "zone": node["zone"],
                "cout_dt": cost,
                "reduction_risque": reduction,
            })

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as target:
        writer = csv.DictWriter(
            target,
            fieldnames=["projet", "categorie", "zone", "cout_dt", "reduction_risque"],
        )
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} synthetic projects for {len(nodes)} zones to {OUTPUT}")


if __name__ == "__main__":
    main()
