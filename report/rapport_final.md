# Smart City — Gestion des urgences en cas d'inondation

**Rapport final de projet de recherche opérationnelle**

**Année universitaire : 2026–2027**
**Groupe :** 7
**Date :** décembre 2026

## Présentation des membres du groupe

Compléter les noms de famille manquants et insérer une photo d’identité pour chaque membre, conformément au sujet.

| Membre | Module / responsabilité | Photo d’identité |
|---|---|---|
| Yasmine Amouri | M1 — Budget |  |
| Tasnime Missaoui| M4 — Ordonnancement |  |
| Arij Chebbi | M2 — Capteurs |  |
| Mohamed Amine Kallel | M3 — Bases et réseau radio |  |
| Abdelaziz Mseddi | M5 — Tournées |  |
| Youssef Ben Khoud | M6 — Énergie |  |
| Alaa Eddine Fadhel | M7 — Recharge |  |
| Nour Chachia | M8 — Réseau routier |  |

## Résumé

Ce projet développe une application d’aide à la décision pour préparer une ville à une inondation majeure et organiser les moyens pendant la crise. Huit modules de recherche opérationnelle couvrent le budget, le réseau routier, les capteurs, les bases, les interventions, l’énergie, les tournées et la recharge. Ils échangent leurs résultats par des contrats de données communs et sont exécutés depuis une interface Streamlit.

Les données ne sont pas toutes réelles. Les noms et coordonnées des lieux sont géographiques, mais le réseau routier et plusieurs attributs opérationnels — populations, risques, demandes, capacités, coûts, interventions, véhicules et production énergétique — sont générés, fictifs ou définis comme hypothèses. M1 utilise en plus un portefeuille synthétique de projets. Les résultats montrent le fonctionnement des modèles et ne constituent pas un plan opérationnel validé par les autorités.

## 1. Domaine et problématique

Une inondation peut ralentir ou couper des routes, isoler des zones, interrompre l’alimentation électrique et augmenter les délais d’intervention. Les décisions sont liées : les chemins calculés par M8 influencent les bases de M3 et les tournées de M5; le budget de M1 limite plusieurs modules; l’énergie de M6 conditionne la recharge organisée par M7.

La problématique est donc : **comment coordonner, sous des contraintes de budget, de capacité et de temps, les moyens de préparation et d’intervention d’une ville confrontée à une inondation?** Le projet y répond par huit modèles complémentaires, dont les sorties alimentent les modules aval.

## 2. Données et hypothèses communes

### 2.1 Données géographiques et périmètre régional

`data/base/nodes.csv` contient des zones locales, des agrégats administratifs « Gouvernorat … » et des sites candidats. Pour une étude régionale, `core/loader.py` exclut les agrégats, sélectionne au plus 40 zones prioritaires et jusqu’à 8 sites proches du centre choisi. Les 40 zones ne sont pas des gouvernorats. Le réseau de routes complet est conservé pour éviter de couper artificiellement les chemins aux limites d’un gouvernorat.

Les noms et coordonnées des lieux sont géographiques. En revanche, le rapport M8 indique que le réseau routier et ses caractéristiques sont générés; les populations, risques, demandes, capacités et coûts opérationnels sont également construits pour le projet, et ne sont pas des observations terrain validées. Les temps et distances calculés sur ce réseau sont des ordres de grandeur.

`data/mocks/` fournit une petite ville fictive utilisée pour les essais et plusieurs démonstrations. Des paramètres et entrées de modules y sont aussi fictifs. M6 utilise encore exclusivement ces données de démonstration; ses fichiers prévus pour des centrales, infrastructures critiques et périodes réelles ne sont pas intégrés.

Les scénarios S0 à S5 sont des situations hypothétiques définies par des changements de paramètres. Ils permettent de comparer les modèles, mais ne représentent pas des prévisions météorologiques ou des décisions officielles.

### 2.2 Portefeuille de M1

Le script `scripts/generate_m1_synthetic.py` génère 11 490 projets candidats : cinq catégories pour chacune des 2 298 zones locales retenues dans `nodes.csv`. Les identifiants, populations et niveaux de risque des zones sont repris du fichier de base; les coûts et scores sont calculés par des règles déterministes et des coefficients supposés. Le score `reduction_risque` est un indicateur synthétique d’impact relatif, pas une mesure observée de baisse de probabilité ou de dommages. Le budget total, les plafonds et les planchers sont eux aussi des hypothèses de démonstration.

