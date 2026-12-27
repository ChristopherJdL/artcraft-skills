# ArtCraft Skills

[![Download ArtCraft](https://img.shields.io/badge/Download-ArtCraft-2455CE?style=for-the-badge&labelColor=F1F5FF&logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0iVVRGLTgiPz4KPHN2ZyBpZD0iTGF5ZXJfMiIgZGF0YS1uYW1lPSJMYXllciAyIiB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAxMTYuMzQgOTcuNSI%2BCiAgPGRlZnM%2BCiAgICA8c3R5bGU%2BCiAgICAgIC5jbHMtMSB7CiAgICAgICAgZmlsbDogIzRlN2JmYjsKICAgICAgfQogICAgPC9zdHlsZT4KICA8L2RlZnM%2BCiAgPGcgaWQ9IkxheWVyXzEtMiIgZGF0YS1uYW1lPSJMYXllciAxIj4KICAgIDxwYXRoIGNsYXNzPSJjbHMtMSIgZD0iTTEwNC4yOCw0OS40OUw4MS41NSwwaC0zMS4yM2wtMy4xNyw0Ljc2TDE0Ljc1LDUzLjYzLDAsNzUuODVsMjEuNTUsMjEuNTUsNjMuNzktMzYuOTQsMTYuOTksMzcuMDQsMTQuMDEtMjEuNzQtMTIuMDYtMjYuMjdaTTMyLjg5LDY1LjY2bDMyLjQyLTQ4Ljg3LDEwLjkxLDIzLjc3LTQzLjMyLDI1LjA5WiIvPgogIDwvZz4KPC9zdmc%2B)](https://www.getartcraft.com/)

The skills in this repository complement ArtCraft MCP. They give coding agents instructions and tools for working with FilmCraft, PhotoCraft and EffectCraft on your Mac.

## artcraft-live

[**artcraft-live**](.agents/skills/artcraft-live/SKILL.md) lets your agent inspect and edit the project you already have open. You can watch changes appear in the same window and save them there.

I built this skill because I kept running into a limitation with the current ArtCraft MCP. It would repeatedly open a new project when I wanted to keep editing the one on screen. I haven’t pinned down why. The skill uses a [Python helper](.agents/skills/artcraft-live/scripts/craft.py) to connect to the running app through its local control port and check which file is open before making changes.

## Before you start

Run your agent locally on the same Mac as ArtCraft. You’ll need Git, Python 3.10 or newer, and the app you want to control in `/Applications`. Install its matching CLI in `~/.local/bin` (`filmcraft-cli`, `photocraft-cli` or `effectcraft-cli`). The helper uses the Python standard library.

## Install in a project

Open Terminal in the folder where you work on your ArtCraft projects. Run these commands once to download the skills into a temporary directory.

```sh
repo="$(mktemp -d)"
git clone --depth 1 https://github.com/ChristopherJdL/artcraft-skills.git "$repo"
skill="$repo/.agents/skills/artcraft-live"
```

In the same terminal, run the block for your agent. If you already have an `artcraft-live` folder at the destination, review it before replacing it. The commands below skip existing installations.

### Codex and Cursor

[Codex](https://developers.openai.com/codex/skills/) and [Cursor](https://cursor.com/docs/context/skills) both discover project skills in `.agents/skills/`. One installation serves both.

```sh
mkdir -p .agents/skills
test -e .agents/skills/artcraft-live || cp -R "$skill" .agents/skills/
```

### Claude Code

[Claude Code](https://code.claude.com/docs/en/skills) looks for project skills in `.claude/skills/`.

```sh
mkdir -p .claude/skills
test -e .claude/skills/artcraft-live || cp -R "$skill" .claude/skills/
```

## Try it

Open the project folder in your agent and start a new session. With FilmCraft open, try a read-only check first.

| Agent | Prompt |
| --- | --- |
| Codex | `$artcraft-live Which FilmCraft project and sequence are active? Don’t change anything.` |
| Claude Code | `/artcraft-live Which FilmCraft project and sequence are active? Don’t change anything.` |
| Cursor | In Agent chat, select `/artcraft-live` and ask `Which FilmCraft project and sequence are active? Don’t change anything.` |

Once you’ve confirmed the project, try asking the agent to move the playhead to eight seconds. In PhotoCraft, ask it to list the visible layers. In EffectCraft, ask it to inspect the active composition.

**If the app is running without live control**, save your work first. Enabling control can require a restart. To check the connection without restarting anything, run `python3 scripts/craft.py status film` from the installed `artcraft-live` directory. Substitute `photo` or `effect` for the other apps. See the [connection guide](.agents/skills/artcraft-live/SKILL.md#connect) for launch commands.
