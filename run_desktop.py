import os
import socket
import sys
import threading
import time
import webbrowser
import uvicorn

if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))

os.chdir(APP_DIR)


def _wait_and_open_browser(host: str = "127.0.0.1", port: int = 8081) -> None:
    if os.getenv("JURNAL_NO_BROWSER") == "1":
        return
    deadline = time.time() + 25.0
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=0.5):
                webbrowser.open(f"http://{host}:{port}")
                return
        except OSError:
            time.sleep(0.35)


if __name__ == "__main__":
    port = int(os.getenv("JURNAL_PORT", "8081") or "8081")
    print("========================================================")
    print(f"  JurnalKu Lokal - Penulisan Artikel Jurnal (Port {port})")
    print("========================================================")
    print(f"Folder Kerja : {APP_DIR}")
    print(f"Alamat Web   : http://127.0.0.1:{port}")
    print("Tutup jendela ini untuk menghentikan aplikasi.\n")

    threading.Thread(target=_wait_and_open_browser, args=("127.0.0.1", port), daemon=True).start()
    from backend.app.main import app

    uvicorn.run(app, host="127.0.0.1", port=port, log_level="info")
