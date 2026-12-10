# M3 — Bases de secours et réseau radio (PLNE + théorie des graphes)

**Responsable :** Kallel · **Classe :** PLNE / PLM (CH3, couverture par ensembles) + graphe (arbre couvrant minimal, Kruskal)
**Code :** `modules/m3_bases/model.py` (partie A), `modules/m3_bases/kruskal.py` (partie B), `modules/m3_bases/temps.py` (temps de secours sans M8) · **Page :** `app/pages/3_Bases.py` · **Tests :** `tests/test_m3_model.py`, `tests/test_mock_m3.py`

> Deux jeux de données : la **ville fictive** (`data/mocks/`, 8 zones, 6 sites), qui sert aux tests et aux mocks des modules aval, et les **données réelles** (`data/base/`), filtrées par gouvernorat avec `core/loader.py` (40 zones, 8 sites). Sur les données réelles, M3 tourne **dans la chaîne complète** (`core/pipeline.py`, bouton « Tout résoudre ») : budget de M1, temps de trajet et zones isolées de M8, couverture de M2. Les résultats du §5 et du §6 sont ceux de cette chaîne, sur le gouvernorat de Tunis, pour les scénarios `data/scenarios/S0.json` à `S5.json`.

## 1. Rôle dans la crise

Pendant l'inondation, les équipes de secours et les vivres partent de bases ouvertes dans des sites candidats (casernes, hôpitaux, dépôts). M3 décide **quelles bases ouvrir**, au moindre coût, pour que chaque zone soit atteinte en moins de `T_max` minutes et ravitaillée, puis **relie ces bases et le centre de commandement par un réseau radio de secours de coût minimal**.

| Entrée | Origine | Usage |
|---|---|---|
| `temps` (origine, destination, temps_min) | M8 (secours sans M8 : §2.4) | temps t(i,j) zone ↔ site, ensembles A(i), N(i) |
| `isolees` (zone) | M8 | sites exclus, zones en accès nautique |
| `couverture` (zone, couverte, …) | M2 | une zone non couverte par les capteurs exige 2 bases |
| `budgets["B_bases"]` | M1 | contrainte de budget |
| `nodes.csv` (+ `roads.csv`) | données communes | coûts fixes, capacités, demandes, coordonnées, risque |

| Sortie (contrat `core/contracts.py`) | Vers |
|---|---|
| `bases` (base) | M4, M5, M7 |
| `affectation` (zone, base) | M4, M5 |
| `liaisons_radio` (base_a, base_b, cout_dt) | KPI, cartes |

Chaque zone reçoit toujours une base de rattachement dans `affectation` (même isolée ou mal desservie), pour que M4 et M5 aient un point de départ.

## 2. Partie A — localisation des bases (PLNE / PLM)

C'est l'exemple des casernes de pompiers du CH3 (couverture par ensembles), enrichi d'une affectation, d'un ravitaillement avec capacités, d'un budget et de contraintes logiques. Les variables de ravitaillement sont continues : le modèle complet est un **PLM** (binaires + continues).

### 2.1 Formulation

**Ensembles**

- `J` : sites candidats ; `I` : zones ;
- `A(i)` : sites reliés à la zone `i` par la route (temps connu) ;
- `N(i) = { j ∈ A(i) autorisé : t(i,j) ≤ T_max }` : sites qui atteignent la zone à temps. Si `N(i)` est vide, la zone est **hors délai** et `N(i) = A(i)` ;
- `I_R ⊆ I` : zones qui exigent **au moins 2** bases (risque ≥ 9, ou zone non couverte par les capteurs de M2).

**Paramètres**

- `f(j)` coût fixe d'ouverture (DT) ; `Cap(j)` capacité logistique (t) ; `q(i)` demande de vivres (t) ;
- `t(i,j)` temps de trajet (min) ; `B = B_bases` (M1) ; `T_max` ;
- `k(i) = min(2, |N(i)|)` pour `i ∈ I_R` ;
- poids : `ε = 1` DT/min, `ε_w = 0,01` DT/(t·min) ; pénalités `P_nd = 10⁷`, `P_red = 10⁶`, `P_pen = 1 000` DT/t.

