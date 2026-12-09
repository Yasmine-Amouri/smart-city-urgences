# M8 — Réseau routier inondé (théorie des graphes + PLNE)

**Responsable :** Nour · **Classe :** théorie des graphes (plus courts chemins, connexité) + PLNE (plus court chemin, CH3)
**Code :** `modules/m8_evacuation/` (`graphe.py`, `dijkstra.py`, `bfs.py`, `plne.py`, `model.py`, `carte.py`, `importation.py`) · **Page :** `app/pages/8_Evacuation.py` · **Tests :** `tests/test_m8_model.py`, `tests/test_m8_plne.py`, `tests/test_m8_import.py`, `tests/test_page_m8.py` (51 tests)

> M8 tourne **en premier**, juste après M1 : les temps de trajet qu'il calcule servent à M3, M4, M5 et M7. Les résultats ci-dessous sont calculés sur les **données réelles** (`data/base/`), filtrées par gouvernorat avec `core/loader.py` (40 zones, 8 sites), et sur la **ville fictive** (`data/mocks/`) pour les tests.

## 1. Rôle dans la crise

Pendant une inondation, une partie des routes est ralentie par l'eau, une autre est coupée. Tous les modules qui déplacent des équipes, des vivres ou des véhicules ont besoin de savoir **combien de temps prend un trajet** et **quelles zones ne sont plus atteignables par la route**. M8 représente la ville comme un graphe et répond à ces questions.

| Sortie | Contenu | Utilisée par |
|---|---|---|
| `temps` | temps (min) et distance (km) du trajet le plus rapide entre chaque paire de lieux sélectionnés | M3 (bases à moins de `T_max`), M4, M5 (distances des tournées), M7 |
| `chemins` | l'itinéraire correspondant, nœud par nœud (`N0001>N2226>…`) | cartes |
| `isolees` | zones coupées du centre de commandement | M3 (sites exclus), M4 (équipe nautique obligatoire) |
| `tables["abris"]` | itinéraire de chaque zone vers l'abri le plus proche | carte de la page 8, KPI « temps d'accès aux abris » des scénarios |

Le format exact des sorties est fixé dans `core/contracts.py` (identifiants de nœuds `N0001` pour `temps` et `chemins`, de zones `Z0001` pour `isolees`).

## 2. Définitions (théorie des graphes)

- Un **graphe orienté** `G = (V, A)` est un ensemble de **sommets** `V` et d'**arcs** `A ⊆ V × V`. L'arc `(u, v)` va de `u` vers `v` ; il n'implique pas l'arc `(v, u)`.
- Le graphe est **pondéré** si chaque arc `a` porte un poids, ici un **temps de parcours** `t(a) ≥ 0` en minutes.
- Un **chemin** de `o` à `d` est une suite d'arcs `(o, v₁), (v₁, v₂), …, (v_k, d)` ; sa **longueur** est la somme des poids de ses arcs.
- Un **plus court chemin** de `o` à `d` est un chemin de longueur minimale. Sa longueur est la **distance** `δ(o, d)` ; s'il n'existe aucun chemin, `δ(o, d) = +∞`.
- `d` est **atteignable** depuis `o` s'il existe un chemin de `o` à `d`.
- Le **graphe inversé** `Gᵀ` a les mêmes sommets et chaque arc retourné : `(u, v) ∈ A ⇔ (v, u) ∈ Aᵀ`. Les sommets atteignables depuis `s` dans `Gᵀ` sont exactement ceux qui **peuvent rejoindre** `s` dans `G`.
- `δ⁺(v)` désigne les arcs qui **sortent** de `v`, `δ⁻(v)` ceux qui **entrent** dans `v`.

Les notions suivantes servent aussi à M3 (réseau radio) et à M5 (tournées) :

