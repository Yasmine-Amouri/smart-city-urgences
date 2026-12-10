# Smart City — Gestion des urgences en cas d’inondation

## Résumé

Ce projet développe une application d’aide à la décision pour préparer une ville à une inondation majeure et organiser les moyens pendant la crise. Huit modules de recherche opérationnelle traitent le budget, le réseau routier, les capteurs, les bases, les interventions, l’énergie, les tournées et la recharge. Ils sont reliés par des contrats de données communs et exécutés depuis une interface Streamlit.

Le dépôt combine des coordonnées et des noms de lieux tunisiens avec des données opérationnelles en partie synthétiques. En particulier, les coûts et scores de projets de M1 sont des hypothèses de démonstration. Les résultats illustrent le fonctionnement des modèles; ils ne constituent pas un plan opérationnel validé par des autorités.

## 1. Contexte et objectif

Une inondation peut ralentir ou couper des routes, isoler des zones, interrompre l’alimentation électrique et augmenter les délais d’intervention. Les décisions sont liées : les routes calculées par M8 influencent les bases de M3 et les tournées de M5; le budget réparti par M1 limite plusieurs modules; l’énergie de M6 conditionne la recharge organisée par M7.

La question étudiée est la suivante : **comment coordonner, sous des contraintes de budget, de capacité et de temps, les moyens de préparation et d’intervention d’une ville confrontée à une inondation?** Le projet y répond par des modèles distincts, dont les sorties sont transmises à leurs modules aval.

## 2. Organisation du dépôt

| Chemin | Contenu |
|---|---|
| `app/Home.py`, `app/pages/` | Accueil Streamlit et pages Budget, Capteurs, Bases, Ordonnancement, Tournées, Énergie, Recharge, Évacuation, Scénarios et Tableau de bord. |
| `modules/m1_budget/` … `modules/m8_evacuation/` | Modèles d’optimisation et algorithmes de chaque module. |
| `core/contracts.py` | Structure `ModuleResult`, colonnes, unités et vérification des sorties échangées. |
| `core/loader.py` | Chargement CSV, Excel et JSON, filtrage régional et validation de colonnes. |
| `core/pipeline.py` | Orchestration de la chaîne et préparation des entrées propres à M5/M7. |
| `core/scenarios.py` | Lecture des scénarios, modification des paramètres et comparaison des indicateurs. |
| `core/maps.py`, `core/ui.py` | Carte Folium réutilisable et composants d’interface communs. |
| `data/base/` | Nœuds et routes du réseau tunisien utilisé dans les études régionales. |
| `data/mocks/` | Petite ville fictive et fichiers d’essai, utilisés par plusieurs pages et tests. |
| `data/synthetic/` | Portefeuille M1 généré à partir des zones de `data/base/nodes.csv`. |
| `data/scenarios/S0.json` … `S5.json` | Paramètres des six scénarios étudiés. |
| `tests/` | Tests des modèles, contrats, pages et pipeline. |
| `report/` | Chapitres par module, schémas, captures et présent rapport. |

## 3. Installation et lancement

Python 3.11 est l’environnement de référence. Gurobi et `gurobipy` sont nécessaires pour résoudre les modèles; le fonctionnement dépend aussi d’une licence utilisable avec la taille des instances.

