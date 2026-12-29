SHELL := /bin/bash
COMPOSE := docker compose
WPCLI := $(COMPOSE) run --rm wpcli

# 'keys' is listed as phony because a keys/ directory exists and would otherwise make the target look up to date.
.PHONY: help up down logs reset wp bootstrap dump status build manage manage-auth import keys seed-passwords test test-app test-auth test-lib lib-wheel frontend-install frontend-build test-frontend

help:
	@echo "Targets:"
	@echo "  help            Show this list"
	@echo "  up              Start db + wordpress + phpmyadmin + postgres + app + auth"
	@echo "  down            Stop containers (preserve data)"
	@echo "  reset           Stop containers AND wipe DB volume (full cold start on next 'up')"
	@echo "  logs            Tail wordpress + db logs"
	@echo "  wp ARGS=\"...\" Run wp-cli inside the stack (e.g. make wp ARGS=\"plugin list\")"
	@echo "  bootstrap       One-shot: install WP core + plugins + seed all content"
	@echo "  dump            Export current DB to db/dump.sql"
	@echo "  status          Show running services"
	@echo "  build           Build the app image"
	@echo "  manage ARGS=\"...\" Run manage.py in the app container (e.g. make manage ARGS=\"check\")"
	@echo "  import          Import WordPress data into Postgres and WordPress users into auth (run after 'make up'; re-runnable). ARGS=\"--dry-run\" rolls back"
	@echo "  manage-auth ARGS=\"...\" Run manage.py in the auth container (e.g. make manage-auth ARGS=\"check\")"
	@echo "  keys            Generate the local JWT keypair in keys/ if missing (DEC-062); 'up' runs it first"
	@echo "  seed-passwords  Set DEV_EDITOR_PASSWORD / DEV_READER_PASSWORD on local editors and readers (DEC-043). Local only: needs DEBUG on"
	@echo "  test-app ARGS=\"...\" Run pytest for app in the app container"
	@echo "  test-auth ARGS=\"...\" Run pytest for auth in the auth container"
	@echo "  test-lib        Run pytest for libs/ca_shared in a throwaway python:3.14-slim container"
	@echo "  lib-wheel       Build libs/ca_shared into libs/wheels/ (DEC-066), then 'docker compose build app'"
	@echo "  frontend-install Install frontend/ npm packages into the named volume ca-frontend-node-modules (DEC-054)"
	@echo "  frontend-build  Build frontend/dist: dist/main.css and dist/brand-list.js (DEC-061)"
	@echo "  test-frontend   Run Vitest (jsdom) for frontend/"
	@echo "  test            Run all four suites in order (test-lib, test-app, test-auth, test-frontend); fails if any fails"

up: keys
	$(COMPOSE) up -d db wordpress phpmyadmin postgres app auth

# DEC-062: local RS256 keypair in keys/, which is git-ignored (B01). Skipped when the private key exists,
# so 'make up' never rotates it. The auth service mounts ./keys read-only, so this one run mounts keys/
# writable at /gen and points the key paths there. --no-deps starts no database: key generation does not use one.
keys:
	@if [ -f keys/jwt_private.pem ]; then echo "keys/jwt_private.pem exists; skipping key generation"; \
	else mkdir -p keys && $(COMPOSE) run --rm --no-deps -v "$(CURDIR)/keys:/gen" -e JWT_PRIVATE_KEY_PATH=/gen/jwt_private.pem -e JWT_PUBLIC_KEY_PATH=/gen/jwt_public.pem auth python manage.py generate_jwt_keys; fi
	@# F05: app mounts keys/jwt_public.pem as one file. If it is absent, Docker creates a directory there, and the app
	@# cannot read a key. Fail here, so 'make up' (which depends on this target) starts nothing. See README, Keys.
	@if [ ! -f keys/jwt_public.pem ]; then echo "keys/jwt_public.pem is missing or is not a file (a directory here means Docker created it from a missing file). Remove keys/jwt_private.pem and keys/jwt_public.pem (use rm -r for a directory), then run 'make keys' and recreate app and auth (README, Keys)." >&2; exit 1; fi

