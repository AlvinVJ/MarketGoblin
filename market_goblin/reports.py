"""Run a report from reports/<name>.toml for one day, and write it as CSV."""

import csv
from datetime import date
from pathlib import Path

from . import formulas, metrics
from .errors import LoadError
from .prepare import check_current

# File names follow the old app: REPORT_2026-12-23_NSE_BSE_COMMON.csv
SUFFIXES = {"common": "NSE_BSE_COMMON", "nse_only": "NSE_ONLY", "bse_only": "BSE_ONLY"}


def _check_ready(con, settings: dict) -> None:
    """The stored figures must match the loaded prices and the current formulas."""
    check_current(con)
    exists = con.execute(
        "select 1 from duckdb_tables() where table_name = 'metrics_formulas'").fetchone()
    if not exists or con.execute("select formulas from metrics_formulas"
                                 ).fetchone()[0] != metrics.fingerprint(settings):
        raise LoadError("The formulas have changed since the last `prepare`. "
                        "Run: python -m market_goblin prepare")


def select(con, settings: dict, name: str, group: str, day: date) -> tuple[list, list]:
    """Return (headings, rows) for one report, group and day."""
    import duckdb

    report = settings["reports"][name]
    columns = ", ".join(f'{sql} as "{heading.replace(chr(34), chr(34) * 2)}"'
                        for heading, sql in report["columns"].items())
    order = f"{report['order']}, stock" if report.get("order") else "symbol, stock"
    limit = f"limit {int(report['top'])}" if report.get("top") else ""
    # A full list shows every stock, including those the other reports skip.
    every = "true" if report.get("list_all") else settings["every_report"]["rule"]
    try:
        rows = con.execute(
            f"select {columns} from daily_metrics where day = ? and market = ? "
            f"and ({every}) and ({report['rule']}) "
            f"order by {order} {limit}", [day, group]).fetchall()
    except duckdb.Error as error:
        raise LoadError(f"reports/{name}.toml: {str(error).splitlines()[0]}\n"
                        "If it uses a new average or earlier value, run `prepare` first.")
    return list(report["columns"]), rows


def run(con, name: str, day: date | None, folder: Path,
        definitions: Path = formulas.REPORTS) -> list[Path]:
    """Write one CSV per group. `name` can be "all"."""
    settings, _ = formulas.load(metrics.RULES, reports=definitions)
    ready = formulas.report_names(definitions)
    if name != "all" and name not in ready:
        raise LoadError(f"No report called {name}. There are: {', '.join(ready)}")
    _check_ready(con, settings)
    newest = con.execute("select max(day) from daily_metrics").fetchone()[0]
    day = day or newest
    if not con.execute("select 1 from daily_metrics where day = ? limit 1", [day]).fetchone():
        raise LoadError(f"There are no figures for {day}. The newest day is {newest}.")

    chosen = ready if name == "all" else [name]
    # Work everything out before writing, so a mistake leaves the old files alone.
    results = [(report, group, *select(con, settings, report, group, day))
               for report in chosen for group in settings["reports"][report]["groups"]]
    paths = []
    for report, group, headings, rows in results:
        start = settings["reports"][report].get("file", report)
        path = folder / day.isoformat() / f"{start}_{day}_{SUFFIXES[group]}.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + ".part")
        with part.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow(headings)
            writer.writerows(rows)
        part.replace(path)
        paths.append(path)
        title = settings["reports"][report]["title"]
        print(f"{title}, {group.replace('_', '-')}, {day}: {len(rows)} stocks\n  {path}")
    return paths
