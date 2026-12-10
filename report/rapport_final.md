# Smart City — Gestion des urgences en cas d’inondation

## Rapport de projet de recherche opérationnelle

**Année universitaire : 2026–2027**
**Groupe :** 7
**Date :** décembre 2026

## Présentation des membres du groupe

| Membre | Module / responsabilité | Photo d’identité |
|---|---|---|
| Yasmine Amouri | M1 — Budget |  |
| Arij Chebbi | M2 — Capteurs |  |
| Mohamed Amine Kallel | M3 — Bases et réseau radio |  |
| Tasnime Missaoui | M4 — Ordonnancement |  |
| Abdelaziz Mseddi | M5 — Tournées |  |
| Youssef Ben Khoud | M6 — Énergie |  |
| Alaa Fadhel | M7 — Recharge |  |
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

`data/mocks/` fournit une petite ville fictive utilisée pour les essais et plusieurs démonstrations. Des paramètres et entrées de modules y sont aussi fictifs. Le modèle de production de M6 lit encore ses sources d’énergie, capacités, sites critiques et demandes dans `data/mocks/m6_*.csv`. Dans la chaîne régionale, il utilise toutefois les sites et leur capacité de borne depuis `data/base/nodes.csv` pour répartir la puissance calculée entre les postes, proportionnellement à cette capacité. Cette répartition est une hypothèse simplificatrice, pas une représentation du réseau électrique réel. Les données de centrales, d’infrastructures critiques et de périodes réelles ne sont pas intégrées.

Les scénarios S0 à S5 sont des situations hypothétiques définies par des changements de paramètres. Ils permettent de comparer les modèles, mais ne représentent pas des prévisions météorologiques ou des décisions officielles.

### 2.2 Portefeuille de M1

Le script `scripts/generate_m1_synthetic.py` génère 11 490 projets candidats : cinq catégories pour chacune des 2 298 zones locales retenues dans `nodes.csv`. Les identifiants, populations et niveaux de risque des zones sont repris du fichier de base; les coûts et scores sont calculés par des règles déterministes et des coefficients supposés. Le score `reduction_risque` est un indicateur synthétique d’impact relatif, pas une mesure observée de baisse de probabilité ou de dommages. Le budget total, les plafonds et les planchers sont eux aussi des hypothèses de démonstration.

La page Budget et le pipeline filtrent les projets sur les zones de l’extraction régionale courante. Les catégories du portefeuille sont `capteurs`, `bases`, `energie`, `recharge` et `protection`.

### 2.3 Identifiants

Une ligne de lieu associe un identifiant de nœud du graphe (`N…`) à un identifiant de zone (`Z…`) ou de site (`S…`). Les routes et chemins M8 utilisent les nœuds; les couvertures et affectations utilisent les zones; les installations utilisent les sites. Le contrat partagé se trouve dans `core/contracts.py`. Les mocks conservent des identifiants courts (`N01`, `Z01`, `S01`).

## 3. Architecture de l’application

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

`data` regroupe les tables de la ville et du modèle; `upstream` contient les sorties déjà produites; `params` porte les paramètres du scénario ou les réglages. `ModuleResult`, défini dans `core/contracts.py`, décrit un dictionnaire avec `status`, `objective`, `tables`, `kpis` et `outputs`. `check_outputs()` vérifie que les sorties ont les colonnes et types contractuels.

Le pipeline expose les sorties amont sous forme groupée (`upstream["m3"]["bases"]`) et à plat (`upstream["bases"]`). Un module en erreur est signalé dans son résultat; la chaîne tente de poursuivre afin de rendre visibles les statuts des autres modules.

### 3.4 Interconnexion et ordre d’exécution

L’ordre du pipeline est **M1 → M8 → M2 → M3 → M4 → M6 → M5 → M7**. M1 fixe les enveloppes budgétaires; M8 calcule les temps de trajet et l’isolement; M2 transmet la couverture à M3/M4; M3 fournit bases et affectations; M4 ordonne les interventions; M6 calcule la puissance disponible; M5 fournit les besoins de tournée; M7 termine par la recharge.

