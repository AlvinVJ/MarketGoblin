"""Find a day's files in a folder, looking inside zips (and zips within zips)."""

import io
import re
import zipfile
from datetime import date
from pathlib import Path

from .errors import LoadError, WrongDate


def patterns(day: date) -> dict[str, str]:
    return {
        "nse_prices": rf"BhavCopy_NSE_CM_0_0_0_{day:%Y%m%d}_F_0000\.csv",
        "bse_prices": rf"BhavCopy_BSE_CM_0_0_0_{day:%Y%m%d}_F_0000\.csv",
        "nse_delivery": rf"MTO_{day:%d%m%Y}\.DAT",
        "bse_delivery": rf"SCBSEALL{day:%d%m}\.TXT",
    }


def _walk_zip(source, label: str, depth: int = 0):
    """Yield (file name, where it is, reader) for each file in a zip."""
    try:
        archive = zipfile.ZipFile(source)
    except zipfile.BadZipFile:
        raise LoadError(f"{label} is not a valid zip file; download it again")
    for member in archive.namelist():
        if member.endswith("/"):
            continue
        where = f"{label} > {member}"
        if member.lower().endswith(".zip") and depth < 2:
            yield from _walk_zip(io.BytesIO(archive.read(member)), where, depth + 1)
        else:
            yield Path(member).name, where, lambda a=archive, m=member: a.read(m)


def _walk(folder: Path):
    for path in sorted(folder.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix.lower() == ".zip":
            yield from _walk_zip(path, str(path))
        else:
            yield path.name, str(path), path.read_bytes


def _decode(data: bytes, where: str) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise LoadError(f"{where} is not readable text; download it again")


def find_in_download(kind: str, name: str, data: bytes, day: date) -> str:
    """Return the text of one downloaded file, unzipping it if needed."""
    if not name.lower().endswith(".zip"):
        return _decode(data, name)
    pattern = patterns(day)[kind]
    any_date = re.sub(r"\d{4,}(?=_F|\\)", r"\\d+", pattern, count=1)
    for member, where, read in _walk_zip(io.BytesIO(data), name):
        if re.fullmatch(pattern, member, re.IGNORECASE):
            return _decode(read(), where)
        if re.fullmatch(any_date, member, re.IGNORECASE):
            raise WrongDate(f"{name} contains {member}")
    raise LoadError(f"{name} does not contain the expected file")


def locate(folder: Path, day: date) -> dict[str, tuple[str, bytes]]:
    """Return {kind: (where it was found, contents)} for the files that are there."""
    found: dict[str, tuple[str, bytes]] = {}
    for name, where, read in _walk(folder):
        for kind, pattern in patterns(day).items():
            if not re.fullmatch(pattern, name, re.IGNORECASE):
                continue
            data = read()
            if kind in found and found[kind][1] != data:
                raise LoadError(
                    f"Two different copies of {name}:\n  {found[kind][0]}\n  {where}"
                )
            found[kind] = (where, data)
    return found


def find_files(folder: Path, day: date) -> dict[str, tuple[str, str]]:
    """Return {kind: (where it was found, text)} for all four files."""
    if not folder.is_dir():
        raise LoadError(f"Folder not found: {folder}")
    found = locate(folder, day)
    missing = [p.replace("\\", "") for k, p in patterns(day).items() if k not in found]
    if missing:
        raise LoadError(f"Missing in {folder}: {', '.join(missing)}")
    return {k: (where, _decode(data, where)) for k, (where, data) in found.items()}
