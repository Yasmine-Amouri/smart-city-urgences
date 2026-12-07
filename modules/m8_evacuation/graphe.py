"""Construction du graphe routier inondé (M8).

Le graphe est un dictionnaire d'adjacence orienté :
    graphe[u][v] = (temps_min, distance_km)   pour chaque arc u -> v

On n'utilise pas networkx ici : les algorithmes de M8 (Dijkstra, BFS) sont
codés à la main sur ce dictionnaire. networkx sert seulement dans les tests,
pour vérifier nos résultats.

Inondation (fiche M8 du plan), mêmes paramètres que modules/m3_bases/temps.py :
- crue moyenne (S0, routes_coupees=False) : un arc inondé (inondee = 1) est
  ralenti, son temps est multiplié par facteur_inondation ;
- crue centennale (S1, routes_coupees=True) : un arc inondé est supprimé.
"""

from __future__ import annotations

import pandas as pd

Graphe = dict[str, dict[str, tuple[float, float]]]


def construire_graphe(roads: pd.DataFrame, facteur_inondation: float = 1.5,
                      routes_coupees: bool = False) -> Graphe:
    """Graphe orienté pondéré (temps en minutes, distance en km) après inondation.

    Une route bidirectionnelle donne deux arcs. Si deux routes relient les
    mêmes nœuds dans le même sens, on garde la plus rapide.
    """
    graphe: Graphe = {}
    a_inondee = "inondee" in roads.columns
    a_sens = "bidirectionnel" in roads.columns
    for r in roads.itertuples(index=False):
        graphe.setdefault(r.origine, {})
        graphe.setdefault(r.destination, {})
        inondee = a_inondee and int(r.inondee or 0) == 1
        if inondee and routes_coupees:
            continue
        temps = float(r.temps_min) * (facteur_inondation if inondee else 1.0)
        km = float(r.distance_km)
        sens = [(r.origine, r.destination)]
        if not a_sens or int(r.bidirectionnel or 0) == 1:
            sens.append((r.destination, r.origine))
        for u, v in sens:
            if v not in graphe[u] or graphe[u][v][0] > temps:
                graphe[u][v] = (temps, km)
    return graphe


def inverser(graphe: Graphe) -> Graphe:
    """Même graphe avec chaque arc retourné (u -> v devient v -> u).

    Un parcours depuis s dans le graphe inversé donne les nœuds qui peuvent
    REJOINDRE s dans le graphe d'origine.
    """
    inverse: Graphe = {u: {} for u in graphe}
    for u, voisins in graphe.items():
        for v, poids in voisins.items():
            inverse.setdefault(v, {})[u] = poids
    return inverse


def nombre_arcs(graphe: Graphe) -> int:
    return sum(len(voisins) for voisins in graphe.values())
