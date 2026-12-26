# Quirks and decisions

Odd things about the exchange data, and what we chose to do about them.
Add an entry whenever a choice would surprise someone reading the code or a report.

**Status:** *Built* is in the code. *Agreed* is decided but not built yet.
*Proposed* still needs a decision.

Counts are from the data for 1 August 2025 to 23 December 2026.

## Delivery

### Restricted stocks count as 100% delivery, and never as a spike
*Built*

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
4. The series lists are in `experiments/agreed.toml`.

**Why:** A spike is a day with delivery % above 1.1 times its 13-month average. A stock with
40% delivery that moves from `EQ` to `BE` would show 100 / 40 = 2.5, though only the trading
rule changed. Counting those days in the average would also raise it and hide real spikes
after the stock returns to `EQ`. On NSE, 639 stocks made this move at least once.

**Effect:** A stock that is always restricted never shows a spike.

### Reports skip stocks that recently changed series
*Built*

**Quirk:** Entering a restricted series bans same-day trades. The small ones disappear, so the
average trade looks bigger although nobody is trading bigger.

| | Rupees per trade | Turnover |
| --- | --- | --- |
| Entering (144 stocks) | up about 38% | down about 82% |
| Leaving (209 stocks) | down about 43% | up about 60% |

Medians for common stocks since 1 September 2026, 10 days before and after. `OMNI` went from
Rs 17,977 to Rs 45,848 a trade on 3 November 2026 while its turnover fell by 94%.

**Decision:** Every report skips a stock that was restricted on some, but not all, of its days
in the past 3 months. A stock that is always restricted stays in, because it is compared with
itself under the same rules.

**Why not the alternatives:**

- *Keep them all:* a stock is about 8 times as likely as normal to be picked by Volume Spike
  in its first 10 days after entering.
- *Skip only while restricted:* stocks that have just left would be compared with an average
  that is too high, hiding real spikes.

**Effect:** Volume Spike gives 27.5 stocks a day instead of 37.6. About 14% of common stocks
are left out at any time, so a real signal in those 3 months is missed. The false picks mostly
end after 40 to 50 days, so a shorter period could be tried: change `recent` in
`experiments/agreed.toml`.

**Not covered:** Stocks that recently joined a second exchange stay in. Their trade size falls,
which can hide a spike but does not create one.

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

## Groups

### A stock's group goes by where it is listed, not where it traded that day
*Built*

**Decision:** Common means seen on both exchanges, in any series, in the past 3 months. Only
then are rows filtered by series. The group can change over time: 298 BSE stocks also joined NSE
during the period, and stay BSE-only for the days before that.

**Why:** The old app looked only at the series it loaded, so a stock in `BE` on NSE looked
BSE-only, or was in no group at all.

**Details:**

- If a common stock trades on only one exchange that day, that exchange's figures are used.
  The old app dropped the day.
- When a stock joins a second exchange, its history carries on, but its trade size can shift.
  For 289 BSE stocks that joined NSE, rupees per trade fell by about a third in the first two
  weeks while turnover rose by about 28%. This can hide a Volume Spike; it does not create them.

### A stock's listing day is left out
*Built, kept from the old app*

A day is skipped if either exchange gives no previous close, which means the stock is newly
listed. Trading on that day is far heavier than normal and would inflate the averages for a year.

### Only company shares are included
*Built*

Characters 8 and 9 of the ISIN must be `01`. This leaves out bonds and also rights entitlements
such as `NDTV-RE`, which trade in `BE`.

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
*Built; the baseline keeps the old rule*

**Decision:** Compare turnover / trades (TW) instead of volume / trades.

**Why:** After a 1:5 split each trade has 5 times the shares, which looks like a spike. Rupees
per trade does not change. Over 79 days, joining ISINs alone gave about 90 false picks with
shares per trade and none with rupees.

**Effect:** Picks change even without splits, by about 3 or 4 stocks a day. Rupees per trade
also rises with the price, so it leans slightly towards stocks that have been rising.

