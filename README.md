# Hermes Agent — Reproducible Deployment

A fully configured [Hermes Agent](https://github.com/NousResearch/hermes-agent) that runs in Docker
using the [official image](https://hermes-agent.nousresearch.com/docs/user-guide/docker). Includes
model/provider settings, email gateway, Nextcloud Talk bridge + calendar scripts, cron jobs, and a
basic-auth-protected dashboard.

This is **not a software project** — it's a portable, reproducible export of an agent's
configuration. `bootstrap/setup.sh` scaffolds the per-machine `.hermes/` directory so the same repo
runs on any machine with Docker.

## Integrations

| Integration | Type | Details |
|---|---|---|
| **Email** | Gateway | IMAP/SMTP for receiving commands and delivering responses |
| **Nextcloud Talk** | Cron + script | Polls "Hermes Chat" room every 10 minutes, replies in the room |
| **Nextcloud Calendar** | Custom script | CalDAV client (list/create/update/find events) |
| **Custom LLM** | Provider | `deepseek/deepseek-v4-flash-0731` via Routerai.ru |

## Prerequisites

- Docker Engine 20.10+
- Docker Compose v2
- `python3` (used once by setup to generate the dashboard password hash; no packages needed)

## First run on a fresh machine

```bash
git clone <this-repo> hermes-agent && cd hermes-agent
./bootstrap/setup.sh
```

`setup.sh` is idempotent and **never overwrites existing files**. It scaffolds `.hermes/`
(config, credential templates, scripts, skill, cron job), generates the dashboard `secret` + a
working `password_hash`, and prints a checklist.

### 1. Fill in credentials

```bash
# Email gateway (IMAP/SMTP)
$EDITOR .hermes/.env

# Nextcloud (Talk + Calendar)
$EDITOR .hermes/.env.nextcloud

# Routerai.ru API key (credential pool — never committed)
$EDITOR .hermes/auth.json      # replace access_token "sk-REPLACE_ME"
```

For Gmail: enable 2FA and create an [App Password](https://myaccount.google.com/apppasswords).
`EMAIL_TRUST_FROM_HEADER=true` is pre-set because some hosts (e.g. beget) don't stamp
`Authentication-Results` and Hermes would otherwise silently drop inbound mail; it is scoped by
`EMAIL_ALLOWED_USERS`.

### 2. Start

```bash
docker compose up -d
```

### 3. Verify

```bash
docker compose exec hermes hermes doctor
docker compose exec hermes python3 /opt/data/scripts/nextcloud_talk.py check
docker compose exec hermes python3 /opt/data/scripts/nextcloud_calendar.py list-calendars
docker compose logs hermes        # expect "✓ email connected", "Gateway running with 2 platform(s)"
```

Dashboard: `http://localhost:9119` — login `hermes` / the password printed by `setup.sh`
(re-run `./bootstrap/setup.sh --dashboard-password '<pw>'` to change it).

## Configuration variables

| Variable | Meaning | Default |
|---|---|---|
| `MODEL_SLUG` | Model slug used in `model.default` and the Routerai entry | `deepseek/deepseek-v4-flash-0731` |
| `ROUTERAI_PROVIDER_ONLY` | Comma-separated upstream pin injected as `extra_body.provider.only`, e.g. `StreamLake` | unset (no pin) |
| `DASHBOARD_PASSWORD` | Dashboard basic_auth password (or `--dashboard-password`) | random, printed once |

Example: `ROUTERAI_PROVIDER_ONLY="StreamLake" ./bootstrap/setup.sh`

### About the provider pin

Routerai.ru accepts OpenRouter-compatible `provider` routing. When `ROUTERAI_PROVIDER_ONLY` is set,
every main-agent chat/completions request carries `"provider": {"only": [...]}` — mirroring Kilo's
`options.provider.only`. Notes:

- The pin is **gated on the model slug**: the entry `model:` always equals `model.default` (setup
  substitutes the same `MODEL_SLUG` in both places). After a `/model` switch, re-run setup or update
  both fields.
- `provider.only` is a **hard pin**: if the upstream doesn't serve the model, requests fail with an
  upstream error. Unset `ROUTERAI_PROVIDER_ONLY` to use routerai default routing.
- Scope: main-agent turns + delegated subagents. Auxiliary-model calls (vision, compression,
  titles, session search) use the separate `auxiliary.*` providers and are not pinned.
- Verify routing via request logs: `docker compose logs hermes | grep upstream=`

## Configuration

All agent state lives in `.hermes/` (volume-mounted at `/opt/data/`). Everything static is versioned
in `bootstrap/`; nothing secret is committed.

| File | Purpose |
|---|---|
| `bootstrap/setup.sh` | Scaffolds `.hermes/` from the templates below |
| `bootstrap/config.yaml.example` | Agent config template (model, toolsets, terminal, dashboard…) |
| `bootstrap/auth.json.example` | Credential pool template (`sk-REPLACE_ME`) |
| `bootstrap/cron/jobs.json.example` | Talk poll cron job (canonical `{"jobs":[…]}` shape) |
| `bootstrap/scripts/` | `nextcloud_talk.py`, `nextcloud_calendar.py` |
| `bootstrap/skills/nextcloud-talk-bridge/SKILL.md` | Bridge skill (incl. unattended-run rules) |
| `.env.example`, `.env.nextcloud.example` | Env var templates (tracked) |
| `.hermes/config.yaml` | Per-machine config (generated; contains dashboard hash/secret) |
| `.hermes/.env`, `.hermes/.env.nextcloud`, `.hermes/auth.json` | Per-machine credentials |
| `.hermes/scripts/`, `.hermes/skills/`, `.hermes/cron/` | Runtime copies used by the container |
| `.hermes/sessions/`, `.hermes/memories/`, `.hermes/state.db` | Runtime state (not tracked) |

Changes to `.hermes/` take effect on the next gateway restart.

## Modes

### Gateway (default)

```bash
docker compose up -d
```

Background daemon communicating via email and Nextcloud Talk. Cron jobs run autonomously.

### TUI (interactive terminal)

```bash
docker compose --profile tui run --rm hermes-tui
```

Full terminal interface; uses the same `.hermes/` volume, so sessions/memory are shared with the
gateway. No email or Nextcloud credentials needed for the TUI itself.

## Dashboard

`http://localhost:9119` — protected by basic auth (`dashboard.basic_auth` in config: user `hermes`).
Port is configurable: `HERMES_DASHBOARD_PORT=9090 docker compose up -d`.
For a local-only setup without auth, bind the port to loopback in `docker-compose.yml`
(`"127.0.0.1:9119:9119"`) and remove the `dashboard.basic_auth` block.

## Volumes & Persistence

The entire `.hermes/` directory is bind-mounted at `/opt/data/` inside the container. All state
survives restarts and image pulls; config and credentials can be edited without recreating the
container.

## Updating

```bash
git pull                       # pick up new templates/scripts
./bootstrap/setup.sh           # fills any gaps; never overwrites your .hermes/
docker compose pull
docker compose up -d
```

> The compose file uses `nousresearch/hermes-agent:latest`. For reproducible runs, pin a specific
> tag instead (see the commented line in `docker-compose.yml`).

## Security

- **Never commit** `.hermes/` contents: `.gitignore` keeps all of it local.
- `setup.sh` generates the dashboard `secret` + `password_hash` and the `API_SERVER_KEY` per
  machine; templates contain only placeholders.
- The Routerai API key lives in the credential pool (`auth.json`), never in config or git.
- `EMAIL_TRUST_FROM_HEADER=true` relaxes sender verification and is scoped by `EMAIL_ALLOWED_USERS`.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Dashboard `Refusing to bind … no auth providers` | Setup generated a hash — re-run `./bootstrap/setup.sh` (needs `python3`), then `docker compose restart hermes` |
| Email sent but no reply | Host doesn't stamp `Authentication-Results` → keep `EMAIL_TRUST_FROM_HEADER=true`; check `logs/errors.log` for "Dropping sender" |
| Talk API returns `404` / OCS `998 Invalid query` | Wrong endpoint. Modern Talk: room list = `/apps/spreed/api/v4/room`, chat = `/apps/spreed/api/v1/chat/{token}` (needs `limit`+`lookIntoFuture`). Scripts in `bootstrap/scripts/` already use these |
| Cron job `BLOCKED: … -e/-c flag` | Cron runs unattended; the agent must only call script files directly (never `python3 -c`, heredocs, pipes). Covered by the skill + job prompt |
| Talk poll never fires | `next_run_at` in `.hermes/cron/jobs.json` is in the future → set it to now (setup.sh stamps it) or run `hermes cron run nextcloud-talk-poll` |
| `jobs.json` rewritten by engine | Canonical shape is `{"jobs":[…]}` (the template uses it); engine self-heals bare lists |
| LLM errors | Check `auth.json` credential pool / provider key; `docker compose logs hermes | grep upstream=` |
| Model/pin mismatch after `/model` | Re-run `./bootstrap/setup.sh` (keeps `model.default` and the entry in sync) |
| Gateway crash loop | `docker compose down && docker compose up -d`; inspect `logs/gateway.log` |

## Custom Scripts

### `nextcloud_talk.py`

Bridge to the "Hermes Chat" room (Nextcloud Talk OCS API). Credentials from `.hermes/.env.nextcloud`.

```bash
docker compose exec hermes python3 /opt/data/scripts/nextcloud_talk.py check
docker compose exec hermes python3 /opt/data/scripts/nextcloud_talk.py receive --limit 25
docker compose exec hermes python3 /opt/data/scripts/nextcloud_talk.py send "Hello from CLI"
```

### `nextcloud_calendar.py`

CalDAV client (`caldav` + `icalendar`, pre-installed in the image).

```bash
docker compose exec hermes python3 /opt/data/scripts/nextcloud_calendar.py list-calendars
docker compose exec hermes python3 /opt/data/scripts/nextcloud_calendar.py list-events --calendar Home
docker compose exec hermes python3 /opt/data/scripts/nextcloud_calendar.py create-event --calendar Home --summary "X" --start 2026-09-24T10:00:00 --end 2026-09-24T11:00:00
```

## Skills

The hub-installed skills live in `.hermes/skills/` at runtime (not tracked). The project-specific
`nextcloud-talk-bridge` skill is versioned in `bootstrap/skills/` and installed by `setup.sh`.