**Variables**

- `y(j) ∈ {0,1}` : ouvrir la base `j` ;
- `x(i,j) ∈ {0,1}`, `j ∈ N(i)` : la zone `i` dépend de la base `j` (base de rattachement) ;
- `w(i,j) ≥ 0`, `j ∈ A(i)` : tonnes de vivres envoyées de `j` vers `i` ;
- écarts : `nd(i) ∈ [0,1]` zone non desservie, `m(i) ≥ 0` seconde base manquante, `p(i) ≥ 0` tonnes non livrées.

**Objectif**

```text
min  Σ_j f(j)·y(j) + ε·Σ t(i,j)·x(i,j) + ε_w·Σ t(i,j)·w(i,j)
     + P_nd·Σ nd(i) + P_red·Σ m(i) + P_pen·Σ p(i)
```

**Contraintes**

| # | Contrainte | Sens |
|---|---|---|
| (1) | `Σ_{j∈N(i)} y(j) + nd(i) ≥ 1` ∀ i | couverture : une base à moins de T_max |
| (2) | `Σ_{j∈N(i)} y(j) + m(i) ≥ k(i)` ∀ i ∈ I_R | « au moins 2 » bases (risque élevé ou zone non surveillée) |
| (3) | `Σ_{j∈N(i)} x(i,j) + nd(i) = 1` ∀ i | une seule base de rattachement |
| (4) | `x(i,j) ≤ y(j)` | « si » la zone dépend de j, « alors » j est ouverte |
| (5) | `Σ_{j∈A(i)} w(i,j) + p(i) = q(i)` ∀ i | ravitaillement de la zone |
| (6) | `w(i,j) ≤ q(i)·y(j)` | vivres seulement depuis une base ouverte |
| (7) | `Σ_i w(i,j) ≤ Cap(j)·y(j)` ∀ j | capacité (contrainte de charge fixe x ≤ M·y du CH3) |
| (8) | `Σ_j f(j)·y(j) ≤ B` | budget M1 (contrainte de sac à dos) |
| (9) | `y(j) = 0` si site interdit, ou dans une zone isolée (M8) | sites exclus |
| (10) | `y, x ∈ {0,1}` ; `w, nd, m, p ≥ 0` | domaine |

### 2.2 Choix de modélisation

- **Pénalités hiérarchisées.** `P_nd = 10⁷ > P_red = 10⁶ >` coût d'une base (60 à 95 kDT) `> P_pen = 1 000 DT/t`. Tant que le budget le permet, (1) et (2) se comportent comme des contraintes dures. Si le budget est trop faible (S3), le modèle **reste réalisable** et dit ce qui manque — zones non desservies, redondance, tonnes non livrées — au lieu de renvoyer « infaisable » et de bloquer toute la chaîne.
- **Ravitaillement partagé.** Une zone a **une** base de rattachement (`x`, utile à M4 / M5), mais ses vivres peuvent venir de **plusieurs** bases (`w`). C'est indispensable sur les données réelles : Tunis demande 174,8 t, plus que n'importe quelle base (145 à 160 t).
- **Zone hors délai** (aucun site à moins de T_max) : toute base accessible par la route peut la desservir ; elle est signalée.
- **Zone sans route** (isolée par M8, ou aucun chemin vers un site) : retirée du modèle, puis rattachée à la base ouverte la plus proche, avec le mode d'accès « nautique » (M4 impose une équipe nautique).
- **Unités** : `capacite_base` est lue en kg et convertie en tonnes (`facteur_capacite = 0,001`).
- **Centre de commandement** : nœud donné en paramètre (N01 pour la ville fictive), sinon la zone la plus peuplée de l'extrait (Tunis, N0001, pour le gouvernorat de Tunis).

### 2.3 Taille

