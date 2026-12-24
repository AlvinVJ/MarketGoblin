"""Join each stock's history across ISIN changes, and work out price corrections."""

import csv
import math
import tomllib
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from . import action_files
from .config import ROOT
from .errors import LoadError

# Company shares: characters 8 and 9 of the ISIN are 01. Bonds and funds differ.
SHARES = "substr(isin, 8, 2) = '01' and isin not like 'INF%'"
SAME_ACTION = timedelta(days=5)   # the exchanges can differ by a day or two
JUMP = math.log(1.3)              # an opening gap worth explaining
CHECKABLE = math.log(1.25)        # smaller changes are lost in normal price moves


def link_isins(con) -> dict[str, str]:
    """Return {isin: stock} for stocks whose ISIN changed.

    Two ISINs are one stock if the same NSE symbol or BSE code moved from one to the
    other, and their first 9 characters, which identify the company, are the same.
    """
    pairs = con.execute(f"""
        with listed as (
          select exchange, code, isin, min(trade_date) as first, max(trade_date) as last
          from daily_prices where {SHARES} group by all),
        moves as (select isin as new, first, lag(isin) over w as old, lag(last) over w as ended
          from listed window w as (partition by exchange, code order by first))
        select distinct old, new from moves
        where old is not null and first > ended and left(old, 9) = left(new, 9)
        order by all""").fetchall()
    group: dict[str, set[str]] = {}
    for old, new in pairs:
        joined = group.get(old, {old}) | group.get(new, {new})
        for isin in joined:
            group[isin] = joined
    if not group:
        return {}
    marks = ", ".join("?" * len(group))
    first = dict(con.execute(
        f"select isin, min(trade_date) from daily_prices where isin in ({marks}) group by 1",
        list(group)).fetchall())
    return {isin: min(isins, key=lambda i: (first[i], i)) for isin, isins in group.items()}


def read_corrections(path: Path) -> list[action_files.Action]:
    if not path.is_file():
        return []
    with path.open("rb") as handle:
        entries = tomllib.load(handle).get("correction", [])
    result = []
    for number, entry in enumerate(entries, start=1):
        try:
            exchange, code = entry["listing"].split(":")
            shares, ex_date = float(entry["shares"]), entry["ex_date"]
            if exchange not in ("NSE", "BSE") or shares <= 0 or type(ex_date) is not date:
                raise ValueError
        except (KeyError, ValueError, AttributeError, TypeError):
            raise LoadError(f"{path.name}: correction {number} needs listing (NSE:SYMBOL or "
                            "BSE:code), ex_date (2026-05-27) and shares (above 0)")
        result.append(action_files.Action(exchange, code, ex_date,
                                          entry.get("note", "manual"), shares))
    return result


class Prices:
    """Looks up a listing's stock, and how its price opened after a date."""

    def __init__(self, con, stocks: dict[str, str]):
        self.days = defaultdict(list)
        self.listings = defaultdict(list)
        for exchange, code, day, isin, opened, previous in con.execute(f"""
                select exchange, code, trade_date, isin, max(open)::double,
                  max(prev_close)::double
                from daily_prices where {SHARES}
                  and (exchange = 'BSE' or series in ('EQ', 'BE', 'BZ', 'SM', 'ST'))
                group by all order by trade_date""").fetchall():
            stock = stocks.get(isin, isin)
            self.listings[exchange, code].append((day, stock))
            self.days[exchange, stock].append((day, opened, previous, code))

    def stock(self, action) -> str | None:
        rows = self.listings.get((action.exchange, action.code))
        return min(rows, key=lambda r: abs(r[0] - action.ex_date))[1] if rows else None

    def first_day(self, exchange: str, stock: str, ex_date: date):
        """The first row on or after ex_date, if the listing also traded before it."""
        rows = self.days.get((exchange, stock), [])
        if rows and rows[0][0] < ex_date:
            return next((r for r in rows if r[0] >= ex_date), None)
        return None

    def drop(self, stock: str, ex_date: date) -> float | None:
        """Previous close / open on the first day: about 5 after a 1:5 split."""
        for exchange in ("NSE", "BSE"):
            row = self.first_day(exchange, stock, ex_date)
            if row and row[1] and row[2]:
                return row[2] / row[1]
        return None

    def name(self, stock: str) -> str:
        return ", ".join(f"{e}:{self.days[e, stock][-1][3]}" for e in ("NSE", "BSE")
                         if self.days.get((e, stock)))


def _merge(actions, prices: Prices) -> dict[tuple[str, date], dict]:
    """{(stock, ex-date): {exchange: [actions]}}, with the two exchanges' dates matched."""
    result: dict[tuple[str, date], dict] = {}
    for action in sorted(actions, key=lambda a: (a.exchange != "NSE", a.ex_date, a.purpose)):
        stock = prices.stock(action)
        if stock is None:
            continue
        key = (stock, action.ex_date)
        if key not in result and action.exchange == "BSE":
            near = [k for k in result if k[0] == stock and "NSE" in result[k]
                    and abs(k[1] - action.ex_date) <= SAME_ACTION]
            key = min(near, key=lambda k: abs(k[1] - action.ex_date)) if near else key
        result.setdefault(key, {}).setdefault(action.exchange, []).append(action)
    return result


def _shares(actions) -> float | None:
    known = [a.shares for a in actions if a.shares is not None]
    return math.prod(known) if known else None


