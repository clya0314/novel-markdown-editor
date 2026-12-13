#!/usr/bin/env python3
"""Windows standalone launcher for Novel Markdown Editor (pywebview + local server)."""

from __future__ import annotations

import os
import sys
import threading
import urllib.parse
from pathlib import Path

import webview

if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
    BUNDLE_DIR = Path(sys._MEIPASS)
else:
    BUNDLE_DIR = Path(__file__).resolve().parent

sys.path.insert(0, str(BUNDLE_DIR))

app_data = Path(os.environ.get("APPDATA", str(Path.home()))) / "NovelMarkdownEditor"
app_data.mkdir(parents=True, exist_ok=True)
os.environ["NOVEL_EDITOR_DATA_DIR"] = str(app_data)

import server as editor_server  # noqa: E402


def main() -> None:
    if len(sys.argv) > 1 and os.path.isfile(sys.argv[1]):
        target = Path(sys.argv[1]).resolve()
        editor_server.save_settings({"novel_dir": str(target.parent), "last_file": target.name})

    httpd = editor_server.ThreadingHTTPServer(("127.0.0.1", 0), editor_server.EditorHandler)
    port = httpd.server_address[1]
    url = f"http://127.0.0.1:{port}/"

    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()

    window = webview.create_window("松页 · 极简 Markdown 编辑器", url, width=1180, height=800)
    try:
        webview.start()
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    main()