Ville fictive : 6 `y`, 16 `x`, 48 `w`, 8 `nd`, 2 `m`, 8 `p` = **88 variables, 97 contraintes**. Tunis (chaîne complète, S0) : **759 variables, 800 contraintes**, résolu en 0,2 s. Les deux restent sous la limite de la licence Gurobi restreinte (2 000), mais l'équipe utilise la licence académique.

### 2.4 Temps de trajet : M8, et un calcul de secours

`temps.py` calcule les plus courts chemins (networkx, Dijkstra) depuis chaque site candidat sur le **réseau routier complet** (`data/base/roads.csv`), puis garde les paires site ↔ zone de l'extrait. Si l'on ne gardait que les routes internes au gouvernorat, le graphe se morcellerait (les carrefours intermédiaires, hors du gouvernorat, disparaissent) et presque toutes les zones paraîtraient isolées. Inondation, comme le prévoit la fiche M8 : un arc `inondee = 1` est **ralenti** (× 1,5) ou **supprimé**.

**M8 est intégré** : dans la chaîne et sur la page M3 (mode « Tunisie »), les temps et les zones isolées viennent de `modules/m8_evacuation` (KPI `source_temps = M8`). Ce calcul de secours n'est utilisé que si M3 est lancé seul, sans sortie de M8. Il a servi à développer M3 avant que M8 existe ; sur Tunis, avec les mêmes réglages d'inondation, M8 donne exactement les mêmes temps (test `test_m8_donne_les_memes_temps_que_le_provisoire_de_m3`). Le scénario S1 de la chaîne est plus fin : M8 ne coupe que les routes inondées entre deux lieux de risque 10 (484 routes) et ralentit les autres × 2.

## 3. Partie B — réseau radio (théorie des graphes)

**Définitions**

- Un **graphe non orienté pondéré** `G = (V, E, c)` : des sommets `V`, des arêtes `E` (paires de sommets) et un coût `c(e)` par arête.
- Un graphe est **connexe** s'il existe un chemin entre toute paire de sommets.
- Un **arbre** est un graphe connexe sans cycle ; avec `n` sommets il a exactement `n − 1` arêtes.
- Un **arbre couvrant** de `G` est un arbre qui contient tous les sommets de `G` ; l'**arbre couvrant minimal** (ACM) est celui dont la somme des coûts est minimale. C'est le réseau le moins cher qui relie tout le monde : une liaison de plus créerait un cycle inutile, une de moins couperait le réseau.

**Graphe du réseau radio.** Sommets : le centre de commandement `CC` et les bases ouvertes. Graphe complet : une arête par paire, de coût

```text
c(a,b) = distance(a,b) [km] × 1 300 DT/km  +  5 000 DT si la liaison traverse une zone inondée
```

La distance est la distance à vol d'oiseau (formule de Haversine). Une liaison « traverse » une zone inondée si elle passe à moins de 1,5 km de son centre. Les zones inondées sont les zones de risque ≥ 9 et les zones sans route. Le coût au km est calé sur la colonne `cout_radio_dt / distance_km` de `roads.csv` (1 227 à 1 429 DT/km).

**Algorithme de Kruskal** (codé à la main, `kruskal.py`)

```text
trier les arêtes par coût croissant
chaque sommet forme sa propre composante  (union-find)
pour chaque arête (a, b) dans l'ordre :
    si find(a) ≠ find(b) :      # a et b dans deux composantes différentes
        garder l'arête ; union(a, b)
    sinon : la rejeter          # elle fermerait un cycle
    arrêter quand n − 1 arêtes sont gardées
```

La structure union-find (compression de chemin + union par rang) rend chaque test presque constant ; le coût total est dominé par le tri, en `O(|E| log |E|)`.

**Trace sur la ville fictive, scénario S0 (5 sommets : CC, S02, S03, S05, S06).** Les 10 arêtes candidates :