- Un **graphe non orienté** `G = (V, E)` a des **arêtes** `{u, v}` sans sens : on peut les parcourir dans les deux sens.
- Un **cycle** est un chemin qui revient à son point de départ sans repasser deux fois par la même arête. Une tournée de M5 est un cycle qui part d'une base et y revient.
- Un graphe non orienté est **connexe** s'il existe un chemin entre toute paire de sommets. Un graphe orienté est **fortement connexe** si chaque sommet peut atteindre tous les autres. Une zone **non isolée** (§5) est exactement une zone de la même **composante fortement connexe** que le centre : on peut y aller et en revenir.
- Un **arbre** est un graphe connexe sans cycle ; avec `n` sommets, il a exactement `n − 1` arêtes.
- Un **arbre couvrant** d'un graphe connexe est un arbre qui contient **tous** ses sommets et une partie de ses arêtes. Si les arêtes ont un coût, l'**arbre couvrant minimal** est celui dont la somme des coûts est la plus petite : c'est le réseau radio de M3, calculé par l'algorithme de **Kruskal** (trier les arêtes par coût croissant, garder une arête si elle ne crée pas de cycle).

## 3. Modélisation de la ville inondée

**Sommets `V`.** Les zones et les sites candidats (hôpitaux, casernes, centres de santé…) du réseau complet : **2 538 sommets**. Dans les données, chaque lieu sert aussi de carrefour.

**Arcs `A`.** Chaque route de `roads.csv` donne un arc, ou deux si elle est à double sens (`bidirectionnel = 1`) : **6 426 routes → 12 852 arcs**. Si deux routes relient les mêmes sommets dans le même sens, on garde la plus rapide.

**Poids.** `t(a)` = `temps_min` de la route. On garde aussi `distance_km`, pour donner la longueur du chemin le plus rapide (utilisée par M5).

**Effet de l'inondation** (fiche M8 du plan : « le scénario supprime les arcs coupés et multiplie le temps des arcs partiellement inondés »). 2 217 routes sur 6 426 (35 %) sont marquées `inondee = 1`.

| Réglage | Route inondée | Usage |
|---|---|---|
| `facteur_inondation = f` (défaut 1,5) | temps × `f` | crue moyenne (S0) |
| `risque_coupure = r` | **supprimée** si ses deux extrémités ont un risque ≥ `r`, sinon temps × `f` | crue centennale (S1, `r = 10`, `f = 2`) |
| `routes_coupees = True` | toujours supprimée | ancienne version de S1 (voir §8) |

**Le graphe n'est pas filtré par gouvernorat.** On calcule les chemins sur le réseau **complet**, puis on garde les paires de lieux sélectionnés. Si l'on ne gardait que les routes internes au gouvernorat, les carrefours intermédiaires disparaîtraient et le graphe se morcellerait : presque toutes les zones paraîtraient isolées.

## 4. Plus courts chemins : algorithme de Dijkstra

### 4.1 Principe

Dijkstra calcule `δ(s, v)` pour tous les sommets `v`, depuis une source `s`, quand tous les poids sont **positifs ou nuls**. Il maintient une étiquette provisoire `d(v)` (meilleur temps connu) et un ensemble de sommets **fixés**, dont l'étiquette est définitive.

```
d(s) ← 0 ; d(v) ← +∞ pour v ≠ s ; F ← ∅
tant qu'il reste un sommet non fixé d'étiquette finie :
    u ← le sommet non fixé de plus petite étiquette
    F ← F ∪ {u}                                    (d(u) est définitive)
    pour chaque arc (u, v) :
        si d(u) + t(u, v) < d(v) :
            d(v) ← d(u) + t(u, v) ; pred(v) ← u     (relâchement)
```

**Pourquoi c'est juste.** Quand `u` est fixé, tout autre chemin vers `u` passe par un sommet non fixé `w` avec `d(w) ≥ d(u)`, puis ajoute des poids `≥ 0` : il ne peut pas être plus court. C'est pour cela que les poids négatifs sont interdits (ici, un temps est toujours positif ou nul).

**Implémentation** (`modules/m8_evacuation/dijkstra.py`, codée à la main). Le sommet de plus petite étiquette est pris dans une **file de priorité** (`heapq`, tas binaire). Le chemin se reconstruit en remontant `pred` depuis la destination (`reconstruire_chemin`).

**Complexité.** `O((|V| + |A|) log |V|)` par source avec un tas binaire. M8 lance Dijkstra depuis chaque lieu sélectionné (48 à Tunis), soit environ `48 × 15 400 × 11 ≈ 8 × 10⁶` opérations : **0,005 s par source, environ 0,5 s pour tout M8** (PLNE comprise).

### 4.2 Trace sur un exemple

