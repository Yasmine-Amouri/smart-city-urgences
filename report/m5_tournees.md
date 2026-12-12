# M5 — Tournées de ravitaillement

AbdelAziz Mseddi · Programmation linéaire en nombres entiers (PLNE)

## Périmètre et données

Le module détermine l'ordre dans lequel un camion dessert une liste de zones depuis une base ouverte par M3. Le véhicule emporte toutes les vivres au départ puis revient au même dépôt. La distance totale sert aussi à estimer l'énergie à fournir au module de recharge M7.

| Entrée | Rôle |
| --- | --- |
| `nodes.csv` | Associe les sites et zones aux nœuds et fournit la demande de vivres en tonnes. |
| `m3_bases.csv` | Vérifie que le dépôt choisi est ouvert. |
| `distances` | Table des paires orientées `(origine, destination, distance_km)`. Une paire absente représente un trajet indisponible. |
| Paramètres | Identifiant du véhicule, site de départ, liste des nœuds à desservir, capacité en tonnes et consommation en kWh/km. |

Le test calcule les kilomètres des chemins les plus rapides à partir du graphe de `data/mocks/roads.csv`, en retirant les routes inondées et en respectant leur sens. Dans le pipeline, M8 fournit cette même mesure pour le réseau du scénario.

## Formulation

- `D` désigne le dépôt, `P` les points de livraison, `V = {D} ∪ P` et `A` les paires orientées disponibles dans `V`.
- `dᵢⱼ` est la longueur en kilomètres du trajet associé à la paire `(i,j)`. `qᵢ` est la demande à livrer à `i` et `Q` la charge utile du véhicule, en tonnes.
- `xᵢⱼ ∈ {0,1}` vaut 1 lorsque le trajet `(i,j)` est utilisé. Soit `n` le nombre de livraisons. Pour chaque livraison, `uᵢ ∈ {1,…,n}` est son rang.

L'objectif est de minimiser `Σ_(i,j)∈A dᵢⱼ xᵢⱼ`.

| Condition | Expression |
| --- | --- |
| Départ de chaque point | `Σ_j:(i,j)∈A xᵢⱼ = 1` pour tout `i ∈ V` (dépôt compris). |
| Arrivée à chaque point | `Σ_j:(j,i)∈A xⱼᵢ = 1` pour tout `i ∈ V` (dépôt compris). |
| Capacité du camion | `Σ_i∈P qᵢ ≤ Q`. La liste des livraisons étant fixée, le solveur vérifie cette condition avant l'optimisation. |
| Élimination des sous-tours | `uᵢ − uⱼ + n xᵢⱼ ≤ n − 1` pour les paires disponibles avec `i,j ∈ P`. |

Les contraintes MTZ imposent un rang strictement croissant entre deux livraisons consécutives. Un cycle composé uniquement de livraisons devient donc impossible. Avec les contraintes de degré, toutes les livraisons appartiennent à une seule tournée passant par le dépôt.

Les sorties suivent le contrat de `core/contracts.py`. La table `tournees(vehicule, base, ordre, point)` inclut le dépôt au départ et au retour. La table `conso(vehicule, base, distance_km, kwh)` multiplie la distance totale par la consommation en kWh/km.

## Résultat sur les mocks

Le cas d'essai choisit la base ouverte S02 (N10) et les livraisons N01, N05 et N08. Cette sélection sert au test unitaire. Dans le mock d'affectation de M3, ces zones relèvent de S03. Le cas d'essai utilise un camion de **35 t** et un taux de **1,2 kWh/km** pour une demande de **29 t**.

| Mesure | Résultat |
| --- | --- |
| Tournée optimale obtenue | N10 → N01 → N08 → N05 → N10 |
| Distances par étape | 19,7 + 9,8 + 4,5 + 24,5 km |
| Distance minimale | **58,5 km**, vérifiée en énumérant les six ordres de livraison |
| Consommation | **70,2 kWh** avec le taux du test |
| Relaxation linéaire | **55,13 km** en relâchant les variables binaires et entières. La borne est inférieure d'environ 5,76 % à l'optimum entier. |
| Branch-and-bound | 1 nœud et un gap final de 0 % lors de la mesure avec Gurobi 14.0.0 |

Sur la solution relâchée observée, choisir les arcs dont la valeur est au moins 0,5 donne une autre tournée optimale de 58,5 km. La faisabilité de cet arrondi dépend de l'instance. Les tests vérifient également la charge, les sorties, le sens des trajets, le dépassement de capacité et l'absence d'un trajet de retour.

```bash
python -m pytest -q tests/test_m5_model.py
```

## Extension à plusieurs véhicules

Le mode flotte utilise le même point d'entrée `solve(data, upstream, params)`. Il prend les mêmes nœuds, distances et bases ouvertes que le mode à un véhicule, ainsi que deux tables.

| Entrée | Colonnes et rôle |
| --- | --- |
| `data["flotte"]` | `vehicule, base, capacite_t, kwh_par_km` donnent la base fixe, la charge utile et le taux de consommation de chaque camion. |
| `data["approvisionnement"]` | `zone, base, tonnes` donne la quantité attribuée à chaque base pour une zone. Un lot positif est livré en entier par un camion de cette base. Une même zone peut recevoir des lots provenant de bases différentes. |

