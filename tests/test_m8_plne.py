"""Tests de la PLNE du plus court chemin (M8) : mêmes résultats que Dijkstra."""

import pandas as pd
import pytest

pytest.importorskip("gurobipy")  # sans Gurobi, ces tests sont ignorés (pas en échec)

from core.pipeline import charger_donnees  # noqa: E402
from modules.m8_evacuation.dijkstra import dijkstra, reconstruire_chemin  # noqa: E402
from modules.m8_evacuation.graphe import construire_graphe, nombre_arcs  # noqa: E402
from modules.m8_evacuation.model import solve  # noqa: E402
from modules.m8_evacuation.plne import (MAX_ARCS, comparer_avec_dijkstra,  # noqa: E402
                                        plus_court_chemin_plne, sous_graphe_autour)


def _exemple():
    """Même exemple que tests/test_m8_model.py : A -> E vaut 11 par A > C > B > D > E."""
    roads = pd.DataFrame({
        "origine":        ["A", "A", "C", "B", "C", "D"],
        "destination":    ["B", "C", "B", "D", "D", "E"],
        "temps_min":      [4.0, 1.0, 2.0, 5.0, 8.0, 3.0],
        "distance_km":    [4.0, 1.0, 2.0, 5.0, 8.0, 3.0],
        "inondee":        [0, 0, 0, 1, 0, 0],
        "bidirectionnel": [1, 1, 1, 1, 1, 0],
    })
    return construire_graphe(roads, facteur_inondation=1.0)


def test_plne_exemple_a_la_main():
    res = plus_court_chemin_plne(_exemple(), "A", "E")
    assert res["statut"] == "optimal"
    assert res["temps_min"] == pytest.approx(11)
    assert res["chemin"] == ["A", "C", "B", "D", "E"]
    assert res["nb_variables"] == 11  # 5 routes à double sens + 1 sens unique
    assert res["nb_contraintes"] == 5  # une conservation du flot par nœud


def test_relaxation_lineaire_deja_entiere():
    res = plus_court_chemin_plne(_exemple(), "A", "E", relaxation=True)
    assert res["temps_min"] == pytest.approx(11)
    assert res["solution_entiere"]


def test_pas_de_route_infaisable():
    # E -> A impossible (D -> E est à sens unique)
    res = plus_court_chemin_plne(_exemple(), "E", "A")
    assert res["statut"] == "infeasible"
    assert res["temps_min"] is None


@pytest.fixture(scope="module")
def tunis():
    return charger_donnees("Tunis")


def test_sous_graphe_contient_le_chemin_et_tient_dans_la_licence(tunis):
    g = construire_graphe(tunis["roads"])
    o, d = tunis["nodes"]["node"].iloc[0], tunis["nodes"]["node"].iloc[30]
    chemin = reconstruire_chemin(dijkstra(g, o)[2], d)
    sg = sous_graphe_autour(g, chemin)
    assert nombre_arcs(sg) <= MAX_ARCS
    assert all(v in sg[u] for u, v in zip(chemin, chemin[1:]))
    assert len(sg) > len(chemin)  # Gurobi a d'autres itinéraires que celui de Dijkstra


@pytest.mark.parametrize("coupees", [False, True])
def test_plne_egale_dijkstra_sur_tunis(tunis, coupees):
    g = construire_graphe(tunis["roads"], routes_coupees=coupees)
    n = list(tunis["nodes"]["node"])
    comp = comparer_avec_dijkstra(g, [(n[0], n[5]), (n[3], n[45]), (n[10], n[20])])
    assert not comp.empty
    assert comp["identiques"].all()
    assert comp["relaxation_entiere"].all()


def test_solve_contient_la_verification(tunis):
    res = solve(tunis, {}, {"paires_plne": 2})
    assert len(res["tables"]["verification_plne"]) == 2
    assert res["kpis"]["verification_plne"].startswith("OK")
    sans = solve(tunis, {}, {"paires_plne": 0})
    assert sans["tables"]["verification_plne"].empty
