# Changements du rapport final

Ce document résume les différences entre la version précédente du rapport (28 pages, commit `8473363`) et la version finale (`rapport_final_rop.pdf`, 59 pages). La section 1 compare ces deux versions ; les sections 2 à 4 détaillent les modifications apportées depuis la version intermédiaire de 52 pages.

Le contenu du rapport a été rédigé à partir des fiches de chaque module (`report/m1_budget.md`, `m2_capteurs_synthese.md`, `m3_bases.md`, `m4.md`, `m5_tournees.md`, `m6_energie.md`, `m7_recharge.md`, `m8_evacuation.md`), de `report/contexte.md` et de `report/architecture.md`. Les valeurs par défaut des paramètres et les réglages de l'interface sont repris du code, et les résultats proviennent d'une exécution de la chaîne complète sur Tunis pour les six scénarios (`core.scenarios.lancer_tous(gouvernorat="Tunis")`).

La structure et la mise en forme de la version précédente sont conservées : page de titre, membres, résumé, chapitres 1 à 7 et conclusion.

## 1. Ajouts

| Section | Ancienne version | Nouvelle version |
|---|---|---|
| 1.3 Utilisateur visé | absente | Nouvelle section. L'application vise la cellule de crise régionale (Protection civile, gouvernorat). Elle explique la règle suivie : le décideur règle ce qui relève de sa situation, les paramètres techniques restent fixés. |
| 2.2 Échelle | Une phrase sur les 40 zones. | Explique que chaque exécution porte sur **un gouvernorat** (40 zones, 8 sites). Les budgets (1 000 000 DT pour M1, enveloppes de M2, M3, M6 et M7), les demandes et les KPI sont donc **régionaux**, et non nationaux. |
| 3.5 Chargement dynamique | absent | Import CSV, Excel et JSON, vérification des colonnes, formats des fichiers importables. |
| 4 Modèles (M1 à M8) | Modèles résumés. M4, M5 et M7 étaient partiellement détaillés. | Pour **chaque module** : description du problème, entrées et sorties, données propres, **tableau de tous les paramètres** (unité, valeur par défaut, source, réglable ou non dans l'IHM, justification), **tableau des variables** (domaine, unité, signification), fonction objectif, toutes les contraintes, classe du problème (PL, PLNE ou PLM) et taille du modèle. |
| 4.2 M2 | Formulation sans les fonctions techniques. | Catalogues techniques (détection, protocole, sensibilité), formules du rayon effectif, du coût unitaire et du délai de détection. Contraintes optionnelles de cardinalité et de redondance. |
| 4.3 M3 | Partie A sans paramètres ni contraintes détaillées. | Modèle complet : ensembles, pénalités hiérarchisées, 10 contraintes, ravitaillement partagé. Algorithme de Kruskal avec la trace sur la ville fictive. |
| 4.5 M5 | Un véhicule seulement. | Ajout du modèle à plusieurs véhicules (mode flotte). |
| 4.6 M6 | Objectif et contraintes en texte. | Modèle complet : contraintes de capacité, délestage, sites critiques, bilan, stock des batteries et budget carburant. Données de la maquette énergétique. |
| 4.8 M8 | Modèle résumé. | Construction du graphe, algorithmes de Dijkstra et BFS, trace de Dijkstra, PLNE de plus court chemin et explication de la totale unimodularité. |
| 5 Interface | Captures sans légende explicative. | Chaque capture a une légende qui décrit ce qu'elle montre. Ajout de la capture de l'accueil en scénario S3. |
| 6.2 Tableau comparatif | Tableau partiel. | Tableau complet des KPI des six scénarios, issu de l'exécution de la chaîne. |
| 6.3 Analyse par scénario | Quelques lignes par scénario. | Analyse détaillée de S1 à S5, avec une mise en garde sur les indicateurs trompeurs (S1). |
| 6.4 Résultats par module | absents | Résultats, sensibilités, relaxation linéaire, arrondi et Branch and Bound pour chaque module. Ville fictive et Tunis. |
| 7 Limites et perspectives | Liste générale. | Limites et perspectives **par module**. |
| Références | absentes | Sources des épisodes d'inondation cités au chapitre 1. |

## 2. Présentation des modèles (chapitre 4)

Tout le chapitre 4 suit le même plan : description du problème, ensembles, variables, paramètres, fonction objectif, puis chaque contrainte nommée et expliquée. Les tableaux viennent avant la fonction objectif et les contraintes. Le premier paragraphe de M2 décrit maintenant le problème, et le bloc de « fonctions techniques » est remplacé par une présentation détaillée.

### 2.1 Structure commune à tous les modules (M1 à M8)

Pour que les modules soient uniformes, les huit sections suivent le même plan :

| Étape | Ancienne version | Nouvelle version |
|---|---|---|
| 1. Description du problème | Paragraphe « Rôle » centré sur les entrées et sorties de la chaîne. | Paragraphe **Description du problème** : la décision à prendre et pourquoi elle est difficile. Les entrées et sorties passent dans un paragraphe séparé **Place dans la chaîne**. |
| 2. Ensembles | Mélangés avec les paramètres (« Ensembles et paramètres »), en une ligne. | Sous-section **Ensembles** à part, en liste, avec les indices. |
| 3. Variables de décision | Après le tableau des paramètres. | **Avant** les paramètres. |
| 4. Paramètres | Tableau. | Tableau inchangé (mêmes valeurs, mêmes sources), placé avant l'objectif et les contraintes. |
| 5. Grandeurs calculées | Formules dans un bloc unique (M2), dans le tableau (M4) ou dans le texte. | Sous-section **Grandeurs calculées avant l'optimisation** (M2, M4) : liste numérotée, chaque formule précédée d'une phrase qui dit à quoi elle sert. |
| 6. Fonction objectif | Dans un bloc « Modèle » avec les contraintes, sans explication. | Sous-section **Fonction objectif** : la formule et une phrase qui dit ce que l'on optimise. |
| 7. Contraintes | Un bloc `align` avec un libellé court à droite. | Sous-section **Contraintes** : une puce par contrainte (`∗`), avec son **nom en gras**, une phrase d'explication, puis la formule. |
| 8. Classe | « Pourquoi un PL / PLNE », « Classe ». | **Classe du problème : PL / PLNE / PLM** et taille du modèle, à la fin de chaque module. |

Un paragraphe **Démarche de présentation** au début du chapitre 4 annonce ce plan.

### 2.2 M2 — Placement des capteurs

| Élément | Ancienne version | Nouvelle version |
|---|---|---|
| Premier paragraphe | « Rôle » : ce que M2 transmet à M3 et M4. | Nouveau texte de **description du problème** : déployer un nombre limité de capteurs pour protéger le plus de population vulnérable sous contrainte budgétaire ; arbitrage entre coût global (acquisition, connectivité, batterie, maintenance), rayon effectif et double couverture des zones critiques. M2 est relié au problème de positionnement des antennes (couverture maximale). |
| Ensembles | $I$ et $J$ en une phrase. | Liste : $I$, $J$, $N(i)$ et $I_\text{crit}$ (zones critiques de la redondance). |
| Tableau des paramètres | Un seul bloc de 17 lignes. | Même contenu, regroupé en 5 blocs : données des zones et des sites, décision budgétaire, caractéristiques techniques du détecteur, contraintes de sécurité optionnelles, paramètres fixés. Ajout des coordonnées $(\varphi,\lambda)$. Les grandeurs calculées ($w_i$, $d_{ij}$) sortent du tableau. Le protocole est noté $q$ (et non $p$, déjà utilisé pour la population). |
| « Fonctions techniques » | Bloc `align` de 6 formules sans explication. | **Grandeurs calculées avant l'optimisation** : 6 étapes numérotées et expliquées (distance de Haversine écrite en entier, fiabilité effective, rayon effectif, couverture $a_{ij}$ et $N(i)$, coût complet $C_j$, heure de détection). |
| Exemple chiffré | Rayon par défaut seulement (6,34 km). | Ajout du coût par défaut ($C_j$ = 19 250 DT, cohérent avec 4 capteurs = 77 000 DT à Tunis) et du calcul pour la capture de Bizerte (9,41 km ; 29 925 DT), qui retrouve les valeurs affichées par la page. |
| Fonction objectif | Formule seule. | Formule et explication de la pondération $p_i r_i$. |
| Contraintes | 6 lignes avec libellé court. | 6 contraintes nommées et expliquées : couverture d'une zone, zone hors de portée, budget, nombre maximal de capteurs (optionnelle), redondance sur les zones critiques (optionnelle), variables binaires. |
| Classe | « Pourquoi un PLNE ». | Même explication, plus la taille (48 variables, au plus 41 contraintes). |

### 2.3 M1 — Budget

La section M1 reprend la version la plus récente de la fiche de M1 :

| Élément | Ancienne version | Nouvelle version |
|---|---|---|
| Notation | $J$, $B$, $L_c$, $U_c$, $s_R$, $P_z$, $Z_R$ ; coûts notés base/supp. | Notation de la fiche M1 : $G$, $g$, $Z_g$, $J_g$, $J_{g,z,c}$, $Z_g^R$, $B_g$, $L_{g,c}$, $U_{g,c}$, $\tau$, $P_{g,z}$ ; paramètres de génération $a_c$, $b_c$, $d_c$, $\theta_c$. |
| Sélection des zones | « les 40 zones de l'extraction ». | Règle de `core/loader.py` : au plus 40 zones dans le rayon du gouvernorat, priorité à population × risque ; si moins de 10 zones dans le rayon, les 40 plus proches du centre. Ce ne sont pas forcément les 40 zones les plus à risque du gouvernorat. |
| Seuil 6 du coût | « Le 6 est le risque minimal du jeu de données. » | Le seuil 6 sert seulement à la règle synthétique de coût ; il est distinct du seuil $\tau$ des zones prioritaires. |
| Hypothèses | Coûts et score présentés comme hypothèses. | Précision : hypothèses **synthétiques déterministes**, ni prix officiels ni mesure de l'efficacité réelle ; le score n'a pas d'unité physique. |
| Contraintes | 4 lignes. | Budget total du gouvernorat, bornes d'allocation par catégorie, plancher par zone à risque élevé (sur l'ensemble des projets de la zone), bornes des variables, chacune expliquée. |

