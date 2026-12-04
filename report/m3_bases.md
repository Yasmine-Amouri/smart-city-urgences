# M3 — Bases de secours et réseau radio (PLNE + théorie des graphes)

**Responsable :** Kallel · **Classe :** PLNE (CH3, couverture par ensembles) + graphe (arbre couvrant minimal, Kruskal)
**Code :** `modules/m3_bases/model.py` (partie A), `modules/m3_bases/kruskal.py` (partie B) · **Page :** `app/pages/3_Bases.py` · **Tests :** `tests/test_m3_model.py`, `tests/test_mock_m3.py`

> Les chiffres ci-dessous sont calculés sur les **mocks provisoires** (`data/mocks/nodes.csv`, `roads.csv`, et une matrice des temps M8 provisoire calculée avec networkx). Ils seront remplacés par les sorties réelles lors de l'intégration.

## 1. Rôle dans la crise

Pendant l'inondation, les équipes de secours partent de bases ouvertes dans des sites candidats (casernes, dépôts). M3 décide **quelles bases ouvrir**, au moindre coût, pour que chaque zone soit atteinte en moins de `T_max` minutes, puis **relie ces bases et le centre de commandement par un réseau radio de secours de coût minimal**.

| Entrée | Origine | Usage |
|---|---|---|
| `temps` (origine, destination, temps_min) | M8 | temps t(i,j) zone → site, ensembles N(i) |
| `isolees` (zone) | M8 | sites exclus, zones en accès nautique |
| `couverture` (zone, couverte, …) | M2 | une zone non couverte par les capteurs exige 2 bases |
| `budgets["B_bases"]` | M1 | contrainte de budget |
| `nodes.csv` | données communes | coûts fixes, capacités, demandes, coordonnées, risque |

| Sortie (contrat `core/contracts.py`) | Vers |
|---|---|
| `bases` (base) | M4, M5, M7 |
| `affectation` (zone, base) | M4, M5 |
| `liaisons_radio` (base_a, base_b, cout_dt) | KPI, cartes |

## 2. Partie A — localisation des bases (PLNE)

C'est l'exemple des casernes de pompiers du CH3 (couverture par ensembles), enrichi d'une affectation, d'une capacité, d'un budget et de contraintes logiques.

**Ensembles**

- `J` : sites candidats (S01…S06) ; `I` : zones (Z01…Z08) ;
- `N(i) = { j ∈ J autorisé : t(i,j) ≤ T_max }` : sites qui atteignent la zone `i` à temps (temps de M8) ;
- `I_R ⊆ I` : zones qui exigent **au moins 2** bases (risque ≥ 9, ou zone non couverte par les capteurs de M2).

**Paramètres**

- `f(j)` : coût fixe d'ouverture de la base `j` (DT) ; `Cap(j)` : capacité logistique (t) ;
- `t(i,j)` : temps de trajet (min) ; `q(i)` : demande de vivres de la zone `i` (t) ;
- `B` = `B_bases` (M1) ; `T_max` = 15 min ; `ε` = 1 DT/min ; `P` = 10⁶ DT ;
- `k(i) = min(2, |N(i)|)` pour `i ∈ I_R` (on ne peut pas exiger plus de bases qu'il n'en existe à portée).

**Variables**