Les dépendances du fichier `requirements.txt` couvrent notamment pandas et openpyxl pour les données, Streamlit et Plotly pour l’interface, Folium et streamlit-folium pour les cartes, NetworkX pour les graphes, ainsi que pytest pour les tests.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/check_gurobi.py
python -m pytest -q
python -m streamlit run app/Home.py
```

Dans l’application, choisir un gouvernorat et un scénario sur l’accueil, puis lancer **Tout résoudre** pour exécuter la chaîne. Les pages des modules permettent aussi d’examiner leurs entrées et leurs résultats individuellement. Pour une étude régionale depuis le terminal :

```bash
python -m core.pipeline Tunis
```

Le rapport de test doit être régénéré sur l’environnement de livraison : les commandes ci-dessus décrivent les vérifications à effectuer et ne signifient pas que les tests ont été relancés pour cette version du rapport.

## 4. Données et périmètre

`nodes.csv` contient des lignes de types différents : des zones locales, des agrégats administratifs de type « Gouvernorat … » et des sites candidats. Le chargeur régional exclut les agrégats, sélectionne au plus 40 zones prioritaires et jusqu’à 8 sites proches du centre choisi. Les 40 zones ne sont donc pas des gouvernorats; ce sont les zones locales retenues pour une exécution régionale. Les routes restent chargées sur le réseau complet afin que les chemins ne soient pas artificiellement coupés aux limites du gouvernorat.

Les identifiants ne sont pas interchangeables. Dans `nodes.csv`, une ligne de lieu associe un identifiant de graphe `N…` à une zone `Z…` ou à un site `S…`. Les routes et les chemins de M8 utilisent les nœuds; les affectations utilisent les zones; les sites de capteurs, de bases et de recharge utilisent les sites. Les fichiers mock conservent des identifiants plus courts (`N01`, `Z01`, `S01`).

Les noms et coordonnées des lieux sont géographiques. Plusieurs attributs opérationnels du réseau — notamment population, risque, demande, capacités et coûts — sont synthétiques ou construits pour le projet. Le portefeuille M1 contient 11 490 projets candidats : cinq catégories pour chacune des 2 298 zones locales présentes dans le jeu. La page Budget et le pipeline filtrent ce portefeuille sur les zones de leur extraction régionale. Les catégories sont `capteurs`, `bases`, `energie`, `recharge` et `protection`.

Le script `scripts/generate_m1_synthetic.py` reprend pour chaque zone son identifiant, sa population et son risque; il calcule ensuite des coûts et des scores déterministes à partir d’hypothèses par catégorie. Ces montants ne sont pas des prix observés. De même, le score `reduction_risque` est un indicateur synthétique d’impact relatif, et non une mesure documentée de baisse de probabilité ou de dommages. Le budget et ses planchers/plafonds sont aussi des paramètres de démonstration.

## 5. Architecture logicielle et contrats

Chaque modèle expose une fonction de forme commune :

```python
solve(data: dict, upstream: dict, params: dict) -> ModuleResult
```

`data` fournit les tables communes, `upstream` les sorties déjà calculées, et `params` les réglages du modèle ou du scénario. `ModuleResult` est un dictionnaire typé de cinq champs : `status`, `objective`, `tables`, `kpis` et `outputs`. Le type `TypedDict` sert à préciser la forme attendue; le résultat reste un dictionnaire Python ordinaire. `check_outputs()` vérifie les colonnes et les types des sorties contractuelles avant leur transmission.

Le pipeline fournit les sorties amont à la fois sous forme groupée (`upstream["m3"]["bases"]`) et à plat (`upstream["bases"]`). Un module absent ou en erreur est signalé dans son résultat; le pipeline tente de poursuivre la chaîne, ce qui permet de diagnostiquer un maillon sans masquer son statut.

```mermaid
flowchart LR
  M1[M1 Budget] --> M8[M8 Réseau inondé]
  M1 --> M2[M2 Capteurs]
  M8 --> M2
  M1 --> M3[M3 Bases et radio]
  M8 --> M3
  M2 --> M3
  M3 --> M4[M4 Ordonnancement]
  M8 --> M4
  M2 --> M4
  M1 --> M6[M6 Énergie]
  M3 --> M5[M5 Tournées]
  M8 --> M5
  M1 --> M7[M7 Recharge]
  M3 --> M7
  M5 --> M7
  M6 --> M7
  M8 --> M7
