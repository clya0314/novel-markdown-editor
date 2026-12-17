#!/usr/bin/env python3
"""Local HTTP server for the Novel Markdown Editor."""

from __future__ import annotations

import hashlib
import json
import os
import re
import socket
import sys
import threading
import time
import webbrowser
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("NOVEL_EDITOR_DATA_DIR", str(APP_DIR))).expanduser().resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)
SETTINGS_PATH = DATA_DIR / "settings.json"
SNAPSHOTS_DIR = DATA_DIR / "snapshots"
INDEX_PATH = APP_DIR / "index.html"
# Empty would resolve to the process cwd ("/" inside the .app), so fall back to ~/Documents.
DEFAULT_NOVEL_DIR = str(Path.home() / "Documents")
DEFAULT_PORT = 8765
AUTO_SNAPSHOT_INTERVAL_SEC = 180
MAX_SNAPSHOTS_PER_FILE = 20

DEFAULT_SETTINGS = {
    "novel_dir": DEFAULT_NOVEL_DIR,
    "font_family": '"PingFang SC", -apple-system, BlinkMacSystemFont, sans-serif',
    "font_size": 18,
    "line_height": 1.85,
    "sidebar_width": 220,
    "last_file": "",
}

_SETTINGS_LOCK = threading.Lock()


def natural_sort_key(name: str) -> list[tuple[int, int | str]]:
    """Sort chapter filenames naturally (e.g. 第2章 before 第10章)."""
    parts = re.split(r"(\d+)", name)
    key: list[tuple[int, int | str]] = []
    for part in parts:
        if part.isdigit():
            key.append((0, int(part)))
        else:
            key.append((1, part.lower()))
    return key


def load_settings() -> dict:
    with _SETTINGS_LOCK:
        data = dict(DEFAULT_SETTINGS)
        if SETTINGS_PATH.exists():
            try:
                saved = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
                if isinstance(saved, dict):
                    data.update(saved)
            except (OSError, json.JSONDecodeError):
                pass
        return data


def save_settings(updates: dict) -> dict:
    with _SETTINGS_LOCK:
        current = dict(DEFAULT_SETTINGS)
        if SETTINGS_PATH.exists():
            try:
                saved = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
                if isinstance(saved, dict):
                    current.update(saved)
            except (OSError, json.JSONDecodeError):
                pass
        for k, v in updates.items():
            if k in DEFAULT_SETTINGS:
                current[k] = v
        tmp = SETTINGS_PATH.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, SETTINGS_PATH)
        return current


def resolve_novel_dir(dir_str: str | None) -> Path:
    raw = (dir_str or "").strip() or load_settings().get("novel_dir", DEFAULT_NOVEL_DIR)
    p = Path(raw).expanduser().resolve()
    if not p.is_dir():
        raise ValueError(f"文件夹不存在: {p}")
    return p


def resolve_md_file(dir_path: Path, filename: str) -> Path:
    if not filename or "/" in filename or "\\" in filename or filename in {".", ".."}:
        raise ValueError("非法文件名")
    if not filename.lower().endswith(".md"):
        raise ValueError("仅支持 .md 文件")
    target = (dir_path / filename).resolve()
    if target.parent != dir_path:
        raise ValueError("非法路径")
    return target


def list_md_files(dir_path: Path) -> list[dict]:
    items = []
    for entry in dir_path.iterdir():
        if entry.is_file() and entry.suffix.lower() == ".md" and not entry.name.startswith("."):
            items.append(entry)
    items.sort(key=lambda p: (0 if p.name.startswith("第") else 1, natural_sort_key(p.name)))
    result = []
    for entry in items:
        stat = entry.stat()
        result.append(
            {
                "name": entry.name,
                "size": stat.st_size,
                "mtime": stat.st_mtime,
            }
        )
    return result


def text_hash(content: str) -> str:
    return hashlib.sha1(content.encode("utf-8")).hexdigest()


def atomic_write_text(target: Path, content: str) -> None:
    tmp = target.parent / f".{target.name}.tmp.{os.getpid()}"
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, target)


def _snapshot_bucket(dir_path: Path, filename: str) -> Path:
    dir_key = hashlib.sha1(str(dir_path).encode("utf-8")).hexdigest()[:12]
    file_key = hashlib.sha1(filename.encode("utf-8")).hexdigest()[:12]
    bucket = SNAPSHOTS_DIR / dir_key / file_key
    bucket.mkdir(parents=True, exist_ok=True)
    return bucket


