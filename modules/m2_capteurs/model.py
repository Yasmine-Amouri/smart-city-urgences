import math
import numpy as np
import gurobipy as gp
from gurobipy import GRB
import pandas as pd

from core.contracts import check_outputs


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calcule la distance géographique en km entre deux points GPS."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _prepare_zones_and_sites(data: dict, params: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Accepte soit {'zones', 'sites'} (mocks), soit {'nodes'} (data/base Tunisie)."""
    if "zones" in data and "sites" in data:
        df_zones = data["zones"].copy()
        df_sites = data["sites"].copy()
    elif "nodes" in data:
        df_nodes = data["nodes"].copy()
        df_zones = df_nodes[df_nodes["type"] == "zone"].copy()
        df_sites = df_nodes[df_nodes["type"] == "site"].copy()
        if df_sites.empty:
            df_sites = df_zones.copy()
            df_sites["site"] = df_sites["node"]
    else:
        raise KeyError("Le dictionnaire 'data' doit contenir ('zones' et 'sites') ou 'nodes'.")

    if "cout_dt" not in df_sites.columns:
        cout_defaut = float(params.get("cout_capteur_defaut_dt", 15000.0))
        df_sites["cout_dt"] = cout_defaut

    # Échantillonnage prioritaire (population * risque) pour rester sous la limite de 2000 vars/contraintes Gurobi
    max_zones = int(params.get("max_zones", 450))
    max_sites = int(params.get("max_sites", 450))

    if len(df_zones) > max_zones:
        score = df_zones["population"].astype(float) * df_zones["risque"].astype(float)
        df_zones = df_zones.assign(_score=score).sort_values("_score", ascending=False).head(max_zones).drop(columns=["_score"])

    if len(df_sites) > max_sites:
        if "population" in df_sites.columns and "risque" in df_sites.columns:
            score_s = df_sites["population"].astype(float) * df_sites["risque"].astype(float)
            df_sites = df_sites.assign(_score=score_s).sort_values("_score", ascending=False).head(max_sites).drop(columns=["_score"])
        else:
            df_sites = df_sites.head(max_sites)

    return df_zones, df_sites