Graphe de 5 sommets (c'est aussi le test `test_dijkstra_exemple_a_la_main`). Toutes les routes sont à double sens sauf `D → E` ; `B–D` est inondée. Poids en minutes, sans facteur d'inondation (`f = 1`) :

![Exemple à 5 sommets pour la trace de Dijkstra](images/m8_exemple_dijkstra.png)

*Figure : Exemple à 5 sommets pour la trace de Dijkstra. (Source modifiable : `images/m8_exemple_dijkstra.mmd`.)*

Trace depuis `A` (en gras : le sommet fixé à cette étape ; `—` : déjà fixé) :

| Étape | Sommet fixé | d(A) | d(B) | d(C) | d(D) | d(E) | Relâchements |
|---|---|---|---|---|---|---|---|
| 0 | — | 0 | ∞ | ∞ | ∞ | ∞ | initialisation |
| 1 | **A** (0) | **0** | 4 (A) | 1 (A) | ∞ | ∞ | B ← 0+4, C ← 0+1 |
| 2 | **C** (1) | — | 3 (C) | **1** | 9 (C) | ∞ | B ← 1+2 = 3 < 4 ; D ← 1+8 = 9 |
| 3 | **B** (3) | — | **3** | — | 8 (B) | ∞ | D ← 3+5 = 8 < 9 |
| 4 | **D** (8) | — | — | — | **8** | 11 (D) | E ← 8+3 = 11 |
| 5 | **E** (11) | — | — | — | — | **11** | aucun arc sortant |

Résultat : `δ(A, ·) = (A 0, C 1, B 3, D 8, E 11)`. En remontant `pred` depuis `E` : `E ← D ← B ← C ← A`, soit le chemin **A → C → B → D → E** (11 min).

**Effet de l'inondation sur le même exemple.** Avec `f = 2`, la route inondée `B–D` vaut 10 : à l'étape 3, `3 + 10 = 13 > 9`, donc `D` garde l'étiquette 9 et le chemin passe par `C → D` (test `test_inondation_ralentit_ou_coupe`). Si `B–D` est coupée, l'arc disparaît du graphe.

### 4.3 Vérification

Sur Tunis, Dijkstra donne les **mêmes temps que `networkx.single_source_dijkstra`** pour 8 sources, routes inondées ralenties ou coupées (`test_dijkstra_egal_networkx_sur_tunis`), et les mêmes temps que la matrice provisoire de M3 (`test_m8_donne_les_memes_temps_que_le_provisoire_de_m3`) : M3 a pu passer de ses temps provisoires à ceux de M8 sans changer ses résultats.

## 5. Connexité : parcours en largeur (BFS) et zones isolées

### 5.1 Définition retenue

Une zone est **isolée** si une équipe partie du centre de commandement **ne peut pas y aller**, **ou** si elle **ne peut pas en revenir**. Le centre est la zone la plus peuplée de la sélection (comme dans M3).

Un seul parcours depuis le centre ne suffit donc pas :

- **BFS sur `G`** depuis le centre → zones **atteignables** (aller) ;
- **BFS sur `Gᵀ`** depuis le centre → zones qui **peuvent rejoindre** le centre (retour) ;
- **isolée** = absente de l'un des deux ensembles.

### 5.2 Algorithme

```
visités ← {s} ; file ← [s]
tant que la file n'est pas vide :
    u ← retirer le premier de la file
    pour chaque arc (u, v) avec v non visité :
        visités ← visités ∪ {v} ; ajouter v en fin de file
```

Implémenté à la main avec `collections.deque` (`modules/m8_evacuation/bfs.py`). Complexité **`O(|V| + |A|)`** : chaque sommet entre une fois dans la file, chaque arc est examiné une fois.

### 5.3 Exemple

Sur le graphe de §4.2, `E` est atteignable depuis `A` (A → C → B → D → E), mais l'arc `D → E` est à sens unique : aucun chemin ne ramène de `E` vers `A`. Le BFS sur `G` trouve `E`, le BFS sur `Gᵀ` ne le trouve pas : **`E` est isolée** (`test_solve_exemple_zone_piege_isolee`). Toutes les routes réelles étant à double sens, les deux BFS donnent aujourd'hui le même résultat ; la définition reste juste si un fichier importé contient des sens uniques.

Le BFS est vérifié contre `networkx.descendants` sur chaque sommet du petit graphe (`test_bfs_egal_networkx_et_zone_coupee`).

## 6. Le plus court chemin en PLNE (lien avec le CH3)

### 6.1 Formulation

Pour une paire `(o, d)` :

- **Ensembles :** `V` sommets, `A` arcs.
- **Paramètres :** `t(a)` temps de l'arc `a`.
- **Variables :** `x(a) ∈ {0, 1}`, vaut 1 si l'arc `a` est emprunté.
- **Objectif :**

  `min Σ_{a ∈ A} t(a) · x(a)`

- **Contraintes (conservation du flot)**, pour chaque sommet `v` :

  `Σ_{a ∈ δ⁺(v)} x(a) − Σ_{a ∈ δ⁻(v)} x(a) = 1 si v = o ; −1 si v = d ; 0 sinon`

  On sort une fois de `o`, on arrive une fois en `d`, et à chaque autre carrefour on ressort autant de fois qu'on entre.

**Taille :** `|A|` variables et `|V|` contraintes. Sur l'exemple de §4.2 : 11 variables (5 routes à double sens + 1 à sens unique) et 5 contraintes (`test_plne_exemple_a_la_main`). Si aucun chemin n'existe (`E → A`), Gurobi répond **infaisable** (`test_pas_de_route_infaisable`).

### 6.2 Licence : résolution sur un sous-graphe

La licence gratuite de `gurobipy` limite un modèle à **2 000 variables et 2 000 contraintes**, alors que le graphe complet a 12 852 arcs. On résout donc sur un **sous-graphe autour du chemin de Dijkstra** (`sous_graphe_autour`) : le chemin, puis ses voisins à 1, 2, 3… routes, tant que le sous-graphe reste sous 1 800 arcs et 1 800 sommets.

Ce choix ne fausse pas la comparaison : le sous-graphe **contient le chemin de Dijkstra**, donc son optimum est le même que sur le graphe complet, et il contient **d'autres itinéraires** que Gurobi peut choisir (sinon la vérification ne prouverait rien).

### 6.3 Résultats : Dijkstra contre Gurobi

Les 3 trajets les plus longs depuis le centre de Tunis (N0001), calculés automatiquement par M8 à chaque exécution (`tables["verification_plne"]`). Dijkstra est chronométré sur **le même sous-graphe** que Gurobi.

| Scénario | Trajet | Dijkstra (min) | PLNE (min) | Relaxation (min) | Relaxation entière ? | Arcs | Dijkstra (s) | Gurobi (s) |
|---|---|---|---|---|---|---|---|---|
| S0 | N0001 → N0007 (Fouchana) | 30,30 | 30,30 | 30,30 | oui | 1 714 | 0,0005 | 0,078 |
| S0 | N0001 → N0005 | 29,20 | 29,20 | 29,20 | oui | 1 632 | 0,0005 | 0,028 |
| S0 | N0001 → N0249 | 23,95 | 23,95 | 23,95 | oui | 1 632 | 0,0005 | 0,029 |
| S1 | N0001 → N0697 | 46,70 | 46,70 | 46,70 | oui | 1 630 | 0,0005 | 0,029 |
| S1 | N0001 → N0007 (Fouchana) | 36,80 | 36,80 | 36,80 | oui | 1 636 | 0,0005 | 0,030 |
| S1 | N0001 → N0698 | 34,70 | 34,70 | 34,70 | oui | 1 690 | 0,0005 | 0,030 |

**Lecture.**

- Les deux méthodes donnent **exactement les mêmes temps**, en crue moyenne comme en crue centennale.
- **Dijkstra est 50 à 150 fois plus rapide.** Gurobi doit construire et résoudre un modèle général, alors que Dijkstra exploite la structure du problème (poids positifs, un seul chemin à trouver).
- **La relaxation linéaire donne déjà une solution entière.** Avec `0 ≤ x(a) ≤ 1` continu, Gurobi trouve directement des `x` à 0 ou 1. Ce n'est pas un hasard : la matrice des contraintes est la **matrice d'incidence sommets-arcs** du graphe (une colonne par arc, un `+1` au sommet de départ, un `−1` au sommet d'arrivée). Cette matrice est **totalement unimodulaire** : tous ses sous-déterminants valent `−1`, `0` ou `1`. Avec un second membre entier, tous les sommets du polyèdre sont donc entiers, et le simplexe, qui renvoie un sommet, renvoie une solution entière. Le plus court chemin est un des rares problèmes en nombres entiers qu'un **PL** résout exactement, sans Branch and Bound.

## 7. Évacuation vers l'abri le plus proche

Le plan demande « l'itinéraire de chaque zone vers l'abri le plus proche, affiché sur la carte ». Pour chaque zone `i`, on cherche l'abri `j` qui minimise `δ(i, j)` (sens **zone → abri** : on évacue). Ces temps sont déjà dans la sortie `temps`, il n'y a pas de calcul supplémentaire.

**Choix des abris.** Les données n'ont pas de type « abri ». En attendant la décision de l'équipe, on garde les sites qui **peuvent accueillir des évacués**, d'après leur nom (`abris_par_type`) : hôpitaux, cliniques, centres de santé, dispensaires, protection civile, casernes, SAMU (noms en français, anglais et arabe), sans les cabinets, laboratoires, pharmacies, opticiens, centres d'imagerie. **185 sites sur 216** sont retenus. Le paramètre `abris` permet d'imposer une autre liste, et la page 8 permet de cocher les sites à la main.

**Résultats (Tunis).**

| | Temps moyen jusqu'à l'abri | Temps maximal | Zones sans abri accessible |
|---|---|---|---|
| S0 crue moyenne | 14,7 min | 28,0 min | 0 |
| S1 | 19,3 min | 45,4 min | 12 |

En S1, les 12 zones sans abri accessible sont **exactement les 12 zones isolées** (`test_abris_tunis_s0_et_s1`) : une zone coupée du centre l'est aussi de tous les abris de la sélection.

**Scénario S5 : un site inondé.** Le paramètre `sites_inondes` retire un site des abris, quel que soit le choix des abris. Il doit contenir le même site que `sites_interdits` de M3, sinon M3 ferme la base mais M8 y envoie encore des évacués. Le pipeline s'en charge : si un scénario interdit un site dans M3 sans rien préciser pour M8, `fusionner_params` le recopie dans `sites_inondes` (`test_s5_chaine_m3_et_m8_coherents`). Le site reste un carrefour du réseau routier : les temps de trajet ne changent pas, seul le choix de l'abri change.

- **S5 officiel (`data/scenarios/S5.json`) : S0050 inondé.** M8 ne change pas (temps moyen jusqu'à l'abri 14,7 min, comme en S0). C'est attendu : en S0, les 40 zones de Tunis évacuent vers S0051 (18 zones), S0001 (17) et S0053 (5) ; S0050 n'est l'abri le plus proche d'aucune zone, le retirer ne déplace personne. L'effet de S5 est dans M3 (coût des bases 285 000 → 276 000 DT, vivres non livrés 93 → 108 t).
- **Si l'abri principal était inondé** (test à la main sur la page 8 : S0051, l'hôpital Charles Nicolle), 17 de ses 18 zones iraient à S0050 et 1 à S0001 : le temps moyen jusqu'à l'abri passerait de 14,7 à 15,2 min (maximum 28,0 → 28,5 min), sans zone privée d'abri. Le réseau d'abris de Tunis est donc **robuste à la perte d'un site**.

**Limite.** Chaque zone va à l'abri le plus proche, **sans limite de capacité** : à Tunis, l'hôpital Charles Nicolle accueille 18 zones. Une version avec capacités serait un problème d'**affectation** (PLNE : chaque zone affectée à un abri, population accueillie ≤ capacité, minimiser le temps d'évacuation total), envisagé en perspective (§10).

