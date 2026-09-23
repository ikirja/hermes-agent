# AGENTS.md

## What this repo is

A **portable export of a Hermes Agent configuration** — not a software project. No build, no tests, no package manager, no linting. The `.hermes/` directory is the agent's entire state (config, credentials, skills, sessions, memory, cron).

## Run it

```bash
docker compose up -d
```

Dashboard at `http://localhost:9119`.

## Sensitive files — DO NOT modify or expose

- `.hermes/.env` — API keys for LLM provider, email, and other services
- `.hermes/.env.nextcloud` — Nextcloud credentials (CalDAV user/pass)
- `.hermes/auth.json` — OAuth tokens and API keys in credential pool
- `.hermes/pairing/` — DM authorization keys

## Architecture

- **`.hermes/config.yaml`** — full agent configuration: model (deepseek/deepseek-v4-flash via routerai.ru), toolsets, terminal settings, web/browser settings, messaging platform integrations, display preferences, compression, memory, delegations, cron, kanban, etc. Config version: 23.
- **`.hermes/SOUL.md`** — persona file loaded each message (currently empty/stock)
- **`.hermes/skills/`** — 26 skill categories installed via skills hub
- **`.hermes/sessions/`** — conversation history
- **`.hermes/memories/`** — cross-session memory files
- **`.hermes/state.db`** — session store (SQLite)
- **`.hermes/kanban.db`** — kanban board data (SQLite)

## Custom scripts

### `.hermes/scripts/nextcloud_calendar.py`
CalDAV client for managing Nextcloud calendars. Requires `caldav` and `icalendar` packages. Credentials in `.hermes/.env.nextcloud`. Supports list-calendars, list-events, create-event, update-event, find-event.

### `.hermes/scripts/nextcloud_talk.py`
Nextcloud Talk bridge for checking/receiving/sending messages in the "Hermes Chat" room. Used by the cron job.

## Cron jobs

One job polls every 10 minutes (`*/10 * * * *`):
- **Nextcloud Talk Poll** — checks for new messages from Kirill in the "Hermes Chat" Nextcloud Talk room and replies directly in that room. Uses `nextcloud-talk-bridge` skill and both custom scripts. No email delivery; the in-room reply is the delivery.

## Key config notes

- **Model**: `deepseek/deepseek-v4-flash` via custom provider at `https://routerai.ru/api/v1`
- **Timezone**: Europe/Moscow
- **Display personality**: `kawaii` (set in `display.personality`)
- **Terminal backend**: local, with timeout 180s
- **Context compression**: enabled at 50% threshold
- **Memory**: enabled with user profiles
- **Delegation**: enabled (max depth 1, max 3 concurrent)
