"""Modèle PLNE M5 à plusieurs véhicules rattachés à des bases ouvertes."""

import math
from collections import defaultdict
from dataclasses import dataclass
from itertools import pairwise, permutations

import gurobipy as gp
import pandas as pd
from gurobipy import GRB

from core.contracts import check_outputs
from core.loader import validate_columns

from .entrees import bases_ouvertes, distances_utiles, noeud_depot, nombre_non_negatif


@dataclass(frozen=True)
class _Camion:
    base: str
    capacite_t: float
    kwh_par_km: float


def _lire_flotte(table: pd.DataFrame, bases: set[str]) -> dict[str, _Camion]:
    validate_columns(table, ["vehicule", "base", "capacite_t", "kwh_par_km"], "flotte")
    flotte = {}
    for ligne in table.itertuples(index=False):
        vehicule = ligne.vehicule
        if not isinstance(vehicule, str) or not vehicule.strip() or vehicule == "*" or vehicule in flotte:
            raise ValueError("M5 : les identifiants des véhicules doivent être renseignés et distincts.")
        if ligne.base not in bases:
            raise ValueError(f"M5 : le véhicule {vehicule} dépend d'une base fermée ou inconnue.")
        flotte[vehicule] = _Camion(
            base=ligne.base,
            capacite_t=nombre_non_negatif(ligne.capacite_t, f"la capacité de {vehicule} (t)"),
            kwh_par_km=nombre_non_negatif(ligne.kwh_par_km, f"la consommation de {vehicule} (kWh/km)"),
        )
    return flotte


def _lire_livraisons(
    table: pd.DataFrame, nodes: pd.DataFrame, bases: set[str]
) -> dict[str, dict[str, tuple[str, float]]]:
    validate_columns(table, ["zone", "base", "tonnes"], "approvisionnement")
    if table.duplicated(["zone", "base"]).any():
        raise ValueError("M5 : fournissez une quantité par couple zone–base.")

    noeuds_zones = nodes.loc[nodes["type"].eq("zone")].set_index("zone")["node"]
    livraisons = defaultdict(dict)
    for ligne in table.itertuples(index=False):
        if ligne.base not in bases:
            raise ValueError(f"M5 : la base {ligne.base} n'est pas ouverte.")
        if not isinstance(ligne.zone, str) or not ligne.zone.strip():
            raise ValueError("M5 : chaque livraison doit identifier une zone.")
        point = noeuds_zones.get(ligne.zone)
        if not isinstance(point, str) or not point.strip() or point == "*":
            raise ValueError(f"M5 : la zone {ligne.zone} doit correspondre à un seul nœud de livraison.")
        tonnes = nombre_non_negatif(ligne.tonnes, f"la quantité {ligne.base} → {ligne.zone} (t)")
        if tonnes == 0:
            continue
        if point in livraisons[ligne.base]:
            raise ValueError(f"M5 : plusieurs zones de la base {ligne.base} utilisent le nœud {point}.")
        livraisons[ligne.base][point] = (ligne.zone, tonnes)
    return livraisons


def _parcours_trouves(trajets, flotte: dict[str, _Camion], depots: dict[str, str]) -> dict[str, list[str]]:
    successeurs = defaultdict(dict)
    for (vehicule, origine, destination), trajet in trajets.items():
        if trajet.X > 0.5:
            successeurs[vehicule][origine] = destination

    parcours = {}
    for vehicule, suivants in successeurs.items():
        depot = depots[flotte[vehicule].base]
        itineraire = [depot]
        for _ in suivants:
            suivant = suivants.get(itineraire[-1])
            if suivant is None:
                raise RuntimeError(f"M5 : tournée incomplète pour {vehicule}.")
            itineraire.append(suivant)
        if itineraire[-1] != depot or len(set(itineraire[:-1])) != len(suivants):
            raise RuntimeError(f"M5 : la tournée de {vehicule} contient un sous-tour ou un retour invalide.")
        parcours[vehicule] = itineraire
    return parcours


def _resultat(
    statut: str,
    gap: float,
    temps_calcul: float,
    flotte: dict[str, _Camion],
    parcours: dict[str, list[str]],
    livraisons: dict[str, dict[str, tuple[str, float]]],
    distances: dict[tuple[str, str], float],
) -> dict:
    lignes_tournees = []
    lignes_conso = []
    lignes_livraisons = []
    for vehicule, itineraire in parcours.items():
        camion = flotte[vehicule]
        distance = math.fsum(distances[paire] for paire in pairwise(itineraire))
        lignes_conso.append((vehicule, camion.base, distance, distance * camion.kwh_par_km))
        lignes_tournees.extend(
            (vehicule, camion.base, ordre, point)
            for ordre, point in enumerate(itineraire, start=1)
        )
        for point in itineraire[1:-1]:
            zone, tonnes = livraisons[camion.base][point]
            lignes_livraisons.append((vehicule, camion.base, zone, point, tonnes))

    outputs = {
        "tournees": pd.DataFrame(lignes_tournees, columns=["vehicule", "base", "ordre", "point"]),
        "conso": pd.DataFrame(lignes_conso, columns=["vehicule", "base", "distance_km", "kwh"]),
    }
    details = pd.DataFrame(
        lignes_livraisons, columns=["vehicule", "base", "zone", "point", "tonnes"]
    )
    check_outputs("m5", outputs)
    distance = float(outputs["conso"]["distance_km"].sum())
    return {
        "status": statut,
        "objective": distance,
        "tables": {**outputs, "livraisons": details},
        "kpis": {
            "charge_t": float(details["tonnes"].sum()),
            "distance_km": distance,
            "kwh": float(outputs["conso"]["kwh"].sum()),
            "gap": gap,
            "temps_calcul_s": temps_calcul,
        },
        "outputs": outputs,
    }


