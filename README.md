# claude-unattended-kit

Run **Claude Code** headless from cron jobs and scripts on a small server, without it eating all your RAM,
running twice at once, burning retries against a usage limit, or touching secrets and destructive commands.

It is one small shell script plus a PreToolUse hook. It is extracted from a production setup where several
automations (a customer-email auto-responder, an app build pipeline, maintenance jobs) share one 1 GB VPS and one
Claude subscription.

## What it does

| Guard | How | Exit code |
|---|---|---|
| One run at a time | `flock` on a state-dir lock | `3` busy |
| Enough memory | refuses to start below `CUK_MIN_RAM_MB` available (default 350) | `4` low RAM |
| Usage-limit hold | parses the real reset time from the limit message (`resets Nov 28, 10am (UTC)`, `resets 3pm`, `in 3 hours`, epoch, ISO) and refuses to start until then | `5` hold |
| Timeout | default 15 min, capped at 45 min | `124` |
| Memory cap | `systemd-run --scope -p MemoryMax=500M` when available; lower OOM priority via `choom` | |
| Secret files | permission deny rules (`.env`, `secrets.env`, `~/.ssh`, `~/.claude/.credentials.json`, ...) | |
| Destructive commands | PreToolUse hook blocks `git push --force`, `git reset --hard`, `rm -rf` on protected paths, `curl \| sh`, `systemctl stop`, `DROP TABLE`, env dumps, firewall/disk/account changes ... | |
| Credentials in env | `*_TOKEN`, `*_SECRET`, `*_KEY`, `*_PASSWORD` ... are stripped before Claude starts | |
| No MCP in headless runs | `--strict-mcp-config` | |

Exit codes 3/4/5 mean "try again next round": callers should not count them as failed attempts.

## Modes

```
claude-task ask   "Why did last night's backup fail? Check logs/backup.log."   # read-only tools (default)
claude-task work  "Fix the failing test in tests/test_parser.py."             # + Edit/Write, python3, git status/diff/log, systemctl restart
claude-task reply "Draft an answer to inbox/42.txt into outbox/42.txt."        # Read/Edit/Write only, no shell (untrusted input)
```

Every run is logged to `$CUK_STATE_DIR/runs/<timestamp>-<mode>.md` (last 200 kept); the tail is printed to stdout.

## Install

Requirements: Linux, bash, Python 3.9+, `flock`, and the `claude` CLI logged in. `systemd-run` and `choom` are optional.

```
git clone https://github.com/canrayo/claude-unattended-kit /opt/claude-unattended-kit
python3 /opt/claude-unattended-kit/tests/test_guard.py
python3 /opt/claude-unattended-kit/tests/test_hold.py
/opt/claude-unattended-kit/bin/claude-task ask "Say hello and list the files in this directory."
```

See `examples/cron.example` and `examples/caller.py`.

## Configuration

| Variable | Default |
|---|---|
| `CUK_STATE_DIR` | `~/.local/state/claude-unattended-kit` (lock, hold file, run logs) |
| `CUK_WORKDIR` | current directory |
| `CUK_MIN_RAM_MB` | `350` |
| `CUK_TIMEOUT` / `CUK_MAX_TIMEOUT` | `900` / `2700` seconds |
| `CUK_MEM_MAX` | `500M` (MemoryHigh = 85 %) |
| `CUK_PREAMBLE` | short English instruction prepended to every task |
| `CUK_SOURCE` | who triggered the run (shown in the preamble) |
| `CUK_KEEP_RUNS` | `200` |
| `CUK_SECRET_PATTERNS` | extra regex for secret files/words, e.g. `my_bridge\.gs\|wallet\.json` |
| `CUK_PROTECTED_DIRS` | colon-separated dirs that must never be `rm -r`'d, e.g. `/srv/app/data:/srv/app/db` |
| `CUK_WRITE_BLOCK` | extra regex of paths Claude may not write |

Add project-specific deny rules by editing `guard/settings.json`.

## Limits — read this

- This is defense in depth for **your own** automation, not a sandbox. The hook inspects command text: code hidden
  inside a script file that Claude writes and then runs is not analysed. `work` mode can run `python3`. Use `reply`
  mode for untrusted input, and run the whole thing as a non-root user where you can.
- The usage-limit parser matches the message formats seen so far; unknown formats fall back to a 60-minute hold.

## Credits

The PreToolUse hook idea is adapted (no code copied) from the "CC Safety Net" hook listed in
[awesome-claude-code](https://github.com/hesreallyhim/awesome-claude-code).

MIT licensed.
