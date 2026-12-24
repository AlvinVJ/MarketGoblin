"""A tiny made-up day in the same layouts as the exchange files."""

import io
import zipfile
from datetime import date

DAY = date(2026, 12, 23)
HEADER = ("TradDt,Src,FinInstrmId,ISIN,TckrSymb,SctySrs,FinInstrmNm,OpnPric,HghPric,LwPric,"
          "ClsPric,LastPric,PrvsClsgPric,TtlTradgVol,TtlTrfVal,TtlNbOfTxsExctd\n")


def bhav(exchange, *securities):
    return HEADER + "".join(
        f"2026-12-23,{exchange},{code},{isin},{symbol},{series},{symbol} LTD,"
        f"10.00,11.00,9.00,10.50,10.50,10.00,100,1050.00,5,\n"
        for code, isin, symbol, series in securities
    )


NSE_PRICES = bhav("NSE", (1, "INE000101011", "AAA", "EQ"), (2, "INE000201012", "BBB", "BE"))
BSE_PRICES = bhav("BSE", (500001, "INE000101011", "AAA", "A"), (500002, "INE000301013", "CCC", "X"))
NSE_DELIVERY = """Security Wise Delivery Position - Compulsory Rolling Settlement
10,MTO,23122026,1,0000002
Trade Date <23-DEC-2026>,Settlement Type <N>
Record Type,Sr No,Name of Security,Quantity Traded,Deliverable Quantity,%
20,1,AAA,EQ,100,60,60.00
20,2,ZZZ,EQ,10,10,100.00
"""
BSE_DELIVERY = """DATE|SCRIP CODE|DELIVERY QTY|DELIVERY VAL|DAY'S VOLUME|DAY'S TURNOVER|DELV. PER.
23122026|500001|0000000000000040|0|0000000000000100|0|040.00
"""


def write_day(folder):
    """Write the four files the way they arrive: some of them zipped."""
    inner = io.BytesIO()
    with zipfile.ZipFile(inner, "w") as z:
        z.writestr("BhavCopy_NSE_CM_0_0_0_20261223_F_0000.csv", NSE_PRICES)
    with zipfile.ZipFile(folder / "Reports-Daily-Multiple.zip", "w") as z:
        z.writestr("MTO_23122026.DAT", NSE_DELIVERY)
        z.writestr("BhavCopy_NSE_CM_0_0_0_20261223_F_0000.csv.zip", inner.getvalue())
    with zipfile.ZipFile(folder / "SCBSEALL2312.zip", "w") as z:
        z.writestr("SCBSEALL2312.TXT", BSE_DELIVERY)
    (folder / "BhavCopy_BSE_CM_0_0_0_20261223_F_0000.CSV").write_text(BSE_PRICES)
