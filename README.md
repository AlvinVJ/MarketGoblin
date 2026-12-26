# market-goblin

Loads NSE and BSE daily price and delivery files into a DuckDB database
and writes daily reports from it.
How it works and how to change it is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
How it was built is in [docs/PLAN.md](docs/PLAN.md).
Data oddities and the choices behind the code are in [docs/QUIRKS.md](docs/QUIRKS.md).
Ideas not built yet are in [docs/TO-DO.md](docs/TO-DO.md).
The old app's formulas, kept as the baseline, are in [docs/FORMULAS.md](docs/FORMULAS.md).

## The easy way: double-click

| Computer | Open it with |
| --- | --- |
| Windows | Double-click `Start market-goblin.bat` |
| Linux | Run `./start.sh` once. After that it is in the applications menu |
| macOS | Run `./start.sh` in a terminal |

It opens a page in your browser with an **Update now** button, the reports for each day, and a stock
lookup. The first time, it sets itself up, which takes about a minute and needs the internet.

- Python 3.11 or newer must be installed. On Windows, the starter opens the download page if it is
  not.
- Windows may warn about a file from the internet. Choose **More info**, then **Run anyway**.
- Closing the tab does not stop an update. Press **Quit** when you are done. If you forget, it stops
  by itself about 30 minutes after the page is closed.
- Only this computer can open the page.
- **View advanced features** (top right) shows extra buttons. For now it has **Work out figures**,
  which runs `prepare`. Use it after changing a rule or getting a newer version. **Update now** does
  this too, but it also downloads. The page remembers the choice.

### Give it to someone else

Send them a zip of this folder **without** `.venv/`, `data/raw/`, `data/backups/`, `main15.py` and
`me.txt`. Keep `data/market_goblin.duckdb` and `data/corporate_actions/`, or their first update has
to download everything from the start, which takes a few hours. Quit the program before making the
zip. Each person then has their own copy and updates it themselves.

The rest of this page is for using it from a terminal.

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

## Every trading day

    python -m market_goblin daily

Run it in the evening. It downloads and loads what is missing, works out the figures, writes all
reports, and backs up. It is safe to run at any time and as often as you like:

- On a holiday, or before the files are out, it says there is nothing for today. BSE's delivery
  file can come as late as 8:30 pm.
- After missed days, it catches up and writes the reports for each of them (up to 10).
- If something fails, the summary at the end names the step. Fix it and run it again.

| Summary says | Meaning |
| --- | --- |
| `ok` | Done |
| `CHECK` | It carried on, but something needs a look |
| `FAILED` | That step did not finish |

Reports are in `data/reports/<date>/`, and a log of each day's runs is in `data/logs/`.

To run it by itself at 9:30 pm on weekdays (Linux), add this line with `crontab -e`, using your own
folder. The computer has to be on at that time.

    30 21 * * 1-5 cd /home/you/Projects/market-goblin && .venv/bin/python -m market_goblin daily

### Backups

Each run saves the loaded data to `data/backups/` and keeps the newest 3. That is the same disk as
the database, so set `backup_folder` in `settings.toml` to another disk or a synced folder.

To restore, copy a backup over `data/market_goblin.duckdb` and run
`python -m market_goblin prepare`.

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

## Run a report

    python -m market_goblin report volume_spike
    python -m market_goblin report volume_spike 2026-11-27
    python -m market_goblin report all

| Report | Shows |
| --- | --- |
| `main` | Every stock with all its measures, in the old app's columns |
| `volume_spike` | Average trade at least twice its normal size, and the price up |
| `tradeworth` | Delivery turnover and trade worth rising, price up 5 to 10%; top 5 |
| `shrink_volume` | Turnover suddenly low in a stock with frequent delivery spikes |

Writes a CSV for each group of stocks to `data/reports/<date>/`, named as in the old app, such as
`REPORT_2026-12-23_NSE_BSE_COMMON.csv`. Without a date it uses the
newest day. Running it again replaces the file.

### Add a report

Add one file to `reports/`, for example `reports/big_gain.toml`:

    title = "Big gain"
    file = "BigGain"                       # start of the file name; optional
    groups = ["common", "bse_only"]        # also nse_only
    rule = "gain > 10 and tov > 5"
    order = "gain desc"                    # optional
    top = 20                               # optional

    [columns]
    "Symbol" = "symbol"
    "Gain %" = "round(gain, 2)"

Rules and columns can use anything in `daily_metrics`. If one needs an average or earlier value
that is not there yet, such as `close_prev7`, run `prepare` once.

## Try a different formula

    python -m market_goblin compare weighted_delivery

Runs the baseline and an experiment on the same days, and shows which stocks each report
gains and loses. It covers the latest 20 trading days; use `--days 60` or
`--day 2026-12-01` to change that. Nothing is saved to the database.

An experiment is a small file in `experiments/` that holds only what differs from
`experiments/baseline.toml`:

    [averages]
    dpct = "100 * sum(delivery) / sum(volume)"

Leave `baseline.toml` alone: it matches [docs/FORMULAS.md](docs/FORMULAS.md).
`agreed.toml` holds the changes decided on so far, and takes its report rules from `reports/`.

## Download corporate actions

    python -m market_goblin actions

Fetches BSE's list for the whole period in one file, again on each run, and NSE's `PR` zip
for each loaded day that is not there yet. They go in `data/corporate_actions/`.

## Work out the daily figures

    python -m market_goblin prepare

Joins a stock's history when its ISIN changes, corrects prices for splits and bonuses, and
fills `daily_metrics` using the rules in `experiments/agreed.toml`. Takes about 25 seconds.
`load`, `history` and `actions` run it for you. Run it yourself after editing
`price_corrections.toml`. Anything it cannot work out is listed in
`data/corporate_actions/review.csv`.

## Look up a stock

    python -m market_goblin show INTERARCH
    python -m market_goblin show INTERARCH 2026-11-30

## What is stored

- `daily_prices`: every series and group, with delivery quantity attached, as published
- `prices`: the same, with ISINs joined and prices corrected for splits and bonuses
- `share_changes`: the splits and bonuses applied
- `daily_metrics`: one row per stock per day, with every measure and average the reports use
- `securities`: a view of each security with its first and last date
- `load_log`: row counts for every load

The database and downloads live in `data/`, which git ignores. `daily` backs up the loaded data, but
not the downloaded files.
