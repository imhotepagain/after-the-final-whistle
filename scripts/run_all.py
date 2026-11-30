"""Run the numbered scripts in order. Works the same on Windows, macOS and Linux.

    uv run python scripts/run_all.py          every script
    uv run python scripts/run_all.py 00 01    only the scripts whose name starts with 00 or 01
"""

import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
wanted = sys.argv[1:]

# Same text encoding and a window-free chart backend on every system.
env = {**os.environ, "PYTHONUTF8": "1", "MPLBACKEND": "Agg"}

scripts = sorted(HERE.glob("[0-9]*.py"))
if wanted:
    scripts = [s for s in scripts if s.name.startswith(tuple(wanted))]
if not scripts:
    raise SystemExit("No script to run.")

for script in scripts:
    print(f"== {script.name}", flush=True)
    done = subprocess.run([sys.executable, str(script)], env=env, cwd=HERE, check=False)
    if done.returncode != 0:
        raise SystemExit(f"{script.name} failed; stopping.")
print("All done.")
