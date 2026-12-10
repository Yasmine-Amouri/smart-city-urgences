"""Moteur de scénarios : applique S0 à S5 au pipeline et compare les résultats.
->tester différentes situations puis à les comparer.

Les JSON de data/scenarios/ disent QUOI change ; ce fichier dit COMMENT l'appliquer.

Format d'un scénario (data/scenarios/S1.json) :

    {
    "nom": "S1 — Crue centennale",
    "description": "...",
    "params":   {"m8": {"routes_coupees": true}, "m4": {"facteur_interventions": 1.6}},
    "facteurs": {"m1": {"B_total": 0.8}},     # optionnel : valeur par défaut x facteur
    "remarques": ["..."]                       # optionnel : limites connues
    }

- "params" remplace des paramètres, exactement comme params de run_pipeline.
- "facteurs" multiplie la valeur par défaut du pipeline (core.pipeline.params_par_defaut),
pour ne pas recopier un montant qui pourrait changer (ex. S3 : B_total x 0,8).
- Un module ou un paramètre inconnu du pipeline donne une erreur claire.

Utilisation :
    from core.scenarios import lancer_scenario, lancer_tous, comparer
    resultats = lancer_tous()              # {"S0": {...}, ..., "S5": {...}}
    tableau = comparer(resultats)          # une ligne par indicateur, une colonne par scénario
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Optional

import pandas as pd

from core.pipeline import MODULES, ORDRE, params_par_defaut, run_pipeline

RACINE = Path(__file__).resolve().parents[1]
DOSSIER = RACINE / "data" / "scenarios"
REFERENCE = "S0"
CLES_SCENARIO = {"nom", "description", "params", "facteurs", "remarques"}

# Indicateurs comparés : (libellé, module, clé dans result["kpis"], "objective" pour l'objectif).
# Ce sont ceux du plan (section 8) ; un indicateur absent d'un module donne une case vide.
INDICATEURS = [
    ("Réduction du risque (M1)", "m1", "reduction_risque_totale"),
    ("Budget utilisé (DT, M1)", "m1", "budget_utilise_dt"),
    ("Population couverte par les capteurs (%, M2)", "m2", "taux_couverture_pop_pct"),
    ("Zones isolées (M8)", "m8", "nb_zones_isolees"),
    ("Routes coupées (M8)", "m8", "nb_routes_coupees"),
    ("Temps moyen d'accès aux abris (min, M8)", "m8", "temps_moyen_abri_min"),
    ("Zones sans abri (M8)", "m8", "nb_zones_sans_abri"),
    ("Nombre de bases (M3)", "m3", "nb_bases"),
    ("Coût des bases (DT, M3)", "m3", "cout_bases_dt"),
    ("Temps de réponse moyen base→zone (min, M3)", "m3", "temps_moyen_min"),
    ("Temps de réponse maximal base→zone (min, M3)", "m3", "temps_max_min"),
    ("Vivres non livrés (t, M3)", "m3", "penurie_t"),
    ("Écart relaxation M3 (%)", "m3", "ecart_relaxation_pct"),
    ("Interventions (M4)", "m4", "nb_interventions"),
    ("Retard total pondéré (M4)", "m4", "retard_total_pondere"),
    ("Interventions en retard (M4)", "m4", "nb_en_retard"),
    ("Temps de réponse moyen d'intervention (h, M4)", "m4", "temps_reponse_moyen_h"),
    ("Temps de réponse maximal d'intervention (h, M4)", "m4", "temps_reponse_max_h"),
    ("Écart relaxation M4 (%)", "m4", "ecart_relaxation_pct"),
    ("Énergie délestée (kWh, M6)", "m6", "energie_delestee_kwh"),
    ("dont critique (kWh, M6)", "m6", "energie_delestee_critique_kwh"),
    ("Coût de l'énergie (DT, M6)", "m6", "cout_total_dt"),
    ("Distance des tournées (km, M5)", "m5", "distance_km"),
    ("Bornes installées (M7)", "m7", "nb_bornes"),
    ("Énergie non fournie aux véhicules (kWh, M7)", "m7", "energie_non_fournie_kwh"),
    ("Coût de la recharge (DT, M7)", "m7", "cout_total_dt"),
    ("Écart relaxation M7 (%)", "m7", "ecart_relaxation_pct"),
]


# --------------------------------------------------------------------------- #
# Lecture et validation
# --------------------------------------------------------------------------- #
def lister_scenarios() -> list[str]:
    """Noms des scénarios disponibles (S0, S1, ...), triés."""
    return sorted(p.stem for p in DOSSIER.glob("S*.json"))


def charger_scenario(nom: str, dossier: Optional[Path] = None) -> dict:
    """Lit et valide data/scenarios/<nom>.json ; renvoie le scénario complet.

    Un fichier vide ou {} est accepté (scénario sans modification).
    """
    chemin = (dossier or DOSSIER) / f"{nom}.json"
    if not chemin.exists():
        raise FileNotFoundError(f"Scénario '{nom}' introuvable : {chemin}. "
                                f"Disponibles : {lister_scenarios()}")
    brut = chemin.read_text(encoding="utf-8").strip()
    contenu = json.loads(brut) if brut else {}
    if not isinstance(contenu, dict):
        raise ValueError(f"{nom} : le JSON doit être un objet.")
    inconnues = set(contenu) - CLES_SCENARIO
    if inconnues:
        raise ValueError(f"{nom} : clés inconnues {sorted(inconnues)} "
                        f"(autorisées : {sorted(CLES_SCENARIO)}).")
    scenario = {"nom": contenu.get("nom", nom), "description": contenu.get("description", ""),
                "params": contenu.get("params", {}), "facteurs": contenu.get("facteurs", {}),
                "remarques": contenu.get("remarques", [])}
    for section in ("params", "facteurs"):
        for module, valeurs in scenario[section].items():
            if module not in MODULES:
                raise ValueError(f"{nom} / {section} : module inconnu '{module}' "
                                f"(attendus : {ORDRE}).")
            if not isinstance(valeurs, dict):
                raise ValueError(f"{nom} / {section} / {module} : un dictionnaire est attendu.")
    scenario["id"] = nom
    return scenario


# --------------------------------------------------------------------------- #
# Application d'un scénario aux paramètres
# --------------------------------------------------------------------------- #
def params_du_scenario(scenario: dict, extra: Optional[dict] = None) -> dict:
    """Paramètres à passer à run_pipeline(params=...) pour ce scénario.

    Ordre : valeurs de "params", puis "facteurs" (x valeur par défaut), puis `extra`
    (réglages de l'utilisateur, ex. une limite de temps), qui l'emporte toujours.
    """
    defauts = params_par_defaut()
    resultat: dict = {}
    for module, valeurs in scenario.get("params", {}).items():
        resultat[module] = copy.deepcopy(valeurs)
    for module, facteurs in scenario.get("facteurs", {}).items():
        for cle, facteur in facteurs.items():
            if cle not in defauts.get(module, {}):
                raise ValueError(f"{scenario.get('id', '?')} : pas de valeur par défaut pour "
                                f"{module}.{cle} ; utilisez \"params\" avec une valeur explicite.")
            resultat.setdefault(module, {})[cle] = defauts[module][cle] * float(facteur)
    for module, valeurs in (extra or {}).items():
        resultat.setdefault(module, {}).update(valeurs)
    return resultat


def modifications(scenario: dict) -> pd.DataFrame:
    """Ce qui change par rapport à S0, en tableau (module, paramètre, valeur) pour les pages."""
    lignes = []
    for module, valeurs in params_du_scenario(scenario).items():
        for cle, valeur in valeurs.items():
            lignes.append({"module": module, "paramètre": cle, "valeur": valeur})
    return pd.DataFrame(lignes, columns=["module", "paramètre", "valeur"])


# --------------------------------------------------------------------------- #
# Exécution et comparaison
# --------------------------------------------------------------------------- #
def lancer_scenario(nom: str, extra: Optional[dict] = None, **kwargs) -> dict[str, dict]:
    """Lance la chaîne complète pour un scénario ; kwargs va à run_pipeline
    (gouvernorat, data, solveurs)."""
    scenario = charger_scenario(nom)
    return run_pipeline(params=params_du_scenario(scenario, extra), **kwargs)


def lancer_tous(noms: Optional[list[str]] = None, extra: Optional[dict] = None,
                **kwargs) -> dict[str, dict[str, dict]]:
    """Lance plusieurs scénarios (tous par défaut) : {"S0": résultats, "S1": ...}.

    Les données communes sont chargées une seule fois et partagées.
    """
    noms = noms or lister_scenarios()
    if "data" not in kwargs:
        from core.pipeline import charger_donnees
        kwargs["data"] = charger_donnees(kwargs.pop("gouvernorat", "Tunis"))
    return {nom: lancer_scenario(nom, extra, **kwargs) for nom in noms}


def _valeur(resultats: dict, module: str, cle: str):
    res = resultats.get(module) or {}
    if res.get("status") in (None, "non_implemente", "erreur"):
        return None
    valeur = (res.get("kpis") or {}).get(cle)
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        return None
    return float(valeur)


def comparer(par_scenario: dict[str, dict[str, dict]]) -> pd.DataFrame:
    """Tableau des indicateurs : une ligne par indicateur, une colonne par scénario.

    Ajoute, pour chaque scénario autre que la référence, une colonne « Δ Sx » (écart à S0)
    quand S0 est présent.
    """
    noms = list(par_scenario)
    lignes = []
    for libelle, module, cle in INDICATEURS:
        ligne = {"Indicateur": libelle}
        for nom in noms:
            ligne[nom] = _valeur(par_scenario[nom], module, cle)
        if all(ligne[nom] is None for nom in noms):
            continue
        lignes.append(ligne)
    tableau = pd.DataFrame(lignes, columns=["Indicateur", *noms])
    if REFERENCE in noms:
        for nom in noms:
            if nom != REFERENCE:
                tableau[f"Δ {nom}"] = tableau[nom] - tableau[REFERENCE]
    return tableau


def statuts(par_scenario: dict[str, dict[str, dict]]) -> pd.DataFrame:
    """Statut de chaque module pour chaque scénario (pour repérer un module en erreur)."""
    return pd.DataFrame({nom: {m: r.get("status") for m, r in res.items()}
                        for nom, res in par_scenario.items()})
