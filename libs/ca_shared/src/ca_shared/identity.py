"""Deterministic user identity for migrated WordPress users (DEC-036, DEC-065).

Identity contract. Never change these values; a change would orphan every migrated user:

- Namespace: ``WP_USER_NAMESPACE`` below, a fixed UUID. It is not secret.
- Name: ``"wp-user:<WordPress user ID>"``, for example ``"wp-user:1"``.
- Result: ``uuid.uuid5(WP_USER_NAMESPACE, name)``.

The app and auth importers each compute this from the WordPress ID with no sync step.
The ``wp-user:`` prefix keeps these IDs apart from any other uuid5 names.
"""

import uuid

WP_USER_NAMESPACE = uuid.UUID("3b9f6e2a-7c41-4d8e-a5f0-91c2d7e4b618")


def wp_user_uuid(wp_user_id: int) -> uuid.UUID:
    """Return the stable UUID for a WordPress user ID.

    Raises TypeError for a non-int (including bool) and ValueError for an id below 1.
    """
    if isinstance(wp_user_id, bool) or not isinstance(wp_user_id, int):
        raise TypeError(f"wp_user_id must be an int, not {type(wp_user_id).__name__}")
    if wp_user_id < 1:
        raise ValueError(f"wp_user_id must be a positive integer, got {wp_user_id}")
    return uuid.uuid5(WP_USER_NAMESPACE, f"wp-user:{wp_user_id}")
