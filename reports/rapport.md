# After the Final Whistle

**« Qui, à Tanger, vit loin d’un arrêt de bus formel, et les navettes de la Coupe du monde 2030 pourraient-elles devenir des lignes du quotidien pour ces habitants ? »**

Équipe vastech. Datathon Data-Territoires 2026 (HCP), thème *Urbanisation, habitat et mobilité*. Rapport final, 8 décembre 2026. Références au dépôt mises à jour le 13 décembre 2026, à la fusion de ses pull requests ; aucun chiffre ni figure n’est modifié.

Dépôt : github.com/imhotepagain/after-the-final-whistle

## Résumé

Nous avons placé la population du recensement HCP 2024 des sept zones de Tanger (1 395 900 habitants) sur une grille de 100 m et mesuré, le long du réseau piéton d’OpenStreetMap, le temps de marche de chaque habitant jusqu’à l’arrêt de bus formel le plus proche.

- **Sur la table des arrêts 2030** (les arrêts cartographiés aujourd’hui, plus la ligne 19 telle que tracée d’après l’étude de lignes 2018-2019, plus les stations prévues du BHNS), **74 972 habitants (5,4 %) vivent à plus de 10 minutes de marche d’un arrêt**. Avec les seuls arrêts cartographiés aujourd’hui, le chiffre est de 80 792 (5,8 %).
- Le chiffre dépend de choix que nous avons faits, et nous donnons chaque valeur : 98 050 (7,0 %) si l’on écarte les arrêts desservis uniquement par des lignes régionales ou industrielles ; 199 367 (14,3 %) sous un second motif de population ; environ 105 000 et 57 000 à des vitesses de marche de 4 et 5 km/h.
- Gueznaia et Médina comptent à peu près le même nombre de ces habitants (24 770 et 23 581). Gueznaia a la part la plus élevée sur la grille principale (27,9 %), mais la zone qui arrive en tête change avec la méthode.
- Une règle écrite, fixée avant tout résultat, trouve 7 groupes d’hexagones voisins où la plupart des habitants sont loin d’un arrêt. Ils comptent 30 905 habitants au-delà de 10 minutes de marche (36 046 habitants au total) : **41,2 % de tous les habitants au-delà de 10 minutes de marche, moins de la moitié avec notre règle telle que fixée** (58,7 % si un hexagone était compté comme éloigné à 40 % au lieu de 50 % ; 56,5 % avec l’autre définition des arrêts).
- La méthode des itinéraires (détours de navettes évalués face à la navette directe et face aux alternatives propres à la ville, par un programme en nombres entiers) est spécifiée et auditée. Ses premiers scripts sont versionnés, mais elle n’a pas été exécutée sur Tanger avant l’échéance (section 6).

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
3. **navettes directes plus les mêmes lignes** : les lignes du quotidien de Run A sans détourner les navettes. Run A moins cette ligne est ce que le détour ajoute en lui-même ; ce ne peut pas être positif.
4. **Run B** : navettes directes plus lignes séparées, prolongements et déviations, et les lignes de Run A exploitées séparément. Il n’est appelé plafond que si le contrôle « Run B ≥ niveau 3 » passe.
5. Le gain de Run A sur l’approche habituelle, séparé entre ce que ses lignes économisent et ce que ses détours coûtent aux supporters.

Chaque plafond de détour (5, 10, 15 minutes) et chaque horizon (30, 365, 1 825 jours) est résolu au taux d’usage bas, et la stabilité est testée une hypothèse à la fois. Si tous les choix sont directs, le script affiche « aucun détour ne vaut son coût sous ces limites ».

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

La méthode des itinéraires est spécifiée et auditée mais n’a pas été exécutée sur Tanger avant l’échéance. Ce qui existe :

