#!/usr/bin/env python3
"""Tests for claude_hold.parse_reset. Run: python3 tests/test_hold.py"""
import os, sys
from datetime import datetime, timezone
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin"))
from claude_hold import parse_reset

NOW = datetime(2026, 11, 25, 0, 12, tzinfo=timezone.utc)
U = lambda *a: datetime(*a, tzinfo=timezone.utc)
CASES = [
    ("You've hit your weekly limit · resets Nov 28, 10am (UTC)", U(2026, 11, 28, 10, 0)),   # real message
    ("You've hit your weekly limit · resets 10am (UTC)", U(2026, 11, 25, 10, 0)),            # real message
    ("weekly limit · resets December 3, 4:30pm", U(2026, 12, 3, 16, 30)),
    ("limit · resets Nov 28 at 11am (Europe/Berlin)", U(2026, 11, 28, 10, 0)),
    ("limit · resets Jan 2, 9am (UTC)", U(2027, 1, 2, 9, 0)),                               # year rollover
    ("5-hour limit reached · resets 3pm", U(2026, 11, 25, 15, 0)),
    ("Claude AI usage limit reached|1795900000", datetime.fromtimestamp(1795900000, timezone.utc)),
    ("usage limit · try again in 3 hours", U(2026, 11, 25, 3, 12)),
    ("limit · resets Feb 30, 10am", None),                                                  # impossible date -> fallback
]
fails = 0
for text, want in CASES:
    got = parse_reset(text, NOW)
    ok = got == want
    fails += not ok
    print(("PASS" if ok else "FAIL"), repr(text), "->", got, "" if ok else f"(expected {want})")
print(f"\n{fails} failed" if fails else "\nall passed")
sys.exit(1 if fails else 0)
