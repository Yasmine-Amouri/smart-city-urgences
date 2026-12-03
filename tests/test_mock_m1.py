import json

import pandas as pd

from core.contracts import check_outputs


def test_mock_m1():
    with open("data/mocks/m1_budgets.json", encoding="utf-8") as f:
        budgets = json.load(f)
    allocation = pd.read_csv("data/mocks/m1_allocation.csv")

    check_outputs("m1", {"budgets": budgets, "allocation": allocation})

    totaux = allocation.groupby("categorie")["montant_dt"].sum()
    for cle, valeur in budgets.items():
        assert totaux[cle.removeprefix("B_")] == valeur
    assert allocation["fraction"].between(0, 1).all()