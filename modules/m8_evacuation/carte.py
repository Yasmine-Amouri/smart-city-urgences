"""Carte Folium de M8 (page 8) : routes inondées, zones isolées, trajet avant / après.

Pourquoi pas core/maps.py ? create_map relie les nœuds d'un chemin par des
lignes droites et ne connaît que les nœuds sélectionnés. Un chemin de M8 passe
par des carrefours hors du gouvernorat : il faut les positions de TOUS les
nœuds (data/base/nodes.csv complet) et le réseau routier pour le dessiner.
"""

from __future__ import annotations

from typing import Optional, Union

import folium
import pandas as pd

from modules.m8_evacuation.graphe import routes_a_couper

# Mêmes couleurs que le thème sombre (.streamlit/config.toml)
COULEUR_FOND = "#0d1c24"
COULEUR_ACCESSIBLE = "#5cc08a"
COULEUR_ISOLEE = "#ff6b6b"
COULEUR_APRES = "#ff4fa3"   # magenta : l'itinéraire, ce qui compte
COULEUR_AVANT = "#9aabb2"
COULEUR_EAU = "#3fa9d4"     # route inondée ralentie
COULEUR_COUPEE = "#e08a4a"  # route inondée coupée (le rouge est réservé aux zones isolées)
COULEUR_ROUTE = "#5d7480"
COULEUR_SITE = "#e4edef"
COULEUR_ABRI = "#e6c14f"    # évacuation zone -> abri le plus proche
MARGE_DEG = 0.05  # routes dessinées autour de la sélection (~5 km)

# Fond gris foncé sans clé d'API (CartoDB en demande une) : les données ressortent.
FOND = ("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/"
        "World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}")
FOND_ATTRIBUTION = "Fond © Esri, HERE, Garmin, © OpenStreetMap contributors"


def positions(nodes_complets: pd.DataFrame) -> dict[str, tuple[float, float]]:
    """node -> (lat, lon) pour tous les nœuds du réseau."""
    ok = nodes_complets.dropna(subset=["lat", "lon"])
    return {str(n): (float(la), float(lo)) for n, la, lo in ok[["node", "lat", "lon"]].itertuples(
        index=False)}


def _statut(ligne) -> str:
    if not ligne.isolee:
        return "accessible (aller et retour)"
    if not ligne.atteignable_depuis_centre and not ligne.peut_rejoindre_centre:
        return "ISOLÉE : ni aller ni retour"
    if not ligne.atteignable_depuis_centre:
        return "ISOLÉE : impossible d'y aller depuis le centre"
    return "ISOLÉE : impossible de revenir au centre"


