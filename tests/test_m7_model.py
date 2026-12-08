"""Tests M7 — bornes de recharge (PLM, charge fixe) sur la ville fictive."""

import json
from pathlib import Path

import pandas as pd
import pytest

from core.contracts import check_outputs
from modules.m7_recharge.model import solve

MOCKS = Path(__file__).resolve().parents[1] / "data" / "mocks"


@pytest.fixture
def entrees():
    nodes = pd.read_csv(MOCKS / "nodes.csv")
    upstream = {
        "m1": {"budgets": json.loads((MOCKS / "m1_budgets.json").read_text(encoding="utf-8"))},
        "m3": {"bases": pd.read_csv(MOCKS / "m3_bases.csv")},
        "m5": {"conso": pd.read_csv(MOCKS / "m5_conso.csv")},
        "m6": {"puissance_dispo": pd.read_csv(MOCKS / "m6_puissance_dispo.csv")},
        "m8": {"temps": pd.read_csv(MOCKS / "m8_temps.csv"),
               "isolees": pd.read_csv(MOCKS / "m8_isolees.csv")},
    }
    params = json.loads((MOCKS / "m7_params.json").read_text(encoding="utf-8"))
    return {"nodes": nodes}, upstream, params


def test_m7_resout_et_respecte_le_contrat(entrees):
    data, upstream, params = entrees
    res = solve(data, upstream, params)

    assert res["status"] == "optimal"
    check_outputs("m7", res["outputs"])
    k = res["kpis"]
    assert k["nb_stations"] >= 1
    assert k["energie_non_fournie_kwh"] == pytest.approx(0.0, abs=1e-6)
    assert k["vehicules_sans_station"] == 0
    # 4 bases M3 × (2 ambulances + 1 véhicule d'équipe) + le camion V1 de M5
    assert k["nb_vehicules"] == 13


def test_m7_charge_fixe_et_budget(entrees):
    data, upstream, params = entrees
    res = solve(data, upstream, params)
    sites = res["tables"]["sites"]

    # n(s) <= N_max · y(s) et n(s) >= y(s)
    assert (sites["nb_bornes"] <= params["nb_max_bornes"] * sites["ouverte"]).all()
    assert (sites["nb_bornes"] >= sites["ouverte"]).all()
    cout = (sites["cout_fixe_dt"] * sites["ouverte"] + sites["cout_bornes_dt"]).sum()
    assert cout <= upstream["m1"]["budgets"]["B_recharge"] + 1e-6
    assert res["kpis"]["cout_installation_dt"] == pytest.approx(cout)


def test_m7_puissance_bornes_et_poste_par_periode(entrees):
    data, upstream, params = entrees
    res = solve(data, upstream, params)
    charge = res["tables"]["charge_par_periode"]
    nb_bornes = res["tables"]["sites"].set_index("site")["nb_bornes"]

    assert (charge["kwh"] <= charge["capacite_bornes_kwh"] + 1e-6).all()
    assert (charge["kwh"] <= charge["dispo_poste_kwh"] + 1e-6).all()
    assert (charge["vehicules_en_charge"] <= charge["site"].map(nb_bornes)).all()


def test_m7_plan_couvre_la_consommation_de_m5(entrees):
    data, upstream, params = entrees
    res = solve(data, upstream, params)
    plan = res["outputs"]["plan_recharge"]
    vehicules = res["tables"]["vehicules"].set_index("vehicule")

    fourni = plan.groupby("vehicule")["kwh"].sum()
    assert fourni["V1"] == pytest.approx(upstream["m5"]["conso"]["kwh"].iloc[0], abs=1e-3)
    # Un véhicule ne recharge qu'à sa station, dans sa fenêtre de temps.
    for r in plan.itertuples(index=False):
        assert r.site == vehicules.at[r.vehicule, "station"]
        debut, fin = vehicules.at[r.vehicule, "fenetre"].replace("P", "").split("–")
        assert int(debut) <= r.periode <= int(fin)


def test_m7_n_ouvre_pas_de_station_en_zone_inondable_ou_interdite(entrees):
    data, upstream, params = entrees
    res = solve(data, upstream, {**params, "sites_interdits": ["S05"]})
    ouvertes = set(res["outputs"]["stations"]["site"])

    assert "S02" not in ouvertes  # zone Z02 de risque 10
    assert "S05" not in ouvertes
    exclus = res["tables"]["sites"].set_index("site")["exclu"]
    assert "inondable" in exclus["S02"] and "interdit" in exclus["S05"]


def test_m7_budget_insuffisant_reste_realisable_et_signale(entrees):
    data, upstream, params = entrees
    upstream["m1"]["budgets"] = {**upstream["m1"]["budgets"], "B_recharge": 40000.0}
    res = solve(data, upstream, params)

    assert res["status"] == "optimal"
    assert res["kpis"]["cout_installation_dt"] <= 40000.0 + 1e-6
    assert res["kpis"]["energie_non_fournie_kwh"] > 0


def test_m7_panne_de_puissance_s2_reduit_l_energie_disponible(entrees):
    data, upstream, params = entrees
    del upstream["m6"]  # sans M6 : capacité des sites × facteur_puissance
    normal = solve(data, upstream, params)
    panne = solve(data, upstream, {**params, "facteur_puissance": 0.2})

    assert normal["kpis"]["source_puissance"].startswith("capacité")
    dispo = panne["tables"]["charge_par_periode"]
    assert (dispo["kwh"] <= dispo["dispo_poste_kwh"] + 1e-6).all()
    assert panne["objective"] >= normal["objective"] - 1e-6


def test_m7_relaxation_est_une_borne_inferieure(entrees):
    data, upstream, params = entrees
    k = solve(data, upstream, params)["kpis"]

    assert k["objectif_relaxation"] <= k["objectif_plm"] + 1e-6
    assert k["ecart_relaxation_pct"] >= 0
    if k["objectif_arrondi"] is not None:
        assert k["objectif_arrondi"] >= k["objectif_plm"] - 1e-6


def test_m7_sans_m8_utilise_les_distances_a_vol_d_oiseau(entrees):
    data, upstream, params = entrees
    del upstream["m8"]
    res = solve(data, upstream, params)

    assert res["status"] == "optimal"
    assert "vol d'oiseau" in res["kpis"]["source_temps"]


def test_m7_sans_vehicule_explique_ce_qui_manque(entrees):
    data, _, params = entrees
    with pytest.raises(ValueError, match="aucun véhicule"):
        solve(data, {}, params)


def test_m7_profil_de_mauvaise_longueur(entrees):
    data, upstream, params = entrees
    with pytest.raises(ValueError, match="profil_prix"):
        solve(data, upstream, {**params, "profil_prix": [1.0, 2.0]})


def test_m7_interdire_une_station_ne_baisse_jamais_le_cout(entrees):
    """Retirer un site ne peut qu'augmenter l'optimum (garde-fou contre une liste de
    stations candidates tronquée qui cacherait un site moins cher)."""
    data, upstream, params = entrees
    s0 = solve(data, upstream, params)
    for site in s0["outputs"]["stations"]["site"]:
        s5 = solve(data, upstream, {**params, "sites_interdits": [site]})
        assert s5["objective"] >= s0["objective"] - 1e-6


def test_m7_respecte_le_nombre_de_stations_candidates(entrees):
    data, upstream, params = entrees
    res = solve(data, upstream, {**params, "nb_stations_par_vehicule": 1})

    assert res["kpis"]["stations_candidates_par_vehicule"] == 1
    assert res["tables"]["vehicules"]["stations_candidates"].str.count(",").eq(0).all()
