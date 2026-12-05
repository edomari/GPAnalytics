"""Session documents and conditions, team matching on rider cards, event photo order."""
from models.data_processor import _fill_team_visuals, _same_team
from utils.events import _photo_candidates
from utils.riders import Rider
from utils.sessions import format_conditions, session_file_urls


def test_session_files_grand_prix_shape():
    files = {
        "analysis": {"url": "https://x/Analysis.pdf", "menu_position": 2},
        "classification": {"url": "https://x/Classification.pdf", "menu_position": 1},
        "empty": {"url": "", "menu_position": 3},
    }
    assert session_file_urls(files) == [("https://x/Classification.pdf", 1), ("https://x/Analysis.pdf", 2)]


def test_session_files_test_shape():
    # Test sessions give bare URLs: API order is kept
    files = {"classification": "https://x/Classification.pdf", "analysis": "https://x/Analysis.pdf"}
    assert [url for url, _ in session_file_urls(files)] == ["https://x/Classification.pdf", "https://x/Analysis.pdf"]


def test_format_conditions():
    raw = {"track": "Dry", "air": "35º", "humidity": "42%", "ground": "55º", "weather": "Partly-Cloudy"}
    assert format_conditions(raw) == {
        "track": "Dry", "weather": "Partly cloudy", "air": "35°", "ground": "55°", "humidity": "42%"}
    assert format_conditions({}) == {}


def test_same_team():
    assert _same_team("Repsol Honda Team", "Honda HRC Castrol")          # renamed
    assert _same_team("Mission Winnow Ducati", "Ducati Lenovo Team")     # renamed
    assert _same_team("Alma Pramac Racing", "Prima Pramac Racing")       # renamed
    assert not _same_team("Avintia Blusens", "Honda HRC Castrol")        # wrong link
    assert not _same_team("Aprilia Factory Racing", "Red Bull KTM Factory Racing")
    assert _same_team("", "Honda HRC Castrol")                           # unknown


def rider(uuid, team):
    return Rider(id=uuid, number="", constructor="", team=team, surname=uuid, name="X", nationality="")


def test_fill_team_visuals():
    lorenzo = {"team_name": "Yamaha Factory Racing", "team_color": "#0c368c", "team_text_color": "#fff",
               "team_bg": "bg.png", "photo": "l.png"}
    aoyama = {"team_name": "Honda HRC Castrol", "team_color": "#e50000", "team_text_color": "#fff",
              "team_bg": "hrc.png", "photo": "a.png"}
    visuals = {"lorenzo": lorenzo, "nakasuga": {"photo": "n.png"}, "aoyama": aoyama}
    riders = [rider("lorenzo", "Yamaha Factory Racing"), rider("nakasuga", "Yamaha Factory Racing"),
              rider("aoyama", "Avintia Blusens")]

    filled = _fill_team_visuals(riders, visuals)

    # Replacement rider without a profile team: name from the entry list, style from his teammate
    assert filled["nakasuga"]["team_name"] == "Yamaha Factory Racing"
    assert filled["nakasuga"]["team_bg"] == "bg.png"
    # Profile linked to the wrong team: its style is dropped, the entered name is shown
    assert filled["aoyama"]["team_name"] == "Avintia Blusens"
    assert "team_bg" not in filled["aoyama"] and filled["aoyama"]["photo"] == "a.png"
    # The cached input dicts are left untouched
    assert visuals["nakasuga"] == {"photo": "n.png"} and aoyama["team_bg"] == "hrc.png"


def test_photo_candidates_order():
    assets = [
        {"type": "TOP", "path": "top@2x.jpg", "quality": "@2x"},
        {"type": "TOP", "path": "top@4x.jpg", "quality": "@4x"},
        {"type": "BACKGROUND", "path": "bg.jpg"},
        {"type": "FLAG", "path": "flag.svg"},
    ]
    assert _photo_candidates(assets) == [("bg.jpg", "BACKGROUND"), ("top@4x.jpg", "TOP"), ("top@2x.jpg", "TOP")]
