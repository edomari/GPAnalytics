"""
Main Flask application for MotoGP Stats.

Handles routing, coordinates data fetching from external APIs,
serves frontend templates, and acts as an internal proxy to
manage caching and prevent CORS issues.
"""

import functools
import logging
from concurrent.futures import ThreadPoolExecutor

import requests

from flask import Flask, Response, abort, jsonify, redirect, render_template, request, url_for
from werkzeug.exceptions import HTTPException

from exceptions import (
    DataNotFoundError,
    InvalidParameterError,
    MotoGPStatsError,
    UpstreamServiceError,
)

from models.data_processor import SessionAnalyzer, parse_pdf_url
from config import config
from utils import images
from utils.events import (
    get_adjacent_events,
    get_event,
    get_event_visuals,
    get_season_events,
    get_seasons,
    get_sibling_events,
)
from utils.http_client import get_json

logging.basicConfig(level=config.LOG_LEVEL)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# ---------------------------------------------------------------------------
# External API Configuration (Proxy)
# ---------------------------------------------------------------------------

@functools.lru_cache(maxsize=64)
def get_categoryId_by_eventId(event_id: str) -> list:
    """
    Fetches all racing categories (MotoGP, Moto2, Moto3) for a given event ID.

    :param event_id: The unique identifier of the specific racing event.
    :type event_id: str
    :return: A list of tuples containing the category ID and its name.
    :rtype: list
    :raises UpstreamServiceError: If the external API is unreachable or returns an error.
    """
    try:
        data = get_json(config.API_BASE_URL + f"/results/categories?eventUuid={event_id}")
        return [(item['id'], item['name']) for item in data]
    except Exception as e:
        logger.error("Error fetching categories for event %s: %s", event_id, e)
        raise UpstreamServiceError(f"Unable to fetch categories for event {event_id}")

@functools.lru_cache(maxsize=128)
def get_sessions_by_eventId(event_id: str, category_id: str) -> list:
    """
    Fetches all sessions and their associated files for a specific event and category.

    :param event_id: The unique identifier of the racing event.
    :type event_id: str
    :param category_id: The unique identifier of the racing category.
    :type category_id: str
    :return: A list of tuples containing session ID, formatted session type/number, and session files.
    :rtype: list
    """
    resp = get_json(config.API_BASE_URL + f"/results/sessions?eventUuid={event_id}&categoryUuid={category_id}")
    return [
        (
            item["id"],   # Session UUID — used for classification fallback
            f"{item['type']}{item['number'] if item['number'] is not None else ''}",
            item["session_files"],
        )
        for item in resp
    ]


def session_file_urls(session_files) -> list:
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


@functools.lru_cache(maxsize=32)
def analyze_session(pdf_url: str, event_id: str, category_id: str, session_type: str, session_id: str,
                    is_test: bool = False) -> dict:
    """
    Runs (and caches) the full analysis of a session.

    Only finished events are listed, so their results don't change: opening
    the same session again is served from memory instead of re-downloading
    the PDF and every rider profile. Errors are not cached.
    """
    return SessionAnalyzer(
        pdf_url=pdf_url,
        event_id=event_id,
        category_id=category_id,
        session_type=session_type,
        session_id=session_id,
        is_test=is_test,
    ).process_data()


@app.template_global()
def thumb(url: str, width: int = 400) -> str:
    """
    Template helper: URL of a downscaled copy of a MotoGP image
    (SVGs are returned unchanged: they are vectors and already small).

    :param url: The original image URL.
    :param width: Maximum width in pixels.
    :return: The proxied thumbnail URL, or the original one if it can't be proxied.
    """
    if not url or not images.is_allowed(url) or url.lower().endswith(".svg"):
        return url
    return url_for("image_thumbnail", u=url, w=width)


@app.template_global()
def thumb_srcset(url: str, *widths: int) -> str:
    """
    Template helper: a ``srcset`` value listing downscaled copies at several widths,
    so high-DPI and wide screens get a sharper image (e.g. ``thumb_srcset(u, 1600, 2400)``).

    :param url: The original image URL.
    :param widths: The widths to offer, each one of images.ALLOWED_WIDTHS.
    :return: The srcset value, or "" if the image can't be proxied.
    """
    if not url or not images.is_allowed(url) or url.lower().endswith(".svg"):
        return ""
    return ", ".join(f"{thumb(url, w)} {w}w" for w in widths)

