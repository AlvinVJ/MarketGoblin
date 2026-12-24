"""Load one day: read and check all four files, then write in one transaction."""

from datetime import date
from pathlib import Path

from . import db, parsers
from .errors import LoadError
from .files import find_files


def read_day(folder: Path, day: date) -> tuple[list[dict], list[dict]]:
    """Return (price rows with delivery attached, one summary per exchange)."""
    files = find_files(folder, day)

    def parse(kind, function, *args):
        where, text = files[kind]
        return function(text, *args, day, where)

    exchanges = {
        "NSE": (
            parse("nse_prices", parsers.parse_bhavcopy, "NSE"),
            parse("nse_delivery", parsers.parse_nse_delivery),
            lambda row: (row["symbol"], row["series"]),
        ),
        "BSE": (
            parse("bse_prices", parsers.parse_bhavcopy, "BSE"),
            parse("bse_delivery", parsers.parse_bse_delivery),
            lambda row: row["code"],
        ),
    }

    all_rows, summaries = [], []
    for exchange, (rows, delivery, key) in exchanges.items():
        seen, matched = set(), set()
        for row in rows:
            identity = (row["code"], row["series"])
            if identity in seen:
                raise LoadError(f"{exchange} bhavcopy: repeated security {identity}")
            seen.add(identity)
            row.update(trade_date=day, exchange=exchange, delivery_qty=delivery.get(key(row)))
            if key(row) in delivery:
                matched.add(key(row))
        all_rows.extend(rows)
        summaries.append({
            "exchange": exchange,
            "price_rows": len(rows),
            "delivery_rows": len(delivery),
            "unmatched_delivery": len(delivery) - len(matched),
        })
    return all_rows, summaries


def load_day(con, folder: Path, day: date) -> list[dict]:
    rows, summaries = read_day(folder, day)  # fails before anything is changed
    con.execute("BEGIN TRANSACTION")
    try:
        con.execute("DELETE FROM daily_prices WHERE trade_date = ?", [day])
        db.insert_prices(con, rows)
        for s in summaries:
            con.execute(
                "INSERT INTO load_log (trade_date, exchange, price_rows, delivery_rows, "
                "unmatched_delivery) VALUES (?, ?, ?, ?, ?)",
                [day, s["exchange"], s["price_rows"], s["delivery_rows"], s["unmatched_delivery"]],
            )
        con.execute("COMMIT")
    except BaseException:
        con.execute("ROLLBACK")
        raise
    return summaries
