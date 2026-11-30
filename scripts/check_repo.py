"""Quick checks of the repo itself: settings, the committed HCP file, and stray data.

Runs in a few seconds and downloads nothing. The automatic check runs it on every pull
request; you can run it yourself with:

    uv run python scripts/check_repo.py
"""

import csv
import subprocess

from common import RAW, ROOT, load_config

# Residents of the 7 zones in HCP's 2024 census. Change it only if the study area changes.
EXPECTED_POPULATION = 1_395_900
MAX_FILE_KB = 1000
DATA_FILES_ALLOWED = {
    "data/raw/.gitkeep",
    "data/processed/.gitkeep",
    "data/raw/hcp/rgph2024_zones.csv",
}

problems = []

# 1. The settings files load and say what the scripts expect.
tangier = load_config("tangier")
zones = list(tangier["zones"].values())
if len(zones) != 7 or len(set(zones)) != 7:
    problems.append(f"config/tangier.yaml: expected 7 different zones, found {zones}")
for key in ("bbox", "crs", "units", "anchors"):
    if key not in tangier:
        problems.append(f"config/tangier.yaml: '{key}' is missing")

for name, source in load_config("sources").items():
    for field in ("name", "licence"):
        if not source.get(field):
            problems.append(f"config/sources.yaml: '{name}' has no {field}")
    # a dataset we have already pulled must say where it came from
    if source.get("pulled") and not source.get("url"):
        problems.append(f"config/sources.yaml: '{name}' is pulled but has no url")

# 2. The committed HCP file still has every zone and the right total.
with open(RAW / "hcp" / "rgph2024_zones.csv", encoding="utf-8", newline="") as f:
    rows = list(csv.DictReader(f))
population = {
    row["zone"]: float(row["value"].replace(",", ""))
    for row in rows
    if row["indicator"] == "Population municipale"
}
if set(population) != set(zones):
    problems.append(f"HCP file zones {sorted(population)} differ from the settings {sorted(zones)}")
if sum(population.values()) != EXPECTED_POPULATION:
    problems.append(
        f"HCP file population adds up to {sum(population.values()):,.0f}, "
        f"expected {EXPECTED_POPULATION:,}"
    )

# 3. Nothing heavy and no data file is committed by mistake.
tracked = subprocess.run(
    ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
).stdout.splitlines()
for path in tracked:
    size_kb = (ROOT / path).stat().st_size / 1000 if (ROOT / path).exists() else 0
    if size_kb > MAX_FILE_KB:
        problems.append(f"{path} is {size_kb:,.0f} KB; files over {MAX_FILE_KB} KB are not committed")
    if path.startswith("data/") and path not in DATA_FILES_ALLOWED:
        problems.append(f"{path} is a data file; data is never committed (docs/team-rules.md)")

if problems:
    raise SystemExit("Repo checks failed:\n- " + "\n- ".join(problems))
print(f"Repo checks passed: {len(zones)} zones, {EXPECTED_POPULATION:,} residents, {len(tracked)} files.")