![Schéma d’interconnexion des modules et de leurs sorties](images/architecture_interconnexion.png)

*Figure — Principaux échanges de données entre les modules.*

![Séquence d’exécution du pipeline](images/architecture_pipeline.png)

*Figure — Appel du pipeline, exécution successive des fonctions `solve` et retour des résultats vers l’interface.*

## 4. Modèles mathématiques

| Module | Décision / méthode | Classe |
|---|---|---|
| M1 | Répartir un budget entre projets | PL |
| M2 | Choisir des sites de capteurs pour maximiser la couverture | PLNE |
| M3 | Ouvrir et affecter des bases; relier les bases par arbre couvrant minimal (Kruskal) | PLM + algorithme de graphe |
| M4 | Affecter et ordonnancer les interventions | PLM |
| M5 | Construire des tournées de livraison pour un véhicule ou une flotte | PLNE |
| M6 | Produire et stocker l’énergie sur plusieurs périodes | PL |
| M7 | Ouvrir des stations, installer des bornes et planifier la recharge | PLM |
| M8 | Calculer les chemins et l’isolement par graphes; vérifier des chemins par PLNE | Graphes + PLNE |

M1 et M6 utilisent des variables continues; M2 et M5 des variables binaires ou entières; M3 et M4 combinent variables binaires et continues; M7 combine variables binaires, entières et continues. M8 emploie principalement des algorithmes de graphes et un PLNE de vérification.

### 4.1 M1 — Allocation du budget de préparation (PL)

**Ensembles et paramètres.** `J` projets candidats; `C` catégories; `Z` zones. Pour le projet `j`, `c_j` est son coût complet, `v_j` son score synthétique, `cat(j)` sa catégorie et `zone(j)` sa zone. `B` est le budget total; `L_c`, `U_c` sont les bornes budgétaires de la catégorie `c`; `P_z` est le plancher de la zone prioritaire `z`.

**Variable.** `x_j ∈ [0,1]` est la fraction du projet financée. Le montant alloué vaut `c_j x_j`.

**Objectif :**

```text
max Σ(j∈J) v_j x_j
```

**Contraintes :**

```text
Σ(j∈J) c_j x_j                         ≤ B       budget total
L_c ≤ Σ(j:cat(j)=c) c_j x_j ≤ U_c                 enveloppes par catégorie
Σ(j:zone(j)=z) c_j x_j                 ≥ P_z     plancher par zone prioritaire
0 ≤ x_j ≤ 1                                      fraction finançable
```

Comme les variables sont continues et toutes les expressions sont linéaires, M1 est un PL. Le code choisit le simplexe dual dans Gurobi (`Method = 1`). L’hypothèse `v_j x_j` suppose que le bénéfice estimé croît proportionnellement à la fraction financée; elle est adaptée à une allocation fractionnaire de démonstration, mais les projets réels pourraient être indivisibles.

Le seuil de risque par défaut est 9. Les budgets de `capteurs`, `bases`, `energie` et `recharge` sont transmis à M2, M3, M6 et M7. La catégorie `protection` reste dans le détail de l’allocation, mais n’a pas de budget aval dans le contrat actuel.

Le chapitre détaillé de M1, avec le calcul des données synthétiques et un exemple chiffré, est disponible dans [m1_budget.md](m1_budget.md).

### 4.2 M2 — Placement des capteurs (PLNE)

**Ensembles et paramètres.** `I` zones; `J` sites candidats; `N(i)` les sites à portée de détection de la zone `i`; `a_ij=1` si le site `j` couvre `i`; `w_i` le poids de la zone (par défaut population × risque); `c_j` le coût du capteur; `B_capteurs` le budget de M1; `P_max` une limite facultative de capteurs.

