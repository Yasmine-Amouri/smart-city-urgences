"""Orchestrateur : enchaîne les 8 modules dans l'ordre du plan.

    M1 -> M8 -> M2 -> M3 -> M4 -> M6 -> M5 -> M7

Utilisation :
    from core.pipeline import run_pipeline, resume
    resultats = run_pipeline(gouvernorat="Tunis", params={"m3": {"T_max_min": 20}})
    resume(resultats)            # un tableau : module, statut, objectif, temps, erreur

En ligne de commande : python -m core.pipeline [gouvernorat]

Règles :
- Chaque module reçoit upstream sous deux formes à la fois :
  rangé par module (upstream["m1"]["budgets"]) et à plat (upstream["budgets"]).
  Les deux marchent parce que chaque nom de sortie est unique dans
  core/contracts.py (M2 lit la forme à plat, M3 et M5 acceptent les deux).
- Un module vide, ou qui plante, ne bloque pas la chaîne : son statut devient
  "non_implemente" ou "erreur" (avec le message), et les modules suivants
  tournent sans ses sorties.
- Par défaut, le pipeline charge le réseau géographique réel et le portefeuille
  synthétique M1 filtré sur les zones sélectionnées. Pour tester la ville fictive,
  fournir un ensemble cohérent de tables via data.
"""

from __future__ import annotations

import importlib
import json
import sys
import time
from pathlib import Path
from typing import Callable, Optional, Union

import pandas as pd

from core.loader import load_directory

RACINE = Path(__file__).resolve().parents[1]
BASE = RACINE / "data" / "base"
MOCKS = RACINE / "data" / "mocks"
SYNTHETIC = RACINE / "data" / "synthetic"

ORDRE = ["m1", "m8", "m2", "m3", "m4", "m6", "m5", "m7"]

MODULES = {
    "m1": "modules.m1_budget.model",
    "m2": "modules.m2_capteurs.model",
    "m3": "modules.m3_bases.model",
    "m4": "modules.m4_ordonnancement.model",
    "m5": "modules.m5_tournees.model",
    "m6": "modules.m6_energie.model",
    "m7": "modules.m7_recharge.model",
    "m8": "modules.m8_evacuation.model",
}

# Un solveur = la fonction solve d'un module, None si model.py n'en a pas encore,
# ou l'exception levée à l'import si model.py ne se charge pas.
Solveur = Union[Callable[[dict, dict, dict], dict], Exception, None]


# --------------------------------------------------------------------------- #
# Données et paramètres
# --------------------------------------------------------------------------- #
def _json(chemin: Path) -> dict:
    return json.loads(chemin.read_text(encoding="utf-8"))


def charger_donnees(gouvernorat: str = "Tunis") -> dict:
    """Tables communes de la ville, chargées une seule fois pour toute la chaîne.

    - nodes   : zones et sites du gouvernorat (filtre de core/loader.py).
    - roads   : réseau routier COMPLET. Le filtrer par gouvernorat découpe le
                graphe (voir modules/m3_bases/temps.py).
    - projets : portefeuille M1 synthétique associé aux mêmes zones retenues
                par le chargeur régional.
    - nodes_reseau : TOUS les nœuds du réseau (M8 lit leur risque pour décider
                quelles routes inondées couper, voir risque_coupure).
    """
    nodes = load_directory(BASE, gouvernorat=gouvernorat)["nodes"]
    projets = pd.read_csv(SYNTHETIC / "m1_projets.csv")
    zones = set(nodes.loc[nodes["type"] == "zone", "zone"].dropna().astype(str))
    projets = projets.loc[projets["zone"].astype(str).isin(zones)].copy()
    return {
        "nodes": nodes,
        "roads": pd.read_csv(BASE / "roads.csv"),
        "projets": projets,
        "nodes_reseau": pd.read_csv(BASE / "nodes.csv"),
    }


def params_par_defaut() -> dict:
    """Paramètres de chaque module. Un scénario n'écrase que ce qu'il précise."""
    return {
        "m1": _json(SYNTHETIC / "m1_budget.json"),
        "m8": {},
        "m2": _json(MOCKS / "m2_params.json"),
        # 30 min sur les données réelles, comme la page Bases (15 min = ville fictive).
        "m3": {"T_max_min": 30.0},
        "m4": {},
        "m6": {},
        # base et points sont choisis par _preparer_m5 s'ils ne sont pas donnés.
        "m5": {"vehicule": "V1", "capacite_t": 35.0, "kwh_par_km": 1.2},
        "m7": {},
    }


