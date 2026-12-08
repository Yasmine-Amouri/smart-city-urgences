"""Tests de M8 : graphe inondé, Dijkstra, BFS et solve()."""

from pathlib import Path

import networkx as nx
import pandas as pd
import pytest

from core.contracts import check_outputs
from core.pipeline import charger_donnees, run_pipeline
from modules.m3_bases.temps import temps_provisoires
from modules.m8_evacuation.bfs import bfs
from modules.m8_evacuation.dijkstra import dijkstra, reconstruire_chemin
from modules.m8_evacuation.graphe import construire_graphe, inverser
from modules.m8_evacuation.model import abris_par_type, solve

MOCKS = Path(__file__).resolve().parents[1] / "data" / "mocks"


# --------------------------------------------------------------------------- #
# Petit exemple à la main (sert aussi de trace de Dijkstra pour le rapport)
#
#   Routes (minutes = km) :
#     A-B 4, A-C 1, C-B 2, C-D 8, B-D 5 (inondée), D->E 3 (sens unique)
#
#   Depuis A : C = 1, B = min(4, 1+2) = 3, D = min(3+5, 1+8) = 8, E = 8+3 = 11
#   Plus court chemin A -> E : A > C > B > D > E
#   E est atteignable depuis A mais ne peut pas revenir (sens unique) : isolée.
# --------------------------------------------------------------------------- #
def _routes_exemple():
    return pd.DataFrame({
        "origine":        ["A", "A", "C", "B", "C", "D"],
        "destination":    ["B", "C", "B", "D", "D", "E"],
        "temps_min":      [4.0, 1.0, 2.0, 5.0, 8.0, 3.0],
        "distance_km":    [4.0, 1.0, 2.0, 5.0, 8.0, 3.0],
        "inondee":        [0, 0, 0, 1, 0, 0],
        "bidirectionnel": [1, 1, 1, 1, 1, 0],
    })


def _noeuds_exemple():
    return pd.DataFrame({
        "node": ["A", "B", "C", "D", "E"],
        "nom": ["A", "B", "C", "D", "E"],
        "type": ["zone"] * 5,
        "zone": ["ZA", "ZB", "ZC", "ZD", "ZE"],
        "population": [1000, 10, 10, 10, 10],  # A = centre (zone la plus peuplée)
    })


def test_dijkstra_exemple_a_la_main():
    g = construire_graphe(_routes_exemple(), facteur_inondation=1.0)
    temps, km, pred = dijkstra(g, "A")
    assert temps == {"A": 0, "C": 1, "B": 3, "D": 8, "E": 11}
    assert reconstruire_chemin(pred, "E") == ["A", "C", "B", "D", "E"]
    assert km["E"] == 11
    assert reconstruire_chemin(pred, "Z") == []


def test_inondation_ralentit_ou_coupe():
    ralentie = construire_graphe(_routes_exemple(), facteur_inondation=2.0)
    assert dijkstra(ralentie, "A")[0]["D"] == 9  # B-D vaut 10 : on passe par C-D (1+8)
    coupee = construire_graphe(_routes_exemple(), routes_coupees=True)
    assert "D" not in coupee["B"] and "B" not in coupee["D"]


def test_sens_unique_un_bfs_ne_suffit_pas():
    g = construire_graphe(_routes_exemple())
    assert "E" in bfs(g, "A")                # on peut aller en E...
    assert "E" not in bfs(inverser(g), "A")  # ...mais pas en revenir


def test_solve_exemple_zone_piege_isolee():
    res = solve({"nodes": _noeuds_exemple(), "roads": _routes_exemple()}, {}, {})
    acces = res["tables"]["accessibilite"].set_index("zone")
    assert bool(acces.at["ZE", "atteignable_depuis_centre"])
    assert not bool(acces.at["ZE", "peut_rejoindre_centre"])
    assert list(res["outputs"]["isolees"]["zone"]) == ["ZE"]
    assert res["kpis"]["centre_node"] == "A"


def test_bfs_egal_networkx_et_zone_coupee():
    routes = _routes_exemple()
    routes.loc[len(routes)] = ["X", "Y", 1.0, 1.0, 0, 1]  # îlot séparé du reste
    g = construire_graphe(routes)
    g_nx = nx.DiGraph([(u, v) for u in g for v in g[u]])
    for depart in g:
        assert bfs(g, depart) == nx.descendants(g_nx, depart) | {depart}
    assert "X" not in bfs(g, "A")


