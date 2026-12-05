"""Parsing of analysis PDF lines: lap times, sectors, top speed, tyre runs, file URLs."""
import pytest

from exceptions import DataNotFoundError
from models.data_processor import (
    SessionAnalyzer,
    parse_pdf_url,
    parse_sectors,
    parse_speed,
    parse_tyre_ages,
    parse_tyre_run,
)

# Text after the lap time on real analysis PDF lines, across layouts
LINES = {
    # 2026: lap number spaced, speed spaced
    "spaced": (" 1 15.389 27.397 23.345 299.1 24.422 ", ["15.389", "27.397", "23.345", "24.422"], 299.1),
    # Up to ~2025: lap number glued to the milliseconds ("1'32.1782 ...")
    "glued_lap": ("2 20.873 24.841 22.047 322.8 24.417", ["20.873", "24.841", "22.047", "24.417"], 322.8),
    # Speed glued to T4
    "glued_speed": ("2 20.891 24.763 22.168 318.925.297", ["20.891", "24.763", "22.168", "25.297"], 318.9),
    # In-lap: "P" (pit lane) before T4, spaced or glued
    "pit_spaced": ("7 22.481 28.743 22.522 250.5 P 38.405", ["22.481", "28.743", "22.522", "38.405"], 250.5),
    "pit_glued": ("6 30.247 24.865 26.777 310.5P 31.143", ["30.247", "24.865", "26.777", "31.143"], 310.5),
    # First lap out of the garage: no speed
    "no_speed": ("1 23.578 26.670 23.485 24.874", ["23.578", "26.670", "23.485", "24.874"], None),
}


@pytest.mark.parametrize("rest, sectors, speed", LINES.values(), ids=LINES.keys())
def test_sectors_and_speed(rest, sectors, speed):
    assert parse_sectors(rest) == sectors
    assert parse_speed(rest) == speed


def test_sectors_long_stop_and_missing():
    # After a long pit stop a sector has minutes; a lap cut short has fewer sectors
    assert parse_sectors("8 2'34.760 26.919 22.685 320.4 24.549") == ["2:34.760", "26.919", "22.685", "24.549"]
    assert parse_sectors("unfinished 21.400 25.309") == ["21.400", "25.309", None, None]


@pytest.mark.parametrize("line, expected", [
    ("Run # Front Tyre Rear Tyre 1 Slick-Soft Slick-Medium ", ("Soft", "Medium", "Slick", 1)),
    ("Run # Front Tyre Rear Tyre2 Wet-Medium Wet-Medium", ("Medium", "Medium", "Wet", 2)),
    ("Run # Front Tyre Rear Tyre3 -- --", (None, None, None, 3)),
])
def test_tyre_run(line, expected):
    run = parse_tyre_run(line)
    assert (run["front"], run["rear"], run["kind"], run["run"]) == expected


def test_tyre_run_rejects_other_lines():
    assert parse_tyre_run("1'30.172 2 18.485 25.803 22.061 336.4 23.823") is None


@pytest.mark.parametrize("line, ages", [
    ("New Tyre New Tyre", (0, 0)),
    ("Laps at start Laps at start 7 7", (7, 7)),
    ("Laps at start Laps at start12 12", (12, 12)),
    ("Laps at start Laps at start66", (6, 6)),        # glued, unambiguous
    ("Laps at start Laps at start67", (None, None)),  # glued, ambiguous: "used"
    ("Laps at start5New Tyre", (5, 0)),
    ("Laps at start5 N e w  T y r e", (5, 0)),
    ("1'30.0 2 18.4", None),
])
def test_tyre_ages(line, ages):
    assert parse_tyre_ages(line) == ages


# A 2026-layout rider block with two tyre runs
BLOCK_2026 = """72 Aprilia Racing
ITA Marco BEZZECCHI
1st
Runs=2 Total laps=4 Full laps=3
APRILIA
Run # Front Tyre Rear Tyre 1 Slick-Soft Slick-Medium
New Tyre New Tyre
1'49.748 1 15.389 27.397 23.345 299.1 24.422
1'30.172 2 18.485 25.803 22.061 336.4 23.823
Run # Front Tyre Rear Tyre 2 Slick-Soft Slick-Medium
Laps at start Laps at start 2 2
8'12.111 3 15.242 26.919 22.685 320.4 24.549
1'29.899 4 18.417 25.643 22.035 340.6 23.804
"""


def test_extract_laps_with_tyre_runs():
    laps = SessionAnalyzer._extract_laps(BLOCK_2026)
    assert laps["times"] == ["1:49.748", "1:30.172", "8:12.111", "1:29.899"]
    assert laps["speeds"] == [299.1, 336.4, 320.4, 340.6]
    assert laps["lap_runs"] == [0, 0, 1, 1]
    assert [(r["run"], r["front_age"], r["rear_age"]) for r in laps["runs"]] == [(1, 0, 0), (2, 2, 2)]
    assert laps["sectors"][1] == ["18.485", "25.803", "22.061", "23.823"]


def test_extract_laps_hour_long_lap():
    # Garage time over an hour in a test: "3:42'46.250" with the lap number glued
    laps = SessionAnalyzer._extract_laps(
        "3:42'46.2501 23.578 26.670 23.485 24.874\n"
        "1'32.1782 20.873 24.841 22.047 322.8 24.417"
    )
    assert laps["times"] == ["3:42:46.250", "1:32.178"]
    assert laps["lap_runs"] == [None, None]


@pytest.mark.parametrize("url, expected", [
    ("https://resources.motogp.com/files/results/2026/THA/MotoGP/RAC/Analysis.pdf", (2026, "THA")),
    ("https://resources.motogp.com/files/results/2026/VC1/MotoGP/FP1/Analysis.pdf", (2026, "VC1")),
    ("https://resources.motogp.com/files/testresults/2016_MotoGP_Test__Valencia_analysis_1.pdf",
     (2016, "MotoGP Test Valencia")),
    ("https://resources.motogp.com/files/testresults/2021_QATAR_MotoGP____SHAKEDOWN_TEST_analysis_1.pdf",
     (2021, "QATAR MotoGP SHAKEDOWN TEST")),
])
def test_parse_pdf_url(url, expected):
    assert parse_pdf_url(url) == expected


def test_parse_pdf_url_invalid():
    with pytest.raises(DataNotFoundError):
        parse_pdf_url("https://resources.motogp.com/files/other/Analysis.pdf")