### 2.4 M3 à M8

Le contenu (valeurs, paramètres, résultats) ne change pas, seule la présentation suit le plan de la section 2.1 :

- **M3** : 10 contraintes nommées (couverture dans le délai, redondance, rattachement unique, rattachement à une base ouverte, ravitaillement, envoi depuis une base ouverte, capacité, budget, sites indisponibles, domaine). La partie B (Kruskal) ne change pas.
- **M4** : l'échéance $d_i$, la durée $D_i$ et le grand $M$ passent dans « Grandeurs calculées » ; contraintes d'affectation, de compétence, de date de disponibilité, de retard et de non-chevauchement expliquées.
- **M5** : départ de chaque point, arrivée à chaque point, capacité, élimination des sous-tours (MTZ). Le mode flotte suit le même plan (variables, objectif, contraintes nommées).
- **M6** : capacité des sources, délestage borné, sites critiques, bilan de puissance, stock des batteries, budget carburant.
- **M7** : 13 contraintes nommées, dont la charge fixe $y_s \le n_s \le N_\text{max} y_s$.
- **M8** : la vérification par PLNE suit le plan variables / objectif / contraintes (conservation du flot).

### 2.5 Captures de M2

La capture `ihm_capteurs.png` datait d'une ancienne version de la page (un seul curseur « Rayon de couverture »). Elle est remplacée par trois captures de la page actuelle (Bizerte, budget 120 000 DT) :

