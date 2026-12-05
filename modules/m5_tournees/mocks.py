"""Trajets provisoires pour le jeu routier de démonstration de M5."""

import networkx as nx
import pandas as pd


def construire_trajets_mock(
    roads: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[tuple[str, str], list[str]]]:
    """Renvoie les kilomètres et chemins des paires orientées accessibles.

    Les kilomètres suivent les chemins les plus rapides sur les routes ouvertes
    du mock, en respectant le sens de circulation de chaque tronçon.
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

    chemins = {
        (origine, destination): chemin
        for origine, destinations in nx.all_pairs_dijkstra_path(graphe, weight="temps_min")
        for destination, chemin in destinations.items()
        if origine != destination
    }
    distances = pd.DataFrame(
        [
            (origine, destination, nx.path_weight(graphe, chemin, "distance_km"))
            for (origine, destination), chemin in chemins.items()
        ],
        columns=["origine", "destination", "distance_km"],
    )
    return distances, chemins
