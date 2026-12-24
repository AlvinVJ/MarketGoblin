# Baseline formulas

What `main15.py` calculates today, exactly as coded, including the odd parts. This is the
fixed starting point for experiments: compare every variant with it, and do not edit a
formula here to match a new idea.

- Numbers in brackets are line numbers in `main15.py`.
- Where this file differs from `OLD_APP_NOTES.md`, this file is right. It was written from
  the code.
- `experiments/baseline.toml` holds the same formulas in a form the `compare` command can run.
  It gives the results in section 7.
- IDs such as **D3** or **R2** are for naming experiments, for example "D3 with a weighted
  average".

## 1. Inputs

| Name | Meaning |
| --- | --- |
| `volume` | Shares traded |
| `turnover` | Value traded, in rupees |
| `trades` | Number of trades. The code calls these "traders", but the files count transactions, not people |
| `delivery` | Shares delivered |
| `close`, `prev_close` | Closing price, and the exchange's previous close |

Prices and volumes are not adjusted for splits or bonuses.

### Rows kept when loading (190-207, 237-262)

| Exchange | Kept | Dropped |
| --- | --- | --- |
| NSE | Series `EQ` | ISINs starting `INF`; blank last price; blank previous close |
| BSE | Groups `A B X XT MS P T TS Z ZP` | ISINs starting `INF`; names ending `#`; blank or zero previous close |

### Stock groups (1697-1782)

| Group | Rule | Figures used |
| --- | --- | --- |
| Common | Same ISIN on NSE and BSE on the same day | NSE + BSE added together |
| NSE-only | ISIN never appears in the loaded BSE data | NSE |
| BSE-only | ISIN never appears in the loaded NSE data | BSE |

For common stocks, `close` and `prev_close` are the **NSE** prices, except in **M9**.
A stock listed on both but traded on only one that day has no row for that day.

## 2. Periods

| Name | Dates included | Trading days on 23 Dec 2026 |
| --- | --- | --- |
| 1 day | The report date | 1 |
| 1 week | After (date - 7 days), up to the report date | 5 |
| 1 month | After (date - 1 month), up to the report date | 21 |
| 3 months | After (date - 3 months), up to the report date | 62 |
| 13 months | After (date - 13 months), up to the report date | 269 |
| 50 days | After (date - 50 calendar days), up to the report date | 35 |
| 5 days | The latest 5 trading dates, including the report date | 5 |

- These are calendar periods, except "5 days".
- **Every average includes the report date itself**, except the one-month trades average in
  Trial.
- A period average covers only the days the stock has a row for.

## 3. Daily measures (379-395)

| ID | Measure | Formula |
| --- | --- | --- |
| D1 | Average price | `turnover / volume` |
| D2 | DT, delivery turnover (crore) | `delivery * D1 / 10^7` |
| D3 | D%, delivery percentage | `delivery / volume * 100` |
| D4 | TW, trade worth (rupees per trade) | `volume * D1 / trades`, the same as `turnover / trades` |
| D5 | TO, turnover (crore) | `volume * D1 / 10^7`, the same as `turnover / 10^7` |
| D6 | Quantity per trade | `volume / trades` |
| D7 | Gain % | `(close - prev_close) * 100 / prev_close` |

For common stocks, NSE and BSE totals are added **before** dividing.

## 4. Period averages (405-487)

| ID | Average | Formula |
| --- | --- | --- |
| A1 | DT, D%, TW and TO over a period | Work out the daily measure, then take the **simple average of the daily values** |

Each day counts equally, whatever its volume.

## 5. Main report columns (513-588)

