"""M5 : tournées de ravitaillement au départ des bases ouvertes."""

import math

import gurobipy as gp
import pandas as pd
from gurobipy import GRB

from core.contracts import check_outputs
from core.loader import validate_columns

from .entrees import bases_ouvertes, distances_utiles, noeud_depot, nombre_non_negatif
from .flotte import solve_flotte


def solve(data: dict, upstream: dict, params: dict) -> dict:
    """Résout une tournée à un véhicule ou un plan de tournées pour une flotte.

    ``data["nodes"]`` vient du jeu partagé. ``data["distances"]`` contient les
    paires orientées de nœuds (origine, destination, distance_km), calculées
    en amont. Une paire absente représente un trajet indisponible.
    Les bases ouvertes de M3 sont dans ``upstream["m3"]["bases"]`` ou
    ``upstream["bases"]``.

    Avec ``data["flotte"]`` (vehicule, base, capacite_t, kwh_par_km),
    fournir ``data["approvisionnement"]`` (zone, base, tonnes).
    Sinon, le mode à un véhicule prend base, points, vehicule, capacite_t
    et kwh_par_km dans params. Les deux modes acceptent limite_temps_s
    (60 par défaut). La base apparaît au début et à la fin de chaque tournée.
    """
    if "flotte" in data:
        return solve_flotte(data, upstream, params)

    base = params["base"]
    vehicule = params["vehicule"]
    points = params["points"]
    if not isinstance(base, str) or not base:
        raise ValueError("M5 : le site de la base doit être renseigné.")
    if not isinstance(vehicule, str) or not vehicule:
        raise ValueError("M5 : l'identifiant du véhicule doit être renseigné.")
    if (
        not isinstance(points, (list, tuple))
        or not points
        or not all(isinstance(point, str) and point for point in points)
        or len(set(points)) != len(points)
    ):
        raise ValueError("M5 : fournissez une liste non vide de nœuds de livraison distincts.")

    if base not in bases_ouvertes(upstream):
        raise ValueError(f"M5 : la base {base} n'est pas ouverte.")

    nodes = data["nodes"]
    validate_columns(nodes, ["node", "type", "site", "demande_vivres_t"], "nodes")
    depot = noeud_depot(nodes, base)
    livraisons = nodes.loc[nodes["type"].eq("zone") & nodes["node"].isin(points)]
    if depot in points or len(livraisons) != len(points) or livraisons["node"].duplicated().any():
        raise ValueError("M5 : chaque point doit identifier une seule zone de livraison hors dépôt.")

    capacite = nombre_non_negatif(params["capacite_t"], "la capacité (t)")
    taux_energie = nombre_non_negatif(params["kwh_par_km"], "la consommation (kWh/km)")
    limite_temps = nombre_non_negatif(params.get("limite_temps_s", 60), "la limite de temps (s)")
    charge = math.fsum(
        nombre_non_negatif(demande, f"la demande de {noeud} (t)")
        for noeud, demande in zip(livraisons["node"], livraisons["demande_vivres_t"])
    )
    # Une seule tournée emporte toute la demande au départ du dépôt.
    if charge > capacite and not math.isclose(charge, capacite, rel_tol=0, abs_tol=1e-9):
        raise ValueError(f"M5 : la demande totale ({charge:g} t) dépasse la capacité ({capacite:g} t).")

    noeuds = [depot, *points]
    distances = distances_utiles(data["distances"], noeuds)

    with gp.Model("m5_tournee_ravitaillement") as modele:
        modele.Params.TimeLimit = limite_temps
        trajets = modele.addVars(list(distances), vtype=GRB.BINARY, name="trajet")
        rang = modele.addVars(points, lb=1, ub=len(points), vtype=GRB.INTEGER, name="rang")
        modele.setObjective(trajets.prod(distances), GRB.MINIMIZE)

        for noeud in noeuds:
            modele.addConstr(trajets.sum(noeud, "*") == 1, name=f"depart_{noeud}")
            modele.addConstr(trajets.sum("*", noeud) == 1, name=f"arrivee_{noeud}")

        # MTZ impose un rang croissant entre deux livraisons consécutives.
        for origine, destination in distances:
            if origine in rang and destination in rang:
                modele.addConstr(
                    rang[origine] - rang[destination]
                    + len(points) * trajets[origine, destination] <= len(points) - 1,
                    name=f"mtz_{origine}_{destination}",
                )

        modele.optimize()
        if modele.SolCount == 0:
            raise RuntimeError(f"M5 : aucune tournée réalisable trouvée (statut Gurobi : {modele.Status}).")
        statuts = {GRB.OPTIMAL: "optimal", GRB.TIME_LIMIT: "time_limit"}
        if modele.Status not in statuts:
            raise RuntimeError(f"M5 : arrêt inattendu du solveur (statut Gurobi : {modele.Status}).")

        statut = statuts[modele.Status]
        successeurs = {
            origine: destination
            for (origine, destination), trajet in trajets.items()
            if trajet.X > 0.5
        }
        distance = float(modele.ObjVal)
        gap = float(modele.MIPGap)
        temps_calcul = float(modele.Runtime)

    parcours = [depot]
    for _ in noeuds:
        parcours.append(successeurs[parcours[-1]])
    if parcours[-1] != depot or set(parcours[1:-1]) != set(points):
        raise RuntimeError("M5 : le parcours calculé ne dessert pas toutes les livraisons.")

    energie = distance * taux_energie
    outputs = {
        "tournees": pd.DataFrame({
            "vehicule": vehicule,
            "base": base,
            "ordre": range(1, len(parcours) + 1),
            "point": parcours,
        }),
        "conso": pd.DataFrame([{
            "vehicule": vehicule, "base": base, "distance_km": distance, "kwh": energie,
        }]),
    }
    check_outputs("m5", outputs)
    return {
        "status": statut,
        "objective": distance,
        "tables": outputs,
        "kpis": {
            "charge_t": charge,
            "distance_km": distance,
            "kwh": energie,
            "gap": gap,
            "temps_calcul_s": temps_calcul,
        },
        "outputs": outputs,
    }
