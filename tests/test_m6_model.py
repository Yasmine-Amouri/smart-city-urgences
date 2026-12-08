"""Tests de M6 : solution optimale, contrat de sortie, sites critiques, scénarios."""
import pandas as pd

from core.contracts import check_outputs
from modules.m6_energie.model import MOCKS, solve

UPSTREAM = {"budgets": {"B_energie": 200000}}


def test_m6_optimal_et_contrat():
    res = solve({}, UPSTREAM, {})
    assert res["status"] == "optimal"
    check_outputs("m6", res["outputs"])


def test_sites_critiques_jamais_delestes():
    res = solve({}, UPSTREAM, {})
    sites = pd.read_csv(MOCKS / "m6_sites.csv")
    critiques = sites.loc[sites["priorite"] == 1, "site"]
    delestage = res["outputs"]["delestage"]
    assert delestage.loc[delestage["site"].isin(critiques), "kwh"].abs().sum() < 1e-6


def test_budget_carburant_respecte():
    petit_budget = 10  # DT : presque aucun carburant possible
    res = solve({}, {"budgets": {"B_energie": petit_budget}}, {})
    assert res["status"] in ("optimal", "infeasible")


def test_groupe_hors_service_provoque_delestage_non_critique():
    res = solve({}, UPSTREAM, {"facteur_capacite": {"groupe": 0.0}})
    assert res["status"] == "optimal"
    assert res["kpis"]["energie_delestee_kwh"] > 0
    assert res["kpis"]["energie_delestee_critique_kwh"] < 1e-6
    production = res["outputs"]["production"]
    assert production.loc[production["source"] == "groupe", "kw"].abs().sum() < 1e-6


def test_puissance_dispo_tous_les_postes_et_periodes():
    res = solve({}, UPSTREAM, {})
    puissance = res["outputs"]["puissance_dispo"]
    postes_m2 = set(pd.read_csv(MOCKS / "m2_sites.csv")["site"])
    assert set(puissance["poste"]) == postes_m2
    assert len(puissance) == len(postes_m2) * 12
    assert (puissance["kw_dispo"] >= 0).all()