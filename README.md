# agy-statusline

Status line for the **Antigravity CLI** (`agy`) — displays the active model, session context usage, working directory/git branch, and real-time quota consumption.

## What it shows

```
Gemini 3.7 Flash │ Context: 26% │ Daily Left ●●●●●●●  113.62% │ my-project (main*)
Quota 5h ●○○○○○○  15.00% ⟳ now │ Quota 7d ●○○○○○○  12.34% ⟳ in 5d 8h
```

| Field | Description |
|-------|-------------|
| Model | Active model for the current session |
| Context % | Context window usage for the current session |
| `Daily Left` | Remaining budget through today ($100\% = 1$ full day of baseline allowance) with progress bar |
| Directory (branch*) | Working directory + git branch (`*` = uncommitted changes) |
| `Quota 5h` | 5-hour rolling quota consumption and reset time |
| `Quota 7d` | Weekly quota consumption and reset time |

> The quota pool shown (Gemini Flash, Gemini Argon, or 3rd-party models like Claude/GPT) is automatically detected based on the active model — no configuration needed.

## Requirements

- `python3` (standard library only)
- `git` — for branch info
- `agy` (Antigravity CLI) installed and configured

## Installation

```bash
git clone https://github.com/your-username/agy-statusline
cd agy-statusline
bash bin/install.sh
```

Restart `agy` to see the status line.

## Uninstall

```bash
bash bin/uninstall.sh
```

This restores your previous statusline (if any) and removes the `statusLine` entry from `settings.json`.

## Project structure

```
agy-statusline/
├── bin/
│   ├── statusline.py   # Main Python script (copied to ~/.gemini/)
│   ├── statusline.sh   # Backward-compatible wrapper
│   ├── install.sh      # Installer
│   └── uninstall.sh    # Uninstaller
└── README.md
```

## How it works

`agy` runs the command configured under `statusLine` in `settings.json`, passing the current session state as JSON via stdin. The script parses it and returns ANSI-colored text for the terminal.

The installer configures the following in `~/.gemini/antigravity-cli/settings.json`:

```json
"statusLine": {
  "type": "command",
  "command": "bash \"$HOME/.gemini/statusline.sh\"",
  "enabled": true
}
```

You can also toggle the status line at any time from within `agy` using `/statusline`.