| ID | Column | Formula |
| --- | --- | --- |
| M1 | 13 M AVG VOL | `13-month TO / close * 10^7` |
| M2 | PERCENT SPIKE | `1-day D% / 13-month D%`, cut to 2 decimals |
| M3 | VINOD 3M | `(1-day DT * 1-day TW) / (3-month DT * 3-month TW)`, cut to 2 decimals |
| M4 | VINOD 13M | `(1-day DT * 1-day TW) / (13-month DT * 13-month TW)`, cut to 2 decimals |
| M5 | VINOD TW | `((1-week TW + 1-month TW + 3-month TW) / 3) / 1-day TW` |
| M6 | V.PRICE | `close / average close of 4 other days` |
| M7 | DEL SPIKE COUNT | Days in the last 3 months with a stored spike above 1.1 |
| M8 | DT | `1-week DT / 3-month DT` |
| M9 | SMA 20:10 | `10-day average close / 20-day average close` |
| M10 | SHRINK VOLUME | `M1 / today's volume` |

Notes:

- **M5 runs the other way** from M3 and M4: a *low* value means today's trade worth is high.
- **M6** uses the 4 trading dates before the *newest date in the database*. For a report on
  the newest date, those are the previous 4 days. For an older date they are the wrong days.
- **M9** counts trading days and includes the report date. For common stocks each day's
  close is `(NSE close + BSE close) / 2`. The column name is the reverse of the calculation.
- **M10** is close to `13-month TO / today's TO`, because the price nearly cancels out.

The report also shows D1 to D7 and A1 for 1 day, 1 week, 1 month, 3 months and 13 months.

### How the spike count works (537-552, 589-596, 2593-2764)

- A stored spike is **M2** for one stock on one day.
- The first build covers the latest 90 trading dates and **cuts** to 2 decimals. Each daily
  report then adds its own spike, **rounded** to 2 decimals.
- The baseline here uses rounding for every day, because that is what a daily run stores.
- The count covers stored dates from (date - 3 months) onwards, including that first day.
- On the first run for a date, today's spike is not counted. On a rerun it is.
- There is no upper date limit, so a report on an old date also counts later days.

## 6. Reports

All limits are strict (`>` or `<`) unless shown as `>=`.

### R1. Main (337)
Common, NSE-only and BSE-only. No selection rule. A stock must have a row on the report date
and in every period, including the 4 days in **M6**.

### R2. Volume Spike (1921, rule at 2147)
Common only.

1. `(today's D6 + previous trading day's D6) / 2 >= 2 * 3-month average D6`
2. `Gain % > 0`

The stock must also have a row on each of the last 3 trading dates.

### R3. TradeWorth Movement (2937, rule at 3050)
Common and BSE-only.

1. `5-day DT > 1-month DT > 3-month DT`
2. `5-day TW > 1-month TW > 3-month TW`
3. `close > 1.05 * P` and `close < 1.10 * P`

`P` is the close on the oldest of the 5 dates, so this is the change over **4** trading days.
Sorted by `5-day TW / 1-month TW`, highest first. **Only the top 5 are kept.**

### R4. Shrink Volume (3453, rule at 3468)
Common only. Reads saved Main reports, not the raw data.

1. `DEL SPIKE COUNT > 15` (the comment in the code says 10)
2. `today's SHRINK VOLUME > 2.5 * its average over the previous 19 saved reports`
3. `today's SHRINK VOLUME` is the highest of those 19 and today

Days on which Main was not run are missing, so 19 reports can cover more than 19 trading days.

### R5. Trending (1187, rule at 1388)
Common and BSE-only. Not part of "all reports".

1. `VINOD 3M > 1.5` and `VINOD 13M > 1.5` on each of the last 3 trading dates, each with
   averages ending on its own date
2. `PERCENT SPIKE > 1.1`
3. `close > 50-day average close` (50 calendar days)

### R6. Trial (2171, rule at 2294)
Common, NSE-only and BSE-only. Not part of "all reports".

1. `5-day DT` above both `3-month DT` and `13-month DT`
2. `5-day D%` above both `3-month D%` and `13-month D%`
3. `5-day TW` above both `3-month TW` and `13-month TW`
4. `close > 1.05 * P` and `close < 1.10 * P`, with `P` as in R3
5. `today's trades > 1.1 * 1-month average trades`, where the average **leaves out today**

Sorted by today's DT, highest first.

