"""M3 — Bases de secours (PLNE, couverture par ensembles) + réseau radio (Kruskal).

Partie A — localisation (PLNE / PLM, CH3 « exemple des casernes ») :
    Ensembles  : J sites candidats, I zones ; A(i) = sites reliés à la zone i par
                 la route ; N(i) = sites de A(i) à moins de T_max minutes (temps M8).
                 Si N(i) est vide, la zone est « hors délai » et N(i) = A(i).
    Variables  : y(j) binaire (ouvrir la base j) ; x(i,j) binaire (la zone i dépend
                 de la base j) ; w(i,j) >= 0 (tonnes de vivres de j vers i) ;
                 écarts pénalisés : nd(i) zone non desservie, m(i) seconde base
                 manquante, p(i) tonnes non livrées.
    Objectif   : min Σ f(j)·y(j) + ε·Σ t(i,j)·x(i,j) + ε_w·Σ t(i,j)·w(i,j)
                     + P_nd·Σ nd(i) + P_red·Σ m(i) + P_pen·Σ p(i)
    Contraintes:
        (1) Σ_{j∈N(i)} y(j) + nd(i) >= 1             couverture de chaque zone
        (2) Σ_{j∈N(i)} y(j) + m(i) >= k(i)           « au moins 2 » bases (risque élevé
                                                      ou zone non couverte par M2)
        (3) Σ_{j∈N(i)} x(i,j) + nd(i) = 1            une seule base de rattachement
        (4) x(i,j) <= y(j)                           base ouverte (« si… alors »)
        (5) Σ_{j∈A(i)} w(i,j) + p(i) = q(i)          ravitaillement de la zone
        (6) w(i,j) <= q(i)·y(j)                      seulement depuis une base ouverte
        (7) Σ_i w(i,j) <= Cap(j)·y(j)                capacité (charge fixe)
        (8) Σ f(j)·y(j) <= B_bases                   budget M1 (sac à dos)
        (9) y(j) = 0 si site interdit ou en zone isolée (M8)

    Les pénalités sont hiérarchisées : P_nd = 1e7 > P_red = 1e6 > coût d'une base
    (~1e5) > P_pen = 1 000 DT/t. Tant que le budget le permet, (1) et (2) agissent
    comme des contraintes dures ; sinon le modèle reste réalisable et indique ce
    qui manque (zones non desservies, redondance, tonnes non livrées) au lieu de
    bloquer toute la chaîne. Le ravitaillement w permet à une grande zone (ex.
    Tunis, 175 t) d'être servie par plusieurs bases.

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
from modules.m3_bases.temps import temps_provisoires

PARAMS_DEFAUT = {
    "T_max_min": 15.0,              # délai maximal base -> zone (minutes)
    "epsilon": 1.0,                 # poids des temps d'affectation (DT / minute)
    "epsilon_vivres": 0.01,         # poids des temps de ravitaillement (DT / t / minute)
    "seuil_risque_eleve": 9,        # risque >= seuil => « au moins 2 » bases
    "B_bases": 300000.0,            # budget de repli si M1 n'est pas fourni
    "penalite_non_desservie": 1e7,  # P_nd : zone sans base de rattachement
    "penalite_redondance": 1e6,     # P_red : seconde base manquante
    "penalite_penurie_dt_t": 1000.0,  # P_pen : tonne de vivres non livrée
    "facteur_capacite": 0.001,      # capacite_base (kg) -> tonnes, comme demande_vivres_t
    "sites_interdits": [],          # ex. ["S02"] pour le scénario S5
    "centre_id": "CC",              # identifiant du centre de commandement
    "centre_node": None,            # None => zone la plus peuplée de la sélection
    "cout_radio_km": 1300.0,        # DT par km de liaison radio
    "cout_relais_dt": 5000.0,       # relais si la liaison traverse une zone inondée
    "zones_inondees": None,         # None => zones à risque >= seuil + zones sans route
    "rayon_inondation_km": 1.5,     # rayon de la zone inondée autour de son centre
    "facteur_inondation": 1.5,      # temps provisoires : arc inondé ralenti (crue moyenne)
    "routes_coupees": False,        # temps provisoires : True => arcs inondés supprimés (S1)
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
        data: {"nodes": DataFrame, "roads": DataFrame (optionnel)}.
            nodes : zones et sites candidats (mocks ou core.loader filtré par
            gouvernorat). roads : réseau COMPLET, utilisé seulement si M8 n'a pas
            fourni les temps (temps provisoires, voir temps.py).
        upstream: sorties amont, à plat ou par module :
            - "temps" (M8 ; sinon calculés depuis data["roads"]), "isolees" (M8),
            - "couverture" (M2), "budgets" (M1) — tous optionnels.
        params: voir PARAMS_DEFAUT.

    Returns:
        dict {status, objective, tables, kpis, outputs} ; outputs respecte
        core/contracts.py (bases, affectation, liaisons_radio).
        Si les vivres sont calculés, tables["approvisionnement_exact"] contient
        les quantités du solveur destinées au mode flotte de M5.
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
    if temps is not None:
        source_temps = "M8"
    elif data.get("roads") is not None:
        temps = temps_provisoires(nodes, data["roads"], p["facteur_inondation"],
                                  p["routes_coupees"])
        source_temps = "provisoire (networkx sur roads)"
    else:
        raise ValueError("M3 : la matrice des temps de M8 est absente (upstream['temps']) "
                         "et data['roads'] n'est pas fourni pour la calculer.")
    t = _matrice_temps(temps, vers_id)

    isolees_df = _amont(upstream, "m8", "isolees")
    isolees = set(isolees_df["zone"]) & set(zones) if isolees_df is not None else set()

    couverture = _amont(upstream, "m2", "couverture")
    non_couvertes = (set(couverture.loc[couverture["couverte"] == 0, "zone"])
                     if couverture is not None else set())

    budgets = _amont(upstream, "m1", "budgets")
    budget = float(budgets["B_bases"]) if budgets and "B_bases" in budgets else float(p["B_bases"])

    # ---- Sites interdits (9) ------------------------------------------------
    interdits = set(p["sites_interdits"]) | {
        j for j in sites if df_s.at[j, "zone"] in isolees
    }
    autorises = [j for j in sites if j not in interdits]

    # ---- Ensembles A(i), N(i) -----------------------------------------------
    T_max = float(p["T_max_min"])
    A, N, hors_delai, sans_acces = {}, {}, [], []
    for i in zones:
        if i in isolees:
            continue
        A[i] = [j for j in autorises if (i, j) in t]
        if not A[i]:
            sans_acces.append(i)  # aucune route vers un site : traitée comme isolée
            del A[i]
            continue
        N[i] = [j for j in A[i] if t[i, j] <= T_max]
        if not N[i]:
            N[i] = list(A[i])  # aucun site à temps : toute base accessible convient
            hors_delai.append(i)
    actives = list(N)
    zones_sans_route = isolees | set(sans_acces)

    # « Au moins 2 » bases : risque élevé ou zone non couverte par les capteurs (M2)
    k = {}
    for i in actives:
        demande = 2 if (float(df_z.at[i, "risque"]) >= p["seuil_risque_eleve"]
                        or i in non_couvertes) else 1
        k[i] = min(demande, len(N[i]))

    avec_vivres = {"demande_vivres_t", "capacite_base"} <= set(nodes.columns)
    q = {i: float(df_z.at[i, "demande_vivres_t"]) if avec_vivres else 0.0 for i in actives}
    cap = {j: float(df_s.at[j, "capacite_base"]) * p["facteur_capacite"] if avec_vivres else 0.0
           for j in sites}

    # ---- Modèle -------------------------------------------------------------
    m = gp.Model("M3_Bases")
    m.Params.OutputFlag = 0
    m.Params.TimeLimit = float(p["time_limit_s"])

    y = m.addVars(sites, vtype=GRB.BINARY, name="y")
    paires = [(i, j) for i in actives for j in N[i]]
    x = m.addVars(paires, vtype=GRB.BINARY, name="x")
    nd = m.addVars(actives, lb=0.0, ub=1.0, name="non_desservie")
    redondants = [i for i in actives if k[i] >= 2]
    manque = m.addVars(redondants, lb=0.0, name="manque")
    flux = [(i, j) for i in actives for j in A[i]] if avec_vivres else []
    w = m.addVars(flux, lb=0.0, name="vivres")
    penurie = m.addVars(actives if avec_vivres else [], lb=0.0, name="penurie")

    m.setObjective(
        gp.quicksum(f[j] * y[j] for j in sites)
        + p["epsilon"] * gp.quicksum(t[i, j] * x[i, j] for i, j in paires)
        + p["epsilon_vivres"] * gp.quicksum(t[i, j] * w[i, j] for i, j in flux)
        + p["penalite_non_desservie"] * nd.sum()
        + p["penalite_redondance"] * manque.sum()
        + p["penalite_penurie_dt_t"] * penurie.sum(),
        GRB.MINIMIZE,
    )
    for i in actives:
        m.addConstr(gp.quicksum(y[j] for j in N[i]) + nd[i] >= 1, name=f"couverture_{i}")
        if i in manque:
            m.addConstr(gp.quicksum(y[j] for j in N[i]) + manque[i] >= k[i],
                        name=f"redondance_{i}")
        m.addConstr(gp.quicksum(x[i, j] for j in N[i]) + nd[i] == 1, name=f"affectation_{i}")
        for j in N[i]:
            m.addConstr(x[i, j] <= y[j], name=f"ouverte_{i}_{j}")
    if avec_vivres:
        for i in actives:
            m.addConstr(gp.quicksum(w[i, j] for j in A[i]) + penurie[i] == q[i],
                        name=f"ravitaillement_{i}")
            for j in A[i]:
                m.addConstr(w[i, j] <= q[i] * y[j], name=f"depuis_ouverte_{i}_{j}")
        for j in sites:
            m.addConstr(gp.quicksum(w[i, j] for i in actives if (i, j) in w) <= cap[j] * y[j],
                        name=f"capacite_{j}")
    m.addConstr(gp.quicksum(f[j] * y[j] for j in sites) <= budget, name="budget_bases")
    for j in interdits:
        m.addConstr(y[j] == 0, name=f"interdit_{j}")

    m.optimize()
    if m.SolCount == 0:
        raise RuntimeError(f"M3 : pas de solution trouvée (statut Gurobi {m.Status}).")
    statut = "optimal" if m.Status == GRB.OPTIMAL else "time_limit"

    # ---- Lecture de la solution --------------------------------------------
    bases = [j for j in sites if y[j].X > 0.5]
    affect, non_desservies = {}, []
    for i in actives:
        choix = [j for j in N[i] if x[i, j].X > 0.5]
        if choix:
            affect[i] = choix[0]
        else:
            non_desservies.append(i)
    for i in non_desservies + sorted(zones_sans_route):
        # Pas de base dans N(i) (budget) ou pas de route : rattachée à la base ouverte
        # la plus proche (par la route si possible, sinon à vol d'oiseau), pour que
        # M4 / M5 aient toujours une base de départ.
        if bases:
            affect[i] = min(bases, key=lambda j: (t.get((i, j), math.inf),
                                                  _haversine_km(*coord[i], *coord[j])))

    df_bases = pd.DataFrame({"base": bases}, columns=["base"])
    df_affect = pd.DataFrame(
        [{"zone": i, "base": affect[i]} for i in zones if i in affect],
        columns=["zone", "base"],
    )

    # ---- Partie B — réseau radio (Kruskal) ----------------------------------
    radio = reseau_radio(bases, coord, df_z, nodes, zones_sans_route, p)

    outputs = {
        "bases": df_bases,
        "affectation": df_affect,
        "liaisons_radio": radio["liaisons"],
    }
    check_outputs("m3", outputs)

    # ---- Analyse CH3 : relaxation linéaire, arrondi, Branch and Bound -------
    analyse = _analyse_relaxation(m, y, N, f, budget, sites)

    # ---- Tables détaillées --------------------------------------------------
    livre = {i: sum(w[i, j].X for j in A[i]) if avec_vivres and i in A else 0.0 for i in zones}
    lignes = []
    for i in zones:
        j = affect.get(i)
        if i in isolees:
            mode = "isolée (M8) : accès nautique"
        elif i in sans_acces:
            mode = "sans route : accès nautique"
        elif i in non_desservies:
            mode = "non desservie (budget)"
        elif i in hors_delai:
            mode = f"hors délai (> {T_max:g} min)"
        else:
            mode = "route"
        lignes.append({
            "zone": i,
            "nom": df_z.at[i, "nom"],
            "base": j,
            "temps_min": t.get((i, j)) if j else None,
            "nb_bases_a_portee": sum(1 for b in N.get(i, []) if b in bases),
            "bases_exigees": k.get(i, 0),
            "manque_redondance": round(manque[i].X) if i in manque else 0,
            "vivres_t": q.get(i, 0.0),
            "livre_t": round(livre[i], 3),
            "penurie_t": round(penurie[i].X, 3) if i in penurie else 0.0,
            "mode_acces": mode,
        })
    df_detail = pd.DataFrame(lignes)

    lots_vivres = []
    for i, j in flux:
        tonnes = w[i, j].X
        if tonnes > 0:
            lots_vivres.append((i, j, tonnes))
    df_lots = pd.DataFrame(lots_vivres, columns=["zone", "base", "tonnes"])
    # Une base fermée ne peut pas livrer, même en cas de résidu numérique du solveur.
    df_vivres_exact = df_lots.loc[df_lots["base"].isin(bases)].reset_index(drop=True)
    df_vivres = df_lots.loc[df_lots["tonnes"].gt(1e-6)].reset_index(drop=True)
    df_vivres["tonnes"] = df_vivres["tonnes"].map(lambda tonnes: round(tonnes, 3))
    charge = df_vivres.groupby("base")["tonnes"].sum() if len(df_vivres) else pd.Series(dtype=float)

    df_sites_tab = pd.DataFrame([{
        "site": j,
        "nom": df_s.at[j, "nom"],
        "cout_fixe_dt": f[j],
        "ouverte": int(j in bases),
        "interdit": int(j in interdits),
        "zones_desservies": ", ".join(sorted(i for i, b in affect.items() if b == j)),
        "capacite_t": round(cap[j], 3),
        "charge_t": round(float(charge.get(j, 0.0)), 3),
        "lat": coord[j][0],
        "lon": coord[j][1],
    } for j in sites])

    temps_route = df_detail.loc[df_detail["mode_acces"].isin(
        ["route", f"hors délai (> {T_max:g} min)"]), "temps_min"].dropna()
    cout_bases = sum(f[j] for j in bases)
    kpis = {
        "nb_bases": len(bases),
        "cout_bases_dt": cout_bases,
        "budget_bases_dt": budget,
        "budget_restant_dt": budget - cout_bases,
        "cout_radio_dt": radio["cout_total"],
        "nb_liaisons_radio": len(radio["liaisons"]),
        "temps_moyen_min": round(float(temps_route.mean()), 2) if len(temps_route) else 0.0,
        "temps_max_min": round(float(temps_route.max()), 2) if len(temps_route) else 0.0,
        "zones_hors_delai": len(hors_delai),
        "zones_sans_route": len(zones_sans_route),
        "zones_non_desservies": len(non_desservies),
        "zones_sans_redondance": int(sum(1 for i in redondants if manque[i].X > 0.5)),
        "demande_vivres_t": round(sum(q.values()), 3),
        "penurie_t": round(sum(v.X for v in penurie.values()), 3),
        "objectif_plne": float(m.ObjVal),
        "objectif_relaxation": analyse["objectif_relaxation"],
        "ecart_relaxation_pct": analyse["ecart_relaxation_pct"],
        "arrondi_realisable": analyse["arrondi_realisable"],
        "noeuds_branch_and_bound": analyse["noeuds_bb"],
        "gap_mip_pct": analyse["gap_mip_pct"],
        "nb_variables": int(m.NumVars),
        "nb_contraintes": int(m.NumConstrs),
        "source_temps": source_temps,
        "centre_node": radio["centre_node"],
        "temps_calcul_s": round(time.perf_counter() - t0, 3),
    }

    return {
        "status": statut,
        "objective": float(m.ObjVal),
        "tables": {
            "bases": df_bases,
            "affectation": df_detail,
            "sites": df_sites_tab,
            "approvisionnement": df_vivres,
            **({"approvisionnement_exact": df_vivres_exact} if avec_vivres else {}),
            "liaisons_radio": radio["liaisons"],
            "aretes_candidates": radio["aretes"],
            "trace_kruskal": radio["trace"],
            "sommets_radio": radio["sommets"],
            "relaxation": analyse["table"],
        },
        "kpis": kpis,
        "outputs": outputs,
    }


def _analyse_relaxation(m, y, N, f, budget, sites) -> dict:
    """Relaxation linéaire, arrondi de y et statistiques de Branch and Bound (CH3)."""
    noeuds = int(m.NodeCount)
    gap = float(m.MIPGap) * 100 if m.IsMIP else 0.0
    obj_entier = float(m.ObjVal)

    relax = m.relax()
    relax.Params.OutputFlag = 0
    relax.optimize()
    ok = relax.Status == GRB.OPTIMAL
    obj_lp = float(relax.ObjVal) if ok else float("nan")
    y_lp = {j: relax.getVarByName(y[j].VarName).X for j in sites} if ok else {}

    # Arrondi au plus proche : la solution est-elle encore réalisable ?
    y_arr = {j: 1 if v >= 0.5 else 0 for j, v in y_lp.items()}
    couvre = all(any(y_arr.get(j, 0) for j in N[i]) for i in N)
    cout_arr = sum(f[j] * y_arr.get(j, 0) for j in sites)
    realisable = bool(couvre and cout_arr <= budget + 1e-6)

    table = pd.DataFrame([{
        "site": j,
        "y_relaxation": round(y_lp.get(j, float("nan")), 4),
        "y_arrondi": y_arr.get(j),
        "y_entier": int(y[j].X > 0.5),
    } for j in sites], columns=["site", "y_relaxation", "y_arrondi", "y_entier"])
    ecart = (obj_entier - obj_lp) / obj_entier * 100 if obj_entier else 0.0
    return {
        "objectif_relaxation": round(obj_lp, 2),
        "ecart_relaxation_pct": round(ecart, 2) + 0.0,  # évite « -0.0 »
        "noeuds_bb": noeuds,
        "gap_mip_pct": round(gap, 4),
        "arrondi_realisable": realisable,
        "cout_arrondi_dt": cout_arr,
        "table": table,
    }


# --------------------------------------------------------------------------- #
# Partie B — réseau radio
# --------------------------------------------------------------------------- #
def _noeud_centre(nodes: pd.DataFrame, demande) -> pd.Series:
    """Ligne du centre de commandement : le nœud demandé, sinon la zone la plus peuplée."""
    if demande is not None:
        ligne = nodes[nodes["node"] == demande]
        if not ligne.empty:
            return ligne.iloc[0]
    zones = nodes[nodes["type"] == "zone"]
    if zones.empty:
        raise ValueError("M3 : aucune zone pour placer le centre de commandement.")
    return zones.loc[zones["population"].astype(float).idxmax()]


def reseau_radio(bases, coord, df_z, nodes, zones_sans_route, p) -> dict:
    """Construit le graphe complet bases + centre et applique Kruskal."""
    centre = p["centre_id"]
    ligne_c = _noeud_centre(nodes, p["centre_node"])
    coord = {**coord, centre: (float(ligne_c["lat"]), float(ligne_c["lon"]))}
    sommets = [centre] + list(bases)

    # Zones inondées : paramètre, sinon risque élevé + zones sans accès routier.
    if p["zones_inondees"] is not None:
        inondees = set(p["zones_inondees"]) & set(df_z.index)
    else:
        inondees = set(df_z.index[df_z["risque"] >= p["seuil_risque_eleve"]]) | set(zones_sans_route)
    zone_du_centre = ligne_c.get("zone")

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
        "centre_node": str(ligne_c["node"]),
    }