## 8. Résultats et scénarios

### 8.1 Tunis : crue moyenne et crue centennale

| | S0 crue moyenne | S1 | S1 ancienne version |
|---|---|---|---|
| Traitement des routes inondées | ralenties × 1,5 | 484 coupées, autres × 2 | 2 217 coupées |
| Zones isolées | 0 / 40 | **12 / 40** | 35 / 40 |
| Trajets possibles (sur 2 256 paires) | 2 256 | 1 260 | 186 |
| Temps moyen d'un trajet possible | 19,4 min | **27,6 min** | 9,0 min |
| Temps maximal | 58,2 min | 79,4 min | 32,6 min |
| Temps moyen jusqu'à l'abri | 14,7 min | 19,3 min | 9,8 min |
| **M3** : bases ouvertes / coût | 3 / 285 000 DT | 3 / 285 000 DT | **2 / 181 000 DT** |
| **M3** : zones sans route (accès nautique) | 0 | 12 | 35 |
| **M3** : vivres à livrer par la route | 573 t | 480,6 t | 234,2 t |
| **M5** : longueur de la tournée | 64,9 km | 50,8 km | 27,0 km |

![Tunis, S0 : crue moyenne](images/m8_carte_tunis_S0.png)

*Figure — Tunis, S0 (crue moyenne). Les routes inondées (bleu) sont ralenties × 1,5 mais restent ouvertes : les 40 zones (vert) rejoignent un abri (trajets jaunes), en 14,7 min en moyenne. Étoile : centre de commandement ; carrés blancs : sites.*

