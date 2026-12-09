"""Jeu fictif de M5 et calcul des trajets à partir d'un réseau routier."""

from pathlib import Path

import networkx as nx
import pandas as pd

from core.loader import load_file


def charger_scenario_flotte_mock(dossier: Path) -> tuple[dict, dict]:
    """Prépare une flotte fictive pour la chaîne M8 → M3 → M5."""
    data = {
        "nodes": load_file(dossier / "nodes.csv"),
        "roads": load_file(dossier / "roads.csv"),
        "projets": load_file(dossier / "m1_projets.csv"),
        "flotte": load_file(dossier / "m5_flotte.csv"),
    }
    params = {
        "m8": {"routes_coupees": True, "paires_plne": 0},
        # Des capacités de stockage réduites font apparaître des livraisons partagées.
        "m3": {**load_file(dossier / "m3_params.json"), "facteur_capacite": 0.0002},
    }
    return data, params


def construire_trajets(
    roads: pd.DataFrame, noeuds: set[str] | None = None,
) -> tuple[pd.DataFrame, dict[tuple[str, str], list[str]]]:
    """Renvoie les kilomètres et chemins des paires orientées accessibles.

    Les kilomètres suivent les chemins les plus rapides sur les routes ouvertes
    du réseau, en respectant le sens de chaque tronçon. La recherche peut
    être limitée aux dépôts et points de livraison, avec les mêmes chemins.
    """
    graphe = nx.DiGraph()
    for route in roads.itertuples(index=False):
        if route.inondee:
            continue
        sens = [(route.origine, route.destination)]
        if route.bidirectionnel:
            sens.append((route.destination, route.origine))
        for origine, destination in sens:
            precedent = graphe.get_edge_data(origine, destination)
            if precedent is None or route.temps_min < precedent["temps_min"]:
                graphe.add_edge(
                    origine,
                    destination,
                    temps_min=route.temps_min,
                    distance_km=route.distance_km,
                )

    origines = graphe if noeuds is None else sorted(noeuds.intersection(graphe))
    chemins = {
        (origine, destination): chemin
        for origine in origines
        for destination, chemin in nx.single_source_dijkstra_path(
            graphe, origine, weight="temps_min",
        ).items()
        if origine != destination and (noeuds is None or destination in noeuds)
    }
    distances = pd.DataFrame(
        [
            (origine, destination, nx.path_weight(graphe, chemin, "distance_km"))
            for (origine, destination), chemin in chemins.items()
        ],
        columns=["origine", "destination", "distance_km"],
    )
    return distances, chemins


construire_trajets_mock = construire_trajets
