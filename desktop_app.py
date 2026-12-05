import torchvision
import multiprocessing
import os
import socket
import sys
import threading
import time
from pathlib import Path

import uvicorn
import webview

from app import app


def _find_free_port(start_port: int = 8000) -> int:
    for port in range(start_port, start_port + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.2)
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return start_port


def _wait_for_server(port: int, timeout: float = 20.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.2)
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return True
        time.sleep(0.25)
    return False


def _run_server(port: int):
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    server.run()


def main():
    meipass = getattr(sys, "_MEIPASS", None)
    if getattr(sys, "frozen", False) and meipass:
        try:
            os.add_dll_directory(str(meipass))
        except Exception:
            pass

    port = _find_free_port(8000)
    server_thread = threading.Thread(target=_run_server, args=(port,), daemon=True)
    server_thread.start()

    _wait_for_server(port)
    url = f"http://127.0.0.1:{port}"
    webview.create_window("SCOUTSOWRD — מערכת סקאוטינג אוטונומית FRC", url=url, width=1360, height=840)
    webview.start(debug=False)



if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()