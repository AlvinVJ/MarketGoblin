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

### Prices are stored as published, not adjusted
*Built*

**Quirk:** Previous close is not adjusted for splits and bonuses either. `BOSCHLTD` closed at
54,735 on 22 December 2026 and opened at 2,815 the next day.

**Effect:** Do not compare raw prices or volumes across dates. Adjusting them is part of
Phase 3 and needs corporate action data, which we do not have yet.

### An ISIN can change
*Proposed, for Phase 3*

**Quirk:** A stock can get a new ISIN, often with a split. `BOSCHLTD` did on 23 December 2026.

**Proposal:** Match NSE to BSE by ISIN within a day, but follow a stock over time by NSE symbol
or BSE scrip code. Symbol changes need separate handling.
