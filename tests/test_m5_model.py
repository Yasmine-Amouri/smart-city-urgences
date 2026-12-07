"""Tests M5 — tournée de ravitaillement sur le réseau routier mock."""

from itertools import pairwise
from pathlib import Path

import pandas as pd
import pytest

from core.contracts import check_outputs
from modules.m5_tournees.mocks import construire_trajets_mock
from modules.m5_tournees.model import solve


MOCKS = Path(__file__).resolve().parents[1] / "data" / "mocks"


@pytest.fixture
def entrees():
    nodes = pd.read_csv(MOCKS / "nodes.csv")
    roads = pd.read_csv(MOCKS / "roads.csv")
    bases = pd.read_csv(MOCKS / "m3_bases.csv")

    distances, _ = construire_trajets_mock(roads)
    params = {
        "base": "S02",
        "points": ["N01", "N05", "N08"],
        "vehicule": "V1",
        "capacite_t": 35.0,
        "kwh_par_km": 1.2,
    }
    return {"nodes": nodes, "distances": distances}, {"m3": {"bases": bases}}, params


def test_m5_mock_suit_les_troncons_ouverts_les_plus_rapides():
    roads = pd.DataFrame(
        [
            ("N01", "N02", 5.0, 1.0, 0, 0),
            ("N02", "N03", 7.0, 1.0, 0, 1),
            ("N01", "N03", 4.0, 5.0, 0, 0),
            ("N01", "N03", 1.0, 1.0, 1, 0),
        ],
        columns=["origine", "destination", "distance_km", "temps_min", "inondee", "bidirectionnel"],
    )

    distances, chemins = construire_trajets_mock(roads)
    kilometres = distances.set_index(["origine", "destination"])["distance_km"]

    assert chemins["N01", "N03"] == ["N01", "N02", "N03"]
    assert kilometres.at["N01", "N03"] == pytest.approx(12.0)
    assert chemins["N03", "N02"] == ["N03", "N02"]
    assert ("N03", "N01") not in chemins
    assert set(kilometres.index) == chemins.keys()


def test_m5_resout_la_tournee_mock_de_58_5_km(entrees):
    data, upstream, params = entrees
    resultat = solve(data, upstream, params)

    assert resultat["status"] == "optimal"
    assert resultat["objective"] == pytest.approx(58.5)
    check_outputs("m5", resultat["outputs"])

    tournees = resultat["outputs"]["tournees"].sort_values("ordre")
    parcours = tournees["point"].tolist()
    assert tournees["ordre"].tolist() == [1, 2, 3, 4, 5]
    assert tournees["base"].eq("S02").all()
    assert tournees["vehicule"].eq("V1").all()
    assert parcours[0] == parcours[-1] == "N10"
    assert sorted(parcours[1:-1]) == sorted(params["points"])

    charges = data["nodes"].set_index("node")["demande_vivres_t"]
    charge_t = charges.loc[parcours[1:-1]].sum()
    assert resultat["kpis"]["charge_t"] == pytest.approx(charge_t)
    assert charge_t == pytest.approx(29.0)
    assert charge_t <= params["capacite_t"]

    distances = data["distances"].set_index(["origine", "destination"])["distance_km"]
    distance_km = sum(distances.at[leg] for leg in pairwise(parcours))
    assert distance_km == pytest.approx(resultat["objective"])

    conso = resultat["outputs"]["conso"].set_index(["vehicule", "base"])
    assert conso.index.tolist() == [("V1", "S02")]
    assert conso.at[("V1", "S02"), "distance_km"] == pytest.approx(distance_km)
    assert conso.at[("V1", "S02"), "kwh"] == pytest.approx(distance_km * params["kwh_par_km"])


def test_m5_refuse_une_charge_superieure_a_la_capacite(entrees):
    data, upstream, params = entrees
    with pytest.raises(ValueError, match="capacité"):
        solve(data, upstream, {**params, "capacite_t": 28.0})


def test_m5_conserve_des_distances_differentes_a_l_aller_et_au_retour(entrees):
    data, upstream, params = entrees
    distances = data["distances"]
    retour = distances["origine"].eq("N01") & distances["destination"].eq("N10")
    distances.loc[retour, "distance_km"] = 23.0

    resultat = solve(data, upstream, {**params, "points": ["N01"]})

    assert resultat["objective"] == pytest.approx(19.7 + 23.0)


def test_m5_signale_une_livraison_sans_route_de_retour(entrees):
    data, upstream, params = entrees
    data["distances"] = data["distances"].loc[lambda table: table["origine"] != "N08"]
    with pytest.raises(RuntimeError, match="tournée réalisable"):
        solve(data, upstream, params)
