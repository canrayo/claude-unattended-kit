#!/usr/bin/env python3
"""Shared Claude usage-limit hold. Used by bin/claude-task.
  claude_hold.py check            -> exit 5 + prints until if a hold is active, else exit 0
  claude_hold.py detect <outfile> -> if the run output shows a usage-limit message, writes the hold
                                     (until = parsed reset time, fallback +60 min) and exits 5; else 0
Reset formats handled: '...limit reached|<epoch>', ISO timestamps, 'resets 3pm' / 'resets at 15:30 (Europe/Prague)',
'resets Nov 28, 10am (UTC)' (month + day),
'in 3 hours' / 'in 45 minutes'. Never retries: callers just skip until the hold expires."""
import json, os, re, sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

HOLD = os.path.join(os.environ.get("CUK_STATE_DIR") or os.path.expanduser("~/.local/state/claude-unattended-kit"), "claude_hold.json")
LIMIT = re.compile(r"(hit your|reached your|usage|5-hour|weekly|session)\W{0,3}.{0,20}limit|limit reached|out of (extra )?usage", re.I)


def _zone(tz):
    if not tz or tz.upper() in ("UTC", "GMT", "Z"):
        return timezone.utc
    try:
        return ZoneInfo(tz)
    except Exception:
        return timezone.utc


def parse_reset(text, now):
    m = re.search(r"limit reached\|(\d{10})", text)
    if m:
        return datetime.fromtimestamp(int(m.group(1)), timezone.utc)
    m = re.search(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:?\d{2})?)", text)
    if m:
        try:
            d = datetime.fromisoformat(m.group(1).replace("Z", "+00:00"))
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    m = re.search(r"in (\d+)\s*(hours?|hrs?|h|minutes?|mins?|m)\b", text, re.I)
    if m:
        n = int(m.group(1))
        return now + (timedelta(hours=n) if m.group(2).lower().startswith("h") else timedelta(minutes=n))
    # weekly limit says "resets Nov 28, 10am (UTC)" (month + day). Without this a 60-min fallback
    # relaunched Claude every hour for days.
    m = re.search(r"resets?(?: at| on)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?"
                  r"\s+(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)?(?:\s*\(([A-Za-z_]+(?:/[A-Za-z_]+)?)\))?", text, re.I)
    if m:
        mon = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"].index(m.group(1).lower()) + 1
        day, h, mi, ap = int(m.group(2)), int(m.group(3)), int(m.group(4) or 0), (m.group(5) or "").lower()
        if ap == "pm" and h < 12: h += 12
        if ap == "am" and h == 12: h = 0
        z = _zone(m.group(6))
        local = now.astimezone(z)
        try:
            t = local.replace(month=mon, day=day, hour=h % 24, minute=mi, second=0, microsecond=0)
        except ValueError:
            return None
        if t < local - timedelta(days=180):  # e.g. "resets Jan 2" read in December
            t = t.replace(year=t.year + 1)
        return t.astimezone(timezone.utc)
    m = re.search(r"resets?(?: at)?\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?(?:\s*\(([A-Za-z_]+(?:/[A-Za-z_]+)?)\))?", text, re.I)
    if m:
        h, mi, ap, tz = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").lower(), m.group(4)
        if ap == "pm" and h < 12: h += 12
        if ap == "am" and h == 12: h = 0
        z = _zone(tz)
        local = now.astimezone(z)
        t = local.replace(hour=h % 24, minute=mi, second=0, microsecond=0)
        if t <= local:
            t += timedelta(days=1)
        return t.astimezone(timezone.utc)
    return None


def main():
    now = datetime.now(timezone.utc)
    if sys.argv[1] == "check":
        try:
            h = json.load(open(HOLD))
            if datetime.fromisoformat(h["until"]) > now:
                print(h["until"]); sys.exit(5)
        except (OSError, ValueError, KeyError):
            pass
        sys.exit(0)
    text = open(sys.argv[2], encoding="utf-8", errors="ignore").read()[-4000:]
    if not LIMIT.search(text):
        sys.exit(0)
    until = parse_reset(text, now)
    if not until or until <= now or until > now + timedelta(days=8):
        until = now + timedelta(minutes=60)
    until += timedelta(minutes=2)  # small margin after the reset
    os.makedirs(os.path.dirname(HOLD), exist_ok=True)
    json.dump({"since": now.isoformat(timespec="seconds"), "until": until.isoformat(timespec="seconds"),
               "parsed": bool(parse_reset(text, now))}, open(HOLD, "w"))
    print(until.isoformat(timespec="seconds")); sys.exit(5)


if __name__ == "__main__":
    main()
