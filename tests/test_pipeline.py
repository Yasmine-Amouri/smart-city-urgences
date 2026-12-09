"""Tests de l'orchestrateur core/pipeline.py."""

from itertools import pairwise
from pathlib import Path

import networkx as nx
import pandas as pd
import pytest

from core.contracts import check_outputs
from core.pipeline import ORDRE, charger_donnees, charger_solveurs, resume, run_pipeline
from modules.m5_tournees.mocks import charger_scenario_flotte_mock
from modules.m7_recharge.model import solve as resoudre_m7


MOCKS = Path(__file__).resolve().parents[1] / "data" / "mocks"


def _faux_module(nom, journal, sorties=None, erreur=None):
    """Un solve() factice qui note son passage et ce qu'il reçoit en amont."""
    def solve(data, upstream, params):
        journal.append((nom, set(upstream), params))
        if erreur:
            raise erreur
        return {"status": "optimal", "objective": 1.0, "tables": {}, "kpis": {},
                "outputs": sorties or {}}
    return solve


def test_ordre_et_upstream_sous_deux_formes():
    journal = []
    solveurs = {m: _faux_module(m, journal) for m in ORDRE}
    solveurs["m1"] = _faux_module("m1", journal, {"budgets": {"B_capteurs": 1.0}})
    del solveurs["m5"]  # pas de préparation M5 ici : on le laisse non implémenté

    res = run_pipeline(data={}, solveurs=solveurs)

    assert [nom for nom, _, _ in journal] == [m for m in ORDRE if m != "m5"]
    vu_par_m2 = next(cles for nom, cles, _ in journal if nom == "m2")
    assert {"m1", "budgets"} <= vu_par_m2  # rangé par module ET à plat
    assert res["m5"]["status"] == "non_implemente"


def test_un_module_qui_plante_n_arrete_pas_la_chaine():
    journal = []
    solveurs = {m: _faux_module(m, journal) for m in ORDRE if m != "m5"}
    solveurs["m2"] = _faux_module("m2", journal, erreur=ValueError("données absurdes"))

    res = run_pipeline(data={}, solveurs=solveurs)

    assert res["m2"]["status"] == "erreur"
    assert "données absurdes" in res["m2"]["erreur"]
    assert res["m7"]["status"] == "optimal"  # la suite a tourné
    assert list(resume(res)["module"]) == ORDRE


def test_params_d_un_scenario_completent_les_defauts():
    journal = []
    solveurs = {"m3": _faux_module("m3", journal)}

    run_pipeline(data={}, solveurs=solveurs, params={"m3": {"sites_interdits": ["S0001"]}})

    params_m3 = journal[0][2]
    assert params_m3["sites_interdits"] == ["S0001"]
    assert params_m3["T_max_min"] == 30.0  # défaut conservé


def test_s5_site_interdit_dans_m3_est_inonde_pour_m8():
    """Un scénario n'écrit que m3.sites_interdits ; M8 reçoit le même site comme inondé."""
    journal = []
    solveurs = {"m8": _faux_module("m8", journal), "m3": _faux_module("m3", journal)}
    run_pipeline(data={}, solveurs=solveurs, params={"m3": {"sites_interdits": ["S0051"]}})
    params = {nom: p for nom, _, p in journal}
    assert params["m8"]["sites_inondes"] == ["S0051"]
    assert params["m3"]["sites_interdits"] == ["S0051"]


def test_s5_choix_explicite_de_m8_respecte():
    journal = []
    solveurs = {"m8": _faux_module("m8", journal)}
    run_pipeline(data={}, solveurs=solveurs,
                 params={"m3": {"sites_interdits": ["S0051"]}, "m8": {"sites_inondes": []}})
    assert journal[0][2]["sites_inondes"] == []


def test_sans_site_interdit_m8_garde_ses_defauts():
    journal = []
    run_pipeline(data={}, solveurs={"m8": _faux_module("m8", journal)}, params=None)
    assert "sites_inondes" not in journal[0][2]


def test_deux_modules_ne_peuvent_pas_produire_la_meme_sortie():
    journal = []
    solveurs = {"m1": _faux_module("m1", journal, {"temps": pd.DataFrame()}),
                "m8": _faux_module("m8", journal, {"temps": pd.DataFrame()})}
    with pytest.raises(RuntimeError, match="uniques"):
        run_pipeline(data={}, solveurs=solveurs)