def work_out(actions, corrections, prices: Prices, last_day: date):
    """Return (share changes to apply, things for the user to check)."""
    changes, review = {}, []

    def flag(stock, ex_date, issue, detail):
        drop = prices.drop(stock, ex_date)
        review.append((prices.name(stock), ex_date, issue, detail,
                       round(drop, 3) if drop else ""))

    decided = {}
    for item in corrections:
        stock = prices.stock(item)
        if stock is None:
            raise LoadError(f"price_corrections.toml: {item.exchange}:{item.code} is not in "
                            "the price data")
        decided[stock, item.ex_date] = item
    by_hand = lambda stock, day: any(  # noqa: E731
        s == stock and abs(d - day) <= SAME_ACTION for s, d in decided)

    for (stock, ex_date), found in sorted(_merge(actions, prices).items()):
        if ex_date > last_day or by_hand(stock, ex_date):
            continue
        texts = "; ".join(f"{e}: {a.purpose}" for e, items in sorted(found.items())
                          for a in items)
        drop = prices.drop(stock, ex_date)
        if drop is None:
            continue  # not traded on both sides of the date, so nothing to join
        options = {e: s for e, items in found.items() if (s := _shares(items)) is not None}
        if not options:
            if abs(math.log(drop)) > math.log(1.1):
                flag(stock, ex_date, "no ratio in the files", texts)
            continue
        if len({round(s, 4) for s in options.values()}) > 1:
            flag(stock, ex_date, "NSE and BSE disagree; used the closer to the price", texts)
        source, shares = min(options.items(),
                             key=lambda o: (abs(math.log(drop / o[1])), o[0] != "NSE"))
        if abs(math.log(shares)) >= CHECKABLE and (
                abs(math.log(drop / shares)) >= abs(math.log(drop))):
            flag(stock, ex_date, "not applied: the price did not move to match", texts)
            continue
        if abs(math.log(drop / shares)) > JUMP:
            flag(stock, ex_date, "applied, but the price moved by a different amount", texts)
        changes[stock, ex_date] = (shares, source, texts)
    for (stock, ex_date), item in decided.items():
        if item.shares != 1 and ex_date <= last_day:
            changes[stock, ex_date] = (item.shares, "manual", item.purpose)

    explained = {(r[0], r[1]) for r in review}
    for (exchange, stock), rows in sorted(prices.days.items()):
        if exchange == "BSE" and prices.days.get(("NSE", stock)):
            continue
        for before, (day, opened, previous, _) in zip(rows, rows[1:]):
            if not opened or not previous or abs(math.log(previous / opened)) <= JUMP:
                continue
            near = lambda d: before[0] < d <= day  # noqa: E731
            if any(s == stock and near(d) for s, d in [*changes, *decided]) or any(
                    n == prices.name(stock) and near(d) for n, d in explained):
                continue
            flag(stock, day, "price jump with no corporate action", f"opened {opened:g} after "
                 f"{previous:g}; last traded {before[0]}")
    return changes, review


def run(con, folder: Path, corrections: Path = ROOT / "price_corrections.toml") -> bool:
    """Return False if there is nothing loaded to work on."""
    last_day = con.execute("select max(trade_date) from daily_prices").fetchone()[0]
    if last_day is None:
        print("Nothing loaded yet.")
        return False
    stocks = link_isins(con)
    prices = Prices(con, stocks)
    actions = action_files.read_all(folder)
    changes, review = work_out(actions, read_corrections(corrections), prices, last_day)

    by_stock = defaultdict(list)
    for (stock, ex_date), (shares, _, _) in sorted(changes.items()):
        by_stock[stock].append((ex_date, shares))
    factors, steps = [], []
    for stock, items in by_stock.items():
        start, day_before = date.min, timedelta(days=1)
        for number, (ex_date, _) in enumerate(items):
            factors.append((stock, start, ex_date - day_before,
                            math.prod(s for _, s in items[number:])))
            start = ex_date
        for exchange in ("NSE", "BSE"):
            total = defaultdict(lambda: 1.0)  # a listing can miss days between two changes
            for ex_date, shares in items:
                if row := prices.first_day(exchange, stock, ex_date):
                    total[row[0]] *= shares
            steps += [(exchange, stock, day, factor) for day, factor in total.items()]

    con.execute("begin transaction")
    try:
        for table, rows in (
            ("stocks", list(stocks.items())),
            ("share_changes", [(*key, *value) for key, value in sorted(changes.items())]),
            ("price_factors", factors), ("price_steps", steps), ("prepared", [(last_day,)]),
        ):
            con.execute(f"delete from {table}")
            if rows:
                marks = ", ".join("?" * len(rows[0]))
                con.executemany(f"insert into {table} values ({marks})", rows)
        con.execute("commit")
    except BaseException:
        con.execute("rollback")
        raise

    print(f"Joined {len(stocks)} ISINs into {len(set(stocks.values()))} stocks.")
    if actions:
        print(f"Applied {len(changes)} splits, bonuses and other share changes.")
    else:
        print("No corporate action files yet, so prices are not adjusted. "
              "Run: python -m market_goblin actions")
    if review and actions:
        path = folder / "review.csv"
        with path.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow(("Stock", "Date", "Issue", "Detail", "Previous close / open"))
            writer.writerows(sorted(review, key=lambda r: (r[2], r[1], r[0])))
        print(f"{len(review)} to check, listed in {path}")
    return True


def check_current(con) -> None:
    done = con.execute("select max(last_day) from prepared").fetchone()[0]
    newest = con.execute("select max(trade_date) from daily_prices").fetchone()[0]
    if done != newest:
        raise LoadError("Prices have been loaded since the last `prepare`. "
                        "Run: python -m market_goblin prepare")