```

L’ordre exécuté est **M1 → M8 → M2 → M3 → M4 → M6 → M5 → M7**. Il tient compte des dépendances : par exemple M2 reçoit le budget des capteurs; M3 reçoit les temps de M8, la couverture de M2 et son budget; M7 est placé en dernier car il reçoit les budgets, les bases, la disponibilité électrique et la consommation des tournées.

| Module | Modèle et rôle | Entrées / sorties principales |
|---|---|---|
| **M1 — Budget** | PL. Choisit une fraction continue de financement par projet pour maximiser le score total sous un budget, des enveloppes par catégorie et un plancher pour chaque zone prioritaire. | Projets et paramètres → `budgets` vers M2/M3/M6/M7 et détail `allocation`. La catégorie `protection` est conservée dans l’allocation, mais aucun budget de protection n’est transmis par le contrat actuel. |
| **M8 — Réseau inondé** | Graphes et vérification par PLNE. Modélise les routes orientées, ajuste ou supprime les arcs affectés, calcule des plus courts chemins par Dijkstra et détecte les zones isolées par BFS. | Routes et nœuds → `temps`, `chemins`, `isolees`. Les temps sont en minutes, distances en kilomètres. |
| **M2 — Capteurs** | PLNE de couverture maximale. Choisit des sites de capteurs afin de couvrir la population pondérée par le risque, sous budget et limites du modèle. | Budget M1 et zones/sites → `capteurs`, `couverture` vers M3 et M4. |
| **M3 — Bases et radio** | PLNE pour choisir les bases, affecter les zones et traiter les limites de temps/capacité; Kruskal construit un arbre couvrant radio de coût minimal. | Budget M1, couverture M2, temps et isolement M8 → `bases`, `affectation`, `liaisons_radio`. |
| **M4 — Ordonnancement** | PLM à variables binaires et continues. Affecte les interventions aux équipes et choisit leur ordre afin de limiter les retards pondérés, en respectant compétences et précédences. | Informations de M2/M3/M8 → `planning`. |
| **M6 — Énergie** | PL multi-périodes. Choisit les productions et les échanges avec les batteries, tout en pénalisant le délestage et en protégeant les charges critiques. | Budget énergie et données de production/demande → `production`, `puissance_dispo`, `delestage`. |
| **M5 — Tournées** | PLNE de routage. Minimise la distance de tournée, respecte les arcs disponibles, la charge utile et l’élimination des sous-tours (MTZ); une version flotte est également présente. | Bases/affectations de M3, chemins/distances de M8, demandes → `tournees`, `conso` vers M7. |
| **M7 — Recharge** | PLM. Décide les stations, nombres de bornes et plans de recharge sous contraintes de budget, capacité, accès et puissance disponible. | Budget M1, M3/M5/M6/M8 → `stations`, `plan_recharge`. |

## 6. Le modèle M1 en détail

Pour chaque projet candidat `j`, le modèle choisit `x_j ∈ [0,1]`, la fraction financée de son coût complet `w_j`. Le montant alloué est `w_j x_j`. Le score `v_j` est le score synthétique associé au financement complet; l’objectif maximise `Σ v_j x_j`. Le même coefficient représente la part financée dans le coût comme dans le bénéfice, ce qui suppose une réalisation proportionnelle et fractionnable des projets. C’est une hypothèse du modèle, à confronter à la réalité si les projets sont indivisibles.

Les contraintes sont :

```text
Σ_j w_j x_j ≤ budget total
minimum_c ≤ Σ_(j de catégorie c) w_j x_j ≤ maximum_c
Σ_(j dans zone z) w_j x_j ≥ plancher, pour chaque zone déclarée prioritaire
0 ≤ x_j ≤ 1
```

Les projets appartiennent à une catégorie et à une zone. Le seuil de risque par défaut est 9 sur l’échelle synthétique du fichier de zones; les zones retenues au-dessus du seuil sont transmises à M1 par la page/pipeline. Le modèle fixe `Method = 1` pour sélectionner le simplexe dual de Gurobi. Comme variables, objectif et contraintes sont linéaires et les variables continues, M1 est un programme linéaire.

Les minima catégoriels empêchent qu’une catégorie soit entièrement écartée; les maxima évitent qu’elle absorbe une part supérieure au plafond. Leur somme n’a pas besoin d’être égale au budget total : l’inégalité globale impose seulement de ne pas le dépasser. Les valeurs du JSON sont des hypothèses choisies pour garder l’instance de démonstration réalisable, et non des normes budgétaires officielles.

## 7. Scénarios et résultats

`data/scenarios/` contient les six scénarios S0 à S5. `core/scenarios.py` valide leurs JSON, applique les paramètres et facteurs, exécute un ou plusieurs pipelines, puis prépare les indicateurs et écarts par rapport à S0. S3 réduit effectivement le budget M1 par un facteur de 0,8; les budgets par catégorie en découlent et se transmettent aux modules consommateurs. S5 synchronise aussi la fermeture d’un site entre M3 et M8, sauf si le scénario spécifie explicitement une liste différente de sites inondés.

| Scénario | Modification représentée |
|---|---|
| S0 | Référence, paramètres de base. |
| S1 | Crue plus sévère : certaines routes entre lieux de risque maximal sont coupées, les autres routes inondées ralenties; davantage d’interventions. |
| S2 | Indisponibilité de la source réseau de M6. |
| S3 | Budget M1 réduit de 20 %. |
| S4 | Coûts de déplacement/recharge augmentés; le JSON prévoit aussi un facteur de coût carburant pour M6. **Le fichier de scénario indique que M6 ne lit pas encore ce facteur.** |
| S5 | Site de secours interdit dans M3/M7 et retiré des abris de M8. |

Des analyses par module sont présentes dans `report/m2_capteurs_synthese.md`, `report/m3_bases.md`, `report/m5_tournees.md`, `report/m6_energie.md`, `report/m7_recharge.md` et `report/m8_evacuation.md`. Elles mêlent résultats de la ville fictive et résultats régionaux; leurs chiffres dépendent des données, paramètres, version et solveur indiqués dans chaque chapitre. Ils ne sont pas regroupés ici comme une campagne de résultats nouvellement vérifiée.

### Éléments restant à finaliser

- **Page de comparaison des scénarios :** `app/pages/9_Scenarios.py` est vide dans la version examinée. Le moteur `lancer_tous()` et les fonctions `comparer()`/`statuts()` existent, mais l’interface qui présente les comparaisons reste à faire. C’est un élément important à compléter avant de présenter l’analyse des scénarios comme entièrement livrée.
- **Rapport consolidé des scénarios :** les résultats et commentaires existent de manière dispersée et à des commits différents. Après achèvement de la page et stabilisation des modèles, relancer S0–S5 sur le même gouvernorat, enregistrer versions/statuts et résoudre les éventuels échecs avant de figer les tableaux finaux.
- **M1 :** les projets, prix et impacts restent synthétiques; le rapport ne doit pas les présenter comme des mesures réelles de réduction du risque.
- **M6 et cohérence des identifiants :** le rapport M6 décrit des données mock. Les sources et sites de ce jeu doivent être raccordés à des identifiants cohérents avec l’extrait régional pour interpréter l’effet de M6 sur M7.
- **Chapitres de rapport :** le dépôt contient des chapitres pour plusieurs modules, mais aucun chapitre dédié à M1 ni à M4. Le présent rapport résume M1; le chapitre M4 et les contributions détaillées de chaque module sont à compléter ou à valider par leurs responsables.
- **Captures de l’IHM :** les captures existantes couvrent plusieurs pages, notamment Budget et Capteurs; elles doivent être rafraîchies avec l’exécution finale si les pages changent.

## 8. Vérification

Les tests sont regroupés dans `tests/`; ils couvrent les modèles, formats contractuels, comportements des pages et exécution du pipeline. La vérification complète recommandée est `python -m pytest -q`. Le script `scripts/check_gurobi.py` distingue le test d’une petite instance du contrôle optionnel d’une licence capable de traiter plus de 2 000 variables (`--require-large`). Les résultats de tests et de solveur à joindre au rendu devront correspondre à l’environnement final.

## Conclusion

Le projet met en place une chaîne de décision cohérente autour d’une inondation : les modèles ne sont pas seulement juxtaposés, ils échangent budgets, couvertures, chemins, affectations, plans de production et besoins de recharge selon un contrat commun. L’architecture permet de comparer plusieurs situations et de visualiser les résultats dans Streamlit.

La portée des conclusions reste limitée par le caractère synthétique de plusieurs données, surtout pour M1, et par les intégrations encore incomplètes signalées ci-dessus. La prochaine étape est de terminer l’interface de comparaison, de rejouer les six scénarios après stabilisation de tous les modules, puis de mettre à jour les tableaux, captures et tests du rapport final.