def carte_evacuation(pos: dict, selection: pd.DataFrame, roads: pd.DataFrame,
                     accessibilite: pd.DataFrame, centre: str,
                     routes_coupees: Union[bool, pd.Series],
                     chemin_apres: Optional[list] = None, chemin_avant: Optional[list] = None,
                     afficher_routes: bool = True,
                     chemins_abris: Optional[list] = None) -> folium.Map:
    """Carte du réseau inondé.

    Args:
        pos: positions de tous les nœuds (voir positions()).
        selection: lieux sélectionnés (zones + sites du gouvernorat).
        roads: réseau routier complet.
        accessibilite: table "accessibilite" de M8 (zone, node, isolee, …).
        centre: nœud du centre de commandement.
        routes_coupees: True => toutes les routes inondées dessinées comme coupées ;
            ou un masque booléen aligné sur roads (graphe.routes_a_couper), pour
            montrer à la fois des routes coupées et des routes ralenties.
        chemin_apres / chemin_avant: listes de nœuds du trajet choisi.
        chemins_abris: listes de nœuds, une par zone, vers son abri le plus proche.
    """
    lats = [pos[n][0] for n in selection["node"] if n in pos]
    lons = [pos[n][1] for n in selection["node"] if n in pos]
    if not lats:
        raise ValueError("Aucun lieu sélectionné n'a de coordonnées.")
    lat0, lat1, lon0, lon1 = min(lats), max(lats), min(lons), max(lons)
    carte = folium.Map(location=[(lat0 + lat1) / 2, (lon0 + lon1) / 2], tiles=None)
    folium.TileLayer(FOND, attr=FOND_ATTRIBUTION, name="Fond de carte",
                     control=False).add_to(carte)

    # ---- Routes autour de la sélection --------------------------------------
    if afficher_routes:
        normales = folium.FeatureGroup(name="Routes", show=True)
        ralenties = folium.FeatureGroup(name="Routes inondées ralenties", show=True)
        coupees = folium.FeatureGroup(name="Routes inondées coupées", show=True)
        if isinstance(routes_coupees, pd.Series):
            masque = routes_coupees.reindex(roads.index, fill_value=False).to_numpy()
        else:
            masque = routes_a_couper(roads, bool(routes_coupees)).to_numpy()

        def dedans(p):
            return (lat0 - MARGE_DEG < p[0] < lat1 + MARGE_DEG
                    and lon0 - MARGE_DEG < p[1] < lon1 + MARGE_DEG)

        a_inondee = "inondee" in roads.columns
        for r, coupee in zip(roads.itertuples(index=False), masque):
            a, b = pos.get(r.origine), pos.get(r.destination)
            if a is None or b is None or not (dedans(a) or dedans(b)):
                continue
            if coupee:
                folium.PolyLine([a, b], color=COULEUR_COUPEE, weight=2, dash_array="5",
                                tooltip=f"{r.origine} — {r.destination} (inondée, coupée)"
                                ).add_to(coupees)
            elif a_inondee and int(r.inondee or 0) == 1:
                folium.PolyLine([a, b], color=COULEUR_EAU, weight=2.5,
                                tooltip=f"{r.origine} — {r.destination} (inondée, ralentie)"
                                ).add_to(ralenties)
            else:
                folium.PolyLine([a, b], color=COULEUR_ROUTE, weight=1, opacity=0.7).add_to(normales)
        normales.add_to(carte)
        ralenties.add_to(carte)
        coupees.add_to(carte)

    # ---- Évacuation de chaque zone vers son abri ------------------------------
    if chemins_abris:
        groupe = folium.FeatureGroup(name="Évacuation vers les abris", show=True)
        for chemin in chemins_abris:
            points = [pos[n] for n in chemin if n in pos]
            if len(points) > 1:
                folium.PolyLine(points, color=COULEUR_ABRI, weight=3, opacity=0.85,
                                tooltip=f"{chemin[0]} → abri {chemin[-1]}").add_to(groupe)
        groupe.add_to(carte)

    # ---- Trajet choisi -------------------------------------------------------
    for chemin, nom, couleur, style in [
        (chemin_avant, "Trajet avant inondation", COULEUR_AVANT, {"dash_array": "8"}),
        (chemin_apres, "Trajet après inondation", COULEUR_APRES, {}),
    ]:
        if chemin and len(chemin) > 1:
            groupe = folium.FeatureGroup(name=nom, show=True)
            points = [pos[n] for n in chemin if n in pos]
            # liseré sombre dessous : le trait se détache des routes qu'il recouvre
            folium.PolyLine(points, color=COULEUR_FOND, weight=9, opacity=0.9).add_to(groupe)
            folium.PolyLine(points, color=couleur, weight=5, opacity=0.95, tooltip=nom,
                            **style).add_to(groupe)
            groupe.add_to(carte)

    # ---- Zones, sites, centre ------------------------------------------------
    lieux = folium.FeatureGroup(name="Zones et sites", show=True)
    acces = accessibilite.set_index("node")
    for n in selection.itertuples(index=False):
        if n.node not in pos:
            continue
        if n.type == "site":
            folium.RegularPolygonMarker(pos[n.node], number_of_sides=4, radius=6, rotation=45,
                                        color=COULEUR_FOND, weight=1.5, fill=True,
                                        fill_color=COULEUR_SITE, fill_opacity=1,
                                        tooltip=f"{n.site} — {n.nom} (site)").add_to(lieux)
            continue
        ligne = acces.loc[n.node] if n.node in acces.index else None
        isolee = bool(ligne.isolee) if ligne is not None else False
        detail = f"{n.zone} — {n.nom}"
        if ligne is not None:
            detail += f" | {_statut(ligne)}"
        couleur = COULEUR_ISOLEE if isolee else COULEUR_ACCESSIBLE
        folium.CircleMarker(pos[n.node], radius=7, color=COULEUR_FOND, weight=1.5, fill=True,
                            fill_color=couleur, fill_opacity=1, tooltip=detail).add_to(lieux)
    lieux.add_to(carte)

    reperes = folium.FeatureGroup(name="Centre, origine, destination", show=True)
    if centre in pos:
        folium.Marker(pos[centre], tooltip=f"Centre de commandement ({centre})",
                      icon=folium.Icon(color="white", icon="star", icon_color=COULEUR_FOND,
                                       prefix="fa")).add_to(reperes)
    chemin = chemin_apres or chemin_avant
    if chemin:
        for n, nom, fond in [(chemin[0], "Origine", COULEUR_FOND),
                             (chemin[-1], "Destination", COULEUR_APRES)]:
            if n in pos:
                folium.CircleMarker(pos[n], radius=10, color=COULEUR_APRES, weight=3, fill=True,
                                    fill_color=fond, fill_opacity=1,
                                    tooltip=f"{nom} ({n})").add_to(reperes)
    reperes.add_to(carte)

    carte.fit_bounds([[lat0, lon0], [lat1, lon1]])
    folium.LayerControl(collapsed=False).add_to(carte)
    return carte
