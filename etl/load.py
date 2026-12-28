import csv
from pathlib import Path


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def load_reference(conn, data_dir):
    """Adds new codes and updates attributes of the existing ones."""
    with conn.cursor() as cur:
        for r in read_csv(Path(data_dir) / "ref_sku.csv"):
            values = (r["description"], r["category"], r["subcategory"], r["sku_code"])
            cur.execute("UPDATE ref.sku SET description=%s, category=%s, subcategory=%s WHERE sku_code=%s", values)
            if cur.rowcount == 0:
                cur.execute("INSERT ref.sku (description, category, subcategory, sku_code) "
                            "VALUES (%s,%s,%s,%s)", values)
        for r in read_csv(Path(data_dir) / "ref_outlet.csv"):
            cur.execute("INSERT ref.outlet (outlet_code) SELECT %s WHERE NOT EXISTS "
                        "(SELECT 1 FROM ref.outlet WHERE outlet_code=%s)", (r["outlet_code"], r["outlet_code"]))


def load_rows(conn, period, file_name, control_value, rows):
    """Stages the rows, runs the checks and returns (load_id, status)."""
    with conn.cursor() as cur:
        cur.execute("INSERT etl.load_log (period, file_name, control_value) "
                    "OUTPUT inserted.load_id VALUES (%s,%s,%s)",
                    (period, file_name, control_value))
        load_id = cur.fetchone()[0]
        cur.executemany(
            "INSERT stg.sales (load_id,row_no,period,outlet_code,sku_code,units,value) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s)",
            [(load_id, n, r["period"], r["outlet_code"], r["sku_code"], r["units"], r["value"])
             for n, r in enumerate(rows, 2)])  # row 1 is the header
        try:
            cur.execute("EXEC etl.publish_load @load_id=%s", (load_id,))
        finally:
            cur.execute("DELETE stg.sales WHERE load_id=%s", (load_id,))
        cur.execute("SELECT status FROM etl.load_log WHERE load_id=%s", (load_id,))
        return load_id, cur.fetchone()[0]
