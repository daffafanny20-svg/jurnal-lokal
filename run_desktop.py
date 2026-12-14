import html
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

_LOADING_HTML = """<!DOCTYPE html>
<html lang="id"><head><meta charset="UTF-8"><title>JurnalKu Lokal</title>
<style>
  body { margin:0; font-family:'Segoe UI',system-ui,sans-serif; background:#0f172a; color:#f8fafc;
         display:flex; align-items:center; justify-content:center; height:100vh; text-align:center; }
  .box { max-width:420px; padding:32px; }
  .spinner { width:44px; height:44px; margin:0 auto 18px; border:4px solid rgba(255,255,255,0.16);
             border-top-color:#10b981; border-radius:50%; animation:spin 0.8s linear infinite; }
  @keyframes spin { to { transform:rotate(360deg); } }
  h2 { margin:0 0 8px; font-size:20px; font-weight:700; }
  p { margin:0; font-size:13.5px; color:#94a3b8; line-height:1.5; }
</style></head>
<body><div class="box">
  <div class="spinner"></div>
  <h2>JurnalKu Lokal</h2>
  <p>Menyiapkan workspace penulisan artikel jurnal...</p>
</div></body></html>"""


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


def _wait_for_port(host: str, port: int, timeout: float = 35.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=0.4):
                return True
        except OSError:
            time.sleep(0.2)
    return False


def main() -> None:
    preferred_port = int(os.getenv("JURNAL_PORT", "8081") or "8081")
    port = _find_available_port(preferred_port)
    url = f"http://127.0.0.1:{port}"

    server_holder: dict = {"server": None, "error": ""}

    def _run_backend() -> None:
        try:
            from backend.app.main import app

            config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", use_colors=False)
            srv = uvicorn.Server(config)
            server_holder["server"] = srv
            srv.run()
        except Exception:
            tb = traceback.format_exc()
            server_holder["error"] = tb
            err_path = os.path.join(APP_DIR, "jurnal_lokal_error.log")
            try:
                with open(err_path, "w", encoding="utf-8") as f:
                    f.write(tb)
            except Exception:
                pass

    server_thread = threading.Thread(target=_run_backend, daemon=True)
    server_thread.start()

    if os.getenv("JURNAL_NO_BROWSER") == "1":
        if not _wait_for_port("127.0.0.1", port, timeout=35.0):
            raise RuntimeError(server_holder["error"] or f"Server gagal menyala di port {port}.")
        while server_thread.is_alive():
            server_thread.join(timeout=0.5)
        return

    try:
        import webview

        webview.settings["ALLOW_DOWNLOADS"] = True
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
        win = webview.create_window(
            "JurnalKu Lokal — Penulisan Artikel Jurnal Ilmiah",
            html=_LOADING_HTML,
            width=1280,
            height=840,
            min_size=(960, 640),
            text_select=True,
        )

        def _wait_and_navigate(window, target_port: int, target_url: str) -> None:
            ok = _wait_for_port("127.0.0.1", target_port, timeout=35.0)
            if ok and not server_holder["error"]:
                window.load_url(target_url)
            else:
                msg = html.escape((server_holder["error"] or "Server gagal merespons.")[:1200])
                window.load_html(
                    f"<html><body style='font-family:sans-serif;padding:28px;background:#0f172a;color:#fecaca;'>"
                    f"<h3>Gagal Menjalankan JurnalKu Lokal</h3><pre style='white-space:pre-wrap;'>{msg}</pre></body></html>"
                )

        try:
            webview.start(_wait_and_navigate, args=(win, port, url), gui="edgechromium")
        except Exception:
            webview.start(_wait_and_navigate, args=(win, port, url))
    except Exception:
        if _wait_for_port("127.0.0.1", port, timeout=35.0):
            webbrowser.open(url)
        while server_thread.is_alive():
            server_thread.join(timeout=0.5)
    finally:
        srv = server_holder.get("server")
        if srv is not None:
            srv.should_exit = True
        server_thread.join(timeout=3.0)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        err_path = os.path.join(APP_DIR, "jurnal_lokal_error.log")
        with open(err_path, "w", encoding="utf-8") as f:
            f.write(traceback.format_exc())
        raise
