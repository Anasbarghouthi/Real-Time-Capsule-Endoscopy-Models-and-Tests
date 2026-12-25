"""Start the local model server without a console and open its browser UI."""

from __future__ import annotations

import os
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
PID_FILE = PROJECT_ROOT / ".app.pid"
LOG_FILE = PROJECT_ROOT / "runs" / "app.log"
URL = "http://127.0.0.1:8765"


def server_is_running() -> bool:
    try:
        with urllib.request.urlopen(URL, timeout=1) as response:
            return response.status < 500
    except (OSError, urllib.error.URLError):
        return False


def open_when_ready() -> None:
    for _ in range(60):
        if server_is_running():
            webbrowser.open(URL)
            return
        time.sleep(0.5)


def main() -> None:
    os.chdir(PROJECT_ROOT)
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)

    if server_is_running():
        webbrowser.open(URL)
        return

    log = LOG_FILE.open("a", encoding="utf-8", buffering=1)
    sys.stdout = log
    sys.stderr = log
    print(f"\nStarting model application with PID {os.getpid()}")
    PID_FILE.write_text(str(os.getpid()), encoding="utf-8")

    try:
        threading.Thread(target=open_when_ready, daemon=True).start()
        sys.argv = ["model_web_app.py", "--device", "0"]
        from model_web_app import main as run_server

        run_server()
    finally:
        PID_FILE.unlink(missing_ok=True)
        log.close()


if __name__ == "__main__":
    main()
