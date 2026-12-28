from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout

import pytest

from etl.db import connect, create_database, run_scripts
from etl.load import load_reference, load_rows, read_csv
from etl.prepare import DATA

P = "2020-06-01"  # outside the real data


def row(outlet="01-460", sku="41595", units="10", value="100.00", period=P):
    return dict(period=period, outlet_code=outlet, sku_code=sku, units=units, value=value)


@pytest.fixture(scope="module")
def conn():
    create_database()
    with connect() as c:
        run_scripts(c)
        load_reference(c, DATA)
        yield c


def fetch(conn, sql, *args):
    with conn.cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchall()


def mart_total(conn):
    return float(fetch(conn, "SELECT ISNULL(SUM(value),0) FROM mart.sales WHERE period=%s", P)[0][0])


def test_reload_replaces_period(conn):
    assert load_rows(conn, P, "a.csv", 100, [row()])[1] == "published"
    assert load_rows(conn, P, "b.csv", 250, [row(value="250.00")])[1] == "published"
    assert mart_total(conn) == 250


@pytest.mark.parametrize("bad, rule", [
    (row(outlet="NOPE"), "unknown_outlet"),
    (row(sku="NOPE"), "unknown_sku"),
    (row(period="2020-07-01"), "wrong_period"),
    (row(units="ten"), "bad_units"),
    (row(units=""), "bad_units"),
    (row(value="-100"), "bad_value"),
])
def test_bad_row_rejects_file_and_keeps_mart(conn, bad, rule):
    load_rows(conn, P, "good.csv", 100, [row()])
    load_id, status = load_rows(conn, P, "bad.csv", float(bad["value"]), [bad])
    assert status == "rejected"
    assert fetch(conn, "SELECT row_no, rule_name FROM etl.load_issue WHERE load_id=%s",
                 load_id) == [(2, rule)]
    assert mart_total(conn) == 100


def test_duplicate_is_rejected(conn):
    load_id, status = load_rows(conn, P, "dup.csv", 200, [row(), row()])
    assert status == "rejected"
    assert fetch(conn, "SELECT row_no, rule_name FROM etl.load_issue WHERE load_id=%s",
                 load_id) == [(3, "duplicate")]


def test_control_total(conn):
    assert load_rows(conn, P, "ok.csv", 100.05, [row()])[1] == "published"
    assert load_rows(conn, P, "off.csv", 101, [row()])[1] == "rejected"


def test_unexpected_error_is_logged_and_rolled_back(conn):
    load_rows(conn, P, "good.csv", 100, [row()])
    with conn.cursor() as cur:
        cur.execute("CREATE TRIGGER mart.tr_fail ON mart.sales AFTER INSERT AS THROW 50099, 'disk is full', 1")
    try:
        with pytest.raises(Exception, match="disk is full"):
            load_rows(conn, P, "next.csv", 300, [row(value="300.00")])
    finally:
        with conn.cursor() as cur:
            cur.execute("DROP TRIGGER mart.tr_fail")
    assert mart_total(conn) == 100
    assert fetch(conn, "SELECT TOP 1 status, message FROM etl.load_log ORDER BY load_id DESC") == [
        ("failed", "disk is full")]
    assert fetch(conn, "SELECT COUNT(*) FROM stg.sales") == [(0,)]


def test_same_period_waits_for_the_running_load(conn):
    with connect() as other, other.cursor() as cur:
        cur.execute("BEGIN TRANSACTION; EXEC sp_getapplock @Resource='publish_load:2020-06-01', "
                    "@LockMode='Exclusive'")
        with ThreadPoolExecutor() as pool, connect() as second:
            job = pool.submit(load_rows, second, P, "second.csv", 70, [row(value="70.00")])
            with pytest.raises(FutureTimeout):
                job.result(timeout=2)
            cur.execute("COMMIT")
            assert job.result(timeout=30)[1] == "published"
    assert mart_total(conn) == 70


def test_copy_of_another_month_is_rejected(conn):
    rows = [row(sku=s["sku_code"], value=f"{n}.00") for n, s in enumerate(read_csv(DATA / "ref_sku.csv")[:60], 1)]
    assert load_rows(conn, P, "june.csv", 1830, rows)[1] == "published"
    july = [{**r, "period": "2020-07-01"} for r in rows]
    load_id, status = load_rows(conn, "2020-07-01", "july.csv", 1830, july)
    assert status == "rejected"
    assert fetch(conn, "SELECT rule_name, detail FROM etl.load_issue WHERE load_id=%s", load_id) == [
        ("copy_of_period", P)]
    july[0]["value"] = "1.01"  # one different figure is enough to accept it
    assert load_rows(conn, "2020-07-01", "july.csv", 1830, july)[1] == "published"