**Variables.** `x_j ∈ {0,1}` indique l’installation au site `j`; `y_i ∈ {0,1}` indique si la zone `i` est couverte.

**Objectif :** `max Σ(i∈I) w_i y_i`.

**Contraintes :**

```text
y_i ≤ Σ(j∈N(i)) x_j                 ∀i    couverture justifiée par un capteur
Σ(j∈J) c_j x_j ≤ B_capteurs                budget M1
Σ(j∈J) x_j ≤ P_max                         limite facultative
x_j, y_i ∈ {0,1}
```

Si aucun site ne couvre une zone, son indicateur est fixé à zéro. La version du code consultée maximise la population pondérée par le risque sous budget; les contraintes supplémentaires évoquées dans la fiche initiale (redondance, proximité entre capteurs et relais) ne figurent pas dans la formulation actuellement implémentée. Les sorties `capteurs` et `couverture` alimentent les cartes, M3 et M4.

La page M2 permet de choisir les données régionales par gouvernorat ou les mocks de test; le budget des capteurs est repris de M1 lorsqu’il est disponible. Sur le jeu de mocks (8 zones, 6 sites, budget de 100 000 DT), le rapport M2 documente une solution optimale de 4 capteurs, couvrant 7 zones et utilisant 96 000 DT. Ce résultat illustre le modèle sur un petit jeu fictif; il ne constitue pas un résultat régional. Les détails figurent dans [la synthèse M2](m2_capteurs_synthese.md).

### 4.3 M3 — Bases de secours et réseau radio (PLM + Kruskal)

**Partie A : localisation et ravitaillement.** `J` sites, `I` zones; `A(i)` sites accessibles; `N(i)` sites accessibles dans le délai `T_max` (si aucun site n’y satisfait, l’ensemble accessible sert de repli); `I_R` zones exigeant une deuxième base. `f_j` est le coût fixe d’ouverture, `t_ij` le temps, `q_i` la demande de vivres, `Cap_j` la capacité, `B_bases` le budget. Des pénalités élevées signalent une zone non desservie, un manque de redondance ou une pénurie.

Variables : `y_j ∈ {0,1}` ouverture; `x_ij ∈ {0,1}` base de rattachement; `w_ij ≥ 0` tonnes livrées; `nd_i ≥ 0` zone non desservie; `m_i ≥ 0` redondance manquante; `p_i ≥ 0` tonnes non livrées.

```text
min Σ_j f_j y_j + εΣ_(i,j) t_ij x_ij + ε_vΣ_(i,j) t_ij w_ij
    + P_ndΣ_i nd_i + P_redΣ_(i∈I_R) m_i + P_penΣ_i p_i

Σ(j∈N(i)) y_j + nd_i ≥ 1                         ∀i
Σ(j∈N(i)) y_j + m_i ≥ k_i                        ∀i∈I_R, k_i=min(2,|N(i)|)
Σ(j∈N(i)) x_ij + nd_i = 1                        ∀i
x_ij ≤ y_j                                       ∀i,j∈N(i)
Σ(j∈A(i)) w_ij + p_i = q_i                       ∀i
w_ij ≤ q_i y_j                                   ∀i,j∈A(i)
Σ_i w_ij ≤ Cap_j y_j                             ∀j
Σ_j f_j y_j ≤ B_bases
y_j = 0                                          pour site isolé ou interdit
y_j,x_ij binaires; w_ij,nd_i,m_i,p_i ≥ 0
```

Les pénalités rendent le modèle tolérant aux budgets insuffisants : au lieu d’échouer, il quantifie la couverture, la redondance ou les livraisons manquantes. Une zone possède une base de rattachement, mais ses vivres peuvent être partagés entre plusieurs bases.