# --------------------------------------------------------------------------- #
# Données réelles (gouvernorat de Tunis, réseau complet)
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def tunis():
    return charger_donnees("Tunis")


def _vers_networkx(g):
    g_nx = nx.DiGraph()
    g_nx.add_nodes_from(g)  # garde les nœuds dont toutes les routes sont coupées
    g_nx.add_weighted_edges_from((u, v, t) for u in g for v, (t, _) in g[u].items())
    return g_nx


@pytest.mark.parametrize("coupees", [False, True])
def test_dijkstra_egal_networkx_sur_tunis(tunis, coupees):
    g = construire_graphe(tunis["roads"], routes_coupees=coupees)
    g_nx = _vers_networkx(g)
    for source in tunis["nodes"]["node"].head(8):
        attendu = nx.single_source_dijkstra_path_length(g_nx, source)
        obtenu = dijkstra(g, source)[0]
        assert obtenu.keys() == attendu.keys()
        assert all(obtenu[n] == pytest.approx(attendu[n]) for n in attendu)


@pytest.mark.parametrize("coupees", [False, True])
def test_m8_donne_les_memes_temps_que_le_provisoire_de_m3(tunis, coupees):
    """Kallel peut remplacer modules/m3_bases/temps.py par M8 sans changer ses résultats."""
    res = solve(tunis, {}, {"routes_coupees": coupees})
    m3 = temps_provisoires(tunis["nodes"], tunis["roads"], routes_coupees=coupees)
    fusion = m3.merge(res["outputs"]["temps"], on=["origine", "destination"],
                      suffixes=("_m3", "_m8"), how="left")
    assert fusion["temps_min_m8"].notna().all()
    assert fusion["temps_min_m8"].to_numpy() == pytest.approx(fusion["temps_min_m3"].to_numpy())


def test_solve_tunis_contrat_et_distances(tunis):
    res = solve(tunis, {}, {})
    check_outputs("m8", res["outputs"])
    temps, chemins = res["outputs"]["temps"], res["outputs"]["chemins"]
    n = len(tunis["nodes"])
    assert len(temps) == n * (n - 1)  # toutes les paires sont reliées en crue moyenne
    assert res["outputs"]["isolees"].empty

    # distance_km = somme des km le long du chemin donné dans chemins
    g = construire_graphe(tunis["roads"])
    ligne = chemins.iloc[123]
    noeuds = ligne["chemin"].split(">")
    km = sum(g[u][v][1] for u, v in zip(noeuds, noeuds[1:]))
    attendu = temps.set_index(["origine", "destination"]).at[
        (ligne["origine"], ligne["destination"]), "distance_km"]
    assert km == pytest.approx(attendu)


def test_mock_ville_fictive():
    nodes = pd.read_csv(MOCKS / "nodes.csv")
    roads = pd.read_csv(MOCKS / "roads.csv")
    res = solve({"nodes": nodes, "roads": roads}, {}, {"routes_coupees": True})
    mock = pd.read_csv(MOCKS / "m8_temps.csv")
    fusion = mock.merge(res["outputs"]["temps"], on=["origine", "destination"],
                        suffixes=("_mock", "_m8"))
    assert len(fusion) == len(mock)
    assert fusion["temps_min_m8"].to_numpy() == pytest.approx(fusion["temps_min_mock"].to_numpy())


def test_chaine_complete_avec_m8(tunis):
    res = run_pipeline(data=tunis)
    assert res["m8"]["status"] == "optimal"
    assert res["m3"]["kpis"]["source_temps"] == "M8"
    assert res["m5"]["status"] in {"optimal", "time_limit"}, res["m5"]["erreur"]


# --------------------------------------------------------------------------- #
# Crue centennale : couper seulement les routes très exposées (risque_coupure)
# --------------------------------------------------------------------------- #
from modules.m8_evacuation.graphe import routes_a_couper  # noqa: E402


def test_risque_coupure_coupe_seulement_si_les_deux_bouts_sont_exposes():
    routes = _routes_exemple()
    routes.loc[len(routes)] = ["A", "D", 9.0, 9.0, 1, 1]  # 2e route inondée : A-D
    risque = {"A": 10, "B": 10, "C": 6, "D": 10, "E": 6}
    masque = routes_a_couper(routes, risque=risque, risque_coupure=10)
    # B-D (10 et 10) et A-D (10 et 10) sont inondées et exposées : coupées
    assert masque.tolist() == [False, False, False, True, False, False, True]
    # Seuil 11 : rien n'est coupé, les routes inondées sont seulement ralenties
    assert not routes_a_couper(routes, risque=risque, risque_coupure=11).any()
    g = construire_graphe(routes, facteur_inondation=2.0, risque=risque, risque_coupure=10)
    assert "D" not in g["B"] and "D" not in g["A"]
    # risque_coupure prime sur routes_coupees ; sans lui, routes_coupees coupe tout
    assert routes_a_couper(routes, True, risque, 11).sum() == 0
    assert routes_a_couper(routes, True).sum() == 2


