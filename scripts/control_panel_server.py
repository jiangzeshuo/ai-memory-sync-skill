#!/usr/bin/env python3
"""Local HTTP control panel for EverOS, Antigravity snapshot sync, GitHub sync, and optional custom local apps."""

from __future__ import annotations

import json
import os
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOST = "127.0.0.1"
PORT = int(os.environ.get("PANEL_PORT", "8765"))
EVEROS_PORT = int(os.environ.get("EVEROS_PORT", "8000"))
EVEROS_URL = f"http://127.0.0.1:{EVEROS_PORT}"

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
EVEROS_DATA = Path(os.environ.get("EVEROS_ROOT", str(REPO_ROOT / "everos_data")))
SNAPSHOTS_ROOT = REPO_ROOT / "gemini_sync" / "snapshots"
PANEL_HTML = SCRIPTS_DIR / "panel.html"
CUSTOM_APPS_CONFIG = SCRIPTS_DIR / "custom_apps.json"

# Clean IPv6 bracket entries from NO_PROXY that break httpx on Windows
CLEAN_NO_PROXY = "localhost,127.0.0.1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16"
os.environ["NO_PROXY"] = CLEAN_NO_PROXY
os.environ["no_proxy"] = CLEAN_NO_PROXY

STATE_LOCK = threading.Lock()
TASK_STATE: dict = {
    "running": False,
    "name": "",
    "last_status": "idle",
    "everos_starting": False,
    "app_starting": {},
    "logs": [],
}
MAX_LOGS = 120
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def log_line(msg: str) -> None:
    ts = datetime.now().strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    with STATE_LOCK:
        TASK_STATE["logs"].append(line)
        if len(TASK_STATE["logs"]) > MAX_LOGS:
            TASK_STATE["logs"] = TASK_STATE["logs"][-MAX_LOGS:]


def load_custom_apps() -> list[dict]:
    if not CUSTOM_APPS_CONFIG.exists():
        return []
    try:
        data = json.loads(CUSTOM_APPS_CONFIG.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def get_listening_pid(port: int) -> int | None:
    try:
        res = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-Command",
                f"(Get-NetTCPConnection -LocalPort {port} -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty OwningProcess)",
            ],
            capture_output=True,
            text=True,
            timeout=3,
            creationflags=CREATE_NO_WINDOW,
        )
        out = res.stdout.strip()
        return int(out) if out.isdigit() else None
    except Exception:
        return None


def get_custom_apps_status() -> list[dict]:
    out: list[dict] = []
    for app in load_custom_apps():
        app_id = str(app.get("id", ""))
        port = int(app.get("port", 0))
        url = f"http://127.0.0.1:{port}" if port else ""
        state = "stopped"
        pid = None
        if port:
            try:
                req = urllib.request.Request(f"{url}/", method="GET")
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with opener.open(req, timeout=1.2) as _:
                    state = "running"
                pid = get_listening_pid(port)
                with STATE_LOCK:
                    TASK_STATE["app_starting"].pop(app_id, None)
            except Exception:
                with STATE_LOCK:
                    if TASK_STATE["app_starting"].get(app_id):
                        state = "starting"
        out.append({
            "id": app_id,
            "name": app.get("name", app_id),
            "port": port,
            "url": url,
            "cwd": app.get("cwd", ""),
            "state": state,
            "pid": pid,
        })
    return out


def get_everos_status() -> dict:
    md_count = sum(1 for _ in EVEROS_DATA.rglob("*.md")) if EVEROS_DATA.exists() else 0
    try:
        req = urllib.request.Request(f"{EVEROS_URL}/health", method="GET")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=1.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        with STATE_LOCK:
            TASK_STATE["everos_starting"] = False
        return {
            "state": "running",
            "pid": data.get("pid"),
            "version": data.get("version"),
            "md_files": md_count,
            "url": EVEROS_URL,
            "embed": bool(data.get("capabilities", {}).get("embed")),
            "rerank": bool(data.get("capabilities", {}).get("rerank")),
        }
    except Exception:
        with STATE_LOCK:
            starting = bool(TASK_STATE["everos_starting"])
        return {
            "state": "starting" if starting else "stopped",
            "pid": None,
            "version": None,
            "md_files": md_count,
            "url": EVEROS_URL,
            "embed": False,
            "rerank": False,
        }