![Tunis, S1 : crue centennale](images/m8_carte_tunis_S1.png)

*Figure — Tunis, S1 (crue centennale). Les 484 routes coupées (orange pointillé) sont les routes inondées entre deux zones de risque 10. Les 12 zones isolées (rouge) forment un bloc au nord-ouest, plus une zone sur la côte nord-est : aucune route ouverte ne les relie au centre ni à un abri. Les autres évacuent en 19,3 min en moyenne (+31 %).*

Ces deux cartes sont celles de la page 8 (`modules/m8_evacuation/carte.py`), vue « Évacuation de chaque zone vers son abri », avec une légende ajoutée pour le rapport.

### 8.2 Pourquoi S1 a été redéfini

La première version de S1 coupait **toutes** les routes inondées (35 % du réseau). Le tableau montre le problème :

- **35 zones sur 40 sont isolées** : la ville est presque entièrement coupée du centre.
- M3 n'ouvre plus que 2 bases pour les 5 zones restantes : **S1 coûte moins cher que S0** (181 000 DT contre 285 000 DT), alors que la crue est plus grave.
- Le **temps moyen baisse** (9,0 min contre 19,4 min) : les trajets devenus impossibles ne sont plus comptés, il ne reste que des trajets courts entre zones voisines.

Ces chiffres seraient incompréhensibles dans l'analyse des scénarios. Le plan définit d'ailleurs S1 comme « **plus** de routes coupées », pas toutes. La version retenue (`data/scenarios/S1.json`) ne coupe que les routes inondées **entre deux zones de risque maximal (10)** et ralentit les autres × 2 :

