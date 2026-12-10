# Smart City — Gestion des urgences en cas d'inondation

**Rapport final de projet de recherche opérationnelle**

**Année universitaire : 2026–2027**
**Date : décembre 2026**
**Département : Recherche Opérationnelle**

---

## Sommaire

1. [Contexte et problématique](#1-contexte-et-problematique)
2. [Scénario d'inondation et fil rouge](#2-scenario-dinondation-et-fil-rouge)
3. [Architecture et contrat entre modules](#3-architecture-et-contrat-entre-modules)
4. [Modèles mathématiques (M1 à M8)](#4-modeles-mathematiques-m1-a-m8)
5. [Données et périmètre](#5-donnees-et-perimetre)
6. [Scénarios et résultats (S0 à S5)](#6-scenarios-et-resultats-s0-a-s5)
7. [Analyse détaillée par module](#7-analyse-detailee-par-module)
8. [Interface Streamlit et utilisation](#8-interface-streamlit-et-utilisation)
9. [Tests et validation](#9-tests-et-validation)
10. [Limites et perspectives](#10-limites-et-perspectives)
11. [Conclusion](#11-conclusion)

---

## 1. Contexte et problématique

Une **ville intelligente** (*smart city*) s'appuie sur des données (capteurs, réseau routier, réseau électrique, population) pour prendre de meilleures décisions. La **gestion des urgences** en est l'un des usages les plus critiques : quand une catastrophe arrive, les décisions doivent être prises vite, avec des moyens limités (budget, équipes, véhicules, énergie), et une mauvaise décision se paie en temps de réponse, donc en vies.

Nous avons choisi l'**inondation** comme catastrophe de référence. C'est un risque réel en Tunisie : de fortes pluies peuvent, en quelques heures, couper des routes, isoler des quartiers et priver d'électricité des sites critiques comme les hôpitaux.

### Problématique

Face à une inondation majeure, une ville doit répondre à deux questions :

1. **Avant la crue : comment se préparer au mieux avec un budget limité ?** Où placer les capteurs, quelles bases de secours ouvrir, comment sécuriser l'énergie des sites critiques et la recharge des véhicules d'urgence.
2. **Pendant la crue : comment intervenir au mieux sur un réseau dégradé ?** Quelles routes sont encore praticables, quelles zones sont isolées, dans quel ordre envoyer les équipes, comment ravitailler la population.

Ces décisions ne sont pas indépendantes : une base mal placée allonge toutes les interventions, une route coupée change toutes les tournées, une panne d'énergie empêche les véhicules de se recharger.

Notre problématique : *comment aider une ville à préparer puis gérer une inondation majeure en résolvant, de façon cohérente et enchaînée, les principaux problèmes de décision de la crise, chacun par un modèle d'optimisation adapté (PL, PLNE, PLM ou théorie des graphes) ?*

L'application répond à cette problématique par **8 modules d'optimisation reliés entre eux**, dont les résultats de chaque module servent de données aux suivants.

---

## 2. Scénario d'inondation et fil rouge

Les 8 modules racontent une seule histoire : celle d'une ville qui se prépare à une crue puis la traverse. Chaque module intervient à un moment précis.

### 2.1 Avant la crue : préparer la ville

| Étape | Module | Décision | Modèle |
|---|---|---|---|
| 1 | **M1 — Budget** | Répartir le budget de préparation entre les postes (capteurs, bases, énergie, recharge, protection) | PL |
| 2 | **M8 — Réseau inondé** | Calculer les temps de trajet sur le réseau routier inondé et identifier les zones coupées | Graphes (Dijkstra, BFS) + PLNE |
| 3 | **M2 — Capteurs** | Avec le budget de M1, placer des capteurs d'inondation pour couvrir le plus de population possible | PLNE |
| 4 | **M3 — Bases + radio** | Ouvrir des bases de secours pour que chaque zone soit servie dans un délai maximal, puis les relier par un réseau radio de coût minimal | PLNE + Kruskal |

### 2.2 Pendant la crue : gérer l'intervention

| Étape | Module | Décision | Modèle |
|---|---|---|---|
| 5 | **M4 — Ordonnancement** | Affecter les équipes des bases (M3) aux interventions et les ordonner pour réduire les retards | PLM |
| 6 | **M6 — Énergie** | Produire l'énergie de crise sur 12 périodes et décider quelles charges délester, en protégeant les sites critiques | PL |
| 7 | **M5 — Tournées** | Faire partir des véhicules des bases (M3) pour livrer les vivres aux zones sur les chemins du réseau inondé (M8) | PLNE |
| 8 | **M7 — Recharge** | Installer et planifier les bornes de recharge des véhicules d'urgence avec l'énergie disponible (M6) | PLM |

### 2.3 Ce que l'inondation change concrètement

L'inondation agit d'abord sur le **réseau routier** (M8), et ses effets se propagent à toute la chaîne :

- Une route **partiellement inondée** reste praticable mais plus lente (son temps de parcours est multiplié par un facteur).
- Une route **coupée** est retirée du graphe.
- Une zone qui n'est plus reliée au reste de la ville est **isolée** : elle ne peut plus être servie par la route.
- Les temps de trajet allongés et les zones isolées changent les **bases** ouvertes par M3, les **retards** de M4, les **tournées** de M5 et les **stations** de M7.

### 2.4 L'ordre d'exécution

```
M1 Budget → M8 Réseau inondé → M2 Capteurs → M3 Bases
  → M4 Ordonnancement → M6 Énergie → M5 Tournées → M7 Recharge
```

C'est un ordre topologique : chaque module tourne après tous ceux dont il lit les sorties. M1 et M8 n'ont pas d'entrée amont et passent en premier ; M7 lit les sorties de M3, M5, M6 et M8 et passe en dernier.

---

## 3. Architecture et contrat entre modules

### 3.1 Structure du dépôt

| Dossier / fichier | Rôle |
|---|---|
| `app/Home.py`, `app/pages/` | Accueil et pages Streamlit des modules |
| `modules/m1_budget/` … `modules/m8_evacuation/` | Formulations, solveurs et algorithmes des 8 modules |
| `core/contracts.py` | Type `ModuleResult`, formats, colonnes, unités et validation des sorties |
| `core/loader.py` | Lecture CSV/Excel/JSON, contrôle des colonnes et extraction régionale |
| `core/pipeline.py` | Orchestrateur : exécution ordonnée des 8 modules |
| `core/scenarios.py` | Moteur de scénarios S0 à S5, comparaison des KPI |
| `core/maps.py`, `core/ui.py` | Carte Folium réutilisable et composants communs Streamlit |
| `data/base/` | Nœuds et réseau routier tunisien semi-synthétique |
| `data/mocks/`, `data/synthetic/`, `data/scenarios/` | Ville de démonstration, portefeuille M1, scénarios |
| `tests/` | 186 tests pytest (modules, contrat, pages, pipeline) |
| `report/` | Rapport, chapitres détaillés de modules, schémas et captures |

### 3.2 Signature unique de chaque module

Chaque modèle adopte la signature commune :

```python
def solve(data: dict, upstream: dict, params: dict) -> ModuleResult
```

- `data` : tables communes de la ville (nœuds, routes, projets, …).
- `upstream` : sorties des modules déjà exécutés.
- `params` : paramètres du scénario ou réglages de l'utilisateur.

`ModuleResult` (défini dans `core/contracts.py`) contient cinq clés :
| Clé | Contenu |
|---|---|
| `status` | `"optimal"`, `"time_limit"`, `"infeasible"` (le pipeline ajoute `"non_implemente"` et `"erreur"`) |
| `objective` | valeur de la fonction objectif, ou `None` |
| `tables` | DataFrames à afficher dans la page du module |
| `kpis` | indicateurs pour le tableau de bord et la comparaison des scénarios |
| `outputs` | sorties transmises aux modules aval, au format du contrat |

Avant de rendre ses résultats, chaque `solve` appelle `check_outputs(module, outputs)`, qui lève une erreur claire si une sortie manque, si une colonne manque ou est en trop, ou si un type est mauvais.

### 3.3 Interconnexion

| Module | Rôle | Classe | Reçoit | Transmet |
|---|---|---|---|---|
| M1 | Répartir le budget de préparation | PL | — | `budgets` → M2, M3, M6, M7 |
| M8 | Temps de trajet et zones coupées | Graphes + PLNE | — | `temps` → M3, M4, M5, M7 ; `isolees` → M3, M4, M7 |
| M2 | Placer les capteurs d'inondation | PLNE | `budgets` | `capteurs`, `couverture` → M3, M4 |
| M3 | Ouvrir les bases, réseau radio | PLNE + Kruskal | `budgets`, `temps`, `isolees`, `couverture` | `bases`, `affectation` → M4, M5, M7 ; `liaisons_radio` |
| M4 | Ordonnancer les interventions | PLM | `temps`, `isolees`, `couverture`, `bases`, `affectation` | `planning` |
| M6 | Produire l'énergie, délester si besoin | PL | `budgets` | `production`, `puissance_dispo` → M7 ; `delestage` |
| M5 | Tournées de ravitaillement | PLNE | `temps`, `bases`, `affectation` | `tournees`, `conso` → M7 |
| M7 | Bornes de recharge des véhicules | PLM | `budgets`, `temps`, `isolees`, `bases`, `puissance_dispo`, `conso` | `stations`, `plan_recharge` |

Les trois classes de modèles du cours apparaissent : **PL** (M1, M6), **PLNE** (M2, M3, M5, vérification de M8), **PLM** (M4, M7), et la **théorie des graphes** (M8 : Dijkstra, BFS ; M3 : Kruskal).

---

## 4. Modèles mathématiques (M1 à M8)

### 4.1 M1 — Allocation du budget de préparation (PL)

**Objectif :** maximiser le score synthétique d'impact des projets financés, sans dépasser le budget total `B`, tout en respectant des bornes par catégorie et un plancher par zone prioritaire.

**Variables :** `x_j ∈ [0, 1]` = fraction du projet `j` financée. Montant alloué = `c_j · x_j`.

**Contraintes :**
- Budget global : `Σ c_j x_j ≤ B`
- Bornes par catégorie : `L_c ≤ Σ_{j:cat(j)=c} c_j x_j ≤ U_c`
- Plancher par zone prioritaire : `Σ_{j:zone(j)=z} c_j x_j ≥ P_z`
- Bornes : `0 ≤ x_j ≤ 1`

Comme les variables sont continues, M1 est un **PL** résolu par le simplexe dual dans Gurobi. Il transmet les enveloppes `B_capteurs`, `B_bases`, `B_energie` et `B_recharge` respectivement à M2, M3, M6 et M7.

---

### 4.2 M2 — Placement des capteurs d'inondation (PLNE)

**Objectif :** maximiser la population pondérée par le risque couverte par le réseau de capteurs.

**Variables :** `x_j ∈ {0,1}` (capteur installé au site `j`), `y_i ∈ {0,1}` (zone `i` couverte).

**Contraintes :**
- Couverture : `y_i ≤ Σ_{j∈N(i)} x_j` pour chaque zone `i`
- Budget : `Σ c_j x_j ≤ B_capteurs`
- Cardinalité : `Σ x_j ≤ P_max` (optionnel)

Si aucun site ne couvre une zone, son indicateur `y_i` est fixé à zéro. La zone non couverte voit son heure de détection dégradée (0,5 h → 4 h).

**Résultats sur les mocks (budget 100 000 DT) :**
- 4 capteurs installés (S02, S03, S04, S05), 7/8 zones couvertes, objectif 2 137 000, budget utilisé 96 000 DT
- Seule Z06 (La Marsa) reste non couverte (aucun site dans son rayon de 6,5 km)
- **Relaxation LP :** objectif 2 167 000, écart ILP/LP de 1,4 % (solution entière proche de la borne continue)

---

### 4.3 M3 — Bases de secours et réseau radio (PLNE + PLM)

**Partie A — Localisation des bases :** ouvrir des bases au moindre coût pour que chaque zone soit atteinte en moins de `T_max` minutes et ravitaillée, avec contraintes de capacité et de redondance.

**Variables :** `y_j ∈ {0,1}` (ouverture), `x_ij ∈ {0,1}` (rattachement), `w_ij ≥ 0` (tonnes livrées), + écarts de non-couverture, de redondance et de pénurie.

**Partie B — Réseau radio (Kruskal) :** relier les bases ouvertes et le centre de commandement par un arbre couvrant minimal, coût = `1 300 × distance_km + 5 000 si traversée d'une zone inondée`.

**Résultats sur Tunis (S0) :** 3 bases ouvertes (S0215, S0050, S0051), coût 285 000 DT, 40 zones desservies, 93 t de vivres non livrés (capacité saturée).

---

### 4.4 M4 — Ordonnancement des interventions (PLM)

**Objectif :** minimiser le retard total pondéré par l'urgence des interventions.

**Variables :** `a_ik ∈ {0,1}` (intervention `i` à l'équipe `k`), `z_ij ∈ {0,1}` (ordre entre deux interventions d'une même équipe), `S_i ≥ 0` (heure de début), `T_i ≥ 0` (retard).

**Contraintes :** une seule équipe par intervention, compétences respectées, non-chevauchement sur une même équipe (grand M), échéances.

**Particularité :** le modèle calcule aussi sa **relaxation linéaire** pour analyser l'écart à l'optimum entier (CH3). Sur les instances testées, Gurobi conclut au nœud racine (gap 0 %).

---

### 4.5 M5 — Tournées de ravitaillement (PLNE)

**Objectif :** minimiser la distance totale d'une tournée qui part d'une base, livre les zones et revient à la base.

**Variables :** `x_ij ∈ {0,1}` (arc emprunté), `u_i` (rang de visite, élimination des sous-tours par MTZ).

**Contrainte de capacité :** la somme des demandes livrées ne doit pas dépasser la charge utile du camion.

**Mode flotte :** plusieurs camions, chacun avec sa base, sa capacité et son taux de consommation kWh/km. Les lots de vivres viennent du calcul de M3.

**Résultat sur les mocks :** tournée optimale de 58,5 km, consommation 70,2 kWh, écart relaxation 5,76 %.

---

### 4.6 M6 — Production d'énergie de crise (PL, multi-périodes)

**Objectif :** minimiser le coût de production + pénalités de délestage sur 12 périodes de 2 h.

**Variables :** `p_gt ≥ 0` (production de la source `g` à la période `t`), `e_lt ≥ 0` (délestage au site `l`), charge/décharge des batteries, stock des batteries.

**Contraintes :** capacités des sources, délestage limité à la demande, sites critiques jamais délestés, bilan production + batteries ≥ demande servie, budget carburant de M1.

**Résultats (M6 seul) :** S0 = 588 DT, 0 kWh délestés ; S2 (panne centrale) = 9 496 DT, 260 kWh délestés.

---

### 4.7 M7 — Bornes de recharge (PLM)

**Objectif :** minimiser le coût d'installation des stations + énergie + trajets, sous contrainte de budget et de puissance disponible.

**Variables :** `y_s ∈ {0,1}` (station ouverte), `n_s` (nombre de bornes), `z_vs` (véhicule affecté), `w_vst` (occupation de borne), `e_vst` (énergie fournie).

**Contrainte clé (charge fixe) :** `n_s ≤ N_max · y_s` — on ne peut installer des bornes que si la station est ouverte.

**Fenêtres de temps :** les ambulances doivent être rechargées dans les 4 premières heures, le camion de M5 après son retour, les véhicules d'équipe entre P3 et P12.

---

### 4.8 M8 — Réseau routier inondé (graphes + PLNE)

**Plus courts chemins (Dijkstra) :** calcule le temps le plus rapide entre chaque paire de lieux, en tenant compte des routes inondées (ralenties × 1,5 en S0, coupées si deux extrémités de risque 10 en S1).

**Zones isolées (BFS) :** une zone est isolée si on ne peut pas l'atteindre depuis le centre de commandement, ou si on ne peut pas en revenir (BFS sur le graphe et son inverse).

**Vérification PLNE :** résout un plus court chemin en PLNE sur un sous-graphe autour du chemin de Dijkstra (limite de licence Gurobi : 2 000 variables). La matrice d'incidence étant totalement unimodulaire, la relaxation donne déjà une solution entière.

**Évacuation :** chaque zone est dirigée vers l'abri le plus proche (hôpitaux, cliniques, centres de santé, protection civile, casernes, SAMU).

---

## 5. Données et périmètre

### 5.1 Jeux de données

| Jeu | Contenu | Usage |
|---|---|---|
| `data/base/` | `nodes.csv` (2 322 zones, 216 sites), `roads.csv` (6 426 routes) | Données régionales tunisiennes |
| `data/mocks/` | Ville fictive (14 lieux, 17 routes) + sorties fictives | Tests, développement parallèle |
| `data/synthetic/` | Portefeuille M1 (11 490 projets), budget | M1 |
| `data/scenarios/` | S0.json à S5.json | Analyse de scénarios |

### 5.2 Filtre par gouvernorat

Pour rester sous la limite de licence Gurobi (2 000 variables), `core/loader.py` retient, pour un gouvernorat, au plus **40 zones** (les plus prioritaires, population × risque) et **8 sites candidats** les plus proches du centre. Le réseau routier complet est conservé pour éviter de couper le graphe aux limites du gouvernorat. Tunis est le gouvernorat de référence.

### 5.3 Nature des données

Les noms et coordonnées des lieux sont réels. Le réseau routier, les populations, les risques, les demandes, les capacités et les coûts sont générés selon des règles simples et ne sont pas des observations terrain validées. Les résultats sont ceux d'une démonstration de recherche opérationnelle, pas un plan opérationnel validé par les autorités.

---

## 6. Scénarios et résultats (S0 à S5)

Six scénarios sont définis dans `data/scenarios/` et appliqués à toute la chaîne par `core/scenarios.py`.

| Scénario | Ce qui change | Modules les plus touchés |
|---|---|---|
| **S0 — Référence** | Crue moyenne, données de base | Tous (point de comparaison) |
| **S1 — Crue centennale** | 484 routes coupées, 12 zones isolées, interventions +60 % | M8, M3, M4, M5 |
| **S2 — Panne de la centrale** | Source réseau de M6 mise à zéro | M6, M7 |
| **S3 — Budget réduit de 20 %** | Budget M1 : 1 000 000 → 800 000 DT | M1 puis tous (M3, M7 en particulier) |
| **S4 — Carburant +30 %** | Coût du carburant et des transports en hausse | M6, M7 |
| **S5 — Base de secours inondée** | Un site de base interdit (S0050) | M3, M4, M5, M7, M8 |

### 6.1 Résumé des effets par scénario

| Scénario | Effet principal mesuré |
|---|---|
| **S1** | M8 : 484 routes coupées, 12 zones isolées ; M3 : temps de réponse 15,6 → 20,2 min ; M4 : 14 interventions en retard (7 en S0) |
| **S2** | M6 : 260 kWh délestés (aucun critique), coût énergie 588 → 9 496 DT |
| **S3** | M1 : 800 000 DT ; M3 : 1 base au lieu de 3, vivres non livrés 93 → 413 t ; M7 : 1 borne au lieu de 3 |
| **S4** | M7 : coût de recharge quasi inchangé (le prix du km n'intervient pas dans les données actuelles) |
| **S5** | M3 : coût des bases 285 000 → 276 000 DT, vivres non livrés 93 → 108 t ; M8 : aucun effet (S0050 n'est l'abri d'aucune zone) |

### 6.2 Tableau comparatif des indicateurs (chaîne complète, Tunis)

Le tableau ci-dessous est généré par `core/scenarios.comparer()` sur l'exécution des six scénarios.

| Indicateur | S0 | S1 | S2 | S3 | S4 | S5 |
|---|---|---|---|---|---|---|
| Zones isolées (M8) | 0 | 12 | 0 | 0 | 0 | 0 |
| Routes coupées (M8) | 0 | 484 | 0 | 0 | 0 | 0 |
| Temps moyen d'accès aux abris (min) | 14,7 | 19,3 | 14,7 | 14,7 | 14,7 | 14,7 |
| Nombre de bases (M3) | 3 | 3 | 3 | 1 | 3 | 3 |
| Coût des bases (DT, M3) | 285 000 | 285 000 | 285 000 | 95 000 | 285 000 | 276 000 |
| Vivres non livrés (t, M3) | 93 | 481 | 93 | 413 | 93 | 108 |
| Interventions en retard (M4) | 7 | 14 | 7 | 7 | 7 | 7 |
| Énergie délestée (kWh, M6) | 0 | 0 | 260 | 0 | 0 | 0 |
| Coût de l'énergie (DT, M6) | 588 | 588 | 9 496 | 588 | 634,80 | 588 |
| Bornes installées (M7) | 3 | 3 | 3 | 1 | 3 | 3 |

*Note : certains indicateurs dépendent de données qui ne sont pas encore intégrées (ex. M6 avec données régionales). Les cellules peuvent être vides si le module n'a pas produit l'indicateur pour ce scénario.*

---

## 7. Analyse détaillée par module

### 7.1 M1 — Budget

Le modèle alloue le budget de 1 000 000 DT entre cinq catégories. Les enveloppes transmises aux modules aval sont :
- `B_capteurs` → M2 (minimum 50 000, maximum 100 000 DT)
- `B_bases` → M3 (minimum 150 000, maximum 300 000 DT)
- `B_energie` → M6 (minimum 100 000, maximum 200 000 DT)
- `B_recharge` → M7 (minimum 75 000, maximum 150 000 DT)
- `protection` : dans l'allocation, mais sans module aval dans le contrat actuel

**En S3 (budget réduit à 800 000 DT) :** les enveloppes aval sont proportionnellement réduites, ce qui contraint fortement M3 (1 base au lieu de 3) et M7 (1 borne au lieu de 3).

**Limites :** coûts et coefficients d'impact sont des hypothèses de démonstration ; le score synthétique n'a pas d'unité physique ; les projets sont supposés fractionnables.

---

### 7.2 M2 — Capteurs

Sur les mocks avec budget 100 000 DT : 4 capteurs installés (S02, S03, S04, S05), 7/8 zones couvertes, 90,07 % de la population couverte. Z06 (La Marsa) reste non couverte pour des raisons géographiques (aucun site dans son rayon de 6,5 km).

**Relaxation LP :** l'écart ILP/LP est de 1,4 %, ce qui confirme que la solution entière est proche de la borne supérieure continue.

**Recommandation opérationnelle :** ajouter un site candidat à La Marsa même pour couvrir Z06.

**Limites :** couverture purement géographique (distance à vol d'oiseau), un seul capteur par site, rayon unique, pas d'incertitude sur les pannes.

---

### 7.3 M3 — Bases et réseau radio

Sur Tunis (S0) : 3 bases ouvertes pour 40 zones, coût 285 000 DT. Le budget limite le ravitaillement : 93 t sur 573 t ne sont pas livrées (16 %).

**En S1 (crue centennale) :** 12 zones passent en accès nautique, le temps de réponse moyen passe de 15,6 à 20,2 min (maximum 29,8 → 47,3 min). L'Hôpital Militaire S0211 remplace S0050.

**En S3 (budget réduit) :** une seule base (S0050, 95 000 DT), 413 t de vivres non livrés sur 573 t (72 %).

**Analyse relaxation (CH3) :** l'écart relaxation varie de 2,8 % (S0) à 61,7 % (S3). Plus le budget est serré, plus l'arrondi de la relaxation s'éloigne de la solution entière — il faut le Branch and Bound.

**Limites :** coût radio à vol d'oiseau, capacités et demandes non validées, les zones sans route sont ravitaillées par voie nautique hors du modèle de capacité.

---

### 7.4 M4 — Ordonnancement

Le modèle ordonne les interventions sur les équipes des bases pour minimiser le retard total pondéré. Les équipes nautiques peuvent atteindre les zones isolées par l'eau.

Sur la chaîne complète (S0) : 7 interventions en retard. En S1 : 14 interventions en retard à cause des temps de trajet allongés par M8.

**Relaxation :** calculée à chaque résolution pour l'analyse CH3. Gurobi conclut au nœud racine sur les instances testées.

**Limites :** interventions construites à partir des zones (population × risque) si aucun fichier n'est fourni ; pas de fichier d'interventions réelles intégré.

---

### 7.5 M5 — Tournées

Sur les mocks : tournée optimale de 58,5 km, 70,2 kWh de consommation, écart relaxation 5,76 %.

**Mode flotte :** 5 camions, 92,8 km, 112,72 kWh, gap d'optimalité 0 %.

**En S1 :** la tournée raccourcit (50,8 km) parce que les zones isolées ne sont plus livrables par la route — ce n'est pas une amélioration, c'une dégradation du service.

**Limites :** les lots indivisibles de M3 (ex. 108,3 t à Z0001) ne peuvent pas être livrés par des camions de 35 t ; il faut valider des capacités adaptées ou une règle de division des lots.

---

### 7.6 M6 — Énergie

**En S0 (normal) :** 0 kWh délestés, coût 588 DT. Le réseau, le solaire, le groupe et les batteries couvrent la demande totale de 150 kW à chaque période.

**En S2 (panne centrale) :** 260 kWh délestés (uniquement sur les sites non critiques), coût 9 496 DT. Le groupe devient la seule source pendant la crue.

**En S4 (carburant +30 %) :** le coût augmente de 46,80 DT mais la solution ne change pas.

**Valeurs duales :** le coût marginal d'un kWh supplémentaire est de 0,2 DT/kWh hors crue et 0,6 DT/kWh pendant la crue.

**Limites :** données de production fictives (`centrales.csv`, `infrastructures_critiques.csv`, `periodes.csv` non intégrées) ; répartition proportionnelle aux bornes est une hypothèse, pas une topologie électrique réelle.

---

### 7.7 M7 — Recharge

**Sur Tunis (S0) :** 1 station ouverte (S0001 Caserne de Pompiers) avec 3 bornes, 56 000 DT, 100 % des véhicules rechargés.

**En S2 (panne centrale) :** quand la puissance disponible baisse (×0,3), la station passe à S0050 (60 000 DT), 30 kWh non fournis ; quand elle tombe à ×0,1, 3 stations de 1 borne sont ouvertes (144 000 DT) pour répartir la charge sur trois postes.

**En S3 (budget réduit) :** à 80 000 DT, seulement 2 stations, 90 kWh non fournis (86,6 %).

**Analyse relaxation (CH3) :** l'écart relaxation varie de 5,3 % (ville fictive) à 17,6 % (Tunis S0) et 71,9 % (puissance × 0,1). Arrondir la relaxation ne suffit pas — quand la puissance manque, l'arrondi peut être catastrophique.

**Constat principal :** M7 est sensible à la puissance disponible (S2) bien plus qu'au budget.

---

### 7.8 M8 — Réseau routier

**Sur Tunis (S0) :** 0 zone isolée, temps moyen d'un trajet 19,4 min, temps moyen jusqu'à l'abri 14,7 min.

**En S1 (crue centennale) :** 484 routes coupées, 12 zones isolées, temps moyen d'un trajet 27,6 min (+42 %), temps moyen jusqu'à l'abri 19,3 min (+31 %).

**Vérification PLNE :** Dijkstra et Gurobi donnent exactement les mêmes temps sur tous les trajets testés. La relaxation linéaire du PLNE donne déjà une solution entière (matrice totalement unimodulaire).

**Abritis :** 185 sites sur 216 peuvent servir d'abris. Chaque zone va à l'abri le plus proche sans limite de capacité.

**Limites :** réseau routier généré (pas les vraies routes), abris sans capacité, temps statiques (l'eau monte et descend pendant la crue).

---

## 8. Interface Streamlit et utilisation

### 8.1 Lancement

```bash
python -m streamlit run app/Home.py
```

### 8.2 Accueil (`app/Home.py`)

L'accueil permet de choisir un gouvernorat et un scénario (S0 à S5), puis de lancer toute la chaîne avec le bouton **« Tout résoudre »**. Les résultats sont stockés dans `st.session_state["pipeline"]` et affichés sous forme de tableau récapitulatif (module, statut, objectif, temps de calcul).

### 8.3 Pages des modules

Chaque module a sa page dans `app/pages/` (`1_Budget.py` à `8_Evacuation.py`, plus `9_Scenarios.py` et `10_Dashboard.py`). La structure commune est : données → paramètres → résolution → indicateurs → carte et graphiques → tableaux et export.

**M2 (Capteurs) :** le budget capteurs est chargé automatiquement depuis la sortie de M1 (plus de slider manuel). Le rayon de couverture reste réglable.

### 8.4 Export

Chaque page exporte ses résultats en Excel (et CSV). Le résumé de la chaîne est téléchargeable en CSV depuis l'accueil.

---

## 9. Tests et validation

Le projet contient **186 tests** (`python -m pytest -q`) :

| Fichier | Ce qui est vérifié |
|---|---|
| `test_pipeline.py` (18) | Ordre d'exécution, `upstream` sous ses deux formes, résilience aux erreurs de modules, règles de cohérence S5, flottes séparées, chaîne réelle sur Tunis |
| `test_m1_model.py`, `test_mock_m1.py` (3) | M1 : statut optimal, contrat, bornes du budget, cohérence allocations/budgets |
| `test_m2_model.py` (1) | M2 : statut optimal, contrat, respect du budget, valeurs binaires de couverture |
| `test_m3_model.py`, `test_mock_m3.py` (37) | M3 : PLNE, Kruskal comparé à networkx, scénarios |
| `test_m4_model.py` (11) | M4 : ordonnancement, contraintes de compétence |
| `test_m5_model.py`, `test_m5_flotte.py`, `test_page_m5.py` (19) | M5 : un camion, flotte multiple, page Streamlit |
| `test_m6_model.py` (5) | M6 : production, délestage, batteries |
| `test_m7_model.py` (13) | M7 : contrat, charge fixe, budget, puissance, fenêtres |
| `test_m8_model.py`, `test_m8_plne.py`, `test_m8_import.py`, `test_page_m8.py` (51) | M8 : Dijkstra, BFS, PLNE, abris, scénarios, import, page Streamlit |
| `test_scenarios.py` (11) | Moteur de scénarios : lecture S0 à S5, paramètres appliqués, comparaison |
| `test_home.py` (4) | Accueil : « Tout résoudre », facteurs du scénario, description affichée |
| `test_pages_type.py` (13) | Pages M1, M2, M5, M6, M7 : structure commune, indicateurs, import, export |

**État de la chaîne (8 décembre, `main`) :** les six scénarios lancés sur Tunis en 69 s. Tous les modules sont `optimal` sauf M4 qui est `time_limit` (solution réalisable trouvée, optimalité non prouvée avant la limite de temps). Aucun module en erreur.

---

## 10. Limites et perspectives

### 10.1 Limites identifiées

1. **Données semi-synthétiques** : les lieux et coordonnées sont réels, mais le réseau routier, les populations, les risques et les coûts sont générés selon des règles simples. Ce ne sont pas des observations terrain validées.
2. **M6 avec données fictives** : les fichiers `centrales.csv`, `infrastructures_critiques.csv`, `periodes.csv` ne sont pas encore intégrés ; l'effet régional des scénarios énergétiques n'est pas établi.
3. **M4 en `time_limit`** : l'ordonnancement ne prouve pas son optimalité avant la limite de temps (10 s).
4. **Abris sans capacité** : chaque zone va à l'abri le plus proche sans tenir compte de la capacité d'accueil.
5. **Temps statiques** : le réseau routier a des temps fixes pendant toute la crue ; un modèle dynamique serait plus réaliste.
6. **M5 avec lots indivisibles** : certains lots de M3 (ex. 108,3 t) ne rentrent pas dans des camions de 35 t.
7. **Page `9_Scenarios.py` vide** : le moteur de scénarios existe, mais l'interface de synthèse reste à réaliser.
8. **Résultats à re-vérifier** : les chiffres de scénarios proviennent de rapports et commits différents ; il faut relancer S0–S5 avec les mêmes données et versions.

### 10.2 Perspectives

- Raccorder les données énergétiques aux lieux régionaux (identifiants cohérents entre M6 et M7).
- Finaliser l'interface de comparaison des scénarios (page 9).
- Ajouter un module dédié à la protection contre les inondations (digues, pompes) — M1 budgétise déjà la catégorie `protection`, mais aucun module aval n'en décide l'emplacement.
- Réseau routier réel (OpenStreetMap) avec des temps qui évoluent pendant la crue.
- Affectation des zones aux abris avec capacités (PLNE).

---

## 11. Conclusion

Le projet met en place une chaîne de décision intégrée pour la gestion des urgences en cas d'inondation, articulée autour de **8 modules de recherche opérationnelle** reliés par un contrat de données commun et un pipeline d'exécution ordonné. Chaque module résout un problème d'optimisation adapté à sa décision : PL (M1, M6), PLNE (M2, M3, M5, M8), PLM (M4, M7), et théorie des graphes (M8, M3).

Les résultats montrent comment une crue, une panne ou une réduction budgétaire peut se répercuter sur l'ensemble des décisions de la chaîne, de la préparation à l'intervention. L'interface Streamlit permet de lancer, d'examiner et d'exporter les calculs de chaque module.

Cette portée reste celle d'une démonstration de recherche opérationnelle tant que les données et hypothèses opérationnelles ne sont pas validées avec des sources de terrain. La comparaison finale des six scénarios devra être mise à jour après achèvement de la page dédiée et une exécution complète sur la version remise.

---

*Rapport rédigé sur la base des chapitres de modules (M1 à M8), de l'architecture, du contexte et du code source du dépôt `smart-city-urgences`.*
