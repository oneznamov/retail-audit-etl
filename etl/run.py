"""Loads every file listed in data/control_totals.csv.

A rejected file is a normal result and is printed with its issues.
A technical failure raises an error and stops the run.
"""
from .db import connect, create_database, run_scripts
from .load import load_reference, load_rows, read_csv
from .prepare import DATA


def main():
    create_database()
    with connect() as conn, conn.cursor() as cur:
        run_scripts(conn)
        load_reference(conn, DATA)
        for c in read_csv(DATA / "control_totals.csv"):
            load_id, status = load_rows(conn, c["period"], c["file_name"], c["control_value"],
                                        read_csv(DATA / c["file_name"]))
            print(f"{c['file_name']}: {status}")
            cur.execute("SELECT row_no, rule_name, detail FROM etl.load_issue WHERE load_id=%s ORDER BY row_no",
                        (load_id,))
            for row_no, rule, detail in cur.fetchall():
                print(f"   {'line ' + str(row_no) if row_no else 'file'}: {rule} ({detail})")


if __name__ == "__main__":
    main()
