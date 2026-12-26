"""The downloader and history command, against a pretend exchange."""

import http.client
import io
import urllib.error
import zipfile
from datetime import date

import pytest

import sample
from market_goblin import download, history
from market_goblin.errors import LoadError

pytest.importorskip("duckdb")

MON, TUE, WED, THU = (date(2026, 12, d) for d in (21, 22, 23, 24))


def zipped(name, text):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr(name, text)
    return data.getvalue()


def files_for(day):
    """Address -> contents, using the sample day with its dates changed."""
    def dated(text):
        return (text.replace("2026-12-23", day.isoformat())
                .replace("23-DEC-2026", f"{day:%d-%b-%Y}".upper())
                .replace("23122026", f"{day:%d%m%Y}"))

    url = download.sources(day)
    return {
        url["nse_prices"]: zipped(f"BhavCopy_NSE_CM_0_0_0_{day:%Y%m%d}_F_0000.csv",
                                  dated(sample.NSE_PRICES)),
        url["bse_prices"]: dated(sample.BSE_PRICES).encode(),
        url["nse_delivery"]: dated(sample.NSE_DELIVERY).encode(),
        url["bse_delivery"]: zipped(f"SCBSEALL{day:%d%m}.TXT", dated(sample.BSE_DELIVERY)),
    }


class Exchange:
    def __init__(self, *days):
        self.files = {}
        for day in days:
            self.files.update(files_for(day))
        self.requests = []

    def urlopen(self, request, timeout):
        self.requests.append(request.full_url)
        answer = self.files.get(request.full_url, 404)
        if isinstance(answer, int):
            raise urllib.error.HTTPError(request.full_url, answer, "", {}, None)
        return io.BytesIO(answer)


@pytest.fixture
def go(tmp_path, monkeypatch):
    settings = {"database": tmp_path / "t.duckdb", "raw_folder": tmp_path / "raw",
                "pause_seconds": 0}

    def run(exchange, start, end, today=date(2027, 1, 31), retry=False):
        monkeypatch.setattr(download.urllib.request, "urlopen", exchange.urlopen)
        return history.run(settings, start, end, retry, today, sleep=lambda seconds: None)

    run.settings = settings
    run.loaded = lambda: sorted(history.loaded_days(settings["database"]))
    return run


def test_loads_a_range_and_does_not_download_again(go):
    exchange = Exchange(MON, TUE, WED)
    assert go(exchange, MON, WED)
    assert go.loaded() == [MON, TUE, WED]
    assert len(exchange.requests) == 12
    assert go(exchange, MON, WED)
    assert len(exchange.requests) == 12


def test_gap_is_reported_and_only_missing_files_are_fetched_later(go, capsys):
    exchange = Exchange(MON, TUE, WED)
    late = download.sources(TUE)["bse_delivery"]
    contents = exchange.files.pop(late)
    assert not go(exchange, MON, WED)
    assert go.loaded() == [MON, WED]
    history.show_status(go.settings, MON, WED, every_date=False)
    assert "2 loaded, 0 no data, 1 missing\n  missing 2026-12-22\n" in capsys.readouterr().out
    exchange.files[late] = contents
    exchange.requests.clear()
    assert go(exchange, MON, WED)
    assert exchange.requests == [late]


def test_files_added_by_hand_are_used(go):
    folder = go.settings["raw_folder"] / WED.isoformat()
    folder.mkdir(parents=True)
    sample.write_day(folder)
    exchange = Exchange()
    assert go(exchange, WED, WED)
    assert exchange.requests == []


def test_previous_days_file_is_not_accepted(go, capsys):
    exchange = Exchange(TUE, WED)
    urls, earlier = download.sources(WED), download.sources(TUE)
    for kind in ("nse_delivery", "bse_delivery"):
        exchange.files[urls[kind]] = exchange.files[earlier[kind]]
    assert not go(exchange, TUE, WED)
    assert go.loaded() == [TUE]
    assert capsys.readouterr().out.count("another day's file") == 2


