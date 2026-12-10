"""Modèle M1 : allocation fractionnaire du budget de préparation."""

import gurobipy as gp
import pandas as pd
from gurobipy import GRB

from core.contracts import ModuleResult, check_outputs


def solve(data: dict, upstream: dict, params: dict) -> ModuleResult:
    """Résout M1 selon l'interface commune des modules.

    Args:
        data: tables communes, dont ``projets`` (DataFrame). Cette table doit
            contenir projet, categorie, zone, cout_dt et reduction_risque.
        upstream: sorties des modules amont. M1 étant le premier module, elles
            ne sont pas utilisées pour le moment.
        params: paramètres de l'instance : B_total, minimums_categorie,
            maximums_categorie, zones_risque_eleve et plancher_zone_dt.

    Returns:
        Un résultat ayant les champs prévus pour ModuleResult : status,
        objective, tables, kpis et outputs.
    """
    del upstream  # M1 n'a pas de module amont.

    projets = data["projets"].copy()
    colonnes_requises = {
        "projet", "categorie", "zone", "cout_dt", "reduction_risque"
    }
    manquantes = colonnes_requises - set(projets.columns)
    if manquantes:
        raise ValueError(f"Table projets : colonnes manquantes {sorted(manquantes)}")

    modele = gp.Model("m1_allocation_budget")
    x = {
        ligne.projet: modele.addVar(
            lb=0.0, ub=1.0, vtype=GRB.CONTINUOUS, name=f"x_{ligne.projet}"
        )
        for ligne in projets.itertuples()
    }

    modele.setObjective(
        gp.quicksum(
            ligne.reduction_risque * x[ligne.projet]
            for ligne in projets.itertuples()
        ),
        GRB.MAXIMIZE,
    )

    modele.addConstr(
        gp.quicksum(
            ligne.cout_dt * x[ligne.projet]
            for ligne in projets.itertuples()
        )
        <= params["B_total"],
        name="budget_total",
    )

    for categorie, groupe in projets.groupby("categorie"):
        montant = gp.quicksum(
            ligne.cout_dt * x[ligne.projet]
            for ligne in groupe.itertuples()
        )
        modele.addConstr(
            montant >= params["minimums_categorie"][categorie],
            name=f"minimum_{categorie}",
        )
        modele.addConstr(
            montant <= params["maximums_categorie"][categorie],
            name=f"maximum_{categorie}",
        )

    for zone in params["zones_risque_eleve"]:
        montant_zone = gp.quicksum(
            ligne.cout_dt * x[ligne.projet]
            for ligne in projets.loc[projets["zone"] == zone].itertuples()
        )
        modele.addConstr(
            montant_zone >= params["plancher_zone_dt"],
            name=f"plancher_{zone}",
        )

    # Force le simplexe dual pour que la méthode soit explicite et vérifiable.
    modele.Params.Method = 1
    modele.optimize()

    if modele.Status != GRB.OPTIMAL:
        raise RuntimeError(
            f"M1 n'a pas trouvé d'optimum (statut Gurobi : {modele.Status})."
        )

    allocation = projets[["projet", "categorie", "zone", "cout_dt"]].copy()
    allocation["fraction"] = allocation["projet"].map(
        lambda projet: x[projet].X
    )
    allocation["montant_dt"] = allocation["cout_dt"] * allocation["fraction"]
    allocation = allocation[
        ["projet", "categorie", "zone", "fraction", "montant_dt"]
    ]

    # additionner les allocations par catégorie
    budgets = {
        f"B_{categorie}": float(montant)
        for categorie, montant in allocation.groupby("categorie")[
            "montant_dt"
        ].sum().items()
        if categorie in {"capteurs", "bases", "energie", "recharge"}
    }
    outputs = {"budgets": budgets, "allocation": allocation}
    check_outputs("m1", outputs)

    montant_total = float(allocation["montant_dt"].sum())
    resultat: ModuleResult = {
        "status": "optimal",
        "objective": float(modele.ObjVal),
        "tables": {"allocation": allocation},
        "kpis": {
            "reduction_risque_totale": float(modele.ObjVal),
            "budget_utilise_dt": montant_total,
            "budget_restant_dt": float(params["B_total"] - montant_total),
        },
        "outputs": outputs,
    }
    return resultat
