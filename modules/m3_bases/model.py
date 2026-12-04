"""M3 — Bases de secours (PLNE, couverture par ensembles) + réseau radio (Kruskal).

Partie A — localisation (PLNE, CH3 « exemple des casernes ») :
    Ensembles  : J sites candidats, I zones ; N(i) = sites qui atteignent la
                 zone i en moins de T_max minutes (temps de M8).
    Variables  : y(j) binaire (ouvrir la base j), x(i,j) binaire (i dépend de j),
                 m(i) >= 0 (redondance manquante, pénalisée).
    Objectif   : min  Σ f(j)·y(j) + ε·Σ t(i,j)·x(i,j) + P·Σ m(i)
    Contraintes:
        (1) Σ_{j∈N(i)} y(j) >= 1                    couverture de chaque zone
        (2) Σ_{j∈N(i)} y(j) + m(i) >= k(i)          « au moins 2 » bases pour les zones à
                                                     risque élevé ou non couvertes par M2
        (3) Σ_{j∈N(i)} x(i,j) = 1                   chaque zone affectée à une seule base
        (4) x(i,j) <= y(j)                          on n'affecte qu'à une base ouverte
        (5) Σ_i q(i)·x(i,j) <= Cap(j)·y(j)          capacité logistique de la base
        (6) Σ f(j)·y(j) <= B_bases                  budget (M1) — sac à dos
        (7) y(j) = 0 si site interdit, inondé ou isolé (M8)

    La contrainte (2) est « souple » : P est très grand (1e6 DT) devant tous les
    coûts, donc elle se comporte comme une contrainte dure tant que le budget le
    permet ; si le budget est trop serré (scénario S3), le modèle reste réalisable
    et indique les zones qui n'ont pas leur seconde base.

Partie B — réseau radio (graphe) :
    Sommets : bases ouvertes + centre de commandement. Graphe complet ; coût d'une
    liaison = distance (km) × coût au km + un relais si la liaison traverse une
    zone inondée. Kruskal (codé à la main, voir kruskal.py) donne l'arbre couvrant
    de coût minimal.
"""

from __future__ import annotations

import math
import time

import gurobipy as gp
import pandas as pd
from gurobipy import GRB

from core.contracts import check_outputs
from modules.m3_bases.kruskal import kruskal

PARAMS_DEFAUT = {
    "T_max_min": 15.0,             # délai maximal base -> zone (minutes)
    "epsilon": 1.0,                # poids des temps dans l'objectif (DT / minute)
    "seuil_risque_eleve": 9,       # risque >= seuil => « au moins 2 » bases
    "B_bases": 300000.0,           # budget de repli si M1 n'est pas fourni
    "penalite_redondance": 1e6,    # P : coût d'une seconde base manquante
    "facteur_capacite": 0.001,     # capacite_base (kg) -> tonnes, comme demande_vivres_t
    "sites_interdits": [],         # ex. ["S02"] pour le scénario S5
    "centre_id": "CC",             # identifiant du centre de commandement
    "centre_node": "N01",          # nœud où se trouve le centre de commandement
    "cout_radio_km": 1300.0,       # DT par km de liaison radio
    "cout_relais_dt": 5000.0,      # relais si la liaison traverse une zone inondée
    "zones_inondees": None,        # None => zones à risque >= seuil_risque_eleve + isolées
    "rayon_inondation_km": 1.5,    # rayon de la zone inondée autour de son centre
    "time_limit_s": 60,
}


# --------------------------------------------------------------------------- #
# Lecture des entrées
# --------------------------------------------------------------------------- #
def _amont(upstream: dict, module: str, cle: str):
    """Lit une sortie amont, que upstream soit « à plat » ou rangé par module."""
    if not upstream:
        return None
    if isinstance(upstream.get(module), dict) and cle in upstream[module]:
        return upstream[module][cle]
    return upstream.get(cle)


def _haversine_km(lat1, lon1, lat2, lon2) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _distance_point_segment_km(p, a, b) -> float:
    """Distance (km) du point p au segment [a, b] ; points = (lat, lon).

    Projection équirectangulaire locale : suffisante à l'échelle d'une ville.
    """
    lat0 = math.radians((a[0] + b[0] + p[0]) / 3)

    def xy(q):
        return (q[1] * 111.32 * math.cos(lat0), q[0] * 110.57)

    (px, py), (ax, ay), (bx, by) = xy(p), xy(a), xy(b)
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    s = 0.0 if l2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
    return math.hypot(px - (ax + s * dx), py - (ay + s * dy))