def solve(data: dict, upstream: dict, params: dict) -> dict:
    """Résout le problème de placement de capteurs (Couverture maximale PLNE)."""
    params = params or {}
    df_zones, df_sites = _prepare_zones_and_sites(data, params)

    # 1. Récupération du budget
    if upstream and "budgets" in upstream and "B_capteurs" in upstream["budgets"]:
        budget_max = float(upstream["budgets"]["B_capteurs"])
    else:
        budget_max = float(params.get("B_capteurs", 100000.0))

    rayon_km = float(params.get("rayon_km", 6.5))
    p_max = params.get("P_max", None)
    h_couverte = float(params.get("heure_detection_couverte_h", 0.5))
    h_non_couverte = float(params.get("heure_detection_non_couverte_h", 4.0))

    zones = df_zones["zone"].tolist()
    sites = df_sites["site"].tolist()

    # Poids w_i de chaque zone (population * niveau de risque, ou colonne 'poids' si fournie)
    if "poids" in df_zones.columns:
        poids = dict(zip(df_zones["zone"], df_zones["poids"]))
    else:
        poids = dict(
            zip(
                df_zones["zone"],
                df_zones["population"].astype(float) * df_zones["risque"].astype(float),
            )
        )

    couts = dict(zip(df_sites["site"], df_sites["cout_dt"].astype(float)))

    # 2. Construction vectorisée des ensembles de couverture N_i = {j in J | dist(i, j) <= rayon_km}
    couverture_sites = {z: [] for z in zones}
    if "couverture_matrice" in data and data["couverture_matrice"] is not None:
        df_cov = data["couverture_matrice"]
        for _, row in df_cov.iterrows():
            if int(row.get("couvre", 1)) == 1 and row["zone"] in couverture_sites:
                couverture_sites[row["zone"]].append(row["site"])
    elif len(zones) > 0 and len(sites) > 0:
        z_lat = np.radians(df_zones["lat"].astype(float).to_numpy())[:, None]
        z_lon = np.radians(df_zones["lon"].astype(float).to_numpy())[:, None]
        s_lat = np.radians(df_sites["lat"].astype(float).to_numpy())[None, :]
        s_lon = np.radians(df_sites["lon"].astype(float).to_numpy())[None, :]

        dlat = s_lat - z_lat
        dlon = s_lon - z_lon
        a = np.sin(dlat / 2.0) ** 2 + np.cos(z_lat) * np.cos(s_lat) * np.sin(dlon / 2.0) ** 2
        dist_km = 2.0 * 6371.0 * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))

        z_idx, s_idx = np.where(dist_km <= rayon_km)
        for zi, si in zip(z_idx, s_idx):
            couverture_sites[zones[zi]].append(sites[si])

    # 3. Création du modèle PLNE sous Gurobi
    modele = gp.Model("M2_Placement_Capteurs")
    modele.Params.OutputFlag = 0

    x = modele.addVars(sites, vtype=GRB.BINARY, name="x")
    y = modele.addVars(zones, vtype=GRB.BINARY, name="y")

    modele.setObjective(
        gp.quicksum(poids[i] * y[i] for i in zones),
        GRB.MAXIMIZE,
    )

    for i in zones:
        if couverture_sites[i]:
            modele.addConstr(
                gp.quicksum(x[j] for j in couverture_sites[i]) >= y[i],
                name=f"couverture_{i}",
            )
        else:
            modele.addConstr(y[i] == 0, name=f"inaccessible_{i}")

    modele.addConstr(
        gp.quicksum(couts[j] * x[j] for j in sites) <= budget_max,
        name="budget_capteurs",
    )

    if p_max is not None:
        modele.addConstr(
            gp.quicksum(x[j] for j in sites) <= int(p_max),
            name="nombre_max_capteurs",
        )

    # 4. Résolution
    modele.optimize()

    if modele.Status != GRB.OPTIMAL:
        raise RuntimeError(f"M2 n'a pas trouvé de solution optimale (statut Gurobi: {modele.Status})")

    # 5. Extraction des résultats conformes à core/contracts.py
    sites_choisis = [j for j in sites if x[j].X > 0.5]
    df_capteurs_out = pd.DataFrame({"site": sites_choisis})

    lignes_couverture = []
    for i in zones:
        est_couverte = 1 if y[i].X > 0.5 else 0
        heure_det = h_couverte if est_couverte == 1 else h_non_couverte
        lignes_couverture.append({
            "zone": i,
            "couverte": int(est_couverte),
            "heure_detection_h": float(heure_det),
        })
    df_couverture_out = pd.DataFrame(lignes_couverture)

    outputs = {
        "capteurs": df_capteurs_out,
        "couverture": df_couverture_out,
    }

    check_outputs("m2", outputs)

    budget_utilise = sum(float(couts[j]) for j in sites_choisis)
    nb_zones_couvertes = int(df_couverture_out["couverte"].sum())
    taux_couverture_zones = round((nb_zones_couvertes / len(zones)) * 100, 2) if zones else 0.0

    pop_totale = df_zones["population"].sum() if "population" in df_zones.columns else 0
    if pop_totale > 0:
        zones_ok = set(df_couverture_out.loc[df_couverture_out["couverte"] == 1, "zone"])
        pop_couverte = df_zones.loc[df_zones["zone"].isin(zones_ok), "population"].sum()
        taux_couverture_pop = round((pop_couverte / pop_totale) * 100, 2)
    else:
        taux_couverture_pop = taux_couverture_zones

    df_details_sites = df_sites[df_sites["site"].isin(sites_choisis)].copy()

    return {
        "status": "optimal",
        "objective": float(modele.ObjVal),
        "tables": {
            "capteurs": df_capteurs_out,
            "couverture": df_couverture_out,
            "details_sites": df_details_sites,
        },
        "kpis": {
            "nb_capteurs_installes": len(sites_choisis),
            "nb_zones_couvertes": nb_zones_couvertes,
            "taux_couverture_zones_pct": taux_couverture_zones,
            "taux_couverture_pop_pct": taux_couverture_pop,
            "budget_utilise_dt": budget_utilise,
            "budget_restant_dt": round(budget_max - budget_utilise, 2),
        },
        "outputs": outputs,
    }