# --------------------------------------------------------------------------- #
# Vraie chaîne (Gurobi) sur le gouvernorat de Tunis
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def donnees_tunis():
    return charger_donnees("Tunis")


def _m8_provisoire(data, upstream, params):
    """Remplace M8 le temps qu'il soit codé : networkx sur le réseau complet."""
    g = nx.DiGraph()
    for r in data["roads"].itertuples(index=False):
        sens = [(r.origine, r.destination)] + (
            [(r.destination, r.origine)] if r.bidirectionnel else [])
        for a, b in sens:
            if not g.has_edge(a, b) or g[a][b]["weight"] > r.temps_min:
                g.add_edge(a, b, weight=float(r.temps_min), km=float(r.distance_km))
    noeuds = [n for n in data["nodes"]["node"] if n in g]
    lignes = []
    for o in noeuds:
        temps, chemins = nx.single_source_dijkstra(g, o, weight="weight")
        for d in noeuds:
            if d != o and d in temps:
                lignes.append((o, d, temps[d], nx.path_weight(g, chemins[d], "km")))
    temps = pd.DataFrame(lignes, columns=["origine", "destination", "temps_min", "distance_km"])
    sorties = {"temps": temps,
               "chemins": pd.DataFrame(columns=["origine", "destination", "chemin"]),
               "isolees": pd.DataFrame({"zone": pd.Series(dtype=str)})}
    return {"status": "optimal", "objective": None, "tables": {}, "kpis": {}, "outputs": sorties}


def test_vraie_chaine_tunis(donnees_tunis):
    res = run_pipeline(data=donnees_tunis)

    assert res["m1"]["status"] == "optimal"
    assert res["m2"]["status"] == "optimal"
    assert res["m3"]["status"] in {"optimal", "time_limit"}
    # Tant que M8 n'est pas codé, M5 explique ce qui lui manque.
    if res["m8"]["status"] == "non_implemente":
        assert res["m5"]["status"] == "erreur" and "M8" in res["m5"]["erreur"]


def test_m5_tourne_des_que_m8_fournit_les_distances(donnees_tunis):
    solveurs = {**charger_solveurs(), "m8": _m8_provisoire}

    res = run_pipeline(data=donnees_tunis, solveurs=solveurs)

    assert res["m5"]["status"] in {"optimal", "time_limit"}, res["m5"]["erreur"]
    tournee = res["m5"]["outputs"]["tournees"]
    assert tournee["point"].iloc[0] == tournee["point"].iloc[-1]  # retour à la base