def _matrice_temps(temps: pd.DataFrame, vers_id: dict) -> dict:
    """{(a, b): minutes} avec identifiants zone/site, symétrisé par le minimum.

    M8 peut donner les temps avec les nœuds du graphe ("N01") ou directement avec
    les identifiants de zone/site ("Z01", "S01") : les deux sont acceptés.
    """
    t = {}
    for o, d, m in temps[["origine", "destination", "temps_min"]].itertuples(index=False):
        o, d = vers_id.get(o, o), vers_id.get(d, d)
        if o == d or pd.isna(m):
            continue
        for cle in ((o, d), (d, o)):
            t[cle] = min(float(m), t.get(cle, math.inf))
    return t


# --------------------------------------------------------------------------- #
# Partie A — localisation des bases (PLNE)
# --------------------------------------------------------------------------- #
def solve(data: dict, upstream: dict, params: dict) -> dict:
    """Résout M3 (bases + réseau radio).

    Args:
        data: {"nodes": DataFrame} — data/mocks/nodes.csv (zones et sites candidats).
        upstream: sorties amont, à plat ou par module :
            - "temps" (M8, obligatoire), "isolees" (M8, optionnel),
            - "couverture" (M2, optionnel), "budgets" (M1, optionnel).
        params: voir PARAMS_DEFAUT.

    Returns:
        dict {status, objective, tables, kpis, outputs} ; outputs respecte
        core/contracts.py (bases, affectation, liaisons_radio).
    """
    p = {**PARAMS_DEFAUT, **(params or {})}
    t0 = time.perf_counter()

    # ---- Données de la ville ------------------------------------------------
    nodes = data["nodes"]
    df_z = nodes[nodes["type"] == "zone"].set_index("zone")
    df_s = nodes[nodes["type"] == "site"].set_index("site")
    zones, sites = list(df_z.index), list(df_s.index)
    vers_id = {**dict(zip(df_z["node"], df_z.index)), **dict(zip(df_s["node"], df_s.index))}
    coord = {i: (float(r.lat), float(r.lon)) for i, r in df_z.iterrows()}
    coord.update({j: (float(r.lat), float(r.lon)) for j, r in df_s.iterrows()})
    f = {j: float(df_s.at[j, "cout_fixe_base"]) for j in sites}

    # ---- Sorties amont ------------------------------------------------------
    temps = _amont(upstream, "m8", "temps")
    if temps is None:
        raise ValueError("M3 : la matrice des temps de M8 est absente (upstream['temps']).")
    t = _matrice_temps(temps, vers_id)

    isolees_df = _amont(upstream, "m8", "isolees")
    isolees = set(isolees_df["zone"]) if isolees_df is not None else set()

    couverture = _amont(upstream, "m2", "couverture")
    non_couvertes = (set(couverture.loc[couverture["couverte"] == 0, "zone"])
                     if couverture is not None else set())

    budgets = _amont(upstream, "m1", "budgets")
    if budgets and "B_bases" in budgets:
        budget = float(budgets["B_bases"])
    else:
        budget = float(p["B_bases"])

    # ---- Sites interdits (7) ------------------------------------------------
    interdits = set(p["sites_interdits"]) | {
        j for j in sites if df_s.at[j, "zone"] in isolees
    }
    autorises = [j for j in sites if j not in interdits]

    # ---- Ensembles N(i) -----------------------------------------------------
    T_max = float(p["T_max_min"])
    N, hors_delai, sans_acces = {}, [], []
    for i in zones:
        if i in isolees:
            continue
        atteignables = [j for j in autorises if (i, j) in t]
        if not atteignables:
            sans_acces.append(i)  # aucune route : traitée comme une zone isolée
            continue
        N[i] = [j for j in atteignables if t[i, j] <= T_max]
        if not N[i]:
            # Aucun site à moins de T_max : on garde le site le plus proche pour que
            # la zone reste desservie, et on le signale dans les tables.
            N[i] = [min(atteignables, key=lambda j: t[i, j])]
            hors_delai.append(i)
    actives = list(N)
    zones_sans_route = isolees | set(sans_acces)

    # « Au moins 2 » bases : risque élevé ou zone non couverte par les capteurs (M2)
    k = {}
    for i in actives:
        demande = 2 if (float(df_z.at[i, "risque"]) >= p["seuil_risque_eleve"]
                        or i in non_couvertes) else 1
        k[i] = min(demande, len(N[i]))

    # ---- Modèle -------------------------------------------------------------
    m = gp.Model("M3_Bases")
    m.Params.OutputFlag = 0
    m.Params.TimeLimit = float(p["time_limit_s"])

    y = m.addVars(sites, vtype=GRB.BINARY, name="y")
    paires = [(i, j) for i in actives for j in N[i]]
    x = m.addVars(paires, vtype=GRB.BINARY, name="x")
    redondants = [i for i in actives if k[i] >= 2]
    manque = m.addVars(redondants, lb=0.0, name="manque")

    m.setObjective(
        gp.quicksum(f[j] * y[j] for j in sites)
        + p["epsilon"] * gp.quicksum(t[i, j] * x[i, j] for i, j in paires)
        + p["penalite_redondance"] * gp.quicksum(manque[i] for i in redondants),
        GRB.MINIMIZE,
    )
    for i in actives:
        m.addConstr(gp.quicksum(y[j] for j in N[i]) >= 1, name=f"couverture_{i}")
        if i in manque:
            m.addConstr(gp.quicksum(y[j] for j in N[i]) + manque[i] >= k[i],
                        name=f"redondance_{i}")
        m.addConstr(gp.quicksum(x[i, j] for j in N[i]) == 1, name=f"affectation_{i}")
        for j in N[i]:
            m.addConstr(x[i, j] <= y[j], name=f"ouverte_{i}_{j}")
    if {"demande_vivres_t", "capacite_base"} <= set(nodes.columns):
        q = {i: float(df_z.at[i, "demande_vivres_t"]) for i in actives}
        for j in sites:
            cap = float(df_s.at[j, "capacite_base"]) * p["facteur_capacite"]
            m.addConstr(gp.quicksum(q[i] * x[i, j] for i in actives if (i, j) in x)
                        <= cap * y[j], name=f"capacite_{j}")
    m.addConstr(gp.quicksum(f[j] * y[j] for j in sites) <= budget, name="budget_bases")
    for j in interdits:
        m.addConstr(y[j] == 0, name=f"interdit_{j}")

    m.optimize()
    if m.Status == GRB.INFEASIBLE:
        cout_min = _cout_couverture_simple(N, f)
        raise RuntimeError(
            f"M3 : aucune solution. Budget B_bases = {budget:,.0f} DT ; couvrir chaque "
            f"zone en moins de {T_max:g} min coûte au moins ~{cout_min:,.0f} DT "
            "(ou capacités insuffisantes). Augmenter B_bases ou T_max."
        )
    if m.SolCount == 0:
        raise RuntimeError(f"M3 : pas de solution trouvée (statut Gurobi {m.Status}).")
    statut = "optimal" if m.Status == GRB.OPTIMAL else "time_limit"

    # ---- Lecture de la solution --------------------------------------------
    bases = [j for j in sites if y[j].X > 0.5]
    affect = {i: next(j for j in N[i] if x[i, j].X > 0.5) for i in actives}
    for i in sorted(zones_sans_route):
        # Pas d'accès routier : rattachée à la base ouverte la plus proche à vol
        # d'oiseau (intervention en équipe nautique, voir M4).
        if bases:
            affect[i] = min(bases, key=lambda j: _haversine_km(*coord[i], *coord[j]))

    df_bases = pd.DataFrame({"base": bases})
    df_affect = pd.DataFrame(
        [{"zone": i, "base": affect[i]} for i in zones if i in affect],
        columns=["zone", "base"],
    )

    # ---- Partie B — réseau radio (Kruskal) ----------------------------------
    radio = reseau_radio(bases, coord, df_z, df_s, nodes, zones_sans_route, p)

    outputs = {
        "bases": df_bases,
        "affectation": df_affect,
        "liaisons_radio": radio["liaisons"],
    }
    check_outputs("m3", outputs)

    # ---- Analyse CH3 : relaxation linéaire, arrondi, Branch and Bound -------
    analyse = _analyse_relaxation(m, y, N, f, budget, sites)

    # ---- Tables détaillées --------------------------------------------------
    lignes = []
    for i in zones:
        j = affect.get(i)
        if i in isolees:
            mode = "isolée (M8) : accès nautique"
        elif i in sans_acces:
            mode = "sans route : accès nautique"
        elif i in hors_delai:
            mode = f"hors délai (> {T_max:g} min)"
        else:
            mode = "route"
        lignes.append({
            "zone": i,
            "nom": df_z.at[i, "nom"],
            "base": j,
            "temps_min": t.get((i, j)) if j and i in actives else None,
            "nb_bases_a_portee": sum(1 for b in N.get(i, []) if b in bases),
            "bases_exigees": k.get(i, 0),
            "manque_redondance": round(manque[i].X) if i in manque else 0,
            "mode_acces": mode,
        })
    df_detail = pd.DataFrame(lignes)

    df_sites_tab = pd.DataFrame([{
        "site": j,
        "nom": df_s.at[j, "nom"],
        "cout_fixe_dt": f[j],
        "ouverte": int(j in bases),
        "interdit": int(j in interdits),
        "zones_desservies": ", ".join(sorted(i for i, b in affect.items() if b == j)),
        "lat": coord[j][0],
        "lon": coord[j][1],
    } for j in sites])

    temps_route = df_detail["temps_min"].dropna()
    cout_bases = sum(f[j] for j in bases)
    kpis = {
        "nb_bases": len(bases),
        "cout_bases_dt": cout_bases,
        "budget_bases_dt": budget,
        "budget_restant_dt": budget - cout_bases,
        "cout_radio_dt": radio["cout_total"],
        "nb_liaisons_radio": len(radio["liaisons"]),
        "temps_moyen_min": round(float(temps_route.mean()), 2) if len(temps_route) else 0.0,
        "temps_max_min": float(temps_route.max()) if len(temps_route) else 0.0,
        "zones_hors_delai": len(hors_delai),
        "zones_sans_route": len(zones_sans_route),
        "zones_sans_redondance": int(sum(1 for i in redondants if manque[i].X > 0.5)),
        "objectif_plne": float(m.ObjVal),
        "objectif_relaxation": analyse["objectif_relaxation"],
        "ecart_relaxation_pct": analyse["ecart_relaxation_pct"],
        "arrondi_realisable": analyse["arrondi_realisable"],
        "noeuds_branch_and_bound": analyse["noeuds_bb"],
        "gap_mip_pct": analyse["gap_mip_pct"],
        "temps_calcul_s": round(time.perf_counter() - t0, 3),
    }

    return {
        "status": statut,
        "objective": float(m.ObjVal),
        "tables": {
            "bases": df_bases,
            "affectation": df_detail,
            "sites": df_sites_tab,
            "liaisons_radio": radio["liaisons"],
            "aretes_candidates": radio["aretes"],
            "trace_kruskal": radio["trace"],
            "sommets_radio": radio["sommets"],
            "relaxation": analyse["table"],
        },
        "kpis": kpis,
        "outputs": outputs,
    }


