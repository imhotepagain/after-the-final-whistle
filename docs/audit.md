# Audit of the method so far (issue 25)

**Who did this.** This audit was done on Tue 8 Dec 2026 by AI agents (Claude), not by a teammate. Four auditors each took part of the ten questions of issue 25: questions 1 to 3 ("can it say no"), questions 4 and 5 (assumptions), questions 6 and 7 (data and validation), questions 8 to 10 (names, wording and coherence). Each finding was then given to a second model, told to refute it. Findings it refuted are listed at the end; for the others we use its corrected severity and fix. The same assistant helped write earlier parts of this repo (tickets, plan sections, pull requests), so this audit is not fully independent. It was merged into `main` on 13 December 2026 on the team leader's decision, without a teammate's review; that review is still to be done. As issue 25 asks, this is a report: nothing in the repo was changed.

Figures marked "auditor's count" or "rough" were computed by the auditors from the project's own tables, with scripts kept outside the repo. They are orders of magnitude, not project results; tickets 06 to 13 must recompute them. Line numbers in `tickets.txt` refer to the text of the open tickets as read on 8 Dec.

**Summary.** 40 findings after merging duplicates: 3 blocking, 33 to fix before submission, 4 to state as a limit. One finding did not survive the challenge. Almost every finding leans toward our hypothesis. The method can say "no detour", but only when uptake is low and the horizon short, and our data fix neither.

---

## Findings

Each entry gives what it is, where, which way it biases the result, how serious it is, and the fix or the sentence for the limits section. "Found by" names the auditors who raised it; when two or more raised the same problem, the entries are merged.

### Blocking

#### 1. The PL is not fully specified for the direct route

