# Architecture de l'application

**Responsable :** Nour (architecture, contrat d'interface, orchestrateur) · captures d'écran de l'IHM : Alaa
**Code :** `core/contracts.py` (contrat), `core/pipeline.py` (orchestrateur), `core/loader.py` (données), `core/maps.py` (cartes), `app/` (IHM) · **Tests :** `tests/test_pipeline.py`

## 1. Vue d'ensemble

L'application est découpée en **trois couches**, qui ne communiquent que par des formats fixés à l'avance :

![Les trois couches de l'application](images/architecture_couches.png)

*Figure : Les trois couches de l'application. (Source modifiable : `images/architecture_couches.mmd`.)*

- **Données** (`data/`) : fichiers CSV et JSON, rien n'est codé en dur dans les modèles.
- **Modèles** (`modules/`) : un dossier par module, chacun avec un `model.py` qui expose **une seule fonction**, `solve`.
- **IHM** (`app/`) : une page Streamlit par module, qui appelle `solve` du module (ou toute la chaîne via le pipeline) et affiche les résultats.

Ce découpage permet à huit personnes de travailler **en parallèle** : chacun code son module contre le contrat, sans attendre les autres, en utilisant des données fictives (mocks) à la place des sorties des modules amont.

## 2. Interconnexion des modules

Le scénario central est une **inondation majeure**. Chaque module traite une partie de la crise et transmet ses résultats aux suivants :

![Interconnexion des 8 modules : chaque flèche porte le nom de la sortie transmise](images/architecture_interconnexion.png)

*Figure : Interconnexion des 8 modules : chaque flèche porte le nom de la sortie transmise. (Source modifiable : `images/architecture_interconnexion.mmd`.)*

| Module | Rôle dans la crise | Classe | Reçoit | Transmet |
|---|---|---|---|---|
| M1 | répartir le budget de préparation | PL | — | `budgets` → M2, M3, M6, M7 ; `allocation` |
| M8 | temps de trajet et zones coupées sur le réseau inondé | graphes + PLNE | — | `temps` → M3, M4, M5, M7 ; `chemins` ; `isolees` → M3, M4, M7 |
| M2 | placer les capteurs d'inondation | PLNE | `budgets` | `capteurs` ; `couverture` → M3, M4 |
| M3 | ouvrir les bases de secours, réseau radio | PLNE + Kruskal | `budgets`, `temps`, `isolees`, `couverture` | `bases`, `affectation` → M4, M5, M7 ; `liaisons_radio` |
| M4 | ordonnancer les interventions des équipes | PLM | `temps`, `isolees`, `couverture`, `bases`, `affectation` | `planning` |
| M6 | produire l'énergie, délester si besoin | PL | `budgets` | `production`, `puissance_dispo` → M7, `delestage` |
| M5 | tournées de ravitaillement | PLNE | `temps`, `bases`, `affectation` | `tournees`, `conso` → M7 |
| M7 | placer les bornes de recharge des véhicules | PLM | `budgets`, `temps`, `isolees`, `bases`, `puissance_dispo`, `conso` | `stations`, `plan_recharge` |

**Ordre d'exécution : M1 → M8 → M2 → M3 → M4 → M6 → M5 → M7.** C'est un ordre topologique du graphe ci-dessus : chaque module tourne après tous ceux dont il lit les sorties. M1 et M8 n'ont pas d'entrée amont et passent en premier ; M7 lit les sorties de M3, M5, M6 et M8 et passe en dernier.

Les trois classes de modèles demandées apparaissent : **PL** (M1, M6), **PLNE** (M2, M3, M5, vérification de M8), **PLM** (M4, M7), et la **théorie des graphes** (M8 : Dijkstra, BFS ; M3 : Kruskal).

## 3. Le contrat d'interface (`core/contracts.py`)

### 3.1 Une signature unique

Chaque module expose :

```python
def solve(data: dict, upstream: dict, params: dict) -> ModuleResult
```

| Argument | Contenu |
|---|---|
| `data` | tables communes de la ville : `nodes` (zones et sites), `roads` (réseau routier), `projets` (M1)… |
| `upstream` | sorties des modules déjà exécutés |
| `params` | paramètres modifiables dans l'IHM ou par un scénario (budget, `T_max`, facteur d'inondation…) |

Le résultat `ModuleResult` est un dictionnaire à cinq clés :

| Clé | Contenu |
|---|---|
| `status` | `"optimal"`, `"time_limit"` ou `"infeasible"` (le pipeline ajoute `"non_implemente"` et `"erreur"`) |
| `objective` | valeur de la fonction objectif, ou `None` |
| `tables` | tableaux à afficher dans la page du module |
| `kpis` | indicateurs pour le tableau de bord et la comparaison des scénarios |
| `outputs` | sorties transmises aux modules suivants, au format du contrat |

### 3.2 Les formats échangés

`CONTRACTS` décrit, pour chaque module, chaque sortie : ses colonnes, leur type et les modules qui l'utilisent. Avant de rendre ses résultats, chaque `solve` appelle **`check_outputs(module, outputs)`**, qui lève une erreur claire à la première différence (sortie manquante, colonne manquante ou en trop, mauvais type). Un changement de format passe obligatoirement par une modification de ce fichier, dans une pull request, en prévenant les modules qui utilisent la sortie.

### 3.3 Identifiants

Un même lieu a **deux identifiants** dans `nodes.csv` : son **nœud** dans le graphe routier (`N0001`, seul identifiant utilisé par `roads.csv`) et sa **zone** (`Z0001`) ou son **site** (`S0001`). Exemple : `N0001` = `Z0001` (Tunis). Le contrat précise lequel chaque sortie utilise : nœuds pour les temps et chemins de M8, zones pour les zones isolées, sites pour les bases de M3. Les données réelles ont des identifiants à 4 chiffres (2 298 zones locales, 216 sites), la ville fictive à 2 chiffres (`Z01`, `N01`).

### 3.4 Mocks

`data/mocks/` contient une **ville fictive** (14 lieux, 17 routes) et des sorties fictives de chaque module (`m8_temps.csv`, `m3_bases.csv`…), écrites à partir du contrat. Ils ont permis à chaque module de démarrer avant que ses modules amont existent : M3 a été développé sur `m8_temps.csv` avant que M8 soit codé, puis est passé aux vrais temps de M8 sans changement de résultat (test `test_m8_donne_les_memes_temps_que_le_provisoire_de_m3`).

## 4. L'orchestrateur (`core/pipeline.py`)

`run_pipeline(gouvernorat="Tunis", params=None)` exécute toute la chaîne et renvoie le résultat de chaque module.

![Déroulement de run_pipeline](images/architecture_pipeline.png)

*Figure : Déroulement de run_pipeline. (Source modifiable : `images/architecture_pipeline.mmd`.)*

**Étapes.**

1. **Données** (`charger_donnees`) : zones et sites du gouvernorat choisi (filtre de `core/loader.py`), réseau routier **complet** (le filtrer couperait le graphe aux limites du gouvernorat), projets de M1, et tous les nœuds du réseau (M8 en lit le risque d'inondation).
2. **Paramètres** : ceux de chaque module par défaut, complétés par ceux du scénario. Un scénario n'écrase que ce qu'il précise, par exemple `{"m8": {"risque_coupure": 10, "facteur_inondation": 2.0}}` pour la crue centennale.
3. **Exécution dans l'ordre** : chaque module reçoit `upstream` sous **deux formes à la fois**, rangé par module (`upstream["m3"]["bases"]`) et à plat (`upstream["bases"]`). Les deux marchent parce que chaque nom de sortie est unique dans le contrat ; le pipeline lève une erreur si deux modules produisent une sortie du même nom.
4. **Résumé** (`resume`) : un tableau module / statut / objectif / temps de calcul / erreur, pour l'accueil et le tableau de bord.

**Règles de cohérence entre modules.** `fusionner_params` complète les paramètres d'un scénario par les valeurs par défaut, puis applique les règles qui relient deux modules. Exemple (S5) : un site interdit dans M3 est recopié comme site inondé dans M8, pour que M8 n'envoie plus d'évacués vers une base fermée ; un scénario n'a donc qu'à écrire `{"m3": {"sites_interdits": ["S0050"]}}`.

**Un module absent ou en erreur ne bloque pas la chaîne.** Si `model.py` ne définit pas encore `solve`, le statut devient `non_implemente` ; si `solve` lève une exception, le statut devient `erreur` avec le message. Les modules suivants tournent sans ses sorties. Cela a permis d'intégrer les modules un par un, au fur et à mesure.

**Préparation propre à un module.** M5 a besoin de distances et de livraisons. Le pipeline les prépare (`_preparer_m5`) : il passe les kilomètres calculés par M8 et, avec une flotte de plusieurs véhicules, les quantités à livrer calculées par M3 (`approvisionnement_exact`). Pour la démonstration à un seul camion, il choisit la première base ouverte par M3 et des zones qui lui sont affectées et **atteignables dans les deux sens** (aller et retour, d'après les temps de M8), dans la limite de la capacité du véhicule.

**En ligne de commande :** `python -m core.pipeline Tunis` affiche le tableau résumé.

## 5. Données (`data/`, `core/loader.py`)

| Dossier | Contenu | Usage |
|---|---|---|
| `data/base/` | `nodes.csv` (2 298 zones locales et 24 lignes agrégées « Gouvernorat … », 216 sites, coordonnées, population, risque, capacités, coûts), `roads.csv` (6 426 routes, temps, distance, inondée, sens) | données « réelles » de la Tunisie |
| `data/mocks/` | ville fictive + sorties fictives de chaque module + paramètres (`m1_budget.json`, `m2_params.json`, `m7_params.json`…) | tests, développement en parallèle |
| `data/synthetic/` | portefeuille de projets de M1 (`m1_projets.csv`) et son budget, générés par `scripts/generate_m1_synthetic.py` sur les zones réelles | M1 |
| `data/scenarios/` | `S0.json` à `S5.json` : modifications de paramètres par scénario | analyse de scénarios |

**Filtre par gouvernorat.** Un modèle sur toute la Tunisie dépasserait la licence gratuite de Gurobi (2 000 variables). `core/loader.py` garde, pour un gouvernorat, au plus **40 zones**, les plus prioritaires (population × risque) dans un rayon autour de son centre, et les **8 sites candidats** les plus proches de ce centre ; 24 gouvernorats sont disponibles (plus « Grand Tunis »).

**Chargement dynamique.** Les modules lisent toujours leurs données depuis des fichiers (CSV, Excel ou JSON via `load_file`), jamais depuis des valeurs codées en dur ; les pages permettent d'importer ses propres fichiers.

**Nature des données.** Les lieux et leurs coordonnées sont réels ; le réseau routier, les populations, les risques et les coûts sont générés selon des règles simples (voir le chapitre M8, §10).

## 6. Interface (`app/`)

- **Streamlit multipage** : `app/Home.py` (accueil : choix du gouvernorat et du scénario, bouton **« Tout résoudre »** qui lance toute la chaîne, liens vers les modules) et une page par module dans `app/pages/` (`1_Budget.py` … `8_Evacuation.py`), plus `9_Scenarios.py` et `10_Dashboard.py` (indicateurs et export de toute la chaîne).
- **Structure commune d'une page** (`core/ui.py` : en-tête, indicateurs, import de fichier, export, navigation) : données → paramètres → résolution → indicateurs → carte et graphiques → tableaux et export.
- **Cartes** Folium (`core/maps.py`, partagé ; M8 a sa propre carte pour dessiner les itinéraires complets) et **graphiques** Plotly.
- **Thème commun** (`.streamlit/config.toml`) : thème sombre, une palette partagée par toutes les pages et tous les graphiques, police Overpass.
- **Export** Excel (et CSV) des résultats de chaque page.
- **Une seule exécution partagée** : « Tout résoudre » range le résultat de la chaîne dans `st.session_state["pipeline"]` (gouvernorat, scénario, paramètres, résultats). La page 8 démarre sur le même gouvernorat et les mêmes paramètres M8 ; elle signale si l'utilisateur s'en écarte, pour que les chiffres d'une page à l'autre restent cohérents.

*(Captures d'écran : section d'Alaa.)*

## 7. Organisation du code

```
smart-city-urgences/
├── app/                    IHM Streamlit
│   ├── Home.py
│   └── pages/              1_Budget.py … 10_Dashboard.py
├── core/
│   ├── contracts.py        formats échangés + check_outputs
│   ├── pipeline.py         orchestrateur (run_pipeline)
│   ├── loader.py           lecture des fichiers, filtre par gouvernorat
│   ├── maps.py             cartes Folium partagées
│   ├── ui.py               mise en page commune des pages
│   ├── kpi.py, export.py   indicateurs et export
├── modules/
│   ├── m1_budget/ … m8_evacuation/   un model.py (solve) par module
├── data/
│   ├── base/               données de la Tunisie
│   ├── mocks/              ville fictive + sorties fictives
│   ├── synthetic/          projets de M1
│   └── scenarios/          S0.json … S5.json
├── tests/                  pytest
├── report/                 chapitres du rapport (Markdown)
├── scripts/                check_gurobi.py (licence Gurobi), génération des données synthétiques
├── .streamlit/config.toml  thème de l'application
└── requirements.txt
```

## 8. Tests et méthode de travail

**186 tests** (`python -m pytest -q`) :

| Fichier | Tests | Ce qui est vérifié |
|---|---|---|
| `test_pipeline.py` | 18 | ordre d'exécution, `upstream` sous ses deux formes, un module qui plante ne bloque pas les autres, fusion des paramètres d'un scénario, règle S5 (site interdit dans M3 inondé pour M8), erreur si deux sorties ont le même nom, flottes séparées pour M5 (camions) et M7 (véhicules de secours), chaîne réelle sur Tunis |
| `test_m1_model.py`, `test_mock_m1.py` | 3 | M1 |
| `test_m2_model.py` | 1 | M2 |
| `test_m3_model.py`, `test_mock_m3.py` | 37 | M3 (PLNE, Kruskal comparé à networkx, scénarios) |
| `test_m4_model.py` | 11 | M4 |
| `test_m5_model.py`, `test_m5_flotte.py`, `test_page_m5.py` | 19 | M5 (un camion, flotte de plusieurs véhicules, page Streamlit et import) |
| `test_m6_model.py` | 5 | M6 |
| `test_m7_model.py` | 13 | M7 (contrat, charge fixe, budget, puissance, fenêtres, relaxation) |
| `test_m8_model.py`, `test_m8_plne.py`, `test_m8_import.py`, `test_page_m8.py` | 51 | M8 (Dijkstra et BFS comparés à networkx, PLNE égale à Dijkstra, abris, scénarios S1 et S5, import CSV / Excel / JSON, page Streamlit et lien avec l'accueil) |
| `test_scenarios.py` | 11 | moteur de scénarios : lecture et validation des fichiers S0 à S5, paramètres appliqués, tableau de comparaison |
| `test_home.py` | 4 | accueil : « Tout résoudre » applique tout le scénario, facteurs compris (S3 : budget × 0,8), description du scénario affichée |
| `test_pages_type.py` | 13 | pages M1, M2, M5, M6 et M7 : structure commune, indicateurs, import, export, avertissement si un paramètre change, affichage des cartes |

**Méthode.** Le code est sur GitHub ; chaque membre travaille sur sa branche, et **chaque pull request est relue par un autre membre avant d'être fusionnée**. Personne ne pousse directement sur `main`. Les tests sont relancés avant chaque fusion.

## 9. État de la chaîne

Vérification du 8 décembre (`main`) : les **six scénarios** de `data/scenarios/` lancés sur Tunis avec `core/scenarios.lancer_tous` (toute la chaîne × 6, en 69 s).

| Module | S0 à S5 |
|---|---|
| M1, M8, M2, M3, M6, M5, M7 | `optimal` dans les six scénarios |
| M4 | `time_limit` dans les six : une solution réalisable est trouvée, mais Gurobi ne prouve pas son optimalité avant la limite de temps |

Aucun module en erreur. Chaque scénario agit bien là où il le doit :

| Scénario | Effet principal mesuré |
|---|---|
| S1 crue centennale | M8 : 484 routes coupées, 12 zones isolées ; M3 : temps de réponse moyen 15,6 → 20,2 min ; M4 : 19 interventions, 14 en retard (7 en S0) |
| S2 panne de la centrale | M6 : 260 kWh délestés (aucun critique), coût de l'énergie 588 → 9 496 DT |
| S3 budget −20 % | M1 : 800 000 DT ; M3 : 1 base au lieu de 3, vivres non livrés 93 → 413 t ; M7 : 1 borne au lieu de 3 |
| S4 carburant +30 % | M7 : coût de la recharge 56 274 → 56 301 DT (M6 ne lit pas encore le prix du carburant, voir `S4.json`) |
| S5 base S0050 inondée | M3 : coût des bases 285 000 → 276 000 DT, vivres non livrés 93 → 108 t ; M8 : aucun effet (S0050 n'est l'abri d'aucune zone) |

## 10. Choix d'architecture

| Choix | Pourquoi |
|---|---|
| Une seule signature `solve(data, upstream, params)` | n'importe quel module peut être appelé par le pipeline, une page ou un test de la même façon |
| Contrat écrit dans un fichier Python, vérifié à l'exécution | une erreur de format est détectée dans le module qui la produit, pas trois modules plus loin |
| Mocks écrits à partir du contrat | huit personnes travaillent en parallèle sans attendre les modules amont |
| Un module absent ne bloque pas la chaîne | intégration progressive ; l'IHM reste utilisable même si un module manque |
| `upstream` rangé par module et à plat | chaque module lit ses entrées comme il préfère, sans adaptateur |
| Réseau routier complet, lieux filtrés par gouvernorat | modèles de taille raisonnable (licence Gurobi) sans couper le graphe routier |
| Paramètres de scénario fusionnés avec les valeurs par défaut | un scénario ne décrit que ce qui change (quelques lignes de JSON) |