def _list_snapshot_files(bucket: Path) -> list[Path]:
    files = [p for p in bucket.iterdir() if p.is_file() and p.suffix == ".json"]
    files.sort(key=lambda p: p.name, reverse=True)
    return files


def maybe_create_snapshot(
    dir_path: Path,
    filename: str,
    content: str,
    label: str = "自动快照",
    force: bool = False,
    min_interval: int = AUTO_SNAPSHOT_INTERVAL_SEC,
) -> dict | None:
    """Save a lightweight JSON text snapshot only when content actually changed."""
    bucket = _snapshot_bucket(dir_path, filename)
    existing = _list_snapshot_files(bucket)
    content_hash = hashlib.sha1(content.encode("utf-8")).hexdigest()

    if existing:
        try:
            latest = json.loads(existing[0].read_text(encoding="utf-8"))
            if latest.get("hash") == content_hash:
                return None
            if not force and (time.time() - float(latest.get("ts", 0))) < min_interval:
                return None
        except (OSError, json.JSONDecodeError, ValueError):
            pass

    now = time.time()
    snap_id = f"{int(now * 1000)}"
    record = {
        "id": snap_id,
        "ts": now,
        "time": datetime.fromtimestamp(now).strftime("%m-%d %H:%M:%S"),
        "label": label,
        "chars": len(re.sub(r"\s+", "", content)),
        "hash": content_hash,
        "content": content,
    }
    snap_path = bucket / f"{snap_id}.json"
    atomic_write_text(snap_path, json.dumps(record, ensure_ascii=False))

    # Prune oldest snapshots beyond cap.
    all_snaps = _list_snapshot_files(bucket)
    for old_path in all_snaps[MAX_SNAPSHOTS_PER_FILE:]:
        try:
            old_path.unlink()
        except OSError:
            pass

    return {k: v for k, v in record.items() if k != "content"}


def list_snapshots(dir_path: Path, filename: str) -> list[dict]:
    bucket = _snapshot_bucket(dir_path, filename)
    out = []
    for p in _list_snapshot_files(bucket):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            out.append(
                {
                    "id": data.get("id", p.stem),
                    "time": data.get("time", ""),
                    "label": data.get("label", "快照"),
                    "chars": data.get("chars", 0),
                }
            )
        except (OSError, json.JSONDecodeError):
            continue
    return out


def read_snapshot(dir_path: Path, filename: str, snap_id: str) -> dict:
    if not snap_id or not snap_id.isdigit():
        raise ValueError("非法快照 ID")
    bucket = _snapshot_bucket(dir_path, filename)
    snap_path = bucket / f"{snap_id}.json"
    if not snap_path.is_file():
        raise ValueError("快照不存在")
    return json.loads(snap_path.read_text(encoding="utf-8"))


