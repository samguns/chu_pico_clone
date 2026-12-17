"""Run the firmware host regressions without a connected board."""
from pathlib import Path
import subprocess
import sys


def main():
    tests = Path(__file__).resolve().parent
    for name in ("backport_regression.py", "slider_mapping.py", "phase1.py"):
        print(f"Running {name}", flush=True)
        subprocess.run([sys.executable, str(tests / name)], check=True)


if __name__ == "__main__":
    main()
