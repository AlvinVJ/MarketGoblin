> Notes on the old app, written before the decision to rebuild from scratch.
> Formulas and report rules still apply; status and migration steps do not.

# Project context: Indian stock market report app

Written 24 December 2026. Covers what is known from `main15.py`, the sample files dated 23 December 2026 and the discussion so far.

## 1. Background and goals

- A data analytics project built in first year of college. It works and needs improving.
- It loads NSE and BSE bhavcopy and delivery data into MySQL and writes CSV reports.
- Goals: add new report types without changing core code, and process data more efficiently.
- Requested way of working: explain the data flow, list problems by severity with line numbers, propose a structure and a step-by-step migration that keeps the app working, **change no code until the plan is approved**, and record current outputs for comparison.
- Credentials in the code are dummy values.

## 2. Status

| Item | State |
| --- | --- |
| Review and migration plan | Written: https://claude.ai/artifact/KBKJAx7N2NsciYCZbzQxqs |
| Approval of the plan | Not given yet |
| `main15.py` | Unchanged |
| `snapshot.py` (records and compares outputs) | Written, tried only with a stand-in program |
| Baseline of current outputs | Not recorded; needs the user's database |
| New design | Discussed, not started |

## 3. The current app

One script of about 3,500 lines: Python, `mysql.connector`, `requests`, `tkinter` file picker, `multiprocessing`, text menu.

### Data flow

1. Menu 9 or 10 downloads files into `RawData/`. Zipped files are not unzipped.
2. `MakeCsvFile` (221-335) picks columns by position and writes an intermediate CSV.
3. `InsertToTable` (143-219) filters rows and inserts them with one large `INSERT`.
4. Views join price with delivery and split stocks into common, NSE-only and BSE-only (1657-1786).
5. Report functions build temporary tables, calculate more columns in Python and write CSVs into a folder named after the date.

### Tables

- Raw: `NSE_BHAV`, `BSE_BHAV`, `NSE_DELI`, `BSE_DELI`, `FUNDAMENTALS` (manual share counts and sector).
- Views: `NSE_BDC`, `BSE_BDC`, `NSE_BSE_COMMON` (joined on date and ISIN), `NSE_ONLY`, `BSE_ONLY`.
- Spike history: `NBC_PREV`, `NO_PREV`, `BO_PREV`, first built by menu 11 then 3.
- Saved output: `NSE_BSE_COMMON_REPORTS`.
- No primary keys, unique keys or indexes.

### Load filters

- NSE: series `EQ` only.
- BSE: groups A, B, X, XT, MS, P, T, TS, Z, ZP. Names ending `#` are skipped.
- ISINs starting `INF` are dropped from bhavcopy.
- Rows with a blank or zero previous close are dropped.

### Formulas

For common stocks, NSE and BSE quantities are added together.

| Measure | Definition |
| --- | --- |
| Average price | Turnover / volume |
| DT (delivery turnover, crore) | Delivery qty x average price / 10^7 |
| D% | Delivery qty / volume x 100 |
| TW (trade worth) | Volume x average price / trades |
| TO (turnover, crore) | Volume x average price / 10^7 |
| Qty per trader | Volume / trades |
| Percent spike | 1-day D% / 13-month average D%, truncated to 2 places |
| VINOD 3M, 13M | (1-day DT x 1-day TW) / (period DT x period TW) |
| VINOD TW | Mean of 1-week, 1-month, 3-month TW / 1-day TW |
| V.PRICE column | Close / average close of 4 recent days |
| DEL SPIKE COUNT | Days in the last 3 months with spike above 1.1 |
| DT column | 1-week DT / 3-month DT |
| SMA 20:10 | Actually SMA10 / SMA20 |
| 13M AVG VOL | 13-month average TO / close x 10^7 |
| SHRINK VOLUME | 13M AVG VOL / today's volume |

### Reports

| Report | Function (line) | Selection |
| --- | --- | --- |
| Main | `report` (337) | All stocks that join across every period; common, NSE-only, BSE-only |
| Volume spike | `trending_VolumePerTrader` (1921) | 2-day average qty per trader at least 2x the 3-month average, and price up |
| TradeWorth movement | `TradeWorthMovement` (2937) | DT and TW: 5-day > 1-month > 3-month; close up 5-10% over 5 trading dates; top 5 |
| Shrink volume | `shrink_trade` (3453) | Spike count above 15; shrink volume is the 20-day high and over 2.5x the earlier average |
| Trending | `trending` (1187) | 3M and 13M ratios above 1.5 for 3 days, spike above 1.1, close above 50-day average |
| Trial | `trial` (2171) | 5-day DT, D%, TW above 3M and 13M; close up 5-10%; traders over 1.1x the 1-month average |

"All reports" (menu 8) runs the first four. Trending and Trial are run separately; whether they are still used is not known.

## 4. Known problems

From reading the code. Report queries have not been run against a database.

### Critical

| # | Lines | Problem |
| --- | --- | --- |
| C1 | 2882, 2923 | Last batch of BSE-only and NSE-only history goes into `NBC_PREV` |
| C2 | 814-818, 1047-1050 | Missing `row.append(0)` shifts CSV columns when there is no spike history |
| C3 | 493-508, 729, 963 | `V.PRICE` uses the latest dates, not dates before the report date |
| C4 | 538-549, 774-785, 1008-1019 | Spike count has no upper date limit and depends on whether it is a rerun |
| C5 | 1590-1665 | No unique keys, so reloading duplicates rows |
| C6 | 3274-3329 | "Already loaded" check looks only at `BSE_DELI` dates |
| C7 | 594, 2823, 2864, 2905 | Spike stored as `DECIMAL(3,2)`, maximum 9.99 |
| C8 | 3227-3233 | Saved report rows are deleted and committed before the new insert |