- le générateur d’itinéraires (ticket 10, `scripts/07_routes.py`, PR #39, sur `main`) : terminus admis, lignes candidates de cinq types, leurs tracés et leurs arrêts ; exécuté sur les tables réelles le 9 décembre, après la remise, il donne 5 884 lignes candidates, dont aucune n’est évaluée ;
- le score de jour de match (ticket 11, `scripts/08_matchday_score.py`, branche `build/t11`) : minutes des supporters, bus et charge au stade pour chaque navette candidate ;
- le score quotidien (ticket 12, `scripts/09_daily_score.py`, branche `build/t12-r2`) : minutes économisées par les habitants et taux d’usage mesuré sur les lignes actuelles ;
- l’évaluation (ticket 13, `scripts/10_stress_test.py`, branche `build/t13-r2`) : le programme en nombres entiers avec les cinq niveaux ci-dessus.

Les trois scripts de score sont des premières versions versionnées. Ils ne sont pas encore intégrés entre eux, exécutés sur les tables réelles, ni relus. Nous ne donnons donc aucun résultat d’itinéraire, aucun itinéraire retenu et aucune minute nette. Le diagnostic n’en dépend pas. Deux de ses résultats éclairent la question des itinéraires : les ajouts de 2030 amènent peu de nouveaux habitants près d’un arrêt, et les groupes de désert comptent moins de la moitié des habitants loin d’un arrêt, donc, selon la règle telle que fixée, des itinéraires visant les groupes de désert passeraient près de moins de la moitié d’entre eux.

## 7. Limites et prochaines étapes

**Comment la méthode a été vérifiée.** Un audit de la méthode (PR #31, `docs/audit.md`) a donné 40 constats : 3 bloquants, 33 à corriger avant la remise, 4 à énoncer comme limites. La plupart des constats portaient sur des choix qui penchaient vers notre hypothèse. Chaque ticket exécuté sur les données réelles a ensuite eu son propre audit de biais. Les audits ont été faits par des agents d’IA ; le même assistant a aidé à écrire des parties antérieures du dépôt, ils ne sont donc pas entièrement indépendants. Les pull requests (PR) des tickets 03, 06 à 10 et 19 et de l’audit ont été fusionnées le 13 décembre sans relecture par un membre de l’équipe.

**Constats bloquants et où ils en sont.**

1. *Le programme n’était pas entièrement spécifié pour le tracé direct* (une seule variable pour la navette et sa ligne du quotidien ; le critère 6 pouvait écarter un tracé direct qui n’économise rien). Corrigé dans les décisions : x et z sont séparés, l’approche habituelle est toujours réalisable et vaut 0, et aucun tracé direct n’est jamais écarté. Pas encore exécuté sur Tanger.
2. *Le détour se voyait créditer les minutes de la ligne du quotidien, et Run B ne pouvait pas contenir cette ligne.* Corrigé dans les décisions : la ligne « navettes directes plus les mêmes lignes » est ajoutée, et Run B inclut les lignes de Run A exploitées séparément. Pas encore exécuté sur Tanger.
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
- *Stade et matchs.* Nous prenons la capacité brute, 75 600 places, et supposons chaque place occupée, ce qui surestime les supporters et ce qu’un détour leur coûte. La FIFA n’a pas publié le nombre de matchs par stade ; nous utilisons 9, le plus qu’un stade accueille en 2026, avec 5 et 7 comme autres valeurs (les minutes perdues par les supporters seraient inférieures de 44 % ou 22 %). La fenêtre de sortie après le match est de 90 minutes, la durée de l’horaire de 2025 et la plus longue possible. Les paramètres des itinéraires n’utilisent que 90 minutes ; le cas de 60 minutes n’a pas été exécuté. Une fenêtre plus longue demande moins de bus à la pointe, donc ce choix pousse vers moins de bus supplémentaires et fait paraître les détours moins coûteux en bus qu’ils ne le sont peut-être. Les deux parkings relais avaient 600 places chacun en 2025 ; nos scénarios y font passer de 2 300 à 20 400 supporters en navette par match, ce qui, au-delà d’environ 4 000, demande plus de stationnement qu’il n’en existait.
- *Croissance du bâti.* Les époques 2015 et 2020 de GHSL sont modélisées à partir d’images dont la dernière date de 2018, donc les constructions postérieures à 2018 ne sont pas vues. Cela compte surtout à Gueznaia et Laaouama. La croissance du bâti par hexagone est un rapport sur une petite base dans 165 des 367 hexagones (moins de 1 % de bâti en 2015).
- *Le plus grand groupe de désert repose sur un seul hexagone.* D1 (18 743 habitants) dépend d’un hexagone voisin de la zone industrielle de Gueznaia comptant 12 621 habitants, 35 % de tous les habitants des déserts. Ses habitants de la grille sont multipliés par 3,72 pour atteindre le total communal du HCP après retrait des zones industrielles. La règle des déserts n’a pas été réexécutée sous le second motif de population.
- *Petites règles qui penchent dans le même sens.* Les arrêts des nouvelles lignes seraient placés là où ils atteignent le plus d’habitants alors que la vitesse des bus est une moyenne fixe, donc des arrêts supplémentaires ne coûtent aucun temps. L’attente vaut la moitié du temps entre deux bus sur toutes les lignes, ce qui surestime l’attente sur les lignes peu fréquentes.
- *Les ajouts de 2030 sont nos tracés.* Le corridor de BHNS fait 20,7 km contre 22 km annoncés ; 49 % de sa longueur est sur les quatre rues que nomme l’annonce, le reste est notre liaison par plus court chemin, et les stations sont à intervalles égaux. La ligne 19 est tracée avec 55 arrêts contre 26 dans l’étude, supposée circuler en 2030 bien que l’exploitant ait changé, et sa partie ouest double probablement la ligne cartographiée LI19. La ligne 19 passe à 1 034 m du terminal de l’aéroport ; le test de 500 m du ticket a été modifié après avoir vu le résultat, en une mesure enregistrée qui ne bloque qu’au-delà de 1 500 m. Ses 445 m du stade ne sont pas indépendants de la façon dont nous avons placé le tracé. Le cas « BHNS non construit » n’est donné que par la ligne des arrêts actuels. Les lignes LI5 et LI8 ont un dernier arrêt erroné dans OpenStreetMap ; leurs longueurs et leurs terminus dans nos tables sont faux.
- *Variables des hexagones.* « Lignes à moins de 500 m » est compté depuis le centre de l’hexagone sur les arrêts actuels, alors que le temps de marche utilise les arrêts 2030. Une valeur de 0 ne veut pas dire aucun bus à proximité : 52 % des habitants de ces hexagones sont à moins de 10 minutes d’un arrêt. Le temps de marche d’un hexagone est une moyenne sur ses habitants, pas un nombre d’habitants loin d’un arrêt.

**Ce qu’une personne doit confirmer avant que ces résultats soient définitifs.**

- Les 10 hexagones (3 193 habitants, 0,2 %) dont la croissance du bâti dépasse +100 %, expliquée par le script comme des bases petites ou doublées mais non vérifiée sur imagerie.
- La lecture sur imagerie satellite des 5 plus grands hexagones de désert (`docs/desert-check.md`) ; la table de lecture est encore vide. Une réussite montrerait que l’étiquette n’est pas un artefact dans les cas les plus nets, pas que chaque hexagone de désert est de l’habitat.
- Les coordonnées des 12 points d’ancrage sur deux sources chacune, la source pour Place Faro, et la valeur de dépose du constat bloquant 4.
- Les 33 constats marqués « à corriger avant la remise ».

**Prochaines étapes.** Évaluer les itinéraires (tickets 11 à 13) sur les tables réelles et donner les cinq niveaux pour chaque plafond de détour et chaque horizon ; ajouter le cas des zones industrielles à la table de sensibilité ; faire relire ce qui a été fusionné par un membre de l’équipe et faire lire l’imagerie.

## 8. Reproductibilité

Avec Python 3.11 et `uv`. Sur `main`, `run_all.py` exécute les scripts 00 à 07 (depuis le 13 décembre, à la fusion des PR #32 à #37 et #39) :

```bash
uv sync
uv run python scripts/run_all.py        # tous les scripts dans l'ordre ; finit par "All done."
uv run python scripts/check_repo.py     # paramètres, fichier HCP, aucune donnée égarée
```

- Chaque valeur incertaine est dans `config/assumptions.yaml`, avec son rôle, son unité, sa justification et ses autres valeurs ; chaque jeu de données est dans `config/sources.yaml` avec son lien, sa licence et sa date d’extraction. Les fichiers de données ne sont pas versionnés, sauf le fichier HCP ; les scripts téléchargent ce dont ils ont besoin.
- Chaque script vérifie ses propres tests de fusion et s’arrête avec un message clair si l’un d’eux échoue. Le script d’accès à pied s’exécute en environ 11 secondes.
- Scripts : `00_boundaries.py`, `01_hcp_tables.py`, `02_bus_network.py`, `03_population_grid.py`, `03b_bus_network_2030.py`, `04_walk_access.py`, `05_hexagons.py`, `06_deserts.py`, `06b_deserts_map.py`, `07_routes.py` ; les scripts de score `08_matchday_score.py` à `10_stress_test.py` sont sur leurs branches de construction.
- Les résultats de ce rapport viennent des branches `walk-access` (PR #34), `hexagons` (PR #35), `bus-network-2030` (PR #33), `anchors` (PR #32), `deserts` (PR #36), `deserts-map` (PR #37) et `audit` (PR #31), exécutées sur les données réelles le 8 décembre 2026 et fusionnées dans `main` le 13 décembre.
