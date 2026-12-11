# Module M2 : Placement Optimal des Capteurs d'Inondation (PLNE)

**Méthode RO :** Programmation Linéaire en Nombres Entiers (PLNE — Problème de couverture maximale / *Maximal Covering Location Problem*)  
**Solveur :** Gurobi (`gurobipy 14.0.0`)  
**Fichiers :** `modules/m2_capteurs/model.py`, `app/pages/2_Capteurs.py`  
**Contrat de sortie :** `core/contracts.py` (`capteurs {site}`, `couverture {zone, couverte, heure_detection_h}`)

---

## 1. Formulation Mathématique

### Ensembles et Indices
* $I$ : Ensemble des zones à risque d'inondation ($i \in I$, $|I| \le 40$).
* $J$ : Ensemble des sites candidats pour l'installation d'un capteur ($j \in J$, $|J| = 8$).

### Paramètres d'Entrée

| Symbole | Signification | Unité | Source / Valeur par défaut |
|---------|---------------|-------|----------------------------|
| $p_i$ | Population de la zone $i$ | habitants | `data/base/nodes.csv` (ou `data/mocks/`) |
| $r_i \in [1,10]$ | Indice de risque d'inondation de la zone $i$ | échelle | `data/base/nodes.csv` |
| $w_i = p_i \cdot r_i$ | Poids de priorité de la zone $i$ | — | calculé |
| $c_j$ | Coût unitaire total d'installation du capteur sur le site $j$ | DT | fonction de coût (voir §2) |
| $B_{\text{capteurs}}$ | Budget total alloué par le module M1 | DT | `upstream["m1"]["budgets"]["B_capteurs"]` |
| $P_{\max}$ | Nombre maximal de capteurs déployables | — | `params` (optionnel) |
| $d_{ij}$ | Distance géodésique zone $i$ → site $j$ (Haversine) | km | coordonnées GPS des nodes |
| $R^{\text{nom}}_j$ | Rayon nominal du capteur sur le site $j$ | km | paramètre utilisateur / catalogue |
| $\phi^{\text{base}}_j$ | Fiabilité de base du capteur $j$ | 0–1 | paramètre utilisateur |
| $\Delta\phi(p_j)$ | Delta de fiabilité apporté par le protocole $p_j$ | — | `PROTOCOLES_RESEAU` |
| $\phi_j$ | Fiabilité effective du capteur $j$ | 0–1 | $\phi^{\text{base}}_j + \Delta\phi(p_j)$ |
| $p_j \in \{\text{wifi\_gsm, zigbee\_mesh, radio\_lora}\}$ | Protocole réseau du capteur $j$ | — | `PROTOCOLES_RESEAU` |
| $m_j \in \{\text{sonde\_ponctuelle, cable\_lineaire, station\_telemetrique}\}$ | Mode de détection du capteur $j$ | — | `MODES_DETECTION` |
| $f_j$ | Fréquence d'échantillonnage du capteur $j$ | min | paramètre utilisateur (5 / 15 / 30 / 60) |
| $s_j \in \{\text{haute, equilibree, filtre}\}$ | Sensibilité d'alerte du capteur $j$ | — | `SENSIBILITES_ALERTE` |
| $\Delta s(s_j)$ | Ajustement de délai selon la sensibilité $s_j$ | min | `SENSIBILITES_ALERTE` |
| $b_j$ | Facteur batterie / autonomie du capteur $j$ | — | paramètre utilisateur |
| $t_j$ | Taux de maintenance annuel du capteur $j$ | % | paramètre utilisateur (défaut 10 %) |
| $z_i \in \{0,1\}$ | Zone $i$ à haut risque (redondance exigée) | — | $r_i \ge \text{seuil}$ |

### Variables de Décision
* $x_j \in \{0, 1\}$ : Vaut $1$ si un capteur est installé sur le site $j$, $0$ sinon.
* $y_i \in \{0, 1\}$ : Vaut $1$ si la zone $i$ est couverte par au moins un capteur actif, $0$ sinon.

### Fonctions Techniques

**Rayon effectif de couverture** (km) :
$$\rho_j = R^{\text{nom}}_j \times \Bigl(1 - 0,30 \times \max(0,\; \phi_j - 0,80)\Bigr)$$
où $\phi_j = \phi^{\text{base}}_j + \Delta\phi(p_j)$ intègre le delta de fiabilité apporté par le protocole réseau $p_j$.

**Matrice de couverture binaire** :
$$a_{ij} = 1 \iff d_{ij} \le \rho_j$$

**Délai de détection** (heures) :
$$h_i = \max\Bigl(0,15,\; \frac{f_j + 15}{60} + \frac{\Delta s(s_j)}{60}\Bigr)$$

**Coût unitaire total** (DT) :
$$C_j = \bigl(C_{\text{détection}}(m_j) + C_{\text{protocole}}(p_j) + C_{\text{vérification}}\bigr) \times \Bigl(1 + \frac{t_j}{100}\Bigr) \times b_j$$

