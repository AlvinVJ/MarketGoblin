# Plan

| Phase | Goal | Status |
| --- | --- | --- |
| 1 | Load one day | Done, 24 December 2026 |
| 2 | Load history from August 2025 (the four daily files) | Done, 24 December 2026 |
| 3 | Classify stocks, adjust for corporate actions, daily measures | Done, 24 December 2026 |
| 4 | Report runner and Volume Spike | Built; a few stocks still to be checked by hand |
| 5 | Main, TradeWorth and Shrink Volume reports | Done, 24 December 2026 |
| 6 | One command for daily use | Built; to be used for several trading days |

Phase 1 check: the 23 December 2026 files stored 3,765 NSE and 5,011 BSE rows, and
loading them twice left the counts unchanged.

Phase 2 check: 345 trading days from 1 August 2025 to 23 December 2026 are loaded for both
exchanges, 165 dates are marked `no data`, and none are missing.

Phase 3 check: for 6 stocks on 23 December 2026, 11 figures each matched a separate calculation
from the published prices. `INTERARCH` and `BOSCHLTD` show no false crash on their split days.
Demergers and most rights issues are not corrected; see docs/QUIRKS.md.

Phase 4 check: all 34 Volume Spike stocks on 23 December 2026 matched a separate calculation from
the published prices. The 27 November report was the same with every later day removed. A second
report needs one new file and no Python.

Phase 5 check: `experiments/baseline.toml` gives the same picks as the reports `main15.py` wrote
for 23 December 2026, and the same figures except some spike counts (docs/FORMULAS.md, section
7). The new picks matched a separate calculation, reports for 27 November were the same with
later days removed, and running everything twice gave identical files.

Phase 6 check: with 23 December removed from a copy of the real data, `daily` loaded it again and
wrote the same reports. The downloads themselves were pretend, so the first evening run is the real
test.
