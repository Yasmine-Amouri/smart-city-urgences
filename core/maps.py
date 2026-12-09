"""Folium maps shared by the Smart City modules.

The map joins module outputs to the same ``nodes`` table used by the solve.
For M2, ``couverture.zone`` joins to ``nodes.zone`` and ``capteurs.site`` joins
to ``nodes.site``. This works with both the fictitious mocks (Z01/S01) and the
real-data extract (Z0001/S0001), as long as outputs and nodes come from the
same run.
"""

from __future__ import annotations

from html import escape
from typing import Optional

import folium
import pandas as pd


_ZONE_COLORS = {1: "#2e8b57", 0: "#d94841"}
_BASE_COLORS = ["blue", "darkblue", "purple", "orange", "darkgreen", "cadetblue", "darkpurple"]


def _texte_infobulle(texte: str) -> str:
    """Préserve le texte dans le fragment HTML et la chaîne JavaScript de Folium."""
    return escape(texte).replace("\\", "&#92;").replace("`", "&#96;").replace("${", "&#36;{")


def _require_columns(frame: Optional[pd.DataFrame], name: str, columns: set[str]) -> None:
    if frame is None:
        return
    missing = columns - set(frame.columns)
    if missing:
        raise ValueError(f"{name} is missing required columns: {sorted(missing)}")


def _id_positions(nodes: pd.DataFrame) -> dict[str, tuple[float, float]]:
    """Index map locations under graph, zone, and site identifiers."""
    positions: dict[str, tuple[float, float]] = {}
    for row in nodes.dropna(subset=["lat", "lon"]).itertuples(index=False):
        lat, lon = float(row.lat), float(row.lon)
        for col in ("node", "zone", "site"):
            value = getattr(row, col, None)
            if value is not None and not pd.isna(value) and str(value).strip():
                positions[str(value)] = (lat, lon)
    return positions


