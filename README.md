# ConsumerAffairs take-home: Django app, auth service and WordPress source

This repo holds the migration of a small consumer-reviews site from WordPress to Django: a server-rendered site and REST API (`app`), a separate auth service (`auth`), a React `<BrandList />` island on the homepage, and an SCSS tree. The original WordPress site stays in the stack as the data source and for side-by-side comparison. The WordPress section is further down.

Planning suggestions came from my AI assistant (Grok Bot), and the implementation was written with Claude Code under my review.

Docker is the only requirement. Every command below is a `make` target.

## Key decisions

The full decision log is private; this section summarises it.

**Modeling**

- **Ratings are derived.** A brand's average is calculated from its reviews on every read. WordPress's hand-typed `average_rating` is kept only as a backend `legacy_rating` and is never shown. It disagrees with the reviews for four of five brands, always higher, by up to 0.82. The import report lists each gap.
- **Typed fields, no JSON.** The six meaningful brand metadata keys become typed columns. The four ACF bookkeeping keys are dropped on purpose, and any other unknown key is reported. Postgres CHECK constraints (rating 1 to 5, founded year 1800 to 2100) and required foreign keys enforce rules WordPress checked only in its admin.
- **Users.** The app keeps a mirror of users with display names only: no passwords and no roles. Auth holds the credentials and roles. Both services derive the same user ID as a uuid5 from one fixed namespace and `wp-user:<id>`, so neither import needs the other to run first. WordPress password hashes are not copied. Imported users get unusable passwords, and `make seed-passwords` sets the local logins.
- **Industry** is a single foreign key on Brand. A brand with several industry terms imports the first one and is flagged in the report.
- **Sanitize at render.** Imported HTML is stored as it was and cleaned with an nh3 allow-list when rendered. Blind `|safe` is never used. The API is different: card text is plain text, with tags stripped and entities decoded on read and on PATCH, so the React island never receives markup.
- **Top review.** On `GET /api/brands/`, "top review" means the brand's highest-rated review. Ties go to the newest review, then to the higher id. The card shows its title, rating, reviewer name, a plain-text snippet of about 160 characters, and a link to the review. A brand with no reviews gets `null`. A production site with helpfulness votes would rank by helpfulness instead.

**Where I chose my AI assistant's default over my own preference**

- **Nullable `wp_id` on every migrated table.** I first wanted no WordPress ID columns in the app database, keeping only the deterministic uuid5 user IDs, because it felt cleaner. My AI assistant's proposal was a nullable, unique `wp_id` on every migrated table. I adopted it because it makes re-runs simple upserts and lets me spot-check rows against WordPress during the cutover, and it can be dropped in one migration once WordPress is retired.

**Where I overrode my AI assistant's default**

- **Live auth check on every save.** My AI assistant recommended a short-lived JWT verified locally. I pushed for also confirming with auth on every save, so a revoked or demoted user is stopped on the next save. The cost is one extra call per write, and writes are rare. If auth is down, the save fails with `503` rather than falling back to the JWT alone.
- **Read-only database user.** My AI assistant's default was the existing `wp` login, which can write to WordPress, so a bug could change source data. With a SELECT-only user, the same bug fails loudly.
- **Short description excerpts.** My AI assistant's first rule never let the importer touch `short_description`. I revised it, because it would silently drop real WordPress excerpts added during cutover. Non-empty excerpts are now imported, and blank ones leave edits alone.

**What I'd do differently for production**

- Replace whole-table reads and the single transaction with keyset batches and per-batch commits, and decide how dry runs behave (see "Scaling to 100x").
- Add access and refresh tokens, and compare CSS declarations as well as selectors.
- Move industry to many-to-many if a brand ever needs several. The log has a migration path that needs no re-import.
- A real WSGI server, and a private package index for the shared library.

## Running everything

### First run