### Volume Spike can pick a stock that is quiet today
*Built, kept from the old app*

The rule averages today and yesterday, so a very large day yesterday is enough by itself. On
23 December 2026, 3 of the 34 stocks were below their normal trade size that day. The column
`Times normal, today only` shows it.

### A report is one file
*Built*

**Decision:** `reports/<name>.toml` holds a report's rule, groups and columns. The plan had a
second `.sql` file. One file means `compare` and `report` always use the same rule.

### Reports show the published close
*Built*

Calculations use prices corrected for splits, but the `Close` column is the price the exchange
published that day. Otherwise an old report would change after a later split.

### A report never uses later data
*Built*

Every average ends on the report date or earlier, and a stock's group is based on the 3 months up
to that date. The old app's spike count and V.PRICE could use later days.

### Main lists every stock, including those the other reports skip
*Built*

**Decision:** Main selects nothing, so it leaves nothing out. It marks stocks that the other
reports skip in the column `Series changed recently`. To skip them here too, remove
`list_all = true` from `reports/main.toml`.

It also keeps stocks with little history, which the old app dropped. See `Days of history`: with
only a few days, a "13-month" average covers just those days.

### Main keeps the old column names
*Built*

The first 41 columns have the old names in the old order, so existing spreadsheets still work.
"Traders" in them means trades. New columns are added at the end.

### "Shrink volume 200-day high" counts trading days
*Built*

This column in Main is True when today's SHRINK VOLUME is the highest of the last 200 trading days,
today included, and False when it is not. A tie counts as True.

A stock with less than 200 days of history is compared with all the days it has. A stock with 150
days is True on a day that is the highest of its 150. It is blank only when SHRINK VOLUME itself is
blank.

*Fixed:* the column used to be blank for any stock with less than 200 days behind it. That hid new
listings, so a new stock could never be flagged. Very young stocks are True often, because with few
days almost any day is the highest. A stock's first day is always True. This only matters in the
first weeks after a listing or after the first day of loaded data.

### The spike count rounds, while PERCENT SPIKE is cut
*Built, kept from the old app*

A spike of 1.105 to 1.109 shows as 1.10 but is counted as above 1.1. The old app's own reports
work this way. Shrink Volume uses the count and needs more than 15, although a comment in
`main15.py` says 10.

### Stored figures are rounded very slightly
*Built*

`daily_metrics` keeps 10 decimals below 1,000 and 6 above. Without this, noise in the last digits
could make the same report differ between runs.

## ShrinkThenSurge

### Sessions, not days
The window is 10 trading sessions, not calendar days. A trigger on 1 Jan is watched for the next 10 sessions, skipping weekends and holidays.

### The trigger day is not checked
The rule is only tested on the sessions after the trigger. A new trigger inside the window replaces the old one.

### Flagged once
After a stock is flagged, it is not flagged again for the same trigger.

### A stock with less history is compared with all its days
The trigger is the highest of the last `shrink_high` sessions (200), or of all the days a stock has
if it has fewer. This matches Main's 200-day column. The watchlist can ask for a full window with
`needs_history`, but ShrinkThenSurge does not. Its other conditions (spike count, VINOD 3M) need
history, so a day-one trigger is never flagged.

### Settings are in agreed.toml only
Watchlists (`[watch.<name>]`) are in `agreed.toml`. Other experiments have none. Run `prepare` after changing one.

## Daily run

### A day with no files is not an error
*Built*

`daily` cannot tell a holiday from files that are not out yet, so it reports both as "nothing for
today" and asks again next time. An older trading day that is still missing is shown as `CHECK`.

### Reports are still written if corporate actions cannot be downloaded
*Built*

**Why:** Most figures use turnover, which a split does not change. A new split could be missed that
day, so the summary shows `CHECK`. The next run picks it up, but it does not rewrite reports from
earlier days; use `report all <date>` for that.

### Backups hold only the loaded data
*Built*

Everything else can be worked out from it with `prepare`, so a backup is about 190 MB instead of
700 MB.
