# M1 — Allocation du budget de préparation (PL)

**Responsable :** Yasmine Amouri  
**Code :** `modules/m1_budget/model.py`  
**Page :** `app/pages/1_Budget.py`  
**Données :** `data/synthetic/m1_projets.csv`, `data/synthetic/m1_budget.json`  
**Générateur :** `scripts/generate_m1_synthetic.py`

## 1. Rôle de M1 dans le projet

Avant une inondation majeure, les moyens de préparation sont limités. M1 répartit un budget entre des projets associés à des zones et à cinq catégories : capteurs, bases, énergie, recharge et protection. Il choisit la fraction financée de chaque projet pour maximiser un score synthétique d’impact, sans dépasser le budget, tout en respectant des bornes par catégorie et un minimum destiné aux zones à risque élevé.

M1 est le premier module du pipeline; il n’a donc pas d’entrée amont. Il transmet les enveloppes `B_capteurs`, `B_bases`, `B_energie` et `B_recharge` respectivement à M2, M3, M6 et M7. La catégorie `protection` (par exemple digues et pompes) reste comprise dans le budget et dans le détail de l’allocation, mais le contrat commun ne prévoit pas de budget transmis à un module aval pour cette catégorie.

## 2. Origine et génération des données

### 2.1 Portefeuille synthétique

Le script `scripts/generate_m1_synthetic.py` lit `data/base/nodes.csv`. Il conserve les lignes de type `zone` qui possèdent un identifiant de zone et dont le nom n’est pas un agrégat commençant par « Gouvernorat ». Cela donne 2 298 zones locales. Le fichier complet contient cinq projets candidats par zone, soit **11 490 projets**.

La page Budget et le pipeline utilisent `core/loader.py` pour retenir jusqu’à 40 zones d’une région, puis filtrent le portefeuille sur ces identifiants. Une résolution régionale a donc jusqu’à 200 projets candidats (40 zones × 5 catégories). Les 40 zones sont des zones locales prioritaires, pas 40 gouvernorats.

Pour chaque ligne de zone, le script reprend l’identifiant, la population et le risque du fichier de base. Les coûts et les scores d’impact, eux, sont des hypothèses synthétiques déterministes. Le script génère `m1_projets.csv`; il **ne génère pas** `m1_budget.json`.

### 2.2 Coût hypothétique d’un projet

Pour un projet `j`, le coût complet est calculé comme suit :

```text
c_j = arrondi au 100 DT le plus proche de
      [coût_de_base_c
       + population_z / 1 000 × supplément_population_c
       + max(0, risque_z − 6) × supplément_risque_c]
```

Les hypothèses par catégorie sont :

| Catégorie | Coût de base (DT) | Supplément par 1 000 habitants (DT) | Supplément par point de risque au-dessus de 6 (DT) | Coefficient d’impact |
|---|---:|---:|---:|---:|
| `capteurs` | 4 000 | 8 | 150 | 35 |
| `bases` | 6 500 | 15 | 250 | 25 |
| `energie` | 4 500 | 10 | 180 | 24 |
| `recharge` | 3 000 | 7 | 120 | 16 |
| `protection` | 7 500 | 20 | 300 | 50 |

La population fait varier le coût avec la taille de la zone. Le terme de risque ajoute une majoration seulement au-dessus de 6, qui est le niveau minimal du jeu de données. Ce 6 est une référence de calcul choisie pour la synthèse; il n’est pas le seuil d’identification des zones prioritaires. Le seuil de risque élevé est 9.

**Exemple pour Z0001, projet `capteurs`.** La ligne `N0001` de `nodes.csv` associe à Z0001 une population de 728 453 et un risque de 9. Avec les paramètres de la catégorie `capteurs` :

```text
coût avant arrondi = 4 000 + (728 453 / 1 000 × 8) + (9 − 6) × 150
                   = 10 277,624 DT
coût complet       = 10 300 DT après arrondi au 100 DT
```

### 2.3 Score synthétique d’impact

Le script calcule le score du projet `j` à partir de la population et du risque de sa zone :

```text
score_j = (population_z / 1 000) × (risque_z / 10) × coefficient_d’impact_c
```

Les divisions expriment la population en milliers et le risque relativement au maximum de l’échelle (10). Le coefficient représente l’impact **supposé** d’une catégorie. Pour Z0001, le projet `capteurs` obtient environ **22 946,3 points**.

Ces points n’ont pas d’unité physique : 22 946,3 ne signifie ni 22 946 personnes protégées ni 22 946 % de risque en moins. Les coefficients et les coûts ne proviennent pas de prix officiels ni d’une étude d’efficacité. Le score sert uniquement à comparer les projets dans cette instance synthétique.

## 3. Paramètres budgétaires

`data/synthetic/m1_budget.json` contient les hypothèses suivantes :

