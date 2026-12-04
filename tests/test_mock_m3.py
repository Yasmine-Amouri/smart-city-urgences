"""Les mocks de sortie M3 (utilisés par M4, M5, M7 et les cartes) respectent le contrat."""

from pathlib import Path

import pandas as pd

from core.contracts import check_outputs

MOCKS = Path(__file__).resolve().parents[1] / "data" / "mocks"


def test_mock_m3():
    bases = pd.read_csv(MOCKS / "m3_bases.csv")
    affectation = pd.read_csv(MOCKS / "m3_affectation.csv")
    liaisons = pd.read_csv(MOCKS / "m3_liaisons_radio.csv")

    check_outputs("m3", {"bases": bases, "affectation": affectation,
                         "liaisons_radio": liaisons})

    nodes = pd.read_csv(MOCKS / "nodes.csv")
    # Les bases sont des sites candidats, et les zones affectées existent
    assert bases["base"].isin(nodes["site"].dropna()).all()
    assert affectation["zone"].is_unique
    assert affectation["zone"].isin(nodes["zone"]).all()
    assert affectation["base"].isin(bases["base"]).all()
    # Le réseau radio est un arbre sur bases + centre de commandement
    sommets = set(liaisons["base_a"]) | set(liaisons["base_b"])
    assert set(bases["base"]) <= sommets
    assert len(liaisons) == len(sommets) - 1