| Arête | Distance (km) | Relais | Zone traversée | Coût (DT) |
|---|---:|:---:|---|---:|
| CC – S02 | 8,479 | | | 11 022,11 |
| CC – S03 | 2,289 | | | 2 975,64 |
| CC – S05 | 5,456 | | | 7 092,75 |
| CC – S06 | 12,559 | ✓ | Z02 | 21 326,29 |
| S02 – S03 | 10,742 | ✓ | Z01 | 18 964,83 |
| S02 – S05 | 8,351 | | | 10 856,04 |
| S02 – S06 | 5,526 | ✓ | Z02 | 12 183,44 |
| S03 – S05 | 6,292 | | | 8 179,58 |
| S03 – S06 | 14,579 | ✓ | Z01, Z02 | 23 952,39 |
| S05 – S06 | 9,880 | | | 12 843,52 |

| Étape | Arête | Coût (DT) | Décision | Composantes après l'étape |
|---:|---|---:|---|---|
| 1 | CC – S03 | 2 975,64 | retenue | {CC, S03} {S02} {S05} {S06} |
| 2 | CC – S05 | 7 092,75 | retenue | {CC, S03, S05} {S02} {S06} |
| 3 | S03 – S05 | 8 179,58 | **rejetée** (cycle CC–S03–S05) | {CC, S03, S05} {S02} {S06} |
| 4 | S02 – S05 | 10 856,04 | retenue | {CC, S02, S03, S05} {S06} |
| 5 | CC – S02 | 11 022,11 | **rejetée** (cycle) | {CC, S02, S03, S05} {S06} |
| 6 | S02 – S06 | 12 183,44 | retenue → 4 arêtes = n − 1, fin | {CC, S02, S03, S05, S06} |

**Arbre radio : 4 liaisons, 33 107,87 DT.** `networkx.minimum_spanning_tree` donne le même coût (test `test_reseau_radio_m3_egal_networkx`), ainsi que sur 20 graphes aléatoires de 2 à 12 sommets (`test_kruskal_meme_cout_que_networkx`). La liaison S02 – S06 paie un relais (elle longe La Goulette, Z02) mais reste la moins chère pour rattacher S06.

Sur Tunis (S0), Kruskal retient d'abord CC – S0215 (676 DT), puis S0050 – S0051 (1 281 DT) : les hôpitaux Aziza Othmana et Charles Nicolle sont voisins, et les relier entre eux coûte moins cher que de les relier chacun au centre. La troisième arête, CC – S0050 (2 028 DT), réunit les deux composantes : **3 liaisons, 3 985,51 DT**. L'arbre n'est donc pas une simple étoile autour du centre.

| Étape | Arête | Coût (DT) | Décision | Composantes après l'étape |
|---:|---|---:|---|---|
| 1 | CC – S0215 | 676,37 | retenue | {CC, S0215} {S0050} {S0051} |
| 2 | S0050 – S0051 | 1 281,08 | retenue | {CC, S0215} {S0050, S0051} |
| 3 | CC – S0050 | 2 028,06 | retenue → 3 arêtes = n − 1, fin | {CC, S0050, S0051, S0215} |

## 4. Résultats — ville fictive (S0)

`B_bases = 300 000 DT` (M1), `T_max = 15 min`.

| Base ouverte | Coût fixe (DT) | Zones desservies |
|---|---:|---|
| S02 Station Port Rades | 75 000 | Z04, Z07 |
| S03 Station Bab Saadoun | 85 000 | Z01, Z05, Z08 |
| S05 Station Charguia | 78 000 | Z03 |
| S06 Station Kram | 60 000 | Z02, Z06 |
| **Total** | **298 000** | 8 zones, temps moyen 8,1 min, max 14 min, 81 t de vivres toutes livrées |

**Lecture.** Trois bases sont imposées par la couverture seule : S02 est le seul site à moins de 15 min d'Ezzahra (Z07), S06 le seul pour La Marsa (Z06), S03 le seul pour Manouba (Z08). Le Centre-Ville (Z01, risque 9) exige une seconde base parmi S01, S03, S05 : S05 (78 000 DT) est moins chère que S01 (80 000 DT). Il reste 2 000 DT : **la contrainte de budget est presque active**, et c'est la redondance de Z01 qui la sature.