# DEC-043: local development only. Sets the known editor and reader passwords from .env (DEC-043), with Django's
# hasher. The command refuses unless DEBUG is on. DEC-128: migrate runs first so a fresh stack works; it is idempotent.
seed-passwords:
	$(COMPOSE) run --rm auth python manage.py migrate --noinput
	$(COMPOSE) run --rm auth python manage.py seed_dev_passwords

build:
	$(COMPOSE) build app

manage:
	$(COMPOSE) run --rm app python manage.py $(ARGS)

# Auth service (DEC-003, DEC-004). DEC-128: migrate runs first so a fresh stack works without a manual step;
# it is idempotent (a no-op once applied), the same pattern as 'make import'.
manage-auth:
	$(COMPOSE) run --rm auth python manage.py migrate --noinput
	$(COMPOSE) run --rm auth python manage.py $(ARGS)

# DEC-045: not part of 'up'. Run it separately after the stack is up.
# DEC-128: each migrate runs first so a fresh stack works; it is idempotent (a no-op once applied).
# Auth users come after the app import (B58). ARGS (--dry-run) goes to both importers, so a dry run writes nothing.
import:
	$(COMPOSE) run --rm app python manage.py migrate --noinput
	$(COMPOSE) run --rm app python manage.py import_wp $(ARGS)
	$(COMPOSE) run --rm auth python manage.py migrate --noinput
	$(COMPOSE) run --rm auth python manage.py import_wp_users $(ARGS)

test-app:
	$(COMPOSE) run --rm app pytest $(ARGS)

test-auth:
	$(COMPOSE) run --rm auth pytest $(ARGS)

# Throwaway container (no compose service). The library is copied inside the container first,
# so pip's build step writes nothing into the mounted source tree. The mount is read-only.
test-lib:
	docker run --rm -v "$(CURDIR)/libs/ca_shared:/src:ro" python:3.14-slim sh -c 'cp -r /src /work && cd /work && pip install -q ".[test]" && python -m pytest -q'

# Builds the versioned wheel (DEC-066) into libs/wheels/, which app/Dockerfile installs from.
# Same pattern as test-lib: the source is copied inside the container, and only the wheel
# is written to the mounted output folder. Older wheels in libs/wheels/ are kept.
lib-wheel:
	mkdir -p "$(CURDIR)/libs/wheels"
	docker run --rm -v "$(CURDIR)/libs/ca_shared:/src:ro" -v "$(CURDIR)/libs/wheels:/out" python:3.14-slim sh -c 'cp -r /src /work && cd /work && pip wheel --no-deps -w /out .'

# Frontend (DEC-054, DEC-061): throwaway node:22 containers. frontend/ is mounted read-write so
# package-lock.json and frontend/dist are written to the host. node_modules lives in a named
# volume, so the host never needs Node installed and the Linux-built packages stay out of the tree.
frontend-install:
	docker run --rm -v "$(CURDIR)/frontend:/app" -v ca-frontend-node-modules:/app/node_modules -w /app node:22 npm install

frontend-build:
	docker run --rm -v "$(CURDIR)/frontend:/app" -v ca-frontend-node-modules:/app/node_modules -w /app node:22 npm run build

test-frontend:
	docker run --rm -v "$(CURDIR)/frontend:/app" -v ca-frontend-node-modules:/app/node_modules -w /app node:22 npm test

# Aggregate: prerequisites run left to right, and make stops at the first failing suite, so any failure fails 'make test'.
test: test-lib test-app test-auth test-frontend

down:
	$(COMPOSE) down

reset:
	$(COMPOSE) down -v
	@echo "Volume wiped. Run 'make up' to start fresh from db/dump.sql"

logs:
	$(COMPOSE) logs -f wordpress db

wp:
	$(WPCLI) $(ARGS)

bootstrap:
	$(COMPOSE) run --rm --entrypoint bash wpcli /scripts/seed.sh

dump:
	@mkdir -p db
	$(COMPOSE) exec db sh -c 'mariadb-dump -u root -p"$$MYSQL_ROOT_PASSWORD" --default-character-set=utf8mb4 --add-drop-table --skip-extended-insert "$$MYSQL_DATABASE"' > db/dump.sql
	@echo "Wrote db/dump.sql ($$(wc -l < db/dump.sql) lines)"

status:
	$(COMPOSE) ps
