"""Fetch a day's files from NSE and BSE, and check each one before keeping it."""

import http.client
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

from .errors import LoadError, WrongDate
from .files import find_in_download, locate
from .loader import parse_file

# Says what it is. Both exchanges turn away Python's default user agent.
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; market-goblin/0.2; personal use)",
           "Accept": "*/*"}
RETRY_WAITS = (30, 90)  # seconds before the second and third tries
QUICK_WAIT = 5          # an answer cut short on the first try is often a cold start


class DownloadStopped(LoadError):
    """The exchange or the connection is failing; carrying on would not help."""


class NotAvailable(LoadError):
    """The exchange did not give a usable file for this date."""


class NoFile(NotAvailable):
    """The exchange answered clearly that it has no file for this date."""


class NoData(LoadError):
    """Neither exchange has prices for this date: the market was shut."""


def sources(day: date) -> dict[str, str]:
    """Kind -> address. NSE and BSE alternate, so each site gets twice the pause."""
    nse, bse = "https://nsearchives.nseindia.com", "https://www.bseindia.com"
    return {
        "nse_prices": f"{nse}/content/cm/BhavCopy_NSE_CM_0_0_0_{day:%Y%m%d}_F_0000.csv.zip",
        "bse_prices": f"{bse}/download/BhavCopy/Equity/BhavCopy_BSE_CM_0_0_0_{day:%Y%m%d}_F_0000.CSV",
        "nse_delivery": f"{nse}/archives/equities/mto/MTO_{day:%d%m%Y}.DAT",
        "bse_delivery": f"{bse}/BSEDATA/gross/{day:%Y}/SCBSEALL{day:%d%m}.zip",
    }


def _cut_short(error: http.client.IncompleteRead) -> str:
    """Say what did arrive: a very short answer is usually a refusal, not the file."""
    got, expected = len(error.partial), error.expected
    text = f"the answer stopped after {got:,} bytes"
    if expected is not None:
        text = f"the answer stopped after {got:,} of {got + expected:,} bytes"
        if got + expected < 1000:
            text += (f", which is too small to be the file. It began {error.partial[:60]!r}. "
                     "The exchange, or a firewall, VPN or security program, may be blocking it")
    return text


def fetch(url: str, sleep=time.sleep, headers: dict | None = None) -> bytes:
    """Return the file. Retry trouble; a 404 means there is no such file."""
    quick = True
    for wait in (*RETRY_WAITS, None):
        try:
            request = urllib.request.Request(url, headers=HEADERS | (headers or {}))
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if error.code == 404:
                raise NoFile("not on the exchange's site (404)")
            problem = f"HTTP {error.code}"
        except http.client.IncompleteRead as error:
            problem = _cut_short(error)
            if quick and wait is not None:  # once only; then the usual waits
                wait, quick = QUICK_WAIT, False
        except (OSError, http.client.HTTPException) as error:
            problem = str(getattr(error, "reason", None) or error or type(error).__name__)
        if wait is not None:
            print(f"    {url.split('/')[2]}: {problem}; trying again in {wait} seconds", flush=True)
            sleep(wait)
    raise DownloadStopped(f"{url}\n  kept failing: {problem}")


def check(kind: str, name: str, data: bytes, day: date) -> None:
    """Read the download as the loader will. NSE can answer a request for a
    closed day with the previous day's file, so the date inside must match."""
    if data.lstrip()[:1] == b"<":
        raise NotAvailable("the site sent a web page instead of the file")
    try:
        parse_file(kind, find_in_download(kind, name, data, day), day, name)
    except WrongDate as error:
        raise NoFile(f"the site sent another day's file ({error})")


def download_day(folder: Path, day: date, pause: float, sleep=time.sleep) -> int:
    """Fetch the files that are not in the folder yet. Return how many were fetched."""
    have = locate(folder, day) if folder.is_dir() else {}
    fetched, problems = 0, {}
    for kind, url in sources(day).items():
        if kind in have:
            continue
        name = url.rpartition("/")[2]
        try:
            data = fetch(url, sleep)
            check(kind, name, data, day)
        except DownloadStopped:
            raise
        except LoadError as error:
            problems[kind] = error
        else:
            folder.mkdir(parents=True, exist_ok=True)
            part = folder / f"{name}.part"
            part.write_bytes(data)
            part.replace(folder / name)
            fetched += 1
        sleep(pause)
        # No prices anywhere means no trading, so skip the delivery files. NSE's
        # answer has to be a clear one: a web page could be a block.
        if (kind == "bse_prices" and kind in problems and not have
                and isinstance(problems.get("nse_prices"), NoFile)):
            raise NoData("no prices from either exchange")
    if problems:
        raise NotAvailable("\n    ".join(f"{k}: {e}" for k, e in problems.items()))
    return fetched