def _cout_couverture_simple(N: dict, f: dict) -> float:
    """Borne indicative pour le message d'erreur : coût glouton de couverture."""
    a_couvrir, cout = set(N), 0.0
    while a_couvrir:
        j = max({j for i in a_couvrir for j in N[i]},
                key=lambda j: sum(1 for i in a_couvrir if j in N[i]) / f[j])
        cout += f[j]
        a_couvrir = {i for i in a_couvrir if j not in N[i]}
    return cout


def _analyse_relaxation(m, y, N, f, budget, sites) -> dict:
    """Relaxation linéaire, arrondi de y et statistiques de Branch and Bound (CH3)."""
    noeuds = int(m.NodeCount)
    gap = float(m.MIPGap) * 100 if m.IsMIP else 0.0
    obj_entier = float(m.ObjVal)

    relax = m.relax()
    relax.Params.OutputFlag = 0
    relax.optimize()
    obj_lp = float(relax.ObjVal) if relax.Status == GRB.OPTIMAL else float("nan")
    y_lp = {j: relax.getVarByName(y[j].VarName).X for j in sites} \
        if relax.Status == GRB.OPTIMAL else {}

    # Arrondi au plus proche : la solution est-elle encore réalisable ?
    y_arr = {j: 1 if v >= 0.5 else 0 for j, v in y_lp.items()}
    couvre = all(any(y_arr.get(j, 0) for j in N[i]) for i in N)
    cout_arr = sum(f[j] * y_arr.get(j, 0) for j in sites)
    realisable = couvre and cout_arr <= budget + 1e-6

    table = pd.DataFrame([{
        "site": j,
        "y_relaxation": round(y_lp.get(j, float("nan")), 4),
        "y_arrondi": y_arr.get(j),
        "y_entier": int(y[j].X > 0.5),
    } for j in sites])
    ecart = (obj_entier - obj_lp) / obj_entier * 100 if obj_entier else 0.0
    return {
        "objectif_relaxation": round(obj_lp, 2),
        "ecart_relaxation_pct": round(ecart, 2),
        "noeuds_bb": noeuds,
        "gap_mip_pct": round(gap, 4),
        "arrondi_realisable": realisable,
        "cout_arrondi_dt": cout_arr,
        "table": table,
    }