La page Budget et le pipeline filtrent les projets sur les zones de l’extraction régionale courante. Les catégories du portefeuille sont `capteurs`, `bases`, `energie`, `recharge` et `protection`.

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
| `app/Home.py`, `app/pages/` | Accueil et pages Streamlit des modules, page de scénarios et tableau de bord. |
| `modules/m1_budget/` … `modules/m8_evacuation/` | Formulations, solveurs et algorithmes des modules. |
| `core/contracts.py` | Type `ModuleResult`, formats, colonnes, unités et validation des sorties. |
| `core/loader.py` | Lecture CSV/Excel/JSON, contrôle des colonnes et extraction régionale. |
| `core/pipeline.py` | Exécution ordonnée et préparation de certaines entrées partagées. |
| `core/scenarios.py` | Chargement, application et comparaison des scénarios. |
| `core/maps.py`, `core/ui.py` | Carte Folium réutilisable et composants communs Streamlit. |
| `data/base/` | Nœuds et réseau routier tunisien semi-synthétique. |
| `data/mocks/`, `data/synthetic/`, `data/scenarios/` | Ville de démonstration, portefeuille M1 et scénarios. |
| `tests/` | Tests des modèles, contrats, pages et pipeline. |
| `report/` | Présent rapport, chapitres détaillés de modules, schémas et captures. |

![Architecture en couches de l’application](images/architecture_couches.png)

*Figure — Organisation en couches de l’IHM, du cœur applicatif, des modèles et des données.*

### 3.2 Installation et exécution

