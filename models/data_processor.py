"""
Extraction and analysis of lap times from MotoGP analysis PDFs.
"""
import bisect
import logging
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Optional, Tuple

from pypdf import PdfReader

from exceptions import DataNotFoundError
from utils import http_client
from utils.results import RACE_SESSION_TYPES, get_race_classification
from utils.riders import get_riders_info, get_riders_visuals

logger = logging.getLogger(__name__)

# Lap time in the minute'seconds.milliseconds format (e.g. 1'56.626), with an hours
# prefix when it's an hour or longer (e.g. 3:42'46.250: a long stop in the garage in a test)
_LAP_TIME_RE = re.compile(r"(?:(\d{1,2}):)?(\d{1,2})'(\d{2}\.\d{3})")

# Number of sectors (T1..T4) in a MotoGP analysis
SECTOR_COUNT = 4
# Lap number right after the lap time: glued ("1'54.9671 ...") or spaced ("2'00.529 1 ...")
_LAP_NUMBER_RE = re.compile(r"^\s*\d{1,3}(?=\s)")
# Top speed glued to the following sector ("345.027.634" -> "345.0 27.634")
_GLUED_SPEED_RE = re.compile(r"(\d{2,3}\.\d)(?=\d{1,2}\.\d{3})")
# A sector time: seconds ("28.615") or, after a long pit stop, minutes too ("2'34.760")
_SECTOR_RE = re.compile(r"^(?:(\d{1,2})')?(\d{1,2}\.\d{3})$")


# Top speed of the lap, in km/h: one decimal ("336.4"), unlike the sector times
_SPEED_RE = re.compile(r"^\d{2,3}\.\d$")


def _lap_line_tokens(rest: str) -> List[str]:
    """
    Splits the text after the lap time into its values, undoing the PDF's quirks:
    lap number glued to the time, speed glued to T4, "P" (pit lane) and "*" markers.
    """
    rest = _LAP_NUMBER_RE.sub("", rest, count=1)
    rest = _GLUED_SPEED_RE.sub(r"\1 ", rest)
    rest = re.sub(r"[P*]+", " ", rest)
    return rest.split()


def parse_speed(rest: str) -> Optional[float]:
    """
    The top speed of a lap (km/h, at the speed trap) from the text after the lap
    time on an analysis PDF line, or None if the line has none (e.g. a lap
    started in the pits, or old formats).
    """
    return next((float(t) for t in _lap_line_tokens(rest) if _SPEED_RE.match(t)), None)


# Tyre run header (2018+, MotoGP only): "Run # Front Tyre Rear Tyre 2 Slick-Soft Slick-Medium"
# (the run number may be glued: "Rear Tyre2")
_TYRE_RUN_RE = re.compile(r"Front\s*Tyre\s*Rear\s*Tyre\s*(\d+)\s*(\S+)\s+(\S+)")


def parse_tyre_run(line: str) -> Optional[dict]:
    """
    Parses a tyre run header line.

    :return: {'run': 2, 'front': 'Soft', 'rear': 'Medium', 'kind': 'Slick',
              'front_age': None, 'rear_age': None}, or None if the line isn't one.
              'kind' is Slick or Wet; compounds are None when not published ("--").
    """
    match = _TYRE_RUN_RE.search(line)
    if not match:
        return None
    run, front, rear = match.groups()

    def split(value: str):
        kind, _, compound = value.partition("-")
        return (kind.capitalize(), compound.capitalize()) if kind and compound else (None, None)

    front_kind, front_compound = split(front)
    rear_kind, rear_compound = split(rear)
    return {
        "run": int(run),
        "front": front_compound,
        "rear": rear_compound,
        "kind": rear_kind or front_kind,
        # Laps already on each tyre when the run started (0 = new), see parse_tyre_ages
        "front_age": None,
        "rear_age": None,
    }