### Fonction Objectif
Maximiser la population pondérée par le niveau de risque d'inondation couverte par le réseau de capteurs :
$$\max Z = \sum_{i \in I} (p_i \cdot r_i) \, y_i$$

### Contraintes
1. **Liaison de couverture :** Une zone $i$ ne peut être considérée couverte que si au moins un capteur est installé dans son rayon effectif :
   $$\sum_{j \in J} a_{ij} \, x_j \ge y_i \quad \forall i \in I$$
2. **Contrainte budgétaire :** Le coût total des capteurs installés ne doit pas dépasser le budget alloué par M1 :
   $$\sum_{j \in J} C_j \, x_j \le B_{\text{capteurs}}$$
3. **Contrainte de cardinalité (optionnelle) :** Le nombre total de capteurs installés est limité à $P_{\max}$ :
   $$\sum_{j \in J} x_j \le P_{\max}$$
4. **Redondance des zones critiques :** Chaque zone à haut risque couverte doit l'être par au moins 2 capteurs :
   $$\sum_{j \in J} a_{ij} \, x_j \ge 2 \, y_i \quad \forall i \in I \text{ avec } z_i = 1$$
5. **Intégrité :**
   $$x_j \in \{0, 1\} \ \forall j \in J, \quad y_i \in \{0, 1\} \ \forall i \in I$$

### Catalogues Techniques (intégrés dans `modules/m2_capteurs/model.py`)
* **MODES_DETECTION** : `sonde_ponctuelle`, `cable_lineaire`, `station_telemetrique` — chacun avec un facteur de couverture et un coût de détection propre.
* **PROTOCOLES_RESEAU** : `wifi_gsm`, `zigbee_mesh`, `radio_lora` — chacun avec un delta de fiabilité et un coût protocole propre.
* **SENSIBILITES_ALERTE** : `haute`, `equilibree`, `filtre` — chacun avec un ajustement de délai de détection (en minutes).

### Contrat de Sortie (`core/contracts.py`)
M2 renvoie :
* `capteurs` : `{site: str}` pour chaque site sélectionné ;
* `couverture` : `{zone: str, couverte: int, heure_detection_h: float}` pour chaque zone ;
* KPIs : `rayon_effectif_km`, `cout_unitaire_moyen_dt`, `taux_fausses_alertes_pct`, `delai_detection_moyen_h`, `nb_zones_double_couvertes` + les KPIs standards (statut, objectif, temps de calcul).

---

## 2. Intégration & Socle de Données (`core/loader.py` & `data/base/`)

* **Chargeur universel (`core/loader.py`) :** Supporte la lecture (`load_file`, `load_directory`), la validation de schéma (`validate_columns`) et l'export (`export_data`) aux formats **CSV, Excel (`.xlsx`) et JSON** pour l'ensemble des 8 modules.
* **Jeu de données Tunisie (`data/base/`) :** Extraction géographique et routière réelle (`nodes.csv`, `roads.csv`) harmonisée avec les attributs de population, de risque d'inondation, de capacités et de coûts requis par M1–M8.
* **Distance Haversine :** calculée sur les coordonnées GPS (lat, lon) des zones et sites candidats pour construire la matrice $d_{ij}$ et les ensembles de couverture $N(i) = \{ j \in J \mid d_{ij} \le \rho_j \}$.

---

## 3. Résultats (exécution sur les mocks, budget M1 = 100 000 DT)

Le modèle a été résolu sur le jeu de test `data/mocks/` (8 zones, 6 sites candidats, rayon de couverture 6,5 km, budget `B_capteurs = 100 000 DT` transmis par M1, sans limite de cardinalité $P_{\max}$).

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

Seule **Z06 (La Marsa)** reste non couverte : aucun site candidat ne se trouve dans son rayon de 6,5 km, et la contrainte $y_{\text{Z06}} = 0$ est appliquée par le modèle (heure de détection dégradée à 4 h).

**Sensibilité au budget `B_capteurs`** (mêmes mocks, $P_{\max}$ non contraint) :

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

---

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
| Zones couvertes ($y \ge 0,5$) | 7 | 7 (Z06 à 0,143) |

**Résultats de la relaxation :**
* L'objectif LP vaut **2 167 000**, supérieur de 30 000 points à l'objectif ILP (2 137 000). L'écart relatif est de **1,4 %**, ce qui est faible : la solution entière est proche de la borne supérieure continue.
* Dans la relaxation, le budget est entièrement utilisé (100 000 DT) car le solveur peut fractionner un capteur : il installe S02, S03, S04, S05 entièrement et S06 à **14,3 %** ($x_{\text{S06}} = 0,1429$).
* La zone Z06 obtient $y_{\text{Z06}} = 0,1429$ dans la relaxation, contre $y_{\text{Z06}} = 0$ en entier. Cela confirme que Z06 est la zone « la plus facile à couvrir » si un capteur fractionné était autorisé, mais qu'en entier aucun site ne la rejoint.
* **Interprétation :** le gap ILP/LP de 1,4 % est petit, ce qui signifie que l'intégralité des variables ne coûte presque rien en performance ici. La solution entière de 4 capteurs est presque aussi bonne que la meilleure solution fractionnée possible.

