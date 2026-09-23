#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
HERMES_DIR="${REPO_ROOT}/.hermes"

MODEL_SLUG="${MODEL_SLUG:-deepseek/deepseek-v4-flash-0731}"
ROUTERAI_PROVIDER_ONLY="${ROUTERAI_PROVIDER_ONLY:-}"
DASHBOARD_PASSWORD="${DASHBOARD_PASSWORD:-}"
GENERATED_PW=0

usage() {
  cat <<'EOF'
Usage: ./bootstrap/setup.sh [--dashboard-password '<password>']

Scaffolds .hermes/ from bootstrap/ templates (idempotent; never overwrites
existing files). Environment:
  MODEL_SLUG                model slug for model.default + the Routerai entry
                            (default: deepseek/deepseek-v4-flash-0731)
  ROUTERAI_PROVIDER_ONLY    comma-separated upstream pin injected into
                            extra_body.provider.only, e.g. "StreamLake"
                            (unset/empty = no pin, routerai default routing)
  DASHBOARD_PASSWORD        dashboard basic_auth password (or --dashboard-password)
EOF
  exit 1
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --dashboard-password)
      DASHBOARD_PASSWORD="${2:-}"
      shift 2
      ;;
    -h|--help)
      usage
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage
      ;;
  esac
done

for cmd in docker python3; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "ERROR: '$cmd' is required. Install it first." >&2
    echo "  (without python3, compute the dashboard hash manually with:" >&2
    echo "   docker compose exec hermes python3 -c \"from plugins.dashboard_auth.basic import hash_password; print(hash_password('YOUR_PASSWORD'))\")" >&2
    exit 1
  fi
done

copy_if_missing() {
  local src="$1" dst="$2"
  if [ -e "$dst" ]; then
    echo "  exists (kept):   ${dst#$REPO_ROOT/}"
  else
    cp "$src" "$dst"
    echo "  created:         ${dst#$REPO_ROOT/}"
  fi
}

random_hex() {
  local n="${1:-32}"
  if command -v openssl >/dev/null 2>&1; then
    openssl rand -hex "$n"
  else
    od -An -N "$n" -tx1 /dev/urandom | tr -d ' \n'
  fi
}

random_password() {
  if command -v openssl >/dev/null 2>&1; then
    openssl rand -hex 9
  else
    od -An -N 9 -tx1 /dev/urandom | tr -d ' \n'
  fi
}

