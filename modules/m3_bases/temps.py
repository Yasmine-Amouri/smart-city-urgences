"""Temps de trajet de secours pour M3, quand la matrice de M8 n'est pas fournie.

Dans la chaîne (core/pipeline.py) et sur la page M3, les temps viennent de M8.
Ce module reste la « matrice des temps provisoire calculée avec networkx » du
plan : elle a permis de développer M3 avant M8 et sert encore si M3 tourne seul.
Elle est calculée uniquement pour les paires site candidat <-> zone utiles à M3.

Important : les plus courts chemins sont calculés sur le réseau routier COMPLET
(data/base/roads.csv non filtré), puis restreints aux nœuds sélectionnés. Si on
ne garde que les routes internes à un gouvernorat, le graphe se morcelle (les
carrefours intermédiaires disparaissent) et presque toutes les zones paraissent
isolées.

Inondation (plan, fiche M8) : « le scénario d'inondation supprime les arcs coupés
et multiplie le temps des arcs partiellement inondés ». Par défaut (crue moyenne,
S0), un arc `inondee = 1` est ralenti (temps × facteur_inondation) ; avec
`routes_coupees=True` (crue centennale, S1), il est supprimé.
"""

from __future__ import annotations

import networkx as nx
import pandas as pd


def graphe_routier(roads: pd.DataFrame, facteur_inondation: float = 1.5,
                   routes_coupees: bool = False) -> nx.DiGraph:
    """Graphe orienté pondéré par le temps (minutes) après inondation."""
    g = nx.DiGraph()
    for r in roads.itertuples(index=False):
        inondee = int(getattr(r, "inondee", 0) or 0) == 1
        if inondee and routes_coupees:
            continue
        poids = float(r.temps_min) * (facteur_inondation if inondee else 1.0)
        sens = [(r.origine, r.destination)]
        if int(getattr(r, "bidirectionnel", 1) or 0) == 1:
            sens.append((r.destination, r.origine))
        for a, b in sens:
            if not g.has_edge(a, b) or g[a][b]["weight"] > poids:
                g.add_edge(a, b, weight=poids)
    return g


def temps_provisoires(nodes: pd.DataFrame, roads: pd.DataFrame,
                      facteur_inondation: float = 1.5,
                      routes_coupees: bool = False) -> pd.DataFrame:
    """Temps site -> zone et zone -> site (colonnes du contrat M8 `temps`).

    Args:
        nodes: nœuds sélectionnés (zones et sites), ex. après filtre par gouvernorat.
        roads: réseau routier complet.

    Returns:
        DataFrame (origine, destination, temps_min) avec les identifiants de nœuds.
        Une paire absente = pas de route (zone isolée pour ce site).
    """
    g = graphe_routier(roads, facteur_inondation, routes_coupees)
    sites = nodes.loc[nodes["type"] == "site", "node"].tolist()
    zones = set(nodes.loc[nodes["type"] == "zone", "node"])
    inverse = g.reverse(copy=False)

    lignes = []
    for s in sites:
        if s not in g:
            continue
        aller = nx.single_source_dijkstra_path_length(g, s, weight="weight")
        retour = nx.single_source_dijkstra_path_length(inverse, s, weight="weight")
        for z in zones:
            if z in aller:
                lignes.append((s, z, float(aller[z])))
            if z in retour:
                lignes.append((z, s, float(retour[z])))
    return pd.DataFrame(lignes, columns=["origine", "destination", "temps_min"])