## 5. Résultats — données réelles, Tunis (chaîne complète, S0)

Extrait `load_directory("data/base", gouvernorat="Tunis")` de la chaîne : 40 zones (**573 t** de vivres), 8 sites candidats (S0001, la caserne, coûte 86 000 DT pour 145 t ; les 7 autres 95 000 DT pour 160 t). Entrées amont : `B_bases = 300 000 DT` (M1), temps et zones isolées de M8 (crue moyenne, routes inondées × 1,5), couverture de M2 (16 zones couvertes sur 40). Les 40 zones ont un risque ≥ 9 : **toutes exigent 2 bases** à moins de `T_max = 30 min` (avec 15 min, l'agglomération, d'environ 18 km de rayon, laisse 17 zones hors délai).

| Base ouverte | Coût (DT) | Capacité / charge (t) | Zones rattachées |
|---|---:|---:|---:|
| S0215 Ordre des Médecins Dentistes de Tunisie | 95 000 | 160 / 160 | 9 |
| S0050 Hôpital Aziza Othmana | 95 000 | 160 / 160 | 11 |
| S0051 Hôpital Charles Nicolle | 95 000 | 160 / 160 | 20 |
| **Total** | **285 000** | **480 / 480** | 40 |

- **Couverture et redondance complètes.** Les 40 zones ont deux bases à moins de 30 min (temps moyen 15,6 min, maximum 29,8 min pour La Goulette).
- **Le budget limite le ravitaillement.** Les trois bases sont pleines : **93 t sur 573 t ne sont pas livrées** (16 %). Il reste 15 000 DT, et une quatrième base coûte au moins 86 000 DT.
- **Tunis (174,8 t) est ravitaillée par deux bases** : 137,2 t depuis S0215 et 37,6 t depuis S0050. Sans le ravitaillement partagé (`w`), le modèle serait infaisable.
- **Qui manque de vivres ?** Les zones les plus éloignées des bases : Fouchana (25,5 t, à 28 min), Radès (14,4 t), La Goulette, Le Kram Ouest, Sidi Fredj, El Bouhaira… Quand la capacité manque, le terme `ε_w·t` fait servir d'abord les zones proches.
- **Budget conseillé pour M1** : avec `B_bases = 371 000 DT`, M3 ouvre 4 bases (S0215, S0001, S0211, S0051) et **livre les 573 t** (radio 7 273 DT). La solution change entièrement : S0050 est remplacée par la caserne S0001 et l'Hôpital Militaire S0211. Jusqu'à 370 999 DT, la solution reste celle de S0 ; au-delà de 371 000 DT, le budget n'est plus actif (même solution à 500 000 DT).

## 6. Scénarios

**Tunis, chaîne complète** (`python -m core.scenarios` ou page « Scénarios » ; `T_max = 30 min`)

| Scénario | Ce qui change pour M3 | Bases | Coût bases (DT) | Radio (DT) | Temps moy. / max (min) | Hors délai | Sans route (nautique) | Sans 2ᵉ base | Vivres non livrés | Écart relaxation |
|---|---|---|---:|---:|---|---:|---:|---:|---:|---:|
| S0 référence | — | S0215, S0050, S0051 | 285 000 | 3 986 | 15,6 / 29,8 | 0 | 0 | 0 | 93 / 573 t | 2,8 % |
| S1 crue centennale | temps et zones isolées de M8 | S0215, S0211, S0051 | 285 000 | 5 895 | 20,2 / **47,3** | **3** | **12** | 0 | 0,6 / 481 t | 0,1 % |
| S2 panne de la centrale | aucun (M6, M7) | identique à S0 | 285 000 | 3 986 | 15,6 / 29,8 | 0 | 0 | 0 | 93 / 573 t | 2,8 % |
| S3 budget total × 0,8 | `B_bases` = **150 000 DT** (M1) | S0050 | 95 000 | 2 028 | 16,4 / 29,8 | 0 | 0 | **40** | **413** / 573 t | **61,7 %** |
| S4 carburant + 30 % | aucun (M6, M7) | identique à S0 | 285 000 | 3 986 | 15,6 / 29,8 | 0 | 0 | 0 | 93 / 573 t | 2,8 % |
| S5 base S0050 inondée | S0050 interdite | S0215, **S0001**, S0051 | 276 000 | 4 985 | 14,9 / 28,0 | 0 | 0 | 0 | **108** / 573 t | 4,3 % |
| Budget 371 000 DT (test) | `B_bases` | S0215, S0001, S0211, S0051 | 371 000 | 7 273 | 14,7 / 28,0 | 0 | 0 | 0 | **0** / 573 t | 8,3 % |

