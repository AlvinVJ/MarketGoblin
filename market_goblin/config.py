import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_settings(path: Path = ROOT / "settings.toml") -> dict:
    with path.open("rb") as handle:
        values = tomllib.load(handle)
    for key in ("database", "raw_folder"):
        values[key] = path.parent / values[key]
    return values