**Partie B : réseau radio.** Les sommets sont les bases ouvertes et le centre de commandement. Une liaison forme une arête entre deux sommets; un arbre couvrant relie tous les sommets sans cycle, et l’arbre couvrant minimal est celui dont le coût total est le plus faible. Pour une paire `a,b`, le coût est `c_ab = 1 300 d_ab + 5 000 I_ab` DT, où `d_ab` est la distance en km et `I_ab=1` si la liaison traverse une zone inondée (0 sinon). Kruskal trie les liaisons par coût et conserve celles qui relient deux composantes distinctes jusqu’à obtenir un arbre couvrant minimal de `|V|−1` arêtes. Les sorties M3 comprennent `bases`, `affectation` et `liaisons_radio`.

### 4.4 M4 — Ordonnancement des interventions (PLM)

**Ensembles et paramètres.** `I` interventions; `K` équipes affectées aux bases de M3. `r_i` heure de détection, `d_i` échéance, `w_i` priorité, `p_i` durée sur place, `τ_ik` trajet de la base de l’équipe `k` vers l’intervention `i`. Seules les équipes compétentes peuvent prendre une intervention; une équipe nautique est requise pour une zone isolée.

**Variables.** `a_ik ∈ {0,1}` affectation de `i` à `k`; `z_ij ∈ {0,1}` ordre entre deux interventions sur une équipe commune; `S_i ≥ 0` début; `T_i ≥ 0` retard. La durée avec trajet est `D_i = p_i + Σ_k τ_ik a_ik`.

**Objectif :**

```text
min Σ_i w_i T_i + εΣ_i(S_i + D_i)
```

Le premier terme minimise les retards pondérés; le second, de poids très faible, départage les solutions en favorisant un planning compact.

```text
Σ_k a_ik = 1                                      ∀i
a_ik = 0                                         si k n’est pas compétente pour i
S_i ≥ r_i;  T_i ≥ S_i + D_i − d_i                ∀i
S_j ≥ S_i + D_i − M(1−z_ij) − M(2−a_ik−a_jk)     ∀i<j,k
S_i ≥ S_j + D_j − M z_ij − M(2−a_ik−a_jk)       ∀i<j,k
a_ik,z_ij binaires; S_i,T_i ≥ 0
```

Les contraintes avec grand `M` activent l’une ou l’autre précédence seulement lorsque deux interventions sont affectées à la même équipe. Les sorties donnent l’équipe, l’heure de début/fin et le retard.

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

**Mode flotte.** Pour une base `b`, `P_b` désigne les lots qui lui sont affectés; `K_b` les camions rattachés à cette base; `D_b` son nœud de dépôt. `q_i` est la quantité du lot `i`, `Q_k` la capacité du camion `k` et `A_k` les arcs orientés disponibles pour celui-ci. `x_kij ∈ {0,1}` indique si le camion `k` emprunte `(i,j)`; `u_ki` est le rang de visite du lot `i`.

```text
min Σ_k Σ_(i,j)∈A_k d_ij x_kij                    kilomètres totaux

Σ_(k∈K_b) Σ_(i:(i,j)∈A_k) x_kij = 1             ∀b, j∈P_b
Σ_j x_k,D_b,j = Σ_i x_k,i,D_b ≤ 1               ∀b, k∈K_b
Σ_i x_k,i,j = Σ_l x_k,j,l                       ∀b, k∈K_b, j∈P_b
Σ_(i∈P_b) q_i Σ_(j:(j,i)∈A_k) x_k,j,i ≤ Q_k    ∀b, k∈K_b
u_ki − u_kj + |P_b| x_kij ≤ |P_b|−1             ∀b,k, i≠j∈P_b
x_kij ∈ {0,1}; 1 ≤ u_ki ≤ |P_b|
```

Chaque lot est desservi une seule fois par un camion de sa base; chaque camion effectue au plus une tournée qui revient à son dépôt. La contrainte de capacité porte sur les lots visités. Les rangs MTZ empêchent les sous-tours entre livraisons. La consommation transmise à M7 vaut, pour chaque camion, `distance_k × kWh_par_km_k`.

### 4.6 M6 — Production d’énergie (PL multi-périodes)

