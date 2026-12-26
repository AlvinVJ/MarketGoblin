# Reports

Every report market-goblin writes, what it shows, and what each column means.

Reports are made by `daily` or `report <name>`. A report is one file in `reports/`. To add one,
see [ARCHITECTURE.md](ARCHITECTURE.md) section 8.

## Contents

| Report | Command name | File starts with | Groups |
| --- | --- | --- | --- |
| [Main](#main) | `main` | `REPORT` | Common, NSE only, BSE only |
| [Volume Spike](#volume-spike) | `volume_spike` | `VolumeSpike` | Common |
| [TradeWorth Movement](#tradeworth-movement) | `tradeworth` | `TradeWorthMovement` | Common, BSE only |
| [Shrink Volume](#shrink-volume) | `shrink_volume` | `Shrink_volume` | Common |
| [Shrink Then Surge](#shrink-then-surge) | `shrink_then_surge` | `ShrinkThenSurge` | Common, NSE only, BSE only |

## How files are named and stored

- Files go in `data/reports/<date>/`.
- The name is `<file>_<date>_<group>.csv`, for example `ShrinkThenSurge_2026-12-21_BSE_ONLY.csv`.
- The group is `NSE_BSE_COMMON` (listed on both exchanges), `NSE_ONLY` or `BSE_ONLY`.
  Main is the same, but starts with `REPORT`.
- A report for a past day uses only data up to that day.
- Every report except Main skips a stock that moved in or out of a restricted series in the last
  3 months (the `[every_report]` rule in `experiments/agreed.toml`). See [QUIRKS.md](QUIRKS.md).
- A group with no matching stocks gets no file, or a file with only the headings.

## Words used in the columns

| Word | Meaning |
| --- | --- |
| Close | The close as published that day. The measures use prices adjusted for splits and bonuses. |
| Gain% | Change from the previous close, in percent. |
| DT | Delivery turnover: delivered quantity times price, in crore rupees. |
| D% | Delivery %: delivered quantity as a share of volume. |
| TW | Trade worth: rupees per trade (turnover divided by trades). |
| TO | Turnover in crore rupees. |
| 1Week, 1Month, 3Month, 13Month | The average of that measure over that period. |
| Spike | Today's delivery % divided by its 13-month average. |
| DEL SPIKE COUNT | Days in the last 3 months with a spike above 1.1. |
| VINOD 3M / 13M | (DT x TW) today, divided by the same for the 3-month / 13-month averages. |
| VINOD TW | Average of the 1-week, 1-month and 3-month TW, divided by today's TW. |
| V.PRICE | Close divided by the close 4 sessions before. |
| DT (ratio) | 1-week average DT divided by 3-month average DT. |
| SMA 20:10 | Average close over 10 sessions divided by that over 20 sessions. |
| SHRINK VOLUME | 13-month average volume divided by today's volume. High means today was quiet. |

The exact formulas are in [FORMULAS.md](FORMULAS.md) and `experiments/`.

## Main

Every stock, with all its measures. It ignores the `[every_report]` rule and shows everything.
The first 38 columns match the old app. The rest are new.

| Columns | Meaning |
| --- | --- |
| Date, ISIN, BSE code, Bsc Name, Nse Symbol | The stock |
| Close, Gain% | Price and change |
| Total Traders | Number of trades (the exchanges do not publish people) |
| Qty/Trader | Shares per trade |
| Total Vol | Shares traded |
| 1Day / 1Week / 1Month / 3Month / 13Month DT | Delivery turnover and its averages |
| 1Day ... 13Month D% | Delivery % and its averages |
| 1Day ... 13Month TW | Rupees per trade and its averages |
| 1Day ... 13Month TO | Turnover and its averages |
| AVG PRICE | Turnover divided by volume |
| 13 M AVG VOL | Average daily volume over 13 months |
| PERCENT SPIKE | Spike (cut to 2 decimals) |
| VINOD 3M, VINOD 13M, VINOD TW | See the words above |
| V.PRICE, DEL SPIKE COUNT, DT, SMA 20:10, SHRINK VOLUME | See the words above |
| Days of history | Trading days behind the 13-month averages |
| Restricted | `yes` if the stock is in a trade-to-trade series |
| Series changed recently | `yes` if it moved in or out of a restricted series in the last 3 months |
| Shrink volume 200-day high | True if today's shrink volume is the highest of the last 200 sessions. A stock with less history is compared with all the days it has. |

The 200-day column is fixed at 200. Its length is not a setting.

## Volume Spike

The average trade over the last two days is at least twice its 3-month normal, and the price is up.

- **Rule:** average of today's and yesterday's TW is at least 2 times the 3-month TW, gain above 0,
  and 3 days of history.
- **Order:** biggest "times normal" first.

| Column | Meaning |
| --- | --- |
| Date, ISIN, Symbol, Close, Gain % | The stock |
| Rupees per trade, 2-day avg | Average TW of today and yesterday |
| Rupees per trade, 3-month avg | 3-month average TW |
| Times normal | The two numbers above divided |
| Times normal, today only | Today's TW divided by the 3-month average |
| Turnover, crore | Today's turnover |

## TradeWorth Movement

Delivery and trade size rising together, with the price up 5 to 10%.

- **Rule:** 5-session DT above 1-month DT above 3-month DT, the same order for TW, and the close
  between 105% and 110% of the close 4 sessions earlier.
- **Order:** biggest 5-day to 1-month TW ratio first. **Top 5** per group.

| Column | Meaning |
| --- | --- |
| Date, ISIN, Nse Symbol, ScCode, ScName, Close | The stock |
| 5D1M_Ratio | 5-session TW divided by 1-month TW |
| DT 5D1M_Ratio | 5-session DT divided by 1-month DT |
| Price change %, 4 days | Close against the close 4 sessions earlier |
| Turnover, crore | Today's turnover |

## Shrink Volume

Trading has suddenly dried up in a stock that often has delivery spikes.

- **Rule:** DEL SPIKE COUNT above 15, shrink volume more than 2.5 times its average over the last
  19 sessions, and at its highest of those sessions.
- **Order:** by symbol.

| Column | Meaning |
| --- | --- |
| Date, Nse Symbol, Close Price | The stock |
| Del Spike Count | Spikes in the last 3 months |
| Shrink Volume | Today's shrink volume |
| Times recent average | Shrink volume divided by its 19-session average |
| Turnover, crore | Today's turnover |

## Shrink Then Surge

A stock has a shrink volume high. Within the next 10 sessions it is flagged the first day its price
and delivery figures line up. The windows and conditions are set in `[watch.shrink_surge]`, not in the report.

### The watchlist

A watchlist is a section named `[watch.<name>]` in `experiments/agreed.toml`. ShrinkThenSurge uses
`[watch.shrink_surge]`. Any report can use a watchlist, and there can be several.

| Setting | Meaning |
| --- | --- |
| `trigger` | A condition. On a day it is true, the stock goes on the watchlist. Here: `shrink >= shrink_high_max`, so shrink volume is its highest of the `shrink_high` period. |
| `needs_history` | Optional. A period name. The stock must have data back to the start of that period before it can trigger. ShrinkThenSurge does not use it. |
| `watch_window` | How many sessions after the trigger the stock is watched (`"10 sessions"`). The trigger day is not one of them. |
| `rule` | The conditions to flag. It can use `<name>_close`, the adjusted close on the trigger day. |

The length of the shrink high is the `shrink_high` period in `[periods]` (`"200 sessions"`). Use
`"100 sessions"` or `"50 sessions"` to try other lengths.

How it works:

1. A stock with less than `shrink_high` of history is compared with all the days it has. If the watchlist has `needs_history`, it must have the full period first.
2. For the next `watch_window` sessions it is flagged on the **first** day the rule is true. It is
   flagged once per trigger, then dropped.
3. A newer trigger replaces the one being watched. The window and the price to beat start again from
   the new trigger day.
4. Sessions are trading days, not calendar days.

The rule now is: DEL SPIKE COUNT above 5, close above the trigger day's close, VINOD 3M above 1.5,
V.PRICE above 1, DT above 1 and SMA 20:10 above 1.

After changing a watchlist or `[periods]`, run `prepare` (about 35 seconds). Changing the report's
columns does not need it. Main's 200-day column does not use these settings.

Every watchlist adds five columns to `daily_metrics`, starting with its name. For `shrink_surge`:
`shrink_surge_trigger`, `shrink_surge_day`, `shrink_surge_close`, `shrink_surge_sessions` and
`shrink_surge_flag`. A report uses a watchlist by testing its flag, for example
`rule = "shrink_surge_flag"`.

### Adding another watchlist

1. Add what the trigger needs. If it needs a new period or a figure over a period, add it to
   `[periods]` and `[history]` in `agreed.toml`, as `shrink_high` and `shrink_high_max` do.
2. Copy the `[watch.shrink_surge]` section, give it a new name, and change the four settings.
3. Run `prepare`. Make a report with `rule = "<name>_flag"`. No code change is needed.

### Columns

| Column | Meaning |
| --- | --- |
| Date | The day it was flagged |
| ISIN, BSE code, Bsc Name, Nse Symbol | The stock |
| Close | Close as published |
| Gain% | Change from the previous close |
| Shrink high date | The trigger day being watched |
| Sessions since shrink high | 1 to `watch_window` |
| Close on shrink high day, adjusted | The price to beat |
| Above that close, % | How far today's close is above it |
| DEL SPIKE COUNT, VINOD 3M, V.PRICE, DT, SMA 20:10 | The values the rule tested |
| SHRINK VOLUME | Today's shrink volume |

**Order:** biggest "Above that close, %" first. **Groups:** all three.
