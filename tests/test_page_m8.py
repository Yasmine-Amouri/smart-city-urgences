"""La page 8 (Streamlit) tourne sans erreur : Tunis S0, Tunis S1, ville fictive."""

from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from core.pipeline import BASE, charger_donnees, fusionner_params
from modules.m8_evacuation.carte import carte_evacuation, positions
from modules.m8_evacuation.model import solve

PAGE = str(Path(__file__).resolve().parents[1] / "app" / "pages" / "8_Evacuation.py")


def _page():
    at = AppTest.from_file(PAGE, default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    return at


def test_page_tunis_crue_moyenne():
    at = _page()
    assert at.metric[0].value == "0 sur 40"  # aucune zone isolée en S0
    assert not at.error


def test_page_tunis_crue_centennale_ancienne_version():
    at = _page()
    at.sidebar.radio[0].set_value("tout").run()
    assert not at.exception, at.exception
    assert at.metric[0].value == "35 sur 40"
    assert at.warning  # avertissement sur le temps moyen trompeur


def test_page_tunis_s1_propose():
    at = _page()
    at.sidebar.radio[0].set_value("s1").run()
    assert not at.exception, at.exception
    assert at.metric[0].value == "12 sur 40"
    assert "484 coupées" in at.metric[3].delta


def test_page_ville_fictive():
    at = _page()
    at.radio[0].set_value("Ville fictive (data/mocks)").run()
    assert not at.exception, at.exception


def test_carte_dessine_le_trajet():
    data = charger_donnees("Tunis")
    res = solve(data, {}, {"paires_plne": 0})
    chemin = res["tables"]["chemins"]["chemin"].iloc[5].split(">")
    carte = carte_evacuation(positions(pd.read_csv(BASE / "nodes.csv")), data["nodes"],
                             data["roads"], res["tables"]["accessibilite"],
                             res["kpis"]["centre_node"], False, chemin_apres=chemin)
    html = carte.get_root().render()
    assert "Trajet après inondation" in html
    assert "Centre de commandement" in html


def test_carte_sans_coordonnees():
    with pytest.raises(ValueError):
        carte_evacuation({}, pd.DataFrame({"node": ["X"]}), pd.DataFrame(),
                         pd.DataFrame(columns=["node", "isolee"]), "X", False)


def test_page_vue_abris():
    at = _page()
    at.radio[1].set_value("Évacuation de chaque zone vers son abri").run()
    assert not at.exception, at.exception
    assert any("abri" in h.value for h in at.subheader)


def test_page_choix_des_abris():
    at = _page()
    at.sidebar.multiselect[0].set_value(["S0051"]).run()  # seul abri : Hôpital Charles Nicolle
    assert not at.exception, at.exception
    abris = [m for m in at.metric if m.label == "Temps moyen jusqu'à l'abri"]
    assert abris and abris[0].value != "14,7 min"  # un seul abri : plus loin en moyenne


# --------------------------------------------------------------------------- #
# La page démarre sur le scénario lancé depuis l'accueil (« Tout résoudre »)
# --------------------------------------------------------------------------- #
def _execution(gouvernorat: str, scenario: str, params: dict) -> dict:
    """Ce que l'accueil range dans st.session_state["pipeline"] (seul M8 est utile ici)."""
    m8 = solve(charger_donnees(gouvernorat), {}, fusionner_params(params)["m8"])
    return {"gouvernorat": gouvernorat, "scenario": scenario, "params": params,
            "resultats": {"m8": m8}}


def _page_apres_accueil(execution: dict):
    at = AppTest.from_file(PAGE, default_timeout=120)
    at.session_state["pipeline"] = execution
    at.run()
    assert not at.exception, at.exception
    return at


S1 = {"m8": {"risque_coupure": 10, "facteur_inondation": 2.0}}


def test_page_suit_le_scenario_s1_de_l_accueil():
    at = _page_apres_accueil(_execution("Tunis", "S1", S1))
    assert at.sidebar.radio[0].value == "s1"
    assert at.metric[0].value == "12 sur 40"
    assert any("mêmes résultats M8 que la chaîne" in i.value for i in at.info)


def test_page_previent_si_on_change_le_scenario():
    at = _page_apres_accueil(_execution("Tunis", "S1", S1))
    at.sidebar.radio[0].set_value("s0").run()
    assert not at.exception, at.exception
    assert any("ne sont plus ceux du scénario S1" in w.value for w in at.warning)


def test_page_suit_le_facteur_et_le_gouvernorat_de_l_accueil():
    # même nombre de zones isolées qu'en S0, mais un autre facteur : la page doit le suivre
    at = _page_apres_accueil(_execution("Sfax", "S0", {"m8": {"facteur_inondation": 3.0}}))
    assert at.selectbox[0].value == "Sfax"
    assert at.sidebar.slider[0].value == 3.0
    assert any("mêmes résultats M8" in i.value for i in at.info)


def test_page_s5_site_inonde_de_l_accueil():
    s5 = {"m3": {"sites_interdits": ["S0051"]}}  # M8 suit grâce au pipeline
    at = _page_apres_accueil(_execution("Tunis", "S5", s5))
    assert at.sidebar.multiselect[1].value == ["S0051"]
    assert any("Charles Nicolle" in c.value for c in at.caption if "Sites inondés" in c.value)
    assert any("mêmes résultats M8" in i.value for i in at.info)


def test_page_import_de_fichiers():
    # Sans fichier déposé, la page prend les modèles (ville fictive) et tourne.
    at = _page()
    at.radio[0].set_value("Importer vos fichiers (CSV, Excel ou JSON)").run()
    assert not at.exception, at.exception
    assert not at.error
    assert any("Vos données" in h.value for h in at.subheader)
    assert any("Fichiers utilisés : nodes.csv et roads.csv" in c.value for c in at.caption)
