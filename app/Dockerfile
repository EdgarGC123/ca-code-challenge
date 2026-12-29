# Multi-stage build (DEC-054, DEC-061). Build context is the repo root (see docker-compose.yml).
# Stage 1 compiles the SCSS and the React island with Vite. Stage 2 is the Django `app` service
# (DEC-003, DEC-031) and copies in only the compiled output. Node is not in the final image.
FROM node:22 AS frontend

WORKDIR /frontend

# Install from the lockfile first so source edits do not invalidate this layer.
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

# Copy only what the build reads. The host's frontend/dist and frontend/node_modules are left out.
COPY frontend/vite.config.ts frontend/tsconfig.json ./
COPY frontend/scss/ ./scss/
COPY frontend/src/ ./src/
RUN npm run build

FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# mysqlclient has no Linux wheel (VERSIONS.md), so pip compiles it. These are the packages
# VERSIONS.md lists for Debian. libmariadb3 is the runtime library the extension links against.
# The build tools stay in the image: this is a take-home dev image, not a production one.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        pkg-config \
        default-libmysqlclient-dev \
        libmariadb3 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# The shared library comes from the local wheel folder built by `make lib-wheel` (DEC-065, DEC-066).
# --no-index stops pip from looking ca-shared up on PyPI. The exact version is pinned in
# requirements.txt, so the second install sees it as already satisfied. --no-deps: the wheel's
# PyJWT pin is not in /wheels, so requirements.txt installs PyJWT (pinned to the same version).
COPY libs/wheels/ /wheels/
RUN pip install --no-index --no-deps --find-links /wheels ca-shared==1.1.0

# Install dependencies first so code edits do not invalidate this layer.
COPY app/requirements.txt /app/requirements.txt
RUN pip install -r /app/requirements.txt

COPY app/ /app/

# Compiled frontend from stage 1 (DEC-054, DEC-061). It lives outside /app, so the ./app:/app
# bind mount in docker-compose.yml does not hide it. settings.py serves it via STATICFILES_DIRS.
COPY --from=frontend /frontend/dist /frontend_dist/dist

EXPOSE 8000
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