def fusionner_params(params: Optional[dict]) -> dict:
    """Paramètres d'un scénario complétés par les défauts, plus les règles de cohérence.

    Règle S5 (base de secours inondée) : un site interdit dans M3 est inondé,
    donc M8 ne doit plus y envoyer d'évacués. Si le scénario ne précise pas
    m8.sites_inondes, on y recopie m3.sites_interdits. Un scénario n'a ainsi
    qu'à écrire {"m3": {"sites_interdits": ["S0051"]}}.

    Utilisée par run_pipeline et par la page 8 (pour démarrer sur les mêmes
    paramètres que la chaîne lancée depuis l'accueil).
    """
    params = params or {}
    p = params_par_defaut()
    for module, valeurs in params.items():
        p[module] = {**p.get(module, {}), **valeurs}
    interdits = p.get("m3", {}).get("sites_interdits")
    if interdits and "sites_inondes" not in params.get("m8", {}):
        p["m8"] = {**p.get("m8", {}), "sites_inondes": list(interdits)}
    return p


_fusionner_params = fusionner_params  # ancien nom, gardé pour compatibilité


# --------------------------------------------------------------------------- #
# Préparations propres à un module
# --------------------------------------------------------------------------- #
def _preparer_m5(
    data: dict, upstream: dict, params: dict, resultats: dict
) -> tuple[dict, dict]:
    """Passe les kilomètres de M8 et prépare les livraisons de M5.

    Avec une flotte explicite, chaque lot de vivres vient du calcul de M3.
    Pour la démonstration à un camion, une base et au plus dix points sont
    choisis parmi les affectations de M3 si l'appelant ne les fournit pas.
    """
    temps = upstream.get("temps")
    colonnes = ["origine", "destination", "distance_km"]
    if not isinstance(temps, pd.DataFrame) or not set(colonnes).issubset(temps.columns):
        raise ValueError("M5 : il faut les distances de M8 (sortie temps, colonne distance_km).")
    donnees_m5 = {**data, "distances": temps[colonnes]}
    if "flotte" in data:
        lots = resultats.get("m3", {}).get("tables", {}).get("approvisionnement_exact")
        if not isinstance(lots, pd.DataFrame):
            raise ValueError(
                "M5 : il faut les quantités d'approvisionnement calculées par M3. "
                "Vérifiez le résultat de M3 et les colonnes demande_vivres_t et capacite_base."
            )
        donnees_m5["approvisionnement"] = lots
        return donnees_m5, params

    bases, affectation = upstream.get("bases"), upstream.get("affectation")
    if bases is None or affectation is None or bases.empty:
        raise ValueError("M5 : il faut les bases ouvertes et l'affectation de M3.")

    p = dict(params)
    p.setdefault("base", bases["base"].iloc[0])
    if "points" not in p:
        nodes = data["nodes"]
        zones_base = affectation.loc[affectation["base"] == p["base"], "zone"]
        candidates = nodes[(nodes["type"] == "zone") & nodes["zone"].isin(zones_base)]
        # Seulement les zones où le camion peut aller ET d'où il peut revenir :
        # en crue centennale, une zone affectée peut être coupée de sa base.
        depot = nodes.loc[(nodes["type"] == "site") & (nodes["site"] == p["base"]), "node"]
        if len(depot) == 1:
            paires = set(zip(temps["origine"], temps["destination"]))
            d = depot.iloc[0]
            candidates = candidates[[(d, n) in paires and (n, d) in paires
                                     for n in candidates["node"]]]
        points, charge = [], 0.0
        for node, demande in candidates.sort_values("demande_vivres_t")[
                ["node", "demande_vivres_t"]].itertuples(index=False):
            if charge + demande <= p["capacite_t"] and len(points) < 10:
                points.append(node)
                charge += demande
        if not points:
            raise ValueError(f"M5 : aucune zone de la base {p['base']} ne tient dans "
                             f"la capacité du véhicule ({p['capacite_t']} t).")
        p["points"] = points

    return donnees_m5, p


def _preparer_m7(
    data: dict, _upstream: dict, params: dict, _resultats: dict
) -> tuple[dict, dict]:
    """Passe la flotte de secours à M7. Les camions viennent de la sortie conso de M5."""
    donnees_m7 = dict(data)
    donnees_m7.pop("flotte", None)
    if "flotte_secours" in donnees_m7:
        donnees_m7["flotte"] = donnees_m7.pop("flotte_secours")
    return donnees_m7, params


PREPARATIONS = {"m5": _preparer_m5, "m7": _preparer_m7}


