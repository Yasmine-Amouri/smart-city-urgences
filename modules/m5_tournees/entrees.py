"""Validation des entrées communes aux deux modèles de tournées M5."""

import math

import pandas as pd

from core.loader import validate_columns


def nombre_non_negatif(valeur, libelle: str) -> float:
    try:
        nombre = float(valeur)
    except (TypeError, ValueError) as erreur:
        raise ValueError(f"M5 : {libelle} doit être un nombre fini et positif ou nul.") from erreur
    if not math.isfinite(nombre) or nombre < 0:
        raise ValueError(f"M5 : {libelle} doit être un nombre fini et positif ou nul.")
    return nombre


def distances_utiles(
    table: pd.DataFrame, noeuds: list[str] | set[str]
) -> dict[tuple[str, str], float]:
    validate_columns(table, ["origine", "destination", "distance_km"], "distances")
    paires = table.loc[
        table["origine"].isin(noeuds)
        & table["destination"].isin(noeuds)
        & table["origine"].ne(table["destination"]),
        ["origine", "destination", "distance_km"],
    ]
    if paires.duplicated(["origine", "destination"]).any():
        raise ValueError("M5 : plusieurs distances existent pour une même paire orientée.")
    return {
        (origine, destination): nombre_non_negatif(distance, f"la distance {origine} → {destination}")
        for origine, destination, distance in paires.itertuples(index=False, name=None)
    }


def bases_ouvertes(upstream: dict) -> set[str]:
    bases = upstream.get("m3", {}).get("bases", upstream.get("bases"))
    if bases is None:
        raise ValueError("M5 : la liste des bases ouvertes de M3 est absente.")
    validate_columns(bases, ["base"], "bases")
    return set(bases["base"].dropna())


def noeud_depot(nodes: pd.DataFrame, base: str) -> str:
    depots = nodes.loc[nodes["type"].eq("site") & nodes["site"].eq(base), "node"]
    depot = depots.iloc[0] if len(depots) == 1 else None
    if not isinstance(depot, str) or not depot.strip() or depot == "*":
        raise ValueError(f"M5 : la base {base} doit correspondre à un seul nœud du réseau.")
    return depot
