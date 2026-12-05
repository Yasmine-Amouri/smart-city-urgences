# M5 — Première tournée de ravitaillement à un véhicule

AbdelAziz Mseddi · Programmation linéaire en nombres entiers (PLNE)

## Périmètre et données

Le module détermine l'ordre dans lequel un camion dessert une liste de zones depuis une base ouverte par M3. Le véhicule emporte toutes les vivres au départ puis revient au même dépôt. La distance totale sert aussi à estimer l'énergie à fournir au module de recharge M7.

| Entrée | Rôle |
| --- | --- |
| `nodes.csv` | Associe les sites et zones aux nœuds et fournit la demande de vivres en tonnes. |
| `m3_bases.csv` | Vérifie que le dépôt choisi est ouvert. |
| `distances` | Table des paires orientées `(origine, destination, distance_km)`. Une paire absente représente un trajet indisponible. |
| Paramètres | Identifiant du véhicule, site de départ, liste des nœuds à desservir, capacité en tonnes et consommation en kWh/km. |

Le test calcule les kilomètres des chemins les plus rapides à partir du graphe de `data/mocks/roads.csv`, en retirant les routes inondées et en respectant leur sens. Le calcul des paires reste extérieur au solveur. L'intégration avec M8 devra préciser s'il fournit cette mesure ou les distances des chemins les plus courts en kilomètres.

## Formulation

- `D` désigne le dépôt, `P` les points de livraison, `V = {D} ∪ P` et `A` les paires orientées disponibles dans `V`.
- `dᵢⱼ` est la longueur en kilomètres du trajet associé à la paire `(i,j)`. `qᵢ` est la demande à livrer à `i` et `Q` la charge utile du véhicule, en tonnes.
- `xᵢⱼ ∈ {0,1}` vaut 1 lorsque le trajet `(i,j)` est utilisé. Soit `n` le nombre de livraisons. Pour chaque livraison, `uᵢ ∈ {1,…,n}` est son rang.

L'objectif est de minimiser `Σ_(i,j)∈A dᵢⱼ xᵢⱼ`.

| Condition | Expression |
| --- | --- |
| Un départ et une arrivée pour chaque nœud | `Σ_j:(i,j)∈A xᵢⱼ = 1` et `Σ_j:(j,i)∈A xⱼᵢ = 1` pour tout `i ∈ V`. |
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

## Intégration

Les prochains essais utiliseront le choix de distance de M8, les données de flotte validées, et une règle d'affectation commune avec M3. La carte, les scénarios intégrés et le modèle à plusieurs véhicules s'appuieront sur ces entrées.
