"""Corporate actions downloads, against a pretend exchange."""

import io
import urllib.error
import zipfile
from datetime import date

import pytest

from market_goblin import actions, download
from market_goblin.errors import LoadError

DAYS = [date(2026, 12, 21), date(2026, 12, 22), date(2026, 12, 23)]
BSE = actions.bse_url(DAYS[0], DAYS[-1])


def pr_zip(day):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr(f"bc{day:%d%m%Y}.csv", "SERIES,SYMBOL\n")
        z.writestr("Readme.txt", "")
    return data.getvalue()


@pytest.fixture
def go(tmp_path, monkeypatch):
    def run(files, days=DAYS):
        run.requests = []

        def urlopen(request, timeout):
            run.requests.append(request)
            answer = files.get(request.full_url, 404)
            if isinstance(answer, int):
                raise urllib.error.HTTPError(request.full_url, answer, "", {}, None)
            return io.BytesIO(answer)

        monkeypatch.setattr(download.urllib.request, "urlopen", urlopen)
        return actions.run(tmp_path, DAYS[0], DAYS[-1], days, 0, sleep=lambda s: None)

    run.folder = tmp_path
    return run


def everything():
    return {BSE: b"Code,Name,Purpose\n1,A,Bonus\n", **{actions.nse_url(d): pr_zip(d) for d in DAYS}}


def test_saves_both_and_fetches_only_the_bse_list_again(go):
    assert go(everything())
    assert len(list(go.folder.rglob("*.zip"))) == 3
    assert not any(r.has_header("Cookie") for r in go.requests)
    assert go(everything())
    assert [r.full_url for r in go.requests] == [BSE]


def test_nse_still_runs_when_bse_refuses(go, capsys):
    assert not go(everything() | {BSE: 403})
    assert "BSE: FAILED" in capsys.readouterr().out
    assert len(list(go.folder.rglob("*.zip"))) == 3


@pytest.mark.parametrize("answer", [b"<html></html>", b'{"Message":"error"}', b"Code,Name\n"])
def test_bse_answers_that_are_not_a_list_are_not_saved(go, answer):
    assert not go(everything() | {BSE: answer})
    assert not list(go.folder.rglob("*.csv"))


def test_another_days_zip_is_not_saved(go):
    assert not go(everything() | {actions.nse_url(DAYS[1]): pr_zip(DAYS[0])})
    assert len(list(go.folder.rglob("*.zip"))) == 2


def test_nse_refusal_stops(go):
    with pytest.raises(LoadError, match="stopped at 2026-12-21"):
        go(everything() | {actions.nse_url(DAYS[0]): 403})
