import argparse
import sys
from datetime import date
from pathlib import Path

from . import db
from .config import load_settings
from .errors import LoadError
from .loader import load_day


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m market_goblin")
    commands = parser.add_subparsers(dest="command", required=True)
    load = commands.add_parser("load", help="load one day's four files")
    load.add_argument("day", type=date.fromisoformat, help="YYYY-MM-DD")
    load.add_argument("--from", dest="folder", type=Path,
                      help="folder holding the downloads (default: data/raw/YYYY-MM-DD)")
    commands.add_parser("status", help="show what is loaded")
    args = parser.parse_args(argv)

    settings = load_settings()
    con = db.connect(settings["database"])
    try:
        if args.command == "load":
            folder = args.folder or settings["raw_folder"] / args.day.isoformat()
            for s in load_day(con, folder.expanduser(), args.day):
                print(f"{s['exchange']}: {s['price_rows']} price rows, "
                      f"{s['delivery_rows']} delivery rows, "
                      f"{s['unmatched_delivery']} delivery rows without a price row")
        else:
            rows = con.execute(
                "SELECT trade_date, exchange, COUNT(*), COUNT(delivery_qty) FROM daily_prices "
                "GROUP BY trade_date, exchange ORDER BY trade_date, exchange"
            ).fetchall()
            if not rows:
                print("Nothing loaded yet.")
            for day, exchange, total, delivered in rows:
                print(f"{day}  {exchange}  {total} rows, {delivered} with delivery")
    except LoadError as error:
        print(f"Load failed: {error}", file=sys.stderr)
        return 1
    finally:
        con.close()
    return 0