Pour chaque camion `k`, le modèle autorise les arcs orientés disponibles entre son dépôt et les points relevant de sa base. Il minimise la somme `Σ_k Σ_(i,j) dᵢⱼ xₖᵢⱼ`, où `xₖᵢⱼ` indique que le camion emprunte l'arc. Chaque lot reçoit exactement une arrivée parmi les camions de sa base. Pour chaque camion, le flux entrant et le flux sortant s'équilibrent à chaque livraison. Au dépôt, le nombre de départs est égal au nombre de retours et vaut au plus un. La charge totale des lots visités par un camion est bornée par sa capacité. Les contraintes MTZ s'appliquent séparément à chaque camion pour éliminer les cycles entre livraisons.

Les sorties partagées restent `tournees` et `conso`. Elles contiennent les véhicules qui effectuent une tournée. La table locale `livraisons` détaille les lots et les tonnes transportées par véhicule.

### Résultats sur les mocks

Les essais utilisent le réseau orienté de `roads.csv` et les ouvertures de `m3_bases.csv`. Le cas principal joint `m3_affectation.csv` aux demandes de `nodes.csv` et fournit des caractéristiques de camion dans le test.

| Mesure | Résultat |
| --- | --- |
| Distance minimale et charge livrée | **72,8 km** pour **81 t**, avec cinq camions actifs et quatre bases. L'optimum a été vérifié par énumération des affectations et des ordres de visite par base. |
| Consommation totale | **91,8 kWh** avec les taux du test. |
| Relaxation linéaire | **64,4 km**, soit une borne inférieure d'environ 11,54 % à l'optimum entier. Les variables d'arc et de rang ont été relâchées. |
| Arrondi des arcs au seuil de 0,5 | Infaisable pour la solution relâchée observée, après fixation des variables d'arc aux valeurs arrondies. |
| Branch-and-bound | 0 nœud exploré et un gap final de 0 % lors de la mesure avec Gurobi 14.0.0. |
| Zone servie par deux bases | S02 livre 5,5 t à Z01 et S03 livre 7 t. Les deux tournées totalisent **45,8 km**. |

```bash
python -m pytest -q tests/test_m5_flotte.py
```

## Intégration

Le pipeline active le mode flotte quand l'appelant fournit `data["flotte"]`. Il transmet à M5 les lots sans arrondi de `resultat_m3["tables"]["approvisionnement_exact"]` et les kilomètres orientés de `resultat_m8["outputs"]["temps"]`. M3 fournit cette table quand le calcul des vivres a été effectué. Une table vide représente un calcul sans livraison. L'absence de la table signale que les quantités n'ont pas été calculées. Les lots restent distincts si une zone est servie par plusieurs bases. Une tournée irréalisable est signalée par le pipeline. Les sorties `tournees` et `conso` gardent les colonnes du contrat partagé.

M7 reçoit les identifiants, les bases et la consommation des camions par la sortie `conso` de M5. La table facultative `data["flotte_secours"]` permet de fournir les véhicules de secours de M7. Par défaut, M7 utilise `data/mocks/m7_flotte.csv` pour ces véhicules.

### Démonstration M3 → M5 → M7

Dans la page Streamlit, choisir le mode **Flotte**, puis **Données de démonstration**. La flotte fictive vient de `data/mocks/m5_flotte.csv`. Le scénario réduit les capacités de stockage de M3 pour obtenir des lots partagés. Pour chaque camion, la carte suit les chemins produits par M8.

| Étape | Résultat sur la ville fictive |
| --- | --- |
| Affectations M3 | **81 t** en 10 lots pour 8 zones depuis 4 bases. Les zones Z01 et Z02 sont desservies chacune par deux bases. |
| Tournées M5 | **5 camions**, **92,8 km** et **112,72 kWh**. Le gap d’optimalité est de **0 %**. |
| Recharge des camions M5 | M7 programme les **112,72 kWh** des cinq camions, avec **0 kWh** non fourni. |
| Plan M7 | **712,72 kWh** fournis pour 17 véhicules, dont 12 véhicules de secours. Le plan utilise 4 bornes et la puissance fournie par M6. |

Si M3 choisit une autre répartition optimale, les tournées peuvent changer. Le même scénario que la page permet de reproduire les résultats depuis la racine du dépôt.

```python
from core.pipeline import MOCKS, run_pipeline
from modules.m5_tournees.mocks import charger_scenario_flotte_mock

data, params = charger_scenario_flotte_mock(MOCKS)
resultats = run_pipeline(data=data, params=params)
print(resultats["m5"]["kpis"])

vehicules = resultats["m7"]["tables"]["vehicules"]
camions = vehicules.loc[vehicules["type"].eq("tournee_M5")]
print(camions[["vehicule", "base", "besoin_kwh", "fourni_kwh", "non_fourni_kwh"]])
```

## Analyse des scénarios S0 à S5