- `y(j) ∈ {0,1}` : 1 si la base `j` est ouverte ;
- `x(i,j) ∈ {0,1}`, pour `j ∈ N(i)` : 1 si la zone `i` dépend de la base `j` ;
- `m(i) ≥ 0`, pour `i ∈ I_R` : seconde base manquante (variable d'écart pénalisée).

**Objectif**

```text
min  Σ_j f(j)·y(j)  +  ε · Σ_i Σ_{j∈N(i)} t(i,j)·x(i,j)  +  P · Σ_{i∈I_R} m(i)
```

Le premier terme est le coût d'ouverture (objectif principal) ; le second, petit grâce à ε, départage les solutions de même coût en préférant les affectations les plus rapides ; le troisième pénalise une redondance manquante.

**Contraintes**

| # | Contrainte | Sens |
|---|---|---|
| (1) | `Σ_{j∈N(i)} y(j) ≥ 1` ∀ i | couverture : chaque zone a une base à moins de T_max |
| (2) | `Σ_{j∈N(i)} y(j) + m(i) ≥ k(i)` ∀ i ∈ I_R | « au moins 2 » bases pour les zones à risque élevé ou non surveillées |
| (3) | `Σ_{j∈N(i)} x(i,j) = 1` ∀ i | chaque zone affectée à une seule base |
| (4) | `x(i,j) ≤ y(j)` ∀ i, j ∈ N(i) | « si » la zone dépend de j, « alors » j est ouverte |
| (5) | `Σ_i q(i)·x(i,j) ≤ Cap(j)·y(j)` ∀ j | capacité logistique (charge fixe : pas de charge sans base) |
| (6) | `Σ_j f(j)·y(j) ≤ B` | budget de M1 (contrainte de sac à dos) |
| (7) | `y(j) = 0` si j est interdit, inondé ou dans une zone isolée (M8) | sites exclus |
| (8) | `y, x ∈ {0,1}`, `m ≥ 0` | intégrité |

**Choix de modélisation**

- **Redondance « souple ».** `P = 10⁶ DT` dépasse le coût de toutes les bases réunies : tant que le budget le permet, `m(i) = 0` et (2) agit comme une contrainte dure. Si le budget est trop faible (scénario S3), le modèle reste réalisable et indique quelles zones n'ont pas leur seconde base, au lieu de renvoyer « infaisable » et de bloquer toute la chaîne.
- **Zone sans site à moins de T_max** (routes coupées) : `N(i)` est réduit au site le plus proche par la route ; la zone est signalée « hors délai ».
- **Zone isolée (M8)** : aucune route ne l'atteint. Elle est retirée du PLNE, puis rattachée à la base ouverte la plus proche à vol d'oiseau, avec le mode d'accès « nautique » (utile à M4, qui impose une équipe nautique).
- **Unités** : `capacite_base` de `nodes.csv` est lue en kg et convertie en tonnes (`facteur_capacite = 0,001`) pour être comparée à `demande_vivres_t`.

**Taille** (S0) : 6 `y`, 16 `x`, 2 `m` → 24 variables ; 8 (1) + 2 (2) + 8 (3) + 16 (4) + 6 (5) + 1 (6) = 41 contraintes. Gurobi résout en moins de 0,1 s.

## 3. Partie B — réseau radio (théorie des graphes)

**Définitions**

- Un **graphe non orienté pondéré** `G = (V, E, c)` : des sommets `V`, des arêtes `E` (paires de sommets) et un coût `c(e)` par arête.
- Un graphe est **connexe** s'il existe un chemin entre toute paire de sommets.
- Un **arbre** est un graphe connexe sans cycle ; avec `n` sommets il a exactement `n − 1` arêtes.
- Un **arbre couvrant** de `G` est un arbre qui contient tous les sommets de `G` ; l'**arbre couvrant minimal** (ACM) est celui dont la somme des coûts est minimale. C'est le réseau le moins cher qui relie tout le monde : une liaison de plus créerait un cycle inutile, une de moins couperait le réseau.

**Graphe du réseau radio.** Sommets : le centre de commandement `CC` (nœud N01, centre-ville) et les bases ouvertes. Graphe complet : une arête par paire, de coût

```text
c(a,b) = distance(a,b) [km] × 1 300 DT/km  +  5 000 DT si la liaison traverse une zone inondée
```

La distance est la distance à vol d'oiseau (formule de Haversine). Une liaison « traverse » une zone inondée si elle passe à moins de 1,5 km de son centre. Les zones inondées sont les zones de risque ≥ 9 et les zones isolées par M8. Le coût au km est calé sur la colonne `cout_radio_dt / distance_km` de `roads.csv` (1 227 à 1 429 DT/km).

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

**Trace sur l'instance S0 (5 sommets : CC, S02, S03, S05, S06).** Les 10 arêtes candidates :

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

**Arbre radio : 4 liaisons, 33 107,87 DT.** `networkx.minimum_spanning_tree` donne le même coût (test `test_reseau_radio_m3_egal_networkx`), ainsi que sur 20 graphes aléatoires de 2 à 12 sommets (`test_kruskal_meme_cout_que_networkx`). On remarque que la liaison S02 – S06 paie un relais (elle longe La Goulette, Z02) mais reste la moins chère pour rattacher S06.

## 4. Résultats sur le scénario de référence (S0)

`B_bases = 300 000 DT` (M1), `T_max = 15 min`.

| Base ouverte | Coût fixe (DT) | Zones desservies |
|---|---:|---|
| S02 Station Port Rades | 75 000 | Z04, Z07 |
| S03 Station Bab Saadoun | 85 000 | Z01, Z05, Z08 |
| S05 Station Charguia | 78 000 | Z03 |
| S06 Station Kram | 60 000 | Z02, Z06 |
| **Total** | **298 000** | 8 zones, temps moyen 8,1 min, max 14 min |

**Lecture.** Trois bases sont imposées par la couverture seule : S02 est le seul site à moins de 15 min d'Ezzahra (Z07), S06 le seul pour La Marsa (Z06), S03 le seul pour Manouba (Z08). Le Centre-Ville (Z01, risque 9) exige une seconde base parmi S01, S03, S05 : S05 (78 000 DT) est moins chère que S01 (80 000 DT). La Goulette (Z02, risque 10) a déjà S02 et S06. Il reste 2 000 DT : **la contrainte de budget est presque active**, et c'est la redondance de Z01 qui la sature. La Marsa (Z06) n'est pas couverte par les capteurs de M2 ; elle exige donc 2 bases, mais un seul site est à portée (k = 1).

## 5. Scénarios

| Scénario | Bases | Coût bases (DT) | Radio (DT) | Temps moy. / max (min) | Zones hors délai | Sans 2ᵉ base | Obj. PLNE | Obj. relaxation | Écart | Nœuds B&B |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|
| S0 référence | S02, S03, S05, S06 | 298 000 | 33 108 | 8,1 / 14 | 0 | 0 | 298 065 | 298 065 | 0 % | 0 |
| S3 budget ÷ 1,25 (240 000) | S02, S03, S06 | 220 000 | 26 181 | 9,3 / 14 | 0 | 1 (Z01) | 1 220 074 | 983 661 | 19,4 % | 0 |
| S5 site S02 interdit | S01, S03, S04, S06 | 290 000 | 28 236 | 8,9 / **20** | 1 (Z07) | 0 | 290 071 | 290 071 | 0 % | 0 |
| T_max = 25 min | S02, S05, S06 | 213 000 | 30 132 | 11,5 / 21 | 0 | 0 | 213 092 | 213 092 | 0 % | 1 |
| Z07 isolée (M8) | S01, S03, S04, S06 | 290 000 | 28 236 | 7,3 / 12 | 0 | 0 | 290 051 | 290 051 | 0 % | 0 |

- **S3 — budget réduit.** Les trois bases obligatoires (220 000 DT) passent, mais plus la seconde base du Centre-Ville : Z01 perd sa redondance. Le modèle le signale au lieu d'échouer. Ariana (Z03) passe sur S03 à 14 min (au lieu de 5 min). L'objectif contient la pénalité de 10⁶ DT.
- **S5 — base de secours inondée.** Sans S02, aucun site n'atteint Ezzahra en 15 min : Z07 est servie par S04 (Megrine) en 20 min, ce qui donne le coût de la perte d'une base en temps de réponse : **+6 min sur le temps maximal**. S01 et S04 remplacent S02 et S05, pour un coût total plus faible, mais avec un service moins bon.
- **T_max = 25 min.** Relâcher le délai fait tomber à 3 bases (−85 000 DT), mais le temps moyen passe de 8,1 à 11,5 min : c'est le compromis coût / rapidité.
- Un budget trop faible pour la simple couverture (ex. 100 000 DT), ou un `T_max` de 10 min (estimation gloutonne : ~363 000 DT), rend le modèle infaisable ; le module lève alors une erreur claire, avec le coût minimal estimé.

## 6. Analyse CH3 : relaxation linéaire, arrondi, Branch and Bound

Le module résout aussi la relaxation linéaire (`model.relax()`), où `0 ≤ y, x ≤ 1`.

- **S0 : la relaxation est déjà entière** (écart 0 %, 0 nœud de Branch and Bound : Gurobi conclut dès le nœud racine). Les sites imposés ont `y = 1` dans toute solution, et la seule décision ouverte (S01 ou S05 pour Z01) est une simple comparaison de coûts.
- **S3 : la relaxation est fractionnaire.** Elle ouvre `y(S05) = 0,256` : une « fraction de base » remplit une partie de la redondance de Z01 (0,256 × 78 000 = 20 000 DT, exactement le budget restant) et évite une partie de la pénalité. Borne inférieure 983 661 contre 1 220 074 en entier : **écart de 19,4 %**. Arrondir au plus proche donne `y(S05) = 0`, ce qui est réalisable ici, et c'est justement la solution entière. Si on arrondissait vers le haut (`y(S05) = 1`), le coût serait de 298 000 DT > 240 000 DT : **solution irréalisable**. C'est l'illustration du cours : arrondir une solution continue ne suffit pas, il faut le Branch and Bound.
- **T_max = 25 min** : Gurobi explore 1 nœud. Le gap final est de 0 % dans tous les cas (solution prouvée optimale).

## 7. Limites et perspectives

Coût radio à vol d'oiseau (pas de relief ni de portée maximale par liaison) ; un seul centre de commandement ; capacités et demandes issues des mocks. Perspective : un arbre couvrant avec contrainte de degré, ou deux chemins disjoints vers le centre pour un réseau radio tolérant à une panne.

## 8. Points à valider avec l'équipe

1. **Nour (M8)** : `temps` avec les identifiants de nœuds (`N01`…) ou de zones/sites (`Z01`, `S01`) ? M3 accepte les deux. Quel rapport entre les arcs `inondee = 1` de `roads.csv` et les zones de `isolees` ?
2. **Arij (données)** : position du **centre de commandement** (N01 par défaut) et unité de `capacite_base` (lue en kg).
3. **Yasmine (scénarios)** : S5 → `params["sites_interdits"] = ["S02"]` (ou un autre site) ; S3 → `B_bases` réduit par M1.