compute_hash() {
  python3 - "$1" <<'PY'
import base64, hashlib, secrets, sys
pw = sys.argv[1]
salt = secrets.token_bytes(16)
dk = hashlib.scrypt(pw.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
print("scrypt$16384$8$1$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(dk).decode())
PY
}

if [ -z "$DASHBOARD_PASSWORD" ]; then
  DASHBOARD_PASSWORD="$(random_password)"
  GENERATED_PW=1
fi

BASIC_AUTH_SECRET="$(random_hex 32)"
DASHBOARD_HASH="$(compute_hash "$DASHBOARD_PASSWORD")"
NEXT_RUN_AT="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

mkdir -p "${HERMES_DIR}"/{scripts,skills/nextcloud-talk-bridge,cron,state}

echo "== Scaffolding .hermes/ =="
copy_if_missing "${REPO_ROOT}/.env.example" "${HERMES_DIR}/.env"
copy_if_missing "${REPO_ROOT}/.env.nextcloud.example" "${HERMES_DIR}/.env.nextcloud"
copy_if_missing "${SCRIPT_DIR}/auth.json.example" "${HERMES_DIR}/auth.json"
copy_if_missing "${SCRIPT_DIR}/scripts/nextcloud_talk.py" "${HERMES_DIR}/scripts/nextcloud_talk.py"
copy_if_missing "${SCRIPT_DIR}/scripts/nextcloud_calendar.py" "${HERMES_DIR}/scripts/nextcloud_calendar.py"
copy_if_missing "${SCRIPT_DIR}/skills/nextcloud-talk-bridge/SKILL.md" "${HERMES_DIR}/skills/nextcloud-talk-bridge/SKILL.md"

if [ ! -f "${HERMES_DIR}/config.yaml" ]; then
  sed -e "s|__MODEL_SLUG__|${MODEL_SLUG}|g" \
      -e "s|__BASIC_AUTH_SECRET__|${BASIC_AUTH_SECRET}|g" \
      -e "s|__DASHBOARD_HASH__|${DASHBOARD_HASH}|g" \
      "${SCRIPT_DIR}/config.yaml.example" > "${HERMES_DIR}/config.yaml.tmp"
  if [ -n "$ROUTERAI_PROVIDER_ONLY" ]; then
    awk -v v="$ROUTERAI_PROVIDER_ONLY" 'BEGIN{n=split(v,a,",")}
      { if ($0 ~ /- "__PROVIDER_ONLY__"/) {
          for(i=1;i<=n;i++){ gsub(/^[ \t]+|[ \t]+$/, "", a[i]); if(a[i]!="") print "          - \"" a[i] "\"" }
        } else print }' "${HERMES_DIR}/config.yaml.tmp" > "${HERMES_DIR}/config.yaml"
  else
    awk '{ if ($0 ~ /^    extra_body:|^      provider:|^        only:|^          - "__PROVIDER_ONLY__"/) next; print }' \
      "${HERMES_DIR}/config.yaml.tmp" > "${HERMES_DIR}/config.yaml"
  fi
  rm -f "${HERMES_DIR}/config.yaml.tmp"
  echo "  created:         .hermes/config.yaml (model=${MODEL_SLUG}, pin=${ROUTERAI_PROVIDER_ONLY:-none})"
else
  echo "  exists (kept):   .hermes/config.yaml"
fi

if [ ! -f "${HERMES_DIR}/cron/jobs.json" ]; then
  sed "s|__NEXT_RUN_AT__|${NEXT_RUN_AT}|g" "${SCRIPT_DIR}/cron/jobs.json.example" > "${HERMES_DIR}/cron/jobs.json"
  echo "  created:         .hermes/cron/jobs.json (next_run_at=${NEXT_RUN_AT})"
else
  echo "  exists (kept):   .hermes/cron/jobs.json"
fi

if [ ! -f "${HERMES_DIR}/SOUL.md" ]; then
  printf '# SOUL.md - persona file loaded into every session. Stock for now.\n' > "${HERMES_DIR}/SOUL.md"
  echo "  created:         .hermes/SOUL.md"
fi

if ! grep -q "^API_SERVER_KEY=" "${HERMES_DIR}/.env" 2>/dev/null; then
  printf '\n# API server platform token (generated)\nAPI_SERVER_KEY=%s\n' "$(random_hex 32)" >> "${HERMES_DIR}/.env"
  echo "  appended:        API_SERVER_KEY to .hermes/.env"
fi

cat <<EOF

== Fill in before starting ==
  1. ${REPO_ROOT}/.hermes/.env           -> EMAIL_ADDRESS/PASSWORD, EMAIL_IMAP_HOST/PORT, EMAIL_SMTP_HOST/PORT, EMAIL_ALLOWED_USERS, EMAIL_HOME_ADDRESS
  2. ${REPO_ROOT}/.hermes/.env.nextcloud -> NC_URL, NC_USER, NC_PASS
  3. ${REPO_ROOT}/.hermes/auth.json      -> replace access_token "sk-REPLACE_ME" with your routerai.ru API key

== Dashboard ==
  URL:  http://localhost:9119   login: hermes
  Password: ${DASHBOARD_PASSWORD}   $( [ "$GENERATED_PW" = 1 ] && echo "(auto-generated - save it now)" )

== Start ==
  docker compose up -d
  docker compose exec hermes hermes doctor
  docker compose exec hermes python3 /opt/data/scripts/nextcloud_talk.py check
EOF

if [ -d "${REPO_ROOT}/.git" ]; then
  echo
  echo "== Repo state (should be clean; bootstrap only touches .hermes/) =="
  (cd "$REPO_ROOT" && git status --short)
fi