### High

- Fresh install fails: `create_tables` makes `*_PREV_DATA` tables, reports read `*_PREV`.
- Short history crashes (348, 356, 3467).
- Menu 11 then 1 fails: missing filename argument (3420).
- Any unhandled error exits the menu loop (3249, 3448).
- Errors are printed vaguely or swallowed.
- Columns are read by position (236-311).

### Other

- The "50SMA" covers 50 calendar days, not trading days.
- `ONLY_FULL_GROUP_BY` is disabled server-wide (21).
- SQL is built from strings; the delete-by-date input can empty tables (1907-1910).
- `root` user, password in code and printed (11, 17, 3436).
- Same view rescanned for each period and market; row-by-row commits (593-596); linear search of history (578).
- Each report is duplicated per market; parsing, SQL, maths and menu are mixed together.

## 5. Findings from the 23 December 2026 files

The app's own conversion and load-filter functions were run on the files with the database replaced by a stub.

| File | Rows | Kept |
| --- | --- | --- |
| NSE UDiFF bhavcopy | 3,765 | 2,451 |
| BSE UDiFF bhavcopy | 5,011 | 3,884 |
| NSE delivery (`MTO`) | 3,566 | 2,817 |
| BSE delivery (`SCBSEALL`) | 5,011 | 5,011 |

The next figures apply the view rules to this one day, outside MySQL:

- 2,284 common, 167 NSE-only, 1,600 BSE-only.
- Every kept stock has delivery data, and traded volumes match.
- **Misclassification:** 168 "BSE-only" stocks are listed on NSE (139 in `BE`, 26 in `BZ`, 3 in `E1`). With history, a stock that was ever `EQ` is excluded from BSE-only and also missing from common, so it appears in none of the three.
- **Likely corporate action:** `BOSCHLTD` previous close 54,735 (NSE) against close 3,270, about -94% on both exchanges. Not yet confirmed in the `bc` file.
- The BSE "name" column stored by the app is the ticker (`TckrSymb`); the company name is in `FinInstrmNm`.

### File layouts

- **UDiFF bhavcopy** (both exchanges): `TradDt`, `ISIN`, `FinInstrmId` (BSE scrip code), `TckrSymb`, `SctySrs`, `FinInstrmNm`, `OpnPric`, `HghPric`, `LwPric`, `ClsPric`, `LastPric`, `PrvsClsgPric`, `TtlTradgVol`, `TtlTrfVal`, `TtlNbOfTxsExctd`.
- **NSE `MTO_DDMMYYYY.DAT`:** data rows start with `20`: serial, symbol, series, traded qty, deliverable qty, delivery %. The date is in the third line.
- **BSE `SCBSEALLDDMM.TXT`:** pipe separated: date (DDMMYYYY), scrip code, delivery qty, delivery value, day's volume, day's turnover, delivery %.

## 6. Proposed design (not yet approved)

Data moves one way: download, parse and check, store, calculate, report.

```text
stockapp/
  download/      fetch and unzip, keep originals
  parsers/       one per file type, read columns by name
  db/            table definitions and loader
  metrics/       daily_metrics.sql
  reports/       one .toml + .sql per report
  runner.py
  cli.py
tests/
```

Tables: `securities`, `daily_prices`, `daily_metrics`, `corporate_actions`, `load_log`.

- **Keep:** formulas, report ideas, data sources, ISIN matching, filtering rules (as settings), CSV output.
- **Remove:** per-market copies, intermediate CSVs, file pickers, spike history tables, views, repeated temporary tables, multiprocessing.
- **Change:** classify a stock's listing first, then filter by series.

**Database is undecided.** The plan document assumes MySQL 8. For a from-scratch build, DuckDB was suggested, unless several people or a web app need to write to the data.

**Migration order:** baseline, move settings out and parameterise queries, add keys and indexes, separate loading, fix bugs one at a time, add `daily_metrics`, build the runner with Volume Spike first, move other reports, remove old code.

## 7. Extra exchange data worth using

| NSE file | Use |
| --- | --- |
| `bc` file in `PR.zip` | Corporate actions; ratio must be read from the purpose text |
| `mcap` file in `PR.zip` | Issue size and market cap; could replace manual share counts |
| `sec_bhavdata_full` | Prices and delivery together; has no ISIN, so keep UDiFF |
| `CM_52_wk_High_low` | Adjusted 52-week high and low |
| `REG1_IND` | Surveillance flags |
| `ind_close_all` | Index comparison |
| Bulk and block deals | Explaining delivery spikes |

- Previous close is reported to be unadjusted on ex-dates.
- Reported change from 3 August 2026: NSE close for stocks with derivatives comes from a closing auction. Averages spanning that date mix two methods.
- BSE corporate actions: https://www.bseindia.com/corporates/corporates_act. Other BSE files have not been studied closely.

## 8. Open items

- Approve or change the plan.
- Choose the database.
- Record the baseline with `snapshot.py`, restoring the database backup before each run.
- Attach NSE `PR.zip` for 23 December to check Bosch and the `bc` and `mcap` columns.
- Confirm whether Trending and Trial are still needed.
- Add the findings in sections 5 and 7 to the plan document.
