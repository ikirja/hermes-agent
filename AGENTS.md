# AGENTS.md

## What this repo is

A **reproducible portable export of a Hermes Agent configuration** — not a software project. No build, no tests, no package manager, no linting. Static assets (config template, scripts, skill, cron template) are tracked in `bootstrap/`; the per-machine `.hermes/` directory (config, credentials, sessions, memory, cron, logs) is generated at setup and stays local.

## Run it

```bash
./bootstrap/setup.sh          # scaffolds .hermes/ from bootstrap/ templates (idempotent)
# fill .hermes/.env, .hermes/.env.nextcloud, .hermes/auth.json
docker compose up -d
```

Dashboard at `http://localhost:9119` (login `hermes` / password printed by setup.sh).

## Sensitive files — DO NOT modify or expose

- `.hermes/.env` — API keys for LLM provider, email, and other services
- `.hermes/.env.nextcloud` — Nextcloud credentials (CalDAV user/pass)
- `.hermes/auth.json` — OAuth tokens and API keys in credential pool
- `.hermes/pairing/` — DM authorization keys

Nothing secret is committed: `bootstrap/setup.sh` generates the dashboard hash/secret and
`API_SERVER_KEY` per machine; templates contain placeholders only.

## Architecture

- **`bootstrap/setup.sh`** — scaffold script (bash; requires `docker` + `python3`). Copies templates
  into `.hermes/`, substitutes `MODEL_SLUG`/`ROUTERAI_PROVIDER_ONLY` (optional upstream pin into
  `extra_body.provider.only`), generates `dashboard.basic_auth` hash + `secret`, stamps cron
  `next_run_at`, appends a random `API_SERVER_KEY`. Never overwrites existing `.hermes/` files.
- **`bootstrap/config.yaml.example`** — full agent config template: model
  (deepseek/deepseek-v4-flash-0731 via routerai.ru), toolsets, terminal, web/browser, display,
  compression, memory, delegations, cron, dashboard. Config version: 23.
- **`bootstrap/scripts/`** — `nextcloud_talk.py` and `nextcloud_calendar.py` (versioned copies).
- **`bootstrap/skills/nextcloud-talk-bridge/SKILL.md`** — project-specific skill (incl. the
  unattended-run rule: direct script-file invocation only — no `python3 -c`, heredocs, or pipes).
- **`bootstrap/cron/jobs.json.example`** — canonical `{"jobs":[…]}` shape.
- **`.hermes/config.yaml`** — per-machine generated config.
- **`.hermes/skills/`** — hub-installed skill categories (runtime, not tracked)
- **`.hermes/sessions/`, `.hermes/memories/`, `.hermes/state.db`, `.hermes/kanban.db`** — runtime state

## Custom scripts

### `nextcloud_calendar.py`
CalDAV client for managing Nextcloud calendars. Requires `caldav` and `icalendar` packages. Credentials in `.hermes/.env.nextcloud`. Supports list-calendars, list-events, create-event, update-event, find-event.

### `nextcloud_talk.py`
Nextcloud Talk bridge for checking/receiving/sending messages in the "Hermes Chat" room. Used by the cron job. **Talk API versions (verified against Nextcloud 33):** room list = `/ocs/v2.php/apps/spreed/api/v4/room`, chat = `/ocs/v2.php/apps/spreed/api/v1/chat/{token}` (chat requires `limit` + `lookIntoFuture`). Wrong versions return OCS `404/998 "Invalid query"`.

## Cron jobs

One job polls every 10 minutes (`*/10 * * * *`):
- **Nextcloud Talk Poll** — checks for new messages from Kirill in the "Hermes Chat" Nextcloud Talk room and replies directly in that room. Uses `nextcloud-talk-bridge` skill and both custom scripts. No email delivery; the in-room reply is the delivery. `deliver: ["local"]`; created by `setup.sh` with `next_run_at` stamped to now.

## Key config notes

- **Model**: `deepseek/deepseek-v4-flash-0731` (via `MODEL_SLUG`) through custom provider at `https://routerai.ru/api/v1`
- **Optional upstream pin**: `ROUTERAI_PROVIDER_ONLY` (e.g. `StreamLake`) → `extra_body.provider.only`; unset = default routing
- **Timezone**: Europe/Moscow
- **Display personality**: `kawaii` (set in `display.personality`)
- **Terminal backend**: local, with timeout 180s
- **Context compression**: enabled at 50% threshold
- **Memory**: enabled with user profiles
- **Delegation**: enabled (max depth 1, max 3 concurrent)
- **Email**: `EMAIL_TRUST_FROM_HEADER=true` required on hosts that don't stamp `Authentication-Results` (e.g. beget) — otherwise inbound mail is silently dropped