- **S1 — crue centennale.** M8 coupe les 484 routes inondées qui relient deux lieux de risque 10 et ralentit les autres × 2. **12 zones n'ont plus de route** vers un site (Ennasr, El Mnihla, Cité Ettadhamen, La Goulette…) : elles sortent du modèle routier et sont rattachées à la base la plus proche en **accès nautique** (information transmise à M4 et M5). Il reste 481 t à livrer par la route, pour la même capacité (480 t) : il ne manque que 0,6 t. Trois zones restent desservies, mais au-delà de 30 min (Fouchana 34,5 min, Errafaha 35,3 min, El Mnihla 47,3 min). Avec les nouveaux temps, l'Hôpital Militaire S0211 remplace S0050.
- **S2 et S4** ne touchent que l'énergie (M6) et la recharge (M7) : M3 ne dépend ni de l'électricité ni du carburant, sa solution est celle de S0. C'est attendu et ça montre que les effets des scénarios restent là où ils doivent être.
- **S3 — budget réduit de 20 %.** M1 n'a plus que 800 000 DT et ne donne aux bases que leur minimum, **150 000 DT**. Une seule base tient dans ce budget (S0050, 95 000 DT : il reste 55 000 DT, moins que les 86 000 DT de la base la moins chère). Toutes les zones ont encore une base à moins de 30 min, mais aucune n'a sa seconde base (40 zones), et **413 t sur 573 t (72 %) ne sont pas livrées**. Le modèle reste réalisable et chiffre ce qui manque, au lieu de bloquer la chaîne. Le coût d'une baisse de budget de 20 % est donc très inégal : −50 % pour les bases, et un ravitaillement divisé par trois.
- **S5 — base de secours inondée.** S0050, ouverte en S0, est interdite (et retirée des abris de M8). M3 la remplace par la caserne S0001 : **−9 000 DT**, mais 15 t de capacité en moins, donc **108 t non livrées au lieu de 93**. Les 15 000 DT restants ne suffisent toujours pas pour une quatrième base. Le réseau radio devient une étoile autour du centre (4 985 DT, +1 000 DT).

**Ville fictive** (`T_max = 15 min`, `B_bases = 300 000 DT`) : tests de sensibilité sur les mocks

| Test | Bases | Coût bases (DT) | Radio (DT) | Temps moy. / max (min) | Hors délai | Sans 2ᵉ base | Obj. PLM | Obj. relaxation | Écart |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|
| Référence | S02, S03, S05, S06 | 298 000 | 33 108 | 8,1 / 14 | 0 | 0 | 298 071 | 298 071 | 0 % |
| B_bases = 240 000 | S02, S03, S06 | 220 000 | 26 181 | 9,3 / 14 | 0 | 1 (Z01) | 1 220 082 | 983 669 | 19,4 % |
| Site S02 interdit | S01, S03, S04, S06 | 290 000 | 28 236 | 8,9 / **20** | 1 (Z07) | 0 | 290 078 | 290 078 | 0 % |
| T_max = 25 min | S02, S05, S06 | 213 000 | 30 132 | 11,5 / 21 | 0 | 0 | 213 101 | 213 101 | 0 % |
| Z07 isolée (M8) | S01, S03, S04, S06 | 290 000 | 28 236 | 7,3 / 12 | 0 | 0 | 290 056 | 290 056 | 0 % |
| B_bases = 100 000 | S03 | 85 000 | 2 976 | 9,0 / 14 | 0 | 2 | 43 085 056 | 36 900 060 | 14,4 % |

