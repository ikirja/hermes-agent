# Hermes Agent — Portable Configuration

A fully configured [Hermes Agent](https://github.com/NousResearch/hermes-agent) ready to run in Docker using the [official image](https://hermes-agent.nousresearch.com/docs/user-guide/docker). Includes all settings, skills, custom scripts, cron jobs, and platform integrations.

This is **not a software project** — it's a portable export of an agent's configuration and state.

## Integrations

| Integration | Type | Details |
|---|---|---|
| **Email** | Gateway | IMAP/SMTP for receiving commands and delivering responses |
| **Nextcloud Calendar** | Custom script | CalDAV client for 8 calendars |
| **Nextcloud Talk** | Cron + script | Polls "Hermes Chat" room every 3 minutes for new messages |
| **Custom LLM** | Provider | `deepseek/deepseek-v4-flash` via Routerai.ru |

## Prerequisites

- Docker Engine 20.10+
- Docker Compose v2

## Setup

### 1. Email credentials (`.hermes/.env`)

```bash
cp .env.example .hermes/.env
```

Edit `.hermes/.env` with your email provider settings:

```ini
EMAIL_ADDRESS=hermes@example.com
EMAIL_PASSWORD=your_password
EMAIL_IMAP_HOST=imap.example.com
EMAIL_IMAP_PORT=993
EMAIL_SMTP_HOST=smtp.example.com
EMAIL_SMTP_PORT=25
EMAIL_POLL_INTERVAL=15
EMAIL_ALLOWED_USERS=you@example.com
EMAIL_HOME_ADDRESS=you@example.com
```

For Gmail: enable 2FA and create an [App Password](https://myaccount.google.com/apppasswords). Use `imap.gmail.com:993` / `smtp.gmail.com:25`.

### 2. Nextcloud credentials (`.hermes/.env.nextcloud`)

```bash
cp .env.nextcloud.example .hermes/.env.nextcloud
```

Edit `.hermes/.env.nextcloud`:

```ini
NC_URL=https://cloud.example.com
NC_USER=hermes
NC_PASS=your_app_password
NC_TZ=Europe/Moscow
```

### 3. LLM provider (`.hermes/auth.json`)

Your model is already configured in `.hermes/config.yaml`:

```yaml
model:
  default: deepseek/deepseek-v4-flash
  provider: custom
  base_url: https://routerai.ru/api/v1

custom_providers:
  - name: Routerai.ru
    base_url: https://routerai.ru/api/v1
    model: deepseek/deepseek-v4-flash
    api_mode: chat_completions
```

The API key is stored in the credential pool in `.hermes/auth.json` — not in the config file. Verify it has your key:

```json
{
  "version": 1,
  "credential_pool": {
    "custom:routerai.ru": [
      {
        "auth_type": "api_key",
        "access_token": "sk-...",
        "base_url": "https://routerai.ru/api/v1"
      }
    ]
  }
}
```

To use a different provider, switch with `hermes model` from the TUI or edit `config.yaml` directly. Supported providers include OpenRouter, Anthropic, OpenAI, DeepSeek, Google Gemini, xAI/Grok, and 20+ others.

#### LLM provider routing (StreamLake pin)

routerai.ru accepts OpenRouter-compatible `provider` routing in the request body. To pin every main-agent request to a specific upstream — e.g. `StreamLake`, mirroring Kilo's `options.provider.only: ["StreamLake"]` — add an `extra_body` block to the Routerai.ru entry in `.hermes/config.yaml`:

```yaml
custom_providers:
  - name: Routerai.ru
    base_url: https://routerai.ru/api/v1
    model: deepseek/deepseek-v4-flash   # must exactly match model.default
    api_mode: chat_completions
    extra_body:
      provider:
        only:
          - StreamLake
```

Notes:

- Every main-agent chat/completions request then carries `"provider": {"only": ["StreamLake"]}` — the same routing object Kilo sends for this model.
- The pin is **gated on the model slug**: the entry's `model:` must exactly equal `model.default`, otherwise the pin silently stops applying (e.g. after a `/model` switch to a different slug — update the entry alongside).
- `provider.only` is a **hard pin**, not a preference: if StreamLake does not serve the model, requests fail with an upstream error.
- Scope: main-agent turns and delegated subagents. Auxiliary-model calls (vision, compression, titles, session search) route through the separate `auxiliary.*` providers and are not pinned by this entry.
- Config changes take effect after a gateway restart: `docker compose restart hermes`.

### 4. Start the agent

```bash
docker compose up -d
```

### 5. Verify

```bash
# Check logs
docker compose logs -f

# Access dashboard
open http://localhost:9119

# Test scripts
docker compose exec hermes python3 /opt/data/scripts/nextcloud_talk.py receive
docker compose exec hermes python3 /opt/data/scripts/nextcloud_calendar.py list-calendars
```

### Setup checklist

| Step | File | Action |
|---|---|---|
| Email | `.hermes/.env` | Fill in IMAP/SMTP credentials |
| Nextcloud | `.hermes/.env.nextcloud` | Fill in NC_URL, NC_USER, NC_PASS |
| LLM | `.hermes/auth.json` | Verify credential pool has API key |
| Model | `.hermes/config.yaml` | Model already configured (deepseek-v4-flash) |
| Start | `docker compose up -d` | Launch gateway + dashboard |
| Verify | `docker compose logs` | Confirm email connected, no errors |

## Configuration

All agent state lives in `.hermes/` and is volume-mounted into the container at `/opt/data/`. You can edit files directly on the host — changes take effect on the next gateway restart.

| File | Purpose |
|---|---|
| `.hermes/config.yaml` | Full agent config: model, toolsets, terminal, browser, display, memory, delegation, cron, dashboard |
| `.hermes/.env` | Environment variables: email credentials, terminal timeout, browser settings |
| `.hermes/.env.nextcloud` | Nextcloud CalDAV/Talk credentials |
| `.hermes/auth.json` | LLM provider credential pool (OAuth tokens, API keys) |
| `.hermes/SOUL.md` | Persona file loaded each session |
| `.hermes/scripts/` | Custom scripts: `nextcloud_calendar.py`, `nextcloud_talk.py` |
| `.hermes/skills/` | 26 skill categories installed via skills hub |
| `.hermes/cron/jobs.json` | Scheduled job definitions |
| `.hermes/sessions/` | Conversation history |
| `.hermes/memories/` | Cross-session memory files |
| `.hermes/state.db` | Session store (SQLite) |
| `.hermes/kanban.db` | Kanban board data (SQLite) |

## Modes

### Gateway (default)

```bash
docker compose up -d
```

Background daemon communicating via email and Nextcloud Talk. Cron jobs run autonomously. Dashboard available at `http://localhost:9119`.

### TUI (interactive terminal)

```bash
docker compose --profile tui run --rm hermes-tui
```

Full terminal interface with slash commands, streaming output, and interactive chat. Uses the same `.hermes/` volume — sessions and memory are shared with the gateway.

## Dashboard

Access the built-in web dashboard at `http://localhost:9119` (or the host's IP for LAN access):

```
http://<your-server-ip>:9119
```

The dashboard port is configurable via the `HERMES_DASHBOARD_PORT` environment variable:

```bash
HERMES_DASHBOARD_PORT=9090 docker compose up -d
```

Dashboard settings (theme, token analytics) are in `.hermes/config.yaml` under the `dashboard:` key.

## Volumes & Persistence

The entire `.hermes/` directory is bind-mounted at `/opt/data/` inside the container. All state survives container restarts and image pulls:

- Session history, memory files, and databases persist on the host
- Config and credentials can be edited without restarting the container
- New skills installed by the agent are written directly to the host

## Updating

```bash
docker compose pull
docker compose up -d
```

Pulls the latest official image (`nousresearch/hermes-agent:latest`). Configuration and state in `.hermes/` are preserved.

## Security

- **`.gitignore`** covers all sensitive files: `.env`, `.env.nextcloud`, `auth.json`, pairing keys
- **Never commit** credentials or API keys
- **Example files** (`.env.example`, `.env.nextcloud.example`) are safe to commit and serve as templates
- The `config.yaml` has its `api_key` field blanked — credentials are loaded from `.env` or `auth.json`

## Troubleshooting

| Symptom | Check |
|---|---|
| Agent won't start | `docker compose logs hermes` |
| Email not working | Verify IMAP/SMTP credentials in `.hermes/.env` |
| Nextcloud Talk silent | Check cron job status, verify `.env.nextcloud` credentials |
| Dashboard unreachable | Confirm port mapping: `docker compose ps` |
| LLM errors | Check `auth.json` credential pool or provider API key |
| TUI not responding | Ensure terminal supports PTY (not WSL2 without systemd) |
| Gateway crash loop | `docker compose down && docker compose up -d` |

## Custom Scripts

### `nextcloud_calendar.py`

CalDAV client for managing Nextcloud calendars. Requires `caldav` and `icalendar` Python packages (installed in the official image).

```bash
docker compose exec hermes python3 /opt/data/scripts/nextcloud_calendar.py list-calendars
docker compose exec hermes python3 /opt/data/scripts/nextcloud_calendar.py list-events --calendar Home
```

### `nextcloud_talk.py`

Nextcloud Talk bridge for checking and sending messages in the "Hermes Chat" room.

```bash
docker compose exec hermes python3 /opt/data/scripts/nextcloud_talk.py receive
docker compose exec hermes python3 /opt/data/scripts/nextcloud_talk.py send "Hello from CLI"
```

## Skills

26 skill categories pre-installed from the skills hub:

autonomous-ai-agents, creative, data-science, devops, diagramming, dogfood, domain, email, gaming, github, inference-sh, mcp, media, mlops, note-taking, productivity, red-teaming, research, smart-home, social-media, software-development, and more.
