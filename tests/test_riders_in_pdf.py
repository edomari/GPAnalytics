"""Finding each rider's block in the analysis PDF text (real header shapes)."""
from models.data_processor import SessionAnalyzer, rider_blocks
from utils.riders import Rider


def rider(name, surname):
    return Rider(id=surname.lower(), number="", constructor="", team="", surname=surname, name=name, nationality="")


def locate(text, *riders):
    return [name for _, name in SessionAnalyzer._locate_riders(text, list(riders))]


def test_header_shapes():
    text = "\n".join([
        "Repsol Honda Team SPADani PEDROSA1st",            # glued nationality and position
        "1'59.6931 36.967 28.937 25.482 28.307",
        "Yamaha Factory Raci JPNKatsuyuki NAKASU2nd",      # surname cut, position glued (2012)
        "1'55.2841 31.891 29.217 26.100 216.7 28.076",
        "Prima Pramac Yamaha TURToprak RAZGATLIOGL",       # surname cut at end of line (2026 test)
        "1'31.000 1 20.000 24.000 22.000 320.0 24.000",
        "Pertamina Enduro VR46 ITAFabio DI GIANNANTON",    # multi-word surname, cut
        "1'32.000 1 20.000 24.000 22.000 320.0 24.000",
    ])
    found = locate(
        text,
        rider("Daniel", "Pedrosa"),                         # "Dani" in the PDF
        rider("Katsuyuki", "Nakasuga"),
        rider("Toprak", "Razgatlioglu"),
        rider("Fabio", "Di Giannantonio"),
    )
    assert found == ["Daniel Pedrosa", "Katsuyuki Nakasuga", "Toprak Razgatlioglu", "Fabio Di Giannantonio"]


def test_first_name_must_start_a_word():
    # "Augusto FERNANDEZ" must not be taken for "Raul FERNANDEZ" via "Au..."
    text = "Team ESPAugusto FERNANDEZ1st\n1'30.000 1 20.000 24.000 22.000 320.0 24.000"
    assert locate(text, rider("Raul", "Fernandez")) == []


def test_unnamed_rider_laps_are_not_merged():
    # 2021 Qatar shakedown: anonymous "Yamaha TEST2" between two known riders
    text = "\n".join([
        "Honda Test Team GERStefan BRADL1st Runs=1 Total laps=2 Full laps=2",
        "1'57.5932 26.512 31.480 30.033 329.2 29.568",
        "2'08.5883 32.761 32.343 30.298 135.1 33.186",
        "Yamaha Test TeamYamaha TEST22nd Runs=1 Total laps=2 Full laps=2",
        "1'58.0001 26.000 31.000 30.000 329.0 29.000",
        "1'58.5002 26.000 31.000 30.000 329.0 29.000",
        "Avintia Esponsorama ITAEnea BASTIANINI3rd Runs=1 Total laps=1 Full laps=1",
        "1'59.0001 26.000 31.000 30.000 329.0 29.000",
    ])
    positions = SessionAnalyzer._locate_riders(text, [rider("Stefan", "Bradl"), rider("Enea", "Bastianini")])
    laps = {name: SessionAnalyzer._extract_laps(block)["times"] for name, block in rider_blocks(text, positions)}
    assert laps == {"Stefan Bradl": ["1:57.593", "2:08.588"], "Enea Bastianini": ["1:59.000"]}


def test_blocks_without_headers_run_to_next_rider():
    # Old race PDFs have no "Runs=" headers: a block ends at the next located rider
    text = "SPAMarc MARQUEZ1st\n1'40.0001 a\n1'41.0002 b\nITAAndrea DOVIZIOSO2nd\n1'42.0001 c"
    positions = SessionAnalyzer._locate_riders(text, [rider("Marc", "Marquez"), rider("Andrea", "Dovizioso")])
    assert [(name, block.count("'")) for name, block in rider_blocks(text, positions)] == [
        ("Marc Marquez", 2), ("Andrea Dovizioso", 1)]
