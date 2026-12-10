"""Imports et graphiques de la page Streamlit M5."""

from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pandas as pd
from streamlit.testing.v1 import AppTest

from core.maps import create_map


PAGE = str(Path(__file__).resolve().parents[1] / "app" / "pages" / "5_Tournees.py")
NODES = (
    "node,nom,type,zone,site,lat,lon,demande_vivres_t,population\n"
    "N10,Dépôt,site,,S10,36.8,10.1,0,\n"
    "N11,Carrefour,carrefour,,,36.8,10.2,0,\n"
    "N01,Marché,zone,Z01,,36.8,10.3,7,inconnue\n"
    "N02,École,zone,Z02,,36.8,10.4,8,100\n"
).encode()
ROADS = (
    b"origine,destination,temps_min,distance_km,inondee,bidirectionnel\n"
    b"N10,N11,5,10,0,1\nN11,N01,2,2,0,1\nN10,N01,1,1,1,1\nN10,N02,3,4,0,1\n"
)


def _deposer_reseau(app, routes=ROADS):
    app.file_uploader(key="m5_import_nodes").set_value(("nodes.csv", NODES, "text/csv"))
    app.file_uploader(key="m5_import_roads").set_value(("roads.csv", routes, "text/csv"))
    app.file_uploader(key="m5_import_bases").set_value(("m3_bases.csv", b"base\nS10\n", "text/csv"))


def _indicateurs(app):
    return {element.label: element.value for element in app.metric}


def test_import_un_vehicule_resout_le_reseau_fourni_et_invalide_l_ancien_resultat():
    app = AppTest.from_file(PAGE).run()
    assert _indicateurs(app)["Distance totale"] == "58.5 km"
    app.sidebar.radio[1].set_value("Fichiers importés").run()
    assert not app.metric and any("Fichiers à fournir" in element.value for element in app.info)
    _deposer_reseau(app)
    app.run()
    app.sidebar.multiselect[0].set_value(["N01"])
    app.sidebar.button[0].click().run()

    assert not app.exception and not app.error
    assert _indicateurs(app)["Distance totale"] == "24.0 km"  # L'arc direct est inondé.
    assert _indicateurs(app)["Charge livrée"] == "7.0 t"
    assert any(element.value == "Distance par étape" for element in app.subheader)

    app.file_uploader(key="m5_import_roads").set_value(
        ("roads.csv", ROADS.replace(b"5,10,0,1", b"5,15,0,1"), "text/csv"),
    ).run()
    assert not app.exception and not app.metric
    app.sidebar.button[0].click().run()
    assert _indicateurs(app)["Distance totale"] == "34.0 km"


def test_import_flotte_utilise_les_lots_m3_et_le_classeur_des_camions():
    app = AppTest.from_file(PAGE).run()
    app.sidebar.radio[0].set_value("Flotte")
    app.sidebar.radio[1].set_value("Fichiers importés").run()
    _deposer_reseau(app)
    classeur = BytesIO()
    pd.DataFrame({"vehicule": ["V10", "V11"], "base": ["S10", "S10"],
                  "capacite_t": [10, 10], "kwh_par_km": [1.1, 1.2]}).to_excel(classeur, index=False)
    app.file_uploader(key="m5_import_flotte").set_value((
        "m5_flotte.xlsx", classeur.getvalue(),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ))
    app.file_uploader(key="m5_import_approvisionnement").set_value((
        "approvisionnement.csv", b"zone,base,tonnes\nZ01,S10,7.5\nZ02,S10,9.25\n", "text/csv",
    ))
    app.run()
    app.sidebar.button[0].click().run()

    assert not app.exception and not app.error
    assert _indicateurs(app)["Distance totale"] == "32.0 km"
    assert _indicateurs(app)["Charge livrée"] == "16.8 t"
    assert set(app.selectbox[0].options) == {"V10", "V11"}
    assert any(element.value == "Distance par véhicule" for element in app.subheader)


def test_import_refuse_une_route_qui_reference_un_noeud_absent():
    app = AppTest.from_file(PAGE).run()
    app.sidebar.radio[1].set_value("Fichiers importés").run()
    _deposer_reseau(app, ROADS.replace(b"N11,N01", b"N99,N01"))
    app.run()

    assert not app.exception and not app.metric
    assert any("identifiants node présents" in element.value for element in app.error)


def test_import_signale_un_classeur_illisible():
    app = AppTest.from_file(PAGE).run()
    app.sidebar.radio[1].set_value("Fichiers importés").run()
    classeur = BytesIO()
    pd.read_csv(BytesIO(ROADS)).to_excel(classeur, index=False)
    casse = BytesIO()
    with ZipFile(classeur) as source, ZipFile(casse, "w") as destination:
        for nom in source.namelist():
            destination.writestr(nom, b"<" if nom == "xl/workbook.xml" else source.read(nom))
    app.file_uploader(key="m5_import_roads").set_value((
        "roads.xlsx", casse.getvalue(),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )).run()

    assert not app.exception and not app.metric
    assert any("classeur Excel est illisible" in element.value for element in app.error)


def test_carte_utilise_les_noeuds_meme_si_un_code_zone_coincide():
    nodes = pd.read_csv(BytesIO(NODES.replace(b"zone,Z01", b"zone,N10"))).drop(columns="population")
    tournee = pd.DataFrame({"vehicule": "V1", "base": "S10", "ordre": [1, 2, 3],
                            "point": ["N10", "N01", "N10"]})
    rendu = create_map(nodes, tournees=tournee).get_root().render()

    assert "[[36.8, 10.1], [36.8, 10.3], [36.8, 10.1]]" in rendu


def test_carte_affiche_les_libelles_importes_comme_du_texte():
    nodes = pd.read_csv(BytesIO(NODES)).drop(columns="population")
    nodes.loc[nodes["node"].eq("N01"), "nom"] = r"<em>Marché</em> `Nord` ${zone} \ annexe"
    nodes.loc[nodes["node"].eq("N10"), "nom"] = "Dépôt <Est>"
    tournee = pd.DataFrame({"vehicule": "V<1>", "base": "S10", "ordre": [1, 2, 3],
                            "point": ["N10", "N01", "N10"]})
    rendu = create_map(nodes, tournees=tournee).get_root().render()

    assert "&lt;em&gt;Marché&lt;/em&gt; &#96;Nord&#96; &#36;{zone} &#92; annexe" in rendu
    assert "Dépôt &lt;Est&gt;" in rendu
    assert "Tournée V&lt;1&gt; depuis S10" in rendu
