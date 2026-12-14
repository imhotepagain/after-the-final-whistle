# Why detour? Run A against direct shuttles and everyday lines

Ticket 20 (issue #27). Numbers come from ticket 13's tables in `data/processed/` (run of 14 Dec 2026, commit 710ee03, then rerun the same day on the branch `detour-timing` after the correction described below), file and column named.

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

Our model gives no reason to, and it could not: it gives a detour nothing that a line run on its own would not also give. What the data show is narrower: at the lowest measured uptake and the headline timing, every one of the 37 detours costs fans more minutes than its strongest line saves residents over 30 days and over one year. Over 5 years the line of one detour saves residents 105,428 person-minutes more than the detour costs fans (`sh_place_ligue_arabe_010`, 13.3 extra minutes per fan; the fans' minutes are paid back after 4.3 years; `route_evaluation.csv`, `net_minutes`, `payback_days`). The direct route from the same pick-up point with its strongest line gives 157,031, so the programme does not allow this detour there (`justified_today`). This number exists only since the correction of 14 December (before it: -186,926).

**Correction of 14 December.** With main roads timed faster, the direct route took the fastest streets under that rule while each detour kept the streets that are fastest at one speed everywhere, so the detours' extra minutes were an upper bound (audit of ticket 11, finding 5). Each detour now drives the fastest of the paths held through its own via-points (`scripts/07b_detour_paths.py`, `matchday_scores.parquet`, `path_rule`). No route, via-point or limit changes. The everyday lines were not rebuilt: with main roads timed faster, the chosen detour now shares 46% of its line's streets (97% before), so fans' minutes and residents' minutes are no longer measured on the same route. Before the correction the same detour added 19.4 minutes per fan under the headline timing, its 5-year balance at the low uptake was -186,926, and a detour was chosen in 7 of the 72 joint solves. The correction was made after the results were seen and moves toward our own idea; the earlier tables are on the branch `routes-report`.

- In the 28 one-at-a-time cases (252 solves) no detour could even be chosen: 16 passed the per-route limits (2 before the correction), none fitted the fleet (`detour_availability.csv`, `detours_allowed_fitting_fleet`, `detours_chosen`).
- In the 8 joint cases (10% spare fleet with each uptake and timing rule, 72 solves), one detour is chosen in 15 solves, always `sh_place_ligue_arabe_010`: +9.3 minutes per fan with shuttles at 15 km/h (10- and 15-minute caps), +11.0 with no main-road speed and +13.3 under the headline timing (15-minute cap; `nearest_detour_minutes_per_fan`). Under the headline timing it is chosen at the middle and high uptakes only. In all 15, Run A nets less than direct shuttles plus lines (21% to 62% of it) and less than Run B (`chosen_sets.csv`, `net_minutes`); with no main-road speed, low uptake and 5 years: 252,738 against 1,215,022 and 2,354,218. There, fans lose 522,384 person-minutes, and Run A with its lines stopped nets -522,384 (`net_minutes_if_lines_stop`).
- Run B nets more than Run A in 324 of 324 solves (`chosen_sets.csv`, `net_minutes` by `run`). It could not net less: Run B may run Run A's lines without the detours.

So in this model lines run without detours net more than lines tied to detours. Half of Run B's net minutes at the 2% budget come from reroutes costed at nothing (see the limits). The ticket counts this as a valid result.

**When a detour pays back** (data, `detour_availability.csv`). A detour is chosen only when all hold: spare buses (the chosen detour needs 6 to 9 more than the direct shuttles, for example 348.3 against 339.5 under the headline timing, `chosen_sets.csv`, `buses_post_match`, against 280 bought; the headline has none); fans accepting 9 to 13 extra minutes; a 5-year horizon, or one year at the high uptake; and, under the headline timing, the middle or high uptake. Under the headline timing the nearest detour adds 13.3 minutes per fan; its own net with its strongest line (`route_evaluation.csv`, `net_minutes`) over 5 years is +105,428 at the low uptake, +1,707,120 at the middle and +6,693,471 at the high; over one year -484,127, -163,789 and +833,481; over 30 days it is negative at every uptake. With no main-road speed, where nothing depends on the correction, its 5-year net at the low uptake is +214,560.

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

We compared detoured shuttles (Run A) with direct shuttles plus everyday lines (Run B, the ceiling), against the direct shuttles the city ran in 2025. In the headline case no detour could be chosen; over one year Run A nets 62,828 person-minutes for 387,476 bus-km, Run B 470,844 for 431,670. In 8 joint cases with spare buses, a detour was chosen in 15 of 72 solves (7 before we corrected how detours are timed), and Run A still netted less than lines run without it. Our model cannot show a gain from detouring. At the lowest uptake every detour costs fans more minutes than its line saves residents over 30 days and one year; over 5 years the line of one detour saves residents 105,428 person-minutes more than the detour costs fans, since the correction only, and the direct route with a line on it gives more (157,031). A detour is chosen only with spare buses, fans accepting 9 to 13 extra minutes, and a 5-year horizon (one year at the high uptake). Half of Run B's 470,844 comes from reroutes costed at no bus-km; without them the set nets 241,671. Reroutes costed at zero and no operating cost limit this comparison.
