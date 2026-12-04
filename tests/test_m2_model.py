import json
from pathlib import Path
import pandas as pd
import pytest

from core.contracts import check_outputs
from modules.m2_capteurs.model import solve

ROOT = Path(__file__).resolve().parents[1]
MOCKS = ROOT / "data" / "mocks"


def test_m2_resout_et_respecte_les_contraintes():
    zones = pd.read_csv(MOCKS / "m2_zones.csv")
    sites = pd.read_csv(MOCKS / "m2_sites.csv")
    with open(MOCKS / "m2_params.json", encoding="utf-8") as f:
        parametres = json.load(f)

    # Simulation de la sortie de M1 (upstream)
    upstream_m1 = {
        "budgets": {
            "B_capteurs": 100000.0,
            "B_bases": 300000.0,
            "B_energie": 200000.0,
            "B_recharge": 150000.0,
        }
    }

    resultats = solve(
        data={"zones": zones, "sites": sites},
        upstream=upstream_m1,
        params=parametres,
    )

    assert resultats["status"] == "optimal"
    assert resultats["objective"] > 0
    assert "capteurs" in resultats["tables"]
    assert "couverture" in resultats["tables"]

    # Vérification stricte du contrat core/contracts.py
    check_outputs("m2", resultats["outputs"])

    capteurs = resultats["outputs"]["capteurs"]
    couverture = resultats["outputs"]["couverture"]

    # Vérification de la contrainte de budget
    cout_total = sites.loc[sites["site"].isin(capteurs["site"]), "cout_dt"].sum()
    assert cout_total <= upstream_m1["budgets"]["B_capteurs"] + 1e-6

    # Vérification des valeurs binaires de couverture et des heures de détection
    assert couverture["couverte"].isin([0, 1]).all()
    assert len(couverture) == len(zones)