def get_snapshots_summary() -> list[dict]:
    items: list[dict] = []
    if not SNAPSHOTS_ROOT.exists():
        return items
    for hdir in sorted((d for d in SNAPSHOTS_ROOT.iterdir() if d.is_dir()), key=lambda p: p.name.lower()):
        manifest_path = hdir / "snapshot_manifest.json"
        db_path = hdir / "conversation_summaries.db"
        info: dict = {
            "host": hdir.name,
            "conversation_count": None,
            "synced_at": "",
        }
        if manifest_path.exists():
            try:
                m = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
                info["conversation_count"] = m.get("conversation_count")
                info["synced_at"] = m.get("synced_at", "")
            except Exception:
                pass
        if info["conversation_count"] is None and db_path.exists():
            try:
                conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=3)
                info["conversation_count"] = conn.execute("SELECT count(*) FROM conversation_summaries").fetchone()[0]
                conn.close()
            except Exception:
                pass
        items.append(info)
    return items


def run_git(args: list[str]) -> str:
    res = subprocess.run(
        ["git", "-C", str(REPO_ROOT)] + args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=5,
        creationflags=CREATE_NO_WINDOW,
    )
    return res.stdout.strip() if res.returncode == 0 else ""


def get_git_status() -> dict:
    return {
        "branch": run_git(["rev-parse", "--abbrev-ref", "HEAD"]) or "main",
        "last_commit": run_git(["log", "-1", "--pretty=format:%h %s (%ci)"]),
        "dirty_count": len([ln for ln in run_git(["status", "--porcelain"]).splitlines() if ln.strip()]),
    }


def stop_port_process(port: int) -> None:
    subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-Command",
            f"Get-NetTCPConnection -LocalPort {port} -State Listen -ErrorAction SilentlyContinue | ForEach-Object {{ Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }}",
        ],
        capture_output=True,
        text=True,
        creationflags=CREATE_NO_WINDOW,
    )


def worker_everos_start(restart: bool = False) -> None:
    label = "重启 EverOS" if restart else "启动 EverOS"
    try:
        with STATE_LOCK:
            TASK_STATE["running"] = True
            TASK_STATE["name"] = label
            TASK_STATE["last_status"] = "running"
            TASK_STATE["everos_starting"] = True

        if restart:
            log_line("正在停止旧的 EverOS 进程...")
            subprocess.run(
                ["powershell.exe", "-NoProfile", "-Command", "Get-Process everos -ErrorAction SilentlyContinue | Stop-Process -Force"],
                capture_output=True,
                creationflags=CREATE_NO_WINDOW,
            )
            time.sleep(1.2)

        cur = get_everos_status()
        if cur["state"] == "running":
            log_line(f"EverOS 已在运行 (PID: {cur['pid']})")
            with STATE_LOCK:
                TASK_STATE["last_status"] = "ok"
            return

        log_line(f"正在拉起 EverOS 服务 ({EVEROS_URL})...")
        env = os.environ.copy()
        env["NO_PROXY"] = CLEAN_NO_PROXY
        env["no_proxy"] = CLEAN_NO_PROXY
        subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-WindowStyle", "Hidden", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPTS_DIR / "start_everos.ps1")],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
        )

        for _ in range(30):
            time.sleep(0.5)
            st = get_everos_status()
            if st["state"] == "running":
                log_line(f"[OK] EverOS 启动完成 (PID: {st['pid']}, 版本: {st['version']}, embed={st['embed']}, rerank={st['rerank']})")
                with STATE_LOCK:
                    TASK_STATE["last_status"] = "ok"
                return

        log_line("[WARN] 等待超时，EverOS 仍在初始化或启动失败。")
        with STATE_LOCK:
            TASK_STATE["last_status"] = "error"
    except Exception as exc:
        log_line(f"[ERROR] {label} 失败: {exc}")
        with STATE_LOCK:
            TASK_STATE["last_status"] = "error"
    finally:
        with STATE_LOCK:
            TASK_STATE["everos_starting"] = False
            TASK_STATE["running"] = False
            TASK_STATE["name"] = ""


def worker_everos_stop() -> None:
    try:
        with STATE_LOCK:
            TASK_STATE["running"] = True
            TASK_STATE["name"] = "停止 EverOS"
            TASK_STATE["last_status"] = "running"
        log_line("正在停止 EverOS 服务...")
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", "Get-Process everos -ErrorAction SilentlyContinue | Stop-Process -Force"],
            capture_output=True,
            creationflags=CREATE_NO_WINDOW,
        )
        time.sleep(0.8)
        log_line("[OK] EverOS 已停止。")
        with STATE_LOCK:
            TASK_STATE["last_status"] = "ok"
    except Exception as exc:
        log_line(f"[ERROR] 停止 EverOS 失败: {exc}")
        with STATE_LOCK:
            TASK_STATE["last_status"] = "error"
    finally:
        with STATE_LOCK:
            TASK_STATE["everos_starting"] = False
            TASK_STATE["running"] = False
            TASK_STATE["name"] = ""


