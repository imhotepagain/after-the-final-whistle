# After the Final Whistle

**« Qui, à Tanger, vit loin d’un arrêt de bus formel, et les navettes de la Coupe du monde 2030 pourraient-elles devenir des lignes du quotidien pour ces habitants ? »**

Équipe vastech. Datathon Data-Territoires 2026 (HCP), thème *Urbanisation, habitat et mobilité*. Rapport final, 8 décembre 2026. Références au dépôt mises à jour le 13 décembre 2026, à la fusion de ses pull requests ; aucun chiffre ni figure n’est modifié. Résultats des itinéraires ajoutés le 14 décembre 2026, après la remise (résumé, sections 3.5, 6, 7 et 8) ; le diagnostic des sections 1 à 5 est inchangé.

Dépôt : github.com/imhotepagain/after-the-final-whistle

## Résumé

Nous avons placé la population du recensement HCP 2024 des sept zones de Tanger (1 395 900 habitants) sur une grille de 100 m et mesuré, le long du réseau piéton d’OpenStreetMap, le temps de marche de chaque habitant jusqu’à l’arrêt de bus formel le plus proche.

- **Sur la table des arrêts 2030** (les arrêts cartographiés aujourd’hui, plus la ligne 19 telle que tracée d’après l’étude de lignes 2018-2019, plus les stations prévues du BHNS), **74 972 habitants (5,4 %) vivent à plus de 10 minutes de marche d’un arrêt**. Avec les seuls arrêts cartographiés aujourd’hui, le chiffre est de 80 792 (5,8 %).
- Le chiffre dépend de choix que nous avons faits, et nous donnons chaque valeur : 98 050 (7,0 %) si l’on écarte les arrêts desservis uniquement par des lignes régionales ou industrielles ; 199 367 (14,3 %) sous un second motif de population ; environ 105 000 et 57 000 à des vitesses de marche de 4 et 5 km/h.
- Gueznaia et Médina comptent à peu près le même nombre de ces habitants (24 770 et 23 581). Gueznaia a la part la plus élevée sur la grille principale (27,9 %), mais la zone qui arrive en tête change avec la méthode.
- Une règle écrite, fixée avant tout résultat, trouve 7 groupes d’hexagones voisins où la plupart des habitants sont loin d’un arrêt. Ils comptent 30 905 habitants au-delà de 10 minutes de marche (36 046 habitants au total) : **41,2 % de tous les habitants au-delà de 10 minutes de marche, moins de la moitié avec notre règle telle que fixée** (58,7 % si un hexagone était compté comme éloigné à 40 % au lieu de 50 % ; 56,5 % avec l’autre définition des arrêts).
- **Itinéraires, exécutés après la remise (13 et 14 décembre, section 6).** Dans les 28 cas qui changent une hypothèse à la fois, aucun détour ne pouvait être choisi : la limite de flotte ou les limites par itinéraire les ont tous écartés d’abord, donc ces cas ne testent pas l’idée. Dans 8 cas combinés (10 % de bus en réserve avec chaque taux d’usage et chaque règle de temps), un détour est choisi dans 15 résolutions sur 72, toujours le même (dans 7 avant que nous corrigions, le 14 décembre, la façon de chronométrer les détours ; section 6). Notre modèle ne peut pas montrer d’avantage au détour : il ne donne au détour rien qu’une ligne exploitée seule ne donnerait aussi, donc des lignes liées à des détours ne peuvent jamais donner plus que des lignes choisies librement. Ce que montrent les données est plus étroit. Au taux d’usage mesuré le plus bas et avec la règle de temps du cas principal, chacun des 37 détours coûte aux supporters plus de minutes que sa ligne n’en économise aux habitants sur 30 jours et sur un an. Sur 5 ans, la ligne d’un détour économise aux habitants 105 428 minutes-personnes de plus que le détour ne coûte aux supporters (13,3 minutes de plus par supporter ; les minutes des supporters sont compensées au bout de 4,3 ans). Le tracé direct depuis le même point de prise en charge avec une ligne dessus donne 157 031, donc notre programme n’autorise pas ce détour dans ce cas. Ce chiffre n’existe que depuis la correction du 14 décembre, faite après avoir vu les résultats (avant : -186 926). Nous n’avons trouvé aucun cas où le détour donne plus que des lignes exploitées sans lui, et notre modèle ne pouvait pas en trouver sur les seules minutes. Des changements au réseau actuel choisis par le même programme donnent 470 844 minutes-personnes nettes par an au taux d’usage mesuré le plus bas (1 290 par jour pour toute la ville), pour 2 % de bus-km en plus. Environ la moitié (229 173) vient de ses deux déviations, presque tout de celle de la ligne LI9, que nos tables chiffrent à 0 bus-km et à 0 minute perdue par les voyageurs actuels ; sans les déviations, l’ensemble donne 241 671.

## 1. Problème

Les navettes gratuites d’un grand événement s’arrêtent en général avec lui. Tanger accueillera des matchs de la Coupe du monde 2030 au Grand Stade, et en 2025 la ville faisait déjà circuler des navettes gratuites depuis plusieurs points de prise en charge jusqu’au stade. Pendant ce temps, certains habitants vivent loin de tout arrêt de bus formel.

Nous posons deux questions. D’abord, un diagnostic : qui vit loin d’un arrêt de bus formel, et où ? Ensuite, un test : une navette de jour de match pourrait-elle faire un détour par ces quartiers, puis être conservée après le tournoi comme ligne du quotidien, et cela vaudrait-il ce que cela coûte aux supporters et à la ville ? La réponse « aucun détour ne vaut son coût » est un résultat valable, et la méthode est construite pour pouvoir la donner. La référence, la navette directe et le réseau actuel, est évaluée comme toute autre option.

Nous mesurons uniquement l’accès formel au bus : la marche jusqu’à un arrêt cartographié d’une ligne. Nous ne mesurons pas la fréquence des bus, et les données ne contiennent ni grands ni petits taxis, qui assurent beaucoup de trajets à Tanger.

## 2. Données

| Source | Ce que nous utilisons | Licence |
|---|---|---|
| HCP, RGPH 2024 | Population des 7 zones d’étude, total 1 395 900 ; taux par zone d’analphabétisme, de chômage et d’habitat sommaire | HCP, citer la source et la date |
| GHSL GHS-POP 2020, 100 m (JRC) | Où vivent les gens à l’intérieur de chaque zone (le motif spatial seulement) | CC BY 4,0 |
| GHSL GHS-BUILT-S 2015 et 2020 (JRC) | Croissance du bâti par hexagone | CC BY 4,0 |
| OpenStreetMap (extrait le 30 nov. 2026) | Arrêts de bus, itinéraires de bus, réseaux piéton et routier, zones industrielles, contours des zones | ODbL |
| Étude de lignes TrackBest de Tanger (2024) ; étude de la ligne 19 de 2018-2019 | Liste des lignes, voyageurs par ligne, minutes entre deux bus ; le tracé de la ligne 19 | Études publiées, citées |
| Rapport d’évaluation de la candidature FIFA 2030 (nov. 2024) | Capacité du stade, 75 600 places (brute) | Cité |

**Calage sur HCP 2024.** GHS-POP donne un motif de population sur une grille de 100 m ; le HCP donne les effectifs. Dans chaque zone, nous gardons le motif GHS-POP, mettons à zéro les cellules situées sur des zones industrielles d’OpenStreetMap, et ajustons les cellules pour qu’elles totalisent exactement la population HCP 2024 de cette zone. Ce calage compte : les totaux propres de GHS-POP s’écartent de ceux du HCP de −51,9 % à Gueznaia à +57,5 % à Laaouama (`population_check.csv`). Chaque total de zone dans nos tables est égal au chiffre du HCP, et les sept totalisent 1 395 900.

**La table des arrêts 2030.** OpenStreetMap contient 963 arrêts de bus. Le ticket 19 ajoute deux changements prévus : la ligne 19, tracée d’après l’étude de 2018-2019 (21,6 km contre 21,1 km dans l’étude, 55 arrêts), et la ligne de BHNS (bus à haut niveau de service) prévue, tracée comme un corridor de 20,7 km avec 42 stations environ tous les 500 m. La table compte 1 060 arrêts. Nous utilisons deux définitions des arrêts :

