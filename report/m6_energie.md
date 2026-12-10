# M6 : Production d'énergie de crise

**Auteur :** Youssef · **Module :** M6 (PL, multi-périodes) · **Code :** `modules/m6_energie/model.py`

## 1. Rôle dans la chaîne

Pendant la crue, le réseau électrique est coupé en partie. M6 décide combien chaque source produit à chaque période pour alimenter les sites critiques (hôpital, centre de commandement, pompage, abris). Il reçoit le budget carburant `B_energie` de M1 et envoie la puissance disponible par poste à M7 (recharge des véhicules).

## 2. Ensembles

- **G** : sources (réseau, solaire, groupe électrogène).
- **L** : sites (H01 hôpital, C01 centre de commandement, P01 pompage, A01 abri).
- **T** : 12 périodes de 2 h.

## 3. Variables

- p(g,t) ≥ 0 : production de la source g à la période t (kW).
- e(l,t) ≥ 0 : énergie non fournie au site l (délestage, kW).
- ch(t), dis(t) ∈ [0, P_bat] : charge et décharge des batteries (kW).
- s(t) ∈ [0, S_max] : stock des batteries (kWh).

## 4. Objectif

Minimiser le coût de production plus les pénalités de délestage :

min Σ coût(g) · p(g,t) · 2 + Σ pénalité(l) · e(l,t) · 2

Les pénalités sont très fortes pour les sites prioritaires (1000 DT/kWh pour H01 et C01).

## 5. Contraintes

- **Capacité** : p(g,t) ≤ capacité(g,t). Le solaire suit le profil du jour, et le réseau vaut 0 pendant les périodes 4 à 8 (crue).
- **Délestage** : e(l,t) ≤ demande(l,t).
- **Sites critiques** : e(l,t) = 0 pour les sites de priorité 1.
- **Bilan** : production + décharge − charge ≥ demande servie. Le signe ≥ est volontaire : un surplus n'est pas utile, mais il ne doit pas être refusé.
- **Stock des batteries** : s(t) = s(t−1) + 2 · (ch(t) − dis(t)).
- **Budget carburant** : Σ 2 · coût(g) · p(g,t) ≤ B_energie (sources avec carburant = 1).

## 6. Données

Les sources, capacités, sites critiques et demandes viennent de la ville fictive (`data/mocks/m6_*.csv`). Les postes viennent des données du gouvernorat : les sites réels (`S0001`…) et leur `capacite_borne_kw` dans `data/base/nodes.csv`. La maquette `S01` à `S06` ne sert qu'aux tests. Les données de production réelles (`centrales.csv`, `infrastructures_critiques.csv`, `periodes.csv`) ne sont pas encore intégrées.

## 7. Résultats

Scénarios du plan, sur M6 seul :

| Scénario | Coût M6 | Délestage | Dont critique |
|---|---|---|---|
| S0 — référence | 588 DT | 0 kWh | 0 kWh |
| S2 — panne de la centrale (réseau × 0) | 9 496 DT | 260 kWh | 0 kWh |
| S4 — carburant +30 % | 634,80 DT | 0 kWh | 0 kWh |

Sensibilité sur le groupe, sur M6 seul :

| Cas | Coût total | Délestage | Dont critique |
|---|---|---|---|
| Normal, sans batteries | 708 DT | 0 kWh | 0 kWh |
| Groupe à 50 % | 588 DT | 0 kWh | 0 kWh |
| Groupe hors service | 5 432 DT | 260 kWh | 0 kWh |

Effet sur M7, chaîne complète à Tunis (8 sites) :

| Scénario | Couverture des véhicules | Énergie non fournie aux véhicules | Pic de puissance |
|---|---|---|---|
| S0 | 92,0 % | 42,2 kWh | 57,0 kW |
| S2 | 77,6 % | 118,1 kWh | 44,8 kW |
| S4 | 92,0 % | 42,2 kWh | 57,0 kW |

L'objectif de M7 passe de 5,66·10⁵ (S0) à 1,33·10⁶ (S2). En S4, il ne change pas.

## 8. Analyse

- **Délestage nul dans le cas normal** : le réseau, le solaire, le groupe et les batteries suffisent à couvrir la demande totale de 150 kW à chaque période. Les 90 kW critiques (H01 et C01) sont donc servis sans coupure.
- **Contraintes actives à l'optimum** : le bilan est actif sur les 12 périodes. La capacité du réseau est atteinte aux périodes 4 à 8 (réseau à 0 kW pendant la crue). La capacité du solaire est atteinte à chaque période. Le groupe n'est jamais à pleine capacité : il produit 90 kW à la période 4 et 40 kW à la période 5, et ne sert pas aux autres périodes. Le budget carburant n'est pas atteint : 156 DT de carburant sont consommés sur les 200 000 DT disponibles.
- **Valeurs duales** : le bilan a une valeur duale de 0,4 aux périodes 1 à 3 et 9 à 12, et de 1,2 aux périodes 4 à 8. Comme une période dure 2 h, on divise par 2 : 0,2 DT/kWh (coût du réseau) hors crue, et 0,6 DT/kWh (coût du groupe) pendant la crue. C'est le coût marginal d'un kWh supplémentaire.
- **Batteries** : elles se chargent avant la crue (périodes 1 à 3, stock maximal de 300 kWh à la période 3), puis se déchargent pendant la crue (périodes 5 à 8). Leur stock tombe à 0 kWh à la période 8.
- **S2 (panne de la centrale)** : la coupure du réseau force 260 kWh de délestage, uniquement sur les sites non critiques (P01 et A01). Le groupe devient la seule source pendant la crue, à 0,60 DT/kWh, d'où le coût de 9 496 DT. Pour M7, la puissance nette passe de 1 800 à 1 670 kW·période, et la couverture des véhicules baisse de 92 % à 78 %.
- **S4 (carburant +30 %)** : le coût augmente de 46,80 DT (156 DT × 0,3), mais la solution ne change pas. Pour M7, S4 n'a aucun effet dans ces données : le déplacement y coûte 0 DT, donc le prix du km n'intervient pas.
- **Répartition aux postes** : la puissance nette est répartie entre les postes proportionnellement à `capacite_borne_kw`. À Tunis, cela donne 1/8 de la production nette à chaque site. C'est un choix de modélisation, à présenter comme tel.
- **Valeurs fractionnaires** : les kWh ne sont pas entiers, ce qui est normal pour un problème linéaire (voir le cours : « 20,25 soldats »).

## 9. Limites

- Données de production fictives : la taille du réseau et du groupe est à valider avec l'équipe. Avec des valeurs réelles, la puissance par poste changera fortement.
- Données réelles non intégrées : `centrales.csv`, `infrastructures_critiques.csv`, `periodes.csv`.
- Répartition proportionnelle aux bornes : hypothèse, pas une topologie électrique réelle.
- S4 sans effet sur M7 : le prix du km n'intervient que si un déplacement coûte quelque chose dans la solution.
- Solution exacte : problème linéaire, donc gap = 0.