def worker_custom_app(app_id: str, op: str) -> None:
    apps = {str(a.get("id", "")): a for a in load_custom_apps()}
    app = apps.get(app_id)
    if not app:
        log_line(f"[ERROR] 未找到自定义服务: {app_id}")
        return
    name = app.get("name", app_id)
    port = int(app.get("port", 0))
    cmd = app.get("command", [])
    cwd = app.get("cwd") or str(REPO_ROOT)

    try:
        with STATE_LOCK:
            TASK_STATE["running"] = True
            TASK_STATE["name"] = f"{op} {name}"
            TASK_STATE["last_status"] = "running"
            if op in ("start", "restart"):
                TASK_STATE["app_starting"][app_id] = True

        if op in ("stop", "restart") and port:
            log_line(f"正在停止 {name} (端口 {port})...")
            stop_port_process(port)
            time.sleep(0.8)

        if op == "stop":
            log_line(f"[OK] {name} 已停止。")
            with STATE_LOCK:
                TASK_STATE["last_status"] = "ok"
            return

        if not cmd:
            log_line(f"[ERROR] {name} 缺少启动命令。")
            with STATE_LOCK:
                TASK_STATE["last_status"] = "error"
            return

        env = os.environ.copy()
        env["NO_PROXY"] = CLEAN_NO_PROXY
        env["no_proxy"] = CLEAN_NO_PROXY
        if port:
            env["PORT"] = str(port)
        for k, v in (app.get("env") or {}).items():
            env[str(k)] = str(v)

        log_line(f"正在启动 {name} (http://127.0.0.1:{port})...")
        resolved_cmd = [sys.executable if c == "{python}" else str(c) for c in cmd]
        subprocess.Popen(
            resolved_cmd,
            cwd=cwd,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
        )

        for _ in range(20):
            time.sleep(0.5)
            try:
                req = urllib.request.Request(f"http://127.0.0.1:{port}/", method="GET")
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with opener.open(req, timeout=1.2) as _:
                    log_line(f"[OK] {name} 已就绪 (http://127.0.0.1:{port}/)")
                    with STATE_LOCK:
                        TASK_STATE["last_status"] = "ok"
                    return
            except Exception:
                pass
        log_line(f"[WARN] {name} 等待响应超时。")
        with STATE_LOCK:
            TASK_STATE["last_status"] = "error"
    except Exception as exc:
        log_line(f"[ERROR] {name} 操作失败: {exc}")
        with STATE_LOCK:
            TASK_STATE["last_status"] = "error"
    finally:
        with STATE_LOCK:
            TASK_STATE["app_starting"].pop(app_id, None)
            TASK_STATE["running"] = False
            TASK_STATE["name"] = ""


def worker_ps_script(name: str, script_path: Path, extra_args: list[str]) -> None:
    try:
        with STATE_LOCK:
            TASK_STATE["running"] = True
            TASK_STATE["name"] = name
            TASK_STATE["last_status"] = "running"
        log_line(f"开始执行：{name} ...")
        env = os.environ.copy()
        env["NO_PROXY"] = CLEAN_NO_PROXY
        env["no_proxy"] = CLEAN_NO_PROXY

        proc = subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path)] + extra_args,
            cwd=str(REPO_ROOT),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=CREATE_NO_WINDOW,
        )
        assert proc.stdout is not None
        for raw_line in proc.stdout:
            line = raw_line.strip()
            if line:
                log_line(line)
        rc = proc.wait()
        with STATE_LOCK:
            TASK_STATE["last_status"] = "ok" if rc == 0 else "error"
        log_line(f"[OK] {name} 完成。" if rc == 0 else f"[ERROR] {name} 退出码: {rc}")
    except Exception as exc:
        log_line(f"[ERROR] {name} 异常: {exc}")
        with STATE_LOCK:
            TASK_STATE["last_status"] = "error"
    finally:
        with STATE_LOCK:
            TASK_STATE["running"] = False
            TASK_STATE["name"] = ""


