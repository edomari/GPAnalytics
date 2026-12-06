"""
Official session results: the race (and sprint) classification, with gaps.
"""
import logging
from typing import Dict, Optional, Tuple

from config import config
from utils.http_client import get_json

logger = logging.getLogger(__name__)

# Sessions whose classification is a finishing order with total race times
RACE_SESSION_TYPES = ("RAC", "SPR")


def is_race_session(session_type: str) -> bool:
    """
    Whether a session type ("RAC", "SPR", "FP1", "Q2"...) is a race or a sprint.
    A trailing session number is ignored, so a numbered race ("RAC1") still counts.
    """
    return (session_type or "").strip().upper().rstrip("0123456789") in RACE_SESSION_TYPES


def race_time_to_seconds(value: str) -> Optional[float]:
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
    # Last classified rider: (laps, seconds, gap_to_first_seconds)
    previous: Optional[Tuple[int, Optional[float], Optional[float]]] = None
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
            seconds = race_time_to_seconds(time)
            try:
                gap_first_s = float(gap.get("first") or 0)
            except ValueError:
                gap_first_s = None

            if previous is not None:
                if laps_down:
                    info["gap_first"] = _laps_label(laps_down)
                elif gap_first_s is not None:
                    info["gap_first"] = f"+{gap_first_s:.3f}"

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
