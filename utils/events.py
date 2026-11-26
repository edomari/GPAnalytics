"""
Seasons, events and event visuals (track layout, country flag) from the MotoGP API.

Note: the results API (/results/events) and the events API (/events/{id}) use
different IDs for the same event. A results event links to its events-API
counterpart through its `toad_api_uuid` field.
"""
import functools
import logging
from typing import List, Optional

from config import config
from exceptions import UpstreamServiceError
from utils.http_client import get_json

logger = logging.getLogger(__name__)

FLAG_URL = "https://photos.motogp.com/countries/flags/iso2/{iso}.svg"


@functools.lru_cache(maxsize=1)
def get_seasons() -> List[dict]:
    """
    All championship seasons.

    :return: A list of {'id', 'year'} dicts.
    :raises UpstreamServiceError: If the API can't be reached.
    """
    try:
        data = get_json(config.API_BASE_URL + "/results/seasons")
    except Exception as exc:
        logger.error("Error fetching championship years: %s", exc)
        raise UpstreamServiceError("Unable to fetch seasons from external API") from exc
    return [{"id": item["id"], "year": item["year"]} for item in data]


@functools.lru_cache(maxsize=32)
def get_season_events(season_uuid: str) -> List[dict]:
    """
    The finished (non-test) events of a season, in calendar order.

    :param season_uuid: The season UUID.
    :return: A list of {'id', 'name', 'short_name', 'date_start', 'toad_uuid', 'country_iso'} dicts.
    :raises UpstreamServiceError: If the API can't be reached.
    """
    try:
        data = get_json(config.API_BASE_URL + f"/results/events?seasonUuid={season_uuid}&isFinished=True")
    except Exception as exc:
        logger.error("Error fetching circuits for season %s: %s", season_uuid, exc)
        raise UpstreamServiceError("Unable to fetch circuits") from exc
    events = [
        {
            "id": item["id"],
            "name": item["sponsored_name"],
            "short_name": item.get("short_name") or "",
            "date_start": item.get("date_start") or "",
            "toad_uuid": item.get("toad_api_uuid") or "",
            "country_iso": (item.get("country") or {}).get("iso") or "",
        }
        for item in data
        if not item.get("test")
    ]
    events.sort(key=lambda e: e["date_start"])
    return events


def get_events_of_year(year: int) -> List[dict]:
    """The finished events of the season `year`, in calendar order ([] if unknown)."""
    season = next((s for s in get_seasons() if s["year"] == year), None)
    return get_season_events(season["id"]) if season else []


def _find_event(event_id: str, year: int) -> Optional[dict]:
    return next((e for e in get_events_of_year(year) if e["id"] == event_id), None)


def get_adjacent_events(event_id: str, year: int) -> dict:
    """
    The rounds before and after an event in its season, each with a flag URL.
    Uses only cached season data, so it adds no API call to the results page.

    :return: {'prev': dict | None, 'next': dict | None, 'round': int, 'rounds': int}
    """
    try:
        events = get_events_of_year(year)
    except UpstreamServiceError:
        events = []
    idx = next((i for i, e in enumerate(events) if e["id"] == event_id), None)
    if idx is None:
        return {"prev": None, "next": None, "round": 0, "rounds": len(events)}

    def with_flag(e: Optional[dict]) -> Optional[dict]:
        if e is None:
            return None
        iso = e["country_iso"]
        return {**e, "flag": FLAG_URL.format(iso=iso.upper()) if iso else ""}

    return {
        "prev": with_flag(events[idx - 1] if idx > 0 else None),
        "next": with_flag(events[idx + 1] if idx + 1 < len(events) else None),
        "round": idx + 1,
        "rounds": len(events),
    }


def get_event_visuals(event_id: str, year: int) -> dict:
    """
    Track layout and country flag of an event, or {} if unavailable.
    Failures are not cached, so a transient error doesn't stick.

    :param event_id: The results-API event UUID (the one the form posts).
    :param year: The season year.
    :return: {'track_map', 'flag', 'circuit_name', 'country'} (values may be empty).
    """
    if not event_id:
        return {}
    try:
        return _get_event_visuals_cached(event_id, year)
    except Exception as exc:
        logger.warning("Unable to fetch event visuals for %s: %s", event_id, exc)
        return {}


@functools.lru_cache(maxsize=128)
def _get_event_visuals_cached(event_id: str, year: int) -> dict:
    event = _find_event(event_id, year)
    if not event:
        return {}

    iso = event["country_iso"]
    visuals = {
        "track_map": "",
        "flag": FLAG_URL.format(iso=iso.upper()) if iso else "",
        "circuit_name": "",
        "country": "",
    }
    if not event["toad_uuid"]:
        return visuals

    data = get_json(f"{config.API_BASE_URL}/events/{event['toad_uuid']}")

    circuit = data.get("circuit") or {}
    track_assets = (circuit.get("track") or {}).get("assets") or {}
    # Prefer the detailed layout (corners, sectors, finish line), fall back to the simple one
    track = track_assets.get("info") or track_assets.get("simple") or {}
    flag = next((a for a in data.get("assets") or [] if a.get("type") == "FLAG"), None)

    visuals["track_map"] = track.get("path") or ""
    if flag and flag.get("path"):
        visuals["flag"] = flag["path"]
    visuals["circuit_name"] = circuit.get("name") or ""
    visuals["country"] = circuit.get("country") or (data.get("country") or {}).get("name") or ""
    return visuals