| Fichier | Contenu |
|---|---|
| `report/images/ihm_capteurs_resultats.png` | Encadré des grandeurs techniques (rayon effectif 9,41 km, coût 29 925 DT) et KPI : 3 capteurs, 89 775 DT, 30 zones sur 40, 77,3 % de la population, délai moyen 1,12 h. |
| `report/images/ihm_capteurs_solution.png` | Bloc « Caractéristiques techniques du détecteur », carte et sites retenus. |
| `report/images/ihm_capteurs_couverture.png` | Bloc « Contraintes de sécurité (optionnel) » et couverture par zone transmise à M3 et M4. |

Les légendes décrivent les réglages et les résultats affichés. Les valeurs de l'encadré (9,41 km ; 29 925 DT) sont recalculées dans le texte de M2 avec les formules du rapport.

## 3. M8 — Réseau routier inondé

La section M8 suit le plan commun des modules. Ses chiffres ont été contrôlés sur le code (`modules/m8_evacuation/`), la page `8_Evacuation.py`, les captures et une exécution sur Tunis (S0, S1, S5), sur la ville fictive et sur les dix gouvernorats du tableau. Les chiffres de Tunis et des dix gouvernorats sont inchangés (2 538 sommets, 12 852 arcs, 2 217 routes inondées, 484 coupées en S1, 12 zones isolées, 19,4 → 27,6 min, abris 14,7 → 19,3 min, vérification PLNE 30,30 / 29,20 / 23,95 min et 46,70 / 36,80 / 34,70 min).