def test_pipeline_flotte_transmet_les_lots_m3_et_recharge_les_camions():
    data, params = charger_scenario_flotte_mock(MOCKS)
    amont_m7 = {}

    def observer_m7(data_m7, upstream, params_m7):
        amont_m7.update(upstream)
        return resoudre_m7(data_m7, upstream, params_m7)

    solveurs = {**charger_solveurs(), "m7": observer_m7}
    res = run_pipeline(data=data, params=params, solveurs=solveurs)

    for module in ("m8", "m3", "m5", "m7"):
        assert res[module]["status"] == "optimal", res[module]["erreur"]

    m3_lots = res["m3"]["tables"]["approvisionnement_exact"]
    m5 = res["m5"]
    m5_lots = m5["tables"]["livraisons"]
    lot_par_couple = ["zone", "base"]
    pd.testing.assert_series_equal(
        m5_lots.set_index(lot_par_couple)["tonnes"].sort_index(),
        m3_lots.set_index(lot_par_couple)["tonnes"].sort_index(),
    )
    assert m5["kpis"]["charge_t"] == pytest.approx(81.0)
    bases_par_zone = m3_lots.groupby("zone")["base"].nunique()
    assert bases_par_zone.gt(1).any()

    outputs = m5["outputs"]
    assert set(outputs) == {"tournees", "conso"}
    check_outputs("m5", outputs)
    conso = outputs["conso"].set_index(["vehicule", "base"])
    tournees = outputs["tournees"].groupby(["vehicule", "base"])
    assert conso.index.is_unique
    assert 1 < len(conso) == len(tournees) <= len(data["flotte"])
    temps_m8 = res["m8"]["outputs"]["temps"]
    kilometres = temps_m8.set_index(["origine", "destination"])["distance_km"]
    flotte = data["flotte"].set_index("vehicule")
    sites = data["nodes"].loc[lambda nodes: nodes["type"].eq("site")]
    depots = sites.set_index("site")["node"]
    for (vehicule, base), tournee in tournees:
        parcours = tournee.sort_values("ordre")["point"].tolist()
        assert base == flotte.at[vehicule, "base"]
        assert parcours[0] == parcours[-1] == depots.at[base]
        charge = m5_lots.loc[m5_lots["vehicule"].eq(vehicule), "tonnes"].sum()
        assert charge <= flotte.at[vehicule, "capacite_t"] + 1e-6
        distance = sum(kilometres.at[paire] for paire in pairwise(parcours))
        assert conso.at[(vehicule, base), "distance_km"] == pytest.approx(distance)
        assert conso.at[(vehicule, base), "kwh"] == pytest.approx(
            distance * flotte.at[vehicule, "kwh_par_km"]
        )
    assert m5["objective"] == pytest.approx(conso["distance_km"].sum())
    pd.testing.assert_frame_equal(amont_m7["conso"], outputs["conso"])
    pd.testing.assert_frame_equal(amont_m7["m5"]["conso"], outputs["conso"])

    m7 = res["m7"]
    check_outputs("m7", m7["outputs"])
    vehicules = m7["tables"]["vehicules"]
    camions = vehicules.loc[vehicules["type"].eq("tournee_M5")]
    besoins = camions.set_index(["vehicule", "base"])["besoin_kwh"].sort_index()
    pd.testing.assert_series_equal(besoins, conso["kwh"].sort_index().rename("besoin_kwh"))
    recharge = m7["outputs"]["plan_recharge"].groupby("vehicule")["kwh"].sum()
    # Le plan est arrondi au millième de kWh pour chaque période.
    assert recharge.loc[camions["vehicule"]].tolist() == pytest.approx(
        camions["besoin_kwh"], abs=0.01,
    )
    assert camions["non_fourni_kwh"].eq(0).all()
    assert len(vehicules) > len(camions)  # M7 ajoute sa flotte de secours par défaut.

    for nom_table in ("approvisionnement", "approvisionnement_exact"):
        assert nom_table not in amont_m7
        assert nom_table not in amont_m7["m3"]
        assert nom_table not in data


def test_pipeline_transmet_la_flotte_de_secours_explicite_sans_modifier_les_donnees():
    data, _ = charger_scenario_flotte_mock(MOCKS)
    flotte_m5 = data["flotte"]
    flotte_secours = pd.read_csv(MOCKS / "m7_flotte.csv").iloc[:1]
    data["flotte_secours"] = flotte_secours
    flotte_vue_par_m7 = []

    def observer_m7(data_m7, _upstream, _params):
        flotte_vue_par_m7.append(data_m7["flotte"])
        return {"status": "optimal", "outputs": {}}

    res = run_pipeline(data=data, solveurs={"m7": observer_m7})

    assert res["m7"]["status"] == "optimal", res["m7"]["erreur"]
    pd.testing.assert_frame_equal(flotte_vue_par_m7[0], flotte_secours)
    assert data["flotte"] is flotte_m5
    assert data["flotte_secours"] is flotte_secours


@pytest.fixture
def flotte_monozone():
    data, params = charger_scenario_flotte_mock(MOCKS)
    data["nodes"] = data["nodes"].loc[lambda noeuds: noeuds["node"].isin(["N03", "N13"])].copy()
    data["flotte"] = data["flotte"].loc[lambda flotte: flotte["base"].eq("S05")].copy()
    params["m3"]["centre_node"] = "N03"
    return data, params


