# Quirks and decisions

Odd things about the exchange data, and what we chose to do about them.
Add an entry whenever a choice would surprise someone reading the code or a report.

**Status:** *Built* is in the code. *Agreed* is decided but not built yet.
*Proposed* still needs a decision.

Counts are from the data for 1 August 2025 to 23 December 2026.

## Delivery

### Restricted stocks count as 100% delivery, and never as a spike
*Agreed, for Phase 3*

**Quirk:** Some stocks are trade-to-trade: same-day buying and selling is not allowed, so
every traded share is delivered. NSE leaves them out of its delivery file, so
`delivery_qty` is blank. BSE publishes them at 100%.

| Exchange | Restricted series or groups |
| --- | --- |
| NSE | `BE`, `BZ` |
| BSE | `T`, `TS`, `XT`, `MT`, `Z`, `ZP`, `P`, `R` |

The BSE list comes from the data: every row in these groups has exactly 100% delivery.

**Decision:**

1. A day is restricted if the stock is in one of these on either exchange.
2. Fill NSE's blank with 100% in the calculations. `daily_prices` keeps the blank.
3. Leave restricted days out of spike counts and out of the 13-month average delivery %.
4. Keep the series list in a settings file.

**Why:** A spike is a day with delivery % above 1.1 times its 13-month average. A stock with
40% delivery that moves from `EQ` to `BE` would show 100 / 40 = 2.5, though only the trading
rule changed. Counting those days in the average would also raise it and hide real spikes
after the stock returns to `EQ`. On NSE, 639 stocks made this move at least once.

**Effect:** A stock that is always restricted never shows a spike.

### Other blank delivery quantities stay blank
*Built*

About 750 other rows have no delivery figure, mostly NSE series `BL`. We do not guess a value.

## Downloads

### There is no holiday list
*Built*

**Decision:** Ask for every date, weekends included. If neither exchange has prices, mark the
date `no data`.

**Why:** The exchanges' own answers are enough, and a list needs updating every year. Weekends
are included because special sessions fall on them, such as Sunday 1 February 2026 (Budget)
and Sunday 8 November 2026 (Diwali).

**Details:**

- A `no data` date is asked for again if it was checked within 7 days of the date, because
  the files may have been late. `--retry` asks again for all of them.
- If only one exchange has prices, the date is a failure, not `no data`.
- Seven `no data` dates in a row stop the run and are not marked: an address has probably
  changed.

### The date inside a file must match the date asked for
*Built*

**Quirk:** NSE is reported to answer a request for a closed day with the previous day's file
instead of an error.

**Decision:** Check the date inside every file before keeping it. A file for another day
counts as no file.

### BSE delivery file names have no year
*Built*

`SCBSEALL2312.zip` could be 23 December of any year. Files are kept in a folder per date, and
the date inside is checked.

## Storage

### Every row is stored; reports do the filtering
*Built*

All series, groups and funds (ISINs starting `INF`) are kept. The old app dropped many while
loading, which made some NSE stocks look BSE-only.

### Only some columns are stored
*Built*

Unused columns, mostly for derivatives, are skipped. So are values we can calculate, such as
delivery %. The original files stay in `data/raw/`, so a column can be added later without
downloading again.

### All four files are needed to load a day
*Built*

If one is missing or unreadable, nothing is stored for that date.

### `daily_prices` has no primary key
*Built*

Reloading deletes a date and inserts it again in one transaction, which DuckDB's index checks
can reject. The loader checks for duplicates before writing.

## Stock identity and prices

### Turnover needs no correction for splits
*Built*

A split changes the price and the number of shares by opposite amounts, so the rupee value
stays the same. DT, TW, TO, D%, PERCENT SPIKE, VINOD and SHRINK VOLUME are all safe. Only
measures that use a price or a share count across days need correcting: gain %, moving
averages, the 4-day price change and quantity per trade.

### An ISIN can change, so we join them
*Built*

**Quirk:** A split usually gives a stock a new ISIN. The old app then saw a new stock and
started its averages again. `INTERARCH` changed from `INE00M901018` to `INE00M901026` on
30 November 2026.

**Decision:** Two ISINs are one stock when the same NSE symbol or BSE code moves from one to
the other, and their first 9 characters (which identify the company) match. The price files
hold both, so nothing else is needed. The corporate action files have no ISINs.

### Prices are corrected using corporate actions
*Built*

**Decision:** Correct for every split and bonus, not only when the ISIN changes: most bonuses
keep the same ISIN. `daily_prices` keeps the published figures. The `prices` view has the
corrected ones, on today's share basis.

**How a ratio is chosen:**

- It comes from NSE's daily `bc` file and BSE's list. A bonus of 3:1 makes 4 shares from 1.
- If NSE and BSE disagree, the one closer to the actual price move is used.
- If the price did not move to match, the ratio is not applied.
- Rights issues, demergers, consolidations and capital reductions are **not** corrected,
  because the files give no usable ratio. They go in `data/corporate_actions/review.csv` if
  the price opened more than 10% away. Add a ratio by hand in `price_corrections.toml`.

### Corporate action files are untidy
*Built*

- NSE's older files write ex-dates as `19/09/2025`, later ones as `2026-11-30`.
- Splits are spelled several ways: `FVSPLT FRM RS 10 TO RE 1`, `FV SPLT FRM RS 5 TO 2`.
- `BONUS NCRPS` is preference shares, not a share bonus, and is ignored.
- NSE lists actions ahead and may move them. One counts only if it is still in the last file
  up to its ex-date.

## Reports

### Volume Spike uses rupees per trade
*Built in `experiments/agreed.toml`; the baseline keeps the old rule*

**Decision:** Compare turnover / trades (TW) instead of volume / trades.

**Why:** After a 1:5 split each trade has 5 times the shares, which looks like a spike. Rupees
per trade does not change. Over 79 days, joining ISINs alone gave about 90 false picks with
shares per trade and none with rupees.

**Effect:** Picks change even without splits, by about 3 or 4 stocks a day. Rupees per trade
also rises with the price, so it leans slightly towards stocks that have been rising.
