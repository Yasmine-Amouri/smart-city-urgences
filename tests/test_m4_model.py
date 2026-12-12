"""Tests M4 — ordonnancement des interventions (PLM)."""

import sys
from pathlib import Path

import pandas as pd
import pytest

RACINE = Path(__file__).resolve().parents[1]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from core.contracts import check_outputs  # noqa: E402
from modules.m4_ordonnancement.model import construire_instance, solve  # noqa: E402

MOCKS = RACINE / "data" / "mocks"
TOL = 1e-6


@pytest.fixture(scope="module")
def entrees():
    data = {"nodes": pd.read_csv(MOCKS / "nodes.csv")}
    upstream = {
        "temps": pd.read_csv(MOCKS / "m8_temps.csv"),
        "isolees": pd.read_csv(MOCKS / "m8_isolees.csv"),
        "couverture": pd.read_csv(MOCKS / "m2_couverture.csv"),
        "bases": pd.read_csv(MOCKS / "m3_bases.csv"),
    }
    return data, upstream


def _resoudre(entrees, upstream=None, **params):
    data, up = entrees
    return solve(data, {**up, **(upstream or {})}, {"time_limit_s": 20, **params})


def _verifier_planning(res):
    """Vérifie les propriétés qui définissent un planning valide."""
    planning = res["outputs"]["planning"]
    detail = res["tables"]["interventions"].set_index("intervention")
    # une ligne par intervention, chacune confiée à une seule équipe
    assert planning["intervention"].is_unique
    # jamais de début avant la détection, retard cohérent avec l'échéance
    for ligne in planning.itertuples():
        assert ligne.debut_h >= detail.at[ligne.intervention, "detection_h"] - TOL
        assert ligne.fin_h > ligne.debut_h
        attendu = max(0.0, ligne.fin_h - detail.at[ligne.intervention, "echeance_h"])
        assert ligne.retard_h == pytest.approx(attendu, abs=1e-3)
    # pas de chevauchement sur une même équipe
    for _, g in planning.groupby("equipe"):
        g = g.sort_values("debut_h")
        assert (g["debut_h"].values[1:] >= g["fin_h"].values[:-1] - TOL).all()


def test_contrat_et_statut(entrees):
    #La sortie a-t-elle les bonnes colonnes, avec une solution trouvée
    res = _resoudre(entrees)
    assert res["status"] in ("optimal", "time_limit")
    check_outputs("m4", res["outputs"])
    assert set(res["outputs"]["planning"].columns) == {
        "intervention", "equipe", "debut_h", "fin_h", "retard_h"}
    assert res["objective"] is not None and res["objective"] >= 0


def test_planning_valide(entrees):
    _verifier_planning(_resoudre(entrees))


def test_objectif_est_le_retard_pondere(entrees):
    #L'objectif vaut-il bien la somme des priorité × retard
    res = _resoudre(entrees)
    poids = res["tables"]["interventions"].set_index("intervention")["priorite"]
    planning = res["outputs"]["planning"]
    attendu = sum(poids[l.intervention] * l.retard_h for l in planning.itertuples())
    assert res["objective"] == pytest.approx(attendu, abs=1e-3)
    assert res["kpis"]["retard_total_pondere"] == pytest.approx(attendu, abs=1e-3)


def test_une_seule_equipe_competente_zone_isolee(entrees):
    """Une zone isolée n'est confiée qu'à une équipe nautique."""
    zone = "Z02"
    res = _resoudre(entrees, upstream={"isolees": pd.DataFrame({"zone": [zone]})})
    _verifier_planning(res)
    nautiques = set(res["tables"]["equipes"].query("nautique == 1")["equipe"])
    detail = res["tables"]["interventions"].set_index("intervention")
    planning = res["outputs"]["planning"]
    isolees = detail.index[detail["zone_isolee"]]
    assert len(isolees) == 1
    assert planning.set_index("intervention").loc[isolees[0], "equipe"] in nautiques


def test_sans_equipe_nautique_zone_isolee_non_traitee(entrees):
    #Sans équipe nautique, la zone est-elle signalée non traitée
    res = _resoudre(entrees, upstream={"isolees": pd.DataFrame({"zone": ["Z02"]})},
                    nb_nautiques=0)
    assert res["kpis"]["nb_non_traitees"] == 1
    assert list(res["tables"]["non_traitees"]["zone"]) == ["Z02"]
    _verifier_planning(res)
    check_outputs("m4", res["outputs"])


def test_aucune_intervention_traitable(entrees):
    """Si tout est isolé et sans équipe nautique, le planning est vide mais valide."""
    zones = entrees[0]["nodes"].query("type == 'zone'")["zone"]
    res = _resoudre(entrees, upstream={"isolees": pd.DataFrame({"zone": zones})},
                    nb_nautiques=0)
    assert res["status"] == "infeasible"
    assert res["outputs"]["planning"].empty
    check_outputs("m4", res["outputs"])


def test_detection_tardive_decale_le_debut(entrees):
    """Une zone détectée plus tard ne peut pas démarrer avant son heure de détection."""
    couv = entrees[1]["couverture"].copy()
    couv["heure_detection_h"] = 3.0
    res = _resoudre(entrees, upstream={"couverture": couv})
    _verifier_planning(res)
    assert (res["outputs"]["planning"]["debut_h"] >= 3.0 - TOL).all()


def test_facteur_interventions_s1(entrees):
    """S1 : +60 % d'interventions (plafonné par le nombre de zones du mock)."""
    base = construire_instance(*entrees[:1], entrees[1], {"nb_interventions": 5})
    s1 = construire_instance(*entrees[:1], entrees[1],
                            {"nb_interventions": 5, "facteur_interventions": 1.6})
    assert len(base["interventions"]) == 5
    assert len(s1["interventions"]) == 8


def test_moins_de_bases_plus_de_retard(entrees):
    """S5 : perdre des bases (points de depart des equipes d intervention) ne peut pas diminuer le retard (mêmes équipes)."""
    bases = entrees[1]["bases"]
    ref = _resoudre(entrees, nb_equipes=4)
    s5 = _resoudre(entrees, upstream={"bases": bases.iloc[:1]}, nb_equipes=4)
    _verifier_planning(s5)
    assert s5["objective"] >= ref["objective"] - 1e-6


def test_donnees_amont_manquantes(entrees):
    #S'il manque les temps ou les bases, l'erreur est-elle claire
    data, up = entrees
    sans_temps = {k: v for k, v in up.items() if k != "temps"}
    with pytest.raises(ValueError, match="temps"):
        solve(data, sans_temps, {})
    sans_bases = {k: v for k, v in up.items() if k != "bases"}
    with pytest.raises(ValueError, match="bases"):
        solve(data, sans_bases, {})


def test_upstream_range_par_module(entrees):
    """Le pipeline fournit upstream à plat ET rangé par module : les deux marchent."""
    data, up = entrees
    range_ = {"m8": {"temps": up["temps"], "isolees": up["isolees"]},
            "m2": {"couverture": up["couverture"]}, "m3": {"bases": up["bases"]}}
    res = solve(data, range_, {"time_limit_s": 20})
    _verifier_planning(res)
    
    
    """pour lancer a partir de la racine du proj:
    pytest -v -k "planning or zone or s1"   # une partie des tests
    pytest -v                               # tous les tests du projet"""