@pytest.mark.parametrize("tonnes", [1.2346, 0.0004])
def test_pipeline_flotte_conserve_la_quantite_non_arrondie(flotte_monozone, tonnes):
    data, params = flotte_monozone
    noeuds = data["nodes"]
    noeuds.loc[noeuds["type"].eq("zone"), "demande_vivres_t"] = tonnes
    data["flotte"]["capacite_t"] = tonnes

    res = run_pipeline(data=data, params=params)

    assert res["m3"]["status"] == "optimal", res["m3"]["erreur"]
    assert res["m5"]["status"] == "optimal", res["m5"]["erreur"]
    tables_m3 = res["m3"]["tables"]
    assert tables_m3["approvisionnement"]["tonnes"].tolist() == [round(tonnes, 3)]
    assert tables_m3["approvisionnement_exact"]["tonnes"].tolist() == pytest.approx([tonnes])
    assert res["m5"]["tables"]["livraisons"]["tonnes"].tolist() == pytest.approx([tonnes])
    assert res["m5"]["kpis"]["charge_t"] == pytest.approx(tonnes)
    assert len(res["m5"]["outputs"]["conso"]) == 1


def test_pipeline_flotte_livre_un_lot_au_seuil_d_affichage(flotte_monozone):
    data, params = flotte_monozone
    tonnes = 1e-6
    noeuds = data["nodes"]
    noeuds["capacite_base"] = noeuds["capacite_base"].astype(float)
    noeuds.loc[noeuds["type"].eq("site"), "capacite_base"] = tonnes
    params["m3"]["facteur_capacite"] = 1.0

    res = run_pipeline(data=data, params=params)

    assert res["m3"]["status"] == "optimal", res["m3"]["erreur"]
    tables_m3 = res["m3"]["tables"]
    assert tables_m3["approvisionnement"].empty
    assert tables_m3["approvisionnement_exact"]["tonnes"].tolist() == pytest.approx([tonnes])
    m5 = res["m5"]
    assert m5["status"] == "optimal", m5["erreur"]
    assert m5["tables"]["livraisons"]["tonnes"].tolist() == pytest.approx([tonnes])
    assert m5["outputs"]["tournees"]["point"].tolist() == ["N13", "N03", "N13"]
    assert m5["outputs"]["conso"]["distance_km"].tolist() == pytest.approx([5.0])


@pytest.mark.parametrize("colonne", ["demande_vivres_t", "capacite_base"])
def test_pipeline_flotte_refuse_un_ravitaillement_non_calcule(flotte_monozone, colonne):
    data, params = flotte_monozone
    data["nodes"] = data["nodes"].drop(columns=colonne)

    res = run_pipeline(data=data, params=params)

    assert res["m3"]["status"] == "optimal", res["m3"]["erreur"]
    assert "approvisionnement_exact" not in res["m3"]["tables"]
    assert res["m5"]["status"] == "erreur"
    assert "approvisionnement" in res["m5"]["erreur"]


def test_pipeline_flotte_accepte_une_demande_reellement_nulle(flotte_monozone):
    data, params = flotte_monozone
    data["nodes"]["demande_vivres_t"] = 0.0

    res = run_pipeline(data=data, params=params)

    assert res["m3"]["status"] == "optimal", res["m3"]["erreur"]
    lots = res["m3"]["tables"]["approvisionnement_exact"]
    assert list(lots.columns) == ["zone", "base", "tonnes"]
    assert lots.empty
    m5 = res["m5"]
    assert m5["status"] == "optimal", m5["erreur"]
    assert m5["kpis"]["charge_t"] == 0.0
    check_outputs("m5", m5["outputs"])
    assert m5["outputs"]["tournees"].empty
    assert m5["outputs"]["conso"].empty


def test_pipeline_flotte_signale_les_lots_m3_absents():
    data, params = charger_scenario_flotte_mock(MOCKS)
    journal = []
    temps = pd.DataFrame(columns=["origine", "destination", "temps_min", "distance_km"])
    bases = data["flotte"][["base"]].drop_duplicates()
    solveurs = {
        "m8": _faux_module("m8", journal, {"temps": temps}),
        "m3": _faux_module("m3", journal, {"bases": bases}),
        "m5": _faux_module("m5", journal),
        "m7": _faux_module("m7", journal),
    }

    res = run_pipeline(data=data, params=params, solveurs=solveurs)

    assert res["m5"]["status"] == "erreur"
    assert "approvisionnement" in res["m5"]["erreur"]
    assert [module for module, _, _ in journal] == ["m8", "m3", "m7"]
