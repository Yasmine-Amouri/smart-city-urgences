"""Validation des entrées communes aux deux modèles de tournées M5."""

import math

import pandas as pd

from core.loader import validate_columns


def verifier_reseau_importe(nodes: pd.DataFrame, roads: pd.DataFrame, bases: pd.DataFrame):
    """Vérifie les références du réseau importé et convertit les valeurs numériques."""
    nodes, roads = nodes.copy(), roads.copy()
    zones = nodes.loc[nodes["type"].eq("zone"), "zone"]
    sites = nodes.loc[nodes["type"].eq("site"), "site"]
    for nom, codes in (("node", nodes["node"]), ("zone", zones), ("site", sites)):
        if codes.empty or codes.duplicated().any() or not codes.map(
            lambda code: isinstance(code, str) and bool(code.strip()) and code != "*"
        ).all():
            raise ValueError(f"M5 : « {nom} » doit contenir des identifiants distincts et renseignés.")

    if bases.empty or bases["base"].duplicated().any() or not bases["base"].isin(sites).all():
        raise ValueError("M5 : chaque base ouverte doit correspondre à un site distinct de nodes.")
    if roads.empty or not roads[["origine", "destination"]].isin(nodes["node"].tolist()).all().all():
        raise ValueError("M5 : chaque route doit relier des identifiants node présents dans nodes.")

    for nom, limite in (("lat", 90), ("lon", 180)):
        nodes[nom] = pd.to_numeric(nodes[nom], errors="coerce")
        if not nodes[nom].between(-limite, limite).fillna(False).all():
            raise ValueError(f"M5 : « {nom} » doit être une coordonnée numérique valide.")
    if "population" in nodes.columns:
        nodes["population"] = pd.to_numeric(nodes["population"], errors="coerce")
    for nom in ("temps_min", "distance_km"):
        roads[nom] = pd.to_numeric(roads[nom], errors="coerce")
        if not roads[nom].between(0, math.inf, inclusive="left").fillna(False).all():
            raise ValueError(f"M5 : « {nom} » doit être un nombre fini et positif ou nul.")
    for nom in ("inondee", "bidirectionnel"):
        roads[nom] = pd.to_numeric(roads[nom], errors="coerce")
        if not roads[nom].isin([0, 1]).all():
            raise ValueError(f"M5 : « {nom} » doit valoir 0 ou 1 pour chaque route.")
    return nodes, roads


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
