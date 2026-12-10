"""Import de fichiers pour M8 (page 8) : lieux et routes fournis par l'utilisateur.

Vérifie les colonnes, convertit les types et complète les colonnes facultatives
par des valeurs neutres, en expliquant chaque choix. Les messages sont faits
pour être affichés tels quels dans l'IHM.
"""

from __future__ import annotations

import pandas as pd

COLONNES_NODES = ["node", "nom", "type", "zone", "population"]
COLONNES_ROADS = ["origine", "destination", "temps_min", "distance_km"]


def preparer_import(nodes: pd.DataFrame, roads: pd.DataFrame):
    """Vérifie et complète des fichiers importés. Renvoie (nodes, roads, erreurs, remarques).

    Colonnes obligatoires : COLONNES_NODES et COLONNES_ROADS. Facultatives :
    site, lat, lon, risque (nodes) ; inondee, bidirectionnel (roads).
    """
    erreurs, remarques = [], []
    nodes, roads = nodes.copy(), roads.copy()
    for col in ("node", "zone"):
        nodes[col] = nodes[col].astype(str).str.strip()
    nodes["type"] = nodes["type"].astype(str).str.strip().str.lower()
    for col in ("origine", "destination"):
        roads[col] = roads[col].astype(str).str.strip()
    if "site" not in nodes.columns:
        nodes["site"] = None
    nodes.loc[nodes["type"] != "site", "site"] = None
    nodes["population"] = pd.to_numeric(nodes["population"], errors="coerce").fillna(0)
    if "risque" not in nodes.columns:
        nodes["risque"] = 0
        remarques.append("pas de colonne « risque » : la crue centennale proposée (S1) ne "
                         "coupera aucune route.")
    if "inondee" not in roads.columns:
        roads["inondee"] = 0
        remarques.append("pas de colonne « inondee » : aucune route n'est touchée par l'eau.")
    if "bidirectionnel" not in roads.columns:
        roads["bidirectionnel"] = 1
        remarques.append("pas de colonne « bidirectionnel » : toutes les routes sont à "
                         "double sens.")
    if not {"lat", "lon"} <= set(nodes.columns):
        remarques.append("pas de colonnes « lat » et « lon » : pas de carte.")
    for col in ("temps_min", "distance_km"):
        roads[col] = pd.to_numeric(roads[col], errors="coerce")
        if roads[col].isna().any() or (roads[col] < 0).any():
            erreurs.append(f"routes : « {col} » doit être un nombre positif sur chaque ligne.")

    if (nodes["type"] == "zone").sum() == 0:
        erreurs.append("lieux : aucune ligne de type « zone » (le centre de commandement "
                       "est la zone la plus peuplée).")
    doublons = nodes.loc[nodes["node"].duplicated(), "node"].unique().tolist()
    if doublons:
        erreurs.append(f"lieux : identifiants « node » en double : {doublons[:5]}.")
    relies = set(roads["origine"]) | set(roads["destination"])
    if not relies & set(nodes["node"]):
        erreurs.append("aucune route ne touche un lieu du fichier des lieux : vérifiez que "
                       "« origine » et « destination » utilisent les mêmes identifiants que "
                       "« node ».")
    return nodes, roads, erreurs, remarques