# ---------------------------------------------------------------------------
# Centralized Error Handlers
# ---------------------------------------------------------------------------

@app.errorhandler(InvalidParameterError)
def handle_invalid_parameter(error: InvalidParameterError):
    """
    Handles HTTP 400 errors for invalid client inputs.

    :param error: The exception instance raised.
    :type error: InvalidParameterError
    :return: A JSON response containing the error message and a 400 status code.
    :rtype: tuple
    """
    return jsonify({"error": str(error)}), 400

@app.errorhandler(DataNotFoundError)
def handle_data_not_found(error: DataNotFoundError):
    """
    Handles HTTP 404 errors for missing data.

    :param error: The exception instance raised.
    :type error: DataNotFoundError
    :return: A JSON response containing the error message and a 404 status code.
    :rtype: tuple
    """
    return jsonify({"error": str(error)}), 404

@app.errorhandler(UpstreamServiceError)
def handle_upstream_error(error: UpstreamServiceError):
    """
    Handles HTTP 502 errors when external MotoGP APIs fail.

    :param error: The exception instance raised.
    :type error: UpstreamServiceError
    :return: A JSON response containing a generic error message and a 502 status code.
    :rtype: tuple
    """
    logger.error("Upstream error: %s", error)
    return jsonify({"error": "MotoGP service temporarily unavailable"}), 502

@app.errorhandler(MotoGPStatsError)
def handle_generic_app_error(error: MotoGPStatsError):
    """
    Fallback handler for any unmapped custom MotoGPStatsError.

    :param error: The exception instance raised.
    :type error: MotoGPStatsError
    :return: A JSON response containing the error message and a 400 status code.
    :rtype: tuple
    """
    logger.warning("Unmapped application error: %s", error)
    return jsonify({"error": str(error)}), 400

@app.errorhandler(Exception)
def handle_unexpected_error(error: Exception):
    """
    Global catch-all for unexpected server errors (HTTP 500).

    :param error: The generic exception instance raised.
    :type error: Exception
    :return: A JSON response containing a generic error message and a 500 status code.
    :rtype: tuple
    """
    if isinstance(error, HTTPException):
        return error
    logger.exception("Unhandled error")
    return jsonify({"error": "Internal server error"}), 500

# ---------------------------------------------------------------------------
# Internal APIs for the Frontend (Proxy)
# ---------------------------------------------------------------------------

@app.route('/api/seasons')
def api_seasons():
    """
    API endpoint to retrieve all available seasons.

    :return: JSON list of seasons.
    :rtype: flask.Response
    """
    return jsonify(get_seasons())

@app.route('/api/tracks/<season_uuid>')
def api_tracks(season_uuid: str):
    """
    API endpoint to retrieve all tracks for a specific season.

    :param season_uuid: The UUID of the chosen season.
    :type season_uuid: str
    :return: JSON list of tracks or an error message.
    :rtype: tuple or flask.Response
    """
    try:
        tracks = [{"id": e["id"], "name": e["name"], "test": e["test"]} for e in get_season_events(season_uuid)]
        return jsonify(tracks)
    except Exception as e:
        logger.error("Error fetching tracks: %s", e)
        return jsonify({"error": "Error fetching tracks"}), 502

@app.route('/api/categories/<event_id>')
def api_categories(event_id: str):
    """
    API endpoint to retrieve all categories for a specific event.

    :param event_id: The UUID of the chosen event.
    :type event_id: str
    :return: JSON list of categories.
    :rtype: flask.Response
    """
    categories_data = get_categoryId_by_eventId(event_id)
    categories = [{"id": cat[0], "name": cat[1]} for cat in categories_data]
    return jsonify(categories)

