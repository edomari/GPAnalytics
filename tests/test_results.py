"""Race classification gaps (API response mocked)."""
import pytest

from utils import results
from utils.results import get_race_classification, race_time_to_seconds


@pytest.mark.parametrize("value, seconds", [
    ("40:53.148", 2453.148),
    ("1:02:03.456", 3723.456),
    ("", None),
    ("DNF", None),
])
def test_race_time_to_seconds(value, seconds):
    if seconds is None:
        assert race_time_to_seconds(value) is None
    else:
        assert race_time_to_seconds(value) == pytest.approx(seconds)


def entry(uuid, position, laps, time="", first="0", lap="0", status="INSTND"):
    return {"rider": {"riders_id": uuid}, "position": position, "total_laps": laps, "time": time,
            "status": status, "gap": {"first": first, "lap": lap}}


@pytest.fixture
def classification(monkeypatch):
    def install(entries):
        monkeypatch.setattr(results, "get_json", lambda url: {"classification": entries})
        return get_race_classification("session")
    return install


def test_gaps(classification):
    result = classification([
        entry("a", 1, 26, "39:36.270"),
        entry("b", 2, 26, "39:38.266", first="1.996"),
        entry("c", 3, 26, "39:41.000", first="4.730"),
        entry("d", 4, 25, "39:40.000", lap="1"),
        entry("e", None, 10, status="OUTSTND"),
    ])
    assert result["a"]["gap_first"] == "" and result["a"]["gap_prev"] == ""
    assert (result["b"]["gap_first"], result["b"]["gap_prev"]) == ("+1.996", "+1.996")
    assert (result["c"]["gap_first"], result["c"]["gap_prev"]) == ("+4.730", "+2.734")
    assert (result["d"]["gap_first"], result["d"]["gap_prev"]) == ("+1 Lap", "+1 Lap")
    assert result["e"]["position"] is None and result["e"]["gap_first"] == ""


def test_unparseable_gap_does_not_crash(classification):
    # Before the fix, a non-numeric gap with no lap count raised a TypeError
    result = classification([entry("a", 1, 26, "39:36.270"), entry("b", 2, 26, "", first="n/a")])
    assert result["b"]["gap_first"] == ""


def test_api_error_gives_empty_result(monkeypatch):
    def fail(url):
        raise OSError("down")
    monkeypatch.setattr(results, "get_json", fail)
    assert get_race_classification("session") == {}


def test_is_race_session():
    from utils.results import is_race_session
    for t in ("RAC", "SPR", "RAC1", "rac"):
        assert is_race_session(t)
    for t in ("FP1", "FP", "PR", "Q2", "QP", "QP1", "WUP", ""):
        assert not is_race_session(t)
