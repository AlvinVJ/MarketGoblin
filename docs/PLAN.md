# Plan

| Phase | Goal | Status |
| --- | --- | --- |
| 1 | Load one day | Done, 24 December 2026 |
| 2 | Load history from August 2025 (the four daily files) | Written; downloads still to be run |
| 3 | Classify stocks, adjust for corporate actions, daily measures | Not started |
| 4 | Report runner and Volume Spike | Not started |
| 5 | Main, TradeWorth and Shrink Volume reports | Not started |
| 6 | One command for daily use | Not started |

Phase 1 check: the 23 December 2026 files stored 3,765 NSE and 5,011 BSE rows, and
loading them twice left the counts unchanged.

Phase 2 is done when `status` shows no missing dates and the `no data` dates look right.

NSE PR.zip (corporate actions, market cap) is left out for now. Phase 3 needs corporate
actions to adjust prices, so it or another source has to be added then.