```bash
cp .env.example .env     # local config; set DEV_EDITOR_PASSWORD and DEV_READER_PASSWORD in .env
make keys                # creates the JWT keypair in keys/ (git-ignored); 'make up' runs it too if missing
make up                  # starts db, wordpress, phpmyadmin, postgres, app and auth
make status              # check that the containers are running
make import              # runs migrations for app and auth, then imports the WordPress data and users
make seed-passwords  # sets the local editor and reader passwords (needs AUTH_DEBUG on, which is the default)
```

- `make up` does not import data. Run `make import` after the containers are up.
- `make import` runs the migrations itself, so a fresh stack needs no separate migrate step. It is safe to re-run: a second run creates and updates nothing. `make import ARGS="--dry-run"` rolls the import back, so it writes nothing.
- `make seed-passwords` also runs the auth migrations first. It refuses to run unless `AUTH_DEBUG` is on. Never put real passwords in tracked files; keep them in `.env`.

### URLs

| What | URL |
|---|---|
| Django app (pages and API), including the `<BrandList />` homepage | <http://localhost:8000> |
| Auth service | <http://localhost:8001> |
| WordPress source site | <http://localhost:8080> (admin login: `admin` / `admin`) |
| phpMyAdmin (optional) | <http://localhost:8081> |

### Old MariaDB volume (reviewers)

The read-only MariaDB user is created by the database's first-boot init script. Init scripts run only on an empty volume, so a stack started before that change does not have the user. If you have an old volume, run this once:

```bash
make reset               # stops everything and deletes ALL volumes, including the Django Postgres data
make up
make import
make seed-passwords
```

A fresh clone gets the user automatically on its first `make up`, and you do not need this step.

### Frontend and SCSS

`<BrandList />` is a React + TypeScript island built with Vite. The SCSS is compiled by the same build. The build writes `frontend/dist/`, which is git-ignored and not committed.

- `make frontend-install`: installs the npm packages into the named volume `ca-frontend-node-modules`. Run it once before `make frontend-build`, which needs those packages.
- `make frontend-build`: builds `frontend/dist/main.css` (the SCSS) and `frontend/dist/brand-list.js` (the React island), in a throwaway `node:22` container. No host Node is needed.
- The `app` Docker build runs the same build in its first stage (`npm ci`, then `npm run build`), so the compiled files come from `make build`, or from `make up` when the image is not built yet, with no frontend target needed. `make up` does not rebuild an existing image, so after changing frontend code run `make build` and then `make up`.

### Tests

```bash
make test-app            # pytest for app, in the app container (ARGS="..." passes options through)
make test-auth           # pytest for auth, in the auth container
make test-lib            # pytest for libs/ca_shared, in a throwaway python:3.14-slim container
make test-frontend       # Vitest (jsdom) for frontend/
make test                # all four suites in order; fails if any fails
```

### Other commands

```bash
make manage ARGS="check"       # manage.py in the app container
make manage-auth ARGS="check"  # manage.py in the auth container (runs migrate first)
make logs                      # tail the wordpress and db logs
make down                      # stop containers (keeps data)
make lib-wheel                 # rebuild libs/wheels/ after changing libs/ca_shared (wheels are committed)
```

Run `make help` for the full list of targets.

### Shared library (`ca_shared`)

`libs/ca_shared/` is the shared Python package that `app` and `auth` both depend on. It holds the token format, role names, the auth-check client, the DRF permission class, and the uuid5 identity helper, because those are the parts the two services must agree on. Full documentation is in **[libs/ca_shared/README.md](libs/ca_shared/README.md)**. In short:

- **Tests:** `make test-lib` runs them in a throwaway container, with no Docker stack or database needed.
- **Versions:** each release is a wheel in `libs/wheels/` (`1.0.0` and `1.1.0` are kept). Each service pins one exact version in its own `requirements.txt` and Dockerfile, so an upgrade means changing one pin, running `make lib-wheel`, and rebuilding that service.
- **Production:** wheels would come from a private package index instead of the local folder. That is not built here.
- **Breaking changes:** the documented plan is a staged rollout (expand and contract), so old and new token formats are both accepted for a period. It is not implemented: only one token format exists today. See the library README for the steps.