def query_snapshots_api(host_filter: str, days: int, keyword: str, limit: int = 20) -> list[dict]:
    results: list[dict] = []
    if not SNAPSHOTS_ROOT.exists():
        return results
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    dirs = sorted((d for d in SNAPSHOTS_ROOT.iterdir() if d.is_dir()), key=lambda p: p.name.lower())
    if host_filter:
        dirs = [d for d in dirs if d.name.lower() == host_filter.lower()]

    for hdir in dirs:
        db = hdir / "conversation_summaries.db"
        if not db.exists():
            continue
        conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=5)
        try:
            if keyword:
                sql = """
                    SELECT s.last_modified_time, substr(s.conversation_id, 1, 8), s.title, s.step_count,
                           substr(replace(replace(f.user_body, char(10), ' '), char(13), ' '), 1, 140)
                    FROM conversations_fts f
                    JOIN conversation_summaries s ON s.conversation_id = f.conversation_id
                    WHERE conversations_fts MATCH ? AND s.last_modified_time >= ?
                    GROUP BY s.conversation_id
                    ORDER BY s.last_modified_time DESC
                    LIMIT ?
                """
                rows = conn.execute(sql, (keyword, cutoff, limit)).fetchall()
            else:
                sql = """
                    SELECT last_modified_time, substr(conversation_id, 1, 8), title, step_count,
                           substr(replace(replace(preview, char(10), ' '), char(13), ' '), 1, 140)
                    FROM conversation_summaries
                    WHERE last_modified_time >= ?
                    ORDER BY last_modified_time DESC
                    LIMIT ?
                """
                rows = conn.execute(sql, (cutoff, limit)).fetchall()
            for mtime, cid, title, steps, preview in rows:
                results.append({
                    "host": hdir.name,
                    "time": str(mtime)[:19].replace("T", " "),
                    "id": cid,
                    "title": (title or "").strip() or "(untitled)",
                    "steps": steps,
                    "preview": (preview or "").strip(),
                })
        except Exception as exc:
            results.append({"host": hdir.name, "time": "", "id": "ERR", "title": "查询失败", "steps": 0, "preview": str(exc)})
        finally:
            conn.close()
    return results


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        return

    def send_json(self, code: int, payload: dict | list) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path in ("/", "/panel.html"):
            if not PANEL_HTML.exists():
                self.send_error(404, "panel.html not found")
                return
            body = PANEL_HTML.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if parsed.path == "/api/status":
            with STATE_LOCK:
                task_copy = {
                    "running": TASK_STATE["running"],
                    "name": TASK_STATE["name"],
                    "last_status": TASK_STATE["last_status"],
                    "logs": list(TASK_STATE["logs"]),
                }
            payload = {
                "hostname": socket.gethostname(),
                "server_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "everos": get_everos_status(),
                "snapshots": get_snapshots_summary(),
                "git": get_git_status(),
                "custom_apps": get_custom_apps_status(),
                "task": task_copy,
            }
            self.send_json(200, payload)
            return

        if parsed.path == "/api/snapshots":
            qs = urllib.parse.parse_qs(parsed.query)
            host_filter = (qs.get("host", [""])[0] or "").strip()
            keyword = (qs.get("keyword", [""])[0] or "").strip()
            try:
                days = max(1, min(365, int(qs.get("days", ["3"])[0])))
            except Exception:
                days = 3
            self.send_json(200, {"items": query_snapshots_api(host_filter, days, keyword)})
            return

        self.send_error(404, "Not Found")

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        length = int(self.headers.get("Content-Length", "0") or "0")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            body = {}

        if parsed.path == "/api/logs/clear":
            with STATE_LOCK:
                TASK_STATE["logs"] = []
            self.send_json(200, {"ok": True})
            return

        if parsed.path != "/api/action":
            self.send_error(404, "Not Found")
            return

        action = body.get("action", "")
        with STATE_LOCK:
            if TASK_STATE["running"]:
                self.send_json(409, {"ok": False, "error": f"当前正在执行：{TASK_STATE['name']}，请稍候。"})
                return

        if action == "everos_start":
            threading.Thread(target=worker_everos_start, args=(False,), daemon=True).start()
        elif action == "everos_restart":
            threading.Thread(target=worker_everos_start, args=(True,), daemon=True).start()
        elif action == "everos_stop":
            threading.Thread(target=worker_everos_stop, daemon=True).start()
        elif action == "sync_all":
            threading.Thread(
                target=worker_ps_script,
                args=("同步 Antigravity（配置双向合并 + 本机热快照）", SCRIPTS_DIR / "sync_antigravity.ps1", ["-Mode", "sync", "-Scope", "all"]),
                daemon=True,
            ).start()
        elif action == "sync_config":
            threading.Thread(
                target=worker_ps_script,
                args=("仅同步 Config（Skills / Plugins / 通用 MCP）", SCRIPTS_DIR / "sync_antigravity.ps1", ["-Mode", "sync", "-Scope", "config"]),
                daemon=True,
            ).start()
        elif action == "git_sync":
            threading.Thread(
                target=worker_ps_script,
                args=("同步推送到 GitHub", SCRIPTS_DIR / "sync_github.ps1", []),
                daemon=True,
            ).start()
        elif action == "app_op":
            app_id = str(body.get("app_id", ""))
            op = str(body.get("op", "start"))
            threading.Thread(target=worker_custom_app, args=(app_id, op), daemon=True).start()
        else:
            self.send_json(400, {"ok": False, "error": f"未知操作: {action}"})
            return

        self.send_json(200, {"ok": True, "started": action})


def main() -> None:
    log_line(f"AI 同步控制台服务已启动：http://{HOST}:{PORT}/")
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