def clean_markdown_text(text: str, blank_mode: str, trim_trailing: bool) -> str:
    """Normalize line endings, optionally trim trailing spaces and collapse blank lines."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    if trim_trailing:
        lines = [line.rstrip(" \t\u3000") if line.strip() else "" for line in lines]
    result = "\n".join(lines)
    if blank_mode == "single":
        result = re.sub(r"\n{3,}", "\n\n", result)
    elif blank_mode == "none":
        lines_no_blank = [line for line in lines if line != ""]
        result = "\n".join(lines_no_blank)
    return result


def replace_text(text: str, find_str: str, replace_str: str, use_regex: bool, case_sensitive: bool) -> tuple[str, int]:
    if not find_str:
        return text, 0
    flags = 0 if case_sensitive else re.IGNORECASE
    if use_regex:
        pattern = re.compile(find_str, flags | re.MULTILINE)
        return pattern.subn(replace_str, text)
    if case_sensitive:
        count = text.count(find_str)
        return (text.replace(find_str, replace_str) if count else text), count
    pattern = re.compile(re.escape(find_str), flags)
    return pattern.subn(lambda _m: replace_str, text)


class EditorHandler(BaseHTTPRequestHandler):
    server_version = "NovelMarkdownEditor/1.0"

    def log_message(self, fmt: str, *args) -> None:
        # Keep terminal clean unless debugging.
        pass

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("JSON body must be an object")
        return data

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        try:
            if parsed.path == "/":
                html = INDEX_PATH.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(html)
                return

            if parsed.path == "/api/settings":
                self._send_json(HTTPStatus.OK, {"ok": True, "settings": load_settings()})
                return

            if parsed.path == "/api/files":
                dir_path = resolve_novel_dir(qs.get("dir", [None])[0])
                files = list_md_files(dir_path)
                self._send_json(HTTPStatus.OK, {"ok": True, "dir": str(dir_path), "files": files})
                return

            if parsed.path == "/api/file":
                dir_path = resolve_novel_dir(qs.get("dir", [None])[0])
                name = qs.get("name", [""])[0]
                known_hash = qs.get("known_hash", [""])[0]
                file_path = resolve_md_file(dir_path, name)
                if not file_path.is_file():
                    self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": f"文件不存在: {name}"})
                    return
                content = file_path.read_text(encoding="utf-8")
                file_hash = text_hash(content)
                stat = file_path.stat()
                if known_hash and known_hash == file_hash:
                    self._send_json(
                        HTTPStatus.OK,
                        {"ok": True, "name": file_path.name, "changed": False, "mtime": stat.st_mtime, "hash": file_hash},
                    )
                    return
                if not list_snapshots(dir_path, file_path.name):
                    maybe_create_snapshot(dir_path, file_path.name, content, label="初始基线", force=True)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "name": file_path.name,
                        "changed": True,
                        "content": content,
                        "mtime": stat.st_mtime,
                        "hash": file_hash,
                    },
                )
                return

            if parsed.path == "/api/snapshots":
                dir_path = resolve_novel_dir(qs.get("dir", [None])[0])
                name = qs.get("name", [""])[0]
                file_path = resolve_md_file(dir_path, name)
                self._send_json(
                    HTTPStatus.OK,
                    {"ok": True, "name": file_path.name, "snapshots": list_snapshots(dir_path, file_path.name)},
                )
                return

            if parsed.path == "/api/snapshot":
                dir_path = resolve_novel_dir(qs.get("dir", [None])[0])
                name = qs.get("name", [""])[0]
                snap_id = qs.get("id", [""])[0]
                file_path = resolve_md_file(dir_path, name)
                record = read_snapshot(dir_path, file_path.name, snap_id)
                self._send_json(HTTPStatus.OK, {"ok": True, "snapshot": record})
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Not found"})
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        try:
            body = self._read_json_body()

            if parsed.path == "/api/settings":
                updated = save_settings(body)
                self._send_json(HTTPStatus.OK, {"ok": True, "settings": updated})
                return

            if parsed.path == "/api/file":
                dir_path = resolve_novel_dir(body.get("dir"))
                name = str(body.get("name", ""))
                content = body.get("content")
                base_hash = str(body.get("baseHash") or "")
                force = bool(body.get("force", False))
                if not isinstance(content, str):
                    raise ValueError("content 必须是字符串")
                file_path = resolve_md_file(dir_path, name)
                if not file_path.exists():
                    raise ValueError(f"文件不存在: {name}")
                disk_content = file_path.read_text(encoding="utf-8")
                disk_hash = text_hash(disk_content)
                new_hash = text_hash(content)
                if base_hash and disk_hash != base_hash:
                    if new_hash == disk_hash:
                        stat = file_path.stat()
                        self._send_json(
                            HTTPStatus.OK,
                            {"ok": True, "name": file_path.name, "mtime": stat.st_mtime, "hash": disk_hash},
                        )
                        return
                    if not force:
                        # Snapshot both sides so neither AI edits nor local drafts can be lost.
                        maybe_create_snapshot(dir_path, file_path.name, disk_content, label="外部修改备份", force=True)
                        maybe_create_snapshot(dir_path, file_path.name, content, label="冲突本地草稿", force=True)
                        stat = file_path.stat()
                        self._send_json(
                            HTTPStatus.CONFLICT,
                            {
                                "ok": False,
                                "conflict": True,
                                "error": "文件已被外部修改，已暂停保存以防覆盖",
                                "diskContent": disk_content,
                                "diskHash": disk_hash,
                                "mtime": stat.st_mtime,
                            },
                        )
                        return
                    maybe_create_snapshot(dir_path, file_path.name, disk_content, label="覆盖外部前备份", force=True)
                atomic_write_text(file_path, content)
                maybe_create_snapshot(dir_path, file_path.name, content, label="自动快照")
                stat = file_path.stat()
                self._send_json(
                    HTTPStatus.OK,
                    {"ok": True, "name": file_path.name, "mtime": stat.st_mtime, "hash": new_hash},
                )
                return

            if parsed.path == "/api/snapshot":
                dir_path = resolve_novel_dir(body.get("dir"))
                name = str(body.get("name", ""))
                file_path = resolve_md_file(dir_path, name)
                if not file_path.is_file():
                    raise ValueError(f"文件不存在: {name}")
                content = body.get("content")
                if not isinstance(content, str):
                    content = file_path.read_text(encoding="utf-8")
                snap = maybe_create_snapshot(dir_path, file_path.name, content, label="手动快照", force=True)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "created": snap is not None,
                        "snapshots": list_snapshots(dir_path, file_path.name),
                    },
                )
                return

            if parsed.path == "/api/snapshot/restore":
                dir_path = resolve_novel_dir(body.get("dir"))
                name = str(body.get("name", ""))
                snap_id = str(body.get("id", ""))
                file_path = resolve_md_file(dir_path, name)
                if not file_path.is_file():
                    raise ValueError(f"文件不存在: {name}")
                record = read_snapshot(dir_path, file_path.name, snap_id)
                current = file_path.read_text(encoding="utf-8")
                maybe_create_snapshot(dir_path, file_path.name, current, label="回退前备份", force=True)
                restored = str(record["content"])
                atomic_write_text(file_path, restored)
                stat = file_path.stat()
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "name": file_path.name,
                        "content": restored,
                        "mtime": stat.st_mtime,
                        "hash": text_hash(restored),
                        "snapshots": list_snapshots(dir_path, file_path.name),
                    },
                )
                return

            if parsed.path == "/api/bulk-clean":
                dir_path = resolve_novel_dir(body.get("dir"))
                scope = body.get("scope", "all")
                current_name = str(body.get("name", ""))
                blank_mode = str(body.get("blankMode", "single"))
                trim_trailing = bool(body.get("trimTrailing", True))
                dry_run = bool(body.get("dryRun", True))

                if scope == "current":
                    targets = [resolve_md_file(dir_path, current_name)]
                else:
                    targets = [
                        dir_path / item["name"]
                        for item in list_md_files(dir_path)
                        if item["name"].lower() != "agents.md"
                    ]

                changed_files = []
                for path in targets:
                    if not path.is_file():
                        continue
                    old = path.read_text(encoding="utf-8")
                    new = clean_markdown_text(old, blank_mode=blank_mode, trim_trailing=trim_trailing)
                    if new != old:
                        changed_files.append(
                            {
                                "name": path.name,
                                "oldLines": len(old.splitlines()),
                                "newLines": len(new.splitlines()),
                            }
                        )
                        if not dry_run:
                            maybe_create_snapshot(dir_path, path.name, old, label="去空行前", force=True)
                            atomic_write_text(path, new)

                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "dryRun": dry_run,
                        "scanned": len(targets),
                        "changedCount": len(changed_files),
                        "changedFiles": changed_files,
                    },
                )
                return

            if parsed.path == "/api/bulk-replace":
                dir_path = resolve_novel_dir(body.get("dir"))
                scope = body.get("scope", "all")
                current_name = str(body.get("name", ""))
                find_str = str(body.get("find", ""))
                replace_str = str(body.get("replace", ""))
                use_regex = bool(body.get("useRegex", False))
                case_sensitive = bool(body.get("caseSensitive", True))
                dry_run = bool(body.get("dryRun", True))

                if not find_str:
                    raise ValueError("查找内容不能为空")

                if scope == "current":
                    targets = [resolve_md_file(dir_path, current_name)]
                else:
                    targets = [
                        dir_path / item["name"]
                        for item in list_md_files(dir_path)
                        if item["name"].lower() != "agents.md"
                    ]

                changed_files = []
                total_matches = 0
                for path in targets:
                    if not path.is_file():
                        continue
                    old = path.read_text(encoding="utf-8")
                    new, count = replace_text(old, find_str, replace_str, use_regex, case_sensitive)
                    if count > 0:
                        total_matches += count
                        changed_files.append({"name": path.name, "matches": count})
                        if not dry_run:
                            maybe_create_snapshot(dir_path, path.name, old, label="批量替换前", force=True)
                            atomic_write_text(path, new)

                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "dryRun": dry_run,
                        "scanned": len(targets),
                        "totalMatches": total_matches,
                        "changedFiles": changed_files,
                    },
                )
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Not found"})
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})


def pick_port(preferred: int) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex(("127.0.0.1", preferred)) != 0:
            return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def main() -> None:
    port = int(os.environ.get("PORT", DEFAULT_PORT))
    port = pick_port(port)
    server = ThreadingHTTPServer(("127.0.0.1", port), EditorHandler)
    actual_port = server.server_address[1]
    url = f"http://127.0.0.1:{actual_port}/"
    print(f"Novel Markdown Editor running at {url}", flush=True)
    if "--no-open" not in sys.argv:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.", flush=True)
        server.shutdown()


if __name__ == "__main__":
    main()
