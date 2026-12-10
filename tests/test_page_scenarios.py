"""La page 9 (comparaison des scénarios) tourne sans erreur et compare vraiment les KPI."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

PAGE = str(Path(__file__).resolve().parents[1] / "app" / "pages" / "9_Scenarios.py")


def _page():
    at = AppTest.from_file(PAGE, default_timeout=300)
    at.run()
    assert not at.exception, at.exception
    return at


def _lancer(at, scenarios, limite_m4=1):
    at.multiselect[0].set_value(scenarios)
    at.sidebar.slider[0].set_value(limite_m4)
    at.run()
    at.sidebar.button[0].click().run()
    assert not at.exception, at.exception
    return at


def _table(at, premiere_colonne):
    return next(d.value for d in at.dataframe if d.value.columns[0] == premiere_colonne)


def test_page_sans_calcul_propose_de_lancer():
    at = _page()
    assert not at.metric  # aucun résultat tant qu'on n'a pas cliqué
    assert any("Lancer les scénarios" in i.value for i in at.info)
    assert at.multiselect[0].value == ["S0", "S1", "S2", "S3", "S4", "S5"]


def test_page_compare_s0_et_s1():
    at = _lancer(_page(), ["S0", "S1"])
    metriques = {m.label: m.value for m in at.metric}
    assert metriques["Scénarios calculés"] == "2/2"
    assert metriques["Modules en erreur"] == "0"
    comparaison = _table(at, "Indicateur").set_index("Indicateur")
    assert comparaison.at["Zones isolées (M8)", "S0"] == 0
    assert comparaison.at["Zones isolées (M8)", "S1"] > 0  # la crue centennale isole des zones
    assert comparaison.at["Zones isolées (M8)", "Δ S1"] > 0
    assert not at.error
    # Streamlit affiche toute expression isolée : aucun « None » parasite ne doit apparaître.
    assert not [m.value for m in at.markdown if "`None`" in m.value]


def test_changer_un_parametre_prévient_que_le_calcul_est_ancien():
    at = _lancer(_page(), ["S0"])
    at.sidebar.slider[0].set_value(2).run()
    assert any("ont changé" in w.value for w in at.warning)
