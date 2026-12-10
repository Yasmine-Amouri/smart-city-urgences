"""Tests du moteur de scénarios (core/scenarios.py) et des fichiers S0 à S5."""

import json

import pandas as pd
import pytest

from core import scenarios
from core.pipeline import params_par_defaut
from core.scenarios import (charger_scenario, comparer, lancer_scenario, lister_scenarios,
                            params_du_scenario)

NOMS = ["S0", "S1", "S2", "S3", "S4", "S5"]


def test_les_six_scenarios_existent_et_sont_valides():
    assert lister_scenarios() == NOMS
    for nom in NOMS:
        sc = charger_scenario(nom)
        assert sc["id"] == nom and sc["nom"].startswith(nom)
        assert sc["description"]


def test_s0_ne_change_rien():
    assert params_du_scenario(charger_scenario("S0")) == {}


def test_s1_routes_coupees_et_interventions_plus_60_pct():
    p = params_du_scenario(charger_scenario("S1"))
    assert p["m8"]["routes_coupees"] is True
    assert p["m8"]["risque_coupure"] == 10
    assert p["m8"]["facteur_inondation"] == pytest.approx(2.0)
    assert p["m4"]["facteur_interventions"] == pytest.approx(1.6)


def test_s3_budget_divise_par_1_25():
    p = params_du_scenario(charger_scenario("S3"))
    assert p["m1"]["B_total"] == pytest.approx(params_par_defaut()["m1"]["B_total"] / 1.25)


def test_s5_meme_base_interdite_dans_m3_m7_et_m8():
    p = params_du_scenario(charger_scenario("S5"))
    assert p["m3"]["sites_interdits"] == p["m7"]["sites_interdits"] == p["m8"]["sites_inondes"]
    assert len(p["m3"]["sites_interdits"]) == 1


def test_extra_l_emporte_sur_le_scenario():
    p = params_du_scenario(charger_scenario("S1"), extra={"m4": {"facteur_interventions": 2.0,
                                                                "time_limit_s": 3}})
    assert p["m4"] == {"facteur_interventions": 2.0, "time_limit_s": 3}
    assert p["m8"]["routes_coupees"] is True


def test_les_params_du_scenario_ne_modifient_pas_le_fichier_charge():
    sc = charger_scenario("S5")
    params_du_scenario(sc)["m3"]["sites_interdits"].append("X")
    assert sc["params"]["m3"]["sites_interdits"] == ["S0050"]


def test_erreurs_claires(tmp_path):
    (tmp_path / "SX.json").write_text(json.dumps({"params": {"m9": {}}}), encoding="utf-8")
    with pytest.raises(ValueError, match="module inconnu"):
        charger_scenario("SX", dossier=tmp_path)
    (tmp_path / "SY.json").write_text(json.dumps({"parametres": {}}), encoding="utf-8")
    with pytest.raises(ValueError, match="clés inconnues"):
        charger_scenario("SY", dossier=tmp_path)
    with pytest.raises(FileNotFoundError, match="introuvable"):
        charger_scenario("S99")
    with pytest.raises(ValueError, match="valeur par défaut"):
        params_du_scenario({"id": "SZ", "facteurs": {"m4": {"nb_equipes": 2}}})


def test_fichier_vide_equivaut_a_aucune_modification(tmp_path):
    (tmp_path / "S7.json").write_text("{}", encoding="utf-8")
    assert charger_scenario("S7", dossier=tmp_path)["params"] == {}


def _faux_m4(retard):
    return lambda data, upstream, params: {
        "status": "optimal", "objective": retard, "tables": {}, "outputs": {},
        "kpis": {"retard_total_pondere": retard, "nb_en_retard": 2}}


def test_lancer_scenario_transmet_les_params_au_module():
    vus = {}

    def m4(data, upstream, params):
        vus.update(params)
        return _faux_m4(1.0)(data, upstream, params)

    res = lancer_scenario("S1", data={}, solveurs={"m4": m4})
    assert vus["facteur_interventions"] == pytest.approx(1.6)
    assert res["m4"]["status"] == "optimal"
    assert res["m8"]["status"] == "non_implemente"


def test_comparer_ajoute_les_ecarts_a_s0():
    par_scenario = {
        "S0": lancer_scenario("S0", data={}, solveurs={"m4": _faux_m4(10.0)}),
        "S1": lancer_scenario("S1", data={}, solveurs={"m4": _faux_m4(25.0)}),
    }
    t = comparer(par_scenario).set_index("Indicateur")
    assert t.at["Retard total pondéré (M4)", "S0"] == 10.0
    assert t.at["Retard total pondéré (M4)", "S1"] == 25.0
    assert t.at["Retard total pondéré (M4)", "Δ S1"] == 15.0
    assert "Δ S0" not in t.columns
    assert "Nombre de bases (M3)" not in t.index  # module non implémenté : ligne absente