| Catégorie | Minimum (DT) | Maximum (DT) | Budget aval transmis |
|---|---:|---:|---|
| `capteurs` | 50 000 | 100 000 | `B_capteurs` → M2 |
| `bases` | 150 000 | 300 000 | `B_bases` → M3 |
| `energie` | 100 000 | 200 000 | `B_energie` → M6 |
| `recharge` | 75 000 | 150 000 | `B_recharge` → M7 |
| `protection` | 125 000 | 250 000 | Aucun dans le contrat actuel |
| **Total** | **500 000** | **1 000 000** | **Budget total : 1 000 000 DT** |

Le budget de 1 000 000 DT est une enveloppe synthétique par exécution régionale, pas un budget national commun à toutes les régions. La somme des minimums (500 000 DT) est la dépense minimale imposée par les catégories. La somme des maximums n’a pas à être égale au budget total : elle limite seulement les enveloppes par catégorie, tandis que la contrainte globale empêche de dépasser le budget.

Le budget S3 est multiplié par 0,8, soit 800 000 DT pour l’instance par défaut. Les minimums totalisent 500 000 DT; cela permet de réduire le budget de 200 000 DT tout en gardant une marge de répartition. La somme des minimums inférieure au budget est une condition nécessaire à la faisabilité, mais ne garantit pas seule que toutes les contraintes de l’instance soient compatibles.

Le JSON contient `zones_risque_eleve: []` parce que la liste dépend de la région choisie. La page Budget et le pipeline la remplissent à l’exécution avec les zones de risque supérieur ou égal à `seuil_risque_eleve = 9`. Pour chaque zone ainsi sélectionnée, M1 impose `plancher_zone_dt = 5 000 DT` au total de ses projets. Ce montant est un plancher **par zone**, pas par projet.

## 4. Formulation mathématique

### 4.1 Ensembles et paramètres

- `J` : ensemble des projets candidats;
- `C` : ensemble des catégories;
- `Z` : ensemble des zones;
- `c_j` : coût complet du projet `j` (DT);
- `v_j` : score synthétique du projet s’il est entièrement financé;
- `cat(j)` et `zone(j)` : catégorie et zone du projet `j`;
- `B` : budget total disponible;
- `L_c`, `U_c` : minimum et maximum d’allocation de la catégorie `c`;
- `Z_R` : zones déclarées à risque élevé;
- `P_z` : plancher d’investissement de la zone `z`.

### 4.2 Variable de décision

Pour chaque projet `j` :

```text
0 ≤ x_j ≤ 1
```

`x_j` est la fraction du projet financée. Le montant alloué au projet est `c_j x_j`. Chaque projet possède sa propre variable : deux projets d’une même catégorie peuvent recevoir des fractions différentes.

### 4.3 Fonction objectif

```text
maximiser  Σ(j∈J) v_j x_j
```

Le modèle maximise la somme des scores financés. Le facteur `x_j` intervient à la fois dans le coût et dans le score : cela suppose qu’une réalisation à 50 % coûte 50 % du coût complet et apporte 50 % du score estimé. C’est l’hypothèse de proportionnalité qui rend la formulation linéaire. Pour des équipements indivisibles ou des projets dont l’effet n’apparaît qu’à l’achèvement, une variable binaire ou une modélisation par étapes serait plus appropriée.

### 4.4 Contraintes

**Budget global :**

```text
Σ(j∈J) c_j x_j ≤ B
```

**Bornes par catégorie :**

```text
L_c ≤ Σ(j∈J : cat(j)=c) c_j x_j ≤ U_c          ∀c∈C
```

Ces bornes imposent une allocation minimale et maximale à chaque domaine. Elles ne signifient pas que chaque projet de cette catégorie reçoit le minimum ou le maximum.

**Plancher dans chaque zone prioritaire :**

```text
Σ(j∈J : zone(j)=z) c_j x_j ≥ P_z               ∀z∈Z_R
```

**Bornes des variables :**

```text
0 ≤ x_j ≤ 1                                     ∀j∈J
```

## 5. Pourquoi un programme linéaire?

Les décisions sont des fractions continues, l’objectif est une somme de scores multipliés par ces fractions et les contraintes sont des sommes de coûts multipliés par ces mêmes variables. Toutes les relations sont linéaires et aucune variable n’est entière. M1 est donc un programme linéaire (PL), résolu avec Gurobi. Le code demande explicitement la méthode du simplexe dual (`modele.Params.Method = 1`) puis vérifie que Gurobi a trouvé un optimum.

Un PL convient à cette formulation parce qu’elle autorise le financement partiel. Cette représentation suppose que coût et impact évoluent proportionnellement à la fraction. Si les projets devaient être sélectionnés en entier, il faudrait une variable binaire et le problème deviendrait un PLNE.

## 6. Implémentation, page et résultats transmis

### 6.1 Entrées et sortie `ModuleResult`

