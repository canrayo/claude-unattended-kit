"""Calling claude-task from your own automation and handling its exit codes."""
import subprocess

RETRY_LATER = {3: "busy", 4: "low RAM", 5: "usage-limit hold"}

r = subprocess.run(["/opt/claude-unattended-kit/bin/claude-task", "reply",
                    "Draft a polite answer to the customer email in inbox/42.txt into outbox/42.txt."],
                   capture_output=True, text=True, timeout=3600)
if r.returncode in RETRY_LATER:
    print("skip this round:", RETRY_LATER[r.returncode])   # do NOT count it as a failed attempt
elif r.returncode != 0:
    print("failed:", r.stdout[-500:])
else:
    print(r.stdout[-1500:])
