from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from quoteshop import config, limits
from quoteshop.api import app
from quoteshop.extract import load_mock_spec
from quoteshop.limits import LimitReached, count_drawing, visitor

SAMPLE = (config.FIXTURES_DIR / "sample_bracket.pdf").read_bytes()
PDF = SAMPLE + b"\n"  # any other upload: the sample itself has a saved reading


@pytest.fixture(autouse=True)
def small_limits(monkeypatch, tmp_path):
    monkeypatch.setenv("QUOTESHOP_MOCK", "1")
    monkeypatch.setattr("quoteshop.api.config.is_mock", lambda: False)
    monkeypatch.setattr("quoteshop.api.extract", lambda *a, **k: load_mock_spec())
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.setenv("QUOTESHOP_DAILY_PER_VISITOR", "2")
    monkeypatch.setenv("QUOTESHOP_DAILY_TOTAL", "3")
    monkeypatch.setenv("QUOTESHOP_TRUSTED_PROXIES", "1")
    monkeypatch.setattr(config, "USAGE_PATH", tmp_path / "usage.db")


def upload(address, name="b.pdf"):
    return TestClient(app).post("/api/extract", files={"file": (name, PDF)}, headers={"X-Forwarded-For": address})


def test_each_visitor_then_everyone():
    assert [upload("1.1.1.1").status_code for _ in range(3)] == [200, 200, 429]
    assert "limit of 2" in upload("1.1.1.1").json()["detail"]
    assert upload("2.2.2.2").status_code == 200  # refused uploads didn't use up the total
    r = upload("3.3.3.3")
    assert r.status_code == 429 and "tomorrow" in r.json()["detail"]


def test_faking_the_address_does_not_help():
    assert [upload(f"9.9.9.{i}, 1.1.1.1").status_code for i in range(3)] == [200, 200, 429]


def test_files_that_cannot_be_read_do_not_count():
    assert upload("1.1.1.1", "a.step").status_code == 422
    assert [upload("1.1.1.1").status_code for _ in range(2)] == [200, 200]


def test_resets_the_next_day(monkeypatch):
    class Clock(limits.datetime):
        day = 1

        @classmethod
        def now(cls, tz=None):
            return cls(2026, 1, cls.day, tzinfo=tz)

    monkeypatch.setattr(limits, "datetime", Clock)
    count_drawing("a"), count_drawing("a")
    with pytest.raises(LimitReached):
        count_drawing("a")
    Clock.day = 2
    count_drawing("a")


def test_simultaneous_uploads_cannot_slip_past():
    def one(i):
        try:
            count_drawing(str(i))
            return True
        except LimitReached:
            return False

    with ThreadPoolExecutor(10) as pool:
        assert sum(pool.map(one, range(20))) == 3


def test_visitor_address(monkeypatch):
    assert visitor(None) == "everyone"
    monkeypatch.setenv("QUOTESHOP_TRUSTED_PROXIES", "2")
    assert visitor("fake, real, proxy") == "real"
    assert visitor("only") == "everyone"
    monkeypatch.delenv("QUOTESHOP_TRUSTED_PROXIES")
    assert visitor("fake") == "everyone"  # nothing vouches for it
