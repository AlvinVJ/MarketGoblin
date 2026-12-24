"""One command for after the market closes: download, load, calculate, report, back up."""

import contextlib
import sys
import time
import traceback
from contextlib import closing
from datetime import date, datetime
from pathlib import Path

from . import actions, backup, db, formulas, history, metrics, prepare, reports
from .errors import LoadError

MOST_REPORT_DAYS = 10  # after a long gap, write reports for this many of the newest days


class Log:
    """Copies what is printed to a file, with the time on each line."""

    def __init__(self, screen, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.screen, self.file, self.new_line = screen, path.open("a", encoding="utf-8"), True

    def write(self, text: str) -> int:
        self.screen.write(text)
        self.only_to_file(text)
        return len(text)

    def only_to_file(self, text: str) -> None:
        for piece in text.splitlines(keepends=True):
            if self.new_line:
                self.file.write(f"{datetime.now():%H:%M:%S}  ")
            self.file.write(piece)
            self.new_line = piece.endswith("\n")
        self.file.flush()

    def flush(self) -> None:
        self.screen.flush()
        self.file.flush()


class Run:
    def __init__(self, settings: dict, today: date, sleep):
        self.settings, self.today, self.sleep = settings, today, sleep
        self.database = settings["database"]
        self.data = self.database.parent
        self.results: list[tuple[str, str, str]] = []

    def step(self, name: str, work) -> bool:
        """Run one step. Record how it went, and return False if it failed."""
        print(f"\n== {name} ==", flush=True)
        try:
            state, note = work()
        except LoadError as error:
            state, note = "FAILED", str(error)
        except Exception as error:  # a bug should not hide which step it was in
            state, note = "FAILED", f"{type(error).__name__}: {error}"
            sys.stdout.only_to_file(traceback.format_exc())
        if state == "FAILED":
            print(f"FAILED: {note}", flush=True)
        self.results.append((name, state, note.splitlines()[0]))
        return state != "FAILED"

    def download(self):
        before = set(history.loaded_days(self.database))
        problem = ""
        try:
            good = history.run(self.settings, self.settings["history_start"], self.today,
                               today=self.today, sleep=self.sleep)
        except LoadError as error:
            good, problem = False, str(error)
            print(problem)
        after = history.loaded_days(self.database)
        self.new = sorted(set(after) - before)
        if not after:
            raise LoadError(problem or "nothing is loaded")
        self.newest = max(after)
        note = f"{len(self.new)} new days, newest {self.newest}"
        if self.today not in after and self.today.weekday() < 5:
            print("Today's files are not all there: the market was shut, or they are not out "
                  "yet. BSE's delivery file can come as late as 8:30 pm.")
            note += "; nothing for today"
        # Older missing days are worth a warning. Today's may simply not be out yet.
        gaps = [d for d in self._missing(after) if d != self.today]
        if gaps:
            return "CHECK", f"{note}; still missing {', '.join(map(str, gaps[:5]))}"
        return ("ok" if good or not problem else "CHECK"), note

    def _missing(self, loaded) -> list[date]:
        empty = history.no_data_days(self.database)
        return [d for d in history._days(self.settings["history_start"], self.today)
                if d not in loaded and d not in empty]

    def fetch_actions(self):
        days = sorted(d for d in history.loaded_days(self.database)
                      if d >= self.settings["history_start"])
        good = actions.run(self.data / "corporate_actions", self.settings["history_start"],
                           self.today, days, self.settings["pause_seconds"], self.sleep)
        return ("ok", "up to date") if good else (
            "CHECK", "some files are missing, so a new split could be missed")

    def calculate(self):
        with closing(db.connect(self.database)) as con:
            prepare.run(con, self.data / "corporate_actions")
            rows = metrics.fill(con)
        return "ok", f"{rows:,} rows of daily figures"

    def write_reports(self):
        folder = self.data / "reports"
        done = [date.fromisoformat(p.name) for p in folder.glob("????-??-??")
                if any(p.glob("*.csv"))]
        days = {self.newest, *self.new}
        if done:
            days |= {d for d in history.loaded_days(self.database) if d > max(done)}
        chosen = sorted(days)[-MOST_REPORT_DAYS:]
        with closing(db.connect(self.database)) as con:
            for day in chosen:
                reports.run(con, "all", day, folder)
        return "ok", f"{len(formulas.report_names())} reports for " + (
            str(chosen[0]) if len(chosen) == 1 else f"{len(chosen)} days, up to {chosen[-1]}")

    def back_up(self):
        path = backup.run(self.database, self.settings["backup_folder"],
                          self.settings["backups_to_keep"], self.today)
        print(path)
        return "ok", f"{path.name}, {path.stat().st_size // 1_000_000} MB"

    def all(self) -> bool:
        if self.step("Download and load prices", self.download):
            # Without new corporate actions the figures are still right for most stocks.
            self.step("Download corporate actions", self.fetch_actions)
            if self.step("Work out the figures", self.calculate):
                self.step("Write the reports", self.write_reports)
            self.step("Back up", self.back_up)
        print("\n== Summary ==")
        for name, state, note in self.results:
            print(f"{state:<7} {name}: {note}")
        good = all(state == "ok" for _, state, _ in self.results)
        print("Finished." if good else "Finished with problems. It is safe to run it again.")
        return good


def run(settings: dict, today: date | None = None, sleep=time.sleep) -> bool:
    today = today or date.today()
    path = settings["database"].parent / "logs" / f"{today}.log"
    log = Log(sys.stdout, path)
    try:
        with contextlib.redirect_stdout(log):
            print(f"Daily run for {today}")
            good = Run(settings, today, sleep).all()
            print(f"Log: {path}")
    except KeyboardInterrupt:
        log.only_to_file("Stopped with Ctrl+C\n")
        raise
    finally:
        log.file.close()
    return good
