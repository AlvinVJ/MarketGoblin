"""Download corporate actions: one BSE list for the whole period, and NSE's daily zip."""

import io
import re
import time
import zipfile
from datetime import date
from pathlib import Path

from .download import DownloadStopped, NotAvailable, fetch
from .errors import LoadError

BSE_REFERER = "https://www.bseindia.com/"


def bse_url(start: date, end: date) -> str:
    return ("https://api.bseindia.com/BseIndiaAPI/api/CorpactCSVDownload/w?scripcode=%20"
            f"&Fdate={start:%Y%m%d}&TDate={end:%Y%m%d}&Purposecode=&strSearch=S"
            "&ddlindustrys=&ddlcategorys=E&segment=0")


def nse_url(day: date) -> str:
    return ("https://nsearchives.nseindia.com/archives/equities/bhavcopy/pr/"
            f"PR{day:%d%m%y}.zip")


def _save(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_bytes(data)
    part.replace(path)


def _check_bse(data: bytes) -> list[str]:
    text = data.decode("utf-8-sig", errors="replace")
    lines = [line for line in text.splitlines() if line.strip()]
    if text.lstrip()[:1] in ("<", "{", "[") or not lines or "," not in lines[0]:
        raise NotAvailable("BSE did not send a CSV list")
    if len(lines) < 2:
        raise NotAvailable("BSE's list is empty")
    return lines


def _check_nse(data: bytes, day: date) -> None:
    try:
        names = zipfile.ZipFile(io.BytesIO(data)).namelist()
    except zipfile.BadZipFile:
        raise NotAvailable("not a zip file")
    if not any(re.fullmatch(rf"bc({day:%d%m%y}|{day:%d%m%Y})\.csv", Path(n).name, re.I)
               for n in names):
        raise NotAvailable(f"no bc file for {day} inside; it holds {', '.join(names[:5])}")


def run(folder: Path, start: date, end: date, trading_days: list[date], pause: float,
        sleep=time.sleep) -> bool:
    """Fetch BSE's list again each time, and only the NSE zips we do not have."""
    good = True
    try:
        data = fetch(bse_url(start, end), sleep, {"Referer": BSE_REFERER})
        lines = _check_bse(data)
        path = folder / "bse" / f"{start:%Y%m%d}_{end:%Y%m%d}.csv"
        _save(path, data)
        # This list covers what the earlier ones from the same start did.
        for old in path.parent.glob(f"{start:%Y%m%d}_????????.csv"):
            if old.name < path.name:
                old.unlink()
        print(f"BSE: {len(lines) - 1} lines saved to {path}\n  Columns: {lines[0]}")
    except LoadError as error:
        good = False
        print(f"BSE: FAILED. {error}\n  Download the list in your browser and save it in "
              f"{folder / 'bse'}")

    todo = [d for d in trading_days if not (folder / "nse" / f"PR{d:%d%m%y}.zip").is_file()]
    print(f"NSE: {len(trading_days) - len(todo)} zips already here, {len(todo)} to download")
    failed_run = 0
    for number, day in enumerate(todo, start=1):
        label = f"[{number}/{len(todo)}] {day}"
        try:
            data = fetch(nse_url(day), sleep)
            _check_nse(data, day)
        except DownloadStopped as error:
            raise LoadError(f"stopped at {day}: {error}\n"
                            "Run the same command later to carry on from here.")
        except LoadError as error:
            good = False
            failed_run += 1
            print(f"{label}  FAILED: {error}", flush=True)
            if failed_run == 3:
                raise LoadError("3 dates in a row failed, so something is probably wrong.")
        else:
            failed_run = 0
            _save(folder / "nse" / f"PR{day:%d%m%y}.zip", data)
            print(f"{label}  saved, {len(data) // 1024} KB", flush=True)
        sleep(pause)
    return good
