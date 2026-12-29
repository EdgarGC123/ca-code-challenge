"""Allow-list for brand website links (F03, DEC-015).

Only http and https links are kept or rendered, so `javascript:`, `data:` and
other schemes never reach an `href`. This module is pure: it does not import
Django, so the importer can use it too.
"""

from urllib.parse import urlsplit

ALLOWED_LINK_SCHEMES = frozenset({"http", "https"})


def is_allowed_link(value: str) -> bool:
    """True only when `value` parses and its scheme is http or https.

    `urlsplit` lowercases the scheme, so `HTTPS://` is accepted. A malformed
    value (for example an unclosed IPv6 bracket) is rejected, not raised.
    """
    try:
        scheme = urlsplit(value).scheme
    except ValueError:
        return False
    return scheme in ALLOWED_LINK_SCHEMES
