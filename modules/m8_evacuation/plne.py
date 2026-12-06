"""M8 — Le plus court chemin écrit en PLNE et résolu par Gurobi (lien avec le CH3).

Sert à VÉRIFIER Dijkstra sur quelques paires (o, d), comme le demande le plan.

Modèle, pour une paire (o, d) sur un graphe G = (V, A) :
    variables   x(u,v) ∈ {0, 1}         1 si l'arc u -> v est emprunté
    objectif    min Σ temps(u,v) · x(u,v)
    contraintes pour chaque nœud n :
                Σ x(n,v) − Σ x(u,n) = 1 si n = o, −1 si n = d, 0 sinon
                (on part une fois de o, on arrive une fois en d, et à chaque
                 autre carrefour on ressort autant de fois qu'on entre)

Relaxation linéaire : avec 0 ≤ x ≤ 1 continu, Gurobi trouve déjà une solution
entière. La matrice des contraintes est une matrice d'incidence nœuds-arcs,
totalement unimodulaire : tous les sommets du polyèdre sont entiers.

Licence : la licence gratuite de gurobipy limite un modèle à 2000 variables et
2000 contraintes. Le graphe complet a ~12 800 arcs, on résout donc sur un
sous-graphe autour du chemin de Dijkstra (sous_graphe_autour). Comme ce
sous-graphe contient le chemin de Dijkstra, son optimum est le même que sur le
graphe complet : la comparaison reste juste.
"""

from __future__ import annotations

import time

import pandas as pd

from modules.m8_evacuation.dijkstra import dijkstra, reconstruire_chemin
from modules.m8_evacuation.graphe import Graphe, inverser, nombre_arcs

MAX_ARCS = 1800    # marge sous la limite de 2000 variables
MAX_NOEUDS = 1800  # marge sous la limite de 2000 contraintes
TOLERANCE = 1e-6


# --------------------------------------------------------------------------- #
# Sous-graphe
# --------------------------------------------------------------------------- #
def sous_graphe(graphe: Graphe, noeuds: set) -> Graphe:
    """Garde les nœuds donnés et les arcs entre eux."""
    return {u: {v: p for v, p in graphe[u].items() if v in noeuds}
            for u in noeuds if u in graphe}


def sous_graphe_autour(graphe: Graphe, chemin: list, max_arcs: int = MAX_ARCS,
                       max_noeuds: int = MAX_NOEUDS) -> Graphe:
    """Le chemin, puis ses voisins à 1, 2, 3… routes, tant que la taille le permet.

    Les voisins donnent à Gurobi d'autres itinéraires possibles : sans eux, le
    seul chemin du sous-graphe serait celui de Dijkstra et la vérification ne
    prouverait rien.
    """
    inverse = inverser(graphe)
    garde = set(chemin)
    while True:
        voisins = {v for u in garde for v in graphe.get(u, {})}
        voisins |= {v for u in garde for v in inverse.get(u, {})}
        nouveau = garde | voisins
        if nouveau == garde:
            break
        candidat = sous_graphe(graphe, nouveau)
        if len(candidat) > max_noeuds or nombre_arcs(candidat) > max_arcs:
            break
        garde = nouveau
    return sous_graphe(graphe, garde)


# --------------------------------------------------------------------------- #
# PLNE
# --------------------------------------------------------------------------- #
def _suivre(x_val: dict, origine: str, destination: str) -> list:
    """Chemin o -> d en suivant les arcs à 1 (ignore un éventuel cycle de coût nul)."""
    suivants: dict = {}
    for (u, v), val in x_val.items():
        if val > 0.5:
            suivants.setdefault(u, []).append(v)
    chemin, vus = [origine], {origine}
    while chemin[-1] != destination:
        options = [v for v in suivants.get(chemin[-1], []) if v not in vus]
        if not options:
            return []
        chemin.append(options[0])
        vus.add(options[0])
    return chemin


