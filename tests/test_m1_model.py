from pathlib import Path

import pytest

from core.contracts import check_outputs
from modules.m1_budget.model import solve


ROOT = Path(__file__).resolve().parents[1]
MOCKS = ROOT / "data" / "mocks"


def test_m1_resout_et_respecte_les_contraintes():
    import json

    import pandas as pd

    projets = pd.read_csv(MOCKS / "m1_projets.csv")
    with open(MOCKS / "m1_budget.json", encoding="utf-8") as f:
        parametres = json.load(f)

    resultats = solve(
        data={"projets": projets},
        upstream={},
        params=parametres,
    )

    assert resultats["status"] == "optimal"
    assert resultats["objective"] > 0
    assert "allocation" in resultats["tables"]
    assert "reduction_risque_totale" in resultats["kpis"]

    # Les deux sorties respectent le format défini dans contracts.py.
    check_outputs("m1", resultats["outputs"])

    allocation = resultats["outputs"]["allocation"]

    # Chaque projet est financé entre 0 % et 100 %.
    assert allocation["fraction"].between(0, 1).all()

    # Le coût total ne dépasse pas le budget total.
    assert allocation["montant_dt"].sum() <= parametres["B_total"] + 1e-6

    # Chaque catégorie respecte ses bornes.
    montants_categories = allocation.groupby("categorie")["montant_dt"].sum()

    for categorie, minimum in parametres["minimums_categorie"].items():
        assert montants_categories[categorie] >= minimum - 1e-6

    for categorie, maximum in parametres["maximums_categorie"].items():
        assert montants_categories[categorie] <= maximum + 1e-6

    # Chaque zone à risque élevé reçoit son montant plancher.
    for zone in parametres["zones_risque_eleve"]:
        montant_zone = allocation.loc[
            allocation["zone"] == zone, "montant_dt"
        ].sum()
        assert montant_zone >= parametres["plancher_zone_dt"] - 1e-6

    # Les budgets transmis aux autres modules correspondent à l'allocation.
    for categorie in ("capteurs", "bases", "energie", "recharge"):
        montant = montants_categories[categorie]
        assert resultats["outputs"]["budgets"][f"B_{categorie}"] == pytest.approx(
            montant
        )


def test_m1_reste_faisable_avec_un_budget_reduit():
    import json

    import pandas as pd

    projets = pd.read_csv(MOCKS / "m1_projets.csv")
    with open(MOCKS / "m1_budget.json", encoding="utf-8") as f:
        parametres = json.load(f)
    parametres["B_total"] = 800_000

    resultats = solve(
        data={"projets": projets},
        upstream={},
        params=parametres,
    )

    assert resultats["status"] == "optimal"
    allocation = resultats["outputs"]["allocation"]
    assert allocation["montant_dt"].sum() <= 800_000 + 1e-6

    montants_categories = allocation.groupby("categorie")["montant_dt"].sum()
    for categorie, minimum in parametres["minimums_categorie"].items():
        assert montants_categories[categorie] >= minimum - 1e-6
    for categorie, maximum in parametres["maximums_categorie"].items():
        assert montants_categories[categorie] <= maximum + 1e-6

    for zone in parametres["zones_risque_eleve"]:
        montant_zone = allocation.loc[
            allocation["zone"] == zone, "montant_dt"
        ].sum()
        assert montant_zone >= parametres["plancher_zone_dt"] - 1e-6
