"""Builds data/ from the source file: python -m etl.prepare dataRSM.csv

Source: https://zenodo.org/records/18342253 (CC BY 4.0).
The source has several rows per product when its price changed during a month.
They are summed to one row per month, outlet and retailer code. The retailer code is
the key because some EAN codes were damaged by a spreadsheet (2,402437e+12).
"""
import csv
import sys
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"


def write(name, header, rows):
    with open(DATA / name, "w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows([header, *rows])


def main(source):
    DATA.mkdir(exist_ok=True)
    items, outlets = {}, set()
    sales = defaultdict(lambda: defaultdict(lambda: [0, Decimal(0)]))
    with open(source, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f, delimiter=";"):
            period, sku, units = r["time"][:7] + "-01", r["retailer_code"], int(r["quantities"])
            items.setdefault(sku, (sku, " ".join(r["description"].split()), r["category"], r["subcategory"]))
            outlets.add(r["retID"])
            total = sales[period][r["retID"], sku]
            total[0] += units
            total[1] += units * Decimal(r["prices"].replace(",", "."))
    write("ref_sku.csv", ["sku_code", "description", "category", "subcategory"], sorted(items.values()))
    write("ref_outlet.csv", ["outlet_code"], [[o] for o in sorted(outlets)])
    controls = []
    for period in sorted(sales):
        name = f"sales_{period[:7]}.csv"
        rows = [[period, outlet, sku, units, value.quantize(Decimal("0.01"), ROUND_HALF_UP)]
                for (outlet, sku), (units, value) in sorted(sales[period].items())]
        write(name, ["period", "outlet_code", "sku_code", "units", "value"], rows)
        controls.append([period, name, sum(r[4] for r in rows)])
    write("control_totals.csv", ["period", "file_name", "control_value"], controls)


if __name__ == "__main__":
    main(sys.argv[1])
