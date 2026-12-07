"""Construction du graphe routier inondé (M8).

Le graphe est un dictionnaire d'adjacence orienté :
    graphe[u][v] = (temps_min, distance_km)   pour chaque arc u -> v

On n'utilise pas networkx ici : les algorithmes de M8 (Dijkstra, BFS) sont
codés à la main sur ce dictionnaire. networkx sert seulement dans les tests,
pour vérifier nos résultats.

Inondation (fiche M8 du plan : « le scénario supprime les arcs coupés et
multiplie le temps des arcs partiellement inondés ») :
- crue moyenne (S0) : un arc inondé (inondee = 1) est ralenti, son temps est
  multiplié par facteur_inondation ;
- routes_coupees=True : TOUS les arcs inondés sont supprimés (35 % du réseau,
  même convention que modules/m3_bases/temps.py) ;
- risque_coupure=r : un arc inondé est supprimé seulement si ses deux bouts ont
  un risque >= r ; les autres arcs inondés sont ralentis. Proposition pour S1
  (r = 10) : « plus de routes coupées » sans vider la ville.
"""

from __future__ import annotations

from typing import Optional

import pandas as pd

Graphe = dict[str, dict[str, tuple[float, float]]]


def routes_a_couper(roads: pd.DataFrame, routes_coupees: bool = False,
                    risque: Optional[dict] = None,
                    risque_coupure: Optional[float] = None) -> pd.Series:
    """Masque booléen des routes supprimées du graphe (même index que roads).

    Args:
        risque: node -> risque d'inondation (nodes.csv). Un nœud absent compte 0.
        risque_coupure: si donné, prime sur routes_coupees (voir le docstring du module).
    """
    if "inondee" not in roads.columns:
        return pd.Series(False, index=roads.index)
    inondee = roads["inondee"].fillna(0).astype(int) == 1
    if risque_coupure is None:
        return inondee & routes_coupees
    risque = risque or {}
    r_o = roads["origine"].map(risque).fillna(0)
    r_d = roads["destination"].map(risque).fillna(0)
    return inondee & (r_o >= risque_coupure) & (r_d >= risque_coupure)


def construire_graphe(roads: pd.DataFrame, facteur_inondation: float = 1.5,
                      routes_coupees: bool = False, risque: Optional[dict] = None,
                      risque_coupure: Optional[float] = None) -> Graphe:
    """Graphe orienté pondéré (temps en minutes, distance en km) après inondation.

    Une route bidirectionnelle donne deux arcs. Si deux routes relient les
    mêmes nœuds dans le même sens, on garde la plus rapide.
    """
    graphe: Graphe = {}
    a_inondee = "inondee" in roads.columns
    a_sens = "bidirectionnel" in roads.columns
    coupees = routes_a_couper(roads, routes_coupees, risque, risque_coupure).to_numpy()
    for r, coupee in zip(roads.itertuples(index=False), coupees):
        graphe.setdefault(r.origine, {})
        graphe.setdefault(r.destination, {})
        inondee = a_inondee and int(r.inondee or 0) == 1
        if coupee:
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
