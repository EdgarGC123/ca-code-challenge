#!/usr/bin/env bash
# Live end-to-end check of the auth flow on the running stack (B65; DEC-043, DEC-062 to DEC-064).
#
# Logs in as the seeded editor and reader, then checks PATCH /api/brands/<slug>/:
#   no token -> 401, reader -> 403, editor -> 200, and the new text appears in GET /api/brands/.
# At the end it restores the brand's stored short_description (DEC-143): a blank column is set back to blank
# with PATCH "", and text is restored as the card showed it. It then checks that the stored column matches
# its value from before the check.
#
# Prints HTTP status codes and PASS/FAIL lines only. Passwords, tokens, response bodies and stored text are never printed.
# Needs the stack running ('make up'), data imported ('make import') and dev passwords set
# ('make seed-passwords'). Usage: bash scripts/smoke-auth.sh

APP_URL="${APP_URL:-http://localhost:8000}"
AUTH_URL="${AUTH_URL:-http://localhost:8001}"
# Seeded WordPress logins (DEC-043, DEC-042): the only editor is 'admin', and 'sarah_k' is a reader.
EDITOR_USERNAME="${SMOKE_EDITOR_USERNAME:-admin}"
READER_USERNAME="${SMOKE_READER_USERNAME:-sarah_k}"

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="$ROOT/.env"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

failures=0

# Reads one value from .env. The file is grepped, not sourced, and the value is never printed.
env_value() {
  grep -E "^$1=" "$ENV_FILE" | head -n 1 | cut -d= -f2- | tr -d '"\r'
}

check() {
  # check LABEL EXPECTED ACTUAL
  if [ "$3" = "$2" ]; then
    echo "PASS $1: $3"
  else
    echo "FAIL $1: got $3, expected $2"
    failures=$((failures + 1))
  fi
}

# login USERNAME PASSWORD LABEL -> prints the access token on stdout (empty on failure); status goes to stderr.
login() {
  local status
  status=$(curl -s -o "$TMP_DIR/login.json" -w '%{http_code}' -X POST "$AUTH_URL/api/token/" \
    -H 'Content-Type: application/json' -d "{\"username\":\"$1\",\"password\":\"$2\"}")
  echo "login $3: $status" >&2
  # Django's JsonResponse writes "key": "value" with a space after the colon, so allow optional spaces.
  grep -oE '"access_token": *"[^"]*"' "$TMP_DIR/login.json" | head -n 1 | cut -d'"' -f4
}

# read_stored OUTFILE -> writes the stored short_description of the target brand to OUTFILE (DEC-143).
# It runs the read-only 'brand_short_description' command through 'make manage'. Output goes to a file, never
# to the screen. The make call fails when the command fails, so the caller can tell an error from a blank value.
read_stored() {
  (cd "$ROOT" && make -s manage ARGS="brand_short_description $BRAND_SLUG") > "$1"
}

# patch_status TOKEN TEXT -> prints the HTTP status of PATCH on the target brand.
# An empty TOKEN sends no Authorization header. TEXT is inserted raw, so it must already be valid JSON string content.
patch_status() {
  local auth_header=()
  if [ -n "$1" ]; then
    auth_header=(-H "Authorization: Bearer $1")
  fi
  curl -s -o /dev/null -w '%{http_code}' -X PATCH "$APP_URL/api/brands/$BRAND_SLUG/" \
    -H 'Content-Type: application/json' "${auth_header[@]}" -d "{\"short_description\":\"$2\"}"
}

EDITOR_PASSWORD="$(env_value DEV_EDITOR_PASSWORD)"
READER_PASSWORD="$(env_value DEV_READER_PASSWORD)"
if [ -z "$EDITOR_PASSWORD" ] || [ -z "$READER_PASSWORD" ]; then
  echo "DEV_EDITOR_PASSWORD or DEV_READER_PASSWORD is not set in .env. Run 'make seed-passwords' after 'make up'." >&2
  exit 1
fi

# Pick the first brand on the first page. The card's own slug and short_description come before any nested
# industry or review object. The raw JSON-escaped text is kept so it can be sent back unchanged.
LIST_FILE="$TMP_DIR/list.json"
curl -s -o "$LIST_FILE" "$APP_URL/api/brands/?page_size=50"
BRAND_SLUG="$(grep -oE '"slug":"[^"]*"' "$LIST_FILE" | head -n 1 | cut -d'"' -f4)"
ORIGINAL="$(grep -oE '"short_description":"([^"\\]|\\.)*"' "$LIST_FILE" | head -n 1 | sed -e 's/^"short_description":"//' -e 's/"$//')"
if [ -z "$BRAND_SLUG" ]; then
  echo "No brand found at $APP_URL/api/brands/. Run 'make import' first." >&2
  exit 1
fi
echo "target brand slug found; original short_description captured"

# DEC-143: read the stored column before any change. The API shows a blank column as the read-time summary
# (DEC-052), so only this read can tell a blank stored value from one that holds text.
STORED_BEFORE="$TMP_DIR/stored_before.txt"
STORED_AFTER="$TMP_DIR/stored_after.txt"
STORED_READ_OK=0
if read_stored "$STORED_BEFORE"; then
  STORED_READ_OK=1
  echo "stored short_description read before the check"
else
  echo "FAIL could not read the stored short_description (is 'make import' done?)"
  failures=$((failures + 1))
fi

EDITOR_TOKEN="$(login "$EDITOR_USERNAME" "$EDITOR_PASSWORD" editor)"
READER_TOKEN="$(login "$READER_USERNAME" "$READER_PASSWORD" reader)"

MARKER="Smoke auth check $(date +%s)"

check "PATCH with no token" 401 "$(patch_status "" "$MARKER")"
check "PATCH as reader" 403 "$(patch_status "$READER_TOKEN" "$MARKER")"
check "PATCH as editor" 200 "$(patch_status "$EDITOR_TOKEN" "$MARKER")"

AFTER_FILE="$TMP_DIR/after.json"
get_status=$(curl -s -o "$AFTER_FILE" -w '%{http_code}' "$APP_URL/api/brands/?page_size=50")
check "GET brands after editor PATCH" 200 "$get_status"
if grep -qF "$MARKER" "$AFTER_FILE"; then
  echo "PASS new text appears in GET /api/brands/"
else
  echo "FAIL new text not found in GET /api/brands/"
  failures=$((failures + 1))
fi

# Restore (DEC-143). A stored blank goes back as "" (PATCH accepts blank and clears the text, DEC-135). A stored
# text goes back as the card showed it, which is the same text. An empty stored file means the column was blank.
if [ -n "$EDITOR_TOKEN" ] && [ "$STORED_READ_OK" -eq 1 ]; then
  if [ -s "$STORED_BEFORE" ]; then
    RESTORE_TEXT="$ORIGINAL"
  else
    RESTORE_TEXT=""
  fi
  check "restore original short_description" 200 "$(patch_status "$EDITOR_TOKEN" "$RESTORE_TEXT")"

  if read_stored "$STORED_AFTER"; then
    STORED_MATCH=same
    cmp -s "$STORED_BEFORE" "$STORED_AFTER" || STORED_MATCH=different
    check "stored short_description after restore equals before" same "$STORED_MATCH"
  else
    echo "FAIL could not read the stored short_description after restore"
    failures=$((failures + 1))
  fi
else
  echo "FAIL restore skipped: no editor token or no stored value read"
  failures=$((failures + 1))
fi

if [ "$failures" -eq 0 ]; then
  echo "ALL CHECKS PASSED"
  exit 0
fi
echo "$failures check(s) FAILED"
exit 1