def create_map(
    nodes: pd.DataFrame,
    *,
    couverture: Optional[pd.DataFrame] = None,
    capteurs: Optional[pd.DataFrame] = None,
    bases: Optional[pd.DataFrame] = None,
    affectation: Optional[pd.DataFrame] = None,
    liaisons_radio: Optional[pd.DataFrame] = None,
    sommets_radio: Optional[pd.DataFrame] = None,
    sites_m3: Optional[pd.DataFrame] = None,
    tournees: Optional[pd.DataFrame] = None,
    stations: Optional[pd.DataFrame] = None,
    chemins: Optional[pd.DataFrame] = None,
    zoom_start: int = 7,
) -> folium.Map:
    """Build a layered map from locations and any available module outputs.

    ``nodes`` must contain ``type``, ``lat``, and ``lon``; zone/site identifier
    columns are used when present. Every result table is optional, so callers
    can display only the layers produced by the modules they ran.
    """
    _require_columns(nodes, "nodes", {"type", "lat", "lon"})
    _require_columns(couverture, "couverture", {"zone", "couverte"})
    _require_columns(capteurs, "capteurs", {"site"})
    _require_columns(bases, "bases", {"base"})
    _require_columns(affectation, "affectation", {"zone", "base"})
    _require_columns(liaisons_radio, "liaisons_radio", {"base_a", "base_b"})
    _require_columns(sommets_radio, "sommets_radio", {"sommet", "lat", "lon", "type"})
    _require_columns(sites_m3, "sites_m3", {"site", "ouverte", "interdit"})
    _require_columns(tournees, "tournees", {"vehicule", "base", "ordre", "point"})
    _require_columns(stations, "stations", {"site"})
    _require_columns(chemins, "chemins", {"chemin"})

    valid_nodes = nodes.dropna(subset=["lat", "lon"]).copy()
    if valid_nodes.empty:
        raise ValueError("nodes must contain at least one row with latitude and longitude")
    valid_nodes["lat"] = pd.to_numeric(valid_nodes["lat"], errors="coerce")
    valid_nodes["lon"] = pd.to_numeric(valid_nodes["lon"], errors="coerce")
    valid_nodes = valid_nodes.dropna(subset=["lat", "lon"])
    if valid_nodes.empty:
        raise ValueError("nodes has no valid numeric coordinates")

    center = [float(valid_nodes["lat"].mean()), float(valid_nodes["lon"].mean())]
    result = folium.Map(location=center, zoom_start=zoom_start, tiles="OpenStreetMap")
    positions = _id_positions(valid_nodes)
    if sommets_radio is not None:
        for row in sommets_radio.itertuples(index=False):
            positions[str(row.sommet)] = (float(row.lat), float(row.lon))

    coverage_by_zone: dict[str, int] = {}
    if couverture is not None:
        coverage_by_zone = {
            str(row.zone): int(row.couverte)
            for row in couverture.itertuples(index=False)
            if not pd.isna(row.couverte)
        }
    sensor_sites = set(capteurs["site"].dropna().astype(str)) if capteurs is not None else set()
    open_bases = set(bases["base"].dropna().astype(str)) if bases is not None else set()
    station_sites = set(stations["site"].dropna().astype(str)) if stations is not None else set()
    site_details = (sites_m3.set_index(sites_m3["site"].astype(str)).to_dict("index")
                    if sites_m3 is not None else {})
    base_colors = {base: _BASE_COLORS[i % len(_BASE_COLORS)]
                   for i, base in enumerate(sorted(open_bases))}

    zones_group = folium.FeatureGroup(name="Zones", show=True)
    sites_group = folium.FeatureGroup(name="Sites", show=True)
    for row in valid_nodes.itertuples(index=False):
        lat, lon = float(row.lat), float(row.lon)
        kind = str(row.type).lower()
        name = str(getattr(row, "nom", ""))
        if kind == "zone":
            zone_id = str(getattr(row, "zone", ""))
            status = coverage_by_zone.get(zone_id)
            color = _ZONE_COLORS.get(status, "#3388ff")
            detail = f"{zone_id} — {name}" if name else zone_id
            if status is not None:
                detail += " | couverte" if status else " | non couverte"
            population = getattr(row, "population", None)
            risk = getattr(row, "risque", None)
            if population is not None and not pd.isna(population):
                detail += f" | population {float(population):,.0f}"
            if risk is not None and not pd.isna(risk):
                detail += f" | risque {risk}"
            folium.CircleMarker(
                [lat, lon], radius=6, color=color, fill=True, fill_color=color,
                fill_opacity=0.85, tooltip=_texte_infobulle(detail),
            ).add_to(zones_group)
        elif kind == "site":
            site_id = str(getattr(row, "site", ""))
            chosen_sensor = site_id in sensor_sites
            chosen_base = site_id in open_bases
            chosen_station = site_id in station_sites
            details = site_details.get(site_id, {})
            forbidden = bool(details.get("interdit", False))
            if forbidden:
                color, icon = "red", "ban"
            elif chosen_base:
                color, icon = base_colors[site_id], "home"
            elif chosen_sensor:
                color, icon = "blue", "tower"
            elif chosen_station:
                color, icon = "green", "flash"
            else:
                color, icon = "lightgray", "map-marker"
            roles = [label for active, label in (
                (chosen_sensor, "capteur M2"), (chosen_base, "base M3"),
                (chosen_station, "station M7"),
            ) if active]
            detail = f"{site_id} — {name}" if name else site_id
            if roles:
                detail += " | " + ", ".join(roles)
            if forbidden:
                detail += " | interdit"
            cost = details.get("cout_fixe_dt")
            if cost is not None and not pd.isna(cost):
                detail += f" | {float(cost):,.0f} DT"
            folium.Marker(
                [lat, lon], tooltip=_texte_infobulle(detail),
                icon=folium.Icon(color=color, icon=icon, prefix="fa"),
            ).add_to(sites_group)
    zones_group.add_to(result)
    sites_group.add_to(result)

    if sommets_radio is not None:
        group = folium.FeatureGroup(name="Centre de commandement M3", show=True)
        centres = sommets_radio[sommets_radio["type"].astype(str).str.lower() == "centre"]
        for row in centres.itertuples(index=False):
            folium.Marker(
                [float(row.lat), float(row.lon)],
                tooltip=f"Centre de commandement ({row.sommet})",
                icon=folium.Icon(color="black", icon="star", prefix="fa"),
            ).add_to(group)
        group.add_to(result)

    if affectation is not None:
        group = folium.FeatureGroup(name="Affectations M3", show=True)
        for row in affectation.itertuples(index=False):
            zone, base = str(row.zone), str(row.base)
            if zone in positions and base in positions:
                folium.PolyLine(
                    [positions[zone], positions[base]],
                    color=base_colors.get(base, "#777777"), weight=2,
                    dash_array="6", tooltip=f"{zone} → {base}",
                ).add_to(group)
        group.add_to(result)

    if liaisons_radio is not None:
        group = folium.FeatureGroup(name="Liaisons radio M3", show=True)
        for row in liaisons_radio.itertuples(index=False):
            a, b = str(row.base_a), str(row.base_b)
            if a in positions and b in positions:
                label = f"{a} — {b}"
                cost = getattr(row, "cout_dt", None)
                if cost is not None and not pd.isna(cost):
                    label += f" | {float(cost):,.0f} DT"
                folium.PolyLine([positions[a], positions[b]], color="#222222",
                                weight=4, tooltip=label).add_to(group)
        group.add_to(result)

    if tournees is not None:
        group = folium.FeatureGroup(name="Tournées M5", show=True)
        # Les points M5 sont des nœuds routiers. Un code de zone ou de site peut leur ressembler.
        positions_tournees = dict(positions)
        if "node" in valid_nodes:
            positions_tournees.update(
                (str(row.node), (float(row.lat), float(row.lon)))
                for row in valid_nodes.itertuples(index=False) if not pd.isna(row.node)
            )
        ordered = tournees.sort_values(["vehicule", "base", "ordre"])
        for (vehicle, base), rows in ordered.groupby(["vehicule", "base"], sort=False):
            points = [positions_tournees[str(point)] for point in rows["point"]
                      if not pd.isna(point) and str(point) in positions_tournees]
            if len(points) > 1:
                libelle = _texte_infobulle(f"Tournée {vehicle} depuis {base}")
                folium.PolyLine(points, color=base_colors.get(str(base), "#ff7f0e"),
                                weight=3, tooltip=libelle).add_to(group)
        group.add_to(result)

    if chemins is not None:
        group = folium.FeatureGroup(name="Chemins M8", show=False)
        for row in chemins.itertuples(index=False):
            path = [part.strip() for part in str(row.chemin).split(">") if part.strip()]
            points = [positions[part] for part in path if part in positions]
            if len(points) > 1:
                folium.PolyLine(points, color="#555555", weight=2,
                                tooltip=" → ".join(path)).add_to(group)
        group.add_to(result)

    bounds = [[float(valid_nodes["lat"].min()), float(valid_nodes["lon"].min())],
              [float(valid_nodes["lat"].max()), float(valid_nodes["lon"].max())]]
    result.fit_bounds(bounds)
    folium.LayerControl(collapsed=False).add_to(result)
    return result
