Closes #<!-- ticket number -->

## What this does

<!-- Two or three sentences. -->

## Merge tests from the ticket

<!-- Copy the "Merge tests" list from the ticket here and tick each box.
     Paste the numbers the script prints under the box they prove. -->

- [ ]

## Before merging

- [ ] `uv run python scripts/run_all.py` ends with "All done." on my machine (system: <!-- macOS / Linux / Windows -->)
- [ ] I ran it a second time with the internet off and it still passes
- [ ] `uv run ruff check scripts` says "All checks passed!"
- [ ] The reviewer ran it on a different system from mine (system: <!-- macOS / Linux / Windows -->)
- [ ] The reviewer looked at every new figure
- [ ] Each merge test is also checked inside the script, so it stops with a clear message if the test fails
- [ ] Any new dataset is in `config/sources.yaml` with its licence and today's date
- [ ] No data file is committed (`git status` shows nothing under `data/` except the HCP file)
