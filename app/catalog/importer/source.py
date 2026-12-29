"""Read-only source queries for the WordPress importer (DEC-001, DEC-002).

Every query is a SELECT on the `legacy` alias. Values are bound as parameters,
and the IN lists are built from placeholders only, never by formatting values
into the SQL. Results are plain dicts and lists, so later steps never touch the
Django connection. Datetimes stay naive here: tagging them as UTC is the
transform's job (DEC-041).

`user_pass` is never selected (DEC-043 covers the password policy).
"""

from django.db import connections

LEGACY_ALIAS = "legacy"
INDUSTRY_TAXONOMY = "industry"
BRAND_POST_TYPE = "brand"
REVIEW_POST_TYPE = "review"
PUBLISHED_STATUS = "publish"
# Keeps each IN list well under MariaDB's placeholder limits while still batching.
IN_CHUNK_SIZE = 500


def _rows(sql, params=None):
    with connections[LEGACY_ALIAS].cursor() as cursor:
        cursor.execute(sql, params)
        columns = [column[0] for column in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]


def _placeholders(values):
    return ", ".join(["%s"] * len(values))


def fetch_industries():
    """Industry terms: the terms attached to the `industry` taxonomy."""
    return _rows(
        """
        SELECT t.term_id, t.name, t.slug
        FROM wp_terms AS t
        JOIN wp_term_taxonomy AS tt ON tt.term_id = t.term_id
        WHERE tt.taxonomy = %s
        ORDER BY t.term_id
        """,
        [INDUSTRY_TAXONOMY],
    )


def fetch_users():
    """WordPress users. Only the identity columns; never `user_pass`."""
    return _rows("SELECT ID, user_login, display_name FROM wp_users ORDER BY ID")


def _fetch_published_posts(post_type):
    return _rows(
        """
        SELECT ID, post_name, post_title, post_content, post_excerpt,
               post_author, post_date_gmt, post_modified_gmt, post_status
        FROM wp_posts
        WHERE post_type = %s AND post_status = %s
        ORDER BY ID
        """,
        [post_type, PUBLISHED_STATUS],
    )


def fetch_brands():
    """Published `brand` posts."""
    return _fetch_published_posts(BRAND_POST_TYPE)


def fetch_reviews():
    """Published `review` posts."""
    return _fetch_published_posts(REVIEW_POST_TYPE)


def fetch_skipped_by_status():
    """Brand and review posts that are not published, counted per type and status.

    The import report shows these as skipped-by-status.
    """
    return _rows(
        """
        SELECT post_type, post_status, COUNT(*) AS post_count
        FROM wp_posts
        WHERE post_type IN (%s, %s) AND post_status <> %s
        GROUP BY post_type, post_status
        ORDER BY post_type, post_status
        """,
        [BRAND_POST_TYPE, REVIEW_POST_TYPE, PUBLISHED_STATUS],
    )


def fetch_postmeta(post_ids):
    """Postmeta for the given post IDs, in batched IN queries (no per-post query).

    Returns {post_id: {meta_key: [meta_value, ...]}}. WordPress allows several
    rows with the same key, so values are kept as a list in meta_id order rather
    than letting one silently overwrite the others. Every requested ID appears
    in the result, even if it has no meta.
    """
    ids = sorted({int(post_id) for post_id in post_ids})
    meta = {post_id: {} for post_id in ids}
    for start in range(0, len(ids), IN_CHUNK_SIZE):
        chunk = ids[start:start + IN_CHUNK_SIZE]
        rows = _rows(
            f"""
            SELECT post_id, meta_key, meta_value
            FROM wp_postmeta
            WHERE post_id IN ({_placeholders(chunk)})
            ORDER BY meta_id
            """,
            chunk,
        )
        for row in rows:
            meta[row["post_id"]].setdefault(row["meta_key"], []).append(row["meta_value"])
    return meta


def fetch_brand_industry_terms():
    """Industry term links for brand posts, first term first.

    Each row is {object_id, term_id, term_order}. A brand can carry more than one
    industry term; the transform applies DEC-037 (first term wins, brand flagged).
    """
    return _rows(
        """
        SELECT tr.object_id, tt.term_id, tr.term_order
        FROM wp_term_relationships AS tr
        JOIN wp_term_taxonomy AS tt ON tt.term_taxonomy_id = tr.term_taxonomy_id
        JOIN wp_posts AS p ON p.ID = tr.object_id
        WHERE tt.taxonomy = %s AND p.post_type = %s
        ORDER BY tr.object_id, tr.term_order, tt.term_id
        """,
        [INDUSTRY_TAXONOMY, BRAND_POST_TYPE],
    )
