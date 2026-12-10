"""M6 — Production d'énergie de crise (PL, multi-périodes).

Décide combien chaque source produit à chaque période pour alimenter les sites
critiques quand la crue coupe une partie du réseau.
Une période = 2 h. Puissances en kW, énergies en kWh.

Sortie vers M7 (puissance_dispo) : la production nette du réseau à chaque
période (production + décharge − charge des batteries), répartie entre les
postes électriques proportionnellement à la capacité de borne de chaque site.
Les postes sont les sites du gouvernorat (identifiants S0001…, données réelles),
ou la liste de la maquette (S01…S06) si aucune donnée n'est fournie.
"""
from pathlib import Path

import gurobipy as gp
from gurobipy import GRB
import pandas as pd

from core.contracts import check_outputs

RACINE = Path(__file__).resolve().parents[2]
MOCKS = RACINE / "data" / "mocks"
DUREE_H = 2  # une période = 2 h


def _lire_entrees():
    sources = pd.read_csv(MOCKS / "m6_sources.csv")
    capacites = pd.read_csv(MOCKS / "m6_capacites.csv")
    sites = pd.read_csv(MOCKS / "m6_sites.csv")
    demande = pd.read_csv(MOCKS / "m6_demande.csv")
    return sources, capacites, sites, demande


def _parts_postes(data: dict) -> dict:
    """Part de la production de chaque poste (les parts font 1).

    Données réelles : poids = capacite_borne_kw de chaque site du gouvernorat.
    Sinon (tests, maquette) : poids égaux sur les postes de m6_postes.csv.
    """
    nodes = data.get("nodes")
    if isinstance(nodes, pd.DataFrame) and {"type", "site", "capacite_borne_kw"}.issubset(
            nodes.columns):
        sites = nodes.loc[(nodes["type"] == "site") & nodes["site"].notna()]
        poids = dict(zip(sites["site"].astype(str),
                         pd.to_numeric(sites["capacite_borne_kw"], errors="coerce")
                         .fillna(0.0).astype(float)))
    else:
        poids = {p: 1.0 for p in pd.read_csv(MOCKS / "m6_postes.csv")["poste"]}
    total = sum(poids.values())
    if total <= 0:
        raise ValueError("M6 : aucun poste avec une capacité de borne > 0.")
    return {p: w / total for p, w in poids.items()}


