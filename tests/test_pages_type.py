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
