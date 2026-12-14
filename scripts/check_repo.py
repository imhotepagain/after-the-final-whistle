"""Quick checks of the repo itself: settings, assumptions, the committed HCP file, stray data.

Runs in a few seconds and downloads nothing. The automatic check runs it on every pull
request; you can run it yourself with:

    uv run python scripts/check_repo.py
"""

import csv
import subprocess

from common import RAW, ROOT, assumption_names, load_config

# Residents of the 7 zones in HCP's 2024 census. Change it only if the study area changes.
EXPECTED_POPULATION = 1_395_900
MAX_FILE_KB = 1000
DATA_FILES_ALLOWED = {
    "data/raw/.gitkeep",
    "data/processed/.gitkeep",
    "data/raw/hcp/rgph2024_zones.csv",
    "data/raw/hcp/rgph2014_zones.csv",
    "data/raw/trackbest_lines.csv",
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

# 2. The assumptions: each has values, a role, a unit and a basis; the grid stays a sane size.
assumptions = load_config("assumptions")
for name, entry in assumptions.items():
    values = entry.get("values")
    if not isinstance(values, list) or not values:
        problems.append(f"config/assumptions.yaml: '{name}' needs a non-empty list of values")
        continue
    for field in ("unit", "basis"):
        if not str(entry.get(field) or "").strip():
            problems.append(f"config/assumptions.yaml: '{name}' has no {field}")
    role = entry.get("role")
    if role not in ("order", "scale", "fixed"):
        problems.append(f"config/assumptions.yaml: '{name}' role must be order, scale or fixed")
    elif (role == "fixed") != (len(values) == 1):
        problems.append(
            f"config/assumptions.yaml: '{name}' is '{role}' but has {len(values)} value(s)"
        )
for split in assumptions["origin_split"]["values"]:
    shares = [share for key, share in split.items() if key != "name"]
    if abs(sum(shares) - 1) > 0.001:
        problems.append(
            f"config/assumptions.yaml: origin split '{split['name']}' adds up to {sum(shares)}"
        )
if (
    max(assumptions["detour_limit_minutes"]["values"])
    > assumptions["detour_generate_minutes"]["values"][0]
):
    problems.append(
        "config/assumptions.yaml: detour_limit_minutes goes beyond detour_generate_minutes"
    )


def count(role):
    total = 1
    for name in assumption_names(role):
        total *= len(assumptions[name]["values"])
    return total


# No script loops over every combination any more: each one names the entries it reads
# (common.assumption_sets(only=[...])), so the size of the full grid is not a limit.
n_order, n_scale = count("order"), count("scale")
headline = assumptions.get("headline_case", {}).get("values", [{}])[0]
for name, value in headline.items():
    if name not in assumptions:
        problems.append(
            f"config/assumptions.yaml: headline_case names '{name}', which is not an entry"
        )
        continue
    allowed = [v.get("name") if isinstance(v, dict) else v for v in assumptions[name]["values"]]
    if value not in allowed:
        problems.append(
            f"config/assumptions.yaml: headline_case gives {name} = {value}, not one of {allowed}"
        )

# 3. The committed HCP file still has every zone and the right total.
with open(RAW / "hcp" / "rgph2024_zones.csv", encoding="utf-8", newline="") as f:
    rows = list(csv.DictReader(f))
population = {
    row["zone"]: float(row["value"].replace(",", ""))
    for row in rows
    if row["indicator"] == "Population municipale"
}
if set(population) != set(zones):
    problems.append(f"HCP file zones {sorted(population)} differ from the settings {sorted(zones)}")
with open(RAW / "hcp" / "rgph2014_zones.csv", encoding="utf-8", newline="") as f:
    zones_2014 = {row["zone"] for row in csv.DictReader(f)}
if zones_2014 != set(zones):
    problems.append(f"HCP 2014 file zones {sorted(zones_2014)} differ from the settings")
if sum(population.values()) != EXPECTED_POPULATION:
    problems.append(
        f"HCP file population adds up to {sum(population.values()):,.0f}, "
        f"expected {EXPECTED_POPULATION:,}"
    )

# 4. Nothing heavy and no data file is committed by mistake.
tracked = subprocess.run(
    ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
).stdout.splitlines()
for path in tracked:
    size_kb = (ROOT / path).stat().st_size / 1000 if (ROOT / path).exists() else 0
    if size_kb > MAX_FILE_KB:
        problems.append(
            f"{path} is {size_kb:,.0f} KB; files over {MAX_FILE_KB} KB are not committed"
        )
    if path.startswith("data/") and path not in DATA_FILES_ALLOWED:
        problems.append(f"{path} is a data file; data is never committed (docs/team-rules.md)")

if problems:
    raise SystemExit("Repo checks failed:\n- " + "\n- ".join(problems))
print(
    f"Repo checks passed: {len(zones)} zones, {EXPECTED_POPULATION:,} residents, {len(tracked)} files."
)
print(
    f"Assumptions: {len(assumptions)}. Can change the order of routes: {assumption_names('order')}"
)
print(f"Combinations of the 'order' entries: {n_order:,}; of the 'scale' entries: {n_scale:,}.")
