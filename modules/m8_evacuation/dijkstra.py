"""Plus courts chemins : algorithme de Dijkstra avec une file de priorité (heapq).

Principe : on fixe les nœuds un par un, toujours celui qui a le plus petit
temps provisoire. Comme tous les temps d'arc sont positifs, un nœud fixé a
déjà son temps définitif ; on « relâche » alors ses arcs sortants
(si passer par lui raccourcit le temps d'un voisin, on met ce voisin à jour).
"""

from __future__ import annotations

import heapq
from typing import Optional

from modules.m8_evacuation.graphe import Graphe


def dijkstra(graphe: Graphe, source: str
             ) -> tuple[dict[str, float], dict[str, float], dict[str, Optional[str]]]:
    """Temps minimal de source vers chaque nœud atteignable.

    Returns:
        temps : {nœud: temps minimal en minutes}
        km    : {nœud: longueur en km du chemin le plus RAPIDE}
        pred  : {nœud: nœud précédent sur ce chemin} (None pour la source)
        Un nœud absent des dictionnaires n'est pas atteignable.
    """
    temps = {source: 0.0}
    km = {source: 0.0}
    pred: dict[str, Optional[str]] = {source: None}
    fixes = set()
    file = [(0.0, source)]

    while file:
        t, u = heapq.heappop(file)
        if u in fixes:  # entrée périmée : u a déjà été fixé avec un temps plus petit
            continue
        fixes.add(u)
        for v, (duree, distance) in graphe.get(u, {}).items():
            nouveau = t + duree
            if v not in temps or nouveau < temps[v]:
                temps[v] = nouveau
                km[v] = km[u] + distance
                pred[v] = u
                heapq.heappush(file, (nouveau, v))
    return temps, km, pred


def reconstruire_chemin(pred: dict[str, Optional[str]], destination: str) -> list[str]:
    """Remonte les prédécesseurs : [source, ..., destination]. [] si inatteignable."""
    if destination not in pred:
        return []
    chemin = [destination]
    while pred[chemin[-1]] is not None:
        chemin.append(pred[chemin[-1]])
    return chemin[::-1]