Python 3.11 est l’environnement de référence. Le projet utilise Gurobi via `gurobipy`; les modèles nécessitent une licence compatible avec la taille de l’instance. Les autres dépendances sont listées dans `requirements.txt` (pandas, openpyxl, Streamlit, Plotly, Folium, streamlit-folium, NetworkX et pytest, entre autres).

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/check_gurobi.py
python -m pytest -q
python -m streamlit run app/Home.py
```

Depuis l’accueil, choisir le gouvernorat et un scénario, puis cliquer sur **Tout résoudre**. La chaîne peut aussi être lancée depuis le terminal :

```bash
python -m core.pipeline Tunis
```

Les commandes de test ci-dessus indiquent comment vérifier la livraison; elles n’impliquent pas que les tests ont été réexécutés pour cette version du rapport.

### 3.3 Contrat entre modules

Chaque modèle adopte la signature :

```python
solve(data: dict, upstream: dict, params: dict) -> ModuleResult
```

`data` regroupe les tables de la ville et du modèle ; `upstream` contient les sorties déjà produites ; `params` porte les paramètres du scénario ou les réglages. `ModuleResult`, défini dans `core/contracts.py`, décrit un dictionnaire avec `status`, `objective`, `tables`, `kpis` et `outputs`. `check_outputs()` vérifie que les sorties ont les colonnes et types contractuels.

Le pipeline expose les sorties amont sous forme groupée (`upstream["m3"]["bases"]`) et à plat (`upstream["bases"]`). Un module en erreur est signalé dans son résultat ; la chaîne tente de poursuivre afin de rendre visibles les statuts des autres modules.

### 3.4 Interconnexion et ordre d’exécution

![Schéma d’interconnexion des modules et de leurs sorties](images/architecture_interconnexion.png)

*Figure — Principaux échanges de données entre les modules.*

![Séquence d’exécution du pipeline](images/architecture_pipeline.png)

*Figure — Appel du pipeline, exécution successive des fonctions `solve` et retour des résultats vers l’interface.*

L’ordre du pipeline est **M1 → M8 → M2 → M3 → M4 → M6 → M5 → M7**. M1 fixe les enveloppes budgétaires; M8 calcule les temps de trajet et l’isolement; M2 transmet la couverture à M3/M4; M3 fournit bases et affectations; M4 ordonne les interventions; M6 calcule la puissance disponible; M5 fournit les besoins de tournée; M7 termine par la recharge.

## 4. Modèles mathématiques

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

Si aucun site ne couvre une zone, son indicateur est fixé à zéro. La version du code consultée maximise la population pondérée par le risque sous budget; les contraintes supplémentaires évoquées dans la fiche initiale (redondance, proximité entre capteurs et relais) ne figurent pas dans la formulation actuellement implémentée. Les sorties `capteurs` et `couverture` alimentent les cartes, M3 et M4.

### 4.3 M3 — Bases de secours et réseau radio (PLNE + PLM)

**Partie A — Localisation des bases :** ouvrir des bases au moindre coût pour que chaque zone soit atteinte en moins de `T_max` minutes et ravitaillée, avec contraintes de capacité et de redondance.

**Variables :** `y_j ∈ {0,1}` (ouverture), `x_ij ∈ {0,1}` (rattachement), `w_ij ≥ 0` (tonnes livrées), + écarts de non-couverture, de redondance et de pénurie.

**Partie B : réseau radio.** Les sommets sont les bases ouvertes et le centre de commandement. Pour une paire `a,b`, le coût est `c_ab = 1 300 d_ab + 5 000 I_ab` DT, où `d_ab` est la distance en km et `I_ab=1` si la liaison traverse une zone inondée (0 sinon). Kruskal trie les liaisons par coût et conserve celles qui relient deux composantes distinctes jusqu’à obtenir un arbre couvrant minimal de `|V|−1` arêtes. Les sorties M3 comprennent `bases`, `affectation` et `liaisons_radio`.

### 4.4 M4 — Ordonnancement des interventions (PLM)

M4 décide quelle équipe traite chaque intervention et dans quel ordre. Les équipes sont des machines parallèles et les interventions des tâches. Le module reçoit les temps et zones isolées de M8, la couverture et les heures de détection de M2, ainsi que les bases ouvertes par M3. Les équipes sont réparties à tour de rôle entre ces bases; les premières équipes configurées sont nautiques. Une équipe terrestre doit disposer d'un trajet routier. Une équipe nautique peut atteindre une zone isolée, avec un temps estimé à partir de la distance à vol d'oiseau et d'une vitesse paramétrée. Les interventions inaccessibles à toutes les équipes sont écartées et signalées dans `non_traitees`.

**Ensembles et paramètres.** `I` désigne les interventions et `K` les équipes. Pour chaque intervention `i`, `r_i` est l'heure de détection, `d_i` l'échéance, `w_i` la priorité, `p_i` la durée sur place et `τ_ik` le temps de trajet de l'équipe `k`. La durée totale affectée à l'intervention est `D_i = p_i + Σ_k τ_ik a_ik`.

**Variables.** `a_ik ∈ {0,1}` affecte l'intervention `i` à l'équipe `k`; `z_ij ∈ {0,1}` choisit l'ordre entre deux interventions `i<j` lorsqu'elles sont sur la même équipe; `S_i ≥ 0` est l'heure de début et `T_i ≥ 0` le retard.

**Objectif :**

```text
min Σ_i w_i T_i + ε Σ_i (S_i + D_i)       ε = 10⁻⁴
```

Le premier terme minimise les retards pondérés par la priorité. Le petit terme secondaire départage les plans de même retard pondéré en favorisant des horaires plus compacts; il n'est pas inclus dans le KPI de retard.

```text
Σ_k a_ik = 1                                      ∀i
a_ik = 0                                         si k ne peut pas atteindre i
S_i ≥ r_i;  T_i ≥ S_i + D_i − d_i                ∀i
S_j ≥ S_i + D_i − M(1−z_ij) − M(2−a_ik−a_jk)     ∀i<j,k
S_i ≥ S_j + D_j − M z_ij − M(2−a_ik−a_jk)       ∀i<j,k
a_ik,z_ij binaires; S_i,T_i ≥ 0
```

Les deux contraintes de précédence empêchent le chevauchement des interventions affectées à une même équipe; le grand `M` les désactive lorsque les tâches sont sur des équipes différentes. M4 résout aussi la relaxation linéaire afin de documenter l'écart avec la solution entière. Sur la ville fictive, la relaxation vaut 0 alors que l'optimum entier a un retard pondéré de 18,4 h pondérées : l'écart de 100 % révèle une borne faible, et non une résolution entière au nœud racine.

Le module peut lire `data/mocks/interventions.csv` pour la ville fictive. Si les zones du fichier ne correspondent pas aux données régionales, les interventions sont générées à partir des zones; les détections proviennent alors de M2 lorsqu'elles sont disponibles. Les sorties comprennent le planning, les interventions, les équipes et les éventuelles interventions non traitées. Sur l'instance fictive (8 interventions, 5 équipes dont 2 nautiques), 2 interventions sont en retard et la réponse moyenne est de 1,0 h. Sur Tunis (12 interventions), la limite de calcul de 10 s est atteinte : le planning obtenu est valide mais l'optimalité n'est pas prouvée. Ces paramètres et données restent des hypothèses de démonstration.

---

### 4.5 M5 — Tournées de ravitaillement (PLNE)

Pour le modèle à un véhicule : `D` dépôt, `P` points de livraison, `A` arcs praticables, `d_ij` distance du chemin correspondant, `q_i` demande, `Q` capacité. `x_ij ∈ {0,1}` indique l’utilisation de l’arc; `u_i` est le rang de visite.

```text
min Σ((i,j)∈A) d_ij x_ij
Σ_j x_ij = 1 et Σ_j x_ji = 1               ∀i∈{D}∪P
Σ(i∈P) q_i ≤ Q                              capacité (liste fixée)
u_i − u_j + |P| x_ij ≤ |P|−1                ∀i≠j∈P (MTZ)
x_ij ∈ {0,1}; u_i entiers bornés
```

Les contraintes de degré forment une tournée; MTZ élimine les cycles séparés du dépôt. La version flotte affecte également chaque lot à un camion de sa base, équilibre les entrées/sorties, limite la charge par capacité, et applique MTZ par véhicule. M5 minimise les kilomètres; la consommation estimée (distance × kWh/km) est transmise à M7.

### 4.6 M6 — Production d'énergie de crise (PL, multi-périodes)

**Objectif :** minimiser le coût de production + pénalités de délestage sur 12 périodes de 2 h.

**Variables :** `p_gt ≥ 0` (production de la source `g` à la période `t`), `e_lt ≥ 0` (délestage au site `l`), charge/décharge des batteries, stock des batteries.

**Contraintes :** capacités des sources, délestage limité à la demande, sites critiques jamais délestés, bilan production + batteries ≥ demande servie, budget carburant de M1.

**Résultats (M6 seul) :** S0 = 588 DT, 0 kWh délestés ; S2 (panne centrale) = 9 496 DT, 260 kWh délestés.

---

### 4.7 M7 — Bornes de recharge (PLM)

`S` sites, `V` véhicules, `T` périodes, `A(v)` sites accessibles au véhicule `v`. Paramètres : coût fixe `f_s`, coût d’une borne `c_b`, puissance `P_b`, nombre maximal `N_max`, puissance du poste `K_st`, besoin énergétique `b_v`, prix `π_t`, budget M1 `B_recharge`, durée d’une période `Δ`.

Variables : `y_s` binaire (site ouvert); `n_s` entière (bornes); `z_vs` binaire (site affecté); `w_vst` binaire (occupation); `e_vst,q_st ≥ 0` énergie; `nf_v,nr_v ≥ 0` écarts pénalisés.

```text
min Σ_s f_s y_s + c_bΣ_s n_s + Σ_(s,t)π_t q_st
    + coût_trajets + pénalités_accès + P_kwhΣ_v nf_v + P_vΣ_v nr_v
