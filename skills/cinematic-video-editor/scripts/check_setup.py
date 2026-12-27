#!/usr/bin/env python3
"""Report what this computer has. It changes nothing unless you add --install, and then only runs pip for the packages it listed.

  python3 check_setup.py             # report only
  python3 check_setup.py --install   # after the person agreed
"""
import importlib, os, shutil, subprocess, sys

NEED = {"numpy": "numpy", "scipy": "scipy", "cv2": "opencv-python-headless", "PIL": "pillow", "librosa": "librosa", "soundfile": "soundfile"}


def have(m):
    try: importlib.import_module(m); return True
    except Exception: return False


def main():
    lost = [t for t in ("ffmpeg", "ffprobe") if not shutil.which(t)]; miss = [p for m, p in NEED.items() if not have(m)]
    for t in ("ffmpeg", "ffprobe"): print(("no   " if t in lost else "ok   ") + t)
    for m, p in NEED.items(): print(("no   " if p in miss else "ok   ") + p)
    print(f"cpu cores: {os.cpu_count()}")
    if lost: print("FFmpeg is needed: apt-get install ffmpeg, brew install ffmpeg, or ffmpeg.org/download.html"); sys.exit(1)
    if miss and "--install" in sys.argv:
        r = subprocess.run([sys.executable, "-m", "pip", "install", *miss], capture_output=True, text=True)
        if r.returncode: print("pip could not install them here:\n" + r.stderr[-600:]); sys.exit(1)
        miss = [p for m, p in NEED.items() if subprocess.run([sys.executable, "-c", f"import {m}"], capture_output=True).returncode]
    if miss: print("MISSING: " + ", ".join(miss) + "\nAsk the person before installing, then run this again with --install."); sys.exit(1)
    print("READY")


if __name__ == "__main__":
    main()
