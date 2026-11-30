# Team rules

Dates, data rules and how we use Git. Who does what this week is in [plan.md](plan.md) §4.

## Dates

| Date | What |
|---|---|
| **Fri 4 Dec 2026** | Deliverables due: dataset, Git repo, report (5–10 pages), slides |
| **Tue 15 Dec 2026** | Forum Data-Territoires, Tangier: 10-minute pitch + Q&A, live demo |

## Data rules

- **Units:** 100 m cell → H3 hexagon (resolution 8, about 0.7 km²) → arrondissement / commune.
- **Coordinates:** store in EPSG:4326; compute distances and areas in EPSG:32630 (UTM 30N). Both are in `config/tangier.yaml`.
- **Names** of communes and arrondissements: lowercase, strip accents, unify `bni/beni/bani`, `sidi/si`, `el/al/l'`. OSM and HCP spell the arrondissements differently: the name table is in [plan.md](plan.md) §5.
- **Folders:** `data/raw` = downloads, untouched. `data/processed` = tables ready for analysis, one row per unit. Neither is committed, with one exception: the two small files in `data/raw/hcp/`, HCP figures read by hand from the 2024 platform and from the 2014 census PDF, which no script can download again.
- **Every source** goes in `config/sources.yaml` with its licence and the date pulled, before it is used.
- **Every number in the report** comes from a table in `data/processed` and a script. No hand-edited values.
- **Credits:** OpenStreetMap = ODbL (attribute), GHSL = CC BY 4.0, HCP = cite source and date.

## Works on every system

We work on macOS, Linux and Windows. The author and the reviewer each run the scripts on their own system before a merge. An automatic check also tries to install and import the libraries on Linux and Windows, but only when the libraries change.

- **Run things with `uv run python ...`**, never with `make`, `bash` or a `.sh` file: those don't exist on Windows.
- **Paths:** build them from `common.py` (`RAW / "hcp" / "file.csv"`). Never type `/` or `\` inside a path, and never a path from your own computer.
- **Text files:** always `encoding="utf-8"` when you `open()` a file. Names like "Médina" break otherwise on Windows.
- **File names:** lowercase, no spaces, no accents, and never two names that differ only by capital letters.
- **Downloads:** a script downloads its own data into `data/raw` and reuses it on the next run. No manual step unless `config/sources.yaml` says so.
- **New library:** add it with `uv add <name>` and commit `uv.lock`, so everyone gets the same version.

## Before merging

A pull request is merged only when all of this is true. The pull request form lists the same boxes to tick.

1. **The ticket's merge tests pass.** Every ticket has a "Merge tests" list: exact things to check, with the number or threshold that counts as a pass. The author pastes the numbers the script prints.
2. **The script checks itself.** Each merge test is also written inside the script, which stops with a clear message when one fails. So if `run_all.py` ends with "All done.", the tests passed, on any machine.
3. **It runs on two systems.** The author runs `uv run python scripts/run_all.py` on their machine, and the reviewer on theirs. We are on macOS, Linux and Windows, so author plus reviewer always covers two of the three.
4. **It runs offline the second time.** Downloads are stored in `data/raw` and reused.
5. **The automatic check is green.** It takes about 30 seconds and downloads nothing: the code is tidy, `uv.lock` matches `pyproject.toml`, the settings and the HCP file are valid, and no data file is committed. Run the same thing yourself with `uv run ruff check scripts` and `uv run python scripts/check_repo.py`.
6. **The reviewer has looked at every new figure**, not only at the code.

The automatic check does not run the scripts: they need OpenStreetMap's servers, which fail too often. That is why points 1 to 4 are done by people.

GitHub does not block the merge button for us when something fails. The rule is ours to keep. Whoever merges is the reviewer, never the author.

## Git

- `main` always works.
- One short branch per task, named after it (e.g. `population-grid`, `walk-access`).
- Open a pull request; the next person in the loop A → B → C → A reviews it. Small pull requests, merged often.
- One ticket, one branch, one pull request. The pull request says `Closes #<ticket>`, so merging it closes the ticket.
- **Never commit data, passwords or notebook outputs.** Check `git status` before committing.
- Notebooks are for trying things out, named `NN_initials_topic.ipynb` (e.g. `01_bb_bus_stops.ipynb`). Anything the results depend on moves into `scripts/`.
