#!/bin/sh
# Entry point of the Space container: check the secrets, prepare the SQLite database, then hand over to supervisord.
# No secret is read from a file and none is printed.
set -eu

missing=""
for name in GEMINI_API_KEY SERVICE_API_KEY; do
  eval "value=\${$name:-}"
  [ -n "$value" ] || missing="$missing $name"
done
if [ -n "$missing" ]; then
  echo "Missing required Space secrets:$missing. Add them in the Space settings (Variables and secrets) and restart." >&2
  exit 1
fi

# Persistent storage is mounted at /data when the Space has it; otherwise the database lives in the container and is lost on restart.
if [ -d /data ] && [ -w /data ]; then DATA_DIR=/data; else DATA_DIR=/home/user/app/data; fi
export DATABASE_URL="${DATABASE_URL:-sqlite:///$DATA_DIR/shipit.db}"

# A public Space can be used by anyone who finds it: keep the spending caps low unless the owner sets others.
export RUN_COST_CAP_USD="${RUN_COST_CAP_USD:-0.5}"
export DAILY_COST_CAP_USD="${DAILY_COST_CAP_USD:-2.0}"

cd /home/user/app
alembic upgrade head
exec supervisord -n -c /home/user/app/deploy/space/supervisord.conf