Sans S02, aucun site n'atteint Ezzahra en 15 min ; Z07 est servie par S04 en 20 min : **+6 min sur le temps maximal**. **T_max = 25 min** fait tomber à 3 bases (−85 000 DT), mais le temps moyen passe de 8,1 à 11,5 min : c'est le compromis coût / rapidité.

## 7. Analyse CH3 : relaxation linéaire, arrondi, Branch and Bound

Le module résout aussi la relaxation linéaire (`model.relax()`), où `0 ≤ y, x ≤ 1`.

- **Ville fictive, référence : la relaxation est déjà entière** (écart 0 %, 1 nœud de Branch and Bound : Gurobi conclut dès le nœud racine). Les sites imposés ont `y = 1` dans toute solution, et la seule décision ouverte (S01 ou S05 pour Z01) est une simple comparaison de coûts.
- **Ville fictive, B_bases = 240 000 : la relaxation est fractionnaire.** Elle ouvre `y(S05) = 0,256` : une « fraction de base » remplit une partie de la redondance de Z01 (0,256 × 78 000 = 20 000 DT, exactement le budget restant) et évite une partie de la pénalité. Borne inférieure 983 669 contre 1 220 082 en entier : **écart de 19,4 %**. Arrondir au plus proche donne `y(S05) = 0`, réalisable ici, et c'est justement la solution entière. Arrondir vers le haut (`y(S05) = 1`) coûterait 298 000 DT > 240 000 DT : **solution irréalisable**.
- **Tunis S0 : l'arrondi est réalisable mais pas optimal.** La relaxation ouvre entièrement S0215, S0001 et S0051, et `y(S0211) = 0,25`. Arrondir donne {S0215, S0001, S0051} (276 000 DT, dans le budget), mais c'est la solution de S5 : 108 t non livrées au lieu de 93. L'optimum entier choisit S0050 à la place de S0001, une base que la relaxation laissait à 0. Écart de 2,8 %.
- **Tunis S3 : l'arrondi est irréalisable.** La relaxation ouvre S0050 et `y(S0001) = 0,64` ; arrondir donne deux bases pour 181 000 DT > 150 000 DT. Écart de **61,7 %** : plus le budget est serré, plus la relaxation s'éloigne de la solution entière (2,8 % en S0, 61,7 % en S3). C'est l'illustration du cours : arrondir une solution continue ne suffit pas, il faut le Branch and Bound.
- Gurobi conclut au nœud racine (1 nœud) dans tous les cas, grâce à ses coupes et à son prétraitement, et le gap final est de 0 % (solution prouvée optimale).

## 8. Limites et perspectives

Coût radio à vol d'oiseau (pas de relief ni de portée maximale par liaison) ; un seul centre de commandement ; capacités et demandes issues des données communes, non validées ; les zones sans route (S1) sont rattachées à une base mais leurs vivres partent par voie nautique, hors du modèle de capacité de M3. La redondance est exigée partout à Tunis (toutes les zones ont un risque ≥ 9), ce qui pèse lourd quand le budget baisse (S3). Perspective : un arbre couvrant avec contrainte de degré, ou deux chemins disjoints vers le centre, pour un réseau radio tolérant à une panne.

## 9. Hypothèses retenues

1. `capacite_base` en kg (convertie en t), comparée à `demande_vivres_t`.
2. Centre de commandement : N01 (ville fictive), sinon la zone la plus peuplée de l'extrait (Tunis, N0001).
3. Inondation : temps de M8 (crue moyenne : routes inondées × 1,5 ; S1 : routes inondées entre lieux de risque 10 coupées, les autres × 2). Le calcul de secours de `temps.py` (× 1,5, ou toutes les routes inondées coupées) ne sert que si M8 n'a pas tourné.
4. `T_max` : 15 min (ville fictive), 30 min (gouvernorat réel).
5. Radio : 1 300 DT/km + 5 000 DT par relais.
