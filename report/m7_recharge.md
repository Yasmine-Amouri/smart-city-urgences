# M7 — Bornes de recharge des véhicules d'urgence (PLM)

**Responsable :** Alaa · **Notion du cours :** contrainte de charge fixe `x ≤ M·y` (CH3),
l'exemple des « n usines » avec un coût d'installation, appliqué aux stations.
**Fichiers :** `modules/m7_recharge/model.py`, `app/pages/7_Recharge.py`,
`tests/test_m7_model.py`, `data/mocks/m7_params.json`, `data/mocks/m7_flotte.csv`.

## 1. Rôle dans la crise

Pendant l'inondation, les véhicules électriques doivent pouvoir recharger là où
l'électricité tient encore. M7 choisit **où ouvrir des stations de recharge** et
**combien de bornes** y installer, puis **planifie la recharge** de chaque véhicule
sur les 12 périodes de 2 h de la crise. C'est le dernier maillon de la chaîne :

| Entrée | Module | Utilisation dans M7 |
|---|---|---|
| `budgets.B_recharge` | M1 | budget d'installation (contrainte de sac à dos) |
| `temps` (temps_min, distance_km) | M8 | temps et distance base → station, aller-retour |
| `isolees` | M8 | un site dans une zone isolée ne peut pas accueillir de station |
| `bases` | M3 | chaque base ouverte reçoit une flotte de secours (ambulances, véhicule d'équipe) |
| `puissance_dispo` | M6 | puissance disponible au poste de chaque site, par période |
| `conso` | M5 | énergie consommée par le camion de ravitaillement, à recharger après sa tournée |

Chaque entrée est optionnelle : sans M6, la puissance vient de `capacite_borne_kw`
(nodes.csv) × un profil horaire × un facteur (scénario S2) ; sans M8, les distances
sont estimées à vol d'oiseau × 1,3. Il faut au moins M3 ou M5 pour avoir des véhicules.

**Sorties** (`core/contracts.py`, vérifiées par `check_outputs("m7", …)`) :
`stations` (site, nb_bornes) et `plan_recharge` (vehicule, site, periode, kwh) → KPI,
cartes, tableau de bord.

## 2. Modèle mathématique

**Ensembles.** `S` sites candidats ; `V` véhicules électriques (M5 + flotte des bases M3) ;
`T = {1..12}` périodes de `Δ = 2 h` ; `A(v) ⊆ S` stations reliées par la route à la base de
`v` (au plus les `k` plus proches) ; `T(v) ⊆ T` fenêtre de recharge de `v`.

**Paramètres.** `f(s)` coût d'ouverture (nodes.cout_fixe_borne) ; `c_b` coût d'une borne ;
`P_b` puissance d'une borne (kW) ; `N_max` bornes max par station ; `K(s,t)` puissance
disponible au poste (M6) ; `b(v)` énergie à recharger (kWh) ; `p_v` puissance max acceptée
par le véhicule ; `π(t)` prix du kWh (0,35 DT/kWh dans la chaîne, `PARAMS_DEFAUT` ; 0,35 DT/kWh × un profil
de 0,8 à 1,4 sur la page et la ville fictive, `data/mocks/m7_params.json`) ; `d(v,s)` distance aller-retour ; `r(v,s)` minutes
au-delà du temps d'accès maximal ; `B` = B_recharge (M1).

**Variables.**

| Variable | Type | Sens |
|---|---|---|
| `y(s)` | binaire | ouvrir la station `s` |
| `n(s)` | entière, 0..N_max | nombre de bornes en `s` |
| `z(v,s)` | binaire | `v` recharge à la station `s` |
| `w(v,s,t)` | binaire | `v` occupe une borne de `s` pendant `t` |
| `e(v,s,t)` | continue ≥ 0 | énergie fournie à `v` en `s` pendant `t` (kWh) |
| `q(s,t)` | continue ≥ 0 | énergie délivrée par `s` pendant `t` (kWh) |
| `nf(v)`, `nr(v)` | continues ≥ 0 | énergie non fournie, véhicule sans station (écarts pénalisés) |

Binaires + entières + continues : c'est un **programme linéaire mixte (PLM)**.

**Objectif.**

```text
min  Σ_s f(s)·y(s) + c_b·Σ_s n(s)                 installation (charge fixe)
   + Σ_s Σ_t π(t)·q(s,t)                          énergie
   + c_km·Σ d(v,s)·z(v,s)                         trajets pour aller recharger
   + P_acc·Σ r(v,s)·z(v,s)                        station trop loin de la base
   + P_kwh·Σ nf(v) + P_v·Σ nr(v)                  écarts (modèle toujours réalisable)
```

**Contraintes.**

```text
(1)  Σ_{s∈A(v)} z(v,s) + nr(v) = 1                 ∀v    une station par véhicule
(2)  z(v,s) ≤ y(s)                                 ∀v,s  « si v recharge en s, s est ouverte »
(3)  w(v,s,t) ≤ z(v,s)                             ∀v,s,t
(4)  e(v,s,t) ≤ min(P_b, p_v)·Δ·w(v,s,t)            ∀v,s,t  une borne occupée par véhicule
(5)  Σ_{s,t} e(v,s,t) + nf(v) = b(v)               ∀v    énergie ≥ consommation (M5)
(6)  Σ_v w(v,s,t) ≤ n(s)                           ∀s,t  pas plus de véhicules que de bornes
(7)  q(s,t) = Σ_v e(v,s,t)                         ∀s,t
(8)  q(s,t) ≤ P_b·Δ·n(s)                           ∀s,t  puissance des bornes installées
(9)  q(s,t) ≤ K(s,t)·Δ                             ∀s,t  puissance disponible au poste (M6)
(10) n(s) ≤ N_max·y(s),  n(s) ≥ y(s)               ∀s    CHARGE FIXE
(11) Σ_s f(s)·y(s) + c_b·Σ_s n(s) ≤ B              budget M1 (sac à dos)
(12) y(s) = 0  si s est en zone inondable (risque ≥ seuil), isolée (M8) ou interdite (S5)
```

La contrainte **(10)** est le cœur du module : on ne peut installer de bornes
(`n(s) > 0`) que si l'on paie le coût fixe d'ouverture (`y(s) = 1`), exactement comme
`x ≤ M·y` dans l'exemple des usines du CH3, avec `M = N_max`.

Les **fenêtres de temps** `T(v)` rendent le modèle multi-périodes : les ambulances
doivent être rechargées dans les 4 premières heures (P1–P2), le camion de M5 seulement
après son retour (période calculée à partir de la distance de sa tournée), les véhicules
d'équipe entre P3 et P12.

**Pénalités hiérarchisées.** `P_v = 10⁶ > P_kwh = 10⁴ DT/kWh > P_acc = 5 000 DT/min` (valeurs de
`PARAMS_DEFAUT`, utilisées par la chaîne ; la page et la ville fictive lisent `m7_params.json`,
où `P_kwh = 1 000 DT/kWh`).
Tant que le budget et la puissance le permettent, (1) et (5) se comportent comme des
contraintes dures ; sinon le modèle reste réalisable et chiffre ce qui manque au lieu
de bloquer la chaîne (même choix que M3). « Station proche de la base » est une
contrainte souple : toutes les stations reliées sont candidates, chaque minute au-delà
de 20 min aller-retour coûte `P_acc`. Avec ce choix, interdire un site ne fait que
retirer une option, donc le coût optimal ne peut pas baisser. Un test vérifie cette
propriété. Une première version qui ne gardait que les 3 stations les plus proches
donnait un coût plus bas en S5 qu'en S0 sur Tunis.

**Taille.** Sur Tunis : 10 véhicules, 8 sites, 1 060 variables (dont 520 entières),
1 349 contraintes, résolu en 0,1 s. La licence restreinte de Gurobi accepte au plus
2 000 variables : si le modèle est refusé pour sa taille, `solve()` réduit
automatiquement le nombre de stations candidates par véhicule et réessaie.

## 3. Résultats

### Ville fictive (mocks, S0)

13 véhicules (camion V1 de M5 + 4 bases × 3 véhicules), budget 150 000 DT.

| Station | Bornes | Véhicules | Énergie |
|---|---:|---|---:|
| S04 — Station Megrine | 1 | V1–V4 (base S02) | 220,2 kWh |
| S05 — Station Charguia | 2 | V5–V10 (bases S03, S05) | 300,0 kWh |
| S06 — Station Kram | 1 | V11–V13 (base S06) | 150,0 kWh |

Coût d'installation 112 000 DT, énergie 191,86 DT, trajets 146,40 DT ; 100 % des
670,2 kWh demandés fournis. S02 (Port de Radès, zone Z02 de risque 10) est exclue
comme inondable : les véhicules de la base S02 rechargent à Megrine (18 min aller-retour).

### Tunis (chaîne réelle M1 → M8 → M2 → M3 → M5)

M3 ouvre S0215, S0050 et S0051 ; M5 fait une tournée de 64,9 km (77,9 kWh).
M7 ouvre **une seule station, S0001 (Caserne de Pompiers), avec 3 bornes** pour
56 000 DT, à moins de 5 min aller-retour des trois bases. Les 10 véhicules sont
rechargés à 100 % (pic de 99 kW sur 180 kW disponibles).

## 4. Analyse CH3 : relaxation, arrondi, Branch and Bound

| Instance | PLM (DT) | Relaxation (DT) | Écart | Arrondi de la relaxation | Nœuds B&B |
|---|---:|---:|---:|---|---:|
| Ville fictive | 112 338 | 106 335 | 5,3 % | 196 317 DT (90 kWh non fournis) | 1 |
| Tunis S0 | 56 241 | 46 346 | 17,6 % | 224 199 DT | 1 |
| Tunis, puissance × 0,1 | 174 150 | 48 887 | 71,9 % | 10 527 904 DT | 1 |

- La relaxation linéaire est une borne inférieure. Elle ne paie qu'une partie des
  bornes : sur Tunis, `n(S0001) = 1,35` au lieu de 3, parce que (6) et (8) peuvent
  être satisfaites avec des « fractions de borne ».
- **Arrondir ne suffit pas** : sur la ville fictive, la relaxation donne `n(S05) = 1,0`
  alors que deux ambulances doivent charger en même temps pendant P1–P2. Avec une
  seule borne, 90 kWh ne sont pas fournis et le coût (pénalités comprises) passe de
  112 338 à 196 317 DT. Quand la puissance manque, l'arrondi devient catastrophique
  (×60).
- La formulation garde `z(v,s) ≤ y(s)` pour chaque couple (forme « forte » de la
  localisation) : la relaxation de `y` est déjà entière dans nos instances et Gurobi
  conclut au nœud racine (1 nœud, gap 0 %) grâce à ses coupes. L'écart vient
  surtout de `n(s)`, la variable entière « combien ».

## 5. Scénarios

| Scénario | Ce qui change pour M7 | Résultat |
|---|---|---|
| S0 | référence | Tunis : 1 station, 3 bornes, 56 000 DT, 100 % |
| S2 — panne de la centrale | M6 baisse `puissance_dispo` (sans M6 : `facteur_puissance`) | ×0,3 : la station passe à S0050 (60 000 DT), 30 kWh non fournis (94,3 %) ; ×0,1 : **3 stations** de 1 borne (144 000 DT) pour répartir la charge sur trois postes |
| S3 — budget −20 % | `B_recharge` de M1 baisse | ville fictive : 120 000 DT suffit encore ; à 80 000 DT, 2 stations seulement, 90 kWh non fournis (86,6 %) et 4 véhicules rechargent loin de leur base |
| S5 — base inondée | `sites_interdits` | Tunis, S0001 interdit : S0050 (60 208 DT, +7 %) ; ville fictive, S05 interdit : S03 (118 338 DT, +5 %) |

Constat principal : M7 est sensible à la **puissance disponible** (S2) bien plus qu'au
budget. Quand un poste faiblit, la solution optimale n'est pas d'ajouter des bornes
mais d'ouvrir d'autres stations sur d'autres postes. Le coût fixe est alors payé
plusieurs fois.

## 6. Limites et perspectives

- La flotte de secours par base (`m7_flotte.csv`) est une hypothèse : à remplacer par
  les vraies équipes de M4 quand ce module sera prêt (une équipe = un véhicule).
- M5 ne transmet qu'un véhicule ; le modèle accepte déjà plusieurs lignes `conso`.
- Le correspondant `poste` de M6 doit être l'identifiant du site (`S0001`) ou son nœud
  (`N2323`) ; un poste inconnu est ignoré et le site garde sa puissance de repli.
- La recharge est agrégée par période de 2 h (pas d'ordre d'arrivée dans la période).
