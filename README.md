# Retail audit: loading into SQL Server

Sector: B2C, consumer goods. All data is synthetic and the brands are fictional.

Every month an agency sends a CSV with store sales and a control total. The project loads the file into staging, checks it and replaces that month in the final table. A single error rejects the whole file and leaves the published data unchanged.

```
CSV → stg.sales → etl.publish_load → mart.sales → mart.v_brand_sales → Excel / Power BI
                        ↓
              etl.load_log, etl.load_issue
```

## Checks

| Rule | What it catches |
|---|---|
| `unknown_outlet`, `unknown_sku` | the code is not in the reference table |
| `wrong_period` | the row belongs to another month |
| `bad_units`, `bad_value` | empty, non-numeric or negative value |
| `duplicate` | the same outlet and item twice |
| `control_total` | the file total differs from the control total by more than 0.1% |

The row number in `etl.load_issue` matches the line number in the file.

## Design decisions

- **Staging stores text.** A bad number becomes a logged issue with its line number instead of crashing the load.
- **A file is accepted or rejected as a whole.** A partly loaded month looks like a drop in sales, which is hard to notice.
- **A month is replaced, not appended to.** Agencies send corrected files, so reloading is safe.
- **Loads are locked per month.** Two files for the same period wait for each other; different periods load in parallel.
- **`rejected` and `failed` are separate statuses.** The first is a data problem for the agency, the second a technical failure for support.

Limitation: rows are added with `INSERT`, which is enough for files with thousands of rows. For millions, switch to `BULK INSERT`.

## Running it

Requires Python 3.9+ and SQL Server 2016 SP1 or later.

```bash
pip install -r requirements.txt
export MSSQL_PASSWORD='...'   # also MSSQL_HOST, MSSQL_PORT, MSSQL_USER, MSSQL_DB
python -m etl.run
python -m pytest
```

The tests write data for June 2025, so run them on a separate database. GitHub Actions runs them on SQL Server 2022.

## Layout

- `sql/` – tables, the publishing procedure, the reporting view
- `etl/` – file loading and the data generator
- `data/` – sample files, reference data, control totals
