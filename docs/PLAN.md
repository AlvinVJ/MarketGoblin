# Plan

| Phase | Goal | Status |
| --- | --- | --- |
| 1 | Load one day | Done, 24 December 2026 |
| 2 | Load history from August 2025 (the four daily files) | Done, 24 December 2026 |
| 3 | Classify stocks, adjust for corporate actions, daily measures | In progress |
| 4 | Report runner and Volume Spike | Not started |
| 5 | Main, TradeWorth and Shrink Volume reports | Not started |
| 6 | One command for daily use | Not started |

Phase 1 check: the 23 December 2026 files stored 3,765 NSE and 5,011 BSE rows, and
loading them twice left the counts unchanged.

Phase 2 check: 345 trading days from 1 August 2025 to 23 December 2026 are loaded for both
exchanges, 165 dates are marked `no data`, and none are missing.

Phase 3 so far: ISINs are joined and prices corrected for splits and bonuses. Still to do:
classify stocks using every series, treat restricted stocks as agreed, and build the
`daily_metrics` table.
