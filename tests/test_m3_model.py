"""Tests M3 — localisation des bases (PLNE) et réseau radio (Kruskal)."""

import json
import random
from pathlib import Path

import networkx as nx
import pandas as pd
import pytest

from core.contracts import check_outputs
from modules.m3_bases.kruskal import kruskal
from modules.m3_bases.model import solve

MOCKS = Path(__file__).resolve().parents[1] / "data" / "mocks"


@pytest.fixture(scope="module")
def entrees():
    nodes = pd.read_csv(MOCKS / "nodes.csv")
    upstream = {
        "temps": pd.read_csv(MOCKS / "m8_temps.csv"),
        "isolees": pd.read_csv(MOCKS / "m8_isolees.csv"),
        "couverture": pd.read_csv(MOCKS / "m2_couverture.csv"),
        "budgets": json.loads((MOCKS / "m1_budgets.json").read_text(encoding="utf-8")),
    }
    params = json.loads((MOCKS / "m3_params.json").read_text(encoding="utf-8"))
    return nodes, upstream, params


def _resoudre(entrees, upstream=None, **params):
    nodes, up, p = entrees
    return solve({"nodes": nodes}, {**up, **(upstream or {})}, {**p, **params})


def _temps(upstream, nodes):
    """{(zone, site): minutes} reconstruit depuis le mock M8."""
    vers_id = dict(zip(nodes["node"], nodes["zone"].where(nodes["type"] == "zone", nodes["site"])))
    t = {}
    for o, d, m in upstream["temps"].itertuples(index=False):
        t[vers_id[o], vers_id[d]] = m
    return t


# --------------------------------------------------------------------------- #
# Partie A
# --------------------------------------------------------------------------- #
def test_m3_respecte_le_contrat_et_les_contraintes(entrees):
    nodes, upstream, params = entrees
    res = _resoudre(entrees)
    assert res["status"] == "optimal"
    check_outputs("m3", res["outputs"])

    bases = set(res["outputs"]["bases"]["base"])
    affect = res["outputs"]["affectation"]
    sites = nodes[nodes["type"] == "site"].set_index("site")
    zones = nodes[nodes["type"] == "zone"].set_index("zone")
    t = _temps(upstream, nodes)

    # Budget (M1)
    assert sites.loc[list(bases), "cout_fixe_base"].sum() <= upstream["budgets"]["B_bases"]
    # Chaque zone affectée une seule fois, à une base ouverte, en moins de T_max
    assert sorted(affect["zone"]) == sorted(zones.index)
    assert affect["base"].isin(bases).all()
    for z, b in affect.itertuples(index=False):
        assert t[z, b] <= params["T_max_min"]
    # Capacité logistique
    charge = affect.assign(q=affect["zone"].map(zones["demande_vivres_t"])).groupby("base")["q"].sum()
    for b, q in charge.items():
        assert q <= sites.at[b, "capacite_base"] * params["facteur_capacite"] + 1e-6
    # « Au moins 2 » bases pour les zones à risque élevé, quand c'est possible
    for z in zones.index[zones["risque"] >= params["seuil_risque_eleve"]]:
        a_portee = [s for s in sites.index if t.get((z, s), 1e9) <= params["T_max_min"]]
        assert sum(s in bases for s in a_portee) >= min(2, len(a_portee))


def test_m3_solution_optimale_connue(entrees):
    """Sur le mock : S02 (Z07), S06 (Z06) et S03 (Z08) sont obligatoires, et Z01
    demande une seconde base parmi S01/S05 -> S05 (78 kDT) est la moins chère."""
    res = _resoudre(entrees)
    assert sorted(res["outputs"]["bases"]["base"]) == ["S02", "S03", "S05", "S06"]
    assert res["kpis"]["cout_bases_dt"] == pytest.approx(298000.0)


def test_m3_budget_reduit_reste_realisable(entrees):
    """S3 : le budget ne permet plus la seconde base de Z01 ; la redondance manque
    mais chaque zone reste couverte."""
    res = _resoudre(entrees, upstream={"budgets": {"B_bases": 240000.0}})
    assert res["kpis"]["cout_bases_dt"] <= 240000.0
    assert res["kpis"]["zones_sans_redondance"] >= 1
    assert len(res["outputs"]["affectation"]) == 8
    # Ici la relaxation linéaire est fractionnaire : écart strictement positif
    assert res["kpis"]["ecart_relaxation_pct"] > 0


