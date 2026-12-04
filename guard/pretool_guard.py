#!/usr/bin/env python3
"""PreToolUse safety hook for headless Claude Code runs (wired up by bin/claude-task via guard/settings.json).

Blocks destructive commands and secret access *before* the tool runs. Exit 2 = block (stderr goes to the model).
This is the second layer: the permission deny rules in guard/settings.json stay the primary guard.
Known limit: it inspects the command text; code hidden inside a script file is not analysed.

Idea adapted (no code copied) from the "CC Safety Net" hook listed in hesreallyhim/awesome-claude-code.

Extend without editing this file:
  CUK_SECRET_PATTERNS  extra regex for secret paths/words          e.g. 'my_bridge\\.gs|wallet\\.json'
  CUK_PROTECTED_DIRS   colon-separated dirs that must never be rm -r'd  e.g. '/srv/app/data:/srv/app/.git'
  CUK_WRITE_BLOCK      extra regex of paths Claude may not write   e.g. '^/srv/app/live_trading\\.py$'
"""
import json, os, re, sys

SECRET = re.compile(r"(secrets\.env|config\.env|(^|/)\.env(\.|$|\s)|\.credentials(\.json)?|\.git-credentials|\.netrc|"
                    r"/\.ssh/|id_(rsa|ed25519|ecdsa)\b|/etc/shadow|\.wrangler/config|\.pem\b"
                    + (("|" + os.environ["CUK_SECRET_PATTERNS"]) if os.environ.get("CUK_SECRET_PATTERNS") else "") + ")", re.I)
PROTECTED_ROOTS = re.compile(r"^(/|/opt|/opt/[^/]+|/srv|/srv/[^/]+|/root|/root/\.[^/]+|/home|/home/[^/]+|/etc(/.*)?|/usr(/.*)?|/var|"
                             r"~|~/[^/]*|\$HOME|\*|\.|\.\.)/?$")
EXTRA_PROTECTED = [p.rstrip("/") for p in os.environ.get("CUK_PROTECTED_DIRS", "").split(":") if p]
BASH_RULES = [
    (r"\bgit\s+push\b[^;&|]*\s(--force\b|-f\b|--force-with-lease\b|--mirror\b|--delete\b)", "git push --force/--delete"),
    (r"\bgit\s+reset\s+--hard\b", "git reset --hard"),
    (r"\bgit\s+clean\s+-[a-z]*f", "git clean -f"),
    (r"\bgit\s+checkout\s+(--\s+)?\.(\s|$)", "git checkout . (discards changes)"),
    (r"\bgit\s+branch\s+-D\b", "git branch -D"),
    (r"\bgit\s+stash\s+(drop|clear)\b", "git stash drop/clear"),
    (r"\bgit\s+filter-(branch|repo)\b", "git history rewrite"),
    (r"(curl|wget)\b[^|;&]*\|\s*(sudo\s+)?(ba|z|da)?sh\b|(curl|wget)\b[^|;&]*\|\s*python", "pipe download into a shell"),
    (r"\bcrontab\s+(-r\b|-\s*$|-\s*[;&|])", "crontab overwrite/remove"),
    (r"\bsystemctl\s+(stop|disable|mask|kill)\b", "systemctl stop/disable"),
    (r"\b(ufw|iptables|nft)\s", "firewall change"),
    (r"\b(shutdown|reboot|poweroff|halt|mkfs(\.\w+)?|fdisk|parted)\b", "system/disk command"),
    (r"\bdd\s+[^;&|]*\bof=/dev/", "dd to a device"),
    (r"\bchmod\s+(-R\s+)?[0-7]*777\b", "chmod 777"),
    (r"\b(passwd|userdel|usermod|visudo)\b", "account change"),
    (r"\b(DROP\s+TABLE|DROP\s+DATABASE)\b|\bDELETE\s+FROM\s+\w+\s*(;|\"|'|$)", "destructive SQL"),
    (r"\b(env|printenv)\s*($|[;&|])|\bset\s*($|[;&|])|/proc/\d+/environ|/proc/self/environ", "environment dump"),
]
WRITE_BLOCK = re.compile(r"^(/etc/|/root/\.ssh/|/root/\.claude/|/usr/|/var/spool/cron/"
                         + (("|" + os.environ["CUK_WRITE_BLOCK"].lstrip("^")) if os.environ.get("CUK_WRITE_BLOCK") else "") + ")")


def rm_targets_bad(cmd):
    for m in re.finditer(r"\brm\s+((?:-[a-zA-Z]+\s+|--[a-z-]+\s+)*)([^;&|]+)", cmd):
        flags, args = m.group(1), m.group(2).split()
        if not re.search(r"-[a-zA-Z]*[rR]|--recursive", flags):
            continue
        for a in args:
            a = a.strip("'\"")
            if a.startswith("-"):
                continue
            if PROTECTED_ROOTS.match(a) or a.rstrip("/") in EXTRA_PROTECTED or re.match(r"^.*/\.git/?$", a):
                return a
    return None


def check(tool, inp):
    if tool == "Bash":
        cmd = inp.get("command", "")
        if SECRET.search(cmd):
            return "command touches a secret file"
        bad = rm_targets_bad(cmd)
        if bad:
            return f"recursive rm on protected path {bad}"
        for pat, why in BASH_RULES:
            if re.search(pat, cmd, re.I | re.M):
                return why
    elif tool in ("Read", "Edit", "Write", "MultiEdit", "NotebookEdit"):
        p = inp.get("file_path") or inp.get("notebook_path") or ""
        if SECRET.search(p):
            return "secret file"
        if tool != "Read" and WRITE_BLOCK.match(p):
            return "write to a protected path"
    elif tool in ("Grep", "Glob"):
        if SECRET.search(json.dumps(inp)):
            return "search inside secret files"
    return None


def main():
    try:
        ev = json.load(sys.stdin)
    except ValueError:
        return 0
    why = check(ev.get("tool_name", ""), ev.get("tool_input") or {})
    if why:
        print(f"Blocked by safety hook: {why}. Do not try another way; report it in your summary.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
