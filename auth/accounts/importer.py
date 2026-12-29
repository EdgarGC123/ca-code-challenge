"""Pure parsing of WordPress capabilities for the auth importer (DEC-042, DEC-043).

WordPress keeps a user's roles in the `wp_capabilities` usermeta as a PHP serialized
array, for example `a:1:{s:13:"administrator";b:1;}`. This module reads the role names
with a small scanner. It does not unserialize PHP, uses no library, and touches no
database, so it is tested on plain strings.
"""

import re

from ca_shared.roles import EDITOR, READER

ADMINISTRATOR = "administrator"
SUBSCRIBER = "subscriber"

_ARRAY_START = re.compile(r"a:(\d+):\{")
_STRING_KEY = re.compile(r's:(\d+):"([^"]*)";')
_BOOLEAN = re.compile(r"b:([01]);")


def parse_granted_roles(serialized):
    """Return the role names stored with value true, in stored order.

    Returns None when the value does not have the expected shape: string keys with
    boolean values. A key's length prefix must match its name, and nothing may follow
    the closing brace.
    """
    if not isinstance(serialized, str):
        return None
    start = _ARRAY_START.match(serialized)
    if start is None:
        return None
    position = start.end()
    granted = []
    for _ in range(int(start.group(1))):
        key = _STRING_KEY.match(serialized, position)
        if key is None or int(key.group(1)) != len(key.group(2)):
            return None
        position = key.end()
        flag = _BOOLEAN.match(serialized, position)
        if flag is None:
            return None
        position = flag.end()
        if flag.group(1) == "1":
            granted.append(key.group(2))
    if serialized[position:] != "}":
        return None
    return granted


def auth_role_for(serialized):
    """Map one user's `wp_capabilities` value to (auth role, note).

    `note` is None when the mapping is clean. Otherwise it is the reason the import
    report lists (DEC-042): administrator -> editor, subscriber -> reader, and anything
    else -> reader, reported.
    """
    granted = parse_granted_roles(serialized)
    if granted is None:
        return READER, "wp_capabilities missing, duplicated or unreadable"
    if granted == [ADMINISTRATOR]:
        return EDITOR, None
    if granted == [SUBSCRIBER]:
        return READER, None
    listed = ", ".join(granted) or "none"
    if ADMINISTRATOR in granted:
        return EDITOR, f"administrator with other roles ({listed})"
    return READER, f"unmapped roles ({listed})"