# --------------------------------------------------------------------------- #
# Exécution
# --------------------------------------------------------------------------- #
def _charger_solveur(chemin: str) -> Solveur:
    try:
        module = importlib.import_module(chemin)
    except Exception as erreur:  # un model.py cassé ne doit pas bloquer les autres
        return erreur
    return getattr(module, "solve", None)


def charger_solveurs() -> dict[str, Solveur]:
    return {m: _charger_solveur(chemin) for m, chemin in MODULES.items()}


def _echec(statut: str, message: str, debut: float) -> dict:
    return {"status": statut, "objective": None, "tables": {}, "kpis": {}, "outputs": {},
            "temps_s": round(time.perf_counter() - debut, 3), "erreur": message}


def _executer(
    module: str, solve: Solveur, data: dict, upstream: dict, params: dict, resultats: dict
) -> dict:
    debut = time.perf_counter()
    if solve is None:
        return _echec("non_implemente", f"{module} : model.py ne définit pas encore solve().",
                      debut)
    if isinstance(solve, Exception):
        return _echec("erreur", f"{module} : import impossible ({type(solve).__name__}: {solve})",
                      debut)
    try:
        d, p = data, params
        if module in PREPARATIONS:
            d, p = PREPARATIONS[module](data, upstream, params, resultats)
        resultat = dict(solve(d, dict(upstream), p))
    except Exception as erreur:
        return _echec("erreur", f"{type(erreur).__name__}: {erreur}", debut)
    resultat["temps_s"] = round(time.perf_counter() - debut, 3)
    resultat["erreur"] = None
    return resultat


def run_pipeline(data: Optional[dict] = None, params: Optional[dict] = None,
                 gouvernorat: str = "Tunis",
                 solveurs: Optional[dict[str, Solveur]] = None) -> dict[str, dict]:
    """Exécute la chaîne complète et renvoie {"m1": résultat, "m8": résultat, ...}.

    Args:
        data: tables communes ; chargées avec charger_donnees(gouvernorat) si absent.
              Ajouter une table "flotte" (vehicule, base, capacite_t, kwh_par_km)
              pour activer les tournées à plusieurs camions dans M5. La table
              optionnelle "flotte_secours" remplace les données de m7_flotte.csv
              pour M7 (type, nb_par_base, besoin_kwh, puissance_max_kw,
              periode_debut, periode_limite).
        params: {"m3": {"T_max_min": 20}, ...} ; complète params_par_defaut().
        gouvernorat: utilisé seulement si data n'est pas fourni.
        solveurs: pour les tests, remplace les vraies fonctions solve.

    Chaque résultat est un ModuleResult (core/contracts.py) avec en plus
    "temps_s" (durée en secondes) et "erreur" (message, ou None).
    """
    data = charger_donnees(gouvernorat) if data is None else data
    p = fusionner_params(params)
    if not p["m1"].get("zones_risque_eleve") and "nodes" in data:
        zones = data["nodes"]
        prioritaires = zones.loc[
            (zones["type"] == "zone")
            & (pd.to_numeric(zones["risque"], errors="coerce")
               >= p["m1"].get("seuil_risque_eleve", 9)),
            "zone",
        ]
        p["m1"]["zones_risque_eleve"] = prioritaires.dropna().astype(str).tolist()
    solveurs = charger_solveurs() if solveurs is None else solveurs

    upstream: dict = {}
    resultats: dict[str, dict] = {}
    for module in ORDRE:
        res = _executer(module, solveurs.get(module), data, upstream, p.get(module, {}), resultats)
        resultats[module] = res
        sorties = res.get("outputs") or {}
        if not sorties:
            continue
        upstream[module] = sorties
        for nom, valeur in sorties.items():
            if nom in upstream:
                raise RuntimeError(f"La sortie '{nom}' de {module} existe déjà dans upstream : "
                                   "les noms de sortie doivent être uniques (core/contracts.py).")
            upstream[nom] = valeur
    return resultats


def resume(resultats: dict[str, dict]) -> pd.DataFrame:
    """Une ligne par module, dans l'ordre d'exécution (pour l'accueil et le tableau de bord)."""
    return pd.DataFrame([
        {"module": m, "statut": r["status"], "objectif": r.get("objective"),
         "temps_s": r.get("temps_s"), "erreur": r.get("erreur")}
        for m, r in resultats.items()
    ])


if __name__ == "__main__":
    gouv = sys.argv[1] if len(sys.argv) > 1 else "Tunis"
    with pd.option_context("display.max_colwidth", 90, "display.width", 200):
        print(resume(run_pipeline(gouvernorat=gouv)).to_string(index=False))