def solve(data: dict, upstream: dict, params: dict) -> dict:
    sources, capacites, sites, demande = _lire_entrees()

    # Budget carburant : vient de M1 si disponible, sinon valeur par défaut
    b_energie = params.get("B_energie",
                           upstream.get("budgets", {}).get("B_energie", 200000))
    s_max = params.get("S_max_kwh", 300)     # capacité batteries (kWh)
    p_bat = params.get("P_bat_kw", 100)      # puissance max charge/décharge (kW)
    s0 = params.get("S0_kwh", 0)             # charge initiale des batteries (kWh)

    periodes = sorted(capacites["periode"].unique())
    G = list(sources["source"])
    L = list(sites["site"])
    facteur = params.get("facteur_capacite", {})  # ex. {"groupe": 0.5} : panne partielle
    cap = {(r.source, r.periode): r.capacite_kw * facteur.get(r.source, 1.0)
           for r in capacites.itertuples()}
    dem = {(r.site, r.periode): r.demande_kw for r in demande.itertuples()}
    carburant = [r.source for r in sources.itertuples() if r.carburant == 1]
    # Scénario S4 : prix du carburant × facteur (seules les sources à carburant sont touchées)
    facteur_carburant = params.get("facteur_cout_carburant", 1.0)
    cout = {r.source: r.cout_dt_kwh * (facteur_carburant if r.source in carburant else 1.0)
            for r in sources.itertuples()}
    penalite = dict(zip(sites["site"], sites["penalite_dt_kwh"]))
    priorite = dict(zip(sites["site"], sites["priorite"]))

    m = gp.Model("m6_energie")
    m.Params.OutputFlag = 0

    # Variables continues
    p = m.addVars(G, periodes, lb=0, name="p")          # production (kW)
    e = m.addVars(L, periodes, lb=0, name="e")          # délestage (kW)
    ch = m.addVars(periodes, lb=0, ub=p_bat, name="ch")  # charge batteries (kW)
    dis = m.addVars(periodes, lb=0, ub=p_bat, name="dis")  # décharge (kW)
    s = m.addVars(periodes, lb=0, ub=s_max, name="s")   # stock batteries (kWh)

    for g in G:
        for t in periodes:
            m.addConstr(p[g, t] <= cap.get((g, t), 0), name=f"cap_{g}_{t}")

    for l in L:
        for t in periodes:
            m.addConstr(e[l, t] <= dem[(l, t)], name=f"dem_{l}_{t}")
            if priorite[l] == 1:  # site critique : jamais délesté
                m.addConstr(e[l, t] == 0, name=f"critique_{l}_{t}")

    # Bilan : production + batteries >= demande servie (le surplus n'est pas utile)
    for t in periodes:
        m.addConstr(
            gp.quicksum(p[g, t] for g in G) + dis[t] - ch[t]
            >= gp.quicksum(dem[(l, t)] - e[l, t] for l in L),
            name=f"bilan_{t}",
        )

    # Stock des batteries : s(t) = s(t-1) + énergie chargée - énergie déchargée
    for t in periodes:
        precedent = s0 if t == periodes[0] else s[t - 1]
        m.addConstr(s[t] == precedent + DUREE_H * (ch[t] - dis[t]), name=f"stock_{t}")

    # Budget carburant (en DT) venant de M1
    m.addConstr(
        gp.quicksum(DUREE_H * cout[g] * p[g, t] for g in carburant for t in periodes)
        <= b_energie,
        name="budget_carburant",
    )

    # Objectif : coût de production + pénalité pour l'énergie non fournie
    m.setObjective(
        gp.quicksum(DUREE_H * cout[g] * p[g, t] for g in G for t in periodes)
        + gp.quicksum(DUREE_H * penalite[l] * e[l, t] for l in L for t in periodes),
        GRB.MINIMIZE,
    )
    m.optimize()

    if m.Status != GRB.OPTIMAL:
        statut = "infeasible" if m.Status == GRB.INFEASIBLE else "time_limit"
        return {"status": statut, "objective": None, "tables": {}, "kpis": {},
                "outputs": {}}

    # Résultats
    production = pd.DataFrame([
        {"source": g, "periode": t, "kw": p[g, t].X} for g in G for t in periodes
    ])
    delestage = pd.DataFrame([
        {"site": l, "periode": t, "kwh": e[l, t].X * DUREE_H} for l in L for t in periodes
    ])

    # Puissance nette du réseau à chaque période, puis répartie entre les postes
    net = {t: sum(p[g, t].X for g in G) + dis[t].X - ch[t].X for t in periodes}
    parts = _parts_postes(data)
    puissance = pd.DataFrame([
        {"poste": q, "periode": int(t), "kw_dispo": max(0.0, net[t]) * parts[q]}
        for q in parts for t in periodes
    ])

    kpis = {
        "cout_total_dt": round(m.ObjVal, 2),
        "energie_delestee_kwh": round(float(delestage["kwh"].sum()), 2),
        "energie_delestee_critique_kwh": round(float(
            delestage[delestage["site"].map(priorite) == 1]["kwh"].sum()), 2),
        "gap": 0.0,
    }
    outputs = {"production": production, "puissance_dispo": puissance,
               "delestage": delestage}
    check_outputs("m6", outputs)
    return {"status": "optimal", "objective": m.ObjVal,
            "tables": {"production": production, "delestage": delestage},
            "kpis": kpis, "outputs": outputs}