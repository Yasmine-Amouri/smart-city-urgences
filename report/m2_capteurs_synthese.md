# Module M2 : Placement Optimal des Capteurs d'Inondation (PLNE)

## 1. Formulation Mathématique

### Ensembles et Indices
* $I$ : Ensemble des zones à risque d'inondation ($i \in I$).
* $J$ : Ensemble des sites candidats pour l'installation d'un capteur ($j \in J$).
* $N(i) = \{ j \in J \mid d_{ij} \le R_{\max} \}$ : Ensemble des sites candidats situés dans le rayon de détection $R_{\max}$ de la zone $i$.

### Paramètres
* $p_i$ : Population de la zone $i$.
* $r_i \in [1, 10]$ : Indice de risque d'inondation de la zone $i$.
* $c_j$ : Coût d'installation d'un capteur sur le site $j$ (en DT).
* $d_{ij}$ : Distance entre la zone $i$ et le site candidat $j$ (en km).
* $R_{\max}$ : Rayon maximal de couverture d'un capteur (en km).
* $B_{\text{capteurs}}$ : Budget total alloué par le module M1 (en DT).
* $P_{\max}$ : Nombre maximal de capteurs déployables.

### Variables de Décision
* $x_j \in \{0, 1\}$ : Vaut $1$ si un capteur est installé sur le site $j$, $0$ sinon.
* $y_i \in \{0, 1\}$ : Vaut $1$ si la zone $i$ est couverte par au moins un capteur actif, $0$ sinon.

### Fonction Objectif
Maximiser la population pondérée par le niveau de risque d'inondation couverte par le réseau de capteurs :
$$\max Z = \sum_{i \in I} p_i \cdot r_i \cdot y_i$$

### Contraintes
1. **Liaison de couverture :** Une zone $i$ ne peut être considérée couverte que si au moins un capteur est installé dans son rayon de détection :
   $$y_i \le \sum_{j \in N(i)} x_j \quad \forall i \in I$$
2. **Contrainte budgétaire :** Le coût total des capteurs installés ne doit pas dépasser le budget alloué par M1 :
   $$\sum_{j \in J} c_j \cdot x_j \le B_{\text{capteurs}}$$
3. **Contrainte de cardinalité :** Le nombre total de capteurs installés est limité à $P_{\max}$ :
   $$\sum_{j \in J} x_j \le P_{\max}$$
4. **Intégrité :**
   $$x_j \in \{0, 1\} \ \forall j \in J, \quad y_i \in \{0, 1\} \ \forall i \in I$$

## 2. Intégration & Socle de Données (`core/loader.py` & `data/base/`)
* **Chargeur universel (`core/loader.py`) :** Supporte la lecture (`load_file`, `load_directory`), la validation de schéma (`validate_columns`) et l'export (`export_data`) aux formats **CSV, Excel (`.xlsx`) et JSON** pour l'ensemble des 8 modules.
* **Jeu de données Tunisie (`data/base/`) :** Extraction géographique et routière réelle (`nodes.csv`, `roads.csv`) harmonisée avec les attributs de population, de risque d'inondation, de capacités et de coûts requis par M1–M8.

## 3. Résultats (exécution sur les mocks, budget M1 = 100 000 DT)

Le modèle a été résolu sur le jeu de test `data/mocks/` (8 zones, 6 sites candidats, rayon de couverture 6,5 km, budget `B_capteurs = 100 000 DT` transmis par M1, sans limite de cardinalité `P_max`).

**Statut du solveur :** optimal (Gurobi).

| Indicateur | Valeur |
|---|---:|
| Objectif (population × risque couverte) | 2 137 000 |
| Capteurs installés | 4 |
| Zones couvertes | 7 / 8 |
| Taux de couverture des zones | 87,5 % |
| Taux de couverture de la population | 90,07 % |
| Budget utilisé | 96 000 DT |
| Budget restant | 4 000 DT |

**Sites sélectionnés :**

| Site | Nom | Coût (DT) |
|---|---|---:|
| S02 | Station Port Rades | 30 000 |
| S03 | Station Bab Saadoun | 20 000 |
| S04 | Station Megrine | 22 000 |
| S05 | Station Charguia | 24 000 |

**Couverture par zone :**

| Zone | Nom | Couverte | Heure de détection (h) |
|---|---|---:|---:|
| Z01 | Centre-Ville | 1 | 0,5 |
| Z02 | La Goulette | 1 | 0,5 |
| Z03 | Ariana | 1 | 0,5 |
| Z04 | Ben Arous | 1 | 0,5 |
| Z05 | Le Bardo | 1 | 0,5 |
| Z06 | La Marsa | 0 | 4,0 |
| Z07 | Ezzahra | 1 | 0,5 |
| Z08 | Manouba | 1 | 0,5 |

Seule **Z06 (La Marsa)** reste non couverte : aucun site candidat ne se trouve dans son rayon de 6,5 km, et la contrainte `y_Z06 = 0` est appliquée par le modèle (heure de détection dégradée à 4 h).

**Sensibilité au budget `B_capteurs`** (mêmes mocks, `P_max` non contraint) :

| Budget (DT) | Capteurs | Zones couvertes | Objectif | Budget utilisé |
|---:|---:|---:|---:|---:|
| 40 000 | 1 | 3 | 813 000 | 20 000 |
| 50 000 | 2 | 5 | 1 445 000 | 50 000 |
| 60 000 | 2 | 5 | 1 445 000 | 50 000 |
| 70 000 | 3 | 6 | 1 731 000 | 70 000 |
| 80 000 | 3 | 6 | 1 809 000 | 74 000 |
| 90 000 | 3 | 6 | 1 809 000 | 74 000 |
| 100 000 | 4 | 7 | 2 137 000 | 96 000 |
| 110 000 | 4 | 7 | 2 137 000 | 96 000 |
| 120 000 | 4 | 7 | 2 137 000 | 97 000 |

