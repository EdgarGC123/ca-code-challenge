# ca-shared

Shared Python package for the ConsumerAffairs `app` and `auth` services.
Version `1.1.0`. Import package: `ca_shared`. The core modules have no third-party dependencies
except PyJWT, and nothing imports Django unless the optional `drf` extra is installed.

The package holds only the contract the two services must agree on. Everything single-service
stays in its own service.

## Modules and why each is shared

| Module | What it holds | Why it is shared |
|---|---|---|
| `ca_shared.roles` | Role names `READER = "reader"`, `EDITOR = "editor"`, and `ALL_ROLES`. | Auth issues the role and `app` enforces it. Both must spell it the same way. |
| `ca_shared.tokens` | Issuing and verifying RS256 JWTs, the claim names (`sub`, `role`, `iat`, `exp`) and the one-hour default lifetime. | Auth signs and `app` verifies. A claim name that differs on one side breaks every token. |
| `ca_shared.auth_client` | The call `app` makes to auth to confirm a token: 10-second timeout, fail-closed behavior (401 for a rejected token, 503 for any outage, nothing saved). | CHALLENGE.md puts the permission-check code in the package. |
| `ca_shared.drf` | DRF authentication class and editor permission class for `PATCH /api/brands/<slug>/`. Needs the `drf` extra. | Same reason as `auth_client`. Only `app` uses it today, and it builds on the shared token code. |
| `ca_shared.identity` | `wp_user_uuid()`, a uuid5 over the WordPress user ID with a fixed namespace (see below). | Both importers must compute the same UUID for the same WordPress user. |

Kept out on purpose: Django models, service settings, migrations, brand and review code, templates,
importer logic. Keys and secrets come from environment configuration, never from the package.

## Identity contract (never change)

Migrated WordPress users get the same UUID in both services. Each importer computes it on its own
from the WordPress user ID, so there is no sync step and no required import order.

| Part | Value |
|---|---|
| Namespace | `WP_USER_NAMESPACE = 3b9f6e2a-7c41-4d8e-a5f0-91c2d7e4b618` |
| Name | `wp-user:<WordPress user ID>`, for example `wp-user:1` |
| Result | `uuid.uuid5(WP_USER_NAMESPACE, name)` |

`wp_user_uuid(wp_user_id)` implements this. It raises `TypeError` for a non-int (including `bool`)
and `ValueError` for an id below 1.

The namespace value is fixed and not secret. Changing it or the `wp-user:` prefix would give every
migrated user a new ID and orphan their reviews, so both are frozen. The namespace was typed by
hand, not generated from anything, and is recorded in this file and in `identity.py`.

## Versions, wheels and pins

Wheels live in `libs/wheels/`, one file per version. Older wheels are kept, so a service that stays
on an older version can still install it:

- `ca_shared-1.0.0-py3-none-any.whl`
- `ca_shared-1.1.0-py3-none-any.whl`

**Build a new wheel.** Bump `version` in `pyproject.toml` and `__version__` in
`src/ca_shared/__init__.py`, then run `make lib-wheel`. The target builds in a throwaway container
and writes only the wheel into `libs/wheels/`.

**Pin it.** Each service pins one exact version and installs that wheel during its Docker build:

- `app/requirements.txt`: `ca-shared[drf]==1.1.0`
- `app/Dockerfile`: `pip install --no-index --find-links /wheels ca-shared==1.1.0`

To upgrade `app` alone, change both lines to the new version, run `make lib-wheel`, and rebuild
`app`. `auth` is pinned separately and does not move with it.

**Production** would publish wheels to a private package index instead of the local folder. That is
not built here.

**Breaking changes** follow a documented rollout plan (expand and contract), not implemented code.
The plan: first deploy an `app` that accepts the old and new token formats, then deploy `auth`
issuing the new format, then remove the old format once old tokens have expired. No second token
format is built in this repo.

## Tests

`make test-lib` runs the tests in a throwaway `python:3.14-slim` container. It copies this folder
inside the container, installs `.[test]`, and runs pytest, so no build output is written into the
source tree. The tests fake the auth service and need no Docker stack or database.
