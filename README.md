# market-goblin

Loads NSE and BSE daily price and delivery files into a DuckDB database.
Reports come in later phases; see [docs/PLAN.md](docs/PLAN.md).
Data oddities and the choices behind the code are in [docs/QUIRKS.md](docs/QUIRKS.md).

## Set up

Needs Python 3.11 or newer and an internet connection for the packages.

Linux or macOS:

    ./setup.sh
    . .venv/bin/activate              # bash or zsh
    source .venv/bin/activate.fish    # fish

Windows PowerShell:

    .\setup.ps1
    .\.venv\Scripts\Activate.ps1

If PowerShell blocks the script, run
`Set-ExecutionPolicy -Scope Process Bypass` first.

The `.venv` folder is not in git. Run the setup script after cloning on any machine.

## Load history

    python -m market_goblin history 2026-12-14 2026-12-18
    python -m market_goblin history

Downloads and loads every date in the range that is not loaded yet. Without
dates it runs from `history_start` in `settings.toml` to yesterday. Stop it with
Ctrl+C at any time; the same command carries on from there.

    python -m market_goblin status          # totals and gaps
    python -m market_goblin status --all    # every date: loaded, no data or missing

- Every file is checked, including the date inside it, before it is kept.
- If an exchange blocks the download, wait and run it again, or raise `pause_seconds`.
- If a file cannot be downloaded, put it in that date's folder by hand (see below)
  and run `history` again. Files already in the folder are not downloaded.
- There is no holiday list. Every date is asked for, weekends included, and one that
  neither exchange has prices for is marked `no data`. It is asked for again only if it
  was checked within a week of the date, or if you add `--retry`.

## Load a day by hand

Put the downloads for a date in `data/raw/YYYY-MM-DD/`. Zips can stay zipped.

| File | From |
| --- | --- |
| `BhavCopy_NSE_CM_0_0_0_<yyyymmdd>_F_0000.csv.zip` | NSE |
| `MTO_<ddmmyyyy>.DAT` | NSE |
| `BhavCopy_BSE_CM_0_0_0_<yyyymmdd>_F_0000.CSV` | BSE |
| `SCBSEALL<ddmm>.zip` | BSE |

    python -m market_goblin load 2026-12-23

Use `--from <folder>` to load from somewhere else. Loading a date again replaces it.

## What is stored

- `daily_prices`: every series and group, with delivery quantity attached
- `securities`: a view of each security with its first and last date
- `load_log`: row counts for every load

The database and downloads live in `data/`, which git ignores. Back them up separately.
