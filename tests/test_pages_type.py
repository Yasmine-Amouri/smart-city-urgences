"""« Page type » commune (core/ui.py) pour les pages 1, 2, 5 et 6 :
en-tête, données importables, paramètres + Résoudre dans la barre latérale,
KPI solveur en haut, tableaux avec export Excel/CSV."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

PAGES = Path(__file__).resolve().parents[1] / "app" / "pages"


def _page(nom):
    return AppTest.from_file(str(PAGES / nom), default_timeout=180)


def _kpi(app):
    return {m.label: m.value for m in app.metric}


def _boutons_export(app):
    return [b.label for b in app.get("download_button")]


# ---- M1 ---------------------------------------------------------------------
def test_m1_page_type_resoudre_puis_export():
    app = _page("1_Budget.py").run()
    assert not app.exception
    assert app.title[0].value.startswith("M1 — ")
    assert any(f.label.startswith("Projets candidats") for f in app.get("file_uploader"))
    assert any("3. Résoudre" in i.value for i in app.info)   # rien n'est lancé tout seul

    app.sidebar.button[0].click().run()
    assert not app.exception and not app.error
    kpi = _kpi(app)
    assert kpi["Statut"] == "Optimal"
    assert "Budget utilisé" in kpi
    assert "Exporter tous les résultats (Excel)" in _boutons_export(app)


def test_m1_avertit_si_les_parametres_changent_apres_resolution():
    app = _page("1_Budget.py").run()
    app.sidebar.button[0].click().run()
    app.sidebar.slider[0].set_value(800_000).run()
    assert any("relancez" in w.value for w in app.warning)


def test_m1_utilise_les_projets_importes():
    projets = (b"projet,categorie,zone,cout_dt,reduction_risque\n"
               b"P1,digues,Z1,100000,10\nP2,drainage,Z2,50000,4\n")
    app = _page("1_Budget.py").run()
    app.file_uploader(key="m1_projets").set_value(("projets.csv", projets, "text/csv")).run()
    assert any("2 projets" in c.value for c in app.caption)


# ---- M2 ---------------------------------------------------------------------
def test_m2_page_type_kpi_carte_export():
    app = _page("2_Capteurs.py").run()
    assert not app.exception and not app.error
    assert app.title[0].value.startswith("M2 — ")
    kpi = _kpi(app)
    assert kpi["Statut"] == "Optimal"
    assert "Capteurs installés" in kpi
    assert "Exporter tous les résultats (Excel)" in _boutons_export(app)


def test_m2_mocks_et_bouton_resoudre():
    app = _page("2_Capteurs.py").run()
    app.sidebar.radio[0].set_value("Mocks de test").run()
    app.sidebar.button[0].click().run()
    assert not app.exception and not app.error
    assert any(s.value == "Résultats — Mocks" for s in app.subheader)


def test_m2_nodes_importes_remplacent_le_jeu_de_donnees():
    nodes = (b"node,type,zone,site,lat,lon,population,risque\n"
             b"N1,zone,Z1,,36.80,10.18,1000,8\nN2,zone,Z2,,36.82,10.20,500,3\n"
             b"N3,site,,S1,36.81,10.19,,\n")
    app = _page("2_Capteurs.py").run()
    app.file_uploader(key="m2_nodes").set_value(("nodes.csv", nodes, "text/csv")).run()
    assert not app.exception and not app.error
    assert _kpi(app)["Zones couvertes"] == "2 / 2"


# ---- M6 ---------------------------------------------------------------------
def test_m6_page_type_resoudre_puis_export():
    app = _page("6_Energie.py").run()
    assert not app.exception
    assert app.title[0].value.startswith("M6 — ")
    assert any("3. Résoudre" in i.value for i in app.info)
    app.sidebar.button[0].click().run()
    assert not app.exception and not app.error
    kpi = _kpi(app)
    assert kpi["Statut"] == "Optimal" and kpi["Objectif"].endswith("DT")
    assert "Délestage critique" in kpi
    assert "Exporter tous les résultats (Excel)" in _boutons_export(app)


def test_m6_le_resultat_reste_affiche_et_signale_un_changement():
    app = _page("6_Energie.py").run()
    app.sidebar.button[0].click().run()
    app.sidebar.slider[1].set_value(100).run()
    assert _kpi(app)["Statut"] == "Optimal"            # gardé en session
    assert any("relancez" in w.value for w in app.warning)


# ---- M5 ---------------------------------------------------------------------
def test_m5_page_type_entete_kpi_et_export_excel():
    app = _page("5_Tournees.py").run()
    assert not app.exception and not app.error
    assert app.title[0].value.startswith("M5 — ")
    assert app.caption[0].value  # sous-titre commun
    kpi = _kpi(app)
    assert kpi["Statut"] == "Optimal" and kpi["Temps de calcul"].endswith(" s")
    assert "Exporter tous les résultats (Excel)" in _boutons_export(app)


# ---- Cartes -----------------------------------------------------------------
def test_aucune_carte_st_folium_avec_une_largeur_texte():
    """streamlit-folium attend une largeur entière : width="stretch" donne une carte vide
    (vue sur la capture de M7). Pleine largeur = use_container_width=True."""
    import re
    for page in PAGES.glob("*.py"):
        source = page.read_text(encoding="utf-8")
        for appel in re.findall(r"st_folium\((.*?)\)\n", source, flags=re.S):
            assert 'width="' not in appel, page.name


def test_calques_en_dernier_place_le_controle_apres_un_calque_ajoute():
    import folium
    import pandas as pd

    from core.maps import create_map
    from core.ui import calques_en_dernier

    nodes = pd.DataFrame([{"node": "N1", "nom": "A", "type": "site", "zone": None, "site": "S1",
                           "lat": 36.8, "lon": 10.1}])
    carte = create_map(nodes)
    folium.FeatureGroup(name="ajout").add_to(carte)
    assert not isinstance(list(carte._children.values())[-1], folium.LayerControl)
    calques_en_dernier(carte)
    assert isinstance(list(carte._children.values())[-1], folium.LayerControl)
    html = carte.get_root().render()
    assert html.index("feature_group") < html.rindex("L.control.layers")


def test_m7_page_se_charge_sans_erreur():
    app = _page("7_Recharge.py").run()
    assert not app.exception and not app.error
    assert _kpi(app)["Statut"] == "Optimal"


def test_m1_et_m2_affichent_le_temps_de_calcul():
    app = _page("1_Budget.py").run()
    app.sidebar.button[0].click().run()
    assert _kpi(app)["Temps de calcul"].endswith(" s")
    app = _page("2_Capteurs.py").run()
    assert _kpi(app)["Temps de calcul"].endswith(" s")
