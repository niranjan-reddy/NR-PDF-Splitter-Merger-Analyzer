import ctypes
import os
import socket
import sys
import threading
import time
import traceback
import webbrowser

from waitress import serve

project_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_dir not in sys.path:
    sys.path.insert(0, project_dir)

from app import create_app


def available_loopback_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def main():
    if os.name == "nt":
        console_window = ctypes.windll.kernel32.GetConsoleWindow()
        if console_window:
            ctypes.windll.user32.ShowWindow(console_window, 0)

    local_app_data= os.environ.get("LOCALAPPDATA")
    if not local_app_data:
        local_app_data = os.path.join(os.path.expanduser("~"), "AppData", "Local")

    data_dir = os.path.join(local_app_data, "NR PDF Workshop")
    os.makedirs(os.path.join(data_dir, "outputs"), exist_ok=True)
    os.environ.setdefault("PDF_OUTPUT_DIR", os.path.join(data_dir, "outputs"))
    os.environ["PDF_DESKTOP_MODE"] = "1"

    port = available_loopback_port()
    url = f"http://127.0.0.1:{port}"
    def open_browser():
        for _ in range(100):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                    break
            except OSError:
                time.sleep(0.05)
        webbrowser.open(url, new=1, autoraise=True)

    browser_thread = threading.Thread(target=open_browser, daemon=True)
    browser_thread.start()

    serve(create_app(), host="127.0.0.1", port=port, threads=4)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        local_app_data = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
        log_path = os.path.join(local_app_data, "NR PDF Workshop", "launcher.log")
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        with open(log_path, "w", encoding="utf-8") as log:
            log.write(traceback.format_exc())
        raise