---

## WordPress migration

The migration copies the WordPress catalog into the app's Postgres database and the WordPress users into the auth database. It is re-runnable. WordPress is only ever read: the importer connects through a dedicated MariaDB user that has `SELECT` only on the WordPress database, so a bug cannot change the source data.

### Run and re-run

```bash
make up      # starts the stack, including the WordPress source
make import  # migrates app, imports the catalog, migrates auth, imports the users
```

`make import` runs four steps in order: `migrate` and `import_wp` in the app container, then `migrate` and `import_wp_users` in the auth container. Make stops at the first failing step, so if `import_wp` exits non-zero, the user import does not run.

Running `make import` again is safe. Rows are matched on the WordPress ID, `wp_id`. Auth users are keyed by a UUID derived from the same ID. An unchanged row is left alone, so a second run reports every row as `unchanged` and writes nothing. A re-run also never overwrites a role an operator changed in auth, or an auth password.

A real run is all-or-nothing. If any record is not imported (an error in the report), the whole import of that importer rolls back: nothing is written, the report ends with `Rolled back: N error(s); nothing was written.`, and the command exits non-zero. Fix the WordPress record and run `make import` again. Warnings never roll back. This replaces the earlier behaviour, where the rows that did import were kept (DEC-141).

`--dry-run` rehearses a run: `make import ARGS="--dry-run"` passes the flag to both importers, which then roll back, so no imported data is written. The `migrate` steps still run, because they only change the schema. The report starts with `DRY RUN: nothing was written.`

### Where the data comes from

- The importer reads published `brand` and `review` posts, the `industry` terms and the WordPress users, all with `SELECT` statements. It never reads `user_pass`.
- The read-only user is named by `LEGACY_DB_USER` in `.env`. Its grant is `SELECT` on the WordPress database only. The init script creates it on the first boot of an empty volume. An older volume needs `make reset` once.
- Timestamps come from the WordPress `*_gmt` columns and are stored as UTC.

### What the report shows

Every run prints these sections:

- **Per entity**: rows read, created, updated, unchanged and skipped, with a reason for each skip.
- **Skipped by status**: WordPress posts that are not published. These are not imported on purpose.
- **Errors**: records that were not imported. Any error makes the command exit non-zero and, on a real run, rolls back the whole import (see Run and re-run).
- **Warnings**: records that were imported, but a value was changed or could not be checked, such as a reviewer name that does not match. Warnings never fail the run.
- **Reconciliation**: for each entity, rows read from WordPress, rows expected after skips, and rows now in Postgres, marked `OK` or `MISMATCH`.
- **Reviews per brand and legacy rating**: each brand's review count and the mean of its imported ratings, beside the hand-typed legacy rating and the gap between them. The legacy rating is for audit only and is never shown on the site.
- **Result**: the error count.

The auth import prints one line: users created, updated and unchanged. On the seeded dump, a re-run shows every row unchanged and zero errors.

### Scaling to 100x

The seeded dump is small (5 brands, 60 reviews), and the code is written for that size. At 100x it would need these changes. None of them is built, and none has been benchmarked:

- **Current limits.** Each source query returns a whole table in memory (`fetchall`). Only the postmeta lookups are chunked, at 500 IDs per query. The whole run is one transaction. The loader reads every existing row of a model before comparing, and it saves changed rows one at a time.
- **Keyset reads.** Read in batches with `WHERE ID > last_id ORDER BY ID LIMIT n`, instead of one query per table.
- **Per-batch transactions.** Commit each batch separately and add up the report counts across batches. The unique `wp_id` makes a batch safe to retry, so a failed run resumes by running again.
- **Keyed comparison.** Look up each batch's existing rows by `wp_id`, instead of loading the whole table. Save changed rows with `bulk_update`.
- **Open question for dry runs.** With per-batch commits, `--dry-run` can no longer roll back one transaction. It would have to either roll back each batch or skip writes. That choice is not made.