- S1 est **plus dur que S0 sans vider la ville** : 12 zones isolées, temps moyen +42 % (27,6 min contre 19,4 min), temps maximal +36 %.
- M3 garde 3 bases et le même coût de bases, mais 12 zones passent en accès nautique (information transmise à M4). Attention : l'objectif total de M3 (bases + radio + pénalité de pénurie) baisse en S1 (286 231 contre 378 666), car les vivres des zones isolées ne sont plus à livrer par la route. Il faut comparer le **coût des bases**, pas l'objectif total.
- La tournée de M5 raccourcit (50,8 km contre 64,9 km) parce que les zones isolées ne sont plus livrables par la route, pas parce que la situation s'améliore.

**Comparaison avec une crue réelle.** Pendant les inondations de Nabeul (22 septembre 2018), l'un des pires épisodes récents en Tunisie, la gouverneure a estimé que **20 à 25 % des routes classées** du gouvernorat avaient été détruites (voir le chapitre Domaine et problématique, §1). L'ancienne version de S1 coupait **34,5 %** de tout le réseau, dans tout le pays à la fois : c'est plus que ce pire épisode, et dans tous les gouvernorats en même temps. La version retenue coupe **484 routes, soit 7,5 % du réseau**, concentrées entre les zones les plus exposées : un scénario sévère (12 zones isolées sur 40 à Tunis) mais plausible. Le seuil ne peut pas être affiné davantage avec ces données : dès 9, toutes les routes inondées relient deux lieux de risque ≥ 9, et le seuil revient à tout couper.

**À retenir pour l'analyse :** dans un scénario d'inondation, le temps moyen seul est trompeur. Il faut toujours le lire **avec le nombre de zones isolées**. La page 8 affiche un avertissement en ce sens.

### 8.3 Sur dix gouvernorats

Zones isolées (sur 40) et temps moyen d'un trajet possible :

