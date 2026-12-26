# How market-goblin works

This explains how the project is built, what each part does, how to use it, and how to change it.
The examples were run on real data. Sizes and counts are from 24 December 2026.

**Contents**

1. [What it does](#1-what-it-does)
2. [Folders](#2-folders)
3. [How data moves through it](#3-how-data-moves-through-it)
4. [Modules](#4-modules)
5. [Database](#5-database)
6. [Using it](#6-using-it)
7. [How the formulas work](#7-how-the-formulas-work)
8. [How to make changes](#8-how-to-make-changes)
9. [When something goes wrong](#9-when-something-goes-wrong)
10. [Tests](#10-tests)
11. [Known limits](#11-known-limits)
12. [Which document to read](#12-which-document-to-read)

## 1. What it does

Every trading day, market-goblin downloads the price and delivery files from NSE and BSE, stores
them in a database, works out figures for every stock, and writes four reports as CSV files.

One command does all of it:

    python -m market_goblin daily

People who do not use a terminal can double-click a starter and press **Update now** instead.

Three ideas explain most of the design:

- **Keep the raw data as published.** `daily_prices` holds what the exchanges said, uncorrected.
  Everything else is worked out from it and can be rebuilt.
- **Formulas are in text files, not in Python.** Averages, rules and report columns are SQL in
  `.toml` files. You can change a report without touching the code.
- **Stop rather than guess.** A file with a wrong date or a missing column is refused, and a day is
  loaded completely or not at all.

## 2. Folders

| Path | What it holds | In git |
| --- | --- | --- |
| `market_goblin/` | The program | Yes |
| `experiments/` | Formulas: the old ones, the agreed ones, and ones being tried | Yes |
| `reports/` | One file per report | Yes |
| `tests/` | Automatic checks | Yes |
| `docs/` | Documents | Yes |
| `settings.toml` | Paths, first date, pause between downloads, backups | Yes |
| `price_corrections.toml` | Splits and similar that you enter by hand | Yes |
| `start.sh`, `Start market-goblin.bat` | Double-click starters. They set up `.venv` if needed, then open the page | Yes |
| `setup.sh`, `setup.ps1` | Create `.venv`, install packages, run the tests | Yes |
| `data/` | Database, downloads, reports, logs, backups (1.4 GB) | No |
| `main15.py` | The old app, for reference | No |

Inside `data/`:

| Path | What it holds | If deleted |
| --- | --- | --- |
| `market_goblin.duckdb` | The database (620 MB) | Restore a backup, or run `history` |
| `raw/<date>/` | The four files for each day | Downloaded again when needed |
| `corporate_actions/` | BSE's list and NSE's `PR` zips | Run `actions` |
| `corporate_actions/review.csv` | Things to check by hand | Run `prepare` |
| `reports/<date>/` | The CSV reports | Run `report all <date>` |
| `logs/<date>.log` | What `daily` printed | Gone |
| `backups/` | Newest 3 copies of the loaded data (189 MB each) | Made by the next `daily` |

## 3. How data moves through it

    NSE and BSE websites
        |
        |  download.py         fetch the files, check each one, keep the good ones
        v
    data/raw/<date>/
        |
        |  files.py            find the files, also inside zips
        |  parsers.py          turn text into rows
        |  loader.py           attach delivery to prices, save the whole day at once
        v
    daily_prices  (as published)
        |
        |  prepare.py    <---  corporate actions (actions.py, action_files.py)
        |                <---  price_corrections.toml
        |                      join changed ISINs, correct for splits and bonuses
        v
    prices  (corrected)
        |
        |  metrics.py    <---  experiments/baseline.toml + agreed.toml
        |  formulas.py         work out every measure and average
        v
    daily_metrics  (one row per stock per day)
        |
        |  reports.py    <---  reports/*.toml
        v
    data/reports/<date>/*.csv

`daily` runs these as five steps:

| Step | What happens | If it fails |
| --- | --- | --- |
| Download and load prices | Gets every missing date up to today | Carries on with what is loaded |
| Download corporate actions | BSE's list, and NSE's `PR` zip for each new day | Carries on, marked `CHECK` |
| Work out the figures | Rebuilds `prices` and `daily_metrics` | Reports are skipped |
| Write the reports | All reports, for each new day (up to 10) | The backup still runs |
| Back up | Copies the loaded data, keeps the newest 3 | Reports are already written |

### The four files for each day

| File | Gives |
| --- | --- |
| NSE bhavcopy | Prices, volume, turnover and number of trades |
| NSE `MTO` | Delivery quantity, matched by symbol and series |
| BSE bhavcopy | The same as NSE's, in the same layout |
| BSE `SCBSEALL` | Delivery quantity, matched by scrip code |

## 4. Modules

All are in `market_goblin/`.

**Running things**

| Module | What it does |
| --- | --- |
| `cli.py` | Reads the command you type and calls the right module |
| `daily.py` | Runs the five steps, prints the summary, writes the log |
| `gui.py` | The small web server behind the page, and the jobs its buttons start |
| `gui.html` | The page itself: layout, styling and script in one file |
| `config.py` | Reads `settings.toml` |
| `errors.py` | `LoadError`: a problem with a clear message, shown as `Failed: ...` |

**Getting data in**

| Module | What it does |
| --- | --- |
| `download.py` | Web addresses, retries, and the check on each file before it is kept |
| `files.py` | File name patterns; finds files in a folder and inside zips |
| `parsers.py` | Reads each file layout. Columns are found by name, not position |
| `loader.py` | Joins delivery to prices and saves a day in one transaction |
| `history.py` | Loads a range of dates, remembers dates with no data, prints `status` |
| `actions.py` | Downloads corporate action files |

**Working things out**

| Module | What it does |
| --- | --- |
| `action_files.py` | Reads "BONUS 2:1" as "one share became 3" |
| `prepare.py` | Joins ISINs, applies splits and bonuses, writes `review.csv` |
| `formulas.py` | Turns the `.toml` formulas into one large SQL query |
| `metrics.py` | Fills `daily_metrics`; prints `show` |
| `reports.py` | Runs a report's rule and writes the CSV files |
| `compare.py` | Runs the baseline and an experiment, and shows the difference |

**Storage**

| Module | What it does |
| --- | --- |
| `schema.sql` | Defines the tables and views |
| `db.py` | Opens the database; inserts rows quickly |
| `backup.py` | Writes, checks and removes backups |

`formulas.py` is the hardest to read. You rarely need to change it, because the formulas are not in
it.

## 5. Database

It is one DuckDB file. The first three tables are loaded and are what the backups hold. The rest are
worked out by `prepare`.

| Table or view | One row is | Rows | Source |
| --- | --- | --- | --- |
| `daily_prices` | One security, exchange and day, as published | 2,866,382 | Loaded |
| `load_log` | One load of one exchange's day | 694 | Loaded |
| `no_data` | A date with no files, such as a Sunday | 165 | Loaded |
| `stocks` | An ISIN and the stock it belongs to, where it changed | 290 | `prepare` |
| `share_changes` | A split or bonus that was applied | 262 | `prepare` |
| `price_factors` | What to divide old prices by, and for which days | 262 | `prepare` |
| `price_steps` | A correction to the previous close on the day of a change | 371 | `prepare` |
| `daily_metrics` | One stock and day, with every measure | 1,401,060 | `prepare` |
| `prepared` | The last day `prepare` covered | 1 | `prepare` |
| `metrics_formulas` | The formulas `daily_metrics` was built with | 1 | `prepare` |
| `prices` | View: `daily_prices` with corrections applied | 2,866,382 | View |
| `securities` | View: each security's first and last date | 20,056 | View |

`prepared` and `metrics_formulas` are safety checks. If prices were loaded or formulas changed since
the last `prepare`, `report` refuses to run instead of giving old figures.

To look inside with your own SQL, from the project folder with `.venv` active:

    python -c "import duckdb; print(duckdb.connect('data/market_goblin.duckdb', read_only=True).sql(\"select day, close, dpct, tw from daily_metrics where symbol = 'RELIANCE' order by day desc limit 5\"))"

## 6. Using it

Activate the environment first: `source .venv/bin/activate.fish`. Dates are always `YYYY-MM-DD`.

| Command | Use it to |
| --- | --- |
| `gui` | Open the page with buttons |
| `daily` | Do everything, each evening |
| `report` | Write reports for any loaded day |
| `show` | See one stock's figures |
| `compare` | Try a different formula |
| `status` | See which dates are loaded or missing |
| `history` | Load a range of past dates |
| `load` | Load one day from files you downloaded yourself |
| `actions` | Download corporate actions |
| `prepare` | Work out the figures again |

Add `-h` after any command for its options.

### `gui`: the page with buttons

    python -m market_goblin gui

The starters run this for you. Each button starts the same command you would type:

| On the page | Runs |
| --- | --- |
| Update now | `daily` |
| Make reports | `report all <day>`, and `prepare` first if it is needed |
| Look up a stock | `show <symbol> <day>` |
| Work out figures (only with **View advanced features** on) | `prepare` |

- One job runs at a time. **Stop** is safe: a day is loaded completely or not at all.
- **View** shows a report on the page. Click a heading to sort. It shows up to 500 rows at once, and
  search covers all of them.
- A new file in `reports/` appears on the page by itself.
- The server listens only on this computer, at port 8756. Each request needs a key that only the
  page has, so other websites cannot use it.

### `daily`: the evening run

    python -m market_goblin daily

Run it after about 8:30 pm, when BSE's delivery file is normally out. It is safe to run again. If you
miss some days, the next run catches up.

The summary has one line per step: `ok`, `CHECK` (it carried on, but look at it) or `FAILED`.

### `report`: write reports

    python -m market_goblin report all
    python -m market_goblin report all 2026-12-23
    python -m market_goblin report volume_spike 2026-12-23

| Report | File starts with | Shows |
| --- | --- | --- |
| `main` | `REPORT` | Every stock, with all its measures |
| `volume_spike` | `VolumeSpike` | Average trade at least twice its normal size, and the price up |
| `tradeworth` | `TradeWorthMovement` | Delivery and trade size rising, price up 5 to 10%; top 5 |
| `shrink_volume` | `Shrink_volume` | Volume suddenly low in a stock with many delivery spikes |
| `shrink_then_surge` | `ShrinkThenSurge` | A stock that hit a shrink-volume high, then within 10 sessions shows rising price, delivery and trade size |

File names end with the group: `NSE_BSE_COMMON` (listed on both), `NSE_ONLY` or `BSE_ONLY`.

A report for a past day uses only data up to that day.

### `show`: look up a stock

    python -m market_goblin show RELIANCE
    python -m market_goblin show RELIANCE 2026-11-27

It also says if the stock is restricted, or if reports are skipping it and why.

### `compare`: try a formula

    python -m market_goblin compare weighted_delivery
    python -m market_goblin compare weighted_delivery --days 60
    python -m market_goblin compare weighted_delivery --day 2026-12-01

It shows how many stocks each report gains and loses against the old app's formulas. It saves
nothing. See [Add an experiment](#add-an-experiment).

### `status` and `history`: past dates

    python -m market_goblin status
    python -m market_goblin status --all
    python -m market_goblin history 2026-12-14 2026-12-18
    python -m market_goblin history --retry

`history` skips dates that are already loaded, so you can stop it with Ctrl+C and run it again.
`--retry` also asks again for dates marked `no data`.

### `load`: a day by hand

If a download keeps failing, get the four files in your browser, put them in `data/raw/<date>/`, and
run:

    python -m market_goblin load 2026-12-23

Zips can stay zipped. Loading a day again replaces it.

### `actions` and `prepare`

    python -m market_goblin actions
    python -m market_goblin prepare

`daily`, `history` and `load` run `prepare` for you. Run it yourself after changing `agreed.toml` or
`price_corrections.toml`. It takes about 25 seconds.

### The review list

`data/corporate_actions/review.csv` lists price changes the program could not fully explain. You do
not have to clear it. Look at stocks you care about.

| Issue | Meaning |
| --- | --- |
| no ratio in the files | Something happened, such as a rights issue, but the files give no ratio |
| not applied: the price did not move to match | A split was announced, but the price did not change |
| applied, but the price moved by a different amount | Corrected; check the ratio |
| NSE and BSE disagree | The ratio closer to the price move was used |
| price jump with no corporate action | A large jump with no reason in the files |

The last column is the previous close divided by that day's opening price. About 2 suggests that one
share became two.

### Backups

`daily` saves a copy to `data/backups/`. To restore one:

    cp data/backups/market_goblin_2026-12-24.duckdb data/market_goblin.duckdb
    python -m market_goblin prepare

The backups are on the same disk as the database. Set `backup_folder` in `settings.toml` to another
disk to be safe if the disk fails.

### Settings

| Setting in `settings.toml` | Meaning |
| --- | --- |
| `database`, `raw_folder` | Where data is kept. Reports and logs go beside the database |
| `history_start` | First date to load. Make it earlier and run `history` for more |
| `pause_seconds` | Wait between downloads. Lower it and an exchange may block you |
| `backup_folder`, `backups_to_keep` | Where backups go, and how many |

## 7. How the formulas work

### Three layers

| File | Holds | Change it? |
| --- | --- | --- |
| `experiments/baseline.toml` | The old app's formulas | No. Everything is compared with it |
| `experiments/agreed.toml` | Only what the new app does differently | Yes, once you have decided |
| `reports/*.toml` | Each report's rule and columns | Yes |

The daily reports use baseline, then `agreed.toml` on top, then `reports/`. Any other file in
`experiments/` is laid on top of the **baseline only**. It does not include `agreed.toml`.

### Sections

They are worked out in this order. Each can use the ones before it.

| Section | Holds | Example |
| --- | --- | --- |
| `[data]` | Which prices, series and groups to use | `prices = "adjusted"` |
| `[periods]` | Names for lengths of time | `3m = "3 months"` |
| `[daily]` | A measure from one day | `tw = "turnover / trades"` |
| `[averages]` | How a measure is averaged | `tw = "avg(tw)"` |
| `[columns]` | A figure that uses averages | `dt_ratio = "dt_1w / dt_3m"` |
| `[history]` | A calculation over past columns: `[formula, period]` | `shrink_max = ["max(shrink)", "shrinks"]` |
| `[watch.<name>]` | A named watchlist: trigger, watch window, rule (`agreed.toml` only; see [REPORTS.md](REPORTS.md)) | `watch_window = "10 sessions"` |
| `[every_report]` | A condition added to every rule | `rule = "tov_1m >= 0.25"` |
| `[reports.<name>]` | A report's groups, rule, order and top | See `baseline.toml` |

### Names you can use

| Name | Meaning |
| --- | --- |
| `close`, `prev_close`, `volume`, `turnover`, `trades`, `delivery` | The day's figures |
| `dt` | Delivery turnover, crore |
| `dpct` | Delivery % |
| `tw` | Rupees per trade |
| `tov` | Turnover, crore |
| `qty` | Shares per trade |
| `gain` | Price change, % |
| `spike` | Delivery % divided by its 13-month average |
| `spike_count` | Days in the last 3 months with a delivery spike |
| `restricted` | True on a day when every trade had to be delivered |

There are two patterns, and the program works out whatever you name:

| Pattern | Example | Meaning |
| --- | --- | --- |
| `<measure>_<period>` | `tw_3m` | 3-month average of `tw` |
| `<name>_prev<n>` | `close_prev4` | The value 4 trading days earlier |

### Writing a period

    "<number> days | months | sessions"

A session is a trading day. Add `before today` to leave the report date out, or
`including first day` to keep the day exactly that long ago.

| Text | Covers |
| --- | --- |
| `"3 months"` | The last 3 months, with today |
| `"20 sessions"` | The last 20 trading days, with today |
| `"4 sessions before today"` | The 4 trading days before today |

Averages can use `avg`, `sum`, `count`, `min`, `max`, `median`, `mad`, `mode`, `stddev` and
`quantile_cont`.

## 8. How to make changes

### Do I need to run `prepare`?

| You changed | Run `prepare`? |
| --- | --- |
| A report's rule, order, columns or `top` | No |
| ...and it uses a new average or `_prev` value | Yes |
| `[every_report]` in `agreed.toml` | No, unless it uses a new average |
| Anything else in `agreed.toml` | Yes |
| `price_corrections.toml` | Yes |
| A new experiment for `compare` | No |

`daily` always runs it. If you forget, `report` normally tells you. The exception is
`price_corrections.toml`: nothing warns you, and the old figures stay until the next `prepare`.

### Add an experiment

An experiment answers "what if the formula were different?" without changing your reports.

1. Create `experiments/min_turnover.toml` with only what differs:

        # Leave out stocks that trade under Rs 25 lakh a day on average.
        [every_report]
        rule = "tov_1m >= 0.25"

2. Run it:

        python -m market_goblin compare min_turnover

3. Read the result:

        Stocks per day           baseline     new   added  dropped
        shrink_volume, Common        43.2    25.2     0.0     18.1
        volume_spike, Common         33.1    23.4     0.0      9.8

    On an average day, Volume Spike went from 33.1 stocks to 23.4. It lost 9.8 and gained none.
    Below the table are the names that changed on the last day. Look some up with `show` to judge
    whether the change is an improvement.

More examples.

A new period and a different spike limit:

    [periods]
    6m = "6 months"

    [history]
    spike_count = ["count(*) filter (where round(dpct / dpct_6m, 2) > 1.2)", "spikes"]

A new daily measure, its average, and a report that uses it:

    [daily]
    swing = "abs(gain)"

    [averages]
    swing = "avg(swing)"

    [reports.big_swing]
    title = "Big swing"
    groups = ["common"]
    rule = "swing > 5 * swing_3m"

`compare` tells you which stocks are picked, not whether they did well afterwards.

### Adopt an experiment

1. Copy its lines into `experiments/agreed.toml`. If a name is already there, combine the two. For
   example, `agreed.toml` already has an `[every_report]` rule, so the new one becomes:

        rule = "(recent_restricted = 0 or recent_restricted = recent_days) and tov_1m >= 0.25"

    If the experiment changed a report's rule, change `reports/<name>.toml` instead.
2. Run `python -m market_goblin prepare`, then `python -m market_goblin report all`.
3. Write the decision and the reason in `docs/QUIRKS.md`.
4. Run `python -m pytest`, then commit.

Main ignores `[every_report]`, because it has `list_all = true`.

### Change a report

Edit its file in `reports/`. To make Volume Spike stricter, change `2 * tw_3m` to `3 * tw_3m`. To
add a column, add a line under `[columns]`; columns appear in the order written:

    "Delivery %" = "round(dpct, 2)"

Some tests check the reports as shipped. If you change a rule on purpose, change the test too.

### Add a report

Create `reports/breakout.toml`:

    title = "Breakout"
    file = "Breakout"               # start of the file name; optional
    groups = ["common"]             # also "nse_only", "bse_only"
    rule = "close > 1.1 * close_prev7 and dt > 2 * dt_3m and tov > 5"
    order = "dt / dt_3m desc"       # optional
    top = 20                        # optional; needs order

    [columns]
    "Date" = "day"
    "Symbol" = "symbol"
    "Close" = "round(published_close, 2)"
    "Change %, 7 days" = "round((close / close_prev7 - 1) * 100, 2)"
    "Delivery, times normal" = "round(dt / dt_3m, 2)"

Then:

    python -m market_goblin prepare            # because close_prev7 is new
    python -m market_goblin report breakout

`daily` and `report all` include it from now on. To remove a report, delete its file.

- Show `published_close`, but use `close` in rules. `close` is corrected for later splits, so it can
  differ from the price on the day.
- To test a rule before making it a report, put it in an experiment as `[reports.breakout]`.

### Add a figure for every report to use

Put it in `experiments/agreed.toml` and run `prepare`:

    [columns]
    dpct_change = "dpct - dpct_13m"

It becomes a column in `daily_metrics`. Use `[daily]` for a figure from one day, `[columns]` for one
that uses averages, and `[history]` for one that looks back over past columns.

### Change which stocks are left out

All of these are in `experiments/agreed.toml`:

| To change | Edit |
| --- | --- |
| Which series count as restricted | `nse_restricted`, `bse_restricted` |
| Which NSE series are used at all | `nse_series` |
| How long a stock is skipped after changing series | `recent` under `[periods]` |

Which BSE groups are used is `bse_groups`, set in `baseline.toml`. To change it, add your own
`bse_groups` line under `[data]` in `agreed.toml`.

### Correct a split by hand

Add to `price_corrections.toml`, then run `prepare`:

    [[correction]]
    listing = "NSE:SYMBOL"      # or "BSE:500325"
    ex_date = 2026-05-27
    shares = 5                  # one old share became 5
    note = "Company notice, 20 May"

Use `0.1` when 10 shares became 1, and `1` to ignore an action. Your entry replaces what the files
say.

### Store another column from the exchange files

1. `parsers.py`: add it to `BHAV_COLUMNS`, with the exchange's column name.
2. `db.py`: add it at the **end** of `PRICE_COLUMNS`.
3. `schema.sql`: add it at the **end** of `daily_prices`.
4. `tests/test_compare.py`, `test_metrics.py` and `test_prepare.py`: add one value to each
   `insert into daily_prices`.
5. To use it in formulas, also add it to the `prices` view in `schema.sql`, and pass it through
   `build` and the `_stocks_...` functions in `formulas.py`.
6. Rename the database file and run `history` to load every day again. The price files are read from
   `data/raw/`, but dates with no data are asked for again, so it needs the internet. Delete the
   renamed file once you are happy. Older backups will not have the new column.

### Change something about the downloads

| What changed | Edit |
| --- | --- |
| An exchange moved a file | `sources()` in `download.py`; `actions.py` for corporate actions |
| A file has a new name | `patterns()` in `files.py` |
| A column was renamed | `BHAV_COLUMNS` in `parsers.py` |
| A corporate action is worded in a new way | `share_change()` in `action_files.py` |

### Add a command

In `main()` in `cli.py`, add a `commands.add_parser(...)` line and an `if args.command == ...` block.
Put the work in its own module. Raise `LoadError("clear message")` for problems the user can fix.

## 9. When something goes wrong

| Message | What to do |
| --- | --- |
| `Today's files are not all there` | A holiday, or too early. Run it again later |
| `stopped at <date>` | The exchange or your connection is failing. Wait, then run it again |
| `no data for 7 dates in a row` | The web addresses may have changed. See the table above |
| `missing columns ...` | The exchange changed its layout. Fix `parsers.py` |
| `Cannot open the database; is another program using it?` | Close the other program or command |
| `The formulas have changed since the last prepare` | Run `prepare` |
| `Prices have been loaded since the last prepare` | Run `prepare` |
| `Referenced column "..." not found` | A misspelt name, or a new average: run `prepare` |
| `there is no section [...] in the baseline` | A misspelt section in an experiment |
| `<name>.toml changes nothing` | The experiment is the same as the baseline |

Built-in protection:

- A download is checked, including the date inside it, before it is kept.
- A day is loaded in one transaction. If anything fails, the old data stays.
- Report files are replaced only after every report has been worked out.
- A backup is checked before older ones are removed.

## 10. Tests

    python -m pytest
    python -m pytest tests/test_reports.py

There are 121. They use small made-up files and a temporary database, so they need no internet and
never touch your data.

| File | Checks |
| --- | --- |
| `test_read.py` | Reading the four files |
| `test_database.py` | Loading and replacing a day |
| `test_history.py` | Date ranges, failures and `no data` |
| `test_actions.py` | Downloading and reading corporate actions |
| `test_prepare.py` | Joined ISINs, splits, corrections |
| `test_metrics.py` | Figures, groups and restricted stocks |
| `test_compare.py` | Experiments and periods |
| `test_reports.py` | Report rules, columns and files |
| `test_daily.py` | The five steps, logs and backups |
| `test_watch.py` | Watchlists: triggers, replacement, window end, flagged once, several lists, bad settings |
| `test_gui.py` | The page: running, stopping, prepare, opening reports, and who may use it |

`sample.py` makes the test files. Run the tests before each commit.

## 11. Known limits

- **`compare` always uses the old formulas as its starting point.** It cannot yet compare an idea
  with the agreed rules, so results include the difference between old and new.
- **Very small stocks are included.** There is no minimum turnover, so some picks trade only a few
  lakh rupees a day.
- **"Traders" in the Main report means trades.** The exchanges do not publish a count of people.
- **Rights issues and demergers are not corrected** unless you enter them by hand.
- **`actions -h` says the end date defaults to yesterday.** It is really today.
- **Only one command can use the database at a time.**
- **Reports show what changed. They do not predict prices**, and nothing yet measures how past picks
  did.

Ideas for these and more are in [TO-DO.md](TO-DO.md).

## 12. Which document to read

| Question | Document |
| --- | --- |
| How do I set it up and use it? | [README](../README.md) |
| How is it built, and how do I change it? | This one |
| Why does it do it this way? | [QUIRKS.md](QUIRKS.md) |
| What does each report show? Which columns? | [REPORTS.md](REPORTS.md) |
| What were the old app's formulas? | [FORMULAS.md](FORMULAS.md) |
| What did the old app do? | [OLD_APP_NOTES.md](OLD_APP_NOTES.md) |
| What has been built? | [PLAN.md](PLAN.md) |
| What could come next? | [TO-DO.md](TO-DO.md) |