### 4.3 Sensibilité et interprétation métier

* **Rendement décroissant du budget :** passer de 40 000 à 50 000 DT fait gagner 3 zones couvertes et 632 000 points d'objectif. Passer de 50 000 à 100 000 DT n'en fait gagner que 2 zones supplémentaires et 692 000 points. Le premier capteur apporte le plus de valeur.
* **Seuil d'efficacité :** à partir de 100 000 DT, l'ajout de budget n'améliore plus la solution (4 capteurs suffisent à couvrir toutes les zones accessibles). Le budget utile réel est de 96 000 DT ; au-delà, les DT supplémentaires n'achètent aucune couverture supplémentaire.
* **Z06 est le point faible :** sa non-couverture provient de l'absence de site candidat dans son rayon, pas d'un manque de budget. Une recommandation opérationnelle serait d'ajouter un site candidat à La Marsa même.
* **$P_{\max}$ non contraignant :** sans limite de cardinalité, le budget seul détermine le nombre de capteurs. Si M1 imposait un $P_{\max}$ bas (par ex. 3), la couverture tomberait à 6 zones (1 809 000 points).

---

## 5. Limites

* **Données de test (mocks) :** les 8 zones et 6 sites de `data/mocks/` sont un jeu réduit et fictif de Tunis. Les résultats ci-dessus ne sont pas des résultats opérationnels sur le gouvernorat entier. Les données réelles de `data/base/` (nodes.csv, roads.csv) doivent être utilisées pour une exécution régionale.
* **Couverture purement géographique :** un capteur couvre une zone si la distance à vol d'oiseau est $\le \rho_j$ (rayon effectif). Le modèle ne tient pas compte du réseau routier, des obstacles physiques, ni du temps de trajet réel jusqu'à la zone.
* **Un seul capteur par site :** le modèle ne permet pas d'installer plusieurs capteurs sur un même site, ni de modéliser des capacités de détection différentes par site au-delà du facteur de couverture du mode de détection.
* **Z06 non couvert par structure :** avec les sites candidats actuels, aucune solution ne peut couvrir Z06, quel que soit le budget. L'ajout d'un site à La Marsa est une condition nécessaire (mais non suffisante) à sa couverture.
* **Pas d'incertitude :** le modèle est déterministe. Il ne prend pas en compte la probabilité de panne d'un capteur, ni l'évolution du risque d'inondation dans le temps.
* **Coûts statiques :** les coûts d'installation sont des paramètres fixes, non issus de devis réels ni actualisés selon le site.

---

## 6. Sources d'Information

| Élément | Source | Fichier / Référence |
|---------|--------|---------------------|
| Coordonnées GPS, population, risque des zones | Données communes du projet | `data/base/nodes.csv` (régional) ; `data/mocks/nodes.csv` (ville fictive) |
| Sites candidats, coûts d'installation | Données communes du projet | `data/base/nodes.csv` ; `data/mocks/nodes.csv` |
| Budget alloué `B_capteurs` | Module M1 (allocation budgétaire) | `modules/m1_budget/model.py` ; `core/contracts.py` |
| Catalogues techniques (modes, protocoles, sensibilités) | Implémentation M2 | `modules/m2_capteurs/model.py` (`MODES_DETECTION`, `PROTOCOLES_RESEAU`, `SENSIBILITES_ALERTE`) |
| Formule du rayon effectif | Spécification v2 du module M2 | `modules/m2_capteurs/model.py` |
| Distance Haversine | Calcul géodésique sur coordonnées lat/lon | `modules/m2_capteurs/model.py` |
| Contrat de sortie M2 | Contrat d'échange inter-modules | `core/contracts.py` |
| Solveur | Gurobi Optimizer (licence académique limitée à 2 000 variables) | `gurobipy 14.0.0` ; `scripts/check_gurobi.py` |
| Interface utilisateur (page Streamlit) | Page M2 | `app/pages/2_Capteurs.py` |
| Mise en page commune (KPI, cartes, export) | Socle UI | `core/ui.py`, `core/maps.py`, `core/kpi.py`, `core/export.py` |
| Hypothèses de démonstration | Coûts, scores, seuils — à valider avec l'équipe métier | `report/contexte.md` ; `data/synthetic/` |

---
*Rapport généré dans le cadre du projet Smart City — Gestion des urgences (ROP). Les coûts, seuils et scores sont des hypothèses de démonstration et doivent être comparés aux données communes de la ville et aux coûts retenus par l'équipe avant toute mise en production.*
