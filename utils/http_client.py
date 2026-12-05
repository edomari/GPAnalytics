"""
Shared HTTP client for every call to MotoGP servers (API, PDFs, images).

- A single `requests.Session` reuses TCP/TLS connections (keep-alive)
  instead of opening a new one per request. This matters a lot when the
  rider profiles are fetched in parallel.
- The connection pool is sized for the parallel fetches done in
  `utils.riders`, so threads don't have to wait for a free connection.
- Automatic timeouts and retries (with backoff) on 5xx errors.
"""
import logging
from io import BytesIO
from typing import Any, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from config import config
from exceptions import UpstreamServiceError

logger = logging.getLogger(__name__)

POOL_SIZE = 32


def _build_session() -> requests.Session:
    """
    Builds and configures a requests Session with retry logic and a pool
    large enough for parallel requests.

    :return: A configured requests.Session object.
    :rtype: requests.Session
    """
    session = requests.Session()
    retry_strategy = Retry(
        total=config.HTTP_MAX_RETRIES,
        backoff_factor=0.5,
        status_forcelist=(500, 502, 503, 504),
        allowed_methods=("GET",),
    )
    adapter = HTTPAdapter(
        max_retries=retry_strategy,
        pool_connections=4,
        pool_maxsize=POOL_SIZE,
    )
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update(config.HEADERS)
    return session


# Shared session at the module level: lives for the entire lifespan of the
# process and is reused by all calls. requests.Session is safe to share
# between threads for simple GETs like these.
session = _build_session()


def get_json(url: str) -> Any:
    """
    GETs a URL and decodes its JSON body.

    :param url: The URL to fetch.
    :type url: str
    :return: The decoded JSON payload.
    :raises requests.exceptions.RequestException: On network or HTTP errors.
    """
    resp = session.get(url, timeout=config.HTTP_TIMEOUT_SECONDS)
    resp.raise_for_status()
    return resp.json()


def get_bytes(url: str) -> Optional[bytes]:
    """
    GETs a URL and returns its raw body.

    :param url: The URL to fetch.
    :type url: str
    :return: The response body, or None if the server did not answer 200
             (expected case: the resource does not exist).
    :raises UpstreamServiceError: If the server could not be reached at all
                                  (timeout, DNS, connection refused).
    """
    try:
        response = session.get(url, timeout=config.HTTP_TIMEOUT_SECONDS)
    except requests.exceptions.RequestException as exc:
        logger.warning("Network error downloading %s: %s", url, exc)
        raise UpstreamServiceError(f"Unable to reach MotoGP servers: {exc}") from exc

    if response.status_code != 200:
        logger.info("Resource unavailable (HTTP %s): %s", response.status_code, url)
        return None
    return response.content


def url_exists(url: str) -> Optional[bool]:
    """
    Whether a URL answers 200 to a HEAD request (nothing is downloaded).
    Used to skip assets the API lists but the host no longer serves.

    :param url: The URL to check.
    :return: True if it exists, False on any other status, None if the host
             couldn't be reached (unknown: callers shouldn't remember it).
    """
    try:
        response = session.head(url, timeout=config.HTTP_TIMEOUT_SECONDS, allow_redirects=True)
    except requests.exceptions.RequestException as exc:
        logger.warning("Network error checking %s: %s", url, exc)
        return None
    if response.status_code != 200:
        logger.info("Asset unavailable (HTTP %s): %s", response.status_code, url)
    return response.status_code == 200


def get_pdf_data(url: str) -> Optional[BytesIO]:
    """
    Downloads a PDF.

    :param url: The URL of the PDF to download.
    :type url: str
    :return: A BytesIO with the PDF content, or None if it is not available.
    :rtype: Optional[BytesIO]
    :raises UpstreamServiceError: If MotoGP servers are unreachable.
    """
    content = get_bytes(url)
    if content is None:
        return None
    logger.info("PDF downloaded from: %s", url)
    return BytesIO(content)
