"""One-click bulletproof launcher for Haibooking (handles Vietnamese folder paths & auto-opens browser)."""
import os
import re
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
os.chdir(PROJECT_DIR)
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

HOST = "127.0.0.1"
PORT = 8000
URL = f"http://{HOST}:{PORT}"


def kill_existing_port(port: int) -> None:
    """Terminate any stale process already listening on the target port (Windows)."""
    try:
        out = subprocess.check_output("netstat -ano", shell=True, text=True, stderr=subprocess.DEVNULL)
        pids = set()
        for line in out.splitlines():
            if f":{port}" in line and "LISTENING" in line:
                m = re.search(r"(\d+)\s*$", line.strip())
                if m:
                    pid = int(m.group(1))
                    if pid != os.getpid() and pid > 4:
                        pids.add(pid)
        for pid in pids:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        if pids:
            time.sleep(0.8)
    except Exception:
        pass


def open_browser_when_ready() -> None:
    """Poll TCP port until uvicorn is actually listening, then open the default browser."""
    for _ in range(60):
        try:
            with socket.create_connection((HOST, PORT), timeout=0.5):
                time.sleep(0.3)
                webbrowser.open(URL)
                return
        except OSError:
            time.sleep(0.4)


def main() -> None:
    print("=" * 68)
    print("  HAIBOOKING - Nen Tang Dat Phong Khach San & Tro Ly AI RAG")
    print(f"  Thu muc du an : {PROJECT_DIR}")
    print(f"  Dia chi web   : {URL}")
    print("=" * 68)
    print("[1/2] Dang don cong 8000 (neu co server cu)...")
    kill_existing_port(PORT)

    print("[2/2] Dang khoi dong Haibooking (trinh duyet se tu mo ngay khi san sang)...")
    print("      (Giu cua so nay mo khi su dung; nhan Ctrl+C de tat server)\n")
    threading.Thread(target=open_browser_when_ready, daemon=True).start()

    import uvicorn

    uvicorn.run("app.main:app", host=HOST, port=PORT, reload=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nDa dung server Haibooking.")
    except Exception as exc:
        print(f"\n[LOI KHOI DONG HAIBOOKING]: {exc}")
        input("Nhan Enter de dong cua so...")