def plus_court_chemin_plne(graphe: Graphe, origine: str, destination: str,
                           relaxation: bool = False, time_limit: float = 60.0) -> dict:
    """Plus court chemin o -> d par Gurobi.

    Args:
        relaxation: True => x continu entre 0 et 1 (relaxation linéaire).

    Returns:
        {"statut", "temps_min", "chemin", "solution_entiere", "temps_calcul_s",
         "nb_variables", "nb_contraintes"}
    """
    import gurobipy as gp
    from gurobipy import GRB

    debut = time.perf_counter()
    arcs = {(u, v): t for u, voisins in graphe.items() for v, (t, _) in voisins.items()}
    noeuds = set(graphe) | {v for _, v in arcs}

    with gp.Env(params={"OutputFlag": 0}) as env, gp.Model("plus_court_chemin", env=env) as m:
        m.Params.TimeLimit = time_limit
        x = m.addVars(arcs.keys(), lb=0.0, ub=1.0,
                      vtype=GRB.CONTINUOUS if relaxation else GRB.BINARY, name="x")
        m.setObjective(gp.quicksum(t * x[a] for a, t in arcs.items()), GRB.MINIMIZE)

        sortants: dict = {n: [] for n in noeuds}
        entrants: dict = {n: [] for n in noeuds}
        for u, v in arcs:
            sortants[u].append(x[u, v])
            entrants[v].append(x[u, v])
        for n in noeuds:
            b = 1 if n == origine else -1 if n == destination else 0
            m.addConstr(gp.quicksum(sortants[n]) - gp.quicksum(entrants[n]) == b,
                        name=f"flot[{n}]")
        m.optimize()

        res = {"nb_variables": m.NumVars, "nb_contraintes": m.NumConstrs}
        if m.Status == GRB.OPTIMAL or (m.Status == GRB.TIME_LIMIT and m.SolCount > 0):
            x_val = {a: x[a].X for a in arcs}
            res.update({
                "statut": "optimal" if m.Status == GRB.OPTIMAL else "time_limit",
                "temps_min": float(m.ObjVal),
                "chemin": _suivre(x_val, origine, destination),
                "solution_entiere": all(min(v, 1 - v) < TOLERANCE for v in x_val.values()),
            })
        else:
            statut = "infeasible" if m.Status in (GRB.INFEASIBLE, GRB.INF_OR_UNBD) \
                else f"gurobi_{m.Status}"
            res.update({"statut": statut, "temps_min": None, "chemin": [],
                        "solution_entiere": None})
    res["temps_calcul_s"] = round(time.perf_counter() - debut, 4)
    return res


# --------------------------------------------------------------------------- #
# Comparaison avec Dijkstra (tableau pour le rapport et la page 8)
# --------------------------------------------------------------------------- #
COLONNES = ["origine", "destination", "temps_dijkstra_min", "temps_plne_min",
            "temps_relaxation_min", "relaxation_entiere", "identiques",
            "nb_arcs_sous_graphe", "calcul_dijkstra_s", "calcul_plne_s"]


def comparer_avec_dijkstra(graphe: Graphe, paires: list) -> pd.DataFrame:
    """Pour chaque paire : Dijkstra, PLNE binaire et relaxation linéaire sur le même sous-graphe."""
    lignes = []
    for o, d in paires:
        temps, _, pred = dijkstra(graphe, o)
        if d not in temps:
            continue  # pas de route : rien à comparer
        sg = sous_graphe_autour(graphe, reconstruire_chemin(pred, d))
        t0 = time.perf_counter()  # Dijkstra chronométré sur le MÊME sous-graphe que Gurobi
        dijkstra(sg, o)
        calcul_dijkstra = time.perf_counter() - t0
        entier = plus_court_chemin_plne(sg, o, d)
        relache = plus_court_chemin_plne(sg, o, d, relaxation=True)
        lignes.append({
            "origine": o, "destination": d,
            "temps_dijkstra_min": round(temps[d], 4),
            "temps_plne_min": entier["temps_min"],
            "temps_relaxation_min": relache["temps_min"],
            "relaxation_entiere": relache["solution_entiere"],
            "identiques": entier["temps_min"] is not None
            and abs(entier["temps_min"] - temps[d]) < 1e-6,
            "nb_arcs_sous_graphe": nombre_arcs(sg),
            "calcul_dijkstra_s": round(calcul_dijkstra, 4),
            "calcul_plne_s": entier["temps_calcul_s"],
        })
    return pd.DataFrame(lignes, columns=COLONNES)