`G` sources; `L` sites critiques; `T` périodes de deux heures. Paramètres : coûts `c_g`, capacités `Cap_gt`, demandes `D_lt`, pénalités de délestage `π_l`, durée `Δ=2h`, budget carburant `B_energie`, puissance de batterie `P_bat` et capacité de stockage `S_max`.

Variables continues : production `p_gt ≥ 0`; délestage `e_lt ≥ 0`; charge/décharge batterie `ch_t, dis_t ≥ 0`; stock `s_t ≥ 0`.

```text
min Σ_(g,t) Δ c_g p_gt + Σ_(l,t) Δ π_l e_lt
p_gt ≤ Cap_gt                                  ∀g,t
0 ≤ e_lt ≤ D_lt                                ∀l,t
e_lt = 0                                       ∀l,t prioritaires
Σ_g p_gt + dis_t − ch_t ≥ Σ_l(D_lt−e_lt)       ∀t
s_t = s_(t−1) + Δ(ch_t−dis_t)                 ∀t
0 ≤ ch_t,dis_t ≤ P_bat; 0 ≤ s_t ≤ S_max
Σ_(g carburant,t) Δ c_g p_gt ≤ B_energie
```

La fonction objectif minimise les coûts de production et les pénalités d’énergie non fournie. Les données actuelles de M6 sont fictives et internes au module; les données régionales prévues ne sont pas raccordées.

### 4.7 M7 — Bornes de recharge (PLM)

`S` sites, `V` véhicules, `T` périodes, `A(v)` sites accessibles au véhicule `v`, `T(v)` périodes où il peut recharger. Paramètres : coût fixe `f_s`, coût d’une borne `c_b`, puissance `P_b`, nombre maximal `N_max`, puissance du poste `K_st`, besoin énergétique `b_v`, puissance maximale acceptée `p_v`, prix `π_t`, budget M1 `B_recharge`, durée d’une période `Δ`, distance aller-retour `d_vs`, dépassement du temps d’accès maximal `r_vs`, coût kilométrique `c_km` et pénalités `P_acc`, `P_kwh`, `P_v`.

Variables : `y_s` binaire (site ouvert); `n_s` entière (bornes); `z_vs` binaire (site affecté); `w_vst` binaire (occupation); `e_vst,q_st ≥ 0` énergie; `nf_v ≥ 0` énergie non fournie et `nr_v ∈ [0,1]` véhicule sans station.

```text
min Σ_s f_s y_s + c_bΣ_s n_s + Σ_(s,t)π_t q_st
    + c_kmΣ_(v,s) d_vs z_vs + P_accΣ_(v,s) r_vs z_vs
    + P_kwhΣ_v nf_v + P_vΣ_v nr_v
Σ_(s∈A(v)) z_vs + nr_v = 1                   ∀v
z_vs ≤ y_s;  w_vst ≤ z_vs
e_vst ≤ min(P_b,p_v) Δ w_vst
Σ_(s∈A(v),t∈T(v)) e_vst + nf_v = b_v          ∀v
Σ_(v:s∈A(v),t∈T(v)) w_vst ≤ n_s;  q_st = Σ_(v:s∈A(v),t∈T(v)) e_vst
q_st ≤ P_b Δ n_s;  q_st ≤ K_st Δ
n_s ≤ N_max y_s;  n_s ≥ y_s
Σ_s f_s y_s + c_bΣ_s n_s ≤ B_recharge
y_s = 0 si le site est inondé, isolé ou interdit
```

Ici, `d_vs` est la distance aller-retour jusqu’à la station, `r_vs` le dépassement du temps d’accès maximal, et `P_acc`, `P_kwh`, `P_v` leurs pénalités respectives. La contrainte `n_s ≤ N_max y_s` lie l’installation des bornes à l’ouverture du site. Les pénalités d’écart gardent le modèle informatif même si budget ou puissance ne suffisent pas; les sorties sont les stations et le plan de recharge.

