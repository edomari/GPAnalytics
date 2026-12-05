"""
Seasons, events and event visuals (track layout, country flag) from the MotoGP API.

Note: the results API (/results/events) and the events API (/events/{id}) use
different IDs for the same event. A results event links to its events-API
counterpart through its `toad_api_uuid` field.
"""
import functools
import logging
from typing import Dict, List, Optional, Tuple

from config import config
from exceptions import UpstreamServiceError
from utils.http_client import get_json, url_exists

logger = logging.getLogger(__name__)

FLAG_URL = "https://photos.motogp.com/countries/flags/iso2/{iso}.svg"

# First season whose events carry a BACKGROUND photo (2022 only has TOP, 2021 and earlier nothing)
FIRST_BACKGROUND_YEAR = 2023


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
    The finished events of a season (Grands Prix and tests), in calendar order.

    :param season_uuid: The season UUID.
    :return: A list of {'id', 'name', 'short_name', 'date_start', 'toad_uuid', 'country_iso',
             'test'} dicts. 'test' is True for test events (e.g. the Valencia test, which
             opens the following season).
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
            "test": bool(item.get("test")),
        }
        for item in data
    ]
    events.sort(key=lambda e: e["date_start"])
    return events


def get_events_of_year(year: int) -> List[dict]:
    """The finished events (Grands Prix and tests) of the season `year`, in calendar order ([] if unknown)."""
    season = next((s for s in get_seasons() if s["year"] == year), None)
    return get_season_events(season["id"]) if season else []


def get_sibling_events(event_id: str, year: int) -> List[dict]:
    """
    The events of the same kind as `event_id` in its season: the Grands Prix
    for a Grand Prix, the tests for a test. Previous/next navigation and the
    round counter stay within one kind. [] if the event isn't found.
    """
    events = get_events_of_year(year)
    event = next((e for e in events if e["id"] == event_id), None)
    if event is None:
        return []
    return [e for e in events if e["test"] == event["test"]]


def get_event(event_id: str, year: int) -> Optional[dict]:
    """An event of the season `year` (see get_season_events), or None if unknown or unreachable."""
    try:
        return _find_event(event_id, year)
    except UpstreamServiceError:
        return None


def _find_event(event_id: str, year: int) -> Optional[dict]:
    return next((e for e in get_events_of_year(year) if e["id"] == event_id), None)


def get_adjacent_events(event_id: str, year: int) -> dict:
    """
    The rounds before and after an event in its season, each with a flag URL.
    Grands Prix and tests are navigated separately (see get_sibling_events).
    Uses only cached season data, so it adds no API call to the results page.

    :return: {'prev': dict | None, 'next': dict | None, 'round': int, 'rounds': int, 'test': bool}
    """
    try:
        events = get_sibling_events(event_id, year)
    except UpstreamServiceError:
        events = []
    idx = next((i for i, e in enumerate(events) if e["id"] == event_id), None)
    if idx is None:
        return {"prev": None, "next": None, "round": 0, "rounds": len(events), "test": False}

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
        "test": events[idx]["test"],
    }


def get_event_visuals(event_id: str, year: int) -> dict:
    """
    Track layout and country flag of an event, or {} if unavailable.
    Failures are not cached, so a transient error doesn't stick.

    :param event_id: The results-API event UUID (the one the form posts).
    :param year: The season year.
    :return: {'track_map', 'flag', 'background', 'background_kind', 'circuit_name', 'country'}
             (values may be empty). background_kind is 'BACKGROUND' or 'TOP' (the latter
             is already darkened by MotoGP, so the page applies a lighter overlay).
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
        "background": "",
        "background_kind": "",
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
    assets = data.get("assets") or []
    flag = next((a for a in assets if a.get("type") == "FLAG"), None)
    # Event photo shown behind the results hero: this event's own, or else the
    # newest photo of the same circuit (older seasons have no photos in the API)
    background = _first_available(_photo_candidates(assets)) or _get_circuit_photo(circuit.get("id") or "")

    visuals["track_map"] = track.get("path") or ""
    if flag and flag.get("path"):
        visuals["flag"] = flag["path"]
    if background:
        visuals["background"], visuals["background_kind"] = background
    visuals["circuit_name"] = circuit.get("name") or ""
    visuals["country"] = circuit.get("country") or (data.get("country") or {}).get("name") or ""
    return visuals


def _photo_candidates(assets: List[dict]) -> List[Tuple[str, str]]:
    """
    An event's possible hero photos, best first: the BACKGROUND image, then the
    TOP banner from its largest size down (it is downscaled through /img anyway,
    so a bigger source only means sharper results on wide and high-DPI screens).

    :return: (url, type) pairs, possibly empty.
    """
    candidates = [(a["path"], "BACKGROUND") for a in assets if a.get("type") == "BACKGROUND" and a.get("path")]
    tops = [a for a in assets if a.get("type") == "TOP" and a.get("path")]
    order = {"@4x": 0, "@3x": 1, "@2x": 2, "@1x": 3}
    tops.sort(key=lambda a: order.get(a.get("quality") or "", 4))
    candidates += [(a["path"], "TOP") for a in tops]
    return candidates


_photo_exists_cache: Dict[str, bool] = {}


def _photo_exists(url: str) -> bool:
    """
    Cached check: many photos listed by the API are 404 on photos.motogp.com.
    A network error isn't cached, and counts as "exists" (the page hides a
    photo that then fails to load).
    """
    if url not in _photo_exists_cache:
        exists = url_exists(url)
        if exists is None:
            return True
        _photo_exists_cache[url] = exists
    return _photo_exists_cache[url]


def _first_available(candidates: List[Tuple[str, str]]) -> Optional[Tuple[str, str]]:
    """The first candidate photo the host actually serves, or None."""
    return next((c for c in candidates if _photo_exists(c[0])), None)


@functools.lru_cache(maxsize=16)
def _get_season_photo_candidates(year: int) -> Dict[str, List[Tuple[str, str]]]:
    """Circuit UUID -> candidate hero photos of that season's Grand Prix there (not checked)."""
    photos: Dict[str, List[Tuple[str, str]]] = {}
    for event in get_json(f"{config.API_BASE_URL}/events?seasonYear={year}") or []:
        circuit_id = (event.get("circuit") or {}).get("id")
        if event.get("kind") != "GP" or not circuit_id or circuit_id in photos:
            continue
        candidates = _photo_candidates(event.get("assets") or [])
        if candidates:
            photos[circuit_id] = candidates
    return photos


@functools.lru_cache(maxsize=64)
def _get_circuit_photo(circuit_id: str) -> Optional[Tuple[str, str]]:
    """
    The newest working hero photo of a circuit, from the seasons that have
    photos (newest first). Used for events whose own photos are missing or
    dead. Each season is fetched once and cached; one that fails is skipped.
    """
    if not circuit_id:
        return None
    years = sorted((s["year"] for s in get_seasons() if s["year"] >= FIRST_BACKGROUND_YEAR), reverse=True)
    for year in years:
        try:
            candidates = _get_season_photo_candidates(year).get(circuit_id) or []
        except Exception as exc:
            logger.warning("Unable to fetch %s event photos: %s", year, exc)
            continue
        photo = _first_available(candidates)
        if photo:
            return photo
    return None
