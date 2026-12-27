---
name: artcraft-live
description: Edit existing FilmCraft (.fcproj), PhotoCraft (.pcraft or PSD) and EffectCraft (.ecproj) projects through live control. Use for timelines, layers, compositions, craft.py and the ArtCraft CLIs.
---

# ArtCraft live edits

Work in the existing application window. Do not create a project, launch a second copy or save headlessly while the app is open.

## Setup

Use macOS with Python 3.10 or later, the relevant app in `/Applications` and its CLI in `~/.local/bin`. The helper uses only the Python standard library. Install this folder as `artcraft-live` in your agent’s skills directory, or run the helper directly from the repository.

## Connect

| key | app | project | CLI | default port |
|-----|-----|---------|-----|----------------|
| `film` | FilmCraft | `.fcproj` | `filmcraft-cli` | 9886 |
| `photo` | PhotoCraft | `.pcraft` (also PSD) | `photocraft-cli` | 7878 |
| `effect` | EffectCraft | `.ecproj` | `effectcraft-cli` | 9877 |

From the skill directory, check which app and document are active.

```bash
PY="$PWD/scripts/craft.py"
python3 "$PY" status
```

If the target app is closed, start it with an existing file. Substitute the actual path and app key.

```bash
python3 "$PY" ensure film --project "/absolute/path/to/project.fcproj" --start
python3 "$PY" exec film project.inspect
```

When launching PhotoCraft, the helper limits automation reads and writes to the document’s directory or the current directory if no file is specified. Set `ARTCRAFT_PROJECTS` to an explicit workspace directory if needed.

Never print control tokens. They live in `~/.config/{filmcraft,photocraft,effectcraft}/control-token` (mode 600). Ports in `control-port` next to them.

## Edit and verify

1. Resolve the existing project path (workspace, conversation, or `python3 "$PY" status`).
2. Reuse an active control session. If a different document is open, protect any unsaved work before switching with `open <app> <path>`. If the app is running without control, `ensure` may quit and restart it. Protect unsaved work and confirm the restart with the user first. The `--relaunch` flag forces a restart even when control is active.
3. Inspect (`project.inspect` / `doc_inspect` / EffectCraft `info`). Confirm `path` is the project you meant.
4. Send edits with `exec`. Open the sequence/comp/document first if it is not active.
5. `save` (or `exec … file.save` / `doc_save`) so the work survives a quit.

Repeat 3–5. Do not relaunch between edits.

## Command examples

**FilmCraft** — engine command ids:

```bash
python3 "$PY" exec film playhead.set '{"seconds":8}'
python3 "$PY" exec film sequence.open '{"item":21}'
```

Times also accept `seconds`, `frame`, or `timecode`. 254016000000 ticks per second.

**PhotoCraft** — MCP tools or engine ids (engine ids go through `command_run`):

```bash
python3 "$PY" exec photo doc_inspect
python3 "$PY" exec photo layer.setProps '{"name":"Overlay"}'
```

**EffectCraft** — engine command ids:

```bash
python3 "$PY" exec effect file.open '{"path":"/abs/file.ecproj"}'
```

Several FilmCraft commands, one JSON object per line, still work via the CLI **with `--bridge`** (see below). Prefer `craft.py exec` / `open` / `save`.

## While the app is open

Use the live control port only.

- FilmCraft: do **not** run `filmcraft-cli --project file.fcproj --save`. That is a second headless engine. The window does not reload it; a later Save from the window overwrites it.
- PhotoCraft: do **not** `photocraft-cli run file.pcraft --in-place` while PhotoCraft has that document open.
- EffectCraft: do **not** `effectcraft-cli --project file.ecproj --save` while EffectCraft is open.

Do not `open -n` a second copy of any Craft app to “show” an edit.

Manual equivalent (only if `craft.py` cannot run):

```bash
# FilmCraft
export FILMCRAFT_CONTROL_TOKEN="$(cat "$HOME/.config/filmcraft/control-token")"
PORT="$(cat "$HOME/.config/filmcraft/control-port")"
"$HOME/.local/bin/filmcraft-cli" --bridge "127.0.0.1:$PORT" --compact exec playhead.set 'seconds=8'
```

PhotoCraft talks JSON-lines on its port **and** `photocraft-cli mcp --bridge 127.0.0.1:$PORT --control-token-file ~/.config/photocraft/control-token`. `craft.py exec photo` is that MCP session. PhotoCraft must be started with `--control-token-file` (not a token on the command line). Give `--automation-read-root` / `--automation-write-root` covering the intended workspace (`craft.py ensure` does).

EffectCraft: `effectcraft-cli --bridge PORT` (bare port). Token: `EFFECTCRAFT_CONTROL_TOKEN`.

## If nothing is listening

For a closed app, run `ensure <app> --project PATH --start` once, then keep that window.

If you must quit: graceful `osascript` quit / `kill -TERM`. Do not `kill -9`. If the open project has unsaved edits the disk does not have, `save` first or ask.

Reuse the token files. If a token file is missing, `craft.py` writes 64 hex chars with mode 600. Do not echo the token.

Headless `--project` / `--save` / `photocraft-cli run` is only for when that app is **not** running.