### 4.8 M8 — Réseau inondé (graphes et PLNE de vérification)

Le réseau est un graphe orienté pondéré `G=(V,A)` : chaque sommet représente un lieu et chaque arc un tronçon de route, de poids temps `t_a`. Un chemin est une suite d’arcs reliant une origine à une destination; son coût est la somme des temps de ses arcs. Deux sommets sont connexes s’il existe un chemin entre eux. En crue moyenne, le temps des routes inondées est multiplié par `f` (1,5 par défaut). Dans S1, les arcs inondés entre deux lieux dépassant le seuil de risque sont supprimés; les autres sont ralentis. Dijkstra calcule les plus courts chemins; BFS sur le graphe et son inverse détermine les zones qui ne peuvent ni être atteintes depuis le centre ni rejoindre celui-ci.

![Exemple de graphe pondéré utilisé pour illustrer Dijkstra](images/m8_exemple_dijkstra.png)

*Figure — Petit réseau routier avec poids, une liaison inondée et un arc à sens unique.*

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

![Accueil après le lancement du scénario S3 à Tunis](images/ihm_home_s3.png)

*Figure — Résumé de la chaîne après le lancement de S3; les statuts et indicateurs des modules apparaissent dans le tableau.*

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

Cette page relance la chaîne complète pour S0 à S5 et présente les résultats dans un tableau comparatif, avec S0 comme référence, les écarts par scénario et des graphiques pour lire les variations. Elle permet d’examiner les effets d’une crue centennale, d’une panne de la centrale, d’une réduction de budget, d’une hausse du carburant et de l’indisponibilité d’une base. Les KPI à comparer sont le budget et le coût total, la population couverte par M2, les temps de réponse moyen et maximal, le retard total pondéré et le nombre d’interventions en retard, la distance des tournées, l’énergie délestée (dont la part critique), l’accès aux abris, le nombre de bornes installées et l’écart entre relaxation linéaire et solution entière. Les statuts des modules permettent de repérer les calculs en erreur ou les indicateurs indisponibles.

La comparaison doit être interprétée avec les limites des données et des modèles décrites ci-dessous : certaines entrées restent fictives, et les KPI disponibles varient selon les modules.

*Capture de la page de comparaison à insérer.*



### Carte M8 — scénario S0

![Carte de Tunis en S0](images/m8_carte_tunis_S0.png)

### Carte M8 — scénario S1

![Carte de Tunis en S1](images/m8_carte_tunis_S1.png)

## 6. Scénarios, résultats et analyse

Le moteur `core/scenarios.py` lit les scénarios S0 à S5, applique les paramètres ou facteurs, relance le pipeline, puis construit une comparaison des KPI par rapport à S0. La synthèse ci-dessous s’appuie sur les résultats documentés dans [le rapport d’architecture](architecture.md) et sur les analyses détaillées des rapports [M1](m1_budget.md), [M3](m3_bases.md), [M5](m5_tournees.md), [M6](m6_energie.md) et [M8](m8_evacuation.md).

