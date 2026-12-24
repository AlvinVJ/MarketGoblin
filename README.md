# market-goblin

Loads NSE and BSE daily price and delivery files into a DuckDB database.
Reports come in later phases; see [docs/PLAN.md](docs/PLAN.md).

## Set up

Needs Python 3.11 or newer and an internet connection for the packages.

Linux or macOS:

    ./setup.sh
    . .venv/bin/activate

Windows PowerShell:

    .\setup.ps1
    .\.venv\Scripts\Activate.ps1

If PowerShell blocks the script, run
`Set-ExecutionPolicy -Scope Process Bypass` first.

The `.venv` folder is not in git. Run the setup script after cloning on any machine.

## Load a day

Put the downloads for a date in `data/raw/YYYY-MM-DD/`. Zips can stay zipped.

| File | From |
| --- | --- |
| `BhavCopy_NSE_CM_0_0_0_<yyyymmdd>_F_0000.csv.zip` | NSE |
| `MTO_<ddmmyyyy>.DAT` | NSE |
| `BhavCopy_BSE_CM_0_0_0_<yyyymmdd>_F_0000.CSV` | BSE |
| `SCBSEALL<ddmm>.zip` | BSE |

    python -m market_goblin load 2026-12-23
    python -m market_goblin status

Use `--from <folder>` to load from somewhere else. Loading a date again replaces it.

## What is stored

- `daily_prices`: every series and group, with delivery quantity attached
- `securities`: a view of each security with its first and last date
- `load_log`: row counts for every load

The database and downloads live in `data/`, which git ignores. Back them up separately.
