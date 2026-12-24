"""Load one day: read and check all four files, then write in one transaction."""

from datetime import date
from pathlib import Path

from . import db, parsers
from .errors import LoadError
from .files import find_files


def parse_file(kind: str, text: str, day: date, where: str):
    """Read one of the four files, checking its layout and date."""
    if kind == "nse_delivery":
        return parsers.parse_nse_delivery(text, day, where)
    if kind == "bse_delivery":
        return parsers.parse_bse_delivery(text, day, where)
    return parsers.parse_bhavcopy(text, kind[:3].upper(), day, where)


def read_day(folder: Path, day: date) -> tuple[list[dict], list[dict]]:
    """Return (price rows with delivery attached, one summary per exchange)."""
    files = find_files(folder, day)

    def parse(kind):
        where, text = files[kind]
        return parse_file(kind, text, day, where)

    exchanges = {
        "NSE": (
            parse("nse_prices"),
            parse("nse_delivery"),
            lambda row: (row["symbol"], row["series"]),
        ),
        "BSE": (
            parse("bse_prices"),
            parse("bse_delivery"),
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
        con.execute("DELETE FROM no_data WHERE trade_date = ?", [day])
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
