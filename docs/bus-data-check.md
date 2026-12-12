# Bus data check

Ticket 05 (#7). How complete our bus data is, what the `LI` lines are, and what the city already plans for 2030. Every link was read on 30 Nov 2026.

**In short**

- Our OpenStreetMap data has **42 of the 44 lines (95%)** in the last line list based on the operator's own data.
- That list, and our data, describe the network **as Alsa ran it**. Alsa left in December 2025; a CTM-Transdev company runs the buses now, and we found no public list of its lines.
- The city **does have a plan**: a 22 km rapid-bus line due to open on 1 January 2029, and it already ran free stadium shuttles for the Africa Cup in 2025.
- We found **real passenger numbers per line** for 2018–2019, which the project assumed did not exist.

## 1. Our lines against the operator's list

**The reference.** We found no line list on an operator's website. The best source is a study by Universidad Politécnica de Madrid (TrackBest-3S project, deliverable L4.1, published June 2024), whose tables are built from Alsa's data for January 2018 to December 2019. It counts 44 lines: 27 urban and 17 regional (its tables 6 and 7).
Source: [Diagnostic initial du cas d'étude de Tanger](https://blogs.upm.es/trackbest-3stransyt-projects/wp-content/uploads/sites/874/2024/06/L-4.1-Diagnostic-Initial-du-Cas-dEtude-de-Tanger.pdf), pages 20–29.

**The comparison.** The study numbers urban lines `1`, `1B`, `2`… and regional lines `I1`…`I17`. OpenStreetMap writes them `L1`, `L1B`… and `LI1`…

| | In the study | Also in our data | Missing from our data |
|---|---|---|---|
| Urban lines | 27 | 26 | 19 |
| Regional lines | 17 | 16 | I15 |
| **Total** | **44** | **42 (95%)** | 2 |

- **Missing line 19** matters: the study gives it 21.1 km, and lists it among the lines serving the stadium, the airport and the Gzenaya industrial zone. Drawn from the study's own map, it passes 1,034 m from the airport terminal (section 7).
- **Missing line I15** is a 23.8 km regional line.
- **In our data but not in the study:** `L9`, `L20B`, `L28`, `11A`, `AE` (airport to station), `LI18`, `LI19`, `LI24`. They may have been added after 2019; we could not confirm it.
- **Lengths agree.** For the 42 shared lines, the median gap between the study's length and ours is 0.4 km. Four lines differ by more than 15%: `L8` (7.6 km in the study, 11.1 km in ours), `L17` (7.2 / 8.8), `L23` (12.1 / 16.7) and `LI7` (11.0 / 23.3). Their routes probably changed.
- **No path drawn in OpenStreetMap:** `11A` and `L9`. Their stops are there.

The 70% threshold of the ticket is met, so no line needs drawing by hand. Line 19 is the one to add if time allows.

**Not checked:** the date of the last edit of these routes in OpenStreetMap. Its servers were down when we tried.

## 2. What the `LI` lines are

They are the **regional lines**. The study describes them as serving the rural population of the prefecture and other centres outside the city (page 25): Asilah, the Tanger Med port, Dar Chaoui, Ksar Sghir, Melloussa and others.

- They are much less used than urban lines: about 32,400 passengers a month per line on average, against about 130,000 for an urban line.
- They are faster, since most of their route is outside the city: the urban average is 15 km/h.
- Whether they run all day, and how often, is **not stated** in any source we found. No source gives bus frequencies for any line.

For the project: a stop served only by `LI` lines is weaker service than its presence on the map suggests. The walking-access step should be able to count urban lines separately.

## 3. The operator changed in December 2025

- The intercommunal body ECI Al Boughaz signed a 10-year contract with the CTM-Transdev group on 12 December 2025. The operating company is Issal Tanger, a CTM subsidiary.
  Sources: [Le360, 14 Dec 2025](https://fr.le360.ma/economie/ctm-transdev-prend-les-commandes-du-transport-urbain-a-tanger_B4RCQB4PLRFUHCEE5XULXZWJ24/); [Le Matin, 13 Dec 2025](https://lematin.ma/regions/transport-urbain-issal-tanger-filiale-de-la-ctm-prend-le-relais/319011/amp).
- The city's development company, Tanja Mobilité, bought and equipped 280 new buses for it (Le360, same article). The study counted 190 vehicles under Alsa (page 19).
- Médias24 confirms Alsa lost Tangier, along with Marrakech and Agadir, and calls the transition fragile.
  Source: [Médias24, 11 Jan 2026](https://medias24.com/2026/01/11/transport-par-bus-a-lapproche-du-mondial-des-marches-attribues-mais-une-transition-complexe-1597193/).
- **Not found:** a list or map of the lines the new operator runs, or any statement that routes or numbers changed. In OpenStreetMap every route is still tagged as Alsa's.

So our bus data is the Alsa-era network. We do not know how far today's network differs.

## 4. What the city already plans

### A rapid-bus line for 2029

- One line of 22 km, called BHNS or "Busway", from the Mohammed VI university hospital to Tanja Balia. It follows Avenue des Forces Armées Royales, Moulay Ismail, Idriss I and the Malabata road.
- Trial running from 1 November 2028; official opening on 1 January 2029, so before the World Cup.
  Source: [Bladi, 4 Aug 2025](https://www.bladi.net/busway-arrive-tanger-faut-savoir,116135.html).
- Other figures disagree. A 2023 article speaks of seven lines, the largest up to 21 km and ending at the high-speed rail station. A 2026 article says 20 km, inside a national programme backed by the World Bank.
  Sources: [Hespress, 6 Nov 2023](https://fr.hespress.com/338001-338001.html); [Bladi, 30 Apr 2026](https://www.bladi.net/megaprojet-bus-ultra-modernes-debarque-tanger,120989.html).
- No source says the line reaches the stadium or the airport.

### Free stadium shuttles, already run in 2025

- For the reopening of the stadium and the Africa Cup, Tanja Mobilité ran free return shuttles to the stadium from 15:00 on match days, for ticket holders.
- Pick-up points: the route de Rabat car park, the Corniche, Merkala, Place de la Ligue arabe (Riad Tétouan) and the high-speed rail station. A second source adds Place Faro.
- **To be checked by a person (8 Dec 2026):** Place Faro rests on the Médias24 article alone. Re-reading it on 8 Dec 2026 returned a bot-check page twice, so the sentence that names Place Faro is not quoted in `config/sources.yaml` (`medias24_guide_can_2025`). The operator's own portal shows four departure points (station, Corniche, Place de la Ligue arabe, route de Rabat car park) and Le Matin adds Merkala. If the article does not name Place Faro, `place_faro.ran_2025` in `config/tangier.yaml` becomes false and "6 of the 7" pick-up points of 2025 becomes "5 of the 7".
  Sources: [Le Matin, 13 Nov 2025](https://lematin.ma/sports/tanja-mobilite-lance-acces-stade-pour-guider-les-supporters-a-tanger/313446); [Médias24, 27 Nov 2025](https://medias24.com/2025/11/27/tanger-can-2025-guide-pratique-1580761/).
- **Not found:** an official shuttle plan for 2030, or passenger counts for the 2025 shuttles.

### What this changes for us

- The 2025 shuttles are exactly the "match day only" design our project argues against: straight from car parks and the station to the stadium, then gone. They are our baseline, and their pick-up points are real anchors for the route step (tickets 03 and 10).
- The rapid-bus corridor should be drawn on our desert map. If it misses the deserts, our routes complement it; if it serves them, we say so.

## 5. Passenger numbers exist

The project assumed no ridership data was public. The study publishes, from Alsa's data for 2018–2019:

- Monthly passengers per line, as charts (pages 24 and 28, and one chart per line in its annexes). Line 20 carries between half a million and a million passengers a month; line 13 between 5,000 and 15,000 (page 30).
- Passengers per vehicle and average speed per line.
- The fleet: 190 vehicles, of which 154 standard 12 m buses carrying 89 to 118 passengers and 36 midibuses carrying 32 (page 19).
- Which lines serve the stadium, the station and the airport (page 17). The stadium: urban lines 1, 1B, 2, 2A, 9A, 19, 20, 21, 26 and regional lines I2, I8, I9, I10, I11, I17.

Uses for us, none of them done yet:

- **Assumptions (ticket 04):** bus speed on a normal day and bus capacity can come from these measured values instead of a guessed range.
- **A check of our daily score (ticket 12):** compare, line by line, the residents within walking distance of a line's stops with the passengers it really carried. If the two rank the lines in a similar order, our "potential users" measure is credible.

Limits of these numbers: they are 2018–2019, before the pandemic and before the new operator, and per-line values must be read off charts.

## 6. For the report's limits section

> Our bus network comes from OpenStreetMap and matches 42 of the 44 lines in the last list based on the operator's data (Alsa, 2018–2019). Alsa was replaced by a CTM-Transdev company in December 2025, and no public list of the lines it runs was found, so today's network may differ from the one we measured. We know where buses stop but not how often they come, and regional lines are counted like urban ones unless stated.

## 7. What was drawn by hand for 2030 (ticket 19)

`scripts/03b_bus_network_2030.py` adds two lines that our map data lacks, and both are drawn by hand. **Line 19** follows 16 waypoints read off the study's map of the line (figure 101, page 73: Nouvelle Ville Ibn Batouta to Castilla, as Alsa ran it in 2018–2019), turned into coordinates with two points the map shows (the Grand Stade and the line's end at Castilla), joined by the shortest drivable path, with a stop about every 400 m (the study itself gives 26 stops about 800 m apart). **The rapid-bus line** runs from the Mohammed VI university hospital to Tanja Balia by the shortest drivable path that keeps to the carriageway of Avenue des Forces Armées Royales, Moulay Ismail, Idriss I and the Malabata road, in that order, with a station about every 500 m. Its alignment and stations are not published: ours is an approximation from four street names in one news article, and the report must say so. The mapped lines were repaired, not redrawn: between two consecutive stops a route follows its own mapped ways, and only where those ways do not join the two stops is the gap filled with the shortest drivable path; L9, 11A and L4 are left incomplete. The script prints the lengths, the filled gaps and the routes whose OpenStreetMap stop list looks out of order. **Not addressed:** the 280 buses bought in 2025, since nothing public says which routes they run or how often.

**What the drawn lines do not show.** The drawn rapid-bus corridor is 20.7 km, 1.3 km shorter than the published 22 km, and 49% of it (about 10.6 km) lies on the four named streets. The other half is our own shortest-path link, mainly 7.3 km on the RN1 and the Pénétrante de Tanger-Sud between the hospital and Avenue des FAR, which the article does not name. Station positions are equal intervals, not real stations. The drawn line 19 passes 1,034 m from the airport terminal (read by us off figure 101), so we do not count it as serving the terminal on foot, although the study lists it among the airport lines.