| Scénario | Variation | Résultats documentés / lecture |
|---|---|---|
| **S0 — Référence** | Crue moyenne; routes inondées ralenties ×1,5. | Base de comparaison. À Tunis, M8 rapporte 0 zone isolée et 14,7 min en moyenne vers l’abri. |
| **S1 — Crue centennale** | Routes inondées coupées si les deux extrémités sont de risque 10; les autres sont ralenties ×2; M4 augmente le nombre d’interventions de 60 %. | À Tunis, M8 rapporte 484 routes coupées, 12 zones isolées sur 40 et un temps moyen des trajets possibles de 27,6 min, contre 19,4 min en S0 (+42 %). Le temps moyen vers un abri passe de 14,7 à 19,3 min. Les rapports M3/M5 décrivent aussi les conséquences sur bases, vivres et tournées. |
| **S2 — Panne de la centrale principale** | Capacité de la source réseau de M6 mise à zéro; M7 utilise la puissance disponible qu’il reçoit ou son profil de repli. | M6 rapporte 260 kWh de délestage, sans délestage critique, avec ses données de production synthétiques. Ce chiffre décrit le comportement du modèle dans la chaîne, pas une mesure d’un réseau électrique régional réel. |
| **S3 — Budget réduit** | Budget total M1 multiplié par 0,8 (1 000 000 à 800 000 DT dans l’instance de référence). | Le README consigne sur Tunis un objectif M1 de 282 981 à 261 062, M3 de 3 à 1 base et M7 de 3 à 1 borne. |
| **S4 — Carburant +30 %** | Hausse du coût kilométrique M7 et du coût du carburant pour les sources M6 qui en consomment. | Le modèle M6 applique le facteur de coût du carburant; son rapport consigne, sur son instance synthétique, un coût passant de 588 à 634,80 DT sans délestage. |
| **S5 — Base de secours inondée** | S0050 interdit à M3/M7 et retiré des abris de M8. | Le chapitre M8 rapporte que le temps vers l’abri ne change pas à Tunis, car S0050 n’est l’abri le plus proche d’aucune zone; M3 rapporte une variation du choix/coût des bases et des vivres non livrés. |

Ces résultats suggèrent que la perturbation routière S1 affecte fortement l’accès et l’isolement; S3 contraint les choix budgétaires aval; S5 n’affecte un module que si le site supprimé y est effectivement utilisé. Les résultats associés à des jeux fictifs ou à des extractions régionales doivent être interprétés dans leur périmètre, et non extrapolés à une intervention réelle.

## 7. Limites et perspectives

- Les attributs opérationnels du jeu régional et plusieurs paramètres de modèles sont synthétiques; les coûts et bénéfices de M1 ne sont pas des estimations officielles.
- Les temps et distances reposent sur un réseau routier généré, et ne remplacent pas des données de circulation ou d’inondation observées.
- M6 reste alimenté par des données fictives et ses identifiants de postes ne sont pas encore cohérents avec les sites régionaux de M7. L’effet régional de certains scénarios énergétiques n’est donc pas établi.
- M2 limite par défaut son modèle à 450 zones et 450 sites, retenus par ordre de population × risque, pour contenir sa taille sous Gurobi; les résultats régionaux portent donc sur ces sous-ensembles prioritaires.
- Les données de capacité des véhicules, des interventions, des batteries, des demandes et des coûts doivent être remplacées ou validées avec des sources de terrain avant un usage opérationnel.

Les perspectives sont de raccorder les données énergétiques aux lieux régionaux, préciser les hypothèses et sources de données, puis refaire une campagne homogène de scénarios et d’exports.

Une extension possible serait un module dédié à la protection contre les inondations (par exemple le choix des zones où renforcer des digues ou installer des pompes). Ce module n’est pas un neuvième module requis dans le périmètre actuel : aujourd’hui, M1 finance une catégorie `protection`, mais aucun modèle aval ne choisit ni ne planifie ces équipements. Pour rendre cette décision opérationnelle, il faudrait définir des sites et types de protection réalisables, leurs coûts et capacités, ainsi qu’une estimation documentée de leur effet sur l’exposition ou les dommages; le résultat pourrait ensuite modifier les risques ou les zones/routes protégées transmis aux autres modules.

## Conclusion

Le projet met en place une chaîne de décision intégrée autour d’une inondation. Les modèles couvrent des décisions de programmation linéaire, linéaire en nombres entiers, mixte, ainsi que des algorithmes de graphes. Le contrat commun et le pipeline rendent explicites les échanges entre modules; l’interface Streamlit permet de lancer et d’examiner les calculs.

Les résultats montrent comment une crue, une panne ou une réduction budgétaire peut se répercuter sur les décisions. Leur portée reste celle d’une démonstration de recherche opérationnelle tant que les données et hypothèses opérationnelles ne sont pas validées.
