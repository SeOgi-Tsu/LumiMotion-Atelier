"""Cross-platform CLI bridge for Python environments with the dependencies installed."""

import subprocess
import sys
from pathlib import Path


def main():
    skill = Path(__file__).resolve().parents[1]
    root = skill / "app"
    if not (root / "studio.py").is_file():
        root = skill.parents[2]
    entry = root / "studio.py"
    if not entry.is_file():
        raise SystemExit("Open the full repository or extract the standalone lumimotion skill.")
    portable = root / "runtime/python.exe"
    exe = str(portable) if sys.platform == "win32" and portable.is_file() else sys.executable
    return subprocess.call([exe, "-B", "-X", "utf8", str(entry), *sys.argv[1:]])


if __name__ == "__main__":
    raise SystemExit(main())