def solve_flotte(data: dict, upstream: dict, params: dict) -> dict:
    """Affecte chaque lot zone–base à un camion de la base et minimise les km."""
    bases = bases_ouvertes(upstream)
    nodes = data["nodes"]
    validate_columns(nodes, ["node", "type", "site", "zone"], "nodes")
    flotte = _lire_flotte(data["flotte"], bases)
    livraisons = _lire_livraisons(data["approvisionnement"], nodes, bases)
    limite_temps = nombre_non_negatif(params.get("limite_temps_s", 60), "la limite de temps (s)")
    if not livraisons:
        return _resultat("optimal", 0.0, 0.0, flotte, {}, livraisons, {})

    vehicules_par_base = defaultdict(list)
    for vehicule, camion in flotte.items():
        vehicules_par_base[camion.base].append(vehicule)
    for base in livraisons:
        if not vehicules_par_base[base]:
            raise RuntimeError(f"M5 : aucune tournée réalisable, la base {base} n'a aucun véhicule.")

    depots = {base: noeud_depot(nodes, base) for base in livraisons}
    noeuds_depots = set(depots.values())
    points = {point for lots in livraisons.values() for point in lots}
    if noeuds_depots & points:
        raise ValueError("M5 : un point de livraison correspond à un dépôt.")
    distances = distances_utiles(data["distances"], noeuds_depots | points)

    couts = {
        (vehicule, origine, destination): distances[origine, destination]
        for base, lots in livraisons.items()
        for vehicule in vehicules_par_base[base]
        for origine, destination in permutations([depots[base], *lots], 2)
        if (origine, destination) in distances
    }

    with gp.Model("m5_tournees_flotte") as modele:
        modele.Params.TimeLimit = limite_temps
        trajets = modele.addVars(list(couts), vtype=GRB.BINARY, name="trajet")
        modele.setObjective(trajets.prod(couts), GRB.MINIMIZE)

        for base, lots in livraisons.items():
            depot = depots[base]
            vehicules = vehicules_par_base[base]
            for point in lots:
                modele.addConstr(
                    gp.quicksum(trajets.sum(vehicule, "*", point) for vehicule in vehicules) == 1,
                    name=f"livraison_{base}_{point}",
                )
            for vehicule in vehicules:
                depart = trajets.sum(vehicule, depot, "*")
                modele.addConstr(depart <= 1, name=f"depart_{vehicule}")
                modele.addConstr(depart == trajets.sum(vehicule, "*", depot), name=f"retour_{vehicule}")

                for point in lots:
                    modele.addConstr(
                        trajets.sum(vehicule, "*", point) == trajets.sum(vehicule, point, "*"),
                        name=f"flux_{vehicule}_{point}",
                    )
                charge = gp.quicksum(
                    tonnes * trajets.sum(vehicule, "*", point)
                    for point, (_, tonnes) in lots.items()
                )
                modele.addConstr(charge <= flotte[vehicule].capacite_t, name=f"capacite_{vehicule}")

                # Le rang augmente sur chaque arc actif entre deux points de livraison.
                nombre = len(lots)
                rang = modele.addVars(
                    list(lots), lb=1, ub=nombre, vtype=GRB.INTEGER, name=f"rang_{vehicule}"
                )
                for origine, destination in permutations(lots, 2):
                    arc = (vehicule, origine, destination)
                    if arc in trajets:
                        modele.addConstr(
                            rang[origine] - rang[destination] + nombre * trajets[arc] <= nombre - 1,
                            name=f"mtz_{vehicule}_{origine}_{destination}",
                        )

        modele.optimize()
        if modele.SolCount == 0:
            raise RuntimeError(f"M5 : aucune tournée réalisable trouvée (statut Gurobi : {modele.Status}).")
        statuts = {GRB.OPTIMAL: "optimal", GRB.TIME_LIMIT: "time_limit"}
        if modele.Status not in statuts:
            raise RuntimeError(f"M5 : arrêt inattendu du solveur (statut Gurobi : {modele.Status}).")
        parcours = _parcours_trouves(trajets, flotte, depots)
        return _resultat(
            statuts[modele.Status], float(modele.MIPGap), float(modele.Runtime),
            flotte, parcours, livraisons, distances,
        )
