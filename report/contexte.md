# Domaine, problématique et scénario d'inondation

*Rédaction : Nour et Tasnime.*

## 1. Domaine : la gestion des urgences dans une ville intelligente

Une **ville intelligente** (*smart city*) s'appuie sur des données (capteurs, réseau routier, réseau électrique, population) pour prendre de meilleures décisions. La **gestion des urgences** en est l'un des usages les plus utiles : quand une catastrophe arrive, les décisions doivent être prises vite, avec des moyens limités (budget, équipes, véhicules, énergie), et une mauvaise décision se paie en temps de réponse, donc en vies.

Nous avons choisi l'**inondation** comme catastrophe de référence. C'est un risque réel en Tunisie : de fortes pluies peuvent, en quelques heures, couper des routes, isoler des quartiers et priver d'électricité des sites critiques comme les hôpitaux. Deux épisodes récents le montrent :

- **Septembre 2018, Nabeul (cap Bon).** Le 22 septembre, jusqu'à environ 200 mm de pluie tombent en une journée, les plus fortes précipitations depuis le début des relevés de l'Institut national de la météorologie en 1995. Cinq personnes meurent. De nombreuses routes du gouvernorat, la voie ferrée et l'accès par autoroute depuis Tunis sont coupés ; la gouverneure estime ensuite que 20 à 25 % des routes classées du gouvernorat ont été détruites [1, 2, 3, 4].
- **Janvier 2026, Grand Tunis, Nabeul et Monastir.** À partir du 19 janvier, certaines régions reçoivent leurs plus fortes pluies depuis 1950 : 206 mm tombent à Sidi Bou Saïd, près de Tunis, en moins de deux jours. Le bilan du 21 janvier est de cinq morts (quatre à Moknine, un à Nabeul) et quatre disparus ; environ 350 personnes bloquées par les eaux sont secourues et les cours sont suspendus dans 15 des 24 gouvernorats [5, 6].

Ces deux épisodes contiennent exactement les phénomènes que l'application modélise : des **routes coupées ou ralenties** et des **zones isolées** (M8), des **secours à organiser** sur un réseau dégradé (M3, M4, M5), et des **pluies exceptionnelles** qui justifient un scénario de crue centennale (S1).

*Sources :*

- [1] ReliefWeb (OCHA), « Tunisia: Flash Floods – Sep 2018 », https://reliefweb.int/disaster/ff-2018-000158-tun
- [2] Al Jazeera, « Tunisia: Record rainfall causes deadly floods », 23 septembre 2018, https://www.aljazeera.com/news/2018/09/tunisia-record-rainfall-deadly-floods-180923085352897.html
- [3] Hespress (AFP), « Tunisie : des pluies inondent Nabeul, un mort », 23 septembre 2018, https://fr.hespress.com/16866-tunisie-des-pluies-inondent-nabeul-un-mort.html
- [4] Webdo (TAP), « Nabeul : jusqu'à 25 % des routes détruites, les dégâts se chiffrent en centaines de millions », 30 septembre 2018, https://www.webdo.tn/fr/actualite/national/nabeul-jusqua-25-des-routes-detruites-les-degats-se-chiffrent-en-centaines-de-millions/153356/
- [5] The New Arab (AFP), « Tunisia flood death toll rises to five, with four missing », 21 janvier 2026, https://www.newarab.com/news/tunisia-flood-death-toll-rises-five-four-missing
- [6] Türkiye Today (AFP), « Flooding in Tunisia kills four; Algeria, Libya report severe weather impacts », 21 janvier 2026, https://www.turkiyetoday.com/lifestyle/flooding-in-tunisia-kills-four-algeria-libya-report-severe-weather-impacts-3213274

## 2. Problématique

Face à une inondation majeure, une ville doit répondre à deux questions :