| Gouvernorat | S0 | S1 | S1 ancienne version |
|---|---|---|---|
| Tunis | 0 · 19,4 min | 12 · 27,6 min | 35 · 9,0 min |
| Ariana | 0 · 19,4 min | 15 · 27,2 min | 35 · 11,0 min |
| Sfax | 4 · 18,2 min | 4 · 20,8 min | 7 · 30,2 min |
| Sousse | 0 · 25,8 min | 1 · 43,5 min | 30 · 26,9 min |
| Bizerte | 0 · 30,7 min | 0 · 37,7 min | 32 · 28,8 min |
| Nabeul | 0 · 36,9 min | 0 · 43,9 min | 31 · 16,9 min |
| Kairouan | 0 · 53,0 min | 0 · 58,2 min | 7 · 81,1 min |
| Kasserine | 0 · 70,1 min | 0 · 75,7 min | 2 · 102,6 min |
| Gabès | 0 · 53,4 min | 0 · 59,1 min | 1 · 65,1 min |
| Tataouine | 0 · 57,5 min | 0 · 63,9 min | 13 · 44,9 min |

- Avec l'ancienne version, les gouvernorats **urbains** (Tunis, Ariana, Sousse, Bizerte, Nabeul) perdent 30 à 35 zones sur 40, et leur temps moyen **baisse**. Avec la version retenue, l'effet est fort dans le Grand Tunis (zones de risque 10 contiguës), modéré ailleurs, et le temps moyen **augmente toujours**.
- **Sfax a 4 zones isolées même en S0** : son extrait contient des zones qu'aucune route ne relie au reste du réseau (un défaut des données, pas de l'inondation).
- Dans les gouvernorats **ruraux** (Kasserine, Tataouine), les trajets sont longs (57 à 70 min en moyenne) et la crue centennale ajoute environ 6 min, sans isoler de zone.

### 8.4 Ville fictive

Sur la ville fictive (14 lieux, 17 routes dont 3 inondées), aucune zone n'est isolée, même avec les routes coupées ; le temps moyen passe de 22,5 min à 26,8 min. M8 reproduit exactement les temps du mock `data/mocks/m8_temps.csv` utilisé par les autres modules avant l'intégration (`test_mock_ville_fictive`).

### 8.5 Les six scénarios de la chaîne (Tunis)

Résultats de M8 dans la chaîne complète, pour les six scénarios de `data/scenarios/` (`core/scenarios.lancer_tous`, 69 s pour les six) :

| M8 | S0 référence | S1 crue centennale | S2 panne centrale | S3 budget −20 % | S4 carburant +30 % | S5 base inondée |
|---|---|---|---|---|---|---|
| Routes coupées | 0 | **484** | 0 | 0 | 0 | 0 |
| Zones isolées (sur 40) | 0 | **12** | 0 | 0 | 0 | 0 |
| Temps moyen d'un trajet | 19,4 min | **27,6 min** | 19,4 min | 19,4 min | 19,4 min | 19,4 min |
| Temps moyen jusqu'à l'abri | 14,7 min | **19,3 min** | 14,7 min | 14,7 min | 14,7 min | 14,7 min |
| Zones sans abri accessible | 0 | **12** | 0 | 0 | 0 | 0 |

**Analyse.**

- **S1 est le seul scénario qui touche M8**, et c'est celui qui pèse le plus sur toute la chaîne : à cause des temps de M8, le temps de réponse moyen de M3 passe de 15,6 à 20,2 min (maximum 29,8 → 47,3 min), et M4 passe de 7 à 14 interventions en retard.
- **S2, S3 et S4 ne changent rien pour M8, et c'est logique** : M8 passe en 2ᵉ dans la chaîne et ne lit que le réseau routier. Une panne d'énergie, un budget réduit ou un carburant plus cher ne modifient pas les routes.
- **S5 ne change rien pour M8** parce que la base inondée (S0050) n'est l'abri d'aucune zone (§7). Le pipeline transmet bien l'information (`sites_inondes = S0050`).
- **Lecture d'ensemble** : le réseau routier est le point faible face à une crue (S1), pas la perte d'un site (S5). Une priorité pour le budget de préparation (M1) serait donc de protéger les routes entre zones de risque 10, qui isolent 12 zones sur 40.

## 9. Page Streamlit (`app/pages/8_Evacuation.py`)