| Élément | Avant | Après |
|---|---|---|
| Ordre de la section M8 | Ensembles, paramètres, Dijkstra, BFS, puis la PLNE à la fin. | Même plan que les autres modules : description, ensembles, **variables** ($x_a$), paramètres, grandeurs calculées, **fonction objectif**, **contraintes**, classe ; puis Dijkstra et BFS comme méthodes de résolution, et la vérification PLNE. |
| Contraintes de la PLNE | Une seule contrainte « conservation du flot » à trois cas. | Trois contraintes nommées (départ de l'origine, arrivée à la destination, conservation aux carrefours), plus les variables binaires. |
| Exemple | Seulement la trace de Dijkstra. | Ajout de la PLNE **écrite en entier sur l'exemple à 5 sommets** (11 variables $x_{AB}, \dots, x_{DE}$, 5 contraintes). Solution vérifiée avec Gurobi : $x_{AC}=x_{CB}=x_{BD}=x_{DE}=1$, $Z=11$ min, la même que Dijkstra. |
| Grandeurs calculées | Ralentissement et coupure décrits seulement dans le tableau. | Règle de coupure (S1) et temps effectif $t_a = f\,t^0_a$ écrits en formules. |
| Paramètres | — | Ajout de $\text{km}_a$ et $\text{risque}_v$. Abris : précision que les abris sont choisis **parmi les sites de l'extraction** (6 des 8 sites à Tunis ; 185 des 216 sites du réseau entier). |
| Temps de calcul | « environ 0,005 s par source et 0,5 s pour tout M8 ». | « 48 passages sur Tunis, environ 0,3 s pour tout M8 (0,5 s avec la vérification Gurobi) ». |
| Ville fictive, S1 | « le temps moyen passe de 22,5 à 26,8 min » (valeur de la version de M8 qui coupait toutes les routes inondées). | Mis à jour avec la règle actuelle de coupure (deux extrémités de risque 10) : **22,5 → 23,8 min**. Aucune route inondée de la ville fictive ne relie deux lieux de risque 10, donc S1 ralentit seulement les routes (×2). |
| Légende de la capture M8 | Légende générale de la page. | Légende détaillée de la capture actuelle : Tunis S0, 0 zone isolée, 2 256 trajets, 19,4 min (+4,3), contrôle Gurobi réussi, trajet Tunis → Fouchana 23,8 → 30,3 min (17 tronçons, 26,1 km). |

Tests : `tests/test_m8_*.py` et `tests/test_page_m8.py` (51 tests réussis).

## 4. Mise à jour des résultats et des paramètres

Le rapport a été relu en entier et aligné sur la dernière version du code des modules (`modules/m1_budget/` … `modules/m8_evacuation/`), des pages Streamlit et des fichiers de paramètres, à partir des exécutions suivantes :

- la chaîne complète sur Tunis pour les six scénarios (`core.scenarios.lancer_tous(gouvernorat="Tunis")`) ;
- les modules seuls sur la ville fictive (M2, M3 et ses tests de sensibilité, M4, M5, M6 et ses cas de sensibilité, M7) ;
- les données de `data/base/`.

Les éléments suivants ont été vérifiés et n'ont pas changé :

- Plan commun des huit modules : description, ensembles, variables, paramètres, grandeurs calculées, fonction objectif, contraintes nommées, classe.
- Formules de M1 à M8 : chaque contrainte écrite correspond à une contrainte du code.
- Tableau de comparaison des scénarios (toutes les lignes, M4 compris).
- Analyses S1 à S5, résultats de Tunis par module, tailles des modèles (M1 200/51, M2 48/41, M3 759/800, M5 24/22, M7 1 060/1 349).
- Résultats de la ville fictive pour M3, M4, M5, M6 et M7.

| Élément | Avant | Après |
|---|---|---|
| M2, résultats sur la ville fictive (rapport, § 6.4.2) | 4 capteurs (S02, S03, S04, S05), 96 000 DT, 7 zones sur 8, 90,07 % de la population, objectif 2 137 000 ; seule La Marsa (Z06) non couverte. Résultats obtenus avant l'ajout des caractéristiques techniques du détecteur (rayon effectif, coût complet) au modèle M2. | Mis à jour avec le modèle M2 actuel et `data/mocks/m2_params.json` ($\rho\approx 6{,}34$ km ; $C_j=(c^\text{achat}_j+2\,500)\times 1{,}10$) : **3 capteurs (S03, S05, S06), 87 450 DT, 6 zones sur 8, 77,15 % de la population, objectif 1 767 000**. Ezzahra (Z07, site le plus proche à 6,41 km) est hors de portée ; Ben Arous (Z04) n'est couverte que par S04 (26 950 DT), qui ne tient pas dans le budget restant. |
| M2, tableau de sensibilité au budget | 40 000 → 1 capteur … 120 000 → 4 capteurs, 2 137 000. | 40 000 et 50 000 : 1 capteur, 3 zones, 813 000, 24 750 DT ; 70 000 et 80 000 : 2 capteurs, 5 zones, 1 403 000, 58 300 DT ; 100 000 : 3 capteurs, 6 zones, 1 767 000, 87 450 DT ; 120 000 : 4 capteurs, 7 zones, 2 095 000, 114 400 DT. Légende : au-delà de 120 000 DT, aucune zone de plus n'est couverte (Z07 hors de portée). |
| M2, relaxation linéaire | 2 167 000 contre 2 137 000 (1,4 %) ; cas $P_\text{max}=3$ : 6 zones. | **1 919 742 contre 1 767 000 (8,6 %)** ; la relaxation installe S04 à 46,6 % et couvre Z04 à 0,466. $P_\text{max}=3$ ne change rien (la solution a déjà 3 capteurs) ; avec $P_\text{max}=2$, 5 zones (1 403 000). |
| M2, précision ajoutée | — | Les pages M3 et M4 de la ville fictive lisent un fichier de couverture fixe (`data/mocks/m2_couverture.csv`, seule Z06 non couverte) ; les résultats de M3 et M4 sur la ville fictive restent donc valables. |
| Tableau des données (rapport, § 2.1) | 2 322 zones ; 439 zones de risque 10 ; 21 065 t de vivres (toutes les lignes de type zone de `nodes.csv`). | Aligné sur la règle de la section 2.2 et de M1, qui excluent les 24 lignes agrégées « Gouvernorat … » : **2 298 zones** ; **437 zones de risque 10** ; **18 495 t**. La moyenne du risque (8,5), les 216 sites et les 6 426 routes (2 217 inondables) ne changent pas. |
| Renvois (rapport, § 6.2 et § 6.4) | « les chapitres de module… », « le chapitre M3… », « le chapitre M7… ». | Les résultats sont donnés directement : écart de M4 entre exécutions (limite de 10 s), solution alternative de M3 en S1 (S0211 à la place de S0053, même coût de bases), et cas de M7 sans la puissance de M6 (une station, 3 bornes, 56 000 DT). |
| M7, paramètres $\pi_t$ et $P_\text{kwh}$ | Une seule valeur par paramètre : $\pi_t$ = 0,35 DT/kWh × profil (0,8 à 1,4) ; $P_\text{kwh}$ = $10^4$ DT/kWh. | Les deux réglages sont indiqués : la chaîne utilise `PARAMS_DEFAUT` (prix constant de 0,35 DT/kWh, $P_\text{kwh}=10^4$) ; la page M7 et la ville fictive lisent `m7_params.json` (profil de prix, $P_\text{kwh}=1\,000$). |
| M1, paramètre $B_g$ (colonne IHM) | « Oui (800 000 à 1 000 000, pas 50 000) ». | « Oui (800 000 à 1 000 000) ». |
| Format des contraintes (M5, M7) | M5 : « Un départ et une arrivée par point » ; M7 : « Énergie délivrée par une station et puissance des bornes ». | Une contrainte nommée par point, comme pour M8 : M5 « Départ de chaque point » et « Arrivée à chaque point » ; M7 « Énergie délivrée par une station » et « Puissance des bornes ». |

## 5. Fichiers

- `rapport_final_rop.pdf` : version finale du rapport. La version précédente reste disponible dans l'historique git (commit `8473363`).
- `report/rapport_final.tex` : source LaTeX (compilation depuis `report/` : `pdflatex rapport_final.tex`, deux fois). Le `.gitignore` exclut `report/*.tex` : seul le PDF est publié.
