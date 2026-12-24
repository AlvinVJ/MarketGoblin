"""Keep copies of the loaded data. Everything else can be worked out again from it."""

import re
from contextlib import closing
from datetime import date
from pathlib import Path

from . import db
from .errors import LoadError

TABLES = ("daily_prices", "load_log", "no_data")
NAME = re.compile(r"market_goblin_\d{4}-\d\d-\d\d\.duckdb")


def run(database: Path, folder: Path, keep: int, today: date) -> Path:
    """Write a copy, check it, then remove all but the newest `keep`."""
    if keep < 1:
        raise LoadError("settings.toml: backups_to_keep must be at least 1")
    path = folder / f"market_goblin_{today}.duckdb"
    part = path.with_name(path.name + ".part")
    part.unlink(missing_ok=True)
    source = str(database).replace("'", "''")
    with closing(db.connect(part)) as con:
        con.execute(f"attach '{source}' as source (read_only)")
        for table in TABLES:
            con.execute(f"insert into {table} select * from source.{table}")
            copied, original = con.execute(
                f"select (select count(*) from {table}), "
                f"(select count(*) from source.{table})").fetchone()
            if copied != original:
                raise LoadError(f"Backup of {table} has {copied} rows, not {original}")
    part.replace(path)
    for old in sorted(p for p in folder.iterdir() if NAME.fullmatch(p.name))[:-keep]:
        old.unlink()
    return path
