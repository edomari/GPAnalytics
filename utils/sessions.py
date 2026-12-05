"""
Categories and sessions of an event, their documents and conditions (results API).
"""
import functools
import logging
from typing import Any, Dict, List, NamedTuple, Tuple

from config import config
from exceptions import UpstreamServiceError
from utils.http_client import get_json

logger = logging.getLogger(__name__)


class Category(NamedTuple):
    """A class racing at an event (MotoGP, Moto2, Moto3...)."""
    id: str
    name: str


class Session(NamedTuple):
    """A session of an event for one category."""
    id: str
    type: str          # "FP1", "Q2", "RAC", "SPR"... (type + number)
    files: Dict[str, Any]  # the API's "session_files" (see session_file_urls)
    condition: Dict[str, Any]  # the API's "condition" (see get_session_conditions)


@functools.lru_cache(maxsize=64)
def get_event_categories(event_id: str) -> List[Category]:
    """
    The categories that raced at an event.

    :param event_id: The event UUID (results API).
    :raises UpstreamServiceError: If the API is unreachable or returns an error.
    """
    try:
        data = get_json(f"{config.API_BASE_URL}/results/categories?eventUuid={event_id}")
    except Exception as exc:
        logger.error("Error fetching categories for event %s: %s", event_id, exc)
        raise UpstreamServiceError(f"Unable to fetch categories for event {event_id}") from exc
    return [Category(item["id"], item["name"]) for item in data]


@functools.lru_cache(maxsize=128)
def get_event_sessions(event_id: str, category_id: str) -> List[Session]:
    """
    The sessions of an event for one category, with their documents and conditions.

    :raises requests.exceptions.RequestException: On network or HTTP errors.
    """
    data = get_json(f"{config.API_BASE_URL}/results/sessions?eventUuid={event_id}&categoryUuid={category_id}")
    return [
        Session(
            id=item["id"],
            type=f"{item['type']}{item['number'] if item['number'] is not None else ''}",
            files=item.get("session_files") or {},
            condition=item.get("condition") or {},
        )
        for item in data
    ]


def session_file_urls(session_files: Dict[str, Any]) -> List[Tuple[str, int]]:
    """
    The documents of a session as (url, menu_position) pairs, in menu order.

    Grand Prix sessions describe each file as {"url": ..., "menu_position": ...},
    while test sessions give the bare URL string: both shapes are accepted
    (bare URLs keep the API's order).

    :param session_files: The "session_files" object of a session.
    :return: A list of (url, order) tuples, without empty URLs.
    """
    files = []
    for position, file_data in enumerate((session_files or {}).values(), start=1):
        if isinstance(file_data, dict):
            url, order = file_data.get("url") or "", file_data.get("menu_position", 99)
        else:
            url, order = file_data or "", position
        if isinstance(url, str) and url:
            files.append((url, order))
    files.sort(key=lambda f: f[1])
    return files


def _degrees(value: Any) -> str:
    """'35º' (ordinal sign, as the API writes it) -> '35°'; '' if missing."""
    text = str(value or "").strip()
    return text.replace("º", "°")


def format_conditions(condition: Dict[str, Any]) -> Dict[str, str]:
    """
    The API's session "condition" ready for display, or {} if it holds nothing.

    :return: {'track': 'Dry'|'Wet', 'weather': 'Partly cloudy', 'air': '35°',
              'ground': '55°', 'humidity': '42%'} (values may be empty).
    """
    conditions = {
        "track": str(condition.get("track") or "").strip().capitalize(),
        "weather": str(condition.get("weather") or "").replace("-", " ").strip().capitalize(),
        "air": _degrees(condition.get("air")),
        "ground": _degrees(condition.get("ground")),
        "humidity": str(condition.get("humidity") or "").strip(),
    }
    return conditions if any(conditions.values()) else {}


def get_session_conditions(event_id: str, category_id: str, session_id: str) -> Dict[str, str]:
    """
    Weather and track conditions of a session (available back to 2006), or {} if
    unknown. Never raises: it only decorates the page. See format_conditions.
    """
    if not session_id:
        return {}
    try:
        sessions = get_event_sessions(event_id, category_id)
    except Exception as exc:
        logger.warning("Unable to fetch session conditions (%s): %s", session_id, exc)
        return {}
    session = next((s for s in sessions if s.id == session_id), None)
    return format_conditions(session.condition) if session else {}
