import argparse
import sys
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

from . import actions, compare, daily, db, gui, history, metrics, prepare, reports
from .config import load_settings
from .errors import LoadError
from .loader import load_day


def _add_range(command) -> None:
    command.add_argument("start", type=date.fromisoformat, nargs="?",
                         help="YYYY-MM-DD (default: history_start in settings.toml)")
    command.add_argument("end", type=date.fromisoformat, nargs="?",
                         help="YYYY-MM-DD (default: yesterday)")


def _prepare(settings: dict) -> None:
    with closing(db.connect(settings["database"])) as con:
        if prepare.run(con, _actions_folder(settings)):
            print(f"Worked out {metrics.fill(con):,} rows of daily figures.")


def _actions_folder(settings: dict) -> Path:
    return settings["database"].parent / "corporate_actions"


def _load(settings: dict, args) -> int:
    folder = args.folder or settings["raw_folder"] / args.day.isoformat()
    with closing(db.connect(settings["database"])) as con:
        for s in load_day(con, folder.expanduser(), args.day):
            print(f"{s['exchange']}: {s['price_rows']} price rows, "
                  f"{s['delivery_rows']} delivery rows, "
                  f"{s['unmatched_delivery']} delivery rows without a price row")
    _prepare(settings)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m market_goblin")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("daily", help="after the market closes: do everything")
    commands.add_parser("gui", help="open the page with buttons, in the browser")
    load = commands.add_parser("load", help="load one day's four files")
    load.add_argument("day", type=date.fromisoformat, help="YYYY-MM-DD")
    load.add_argument("--from", dest="folder", type=Path,
                      help="folder holding the downloads (default: data/raw/YYYY-MM-DD)")
    fill = commands.add_parser("history", help="download and load a range of dates")
    _add_range(fill)
    fill.add_argument("--retry", action="store_true",
                      help="also ask again for dates marked as having no data")
    _add_range(commands.add_parser("actions", help="download corporate actions"))
    commands.add_parser("prepare", help="work everything out again from the loaded data")
    figures = commands.add_parser("show", help="show a stock's figures for one day")
    figures.add_argument("symbol", help="NSE or BSE symbol, such as RELIANCE")
    figures.add_argument("day", type=date.fromisoformat, nargs="?",
                         help="YYYY-MM-DD (default: newest)")
    write = commands.add_parser("report", help="write a report as CSV")
    write.add_argument("name", help='a file in reports/, without .toml, or "all"')
    write.add_argument("day", type=date.fromisoformat, nargs="?",
                       help="YYYY-MM-DD (default: newest)")
    trial = commands.add_parser("compare", help="compare an experiment with the baseline")
    trial.add_argument("name", help="a file in experiments/, without .toml")
    trial.add_argument("--day", type=date.fromisoformat, help="last day (default: newest)")
    trial.add_argument("--days", type=int, default=20, help="trading days to cover")
    status = commands.add_parser("status", help="show what is loaded and what is missing")
    _add_range(status)
    status.add_argument("--all", action="store_true", help="list every date")
    args = parser.parse_args(argv)

    settings = load_settings()
    try:
        if args.command == "load":
            return _load(settings, args)
        if args.command == "gui":
            gui.run(settings)
            return 0
        if args.command == "daily":
            return 0 if daily.run(settings) else 1
        if args.command == "prepare":
            _prepare(settings)
            return 0
        if args.command == "show":
            with closing(db.connect(settings["database"])) as con:
                metrics.show(con, args.symbol, args.day)
            return 0
        if args.command == "report":
            with closing(db.connect(settings["database"])) as con:
                reports.run(con, args.name, args.day, settings["database"].parent / "reports")
            return 0
        if args.command == "compare":
            if args.days < 1:
                parser.error("--days must be at least 1")
            with closing(db.connect(settings["database"])) as con:
                compare.run(con, args.name, args.day, args.days)
            return 0
        start = args.start or settings["history_start"]
        if args.command == "actions":
            end = args.end or date.today()
            days = [d for d in sorted(history.loaded_days(settings["database"]))
                    if start <= d <= end]
            good = actions.run(_actions_folder(settings), start, end, days,
                               settings["pause_seconds"])
            _prepare(settings)
            return 0 if good else 1
        end = args.end or date.today() - timedelta(days=1)
        if start > end:
            parser.error(f"start {start} is after end {end}")
        if args.command == "history":
            good = history.run(settings, start, end, args.retry)
            _prepare(settings)
            return 0 if good else 1
        history.show_status(settings, start, end, args.all)
    except LoadError as error:
        print(f"Failed: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped. Run the same command to carry on.", file=sys.stderr)
        return 130
    return 0