def test_web_page_is_not_saved(go):
    exchange = Exchange(WED)
    exchange.files[download.sources(WED)["bse_prices"]] = b"\r\n<!DOCTYPE html><html>"
    assert not go(exchange, WED, WED)
    assert not list(go.settings["raw_folder"].rglob("*BSE_CM*"))


def test_blocked_download_is_retried_then_stops(go):
    exchange = Exchange(MON, TUE)
    exchange.files[download.sources(TUE)["nse_prices"]] = 403
    with pytest.raises(LoadError, match="stopped at 2026-12-22.*(?s:.*)HTTP 403"):
        go(exchange, MON, THU)
    assert go.loaded() == [MON]
    assert len(exchange.requests) == 4 + 3


def test_closed_day_is_marked_and_not_asked_for_again(go):
    exchange = Exchange(MON, WED)
    # NSE repeats Monday's file for the closed Tuesday; BSE has none.
    exchange.files[download.sources(TUE)["nse_prices"]] = (
        exchange.files[download.sources(MON)["nse_prices"]])
    assert go(exchange, MON, WED)
    assert go.loaded() == [MON, WED]
    assert list(history.no_data_days(go.settings["database"])) == [TUE]
    assert len(exchange.requests) == 4 + 2 + 4
    exchange.requests.clear()
    assert go(exchange, MON, WED)
    assert exchange.requests == []
    exchange.files.update(files_for(TUE))
    assert go(exchange, MON, WED, retry=True)
    assert go.loaded() == [MON, TUE, WED]
    assert not history.no_data_days(go.settings["database"])


def test_recent_date_without_data_is_asked_for_again(go):
    assert go(Exchange(), WED, WED, today=THU)
    assert go(Exchange(WED), WED, WED, today=THU)
    assert go.loaded() == [WED]


def test_one_exchange_without_prices_is_a_failure_not_a_closed_day(go):
    exchange = Exchange(WED)
    del exchange.files[download.sources(WED)["nse_prices"]]
    assert not go(exchange, WED, WED)
    assert not history.no_data_days(go.settings["database"])


def test_nse_web_page_does_not_mark_a_closed_day(go):
    exchange = Exchange()
    exchange.files[download.sources(WED)["nse_prices"]] = b"<html>Access denied</html>"
    assert not go(exchange, WED, WED)
    assert not history.no_data_days(go.settings["database"])


def test_long_run_without_data_stops_and_marks_nothing(go):
    with pytest.raises(LoadError, match="7 dates in a row"):
        go(Exchange(), date(2026, 12, 1), WED)
    assert not history.no_data_days(go.settings["database"])


@pytest.mark.parametrize("missing, small", [(22, True), (170_000, False), (None, False)])
def test_an_answer_cut_short_says_what_arrived(monkeypatch, missing, small):
    class Answer(io.BytesIO):
        def read(self):
            raise http.client.IncompleteRead(b"Blocked by", missing)

    monkeypatch.setattr(download.urllib.request, "urlopen", lambda request, timeout: Answer())
    with pytest.raises(download.DownloadStopped, match="stopped after 10") as error:
        download.fetch("https://example.com/file.zip", sleep=lambda seconds: None)
    assert ("Blocked by" in str(error.value)) == small


def test_a_cut_short_first_answer_is_retried_quickly_and_only_once(monkeypatch):
    waits, answers = [], [None, None, b"the file"]

    class Answer(io.BytesIO):
        def read(self):
            if answers.pop(0) is None:
                raise http.client.IncompleteRead(b"Blocked by", 22)
            return b"the file"

    monkeypatch.setattr(download.urllib.request, "urlopen", lambda request, timeout: Answer())
    assert download.fetch("https://example.com/f.zip", sleep=waits.append) == b"the file"
    assert waits == [download.QUICK_WAIT, 90]  # the second failure waits as before
