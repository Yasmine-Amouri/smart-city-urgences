"""Import de fichiers sur la page 8 : vérifications et formats CSV, Excel, JSON."""

import json
from pathlib import Path

import pandas as pd
import pytest

from core.loader import load_file
from modules.m8_evacuation.importation import preparer_import
from modules.m8_evacuation.model import solve

MOCKS = Path(__file__).resolve().parents[1] / "data" / "mocks"


@pytest.fixture
def ville():
    return pd.read_csv(MOCKS / "nodes.csv"), pd.read_csv(MOCKS / "roads.csv")


def _kpis(nodes, roads):
    return solve({"nodes": nodes, "roads": roads}, {}, {"paires_plne": 0})["kpis"]


def test_fichiers_modeles_acceptes_sans_remarque(ville):
    nodes, roads, erreurs, remarques = preparer_import(*ville)
    assert erreurs == [] and remarques == []
    assert _kpis(nodes, roads)["nb_paires_reliees"] == _kpis(*ville)["nb_paires_reliees"]


def test_colonnes_facultatives_absentes(ville):
    nodes, roads = ville
    nodes = nodes[["node", "nom", "type", "zone", "population"]]
    roads = roads[["origine", "destination", "temps_min", "distance_km"]]
    nodes, roads, erreurs, remarques = preparer_import(nodes, roads)
    assert erreurs == []
    assert len(remarques) == 4  # risque, inondee, bidirectionnel, lat/lon
    assert (roads["inondee"] == 0).all() and (roads["bidirectionnel"] == 1).all()
    k = _kpis(nodes, roads)
    assert k["nb_routes_inondees"] == 0 and k["nb_zones_isolees"] == 0


@pytest.mark.parametrize("abimer, message", [
    (lambda n, r: (n, r.assign(temps_min=-1.0)), "temps_min"),
    (lambda n, r: (n.assign(type="site"), r), "aucune ligne de type « zone »"),
    (lambda n, r: (pd.concat([n, n.head(1)]), r), "en double"),
    (lambda n, r: (n, r.assign(origine="X", destination="Y")), "mêmes identifiants"),
])
def test_erreurs_expliquees(ville, abimer, message):
    _, _, erreurs, _ = preparer_import(*abimer(*ville))
    assert any(message in e for e in erreurs), erreurs


def test_types_nettoyes(ville):
    nodes, roads = ville
    nodes = nodes.assign(type=nodes["type"].str.upper() + " ")
    nodes, _, erreurs, _ = preparer_import(nodes, roads)
    assert erreurs == [] and set(nodes["type"]) == {"zone", "site"}


def test_excel_et_json_donnent_le_meme_resultat_que_csv(ville, tmp_path):
    nodes, roads = ville
    nodes.to_excel(tmp_path / "lieux.xlsx", index=False)
    roads.to_excel(tmp_path / "routes.xlsx", index=False)
    (tmp_path / "lieux.json").write_text(nodes.to_json(orient="records"), encoding="utf-8")
    (tmp_path / "routes.json").write_text(roads.to_json(orient="records"), encoding="utf-8")
    attendu = _kpis(*preparer_import(nodes, roads)[:2])
    for ext in ("xlsx", "json"):
        n, r = (load_file(tmp_path / f"{nom}.{ext}") for nom in ("lieux", "routes"))
        n, r = pd.DataFrame(n), pd.DataFrame(r)  # un JSON de lignes arrive en liste
        n, r, erreurs, _ = preparer_import(n, r)
        assert erreurs == []
        k = _kpis(n, r)
        for cle in ("nb_paires_reliees", "nb_zones_isolees", "temps_moyen_min"):
            assert k[cle] == pytest.approx(attendu[cle]), (ext, cle)
    assert json.loads((tmp_path / "lieux.json").read_text(encoding="utf-8"))[0]["node"] == "N01"
