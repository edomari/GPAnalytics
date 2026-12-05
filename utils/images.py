"""
Downscaling of MotoGP images.

The rider photos served by photos.motogp.com are ~4 MB PNGs and the team
backgrounds ~1 MB, while on the results page they are shown at a few hundred
pixels. With ~25 riders that is ~100 MB per page. The host doesn't support
resizing, so we fetch each image once, shrink it to WebP (~20-60 KB) and
cache the result.
"""
import functools
import logging
from io import BytesIO
from typing import Optional

from PIL import Image

from utils.http_client import get_bytes

logger = logging.getLogger(__name__)

ALLOWED_PREFIX = "https://photos.motogp.com/"
# 800 doubles as the 2x version of the 400px card images; 1600/2400 are the
# full-width event backgrounds (the browser picks one through srcset)
ALLOWED_WIDTHS = (200, 400, 800, 1600, 2400)
WEBP_QUALITY = 84


def is_allowed(url: str) -> bool:
    """Only MotoGP's own image host may be proxied (avoids an open proxy)."""
    return url.startswith(ALLOWED_PREFIX)


@functools.lru_cache(maxsize=256)
def get_thumbnail(url: str, width: int) -> Optional[bytes]:
    """
    Downloads an image and returns it as WebP, at most `width` pixels wide.

    :param url: The original image URL (must satisfy is_allowed()).
    :param width: Target maximum width, one of ALLOWED_WIDTHS.
    :return: The WebP bytes, or None if the original is not available.
    """
    raw = get_bytes(url)
    if raw is None:
        return None

    with Image.open(BytesIO(raw)) as original:
        original.thumbnail((width, width * 4), Image.Resampling.LANCZOS, reducing_gap=3.0)
        img = original if original.mode in ("RGB", "RGBA") else original.convert("RGBA")
        out = BytesIO()
        img.save(out, format="WEBP", quality=WEBP_QUALITY, method=4)

    data = out.getvalue()
    logger.info("Thumbnail %s @%spx: %d -> %d bytes", url, width, len(raw), len(data))
    return data


@functools.lru_cache(maxsize=128)
def get_svg(url: str) -> Optional[bytes]:
    """
    Downloads an SVG unchanged (track layouts, ~15 KB). Served from our own
    origin so the page can measure the drawing on a canvas and trim its margins.

    :param url: The original SVG URL (must satisfy is_allowed() and end in .svg).
    :return: The SVG bytes, or None if not available.
    """
    return get_bytes(url)