@app.route('/api/sessions/<event_id>/<category_id>')
def api_sessions(event_id: str, category_id: str):
    """
    API endpoint to retrieve all sessions and their relevant files.

    :param event_id: The UUID of the chosen event.
    :type event_id: str
    :param category_id: The UUID of the chosen category.
    :type category_id: str
    :return: JSON list of formatted sessions containing sorted PDF files.
    :rtype: flask.Response
    :raises UpstreamServiceError: If the external API request fails.
    """
    try:
        raw_sessions = get_sessions_by_eventId(event_id, category_id)
    except requests.exceptions.RequestException as exc:
        raise UpstreamServiceError(f"Error fetching sessions: {exc}") from exc

    sessions = []
    for session_id, session_type, session_files in raw_sessions:
        files = []
        for url, order in session_file_urls(session_files):
            display_name = url.rsplit("/", 1)[-1].replace(".pdf", "").replace(".PDF", "").replace("_", " ")
            files.append({"name": display_name, "url": url, "order": order})

        if files:
            sessions.append({"id": session_id, "type": session_type, "files": files})

    return jsonify(sessions)

# ---------------------------------------------------------------------------
# Web Routes
# ---------------------------------------------------------------------------

@app.route('/')
def home():
    """
    Renders the main application homepage.

    :return: The rendered HTML string for the homepage.
    :rtype: str
    """
    return render_template('home.html')

@app.route('/results', methods=['GET', 'POST'])
def result():
    """
    Analyses the requested session and renders the results page.

    Accepts the home form (POST) and the same fields as query parameters
    (GET), so a results page has a shareable URL and the previous/next
    race buttons can redirect to it.

    :return: The rendered HTML string displaying the analysis results.
    :rtype: str
    :raises InvalidParameterError: If required form fields are missing or invalid.
    """
    pdf_url          = request.values.get('pdfUrl',      '').strip()
    event_id         = request.values.get('granPrix',    '').strip()
    category_id      = request.values.get('category',    '').strip()
    session_type_form = request.values.get('sessionType', '').strip()
    session_id       = request.values.get('sessionId',   '').strip()

    if not pdf_url:
        raise InvalidParameterError("The 'pdfUrl' parameter is required")
    if not pdf_url.startswith("https://resources.motogp.com/"):
        raise InvalidParameterError("Invalid PDF URL")
    if not event_id or not category_id:
        raise InvalidParameterError("The 'granPrix' and 'category' parameters are required")

    year, _ = parse_pdf_url(pdf_url)
    event_info = get_event(event_id, year) or {}
    is_test = bool(event_info.get("test"))

    # Track layout + flag come from a separate API call: run it alongside the analysis
    with ThreadPoolExecutor(max_workers=1) as pool:
        event_future = pool.submit(get_event_visuals, event_id, year)
        analysis_result = analyze_session(pdf_url, event_id, category_id, session_type_form, session_id, is_test)
        event = event_future.result()

    nav = get_adjacent_events(event_id, year)
    nav_params = {
        "from": event_id,
        "year": year,
        "category": category_id,
        "session": session_type_form,
        "doc": pdf_url.rsplit("/", 1)[-1],
    }

    # Tests have no short GP code (or an odd one, e.g. "VC1"): title them by name
    title = event_info.get("name", "").strip() if is_test else ""
    return render_template('result.html', result=analysis_result, event=event, title=title or analysis_result["gp_name"],
                           nav=nav, nav_params=nav_params)


def _safe(func, *args):
    """Calls func(*args), returning None instead of raising (one bad round must not break navigation)."""
    try:
        return func(*args)
    except Exception as exc:
        logger.warning("Navigation lookup failed (%s%s): %s", func.__name__, args, exc)
        return None


def _find_session_document(event_id: str, category_name: str, session_type: str, doc_name: str):
    """
    Finds, in another event, the same category / session / document.

    :return: (category_id, session_id, pdf_url), or None if the event doesn't have it.
    """
    category = next((c for c in get_categoryId_by_eventId(event_id) if c[1] == category_name), None)
    if not category:
        return None
    session = next((s for s in get_sessions_by_eventId(event_id, category[0]) if s[1] == session_type), None)
    if not session:
        return None

    urls = [url for url, _ in session_file_urls(session[2])]
    # Same file name first (e.g. Analysis.pdf), then any analysis document
    url = next((u for u in urls if u.rsplit("/", 1)[-1] == doc_name), None) \
        or next((u for u in urls if "analysis" in u.rsplit("/", 1)[-1].lower()), None)
    return (category[0], session[0], url) if url else None


