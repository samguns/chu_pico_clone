"""Run the firmware host regressions without a connected board."""
from pathlib import Path
import subprocess
import sys


def main():
    tests = Path(__file__).resolve().parent
    for name in ("backport_regression.py", "slider_mapping.py", "phase1.py",
                 "usb_layout.py", "slider_codec.py", "slider_session.py",
                 "slider_lights.py", "slider_transport.py", "tuning.py",
                 "captures.py", "config_page.py"):
        print(f"Running {name}", flush=True)
        subprocess.run([sys.executable, "-B", str(tests / name)], check=True)
    replay = tests.parents[1] / "tools/slider_replay.py"
    subprocess.run([sys.executable, "-B", str(replay), "--self-test"], check=True)


if __name__ == "__main__":
    main()