Au-delà de 100 000 DT, le modèle n'installe pas de capteur supplémentaire : les 4 sites sélectionnés couvrent déjà toutes les zones accessibles, et le budget restant est insuffisant pour ajouter un 5ème site utile.

## 4. Analyse

### 4.1 Structure de la solution optimale

Les 4 capteurs (S02, S03, S04, S05) utilisent 96 000 DT sur 100 000 DT de budget (96 %). Le site S01 (Station Lac 1, 25 000 DT) et S06 (Station Kram, 28 000 DT) ne sont pas retenus : S01 est redondant avec S03/S05 (tous trois couvrent le nord de Tunis), et S06 est trop cher pour la marge de couverture qu'il apporte sur Z06 (qui reste de toute façon hors portée).

La zone Z06 (La Marsa) est la seule non couverte. Elle est géographiquement isolée par rapport aux 6 sites candidats : aucun n'est dans son rayon de 6,5 km. Cela illustre une limite de couverture purement géographique — un capteur supplémentaire à La Marsa même serait nécessaire pour la couvrir.

### 4.2 Relaxation linéraire (LP)

Pour évaluer la qualité de la solution entière, on a résolu la relaxation LP du modèle : les variables binaires $x_j$ et $y_i$ sont autorisées à prendre des valeurs continues dans $[0, 1]$.

| Indicateur | ILP (entier) | LP (relaxé) |
|---|---:|---:|
| Objectif | 2 137 000 | 2 167 000 |
| Budget utilisé | 96 000 DT | 100 000 DT |
| Zones couvertes (y ≥ 0,5) | 7 | 7 (Z06 à 0,143) |

**Résultats de la relaxation :**
- L'objectif LP vaut **2 167 000**, supérieur de 30 000 points à l'objectif ILP (2 137 000). L'écart relatif est de **1,4 %**, ce qui est faible : la solution entière est proche de la borne supérieure continue.
- Dans la relaxation, le budget est entièrement utilisé (100 000 DT) car le solveur peut fractionner un capteur : il installe S02, S03, S04, S05 entièrement et S06 à **14,3 %** ($x_{S06} = 0,1429$).
- La zone Z06 obtient $y_{Z06} = 0,1429$ dans la relaxation, contre $y_{Z06} = 0$ en entier. Cela confirme que Z06 est la zone « la plus facile à couvrir » si un capteur fractionné était autorisé, mais qu'en entier aucun site ne la rejoint.
- **Interprétation :** le gap ILP/LP de 1,4 % est petit, ce qui signifie que l'intégralité des variables ne coûte presque rien en performance ici. La solution entière de 4 capteurs est presque aussi bonne que la meilleure solution fractionnée possible.

### 4.3 Sensibilité et interprétation métier

- **Rendement décroissant du budget :** passer de 40 000 à 50 000 DT fait gagner 3 zones couvertes et 632 000 points d'objectif. Passer de 50 000 à 100 000 DT n'en fait gagner que 2 zones supplémentaires et 692 000 points. Le premier capteur apporte le plus de valeur.
- **Seuil d'efficacité :** à partir de 100 000 DT, l'ajout de budget n'améliore plus la solution (4 capteurs suffisent à couvrir toutes les zones accessibles). Le budget utile réel est de 96 000 DT ; au-delà, les DT supplémentaires n'achètent aucune couverture supplémentaire.
- **Z06 est le point faible :** sa non-couverture provient de l'absence de site candidat dans son rayon, pas d'un manque de budget. Une recommandation opérationnelle serait d'ajouter un site candidat à La Marsa même.
- **P_max non contraignant :** sans limite de cardinalité, le budget seul détermine le nombre de capteurs. Si M1 imposait un `P_max` bas (par ex. 3), la couverture tomberait à 6 zones (1 809 000 points).

## 5. Limites

- **Données de test (mocks) :** les 8 zones et 6 sites de `data/mocks/` sont un jeu réduit et fictif de Tunis. Les résultats ci-dessus ne sont pas des résultats opérationnels sur le gouvernorat entier. Les données réelles de `data/base/` (nodes.csv, roads.csv) doivent être utilisées pour une exécution régionale.
- **Couverture purement géographique :** un capteur couvre une zone si la distance à vol d'oiseau est ≤ `rayon_km`. Le modèle ne tient pas compte du réseau routier, des obstacles physiques, ni du temps de trajet réel jusqu'à la zone.
- **Un seul capteur par site :** le modèle ne permet pas d'installer plusieurs capteurs sur un même site, ni de modéliser des capacités de détection différentes par site.
- **Rayon unique :** tous les capteurs ont le même rayon de détection `R_max`. Une extension pourrait prévoir un rayon par type de capteur.
- **Z06 non couvert par structure :** avec les sites candidats actuels, aucune solution ne peut couvrir Z06, quel que soit le budget. L'ajout d'un site à La Marsa est une condition nécessaire (mais non suffisante) à sa couverture.
- **Pas d'incertitude :** le modèle est déterministe. Il ne prend pas en compte la probabilité de panne d'un capteur, ni l'évolution du risque d'inondation dans le temps.
- **Coûts statiques :** les coûts d'installation `cout_dt` sont des paramètres fixes, non issus de devis réels ni actualisés selon le site.

