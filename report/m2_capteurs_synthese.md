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

Le modèle a été résolu sur le jeu de test `data/mocks/` (8 zones, 6 sites candidats) avec les paramètres de `data/mocks/m2_params.json` (`B_capteurs = 100 000 DT`, rayon nominal 6,5 km) et les réglages techniques par défaut (sonde ponctuelle, `radio_lora`, sensibilité équilibrée, fiabilité minimale 0,85, autonomie 48 h, entretien 10 %), sans limite de cardinalité $P_{\max}$.

**Grandeurs calculées avant l'optimisation :** fiabilité effective $\phi = 0,85 + 0,03 = 0,88$ ; rayon effectif $\rho = 6,5 \times (1 - 0,30 \times 0,08) \approx 6,34$ km ; coût complet $C_j = (c^{\text{achat}}_j + 2\,500) \times 1,10$ DT.

**Statut du solveur :** optimal (Gurobi).

| Indicateur | Valeur |
|---|---:|
| Objectif (population × risque couverte) | 1 767 000 |
| Capteurs installés | 3 |
| Zones couvertes | 6 / 8 |
| Taux de couverture des zones | 75,0 % |
| Taux de couverture de la population | 77,15 % |
| Budget utilisé | 87 450 DT |
| Budget restant | 12 550 DT |
| Délai de détection moyen | 1,38 h |

