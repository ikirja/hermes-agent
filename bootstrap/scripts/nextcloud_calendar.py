#!/usr/bin/env python3
"""CalDAV client for managing Nextcloud calendars.

Requires the ``caldav`` and ``icalendar`` Python packages (pre-installed in the
official Hermes image). Credentials come from ``HERMES_HOME/.env.nextcloud``
(NC_URL, NC_USER, NC_PASS) or the process environment.

Usage:
  nextcloud_calendar.py list-calendars
  nextcloud_calendar.py list-events [--calendar NAME] [--days N]
  nextcloud_calendar.py create-event --calendar NAME --summary "..." --start 2026-09-20T10:00:00 --end 2026-09-20T11:00:00 [--location X] [--description Y]
  nextcloud_calendar.py update-event --calendar NAME --uid UID [--summary ...] [--start ...] [--end ...] [--description ...]
  nextcloud_calendar.py find-event [--calendar NAME] [--query TERM]
"""

import argparse
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
HERMES_HOME = Path(os.environ.get("HERMES_HOME", HERE.parent))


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
    if not (env.get("NC_URL") and env.get("NC_USER") and env.get("NC_PASS")):
        sys.exit(f"Missing Nextcloud credentials in {dotenv or 'environment'} (NC_URL, NC_USER, NC_PASS)")
    return env


def _client():
    import caldav
    env = load_nextcloud_env()
    return caldav.DAVClient(url=env["NC_URL"], username=env["NC_USER"], password=env["NC_PASS"])


def _parse_dt(value):
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        sys.exit(f"Invalid datetime '{value}' — expected ISO-8601 like 2026-09-20T10:00:00")


def calendars():
    client = _client()
    principal = client.principal()
    return principal.calendars()


def find_calendar(name):
    target = (name or "").strip().lower()
    cals = calendars()
    for cal in cals:
        if (cal.name or "").strip().lower() == target:
            return cal
    sys.exit(f"Calendar '{name}' not found among: {', '.join(c.name for c in cals) if cals else '(none)'}")


def _event_payload(cal, summary=None, start=None, end=None, description=None, location=None):
    events = cal.events()
    for ev in events:
        data = ev.data
        ical = _to_ical(data)
        for comp in ical.walk("VEVENT"):
            yield ev, comp


def _to_ical(data):
    from icalendar import Calendar
    if isinstance(data, bytes):
        data = data.decode("utf-8")
    return Calendar.from_ical(data)


def list_calendars():
    return [{"name": c.name, "url": str(c.url)} for c in calendars()]


def list_events(calendar_name, days):
    start = datetime.now()
    end = start + timedelta(days=int(days))
    cal = find_calendar(calendar_name)
    results = cal.date_search(start=start, end=end)
    events = []
    for ev in results:
        for comp in _to_ical(ev.data).walk("VEVENT"):
            events.append(_serialize(comp))
    events.sort(key=lambda e: str(e.get("start", "")))
    return {"calendar": cal.name, "events": events}


def _serialize(comp):
    dt = lambda key, val=comp: (val.get(key).dt.isoformat() if val.get(key) else None)  # noqa: E731
    return {
        "uid": str(comp.get("uid", "")),
        "summary": str(comp.get("summary", "")),
        "start": dt("dtstart"),
        "end": dt("dtend"),
        "location": str(comp.get("location", "")),
        "description": str(comp.get("description", "")),
    }


def create_event(calendar_name, summary, start, end, location="", description=""):
    from icalendar import Calendar, Event
    cal = find_calendar(calendar_name)
    ical = Calendar()
    ical.add("prodid", "-//Hermes Agent//Nextcloud Calendar//")
    ical.add("version", "2.0")
    event = Event()
    event.add("uid", __import__("uuid").uuid4().hex)
    event.add("dtstamp", datetime.now())
    event.add("dtstart", _parse_dt(start))
    event.add("dtend", _parse_dt(end))
    event.add("summary", summary)
    if location:
        event.add("location", location)
    if description:
        event.add("description", description)
    ical.add_component(event)
    cal.save_event(ical.to_ical().decode("utf-8"))
    return {"calendar": cal.name, "summary": summary, "start": start, "end": end}


def update_event(calendar_name, uid, summary=None, start=None, end=None, description=None):
    cal = find_calendar(calendar_name)
    for ev in cal.events():
        for comp in _to_ical(ev.data).walk("VEVENT"):
            if str(comp.get("uid", "")) != uid:
                continue
            if summary is not None:
                comp.pop("summary", None)
                comp.add("summary", summary)
            if start is not None:
                comp.pop("dtstart", None)
                comp.add("dtstart", _parse_dt(start))
            if end is not None:
                comp.pop("dtend", None)
                comp.add("dtend", _parse_dt(end))
            if description is not None:
                comp.pop("description", None)
                comp.add("description", description)
            ev.data = comp.to_ical().decode("utf-8")
            ev.save()
            return {"calendar": cal.name, "uid": uid, "updated": True}
    return {"calendar": cal.name, "uid": uid, "updated": False, "error": f"UID not found in {cal.name}"}


def find_event(calendar_name, query):
    matches = []
    for cal in (find_calendar(calendar_name),) if calendar_name else calendars():
        try:
            for ev in cal.events():
                for comp in _to_ical(ev.data).walk("VEVENT"):
                    blob = " ".join(str(comp.get(k, "")) for k in ("summary", "description", "location"))
                    if not query or query.lower() in blob.lower():
                        entry = _serialize(comp)
                        entry["calendar"] = cal.name
                        matches.append(entry)
        except Exception:
            continue
    return {"matches": matches}


def main():
    parser = argparse.ArgumentParser(description="Nextcloud CalDAV client")
    parser.add_argument("--calendar")
    parser.add_argument("--summary")
    parser.add_argument("--start")
    parser.add_argument("--end")
    parser.add_argument("--location")
    parser.add_argument("--description")
    parser.add_argument("--uid")
    parser.add_argument("--query")
    parser.add_argument("--days", type=int, default=14)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list-calendars")
    sub.add_parser("list-events")
    sub.add_parser("create-event")
    sub.add_parser("update-event")
    sub.add_parser("find-event")
    args = parser.parse_args()

    try:
        if args.command == "list-calendars":
            print(json.dumps(list_calendars(), ensure_ascii=False))
        elif args.command == "list-events":
            print(json.dumps(list_events(args.calendar, args.days), ensure_ascii=False))
        elif args.command == "create-event":
            if not (args.calendar and args.summary and args.start and args.end):
                parser.error("create-event requires --calendar --summary --start --end")
            print(json.dumps(create_event(args.calendar, args.summary, args.start, args.end,
                                          args.location or "", args.description or ""), ensure_ascii=False))
        elif args.command == "update-event":
            if not (args.calendar and args.uid):
                parser.error("update-event requires --calendar --uid")
            print(json.dumps(update_event(args.calendar, args.uid, args.summary, args.start,
                                          args.end, args.description), ensure_ascii=False))
        elif args.command == "find-event":
            print(json.dumps(find_event(args.calendar, args.query), ensure_ascii=False))
    except Exception as exc:
        sys.exit(f"nextcloud_calendar failed: {exc}")


if __name__ == "__main__":
    main()