- **Phrase-résultat** en tête, qui change avec le scénario (ex. « Tunis, crue centennale : 12 zones sur 40 sont coupées du centre de commandement »).
- **Données :** un gouvernorat réel, la ville fictive, ou **vos propres fichiers** (lieux et routes, en CSV, Excel ou JSON). Les fichiers de la ville fictive sont téléchargeables comme modèles ; les colonnes sont vérifiées, une colonne facultative absente reçoit une valeur neutre signalée à l'écran, et chaque erreur est expliquée (`modules/m8_evacuation/importation.py`).
- **Paramètres :** crue (S0, S1 avec seuil de risque réglable, ancienne version), facteur de ralentissement, centre de commandement, sites servant d'abri, sites inondés (S5), nombre de trajets vérifiés par Gurobi.
- **Indicateurs** avant / après inondation : zones isolées, trajets possibles, temps moyen, routes inondées et coupées, contrôle Gurobi.
- **Trajet entre deux lieux :** temps avant et après, retard, itinéraire détaillé ; par défaut, la zone la plus retardée.
- **Carte Folium :** routes inondées ralenties (bleu) ou coupées (orange pointillé), trajet avant (gris) et après (magenta), zones accessibles (vert) ou isolées (rouge, avec la raison : pas d'aller ou pas de retour), évacuation de chaque zone vers son abri (jaune).
- **Graphique avant / après** (haltères) des 15 zones les plus retardées.
- **Tableaux** (accessibilité, temps, chemins, vérification PLNE, abris) et **export Excel**.
- **Lien avec l'accueil :** si « Tout résoudre » a été lancé, la page démarre sur le même gouvernorat et les mêmes paramètres M8 que le scénario choisi (crue, facteur, sites inondés…) et l'indique. Si on change un réglage, un avertissement rappelle que les chiffres ne sont plus ceux de la chaîne.

## 10. Limites et perspectives

> **Résumé pour la partie « Limites et perspectives » du rapport final :** M8 calcule des temps exacts, mais sur un réseau routier généré (pas les vraies routes) et avec des temps fixes pendant toute la crue ; les abris n'ont pas de capacité. Perspectives : un réseau routier réel (OpenStreetMap), des temps qui changent quand l'eau monte, et une affectation des zones aux abris avec capacités (PLNE).

- **Données semi-synthétiques.** Les lieux et leurs coordonnées sont réels ; le réseau routier est généré (chaque lieu relié à ses 4 à 10 plus proches voisins, distance = distance à vol d'oiseau × 1,28, vitesse 65 km/h sur toutes les routes). Les temps calculés sont donc des ordres de grandeur, pas des temps de trajet réels. *(Source exacte à confirmer avec Arij.)*
- **Une seule colonne `inondee`.** Les données ne distinguent pas une route « partiellement inondée » d'une route « coupée » ; le seuil de risque (§3) reconstitue cette distinction.
- **Abris sans capacité** (§7). Perspective : un modèle d'affectation zones → abris avec capacités, en PLNE (une zone par abri) ou en PL de transport (une zone répartie entre plusieurs abris).
- **Temps statiques.** L'eau monte et descend ; un modèle dynamique (graphe dont les poids changent par période) donnerait des itinéraires qui évitent les routes **avant** qu'elles soient coupées.
- **PLNE sur un sous-graphe** à cause de la licence gratuite (§6.2) ; avec une licence académique, la même vérification tournerait sur le graphe complet.

## 11. Hypothèses retenues (à valider avec l'équipe)

1. Centre de commandement : la zone la plus peuplée de la sélection (comme M3).
2. Zone isolée : pas d'aller **ou** pas de retour depuis le centre (deux BFS).
3. Crue moyenne (S0) : routes inondées × 1,5.
4. Crue centennale (S1) : routes inondées coupées si leurs deux extrémités ont un risque ≥ 10 (484 routes), les autres × 2. Les sites ont un risque 0 : une route qui mène à un site n'est jamais coupée.
5. Abris : sites qui peuvent accueillir des évacués, d'après leur nom (185 sur 216), sans limite de capacité.
6. Vérification PLNE : les 3 trajets les plus longs depuis le centre, sur un sous-graphe de 1 800 arcs au plus.
7. Base inondée (S5) : le site n'est plus un abri, mais ses routes restent ouvertes (il sert encore de carrefour). Le pipeline recopie automatiquement les sites interdits de M3 dans les sites inondés de M8.