Σ_(s∈A(v)) z_vs + nr_v = 1                   ∀v
z_vs ≤ y_s;  w_vst ≤ z_vs
e_vst ≤ min(P_b,p_v) Δ w_vst
Σ_(s,t) e_vst + nf_v = b_v                    ∀v
Σ_v w_vst ≤ n_s;  q_st = Σ_v e_vst
q_st ≤ P_b Δ n_s;  q_st ≤ K_st Δ
n_s ≤ N_max y_s;  n_s ≥ y_s
Σ_s f_s y_s + c_bΣ_s n_s ≤ B_recharge
y_s = 0 si le site est inondé, isolé ou interdit
```

La contrainte `n_s ≤ N_max y_s` lie l’installation des bornes à l’ouverture du site. Les pénalités d’écart gardent le modèle informatif même si budget ou puissance ne suffisent pas; les sorties sont les stations et le plan de recharge.

### 4.8 M8 — Réseau inondé (graphes et PLNE de vérification)

Le réseau est un graphe orienté pondéré `G=(V,A)` : chaque arc est un tronçon de route, de poids temps `t_a`. En crue moyenne, le temps des routes inondées est multiplié par `f` (1,5 par défaut). Dans S1, les arcs inondés entre deux lieux dépassant le seuil de risque sont supprimés; les autres sont ralentis. Dijkstra calcule les plus courts chemins; BFS sur le graphe et son inverse détermine les zones qui ne peuvent ni être atteintes depuis le centre ni rejoindre celui-ci.

Pour vérifier Dijkstra sur certaines paires origine-destination, M8 résout un PLNE de plus court chemin. `x_a ∈ {0,1}` indique si l’arc est emprunté; `b_v` vaut 1 à l’origine, −1 à la destination, 0 ailleurs.

```text
min Σ_(a∈A) t_a x_a
Σ_(a sortant de v) x_a − Σ_(a entrant dans v) x_a = b_v   ∀v
x_a ∈ {0,1}
```

Le modèle de vérification est construit sur un sous-graphe autour du chemin de Dijkstra pour rester sous la limite de licence; ce sous-graphe conserve ce chemin et des alternatives. La matrice d’incidence du graphe permet à la relaxation linéaire de fournir ici une solution entière. M8 transmet les temps, chemins et zones isolées; la page calcule aussi le chemin le plus rapide de chaque zone vers un abri accessible.

## 5. Interface et captures d’écran

L’application utilise Streamlit. L’accueil choisit le gouvernorat et le scénario puis affiche un résumé de la chaîne. Les pages des modules présentent leurs paramètres, les résultats et, selon le module, des cartes Folium, graphiques, tableaux et exports. `core/maps.py` fournit une fonction de carte réutilisable; `core/ui.py` regroupe des éléments communs d’interface.

### Accueil et tableau de bord

![Accueil de l’application](images/ihm_home.png)

![Tableau de bord](images/ihm_dashboard.png)

### Pages des modules

![M1 — Budget](images/ihm_budget.png)

![M2 — Capteurs](images/ihm_capteurs.png)

![M3 — Bases](images/ihm_bases.png)

![M4 — Ordonnancement](images/ihm_ordonnancement.png)

![M5 — Tournées](images/ihm_tournees.png)

![M6 — Énergie](images/ihm_energie.png)

![M7 — Recharge](images/ihm_recharge.png)

![M8 — Évacuation](images/ihm_evacuation.png)

### Page de comparaison des scénarios

![Page de comparaison des scénarios](images/m4_scenarios.png)


### Carte M8 — scénario S0

![Carte de Tunis en S0](images/m8_carte_tunis_S0.png)

### Carte M8 — scénario S1

![Carte de Tunis en S1](images/m8_carte_tunis_S1.png)

## 6. Scénarios, résultats et analyse

Le moteur `core/scenarios.py` lit les scénarios S0 à S5, applique les paramètres ou facteurs, relance le pipeline, puis construit une comparaison des KPI par rapport à S0. Les résultats ci-dessous sont ceux déjà consignés dans les chapitres et le README du dépôt; ils n’ont pas été recalculés pour le présent rapport et doivent être revérifiés sur une exécution finale commune.

| Scénario | Variation | Résultats documentés / lecture |
|---|---|---|
| **S0 — Référence** | Crue moyenne; routes inondées ralenties ×1,5. | Base de comparaison. À Tunis, M8 rapporte 0 zone isolée et 14,7 min en moyenne vers l’abri. |
| **S1 — Crue centennale** | Routes inondées coupées si les deux extrémités sont de risque 10; les autres sont ralenties ×2; M4 augmente le nombre d’interventions de 60 %. | À Tunis, M8 rapporte 484 routes coupées, 12 zones isolées sur 40 et un temps moyen des trajets possibles de 27,6 min, contre 19,4 min en S0 (+42 %). Le temps moyen vers un abri passe de 14,7 à 19,3 min. Les rapports M3/M5 décrivent aussi les conséquences sur bases, vivres et tournées. |
| **S2 — Panne de la centrale principale** | Capacité de la source réseau de M6 mise à zéro; M7 utilise la puissance disponible qu’il reçoit ou son profil de repli. | Sur les mocks M6, la panne totale du groupe de secours dans un essai distinct conduit à 260 kWh de délestage, sans délestage critique. Les données régionales M6 n’étant pas intégrées, ce résultat n’est pas une mesure de la chaîne régionale S2. |
| **S3 — Budget réduit** | Budget total M1 multiplié par 0,8 (1 000 000 à 800 000 DT dans l’instance de référence). | Le README consigne sur Tunis un objectif M1 de 282 981 à 261 062, M3 de 3 à 1 base et M7 de 3 à 1 borne. Ces chiffres doivent être reproduits après stabilisation du dépôt. |
| **S4 — Carburant +30 %** | Hausse du coût kilométrique M7 et facteur de coût carburant prévu pour M6. | Le JSON précise que M6 ne lit pas encore le facteur de coût carburant; l’analyse de cette partie du scénario reste donc incomplète. |
| **S5 — Base de secours inondée** | S0050 interdit à M3/M7 et retiré des abris de M8. | Le chapitre M8 rapporte que le temps vers l’abri ne change pas à Tunis, car S0050 n’est l’abri le plus proche d’aucune zone; M3 rapporte une variation du choix/coût des bases et des vivres non livrés. |

Ces résultats suggèrent que la perturbation routière S1 affecte fortement l’accès et l’isolement; S3 contraint les choix budgétaires aval; S5 n’affecte un module que si le site supprimé y est effectivement utilisé. Les résultats associés à des jeux fictifs ou à des extractions régionales doivent être interprétés dans leur périmètre, et non extrapolés à une intervention réelle.

## 7. Limites et perspectives

- Les attributs opérationnels du jeu régional et plusieurs paramètres de modèles sont synthétiques; les coûts et bénéfices de M1 ne sont pas des estimations officielles.
- Les temps et distances reposent sur un réseau routier généré, et ne remplacent pas des données de circulation ou d’inondation observées.
- M6 reste alimenté par des données fictives et ses identifiants de postes ne sont pas encore cohérents avec les sites régionaux de M7. L’effet régional de certains scénarios énergétiques n’est donc pas établi.
- Le coût carburant de M6 prévu dans S4 n’est pas encore appliqué par le modèle.
- M2 réduit ses ensembles par priorité pour rester dans les limites de taille de Gurobi; les résultats portent sur les zones/sites retenus.
- La page `app/pages/9_Scenarios.py` est vide dans la version examinée. Le moteur de scénarios et les fonctions de comparaison existent, mais l’interface de synthèse reste à réaliser.
- Les résultats de scénarios proviennent de rapports et commits différents; il faut relancer S0–S5 avec les mêmes données, versions et gouvernorat, puis vérifier les statuts de tous les modules avant de figer l’analyse.
- Les données de capacité des véhicules, des interventions, des batteries, des demandes et des coûts doivent être remplacées ou validées avec des sources de terrain avant un usage opérationnel.

Les perspectives sont donc de finaliser l’interface de comparaison, raccorder les données énergétiques aux lieux régionaux, préciser les hypothèses et sources de données, puis refaire une campagne homogène de scénarios et d’exports.

Une extension possible serait un module dédié à la protection contre les inondations (par exemple le choix des zones où renforcer des digues ou installer des pompes). Ce module n’est pas un neuvième module requis dans le périmètre actuel : aujourd’hui, M1 finance une catégorie `protection`, mais aucun modèle aval ne choisit ni ne planifie ces équipements. Pour rendre cette décision opérationnelle, il faudrait définir des sites et types de protection réalisables, leurs coûts et capacités, ainsi qu’une estimation documentée de leur effet sur l’exposition ou les dommages; le résultat pourrait ensuite modifier les risques ou les zones/routes protégées transmis aux autres modules.

## Conclusion

Le projet met en place une chaîne de décision intégrée pour la gestion des urgences en cas d'inondation, articulée autour de **8 modules de recherche opérationnelle** reliés par un contrat de données commun et un pipeline d'exécution ordonné. Chaque module résout un problème d'optimisation adapté à sa décision : PL (M1, M6), PLNE (M2, M3, M5, M8), PLM (M4, M7), et théorie des graphes (M8, M3).

Les résultats montrent comment une crue, une panne ou une réduction budgétaire peut se répercuter sur les décisions. Leur portée reste celle d’une démonstration de recherche opérationnelle tant que les données et hypothèses opérationnelles ne sont pas validées. La comparaison finale des six scénarios devra être mise à jour après achèvement de la page dédiée et une exécution complète sur la version remise.
