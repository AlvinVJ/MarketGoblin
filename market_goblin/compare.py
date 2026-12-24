"""Run the baseline and an experiment side by side, and show what changes."""

from datetime import date

from . import formulas
from .errors import LoadError

GROUPS = {"common": "Common", "nse_only": "NSE-only", "bse_only": "BSE-only"}


def _selected(con, name: str, table: str, folder) -> list[str]:
    import duckdb

    settings, changes = formulas.load(name, folder)
    try:
        formulas.build(con, settings, table)
    except duckdb.Error as error:
        raise LoadError(f"{name}.toml: {str(error).splitlines()[0]}")
    return changes


def run(con, name: str, day: date | None = None, days: int = 20,
        folder=formulas.FOLDER) -> None:
    _selected(con, "baseline", "base_picks", folder)
    changes = _selected(con, name, "new_picks", folder)

    con.execute("create or replace temp table chosen_days as select day from sessions "
                "where day <= ? order by day desc limit ?", [day or date.max, days])
    first, last, count = con.execute(
        "select min(day), max(day), count(*) from chosen_days").fetchone()
    if not count or (day and last != day):
        raise LoadError(f"{day or 'That date'} is not loaded")

    print(f"{name} against baseline, {first} to {last} ({count} trading days)")
    if changes:
        print(f"Changed: {', '.join(changes)}")
    data_from = con.execute("select min(day) from sessions").fetchone()[0]
    short = con.execute("select ?::date - interval 13 month < ?::date - 1",
                        [first, data_from]).fetchone()[0]
    if short:
        print(f"Note: some of these days have less than 13 months of data (from {data_from}).")

    rows = con.execute("""
        with b as (select * from base_picks where day in (select day from chosen_days)),
        n as (select * from new_picks where day in (select day from chosen_days)),
        both_ as (select coalesce(b.report, n.report) as report,
            coalesce(b.market, n.market) as market, b.isin is not null as was,
            n.isin is not null as now
          from b full join n using (report, market, day, isin))
        select report, market, count(*) filter (where was), count(*) filter (where now),
          count(*) filter (where now and not was), count(*) filter (where was and not now)
        from both_ group by all order by report, market""").fetchall()
    print(f"\nStocks per day          {'baseline':>9}{'new':>8}{'added':>8}{'dropped':>9}")
    for report, market, was, now, added, dropped in rows:
        label = f"{report}, {GROUPS.get(market, market)}"
        print(f"{label:<24}" + f"{was / count:>9.1f}{now / count:>8.1f}"
              f"{added / count:>8.1f}{dropped / count:>9.1f}")
    if not rows:
        print("No report selected anything.")

    print(f"\nChanges on {last}")
    changed = False
    for sign, here, there in (("+", "new_picks", "base_picks"), ("-", "base_picks", "new_picks")):
        for report, market, names in con.execute(f"""
            select report, market, string_agg(symbol, ', ' order by symbol)
            from {here} where day = ? and (report, market, isin) not in
              (select (report, market, isin) from {there} where day = ?)
            group by all order by all""", [last, last]).fetchall():
            print(f"  {sign} {report}, {GROUPS.get(market, market)}: {names}")
            changed = True
    if not changed:
        print("  none")