- **What.** In ticket 13 one variable, x[r], stands for both a match-day shuttle and the everyday line it becomes. Ticket 12 scores the everyday version of every direct shuttle, so a direct pick carries a saving and a running cost. Three problems follow. (a) Picking the direct route at all 7 pick-up points may break the everyday budget, so the problem can have no solution. (b) "All direct" inside Run A still runs 7 everyday lines, so it is not the usual approach (direct shuttles, no line afterwards). The headline gain "against the usual approach" then mixes in the value of keeping the direct lines. (c) Criterion 6 ("net > 0 with zero growth") is applied to every route. Read literally, a direct route that saves nothing has net 0, fails, and is fixed to 0. In the required "could it say no?" test (uptake = 0) every direct route fails, and "exactly one shuttle per pick-up point" cannot be met. The sentence "the direct route is always allowed" is not backed by any constraint.
- **Where.** Ticket 13 (#15): the PL and criterion 6, `tickets.txt` lines 504, 519-523, 539-557, 597, 609. Ticket 12 (#14) merge test, line 458. `docs/plan.md` §6, lines 178-187.
- **Direction.** (a) and (c) show up as solver failures. (b) is silent and inflates Run A's gain over the usual approach: toward our hypothesis.
- **Severity.** Blocking. Auditor and challenger agree: as written, the core PL either cannot be solved in its own test or credits Run A with gains that have nothing to do with detours.
- **Fix.** Before ticket 13 is coded, rewrite its PL. (1) Split the variable: x[r] in {0,1} is the match-day pattern at each pick-up point, with exactly one per point; z[r] in {0,1} means "the everyday version of r runs after the tournament", with z[r] <= x[r]. Put the saving s (through y[c,r] <= z[r]) and the running cost o on z; keep fans' minutes and the match-day terms on x. Run B uses the same z. With all x direct and all z = 0, Run A is then exactly the usual approach and always feasible. (2) State that direct routes are exempt from every per-route limit and that criterion 6 applies to detours only; better, phrase it as "the detour's net minutes with zero growth exceed those of the direct route at the same pick-up point". (3) Report Run A's gain over the usual approach in two parts: the value of keeping the direct lines, and the extra value of the detours. (4) Add two merge tests: "all-direct with no everyday line is feasible in every case and scores exactly 0" and "no direct route is ever fixed to 0".
- **Found by.** Can it say no.

#### 2. The detour is credited with the everyday line's minutes, and Run B cannot contain that line

- **What.** The residents' minutes come from the everyday line that runs after the tournament. On match day the shuttle rides nonstop, so the detour itself gives residents nothing; the PL attaches the line's saving to the detour. Ticket 11 already shows the two parts separate: the same detour run "way in only" or "both ways" has the same saving, only the fans' cost changes. One step further, "direct shuttle plus the same everyday line" has the same residents' minutes and zero fans' minutes, so it is at least as good as any Run A detour in every case. It is in neither run. Run A's everyday line starts at a pick-up point (the station or the centre, which are also scored destinations). Run B's separate line must start at "the transfer point nearest the desert" and end at the desert's far edge: a feeder that needs a change. So Run B as written cannot contain Run A's lines, and calling it "the ceiling" is a label, not a property of the model. If Run B comes out below Run A, the cause is the end rules, yet it would read as evidence for detouring. The step-7 headline ("gains a net Q person-minutes against the usual approach") credits the detour with all of the line's minutes. Ticket 20 already calls the mechanism "an argument", but nothing ties that to the PL output, the headline or the chart. Separately, ticket 12 calls "every passenger rides through the changed section" a cautious assumption; reroutes exist only in Run B, so it counts against the city's alternatives, not against our proposal.
- **Where.** `docs/plan.md` §6, line 113 and lines 169-195. Ticket 10 (#12), lines 254-258. Ticket 11 (#13), line 383. Ticket 12 (#14), line 446. Ticket 13 (#15), lines 513, 519-523, 531, 542-546, 595, 597, 614. Ticket 20 (#27), lines 965, 986-987.
- **Direction.** Toward our hypothesis.
- **Severity.** Blocking. Three findings are merged here. Two challengers lowered their version to "fix before submission", because the missing row can be read off `chosen_sets.csv` without a new solve; one kept "blocking", because the headline comparison with "the ceiling" is the result the jury will test and could show the proposal above the ceiling only because the ceiling cannot hold the proposal's own line. We keep blocking: it decides how the main table reads, so it must be settled before results exist. The fix itself is cheap.
- **Fix.** (1) Ticket 10: add a candidate type, "Run A everyday line, run separately" (same ends, path and stops, behind the direct shuttle from the same pick-up point), to Run B's pool. (2) Ticket 13: add the merge test "Run B net minutes >= Run A net minutes + Run A fans' minutes lost, for every detour cap, horizon and case". Keep the word "ceiling" only once it passes; if the team keeps the narrower rule instead, call Run B "the city's ordinary alternatives" and add the limit "Run B's separate lines start at a transfer point, not at the station or centre, so Run B does not include lines with Run A's shape." (3) In `run_a_vs_run_b.csv` and on the trade-off chart, add the row "direct shuttles + the same everyday lines": Run A's residents' minutes with zero fans' minutes lost. (4) Rewrite the step-7 headline so the net minutes are attributed to the everyday line, and state the detour's own net as minus the fans' minutes lost. Add the break-even: the detour is worth it only if it raises the chance that the line exists and keeps running by more than f / (U x H x s). (5) Ticket 12 step 8: report the reroute loss with all passengers and with half riding through, and replace "cautious" with "it counts against Run B, not against our proposal"; ticket 20's note says the same. (6) Add a row to the weak spots of plan §7, and put this sentence in ticket 20's note and in the report: "Our data measure what an everyday line through these districts would save residents and what a detour costs fans. They do not show that detouring the shuttles is what makes the line exist: in our model the same line run behind direct shuttles saves the same minutes and costs fans nothing. The case for the detour is an argument about how lines get decided, not a result of the data."
- **Found by.** Can it say no (twice), assumptions.

#### 3. The desert clusters mostly redraw the zones, and their result is fixed in advance

- **What.** Three of the eight clustering features (illiteracy, unemployment, slum housing) take one value per zone, so they act as zone labels; slum housing runs from 0.1% to 0.9%, and standardising turns that into a full-weight signal. Walking time and lines within 500 m are inputs, so a cluster named by a poor-access rule shows long walks by construction. Ticket 08 leaves open which hexagons enter, the number of groups (silhouette between 3 and 6, which is flat at 0.33 to 0.38), the density scaling and the rule that names the desert ("in the code, not by eye", but no rule is written). Its merge test requires "5 to 8 desert centres": a result written as a requirement, which blocks the case of few or no deserts, one of the ways the method could say no. Its 50% check is one-sided: it asks what share of desert residents are far from a stop, never what share of far residents the desert misses. Two auditors ran the ticket's recipe on project tables (30 Nov and 8 Dec; indicative only). One cluster is all of Gueznaia's hexagons and nothing else; another is Laaouama plus part of Al Bahraoyine. Agreement between clusters and zones (adjusted Rand index) is 0.54 to 0.55 with the zone rates and 0.04 to 0.05 without. Bootstrap stability is 0.90 to 0.97 with the rates, pinned by the zone constants, and 0.80 (minimum 0.49) without, so the 0.7 test can hardly fail. Depending on the open choices the "desert" holds 1%, 15%, 38% or 43% of the residents beyond 10 minutes; no variant holds more. Only 1 to 3 of about 70 dense hexagons have a mean walk over 10 minutes, so the "dense but badly connected" type the ticket looks for is nearly absent. Via-points and line ends come only from deserts, so every route depends on this choice, and the same zone rates are reused in criterion 7 ("who gains").
- **Where.** Ticket 07 (#9), `tickets.txt` lines 120 and 144. Ticket 08 (#10), lines 157, 174-178, 186-188. `docs/plan.md` line 40. `docs/spec.md` lines 36 and 137.
- **Direction.** Toward our hypothesis: a desert drawn as Gueznaia, next to the stadium and the airport, makes detours cheap, and the zone rates inflate the stability score shown to the jury. The one-sided check could also hide need elsewhere.
- **Severity.** Blocking. Four findings are merged. Two were rated blocking and confirmed; two were rated "fix before submission" and confirmed at that. We keep blocking: statisticians from HCP will see at once clusters that follow their own zone borders, and the fix must land before `06_deserts.py` is written.
- **Fix.** Edit tickets 07 and 08 before any cluster is run. (1) Write the desert rule into `config/assumptions.yaml` first: connected groups of 100 m cells (or hexagons where at least half the residents) beyond the walking threshold, with a density or built-up growth floor and a minimum group size in residents, all fixed in that file. Report it at 5, 10 and 15 minutes, for both stop definitions, and with and without Gueznaia. (2) Take via-points and line ends from those groups. (3) Keep k-means only to describe neighbourhood types: inputs density, built-up growth, walking time, lines within 500 m and distance to the centre; show the three zone rates per cluster afterwards, not as inputs. Fix k, the hexagon filter, the scaling and the naming rule in the ticket before the first run. Print the silhouette values, the agreement with zones, stability with and without the rates, and the overlap with the rule by hexagons and by residents. (4) Replace "5 to 8 desert centres" with "the number of desert groups is printed; zero is allowed, and then only direct routes are scored and the no-detour sentence is printed". (5) Replace the one-sided 50% check with the two-by-two table on residents (desert or not, beyond 10 minutes or not) and both shares; print the share of all far residents who live outside any desert. (6) In the report, say the deserts are mostly lower-density areas at the edge of the city, call the bootstrap "stability", not "validation", and do not present clustering as the method that finds the deserts.
- **Found by.** Can it say no, assumptions, data and validation, names and coherence.

### Fix before submission

#### 4. Uptake and two trips a day count each trip twice

- **What.** Uptake is a line's daily passengers divided by the residents near its stops. Passenger counts are boardings, so a resident who goes out and back is already two passengers. Ticket 12 step 5 then multiplies the saving by residents and by `trips_per_day` = 2, and the objective multiplies by uptake again. The residents' side is doubled in every case and every payback halved; the fans' side and the passengers' loss are not. The merge test "uptake between 0 and 1" shows uptake was meant as a share of residents, which it is not. Second mismatch: uptake is measured on residents within the walking threshold, but the saving is summed over "the squares near its stops" with no limit, so a rate measured on close residents is applied to farther ones. Transfers (two boardings for one journey) and passengers from beyond the threshold push measured uptake up further.
- **Where.** Ticket 12 (#14), lines 419, 439-440, 447, 464. Ticket 13 (#15), lines 499, 538, 542. `docs/plan.md` line 165.
- **Direction.** Toward our hypothesis.
- **Severity.** Fix before submission, and the fix is mandatory. Two auditors rated it blocking; all four challengers lowered it, because ticket 12 is not coded and the fix is a definition change.
- **Fix.** In ticket 12, define uptake as a share of residents: (daily boardings / 2) / residents within the walking threshold of the line's stops, at a stated threshold, and keep `trips_per_day` = 2. Or keep boardings per resident and drop `trips_per_day`: one or the other, never both. Write the unit next to `uptake` in `config/assumptions.yaml`. Check on the study's pages that its passengers are boardings and quote the wording in the pull request. Credit a saving only to squares within the same threshold, once per threshold value. Merge test: for one existing line worked by hand, uptake x trips per day x residents near its stops equals its measured daily boardings within 1%. Limit sentence: "Measured uptake counts transfer boardings and passengers who live beyond the walking threshold, so it is an upper bound on the rate for residents near the stops."
- **Found by.** All four auditors.

#### 5. Uptake: range undefined, tied to nothing, and the test it replaced was dropped

- **What.** The numerator is 2018-2019 boardings read off charts; the denominator is our own 2024 grid, unvalidated below zone level. "Low, middle and high across lines" is not defined (minimum to maximum and quartiles give very different ranges). Lines exist where demand was highest, so applying their ratio to a district chosen because it has no line is an extrapolation. By the auditor's count uptake varies about 57 to 1 between lines and is about 5 times higher on lines every 30 minutes or better than on lines running less than hourly (median 0.0153 against 0.0028). Yet ticket 12 treats uptake and the new line's headway as independent, so a cheap infrequent line can be scored with a frequent line's uptake. The comment of 30 Nov on #14 proposed using these passenger counts as a test that could fail (rank correlation of residents near stops with passengers; under 0.3 means stop); the rewrite of 7 Dec dropped it and made the same data the only weight of the objective. Auditor's run of that test: 0.40 over 37 lines, 0.61 over 21 urban lines, while passengers against headway gives -0.83. Calling uptake "measured, not a forecast" does not hold once it multiplies the only benefit term.
- **Where.** Ticket 12 (#14): entries `uptake` and `everyday_headway_minutes`, steps 4 and 9, merge test line 464; comment of 30 Nov on #14. `docs/bus-data-check.md` lines 83-93. `docs/plan.md` lines 165 and 234. `docs/spec.md` §7.
- **Direction.** Toward our hypothesis.
- **Severity.** Fix before submission (auditors and challengers agree).
- **Fix.** Before measuring, write the range rule in `config/assumptions.yaml`: by headway band (for example up to 30, 31 to 60, over 60 minutes), the 10th, 50th and 90th percentiles of uptake over urban lines in each band, with the number of lines; each value of `everyday_headway_minutes` uses its band. Publish `uptake_measured.csv` and a scatter of boardings against residents. Flag values outside 0 to 1; do not drop them. Put the rank test back as a reported result with its pass mark fixed in advance, and print the passengers-headway correlation next to it. Lead every headline with the low value. Report sentence: "Uptake is a ratio of 2018-2019 boardings, read off published charts, to 2024 residents near each line's stops. We use it as a range; it is the least certain number in the result. Lines exist where demand was highest, so a new line in an outlying district may attract fewer people."
- **Found by.** Assumptions, data and validation, names and coherence.

#### 6. Shuttle share and origin split are labelled "scale" but decide the pick, and the stability count leaves them out

- **What.** `config/assumptions.yaml` was written for the rule of 30 Nov and not changed on 7 Dec. Under the net-minutes objective, fans' minutes lost are proportional to shuttle share x the pick-up point's share, while residents' minutes are not. So these two entries, which have no source, change whether a detour beats the direct route, and through bus counts they move the fleet limit. At the station the share of the stadium runs from 0.2 x 0.20 = 4% to 0.6 x 0.50 = 30% (7.5 times); at the park-and-ride sites from 3% to 27% (9 times). Ticket 13 step 6 varies only the "order" entries, the stop definitions, uptake, matches and the population pattern, so "same pick in X of N" never sees one of the widest unknowns. `common.assumption_sets()` also groups sets by "order" entries only, so sets that differ only in shuttle share share one case number while possibly having different picks.
- **Where.** `config/assumptions.yaml` lines 4-12 and 28-49. `scripts/common.py`, `assumption_sets()`. Ticket 11 (#13), lines 365 and 370. Ticket 13 (#15), line 596. `docs/plan.md` §6, "What we report".
- **Direction.** Toward our hypothesis: leaving them out overstates stability and can hide a pick that holds only at low fan numbers.
- **Severity.** Fix before submission. Two auditors rated it blocking; the challengers lowered it because ticket 13 has not run and the fix is a config and ticket edit.
- **Fix.** (1) Give `shuttle_share` and `origin_split` the role "order"; rewrite the header (lines 4-12) and the `origin_split` basis so neither claims the order of routes is unchanged; remove the hard-coded "54 cases" in the file and in `scripts/common.py`. (2) Name both in ticket 13 step 6 and in plan §6. Solve the PL for each full assumption set, so each case has one defined pick. If that is too slow, vary the product matches x shuttle share x origin share at its low, middle and high values as one factor. (3) In `route_robustness.csv`, report for each pick-up point the value at which the pick changes. (4) Check that the direct routes alone pass the fleet limit at shuttle share 0.6; if not, report it and keep the case. (5) Give the headline also at shuttle share 0.6 with the split that puts most fans on the chosen pick-up point.
- **Found by.** All four auditors.

#### 7. The horizon decides the answer, and "no detour" is reachable only in a corner

- **What.** Fans' minutes are lost once, over a handful of matches; residents' minutes are a daily flow times the horizon H. So any detour that saves anything is chosen beyond some horizon. In the auditors' traces paybacks run from 3 days to about 2 years. At the middle uptake a one-year horizon picks a detour at every pick-up point traced, and even at the lowest uptake a one-year horizon still picks one somewhere. "No detour at any pick-up point" needs roughly the lowest uptake and a horizon under about 3 months, or the middle uptake and under about 10 days. `horizon_days` and `everyday_budget` have no value yet, and "always include a short one" gives no number, so a 365-day value would satisfy the rule. The only built-in "could it say no?" test sets uptake to 0, where the objective is minus the fans' minutes: it passes by arithmetic. The cost of running a line every day is not in the objective, only a budget limit with no value. Already in place: values must be committed before the first run, payback in days is computed, and results are given per horizon.
- **Where.** Ticket 13 (#15), lines 499, 506, 577, 597, 609. `docs/plan.md` lines 165 and 195. `config/assumptions.yaml` (no `horizon_days`, no `everyday_budget`).
- **Direction.** Toward our hypothesis.
- **Severity.** Fix before submission (agreed by both auditors and challengers).
- **Fix.** Define the short horizon as 30 days (the tournament month) and commit 365 and 1,825 days as the others, each with its basis, before scoring. Put first in each headline the payback in days, with its range over low, middle and high uptake and over shuttle share. Replace the uptake-0 test with: "at the low measured uptake and the 30-day horizon, the script prints the no-detour sentence for at least one pick-up point, or the pull request explains why not". Add a cost check that can fail: expected new boardings per everyday bus-km for each chosen line, next to today's weakest and median lines, with "below today's weakest line" printed when it is. Limit sentence: "Whether a detour pays depends mainly on two numbers we do not know, how many residents would use the line and for how long it runs; across the measured range the payback goes from days to years, and the running cost of the everyday line is a budget limit, not part of the net minutes."
- **Found by.** Can it say no, assumptions.

#### 8. The detour cap is said to "rarely bind"; it will probably bind

- **What.** The plan and ticket 13 say the cap rarely binds because net minutes balance the two sides. The assumptions file says the cap is "the one that most decides the result". Nothing supports "rarely". With realistic sizes, one more minute of detour at the station costs 45,000 to 90,000 fans' minutes once, while a via-hexagon with 5,000 far residents returns about 2,400 minutes a day (before the fix of finding 4), so it pays a minute back in about 19 days. At any horizon of months the PL adds detour until the cap stops it. At 15 minutes the generator's own limit stops it.
- **Where.** `docs/plan.md` lines 147 and 163. Ticket 13 (#15), line 500. `config/assumptions.yaml` lines 93-99.
- **Direction.** Toward our hypothesis: it presents the detour length as the method's result when it is mostly our chosen cap.
- **Severity.** Fix before submission (agreed).
- **Fix.** Add a column `at_cap` to `chosen_sets.csv` (chosen detour within 0.5 minutes of the cap), and flag a 15-minute detour that sits at the generator's limit. Print, per cap and horizon, the share of pick-up points at the cap. Delete "rarely binds" from plan line 147 and ticket 13, and soften plan line 163, unless the output shows it. If most detours sit at the cap, write: "Beyond a short horizon, the length of the detour is set by the cap we chose for fans (5, 10 or 15 minutes), not by the balance of minutes; this is why results are given for each cap."
- **Found by.** Can it say no; the assumptions auditor raised the same point inside its horizon finding.

#### 9. Two of the three match-day limits cannot tell a detour from the direct route

- **What.** As ticket 11 defines them, buses per hour at the stadium depend only on the fans of the pick-up point, and the hourly capacity after the match equals fans / exit window, because buses are sized to that flow (the round trip cancels). With exactly one shuttle per pick-up point, the drop-off sum and the clearance sum are the same for every choice: they pass or fail the whole problem, never a route. Only the fleet, the budget, terminal space and the per-route caps can reject a detour; if none binds and catchments do not overlap, the PL is seven separate "take the most net minutes" choices. The fleet limit runs into the baseline: direct shuttles of 6 km carrying 30,000 fans (75,000 seats x 0.4, illustration) need about 190 to 480 buses for exit windows of 2 hours down to 1 hour; the city bought 280. The exit window and the buses available will likely be "no source found", so they risk being set after the baseline is seen to fail, and the slack they leave decides how much detour passes. The 89 passengers per bus assumes full buses.
- **Where.** Ticket 11 (#13), lines 366-372. Ticket 13 (#15), lines 548-550. `docs/plan.md` line 148. `config/assumptions.yaml` lines 60-68.
- **Direction.** Toward our hypothesis if the free values are set after the baseline is seen; neutral if committed first. The report would also say chosen detours "pass the match-day limits" when two of them could not have failed.
- **Severity.** Fix before submission (agreed).
- **Fix.** Take the drop-off and clearance limits out of the PL. Report them once, as a feasibility check of the whole match-day plan, for each exit window and shuttle share, and say plainly when the direct shuttles alone need more than 280 buses. Set the fleet limit relative to the baseline: buses of the chosen set <= (1 + s) x buses of the direct set, with s = 0, 10 and 20%, committed before scoring. Add the merge test "the all-direct set is feasible in every case". In `10_stress_test.py`, print each constraint's slack and whether the PL's pick differs from the simple rule (most net minutes per pick-up point, each square counted once); report in how many cases they differ and why. If they never differ, describe the method as "we compared every rule-built candidate". Report sentence: "89 passengers per bus assumes full buses at the peak."
- **Found by.** Assumptions, names and coherence.

#### 10. One bus speed on every street

- **What.** Travel time is length / one speed for all streets. The 11 and 15 km/h are everyday speeds with stops, measured in 2018-2019, applied to a nonstop shuttle on every road class. So a detour's extra minutes are just its extra kilometres / speed. In practice the direct path uses main roads and the detour leaves them for district streets. Example: a 10 km direct path at 25 km/h against a 13 km detour with 5 km of local streets at 12 km/h is about 20 extra minutes; the model gives 12 to 16. No tested case pairs a fast direct path with slow detour legs. `km_by_road_type` is saved for each route but not used. The basis in the assumptions file says the slow value "works against our routes"; that covers the level of the speed, not the gap between road types.
- **Where.** Ticket 10 (#12), lines 297 and 303. Ticket 11 (#13), steps 5 and 6. `config/assumptions.yaml` lines 70-77.
- **Direction.** Toward our hypothesis: fans' minutes lost and the cap are understated for detours into districts.
- **Severity.** Fix before submission. One auditor rated it "state as a limit"; both challengers rated it "fix before submission", because the data for a fix already exist.
- **Fix.** Add `bus_speed_main_road_kmh` to `config/assumptions.yaml` with a basis and a modest range (for example 20 to 30 km/h on match day). Use it for trunk, primary and secondary roads, and 11 or 15 km/h elsewhere. Recompute direct and detour minutes from `km_by_road_type`, with no rerouting. Run it as one stability case and report which detours fail the cap only under it. Correct the basis sentence. If not done, limit sentence: "We time every street at the same bus speed; detours run partly on local streets that are slower than the main roads of the direct route, so the extra minutes we count for fans are probably too low."
- **Found by.** Can it say no, assumptions.

#### 11. The "before" network uses the 2019 fleet; the new line gets a headway we choose

- **What.** The saving is "today minus after". Today's waits come from headways estimated from the 190 vehicles of 2018-2019, although 280 buses were bought in 2025 (about 47% more); if they run, today's waits and every saving are overstated. The study the project cites gives each line's headway directly, so the estimate is not needed for lines in the study (finding 21). A new everyday line gets a "design range" headway with no value yet. If it is shorter than the estimated one, the new line "saves" minutes for people who already have a stop, only because we gave it more buses, and those buses enter only as a budget limit. The slow speed lengthens today's estimated headways but not the design one. The rapid-bus line and line 19 get no headway in the journey-time network. Run B extensions and reroutes keep the old headway while Run A's lines get the design headway.
- **Where.** Ticket 12 (#14), lines 406, 421, 436-440. Ticket 13 (#15), criterion 11, line 511. Ticket 19 (#26), lines 931 and 952. `docs/bus-data-check.md` line 49.
- **Direction.** Toward our hypothesis.
- **Severity.** Fix before submission (agreed).
- **Fix.** In ticket 12: (1) Build the "before" network as the 2030 reference (today's lines plus the rapid-bus line and line 19, each with a stated headway) and use it on both sides of the subtraction. Use the study's stated headway per line; keep the fleet-based estimate only for lines not in the study. (2) Add `existing_headway_factor` with values 1 and 190/280 (about 0.68), run both as cases and count them in the stability count. (3) Give new lines, extensions and reroutes the median headway of today's urban lines, computed at the same speed as the line compared, so Run A and Run B lines get the same frequency; report shorter design headways as separate cases with their extra buses. (4) Split residents' minutes saved into squares that had no stop and squares that already had one. If (2) is not run, limit sentence: "Waiting times on existing lines are estimated from the 2019 fleet of 190 buses; the 280 buses bought in 2025 would shorten them and reduce the minutes saved we report."
- **Found by.** Can it say no, assumptions.

#### 12. The saving cap has no value and stands in for grand taxis

- **What.** Today's journey for a resident far from a stop is modelled as a long walk, a wait and a ride. The plan itself says these residents probably use grand taxis, so the saving is measured against a journey few people make. `saving_cap_minutes` is the only correction. Where it binds, which is likely in exactly the desert squares, residents' minutes are proportional to it. It has no value, no range and no role, and it is not in the plan's list of judgement values reported one by one. It can change whether a detour is picked, so it is an "order" entry.
- **Where.** Ticket 12 (#14), lines 420 and 440. `docs/plan.md` lines 207 and 241.
- **Direction.** Toward our hypothesis.
- **Severity.** Fix before submission (agreed).
- **Fix.** Before scoring, give it two or three values (for example 10, 15 and 20 minutes), role "order", each with a basis in the walk-and-wait times of far squares or a typical grand-taxi trip. Add it to the plan §6 list of values reported one by one. Lead with the lowest. Add to the daily scores the share of residents' minutes from squares where the cap binds. Limit sentence: "Minutes saved are measured against the formal bus network only. Residents who use grand taxis today would save less, possibly nothing. The saving cap limits this but does not remove it."
- **Found by.** Assumptions.

#### 13. The centre and the station are both destinations and pick-up points

- **What.** Savings are averaged over three destinations with weights we choose: the city centre, the station and job zones. The centre and the station are also where shuttles start, so an everyday line made from a shuttle ends exactly at a scored destination, and journeys are limited to one change. The station's weight has no basis; only the job-zone weight is given two values. Job zones are ranked by modelled jobs (commune totals spread over OSM industrial outlines by area). The 45-minute count is one threshold, but it is reported only and cannot pick routes.
- **Where.** Ticket 12 (#14), lines 422-424 and 437.
- **Direction.** Toward our hypothesis for the station and centre part (detour against direct inside Run A); neutral for the rest.
- **Severity.** Fix before submission (agreed).
- **Fix.** Report minutes saved per destination next to the weighted figure (the journey times already exist). Add a case with the station weight at 0, counted in the stability count. Report jobs and services within 30, 45 and 60 minutes. Limit sentence: "The centre and the station are both destinations and shuttle pick-up points, so the saving of an everyday line that ends there is partly built in. We show results without the station. Job zones are placed from HCP commune totals spread over OpenStreetMap industrial outlines by area, not from counted jobs."
- **Found by.** Assumptions.

#### 14. The setting of the headline sentence is not fixed

- **What.** Results are promised per detour cap and per horizon. The headline also gives minutes saved, net minutes and payback, which depend on growth, speed, uptake, shuttle share, origin split, headway, saving cap and destination weights. Ticket 13 says "central values" once without defining them, and "central" has no meaning for two-value entries. If the setting is picked after the results are seen, the headline will be the flattering one.
- **Where.** Ticket 13 (#15), steps 6 and 7, lines 596-597. `docs/plan.md` line 199.
- **Direction.** Toward our hypothesis.
- **Severity.** Fix before submission (agreed).
- **Fix.** Before any route is scored, mark in `config/assumptions.yaml` a `headline: true` value for each entry that is not a judgement value, on the side that works against detours: growth pace 0, the slow speeds, shuttle share 0.6, low uptake, the lowest saving cap, the cautious end of matches and headway, one stated origin split and destination weights. The detour cap and horizon stay out and are reported one by one. Ticket 13 then defines "central values" as these, prints each headline with the minimum and maximum of each number over all sets, and the report cites the commit. If the cautious setting returns "no detour", that is the headline.
- **Found by.** Assumptions.

#### 15. Growth to 2030 sizes every headline number, and its top value doubles Gueznaia again

- **What.** The rates are HCP's; continuing them is our choice. Gueznaia grew 14.2% a year (23,475 to 88,673). At pace 1 it reaches about 197,000 in 2030 (x 2.22), at pace 0.5 about 134,000. Its grid cells are already multiplied by 3.72 to reach HCP's total, so one resident of the satellite grid counts as about 8 residents of 2030. Laaouama grows about 9% a year. The zero-growth limit stops growth from creating a pick, but growth enters only the stability count, so the headline numbers come from the central value (0.5). Commune limits were not checked between the two censuses. New residents are placed on today's cells; that avoids circular reasoning, and its direction is unclear.
- **Where.** `config/assumptions.yaml` lines 121-130. `data/raw/hcp/rgph2014_zones.csv`. Pull request #24. `config/sources.yaml` line 68.
- **Direction.** Toward our hypothesis: the fastest-growing zones are where most far residents live.
- **Severity.** Fix before submission. The auditor rated it "state as a limit"; the challenger raised it, because its own fix changes the headline value and the plan's rule puts baselines on the cautious side.
- **Fix.** In ticket 13, give every headline at growth pace 0, with 0.5 and 1 beside it. Add to the limits: "Growth to 2030 continues each zone's own 2014-2024 HCP pace, in part or in full. At full pace Gueznaia (14% a year) more than doubles again and Laaouama grows by two thirds. We did not check that commune limits were the same in both censuses. New residents are placed where today's residents live." Look for an HCP projection for Tanger-Assilah and compare.
- **Found by.** Assumptions.

#### 16. The airport pick-up point is our own addition, with a share never varied

- **What.** Six of the 7 pick-up points ran in 2025; the airport did not. Its share is 0.10 in all three origin splits, the only one never varied. It sits next to the stadium and Gueznaia, so its detours are short, and Gueznaia is where the population grid is weakest. In the auditor's trace, airport detours pay back in 24 to 41 days at the middle uptake. If the headline detour starts at the airport, it rests on an anchor and a share we chose. Correction from the challenge: the airport is not always the point with the fewest fans; if a group's share is split equally among its points, centre and park-and-ride points have less in the "by rail" split. How a group's share is split among its points is written nowhere.
- **Where.** `config/assumptions.yaml` lines 37-49. Ticket 13 (#15), lines 510 and 519; ticket 03 (#5).
- **Direction.** Toward our hypothesis: an extra pick-up point can only add detour options.
- **Severity.** Fix before submission. Two findings are merged: one was confirmed as "state as a limit", the other as "fix before submission". We use the higher one, since the check is one more solve per cap and horizon.
- **Fix.** For each cap and horizon, solve Run A again without the airport pick-up point (no airport shuttle at all; a share of 0 would make its detour free) and count it as one case in "X of N". Raise the airport share in one split, for example to 0.20. Write the within-group split rule into the file. If the headline route starts at the airport, the headline says this pick-up point had no shuttle in 2025. Limit sentence: "The airport shuttle is our own addition to the 2025 design, and its share of fans is our assumption."
- **Found by.** Can it say no, assumptions; the data auditor raised it with finding 6.

#### 17. "Who gains" cannot discriminate and is partly circular

- **What.** Criterion 7 gives the share of minutes saved in zones above the median for slum housing, illiteracy or unemployment. With 7 zones and an "or" over three indicators, 5 zones qualify: 964,735 of 1,395,900 residents, 69%. A line placed at random by population already scores about 69%. Bni Makada and Médina sit exactly on the unemployment median (14.8); if "at or above" counts, Médina joins and the share is 94%. The tie rule is not written, so it could be chosen after the results. Slum housing runs from 0.1% to 0.9%, so its split rests on a tenth of a point. Bni Makada is above the median on two indicators, so any route saving minutes only there scores 100%. The same three rates are clustering inputs, which place the via-points. Gueznaia, with about a quarter of the residents far from a stop, is below the median on all three. The fair comparison is the share of far residents in those zones: about 45% with "strictly above", about 74% with "at or above".
- **Where.** Ticket 13 (#15), criterion 7, line 505. `docs/plan.md` lines 49 and 152. `data/raw/hcp/rgph2024_zones.csv`.
- **Direction.** Toward our hypothesis.
- **Severity.** Fix before submission (agreed by three auditors and their challengers): it is reported only, not in the objective.
- **Fix.** Compute one share per indicator (illiteracy, then unemployment), never the union. Drop slum housing. Write the tie rule before scoring ("strictly above the median of the 7 zones") and report "at or above" as a sensitivity. Print each share next to the share of all residents and the share of far residents living in those zones, and next to Run B's value. Keep the zone rates out of the clustering (finding 3). Merge test: a route whose minutes are spread like far residents gets a ratio of 1. Limit sentences: "HCP publishes these rates for 7 zones only; we can say which zones gain, not which households inside a zone gain." and "Gueznaia, where about a quarter of the residents far from a stop live, is below the study-area median for unemployment, illiteracy and slum housing; at zone level, HCP data does not show that the largest area far from a stop is a deprived one."
- **Found by.** Can it say no, assumptions, names and coherence.

#### 18. Via-points are picked and scored on the same unvalidated grid, before line 19 is in

- **What.** Via-points are the most populated hexagons of each desert on the GHS-POP grid, which is not validated at 100 m (median error 20% at arrondissement scale). The same grid then scores them. Picking the top values of a noisy surface and scoring on that surface overstates the benefit; the fans' side does not come from the grid. The second population pattern that ticket 13 relies on does not exist (finding 26). Separately, by a rough count Gueznaia and south-west Médina hold about two thirds of the residents more than about 10 minutes from a stop, and the largest pockets lie north of the stadium and toward the airport: the area the study gives to line 19, missing from OSM. Tickets 06 to 08 read today's stops; ticket 19 asks only 06, 10 and 12 to switch and says to do line 19 last if time is short.
- **Where.** Ticket 08 (#10), lines 169 and 178. Ticket 19 (#26), line 954 and step 7. `docs/plan.md` line 244. `docs/bus-data-check.md` line 25.
- **Direction.** Toward our hypothesis.
- **Severity.** Fix before submission (agreed).
- **Fix.** (1) Add #26 to the "Needs" of tickets 06, 07 and 08; rerun deserts and via-points once line 19 and the rapid-bus stops are in. Replace the ticket 19 note with: "If line 19 cannot be drawn, every route result is also given without the desert hexagons within 1 km of the stadium-airport-Gzenaya corridor, and the report states the omission." (2) Add a case to ticket 13 step 6: multiply each hexagon's residents by a random factor whose spread matches the 20% error (fixed seed, about 50 draws, totals rescaled to HCP's), rerun ticket 08 step 5 and ticket 13, and report how often the same routes are picked and how much their residents' minutes drop. Show the via-point hexagons' residents separately. Limit sentence: "Routes are aimed at the places our population grid shows as most populated; the grid is not validated below the arrondissement, so the residents reached by a chosen route are probably overstated."
- **Found by.** Can it say no.

#### 19. The satellite check of 5 hexagons cannot fail

- **What.** The 5 hexagons are the desert hexagons with the most residents. The grid is built from buildings seen by satellite, so its fullest hexagons will show buildings: that half of the test repeats the input. The other half, "no bus stop in view", asks imagery for something it does not show, so it passes whatever the truth; it is the half that would catch a stop missing from OSM. The checker knows each hexagon is a desert, there are no controls, and passing is a merge condition. The spec asked for 10 hexagons checked on imagery and against the operator's line maps. Even 4 of 5 passes would happen a third of the time if only 60% of hexagons were real (0.34; 0.19 at 50%); 5 of 5 gives a 95% lower bound of 55%.
- **Where.** Ticket 09 (#11): goal, step 2, first merge test (`tickets.txt` lines 207, 223, 230). `docs/plan.md` line 40. `docs/spec.md` lines 138 and 215.
- **Direction.** Toward our hypothesis: a pass would be shown as validation.
- **Severity.** Fix before submission (agreed).
- **Fix.** Remove the 4-of-5 merge condition. Keep the top 5 only as a check that they are housing, not industrial land. Add 10 desert hexagons drawn at random with a fixed seed and 5 non-desert ones, shuffled and judged by a teammate who is not told which is which. Check stops against the per-line stop figures in the study, not against imagery. Record the imagery date and source, and report the counts with the 95% interval whatever they are. Sentence: "Of 10 hexagons drawn at random from those we call far from a bus, X are housing on imagery of [date] and Y have no stop of any line in the operator's study within 500 m; this checks the data behind the desert label, not how often buses come."
- **Found by.** Data and validation; the can-it-say-no auditor raised the same point inside finding 18.

#### 20. The second stop definition drops lines by their name, not by how often they run

- **What.** Ticket 06 computes a second headline "without stops whose lines all start with LI or I", on the grounds that regional lines are weak service of unknown frequency. The study gives every line's frequency and contradicts the rule. By the auditor's run, of the 42,228 residents that this definition adds beyond 10 minutes, 60% come from dropping stops of I9, I2 and I3, which run every 28, 35 and 40 minutes (I9 carries 172,700 passengers a month and runs to Gzenaya, the Free Zone, the airport and the stadium). About 28% come from LI18, LI19 and LI24, which are not in the study, and only 12% from regional lines that really are infrequent. Urban lines every 60 to 75 minutes are kept. The rule makes 74% of Gueznaia's residents fall beyond 10 minutes, against 33% under the first definition: residents beyond 10 minutes go from 91,820 (6.6%) to 134,048 (9.6%). It is also counted as a case in "same pick in X of N".
- **Where.** Ticket 06 (#8), step 1 and the note of 7 Dec. `docs/bus-data-check.md` lines 39-43. Ticket 13 (#15), step 6.
- **Direction.** Toward our hypothesis: it creates a desert next to the stadium.
- **Severity.** Fix before submission. The auditor rated it blocking; the challenger lowered it, because the first definition does not depend on it and `04_walk_access.py` is not written.
- **Fix.** Before script 04: type the study's headway and service hours for all 44 lines, with page numbers, into `data/raw/trackbest_lines.csv`. Replace the second definition with a rule on service level: a stop with at least one line running at least every 60 minutes, with the basis for 60 in `config/assumptions.yaml`, and the 30-minute variant beside it (the auditor has already seen both results: 7.2% and 12.1% beyond 10 minutes, so both must be reported). Keep lines missing from the study, shown separately. Keep the first definition as the headline. Count the service-level definition, not the prefix rule, in "X of N". Correct `docs/bus-data-check.md` line 41 and ticket 12 step 1 (finding 21).
- **Found by.** Data and validation.

#### 21. The bus data check contradicts the study it cites

- **What.** (1) It says no source gives frequencies; the study gives service hours and frequency for 43 of its 44 line descriptions, and stop counts. The limit sentence prepared for the report is therefore false. (2) It lists line 19 as missing and LI19 as an unexplained extra without linking them: OSM's "LI19 Boukhalef-Ibn Batouta" runs from the Ibn Batouta new town through El Hajriyine and the Free Zone, 38 of its 43 stops are in Gueznaia, and it passes about 15 m from a stop named "L19 Amendis". It is very probably line 19 cut back at Boukhalef; only the Boukhalef-stadium-Castilla leg is missing. (3) It says L9's stops are there; the L9 route has none. (4) It counts L4 as present; OSM has 3 or 4 of its 16 stops. I15 runs outside the study area, so "missing" means nothing for it. The 42-of-44 comparison was done once by hand.
- **Where.** `docs/bus-data-check.md` lines 7, 25-29, 33, 41, 97. Ticket 19 (#26), step 4. Pull request #22.
- **Direction.** Unclear.
- **Severity.** Fix before submission (agreed): a juror who opens the study would see the contradictions.
- **Fix.** Rebuild sections 1, 2 and 6 of `docs/bus-data-check.md` from a committed script that compares, per line, number, length, stop count, headway and service hours, flags lines where OSM has under half the study's stops (L4, L9), and marks I15 as outside the area. Say that LI19 is line 19 cut back at Boukhalef; change ticket 19 step 4 to draw only the missing leg, after checking whether another line already covers it, and treat LI19's stops as line 19 stops. Change ticket 12 step 1 to use the stated headways. Replace the limit sentence with: "Bus frequencies are known only for 2018-2019, from the operator's data in the 2018-2019 line study; we do not know today's frequencies."
- **Found by.** Data and validation.

#### 22. The 2030 stops may never reach the headline

- **What.** Ticket 19 builds `bus_stops_2030.parquet` so that deserts are not overstated and makes the rapid-bus line part of the main case. But tickets 06, 07, 09 and 12 still list `bus_stops.parquet` as their input; only a note in ticket 19 asks owners to switch, and it names 06, 10 and 12, not 07 or 09. Ticket 06 also keeps only stops "on at least one line", read from the column `lines`; ticket 19 gives added stops a `source` column but no `lines` value, so they would be dropped even if the right file were read. As written, the headline and the deserts come from the network without the rapid-bus line.
- **Where.** `tickets.txt` lines 63 and 76 (ticket 06), 113 (ticket 07), 212 (ticket 09), 406 (ticket 12), 917 and 930-931 (ticket 19).
- **Direction.** Toward our hypothesis.
- **Severity.** Fix before submission. One of the two auditors rated it blocking; both challengers rated it "fix before submission".
- **Fix.** In ticket 19, give every added stop a `lines` value (`19` for line 19, `BHNS` for rapid-bus stations); neither starts with LI or I, so both stop definitions keep them. Add a merge test that the count per `source` survives ticket 06's filter. Point tickets 06, 07, 09, 10 and 12 at `bus_stops_2030.parquet`. Report the headline for today's mapped network and for the 2030 main case, printing stops per `source` for each. Add "with and without the rapid-bus line" to the stability cases in plan §6.
- **Found by.** Data and validation, names and coherence.

#### 23. The problem statement names districts the data do not point to

- **What.** The plan's headline is pre-written as a share "in Bni Makada"; the abstract sent to HCP names Bni Makada and Charf-Mghogha as districts that grew without buses and promises "tens of thousands of residents" a daily line. On the project's tables (walking network, stops on a line), 91,820 residents (6.6%) are beyond 10 minutes. Gueznaia (29,054) and Médina (28,112) lead; Bni Makada has 17,784, which is 3.1% of its own residents. By straight line, 86,284 (6.2%) are beyond 500 m and 50,773 (3.6%) beyond about 10 minutes. Bni Makada leads only at the 5-minute threshold (375 m), where 38% of the whole city counts as far. Its gap is stops per resident (2.6 per 10,000 against 5.8 to 7.5 elsewhere), which a distance measure cannot see. Mghogha grew 25.6%, less than Médina (42.9%); the fastest-growing commune is Gueznaia (+278%). With one picture of the network, the claim that it "did not follow" growth cannot be tested. One via-hexagon reaches at most about 8,500 far residents. Ticket 06's merge test is neutral ("the zone with the most"), but the template, the spec and the README were not changed.
- **Where.** `docs/plan.md` line 15. `docs/spec.md` lines 20 and 29. `README.md` line 5. Ticket 06 (#8), merge tests.
- **Direction.** Toward our hypothesis.
- **Severity.** Fix before submission (agreed by three auditors and their challengers).
- **Fix.** Change plan line 15 to "N residents (X% of 1,395,900) live more than 10 minutes' walk from a bus stop; most of them in [zone printed by 04]; highest share in [zone printed by 04]", and add the highest-share zone to ticket 06's merge test. Report 5, 10 and 15 minutes side by side, label 5 minutes as the strict threshold, and give each with and without Gueznaia. Say that in Bni Makada the gap is stops per resident, not distance. Rewrite the spec hypothesis and README in the present tense ("in 2024, N residents live more than 10 minutes' walk from a mapped bus stop; most are in ..."), drop Charf-Mghogha as a fast-growing periphery, and give "tens of thousands" only as the hypothesis, followed by the number the route step prints. If that number is a few thousand per detour, say this part of the hypothesis was not borne out. Limit sentence: "We have one picture of the bus network, so we cannot show that it grew more slowly than the city; we show only where residents are far from a stop today."
- **Found by.** Can it say no, data and validation, names and coherence.

#### 24. "With and without Gueznaia" is promised in the plan and required by no ticket

- **What.** The plan handles its weakest zone by promising every headline with and without it, and with and without the industrial-land rule. The word Gueznaia appears in no ticket, and no merge test carries either comparison. The plan also understates the dependence: Gueznaia is 32% of the 10-minute headline under the first stop definition and 49% under the second, and 58% and 74% at 15 minutes. Without Gueznaia, 0.8% of the other residents are beyond 15 minutes. Its cells are multiplied by 3.72 after the industrial-land rule, not "doubled". One hexagon, half on the Gueznaia industrial outline, carries about 12% of the 10-minute headline. The airport pick-up point the team added is in Gueznaia.
- **Where.** `docs/plan.md` lines 245-246. Tickets 06, 08, 13 and the report tickets (#8, #10, #15, #18, #19).
- **Direction.** Toward our hypothesis, through how the route step uses Gueznaia.
- **Severity.** Fix before submission (agreed).
- **Fix.** Ticket 06: the pull request prints the headline at 10 and 15 minutes, for both stop definitions, as computed, without Gueznaia, and without the industrial-land rule (rerun with the rule off, not adding residents back). Ticket 13 step 6: two stability cases, Gueznaia's squares given zero saving, and the population built without the rule; if no detour stays positive without Gueznaia, the headline sentence says so. Ticket 08: print desert residents and via-points per zone and flag every via-point in Gueznaia. Report tickets: every headline number has its "without Gueznaia" companion. Correct plan line 246.
- **Found by.** Data and validation.

#### 25. The population check that can fail leaves out the three communes

- **What.** The check predicts each of the 4 arrondissements from their joint total. The three peri-urban communes are not in it, although they hold 8.8% of residents, about a third of those far from a stop, and are where the raw grid is furthest from HCP. "A median 20%" is the median of four values, the mean of the two middle ones. The pass mark was set in advance and missed, which is to the team's credit. Run on all 7 zones with the industrial-land rule, the errors are +17.6, -6.7, +42.3, -23.6, -68.3, +84.0 and -28.4%: median 28.4%, and 162,432 residents (11.6%) in the wrong zone.
- **Where.** `scripts/03_population_grid.py` lines 62 and 244-265. `docs/plan.md` line 244. `docs/spec.md` line 213. Ticket 16 (#18).
- **Direction.** Unclear.
- **Severity.** Fix before submission (agreed).
- **Fix.** In step 8 of script 03, add a second check that predicts all 7 zones from their joint total, using the same weights, and write each zone's error to `population_check.csv`, with the range, the median and the share of residents in the wrong zone. Keep the 4-zone figure as the test set in advance. Report sentence: "Tested on all seven HCP totals, the grid puts between 7% and 84% too many or too few residents in a zone, 11.6% of all residents in the wrong zone; it is weakest in the three peri-urban communes, which hold 9% of residents but about a third of those we count as far from a stop." Replace "about a third" with the figure from `access_by_zone.csv` once it exists.
- **Found by.** Data and validation.

#### 26. The headline is one point in a wide range, and the promised second pattern does not exist

- **What.** The 100 m pattern is unvalidated, so the count of residents far from a stop depends on which pattern spreads HCP's totals. The auditor tried four other patterns with the same totals: residents beyond 10 minutes run from 91,820 with the project's grid to 132,955 (half grid, half street junctions), 174,091 (street junctions) and 231,852 (even over inhabited cells, an upper bound). The project's pattern gives the lowest count, so it does not flatter the hypothesis, but a single figure claims a precision the data lack. Under the project's own pattern Gueznaia and Médina are within about 1,000 residents, and under every other pattern Médina leads, so "the zone with the most" is fragile. Ticket 13 and plan lines 46 and 201 wait for "the second population pattern once ticket 02 provides it"; ticket 02 is closed and provides none.
- **Where.** `scripts/03_population_grid.py` lines 225-226. Ticket 13 (#15), step 6. Ticket 06 (#8), last merge test. `docs/plan.md` lines 46 and 201.
- **Direction.** Against our hypothesis (the chosen pattern is the cautious one).
- **Severity.** Fix before submission (agreed).
- **Fix.** In ticket 06, add `population_even`: each zone's HCP total spread evenly over its non-industrial cells with grid residents, built from columns already saved. Report counts at 5, 10 and 15 minutes under both patterns and both stop definitions, with the even spread labelled an upper bound. Quote the headline lowest first, for example "about 92,000 residents (6.6%) beyond 10 minutes with the GHS-POP 2020 pattern, up to about 232,000 if each zone's residents were spread evenly over its inhabited cells". Do not name a single "zone with the most" for the first definition; say "Gueznaia and Médina, about equal". Pass the second pattern to ticket 13 step 6 and fix plan lines 46 and 201.
- **Found by.** Data and validation.

#### 27. The walking-time fallback halves the headline

- **What.** The plan and ticket 06 allow straight-line distance x 1.3 if the network is too slow. On the 30 Nov tables the network gives 115,265 residents beyond 10 minutes (8.3%) and the fallback 63,242 (4.5%). The 1.3 factor is below the measured ratio of network to straight-line distance in every zone (1.40 to 1.46, and 1.71 in Gueznaia), so the fallback is too low everywhere. In Gueznaia, 20,503 of its 49,822 far residents fall within 10 minutes by the fallback. The auditors could not tell real barriers (motorway, railway, airport) from streets missing in OSM; if new districts are under-mapped, the network method inflates the headline where the grid is weakest.
- **Where.** `docs/plan.md` lines 37 and 254. Ticket 06 (#8), line 99.
- **Direction.** Toward our hypothesis (missing streets make walks look longer).
- **Severity.** Fix before submission. The auditor rated it "state as a limit"; the challenger raised it, because it touches the project's main number and the fix is a column.
- **Fix.** In `04_walk_access.py`, also save `walk_min_straight`, using straight-line distance x a detour factor measured from the network (the resident-weighted median ratio outside Gueznaia, about 1.44), not 1.3. Print residents beyond 10 minutes under both methods, per zone and in total. In plan §8, replace "x 1.3" with that factor, or label 1.3 a lower bound. Limit sentence: "Walking times follow OpenStreetMap streets. In Gueznaia, walks by street are 1.71 times the straight line, against about 1.44 elsewhere. That gap may come from real barriers (motorway, railway, airport) or from streets missing from the map, and we cannot tell which. If Gueznaia's streets were as direct as elsewhere, the number of residents beyond 10 minutes would fall from N to M."
- **Found by.** Names and coherence.

#### 28. The numbers cannot be rebuilt from a clean clone, and the bus file is older than it says

- **What.** The stored bus file says its OSM data stop on 24 July 2026, while `config/sources.yaml` says it was pulled on 30 Nov; `osm_download()` takes the first answer from three public servers without checking its age. The industrial outlines in the same run are from 8 Dec, so two OSM layers of different dates are mixed. Two teammates already got different figures from different download days (94,723 against 95,113 residents beyond 500 m). 58 of the 99 route relations were last edited in 2026, some after July. Script 02 stops unless it finds exactly 50 line numbers and at least 900 stops, so a later download can halt a fresh run. Data are gitignored; the hand-typed inputs of ticket 12 (study values per line, the business census) cannot be committed under `.gitignore` and `check_repo.py`. The HCP 2024 file was read off the screen, and its only check is a total typed from the same screen. The walking network is cached in `data/processed`.
- **Where.** `data/raw/osm_bus.json` (header). `config/sources.yaml` lines 9-15 and 20. `scripts/common.py` lines 27-31. `scripts/02_bus_network.py` lines 147-152. `scripts/check_repo.py` lines 14-22 and 105-106. `.gitignore`. `docs/team-rules.md` lines 17 and 30. Ticket 12 (#14), lines 408-409. Ticket 15 (#17), line 705. Pull request #24, second review, note 1.
- **Direction.** Unclear.
- **Severity.** Fix before submission (agreed by both auditors and challengers).
- **Fix.** (1) In `osm_download()`, read `timestamp_osm_base` from every answer; reject one more than 7 days older than the run date and try the next server. Store that date and write it in `config/sources.yaml`. Re-pull the bus file. (2) Freeze one set of downloads for the report (OSM pulls, `walk_network.graphml`, the GHS tiles or their exact URLs), with dates and SHA-256 checksums in `config/sources.yaml`; hand it in with the dataset; make the scripts load the frozen copy when present. (3) Replace the hard-coded "exactly 50 lines" and "at least 900 stops" with a comparison to the counts stored at freeze time, with a stated tolerance. (4) Allow the two hand-typed files of ticket 12 in `.gitignore`, `check_repo.py` and `team-rules.md`, with page numbers in a column. (5) Have a second teammate re-read the HCP 2024 figures on the platform and log it in a pull request. Limit sentence: "OpenStreetMap changes daily; all figures use our download of [date] (checksum in config/sources.yaml), supplied with the dataset; a fresh download may give slightly different counts."
- **Found by.** Data and validation, names and coherence.

#### 29. The review rule was not followed, and the docs give stale dates and roles

- **What.** The team rule says whoever merges is never the author. Seven of the eight merged pull requests (#1, #2, #21, #22, #23, #28, #29) were merged by their author with no review on record, including the assumptions table (#23) and the rewrite of the route method (#29), merged 12 minutes after opening though its text says it is "for the bias auditor to approve and merge". The one reviewed pull request (#24) was merged two minutes after approval although its review says the bias auditor's sign-off was still needed. The "bias auditor" role is in no team document. The README, plan, team rules and tickets still give 4 Dec as the deadline; the plan opens with "Nothing is built yet" and lists three people with part C unassigned. Issue #30 says tonight's pull requests are reviewed by one person. Correction from the challenge: script 02 has now run on two systems (Linux and macOS).
- **Where.** `docs/team-rules.md` lines 9, 39, 46, 52. `docs/plan.md` lines 1, 3, 54-58, 79. `README.md` lines 14-18 and 84. Pull requests listed above. Issue #30.
- **Direction.** Unclear: no estimate depends on it, but the files that drive route scoring were written and merged by one person.
- **Severity.** Fix before submission (agreed).
- **Fix.** Update the deadline, status date, opening line and team table in the three documents; add the bias-auditor role to `team-rules.md` or stop using it. Before routes are scored, a teammate other than the author reviews `config/assumptions.yaml` and plan §6, recorded as a GitHub review. A teammate other than the author reruns the line comparison from a script with the study open (finding 21). No more self-merges. Do not claim second-person review anywhere. Limit sentence: "The assumptions table and the route method were written and merged by one team member without a second reviewer; they were audited afterwards by AI agents (docs/audit.md, issue #25)."
- **Found by.** Data and validation, names and coherence.

#### 30. "Same pick in X of N cases" has no defined N

- **What.** The README and the assumptions file say 54 cases. One of the four entries behind 54, the walking threshold, no longer scores routes, so it triples the count without testing anything. The detour cap is also inside the 54, though the plan reports it one value at a time, so the N in each headline is undefined. The wider candidate set counts as one case, so if it changes the pick that shows as one miss among dozens. With the entries the tickets add, the full product built by `common.assumption_sets()` is about 70,000 sets, while `check_repo.py` refuses more than 2,000, and tickets require it to pass. That pushes authors to mark new judgement values "fixed", which shrinks the stability check.
- **Where.** `config/assumptions.yaml` line 11. `README.md` line 73. `scripts/common.py` lines 63-74. `scripts/check_repo.py` lines 74-75. `docs/plan.md` lines 201 and 220. Ticket 13 (#15), line 596.
- **Direction.** Toward our hypothesis: it inflates apparent stability.
- **Severity.** Fix before submission (agreed).
- **Fix.** Take `walk_threshold_minutes` out of the "order" role. Define N in ticket 13 for one detour cap and one horizon (the other "order" values x stop definitions x low and high uptake x matches x population pattern). Report the wider candidate set on its own line. Next to "X of N", publish `route_robustness.csv` with one row per assumption: is the pick unchanged when this varies, and if not, the net minutes lost. Remove "54" from the README and the file header and let `10_stress_test.py` print N. In `check_repo.py`, replace the 100 to 2,000 bound with a bound on cases actually solved and a check that every judgement entry has at least two values (mark them with `judgement: true`).
- **Found by.** Names and coherence; the assumptions auditor raised the check_repo part in finding 31.

#### 31. The assumptions file still describes the method of 30 Nov, and three parameters are undefined

- **What.** (a) Walking thresholds are 5, 7 and 10 minutes in the file but 5, 10 and 15 in the plan and ticket 06, which reads only the walking speed from the file, so the thresholds would be typed in the script. (b) The file says the detour cap "most decides the result"; the plan says it rarely binds. (c) `pct_without_car` and `school_age_share_of_under_15` are used by no ticket, and `pct_without_car` still triples the number of sets; `stop_spacing_m` is being replaced. (d) Script 03 types the 500 m cut-off (`FAR_M`). (e) The route generator places stops and variants by "residents not yet near a stop" and ticket 12 measures uptake "within the walking threshold", neither naming a value. (f) `origin_split` gives shares for 4 groups while the method has 7 pick-up points; how a group's share is divided is written nowhere, and ticket 03 does not ask for each point's group. (g) The two fan-zone sites ticket 03 collects are used by no later ticket.
- **Where.** `config/assumptions.yaml` lines 11-13, 37-49, 97-99, 101-105, 115-119, 132-144. `docs/plan.md` lines 107, 147, 220. `scripts/03_population_grid.py` line 63. `tickets.txt` lines 22-23 and 65 (tickets 03, 06), 308-311 (ticket 10), 365 (ticket 11), 447 (ticket 12).
- **Direction.** Unclear overall; the pressure to fix values in (c) and finding 30 is toward our hypothesis.
- **Severity.** Fix before submission (agreed). The auditor also listed entries with no committed value; the challenger dropped that part, since tickets 03, 10, 12 and 13 assign them and ticket 13 stops if any is missing.
- **Fix.** One pull request before ticket 12 or 13 adds entries: one list of walking thresholds in the file, read by scripts 04, 07 and 09, with a non-route role; name the threshold used by ticket 10 and by ticket 12's uptake; rewrite the header; delete or mark unused the orphan entries; reword the detour-cap basis to match the plan; move `FAR_M` into the file; add each pick-up point's group to ticket 03 and the rule that splits a group's share (for example equal shares, stated as an assumption); remove the fan-zone sites or name the ticket that uses them.
- **Found by.** Assumptions, names and coherence.

#### 32. Every method after the population grid exists only as text

- **What.** Scripts 04 to 10 are not in the repo. Walking access, hexagons, clustering, the route generator, both scores, the PL, the stability cases and the dashboard have never run on real data. Issue #30 says routes may end the night "tested on fixtures only". The plan and tickets are written in the present tense, so the report can easily describe as done what was only specified. Existing guards cover numbers (each report ticket requires a number-to-file list) but not method prose, and the rule "no route number in the report if the diagnosis is not frozen by 21:00" lives only in issue #30, which is closed before hand-in.
- **Where.** `scripts/` (only 00 to 03, `check_repo.py`, `common.py`, `run_all.py`). `README.md` lines 51 and 88. Issue #30. Report tickets 15 to 17 (#17, #18, #19).
- **Direction.** Toward our hypothesis.
- **Severity.** Fix before submission. The auditor rated it blocking; the challenger lowered it, because the README is honest about what exists and the fix is one checkbox per report ticket.
- **Fix.** Add to tickets 15, 16 and 17: "Each method this section describes names the script and the data/processed table it produced on Tangier data. A method run only on fixtures, or not run at all, appears only under 'next steps', in the future tense." Add "what we specified but did not run" to ticket 15's limits. Copy the 21:00 rule from issue #30 into ticket 17. If routes are not frozen, the report uses: "The route method is specified and tested on made-up data; it has not been run on Tangier, so this report gives no route result."
- **Found by.** Names and coherence.

#### 33. The spec and the README still describe the old method

- **What.** The README links `docs/spec.md` as the full method. The spec describes building-level population through Earth Engine, HDBSCAN, k-medoids, a LightGBM growth model, a two-objective Pareto front with OR-Tools, Gini and Lorenz curves, the top-3-in-80% rule and field counts. None was run, and two were dropped as biased (the 80% rule, the potential-users formula). It says pandana and ortools are in `pyproject.toml`; they are not. Its "why it's unusual" table calls "population from a global grid" the obvious version, which is what the project now does. Its validation table lists six checks: one missed, three cut, one weakened (10 hexagons to 5), one met. `jury-criteria.md` points to spec §11, which still claims a temporal holdout and a field check. The abstract in §0 was sent to HCP. The README describes the rule of 30 Nov (residents newly within reach, 54 cases, fan zone), uses the population wording the plan forbids ("HCP's 2024 census population on a 100 m grid"), marks the grid done without the failed check, lists a "poverty index" that `sources.yaml` says is not available, and leaves out scripts 02b and 06b. Correction: clustering (k-means) and an integer programme are still in the plan; only the named variants are gone.
- **Where.** `README.md` lines 5, 8, 66-73, 84-89. `docs/spec.md` lines 6, 17, 35-39, 117, 135, 171-179, 190-201, 211-218, 222-223, 259-263. `docs/jury-criteria.md` line 5. `docs/plan.md` line 89. `config/sources.yaml` line 15. `pyproject.toml`.
- **Direction.** Toward our hypothesis: it lends the result rigour it has not earned.
- **Severity.** Fix before submission (agreed).
- **Fix.** Put a banner at the top of the spec: "First design of 7 Nov, kept for reference. The method we ran is docs/plan.md §3 and §6. Not run: §6.1 building-level population, §6.3 k-medoids, §6.5 potential-users formula (replaced), §6.6 growth model, §6.8 Gini and Lorenz, §6.9 80% rule (dropped after review, PR #23), §6.10 field counts, and HDBSCAN in §6.2." Annotate §0, §2, §7 and §11 to match; fix line 117; point `jury-criteria.md` at a table of what ran; relabel the README link "First design (superseded; see plan.md)". Rewrite the README summary and script table from plan §6, with the population sentence "HCP 2024 totals for 7 zones, spread inside each zone by the GHS-POP 2020 pattern (checked at arrondissement scale: median error 20%, pass mark 15%, missed)"; replace "poverty index" there and in plan line 89 with the three zone indicators; drop "54" and "newly within reach"; add 02b and 06b. In the report, add a table "promised in the abstract / done / why not", including the missed population check.
- **Found by.** Names and coherence (two findings).

#### 34. Report and dashboard tickets still point to the old method

- **What.** Ticket 17 reads `route_ranking.csv`, which no ticket produces. Ticket 14 tests that "moving a slider changes the ranking", with a walking-threshold slider; there is no ranking now and that threshold no longer affects routes. Ticket 16 tells the writer to give "the comparison between the raw grid and HCP as our check of the method", a check that cannot fail, instead of the one that can and did. Ticket 15's list of limits leaves out the unvalidated 100 m pattern, Gueznaia, the OSM outlines and the 2018-2019 line list. The plan says "Same 6" features (ticket 07 has 8) and calls the same model a linear programme, an integer programme and "the PL"; with x in {0,1} it is an integer programme.
- **Where.** `tickets.txt` lines 639, 650, 660 (ticket 14), 704 (ticket 15), 729 and 735 (ticket 16), 760 (ticket 17), 120 (ticket 07). `docs/plan.md` lines 16, 39, 45.
- **Direction.** Toward our hypothesis for ticket 16; the rest would break the hand-in more than bias it.
- **Severity.** Fix before submission (agreed).
- **Fix.** Ticket 17: read `chosen_sets.csv`, `run_a_vs_run_b.csv`, `route_robustness.csv` and `route_evaluation.csv`. Ticket 14: sliders choose among computed cases (detour cap, horizon, low, middle and high uptake), no walking-threshold slider; test "the chosen set and net minutes shown change". Ticket 16: "Give the check that predicts each arrondissement from the city total, with its result from population_check.csv: median error 19.8%, pass mark 15%, missed; say that scaling each zone to HCP's total cannot test the pattern." Ticket 15: add the plan §7 weak spots to the limits test. Plan: write "integer programme" and the 8 features.
- **Found by.** Names and coherence.

#### 35. Words that claim more than was measured

- **What.** (1) "Serve" and its forms, "grew without buses", "desservir durablement" in the README, `pyproject.toml` and the spec: distance to a mapped stop says nothing about frequency or use. (2) "Transport desert" everywhere, while plan §7 says to write "formal bus access" and ticket 12 assumes these residents use grand taxis. (3) Results stated before any run: the cap "rarely binds"; "the method runs on any Moroccan city", while the scripts stop unless there are 50 lines, 7 zones and 1,395,900 residents; "solved exactly" without ticket 13's caveat "among the candidates it is given". (4) Banned words in the spec (the superlative, "residents" with the banned participle). (5) "No passenger data" in the spec, the plan and ticket 15's limits, while `docs/bus-data-check.md` says per-line passenger counts exist and ticket 12 uses them: a statistician reading our own annex would catch it. The code is clean: tickets 12, 13 and 20 test outputs and column names for the banned words, and the word list check finds none in scripts 00 to 03.
- **Where.** `README.md` line 5. `pyproject.toml` line 4. `docs/plan.md` lines 15, 17, 19, 46, 95, 147, 165, 195, 234, 243. `docs/spec.md` lines 14, 17, 27, 36, 37, 69, 113, 222, 223, 238, 249, 262. `tickets.txt` lines 157, 207, 500, 704, 969.
- **Direction.** Toward our hypothesis; the passenger-data contradiction mostly costs credibility.
- **Severity.** Fix before submission (agreed).
- **Fix.** Limited to what the jury reads (README, `pyproject.toml`, report, slides, dashboard). Replace "serve" with "put within a 10-minute walk of a formal bus stop" or "a line could run there". Keep "transport desert" only as a label defined on first use. Replace "no passenger data" with "no current or stop-level counts; per-line boardings of 2018-2019 exist and we use them", and update plan lines 46 and 243 and spec lines 37, 238 and 249. Remove "rarely binds" until the script shows it; drop "runs on any Moroccan city" unless the Tétouan run exists; add "among the generated candidates" to "solved exactly" (plan line 195). Apply the banned-word check to the README, the report and the slides. "Orienteering, solved exactly" in plan line 135 is correct on its stated reduced set and can stay.
- **Found by.** Names and coherence.

#### 36. Numbers typed by hand in the plan, the tickets and the settings

- **What.** The plan's weak-spot rows come from a one-off review, not from a script on `main`. After the industrial-land rule, Gueznaia holds 26% of the residents beyond 500 m, not "a third" (that was before the rule), and its remaining cells are multiplied by about 3.7, not "doubled"; that factor is in no table. Script 03 prints the residents far from a stop with and without the rule but does not save them. Ticket 06 says the stop definition moves the headline "by about 70%"; the auditors get roughly 26% to 59% depending on threshold, and about 46% on tonight's tables. The industrial-outline counts (35, 37, 38) cover different areas without saying so. "57 of 99 routes unbroken" is from a manual check. The 42-of-44 line comparison is documented with sources, so it does not need a script, but see finding 21.
- **Where.** `docs/plan.md` lines 227 and 244-246. `tickets.txt` lines 54, 410-411, 474, 898. `config/sources.yaml` lines 26-28. `README.md` lines 86-88. `scripts/03_population_grid.py` lines 237, 272-279, 405-409.
- **Direction.** Mixed: "doubled" for 3.7 hides how much Gueznaia relies on scaling (toward our hypothesis); "a third" and "70%" overstate fragility (cautious).
- **Severity.** Fix before submission (agreed).
- **Fix.** In script 03, add to `population_check.csv` the columns `scale_factor`, `far_500m_without_rule` and `far_500m_with_rule`, and save the far-residents table. Rewrite the Gueznaia row of plan §7 from them: "In Gueznaia, 26% of the residents more than 500 m from a stop (33% before the industrial-land rule). The grid holds less than half of HCP's population there and 44% of it sits on industrial land, so each remaining cell carries about 3.7 times its grid value." In ticket 06, replace "about 70%" with the figure script 04 writes. Label the outline counts with their area. Cite the source next to every hand figure that stays.
- **Found by.** Names and coherence.

### State as a limit

#### 37. Small rules that all lean the same way

- **What.** (a) The 24 mapped stops attached to no line are left out of both stop definitions; this can only enlarge the deserts, by about 1% of the 10-minute count (one of them is named "L19 Amendis"). (b) New lines get stops wherever they reach more residents, at least 300 m apart, while bus speed is a fixed figure with stops included, so extra stops cost no time. (c) Waiting is half the time between buses on both today's lines and new ones; this overstates waits on infrequent lines, so the saving is overstated where the new line runs more often than today's and understated where it runs less often.
- **Where.** Ticket 06 (#8), line 76. Ticket 10 (#12), line 311. Ticket 12 (#14), lines 418 and 437. Pull request #2.
- **Direction.** (a) and (b) toward our hypothesis; (c) either way.
- **Severity.** State as a limit (agreed).
- **Fix.** Limit sentence: "The 24 stops mapped without a line are not counted, which can only enlarge the deserts slightly (2.5% of stops). Stops on new lines are placed wherever they reach more residents, and bus speed is a fixed average with stops included, so extra stops cost no time. Waiting is counted as half the time between buses on both today's lines and the new ones; that overstates waits on infrequent lines." Cheap checks: print the headline with the 24 stops added, and the mean stop spacing of new lines next to today's.
- **Found by.** Assumptions.

#### 38. The stop data is the old operator's network as mapped in October 2024

- **What.** Most of the 963 stops were last edited by one volunteer, half of them before 20 Oct 2024, and every route is tagged with the old operator, Alsa. The planned limit sentence says only that today's network "may differ". Since then 280 buses were bought for a new operator, against 190 counted under Alsa, and no list of its lines is public. A larger fleet does not show that lines or stops were added; it may only add buses on the same routes.
- **Where.** `docs/bus-data-check.md` lines 33, 49, 54, 97. Ticket 19 (#26), notes. Ticket 15 (#17).
- **Direction.** Toward our hypothesis (more likely to overstate the deserts than understate them).
- **Severity.** State as a limit (agreed).
- **Fix.** Add to ticket 15's limits and to `docs/bus-data-check.md` §6: "Our stops and lines come from OpenStreetMap, mapped by volunteers mostly in October 2024 and still tagged with the previous operator, Alsa. Since December 2025 a new operator has run the buses. 280 buses were bought for it, against 190 counted under Alsa, and no list of its lines is public. The new buses may serve new lines or stops, or only add buses on the existing routes. If they added stops, fewer residents are far from a stop than we count, so on this point our figures are more likely to overstate the transport deserts than to understate them." Update line 33 of the bus data check with the October 2024 dating.
- **Found by.** Data and validation.

#### 39. The pick-up points come from the 2025 Africa Cup, and the stadium capacity is not in the repo

- **What.** Six of the 7 shuttle origins come from two press articles about free shuttles for ticket holders in 2025 (Place Faro is in one article only); the airport is our addition. A World Cup crowd may start elsewhere (port, hotels, fan zone), and no origin other than the 7 is tested. The README and spec still promise fan-zone and hotel origins. The stadium capacity, which multiplies every fan-minute, has no value and no source a week after it was due. The `origin_split` basis claims the split does not change the order of routes, which is wrong under net minutes (finding 6).
- **Where.** `docs/bus-data-check.md` lines 69-72. `config/tangier.yaml` lines 30-35. Ticket 03 (#5). Ticket 10 (#12), candidate table. `README.md` line 5.
- **Direction.** Unclear.
- **Severity.** State as a limit (agreed).
- **Fix.** Limit sentence: "The 7 shuttle origins are the 6 pick-up points of the city's free shuttles for the 2025 Africa Cup (two press articles; Place Faro in one only) plus the airport, our addition. Where World Cup fans will start (fan zone, hotels, port) is not known: we vary the share of fans at each of the 7 points over three scenarios, but we did not test any other origin." Make the README match the 7 points; drop the fan-zone sites from ticket 03 or run them as an eighth origin in one case. Record `stadium_capacity` with its source link and date before any match-day number is computed, or use a range marked "no source found".
- **Found by.** Data and validation.

#### 40. The 2020 built-up epoch is extrapolated, not observed

- **What.** The plan and the source note for GHS-BUILT-S say only the 2025 and 2030 epochs are projections. The note for GHS-POP in the same file says GHSL's last satellite image is from 2018 and the 2020 epoch is extrapolated from it. So "built-up growth 2015 to 2020" cannot see building after 2018, which matters most in Gueznaia and Laaouama, where 72% and 76% of households live in housing under 10 years old (RGPH 2024). The 2015 epoch is also modelled. The feature feeds the clustering, not the route scores.
- **Where.** `docs/plan.md` lines 39 and 93. `config/sources.yaml` lines 38-39 and 46. Ticket 07 (#9), lines 115, 120 and 125.
- **Direction.** Unclear.
- **Severity.** State as a limit (agreed).
- **Fix.** Limit sentence: "Built-up growth compares GHSL epochs 2015 and 2020, both modelled from satellite imagery whose last image is from 2018, so building after 2018 is not seen. That matters most in Gueznaia and Laaouama, where 72% and 76% of households live in housing under 10 years old (RGPH 2024)." Better, if time allows: replace the feature with HCP's zone-level share of households in housing under 10 years old, stated as zone-level. Correct the GHS-BUILT-S note in `config/sources.yaml`.
- **Found by.** Names and coherence.

---

## Questions 1 and 2

*From the "can it say no" auditor. The traces use sizes from the project's own tables and assumed values marked below; they are not project results.*

**Question 1: can the method say no?** Yes, but only in a corner our data do not pin down. The method says "no detour" at a pick-up point when the fans' minutes lost exceed uptake x horizon x residents' minutes saved a day. A concrete case: the station shuttle detoured through the south-west Médina pocket (8,489 residents beyond 500 m of a stop) adds 6.5 minutes for 9,000 fans per match, so 292,000 fans' minutes over 5 matches. It returns about 407, 4,075 or 13,582 residents' minutes a day at the low, middle and high measured uptake, so it pays back in 718, 72 or 22 days. At a 30-day horizon and low uptake, the method picks the direct route there. But a via-point almost on the direct path (0.6 extra minutes, in Bni Makada) pays back in 98 days even at low uptake. So "no detour at every pick-up point" needs roughly the lowest uptake and a horizon under about 3 months, or the middle uptake and a horizon under about 10 days. At a one-year horizon some detour is picked in every uptake case traced. The traces use the doubled uptake of finding 4; fixing it doubles every payback, which widens the corner but does not remove the pattern. The only test the tickets give ("uptake = 0") passes by arithmetic, and ticket 08's "5 to 8 desert centres" forbids the case of no deserts (finding 3). So the answer rests mainly on uptake and horizon, which are assumptions, not data (finding 7).

**Question 2: is the baseline treated the same?** Partly. The direct route is the fastest path on the same network, at the same speed, with the same fans as every detour, and its everyday version is scored by the same rules (see "What holds up"). But four things tilt the comparison: the usual approach is set to zero and Run A can always fall back on all-direct, so Run A is never below it by definition; "direct shuttle plus the same everyday line" is in neither run, and it would match or beat every detour (finding 2); criterion 6 read literally can remove the direct route (finding 1); and one speed on every street understates what a detour costs fans (finding 10). The direct route can come out on top at one pick-up point, but the headline comparisons are decided by definitions, as table 2 shows.

**Table 1. The PL traced with numbers of realistic size**

Assumed for the trace: 75,000 seats and 5 matches (ticket 03 has fixed neither), shuttle share 0.4, balanced origin split, detour on the way in only, 15 km/h, straight line x 1.3, anchor coordinates placed by the auditor (the config still has nulls), 8 minutes saved per trip for the residents beyond 500 m of a stop in the via hexagon only, 2 trips a day as in ticket 12. Uptake: 0.003 (line 13), 0.03 (average urban line), 0.10 (line 20) = study passengers / residents within 400 m of the line's stops.

| Pick-up point (fans per match) | Via hexagon (residents beyond 500 m of a stop) | Extra minutes per fan | Fans' minutes lost, 5 matches | Residents' minutes a day, uptake low / mid / high | Payback in days, low / mid / high | PL pick at 30 days | PL pick at 365 days |
|---|---|---|---|---|---|---|---|
| Station (9,000) | South-west Médina (8,489) | 6.5 | 292,000 | 407 / 4,075 / 13,582 | 718 / 72 / 22 | direct / direct / detour | direct / detour / detour |
| Station (9,000) | Bni Makada, almost on the direct path (5,289) | 0.6 | 25,000 | 254 / 2,539 / 8,462 | 98 / 10 / 3 | direct / detour / detour | detour in all three |
| Centre point (3,500) | South-west Médina (8,489) | 4.0 | 70,000 | 407 / 4,075 / 13,582 | 172 / 17 / 5 | direct / detour / detour | detour in all three |
| Airport (3,000) | Gueznaia (6,634) | 8.6 | 130,000 | 318 / 3,184 / 10,615 | 407 / 41 / 12 | direct / direct / detour | direct / detour / detour |
| Airport (3,000) | Médina, west of the stadium (3,958) | 3.1 | 46,000 | 190 / 1,900 / 6,332 | 243 / 24 / 7 | direct / detour / detour | detour in all three |

Reading: "no detour at every pick-up point" needs every candidate to fail. Here that happens only at the lowest uptake with a horizon under about 98 days, or at the middle uptake under about 10 days. Removing the double count of trips doubles every payback. At 11 km/h the extra minutes and fans' minutes are 36% higher. Shuttle share and origin split move the station's fans from 3,000 to 22,500 (x 7.5).

**Table 2. Which comparisons can come out either way**

| Comparison | Possible outcome | Decided by |
|---|---|---|
| Run A (lines kept) against the usual approach | Run A at or above 0, always | Definition: the usual approach is 0 and all-direct is always available to Run A |
| Run A (lines stopped) against the usual approach | Minus the fans' minutes, always at or below 0 | Definition |
| Detour against direct at one pick-up point, inside Run A | Either | Uptake x horizon against shuttle share x origin share x matches: assumptions spanning roughly x 50 and x 7.5; the data move it by a factor 2 to 3 |
| Run A against direct shuttles + the same everyday lines | Run A lower by exactly the fans' minutes, always | The option is in neither run |
| Run A against Run B as written | Either | The end rules of the separate line, not the detour |
| "Both ways" against "way in only" | Way in only, always | Same residents' minutes, half the fans' minutes |
| The "could it say no" test (uptake = 0) | Direct, always | The objective reduces to minus the fans' minutes |

**Rough sizes used above** (auditor's count on the project tables, straight-line distance to a stop on at least one line)

| Zone | Residents beyond 500 m | Share of the zone | Residents beyond 580 m (about 10 minutes on foot) |
|---|---|---|---|
| Médina | 24,616 | 7.2% | 16,191 |
| Gueznaia | 22,579 | 25.5% | 18,084 |
| Bni Makada | 21,852 | 3.9% | 7,487 |
| Mghogha | 12,038 | 4.8% | 5,907 |
| Al Bahraoyine | 3,117 | 20.2% | 2,209 |
| Laaouama | 1,248 | 6.6% | 896 |
| Souani | 834 | 0.8% | 0 |
| **All seven** | **86,284 (6.2%)** | | **50,773 (3.6%)** |

With stops of urban lines only: 125,681 beyond 500 m and 90,035 beyond 580 m.

---

## Every assumption

*From the assumptions auditor, unchanged.* Nothing was recomputed from processed data: `data/processed` was empty in that checkout. Figures are quoted from the files and pull requests named, or are the auditor's arithmetic from `data/raw/hcp/*.csv`. "Illustration" means a stadium capacity of 75,000 and 5 matches, which are not in the repo yet. Direction: "toward" = a higher value (or the value chosen) helps the hypothesis; "against" = hurts it.

| Assumption | Source type | Direction | Lopsided? |
|---|---|---|---|
| **In `config/assumptions.yaml` today** | | | |
| `fans_share_of_capacity` 1.0 | Chosen (upper bound) | Against: most fans' minutes and buses | No: single value at the cautious end |
| `shuttle_share` 0.2 / 0.4 / 0.6 | Chosen, no source | Low value toward (fewer fans' minutes lost, fleet easier) | Range even, but labelled "scale" and left out of the stability cases |
| `origin_split` (3 scenarios) | Chosen, no source; groups follow the 2025 shuttles | Fewer fans at a pick-up point makes its detour cheaper: toward at that point | Yes: airport fixed at 0.10 in all three, and the airport is our addition |
| `arrival_window_hours` 3 | Chosen, loosely anchored on the 15:00 start in 2025 | Inert for the pick (the post-match peak sets the fleet) | The spec's 2 h option was dropped; no effect on the pick |
| `bus_capacity` 89 | Measured (2018-2019 fleet average), full-bus figure | Smallest bus: against. Every bus full: toward | Single value; mixed |
| `bus_speed_matchday_kmh` 11 / 15 | Measured, but on everyday lines with stops; applied to a nonstop shuttle on every road class | Slow level: against. Same speed on all roads: toward for detours off main roads | Level lopsided against us; the road-class effect is not covered |
| `layover_minutes` 10 | Chosen | Same for every route; slightly raises fleet need | No |
| `detour_generate_minutes` 15 | Chosen (= largest cap) | Truncates the search; binds if the cap binds | No |
| `detour_limit_minutes` 5 / 10 / 15 | Chosen | Higher is toward | No; reported per value. Basis sentence is stale |
| `stop_spacing_m` 400 | Chosen; being replaced by a 300 m minimum | Closer stops toward (no time cost per stop) | Single value; the replacement moves toward |
| `walking_speed_kmh` 4.5 | Chosen (planning convention) | Slower is toward; flat-ground speed in a hilly city is against | Single value |
| `walk_threshold_minutes` 5 / 7 / 10 | Chosen (convention) | Lower is toward, in the diagnosis and in the uptake ratio | Range conventional, but the diagnosis uses 5 / 10 / 15 elsewhere |
| `growth_pace` 0 / 0.5 / 1 | Rates official (HCP 2014 and 2024, typed by hand); the multipliers are chosen | Higher is toward (Gueznaia x 2.22 at pace 1) | No: starts at 0, and a route must pay at 0. Top value is extreme for Gueznaia |
| `pct_without_car` 50 / 65 / 80 | Chosen, no source | Higher was toward; not in the new formula | Range wide; entry unused |
| `school_age_share_of_under_15` 0.6 | Chosen (arithmetic, 9 of 15 years) | None: not in the new formula | Unused |
| **Ticket 03** | | | |
| `stadium_capacity` (tangier.yaml) | Official, to collect | More seats against | Not set |
| `matches_in_tangier` | Official if the schedule is published, else chosen range | More matches against | Not set |
| `stadium_dropoff_buses_per_hour` | Likely chosen ("no source found") | Inert: same total for every route | Not set |
| `postmatch_exit_minutes` | Likely chosen | Longer is toward (fewer buses, fleet limit looser) | Not set; decides feasibility |
| **Ticket 10** | | | |
| `bus_road_types` | Chosen; could be measured from the roads today's lines use | Wider list toward (more streets into districts) | Not set |
| `min_turn_diameter_m` about 25 | Engineering standard, "source to find" | Smaller toward (more ends), both runs | Not set |
| `transfer_min_lines` 3 | Chosen | Stricter handicaps Run B: toward | Single value |
| `transfer_radius_m` 300 | Chosen | Same | Single value |
| `end_search_km` 1 | Chosen | Unclear (trim rule offsets it) | Single value |
| `min_stop_spacing_m` 300 | Chosen | Smaller toward | Single value |
| `via_hexagons_per_desert` 3 / 5 | Chosen, stated as such | More is toward (more candidates) | No: both run |
| **Ticket 12** | | | |
| `uptake` low / middle / high | Derived: measured boardings (2018-2019) over our modelled residents | Higher toward | Range rule not defined |
| `bus_speed_everyday_kmh` 11 / 15 | Measured (2018-2019) | Slow end toward: it lengthens today's estimated headways, not the new line's | Yes: average and slowest only, nothing faster |
| `trips_per_day` 2 | Chosen | Toward: doubles the benefit if uptake is boardings | Single value |
| `saving_cap_minutes` | Chosen | Higher toward, nearly proportional | Not set |
| `everyday_headway_minutes` | Chosen ("design range") | Shorter toward; its cost is only a limit | Not set |
| `destinations` and weights, 80% rule | Chosen; job zones modelled | Centre and station are also pick-up points: toward shuttle-derived lines | Two weights asked; 80% fixed |
| `operating_days_per_year` | Chosen | Cost side only | Not set |
| `access_threshold_minutes` 45 | Chosen | Reported figure only | Single value |
| **Ticket 13** | | | |
| `horizon_days` | Chosen | Longer toward | Not set; "short" not defined |
| `everyday_budget` | Chosen | Larger toward (more lines pass) | Not set |
| `fleet_available_matchday` | Chosen (280 buses bought is from the press; the share free for shuttles is ours) | Larger toward | Not set |
| `max_clearance_minutes` | Chosen | Inert: equals the exit window by construction | Not set |
| `terminal_spare_lines` | Chosen, no data | Tighter handicaps Run B: toward | Not set |
| **Ticket 19** | | | |
| Rapid-bus station spacing, about 500 m | Chosen (typical value) | Closer stations against | Single value |
| Rapid-bus line exists in 2030 | Chosen; main case "yes" | Against | No: both cases run |

## Every judgement value

*From the assumptions auditor, unchanged.*

| Judgement value | Where set | Reported per value? | Sensitivity |
|---|---|---|---|
| Walk threshold of the diagnosis, 5 / 10 / 15 min (headline 10) | plan.md §1 and §3, ticket 06; not in the yaml (5 / 7 / 10) | Yes | Large by nature; fix the mismatch |
| Stop definition: all lines, or urban lines only | Ticket 06 | Yes, both | "about 70%" on the headline (ticket 06) |
| Stops on no line dropped (24) | Ticket 06 step 1 | No | Unknown, probably small; toward |
| Straight-line 500 m | scripts/03 line 63 | Single, called rough | Feeds the figures in plan.md §7 |
| Population pattern pass mark 15% | scripts/03 line 62, spec §7 | n/a | Missed at 19.8%; stated |
| Industrial-land rule | scripts/03 step 5 | Yes, both ways | About 10% on the headline |
| With or without Gueznaia | plan.md §7 | Yes, both | 26% of residents far from a stop |
| Study area: 7 zones; stops within 1 km outside | tangier.yaml; scripts/02 line 33 | Single | Not tested |
| Hexagon size (H3 resolution 8) | tangier.yaml | Single | Not tested |
| Clustering features (8, of which 3 zone constants) | Ticket 07 | Single | Not tested; drives the desert set |
| k from 3 to 6 by silhouette | Ticket 08 step 1 | Scores printed; only the chosen k used | Not tested downstream |
| Stability 0.7 over 200 resamples | Ticket 08 | A miss is only reported | n/a |
| Desert naming rule; at least 50% beyond 10 min | Ticket 08 step 3 and merge test | Single; rule not written yet | Decides every via-point and B end |
| 5 to 8 desert centres | Ticket 08 merge test | Imposed | Excludes "few or no deserts" |
| Lines within 500 m of a hexagon centre | Ticket 07 | Single | Not tested |
| Via-hexagons per desert, 3 or 5 | Tickets 08 and 10 | Yes, both | Tested as a case |
| Satellite check: 5 most populated, pass at 4 of 5 | Ticket 09 | n/a | Chosen where housing is most certain |
| Detour cap 5 / 10 / 15 min | yaml | Yes | Likely decisive once the horizon is long |
| Generator cap 15 min; 1 to 3 via-points | yaml; ticket 10 | Single | Truncates candidates |
| One speed on every street | Ticket 10 step 1 | Two speed values, same on all roads | Could double the real cost of a short detour (auditor's example) |
| Transfer point: 3 lines within 300 m | Ticket 10 | Single | Changes Run B's candidates |
| B end within 1 km of a desert; roundabout 25 m | Ticket 10 | Single | Not tested |
| Minimum stop spacing 300 m, greedy placement | Ticket 10 step 9 | Single | Raises residents near a stop at no time cost |
| Gap fill up to 3 km; terminals within 150 m; line 19 stops 400 m | Ticket 19 | Single | Small |
| Rapid-bus line exists | Ticket 19 | Yes, both | Shrinks deserts |
| Horizon | Ticket 13 | Yes; values not set | Decisive below a few weeks, irrelevant above (auditor's estimate) |
| Uptake low / middle / high | Ticket 12 | Low and high as cases; headline value not said | Proportional to the benefit |
| Trips per day 2 | Ticket 12 | Single | Factor 2 |
| Saving cap | Ticket 12 | Single; no value | Near proportional in desert squares |
| Headway of new lines; today's from the 2018-2019 fleet | Ticket 12 | "Design range"; reporting not said | Creates savings by itself |
| Wait = half the headway; at most one change | Ticket 12 step 2 | Single | Overstates waits on infrequent lines |
| Destination weights | Ticket 12 | "At least two values" | Station and centre weights favour shuttle-derived lines |
| 80% of industry jobs | Ticket 12 | Single | Not tested |
| 45 minutes | Ticket 12 | Single | Threshold measure; show 30 / 45 / 60 |
| Hospital name rule; size-class midpoints | Ticket 12 | Single | Reported figures only |
| Reroute: every passenger rides through | Ticket 12 step 8 | Single | Handicaps Run B |
| Net > 0 with zero growth | Ticket 13 criterion 6 | Fixed limit | Cautious |
| Growth pace | yaml | In the stability count, not per value | Gueznaia x 1.5 to x 2.2 |
| Shuttle share, origin split | yaml | "As ranges", outside the stability cases | Up to 7.5 times on fans' minutes at the station |
| Equity: above the median on any of three | Ticket 13 criterion 7 | Single; tie rule missing | 69% or 94% of residents qualify |
| Fleet, exit window, drop-off, clearance | Tickets 03 and 13 | Single; no values | Fleet and exit window decide feasibility; the other two are inert |
| Everyday budget; terminal spare lines | Ticket 13 | Single; no values | Decide how many lines pass |
| Matches in Tangier | Ticket 03 | Range, in the stability cases | Proportional to fans' minutes |
| "Same pick in X of N" | Ticket 13 step 6 | A count over a grid we compose | N includes dimensions that barely act (walk threshold) and omits ones that do (shuttle share) |
| "Central values" of the headline | Ticket 13 step 6 | Not defined | Open to choice after the results |
| At most 2,000 combinations | scripts/check_repo.py line 74 | n/a | Pushes new entries to one value |

*Three cells differ from the auditor's text only in wording: "my example" and "my estimate" became "auditor's", and in the k row a word the plan bans became "chosen". The content is unchanged.*

---

## What holds up

Choices the auditors checked and found defensible, each with the reason. Items raised by more than one auditor are merged.

**Scoring and the baseline**

- **The score does not use the desert label.** Residents' minutes saved are computed from journey times for every 100 m square near a new stop, whatever its cluster. The label only steers where candidates go, so the benefit is not defined on a category we built; the circularity is limited to candidate choice, criterion 7 and the wording.
- **The direct route is the fastest path on the same network, at the same speed, with the same fans.** Ticket 10 tests that the direct route "is the shortest path in time", so every detour is measured against the quickest direct route possible: the side that counts against detours.
- **Each square is counted once across chosen routes.** The y[c,r] variables with "sum over r of y[c,r] <= 1" and a merge test with a brute-force check stop two routes from both claiming the same residents.
- **Reroutes keep their losers.** Squares that lose their stop keep a negative saving, never 0, and today's passengers' lost minutes are subtracted.
- **The trim rule** applies to every line in Run A and Run B alike and can only shorten a line, so it cannot raise minutes saved. Caveat: cells on industrial land have no residents, so a last stretch into a job zone counts as empty and is cut.
- **Stop placement is the same rule for every line type**, so it does not tilt Run A against Run B (the nearness threshold still needs a name, finding 31).
- **The generator builds candidates and never chooses**, and ticket 13 checks the solver against trying every combination on a small case, stating it is exact "only among the candidates it is given". The report must repeat that caveat.
- **Services within 45 minutes are kept out of the objective**, with a reason in numbers (uneven OSM mapping of schools and hospitals). A reported figure cannot move the pick.

**Judgement values and stability**

- **Judgement values are reported one by one, and the uncomfortable rows are kept.** The detour cap is reported for 5, 10 and 15 minutes, never averaged. Run A is always also shown with its lines stopped, Run B stays in the main table, and both "no detour" and "Run B does as well" are named as valid results. The 30 Nov rule and the "80% of combinations" rule were dropped in writing with reasons (PR #23, plan §6). These protections hold if the horizon values are fixed before the first run.
- **The wider candidate set (5 hexagons per desert instead of 3)** is openly called a choice and run as a case, and "more candidates cannot give less" catches a solver error.
- **Two stop definitions are reported side by side instead of averaged.** The practice is right; the second definition itself is wrong (finding 20).
- **The rapid-bus line is the main case and line 19 is added.** Both shrink the deserts, and "not built" is kept as the alternative; this holds once finding 22 is fixed.

**Growth and population**

- **Growth uses each zone's own HCP 2014-2024 rate for every resident**, including Souani, which shrank. The earlier "+0 / +10 / +25% in desert areas" was circular and is gone, and criterion 6 means growth cannot create a pick, only size it. The headline value still needs fixing (finding 15).
- **The GHS-POP pattern is the cautious choice.** Of five patterns spreading the same HCP totals, it gives the lowest count beyond 10 minutes (6.6% against 12.5% to 16.6%). In Gueznaia the 2026 street pattern gives almost the same count, so the old pattern does not inflate it. The fault is quoting one number without the range (finding 26).
- **Scaling each zone to HCP's 2024 total, and the arrondissement check as designed.** Totals are exact. The check can fail, it did, and the script, the pull request and the plan say so plainly instead of hiding it. Script 03 prints "MISSED" and the wording to use. What is missing is its extension to the communes (finding 25).
- **The industrial-land rule** lowers residents beyond 500 m from 95,113 to 85,626, against our hypothesis, and the script keeps the grid's own value and a flag so it can be undone; results are given with and without it.
- **Building deserts on the first stop definition** (every stop on a line), the cautious one (91,820 against 134,048 beyond 10 minutes).

**Stops and bus data**

- **The deserts are not an artefact of stops missing along mapped lines.** On 41 of 42 lines found in both sources, OSM has at least as many stops as the operator-based study (1,324 against 916; the exception is line 4). All zones were mapped in the same October 2024 campaign, so coverage is even. Only about 13% of residents beyond 10 minutes live within 300 m of a mapped route. The remaining risk is whole lines missing or added since 2024 (line 19, findings 18 and 21).
- **Leaving out the 24 stops on no line** leans toward our hypothesis but is small: residents beyond 10 minutes move by about 1%.
- **Keeping stops up to 1 km outside the study area** stops residents near the edge from looking far from a stop only because the stop across the line was cut off.
- **The way uptake is measured leans against us on two points.** Today's line catchments overlap heavily, so boardings per resident per line is low compared with a district where a new line would be the only one, and 2018-2019 boardings are divided by 2024 residents. This does not excuse the double count (finding 4).

**Other values**

- **`fans_share_of_capacity` = 1.0** is the upper bound: a full stadium gives the most fans' minutes lost. It holds once the capacity itself has a source.
- **`bus_capacity` = 89** is the smallest standard bus in the fleet (89 to 118), so buses needed are not understated by bus size; it does assume full buses (finding 9).
- **"No figure for car ownership on HCP's 2024 platform"** matches the file: none of its 55 indicators concerns vehicles.
- **The diagnosis headline at 10 minutes' walk** is about 750 m at 4.5 km/h, the generous end of the usual 400 to 800 m catchment, so it makes the count smaller, not larger; 5 and 15 minutes are shown beside it.
- **Looking first at the most populated desert hexagons on imagery** aims at the right artefact: one large hexagon has 35 of its 78 cells on the Gueznaia industrial zone. It is a targeted check, not a validation (finding 19).

**Code and process**

- **The banned words are enforced by tests in the code.** Tickets 12, 13 and 20 test outputs and column names; scripts 00 to 03 use none of them in any output. The gap is the prose (finding 35).
- **Scripts 00 to 03 read their values from the config**, with each remaining constant commented; the one exception to move is the 500 m cut-off (finding 31).
- **The report tickets require a number-to-file list** in each pull request, and the recommendation must be "the sentence the stress test printed, unchanged". Applied, this closes the problem of hand-typed numbers in the report itself.
- **`docs/bus-data-check.md` separates what was found from what was not** ("Not found", "Not checked"), apart from the four errors in finding 21.

---

## Hard jury questions

The ten questions a sceptical statistician is most likely to ask, with our honest answer.

**Read this first.** Answers 3, 4, 6, 8 and 9 are written as they would stand once findings 6, 4, 3, 9 and 17 are fixed ("we now ...", "we corrected it"). On 8 Dec 2026 none of those fixes has been made. Until they are, the honest answer to each of these questions is the finding itself.

1. **In your model, what does the detour itself give residents?**
   Nothing on match day: the shuttle does not stop. The minutes saved come from an everyday line, and the same line run behind direct shuttles would save the same minutes without costing fans anything. That the detour is what gets the line created and kept is our argument about how cities decide; the data do not show it. In 2025 six direct shuttles left no line, and no detoured shuttle has been tried.

2. **Describe a case where your method says no detour is worth it.**
   A detour from the station through the largest pocket costs about 290,000 fans' minutes over five matches and returns about 400, 4,100 or 13,600 residents' minutes a day at the low, middle and high measured uptake: payback of about 2 years, 10 weeks or 3 weeks (before correcting the double count, which doubles these). The method says no when uptake is at the bottom of the measured range and the horizon is under a few months. At the middle uptake, any horizon beyond a few weeks says yes somewhere. So the answer rests on uptake and horizon, which our data do not fix. Our headline gives the payback in days for that reason.

3. **Three of your assumptions have no source: shuttle share, where fans start, car ownership. Doesn't the shuttle share decide whether a detour pays?**
   Yes. Fans' minutes lost are proportional to shuttle share times the share starting at that pick-up point, and residents' minutes are not. At the station that product runs from 4% to 30% of the stadium across our own values. They were labelled "scale" under our first rule; we now vary them and say at which value the pick changes. Car ownership is no longer used.

4. **Your uptake is passengers per resident. From which year, which lines, and is a return trip counted once or twice?**
   Boardings from 2018-2019 read off the study's charts, divided by residents from our own 2024 grid, which is not validated below zone level. As first written the method also multiplied by two trips a day, which counted a return trip twice; we corrected it. Uptake varies about fifty-fold between lines and is much higher on frequent lines, so we take it from lines with the frequency we assume for the new one, and give the low and high cases separately. A new line in an outlying district may well sit at the low end.

5. **How many people are you talking about, and where?**
   On our tables, about 92,000 residents (6.6%) live more than 10 minutes' walk from a stop on a mapped line, and up to about 230,000 if residents were spread evenly inside each zone; our population pattern gives the lowest count. Most are in Gueznaia and the west of Médina, not Bni Makada, where only about 3% of residents are that far; Bni Makada's gap is few stops per resident. Gueznaia is where our grid is weakest: it holds less than half of HCP's population there, so each grid resident is multiplied by about 3.7. We give every result with and without Gueznaia. One detour reaches at most a few thousand of these residents.

6. **Are your deserts found by the data, or are they your zones?**
   In our first runs they were partly our zones: three of the clustering inputs exist only per zone, and one cluster was the whole of Gueznaia. We now define the desert by a written rule on walking time, fixed before any cluster is run, and use clustering only to describe neighbourhood types. (Until that fix lands, the honest answer is that the clusters partly redraw the zones.) The type we set out to find, dense and badly connected, is rare in Tangier by our own data.

7. **Your stops come from OpenStreetMap. How do you know a desert is not a stop nobody mapped, or a line you left out?**
   Along mapped lines we checked: on 41 of 42 lines OSM has at least as many stops as the operator-based study, and only about 13% of the residents we count as far live within 300 m of a mapped route. What we cannot rule out is a whole line missing or added since the October 2024 mapping, under the previous operator; the fleet has since grown from 190 to 280 buses. The largest pockets are near the stadium and the airport, where the study puts line 19; our map has it, cut back, as LI19, and the rest is being added. On this point our counts are more likely too high than too low.

8. **Which of your limits can actually stop a detour?**
   The per-fan cap, the fleet, the budget and terminal space. Buses per hour at the stadium and the time to clear it come out the same for every route by the way we compute them, so we report them as a check of the whole plan, not as route limits. The fleet limit is set relative to what the direct shuttles need, committed before scoring, because the direct shuttles alone may need more buses than the city owns.

9. **You say the gain goes to disadvantaged zones. What would a line drawn at random score?**
   With our first rule, 69%: it labelled 5 of the 7 zones, holding 69% of residents, as disadvantaged, and 94% if ties counted. We now report one indicator at a time, against the share of far residents living in those zones. Gueznaia, where about a quarter of the far residents live, is below the median on unemployment, illiteracy and slum housing, so HCP's zone data do not show that the largest area far from a stop is a deprived one. HCP's rates exist for 7 zones only, so we cannot say which households gain.

10. **Which of your results did you check against data you did not use to build them, and what do five satellite images prove?**
    Two outside checks. The population pattern against HCP's arrondissement totals: it missed our own pass mark (median error 20% against 15%), and on all seven zones the errors run from 7% to 84%. The bus lines against the 2018-2019 operator data: 42 of 44 line numbers match, and stop counts match on 41 of 42. The rank correlation of residents near each line's stops with its passengers is 0.4 (0.6 for urban lines); frequency explains passengers much better. The rest tests the method against itself. Five satellite images of the fullest desert hexagons show they are housing, not factories; they cannot show whether a bus stops there, and they are not a sample. The field counts we planned were cut.

---

## Findings that did not survive the challenge

- **"No control: every candidate goes through a desert, so the method cannot show that deserts are what makes a line useful"** (can it say no; ticket 10, ticket 12, plan line 240). Refuted: ticket 10 builds the direct shuttle from each pick-up point with no via-point, and ticket 12 scores its everyday version with the same headway, stops and cap. Since each pick-up point gets exactly one route, the PL keeps a detour only if it beats that direct line, so the "any frequent line" effect is already taken out of the choice. What survives is narrower and is covered by finding 2: the headline and `run_a_vs_run_b.csv` compare with a usual approach that runs no line at all, so "saves residents M minutes a day" mixes the value of any line with the extra value of detouring; the direct line's own saving must be shown next to the chosen detour.