def parse_tyre_ages(line: str) -> Optional[Tuple[Optional[int], Optional[int]]]:
    """
    Parses the line under a tyre run header: how many laps each tyre (front, rear)
    had when the run started. Variants: "New Tyre New Tyre", "Laps at start Laps at
    start 7 7", "Laps at startN New Tyre", and numbers glued together ("Laps at start
    Laps at start66" = 6 and 6).

    :return: (front, rear): 0 for a new tyre, the lap count, or None when used but
             the count can't be told apart; None if the line isn't an age line.
    """
    compact = re.sub(r"\s+", "", line)
    slots = re.findall(r"NewTyre|Lapsatstart", compact)
    if len(slots) != 2:
        return None
    numbers = [int(n) for n in re.findall(r"\d+", line)]
    used = [i for i, slot in enumerate(slots) if slot == "Lapsatstart"]
    if len(used) == 2 and len(numbers) == 1:
        # Two counts glued together: only split them when unambiguous ("66", "1212")
        digits = str(numbers[0])
        half = len(digits) // 2
        if len(digits) % 2 == 0 and digits[:half] == digits[half:]:
            numbers = [int(digits[:half])] * 2
    ages: List[Optional[int]] = [0, 0]
    for slot_index in used:
        ages[slot_index] = None
    if len(numbers) == len(used):
        for slot_index, laps in zip(used, numbers, strict=True):
            ages[slot_index] = laps
    return ages[0], ages[1]


def parse_sectors(rest: str) -> List[Optional[str]]:
    """
    Parses the sector times that follow the lap time on an analysis PDF line.

    The line holds T1 T2 T3, the top speed (one decimal, sometimes glued to T4 or
    missing), an optional "P" (pit lane) and T4, plus cancellation markers ("*").
    Laps cut short (e.g. entering the pits) may have fewer sectors: the missing
    ones are returned as None.

    :param rest: The text of the line after the lap time.
    :return: SECTOR_COUNT sector strings ("28.615" or "2:34.760") or None.
    """
    sectors: List[Optional[str]] = []
    for token in _lap_line_tokens(rest):
        match = _SECTOR_RE.match(token)
        if match:
            minutes, seconds = match.groups()
            sectors.append(f"{minutes}:{seconds.zfill(6)}" if minutes else seconds)
    sectors = sectors[:SECTOR_COUNT]
    return sectors + [None] * (SECTOR_COUNT - len(sectors))


# Old test results file name: <year>_<event>_<document>[_<day>].pdf
_TEST_FILE_RE = re.compile(r"^(\d{4})_(.+?)_(?:analysis|classification|[a-z]+)(?:_\d+)?\.pdf$", re.IGNORECASE)


def parse_pdf_url(pdf_url: str) -> Tuple[int, str]:
    """
    Extracts the year and GP acronym from a results PDF URL,
    e.g. .../files/results/2026/THA/MotoGP/RAC/Analysis.pdf -> (2026, "THA").

    Tests up to ~2021 use a flat folder instead,
    e.g. .../files/testresults/2016_MotoGP_Test__Valencia_analysis_1.pdf -> (2016, "MotoGP Test Valencia").

    :raises DataNotFoundError: If the year or GP cannot be extracted from the URL.
    """
    parts = pdf_url.rstrip("/").split("/")
    try:
        if "testresults" in parts:
            file_name = parts[parts.index("testresults") + 1]
            match = _TEST_FILE_RE.match(file_name)
            if not match:
                raise ValueError(file_name)
            return int(match.group(1)), " ".join(match.group(2).replace("_", " ").split())
        idx = parts.index("results")
        return int(parts[idx + 1]), parts[idx + 2]
    except (ValueError, IndexError) as exc:
        raise DataNotFoundError(f"Unable to extract year/GP from URL: {pdf_url}") from exc


def _strip_accents(value: str) -> str:
    """
    Removes diacritics (e.g. 'Raúl' -> 'Raul') so API and PDF spellings compare equal.
    Length-preserving (one char in, one char out), so positions found in the
    result are valid in the original text too.
    """
    out = []
    for c in value:
        decomposed = unicodedata.normalize("NFD", c)
        out.append(decomposed[0] if len(decomposed) > 1 and all(
            unicodedata.combining(x) for x in decomposed[1:]) else c)
    return "".join(out)