La fonction est `solve(data, upstream, params)`. Elle lit `data["projets"]`, vérifie la présence des colonnes `projet`, `categorie`, `zone`, `cout_dt`, `reduction_risque`, puis construit et résout le modèle. `upstream` est inutilisé puisque M1 est le premier maillon.

Le résultat suit `ModuleResult` (`status`, `objective`, `tables`, `kpis`, `outputs`). Les KPI comprennent le score objectif, le budget utilisé et le budget restant. Les sorties contractuelles sont :

- `allocation(projet, categorie, zone, fraction, montant_dt)` : détail par projet, y compris `protection`;
- `budgets` : dictionnaire contenant les quatre enveloppes aval `B_capteurs`, `B_bases`, `B_energie`, `B_recharge`.

`check_outputs("m1", outputs)` vérifie la structure avant le retour. Les montants de `budgets` sont les sommes des allocations de leur catégorie, et non les valeurs initiales du JSON.

### 6.2 Page Streamlit

La page `app/pages/1_Budget.py` permet de choisir un gouvernorat, d’importer éventuellement un portefeuille ou d’utiliser le portefeuille synthétique, puis de choisir un budget entre 800 000 et 1 000 000 DT. Au clic sur **Résoudre**, elle appelle le solveur et affiche le score, le budget dépensé/restant, l’allocation par projet et sa répartition par catégorie et zone. Le résultat est enregistré dans `st.session_state["m1_result"]` pour être consulté par les pages qui en ont besoin.

![Page M1 — Budget](images/ihm_budget.png)

### 6.3 Résultats consignés

Le README consigne pour l’exécution régionale de Tunis un score objectif M1 de **282 981** en S0 et **261 062** en S3, avec un budget réduit de 1 000 000 à 800 000 DT. Il rapporte aussi que les décisions aval changent (M3 passe de 3 à 1 base; M7 de 3 à 1 borne). Ces valeurs sont celles consignées dans le README; elles doivent être reproduites sur une exécution complète de la version remise avant d’être présentées comme résultats finaux.

Le score objectif reste une unité synthétique. Il ne s’interprète pas comme une quantité physique de risque supprimé.

## 7. Lien avec les autres modules

```text
data/base/nodes.csv ──> core/loader.py ──> sélection régionale des zones
                                                │
scripts/generate_m1_synthetic.py ──> m1_projets.csv
data/synthetic/m1_budget.json ──────────────────┤
                                                v
                                    modules/m1_budget/model.py
                                                │
                     ┌──────────────────────────┴───────────────────────┐
                     v                 v                v               v
                B_capteurs         B_bases          B_energie       B_recharge
                   M2                 M3               M6              M7
```

Le budget alloué à une catégorie devient la limite disponible pour le module correspondant. La catégorie protection reste une décision de préparation de M1; elle est visible dans l’allocation, mais aucun module aval ne la consomme dans le contrat actuel.

## 8. Tests

Depuis la racine du dépôt :

```bash
python -m pytest -q tests/test_m1_model.py tests/test_mock_m1.py
```

`test_m1_model.py` vérifie le statut optimal sur le mock, la structure contractuelle, les bornes `0 ≤ x_j ≤ 1`, le budget global, les minima/maxima par catégorie, les planchers par zone et la cohérence entre allocations et budgets transmis. Il inclut aussi un cas à 800 000 DT. `test_mock_m1.py` contrôle les fichiers de sortie mock; ce test ne valide pas la pertinence métier des hypothèses synthétiques.

## 9. Limites et améliorations

- Les coûts de projets, coefficients d’impact, enveloppes catégorielles et planchers sont des hypothèses de démonstration, pas des prix ou résultats officiels.
- `reduction_risque` n’a pas d’unité physique ni de méthode d’estimation validée; le score compare les projets dans le modèle mais ne mesure pas la baisse réelle du risque.
- Le modèle suppose qu’un projet est fractionnable et que coût et score varient linéairement avec le financement. Cette hypothèse n’est pas réaliste pour tous les équipements.
- La portée de M1 dépend des 40 zones retenues pour l’exécution régionale. Chaque gouvernorat a une enveloppe régionale simulée; ce n’est pas une répartition nationale intégrée.
- La catégorie protection n’a pas encore de module aval qui consomme son budget.
- Le seuil M1 de 9 produit une liste de zones prioritaires à l’exécution; les valeurs et leur cohérence avec le terrain restent à valider.

Un futur module dédié à la protection pourrait choisir où réaliser des digues ou installer des pompes, puis transmettre les zones ou infrastructures protégées aux autres modules. Il s’agirait d’une extension du périmètre actuel, qui comprend huit modules : M1 budgétise déjà la catégorie `protection`, mais aucun modèle aval n’en décide l’emplacement. Cette extension demanderait des sites admissibles, des coûts sourcés, des capacités et des effets de protection documentés.

Une version opérationnelle de M1 demanderait aussi une décision sur l’indivisibilité des projets et une stratégie d’allocation entre régions.
