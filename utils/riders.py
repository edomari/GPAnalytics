"""
Extraction of the entry list (registered riders) via the MotoGP API (PulseLive).
"""
import functools
import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List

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
        return dict(zip(uuids, results, strict=True))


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

    # The target season first, then the rest of the career from the newest season
    career_sorted = sorted(career, key=lambda x: x.get("season", 0), reverse=True)
    target_entry = next((c for c in career if c.get("season") == year), None)
    entries = ([target_entry] if target_entry else []) + career_sorted

    def dig(entry: dict, *keys: str) -> Any:
        value: Any = entry
        for key in keys:
            value = (value or {}).get(key)
        return value

    def first(*keys: str):
        return next((v for v in (dig(e, *keys) for e in entries) if v), "")

    def photo() -> str:
        # The target season's portrait, then its profile picture; else the same
        # from the newest season that has one (portrait preferred)
        if target_entry:
            value = dig(target_entry, "pictures", "portrait") or dig(target_entry, "pictures", "profile", "main")
            if value:
                return value
        return next((v for v in (dig(e, "pictures", "portrait") or dig(e, "pictures", "profile", "main")
                                 for e in career_sorted) if v), "")

    return {
        "photo": photo(),
        "team_color": first("team", "color"),
        "team_text_color": first("team", "text_color"),
        "team_bg": first("team", "background_picture"),
        "team_name": first("team", "name"),
    }
