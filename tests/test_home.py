"""Accueil : « Tout résoudre » doit appliquer tout le scénario, facteurs compris (S3)."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import core.pipeline
from core.pipeline import params_par_defaut

PAGE = str(Path(__file__).resolve().parents[1] / "app" / "Home.py")


@pytest.fixture
def chaine_espionne(monkeypatch):
    """Remplace run_pipeline par un espion : on vérifie les paramètres reçus sans Gurobi."""
    appels = []

    def faux_pipeline(gouvernorat="Tunis", params=None, **_):
        appels.append({"gouvernorat": gouvernorat, "params": params})
        return {"m1": {"status": "optimal", "objective": 1.0, "temps_s": 0.0, "kpis": {}}}

    monkeypatch.setattr(core.pipeline, "run_pipeline", faux_pipeline)
    return appels


def _lancer(scenario, appels):
    app = AppTest.from_file(PAGE, default_timeout=60).run()
    app.selectbox[1].set_value(scenario).run()
    app.button[0].click().run()
    assert not app.exception and not app.error
    assert len(appels) == 1
    return app, appels[0]["params"]


def test_s3_reduit_le_budget_de_m1_de_20_pct(chaine_espionne):
    app, params = _lancer("S3", chaine_espionne)
    defaut = params_par_defaut()["m1"]["B_total"]
    assert params["m1"]["B_total"] == pytest.approx(0.8 * defaut)
    assert params["m1"]["B_total"] < defaut
    assert app.session_state["pipeline"]["scenario"] == "S3"


def test_s0_ne_modifie_aucun_parametre(chaine_espionne):
    _, params = _lancer("S0", chaine_espionne)
    assert params == {}


def test_s1_garde_les_params_explicites(chaine_espionne):
    _, params = _lancer("S1", chaine_espionne)
    assert params["m8"]["routes_coupees"] is True
    assert params["m4"]["facteur_interventions"] == pytest.approx(1.6)


def test_la_description_du_scenario_est_affichee():
    app = AppTest.from_file(PAGE, default_timeout=60).run()
    app.selectbox[1].set_value("S3").run()
    assert any("B_total" in c.value for c in app.caption)
