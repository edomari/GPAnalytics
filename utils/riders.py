"""
Extraction of the entry list (registered riders) via the MotoGP API (PulseLive).
"""
import functools
import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Dict, Iterable, List

import requests

from config import config
from utils.http_client import POOL_SIZE, get_json

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Rider:
    """
    Represents a rider entered in an event.
    """
    id: str
    number: str
    constructor: str
    team: str
    surname: str
    name: str
    nationality: str

    @property
    def full_name(self) -> str:
        """
        Gets the rider's full name.

        :return: The combined name and surname, stripped of extra spaces.
        :rtype: str
        """
        return f"{self.name} {self.surname}".strip()


def get_riders_info(event_id: str, category_id: str, session_id: str = "", year: int = 0,
                    include_classified: bool = False) -> List[Rider]:
    """
    Retrieves the entry list for a specific event and category.

    Strategy:
    1. Tries the v2/entries endpoint (complete entry data).
    2. If no riders are found, falls back to the v1 classification endpoint
       (available for older sessions or when entries are not populated).

    :param event_id: The UUID of the event.
    :type event_id: str
    :param category_id: The UUID of the category.
    :type category_id: str
    :param session_id: The UUID of the session (required for fallback).
    :type session_id: str
    :param year: The season year (required for fallback).
    :type year: int
    :param include_classified: Also add the session's classified riders missing from the
        entry list (tests: test riders and guests ride without being entered).
    :return: A list of Rider objects, or an empty list if both endpoints fail.
    :rtype: list
    """
    riders = _get_riders_from_entries(event_id, category_id)
    if riders and include_classified:
        entered = {r.id for r in riders}
        riders += [r for r in _get_riders_from_classification(session_id, year) if r.id not in entered]
    if riders:
        return riders

    logger.info(
        "Empty entries for event %s — trying classification fallback (session %s)",
        event_id, session_id,
    )
    return _get_riders_from_classification(session_id, year)


def _get_riders_from_entries(event_id: str, category_id: str) -> List[Rider]:
    """
    Attempts to fetch riders from the v2/entries endpoint.

    :param event_id: The UUID of the event.
    :type event_id: str
    :param category_id: The UUID of the category.
    :type category_id: str
    :return: A list of Rider objects found (empty list if the request fails).
    :rtype: list
    """
    url = f"{config.API_ENTRIES_URL}?categoryId={category_id}&eventId={event_id}"
    try:
        data = get_json(url)
    except Exception as e:
        logger.error("Error fetching v2 entry list: %s", e)
        return []

    riders: List[Rider] = []
    for entry in data.get("entry", []):
        rider_data = entry.get("rider", {})
        full_name = rider_data.get("full_name", "").strip()
        if not full_name:
            continue

        name_parts = full_name.split(" ", 1)
        name = name_parts[0]
        surname = name_parts[1] if len(name_parts) > 1 else ""

        riders.append(Rider(
            id=entry.get("rider", {}).get("riders_id", ""),
            number=str(entry.get("number", rider_data.get("number", ""))),
            constructor=entry.get("constructor", {}).get("name", ""),
            team=entry.get("team_name", ""),
            surname=surname,
            name=name,
            nationality=rider_data.get("country", {}).get("iso", ""),
        ))
    return riders


def _get_riders_from_classification(session_id: str, year: int) -> List[Rider]:
    """
    Fallback method: extracts rider names from the v1 classification endpoint.

    :param session_id: The UUID of the session.
    :type session_id: str
    :param year: The season year.
    :type year: int
    :return: A list of Rider objects extracted from the classification (empty list if it fails).
    :rtype: list
    """
    if not session_id:
        logger.warning("Missing session_id: unable to use classification fallback")
        return []

    url = f"{config.API_BASE_URL}/results/session/{session_id}/classification"
    try:
        try:
            data = get_json(url)
        except requests.exceptions.HTTPError as e:
            # Test sessions answer 400 unless asked with ?test=true
            if e.response is None or e.response.status_code != 400:
                raise
            data = get_json(url + "?test=true")
    except Exception as e:
        logger.error("Error in classification fallback (session %s): %s", session_id, e)
        return []

    riders: List[Rider] = []
    for entry in data.get("classification") or []:
        rider_data = entry.get("rider") or {}
        full_name = (rider_data.get("full_name") or "").strip()
        if not full_name:
            continue

        name_parts = full_name.split(" ", 1)
        name = name_parts[0]
        surname = name_parts[1] if len(name_parts) > 1 else ""

        # Old test classifications have null constructor/team/country fields
        riders.append(Rider(
            id=rider_data.get("riders_id") or "",
            number=str(rider_data.get("number") or ""),
            constructor=(entry.get("constructor") or {}).get("name") or "",
            team=(entry.get("team") or {}).get("name") or "",
            surname=surname,
            name=name,
            nationality=(rider_data.get("country") or {}).get("iso") or "",
        ))
    return riders


def get_riders_visuals(rider_uuids: Iterable[str], year: int) -> Dict[str, dict]:
    """
    Fetches the visuals of many riders in parallel.

    Each rider needs its own profile request (~80 KB, ~150 ms); doing ~25 of
    them one after another was the slowest part of building the results page.

    :param rider_uuids: The UUIDs of the riders.
    :param year: The target season year.
    :return: A mapping rider UUID -> visuals dict (see get_rider_visuals).
    """
    uuids = list(dict.fromkeys(u for u in rider_uuids if u))
    if not uuids:
        return {}
    with ThreadPoolExecutor(max_workers=min(POOL_SIZE, len(uuids))) as pool:
        results = pool.map(lambda u: get_rider_visuals(u, year), uuids)
        return dict(zip(uuids, results))


