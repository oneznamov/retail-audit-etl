"""Creates the synthetic files in data/. The seed is fixed, so output is stable."""
import csv
import random
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
SKUS = [(f"SKU{i:03}", brand, category) for i, (brand, category) in enumerate(
    [(b, c) for c, brands in {
        "Snacks": ["Crunchy", "Saltbox", "Seedly"],
        "Juice": ["Orchard", "Morning"],
        "Cookies": ["Crumb", "Oatie"],
    }.items() for b in brands for _ in range(3)], 1)]
OUTLETS = [(f"OUT{i:03}", channel, region) for i, (channel, region) in enumerate(
    [(c, r) for c in ("Supermarket", "Convenience store", "Petrol station")
     for r in ("North", "South", "West", "East")], 1)]
PERIODS = ["2026-01-01", "2026-02-01", "2026-03-01"]


def write(name, header, rows):
    with open(DATA / name, "w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows([header, *rows])


def main():
    rnd = random.Random(7)
    DATA.mkdir(exist_ok=True)
    write("ref_sku.csv", ["sku_code", "brand", "category"], SKUS)
    write("ref_outlet.csv", ["outlet_code", "channel", "region"], OUTLETS)
    totals = []
    for period in PERIODS:
        rows, total = [], 0
        for outlet in OUTLETS:
            for n, sku in enumerate(SKUS):
                if rnd.random() < 0.15:
                    continue  # the outlet does not stock this item
                units = rnd.randint(5, 120)
                cents = units * (1800 + n * 130)
                total += cents
                rows.append([period, outlet[0], sku[0], units, f"{cents / 100:.2f}"])
        write(f"sales_{period[:7]}.csv",
              ["period", "outlet_code", "sku_code", "units", "value"], rows)
        totals.append([period, f"sales_{period[:7]}.csv", f"{total / 100:.2f}"])
    write("control_totals.csv", ["period", "file_name", "control_value"], totals)


if __name__ == "__main__":
    main()