1. **Avant la crue : comment se préparer au mieux avec un budget limité ?** Où placer les capteurs, quelles bases de secours ouvrir, comment sécuriser l'énergie des sites critiques et la recharge des véhicules d'urgence.
2. **Pendant la crue : comment intervenir au mieux sur un réseau dégradé ?** Quelles routes sont encore praticables, quelles zones sont isolées, dans quel ordre envoyer les équipes, comment ravitailler la population.

Chacune de ces décisions est un **problème d'optimisation** : on cherche la meilleure solution (coût minimal, couverture maximale, retard minimal…) sous des contraintes (budget, capacité, temps). Mais ces décisions **ne sont pas indépendantes** : une base de secours mal placée allonge toutes les interventions, une route coupée change toutes les tournées, une panne d'énergie empêche les véhicules de se recharger.

**Notre problématique :** *comment aider une ville à préparer puis gérer une inondation majeure en résolvant, de façon cohérente et enchaînée, les principaux problèmes de décision de la crise, chacun par un modèle d'optimisation adapté (PL, PLNE, PLM ou théorie des graphes) ?*

L'application répond à cette problématique par **8 modules d'optimisation reliés entre eux** : les résultats de chaque module servent de données aux suivants (voir le schéma d'interconnexion, chapitre Architecture, §2).

## 3. Le scénario d'inondation : le fil rouge

Les 8 modules racontent **une seule histoire** : celle d'une ville qui se prépare à une crue puis la traverse. Chaque module intervient à un moment précis de cette histoire.

### 3.1 Avant la crue : préparer la ville

| Étape | Module | Décision | Modèle |
|---|---|---|---|
| 1 | **M1 Budget** | La ville répartit son budget de préparation entre les postes (capteurs, bases, énergie, recharge…) et choisit les projets à financer. | PL |
| 2 | **M8 Réseau inondé** | On calcule, sur le réseau routier où une partie des routes est inondée, les temps de trajet entre tous les lieux et les zones coupées du reste de la ville. | Graphes (Dijkstra, BFS) + PLNE |
| 3 | **M2 Capteurs** | Avec le budget reçu de M1, on place des capteurs d'inondation pour surveiller le plus de population possible. | PLNE |
| 4 | **M3 Bases + radio** | On ouvre des bases de secours pour que chaque zone soit servie dans un délai maximal (temps de M8), puis on les relie par un réseau radio de coût minimal. | PLNE + Kruskal |

### 3.2 Pendant la crue : gérer l'intervention

| Étape | Module | Décision | Modèle |
|---|---|---|---|
| 5 | **M4 Ordonnancement** | Les équipes des bases (M3) sont affectées aux interventions et ordonnées pour réduire les retards, en tenant compte des trajets (M8) et des zones isolées. | PLM |
| 6 | **M6 Énergie** | La ville produit l'énergie de crise sur plusieurs périodes (réseau, groupes électrogènes, solaire, batteries) et décide quelles charges délester, en protégeant les sites critiques. | PL |
| 7 | **M5 Tournées** | Des véhicules partent des bases (M3) pour livrer les vivres aux zones, sur les plus courts chemins du réseau inondé (M8). | PLNE |
| 8 | **M7 Recharge** | On installe et on planifie les bornes de recharge des véhicules d'urgence, avec l'énergie que M6 laisse disponible et la consommation calculée par M5. | PLM |

**Pourquoi ce fil rouge.** Sans scénario commun, l'énergie (M6) et la recharge (M7) auraient été des problèmes isolés. Avec l'inondation, chaque module **prépare la ville, protège une infrastructure critique ou gère l'intervention**, et ses résultats sont utilisés par les autres. L'ordre d'exécution M1 → M8 → M2 → M3 → M4 → M6 → M5 → M7 suit cette histoire.

### 3.3 Ce que l'inondation change concrètement

L'inondation agit d'abord sur le **réseau routier** (M8), et ses effets se propagent à toute la chaîne :

- une route **partiellement inondée** reste praticable mais plus lente (son temps de parcours est multiplié par un facteur) ;
- une route **coupée** est retirée du graphe ;
- une zone qui n'est plus reliée au reste de la ville est **isolée** : elle ne peut plus être servie par la route (accès nautique ou aérien) ;
- les temps de trajet allongés et les zones isolées changent les **bases** ouvertes par M3, les **retards** de M4, les **tournées** de M5 et les **stations** de M7.

## 4. La ville étudiée : les données

| Élément | Valeur |
|---|---|
| Zones habitées | 2 298 (communes et quartiers de Tunisie, hors 24 lignes agrégées « Gouvernorat … ») |
| Sites candidats (bases, hôpitaux, protection civile…) | 216 |
| Routes | 6 426, dont **2 217 inondables (34,5 %)** |
| Risque d'inondation des zones | de 6 à 10 (moyenne 8,5 ; 437 zones à risque maximal 10) |
| Demande totale en vivres | 18 495 t |

Les noms et coordonnées des lieux sont réels ; le réseau routier, les populations, les risques et les coûts sont générés selon des règles simples (voir le chapitre M8, §10). Pour rester dans les limites de la licence Gurobi, chaque étude porte sur **un gouvernorat** : les 40 zones les plus prioritaires (population × risque) autour de son centre et les 8 sites candidats les plus proches, sur le réseau routier complet. Tunis est le gouvernorat de référence du rapport.

## 5. Les scénarios étudiés

La ville n'est pas étudiée dans une seule situation. Six scénarios, chacun décrit par un fichier JSON dans `data/scenarios/`, modifient quelques paramètres ; toute la chaîne est relancée et les indicateurs sont comparés.

| Scénario | Ce qui change | Modules les plus touchés | Question à analyser |
|---|---|---|---|
| **S0 — Référence** | Crue moyenne, données de base | Tous | Point de comparaison |
| **S1 — Crue centennale** | Plus de routes coupées, plus de zones isolées, interventions +60 % | M8, M3, M5 | Les temps de trajet et les retards d'intervention restent-ils acceptables ? |
| **S2 — Panne de la centrale principale** | Unité de production principale indisponible | M6, M7 | Quelles charges sont délestées ? Les hôpitaux tiennent-ils ? |
| **S3 — Budget réduit de 20 %** | Budget divisé par 1,25 | M1 puis tous | Quelles catégories perdent le plus ? Quelles contraintes deviennent actives ? |
| **S4 — Carburant +30 %** | Coûts de transport et des groupes électrogènes en hausse | M5, M6 | Le mix énergétique bascule-t-il vers les batteries et le solaire ? |
| **S5 — Base de secours inondée** | Un site de base interdit | M3, M4, M5 | Combien coûte la perte d'une base en temps de réponse ? |

Ces scénarios couvrent les trois exemples demandés par le sujet : **hausse des coûts** (S3, S4), **panne d'un site** (S2, S5) et **variation de la demande** (S1).

**Exemple : de la crue moyenne (S0) à la crue centennale (S1), à Tunis.** En S0, les routes inondables sont ralenties (× 1,5) et aucune zone n'est isolée. En S1, les routes inondées entre deux zones de risque maximal sont coupées et les autres ralenties × 2 : **12 zones sur 40 deviennent isolées** et le temps moyen d'un trajet passe de 19,4 à 27,6 min (+42 %). Le détail est au chapitre M8, §8 ; l'analyse complète des scénarios est au chapitre Scénarios.

## 6. Ce que l'application apporte

- **Une aide à la décision de bout en bout** : un seul bouton (« Tout résoudre ») enchaîne les 8 modèles, de la répartition du budget jusqu'à la recharge des véhicules.
- **Des modèles exacts** : chaque décision est optimale au sens de son modèle (ou accompagnée de son écart d'optimalité), résolue par Gurobi.
- **Une lecture claire** : cartes, graphiques, indicateurs et export pour chaque module, et un tableau de bord commun.
- **La comparaison de scénarios** : on voit immédiatement ce qu'une crue plus forte, une panne ou une baisse de budget change pour chaque décision.
