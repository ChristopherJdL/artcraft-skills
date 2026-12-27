#!/usr/bin/env python3
"""Drive FilmCraft, PhotoCraft, and EffectCraft over their localhost control ports.

Reuse a live window when possible. Never print control tokens.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import shlex
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

HOME = Path.home()
CLI_BIN = HOME / ".local" / "bin"
TMP = Path("/tmp")

APPS: dict[str, dict[str, Any]] = {
    "film": {
        "name": "FilmCraft",
        "app": Path("/Applications/FilmCraft.app"),
        "bin": Path("/Applications/FilmCraft.app/Contents/MacOS/FilmCraft"),
        "cli": CLI_BIN / "filmcraft-cli",
        "port": 9886,
        "token_var": "FILMCRAFT_CONTROL_TOKEN",
        "port_var": "FILMCRAFT_CONTROL_PORT",
        "config": HOME / ".config" / "filmcraft",
        "token_file_flag": None,
        "bridge": "hostport",  # 127.0.0.1:PORT
        "exts": (".fcproj",),
        "process": "FilmCraft",
    },
    "photo": {
        "name": "PhotoCraft",
        "app": Path("/Applications/PhotoCraft.app"),
        "bin": Path("/Applications/PhotoCraft.app/Contents/MacOS/PhotoCraft"),
        "cli": CLI_BIN / "photocraft-cli",
        "port": 7878,
        "token_var": "PHOTOCRAFT_CONTROL_TOKEN",
        "port_var": "PHOTOCRAFT_CONTROL_PORT",
        "config": HOME / ".config" / "photocraft",
        "token_file_flag": "--control-token-file",
        "bridge": "hostport",
        "exts": (".pcraft", ".psd", ".psb", ".png", ".jpg", ".jpeg", ".tif", ".tiff"),
        "process": "PhotoCraft",
    },
    "effect": {
        "name": "EffectCraft",
        "app": Path("/Applications/EffectCraft.app"),
        "bin": Path("/Applications/EffectCraft.app/Contents/MacOS/EffectCraft"),
        "cli": CLI_BIN / "effectcraft-cli",
        "port": 9877,
        "token_var": "EFFECTCRAFT_CONTROL_TOKEN",
        "port_var": "EFFECTCRAFT_CONTROL_PORT",
        "config": HOME / ".config" / "effectcraft",
        "token_file_flag": None,
        "bridge": "port",  # bare PORT
        "exts": (".ecproj", ".ecprojx"),
        "process": "EffectCraft",
    },
}

ALIASES = {
    "film": "film",
    "filmcraft": "film",
    "fc": "film",
    "photo": "photo",
    "photocraft": "photo",
    "pc": "photo",
    "effect": "effect",
    "effectcraft": "effect",
    "ec": "effect",
    "all": "all",
}


def workspace_root(project: str | None = None) -> Path:
    """Scope PhotoCraft automation to the chosen workspace or document folder."""
    override = os.environ.get("ARTCRAFT_PROJECTS")
    if override:
        return Path(override).expanduser().resolve()
    if project:
        return Path(project).expanduser().resolve().parent
    return Path.cwd()


def warn(msg: str) -> None:
    print(msg, file=sys.stderr)


def listening(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), 0.4):
            return True
    except OSError:
        return False


def pids(process: str) -> list[int]:
    r = subprocess.run(
        ["pgrep", "-x", process], capture_output=True, text=True
    )
    if r.returncode != 0:
        return []
    return [int(x) for x in r.stdout.split() if x.strip().isdigit()]


def cmdline(pid: int) -> str:
    r = subprocess.run(
        ["ps", "-o", "args=", "-p", str(pid)], capture_output=True, text=True
    )
    return (r.stdout or "").strip()


def has_control(spec: dict[str, Any]) -> bool:
    for pid in pids(spec["process"]):
        args = cmdline(pid)
        if "--control" in args:
            return True
    return False


def token_paths(spec: dict[str, Any]) -> tuple[Path, Path]:
    d: Path = spec["config"]
    return d / "control-token", d / "control-port"


def read_port(spec: dict[str, Any]) -> int:
    _, port_file = token_paths(spec)
    if port_file.is_file():
        t = port_file.read_text().strip()
        if t.isdigit():
            return int(t)
    return int(spec["port"])


def read_token(spec: dict[str, Any]) -> str:
    tok_file, _ = token_paths(spec)
    if tok_file.is_file():
        return tok_file.read_text().strip()
    return ""


def write_control_files(spec: dict[str, Any], port: int, token: str) -> tuple[Path, Path]:
    d: Path = spec["config"]
    d.mkdir(parents=True, exist_ok=True)
    os.chmod(d, 0o700)
    tok_file, port_file = token_paths(spec)
    tok_file.write_text(token)
    os.chmod(tok_file, 0o600)
    port_file.write_text(str(port))
    os.chmod(port_file, 0o600)
    return tok_file, port_file


def ensure_token(spec: dict[str, Any], port: int) -> str:
    token = read_token(spec)
    if len(token) != 64 or any(c not in "0123456789abcdef" for c in token.lower()):
        token = secrets.token_hex(32)
    write_control_files(spec, port, token)
    return token


def open_paths_from_lsof(spec: dict[str, Any]) -> list[str]:
    ids = pids(spec["process"])
    if not ids:
        return []
    r = subprocess.run(
        ["lsof", "-nP", "-p", ",".join(str(i) for i in ids)],
        capture_output=True,
        text=True,
    )
    found: list[str] = []
    exts = tuple(spec["exts"])
    for line in r.stdout.splitlines():
        parts = line.rsplit(None, 1)
        if len(parts) < 2:
            continue
        path = parts[-1]
        if path.startswith("/") and path.lower().endswith(exts):
            if path not in found:
                found.append(path)
    return found


def quit_app(name: str, timeout: float = 30.0) -> bool:
    subprocess.run(
        [
            "osascript",
            "-e",
            "on run argv",
            "-e",
            "tell application (item 1 of argv) to quit",
            "-e",
            "end run",
            name,
        ],
        capture_output=True,
        text=True,
    )
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not pids(name):
            return True
        time.sleep(0.4)
    return not pids(name)


def launch(spec: dict[str, Any], port: int, token: str, project: str | None) -> None:
    tok_file, _ = write_control_files(spec, port, token)
    exe: Path = spec["bin"]
    args = [str(exe), "--control", str(port)]
    env = os.environ.copy()
    if spec["token_file_flag"]:
        env.pop(spec["token_var"], None)
        args += [spec["token_file_flag"], str(tok_file)]
    else:
        env[spec["token_var"]] = token
    env.pop(spec["port_var"], None)

    if spec["process"] == "FilmCraft":
        args.append("--no-recover")
    if spec["process"] == "PhotoCraft":
        root = workspace_root(project)
        args += [
            "--automation-read-root",
            str(root),
            "--automation-write-root",
            str(root),
        ]
    if project:
        args.append(str(Path(project).expanduser().resolve()))

    log = TMP / f"{spec['name'].lower()}-control"
    with open(f"{log}.out.log", "ab") as out, open(f"{log}.err.log", "ab") as err:
        subprocess.Popen(
            args,
            env=env,
            stdout=out,
            stderr=err,
            start_new_session=True,
        )


def wait_listen(port: int, seconds: float = 30.0) -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        if listening(port):
            return True
        time.sleep(0.3)
    return False


def bridge_value(spec: dict[str, Any], port: int) -> str:
    if spec["bridge"] == "port":
        return str(port)
    return f"127.0.0.1:{port}"


def cli_env(spec: dict[str, Any], token: str) -> dict[str, str]:
    env = os.environ.copy()
    tok_file, _ = token_paths(spec)
    if spec["token_file_flag"]:
        env.pop(spec["token_var"], None)
        env["PHOTOCRAFT_CONTROL_TOKEN_FILE"] = str(tok_file)
    else:
        env[spec["token_var"]] = token
    return env


def film_exec(spec: dict[str, Any], command: str, params: dict[str, Any] | None) -> Any:
    port = read_port(spec)
    token = read_token(spec)
    env = cli_env(spec, token)
    argv = [
        str(spec["cli"]),
        "--bridge",
        bridge_value(spec, port),
        "--compact",
        "exec",
        command,
    ]
    if params:
        argv.append(json.dumps(params, separators=(",", ":")))
    r = subprocess.run(argv, capture_output=True, text=True, env=env)
    if r.returncode != 0:
        raise SystemExit(r.stderr.strip() or r.stdout.strip() or f"exit {r.returncode}")
    line = r.stdout.strip()
    return json.loads(line) if line else {}


def effect_exec(spec: dict[str, Any], command: str, params: dict[str, Any] | None) -> Any:
    port = read_port(spec)
    token = read_token(spec)
    env = cli_env(spec, token)
    argv = [
        str(spec["cli"]),
        "--bridge",
        bridge_value(spec, port),
        "--json",
        "exec",
        command,
    ]
    if params:
        argv += ["--params", json.dumps(params, separators=(",", ":"))]
    r = subprocess.run(argv, capture_output=True, text=True, env=env)
    if r.returncode != 0:
        raise SystemExit(r.stderr.strip() or r.stdout.strip() or f"exit {r.returncode}")
    line = r.stdout.strip()
    return json.loads(line) if line else {}


class PhotoMcp:
    def __init__(self, spec: dict[str, Any]):
        self.spec = spec
        port = read_port(spec)
        token = read_token(spec)
        env = cli_env(spec, token)
        tok_file, _ = token_paths(spec)
        self.proc = subprocess.Popen(
            [
                str(spec["cli"]),
                "mcp",
                "--bridge",
                bridge_value(spec, port),
                "--control-token-file",
                str(tok_file),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
        )
        self._n = 0
        self.call(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "artcraft-live", "version": "1"},
            },
        )
        self.notify("notifications/initialized")

    def _send(self, obj: dict[str, Any]) -> None:
        assert self.proc.stdin
        self.proc.stdin.write(json.dumps(obj) + "\n")
        self.proc.stdin.flush()

    def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        msg: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        self._send(msg)

    def call(self, method: str, params: dict[str, Any] | None = None) -> Any:
        assert self.proc.stdout
        self._n += 1
        msg: dict[str, Any] = {"jsonrpc": "2.0", "id": self._n, "method": method}
        if params is not None:
            msg["params"] = params
        self._send(msg)
        line = self.proc.stdout.readline()
        if not line:
            err = (self.proc.stderr.read() if self.proc.stderr else "") or "MCP closed"
            raise SystemExit(err.strip())
        return json.loads(line)

    def tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        resp = self.call("tools/call", {"name": name, "arguments": arguments or {}})
        if "error" in resp:
            raise SystemExit(json.dumps(resp["error"]))
        result = resp.get("result") or {}
        content = result.get("content") or []
        texts = [c.get("text") for c in content if isinstance(c, dict) and c.get("text")]
        if not texts:
            return result
        text = texts[0]
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return text

    def close(self) -> None:
        if self.proc.poll() is None:
            self.proc.kill()


def photo_exec(spec: dict[str, Any], command: str, params: dict[str, Any] | None) -> Any:
    mcp = PhotoMcp(spec)
    try:
        if command in {
            "doc_inspect",
            "doc_open",
            "doc_save",
            "doc_close",
            "doc_new",
            "session_list",
            "command_list",
            "command_run",
            "command_batch",
            "control_call",
            "jobs_list",
            "jobs_cancel",
            "render_preview",
            "ui_inspect",
            "ui_screenshot",
        }:
            return mcp.tool(command, params or {})
        return mcp.tool("command_run", {"id": command, "params": params or {}})
    finally:
        mcp.close()


def inspect_path(key: str, spec: dict[str, Any]) -> str | None:
    if not listening(read_port(spec)):
        return None
    try:
        if key == "film":
            data = film_exec(spec, "project.inspect", {})
            result = data.get("result", data)
            path = result.get("path")
            return path if path else None
        if key == "effect":
            data = effect_exec(spec, "file.projectSettings", {})
            # fall through to info via cli
            port = read_port(spec)
            token = read_token(spec)
            r = subprocess.run(
                [str(spec["cli"]), "--bridge", bridge_value(spec, port), "--json", "info"],
                capture_output=True,
                text=True,
                env=cli_env(spec, token),
            )
            if r.returncode == 0 and r.stdout.strip():
                info = json.loads(r.stdout)
                for k in ("path", "projectPath", "file"):
                    v = info.get(k)
                    if isinstance(v, str) and v:
                        return v
                    if isinstance(info.get("project"), dict):
                        p = info["project"].get("path") or info["project"].get("file")
                        if p:
                            return p
            return None
        if key == "photo":
            data = photo_exec(spec, "doc_inspect", {})
            if isinstance(data, dict):
                p = data.get("path")
                if isinstance(p, str) and p.startswith("/"):
                    return p
            return None
    except SystemExit:
        return None
    return None


def resolve_project(key: str, spec: dict[str, Any], requested: str | None) -> str | None:
    if requested:
        return str(Path(requested).expanduser().resolve())
    live = inspect_path(key, spec)
    if live:
        return live
    opened = open_paths_from_lsof(spec)
    if opened:
        return opened[0]
    return None


def open_existing(key: str, spec: dict[str, Any], path: str) -> Any:
    if key == "film":
        return film_exec(spec, "file.open", {"path": path})
    if key == "effect":
        return effect_exec(spec, "file.open", {"path": path})
    if key == "photo":
        return photo_exec(spec, "doc_open", {"path": path})
    raise SystemExit(f"unknown app {key}")


def save_existing(key: str, spec: dict[str, Any]) -> Any:
    if key == "film":
        return film_exec(spec, "file.save", {})
    if key == "effect":
        return effect_exec(spec, "file.save", {})
    if key == "photo":
        return photo_exec(spec, "doc_save", {})
    raise SystemExit(f"unknown app {key}")


def status_one(key: str, spec: dict[str, Any]) -> dict[str, Any]:
    port = read_port(spec)
    running = bool(pids(spec["process"]))
    control = listening(port)
    return {
        "app": key,
        "name": spec["name"],
        "installed": spec["bin"].is_file(),
        "running": running,
        "control": control and has_control(spec) if running else control,
        "port": port,
        "pids": pids(spec["process"]),
        "path": inspect_path(key, spec) if control else None,
        "cli": str(spec["cli"]),
    }


def ensure_one(
    key: str,
    spec: dict[str, Any],
    *,
    port: int | None,
    project: str | None,
    relaunch: bool,
    start_if_needed: bool,
) -> dict[str, Any]:
    name = spec["name"]
    if not spec["bin"].is_file():
        warn(f"{name} n'est pas installe, ignore.")
        return {"app": key, "ok": False, "reason": "not-installed"}
    p = port or read_port(spec) or int(spec["port"])
    running = bool(pids(spec["process"]))
    if not running and not start_if_needed and not project:
        warn(f"{name} n'est pas lancé, ignoré.")
        return {"app": key, "ok": False, "reason": "not-running"}

    project = resolve_project(key, spec, project)

    if running and listening(p) and has_control(spec) and not relaunch:
        if project:
            current = inspect_path(key, spec)
            if current and Path(current).resolve() == Path(project).resolve():
                pass
            elif current is None or Path(str(current)).name != Path(project).name:
                try:
                    open_existing(key, spec, project)
                except SystemExit as e:
                    warn(f"{name}: could not open {project}: {e}")
        st = status_one(key, spec)
        st["ok"] = True
        st["reused"] = True
        print(f"{name} already listening on 127.0.0.1:{p}")
        return st

    if running:
        if not project:
            project = (open_paths_from_lsof(spec) or [None])[0]
        warn(f"Fermeture de {name} (sauvegarde ton projet si besoin)...")
        if not quit_app(name):
            warn(f"{name} ne se ferme pas, ferme-le a la main puis relance.")
            return {"app": key, "ok": False, "reason": "quit-failed"}

    token = ensure_token(spec, p)
    launch(spec, p, token, project)
    ok = wait_listen(p)
    if not ok:
        log = TMP / f"{spec['name'].lower()}-control.err.log"
        warn(f"{name} lance mais rien n'ecoute sur le port {p} apres 30 s (voir {log}).")
        return {"app": key, "ok": False, "reason": "not-listening", "port": p}
    if project and key in ("film", "effect"):
        current = inspect_path(key, spec)
        if not current:
            try:
                open_existing(key, spec, project)
            except SystemExit:
                pass
    print(f"{name} ecoute sur 127.0.0.1:{p}")
    st = status_one(key, spec)
    st["ok"] = True
    st["reused"] = False
    return st


def parse_params(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    raw = raw.strip()
    if not raw:
        return {}
    if raw.startswith("{"):
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise SystemExit("params JSON must be an object")
        return data
    params: dict[str, Any] = {}
    for part in shlex.split(raw):
        if "=" not in part:
            raise SystemExit(f"expected key=value or JSON object, got {part!r}")
        k, v = part.split("=", 1)
        try:
            params[k] = json.loads(v)
        except json.JSONDecodeError:
            params[k] = v
    return params


def keys_from_args(apps: list[str] | None) -> list[str]:
    if not apps:
        return list(APPS)
    out: list[str] = []
    for a in apps:
        k = ALIASES.get(a.lower())
        if k == "all":
            return list(APPS)
        if not k:
            raise SystemExit(f"Appli inconnue: {a} (connues: {', '.join(APPS)})")
        if k not in out:
            out.append(k)
    return out


def cmd_status(apps: list[str]) -> int:
    rows = [status_one(k, APPS[k]) for k in apps]
    json.dump(rows if len(rows) != 1 else rows[0], sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0 if all(r.get("installed") for r in rows) else 1


def cmd_ensure(apps: list[str], args: argparse.Namespace) -> int:
    started = 0
    results = []
    for k in apps:
        r = ensure_one(
            k,
            APPS[k],
            port=args.port if len(apps) == 1 else None,
            project=args.project,
            relaunch=args.relaunch,
            start_if_needed=bool(args.project) or args.start,
        )
        results.append(r)
        if r.get("ok"):
            started += 1
    if args.json:
        json.dump(results if len(results) != 1 else results[0], sys.stdout, indent=2)
        sys.stdout.write("\n")
    return 0 if started else 1


def cmd_exec(key: str, command: str, params: dict[str, Any]) -> int:
    spec = APPS[key]
    if not listening(read_port(spec)):
        raise SystemExit(
            f"{spec['name']} is not listening. Run: {sys.argv[0]} ensure {key} --project PATH --start"
        )
    if key == "film":
        out = film_exec(spec, command, params or None)
    elif key == "effect":
        out = effect_exec(spec, command, params or None)
    else:
        out = photo_exec(spec, command, params or None)
    json.dump(out, sys.stdout, indent=2, default=str)
    sys.stdout.write("\n")
    return 0


def cmd_open(key: str, path: str) -> int:
    spec = APPS[key]
    if not listening(read_port(spec)):
        raise SystemExit(f"{spec['name']} is not listening; run ensure first")
    out = open_existing(key, spec, str(Path(path).expanduser().resolve()))
    json.dump(out, sys.stdout, indent=2, default=str)
    sys.stdout.write("\n")
    return 0


def cmd_save(key: str) -> int:
    spec = APPS[key]
    out = save_existing(key, spec)
    json.dump(out, sys.stdout, indent=2, default=str)
    sys.stdout.write("\n")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="craft.py",
        description="Control FilmCraft, PhotoCraft, EffectCraft without opening a new project.",
    )
    sub = p.add_subparsers(dest="cmd")

    def add_app_args(sp: argparse.ArgumentParser, extra: bool = False) -> None:
        sp.add_argument(
            "apps",
            nargs="*",
            help="film, photo, effect (default: all that are relevant)",
        )
        if extra:
            sp.add_argument("--port", type=int, default=0)
            sp.add_argument("--project", help="Existing .fcproj / .pcraft / .ecproj to keep open")
            sp.add_argument("--relaunch", action="store_true", help="Quit and start even if already listening")
            sp.add_argument("--start", action="store_true", help="Launch if the app is not running")
            sp.add_argument("--json", action="store_true")

    st = sub.add_parser("status", help="Is each app installed, running, listening")
    add_app_args(st)

    en = sub.add_parser("ensure", help="Bring control up on the already-open project")
    add_app_args(en, extra=True)

    ex = sub.add_parser("exec", help="Run one live command in the open window")
    ex.add_argument("app")
    ex.add_argument("command")
    ex.add_argument("params", nargs="?", help='JSON object or key=value ...')

    op = sub.add_parser("open", help="Open an existing project in the live window")
    op.add_argument("app")
    op.add_argument("path")

    sv = sub.add_parser("save", help="Save the live project in place")
    sv.add_argument("app")

    p.add_argument("--port", type=int, default=0)
    p.add_argument("--project")
    p.add_argument("--relaunch", action="store_true")
    p.add_argument("--start", action="store_true")
    p.add_argument("--json", action="store_true")
    p.add_argument("legacy_apps", nargs="*", help=argparse.SUPPRESS)
    return p


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    args = parser.parse_args(argv)
    cmd = args.cmd
    if cmd is None:
        cmd = "ensure"
        args.apps = [a for a in (args.legacy_apps or []) if a.lower() in ALIASES]
    apps = keys_from_args(getattr(args, "apps", None))
    if cmd == "status":
        return cmd_status(apps)
    if cmd == "ensure":
        if args.port and len(apps) > 1:
            warn("-Port ignore: il ne sert que pour une seule appli.")
            args.port = 0
        return cmd_ensure(apps, args)
    if cmd == "exec":
        key = ALIASES.get(args.app.lower())
        if key not in APPS:
            raise SystemExit(f"Appli inconnue: {args.app}")
        return cmd_exec(key, args.command, parse_params(args.params))
    if cmd == "open":
        key = ALIASES.get(args.app.lower())
        if key not in APPS:
            raise SystemExit(f"Appli inconnue: {args.app}")
        return cmd_open(key, args.path)
    if cmd == "save":
        key = ALIASES.get(args.app.lower())
        if key not in APPS:
            raise SystemExit(f"Appli inconnue: {args.app}")
        return cmd_save(key)
    parser.print_help()
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except BrokenPipeError:
        sys.exit(0)
