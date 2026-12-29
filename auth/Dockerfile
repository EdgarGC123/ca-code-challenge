# Dockerfile for the `auth` service (DEC-003, DEC-031, DEC-066). Build context is the repo root (see docker-compose.yml).
# Same base and system packages as app/Dockerfile, without the frontend build stage: auth serves no pages.
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# mysqlclient has no Linux wheel (VERSIONS.md), so pip compiles it. auth reads the WordPress `legacy`
# alias too (DEC-001), so it needs the same MariaDB client libraries as app.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        pkg-config \
        default-libmysqlclient-dev \
        libmariadb3 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Shared library from the local wheel folder (DEC-065, DEC-066). Same install as app/Dockerfile:
# --no-index keeps pip off PyPI for ca-shared, --no-deps because requirements.txt pins PyJWT itself.
COPY libs/wheels/ /wheels/
RUN pip install --no-index --no-deps --find-links /wheels ca-shared==1.1.0

COPY auth/requirements.txt /app/requirements.txt
RUN pip install -r /app/requirements.txt

COPY auth/ /app/

EXPOSE 8001
CMD ["python", "manage.py", "runserver", "0.0.0.0:8001"]