# --------------------------------------------------------------------------- #
# Partie B — réseau radio
# --------------------------------------------------------------------------- #
def reseau_radio(bases, coord, df_z, df_s, nodes, zones_sans_route, p) -> dict:
    """Construit le graphe complet bases + centre et applique Kruskal."""
    centre = p["centre_id"]
    ligne_c = nodes[nodes["node"] == p["centre_node"]]
    if ligne_c.empty:
        raise ValueError(f"M3 : nœud du centre de commandement introuvable ({p['centre_node']}).")
    coord = {**coord, centre: (float(ligne_c.iloc[0].lat), float(ligne_c.iloc[0].lon))}
    sommets = [centre] + list(bases)

    # Zones inondées : paramètre, sinon risque élevé + zones sans accès routier.
    if p["zones_inondees"] is not None:
        inondees = set(p["zones_inondees"])
    else:
        inondees = set(df_z.index[df_z["risque"] >= p["seuil_risque_eleve"]]) | set(zones_sans_route)
    zone_du_centre = ligne_c.iloc[0].get("zone")

    aretes, lignes = [], []
    for u in range(len(sommets)):
        for v in range(u + 1, len(sommets)):
            a, b = sommets[u], sommets[v]
            dist = _haversine_km(*coord[a], *coord[b])
            traversees = sorted(
                z for z in inondees
                if not (z == zone_du_centre and centre in (a, b))  # le centre lui-même
                and _distance_point_segment_km(coord[z], coord[a], coord[b])
                <= p["rayon_inondation_km"]
            )
            cout = dist * p["cout_radio_km"] + (p["cout_relais_dt"] if traversees else 0.0)
            cout = round(cout, 2)
            aretes.append((a, b, cout))
            lignes.append({"base_a": a, "base_b": b, "distance_km": round(dist, 3),
                           "relais": int(bool(traversees)),
                           "zones_traversees": ", ".join(traversees), "cout_dt": cout})

    arbre, trace = kruskal(sommets, aretes)
    df_liaisons = pd.DataFrame(arbre, columns=["base_a", "base_b", "cout_dt"])
    df_liaisons["cout_dt"] = df_liaisons["cout_dt"].astype(float)
    df_sommets = pd.DataFrame([{"sommet": s, "lat": coord[s][0], "lon": coord[s][1],
                                "type": "centre" if s == centre else "base"} for s in sommets])
    return {
        "liaisons": df_liaisons,
        "aretes": pd.DataFrame(lignes, columns=["base_a", "base_b", "distance_km", "relais",
                                                "zones_traversees", "cout_dt"]),
        "trace": pd.DataFrame(trace, columns=["etape", "a", "b", "cout", "decision",
                                              "composantes"]),
        "sommets": df_sommets,
        "cout_total": float(df_liaisons["cout_dt"].sum()),
    }
