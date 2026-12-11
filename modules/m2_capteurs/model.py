import math
import numpy as np
import gurobipy as gp
from gurobipy import GRB
import pandas as pd

from core.contracts import check_outputs


# --------------------------------------------------------------------------- #
# Catalogues techniques des détecteurs hydrométéorologiques
# --------------------------------------------------------------------------- #
# Principe de détection : rayon nominal (km) et coût d'achat de base (DT).
MODES_DETECTION = {
    "sonde_ponctuelle": {"rayon_base": 6.5, "cout_base": 15000.0},
    "cable_lineaire": {"rayon_base": 8.2, "cout_base": 20000.0},
    "station_telemetrique": {"rayon_base": 9.5, "cout_base": 25000.0},
}

# Protocole de connectivité : coût additionnel par capteur (DT) et bonus/malus
# de fiabilité de transmission (facteur additif sur fiabilite_min).
PROTOCOLES_RESEAU = {
    "wifi_gsm": {"cout_add": 0.0, "delta_fiabilite": -0.08},
    "zigbee_mesh": {"cout_add": 1500.0, "delta_fiabilite": 0.0},
    "radio_lora": {"cout_add": 2500.0, "delta_fiabilite": +0.03},
}

# Sensibilité d'alerte : ajustement du délai (min), taux de fausses alertes et
# coût opérationnel de vérification par capteur (DT).
SENSIBILITES_ALERTE = {
    "haute": {
        "delai_ajustement_min": -10,
        "taux_fausses_alertes": 0.12,
        "cout_verification": 1000.0,
    },
    "equilibree": {
        "delai_ajustement_min": 0,
        "taux_fausses_alertes": 0.04,
        "cout_verification": 0.0,
    },
    "filtre": {
        "delai_ajustement_min": +10,
        "taux_fausses_alertes": 0.01,
        "cout_verification": 0.0,
    },
}

_MODE_DEFAUT = "sonde_ponctuelle"
_PROTOCOLE_DEFAUT = "radio_lora"
_SENSIBILITE_DEFAUT = "equilibree"


def _mode_detection(mode: str) -> dict:
    if mode not in MODES_DETECTION:
        mode = _MODE_DEFAUT
    return MODES_DETECTION[mode]


def _protocole_reseau(protocole: str) -> dict:
    if protocole not in PROTOCOLES_RESEAU:
        protocole = _PROTOCOLE_DEFAUT
    return PROTOCOLES_RESEAU[protocole]