def test_par_defaut_rien_ne_change():
    routes = _routes_exemple()
    assert not routes_a_couper(routes).any()
    assert construire_graphe(routes) == construire_graphe(routes, risque={"A": 10},
                                                          risque_coupure=None)


def test_s1_propose_sur_tunis(tunis):
    res = solve(tunis, {}, {"risque_coupure": 10, "facteur_inondation": 2.0, "paires_plne": 0})
    k = res["kpis"]
    assert k["nb_routes_coupees"] == 484
    assert k["nb_zones_isolees"] == 12
    # plus dur que S0 sans vider la ville (l'ancienne version isole 35 zones sur 40)
    s0 = solve(tunis, {}, {"paires_plne": 0})["kpis"]
    tout = solve(tunis, {}, {"routes_coupees": True, "paires_plne": 0})["kpis"]
    assert s0["nb_zones_isolees"] < k["nb_zones_isolees"] < tout["nb_zones_isolees"]
    assert k["temps_moyen_min"] > s0["temps_moyen_min"]


def test_sans_nodes_reseau_m8_tourne_quand_meme(tunis):
    """Sans data['nodes_reseau'], le risque est lu dans data['nodes'] (moins de routes coupées)."""
    data = {"nodes": tunis["nodes"], "roads": tunis["roads"]}
    res = solve(data, {}, {"risque_coupure": 10, "paires_plne": 0})
    assert res["status"] == "optimal"
    assert res["kpis"]["nb_routes_coupees"] <= 484


# --------------------------------------------------------------------------- #
# Évacuation : chaque zone vers l'abri (site) le plus proche
# --------------------------------------------------------------------------- #
def test_abri_le_plus_proche_exemple():
    # Sur l'exemple : B et D deviennent des sites (abris). Depuis C : B = 2, D = 7 → B.
    nodes = _noeuds_exemple()
    nodes.loc[nodes["node"].isin(["B", "D"]), "type"] = "site"
    nodes["site"] = nodes["node"].map({"B": "SB", "D": "SD"})
    res = solve({"nodes": nodes, "roads": _routes_exemple()}, {},
                {"facteur_inondation": 1.0, "paires_plne": 0})
    abris = res["tables"]["abris"].set_index("node")
    assert abris.at["C", "abri"] == "SB" and abris.at["C", "temps_min"] == 2
    assert abris.at["A", "abri"] == "SB" and abris.at["A", "chemin"] == "A>C>B"
    assert pd.isna(abris.at["E", "abri"])  # E ne peut aller nulle part (sens unique)
    assert res["kpis"]["nb_zones_sans_abri"] == 1
    # Avec un seul abri autorisé (SD), A doit y aller
    seul = solve({"nodes": nodes, "roads": _routes_exemple()}, {},
                 {"facteur_inondation": 1.0, "paires_plne": 0, "abris": ["SD"]})
    assert seul["tables"]["abris"].set_index("node").at["A", "abri"] == "SD"


def test_abris_tunis_s0_et_s1(tunis):
    s0 = solve(tunis, {}, {"paires_plne": 0})
    s1 = solve(tunis, {}, {"risque_coupure": 10, "facteur_inondation": 2.0, "paires_plne": 0})
    assert s0["kpis"]["nb_zones_sans_abri"] == 0
    # en S1 proposé, les zones isolées sont exactement celles sans abri
    assert s1["kpis"]["nb_zones_sans_abri"] == s1["kpis"]["nb_zones_isolees"] == 12
    assert s1["kpis"]["temps_moyen_abri_min"] > s0["kpis"]["temps_moyen_abri_min"]
    # l'abri choisi est bien le plus rapide parmi les sites qui peuvent accueillir
    t = s0["outputs"]["temps"]
    sites_tunis = tunis["nodes"][tunis["nodes"]["type"] == "site"]
    sites = set(sites_tunis.loc[sites_tunis["site"].isin(abris_par_type(sites_tunis)), "node"])
    for ligne in s0["tables"]["abris"].head(10).itertuples(index=False):
        depuis = t[(t["origine"] == ligne.node) & t["destination"].isin(sites)]
        assert ligne.temps_min == pytest.approx(depuis["temps_min"].min())