L'essai de référence a été réalisé sur le réseau régional de Tunis au commit `3ebbeef`, avec Python 3.11 et Gurobi 14.0.0. `core.scenarios.lancer_tous` applique les paramètres et les facteurs définis dans les six fichiers JSON de `data/scenarios/`. Le pipeline utilise le camion provisoire V1 de **35 t** à **1,2 kWh/km**. Il retient par défaut la première base ouverte par M3, puis jusqu'à dix zones affectées à cette base et accessibles à l'aller comme au retour. Il privilégie les demandes les plus petites dans la limite de la capacité. Les chiffres décrivent la tournée sélectionnée, une partie des besoins de Tunis.

| Scénario | Dépôt | Zones livrées | Charge (t) | Distance (km) | Énergie (kWh) |
| --- | --- | ---: | ---: | ---: | ---: |
| S0 · Référence | S0215 | 4 | 30,8 | 64,92 | 77,904 |
| S1 · Crue centennale | S0215 | 4 | 30,8 | 50,77 | 60,924 |
| S2 · Panne de la centrale | S0215 | 4 | 30,8 | 64,92 | 77,904 |
| S3 · Budget réduit | S0050 | 4 | 30,8 | 46,55 | 55,860 |
| S4 · Carburant +30 % | S0215 | 4 | 30,8 | 64,92 | 77,904 |
| S5 · Base inondée | S0215 | 3 | 29,8 | 49,50 | 59,400 |

Les six tournées sont optimales pour leurs arrêts respectifs. La variation de distance dépend aussi des zones retenues par le pipeline.

- **S1.** M8 coupe 484 routes et isole 12 zones. Le camion part de la même base qu'en S0 et transporte la même charge vers quatre zones différentes. La distance baisse de 14,15 km sur cette nouvelle sélection.
- **S2.** M6 désactive la source `reseau`. M5 conserve les mêmes trajets et affectations qu'en S0, puisque son calcul utilise M8 et M3. Sur Tunis, M7 utilise la puissance de repli des sites dans les deux scénarios, car aucun poste du jeu actuel de M6 ne correspond aux sites régionaux retenus.
- **S3.** Le budget total diminue de 20 %. M1 ramène l'enveloppe des bases de 300 000 à 150 000 DT. M3 ne garde que S0050 et les vivres non alloués passent de 93 à 413 t. La tournée de 46,55 km dessert quatre zones différentes de celles de S0, dans un plan régional qui couvre moins de besoins.
- **S4.** La hausse du coût kilométrique s'applique au déplacement vers les bornes dans M7. Le paramètre de hausse du coût du carburant de M6 reste à intégrer. Dans M5, l'objectif est exprimé en kilomètres et les arrêts restent ceux de S0.
- **S5.** S0050 est interdite pour les secours et retirée des abris. M5 part encore de S0215, dessert trois zones et livre 1 t de moins qu'en S0. La baisse de distance accompagne cette modification du service.

Pour reproduire le tableau depuis la racine du dépôt, lancer la chaîne avec le moteur de scénarios.

```python
from core.scenarios import lancer_tous

for nom, resultats in lancer_tous(gouvernorat="Tunis").items():
    m5 = resultats["m5"]
    zones_livrees = m5["outputs"]["tournees"]["point"].nunique() - 1  # Sans le dépôt.
    print(nom, m5["status"], zones_livrees, m5["kpis"]["charge_t"])
    print(m5["outputs"]["conso"].to_string(index=False))
```

## Limites et perspectives

- **Flotte régionale.** Le calcul à plusieurs camions nécessite une flotte validée avec ses bases, ses charges utiles et ses taux de consommation. Les bases doivent être ouvertes par M3 dans le scénario étudié. À Tunis, M3 affecte notamment deux lots indivisibles de 108,3 et 66,5 t à la zone Z0001 en S0. Une flotte composée uniquement de camions de 35 t ne peut pas livrer ces lots. Il faut valider des capacités adaptées ou une règle de division des lots avant d'évaluer la couverture régionale par M5.
- **Routes et consommation.** M8 choisit le chemin le plus rapide en minutes et transmet sa longueur en kilomètres. M5 minimise la somme de ces longueurs et calcule les kWh avec un taux fixe par camion. Le modèle suppose un trajet par camion et un retour au dépôt. Une extension pourrait intégrer l'effet du chargement sur la consommation, les fenêtres de livraison et le coût du transport.
- **Fichiers importés.** Le mode flotte peut utiliser les bases ouvertes et les lots fournis pour un même scénario. Dans ce mode, les distances proviennent des routes importées et les tronçons signalés comme inondés sont fermés. Pour mesurer S0 à S5 avec les règles propres à M8, utiliser le moteur de scénarios et fournir la flotte régionale dans les données du pipeline.
- **Puissance de recharge.** Le scénario fictif relie les postes de M6 aux sites de M7. Pour Tunis, M6 produit encore ses valeurs sur S01 à S06 et M7 utilise la capacité des sites régionaux avec son profil de repli. Il reste à fournir des données de puissance avec des identifiants régionaux cohérents pour évaluer l'effet de S2 sur la recharge des camions.