---

## Tokens, the protected write, revocation and outages

Only one endpoint needs a login: `PATCH /api/brands/<slug>/` in the app, which edits a brand's `short_description`. Public pages and the list GET endpoints (`/api/brands/`, `/api/industries/`) ignore tokens. There is no login UI and no refresh token.

### Get a token

The seeded logins are `admin` (editor) and `sarah_k` (reader). Their passwords come from `.env` (`make seed-passwords` sets them) and are never written to a tracked file. The command below reads the password from `.env` into a shell variable without printing it:

```bash
EDITOR_PASSWORD=$(grep '^DEV_EDITOR_PASSWORD=' .env | cut -d= -f2-)
curl -s -X POST http://localhost:8001/api/token/ \
  -H 'Content-Type: application/json' \
  -d "{\"username\": \"admin\", \"password\": \"$EDITOR_PASSWORD\"}"
```

A good login returns `{"access_token": "...", "token_type": "Bearer", "expires_in": 3600}`. The token is valid for one hour. A wrong password, an unusable password or an inactive user returns `401` with a generic error.

To keep the editor's token in `TOKEN` for the PATCH examples below:

```bash
TOKEN=$(curl -s -X POST http://localhost:8001/api/token/ -H 'Content-Type: application/json' \
  -d "{\"username\": \"admin\", \"password\": \"$EDITOR_PASSWORD\"}" | grep -oE '"access_token": *"[^"]*"' | cut -d'"' -f4)
```

### PATCH examples: 401, 403, 200

Use any slug from `GET http://localhost:8000/api/brands/`, for example `acme-insurance`. Each command prints only the HTTP status code.

```bash
# 401: no Authorization header
curl -s -o /dev/null -w '%{http_code}\n' -X PATCH http://localhost:8000/api/brands/acme-insurance/ \
  -H 'Content-Type: application/json' -d '{"short_description": "New card text"}'

# 403: a valid token for a reader (sarah_k)
READER_PASSWORD=$(grep '^DEV_READER_PASSWORD=' .env | cut -d= -f2-)
READER_TOKEN=$(curl -s -X POST http://localhost:8001/api/token/ -H 'Content-Type: application/json' \
  -d "{\"username\": \"sarah_k\", \"password\": \"$READER_PASSWORD\"}" | grep -oE '"access_token": *"[^"]*"' | cut -d'"' -f4)
curl -s -o /dev/null -w '%{http_code}\n' -X PATCH http://localhost:8000/api/brands/acme-insurance/ \
  -H "Authorization: Bearer $READER_TOKEN" -H 'Content-Type: application/json' -d '{"short_description": "New card text"}'

# 200: a valid token for an editor (admin); the response is the updated card
curl -s -X PATCH http://localhost:8000/api/brands/acme-insurance/ \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{"short_description": "New card text"}'
```

The 200 example changes the public card. Restore the old text with another PATCH, or run `bash scripts/smoke-auth.sh`, which logs in, checks 401, 403 and 200, and restores the stored `short_description`: a blank stored value goes back to blank, and the script then checks that the stored value matches what it was before. It reads the stored value with `make manage ARGS="brand_short_description <slug>"`, which prints the raw column (nothing when blank). Only `short_description` is writable. Any other key returns `400`, and a blank value clears the stored text so the card falls back to its summary.

### Why two checks

On each PATCH the app does two things, in order:

1. **Local check.** It verifies the JWT's signature (RS256) and expiry with the public key only. A forged or expired token gets `401` here, with no call to auth.
2. **Auth check.** It calls auth's internal endpoint `POST /internal/verify-token/` with the shared secret header. Auth loads the user from the database and returns the current role. A missing, inactive or deleted user gets `401`. A non-editor gets `403`.