### Cutting to 2 decimals moves the limits
M2, M3 and M4 are cut before they are compared, so 1.109 becomes 1.10 and fails `> 1.1`.
In effect:

| Rule as written | Real value needed |
| --- | --- |
| `PERCENT SPIKE > 1.1` | 1.11 or more |
| `VINOD > 1.5` | 1.51 or more |
| Stored spike `> 1.1`, added by a daily report | 1.105 or more |

## 7. Baseline results

From a rebuild of these rules in DuckDB on our stored data (`experiments/baseline.toml`).

### Checked against the real `main15.py`

Compared with the reports `main15.py` wrote for 23 December 2026:

| Report | Result |
| --- | --- |
| Main, 3,766 stocks | Every column matches except DEL SPIKE COUNT |
| Volume Spike, TradeWorth (common and BSE-only) | Same stocks |
| Shrink Volume | Same 91 stocks |

- DEL SPIKE COUNT is the same for 3,252 of 3,765 stocks, and within 1 for 99%. The old count
  comes from spikes saved on earlier days, so it depends on when those reports were run.
- The rebuild has 94 more stocks. They have no price on the 4 days before, so Main dropped them.
- One BSE-only row, `INE923R01019`, has its last columns shifted: known bug C2.

### Stocks selected

| Report | Group | 23 Dec 2026 | Average per day |
| --- | --- | --- | --- |
| R2 Volume Spike | Common | 38 | 24.5 |
| R3 TradeWorth, before the top 5 cut | Common | 22 | 22.5 |
| | BSE-only | 21 | 23.0 |
| R4 Shrink Volume | Common | 91 | 44.9 |
| R5 Trending | Common | 9 | 7.4 |
| | BSE-only | 5 | 7.7 |
| R6 Trial | Common | 10 | 6.7 |
| | NSE-only | 0 | 0.4 |
| | BSE-only | 3 | 6.3 |

Averages cover the 79 trading days from 31 August 2026, the first with a full 13 months of
data. R4 covers the 17 days from 1 December 2026, because its spike count needs 3 more months.

On 23 December there were 2,284 common, 109 NSE-only and 1,467 BSE-only stocks.

### Names on 23 December 2026

| Report | Stocks |
| --- | --- |
| R3, common, top 5 | SRTL, AMAGI, JPOLYINVST, KRSNAA, IIRM |
| R3, BSE-only, top 5 | DELTA, YASHRAJC, AUDROC, BERYLSE, AMITSEC |
| R5, common | CROMPTON, GLENMARK, MBLINFRA, MODIS, MSUMI, RUNWALENTR, SYSTMTXC, THELEELA, VARMORA |
| R5, BSE-only | ACIIN, GAMCO, JINDCAP, SAICOM, YAANENT |
| R6, common | BBL, LUMAXTECH, AMAGI, VADILALIND, KLBRENG-B, TEXINFRA, MKJEWELS, GODREJAGRO, LUMAXIND, RUSTOMJEE |
| R6, BSE-only | DIANATEA, SAICOM, MODIPON |

### Worked example: RELIANCE, 23 December 2026

| Measure | 1 day | 1 week | 1 month | 3 months | 13 months |
| --- | --- | --- | --- | --- | --- |
| DT (crore) | 442.96 | 743.84 | 1,114.67 | 1,238.19 | 1,154.55 |
| TW (rupees) | 57,365 | 76,350 | 87,529 | 78,352 | 76,306 |

| Column | Value | Column | Value |
| --- | --- | --- | --- |
| Close | 1,235.00 | PERCENT SPIKE | 0.97 |
| Total volume | 6,898,926 | VINOD 3M | 0.26 |
| Trades | 147,741 | VINOD 13M | 0.28 |
| Average price | 1,228.48 | VINOD TW | 1.408 |
| Quantity per trade | 46.70 | DEL SPIKE COUNT | 9 |
| D%, 1 day | 52.27 | DT | 0.601 |
| D%, 13 months | 53.73 | SMA 20:10 | 0.9619 |
| 13 M AVG VOL | 17,449,146 | SHRINK VOLUME | 2.529 |
