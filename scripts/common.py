"""Folders and settings shared by every script.

In a script:  from common import RAW, PROCESSED, load_config
"""

import itertools
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config"
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
FIGURES = ROOT / "figures"

# Windows consoles don't use UTF-8 by default, so printing "Médina" or "km²" can crash there.
for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")


# Public Overpass servers (the service that answers OpenStreetMap queries). They are often
# busy, so every download goes through osm_download(), which tries each server in turn.
OVERPASS_SERVERS = [
    "https://overpass-api.de/api",
    "https://overpass.private.coffee/api",
    "https://overpass.kumi.systems/api",
]


def osm_download(download, rounds: int = 4):
    """Run download(server) until one server answers; wait longer after each failed round.

    `download` is a function that takes the server address and returns the data.
    """
    for attempt in range(rounds):
        for server in OVERPASS_SERVERS:
            try:
                return download(server)
            except Exception as problem:  # noqa: BLE001 - any failure means "try the next server"
                reason = str(problem).splitlines()[0][:120]
                print(f"  {server} failed ({type(problem).__name__}: {reason})", flush=True)
        wait = 30 * (attempt + 1)
        print(f"  every server failed; waiting {wait} s before trying again", flush=True)
        time.sleep(wait)
    raise SystemExit("No OpenStreetMap server answered. Try again in a few minutes.")


def load_config(name: str = "tangier") -> dict:
    """Load config/<name>.yaml, e.g. "tangier" or "sources"."""
    with open(CONFIG / f"{name}.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def assumption_names(role: str) -> list[str]:
    """Names of the assumptions with this role: "order", "scale" or "fixed"."""
    return [name for name, entry in load_config("assumptions").items() if entry["role"] == role]


def assumption_sets(only: list[str] | None = None) -> list[dict]:
    """Combinations of the assumptions in config/assumptions.yaml.

    assumption_sets(["shuttle_share", "origin_split"]) gives every combination of the entries
    named, and nothing else: each item is one dict, e.g. {"shuttle_share": 0.4, ...}. A script
    names the entries it reads, so its tables have one column per entry and stay small.
    Every name must exist in the file.

    assumption_sets() with no argument combines every entry in the file. No script should
    loop over that: the file now holds too many multi-valued entries.
    """
    assumptions = load_config("assumptions")
    names = list(assumptions) if only is None else list(only)
    unknown = [name for name in names if name not in assumptions]
    if unknown:
        raise SystemExit(f"config/assumptions.yaml has no entry called {unknown}")
    choices = [assumptions[name]["values"] for name in names]
    return [
        dict(zip(names, combination, strict=True)) for combination in itertools.product(*choices)
    ]
