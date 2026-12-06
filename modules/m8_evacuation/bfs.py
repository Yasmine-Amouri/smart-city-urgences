"""Connexité : parcours en largeur (BFS) avec une file (collections.deque).

On part d'un nœud, on visite tous ses voisins, puis les voisins des voisins,
etc. Les nœuds jamais visités ne sont pas reliés au départ par la route.
Les temps de trajet ne comptent pas ici : seule l'existence d'un chemin compte.
"""

from __future__ import annotations

from collections import deque

from modules.m8_evacuation.graphe import Graphe


def bfs(graphe: Graphe, depart: str) -> set[str]:
    """Ensemble des nœuds atteignables depuis depart (depart compris)."""
    if depart not in graphe:
        return set()
    visites = {depart}
    file = deque([depart])
    while file:
        u = file.popleft()
        for v in graphe[u]:
            if v not in visites:
                visites.add(v)
                file.append(v)
    return visites
