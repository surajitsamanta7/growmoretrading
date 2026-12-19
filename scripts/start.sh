#!/bin/sh
set -eu
python -m scripts.wait_for_db
alembic upgrade head
python -m app.cli bootstrap
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --workers 1 --no-access-log --proxy-headers --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-127.0.0.1}"
