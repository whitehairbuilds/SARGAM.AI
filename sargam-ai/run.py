#!/usr/bin/env python3
"""
Sargam AI – One-Command Launcher
=================================
Usage:
    python run.py          # light install – great for solo singing
    python run.py --full   # + Demucs vocal separation & CREPE (full songs)

This script:
  1. Checks/installs Python dependencies
  2. Checks/installs Node.js dependencies
  3. Starts backend (FastAPI on port 8000)
  4. Starts frontend (React on port 3000)
  5. Opens browser automatically

Requirements:
  - Python 3.9+
  - Node.js 16+ and npm
  - ffmpeg (for audio processing)
"""

import subprocess
import sys
import os
import time
import webbrowser
import threading
import shutil
from pathlib import Path

HERE = Path(__file__).parent
BACKEND_DIR  = HERE / "backend"
FRONTEND_DIR = HERE / "frontend"


def check_command(cmd: str) -> bool:
    return shutil.which(cmd) is not None


def print_banner():
    print("\n" + "═" * 52)
    print("  ♩  SARGAM AI – Indian Notation Generator  ♩")
    print("═" * 52 + "\n")


def check_prerequisites():
    errors = []
    if not check_command("python") and not check_command("python3"):
        errors.append("Python 3.9+ is required. Install from https://python.org")
    if not check_command("node"):
        errors.append("Node.js 16+ is required. Install from https://nodejs.org")
    if not check_command("npm"):
        errors.append("npm is required (comes with Node.js)")
    if not check_command("ffmpeg"):
        print("⚠  WARNING: ffmpeg not found. Audio conversion may fail.")
        print("   Install: https://ffmpeg.org/download.html\n")
    if errors:
        for e in errors:
            print(f"✗  {e}")
        sys.exit(1)


def install_backend_deps(full: bool):
    print("📦  Installing Python dependencies…")
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "-r",
         str(BACKEND_DIR / "requirements.txt"), "--quiet"],
        check=True,
    )
    if full:
        print("📦  Installing ML extras (torch, Demucs, CREPE) – this is large…")
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "torch", "torchaudio",
             "--index-url", "https://download.pytorch.org/whl/cpu", "--quiet"],
            check=True,
        )
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "-r",
             str(BACKEND_DIR / "requirements-ml.txt"), "--quiet"],
            check=True,
        )
    print("✓  Python dependencies installed\n")


def install_frontend_deps():
    if not (FRONTEND_DIR / "node_modules").exists():
        print("📦  Installing Node.js dependencies…")
        subprocess.run(["npm", "install"], cwd=str(FRONTEND_DIR), check=True)
        print("✓  Node.js dependencies installed\n")
    else:
        print("✓  Node.js dependencies already present\n")


def start_backend():
    print("🚀  Starting backend on http://localhost:8000")
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app",
         "--host", "127.0.0.1", "--port", "8000", "--reload"],
        cwd=str(BACKEND_DIR),
        env=env,
    )
    return proc


def start_frontend():
    print("🎨  Starting frontend on http://localhost:3000")
    env = os.environ.copy()
    env["REACT_APP_BACKEND_URL"] = "http://localhost:8000"
    env["BROWSER"] = "none"  # Don't auto-open from React
    proc = subprocess.Popen(
        ["npm", "start"],
        cwd=str(FRONTEND_DIR),
        env=env,
    )
    return proc


def open_browser():
    time.sleep(8)
    print("\n🌐  Opening http://localhost:3000 …\n")
    webbrowser.open("http://localhost:3000")


def main():
    print_banner()
    check_prerequisites()

    # Install deps
    install_backend_deps(full="--full" in sys.argv)
    install_frontend_deps()

    # Start services
    backend_proc  = start_backend()
    time.sleep(2)
    frontend_proc = start_frontend()

    # Open browser in background
    browser_thread = threading.Thread(target=open_browser, daemon=True)
    browser_thread.start()

    print("\n" + "─" * 52)
    print("  Backend  → http://localhost:8000")
    print("  Frontend → http://localhost:3000")
    print("  Press Ctrl+C to stop")
    print("─" * 52 + "\n")

    try:
        backend_proc.wait()
    except KeyboardInterrupt:
        print("\n\n🛑  Shutting down…")
        backend_proc.terminate()
        frontend_proc.terminate()
        print("✓  Done. Goodbye!\n")


if __name__ == "__main__":
    main()
