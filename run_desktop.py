import os
import socket
import sys
import threading
import time
import traceback
import webbrowser
import uvicorn

if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))

os.chdir(APP_DIR)

# Saat console=False pada PyInstaller, sys.stdout/sys.stderr bernilai None.
# Arahkan ke os.devnull agar logging Uvicorn tidak gagal (isatty error).
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")


def _find_available_port(preferred: int = 8081) -> int:
    for p in [preferred, *range(8081, 8100)]:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_for_port(host: str, port: int, timeout: float = 25.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.25)
    return False


def main() -> None:
    preferred_port = int(os.getenv("JURNAL_PORT", "8081") or "8081")
    port = _find_available_port(preferred_port)
    url = f"http://127.0.0.1:{port}"

    from backend.app.main import app

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", use_colors=False)
    server = uvicorn.Server(config)
    server_thread = threading.Thread(target=server.run, daemon=True)
    server_thread.start()

    if not _wait_for_port("127.0.0.1", port, timeout=25.0):
        raise RuntimeError(f"Server lokal gagal menyala pada port {port}.")

    if os.getenv("JURNAL_NO_BROWSER") == "1":
        while server_thread.is_alive():
            server_thread.join(timeout=0.5)
        return

    try:
        import webview

        webview.settings["ALLOW_DOWNLOADS"] = True
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
        webview.create_window(
            "JurnalKu Lokal — Penulisan Artikel Jurnal Ilmiah",
            url,
            width=1280,
            height=840,
            min_size=(960, 640),
            text_select=True,
        )
        try:
            webview.start(gui="edgechromium")
        except Exception:
            webview.start()
    except Exception:
        # Fallback aman ke browser default jika WebView2 tidak tersedia di PC user
        webbrowser.open(url)
        while server_thread.is_alive():
            server_thread.join(timeout=0.5)
    finally:
        server.should_exit = True
        server_thread.join(timeout=3.0)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        err_path = os.path.join(APP_DIR, "jurnal_lokal_error.log")
        with open(err_path, "w", encoding="utf-8") as f:
            f.write(traceback.format_exc())
        raise
