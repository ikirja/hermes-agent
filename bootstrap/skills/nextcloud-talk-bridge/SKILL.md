---
name: nextcloud-talk-bridge
description: Bridge to the Nextcloud Talk "Hermes Chat" room. Use when a cron job or session needs to poll the room, read new messages from Kirill, or reply in-chat via the nextcloud_talk.py script (and handle calendar requests with nextcloud_calendar.py).
---

# Nextcloud Talk Bridge

Hermes communicates with Kirill in the Nextcloud Talk room **"Hermes Chat"**
using the custom scripts installed at `/opt/data/scripts/`.

## Tools

- `python3 /opt/data/scripts/nextcloud_talk.py check` — room name + unread count.
- `python3 /opt/data/scripts/nextcloud_talk.py receive --limit 25` — returns a JSON
  list of **new** user messages since the last poll (only new ones; the script
  tracks the last seen message id in `HERMES_HOME/state/talk_last_message_id.txt`).
- `python3 /opt/data/scripts/nextcloud_talk.py send "<text>"` — posts a message to
  the room. Quote the payload and escape it for the shell.
- `python3 /opt/data/scripts/nextcloud_calendar.py list-events --calendar <name>` —
  read calendar events (and `create-event` / `update-event` / `find-event` as needed).

## IMPORTANT: how to invoke the scripts

These jobs run in **cron context (no user to approve commands)**. The safety gate
hard-blocks inline interpreter code, so:

- Call the scripts **only by file path**: `python3 /opt/data/scripts/<script>.py <args>`.
- **Never** use `python3 -c "..."`, `python3 -e`, `bash -c "..."`, heredocs (`<<`),
  pipes, or process substitution. No JSON parsing snippets — just read the printed JSON.
- Keep each command a single direct invocation.

## Workflow

1. Check the room: `check`.
2. `receive` and read any JSON messages. System/joining messages are already filtered out.
3. If there are new messages from Kirill: answer in Russian, address the request directly.
   Reply **in the same room** via `send`. No separate report is needed — the in-room reply is the delivery.
4. For calendar operations, run the calendar script first (e.g. `find-event --query ...`,
   `list-events --calendar Home`).

## Notes

- Never expose the API key or the contents of `auth.json` / `.env.nextcloud` in messages.
- Timestamps are epoch seconds; room matching is by display name "Hermes Chat".
- If `receive` reports an error, report it in the delivery summary instead of fabricating replies.

## Pitfalls

- **Nextcloud 33+ changes API path for rooms.** The script uses `/ocs/v2.php/apps/spreed/api/v1` for chat (works), but room listing moved to `/ocs/v2.php/apps/spreed/api/v4/room` (v1 `rooms` endpoint gives 404). If the `check` or `receive` commands start failing with 404, the server likely updated and the script needs `OCS_ROOMS` pointing at v4.
- **OCS status 201.** A successful `send` returns OCS statuscode 201 (Created), not 200. The `_request` function must accept 201 or it'll report a false failure.