# Smart City — Gestion des urgences

Application Streamlit pour préparer une ville aux inondations et coordonner les secours.
Les modèles d’optimisation utilisent Python et Gurobi.

## Installation et lancement

Le projet utilise Python 3.11 comme environnement de référence. Depuis un terminal
Linux ou macOS, clonez le dépôt et lancez les commandes suivantes.

```bash
git clone https://github.com/Yasmine-Amouri/smart-city-urgences.git
cd smart-city-urgences
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/check_gurobi.py
python -m pytest -q
python -m streamlit run app/Home.py
```

Sous Windows, créez l’environnement avec `py -3.11 -m venv .venv`, puis
utilisez `.\.venv\Scripts\python.exe` pour les commandes Python du bloc.

### Démonstration M5

Sur l’accueil Streamlit, ouvrez **M5 · Tournées de ravitaillement**.
Dans **Jeu de données**, gardez **Données de démonstration**.

- **Un véhicule** est le mode par défaut. Le cas fictif livre **29,0 t** depuis S02
  sur **58,5 km** et consomme **70,2 kWh**.
- Dans la barre latérale, choisissez **Flotte**, puis cliquez sur
  **Calculer les tournées de la flotte**. Lors de l’essai de référence sur la ville
  fictive, **5 camions** livrent **81,0 t** sur **92,8 km** et consomment
  **112,7 kWh** au total. Utilisez **Véhicule à afficher** pour voir son trajet,
  l’ordre de ses arrêts et les tonnes livrées.