The local check is cheap and rejects forgeries. The auth check is what makes revocation and role changes work, because a JWT alone cannot show a change made after it was issued. The app never trusts the role inside the token. The private key stays in auth. The app holds only the public key, so a leaked app container cannot forge tokens.

### Changes take effect on the next save

Run these operator commands with `make manage-auth`, which applies the auth migrations first:

```bash
make manage-auth ARGS="set_role sarah_k editor"    # promote; sarah_k's next PATCH uses the editor role
make manage-auth ARGS="set_role sarah_k reader"    # demote; the next PATCH returns 403
make manage-auth ARGS="set_active sarah_k --disable"  # disable; the next PATCH returns 401 and logins fail
make manage-auth ARGS="set_active sarah_k --enable"   # restore access
```

No new login is needed after a change, and the old token does not have to expire first. The change applies on the very next PATCH, because auth reads the role and the active flag from the database on every check. `make import` does not undo these changes: a re-import never overwrites a role an operator set.

### When auth is down

If auth cannot confirm a token, the PATCH fails closed:

- The app waits up to **10 seconds** for auth (`CA_SHARED_AUTH_TIMEOUT`, default 10).
- If auth times out, cannot be reached, or returns any error response other than a rejected token, the app returns **`503 Service Unavailable`** right away and saves nothing.
- Requests with a bad or expired token still get `401` without calling auth, so they do not wait.
- Public pages and GET endpoints are not affected.

Falling back to the JWT alone during an outage would let a revoked user with an unexpired token save, so the app never does it.

### Keys

`make keys` (which `make up` runs) creates the JWT keypair in `keys/` once. It never overwrites an existing key, so `make up` does not invalidate issued tokens. `make keys` also stops with an error if `keys/jwt_public.pem` is missing or is not a file, so `make up` starts nothing in that case.

The app container gets only the public key, as a single-file mount. It never gets the private key or the `keys/` folder. Because the mount is bound to one file, it does not follow a regenerated key, and the app caches the key it reads. Rotating the key therefore takes three steps:

1. Delete `keys/jwt_private.pem` and `keys/jwt_public.pem` (if a directory was created at the public key path, remove it with `rm -r`).
2. Run `make keys`.
3. Recreate the two containers that read the keys: `docker compose up -d --force-recreate app auth`.

Skipping step 3 leaves the app on the old key, so new tokens fail there. Every token issued before the rotation then fails. If the public key is missing while the app is running, PATCH returns `503` and the reason is logged. Public pages and GET endpoints are unaffected.

---

## WordPress source site

The original WordPress site is still in the stack as the data source for `make import` and for side-by-side comparison. It is a small consumer-reviews directory: **brands** with profile pages, and user-submitted **reviews** linked to each brand, with ACF fields and Yoast SEO metadata. The seeded dump has 5 brands and 60 reviews. Its database (MariaDB, service `db`) is imported from `db/dump.sql` on first boot, so no manual setup is needed.

- **URLs:** WordPress is at <http://localhost:8080> (admin login: `admin` / `admin`). Optional phpMyAdmin is at <http://localhost:8081>.
- **Make targets a reviewer needs:**

  ```bash
  make up                      # start the stack, including WordPress on port 8080
  make status                  # show running services
  make logs                    # tail the wordpress and db logs
  make wp ARGS="plugin list"   # run wp-cli inside the stack
  make down                    # stop containers (keeps volumes)
  make reset                   # stop AND wipe ALL volumes, including Django's Postgres data; run make import again after
  ```

- **MariaDB volume:** the read-only import user is created only when the volume is first created. An older volume needs the one-time reset in "Old MariaDB volume" above.
- **Site URL:** the dump hardcodes `http://localhost:8080`. A different port needs the `WP_HOME` and `WP_SITEURL` overrides.
