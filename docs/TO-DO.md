# To-do

Improvements we have talked about but not built. None of them are agreed yet: try each one with
`compare` first, and record the decision in [QUIRKS.md](QUIRKS.md). The phases themselves are in
[PLAN.md](PLAN.md).

Numbers are for 23 December 2026 unless stated.

## Reports

- [ ] **Minimum turnover.** Many picks barely trade, so a few trades can cause a signal. Picks
      with turnover under Rs 25 lakh: TradeWorth 8 of 10, Shrink Volume about half, Volume Spike
      8 of 34. It matters most for TradeWorth, which keeps only 5 per group.
      *To decide:* the amount, and whether to use today's turnover or an average. An average suits
      Shrink Volume better, because low turnover today is what it looks for.
- [ ] **Trending and Trial.** Their rules are in `experiments/baseline.toml` and run in `compare`,
      but they have no file in `reports/` yet.
- [ ] **Volume Spike picks that are quiet today.** A huge day yesterday is enough by itself. Could
      also ask for today to be above normal. 3 of 34 picks were below it.
- [ ] **Rename "Traders" to "Trades"** in Main's headings. Kept for now so old spreadsheets work.

## Limits to test

- [ ] **Spike limit of 1.1.** It is loose: about 36% of all stock-days pass.
- [ ] **Spike count above 15** in Shrink Volume. About 59% of common stocks pass in December, so
      it filters little. The comment in `main15.py` says 10, which would filter even less.
- [ ] **How long to skip a stock after it changes series.** Now 3 months. The false picks mostly
      end after 40 to 50 days, so 2 months may do. Change `recent` in `experiments/agreed.toml`.
- [ ] **Trading days instead of calendar months** (`sessions`). Picks hardly change, and every
      average would cover the same number of days.
- [ ] **Price change over 5 trading days instead of 4** (`price_5_days`). Trial and TradeWorth say
      5 but measure 4. About 40% of Trial's picks would differ.

## Data

- [ ] **Demergers.** Prices are not corrected, because the files give no ratio. `VEDL` shows a 65%
      loss on 30 April 2026. Add ratios to `price_corrections.toml` for stocks that matter.
- [ ] **Rights issues.** NSE's file often gives the ratio and price, so the correction could be
      calculated. BSE's list does not.
- [ ] **Consolidations and capital reductions.** Also without a ratio. Few, and mostly small BSE
      stocks.
- [ ] **Stocks that recently joined a second exchange.** Rupees per trade fall by about a third,
      which can hide a Volume Spike for up to 3 months. They could be skipped, like stocks that
      change series.

## New measures

- [ ] **Change in delivery %, in points.** A rise from 5% to 15% and one from 50% to 65% look very
      different as ratios (3.0 and 1.3).
- [ ] **Growth in the number of trades,** beside trade worth, to tell more trades from bigger ones.
- [ ] **Medians and z-scores,** so that one extreme day does not distort a stock's normal.
- [ ] **Comparison with an index,** to separate a stock's move from the market's. Needs NSE's
      `ind_close_all` file.
- [ ] **Market cap filter and surveillance flags.** The `mcap` file is already in the PR zips;
      flags need NSE's `REG1_IND`.
- [ ] **Volume as a share of free float.** Needs data we do not have. `mcap` gives total shares
      only.

## Tools

- [ ] **Compare an experiment with the agreed rules.** `compare` always uses the old app as the
      baseline, so a new idea shows up mixed with every change already agreed. Best done before
      testing the limits above.
- [ ] **Backtest.** Check what happened to picked stocks afterwards. Only about 79 days have a full
      13 months behind them, which is too few to choose limits by.
- [ ] **A web screen** to browse the reports.
