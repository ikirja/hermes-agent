#!/usr/bin/env python3
"""Nextcloud Talk bridge for Hermes Agent.

Checks, receives and sends messages in the "Hermes Chat" room using the Nextcloud
Talk (SPREED) OCS API. Credentials come from ``HERMES_HOME/.env.nextcloud``
(NC_URL, NC_USER, NC_PASS) or the process environment.

Usage:
  nextcloud_talk.py check
  nextcloud_talk.py receive [--limit N]
  nextcloud_talk.py send "message text"
"""

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOM_NAME = os.environ.get("NC_TALK_ROOM", "Hermes Chat")
HERE = Path(__file__).resolve().parent
HERMES_HOME = Path(os.environ.get("HERMES_HOME", HERE.parent))
STATE_FILE = HERMES_HOME / "state" / "talk_last_message_id.txt"

OCS_CHAT = "/ocs/v2.php/apps/spreed/api/v1"
OCS_ROOMS = "/ocs/v2.php/apps/spreed/api/v4"


def load_nextcloud_env():
    env = dict(os.environ)
    dotenv = HERMES_HOME / ".env.nextcloud"
    if dotenv.exists():
        for raw in dotenv.read_text(encoding="utf-8").splitlines():
            raw = raw.strip()
            if not raw or raw.startswith("#") or "=" not in raw:
                continue
            key, _, value = raw.partition("=")
            env.setdefault(key.strip(), value.strip().strip('"').strip("'"))
        return env
    if not (env.get("NC_URL") and env.get("NC_USER") and env.get("NC_PASS")):
        sys.exit(f"Missing Nextcloud credentials in {dotenv or 'environment'} (NC_URL, NC_USER, NC_PASS)")
    return env


def _request(env, method, path, *, params=None, data=None):
    url = env["NC_URL"].rstrip("/") + path
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    body = None
    headers = {
        "OCS-APIRequest": "true",
        "Accept": "application/json",
        "Authorization": "Basic " + base64.b64encode(
            f"{env['NC_USER']}:{env['NC_PASS']}".encode()).decode(),
    }
    if data is not None:
        body = urllib.parse.urlencode(data).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        sys.exit(f"HTTP {exc.code} from {path}: {exc.read().decode('utf-8', 'replace')[:500]}")
    ocs = payload.get("ocs", {})
    if ocs.get("meta", {}).get("statuscode") not in (100, 200, 201):
        sys.exit(f"OCS error {ocs.get('meta')}: {payload}")
    return ocs.get("data", [])


def find_room(env):
    rooms = _request(env, "GET", OCS_ROOMS + "/room", params={"format": "json"})
    for room in rooms:
        if str(room.get("displayName", "")).strip().lower() == ROOM_NAME.strip().lower():
            return room
    for room in rooms:
        if str(room.get("displayName", "")).strip().lower() in (ROOM_NAME.lower(), ROOM_NAME.lower() + " chat"):
            return room
    groups = [r for r in rooms if r.get("type") in (2, 3)]
    if groups:
        return groups[0]
    if rooms:
        return rooms[0]
    sys.exit(f"No Talk room found matching '{ROOM_NAME}'")


def read_state():
    try:
        return int(STATE_FILE.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return 0


def write_state(value):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(str(value), encoding="utf-8")


def receive(env, limit):
    room = find_room(env)
    messages = _request(env, "GET", f"{OCS_CHAT}/chat/{room['token']}",
                        params={"format": "json", "limit": max(1, limit), "lookIntoFuture": "0"})
    last_seen = read_state()
    new = []
    max_id = last_seen
    for msg in messages:
        mid = int(msg.get("id", 0))
        if msg.get("messageType") != "comment" or msg.get("actorType") == "bots":
            max_id = max(max_id, mid)
            continue
        max_id = max(max_id, mid)
        if mid > last_seen:
            new.append({
                "id": mid,
                "room": room.get("displayName"),
                "actor": msg.get("actorDisplayName") or msg.get("actorId"),
                "message": msg.get("message"),
                "timestamp": msg.get("timestamp"),
            })
    if new:
        write_state(max_id)
    return {"room": room.get("displayName"), "new_messages": new}


def send(env, text):
    room = find_room(env)
    result = _request(env, "POST", f"{OCS_CHAT}/chat/{room['token']}",
                      params={"format": "json"}, data={"message": text})
    return {"room": room.get("displayName"), "message_ids": result}


def main():
    parser = argparse.ArgumentParser(description="Nextcloud Talk bridge for Hermes")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check")
    p_receive = sub.add_parser("receive")
    p_receive.add_argument("--limit", type=int, default=25)
    p_send = sub.add_parser("send")
    p_send.add_argument("text")
    args = parser.parse_args()

    env = load_nextcloud_env()
    try:
        if args.command == "check":
            room = find_room(env)
            rooms = _request(env, "GET", OCS_ROOMS + "/room", params={"format": "json"})
            print(json.dumps({"room": room.get("displayName"),
                              "unread": room.get("unreadMessages", 0),
                              "rooms": len(rooms)}, ensure_ascii=False))
        elif args.command == "receive":
            print(json.dumps(receive(env, args.limit), ensure_ascii=False))
        elif args.command == "send":
            print(json.dumps(send(env, args.text), ensure_ascii=False))
    except Exception as exc:
        sys.exit(f"nextcloud_talk failed: {exc}")


if __name__ == "__main__":
    main()