def get_rider_visuals(rider_uuid: str, year: int) -> dict:
    """
    Returns the visuals of a rider (cached), or {} if they can't be fetched.
    Failures are not cached, so a transient error doesn't stick.
    """
    if not rider_uuid:
        return {}
    try:
        return _get_rider_visuals_cached(rider_uuid, year)
    except Exception as exc:
        logger.warning("Unable to fetch visuals for rider %s: %s", rider_uuid, exc)
        return {}


@functools.lru_cache(maxsize=512)
def _get_rider_visuals_cached(rider_uuid: str, year: int) -> dict:
    """
    Retrieves visual and team information for a specific rider and year.

    Fetches the rider's career profile and attempts to extract photos,
    team colors, and background images, prioritizing the specified year
    and falling back to other years if necessary.

    :param rider_uuid: The UUID of the rider.
    :type rider_uuid: str
    :param year: The target season year.
    :type year: int
    :return: A dictionary containing 'photo', 'team_color', 'team_text_color', 'team_bg', and 'team_name'.
    :rtype: dict
    """
    data = get_json(f"{config.API_BASE_URL}/riders/{rider_uuid}")

    career = data.get("career", [])
    if not career:
        return {}

    career_sorted = sorted(career, key=lambda x: x.get("season", 0), reverse=True)
    target_entry = next((c for c in career if c.get("season") == year), None)

    # Helper function including 'portrait' logic
    def get_photo_path():
        # 1. First try the portrait field in the target year (specific to your request)
        if target_entry:
            val = (target_entry.get("pictures") or {}).get("portrait")
            if val: return val

            # 2. Then try the profile.main field in the target year
            val = (target_entry.get("pictures") or {}).get("profile", {}).get("main")
            if val: return val

        # 3. Fallback: search across the entire career
        for entry in career_sorted:
            pics = entry.get("pictures") or {}
            # Prioritize the portrait even in the fallback
            val = pics.get("portrait") or pics.get("profile", {}).get("main")
            if val: return val
        return ""

    def get_field(path_keys, default=""):
        if target_entry:
            val = target_entry
            for key in path_keys:
                val = (val or {}).get(key)
            if val: return val

        for entry in career_sorted:
            val = entry
            for key in path_keys:
                val = (val or {}).get(key)
            if val: return val
        return default

    return {
        "photo": get_photo_path(),  # Uses the custom logic that prefers the portrait
        "team_color": get_field(["team", "color"]),
        "team_text_color": get_field(["team", "text_color"]),
        "team_bg": get_field(["team", "background_picture"]),
        "team_name": get_field(["team", "name"]),
    }

# Sessions whose classification is a finishing order with total race times
RACE_SESSION_TYPES = ("RAC", "SPR")


def _race_time_to_seconds(value: str):
    """
    Converts a total race time ("40:53.148" or "1:02:03.456") to seconds.

    :return: The time in seconds, or None if it can't be parsed.
    """
    try:
        seconds = 0.0
        for part in (value or "").strip().split(":"):
            seconds = seconds * 60 + float(part)
        return seconds if value else None
    except ValueError:
        return None


def _laps_label(laps: int) -> str:
    """'+1 Lap' / '+3 Laps'."""
    return f"+{laps} Lap{'s' if laps != 1 else ''}"


def get_race_classification(session_id: str) -> Dict[str, dict]:
    """
    Fetches the official classification of a race (or sprint) and computes,
    for each rider, the gap to the winner and to the rider right ahead.

    :param session_id: The UUID of the session.
    :return: A mapping rider UUID -> {
                 "position": int or None (None = not classified),
                 "status":   "INSTND" (classified), "OUTSTND" (DNF), ...,
                 "time":     total race time ("40:53.148") or "",
                 "laps":     laps completed,
                 "gap_first": "+1.996", "+1 Lap" or "" (winner / not classified),
                 "gap_prev":  same format, to the rider classified right ahead,
             }
             Empty if the classification can't be fetched.
    """
    if not session_id:
        return {}
    try:
        data = get_json(f"{config.API_BASE_URL}/results/session/{session_id}/classification")
    except Exception as e:
        logger.warning("Unable to fetch race classification (session %s): %s", session_id, e)
        return {}

    result: Dict[str, dict] = {}
    previous = None  # last classified rider: (laps, seconds, gap_to_first_seconds)
    for entry in data.get("classification", []):
        rider_uuid = (entry.get("rider") or {}).get("riders_id", "")
        if not rider_uuid:
            continue

        status = entry.get("status") or ""
        position = entry.get("position")
        laps = int(entry.get("total_laps") or 0)
        time = entry.get("time") or ""
        gap = entry.get("gap") or {}
        laps_down = int(gap.get("lap") or 0)

        info = {
            "position": position,
            "status": status,
            "time": time,
            "laps": laps,
            "gap_first": "",
            "gap_prev": "",
        }

        if position is not None:
            seconds = _race_time_to_seconds(time)
            try:
                gap_first_s = float(gap.get("first") or 0)
            except ValueError:
                gap_first_s = None

            if previous is not None:
                info["gap_first"] = _laps_label(laps_down) if laps_down else f"+{gap_first_s:.3f}"

                prev_laps, prev_seconds, prev_gap_s = previous
                if laps < prev_laps:
                    info["gap_prev"] = _laps_label(prev_laps - laps)
                elif seconds is not None and prev_seconds is not None:
                    info["gap_prev"] = f"+{seconds - prev_seconds:.3f}"
                elif gap_first_s is not None and prev_gap_s is not None:
                    info["gap_prev"] = f"+{gap_first_s - prev_gap_s:.3f}"

            previous = (laps, seconds, gap_first_s)

        result[rider_uuid] = info
    return result
