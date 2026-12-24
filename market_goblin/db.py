"""Everything that touches DuckDB."""

import csv
import tempfile
from pathlib import Path

from .errors import LoadError

PRICE_COLUMNS = {
    "trade_date": "DATE", "exchange": "VARCHAR", "code": "VARCHAR",
    "series": "VARCHAR", "isin": "VARCHAR", "symbol": "VARCHAR", "name": "VARCHAR",
    "open": "DECIMAL(18,4)", "high": "DECIMAL(18,4)", "low": "DECIMAL(18,4)",
    "close": "DECIMAL(18,4)", "last": "DECIMAL(18,4)", "prev_close": "DECIMAL(18,4)",
    "volume": "BIGINT", "turnover": "DECIMAL(22,2)", "trades": "BIGINT",
    "delivery_qty": "BIGINT",
}


def schema_sql() -> str:
    return (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")


def connect(path: Path):
    import duckdb

    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        con = duckdb.connect(str(path))
    except duckdb.IOException as error:
        raise LoadError(f"Cannot open the database; is another program using it?\n  {error}")
    con.execute(schema_sql())
    return con


def insert_prices(con, rows: list[dict]) -> None:
    """Bulk insert through a temporary CSV; row-by-row inserts are slow in DuckDB."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "rows.csv"
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            for row in rows:
                writer.writerow([row[c] for c in PRICE_COLUMNS])
        types = ", ".join(f"'{c}': '{t}'" for c, t in PRICE_COLUMNS.items())
        con.execute(
            f"INSERT INTO daily_prices SELECT * FROM read_csv(?, auto_detect=false, "
            f"header=false, delim=',', quote='\"', escape='\"', columns={{{types}}})",
            [str(path)],
        )
