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
