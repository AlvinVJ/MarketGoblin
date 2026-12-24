"""Download and load a range of dates, and report what is still missing."""

import time
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

from . import db
from .download import DownloadStopped, NoData, download_day
from .errors import LoadError
from .loader import load_day

SETTLED_AFTER = timedelta(days=7)  # sooner than this, a file may just be late
MAX_FAILED = 3    # dates in a row with a problem
MAX_NO_DATA = 7   # dates in a row with no data; the market is never shut this long


def _days(start: date, end: date) -> list[date]:
    return [start + timedelta(days=n) for n in range((end - start).days + 1)]


def loaded_days(database: Path) -> dict[date, int]:
    """Date -> stored rows, for dates that have both exchanges."""
    with closing(db.connect(database)) as con:
        return dict(con.execute(
            "SELECT trade_date, COUNT(*) FROM daily_prices "
            "GROUP BY trade_date HAVING COUNT(DISTINCT exchange) = 2"
        ).fetchall())


def no_data_days(database: Path) -> dict[date, date]:
    """Date -> when we asked, for dates neither exchange had."""
    with closing(db.connect(database)) as con:
        return dict(con.execute("SELECT trade_date, checked_on FROM no_data").fetchall())


def _mark_no_data(database: Path, day: date, today: date) -> None:
    with closing(db.connect(database)) as con:
        con.execute("DELETE FROM no_data WHERE trade_date = ?", [day])
        con.execute("INSERT INTO no_data VALUES (?, ?)", [day, today])


def _unmark(database: Path, days: list[date]) -> None:
    with closing(db.connect(database)) as con:
        for day in days:
            con.execute("DELETE FROM no_data WHERE trade_date = ?", [day])


def run(settings: dict, start: date, end: date, retry: bool = False,
        today: date | None = None, sleep=time.sleep) -> bool:
    """Ask for every date, weekends too, since special sessions fall on them.
    Safe to stop and run again."""
    today = today or date.today()
    database = settings["database"]
    done, empty = loaded_days(database), no_data_days(database)

    def settled(day):
        return not retry and day in empty and empty[day] - day > SETTLED_AFTER

    todo = [d for d in _days(start, end)
            if d not in done and (not settled(d) or
                                  (settings["raw_folder"] / d.isoformat()).is_dir())]
    print(f"{start} to {end}: {len(todo)} dates to check")
    failed, failed_run, empty_run = [], 0, []
    for number, day in enumerate(todo, start=1):
        label = f"[{number}/{len(todo)}] {day:%Y-%m-%d %a}"
        folder = settings["raw_folder"] / day.isoformat()
        try:
            fetched = download_day(folder, day, settings["pause_seconds"], sleep)
            # Open the database only while loading, so `status` works meanwhile.
            with closing(db.connect(database)) as con:
                summaries = load_day(con, folder, day)
        except DownloadStopped as error:
            raise LoadError(f"stopped at {day}: {error}\n"
                            "Run the same command later to carry on from here.")
        except NoData:
            print(f"{label}  no data", flush=True)
            _mark_no_data(database, day, today)
            empty_run.append(day)
            if len(empty_run) == MAX_NO_DATA:
                _unmark(database, empty_run)
                raise LoadError(f"no data for {MAX_NO_DATA} dates in a row, so the "
                                "addresses may have changed. These were not marked.")
            continue
        except LoadError as error:
            print(f"{label}  FAILED\n    {error}", flush=True)
            failed.append(day)
            failed_run += 1
            if failed_run == MAX_FAILED:
                raise LoadError(f"{MAX_FAILED} dates in a row failed, so something is "
                                "probably wrong. See the messages above.")
            continue
        failed_run, empty_run = 0, []
        counts = ", ".join(f"{s['exchange']} {s['price_rows']}" for s in summaries)
        print(f"{label}  {counts} rows ({fetched} files downloaded)", flush=True)
    if failed:
        print(f"{len(failed)} failed: {', '.join(map(str, failed))}\n"
              "Run this again to retry them, or download the files by hand into "
              "data/raw/YYYY-MM-DD/ first.")
    return not failed


def show_status(settings: dict, start: date, end: date, every_date: bool) -> None:
    done, empty = loaded_days(settings["database"]), no_data_days(settings["database"])
    totals = {"loaded": 0, "no data": 0, "missing": 0}
    gaps: list[list[date]] = []  # runs of missing dates
    previous = None
    for day in _days(start, end):
        state = "loaded" if day in done else "no data" if day in empty else "missing"
        totals[state] += 1
        if every_date:
            rows = f"{done[day]} rows" if day in done else ""
            print(f"{day:%Y-%m-%d %a}  {state:9}{rows}".rstrip())
        if state == "missing":
            if previous == "missing":
                gaps[-1].append(day)
            else:
                gaps.append([day])
        previous = state
    print(f"{start} to {end}: " + ", ".join(f"{n} {state}" for state, n in totals.items()))
    for gap in gaps:
        print(f"  missing {gap[0]}" + (f" to {gap[-1]} ({len(gap)} dates)" if gap[1:] else ""))
    others = sorted(d for d in done if not start <= d <= end)
    if others:
        print(f"  also loaded outside this range: {len(others)} days, "
              f"{others[0]} to {others[-1]}")