def _rider_patterns(rider) -> List[re.Pattern]:
    """
    Builds the regexes that locate a rider's header in the analysis PDF, strictest first.

    Headers look like "SPARaul FERNANDEZ22nd" or "SPA Raul FERNANDEZ": the first name
    is capitalised (case-sensitive match) and must start a word, i.e. not be preceded
    by a lowercase letter. This stops "Au...FERNANDEZ" (Augusto) matching inside
    "Raul FERNANDEZ". The surname is matched case-insensitively, since the PDF upper-cases it.
    """
    name = _strip_accents(rider.name).strip()
    surname = _strip_accents(rider.surname).strip()
    if not name or not surname:
        return []

    start = r"(?<![a-z])"
    surname_re = r"\s+".join(re.escape(part) for part in surname.split())
    first_surname = re.escape(surname.split()[0])

    return [
        # Full first name + full surname, on the same line
        re.compile(rf"{start}{re.escape(name)}[^\S\n]+(?i:{surname_re})(?![a-z])"),
        # Fallback for name variants (e.g. "Alex" vs "Alexander"): first-name prefix
        # + first surname word, still on the same line
        re.compile(rf"{start}{re.escape(name[:2])}[^\n]*?(?i:{first_surname})(?![a-z])"),
        # Long names are cut short in some headers, either at the end of the line
        # ("Toprak RAZGATLIOGL") or right before the glued position ("Katsuyuki NAKASU2nd"):
        # full first name + the first letters of the surname, in capitals as printed
        re.compile(rf"{start}{re.escape(name)}[^\S\n]+(?i:{re.escape(surname[:4])})[A-Z]*(?![a-z])"),
    ]


def rider_blocks(text: str, positions: List[Tuple[int, str]]) -> List[Tuple[str, str]]:
    """
    Cuts the PDF text into one block per located rider.

    A block runs from the rider's header to the next located rider; where the PDF
    has rider headers ("1st Runs=10 Total laps=52 ...": practice, tests, recent
    races), it also stops at the next header, so the laps of a rider we couldn't
    name (e.g. "Yamaha TEST1" in tests) aren't added to the previous rider.

    :param text: The PDF text.
    :param positions: (position, full_name) pairs sorted by position (see _locate_riders).
    :return: (full_name, block text) pairs, in PDF order.
    """
    header_marks = [m.start() for m in re.finditer(r"Runs=", text)]
    blocks = []
    for i, (start, name) in enumerate(positions):
        end = positions[i + 1][0] if i + 1 < len(positions) else len(text)
        # The rider's own header is the first one after the name; stop at the one after
        following = bisect.bisect_right(header_marks, start)
        if following + 1 < len(header_marks):
            end = min(end, header_marks[following + 1])
        blocks.append((name, text[start:end]))
    return blocks


_TEAM_STYLE_KEYS = ("team_color", "team_text_color", "team_bg")

# Words that say nothing about which team it is ("Yamaha Factory Racing" vs "Ducati Team")
_GENERIC_TEAM_WORDS = {
    "team", "racing", "factory", "motogp", "moto", "gp", "official", "the", "with", "by",
    "and", "de", "di", "mgp", "moto2", "moto3", "motoe",
}


def _team_words(name: str) -> set:
    """The distinctive words of a team name, lower-cased ("Repsol Honda Team" -> {"repsol", "honda"})."""
    return {w for w in re.findall(r"[a-z]+", (name or "").lower()) if w not in _GENERIC_TEAM_WORDS}


def _same_team(entry_team: str, profile_team: str) -> bool:
    """
    Whether the profile's team plausibly is the team entered at the event. Renamed
    teams keep a word ("Repsol Honda Team" / "Honda HRC Castrol", "Mission Winnow
    Ducati" / "Ducati Lenovo Team"); wrong links don't ("Avintia Blusens" / "Honda HRC
    Castrol"). Unknown on either side counts as a match.
    """
    entry_words, profile_words = _team_words(entry_team), _team_words(profile_team)
    if not entry_words or not profile_words:
        return True
    return bool(entry_words & profile_words)


