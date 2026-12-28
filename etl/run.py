"""Loads every file listed in data/control_totals.csv."""
import sys

from .db import connect, create_database, run_scripts
from .generate import DATA
from .load import load_reference, load_rows, read_csv


def main():
    create_database()
    failed = False
    with connect() as conn:
        run_scripts(conn)
        load_reference(conn, DATA)
        for c in read_csv(DATA / "control_totals.csv"):
            load_id, status = load_rows(conn, c["period"], c["file_name"], c["control_value"],
                                        read_csv(DATA / c["file_name"]))
            print(f"{c['file_name']}: {status}")
            if status != "published":
                failed = True
                with conn.cursor() as cur:
                    cur.execute("SELECT row_no, rule_name, detail FROM etl.load_issue "
                                "WHERE load_id=%s ORDER BY row_no", (load_id,))
                    for row in cur.fetchall():
                        print("  ", *row)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