**Sites candidats** (coût d'achat du fichier et coût complet $C_j$) :

| Site | Nom | Achat (DT) | $C_j$ (DT) | Zones à moins de 6,34 km | Retenu |
|---|---|---:|---:|---|:---:|
| S01 | Station Lac 1 | 25 000 | 30 250 | Z01, Z03 | |
| S02 | Station Port Rades | 30 000 | 35 750 | Z02 | |
| S03 | Station Bab Saadoun | 20 000 | 24 750 | Z01, Z05, Z08 | oui |
| S04 | Station Megrine | 22 000 | 26 950 | Z01, Z04 | |
| S05 | Station Charguia | 24 000 | 29 150 | Z01, Z03 | oui |
| S06 | Station Kram | 28 000 | 33 550 | Z02, Z06 | oui |

**Couverture par zone :**

| Zone | Nom | Couverte | Heure de détection (h) |
|---|---|---:|---:|
| Z01 | Centre-Ville | 1 | 0,5 |
| Z02 | La Goulette | 1 | 0,5 |
| Z03 | Ariana | 1 | 0,5 |
| Z04 | Ben Arous | 0 | 4,0 |
| Z05 | Le Bardo | 1 | 0,5 |
| Z06 | La Marsa | 1 | 0,5 |
| Z07 | Ezzahra | 0 | 4,0 |
| Z08 | Manouba | 1 | 0,5 |

**Z07 (Ezzahra)** est hors de portée : le site le plus proche est à 6,41 km, au-delà du rayon effectif de 6,34 km ; la contrainte $y_{\text{Z07}} = 0$ est appliquée par le modèle. **Z04 (Ben Arous)** n'est couverte que par S04 ($C_j$ = 26 950 DT), qui ne tient pas dans les 12 550 DT restants.

**Sensibilité au budget `B_capteurs`** (mêmes mocks et mêmes réglages, $P_{\max}$ non contraint) :

| Budget (DT) | Capteurs | Zones couvertes | Objectif | Budget utilisé (DT) |
|---:|---:|---:|---:|---:|
| 40 000 | 1 | 3 | 813 000 | 24 750 |
| 50 000 | 1 | 3 | 813 000 | 24 750 |
| 60 000 | 2 | 5 | 1 403 000 | 58 300 |
| 70 000 | 2 | 5 | 1 403 000 | 58 300 |
| 80 000 | 2 | 5 | 1 403 000 | 58 300 |
| 90 000 | 3 | 6 | 1 767 000 | 87 450 |
| 100 000 | 3 | 6 | 1 767 000 | 87 450 |
| 110 000 | 3 | 6 | 1 767 000 | 87 450 |
| 120 000 | 4 | 7 | 2 095 000 | 114 400 |
| 160 000 | 4 | 7 | 2 095 000 | 114 400 |

À partir de 120 000 DT, les 7 zones atteignables sont couvertes (S03, S04, S05, S06) ; un budget plus grand ne couvre aucune zone de plus, car Z07 est hors de portée.

---

## 4. Analyse

### 4.1 Structure de la solution optimale

Les 3 capteurs (S03, S05, S06) utilisent 87 450 DT sur 100 000 DT. S01 n'est pas retenu : il couvre les mêmes zones que S05 (Z01, Z03) pour un coût plus élevé. S02 n'est pas retenu : il ne couvre que Z02, déjà couverte par S06, qui couvre en plus Z06. S04 apporterait Z04, mais son coût (26 950 DT) dépasse le budget restant (12 550 DT).

### 4.2 Relaxation linéaire (LP)

Pour évaluer la qualité de la solution entière, on a résolu la relaxation LP du modèle : les variables binaires $x_j$ et $y_i$ sont autorisées à prendre des valeurs continues dans $[0, 1]$.

| Indicateur | ILP (entier) | LP (relaxé) |
|---|---:|---:|
| Objectif | 1 767 000 | 1 919 742 |
| Budget utilisé | 87 450 DT | 100 000 DT |
| Zones couvertes ($y = 1$) | 6 | 6 (+ Z04 à 0,466) |

**Résultats de la relaxation :**
* L'objectif LP vaut **1 919 742**, soit 152 742 points de plus que l'objectif ILP (1 767 000). L'écart relatif est de **8,6 %** (rapporté à la solution entière).
* Dans la relaxation, le budget est entièrement utilisé (100 000 DT) car le solveur peut fractionner un capteur : il installe S03, S05 et S06 entièrement et S04 à **46,6 %** ($x_{\text{S04}} = 0,466$, soit les 12 550 DT restants).
* La zone Z04 obtient $y_{\text{Z04}} = 0,466$ dans la relaxation, contre $y_{\text{Z04}} = 0$ en entier.
* **Interprétation :** l'écart de 8,6 % vient d'un seul capteur fractionné. Arrondir la relaxation vers le haut (installer S04) dépasserait le budget ; arrondir vers le bas redonne la solution entière. C'est la contrainte de budget de type sac à dos qui crée l'écart.

### 4.3 Sensibilité et interprétation métier

* **Rendement décroissant du budget :** le premier capteur (S03, 24 750 DT) couvre 3 zones et 813 000 points ; le deuxième (S06) en ajoute 2 et 590 000 points ; le troisième (S05) 1 zone et 364 000 points ; le quatrième (S04) 1 zone et 328 000 points.
* **Seuil d'efficacité :** à partir de 120 000 DT (114 400 DT utilisés), toutes les zones atteignables sont couvertes ; au-delà, les DT supplémentaires n'achètent aucune couverture supplémentaire.
* **Z07 est le point faible :** sa non-couverture provient de l'absence de site candidat dans le rayon effectif, pas d'un manque de budget. Une recommandation opérationnelle serait d'ajouter un site candidat près d'Ezzahra.
* **$P_{\max}$ :** imposer $P_{\max} = 3$ ne change rien (la solution a déjà 3 capteurs) ; avec $P_{\max} = 2$, la couverture tombe à 5 zones (1 403 000 points).

---

## 5. Limites

* **Données de test (mocks) :** les 8 zones et 6 sites de `data/mocks/` sont un jeu réduit et fictif de Tunis. Les résultats ci-dessus ne sont pas des résultats opérationnels sur le gouvernorat entier. Les données réelles de `data/base/` (nodes.csv, roads.csv) doivent être utilisées pour une exécution régionale.
* **Couverture purement géographique :** un capteur couvre une zone si la distance à vol d'oiseau est $\le \rho_j$ (rayon effectif). Le modèle ne tient pas compte du réseau routier, des obstacles physiques, ni du temps de trajet réel jusqu'à la zone.
* **Un seul capteur par site :** le modèle ne permet pas d'installer plusieurs capteurs sur un même site, ni de modéliser des capacités de détection différentes par site au-delà du facteur de couverture du mode de détection.
* **Z07 non couverte par structure :** avec les sites candidats actuels et le rayon effectif de 6,34 km, aucune solution ne peut couvrir Z07 (Ezzahra), quel que soit le budget. L'ajout d'un site près d'Ezzahra est une condition nécessaire (mais non suffisante) à sa couverture.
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
