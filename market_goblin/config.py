import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_settings(path: Path = ROOT / "settings.toml") -> dict[str, Path]:
    with path.open("rb") as handle:
        values = tomllib.load(handle)
    return {key: path.parent / values[key] for key in ("database", "raw_folder")}