- **tous les arrêts** : tout arrêt sur une ligne, 1 036 (dont 939 d’OpenStreetMap) ;
- **sans les lignes régionales et industrielles** : les arrêts desservis uniquement par des lignes régionales ou industrielles sont écartés, 772 (dont 675 d’OpenStreetMap).

Les 24 arrêts cartographiés rattachés à aucune ligne ne sont pas comptés. La table 2030 est le choix prudent : elle ajoute des arrêts et réduit donc le nombre d’habitants loin d’un arrêt. Les énoncés sur la situation actuelle n’utilisent que les arrêts cartographiés aujourd’hui.

**Itinéraires OpenStreetMap.** Sur 99 itinéraires cartographiés, 84 forment un tracé continu, 10 ont été réparés en comblant les trous par le plus court chemin routier (plus long trou 2,65 km), et 5 sont marqués incomplets et ne sont jamais prolongés ni déviés (ticket 19).

![Le réseau de bus 2030](figures/bus_network_2030.png)

*Figure 1. Le réseau 2030 utilisé pour les temps de marche : les lignes cartographiées aujourd’hui, la ligne 19 telle que tracée d’après l’étude de 2018-2019, et notre approximation du corridor de BHNS prévu. Source : `figures/bus_network_2030.png`, sur `main` (ticket 19, PR #33), script `scripts/03b_bus_network_2030.py` (légendes en anglais).*

## 3. Méthode

### 3.1 Grille de population

La grille a des cellules de 100 m sur les sept zones. Chaque cellule porte des habitants HCP 2024 répartis selon le motif GHS-POP, comme décrit plus haut. Les totaux de zone sont toujours pris sur les cellules, jamais sur des unités plus grossières.

![Grille de population](figures/population.png)

*Figure 2. Habitants par km² sur la grille de 100 m, totaux HCP 2024 répartis selon le motif GHS-POP 2020. Source : `figures/population.png` sur `origin/main` (grille de population, PR #24), script `scripts/03_population_grid.py` (légendes en anglais).*

### 3.2 Temps de marche jusqu’à un arrêt

Pour chaque cellule, nous calculons la plus courte marche le long du réseau piéton d’OpenStreetMap jusqu’à l’arrêt le plus proche de chaque définition, à 4,5 km/h (75 m par minute, fixé dans `config/assumptions.yaml`). Dix minutes font donc 750 m sur le réseau de rues, le haut de la fourchette habituelle de 400 à 800 m. « Au-delà » est strict : plus de 10 minutes. Nous donnons 5, 10 et 15 minutes.

Deux règles traitent les cas limites, et toutes deux ne font que raccourcir les marches. Une cellule à plus de 300 m de toute rue (706 habitants, 0,05 %) est chronométrée sur la ligne droite × 1,3 et comptée à part. Une cellule qui contient un arrêt prend la plus courte entre sa marche sur le réseau et la ligne droite jusqu’à cet arrêt × 1,3 ; cela raccourcit 539 cellules comptant 68 303 habitants, dont 52 étaient au-delà de 10 minutes de marche.

### 3.3 Hexagones

Pour la description et pour les itinéraires, nous regroupons les cellules en hexagones H3 de résolution 8 (environ 0,7 km²) : 500 hexagones sur les zones, dont 367 avec des habitants, dont les populations totalisent 1 395 900. Chacun porte le temps de marche moyen de ses habitants, le nombre de lignes ayant un arrêt à moins de 500 m de son centre (arrêts actuels), la densité, la distance au centre-ville et la croissance du bâti 2015-2020. Un hexagone reçoit la zone qui compte le plus de ses habitants ; 89 hexagones chevauchent des zones, si bien que 76 787 habitants (5,5 %) se trouvent dans un hexagone étiqueté d’une zone voisine ; Souani est la plus touchée (34 568 de ses 110 723 habitants). Tout chiffre d’accès ci-dessous est un nombre d’habitants ; les nombres d’hexagones n’apparaissent que pour décrire la règle, toujours à côté des habitants qu’ils comptent.

### 3.4 Déserts définis par une règle écrite

L’audit de la méthode (section 7) a constaté que la première définition des déserts, par classes k-means, redessinait surtout les zones et fixait d’avance le nombre de déserts. La définition a été réécrite avant d’être exécutée. La règle est fixée dans `config/assumptions.yaml` :

1. un hexagone est **éloigné** quand au moins la moitié de ses habitants sont à plus de 10 minutes de marche d’un arrêt (table 2030, tous les arrêts) ;
2. les hexagones éloignés qui partagent un côté forment un groupe ;
3. un groupe est un **désert de transport** quand il compte au moins 1 000 habitants au-delà de 10 minutes de marche.

Zéro groupe est un résultat admis. La règle est aussi exécutée à 5 et 15 minutes, avec 500 et 2 000 habitants, avec l’autre définition des arrêts, et avec Gueznaia jamais éloignée.

**Les k-means ne font que décrire.** Nous classons les 351 hexagones comptant au moins un habitant sur cinq variables standardisées (densité, croissance du bâti, temps de marche, lignes à moins de 500 m, distance au centre). Les trois taux de zone ne sont pas des entrées, car ils n’ont qu’une valeur par zone. Le score de silhouette retient k = 4 (0,367, contre 0,272 à 0,344 pour k = 3, 5 et 6). L’accord entre classes et zones (indice de Rand ajusté) est de 0,047, contre 0,487 quand on ajoute les taux de zone, ce qui confirme que les taux dessinaient les zones. Sur 200 rééchantillonnages bootstrap, l’indice de Rand ajusté moyen est de 0,825 (0,54 au 5e centile) ; le type à la croissance la plus rapide compte 19 hexagones et 5 687 habitants (0,4 %), donc nous ne concluons pas que les quartiers à croissance rapide sont les déserts. Les classes nomment des types de quartiers ; elles ne nomment pas de déserts.

### 3.5 Itinéraires

La méthode des itinéraires suit `docs/plan.md` §6 et les décisions du chef d’équipe du 8 décembre, écrites après l’audit.

**Deux vies d’un itinéraire.** Le jour de match, les supporters montent à l’un des 7 points de prise en charge (gare de Tanger-Ville, Corniche, Place de la Ligue arabe, Place Faro, parking de la route de Rabat, Merkala, et l’aéroport, notre ajout) et vont sans arrêt jusqu’au stade, donc un détour ne leur coûte que du temps de trajet. Après le tournoi, le même tracé peut circuler comme ligne du quotidien avec des arrêts.

**Candidats** (ticket 10). Pour chaque point de prise en charge : le tracé direct (la référence, ce que la ville a fait circuler en 2025), et des détours par 1 à 3 points de passage, effectués à l’aller seulement ou dans les deux sens. Les points de passage sont le centre de chaque groupe de désert et ses hexagones les plus peuplés. Les lignes du quotidien, les prolongements de lignes existantes, les déviations et les lignes séparées ne commencent et ne finissent qu’à des terminus admis, choisis par une règle écrite (terminus existants, ronds-points cartographiés assez grands pour qu’un bus de 12 m y tourne, points de prise en charge, le stade) sur des rues praticables par un bus. Les tracés viennent de plus courts chemins sur le réseau routier, avec des variantes de rues ajoutées. Le générateur ne classe ni ne choisit.

**Scores.** Jour de match (ticket 11) : supporters à chaque point = capacité × part des navettes × la répartition des origines, partagés également entre les points d’un groupe ; minutes supplémentaires par supporter par rapport au tracé direct le plus rapide sous la même règle de temps, donc aucune minute supplémentaire n’est négative ; bus et bus-km supplémentaires. Quotidien (ticket 12) : temps de trajet porte à destination (centre-ville, gare, zones d’emploi), marche + la moitié de l’attente + trajet, au plus une correspondance, avant et après, plafonné par trajet ; fréquences actuelles tirées de l’étude de lignes ; taux d’usage mesuré sur les lignes actuelles comme voyageurs ÷ habitants à moins de 10 minutes de marche de leurs arrêts, utilisé en valeur basse, moyenne et haute.

**Critères.** Un objectif, les minutes-personnes nettes : taux d’usage × horizon × minutes économisées par les habitants par jour − minutes perdues par les supporters − minutes perdues par les voyageurs actuels sur les déviations. Limites : minutes supplémentaires par supporter de 5, 10 ou 15 (chacune rapportée) ; « justifié par les habitants actuels » (avec une croissance nulle, les minutes nettes d’un détour dépassent celles du tracé direct au même point) ; flotte après le match ; budget du quotidien ; place aux terminus ; aptitude des rues. Rapportés, jamais ajoutés au score : emplois et services accessibles, qui en bénéficie, coût d’exploitation, recouvrement avec les lignes existantes, stabilité.

**Le programme** (ticket 13, corrigé après l’audit). Le schéma de jour de match x[r] (exactement un par point de prise en charge) est séparé de z[l], « la ligne du quotidien l circule après le tournoi », et l’économie des habitants n’est créditée que par z. Un tracé direct n’est jamais écarté par une limite. Cinq niveaux sont résolus et montrés côte à côte :

1. **approche habituelle** : toutes les navettes directes, aucune ligne du quotidien ; 0 par définition et toujours réalisable. C’est la référence.
2. **Run A** : les détours des navettes et les lignes du quotidien qu’ils deviennent.
3. **navettes directes plus les mêmes lignes** : toutes les navettes directes, avec des lignes du quotidien choisies parmi les mêmes candidats mais non liées au tracé d’une navette. Run A moins cette ligne est le prix de lier une ligne au tracé d’une navette. Ce ne peut pas être positif, par construction : une ligne peut toujours circuler sans détourner la navette.
4. **Run B** : navettes directes plus lignes séparées, prolongements et déviations, et les lignes de Run A exploitées séparément. Il n’est appelé plafond que si le contrôle « Run B ≥ niveau 3 » passe.
5. Le gain de Run A sur l’approche habituelle, séparé entre ce que ses lignes économisent et ce que ses détours coûtent aux supporters.

Chaque plafond de détour (5, 10, 15 minutes) et chaque horizon (30, 365, 1 825 jours) est résolu au taux d’usage bas. La stabilité est testée dans 28 cas qui changent une hypothèse à la fois, et dans 8 cas combinés ajoutés après l’audit (10 % de bus en réserve avec chaque taux d’usage et chaque règle de temps), donnés à part. Pour chaque résolution, le script compte les détours qui pouvaient être choisis : sous le plafond, justifiés par les habitants actuels et tenant dans la flotte. Quand aucun n’est choisi et qu’aucun ne pouvait l’être, il affiche « no detour is picked, and none could be chosen under these limits » (aucun détour n’est choisi, et aucun ne pouvait l’être sous ces limites).

## 4. Résultats : accès à pied

Tous les chiffres de cette section sont sur la table des arrêts 2030, sauf mention contraire dans la ligne.

| Cas (au-delà de 10 minutes de marche) | Tous les arrêts | Sans les lignes régionales et industrielles |
|---|---|---|
| **Cas principal** : table des arrêts 2030, motif GHS-POP, 4,5 km/h | **74 972 (5,4 %)** | **98 050 (7,0 %)** |
| Arrêts cartographiés aujourd’hui seulement (sans ligne 19, sans BHNS) | 80 792 (5,8 %) | 119 671 (8,6 %) |
| Six zones sans Gueznaia (part de leurs habitants) | 50 202 (3,8 %) | 55 864 (4,3 %) |
| Second motif de population : total de chaque zone réparti également sur ses cellules habitées non industrielles | 199 367 (14,3 %) | 244 055 (17,5 %) |
| Ligne droite × 1,45 au lieu du réseau de rues | 72 743 (5,2 %) | 95 848 (6,9 %) |
| Vitesse de marche 4 km/h (calcul de l’auditeur) | 105 040 (7,5 %) | 127 915 (9,2 %) |
| Vitesse de marche 5 km/h (calcul de l’auditeur) | 56 949 (4,1 %) | 80 020 (5,7 %) |
| Au-delà de 5 minutes | 458 949 (32,9 %) | 478 419 (34,3 %) |
| Au-delà de 15 minutes | 21 481 (1,5 %) | 43 692 (3,1 %) |

*Source : `access_sensitivity.csv` et `access_by_zone.csv` (ticket 06, script `scripts/04_walk_access.py`, PR #34, sur `main`).*

À moins de 10 minutes plus au-delà de 10 minutes égale la population HCP dans chaque zone. Le second motif de population est un motif délibérément pessimiste, pas un maximum : d’autres répartitions égales donnent des chiffres plus élevés (214 548 si l’on garde les cellules industrielles, calcul de l’auditeur). Il montre combien la réponse repose sur l’endroit où GHS-POP place les gens à l’intérieur de chaque zone.

**Par zone** (au-delà de 10 minutes de marche, table des arrêts 2030) :

| Zone | Habitants (HCP 2024) | Tous les arrêts | Sans les lignes régionales et industrielles |
|---|---|---|---|
| Gueznaia | 88 673 | 24 770 (27,9 %) | 42 186 (47,6 %) |
| Médina | 342 492 | 23 581 (6,9 %) | 23 646 (6,9 %) |
| Bni Makada | 567 326 | 12 630 (2,2 %) | 12 630 (2,2 %) |
| Mghogha | 252 177 | 9 573 (3,8 %) | 9 768 (3,9 %) |
| Al Bahraoyine | 15 457 | 2 944 (19,0 %) | 7 235 (46,8 %) |
| Laaouama | 19 052 | 1 268 (6,7 %) | 2 378 (12,5 %) |
| Souani | 110 723 | 207 (0,2 %) | 207 (0,2 %) |
| **Total** | **1 395 900** | **74 972 (5,4 %)** | **98 050 (7,0 %)** |

*Source : `access_by_zone.csv` (ticket 06).*

À lire avec prudence :

- Avec tous les arrêts, Gueznaia et Médina comptent à peu près le même nombre d’habitants au-delà de 10 minutes de marche (24 770 et 23 581), et Gueznaia a la part la plus élevée (27,9 %). Avec l’autre définition des arrêts, Gueznaia en compte le plus (42 186), et Gueznaia et Al Bahraoyine ont à peu près la même part (47,6 % et 46,8 %).
- L’ordre change avec la méthode. En ligne droite × 1,45, Médina en compte plus que Gueznaia (22 477 contre 18 758). Sous le second motif de population, Médina en compte environ deux fois plus que Gueznaia, et Al Bahraoyine a la part la plus élevée.
- La part de Gueznaia est élevée, mais la plupart des habitants loin d’un arrêt vivent ailleurs : 50 202 des 74 972 sont hors de Gueznaia.

**Les ajouts de 2030 changent peu l’accès à pied.** La ligne 19 et le BHNS font passer le chiffre de 80 792 à 74 972 (tous les arrêts). En ligne droite, 228 072 habitants vivent à moins de 500 m d’une station de BHNS, mais seuls 3 782 d’entre eux ne sont pas déjà à moins de 500 m des arrêts actuels ; avec la ligne 19, les deux amènent 4 435 habitants de plus à moins de 500 m d’un arrêt (0,3 %). Tous deux suivent des routes qui ont déjà des arrêts. Ce calcul porte sur l’emplacement des arrêts, pas sur la fréquence ou la vitesse des bus, il ne mesure donc pas ce que le BHNS change pour les voyageurs.

![Accès à pied sur la table des arrêts 2030](figures/walk_access.png)

*Figure 3. Temps de marche de chaque cellule de 100 m jusqu’à l’arrêt le plus proche sur la table des arrêts 2030 (arrêts cartographiés aujourd’hui + ligne 19 telle que tracée + stations de BHNS prévues). À gauche : tous les arrêts. Au milieu, marqué « urban » : sans les arrêts desservis uniquement par des lignes régionales ou industrielles. À droite : part des habitants de chaque zone au-delà de 10 minutes de marche. Le panneau de droite ne montre que le cas principal ; l’ordre des zones change avec la méthode (section 4). Source : `figures/walk_access.png` (ticket 06, PR #34, sur `main` ; légendes en anglais).*

## 5. Résultats : déserts de transport

Selon la règle écrite, 135 hexagones sont éloignés. Sept groupes franchissent le seuil de 1 000 habitants : 42 hexagones comptant 36 046 habitants, dont 30 905 (85,7 %) sont au-delà de 10 minutes de marche. Ces 30 905 représentent **41,2 % de tous les habitants au-delà de 10 minutes de marche**. Les 44 067 autres habitants au-delà de 10 minutes de marche vivent dans des cellules éparses ou de petits groupes hors de tout désert. Selon la règle telle que fixée, un itinéraire visant uniquement les groupes de désert passe près d’au plus 41,2 % des habitants loin d’un arrêt.

| Groupe | Zone | Hexagones | Habitants | Au-delà de 10 minutes |
|---|---|---|---|---|
| D1 | Gueznaia | 6 | 18 743 | 15 529 |
| D2 | Bni Makada | 1 | 5 975 | 4 983 |
| D4 | Mghogha | 7 | 3 617 | 3 059 |
| D3 | Gueznaia | 16 | 3 397 | 3 393 |
| D6 | Gueznaia | 7 | 1 691 | 1 319 |
| D5 | Médina | 4 | 1 347 | 1 347 |
| D7 | Médina | 1 | 1 276 | 1 276 |
| **Les 7** | | **42** | **36 046** | **30 905** |

*Source : `desert_centres.parquet` et `cluster_diagnostics.csv` (ticket 08, script `scripts/06_deserts.py`, PR #36, sur `main`). Zones telles que données dans cette table.*

Trois des sept groupes et 23 831 des 36 046 habitants sont à Gueznaia. Si les hexagones de Gueznaia ne sont jamais comptés comme éloignés, il reste 4 groupes, comptant 12 215 habitants, dont 10 664 au-delà de 10 minutes de marche : 14,2 % de tous les habitants au-delà de 10 minutes de marche, ou 21,1 % de ceux qui vivent hors des hexagones de Gueznaia. Médina compte 23 581 habitants au-delà de 10 minutes de marche, mais seuls 2 623 d’entre eux sont dans un groupe de désert.

**Les valeurs de jugement de la règle elle-même** (nombre de groupes, et part de tous les habitants au-delà du seuil qui vivent dans un groupe de désert) :

| Arrêts, seuil | ≥ 500 habitants éloignés | ≥ 1 000 (principal) | ≥ 2 000 |
|---|---|---|---|
| Tous les arrêts, 5 min | 12 groupes, 39,8 % | 11 groupes, 39,7 % | 9 groupes, 39,0 % |
| Tous les arrêts, 10 min | 11 groupes, 45,5 % | **7 groupes, 41,2 %** | 4 groupes, 36,0 % |
| Tous les arrêts, 15 min | 4 groupes, 40,1 % | 3 groupes, 36,4 % | 2 groupes, 30,6 % |
| Sans les lignes régionales et industrielles, 10 min | 10 groupes, 58,4 % | 8 groupes, 56,5 % | 5 groupes, 52,2 % |
| Sans les lignes régionales et industrielles, 15 min | 6 groupes, 72,5 % | 5 groupes, 70,7 % | 3 groupes, 64,8 % |

*Source : `cluster_diagnostics.csv` (ticket 08).*

Avec tous les arrêts et le seuil de 50 %, la part reste entre 30,6 % et 45,5 % pour les seuils et planchers que nous avons testés. Elle n’est pas stable sous les autres choix. Le seuil de 50 % a été fixé avant tout résultat ; les autres seuils, dans nos tables depuis le 12 décembre, donnent 58,7 % avec un seuil de 40 % (8 groupes, 63 957 habitants, 43 980 au-delà de 10 minutes de marche) et 40,2 % avec un seuil de 60 %. Deux hexagones de Médina avec 45 % de leurs habitants au-delà de 10 minutes de marche (10 333 habitants dans ce cas) tombent juste sous le seuil. Sans les arrêts desservis uniquement par des lignes régionales ou industrielles, la part va de 52,2 % à 58,4 % à 10 minutes et de 64,8 % à 72,5 % à 15 minutes, car Gueznaia (de 180 à 68 arrêts) et Laaouama (de 93 à 30) perdent alors la plupart de leurs arrêts, et Al Bahraoyine 20 de ses 47.

Les groupes de désert sont des périphéries peu peuplées (1 164 habitants par km² en moyenne), pas des quartiers denses. La moitié des habitants des déserts au-delà de 10 minutes de marche (15 573 sur 30 905) sont entre 10 et 15 minutes d’un arrêt.

**Types de quartiers.** Les quatre types k-means comptent 1 054 053, 326 102, 10 052 et 5 687 habitants. Ils décrivent la ville ; ils ne servent pas à tracer les déserts.

![Groupes de désert et types de quartiers](figures/deserts_map.png)

*Figure 4. Groupes de désert D1 à D7 selon la règle écrite (hachurés), sur les quatre types de quartiers k-means (couleurs, une description seulement). Les numéros 1 à 5 sont les hexagones choisis pour une vérification sur imagerie. La légende de la figure dit « checked » ; la vérification n’a pas encore été faite (section 7). Les lignes et arrêts dessinés sont le réseau actuel ; la règle utilise les arrêts 2030. Source : `figures/deserts_map.png` (ticket 09, script `scripts/06b_deserts_map.py`, PR #37, sur `main`, où la légende a été corrigée le 12 décembre ; légendes en anglais).*

## 6. Itinéraires

Les paramètres des itinéraires de la section 3.5 ont été fixés dans `config/assumptions.yaml` (8 décembre, commit `db19d36` ; sur `main` : `63a2195`) avant qu’aucun itinéraire ne soit évalué : chaque plafond, fourchette et valeur de jugement, avec sa justification, et la valeur de chacun utilisée pour les phrases de synthèse.

<!-- ROUTES-RESULTS -->

**Ce qui a été exécuté.** Les tickets 10 à 13 ont été exécutés sur les tables réelles les 13 et 14 décembre, après la remise. Le ticket 10 donne 5 881 lignes candidates. L’ensemble de base en compte 2 741 : 19 navettes directes, 37 détours de navettes et 2 685 candidats du quotidien (lignes nouvelles, prolongements, déviations et lignes séparées) ; les 3 140 autres n’entrent que dans le cas de l’ensemble élargi. Le ticket 13 résout les niveaux de la section 3.5 dans 28 cas à une hypothèse à la fois et 8 cas combinés, chacun à trois plafonds de détour et trois horizons : 324 résolutions par niveau. Chaque ticket est une pull request en brouillon (#42 à #45) avec son propre audit de biais ; aucune n’est fusionnée.

**Détours.** Dans les 28 cas à une hypothèse à la fois (252 résolutions), aucun détour ne pouvait être choisi. Dans 26 d’entre eux il n’y a aucun bus en réserve, et chaque détour demande plus de bus que son tracé direct. Aucun détour candidat n’ajoute 5 minutes ou moins par supporter, dans aucun cas. Dans les deux cas avec des bus en réserve, aucun détour n’est à la fois sous le plafond et justifié par les habitants actuels. Ces cas ne montrent donc pas que le programme a pesé les détours et les a écartés : les limites les ont retirés avant. Ils ne testent pas l’idée.

Les 8 cas combinés donnent 10 % de bus en réserve avec chaque taux d’usage (bas, moyen, haut) et chaque règle de temps (celle du cas principal ; grands axes non chronométrés plus vite ; navettes à 15 km/h). Dans leurs 72 résolutions, 28 détours pouvaient être choisis, dans 15 résolutions, et un détour est choisi dans les 15. C’est toujours le même (`sh_place_ligue_arabe_010`, par le centre du groupe de désert 7). Il ajoute 9,3 minutes par supporter avec des navettes à 15 km/h (choisi aux plafonds de 10 et de 15 minutes), 11,0 avec les grands axes non chronométrés plus vite et 13,3 avec la règle de temps du cas principal (plafond de 15 minutes seulement). Il est choisi sur 5 ans, ou sur 1 an au taux d’usage haut. Au taux d’usage bas, il est choisi dans 3 résolutions, sous les deux autres règles de temps. Avec la règle de temps du cas principal, il n’est choisi qu’aux taux moyen et haut : au taux bas, son bilan propre sur 5 ans est positif (105 428 minutes-personnes) mais plus petit que ce que donne le tracé direct depuis le même point de prise en charge avec sa ligne la plus forte (157 031), donc le programme ne le compte pas comme justifié.

**Une correction de la façon de chronométrer les détours (14 décembre).** Avec les grands axes chronométrés plus vite, le tracé direct prenait les rues les plus rapides sous cette règle, tandis que chaque détour gardait les rues les plus rapides à vitesse unique. Deux de nos audits l’avaient relevé : les minutes de plus des détours étaient une borne supérieure, ce qui pèse contre eux. Chaque détour prend maintenant le plus rapide des chemins que nous tenons par ses propres points de passage, comme les tracés directs (`scripts/07b_detour_paths.py`). Aucun itinéraire, point de passage, point de prise en charge ni limite ne change, et avec une vitesse unique sur toutes les rues chaque score est identique. Les lignes du quotidien n’ont pas été reconstruites sur les nouvelles rues (voir les limites). Avec la règle de temps du cas principal, les détours faits à l’aller seulement qui tiennent sous le plafond de 15 minutes passent de 6 à 16 sur 25. Le détour ci-dessus est passé de 19,4 à 13,3 minutes de plus par supporter, et son bilan sur 5 ans au taux d’usage bas de -186 926 à +105 428 minutes-personnes. Avant la correction, un détour était choisi dans 7 des 72 résolutions combinées ; après, dans 15. Le tableau 1, les 28 cas à une hypothèse à la fois et tous les chiffres de Run B sont inchangés. Nous avons fait cette correction après avoir vu les résultats, et elle va dans le sens de notre propre idée ; les deux versions sont dans le dépôt (branche `routes-report` avant, `detour-timing` après).

Là où un détour est choisi, Run A donne encore moins que des navettes directes avec des lignes choisies librement. Avec les grands axes non chronométrés plus vite, le taux d’usage bas et 5 ans : Run A 252 738 minutes-personnes (les habitants économisent 775 122, les supporters perdent 522 384) ; le niveau 3 donne 1 215 022 et Run B 2 354 218. Sur les 15 résolutions, Run A donne 21 % à 62 % du niveau 3. C’est vrai par construction, comme le dit la section 3.5, ce n’est donc pas un résultat. Cette comparaison ne teste donc pas l’idée non plus ; le test est le bilan propre du détour, au paragraphe suivant.

Dans ce modèle, un détour n’est choisi que si trois conditions sont réunies : des bus en réserve pour lui (6 à 9 bus de plus que ce que demandent les navettes directes, par exemple 348,3 contre 339,5 avec la règle de temps du cas principal, contre 280 achetés), des supporters qui acceptent les minutes qu’il ajoute, et assez d’habitants qui prennent sa ligne assez longtemps. Avec la règle de temps du cas principal, le détour le plus proche de l’équilibre ajoute 13,3 minutes par supporter. Sur 5 ans, sa ligne économise aux habitants plus que le détour ne coûte aux supporters à chaque taux d’usage mesuré (de 105 428 minutes-personnes au taux bas, les minutes des supporters étant compensées au bout de 4,3 ans). Avec les grands axes non chronométrés plus vite, où rien ne dépend de la correction, le même bilan est de 214 560. Sur 1 an, il lui manque 484 127 minutes-personnes au taux bas et 163 789 au taux moyen, et il passe devant au taux haut (de 833 481). Sur 30 jours, aucun détour ne compense ce qu’il coûte, dans aucun cas.

*Tableau 1. Cas principal (taux d’usage bas 0,20 %, croissance nulle, aucun bus en réserve, budget de 2 % des bus-km actuels). Minutes-personnes nettes par rapport à l’approche habituelle ; les mêmes à chaque plafond de détour.*

| Niveau | 30 jours | 1 an | 5 ans | Bus-km par an |
|---|---|---|---|---|
| Approche habituelle (référence) | 0 | 0 | 0 | 0 |
| Run A : toutes les navettes directes, lignes sur leurs tracés | 5 164 | 62 828 | 314 138 | 387 476 |
| Navettes directes, lignes choisies librement (niveau 3) | 19 973 | 243 004 | 1 215 022 | 428 204 |
| Run B : navettes directes, changements au réseau actuel (plafond) | 38 699 | 470 844 | 2 354 218 | 431 670 |

*Source : `run_a_vs_run_b.csv` (ticket 13, `scripts/10_stress_test.py`, PR #45). Run A moins le niveau 3 vaut −14 809, −180 177 et −900 884 : le prix de lier une ligne au tracé d’une navette. Si les lignes de Run A s’arrêtent après le tournoi, il vaut 0. Les 5 164 de Run A sur 30 jours font 172 minutes-personnes par jour. Run B compte en entier chaque trajet allongé ; lu autrement, sa valeur sur 30 jours est de 38 763 ou 40 878.*

**Ce que Run B choisit.** Run B choisit des changements au réseau actuel parmi les 2 685 candidats du quotidien. Le budget du cas principal est de 2 % des 21 720 016 bus-km annuels actuels. Les lignes à 5 % et 10 % sont deux des cas de stabilité, pas une recommandation.

*Tableau 2. Run B à trois budgets : un an, taux d’usage bas, croissance nulle.*

| Budget | Changements choisis | Minutes-personnes nettes par an | Bus-km par an | Minutes nettes par bus-km |
|---|---|---|---|---|
| 2 % (cas principal) | 4 : 2 lignes nouvelles ; déviations de L13 et LI9 | 470 844 | 431 670 | 1,09 |
| 5 % | 7 : 3 lignes nouvelles ; prolongements de L2, L6, L7 ; déviation de LI9 | 638 348 | 1 073 807 | 0,59 |
| 10 % | 10 : 4 lignes nouvelles ; prolongements de L2, L6, L7, L10, L20 ; déviation de LI9 | 818 049 | 2 169 685 | 0,38 |

*Source : `chosen_sets.csv` et `network_effect.csv` (`scripts/11_network_effect.py`). 470 844 par an font 1 290 minutes-personnes par jour pour toute la ville.*

Au budget de 2 %, les 431 670 bus-km sont tous ceux des deux lignes nouvelles. La déviation de LI9 est chiffrée à 0 bus-km et donne environ la moitié des 470 844 minutes nettes ; la déviation de L13 donne 42 minutes-personnes par an pour 30 habitants et n’est choisie que parce qu’elle ne coûte rien dans le modèle. Sans les deux déviations, l’ensemble donne 241 671, soit 0,56 minute par bus-km (523 614 à 5 % et 701 554 à 10 %). Les trois ensembles ne sont pas emboîtés : seule la déviation de LI9 est dans les trois, et les lignes nouvelles de l’ensemble à 2 % ne sont dans aucun des deux autres. C’est pourquoi certains comptes ci-dessous baissent quand le budget monte. Chaque bus-km ajouté rapporte moins : 0,26 minute nette de 2 % à 5 %, 0,16 de 5 % à 10 %.

Qui en bénéficie : habitants des carrés où le trajet moyen raccourcit d’au moins le nombre de minutes donné (tous les habitants / ceux à plus de 10 minutes de marche d’un arrêt aujourd’hui / ceux des groupes de désert).

| Trajet plus court de | 2 % (4 changements) | 5 % (7 changements) | 10 % (10 changements) |
|---|---|---|---|
| plus de 0 min | 340 005 / 40 369 / 17 476 | 540 588 / 54 622 / 28 981 | 1 019 863 / 61 381 / 29 615 |
| 0,5 min ou plus | 229 518 / 33 672 / 12 693 | 282 553 / 38 222 / 14 027 | 372 709 / 41 622 / 14 465 |
| 1 min ou plus | 129 933 / 30 241 / 10 740 | 149 742 / 33 882 / 11 578 | 172 914 / 36 401 / 11 930 |
| 2 min ou plus | 32 861 / 22 249 / 8 753 | 65 061 / 27 205 / 10 045 | 80 413 / 31 765 / 10 099 |
| 5 min ou plus | 4 537 / 4 225 / 1 705 | 5 690 / 4 317 / 2 414 | 7 299 / 3 268 / 1 056 |

*Source : `network_effect.csv`. Sur 1 395 900 habitants, 74 972 loin d’un arrêt et 36 046 dans les groupes de désert. Seule la colonne à 2 % est le cas principal ; les deux autres sont des cas de stabilité.*

Les économies sont petites. Là où un trajet raccourcit, c’est de 1,0 minute en moyenne au budget de 2 % (médiane 0,8), de 0,9 à 5 % et de 0,6 à 10 % ; à 10 %, la moitié des habitants comptés économisent moins de 2 secondes par trajet. Dans les groupes de désert, la moyenne est de 2,3, 1,6 et 1,5 minutes. Au taux d’usage bas, les 340 005 habitants de la première ligne font environ 670 personnes qui prennent ces lignes un jour donné, et les 129 933 avec une minute ou plus environ 255. Sans les deux déviations, 65 857 habitants ont un trajet plus court d’une minute ou plus au budget de 2 %, et non 129 933.

Dans chacun des trois ensembles, 100 191 habitants vivent dans des carrés où un trajet s’allonge, à cause de la déviation de LI9 : de 0,2 minute par trajet en moyenne, de 0,5 minute ou plus pour 7 782 d’entre eux, de 1 minute ou plus pour 3 418, et jusqu’à 6,8 minutes. Le tableau ne fait pas le solde des deux effets : 8 763 de ces habitants (ensemble à 2 % ; 32 673 et 58 243 dans les autres) sont aussi comptés ci-dessus, parce qu’une autre ligne choisie raccourcit leur trajet. Ces chiffres comptent chaque habitant d’un carré, pas les personnes qui prendraient le bus : c’est le taux d’usage qui les transforme en minutes. Nous donnons tous les seuils parce que le seuil de 1 minute de la figure 5 a été choisi après avoir vu les chiffres.

Le taux d’usage fixe l’ordre de grandeur. Au budget de 2 %, Run B donne 470 844 minutes-personnes nettes par an au taux d’usage mesuré bas (0,20 %), 1 494 187 au moyen (0,62 %) et 4 680 035 au haut (1,95 %).

![Changements au réseau actuel à trois budgets](figures/network_changes.png)

*Figure 5. Les lignes de bus actuelles (en gris) et les changements choisis par Run B à des budgets de 2 %, 5 % et 10 % des bus-km actuels (en orange), avec les carrés où le trajet moyen raccourcit. Un an, taux d’usage bas, croissance nulle. Seul le panneau à 2 % est le cas principal ; les deux autres sont des cas de stabilité. Les carrés où le trajet change de moins de 0,5 minute ne sont pas dessinés ; ceux où un trajet s’allonge de 0,5 minute ou plus sont en rouge (7 782 habitants). Dans les titres, le pourcentage porte sur les 74 972 habitants loin d’un arrêt. Au budget de 2 %, le plus grand groupe de désert (18 743 habitants) compte 213 habitants avec une minute ou plus, et deux groupes (3 397 habitants au sud-ouest, 1 347 au nord) n’en comptent aucun. Le seuil de 1 minute des titres des panneaux a été choisi après avoir vu les chiffres ; le tableau ci-dessus donne tous les seuils. Source : `figures/network_changes.png`, script `scripts/11_network_effect.py` (branche `routes-report` ; légendes en anglais).*

![Chaque détour candidat face aux quatre niveaux](figures/tradeoff.png)

*Figure 6. Chacun des 37 détours candidats, aux trois taux d’usage mesurés : minutes perdues par les supporters sur tous les matchs, face à ses minutes nettes propres avec sa ligne du quotidien la plus forte, à 30 jours, 1 an et 5 ans, paramètres du cas principal par ailleurs (aucun bus en réserve). Les points au-dessus de zéro sont des détours qui compenseraient ce qu’ils coûtent si un bus en réserve existait et si les supporters acceptaient leurs minutes de plus ; les croix marquent ceux au-delà du plafond de 15 minutes. Run A, le niveau 3, Run B et l’approche habituelle sont tracés au plafond de 15 minutes. Les quatre niveaux sont tracés au taux d’usage bas seulement : un point de détour au taux moyen ou haut ne doit pas leur être comparé (Run B sur un an vaut 1 494 187 au taux moyen et 4 680 035 au taux haut). Au taux d’usage bas, un détour est au-dessus de zéro, sur 5 ans seulement (105 428), depuis la correction du 14 décembre ; aucun avant. Les minutes nettes propres d’un détour comprennent celles de sa ligne, que la ligne donnerait aussi sans le détour. Source : `figures/tradeoff.png`, script `scripts/10_stress_test.py` (PR #45 ; légendes en anglais).*

![Run A là où il détourne une navette](figures/run_a_detour.png)

*Figure 7. Run A dans un cas combiné où il détourne une navette au taux d’usage bas : 10 % de bus en réserve, grands axes non chronométrés plus vite, plafond de 15 minutes, 5 ans. La navette détournée (violet) ajoute 11,0 minutes par supporter et demande 559,5 bus après un match contre 552,3 pour les navettes directes ; les supporters perdent 522 384 minutes-personnes, les habitants en économisent 775 122 avec les deux lignes de Run A (orange), soit 252 738 nettes. Le même budget avec toutes les navettes directes et des lignes choisies librement donne 1 215 022, et les mêmes lignes économisent aux habitants les mêmes minutes avec la navette laissée directe. Des 3 résolutions où Run A choisit un détour au taux d’usage bas, c’est celle où la navette est chronométrée sur les rues dessinées ; elle choisissait déjà le détour avant la correction du 14 décembre. Ce n’est pas le cas principal, où aucun détour ne peut être choisi. Source : `figures/run_a_detour.png`, script `scripts/11_network_effect.py` (branche `detour-timing` ; légendes en anglais).*

## 7. Limites et prochaines étapes

**Comment la méthode a été vérifiée.** Un audit de la méthode (PR #31, `docs/audit.md`) a donné 40 constats : 3 bloquants, 33 à corriger avant la remise, 4 à énoncer comme limites. La plupart des constats portaient sur des choix qui penchaient vers notre hypothèse. Chaque ticket exécuté sur les données réelles a ensuite eu son propre audit de biais. Les audits ont été faits par des agents d’IA ; le même assistant a aidé à écrire des parties antérieures du dépôt, ils ne sont donc pas entièrement indépendants. Les pull requests (PR) des tickets 03, 06 à 10 et 19 et de l’audit ont été fusionnées le 13 décembre sans relecture par un membre de l’équipe.

**Constats bloquants et où ils en sont.**

1. *Le programme n’était pas entièrement spécifié pour le tracé direct* (une seule variable pour la navette et sa ligne du quotidien ; le critère 6 pouvait écarter un tracé direct qui n’économise rien). Corrigé dans les décisions : x et z sont séparés, l’approche habituelle est toujours réalisable et vaut 0, et aucun tracé direct n’est jamais écarté. Exécuté sur Tanger les 13 et 14 décembre (section 6).
2. *Le détour se voyait créditer les minutes de la ligne du quotidien, et Run B ne pouvait pas contenir cette ligne.* Corrigé dans les décisions : la ligne « navettes directes plus les mêmes lignes » est ajoutée, et Run B inclut les lignes de Run A exploitées séparément. Exécuté sur Tanger les 13 et 14 décembre (section 6).
3. *Les classes de déserts redessinaient surtout les zones et fixaient d’avance le nombre de déserts.* Corrigé : les déserts suivent la règle écrite de la section 3.4, zéro est admis, et les k-means sont une description (accord avec les zones 0,047).
4. *Audit propre au ticket 03 : la limite de dépose au stade (180 bus par heure, aucune source trouvée) a été déduite de notre propre demande.* Elle couvre la pointe d’avant-match (169,9 bus par heure) mais pas la pointe d’après-match que mesure le ticket 11 (339,8). Selon les décisions, la dépose est un contrôle affiché pour l’ensemble du plan de jour de match, pas une contrainte sur les itinéraires. Depuis le 12 décembre, l’entrée vaut 350 et précise que c’est un ordre de grandeur affiché, pas une limite.

**Sensibilité du chiffre principal.**

- *Le motif de population n’est pas validé sous le niveau de la zone.* En prédisant chacun des quatre arrondissements à partir du total des quatre, le motif GHS-POP se trompe de 10 % à 37 % (médiane 19,8 %), au-dessus du seuil de réussite de 15 % fixé dans la spécification (`population_check.csv`). Les trois communes, où la grille est la plus éloignée du HCP (Gueznaia −51,9 %), ne sont pas dans ce test. Le HCP fixe le total de chaque zone ; l’endroit où les habitants se trouvent à l’intérieur d’une zone est une estimation de la grille, et chaque nombre d’habitants au-delà de 10 minutes de marche en dépend.
- *Vitesse de marche.* Beaucoup d’habitants sont près de la limite : 26 886 entre 9 et 10 minutes et 15 988 entre 10 et 11 (calcul de l’auditeur). À 4 km/h, environ 105 000 habitants (7,5 %) sont au-delà de 10 minutes de marche avec tous les arrêts ; à 5 km/h, environ 57 000 (4,1 %). Un demi-km/h fait varier le chiffre principal d’un quart à 40 %.
- *Motif de population.* Le second motif donne 199 367 (14,3 %), plus de deux fois et demie le cas principal.
- *Définition des arrêts.* Écarter les lignes régionales et industrielles donne 98 050 (7,0 %). Cela écarte des lignes d’après leur nom, pas d’après la fréquence des bus, et fait passer Gueznaia de 180 arrêts à 68.
- *Zones industrielles.* Le chiffre principal n’a pas été recalculé avec la règle des zones industrielles désactivée. Gueznaia, où cette règle retire le plus d’habitants de la grille, compte 33 % des habitants au-delà de 10 minutes de marche avec tous les arrêts et 43 % avec l’autre définition.

**Limites des temps de marche.**

- Chaque cellule de 100 m est rattachée à sa rue la plus proche. Là où cette rue ne mène pas directement à un arrêt proche, la marche est surestimée : environ 6 300 des 74 972 habitants au-delà de 10 minutes de marche ont un arrêt à moins de 375 m en ligne droite. Nous ne pouvons pas distinguer une vraie coupure d’un chemin absent d’OpenStreetMap.
- À Gueznaia, les marches par les rues font 1,52 fois la ligne droite, contre 1,45 dans les autres zones. Si ses rues étaient aussi directes qu’ailleurs, les habitants au-delà de 10 minutes de marche y passeraient de 24 770 à 18 758. La proximité des totaux de la ville par les rues et en ligne droite n’est pas un contrôle indépendant, car le 1,45 a été mesuré sur le même réseau.
- Les 24 arrêts cartographiés sans ligne ne sont pas comptés ; les ajouter réduit le chiffre d’environ 0,5 %.

**Limites des données** (les quatre limites de l’audit, et celles des tickets).

- *Les données d’arrêts sont le réseau de l’ancien exploitant.* Les arrêts et les lignes ont été cartographiés par des bénévoles, surtout en octobre 2024, et sont étiquetés avec l’exploitant précédent, Alsa. Depuis décembre 2025, un nouvel exploitant fait circuler les bus ; 280 bus ont été achetés pour lui, contre 190 sous Alsa, et aucune liste de ses lignes n’est publique. Si des arrêts ont été ajoutés, moins d’habitants sont loin d’un arrêt que nous ne le comptons.
- *Les points de prise en charge viennent de la Coupe d’Afrique 2025.* Six des 7 sont les points des navettes de 2025 (le portail de l’exploitant en montre quatre : gare, Corniche, Place de la Ligue arabe, route de Rabat ; Merkala vient d’un article de presse et Place Faro d’un autre) ; l’aéroport est notre ajout. Le point de la Place de la Ligue arabe est à 533 m du point d’embarquement de 2025 ; lequel des deux sert d’ancrage n’est pas tranché. On ne sait pas d’où partiront les supporters de la Coupe du monde, et aucune autre origine n’est testée.
- *Stade et matchs.* Nous prenons la capacité brute, 75 600 places, et supposons chaque place occupée, ce qui surestime les supporters et ce qu’un détour leur coûte. La FIFA n’a pas publié le nombre de matchs par stade ; nous utilisons 9, le plus qu’un stade accueille en 2026, avec 5 et 7 comme autres valeurs (les minutes perdues par les supporters seraient inférieures de 44 % ou 22 %). La fenêtre de sortie après le match est de 90 minutes, la durée de l’horaire de 2025 et la plus longue possible. Le cas principal des itinéraires utilise 90 minutes ; 60 minutes est l’un des 28 cas d’itinéraires, où les navettes directes seules demandent 509 bus après un match. Une fenêtre plus longue demande moins de bus à la pointe, donc ce choix pousse vers moins de bus supplémentaires et fait paraître les détours moins coûteux en bus qu’ils ne le sont peut-être. Les deux parkings relais avaient 600 places chacun en 2025 ; nos scénarios y font passer de 2 300 à 20 400 supporters en navette par match, ce qui, au-delà d’environ 4 000, demande plus de stationnement qu’il n’en existait.
- *Croissance du bâti.* Les époques 2015 et 2020 de GHSL sont modélisées à partir d’images dont la dernière date de 2018, donc les constructions postérieures à 2018 ne sont pas vues. Cela compte surtout à Gueznaia et Laaouama. La croissance du bâti par hexagone est un rapport sur une petite base dans 165 des 367 hexagones (moins de 1 % de bâti en 2015).
- *Le plus grand groupe de désert repose sur un seul hexagone.* D1 (18 743 habitants) dépend d’un hexagone voisin de la zone industrielle de Gueznaia comptant 12 621 habitants, 35 % de tous les habitants des déserts. Ses habitants de la grille sont multipliés par 3,72 pour atteindre le total communal du HCP après retrait des zones industrielles. La règle des déserts n’a pas été réexécutée sous le second motif de population.
- *Petites règles qui penchent dans le même sens.* Les arrêts des nouvelles lignes seraient placés là où ils atteignent le plus d’habitants alors que la vitesse des bus est une moyenne fixe, donc des arrêts supplémentaires ne coûtent aucun temps. L’attente vaut la moitié du temps entre deux bus sur toutes les lignes, ce qui surestime l’attente sur les lignes peu fréquentes.
- *Les ajouts de 2030 sont nos tracés.* Le corridor de BHNS fait 20,7 km contre 22 km annoncés ; 49 % de sa longueur est sur les quatre rues que nomme l’annonce, le reste est notre liaison par plus court chemin, et les stations sont à intervalles égaux. La ligne 19 est tracée avec 55 arrêts contre 26 dans l’étude, supposée circuler en 2030 bien que l’exploitant ait changé, et sa partie ouest double probablement la ligne cartographiée LI19. La ligne 19 passe à 1 034 m du terminal de l’aéroport ; le test de 500 m du ticket a été modifié après avoir vu le résultat, en une mesure enregistrée qui ne bloque qu’au-delà de 1 500 m. Ses 445 m du stade ne sont pas indépendants de la façon dont nous avons placé le tracé. Le cas « BHNS non construit » n’est donné que par la ligne des arrêts actuels. Les lignes LI5 et LI8 ont un dernier arrêt erroné dans OpenStreetMap ; leurs longueurs et leurs terminus dans nos tables sont faux.
- *Variables des hexagones.* « Lignes à moins de 500 m » est compté depuis le centre de l’hexagone sur les arrêts actuels, alors que le temps de marche utilise les arrêts 2030. Une valeur de 0 ne veut pas dire aucun bus à proximité : 52 % des habitants de ces hexagones sont à moins de 10 minutes d’un arrêt. Le temps de marche d’un hexagone est une moyenne sur ses habitants, pas un nombre d’habitants loin d’un arrêt.

**Limites des résultats d’itinéraires** (les audits des tickets 10 à 13 et les décisions du 14 décembre).

- La moitié du chiffre principal de Run B repose sur des déviations chiffrées à zéro : au budget de 2 %, les deux déviations apportent 229 173 des 470 844 minutes-personnes nettes pour 0 bus-km et 0 minute perdue par les voyageurs actuels dans nos tables. Sans elles, l’ensemble donne 241 671 (0,56 par bus-km), proche du niveau 3.
- Jusqu’au 14 décembre, chaque détour gardait, avec les grands axes chronométrés plus vite, les rues les plus rapides à vitesse unique, donc ses minutes de plus étaient une borne supérieure. C’est corrigé (section 6), après que les résultats ont été vus. Pour 17 des 45 lignes de détour, le chemin le plus rapide sous une règle de temps ou sous les deux emprunte deux fois un tronçon de rue dans le même sens, ce que nos règles d’itinéraire interdisent ; ces détours prennent le plus rapide des autres chemins que nous tenons, et leurs minutes de plus restent une borne supérieure. La ligne d’un détour n’a pas été reconstruite : elle reste sur les rues d’avant. Avec les grands axes chronométrés plus vite, le seul détour choisi partage 46 % des rues de sa ligne (97 % avant la correction), donc les minutes des supporters et celles des habitants ne sont plus mesurées sur le même tracé. Le bilan de +105 428 repose là-dessus ; celui de +214 560, sous la règle à vitesse unique sur toutes les rues, non. Le bilan de +105 428 est positif dans chacun de nos 28 cas sur 5 ans (le plus petit : +25 088 avec des bus du quotidien à 15 km/h) mais dépend du chemin : 2,2 minutes de plus par supporter le ramènent à zéro.
- Les changements dessinés à la figure 5 sont ceux du cas principal. Le choix de Run B est le même dans 18 des 28 cas à une hypothèse à la fois ; il change, entre autres, avec la vitesse des bus au quotidien, l’intervalle entre les bus et la liste des destinations. Les lignes montrées sont un produit de nos paramètres, pas une proposition.
- Le « trajet moyen » est un trajet modélisé : le temps de porte à destination en bus formel (ou à pied si c’est plus rapide), moyenné à poids égaux sur notre liste fixe de destinations, dont la gare. Ce n’est pas une moyenne des trajets que font les habitants ; aucune enquête de déplacements n’est utilisée.
- Les 28 cas à une hypothèse à la fois n’avaient aucun détour à choisir : aucun bus en réserve dans 26 d’entre eux, et les limites par itinéraire dans les deux autres. Seuls les 8 cas combinés présentent un détour au programme.
- Le cas principal cumule la valeur prudente de chaque hypothèse (taux d’usage mesuré le plus bas, croissance nulle, aucun bus en réserve). Les cas de stabilité changent une valeur à la fois, plus les 8 cas combinés.
- Run A ne peut jamais dépasser le niveau 3, par construction : le modèle ne donne au détour aucun avantage propre (pas de flotte partagée, pas d’arrêt qui n’existe que parce que la navette est passée). Nous donnons l’écart comme le prix de lier une ligne à une navette, pas comme un résultat.
- L’objectif ne compte que des minutes. Les bus-km n’entrent que par la limite de budget, donc une ligne qui économise peu de minutes circule si le budget le permet.
- 608 des 1 576 déviations candidates sont chiffrées à 0 bus-km de plus et 0 minute perdue par les voyageurs, et les deux déviations de Run B au budget de 2 % en font partie. Les voyageurs qui montent à un arrêt supprimé par une déviation ne sont pas comptés dans la perte. Les minutes des déviations ne sont fiables dans aucun sens. Run B est le plus que le programme trouve parmi nos candidats, pas une borne supérieure de ce que la ville pourrait faire.
- Une ligne nouvelle ou un prolongement ne peut que raccourcir des trajets dans ce modèle : il s’ajoute au réseau actuel et aucun bus n’est retiré d’une autre ligne. Que ses minutes soient positives n’est pas un résultat ; seule leur taille l’est.
- Le test « peut-il dire oui » (taux d’usage fixé à 1, 20 % de bus en réserve, plafond de 15 minutes) choisit un détour à chacun des trois horizons depuis la correction du 14 décembre (avant elle, sur 5 ans seulement). Sa règle de réussite, un détour à au moins un horizon, a été fixée après que le premier résultat était connu.
- Sous la définition « urban » des arrêts du ticket 12, les lignes régionales prolongées ou déviées gardent des arrêts que les lignes actuelles n’ont pas. C’est une erreur connue ; ce cas n’est utilisé dans aucune phrase.
- Les navettes directes seules demandent 340 bus après un match dans le cas principal, contre 280 achetés. Cela suppose 89 voyageurs par bus, la moyenne de 2018-2019 ; à 118, ce serait 256.
- La réserve de bus des cas combinés est une part des bus dont les navettes directes ont besoin, qui comprennent une pause de 10 minutes à chaque terminus, notre propre choix.
- Là où un aller-retour dure plus que la fenêtre de sortie, la formule compte quand même au détour des bus de plus en proportion de sa longueur. Cela surestime le coût en bus des détours.
- Les comptes de « qui en bénéficie » sont des habitants de carrés de 100 m, pas des usagers du bus, et reposent sur la même grille de population que les sections 4 et 5.
- Les identifiants des lignes du quotidien du ticket 10 ne sont pas stables d’une exécution à l’autre ; les 5 881 lignes sont celles de l’exécution du 13 décembre.

**Ce qu’une personne doit confirmer avant que ces résultats soient définitifs.**

- Les 10 hexagones (3 193 habitants, 0,2 %) dont la croissance du bâti dépasse +100 %, expliquée par le script comme des bases petites ou doublées mais non vérifiée sur imagerie.
- La lecture sur imagerie satellite des 5 plus grands hexagones de désert (`docs/desert-check.md`) ; la table de lecture est encore vide. Une réussite montrerait que l’étiquette n’est pas un artefact dans les cas les plus nets, pas que chaque hexagone de désert est de l’habitat.
- Les coordonnées des 12 points d’ancrage sur deux sources chacune, la source pour Place Faro, et la valeur de dépose du constat bloquant 4.
- Les 33 constats marqués « à corriger avant la remise ».

**Prochaines étapes.** Faire relire les quatre pull requests d’itinéraires (#42 à #45) par un membre de l’équipe et corriger le cas « urban » du ticket 12 ; chiffrer les déviations qui ne coûtent aujourd’hui rien ; ajouter le cas des zones industrielles à la table de sensibilité ; faire relire ce qui a été fusionné par un membre de l’équipe et faire lire l’imagerie.

## 8. Reproductibilité

Avec Python 3.11 et `uv`. Sur `main`, `run_all.py` exécute les scripts 00 à 07 (depuis le 13 décembre, à la fusion des PR #32 à #37 et #39). Il exécutera aussi les scripts d’itinéraires une fois les pull requests #42 à #45 fusionnées :

```bash
uv sync
uv run python scripts/run_all.py        # tous les scripts dans l'ordre ; finit par "All done."
uv run python scripts/check_repo.py     # paramètres, fichier HCP, aucune donnée égarée
```

- Chaque valeur incertaine est dans `config/assumptions.yaml`, avec son rôle, son unité, sa justification et ses autres valeurs ; chaque jeu de données est dans `config/sources.yaml` avec son lien, sa licence et sa date d’extraction. Les fichiers de données ne sont pas versionnés, sauf le fichier HCP ; les scripts téléchargent ce dont ils ont besoin.
- Chaque script vérifie ses propres tests de fusion et s’arrête avec un message clair si l’un d’eux échoue. Le script d’accès à pied s’exécute en environ 11 secondes.
- Scripts : `00_boundaries.py`, `01_hcp_tables.py`, `02_bus_network.py`, `03_population_grid.py`, `03b_bus_network_2030.py`, `04_walk_access.py`, `05_hexagons.py`, `06_deserts.py`, `06b_deserts_map.py`, `07_routes.py`. Les scripts d’itinéraires `08_matchday_score.py`, `09_daily_score.py`, `10_stress_test.py` et `11_network_effect.py` sont sur les branches des pull requests #42 à #45 (`routes-direct-lines`, `matchday-score`, `daily-score`, `route-evaluation`) et sur `routes-report`. Le script 10 demande environ 50 minutes et 16 Go de mémoire la première fois, et environ 14 minutes quand les programmes résolus sont gardés sur disque (`ROUTE_EVAL_STORE`).
- Les résultats de ce rapport viennent des branches `walk-access` (PR #34), `hexagons` (PR #35), `bus-network-2030` (PR #33), `anchors` (PR #32), `deserts` (PR #36), `deserts-map` (PR #37) et `audit` (PR #31), exécutées sur les données réelles le 8 décembre 2026 et fusionnées dans `main` le 13 décembre. Les résultats d’itinéraires de la section 6 viennent de l’exécution du 14 décembre (02 h 56 à 03 h 10, commit `710ee03` sur `route-evaluation`) et de `scripts/11_network_effect.py`.
