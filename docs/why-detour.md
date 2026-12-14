# Why detour? Run A against direct shuttles and everyday lines

Ticket 20 (issue #27). Numbers come from ticket 13's tables in `data/processed/` (run of 14 Dec 2026, commit 710ee03), file and column named.

**The question.** A city could run direct shuttles on match days and, separately, open or change everyday lines. Does detouring the shuttles through badly connected districts (Run A) give anything more? The usual approach is the design the city used in 2025: free direct shuttles to the stadium for the Africa Cup, then nothing (Le Matin, 13 Nov 2025; Médias24, 27 Nov 2025; `docs/bus-data-check.md`, section 4). No passenger counts exist for those shuttles, so the number of fans on them (60% of a full stadium, `shuttle_share` in `chosen_sets.csv`) is our assumption.

## Headline case

Low measured uptake (0.00196, `uptake_measured.csv`), no growth, no spare bus, everyday budget 2% of today's bus-km. Net person-minutes are counted against the usual approach. The three detour caps (5, 10, 15 minutes) give the same numbers, so each row is shown once.

| Horizon | Level | Net person-minutes | Residents' minutes saved | Fans' minutes lost | Match-day buses (share of 280) | Everyday buses | Everyday bus-km a year |
|---|---|---:|---:|---:|---:|---:|---:|
| 30 days | Usual approach | 0 | 0 | 0 | 340 (121%) | 0 | 0 |
| | Run A, lines kept | 5,164 | 5,164 | 0 | 340 (121%) | 8.0 | 387,476 |
| | Run A, lines stopped after the tournament | 0 | 0 | 0 | 340 (121%) | 0 | 0 |
| | Direct shuttles plus lines | 19,973 | 19,973 | 0 | 340 (121%) | 8.6 | 428,204 |
| | Run B (ceiling) | 38,699 | 38,699 | 0 | 340 (121%) | 8.7 | 431,670 |
| 365 days | Usual approach | 0 | 0 | 0 | 340 (121%) | 0 | 0 |
| | Run A, lines kept | 62,828 | 62,828 | 0 | 340 (121%) | 8.0 | 387,476 |
| | Run A, lines stopped after the tournament | 0 | 0 | 0 | 340 (121%) | 0 | 0 |
| | Direct shuttles plus lines | 243,004 | 243,004 | 0 | 340 (121%) | 8.6 | 428,204 |
| | Run B (ceiling) | 470,844 | 470,844 | 0 | 340 (121%) | 8.7 | 431,670 |
| 1,825 days | Usual approach | 0 | 0 | 0 | 340 (121%) | 0 | 0 |
| | Run A, lines kept | 314,138 | 314,138 | 0 | 340 (121%) | 8.0 | 387,476 |
| | Run A, lines stopped after the tournament | 0 | 0 | 0 | 340 (121%) | 0 | 0 |
| | Direct shuttles plus lines | 1,215,022 | 1,215,022 | 0 | 340 (121%) | 8.6 | 428,204 |
| | Run B (ceiling) | 2,354,218 | 2,354,218 | 0 | 340 (121%) | 8.7 | 431,670 |

Sources: `run_a_vs_run_b.csv` by `level`, `label`, `horizon_days`, `detour_cap_minutes`; columns `net_minutes`, `residents_minutes_saved`, `fans_minutes_lost`, `matchday_buses` (339.5, over the 280 buses of `docs/bus-data-check.md`, section 3), `everyday_buses`, `everyday_bus_km_year`. Run B's residents' minutes are `residents_minutes_saved_gross` less `residents_minutes_lost_longer_journeys` on its reroutes (2,179; 26,509; 132,546). Every level needs 340 match-day buses because every shuttle is direct (89 passengers a bus; at 118, about 256). The direct level does not run Run A's lines: Run A may only run lines on the paths of the shuttles it picks (`chosen_route_ids`).

## Which of Run B's options do the job

From `chosen_route_ids` (`chosen_sets.csv`) joined to `routes.parquet` (`type`, `existing_line`). At the 2% budget: two new lines (`ev_place_ligue_arabe_074`, `ev_tanger_ville_station_032`, drawn along the paths of two detour shuttles but run without them) and reroutes of L13 and LI9. At 5% and 10% (one year) it chooses three and four new lines, extensions of L2, L6 and L7 (plus L10 and L20 at 10%) and the LI9 reroute.

## Why must fans detour for residents to get a line?

Our model gives no reason to, and it could not: it gives a detour nothing that a line run on its own would not also give. What the data show is narrower: at the lowest measured uptake and the headline timing, every one of the 37 detours costs fans more minutes than its strongest line saves residents, at every horizon (`detour_availability.csv`, `nearest_detour_own_net_minutes`).

- In the 28 one-at-a-time cases (252 solves) no detour could even be chosen: 2 passed the per-route limits, none fitted the fleet (`detour_availability.csv`, `detours_allowed_fitting_fleet`, `detours_chosen`).
- In the 8 joint cases (10% spare fleet with each uptake and timing rule, 72 solves), one detour is chosen in 7 solves, always `sh_place_ligue_arabe_010` at the 15-minute cap (+11.0 or +12.1 minutes per fan, `nearest_detour_minutes_per_fan`). In all 7, Run A nets less than direct shuttles plus lines and less than Run B (`chosen_sets.csv`, `net_minutes`); with no main-road speed, low uptake and 5 years: 252,738 against 1,215,022 and 2,354,218. There, fans lose 522,384 person-minutes, and Run A with its lines stopped nets -522,384 (`net_minutes_if_lines_stop`).
- Run B nets more than Run A in 324 of 324 solves (`chosen_sets.csv`, `net_minutes` by `run`). It could not net less: Run B may run Run A's lines without the detours.

So in this model lines run without detours net more than lines tied to detours. Half of Run B's net minutes at the 2% budget come from reroutes costed at nothing (see the limits). The ticket counts this as a valid result.

**When a detour pays back** (data, `detour_availability.csv`). A detour is chosen only when all hold: spare buses (the chosen detour needs about 7 more than the direct shuttles, 559.5 against 552.3, `chosen_sets.csv`, `buses_post_match`, against 280 bought; the headline has none); fans accepting 11 to 12 extra minutes under a 15-minute cap; a timing rule other than the headline's; a 5-year horizon, or one year at the high uptake. At the headline timing the nearest detour adds 19.4 minutes per fan; its own 5-year net with its strongest line (`nearest_detour_own_net_minutes`) is -186,926 at low uptake and +1,414,766 at middle, linear in uptake, so positive above about 0.0025.

**When Run B is the better choice.** By construction for "at least as much"; the size of the gap is data (`chosen_sets.csv`, `net_minutes`): in every solve we ran, Run B nets more person-minutes under the same budget limit and asks fans for no extra minutes. Argument: only if the city decides and funds everyday lines without the event.

## Mechanism and what makes each option happen

- After the tournament, the 280 buses bought in 2025 remain in either option (data: `docs/bus-data-check.md`). Stops built and a route people have used are an argument: we do not model them. The service itself remains in neither option unless someone pays to run it (data: Run A with lines stopped nets 0).
- Run A is tied to an event with a fixed date. Run B needs a decision and funding from the city that do not exist today. Both are arguments, not results of the data. Run A's lines also need someone to pay for running them after the tournament, exactly like Run B's.

## Limits that bear on this comparison

- 608 of 1,576 reroute candidates cost 0 bus-km (`route_evaluation.csv`, `everyday_bus_km_year`, headline), Run B's two reroutes among them; `passengers_minutes_lost` is 0 in all 1,296 chosen sets. At the 2% budget the two reroutes bring 229,173 of Run B's 470,844 net person-minutes a year; without them the set nets 241,671 (`network_effect.csv`, `net_minutes_without_reroutes`).
- The extra cost of a reroute to today's passengers is estimated as if every passenger rode through the changed section.
- The objective has no operating cost: bus-km enter only through the budget limit.
- Run A cannot exceed direct shuttles plus lines by construction: a line can always run without detouring the shuttle.
- The number of fans on the 2025 shuttles is our assumption; no passenger counts exist.
- Run B is solved among ticket 10's candidates only: "ceiling" holds within that set.

## For the report

We compared detoured shuttles (Run A) with direct shuttles plus everyday lines (Run B, the ceiling), against the direct shuttles the city ran in 2025. In the headline case no detour could be chosen; over one year Run A nets 62,828 person-minutes for 387,476 bus-km, Run B 470,844 for 431,670. In 8 joint cases with spare buses, a detour was chosen in 7 of 72 solves, and Run A still netted less than lines run without it. Our model cannot show a gain from detouring, and at the lowest uptake every detour costs fans more minutes than its line saves residents. A detour is chosen only with spare buses, a 15-minute cap, a timing rule other than the headline's, and a 5-year horizon (one year at the high uptake). Half of Run B's 470,844 comes from reroutes costed at no bus-km; without them the set nets 241,671. Reroutes costed at zero and no operating cost limit this comparison.
