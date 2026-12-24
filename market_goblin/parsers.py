"""Turn the text of each exchange file into rows. Nothing is filtered out."""

import csv
import io
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from .errors import LoadError, WrongDate

# our column name -> (column name in the UDiFF bhavcopy, type)
BHAV_COLUMNS = {
    "isin": ("ISIN", str),
    "symbol": ("TckrSymb", str),
    "series": ("SctySrs", str),
    "name": ("FinInstrmNm", str),
    "open": ("OpnPric", Decimal),
    "high": ("HghPric", Decimal),
    "low": ("LwPric", Decimal),
    "close": ("ClsPric", Decimal),
    "last": ("LastPric", Decimal),
    "prev_close": ("PrvsClsgPric", Decimal),
    "volume": ("TtlTradgVol", int),
    "turnover": ("TtlTrfVal", Decimal),
    "trades": ("TtlNbOfTxsExctd", int),
}


def _convert(value: str, kind, source: str, line: int, column: str):
    value = value.strip()
    if kind is str:
        return value
    if not value:
        return None
    try:
        return kind(value)
    except (ValueError, InvalidOperation):
        raise LoadError(f"{source} line {line}: {column} is not a number: {value!r}")


def parse_bhavcopy(text: str, exchange: str, day: date, source: str) -> list[dict]:
    """NSE and BSE share the UDiFF layout. Columns are read by name."""
    reader = csv.DictReader(io.StringIO(text))
    needed = ["TradDt", "Src", "FinInstrmId"] + [c for c, _ in BHAV_COLUMNS.values()]
    missing = [c for c in needed if c not in (reader.fieldnames or [])]
    if missing:
        raise LoadError(f"{source}: missing columns {', '.join(missing)}")

    rows = []
    for line, record in enumerate(reader, start=2):
        if any(record[c] is None for c in needed):
            raise LoadError(f"{source} line {line}: line is cut short")
        if record["TradDt"] != day.isoformat():
            raise WrongDate(f"{source} line {line}: date is {record['TradDt']}, expected {day}")
        if record["Src"] != exchange:
            raise LoadError(f"{source} line {line}: exchange is {record['Src']}, expected {exchange}")
        row = {
            ours: _convert(record[theirs], kind, source, line, theirs)
            for ours, (theirs, kind) in BHAV_COLUMNS.items()
        }
        # BSE delivery data is keyed by scrip code, NSE by symbol.
        row["code"] = record["FinInstrmId"].strip() if exchange == "BSE" else row["symbol"]
        rows.append(row)
    if not rows:
        raise LoadError(f"{source}: no data rows")
    return rows


def _add(result: dict, key, value: int, source: str, line: int) -> None:
    if key in result:
        raise LoadError(f"{source} line {line}: repeated security {key}")
    result[key] = value


def parse_nse_delivery(text: str, day: date, source: str) -> dict[tuple[str, str], int]:
    """MTO file -> {(symbol, series): deliverable quantity}."""
    result: dict[tuple[str, str], int] = {}
    expected_rows = None
    file_day = None
    for line, fields in enumerate(csv.reader(io.StringIO(text)), start=1):
        if not fields:
            continue
        if fields[0] == "10" and len(fields) >= 5:
            expected_rows = _convert(fields[4], int, source, line, "record count")
        elif fields[0].startswith("Trade Date"):
            stamp = fields[0].partition("<")[2].partition(">")[0]
            try:
                file_day = datetime.strptime(stamp, "%d-%b-%Y").date()
            except ValueError:
                raise LoadError(f"{source} line {line}: unreadable trade date {stamp!r}")
        elif fields[0] == "20":
            if len(fields) != 7:
                raise LoadError(f"{source} line {line}: expected 7 fields, got {len(fields)}")
            qty = _convert(fields[5], int, source, line, "deliverable quantity")
            _add(result, (fields[2].strip(), fields[3].strip()), qty, source, line)
    if file_day != day:
        raise WrongDate(f"{source}: trade date is {file_day}, expected {day}")
    if expected_rows != len(result):
        raise LoadError(
            f"{source}: header says {expected_rows} rows, found {len(result)}; "
            "the file may be incomplete"
        )
    return result


def parse_bse_delivery(text: str, day: date, source: str) -> dict[str, int]:
    """SCBSEALL file -> {scrip code: deliverable quantity}."""
    reader = csv.DictReader(io.StringIO(text), delimiter="|")
    needed = ["DATE", "SCRIP CODE", "DELIVERY QTY"]
    missing = [c for c in needed if c not in (reader.fieldnames or [])]
    if missing:
        raise LoadError(f"{source}: missing columns {', '.join(missing)}")
    result: dict[str, int] = {}
    for line, record in enumerate(reader, start=2):
        if any(record[c] is None for c in needed):
            raise LoadError(f"{source} line {line}: line is cut short")
        if record["DATE"] != f"{day:%d%m%Y}":
            raise WrongDate(f"{source} line {line}: date is {record['DATE']}, expected {day:%d%m%Y}")
        qty = _convert(record["DELIVERY QTY"], int, source, line, "DELIVERY QTY")
        _add(result, record["SCRIP CODE"].strip(), qty, source, line)
    if not result:
        raise LoadError(f"{source}: no data rows")
    return result
