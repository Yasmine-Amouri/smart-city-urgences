"""Tests de l'orchestrateur core/pipeline.py."""

import networkx as nx
import pandas as pd
import pytest

from core.pipeline import ORDRE, charger_donnees, resume, run_pipeline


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
    from core.pipeline import charger_solveurs
    solveurs = {**charger_solveurs(), "m8": _m8_provisoire}

    res = run_pipeline(data=donnees_tunis, solveurs=solveurs)

    assert res["m5"]["status"] in {"optimal", "time_limit"}, res["m5"]["erreur"]
    tournee = res["m5"]["outputs"]["tournees"]
    assert tournee["point"].iloc[0] == tournee["point"].iloc[-1]  # retour à la base