def _fill_team_visuals(riders, visuals_by_uuid: dict) -> dict:
    """
    Sets each rider's team as entered for this event, and fixes its visuals.

    - Name: the entry list's, when there is one. The rider profile links every past
      season to the team as it is today ("Repsol Honda Team" 2012 -> "Honda HRC Castrol")
      and some links are plain wrong, while the entry list has the name of that weekend.
    - Colours and background: the profile's, unless its team clearly isn't the one
      entered (see _same_team; e.g. Hiroshi Aoyama, Avintia Blusens in 2012, is linked
      to Honda HRC): then they are dropped. Riders left without any (also replacements
      and wildcards with "team": null, e.g. Katsuyuki Nakasuga at Valencia 2012) take
      them from a rider entered for the same team at this event.

    :param riders: The event's riders (with their entry-list team).
    :param visuals_by_uuid: rider UUID -> visuals, from get_riders_visuals (not modified:
        those dicts are cached).
    :return: A new rider UUID -> visuals mapping.
    """
    completed = dict(visuals_by_uuid)
    for rider in riders:
        visuals = dict(visuals_by_uuid.get(rider.id) or {})
        if rider.team and not _same_team(rider.team, visuals.get("team_name", "")):
            logger.debug("Profile team %r isn't %r for %s: dropping its style",
                         visuals.get("team_name"), rider.team, rider.full_name)
            for key in _TEAM_STYLE_KEYS:
                visuals.pop(key, None)
        if rider.team:
            visuals["team_name"] = rider.team
        if visuals and rider.id:
            completed[rider.id] = visuals

    team_style: Dict[str, Dict[str, str]] = {}
    for rider in riders:
        visuals = completed.get(rider.id) or {}
        if not (rider.team and visuals.get("team_color")):
            continue
        style = {k: visuals.get(k, "") for k in _TEAM_STYLE_KEYS}
        # Prefer a teammate whose style includes the background picture
        if rider.team not in team_style or (style["team_bg"] and not team_style[rider.team]["team_bg"]):
            team_style[rider.team] = style

    for rider in riders:
        current = completed.get(rider.id)
        if current is not None and not current.get("team_color") and rider.team in team_style:
            completed[rider.id] = {**current, **team_style[rider.team]}
    return completed