Le mode flotte utilise les quantités calculées par M3 et les chemins de M8.
Une autre répartition optimale des quantités par M3 peut modifier les tournées.
Le [rapport M5](report/m5_tournees.md#intégration) décrit le scénario et sa
reproduction depuis Python.

### Importer un jeu de données M5

Dans **Jeu de données**, choisissez **Fichiers importés** et fournissez tous les
fichiers du mode choisi dans les [formats indiqués ci-dessous](#format-des-fichiers).
Les fichiers d’un même calcul doivent utiliser les mêmes identifiants de nœud,
de zone et de site.

| Mode | Fichiers à importer | Calcul |
| --- | --- | --- |
| **Un véhicule** | `nodes`, `roads`, `m3_bases` | Choisissez une base ouverte, les points à livrer, la capacité utile et la consommation du camion, puis cliquez sur **Calculer la tournée**. |
| **Flotte** | `nodes`, `roads`, `m3_bases`, `m5_flotte`, `approvisionnement` | Cliquez sur **Calculer les tournées de la flotte**. M5 utilise les bases ouvertes et les lots importés, puis calcule les tournées et leur consommation. |

Pour préparer `approvisionnement`, exportez la table `approvisionnement_exact`
des résultats M3 afin de conserver les quantités sans arrondi. Depuis Python,
si `resultats` contient le résultat de `run_pipeline`, utilisez
`resultats["m3"]["tables"]["approvisionnement_exact"].to_csv("approvisionnement.csv", index=False)`.
Dans les deux modes d’import, les chemins sont recalculés à partir de `roads`
en excluant les tronçons inondés et en respectant le sens de circulation.
Le graphique indique les distances par étape ou par camion. La page permet
d’exporter les arrêts et, en mode flotte, le bilan par camion en CSV.

Pour vérifier les deux modèles de tournées et leur intégration au pipeline,
lancez les tests suivants depuis la racine du dépôt.

```bash
python -m pytest -q tests/test_m5_model.py tests/test_m5_flotte.py tests/test_page_m5.py tests/test_pipeline.py
```

L’accueil propose aussi **Tout résoudre** : choisissez un gouvernorat et un scénario
(S0 à S5), et toute la chaîne M1 → M8 → M2 → M3 → M4 → M6 → M5 → M7 s’exécute. Ouvrez
ensuite **M7 · Bornes de recharge** : sur la ville fictive, la page ouvre 3 stations et
4 bornes pour **112 000 DT** et recharge 100 % des **670,2 kWh** demandés.
Pour exécuter uniquement les tests de M7, lancez `python -m pytest -q tests/test_m7_model.py`.

La page **M1 — Budget** est accessible dans le menu latéral sous **Budget**.

## Vérification Gurobi

`python scripts/check_gurobi.py` vérifie que Gurobi résout un petit programme
linéaire, puis essaie un modèle de **2 001 variables continues**. Le mode par
défaut accepte la licence limitée fournie avec `gurobipy` si le petit modèle
fonctionne. Pour vérifier une machine qui doit exécuter des modèles plus grands,
utilisez le mode strict avant la démonstration.

```bash
python scripts/check_gurobi.py --require-large
```

| Code de sortie | Résultat |
| --- | --- |
| `0` | Le niveau demandé est utilisable. Le mode par défaut peut réussir avec une licence limitée. |
| `1` | L’import de `gurobipy`, le démarrage de Gurobi ou une résolution de contrôle a échoué. |
| `2` | Gurobi a refusé le modèle de 2 001 variables pour cause de taille en mode `--require-large`. |

La licence académique est gratuite pour les étudiants admissibles. Suivez le
guide Gurobi pour l’obtenir et la configurer, puis relancez le contrôle. Les
licences Named-User et WLS ont des modalités de connexion différentes.
[Licence académique Gurobi](https://support.gurobi.com/hc/en-us/articles/360040541251-How-do-I-obtain-a-free-academic-license)
· [Limites de taille Gurobi](https://support.gurobi.com/hc/en-us/articles/360051597492-How-do-I-resolve-a-Model-too-large-for-size-limited-Gurobi-license-error)

## Données et résultats

| Emplacement | Contenu |
| --- | --- |
| [`data/mocks/`](data/mocks/) | CSV et JSON de la ville fictive, utilisés par les tests et la page M5. Les nœuds donnent les identifiants et coordonnées. Les routes donnent les distances en km, les temps en minutes et les indicateurs de sens et d’inondation. |
| [`data/base/`](data/base/) | CSV du réseau tunisien. Le chargeur peut sélectionner un gouvernorat avec jusqu’à 40 zones et 8 sites candidats. |
| [`data/synthetic/`](data/synthetic/) | Portefeuille M1 synthétique couvrant les zones réelles de `data/base/nodes.csv` ; coûts, scores d’impact et budgets sont des hypothèses de démonstration. |
| [`core/contracts.py`](core/contracts.py) | Colonnes et unités des tables échangées entre modules. |
| [`core/maps.py`](core/maps.py) | Fonction partagée `create_map()` pour afficher les zones, sites et résultats géographiques des modules dans une carte Folium. |
| [`report/`](report/) | Formulations, hypothèses et résultats par module. |
| [`core/ui.py`](core/ui.py) | Mise en page commune des pages Streamlit : en-tête, KPI, import de fichier, export, navigation. |

## Format des fichiers

Pour l’import M5, fournissez un fichier par table. Utilisez un CSV UTF-8 séparé
par des virgules, avec un point pour les décimales, ou un classeur `.xlsx` dont
la première feuille contient la table. Gardez les en-têtes de colonnes sur la
première ligne. Les fichiers de référence sont dans [`data/base/`](data/base/)
et [`data/mocks/`](data/mocks/). Pour `nodes` et `roads`, les colonnes en gras
sont celles demandées par la page M5.

| Table | Colonnes de référence | Unités et règles |
| --- | --- | --- |
| `nodes` | **`node`**, **`nom`**, **`type`**, **`zone`**, **`site`**, **`lat`**, **`lon`**, `population`, `risque`, **`demande_vivres_t`**, `capacite_base`, `cout_fixe_base`, `capacite_borne_kw`, `cout_fixe_borne`, `duree_intervention_h` | Un `node` distinct par lieu. `type=zone` identifie un point à livrer par `zone` et `type=site` un site par `site`. Coordonnées en degrés décimaux, demande en tonnes, capacité de stockage en kg, coûts en DT, puissance en kW et durée en heures. |
| `roads` | **`origine`**, **`destination`**, **`distance_km`**, **`temps_min`**, **`inondee`**, **`bidirectionnel`**, `cout_radio_dt` | Les deux extrémités doivent figurer dans `nodes`. Longueur en km, temps en minutes, valeurs positives ou nulles, et coût radio de référence en DT. `inondee` et `bidirectionnel` valent `0` ou `1`. Pour un sens unique, le tronçon va de `origine` à `destination`. |
| `m3_bases` | `base` | Une ligne par base ouverte. `base` est un identifiant `site` de `nodes`. |
| `m5_flotte` | `vehicule`, `base`, `capacite_t`, `kwh_par_km` | Un identifiant distinct et une base ouverte par camion. Charge utile en tonnes et consommation en kWh/km, toutes deux positives ou nulles. |
| `approvisionnement` | `zone`, `base`, `tonnes` | Une quantité en tonnes positive ou nulle par paire zone–base. Deux bases peuvent livrer la même zone avec chacune leur propre lot. |
| `projets` (M1) | `projet`, `categorie`, `zone`, `cout_dt`, `reduction_risque` | Un identifiant distinct par projet, une zone du jeu `nodes`, un coût en DT et un score de réduction du risque. Les catégories sont `capteurs`, `bases`, `energie`, `recharge` et `protection`. Voir les [fichiers de M1](#fichiers-m1). |

Dans la chaîne, M8 fournit à M5 la distance en km du chemin le plus rapide
pour chaque paire orientée accessible. Une paire absente indique qu’aucun
trajet n’est disponible. M5 transmet `tournees(vehicule, base, ordre, point)` à
la carte et `conso(vehicule, base, distance_km, kwh)` à M7. Le chargeur et le
contrat partagé décrivent les formats et unités utilisés dans le code.
[Chargeur](core/loader.py) · [Contrat d’échange](core/contracts.py)

# M1 — Allocation du budget de préparation

## Objectif

M1 répartit le budget de préparation entre des projets liés au scénario central du
projet : une inondation majeure. Il choisit une fraction de financement pour chaque
projet afin de maximiser la réduction estimée du risque d'inondation, tout en respectant
le budget disponible, les bornes par catégorie et les montants minimums destinés aux
zones à risque élevé.

La page et le pipeline M1 utilisent un **portefeuille synthétique** couvrant les zones
locales de `data/base/nodes.csv`. Les identifiants, noms, populations et risques des zones
viennent de ce fichier ; les projets, coûts, scores d'impact et paramètres budgétaires
sont des hypothèses reproductibles, pas des montants officiels. Le petit portefeuille
`data/mocks/` reste réservé aux tests.

## Fichiers M1

| Fichier | Rôle |
|---|---|
| `modules/m1_budget/model.py` | Formule et résout le programme linéaire avec Gurobi. |
| `modules/m1_budget/__init__.py` | Fichier d'initialisation du paquet M1 ; il est actuellement vide. |
| `app/pages/1_Budget.py` | Page Streamlit M1 : choix du gouvernorat, sélection des 40 zones prioritaires, budget, résolution et résultats. Elle utilise le portefeuille synthétique décrit ci-dessous. |
| `core/maps.py` | Fournit `create_map()` aux pages qui affichent des résultats géographiques, notamment les pages Capteurs et Bases. La page Budget ne l'utilise pas : elle présente l'allocation sous forme de KPI, tableaux et graphiques. |
| `core/contracts.py` | Définit et vérifie le format des sorties M1 attendues par les autres modules. |
| `data/synthetic/m1_projets.csv` | Entrée régionale générée : cinq projets synthétiques par zone réelle, un par catégorie M1. |
| `data/synthetic/m1_budget.json` | Hypothèses de démonstration : budget total, bornes par catégorie et seuil/plancher des zones prioritaires. |
| `scripts/generate_m1_synthetic.py` | Génère de façon déterministe le portefeuille à partir des zones de `data/base/nodes.csv` ; commande : `python scripts/generate_m1_synthetic.py`. |
| `data/mocks/m1_projets.csv`, `data/mocks/m1_budget.json` | Petit cas fictif conservé pour les tests du solveur. |
| `data/mocks/m1_allocation.csv` | Mock de sortie : fraction financée et montant alloué à chaque projet. |
| `data/mocks/m1_budgets.json` | Mock de sortie : budgets transmis aux modules aval. |
| `tests/test_m1_model.py` | Teste le solveur M1 sur les fichiers d'entrée et les contraintes du modèle. |
| `tests/test_mock_m1.py` | Vérifie que les mocks de sortie respectent le contrat et que les totaux de catégorie correspondent aux budgets. |

`m1_projets.csv` est une entrée du solveur. `m1_allocation.csv` est un exemple de
résultat. Le solveur calcule lui-même les fractions et montants à partir des entrées ; il
ne lit pas le CSV de sortie mock.

Le portefeuille synthétique contient actuellement 11 490 lignes : cinq catégories
pour chacune des 2 298 zones locales. La page M1 et le pipeline filtrent ces projets sur
les mêmes zones que `load_directory(..., gouvernorat=...)` (jusqu'à 40 zones par exécution).
Les coûts sont déterministes et dépendent de la catégorie, de la population et du risque.
Le score est un point d'impact synthétique proportionnel à `population × risque` et à un
coefficient propre à la catégorie ; il ne représente pas un pourcentage mesuré de réduction.
Les planchers de 5 000 DT s'appliquent aux zones sélectionnées de risque 9 ou 10.

## Données de démonstration

Le mock contient dix projets, deux dans chacune des cinq catégories : `capteurs`,
`bases`, `energie`, `recharge` et `protection`. Chaque projet appartient à **une seule
catégorie et une seule zone**. P01 à P08 utilisent Z01 à Z08 ; P09 et P10 réutilisent
Z01 et Z02. Le contrat cite les zones Z01 à Z20, mais le mock n'a pas besoin de couvrir
les vingt zones.

Dans `m1_projets.csv` :

- `projet` identifie le projet (P01, P02, …) ;
- `categorie` indique son enveloppe budgétaire ;
- `zone` indique où il est réalisé ;
- `cout_dt` est le coût du financement complet, en dinars tunisiens ;
- `reduction_risque` est le score de réduction du risque si le projet est financé à 100 %.

Les coûts et scores actuels sont fictifs. Le score est interprété comme une réduction
du risque lié aux inondations, mais il n'a pas encore d'unité ni de méthode de calcul
validée. Les données finales devront être comparées aux données communes de la ville
et aux coûts retenus par l'équipe.

Le budget total mock est de 1 000 000 DT. Il est réparti comme suit :

| Catégorie | Montant du mock | Budget transmis ? |
|---|---:|---|
| capteurs | 100 000 DT | Oui : `B_capteurs` vers M2 |
| bases | 300 000 DT | Oui : `B_bases` vers M3 |
| energie | 200 000 DT | Oui : `B_energie` vers M6 |
| recharge | 150 000 DT | Oui : `B_recharge` vers M7 |
| protection | 250 000 DT | Non, conservé dans le détail `allocation` |
| **Total de l'allocation** | **1 000 000 DT** | Les quatre enveloppes transmises totalisent 750 000 DT |

`protection` reste dans l'allocation car le périmètre M1 du plan cite notamment les
digues et les pompes. Le contrat actuel ne prévoit pas de `B_protection` pour un module
aval. Les montants ci-dessus sont des valeurs provisoires, pas des exigences du PDF.

## Formulation mathématique

Soit `J` l'ensemble des projets, `w_j` le coût complet du projet `j`, `v_j` son
score de réduction du risque, `c(j)` sa catégorie et `z(j)` sa zone.

La variable de décision est :

```text
x_j = fraction du projet j financée
0 <= x_j <= 1
```

Ainsi, le montant alloué au projet `j` est `w_j * x_j`. Par exemple, si P01 coûte
60 000 DT et `x_P01 = 1`, son allocation vaut 60 000 DT ; si `x_P01 = 0.5`, elle
vaut 30 000 DT. Chaque projet a sa propre variable : deux projets d'une même catégorie
ne sont pas obligés d'avoir la même fraction.

### Objectif

```text
Maximiser : somme pour j dans J de (v_j * x_j)
```

Le modèle maximise le score total de réduction du risque estimée.

### Contraintes

Budget total :

```text
Somme pour j dans J de (w_j * x_j) <= B_total
```

Bornes pour chaque catégorie `c` :

```text
B_c_min <= somme des (w_j * x_j) pour les projets j de catégorie c <= B_c_max
```

Le montant de catégorie est donc la somme des montants des projets qui lui appartiennent.
Dans le JSON mock actuel, le maximum de chaque catégorie est son enveloppe de référence
et son minimum vaut la moitié de cette enveloppe. Les minima totalisent 500 000 DT ; les
maxima totalisent 1 000 000 DT. Cette hypothèse provisoire permet de réduire le budget
total à 800 000 DT sans rendre les contraintes incompatibles et laisse le solveur choisir
quelles catégories réduire davantage. Les pourcentages doivent être validés avec l'équipe
et remplacés par des données métier quand elles seront disponibles.

Plancher pour chaque zone déclarée à risque élevé :

```text
Somme des (w_j * x_j) pour les projets j situés dans la zone z >= P_z
```

Le plancher `P_z` est le montant minimum que les projets de la zone `z` doivent
recevoir ensemble. Il sert à éviter qu'une zone prioritaire ne reçoive aucun financement.
Z01 et Z02 sont les zones prioritaires du mock ; cette classification reste provisoire
et devra provenir des données de risque de la ville.

## Résolution par Gurobi et simplexe

Les variables `x_j` sont continues et l'objectif comme les contraintes sont linéaires :
M1 est un programme linéaire. Le code contient :

```python
modele.Params.Method = 1
modele.optimize()
```

Dans Gurobi, `Method = 1` sélectionne le simplexe dual. L'appel à `optimize()` résout
le modèle ; le code vérifie ensuite que le statut est `GRB.OPTIMAL`. Gurobi accepte
directement les bornes `0 <= x_j <= 1`, les contraintes de budget et les
inégalités. Il n'est donc pas nécessaire de réécrire manuellement toutes les contraintes
en forme standard du simplexe dans le code.

Le plan prévoit aussi, pour le rapport, une petite instance à deux variables à résoudre
graphiquement, avec un tableau du simplexe à la main, puis avec Gurobi et le solveur
d'Excel. Cette démonstration pédagogique est distincte du solveur complet décrit ici et
reste à réaliser.

## Interface d'appel et sorties

La fonction du module est appelée sous la forme :

```python
solve(data: dict, upstream: dict, params: dict)
```

- `data["projets"]` contient le DataFrame de projets ;
- `upstream` n'est pas utilisé : M1 est le premier module de la chaîne ;
- `params` contient `B_total`, `minimums_categorie`, `maximums_categorie`,
  `zones_risque_eleve` et `plancher_zone_dt`.

La fonction renvoie un dictionnaire avec les champs prévus pour le résultat commun :

- `status` : statut de résolution ;
- `objective` : valeur de l'objectif ;
- `tables` : tableaux à présenter ou exporter ;
- `kpis` : réduction de risque, budget utilisé et budget restant ;
- `outputs` : sorties contractuelles M1 destinées aux modules aval.

Le dépôt ne définit pas encore de classe Python `ModuleResult`. Le retour de M1 est
actuellement un dictionnaire qui suit la forme attendue. **Lors de l'intégration, il
faudra vérifier avec le responsable du contrat d'interface si une classe commune est
ajoutée et adapter le retour de M1 si nécessaire.**

Dans `outputs`, `budgets` ne contient que `B_capteurs`, `B_bases`, `B_energie` et
`B_recharge`, conformément à `core/contracts.py`. `allocation` contient les montants
projet par projet, y compris la catégorie `protection`. `check_outputs("m1", outputs)`
vérifie ces formats avant le retour de la fonction.

## Tests

Le test du solveur est :

```bash
python -m pytest tests/test_m1_model.py
```

`test_m1_model.py` charge les données d'entrée et appelle `solve()`. Il vérifie le statut
optimal, la structure des sorties, `0 <= x_j <= 1`, le budget total, les bornes de
chaque catégorie, les planchers de zones et la correspondance entre les allocations et
les quatre budgets transmis aux autres modules. Un deuxième cas passe le budget à
800 000 DT et vérifie que le modèle reste faisable. Il vérifie la cohérence du résultat
pour les mocks, pas la validité réelle des hypothèses ni des scores inventés.

Le test des mocks de sortie est :

```bash
python -m pytest tests/test_mock_m1.py
```

`test_mock_m1.py` contrôle le contrat des fichiers `m1_budgets.json` et
`m1_allocation.csv`, vérifie que chaque enveloppe est égale au total de sa catégorie et
que les fractions restent entre 0 et 1. Il vérifie le mock de sortie sans lancer Gurobi.

La page `app/pages/1_Budget.py` offre un curseur de 800 000 à 1 000 000 DT, lance le
solveur au clic, puis affiche les KPI, les budgets transmis et l'allocation. Elle montre
également les montants par projet et un graphique empilé par catégorie et par zone.

## Scénarios S0 et S3

Le scénario central du projet est une inondation majeure. M1 contribue à la préparation
de la ville face à cette inondation.

- **S0 — Référence :** les données mock actuelles peuvent servir de cas de base quand
  `solve()` est appelé sans modification des paramètres. `data/scenarios/S0.json` est
  actuellement vide (`{}`). Le modèle M1 ne charge pas lui-même ce fichier : il n'y a pas
  encore de moteur qui applique les scénarios.
- **S3 — Budget réduit de 20 % :** le PDF décrit le budget réduit par division par 1,25,
soit `B_total / 1.25 = 0.8 * B_total`. Pour le mock de 1 000 000 DT, cela donne
  800 000 DT. La page permet maintenant de sélectionner ce montant et le test confirme
  que le modèle reste faisable avec les bornes actuelles. Cependant, `S3.json` est encore
  vide et le moteur de scénarios ne transmet pas encore automatiquement cette valeur :
  le scénario S3 complet reste à raccorder.

## Points à valider avant les données finales

1. Comparer les coûts et les projets mock aux données communes et aux hypothèses de
   l'équipe ; confirmer les noms/formats de fichiers avec la personne responsable des
   mocks.
2. Remplacer les scores fictifs de `reduction_risque` par des estimations documentées
   de réduction du risque d'inondation.
3. Déterminer les zones à risque élevé et les planchers à partir des données de la ville ;
   assurer que chaque zone prioritaire dispose de projets suffisants pour atteindre son
   plancher.
4. Valider les bornes minimales et maximales des catégories, notamment pour rendre
   l'analyse S3 faisable.
5. Confirmer la structure définitive de `ModuleResult` et raccorder M1 au pipeline.
6. Ajouter la démonstration à deux variables destinée au rapport : graphique, tableau
   du simplexe à la main, puis comparaison avec Gurobi et Excel.
# Module M2 — Placement Optimal des Capteurs d'Inondation (PLNE)

**Méthode RO :** Programmation Linéaire en Nombres Entiers (PLNE — Problème de couverture maximale / *Maximal Covering Location Problem*)  
**Solveur :** Gurobi (`gurobipy`)  
**Fichiers :** `modules/m2_capteurs/model.py`, `app/pages/2_Capteurs.py`

---

## 1. Objectif et Périmètre du Module

Le module **M2** détermine l'implantation optimale d'un réseau de capteurs hydrométéorologiques sur un ensemble de sites candidats à l'échelle d'un **gouvernorat tunisien** (ou de l'agglomération du *Grand Tunis*). L'objectif est de maximiser la couverture pondérée (population $\times$ niveau de risque d'inondation) tout en respectant strictement l'enveloppe budgétaire allouée en amont par le module **M1**, en intégrant les paramètres techniques des détecteurs (mode de détection, protocole réseau, sensibilité d'alerte, fréquence d'échantillonnage, autonomie batterie, taux de maintenance et redondance des zones critiques).

Afin de garantir des temps de résolution quasi instantanés et une cartographie lisible, le pipeline s'appuie sur le chargeur régional (`core/loader.py`), qui extrait automatiquement pour tout gouvernorat sélectionné :
- Les **40 zones locales prioritaires** (classées selon $P_i \times R_i$, en excluant les agrégats administratifs pour éviter tout double comptage) ;
- Les **8 sites candidats** les plus proches du centre du gouvernorat.

---

## 2. Formulation Mathématique (PLNE)

### Ensembles
- $I$ : ensemble des zones urbaines locales à surveiller ($\vert{}I\vert{} \le 40$).
- $J$ : ensemble des sites candidats pour l'installation de capteurs ($\vert{}J\vert{} = 8$).

### Paramètres d'entrée
| Symbole | Signification | Unité | Source / Valeur par défaut |
|---------|---------------|-------|----------------------------|
| $P_i$ | Population de la zone $i$ | habitants | `data/base/nodes.csv` (ou `data/mocks/`) |
| $R_i$ | Indice de risque d'inondation de la zone $i$ | 1–10 | `data/base/nodes.csv` |
| $w_i = P_i \times R_i$ | Poids de priorité de la zone $i$ | — | calculé |
| $c_j$ | Coût d'installation d'un capteur sur le site $j$ | DT | `MODES_DETECTION` + `PROTOCOLES_RESEAU` |
| $B_{\text{capteurs}}$ | Budget maximal alloué par M1 | DT | `upstream["m1"]["budgets"]["B_capteurs"]` |
| $P_{\max}$ | Plafond optionnel du nombre de capteurs | — | `params` |
| $d_{ij}$ | Distance géodésique site $j$ → zone $i$ (Haversine) | km | coordonnées GPS des nodes |
| $\rho_j$ | Rayon effectif de couverture du capteur $j$ | km | voir fonction ci-dessous |
| $\phi_j$ | Fiabilité effective du capteur $j$ | 0–1 | fiabilité de base + delta protocole |
| $\Delta \phi(p_j)$ | Delta de fiabilité du protocole $p_j$ | — | `PROTOCOLES_RESEAU` |
| $f_j$ | Fréquence d'échantillonnage du capteur $j$ | min | paramètre utilisateur (5/15/30/60) |
| $\Delta s(s_j)$ | Ajustement de délai selon la sensibilité $s_j$ | min | `SENSIBILITES_ALERTE` |
| $b_j$ | Facteur batterie / autonomie du capteur $j$ | — | paramètre utilisateur |
| $t_j$ | Taux de maintenance annuel du capteur $j$ | % | paramètre utilisateur (défaut 10 %) |
| $z_i \in \{0,1\}$ | Zone $i$ à haut risque (redondance exigée) | — | `risque >= seuil` |

### Variables de décision
| Symbole | Type | Signification |
|---------|------|---------------|
| $x_j \in \{0,1\}$ | binaire | $1$ si un capteur est installé sur le site $j$, $0$ sinon |
| $y_i \in \{0,1\}$ | binaire | $1$ si la zone $i$ est couverte (au moins un capteur dans son rayon), $0$ sinon |

### Fonctions techniques
**Rayon effectif de couverture** (km) :
$$\rho_j = R_{\text{nominal},j} \times \bigl(1 - 0,30 \times \max(0,\; \phi_j - 0,80)\bigr)$$
où $\phi_j = \phi_{\text{base}} + \Delta \phi(p_j)$ intègre le delta de fiabilité apporté par le protocole réseau $p_j$.

**Matrice de couverture binaire** :
$$a_{ij} = 1 \iff d_{ij} \le \rho_j$$

**Délai de détection** (heures) :
$$h_i = \max\Bigl(0,15,\; \frac{f_j + 15}{60} + \frac{\Delta s(s_j)}{60}\Bigr)$$

**Coût unitaire total** (DT) :
$$C_j = \bigl(C_{\text{détection}} + C_{\text{protocole}}(p_j) + C_{\text{vérification}}\bigr) \times \Bigl(1 + \frac{t_j}{100}\Bigr) \times b_j$$

### Fonction objectif
Maximiser la population pondérée par le risque d'inondation effectivement couverte :
$$\max Z = \sum_{i \in I} (P_i \cdot R_i) \, y_i$$

### Contraintes
1. **Liaison couverture–installation** : une zone n'est couverte que si au moins un site dans son rayon est activé :
   $$\sum_{j \in J} a_{ij} \, x_j \ge y_i \quad \forall i \in I$$
2. **Contrainte budgétaire** :
   $$\sum_{j \in J} C_j \, x_j \le B_{\text{capteurs}}$$
3. **Nombre maximal de capteurs (optionnel)** :
   $$\sum_{j \in J} x_j \le P_{\max}$$
4. **Redondance des zones critiques** : chaque zone à haut risque couverte doit l'être par au moins 2 capteurs :
   $$\sum_{j \in J} a_{ij} \, x_j \ge 2 \, y_i \quad \forall i \in I \text{ avec } z_i = 1$$
5. **Domaine des variables** :
   $$x_j \in \{0,1\} \; \forall j \in J, \quad y_i \in \{0,1\} \; \forall i \in I$$

### Catalogues techniques (intégrés dans `modules/m2_capteurs/model.py`)
- **MODES_DETECTION** : `sonde_ponctuelle`, `cable_lineaire`, `station_telemetrique` — chacun avec un facteur de couverture et un coût de détection.
- **PROTOCOLES_RESEAU** : `wifi_gsm`, `zigbee_mesh`, `radio_lora` — chacun avec un delta de fiabilité et un coût protocole.
- **SENSIBILITES_ALERTE** : `haute`, `equilibree`, `filtre` — chacun avec un ajustement de délai de détection (en minutes).

### Contrat de sortie (`core/contracts.py`)
M2 renvoie :
- `capteurs` : `{site: str}` pour chaque site sélectionné ;
- `couverture` : `{zone: str, couverte: int, heure_detection_h: float}` pour chaque zone ;
- KPIs : `rayon_effectif_km`, `cout_unitaire_moyen_dt`, `taux_fausses_alertes_pct`, `delai_detection_moyen_h`, `nb_zones_double_couvertes` + les KPIs standards (statut, objectif, temps de calcul).

---

## 3. Architecture des Données & Contrats (`core/loader.py` & `core/contracts.py`)

### Chargement régional (`core/loader.py`)
```python
from core.loader import load_directory, LISTE_GOUVERNORATS

# Chargement filtré sur un gouvernorat (24 gouvernorats + "Grand Tunis")
data = load_directory("data/base", gouvernorat="Tunis")

```

# Module M3 — Bases de secours (PLNE) + réseau radio (Kruskal)

**Auteur :** Kallel · **Détail complet (modèle, trace de Kruskal, résultats, scénarios, analyse) :** [`report/m3_bases.md`](report/m3_bases.md)

- **Partie A (PLNE / PLM, couverture par ensembles)** — `modules/m3_bases/model.py` : ouvrir les bases de coût minimal pour atteindre chaque zone en moins de `T_max`, au moins 2 bases pour les zones à risque élevé ou non couvertes par M2, une base de rattachement par zone, ravitaillement en vivres avec capacités (une grande zone peut être servie par plusieurs bases), budget `B_bases` (M1), sites interdits / isolés exclus. Le modèle reste toujours réalisable : ce qui manque (zone non desservie, seconde base, tonnes non livrées) est pénalisé et signalé. Analyse CH3 incluse : relaxation linéaire, arrondi, nœuds de Branch and Bound, gap.
- **Partie B (graphe)** — `modules/m3_bases/kruskal.py` : arbre couvrant minimal sur bases ouvertes + centre de commandement, Kruskal codé à la main avec union-find (vérifié contre `networkx.minimum_spanning_tree`).
- **Temps de trajet** — fournis par **M8** dans la chaîne (« Tout résoudre ») et sur la page M3. `modules/m3_bases/temps.py` ne sert que de secours si M3 tourne seul, sans M8 : plus courts chemins sur le réseau routier **complet** (mêmes temps que M8, vérifié par `test_m8_donne_les_memes_temps_que_le_provisoire_de_m3`).

## Interface

```python
from core.loader import load_directory
from modules.m3_bases.model import solve

# Dans la chaîne complète (recommandé) : M1, M8 et M2 tournent avant M3
from core.pipeline import run_pipeline
res = run_pipeline(gouvernorat="Tunis")["m3"]

# Seul (temps de secours calculés sur le réseau complet si upstream n'a pas de « temps »)
nodes = load_directory("data/base", gouvernorat="Tunis")["nodes"]   # 40 zones, 8 sites
roads = load_directory("data/base")["roads"]                        # réseau COMPLET
res = solve({"nodes": nodes, "roads": roads}, upstream, {"T_max_min": 30})
```

- `data["nodes"]` : zones et sites (mocks ou gouvernorat filtré). `data["roads"]` : réseau complet, utilisé seulement si `upstream` n'a pas de `temps` (ne pas passer les routes filtrées du gouvernorat : le graphe serait morcelé).
- `upstream` (à plat ou rangé par module, ex. `upstream["m8"]["temps"]`) : `temps` et `isolees` (M8), `couverture` (M2), `budgets` (M1) — tous optionnels si `data["roads"]` est fourni.
- `params` : voir `PARAMS_DEFAUT` dans `model.py` et `data/mocks/m3_params.json`. Scénarios (`data/scenarios/`) : S1 → temps et zones isolées de M8 en crue centennale ; S3 → `B_bases` = 150 000 DT donné par M1 ; S5 → `sites_interdits: ["S0050"]` ; S2 et S4 ne changent rien pour M3.
- Sorties (`outputs`, vérifiées par `check_outputs("m3", …)`) : `bases`, `affectation` (toutes les zones), `liaisons_radio` (le centre de commandement s'appelle `CC`).
- KPI utiles au tableau de bord : `nb_bases`, `cout_bases_dt`, `cout_radio_dt`, `temps_moyen_min`, `temps_max_min`, `zones_non_desservies`, `zones_sans_route`, `penurie_t`, `ecart_relaxation_pct`.

## Mocks ajoutés

| Fichier | Contenu |
|---|---|
| `data/mocks/m8_temps.csv` | Matrice des temps de la ville fictive (networkx sur `roads.csv`, arcs `inondee = 1` retirés), écrite avant que M8 existe ; sert encore aux tests et à la page en mode « ville fictive ». |
| `data/mocks/m8_isolees.csv` | Zones isolées de la ville fictive (aucune). |
| `data/mocks/m2_couverture.csv` | Sortie de M2 sur ses mocks (Z06 non couverte). |
| `data/mocks/m3_params.json` | Paramètres M3 de la ville fictive. |
| `data/mocks/m3_bases.csv`, `m3_affectation.csv`, `m3_liaisons_radio.csv` | Sorties M3 pour M4, M5, M7 et les cartes (ville fictive). |

## Résultats

- **Ville fictive (S0)** : 4 bases (S02, S03, S05, S06) pour 298 000 DT sur 300 000 ; temps moyen 8,1 min, max 14 min ; réseau radio de 4 liaisons pour 33 108 DT.
- **Tunis, chaîne complète (S0, `T_max` = 30 min)** : 3 bases (S0215, S0050, S0051) pour 285 000 DT ; 40 zones desservies avec 2 bases à moins de 30 min, mais **93 t de vivres sur 573 t non livrées** (bases pleines) ; radio 3 986 DT. Avec `B_bases = 371 000 DT`, 4 bases livrent tout.
- **Scénarios** : S1 → 12 zones isolées (accès nautique), 3 hors délai ; S3 (150 000 DT) → 1 base, 413 t non livrées, aucune seconde base ; S5 (S0050 inondée) → S0001 la remplace, 276 000 DT, 108 t non livrées ; S2 et S4 → identiques à S0. Détail : [`report/m3_bases.md`](report/m3_bases.md) §6.

## Tests et page

```bash
python -m pytest tests/test_m3_model.py tests/test_mock_m3.py -v
streamlit run app/Home.py   # puis la page « Bases » : ville fictive ou gouvernorat réel (temps de M8)
```

# Module M7 — Bornes de recharge des véhicules d'urgence (PLM, charge fixe)

**Auteur :** Alaa · **Détail complet (modèle, résultats, relaxation, scénarios) :** [`report/m7_recharge.md`](report/m7_recharge.md)

## Objectif

Pendant l'inondation, les véhicules électriques doivent recharger là où l'électricité
tient encore. M7 choisit **où ouvrir des stations de recharge**, **combien de bornes**
installer dans chacune, puis **planifie la recharge** de chaque véhicule sur les
12 périodes de 2 h de la crise. C'est le dernier maillon de la chaîne : il reçoit les
sorties de M1, M8, M3, M6 et M5.

Notion du cours : **contrainte de charge fixe `x ≤ M·y`** (CH3), l'exemple des
« n usines » avec un coût d'installation, appliqué aux stations.

## Fichiers M7

| Fichier | Rôle |
|---|---|
| `modules/m7_recharge/model.py` | Formule et résout le PLM avec Gurobi ; analyse relaxation / arrondi / Branch and Bound. |
| `app/pages/7_Recharge.py` | Page Streamlit : données (ville fictive ou gouvernorat réel), paramètres, KPI, carte, graphiques, export. |
| `data/mocks/m7_params.json` | Entrée : tous les paramètres de M7 (coûts, puissance, prix, pénalités…). |
| `data/mocks/m7_flotte.csv` | Entrée : flotte de secours rattachée à chaque base ouverte par M3. |
| `data/mocks/m5_conso.csv` | Mock d'entrée : consommation du camion de M5 (V1, S02, 58,5 km, 70,2 kWh). |
| `data/mocks/m6_puissance_dispo.csv` | Mock d'entrée : puissance disponible par poste (= site) et par période. |
| `data/mocks/m7_stations.csv`, `m7_plan_recharge.csv` | Mocks de sortie pour le tableau de bord et les cartes. |
| `tests/test_m7_model.py` | 13 tests du modèle. |
| `report/m7_recharge.md` | Section du rapport. |

## Données d'entrée

| Entrée | Origine | Utilisation |
|---|---|---|
| `nodes` (sites : `capacite_borne_kw`, `cout_fixe_borne`) | données communes | sites candidats, coût d'ouverture, puissance de repli |
| `budgets.B_recharge` | M1 | budget d'installation |
| `temps` (`temps_min`, `distance_km`) | M8 | trajet aller-retour base → station |
| `isolees` | M8 | site dans une zone isolée : pas de station |
| `bases` | M3 | chaque base reçoit la flotte de `m7_flotte.csv` |
| `puissance_dispo` (`poste`, `periode`, `kw_dispo`) | M6 | puissance au poste ; `poste` = identifiant de site (`S0001`) ou de nœud (`N2323`) |
| `conso` (`vehicule`, `base`, `distance_km`, `kwh`) | M5 | énergie à recharger après la tournée |

Toutes les entrées amont sont **optionnelles** : sans M6, la puissance vaut
`capacite_borne_kw × profil_puissance × facteur_puissance` ; sans M8, la distance est
estimée à vol d'oiseau × 1,3. Il faut seulement M3 ou M5 pour avoir des véhicules.

Flotte par défaut (`m7_flotte.csv`) : par base, **2 ambulances** (45 kWh, à recharger
en P1–P2, c'est-à-dire dans les 4 premières heures) et **1 véhicule d'équipe** (60 kWh,
P3–P12). Le camion de M5 recharge à partir de la période qui suit son retour
(distance / 40 km/h).

## Formulation mathématique

**Ensembles :** `S` sites candidats ; `V` véhicules ; `T = {1..12}` périodes de
`Δ = 2 h` ; `A(v)` stations reliées par la route à la base de `v` ; `T(v)` fenêtre de
recharge de `v`.

**Variables de décision :**

| Variable | Type | Sens |
|---|---|---|
| `y(s)` | binaire | ouvrir la station `s` |
| `n(s)` | entière, `0..N_max` | nombre de bornes installées en `s` |
| `z(v,s)` | binaire | le véhicule `v` recharge à la station `s` |
| `w(v,s,t)` | binaire | `v` occupe une borne de `s` pendant la période `t` |
| `e(v,s,t)` | continue ≥ 0 | énergie fournie à `v` en `s` pendant `t` (kWh) |
| `q(s,t)` | continue ≥ 0 | énergie délivrée par `s` pendant `t` (kWh) |
| `nf(v)`, `nr(v)` | continues ≥ 0 | énergie non fournie, véhicule sans station (écarts pénalisés) |

### Objectif

```text
min  Σ f(s)·y(s) + c_b·Σ n(s)            installation (coût fixe + bornes)
   + Σ π(t)·q(s,t)                        énergie, prix par période
   + c_km·Σ d(v,s)·z(v,s)                 trajets pour aller recharger
   + P_acc·Σ r(v,s)·z(v,s)                minutes au-delà du temps d'accès maximal
   + P_kwh·Σ nf(v) + P_v·Σ nr(v)          écarts
```

### Contraintes

```text
(1)  Σ_s z(v,s) + nr(v) = 1                  une station par véhicule
(2)  z(v,s) ≤ y(s)                           « si v recharge en s, alors s est ouverte »
(3)  w(v,s,t) ≤ z(v,s)                       recharge seulement à sa station
(4)  e(v,s,t) ≤ min(P_b, p_v)·Δ·w(v,s,t)      une borne par véhicule en charge
(5)  Σ_{s,t} e(v,s,t) + nf(v) = b(v)         énergie fournie = consommation
(6)  Σ_v w(v,s,t) ≤ n(s)                     pas plus de véhicules que de bornes
(7)  q(s,t) = Σ_v e(v,s,t)
(8)  q(s,t) ≤ P_b·Δ·n(s)                     puissance des bornes installées
(9)  q(s,t) ≤ K(s,t)·Δ                       puissance disponible au poste (M6)
(10) n(s) ≤ N_max·y(s),  n(s) ≥ y(s)         CHARGE FIXE
(11) Σ f(s)·y(s) + c_b·Σ n(s) ≤ B_recharge   budget M1
(12) y(s) = 0 si zone inondable (risque ≥ seuil), isolée (M8) ou site interdit (S5)
```

Binaires, entières et continues dans le même modèle : c'est un **PLM**.

## Choix techniques

- **Pénalités au lieu de contraintes dures** : `P_v = 10⁶ > P_kwh = 10⁴ DT/kWh >
  P_acc = 5 000 DT/min`. Le modèle reste toujours réalisable, et ce qui manque
  (budget, puissance) est chiffré et affiché au lieu de bloquer la chaîne, comme dans M3.
- **« Station proche » en contrainte souple** : toutes les stations reliées sont
  candidates et chaque minute au-delà de 20 min aller-retour est pénalisée. Interdire
  un site retire seulement une option : l'optimum ne peut pas baisser. Une première
  version ne gardait que les 3 stations les plus proches, et donnait un coût plus bas
  en S5 qu'en S0.
- **Une borne par véhicule et par période** (`w` binaire) : c'est ce qui donne un sens au
  nombre de bornes `n(s)`, car deux ambulances qui doivent charger en même temps
  demandent deux bornes.
- **Licence Gurobi restreinte (2 000 variables)** : Tunis utilise 1 060 variables. Si
  Gurobi refuse le modèle pour sa taille (erreur 10010), `solve()` garde moins de
  stations candidates par véhicule et réessaie.
- **Aucune donnée codée en dur** : paramètres dans `m7_params.json`, flotte dans
  `m7_flotte.csv` ; la page permet de remplacer chaque fichier par un import.

## Interface d'appel et sorties

```python
from modules.m7_recharge.model import solve
res = solve({"nodes": nodes, "flotte": flotte}, upstream, params)
res["outputs"]["stations"]        # site, nb_bornes          -> KPI, cartes
res["outputs"]["plan_recharge"]   # vehicule, site, periode, kwh -> KPI
```

`upstream` peut être « à plat » (`upstream["bases"]`) ou rangé par module
(`upstream["m3"]["bases"]`). `params` : voir `PARAMS_DEFAUT` dans `model.py` et
`data/mocks/m7_params.json`. `check_outputs("m7", outputs)` vérifie le contrat.

Tables affichées : `stations`, `plan_recharge`, `sites`, `vehicules`,
`charge_par_periode`, `relaxation`. KPI principaux : `nb_stations`, `nb_bornes`,
`cout_installation_dt`, `cout_energie_dt`, `energie_non_fournie_kwh`,
`taux_couverture_pct`, `pic_puissance_kw`, `ecart_relaxation_pct`,
`noeuds_branch_and_bound`, `gap_mip_pct`.

## Résultats (S0)

| | Ville fictive | Tunis (chaîne réelle) |
|---|---|---|
| Véhicules | 13 | 10 |
| Stations / bornes | 3 / 4 (S04, S05 × 2, S06) | 1 / 3 (S0001, Caserne de Pompiers) |
| Coût d'installation | 112 000 DT | 56 000 DT |
| Énergie fournie | 670,2 kWh (100 %) | 100 % |
| Écart avec la relaxation | 5,3 % | 17,6 % |
| Arrondi de la relaxation | 196 317 DT (90 kWh non fournis) | 224 199 DT |

La relaxation ne paie qu'une fraction des bornes (`n(S0001) = 1,35` au lieu de 3 sur
Tunis). Arrondir la relaxation donne une solution bien plus chère que l'optimum entier.

## Scénarios

| Scénario | Paramètre M7 | Effet |
|---|---|---|
| S2 — panne de la centrale | `puissance_dispo` de M6, ou `facteur_puissance` | Tunis × 0,1 : 3 stations au lieu d'une (144 000 DT), 94,3 % de l'énergie fournie |
| S3 — budget −20 % | `B_recharge` de M1 | ville fictive : 120 000 DT suffit ; à 80 000 DT, 86,6 % de l'énergie fournie |
| S5 — base inondée | `sites_interdits` | Tunis : +7 % ; ville fictive : +5 % |

## Tests et page

```bash
python -m pytest -q tests/test_m7_model.py
python -m streamlit run app/Home.py   # puis la page « M7 · Bornes de recharge »
```

Les tests vérifient le contrat de sortie, la charge fixe, le budget, la puissance par
période, les fenêtres de recharge, l'exclusion des sites inondables, les cas de budget
ou de puissance insuffisants, la relaxation comme borne inférieure et le fait
qu'interdire un site ne baisse jamais le coût.

## IHM commune (squelette Streamlit)

`core/ui.py` regroupe la mise en page partagée par les pages :

| Fonction | Rôle |
|---|---|
| `configurer_page(titre)` | `set_page_config` commun + style des cartes KPI |
| `entete(module, titre, sous_titre)` | titre et sous-titre de la page |
| `navigation()` | liens vers les pages existantes, dans l'ordre de la chaîne |
| `importer_table(libelle, defaut, cle, colonnes)` | import CSV / Excel / JSON, fichier par défaut, vérification des colonnes |
| `kpis_solveur(resultat)` | statut, objectif, temps de calcul, gap |
| `ligne_kpi(items)` | une rangée de KPI |
| `tableaux_et_export(tables, kpis, nom)` | onglets de résultats, export CSV par table et Excel multi-onglets |
| `calques_en_dernier(carte)` | remet le contrôle des calques à la fin d'une carte Folium quand une page ajoute un calque après `create_map` (sinon la carte `st_folium` reste vide) |

Les pages M1, M2, M5, M6 et M7 suivent la même « page type » : en-tête et navigation
communs, section **1. Données** (import avec `importer_table` quand le modèle accepte des
tables ; M6 lit lui-même `data/mocks/m6_*.csv`, la section les affiche donc seulement),
**2. Paramètres** et bouton **3. Résoudre** dans la barre latérale, KPI du solveur en haut,
graphiques ou carte, puis tableaux avec export Excel/CSV. Le résultat reste en session ;
si un paramètre change après la résolution, la page le signale. Ces règles sont testées
dans `tests/test_pages_type.py`.

L'accueil (`app/Home.py`) permet de choisir un gouvernorat et un scénario, puis de lancer
**Tout résoudre** (`core/pipeline.py`). Le scénario est lu par le moteur de scénarios
(`core.scenarios.charger_scenario` puis `params_du_scenario`) : les valeurs de `params`
**et** les `facteurs` sont appliqués. S3 (`facteurs: {"m1": {"B_total": 0.8}}`) lance donc
bien la chaîne avec 800 000 DT au lieu de 1 000 000 DT (objectif M1 sur Tunis :
282 981 → 261 062, bases M3 : 3 → 1, bornes M7 : 3 → 1). Le résultat est gardé dans
`st.session_state["pipeline"]` pour le tableau de bord et la comparaison des scénarios.
Tests : `tests/test_home.py`.

### Captures d'écran pour le rapport

Les images `report/images/ihm_*.png` (une par page, plus `ihm_home_s3.png` pour S3) sont
produites par `scripts/capturer_ecrans.py` : le script lance Streamlit, ouvre chaque page
dans Firefox sans fenêtre (Selenium), clique sur **Résoudre** / **Tout résoudre** et
enregistre l'image.

```bash
python -m pip install selenium                      # seulement pour ce script
python scripts/capturer_ecrans.py                   # toutes les pages
python scripts/capturer_ecrans.py Home_S3 Recharge  # quelques pages
# Firefox installé en snap (Ubuntu) :
FIREFOX_BIN=/snap/firefox/current/usr/lib/firefox/firefox GECKODRIVER=/snap/bin/geckodriver \
TMPDIR=~/snap/firefox/common/tmp python scripts/capturer_ecrans.py
```



# Module M4 — Ordonnancement des interventions (PLM, machines parallèles)

## Objectif

Une fois les capteurs placés (M2) et les bases ouvertes (M3), il faut décider **quelle équipe
traite quelle intervention, et dans quel ordre**. M4 minimise le **retard total pondéré par
l'urgence** : une intervention terminée après son échéance coûte son retard multiplié par sa
priorité. Les équipes sont des *machines parallèles*, les interventions des *jobs* (notion du
cours CH3 : ordonnancement de machines, contraintes « si… alors » par grand `M`). C'est un
**PLM** (variables binaires et continues), résolu avec Gurobi.

Chaîne dans le pipeline : `M1 → M8 → M2 → M3 → M4 → M6 → M5 → M7`. M4 ne dépend d'aucun budget
de M1 ; il reçoit les sorties de M8, M2 et M3 et renvoie `planning` (lu par les KPI).

## Fichiers M4

| Fichier | Rôle |
|---|---|
| `modules/m4_ordonnancement/model.py` | Construit l'instance (`construire_instance`), formule et résout le PLM (`solve`). |
| `app/pages/4_Ordonnancement.py` | Page Streamlit : données, paramètres, bouton Résoudre, KPI, diagramme de Gantt, tableaux et export. |
| `data/mocks/interventions.csv` | Liste des interventions de la ville fictive, lue directement par `model.py`. |
| `data/mocks/nodes.csv`, `m3_bases.csv`, `m8_temps.csv`, `m8_isolees.csv`, `m2_couverture.csv` | Entrées amont de la ville fictive. |
| `core/contracts.py` | Contrat de la sortie `planning`, vérifié par `check_outputs("m4", …)`. |
| `tests/test_m4_model.py` | Tests du modèle (19 tests). |

## Données d'entrée

| Entrée | Origine | Usage |
|---|---|---|
| `nodes` (zone, risque, population, `duree_intervention_h`, lat, lon) | données communes | zones à traiter, durées sur place, coordonnées des bases |
| `temps` (origine, destination, temps_min) | M8 | temps de trajet base → zone |
| `isolees` (zone) | M8 | zones sans route : seules les équipes nautiques les atteignent |
| `couverture` (zone, heure_detection_h) | M2 | heure de détection `r(i)` ; défaut 0 h si la zone est absente |
| `bases` (base) | M3 | bases ouvertes où sont rattachées les équipes |
| `interventions` (optionnelle) | `data/mocks/interventions.csv` | liste fournie des interventions (voir ci-dessous) |

### `interventions.csv`

Colonnes : `intervention` (I01, I02, …), `zone`, `heure_detection_h`, `duree_h`, `priorite`,
`echeance_h`, et `isolee` (0/1, facultative). Le fichier de la ville fictive contient les huit
zones classées par `population × risque` décroissant ; les valeurs suivent exactement les
règles de calcul par défaut :

```text
r(i) = heure de détection M2          dur(i) = duree_intervention_h de la zone
w(i) = max(risque, 1)                 d(i)   = r + dur + max(0,5 ; délai_max × (1 − risque/10))
```

**M4 lit lui-même ce fichier** (`params["fichier_interventions"]`, par défaut
`data/mocks/interventions.csv`) : ni la page ni le pipeline n'ont à le transmettre.

- Le fichier n'est utilisé que s'il existe et si **toutes ses zones sont dans `nodes`**. Sur le
  réseau tunisien (zones `Z0001`, …) ce n'est pas le cas : M4 calcule alors les interventions
  comme avant. `fichier_interventions = None` force le calcul.
- Une table passée dans `data["interventions"]` ou `upstream["interventions"]` est prioritaire
  et utilisée telle quelle.
- La liste lue est limitée aux `nb_interventions × facteur_interventions` premières lignes (le
  fichier étant déjà classé par urgence). `delai_max_h` ne sert plus : les échéances viennent du
  fichier.
- La détection de M2, si elle est fournie, reste prioritaire : elle remplace
  `heure_detection_h` et décale l'échéance d'autant.

## Formulation mathématique

**Ensembles et paramètres.** `I` : interventions ; `K` : équipes. `r(i)` heure de détection,
`d(i)` échéance, `w(i)` priorité, `dur(i)` durée sur place, `trajet(i,k)` temps de la base de `k`
à la zone de `i` (en heures, d'après M8), `nautique(k) ∈ {0,1}`.

**Équipes.** `nb_equipes` équipes (5 par défaut) réparties **à tour de rôle** sur les bases
ouvertes par M3 ; les `nb_nautiques` premières (2 par défaut) sont nautiques. Une équipe
terrestre ne peut traiter une zone que s'il existe un trajet routier M8 et que la zone n'est pas
isolée. Une équipe nautique atteint toute zone sans route à vol d'oiseau (`haversine`) à
`vitesse_nautique_kmh = 15 km/h`. Une intervention qu'aucune équipe ne peut atteindre est
écartée et signalée dans la table `non_traitees`.

**Variables.**

```text
a[i,k] ∈ {0,1}   l'intervention i est confiée à l'équipe k
z[i,j] ∈ {0,1}   (i < j) i passe avant j si elles sont sur la même équipe
S[i] ≥ 0         heure de début de i
T[i] ≥ 0         retard de i
D(i) = dur(i) + Σ_k trajet(i,k)·a[i,k]      (durée totale, linéaire en a)
```

**Objectif.**

```text
min  Σ_i w(i)·T[i]  +  ε·Σ_i ( S[i] + D(i) )          ε = 1e-4
```

Le second terme ne sert qu'à départager les plans équivalents (plans compacts, sans trous
inutiles) ; il est retiré du retard pondéré affiché.

**Contraintes.**

| Condition | Expression |
|---|---|
| Une seule équipe par intervention | `Σ_k a[i,k] = 1` |
| Compétence | `a[i,k] = 0` si l'équipe `k` ne peut pas atteindre `i` |
| Pas de début avant la détection | `S[i] ≥ r(i)` |
| Retard | `T[i] ≥ S[i] + D(i) − d(i)` |
| Non-chevauchement (même équipe) | `S[j] ≥ S[i] + D(i) − M(1 − z[i,j]) − M(2 − a[i,k] − a[j,k])` et la contrainte symétrique avec `z[i,j]` |

`M = max r + Σ_i (dur(i) + trajet maximal compétent)` est une borne sur n'importe quelle date de
début. Les deux contraintes de non-chevauchement sont inactives si `i` et `j` ne sont pas sur la
même équipe `k` : c'est la forme « si… alors » du cours.

## Relaxation linéaire (analyse CH3)

`solve` résout aussi la relaxation (binaires relâchées en continues) et rapporte
`valeur_relaxation` et `ecart_relaxation_pct`. Les contraintes à grand `M` rendent cette
relaxation **très faible** : elle vaut 0 sur la ville fictive (écart de 100 % avec l'optimum
entier) car un `z` fractionnaire annule les contraintes de non-chevauchement. La borne ne guide
donc presque pas le branch-and-bound, ce qui explique le nombre de nœuds explorés quand le nombre
d'équipes baisse (tableau de sensibilité ci-dessous).

## Interface d'appel et sorties

```python
from modules.m4_ordonnancement.model import PARAMS_DEFAUT, solve
res = solve({"nodes": nodes}, upstream, params)
res["outputs"]["planning"]   # intervention, equipe, debut_h, fin_h, retard_h -> KPI
```

`upstream` peut être à plat (`upstream["temps"]`) ou rangé par module
(`upstream["m8"]["temps"]`). Paramètres principaux (`PARAMS_DEFAUT`) : `nb_interventions` (12),
`facteur_interventions` (1,0 ; S1 : 1,6), `nb_equipes` (5), `nb_nautiques` (2), `delai_max_h`
(6 h), `time_limit_s` (10 s), `mip_gap` (0), `fichier_interventions`.

Tables affichées : `planning`, `interventions` (détection, durée, échéance, priorité, zone
isolée), `equipes` (base, nautique), `non_traitees`. KPI : `retard_total_pondere`,
`nb_en_retard`, `temps_reponse_moyen_h`, `temps_reponse_max_h`, `fin_derniere_h`,
`nb_interventions`, `nb_non_traitees`, `nb_equipes`, `gap`, `noeuds_bb`, `valeur_relaxation`,
`ecart_relaxation_pct`, `temps_calcul_s`. Statuts : `optimal`, `time_limit` (solution valide
trouvée avant la preuve d'optimalité), `infeasible` (aucune intervention traitable).

## Résultats (S0)

**Ville fictive** (8 zones, 6 sites, 5 équipes dont 2 nautiques) : optimum prouvé (gap 0 %),
retard total pondéré **18,4 h pondérées**, 2 interventions en retard sur 8, temps de réponse
moyen **1,0 h** (max 4,1 h), dernière intervention terminée à **8,52 h**. Résolution en moins
d'une seconde.

| Équipe (base) | Interventions (début → fin, h) | Retard |
|---|---|---|
| E1 (S02, nautique) | I04 (0,5 → 5,23) | 0 |
| E2 (S03, nautique) | I01 (0,5 → 4,60), I08 (4,60 → 7,80) | I08 : 1,9 h |
| E3 (S05) | I07 (0,5 → 3,22), I03 (3,22 → 6,80) | I03 : 1,0 h |
| E4 (S06) | I02 (0,5 → 5,57) | 0 |
| E5 (S02) | I05 (0,5 → 5,18), I06 (5,18 → 8,52) | 0 |

Vérification : 6 × 1,9 + 7 × 1,0 = 18,4. I06 (zone Z06, non couverte par les capteurs) n'est
détectée qu'à 4 h mais reste à l'heure.

**Sensibilité sur la ville fictive**

| Cas | Retard pondéré | En retard | Remarque |
|---|---:|---:|---|
| Référence (5 équipes) | 18,4 | 2 / 8 | optimal, < 1 s |
| 2 équipes (dont 1 nautique) | 266,2 | 6 / 8 | optimal mais ≈ 9 s et > 140 000 nœuds |
| Z02 et Z07 isolées | 26,3 | 3 / 8 | les équipes nautiques absorbent les zones isolées |
| Z02 et Z07 isolées, aucune équipe nautique | 0,0 | 0 / 6 | **2 interventions écartées** (`non_traitees`) : le retard nul est trompeur |

**Tunis (chaîne réelle M1 → M3, 12 interventions)** : les zones `Z0001`, … ne figurent pas dans
`interventions.csv`, M4 calcule donc ses interventions. La limite de 10 s est atteinte
(`time_limit`, gap proche de 100 %) : retard pondéré **253,6**, 7 en retard sur 12, réponse
moyenne 2,36 h (max 11,2 h), fin à 17,2 h. Le planning est valide mais **non prouvé optimal** ;
les chiffres de Tunis sont à lire comme une borne supérieure.

## Scénarios

| Scénario | Effet sur M4 |
|---|---|
| S1 — crue centennale | `facteur_interventions = 1,6` : 19 interventions au lieu de 12 sur Tunis. Retard pondéré **1 068,3**, 14 en retard, réponse moyenne 6,05 h (max 17,3 h), fin à **24,3 h** (limite de temps atteinte, gap ≈ 98 %). |
| S5 — base de secours inondée | Indirect : M3 et M8 changent les bases et les trajets, donc les trajets de `trajet(i,k)`. |

Sur la ville fictive S1 n'a aucun effet : il n'y a que 8 zones, donc 8 interventions quel que soit
le facteur. Les autres scénarios n'agissent sur M4 que par les sorties amont.

## Tests et page

```bash
python -m pytest -q tests/test_m4_model.py
python -m streamlit run app/Home.py   # puis la page « Ordonnancement » (M4)
```

Les tests vérifient : le contrat de sortie et le statut ; la validité du planning (une équipe par
intervention, début ≥ détection, retard cohérent avec l'échéance, pas de chevauchement) ;
l'objectif égal au retard pondéré ; la compétence nautique des zones isolées ; les
interventions écartées sans équipe nautique ou sans équipe du tout ; le décalage du début quand
la détection est tardive ; le facteur S1 ; l'effet d'un nombre réduit de bases ; les erreurs
claires sur données amont manquantes ; les entrées à plat ou rangées par module ; la lecture de
`interventions.csv` (même instance que le calcul par défaut, fichier modifié pris en compte,
repli si les zones sont inconnues, colonne manquante, zone inconnue, zones isolées simulées).

La page suit la structure commune : 1) données (ville fictive ou gouvernorat), 2) paramètres
(interventions, équipes, solveur), 3) Résoudre, 4) KPI et analyse de la relaxation,
5) diagramme de Gantt (une ligne par équipe : trajet, intervention, échéance, retard),
6) tableaux et export.

## Points à valider avant les données finales

- **Horizon.** M4 n'impose pas de fin avant 24 h (12 périodes de 2 h du contrat) : en S1 sur
  Tunis la dernière intervention se termine à 24,3 h.
- **Optimalité sur Tunis.** La limite de 10 s est atteinte à cause de la relaxation faible
  (grand `M`). Augmenter `time_limit_s`, resserrer `M` ou réduire `nb_interventions` pour
  prouver l'optimum.
- **Paramètres synthétiques.** Durées, priorités (risque), échéances (`delai_max_h = 6 h`) et
  vitesse nautique (15 km/h) sont des hypothèses de démonstration, pas des données officielles.
- **Équipes.** Elles sont réparties à tour de rôle sur les bases, sans compétences réelles
  autres que « nautique ».
- **`interventions.csv`.** Il décrit uniquement la ville fictive ; il doit être régénéré si
  `nodes.csv` ou les règles d'échéance changent, ou remplacé par des données de terrain.

# Module M6 — Production d'énergie de crise (PL)

**Auteur :** Youssef · **Détail complet (modèle, résultats, analyse) :** [`report/m6_energie.md`](report/m6_energie.md)

## Objectif

Quand la crue coupe une partie du réseau, M6 décide combien chaque source produit à chaque période (12 périodes de 2 h) pour alimenter les sites critiques (hôpital, centre de commandement, pompage, abris) et limiter le délestage. Il fournit `puissance_dispo` à M7.

Notion du cours : **problème de production multi-périodes** (CH2). C'est un PL : pas de variable binaire.

## Fichiers M6

| Fichier | Rôle |
|---|---|
| `modules/m6_energie/model.py` | Formule et résout le PL avec Gurobi (`solve`), répartit la puissance entre les postes. |
| `app/pages/6_Energie.py` | Page Streamlit : scénarios S0, S2, S4, budget, batteries, KPI, production et délestage. |
| `app/pages/10_Dashboard.py` | Tableau de bord de la chaîne, lié à la dernière exécution de l'accueil. |
| `core/kpi.py`, `core/export.py` | KPI du tableau de bord et exports Excel et CSV. |
| `scripts/make_mocks_m6.py` | Génère les données `data/mocks/m6_*.csv`. |
| `tests/test_m6_model.py` | 8 tests : solution optimale et contrat, sites critiques, budget, postes réels, panne du réseau, coût du carburant. |

## Formulation

Ensembles : sources `G`, sites `L`, périodes `T = {1..12}`, `Δ = 2 h`.
Variables continues : `p(g,t)` production, `e(l,t)` délestage, `ch(t)` et `dis(t)` batteries, `s(t)` stock.

```text
min  Σ Δ·coût(g)·p(g,t)  +  Σ Δ·pénalité(l)·e(l,t)
s.c. p(g,t) ≤ capacité(g,t)
     e(l,t) ≤ demande(l,t) ;  e(l,t) = 0 si site critique
     Σg p(g,t) + dis(t) − ch(t) ≥ Σl (demande(l,t) − e(l,t))
     s(t) = s(t−1) + Δ·(ch(t) − dis(t)) ;  0 ≤ s ≤ S_max ;  0 ≤ ch, dis ≤ P_bat
     Σ Δ·coût(g)·p(g,t) (sources carburant) ≤ B_energie
```

Le bilan utilise « ≥ » : le surplus de production n'est pas utile, et « = » rendrait le problème infaisable quand la production dépasse la demande.

## Entrées et interface

- **Entrées** : `B_energie` venant de M1 (200 000 DT par défaut), `m6_sources.csv`, `m6_capacites.csv`, `m6_sites.csv`, `m6_demande.csv`.
- **Paramètres** : `S_max_kwh` (300), `P_bat_kw` (100), `S0_kwh` (0).

```python
from modules.m6_energie.model import solve
res = solve({}, {"budgets": {"B_energie": 200000}}, {})
res["outputs"]["production"]        # source, periode, kw
res["outputs"]["puissance_dispo"]   # poste, periode, kw_dispo  -> M7
res["outputs"]["delestage"]         # site, periode, kwh
```

## Résultats (S0, données mock)

Statut `optimal`, coût total 588 DT, aucun délestage : la capacité suffit. Pour observer du délestage, réduire la capacité du groupe dans `scripts/make_mocks_m6.py`.

## Tests et page

```bash
python -m pytest -q tests/test_m6_model.py
python -m streamlit run app/Home.py   # puis la page « 6 Energie »
```
> **Identifiants :** les mocks utilisent `S01` à `S06` (même format que `m2_sites.csv`). Avec les vraies données, les postes suivront le format de `core/contracts.py` : `S0001` pour un site, ou un nœud `N2323`, avec la correspondance dans `data/base/nodes.csv`.

# Module M8 — Théorie des graphes : réseau routier inondé (Dijkstra, BFS, PLNE)

**Auteur :** Nour · **Détail complet (définitions, trace de Dijkstra, preuve, résultats, limites) :** [`report/m8_evacuation.md`](report/m8_evacuation.md)

## Objectif

L'inondation coupe ou ralentit des routes. M8 représente la ville comme un **graphe
orienté pondéré** et en tire ce dont les autres modules ont besoin :

- les **temps et distances de trajet** entre tous les lieux, malgré l'eau (→ M3, M4, M5, M7) ;
- les **zones isolées**, coupées du centre de commandement (→ M3, M4, M7) ;
- pour chaque zone, l'**abri le plus proche** et l'itinéraire d'évacuation (page 8, KPI des scénarios).

M8 tourne en premier, juste après M1 : sans lui, il n'y a ni bases, ni tournées, ni planning.

Notions : graphe, plus court chemin (**Dijkstra**, codé à la main avec `heapq`),
connexité (**BFS**), et le même plus court chemin écrit en **PLNE** et résolu par Gurobi
pour faire le lien avec le CH3.

## Fichiers M8

| Fichier | Rôle |
|---|---|
| `modules/m8_evacuation/graphe.py` | Construit le graphe inondé (dictionnaire d'adjacence) : routes ralenties ou coupées. |
| `modules/m8_evacuation/dijkstra.py` | Dijkstra (file de priorité `heapq`) et reconstruction du chemin. |
| `modules/m8_evacuation/bfs.py` | Parcours en largeur (zones atteignables). |
| `modules/m8_evacuation/plne.py` | Plus court chemin en PLNE (Gurobi), relaxation linéaire, comparaison avec Dijkstra. |
| `modules/m8_evacuation/model.py` | `solve()` : temps, chemins, zones isolées, abris, vérification PLNE, KPI. |
| `modules/m8_evacuation/carte.py` | Carte Folium : routes inondées, routes coupées, itinéraires, abris. |
| `modules/m8_evacuation/importation.py` | Vérifie et complète les fichiers importés sur la page 8 (lieux, routes). |
| `app/pages/8_Evacuation.py` | Page Streamlit : données (Tunisie, ville fictive ou **vos fichiers** CSV / Excel / JSON), paramètres de crue, KPI, carte, trajet avant/après, abris, export Excel. |
| `tests/test_m8_model.py`, `test_m8_plne.py`, `test_m8_import.py`, `test_page_m8.py` | 51 tests (modèle, PLNE, import, page). |
| `report/m8_evacuation.md` | Chapitre du rapport. |

M8 n'a pas de fichier de données propre : il lit `data/base/nodes.csv` et
`data/base/roads.csv` (ou la ville fictive `data/mocks/nodes.csv`, `roads.csv`).
Sur la page 8, **« Importer vos fichiers »** accepte deux fichiers CSV, Excel ou JSON :
les lieux (`node`, `nom`, `type`, `zone`, `population` ; facultatif : `site`, `lat`, `lon`,
`risque`) et les routes (`origine`, `destination`, `temps_min`, `distance_km` ; facultatif :
`inondee`, `bidirectionnel`). Les deux fichiers de la ville fictive sont téléchargeables
comme modèles. Une colonne facultative absente reçoit une valeur neutre, signalée à l'écran ;
une erreur (temps négatif, aucune zone, identifiants en double ou sans route) est expliquée.

## Données d'entrée

| Entrée | Colonnes utilisées | Utilisation |
|---|---|---|
| `nodes` (lieux sélectionnés, ex. un gouvernorat) | `node`, `nom`, `type`, `zone`, `site`, `population` | paires de lieux, centre de commandement (zone la plus peuplée), abris |
| `roads` (réseau **complet**) | `origine`, `destination`, `temps_min`, `distance_km`, `inondee`, `bidirectionnel` | arcs du graphe ; une route à double sens donne deux arcs |
| `nodes_reseau` (facultatif) | `node`, `risque` | risque des deux bouts de chaque route, pour `risque_coupure` |

Le réseau routier n'est **jamais filtré** par gouvernorat : un trajet entre deux zones
de Tunis peut passer par l'Ariana. Seuls les lieux (paires de départ et d'arrivée) sont
filtrés. Sur Tunis : graphe de **2 538 nœuds et 12 852 arcs**, 40 zones et 8 sites.

## Modélisation

**Graphe** `G = (V, A)` : `V` = zones, sites et carrefours ; un arc `u → v` par sens de
circulation, pondéré par son temps de parcours (min). L'inondation agit sur les arcs
`inondee = 1` :

| Paramètre | Effet |
|---|---|
| `facteur_inondation` (1,5) | temps d'un arc inondé × facteur (route ralentie) |
| `routes_coupees` (False) | `True` : **tous** les arcs inondés sont supprimés |
| `risque_coupure` (None) | ex. `10` : un arc inondé est supprimé seulement si ses **deux bouts** ont un risque ≥ 10 ; les autres sont ralentis. Prime sur `routes_coupees`. |

**Plus courts chemins.** Dijkstra est lancé depuis chaque lieu sélectionné :
complexité `O((|V| + |A|) log |V|)` par source. Une paire absente de `temps` = aucune route.

**Zones isolées.** Une équipe doit pouvoir **aller** dans la zone depuis le centre **et en
revenir**. On fait deux BFS depuis le centre : sur le graphe (zones atteignables) et sur
le graphe inversé (zones qui peuvent rejoindre le centre). Une zone est isolée si elle
manque à l'un des deux.

**Vérification en PLNE** (pour les `paires_plne` trajets les plus longs depuis le centre) :

```
variables    x(u,v) ∈ {0, 1}          1 si l'arc u → v est emprunté
objectif     min Σ temps(u,v) · x(u,v)
contraintes  Σ x(n,v) − Σ x(u,n) = 1 si n = o ; −1 si n = d ; 0 sinon   (pour tout nœud n)
```

La relaxation linéaire (`0 ≤ x ≤ 1`) donne déjà une solution entière : la matrice
d'incidence nœuds-arcs est totalement unimodulaire. La licence gratuite de Gurobi
limitant le modèle à 2 000 variables, il est résolu sur un sous-graphe (≤ 1 800 arcs)
qui contient le chemin de Dijkstra : l'optimum est donc le même que sur le graphe complet.

**Abris.** Pour chaque zone, le site le plus rapide à rejoindre (sens zone → abri). Par
défaut, seuls les sites qui peuvent accueillir des évacués (hôpitaux, centres de santé,
protection civile, casernes…), reconnus par leur nom (`abris_par_type`) : 185 sites sur
216. `abris="tous"` ou une liste d'identifiants pour choisir. Un site de
`sites_inondes` (scénario S5) n'est jamais un abri.

## Interface d'appel et sorties

```python
from core.pipeline import charger_donnees
from modules.m8_evacuation.model import solve

data = charger_donnees("Tunis")          # nodes, roads, nodes_reseau
res = solve(data, {}, {"risque_coupure": 10, "facteur_inondation": 2.0})
res["outputs"]["temps"]     # origine, destination, temps_min, distance_km  -> M3, M4, M5, M7
res["outputs"]["chemins"]   # origine, destination, chemin ("N0001>N0420>...")
res["outputs"]["isolees"]   # zone                                          -> M3, M4, M7
```

`upstream` n'est pas utilisé (M8 n'a pas de module amont). `params` : voir
`PARAMS_DEFAUT` dans `model.py` (`facteur_inondation`, `routes_coupees`,
`risque_coupure`, `centre_node`, `paires_plne`, `abris`, `sites_inondes`).
`check_outputs("m8", outputs)` vérifie le contrat. `status` vaut toujours `optimal`
(Dijkstra est exact) et `objective` vaut `None` (un problème par paire, pas un objectif unique).

Tables affichées : `temps`, `chemins`, `accessibilite`, `abris`, `verification_plne`.
KPI principaux : `nb_routes_coupees`, `nb_zones_isolees`, `nb_paires_reliees`,
`temps_moyen_min`, `temps_max_min`, `temps_moyen_abri_min`, `nb_zones_sans_abri`,
`verification_plne`.

## Résultats

| | Ville fictive (S0) | Tunis S0 | Tunis S1 | Tunis S1 « tout couper » |
|---|---|---|---|---|
| Routes inondées : traitement | 3, ralenties × 1,5 | 2 217, ralenties × 1,5 | 484 coupées, autres × 2 | 2 217 coupées |
| Zones isolées | 0 / 8 | 0 / 40 | **12 / 40** | 35 / 40 |
| Trajets possibles | 182 | 2 256 | 1 260 | 186 |
| Temps moyen / maximal | 22,5 / 50,0 min | 19,4 / 58,2 min | 27,6 / 79,4 min | 9,0 / 32,6 min |
| Temps moyen jusqu'à l'abri | 7,0 min | 14,7 min | 19,3 min | 9,8 min |
| Vérification PLNE | mêmes temps, relaxation entière | idem | idem | idem |
| Temps de calcul | 0,1 s | 0,7 s | 0,4 s | 0,1 s |

En « tout couper », le temps moyen **baisse** : les trajets devenus impossibles ne sont
plus comptés. Le temps moyen se lit donc toujours avec le nombre de zones isolées (voir
le rapport, §8.2, qui explique aussi pourquoi S1 a été redéfini).

## Scénarios

| Scénario | Paramètres M8 | Effet sur Tunis |
|---|---|---|
| S0 — référence | aucun (`facteur_inondation` 1,5) | 0 zone isolée |
| S1 — crue centennale | `{"m8": {"risque_coupure": 10, "facteur_inondation": 2.0}}` | 12 zones isolées, temps moyen +42 % |
| S5 — base inondée | `S0050` interdit dans M3 et M7, inondé dans M8 | aucun effet sur M8 : S0050 n'est l'abri d'aucune zone (temps moyen jusqu'à l'abri 14,7 min, comme en S0). Si l'abri principal S0051 était inondé, ses 18 zones iraient surtout vers S0050 (14,7 → 15,2 min) |

Pour S5, il suffit d'interdire le site dans M3 : `fusionner_params` (`core/pipeline.py`)
recopie `m3.sites_interdits` dans `m8.sites_inondes`, pour que M8 n'envoie plus d'évacués
vers une base que M3 a fermée. Un scénario peut tout de même fixer `m8.sites_inondes`
lui-même (c'est le cas de `S5.json`). Les identifiants de sites dépendent du gouvernorat (S0050 est à Tunis) ; un site
hors du gouvernorat est ignoré.

## Tests et page

```bash
python -m pytest -q tests/test_m8_model.py tests/test_m8_plne.py tests/test_m8_import.py tests/test_page_m8.py
python -m streamlit run app/Home.py   # puis la page « M8 · Réseau routier inondé »
```

Les tests vérifient : Dijkstra (sur Tunis) et le BFS contre `networkx`, les mêmes temps que la matrice provisoire de M3,
la trace à la main du rapport, les routes coupées et ralenties, les zones isolées avec
une route à sens unique, l'égalité PLNE = Dijkstra et la relaxation entière, le contrat
de sortie, les abris (le plus proche, choix par type, site inondé), la cohérence de S5
entre M3 et M8, l'import de fichiers (CSV, Excel, JSON, erreurs expliquées), et la page Streamlit (`AppTest`), y compris le démarrage sur le scénario lancé depuis l'accueil.













