import math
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


def solve(data: dict, upstream: dict, params: dict) -> dict:
    """Résout le problème de placement de capteurs (Couverture maximale PLNE).

    Args:
        data: Contient 'zones' (DataFrame) et 'sites' (DataFrame),
              et optionnellement 'couverture_matrice' (DataFrame).
        upstream: Contient les sorties de M1, notamment upstream['budgets']['B_capteurs'].
        params: Contient 'rayon_km', 'P_max' (optionnel), 'B_capteurs' (fallback),
                'heure_detection_couverte_h', 'heure_detection_non_couverte_h'.
    """
    df_zones = data["zones"].copy()
    df_sites = data["sites"].copy()

    # 1. Récupération du budget 
    if upstream and "budgets" in upstream and "B_capteurs" in upstream["budgets"]:
        budget_max = float(upstream["budgets"]["B_capteurs"])
    else:
        budget_max = float(params.get("B_capteurs", 100000.0))

    rayon_km = float(params.get("rayon_km", 3.0))
    p_max = params.get("P_max", None)  # Optionnel : nombre max de capteurs
    h_couverte = float(params.get("heure_detection_couverte_h", 0.5))
    h_non_couverte = float(params.get("heure_detection_non_couverte_h", 4.0))

    zones = df_zones["zone"].tolist()
    sites = df_sites["site"].tolist()

    # Poids w_i de chaque zone (population * niveau de risque, ou colonne 'poids' si fournie)
    if "poids" in df_zones.columns:
        poids = dict(zip(df_zones["zone"], df_zones["poids"]))
    else:
        poids = {
            row["zone"]: float(row["population"]) * float(row["risque"])
            for _, row in df_zones.iterrows()
        }

    couts = dict(zip(df_sites["site"], df_sites["cout_dt"]))

    # 2. Construction des ensembles de couverture N_i = {j in J | dist(i, j) <= rayon_km}
    couverture_sites = {z: [] for z in zones}
    if "couverture_matrice" in data and data["couverture_matrice"] is not None:
        df_cov = data["couverture_matrice"]
        for _, row in df_cov.iterrows():
            if int(row.get("couvre", 1)) == 1:
                couverture_sites[row["zone"]].append(row["site"])
    else:
        for _, z_row in df_zones.iterrows():
            for _, s_row in df_sites.iterrows():
                dist = _haversine_km(
                    float(z_row["lat"]),
                    float(z_row["lon"]),
                    float(s_row["lat"]),
                    float(s_row["lon"]),
                )
                if dist <= rayon_km:
                    couverture_sites[z_row["zone"]].append(s_row["site"])

    # 3. Création du modèle PLNE sous Gurobi
    modele = gp.Model("M2_Placement_Capteurs")
    modele.Params.OutputFlag = 0

    # Variables de décision binaires
    x = modele.addVars(sites, vtype=GRB.BINARY, name="x")  # 1 si capteur installé sur site j
    y = modele.addVars(zones, vtype=GRB.BINARY, name="y")  # 1 si zone i couverte

    # Fonction objectif : Maximiser la couverture pondérée (population * risque)
    modele.setObjective(
        gp.quicksum(poids[i] * y[i] for i in zones),
        GRB.MAXIMIZE,
    )

    # Contrainte 1 : Une zone i n'est couverte que si au moins un capteur est installé dans N_i
    for i in zones:
        if couverture_sites[i]:
            modele.addConstr(
                gp.quicksum(x[j] for j in couverture_sites[i]) >= y[i],
                name=f"couverture_{i}",
            )
        else:
            modele.addConstr(y[i] == 0, name=f"inaccessible_{i}")

    # Contrainte 2 : Respect du budget alloué par M1
    modele.addConstr(
        gp.quicksum(couts[j] * x[j] for j in sites) <= budget_max,
        name="budget_capteurs",
    )

    # Contrainte 3 (optionnelle) : Nombre maximal P de capteurs (version classique du cours)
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

    # Vérification stricte du contrat d'interface avant le retour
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

    # Table détaillée pour l'affichage Streamlit / export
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