"""Tests des tournées M5 à plusieurs véhicules sur les données mock."""

from itertools import pairwise
from pathlib import Path

import pandas as pd
import pytest

from core.contracts import check_outputs
from modules.m5_tournees.mocks import construire_trajets_mock
from modules.m5_tournees.model import solve


MOCKS = Path(__file__).resolve().parents[1] / "data" / "mocks"


@pytest.fixture
def entrees_flotte():
    nodes = pd.read_csv(MOCKS / "nodes.csv")
    roads = pd.read_csv(MOCKS / "roads.csv")
    bases = pd.read_csv(MOCKS / "m3_bases.csv")
    affectation = pd.read_csv(MOCKS / "m3_affectation.csv")
    distances, _ = construire_trajets_mock(roads)

    demandes = nodes.loc[nodes["type"].eq("zone"), ["zone", "demande_vivres_t"]]
    livraisons = affectation.merge(demandes, on="zone", validate="one_to_one").rename(
        columns={"demande_vivres_t": "tonnes"},
    )
    flotte = pd.DataFrame(
        [
            ("V1", "S03", 21.0, 1.2),
            ("V2", "S03", 10.0, 1.1),
            ("V3", "S06", 20.0, 1.3),
            ("V4", "S05", 15.0, 0.9),
            ("V5", "S02", 20.0, 1.4),
            ("V6", "S03", 1.0, 1.0),
        ],
        columns=["vehicule", "base", "capacite_t", "kwh_par_km"],
    )
    data = {
        "nodes": nodes,
        "distances": distances,
        "flotte": flotte,
        "approvisionnement": livraisons,
    }
    return data, {"m3": {"bases": bases}}


def test_m5_flotte_livre_81_tonnes_en_72_8_km(entrees_flotte):
    data, upstream = entrees_flotte
    resultat = solve(data, upstream, {})

    assert resultat["status"] == "optimal"
    # Optimum vérifié par énumération des affectations et des ordres par base.
    assert resultat["objective"] == pytest.approx(72.8)
    assert resultat["kpis"]["charge_t"] == pytest.approx(81.0)
    check_outputs("m5", resultat["outputs"])

    livraisons = resultat["tables"]["livraisons"]
    cles = ["zone", "base", "tonnes"]
    assert sorted(livraisons[cles].itertuples(index=False, name=None)) == sorted(
        data["approvisionnement"][cles].itertuples(index=False, name=None)
    )
    zones = data["nodes"].loc[data["nodes"]["type"].eq("zone")].set_index("zone")
    assert livraisons["point"].eq(livraisons["zone"].map(zones["node"])).all()
    tournees = resultat["outputs"]["tournees"]
    conso = resultat["outputs"]["conso"].set_index(["vehicule", "base"])
    flotte = data["flotte"].set_index("vehicule")
    sites = data["nodes"].loc[data["nodes"]["type"].eq("site")].set_index("site")
    distances = data["distances"].set_index(["origine", "destination"])["distance_km"]

    vehicules_actifs = {"V1", "V2", "V3", "V4", "V5"}
    assert set(tournees["vehicule"]) == set(livraisons["vehicule"]) == vehicules_actifs
    assert set(conso.index) == {(vehicule, flotte.at[vehicule, "base"]) for vehicule in vehicules_actifs}
    assert conso.index.is_unique

    for vehicule, tournees_vehicule in tournees.groupby("vehicule"):
        base = flotte.at[vehicule, "base"]
        parcours = tournees_vehicule.sort_values("ordre")["point"].tolist()
        livraison_vehicule = livraisons.loc[livraisons["vehicule"].eq(vehicule)]
        depot = sites.at[base, "node"]

        assert parcours[0] == parcours[-1] == depot
        assert tournees_vehicule["base"].eq(base).all()
        assert livraison_vehicule["base"].eq(base).all()
        assert sorted(parcours[1:-1]) == sorted(livraison_vehicule["point"])
        assert livraison_vehicule["tonnes"].sum() <= flotte.at[vehicule, "capacite_t"]

        distance_km = sum(distances.at[leg] for leg in pairwise(parcours))
        assert conso.at[(vehicule, base), "distance_km"] == pytest.approx(distance_km)
        assert conso.at[(vehicule, base), "kwh"] == pytest.approx(
            distance_km * flotte.at[vehicule, "kwh_par_km"],
        )

    assert conso["distance_km"].sum() == pytest.approx(resultat["objective"])


def test_m5_flotte_conserve_les_allocations_de_deux_bases_pour_une_zone(entrees_flotte):
    data, upstream = entrees_flotte
    data["approvisionnement"] = pd.DataFrame(
        [("Z01", "S02", 5.5), ("Z01", "S03", 7.0)],
        columns=["zone", "base", "tonnes"],
    )

    resultat = solve(data, upstream, {})

    assert resultat["status"] == "optimal"
    assert resultat["objective"] == pytest.approx(45.8)
    assert resultat["kpis"]["charge_t"] == pytest.approx(12.5)
    livraisons = resultat["tables"]["livraisons"].set_index(["base", "zone"])
    assert livraisons.index.is_unique
    assert livraisons["tonnes"].to_dict() == {("S02", "Z01"): 5.5, ("S03", "Z01"): 7.0}
    assert livraisons["point"].eq("N01").all()


def test_m5_flotte_signale_des_allocations_indivisibles_impossibles(entrees_flotte):
    data, upstream = entrees_flotte
    flotte = data["flotte"]
    flotte.loc[flotte["vehicule"].eq("V1"), "capacite_t"] = 16.0
    flotte.loc[flotte["vehicule"].eq("V2"), "capacite_t"] = 14.0

    # S03 dispose de 31 t de capacité totale pour 29 t à livrer, mais ses
    # trois allocations sont indivisibles et aucune paire ne tient dans 16 t.
    with pytest.raises(RuntimeError, match="tournée réalisable"):
        solve(data, upstream, {})


@pytest.mark.parametrize("zone", [None, "", " ", 17])
def test_m5_flotte_refuse_un_identifiant_de_zone_invalide(entrees_flotte, zone):
    data, upstream = entrees_flotte
    for nom_table in ("nodes", "approvisionnement"):
        table = data[nom_table]
        table["zone"] = table["zone"].astype(object)
        table.loc[table["zone"].eq("Z01"), "zone"] = zone

    with pytest.raises(ValueError, match="chaque livraison doit identifier une zone"):
        solve(data, upstream, {})


def test_m5_flotte_refuse_un_joker_comme_noeud_de_depot(entrees_flotte):
    data, upstream = entrees_flotte
    nodes = data["nodes"]
    nodes.loc[nodes["site"].eq("S02"), "node"] = "*"

    with pytest.raises(ValueError, match="la base S02 doit correspondre à un seul nœud"):
        solve(data, upstream, {})
