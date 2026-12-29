"""Starts the program for one person: finds a free port, opens the browser.

    python -m vsm.launch [--no-browser] [--port N]
"""

from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import webbrowser
from pathlib import Path

import uvicorn

from vsm.api.app import create_app
from vsm.api.guard import Access
from vsm.persistence.store import DatabaseUnavailable, Store, data_dir, default_url

ROOT = Path(__file__).resolve().parents[3]
PORT = 8321


def listen(port: int) -> socket.socket:
    """This computer only, never the network. Takes any free port when the usual one is busy."""
    for candidate in (port, 0):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # Windows: nobody can take over our port
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            s.bind(("127.0.0.1", candidate))
            return s
        except OSError:
            s.close()
    raise SystemExit("No free port was found on this computer.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Value stream maps")
    parser.add_argument("--no-browser", action="store_true", help="print the address instead of opening it")
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args()
    web = Path(os.environ.get("VSM_WEB_DIR", ROOT / "frontend/dist"))
    if not (web / "index.html").is_file():
        raise SystemExit("The pages are not built yet. Run: cd frontend, npm ci, npm run build")
    store = Store(default_url())
    try:
        store.create_schema()
    except DatabaseUnavailable as exc:
        raise SystemExit(f"The file with your maps could not be opened: {exc}") from None
    access = Access()
    app = create_app(store, web_dir=web, access=access)
    s = listen(args.port)
    address = f"http://127.0.0.1:{s.getsockname()[1]}"
    private = f"{address}/#code={access.code}"
    print(f"\n  Value stream maps is running at {address}\n  Your maps are kept in {data_dir()}\n"
          "  Close this window to stop it.\n", flush=True)
    if args.no_browser:
        print(f"  Open this address once, within five minutes: {private}\n", flush=True)
    else:
        threading.Timer(1.0, webbrowser.open, [private]).start()
    uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False, server_header=False)).run(sockets=[s])


if __name__ == "__main__":
    sys.exit(main())