def test_m3_site_interdit(entrees):
    """S5 : un site de base interdit n'est jamais ouvert."""
    res = _resoudre(entrees, sites_interdits=["S02"])
    assert "S02" not in set(res["outputs"]["bases"]["base"])
    assert "S02" not in set(res["outputs"]["affectation"]["base"])


def test_m3_zone_isolee(entrees):
    """Une zone isolée par M8 est rattachée à la base ouverte la plus proche,
    hors modèle (accès nautique), et les sites de cette zone sont exclus."""
    res = _resoudre(entrees, upstream={"isolees": pd.DataFrame({"zone": ["Z07"]})})
    detail = res["tables"]["affectation"].set_index("zone")
    assert "nautique" in detail.at["Z07", "mode_acces"]
    assert res["kpis"]["zones_sans_route"] == 1
    check_outputs("m3", res["outputs"])


def test_m3_budget_insuffisant_message_clair(entrees):
    with pytest.raises(RuntimeError, match="B_bases"):
        _resoudre(entrees, upstream={"budgets": {"B_bases": 100000.0}})


def test_m3_sans_temps_m8(entrees):
    nodes, _, params = entrees
    with pytest.raises(ValueError, match="M8"):
        solve({"nodes": nodes}, {}, params)


def test_m3_upstream_range_par_module(entrees):
    """Le pipeline peut ranger l'amont par module : upstream["m8"]["temps"]."""
    nodes, up, params = entrees
    rangé = {"m8": {"temps": up["temps"], "isolees": up["isolees"]},
             "m2": {"couverture": up["couverture"]},
             "m1": {"budgets": up["budgets"]}}
    res = solve({"nodes": nodes}, rangé, params)
    assert sorted(res["outputs"]["bases"]["base"]) == ["S02", "S03", "S05", "S06"]


# --------------------------------------------------------------------------- #
# Partie B — Kruskal
# --------------------------------------------------------------------------- #
def _cout_nx(sommets, aretes):
    g = nx.Graph()
    g.add_nodes_from(sommets)
    g.add_weighted_edges_from(aretes)
    return nx.minimum_spanning_tree(g).size(weight="weight")


def test_kruskal_exemple_5_sommets():
    """Petit exemple du rapport (5 sommets)."""
    sommets = ["CC", "A", "B", "C", "D"]
    aretes = [("CC", "A", 4), ("CC", "B", 1), ("A", "B", 2), ("A", "C", 5),
              ("B", "C", 8), ("B", "D", 9), ("C", "D", 3), ("CC", "D", 7)]
    arbre, trace = kruskal(sommets, aretes)
    assert len(arbre) == 4
    assert sum(c for *_, c in arbre) == 1 + 2 + 3 + 5 == _cout_nx(sommets, aretes)
    assert [l["decision"] for l in trace] == ["retenue", "retenue", "retenue",
                                              "rejetée (cycle)", "retenue"]


@pytest.mark.parametrize("graine", range(20))
def test_kruskal_meme_cout_que_networkx(graine):
    rnd = random.Random(graine)
    n = rnd.randint(2, 12)
    sommets = [f"V{i}" for i in range(n)]
    aretes = [(sommets[i], sommets[j], rnd.randint(1, 50))
              for i in range(n) for j in range(i + 1, n)]
    arbre, _ = kruskal(sommets, aretes)
    assert len(arbre) == n - 1
    assert sum(c for *_, c in arbre) == pytest.approx(_cout_nx(sommets, aretes))


def test_kruskal_graphe_non_connexe():
    with pytest.raises(ValueError, match="connexe"):
        kruskal(["A", "B", "C"], [("A", "B", 1)])


def test_reseau_radio_m3_egal_networkx(entrees):
    """L'arbre radio du module a le même coût que networkx.minimum_spanning_tree."""
    res = _resoudre(entrees)
    aretes = res["tables"]["aretes_candidates"]
    sommets = res["tables"]["sommets_radio"]["sommet"].tolist()
    triplets = list(aretes[["base_a", "base_b", "cout_dt"]].itertuples(index=False, name=None))
    assert res["kpis"]["cout_radio_dt"] == pytest.approx(_cout_nx(sommets, triplets))
    assert len(res["outputs"]["liaisons_radio"]) == len(sommets) - 1