def _sensibilite_alerte(valeur: str) -> dict:
    if valeur not in SENSIBILITES_ALERTE:
        valeur = _SENSIBILITE_DEFAUT
    return SENSIBILITES_ALERTE[valeur]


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

    # --- Catalogues techniques (défauts rétrocompatibles) -------------------
    mode_detection = params.get("mode_detection", _MODE_DEFAUT)
    fiche_mode = _mode_detection(mode_detection)

    protocole = params.get("protocole_reseau", _PROTOCOLE_DEFAUT)
    fiche_protocole = _protocole_reseau(protocole)

    sensibilite = params.get("sensibilite_alerte", _SENSIBILITE_DEFAUT)
    fiche_sensibilite = _sensibilite_alerte(sensibilite)

    # cout_capteur_defaut_dt : priorité au paramètre explicite, sinon cout_base du mode.
    params.setdefault("cout_capteur_defaut_dt", fiche_mode["cout_base"])

    # rayon_nominal : priorité au rayon_km explicite, sinon rayon_base du mode.
    rayon_nominal = float(params.get("rayon_km", fiche_mode["rayon_base"]))

    # --- Fiabilité effective (bonus/malus du protocole de connectivité) -----
    fiabilite_min = float(params.get("fiabilite_min", 0.85))
    fiabilite_min = max(0.0, min(1.0, fiabilite_min))
    fiabilite_effective = fiabilite_min + float(fiche_protocole["delta_fiabilite"])
    fiabilite_effective = max(0.0, min(1.0, fiabilite_effective))
    rayon_effectif_km = rayon_nominal * (1.0 - 0.30 * max(0.0, fiabilite_effective - 0.80))

    # --- Délai de détection des zones couvertes -----------------------------
    frequence_min = float(params.get("frequence_min", 15.0))
    delai_base_h = round((frequence_min + 15.0) / 60.0, 2)
    delai_h = delai_base_h + fiche_sensibilite["delai_ajustement_min"] / 60.0
    delai_h = max(0.15, round(delai_h, 2))
    h_couverte = float(
        params.get("heure_detection_couverte_h", delai_h)
    )
    h_non_couverte = float(params.get("heure_detection_non_couverte_h", 4.0))

    # --- Coûts : entretien batteries & autonomie ----------------------------
    taux_maintenance_pct = float(params.get("taux_maintenance_pct", 10.0))
    autonomie_min_h = float(params.get("autonomie_min_h", 48.0))
    autonomie_min_h = max(24.0, min(168.0, autonomie_min_h))
    tranches_batterie = max(0, int((autonomie_min_h - 48.0) // 24.0))
    facteur_batterie = 1.0 + 0.05 * tranches_batterie

    # --- Redondance zones critiques -----------------------------------------
    redondance_critique = bool(params.get("redondance_critique", False))
    seuil_risque_critique = float(params.get("seuil_risque_critique", 0.8))

    df_zones, df_sites = _prepare_zones_and_sites(data, params)

    # 1. Récupération du budget
    if upstream and "budgets" in upstream and "B_capteurs" in upstream["budgets"]:
        budget_max = float(upstream["budgets"]["B_capteurs"])
    else:
        budget_max = float(params.get("B_capteurs", 100000.0))

    p_max = params.get("P_max", None)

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

    # Risque de chaque zone (pour la redondance sur zones critiques)
    risques = {}
    if "risque" in df_zones.columns:
        risques = dict(zip(df_zones["zone"], df_zones["risque"].astype(float)))

    # Coûts unitaires par site.
    # cout_achat_j = cout_dt du site (donnée réelle) ; le cout_base du catalogue
    # sert de défaut quand le site n'en renseigne pas (géré dans _prepare_zones_and_sites).
    couts_achat = dict(zip(df_sites["site"], df_sites["cout_dt"].astype(float)))
    cout_protocole = float(fiche_protocole["cout_add"])
    cout_verification = float(fiche_sensibilite["cout_verification"])

    couts_unitaire = {
        j: float(couts_achat[j]) + cout_protocole + cout_verification for j in sites
    }
    couts_totaux = {
        j: float(couts_unitaire[j]) * (1.0 + taux_maintenance_pct / 100.0) * facteur_batterie
        for j in sites
    }

    # 2. Construction vectorisée des ensembles de couverture N_i
    #    N_i = {j in J | dist(i, j) <= rayon_effectif_km}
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

        z_idx, s_idx = np.where(dist_km <= rayon_effectif_km)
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
        gp.quicksum(couts_totaux[j] * x[j] for j in sites) <= budget_max,
        name="budget_capteurs",
    )

    if p_max is not None:
        modele.addConstr(
            gp.quicksum(x[j] for j in sites) <= int(p_max),
            name="nombre_max_capteurs",
        )

    # Redondance sur zones critiques : une zone couverte à haut risque doit
    # être couverte par au moins 2 capteurs distincts.
    if redondance_critique:
        for i in zones:
            if couverture_sites[i] and risques.get(i, 0.0) >= seuil_risque_critique:
                modele.addConstr(
                    gp.quicksum(x[j] for j in couverture_sites[i]) >= 2 * y[i],
                    name=f"redondance_critique_{i}",
                )

    # 4. Résolution
    modele.optimize()

    if modele.Status != GRB.OPTIMAL:
        raise RuntimeError(f"M2 n'a pas trouvé de solution optimale (statut Gurobi: {modele.Status})")

    # 5. Extraction des résultats conformes à core/contracts.py
    sites_choisis = [j for j in sites if x[j].X > 0.5]
    df_capteurs_out = pd.DataFrame({"site": sites_choisis})

    lignes_couverture = []
    nb_zones_double_couvertes = 0
    for i in zones:
        est_couverte = 1 if y[i].X > 0.5 else 0
        heure_det = h_couverte if est_couverte == 1 else h_non_couverte
        lignes_couverture.append({
            "zone": i,
            "couverte": int(est_couverte),
            "heure_detection_h": float(heure_det),
        })
        if (
            est_couverte
            and redondance_critique
            and risques.get(i, 0.0) >= seuil_risque_critique
            and sum(float(x[j].X) for j in couverture_sites[i]) >= 2 - 1e-6
        ):
            nb_zones_double_couvertes += 1
    df_couverture_out = pd.DataFrame(lignes_couverture)

    outputs = {
        "capteurs": df_capteurs_out,
        "couverture": df_couverture_out,
    }

    check_outputs("m2", outputs)

    budget_utilise = sum(float(couts_totaux[j]) for j in sites_choisis)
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

    delai_detection_moyen_h = (
        round(float(df_couverture_out["heure_detection_h"].mean()), 2)
        if not df_couverture_out.empty
        else 0.0
    )
    nb_capteurs = len(sites_choisis)
    cout_unitaire_moyen_dt = (
        round(budget_utilise / nb_capteurs, 2) if nb_capteurs > 0 else 0.0
    )
    taux_fausses_alertes_pct = round(
        float(fiche_sensibilite["taux_fausses_alertes"]) * 100.0, 2
    )

    return {
        "status": "optimal",
        "objective": float(modele.ObjVal),
        "tables": {
            "capteurs": df_capteurs_out,
            "couverture": df_couverture_out,
            "details_sites": df_details_sites,
        },
        "kpis": {
            "nb_capteurs_installes": nb_capteurs,
            "nb_zones_couvertes": nb_zones_couvertes,
            "taux_couverture_zones_pct": taux_couverture_zones,
            "taux_couverture_pop_pct": taux_couverture_pop,
            "budget_utilise_dt": budget_utilise,
            "budget_restant_dt": round(budget_max - budget_utilise, 2),
            # Nouveaux KPIs techniques (spécification enrichie)
            "rayon_effectif_km": round(rayon_effectif_km, 2),
            "cout_unitaire_moyen_dt": cout_unitaire_moyen_dt,
            "taux_fausses_alertes_pct": taux_fausses_alertes_pct,
            "delai_detection_moyen_h": delai_detection_moyen_h,
            "nb_zones_double_couvertes": nb_zones_double_couvertes,
        },
        "outputs": outputs,
    }