@app.route('/results/nav')
def results_nav():
    """
    Previous / next race button: opens the same category, session and document
    at the adjacent round of the season. Rounds that don't have them (e.g. no
    Sprint, or a class that didn't race there) are skipped.

    Query params: ``from`` (event UUID), ``year``, ``category`` (category UUID),
    ``session`` (e.g. RAC), ``doc`` (PDF file name), ``dir`` (prev|next).

    :return: A redirect to the results page of the adjacent race.
    :raises InvalidParameterError: If parameters are missing or invalid.
    :raises DataNotFoundError: If no nearby round has the same session.
    """
    event_id = request.args.get('from', '').strip()
    year = request.args.get('year', 0, type=int)
    category_id = request.args.get('category', '').strip()
    session_type = request.args.get('session', '').strip()
    doc_name = request.args.get('doc', '').strip()
    direction = request.args.get('dir', '')

    if direction not in ('prev', 'next') or not (event_id and year and category_id and session_type):
        raise InvalidParameterError("Invalid navigation parameters")

    # Grands Prix navigate between Grands Prix, tests between tests
    events = get_sibling_events(event_id, year)
    idx = next((i for i, e in enumerate(events) if e["id"] == event_id), None)
    if idx is None:
        raise DataNotFoundError("Event not found in its season")

    # Category UUIDs aren't guaranteed to be shared between events: match by name
    category_name = next((c[1] for c in get_categoryId_by_eventId(event_id) if c[0] == category_id), None)
    if not category_name:
        raise DataNotFoundError("Category not found for this event")

    step = 1 if direction == 'next' else -1
    candidates = events[idx + 1:] if step == 1 else events[:idx][::-1]

    # Some classes (e.g. MotoE) only race at a few rounds: fetch the category
    # lists of the candidate rounds in parallel (cached), then check in order
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda e: _safe(get_categoryId_by_eventId, e["id"]), candidates))

    for target in candidates:
        found = _safe(_find_session_document, target["id"], category_name, session_type, doc_name)
        if found:
            target_category, target_session, pdf_url = found
            return redirect(url_for(
                'result',
                pdfUrl=pdf_url,
                granPrix=target["id"],
                category=target_category,
                sessionType=session_type,
                sessionId=target_session,
            ))

    raise DataNotFoundError(
        f"No {'next' if step == 1 else 'previous'} round with a {category_name} {session_type} analysis"
    )


@app.route('/img')
def image_thumbnail():
    """
    Serves a downscaled WebP copy of a MotoGP image (rider photo, team background).

    Query params: ``u`` (original URL on photos.motogp.com) and ``w`` (max width).
    The response is cacheable for a year by browsers and by the CDN, since
    the original images are versioned by URL.

    :return: The WebP image.
    :rtype: flask.Response
    """
    url = request.args.get('u', '')
    width = request.args.get('w', 400, type=int)
    if not images.is_allowed(url) or width not in images.ALLOWED_WIDTHS:
        abort(400)

    data = images.get_thumbnail(url, width)
    if data is None:
        abort(404)

    resp = Response(data, mimetype='image/webp')
    resp.headers['Cache-Control'] = 'public, max-age=31536000, s-maxage=31536000, immutable'
    return resp

@app.route('/svg')
def svg_passthrough():
    """
    Serves a MotoGP SVG (track layout) from our own origin, so the results page
    can trim its empty margins on a canvas (cross-origin images can't be read).

    Query param: ``u`` (original URL on photos.motogp.com, ending in .svg).

    :return: The SVG image.
    :rtype: flask.Response
    """
    url = request.args.get('u', '')
    if not images.is_allowed(url) or not url.lower().endswith('.svg'):
        abort(400)

    data = images.get_svg(url)
    if data is None:
        abort(404)

    resp = Response(data, mimetype='image/svg+xml')
    resp.headers['Cache-Control'] = 'public, max-age=31536000, s-maxage=31536000, immutable'
    # Third-party SVG: never let it run scripts, even if opened directly
    resp.headers['Content-Security-Policy'] = "default-src 'none'; style-src 'unsafe-inline'; img-src data:"
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    return resp


if __name__ == '__main__':
    app.run()