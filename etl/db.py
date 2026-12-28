"""SQL Server connection and a small runner for .sql files."""
import os
import re
from pathlib import Path

import pymssql

SQL_DIR = Path(__file__).resolve().parent.parent / "sql"


def connect(database=None):
    return pymssql.connect(
        server=os.environ.get("MSSQL_HOST", "localhost"),
        port=os.environ.get("MSSQL_PORT", "1433"),
        user=os.environ.get("MSSQL_USER", "sa"),
        password=os.environ["MSSQL_PASSWORD"],
        database=database or os.environ.get("MSSQL_DB", "retail_audit"),
        autocommit=True,
    )


def create_database():
    name = os.environ.get("MSSQL_DB", "retail_audit")
    if not re.fullmatch(r"\w+", name):
        raise ValueError(f"Bad database name: {name}")
    with connect("master") as conn, conn.cursor() as cur:
        cur.execute(f"IF DB_ID('{name}') IS NULL CREATE DATABASE [{name}]")


def run_scripts(conn):
    """Run every script in name order, splitting batches on GO."""
    with conn.cursor() as cur:
        for path in sorted(SQL_DIR.glob("*.sql")):
            script = path.read_text(encoding="utf-8")
            for batch in re.split(r"(?im)^\s*GO\s*$", script):
                if batch.strip():
                    cur.execute(batch)