class SessionAnalyzer:
    """
    Analyzer dedicated to a single MotoGP session.
    Maintains state (URL, ID) to avoid repeatedly passing parameters.
    """

    def __init__(self, pdf_url: str, event_id: str, category_id: str, session_type: str, session_id: str = "",
                 is_test: bool = False):
        self.pdf_url = pdf_url
        # Tests: test riders aren't in the entry list, and slow laps (garage,
        # out laps) are excluded from the pace by default (see the page)
        self.is_test = is_test
        self.event_id = event_id
        self.category_id = category_id
        self.session_type = session_type
        self.session_id = session_id

        # Immediately extract the year and GP, and save them as instance state
        self.year, self.gp_name = self._parse_url()

    def _parse_url(self) -> Tuple[int, str]:
        """Extracts the year and GP acronym from self.pdf_url (see parse_pdf_url)."""
        return parse_pdf_url(self.pdf_url)

    def _extract_all_text(self) -> str:
        """
        Extracts and cleans all raw text from the PDF.

        :return: The cleaned extracted text.
        :rtype: str
        :raises DataNotFoundError: If no PDF is available at the provided URL.
        """
        pdf_data = http_client.get_pdf_data(self.pdf_url)
        if not pdf_data:
            raise DataNotFoundError(
                f"No PDF available at URL: {self.pdf_url}"
            )

        reader = PdfReader(pdf_data)
        text = "\n".join(page.extract_text() for page in reader.pages)

        # Removes rows containing 'Fastest Lap' and page indications
        text = re.sub(r"^.*Fastest Lap.*$", "", text, flags=re.MULTILINE)
        text = re.sub(r"Page \d+ of \d+.*$", "", text, flags=re.MULTILINE)

        return text

    @staticmethod
    def _extract_laps(text_block: str) -> dict:
        """
        Extracts the laps of a rider's text block, line by line.

        The first time on a line (e.g. 1'56.626) is the lap time, even when the lap
        number is concatenated to the milliseconds (e.g. 1'56.9737); the sector times
        and the top speed follow it (see parse_sectors, parse_speed). From 2018,
        MotoGP analyses also list the tyres of each run (see parse_tyre_run): the
        laps below a run header belong to that run.

        :param text_block: The raw text block for a specific rider.
        :return: {'times': ["1:56.626", ...], 'sectors': [[T1..T4], ...],
                  'speeds': [336.4 | None, ...], 'runs': [run dicts],
                  'lap_runs': [index in 'runs' | None, ...]} (one entry per lap).
        """
        laps: Dict[str, list] = {"times": [], "sectors": [], "speeds": [], "runs": [], "lap_runs": []}
        expect_ages = False
        for line in text_block.splitlines():
            run = parse_tyre_run(line)
            if run:
                laps["runs"].append(run)
                expect_ages = True
                continue
            if expect_ages:
                expect_ages = False
                ages = parse_tyre_ages(line)
                if ages:
                    laps["runs"][-1]["front_age"], laps["runs"][-1]["rear_age"] = ages
                    continue
            match = _LAP_TIME_RE.search(line)
            if match:
                hours, minutes, seconds = match.groups()
                rest = line[match.end():]
                laps["times"].append(f"{hours}:{minutes.zfill(2)}:{seconds}" if hours else f"{minutes}:{seconds}")
                laps["sectors"].append(parse_sectors(rest))
                laps["speeds"].append(parse_speed(rest))
                laps["lap_runs"].append(len(laps["runs"]) - 1 if laps["runs"] else None)

        return laps

    @staticmethod
    def _locate_riders(text: str, riders) -> List[Tuple[int, str]]:
        """
        Finds where each rider's block starts in the PDF text.

        Every rider is first tried with the strict pattern; looser patterns are used only
        for riders still unresolved, and never on a header already claimed by another
        rider, so two riders can't share the same block.

        :return: (position, full_name) pairs sorted by position.
        """
        text = _strip_accents(text)
        patterns = {rider.full_name: _rider_patterns(rider) for rider in riders}
        found: dict = {}
        claimed_lines: set = set()

        def line_of(pos: int) -> int:
            return text.count("\n", 0, pos)

        for level in range(max((len(p) for p in patterns.values()), default=0)):
            for rider in riders:
                if rider.full_name in found or len(patterns[rider.full_name]) <= level:
                    continue
                for match in patterns[rider.full_name][level].finditer(text):
                    line = line_of(match.start())
                    if line not in claimed_lines:
                        found[rider.full_name] = match.start()
                        claimed_lines.add(line)
                        break

        for rider in riders:
            if rider.full_name not in found:
                logger.debug("Rider not found in PDF: %s", rider.full_name)

        return sorted(((pos, name) for name, pos in found.items()), key=lambda item: item[0])

    def process_data(self) -> dict:
        """
        Main public method.
        Manages the data extraction flow and returns the results dictionary.

        :return: A dictionary containing the parsed session data and rider lap times.
        :rtype: dict
        :raises DataNotFoundError: If the entry list is unavailable for the event.
        """
        # The PDF (download + parse) and the rider API calls are independent:
        # run them at the same time instead of one after the other.
        is_race = self.session_type in RACE_SESSION_TYPES
        with ThreadPoolExecutor(max_workers=2) as pool:
            text_future = pool.submit(self._extract_all_text)
            # Races: official finishing order and gaps (total times aren't in the analysis)
            classification_future = pool.submit(
                get_race_classification, self.session_id
            ) if is_race else None

            riders = get_riders_info(self.event_id, self.category_id, self.session_id, self.year,
                                     include_classified=self.is_test)
            # All profiles are fetched in parallel, while the PDF is still being parsed
            visuals_by_uuid = _fill_team_visuals(riders, get_riders_visuals((r.id for r in riders), self.year))

            text = text_future.result()
            classification = classification_future.result() if classification_future else {}

        if not riders:
            raise DataNotFoundError(
                f"No entry list available for the event {self.gp_name} {self.year}"
            )

        # Map full_name → rider UUID to fetch visuals
        rider_uuid_by_name = {rider.full_name: rider.id for rider in riders}

        # 1. Find the riders' positions within the text
        pilot_positions = self._locate_riders(text, riders)

        # 2. Extract lap times and visuals for each rider
        pilots_data = []
        for name, pilot_block in rider_blocks(text, pilot_positions):
            laps = self._extract_laps(pilot_block)

            if laps["times"]:
                rider_uuid = rider_uuid_by_name.get(name, "")
                visuals = visuals_by_uuid.get(rider_uuid, {})
                speeds = [s for s in laps["speeds"] if s is not None]
                pilots_data.append({
                    "name":    name,
                    "times":   laps["times"],
                    "sectors": laps["sectors"],
                    # Speed-trap speed of each lap (km/h, None if missing) and the best of them
                    "speeds":  laps["speeds"],
                    "top_speed": max(speeds) if speeds else None,
                    # Tyre runs (2018+ MotoGP; [] otherwise) and the run of each lap
                    "runs":    laps["runs"],
                    "lap_runs": laps["lap_runs"],
                    "visuals": visuals,
                    # Race only: position, status and gaps (None if unavailable)
                    "result":  classification.get(rider_uuid),
                })

        return {
            "year": self.year,
            "gp_name": self.gp_name,
            "session_type": self.session_type,
            "is_race": is_race,
            "is_test": self.is_test,
            # Highest speed-trap speed of the session (to highlight it), or None
            "top_speed": max((p["top_speed"] for p in pilots_data if p["top_speed"]), default=None),
            "pilots": pilots_data
        }
