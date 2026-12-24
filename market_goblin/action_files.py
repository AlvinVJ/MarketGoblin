"""Read the corporate action files. Nothing here touches the database."""

import csv
import re
import zipfile
from datetime import date, datetime
from pathlib import Path
from typing import NamedTuple

from .errors import LoadError

NSE_SERIES = {"EQ", "BE", "BZ", "SM", "ST"}
NUMBER = r"(\d+(?:\.\d+)?)"
# BSE: "Stock  Split From Rs.10/- to Rs.2/-". NSE: "FVSPLT FRM RS 10 TO RE 1", "FV SPLT ...".
SPLIT = re.compile(rf"SPL(?:I)?T\s+FR(?:O)?M\s*R[SE]\.?\s*{NUMBER}(?:/-)?\s*TO\s*(?:R[SE]\.?)?\s*{NUMBER}")
# "BONUS 3:1" gives 3 new shares for each 1 held. "BONUS NCRPS" is preference shares.
BONUS = re.compile(r"BONUS(?:\s+ISSUE)?\s*(\d+)\s*:\s*(\d+)")
# These can move the price, but the files give no usable ratio.
OTHER = re.compile(r"CONSOL|REDUC|CAP RED|RIGHT|RGHT|RGTS|RHTS|SPIN|MERGER|AMALG|ARRANGEMENT|"
                   r"SCH AGMT|RESOLUTION|SPLI?T|BONUS")


class Action(NamedTuple):
    exchange: str
    code: str
    ex_date: date
    purpose: str
    shares: float | None  # None when the file gives no ratio


def share_change(purpose: str) -> float | None:
    """How many shares one old share became, or None if the text does not say."""
    text = purpose.upper()
    result = 1.0
    for old, new in SPLIT.findall(text):
        if float(new):
            result *= float(old) / float(new)
    for new, held in BONUS.findall(text):
        if int(held):
            result *= (int(new) + int(held)) / int(held)
    return result if result != 1 else None


def _action(exchange: str, code: str, ex_date: date, purpose: str) -> Action | None:
    purpose = " ".join(purpose.split())
    shares = share_change(purpose)
    if shares is None and not OTHER.search(purpose.upper()):
        return None  # dividends and so on
    return Action(exchange, code, ex_date, purpose, shares)


def read_bse(path: Path) -> list[Action]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = {"Security Code", "Ex Date", "Purpose"} - set(reader.fieldnames or [])
        if missing:
            raise LoadError(f"{path}: missing columns {', '.join(sorted(missing))}")
        result = []
        for line, row in enumerate(reader, start=2):
            text = row["Ex Date"].strip()
            if text in ("", "-"):
                continue
            try:
                day = datetime.strptime(text, "%d %b %Y").date()
            except ValueError:
                raise LoadError(f"{path} line {line}: unreadable date {text!r}")
            result.append(_action("BSE", row["Security Code"].strip(), day, row["Purpose"]))
    return [a for a in dict.fromkeys(result) if a]


def _nse_date(text: str) -> date | None:
    """Files up to 2025 use 19/09/2025, later ones 2026-11-30."""
    for layout in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text.strip(), layout).date()
        except ValueError:
            pass
    return None


def read_nse(folder: Path) -> list[Action]:
    """Each daily zip lists the actions ahead. One counts if it was still listed in the
    last file up to its ex-date, so postponed and withdrawn ones drop out."""
    files: list[tuple[date, dict[Action, None]]] = []
    for path in folder.glob("PR*.zip"):
        day = datetime.strptime(path.stem[2:], "%d%m%y").date()
        with zipfile.ZipFile(path) as archive:
            names = [n for n in archive.namelist() if re.fullmatch(r"bc\d+\.csv", n, re.I)]
            if not names:
                raise LoadError(f"{path}: no bc file inside")
            text = archive.read(names[0]).decode("latin-1")
        reader = csv.DictReader(text.splitlines())
        missing = {"SERIES", "SYMBOL", "EX_DT", "PURPOSE"} - set(reader.fieldnames or [])
        if missing:
            raise LoadError(f"{path}: missing columns {', '.join(sorted(missing))}")
        listed = {}
        for row in reader:
            ex_date = _nse_date(row["EX_DT"] or "")
            if (row["SERIES"] or "").strip() in NSE_SERIES and ex_date:
                action = _action("NSE", row["SYMBOL"].strip(), ex_date, row["PURPOSE"] or "")
                if action:
                    listed[action] = None
        files.append((day, listed))
    files.sort(key=lambda item: item[0])

    result: dict[Action, None] = {}
    for number, (day, listed) in enumerate(files):
        following = files[number + 1][0] if number + 1 < len(files) else None
        for action in listed:
            if day <= action.ex_date and (following is None or action.ex_date < following):
                result[action] = None
    return list(result)


def read_all(folder: Path) -> list[Action]:
    lists = sorted((folder / "bse").glob("*.csv"), key=lambda p: p.stat().st_mtime)
    result: dict[tuple, Action] = {}
    for path in lists:  # a newer list replaces what it covers
        actions = read_bse(path)
        if actions:
            first, last = min(a.ex_date for a in actions), max(a.ex_date for a in actions)
            result = {k: a for k, a in result.items() if not first <= a.ex_date <= last}
        result |= {tuple(a): a for a in actions}
    return [*result.values(), *read_nse(folder / "nse")]