def test_abris_par_type():
    sites = pd.DataFrame({"site": ["S1", "S2", "S3", "S4", "S5", "S6"],
                          "nom": ["Hôpital Charles Nicolle", "Cabinet dentaire Dr X",
                                  "Protection Civile Bizerte", "Pharmacie de nuit",
                                  "Ordre des Médecins Dentistes", "الحماية المدنية"]})
    assert abris_par_type(sites) == ["S1", "S3", "S6"]
    # aucun nom reconnu (ville fictive) : tous les sites servent d'abri
    stations = pd.DataFrame({"site": ["S01", "S02"], "nom": ["Station Lac", "Station Kram"]})
    assert abris_par_type(stations) == ["S01", "S02"]


def test_abris_tunis_sans_cabinet_dentaire(tunis):
    par_defaut = solve(tunis, {}, {"paires_plne": 0})["tables"]["abris"]
    tous = solve(tunis, {}, {"paires_plne": 0, "abris": "tous"})["tables"]["abris"]
    assert "S0215" not in set(par_defaut["abri"])  # Ordre des Médecins Dentistes
    assert "S0215" in set(tous["abri"])


# --------------------------------------------------------------------------- #
# Scénario S5 : un site inondé ne sert plus d'abri
# --------------------------------------------------------------------------- #
def test_site_inonde_retire_des_abris_exemple():
    # Sans SB, A et C doivent aller jusqu'à SD. B reste un carrefour : C>B>D = 7.
    nodes = _noeuds_exemple()
    nodes.loc[nodes["node"].isin(["B", "D"]), "type"] = "site"
    nodes["site"] = nodes["node"].map({"B": "SB", "D": "SD"})
    res = solve({"nodes": nodes, "roads": _routes_exemple()}, {},
                {"facteur_inondation": 1.0, "paires_plne": 0, "sites_inondes": ["SB"]})
    abris = res["tables"]["abris"].set_index("node")
    assert set(abris["abri"].dropna()) == {"SD"}
    assert abris.at["C", "temps_min"] == 7 and abris.at["C", "chemin"] == "C>B>D"
    assert res["kpis"]["sites_inondes"] == "SB"
    # un site inondé reste exclu même s'il est dans la liste des abris choisis
    seul = solve({"nodes": nodes, "roads": _routes_exemple()}, {},
                 {"facteur_inondation": 1.0, "paires_plne": 0,
                  "abris": ["SB"], "sites_inondes": ["SB"]})
    assert seul["tables"]["abris"]["abri"].isna().all()


def test_site_inonde_tunis_s5(tunis):
    s0 = solve(tunis, {}, {"paires_plne": 0})
    s5 = solve(tunis, {}, {"paires_plne": 0, "sites_inondes": ["S0051", "S9999"]})
    une_seule = solve(tunis, {}, {"paires_plne": 0, "sites_inondes": "S0051"})
    assert une_seule["kpis"]["sites_inondes"] == "S0051"
    assert "S0051" in set(s0["tables"]["abris"]["abri"])  # Charles Nicolle, abri en S0
    assert "S0051" not in set(s5["tables"]["abris"]["abri"])
    assert s5["kpis"]["sites_inondes"] == "S0051"  # S9999 n'est pas dans Tunis : ignoré
    assert s5["kpis"]["nb_zones_sans_abri"] == 0
    assert s5["kpis"]["temps_moyen_abri_min"] >= s0["kpis"]["temps_moyen_abri_min"]
    # les temps de trajet ne changent pas : le site reste un carrefour du réseau
    pd.testing.assert_frame_equal(s0["outputs"]["temps"], s5["outputs"]["temps"])


def test_s5_chaine_m3_et_m8_coherents(tunis):
    s5 = run_pipeline(tunis, {"m3": {"sites_interdits": ["S0051"]},
                              "m8": {"sites_inondes": ["S0051"]}})
    assert "S0051" not in set(s5["m3"]["outputs"]["bases"]["base"])
    assert "S0051" not in set(s5["m8"]["tables"]["abris"]["abri"])
    # S5 tel que le plan le décrit (seulement M3) : le pipeline l'applique aussi à M8
    s5_m3 = run_pipeline(tunis, {"m3": {"sites_interdits": ["S0051"]}})
    assert "S0051" not in set(s5_m3["m8"]["tables"]["abris"]["abri"])
    assert s5_m3["m8"]["kpis"]["sites_inondes"] == "S0051"
