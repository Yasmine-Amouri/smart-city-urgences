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

Les données sont fictives (ville mock). Le groupe électrogène fournit 100 kW à chaque période. Les batteries font 300 kWh, avec une puissance de 100 kW. Les données réelles (`centrales.csv`, `infrastructures_critiques.csv`, `periodes.csv`) ne sont pas encore intégrées.

## 7. Résultats

| Cas | Coût total | Délestage | Délestage critique |
|---|---|---|---|
| Normal, avec batteries | 588 DT | 0 kWh | 0 kWh |
| Normal, sans batteries | 708 DT | 0 kWh | 0 kWh |
| Groupe à 50 % | 588 DT | 0 kWh | 0 kWh |
| Groupe hors service | 5432 DT | 260 kWh | 0 kWh |

Les batteries font économiser environ 120 DT : elles déplacent de l'énergie du groupe (0,60 DT/kWh) vers le réseau (0,20 DT/kWh).

## 8. Analyse

- **Délestage nul dans le cas normal** : le réseau, le solaire, le groupe et les batteries suffisent à couvrir la demande totale de 150 kW à chaque période. Les 90 kW critiques (H01 et C01) sont donc servis sans coupure.
- **Groupe hors service** : le réseau est coupé pendant la crue, donc le délestage apparaît. Il touche les sites non critiques (P01 et A01) : la contrainte « critique = 0 » reste respectée, et le modèle sacrifie d'abord les sites à faible pénalité.
- **Contraintes actives à l'optimum** : le bilan est actif sur les 12 périodes. La capacité du réseau est atteinte aux périodes 4 à 8 (réseau à 0 kW pendant la crue). La capacité du solaire est atteinte à chaque période. Le groupe n'est jamais à pleine capacité : il produit 90 kW à la période 4 et 40 kW à la période 5, et ne sert pas aux autres périodes. Le budget carburant n'est pas atteint : 156 DT de carburant sont consommés sur les 200 000 DT disponibles.
- **Valeurs duales** : le bilan a une valeur duale de 0,4 aux périodes 1 à 3 et 9 à 12, et de 1,2 aux périodes 4 à 8. Comme une période dure 2 h, on divise par 2 : 0,2 DT/kWh (coût du réseau) hors crue, et 0,6 DT/kWh (coût du groupe) pendant la crue. C'est le coût marginal d'un kWh supplémentaire.
- **Batteries** : elles se chargent avant la crue (périodes 1 à 3, stock maximal de 300 kWh à la période 3), puis se déchargent pendant la crue (périodes 5 à 8). Leur stock tombe à 0 kWh à la période 8.
- **Valeurs fractionnaires** : les kWh ne sont pas entiers, ce qui est normal pour un problème linéaire (voir le cours : « 20,25 soldats »).

## 9. Limites

- Données fictives : les résultats illustrent le modèle, ils ne prédisent pas une crue réelle.
- Postes provisoires : S01 à S06, avec S03 à S06 à 0 kW faute de sources rattachées. À valider avec M7.
- Solution exacte : problème linéaire, donc gap = 0.

## 10. Petite instance résolue à la main

Un seul site, demande 100 kW. Deux sources : réseau (capacité 60 kW, coût 0,20 DT/kWh) et groupe (capacité 100 kW, coût 0,60 DT/kWh).

**Modèle :**

min 0,2 p₁ + 0,6 p₂ s.c. p₁ ≤ 60, p₂ ≤ 100, p₁ + p₂ ≥ 100, p₁, p₂ ≥ 0

**Graphique :** la zone admissible est délimitée par les droites p₁ = 60, p₂ = 100 et p₁ + p₂ = 100.

**Sommets :**

| Point (p₁, p₂) | Coût (DT/h) |
|---|---|
| (60, 40) | 36 |
| (0, 100) | 60 |
| (60, 100) | 72 |

**Solution optimale :** p₁ = 60, p₂ = 40, coût 36 DT/h. Contraintes actives : p₁ = 60 et p₁ + p₂ = 100. La valeur duale de la demande vaut 0,6 DT/h par kW : c'est le coût du groupe, qui est la source marginale.

**Vérification avec Gurobi :** p₁ = 60, p₂ = 40, coût 36 DT/h. La contrainte du réseau et la demande sont actives, la contrainte du groupe ne l'est pas (slack 60). La valeur duale de la demande vaut 0,6. Le résultat coïncide avec le calcul à la main.