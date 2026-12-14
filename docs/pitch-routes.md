# Pitch: the routes slide and the questions to expect

Draft of 14 December 2026 for the pitch of 15 December. Every number comes from the run of 14 December, after the correction of how detours are timed (`data/processed/chosen_sets.csv`, `detour_availability.csv`, `network_effect.csv`; report section 6). Headline settings unless said otherwise: lowest measured uptake (0.20%), no growth, no spare bus, 2% more bus-km.

## The slide

**Title.** What the routes show: one detour pays for itself over five years, lines without detours still give more, and a short list of changes to cost properly.

**Pictures.** Left, `figures/run_a_detour.png`: the one shuttle Run A bends (in purple), the direct route it replaces, the two everyday lines it becomes (in orange) and the squares where trips get shorter. Right, `figures/network_changes.png`, the 2% panel alone if the slide is small: today's lines in grey, the chosen changes in orange, the squares where trips get shorter in blue and longer in red, the desert groups outlined.

**Three numbers, left to right.**

| 0 of 252 | 241,671 to 470,844 | 1 minute |
|---|---|---|
| solves in which a shuttle detour could even be chosen under our limits, because there is no spare bus; with 10% spare buses, one detour is chosen in 15 of 72 | person-minutes saved a year by 4 changes for 2% more bus-km, at the lowest measured uptake: without and with two reroutes that our tables cost at nothing | the average saving per trip where a trip gets shorter (2.3 minutes in the desert groups) |

**One line under the picture.** 129,933 residents live where the average trip gets a minute or more shorter (65,857 without the reroutes); 30,241 of them are among the 74,972 far from a stop today. 100,191 live where a trip gets longer, 3,418 of them by a minute or more.

## What to say (about 1 minute 30 seconds)

We asked one question: can the World Cup shuttles be bent through the badly connected districts and stay as everyday lines?

The answer is: one of them, under conditions. In our 28 cases no detour could even be chosen, because the direct shuttles already need more buses than the city bought. With 10% spare buses, the programme bends one shuttle, from Place de la Ligue Arabe through a badly connected district, in 15 solves of 72. It costs fans 9 to 13 extra minutes. Over five years its line gives residents more minutes than fans lose, even at the lowest uptake we measured; over one year it does not. We also say what our model cannot do: it gives a detour nothing that the same line run on its own would not give, so a line run without the detour always scores at least as well.

The same method ranks 2,685 possible changes to today's network. For 2% more bus-km it picks four: two new lines and two reroutes. Together they save between 240,000 and 470,000 person-minutes a year. The gap is the two reroutes: our tables cost them at nothing, and that is the first thing to check.

The savings are small, about one minute a trip, two in the desert districts. They reach four of the seven desert groups and miss the largest one almost entirely. And they depend on how many people take the bus: ten times more at the highest uptake we measured.

So our recommendation has two parts. Bend a shuttle only where the buses exist and the line will be kept for years; we found one such place. And use this as a way to rank changes by what each step of budget buys, who gains and who loses, once the reroutes are costed.

## Questions to expect

**Your idea did not work. What is the project worth?** The diagnosis stands on its own: who is far from a stop, and where. On the routes we found one detour that pays back over five years, none over one year at the lowest uptake, and we say what our model could not have shown. What remains is a way to rank changes to today's network by budget, with its weak points named.

**Did you test the detours, or did your limits remove them?** In the 28 one-at-a-time cases the limits removed them, and we say so: those cases do not test the idea. The 8 joint cases do: with 10% spare buses, a detour could be chosen in 15 solves of 72 and was chosen in all 15, always the same one.

**What would make a detour pay back?** Three things together: spare buses (6 to 9 more than the direct shuttles need, against 280 bought), fans who accept 9 to 13 extra minutes, and five years of use (or one year at the highest uptake). Under our headline timing the nearest detour adds 13.3 minutes per fan; over five years its line gives residents 105,428 person-minutes more than fans lose at the lowest uptake, and over one year it is 484,127 short.

**You changed the detours' timing after seeing the results.** Yes, on 14 December, and we say so in the report. Our direct routes took the fastest streets when main roads are timed faster; the detours did not. Two of our own audits had named this before as leaning against the detours. We gave the detours the same treatment and changed nothing else. Before it, a detour was chosen in 7 solves of 72 and the same detour added 19.4 minutes; both versions are in the repository. The headline numbers did not move.

**Why only one detour?** Of 37 candidates, 13 now fit a 15-minute cap under our headline timing. One has a line strong enough to outweigh the fans' minutes at the lowest uptake over five years; at the highest uptake 17 do. The others pass through districts where too few residents gain enough.

**Why only four changes?** The budget: 2% more bus-km than today's 21.7 million a year. At 5% the programme picks 7 changes, at 10% it picks 10, and each added bus-km brings less: 0.26 net minutes from 2% to 5%, 0.16 from 5% to 10%. The three sets are not nested: only the reroute of LI9 is in all three.

**Is 470,844 person-minutes a year a lot?** No. It is 1,290 person-minutes a day for the whole city, about 21 person-hours, at the lowest uptake we measured, and half of it comes from reroutes costed at nothing: without them it is 241,671. At the middle uptake the full figure is 1.5 million a year, at the highest 4.7 million. We lead with the lowest.

**Where does the uptake come from?** From today's lines: daily passengers of a line divided by the residents within a 10-minute walk of its stops. Low, middle and high are 0.20%, 0.62% and 1.95%.

**"130,000 residents gain": is that users?** No. It counts every resident of a square where the average trip gets shorter, not the people who would take the bus. The uptake turns residents into minutes. At the lowest uptake the 129,933 are about 255 people on a day. We give five thresholds, from any saving to 5 minutes; only about 4,500 residents gain 5 minutes or more, and "trip" is a modelled trip to a fixed list of destinations, not a survey.

**Who loses?** 100,191 residents live in squares where a trip gets longer, because line LI9 is rerouted: by 0.2 minutes on average, by a minute or more for 3,418. The programme charges those minutes in full, and the map draws them in red.

**Do the changes reach the deserts?** Partly. At the 2% budget, 10,740 of the 36,046 residents of the desert groups gain a minute or more, in four of the seven groups. The largest group (18,743 residents) has 213 such residents, and two groups (south-west and north) have none. Our objective counts minutes saved, with no rule for fairness between districts. A city that wants those districts reached must add such a rule.

**Are the reroutes costed properly?** Not fully. 608 of 1,576 reroute candidates cost no extra bus-km in our tables, and the two reroutes chosen are among them. Their cost to today's passengers is estimated as if every passenger rode through the changed section. Half of our headline number rests on them. This is a stated limit, and the first thing to fix.

**Can 280 buses run the shuttles at all?** With 89 passengers a bus, the direct shuttles need 340 buses after a match, more than the 280 bought. At 118 a bus it would be 256. This holds whatever the routes.

**How did you guard against your own bias?** Every assumption was written with its other values before any route was scored. Each ticket had a separate audit looking for choices that leaned our way; the audit of the route evaluation found that our first "no detour is chosen" was forced by the limits, and we added the joint cases because of it. The audits were done by AI agents, which is itself a limit.

**Can another city reuse it?** Yes: the scripts read open data (OpenStreetMap, the population grid, HCP tables) and one settings file. The full route evaluation takes about 50 minutes on a 16 GB laptop.
