"""M4 — Ordonnancement des interventions (PLM).

Sans CSV, le comportement est exactement celui d'avant. Quand un CSV est fourni, votre bloc de construction s'exécute quand même, puis son résultat est écrasé.

Équipes = machines parallèles, interventions = jobs (CH3, ordonnancement de machines).
On décide quelle équipe traite quelle intervention et dans quel ordre, pour minimiser
le retard total pondéré par l'urgence.

Ensembles      I interventions, K équipes (rattachées aux bases ouvertes par M3)
Paramètres     r(i) heure de détection (M2) ; d(i) échéance ; w(i) priorité ;
            dur(i) durée sur place ; trajet(i,k) temps base de k -> zone de i (M8) ;
            nautique(k) : l'équipe peut atteindre une zone isolée (M8)
Variables      a[i,k]  binaire : i confiée à k
            z[i,j]  binaire (i<j) : i passe avant j (si même équipe)
            S[i]>=0 continue : heure de début ;  T[i]>=0 continue : retard
Objectif       min  sum_i w(i) * T(i)
Contraintes    une seule équipe compétente par intervention ; S(i) >= r(i) ;
            T(i) >= S(i) + D(i) - d(i)   avec D(i) = dur(i) + sum_k trajet(i,k)*a[i,k] ;
            non-chevauchement sur une même équipe (grand M, « si… alors »).

Entrées (voir core/contracts.py) :
    data     : {"nodes": DataFrame}  (colonnes node, zone, site, type, risque,
            population, duree_intervention_h)
    upstream : "temps", "isolees" (M8) ; "couverture" (M2) ; "bases", "affectation" (M3)
            (à plat, ou rangés par module : upstream["m8"]["temps"])
            "interventions" (optionnel, data/mocks/interventions.csv) : liste fournie
            des interventions ; sinon elles sont construites à partir des zones.
            Colonnes : intervention, zone, heure_detection_h, duree_h, priorite,
            echeance_h (+ node et isolee facultatives). Dans ce cas nb_interventions,
            facteur_interventions et delai_max_h ne servent plus.
    params   : voir PARAMS_DEFAUT.
Sortie : dict {status, objective, tables, kpis, outputs} ; outputs["planning"] respecte
        core/contracts.py.
"""

# RQ : interventions construites à partir des zones (population × risque), équipes à partir des bases.
from __future__ import annotations

import math
import time

import gurobipy as gp
import pandas as pd
from gurobipy import GRB

from core.contracts import check_outputs

PARAMS_DEFAUT = {
    "nb_interventions": 12,           # taille conseillée : 10 à 15
    "facteur_interventions": 1.0,     # S1 : 1.6 (+60 %) -> pour augmenter le nombre d'urgences à traiter (simulation)
    "nb_equipes": 5,                  # taille conseillée : 4 à 6, réparties sur les bases
    "nb_nautiques": 2,                # parmi elles, équipes nautiques (zones isolées)
    "delai_max_h": 6.0,               # échéance : r + dur + délai * (1 - risque/10)
    "delai_min_h": 0.5,
    "heure_detection_defaut_h": 0.0,  # si la zone n'est pas dans la sortie de M2
    "vitesse_nautique_kmh": 15.0,     # trajet d'une équipe nautique sans route
    "epsilon": 1e-4,                  # départage : plans compacts, sans trous inutiles
    "time_limit_s": 10,               # la solution se stabilise en quelques secondes
    "mip_gap": 0.0,
}


# --------------------------------------------------------------------------- #
# Utilitaires
# --------------------------------------------------------------------------- #
def _amont(upstream: dict, module: str, nom: str):
    """récupère le résultat d'un module précédent, à plat (upstream[nom]) ou rangée (upstream[module][nom])."""
    if nom in upstream and isinstance(upstream[nom], pd.DataFrame):
        return upstream[nom]
    rangee = upstream.get(module)
    if isinstance(rangee, dict):
        return rangee.get(nom)
    return None


def _haversine_km(lat1, lon1, lat2, lon2) -> float:
    """calcule la distance à vol d'oiseau entre deux points (latitude, longitude)"""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def _colonnes(df: pd.DataFrame, requises: list[str], nom: str) -> None:
    """lève une erreur claire s'il manque une colonne."""
    manquantes = [c for c in requises if c not in df.columns]
    if manquantes:
        raise ValueError(f"M4 : colonnes manquantes dans '{nom}' : {manquantes}")


def _planning_vide() -> pd.DataFrame:
    """renvoie un tableau vide au bon format quand il n'y a pas de solution."""
    return pd.DataFrame({"intervention": pd.Series(dtype=str), "equipe": pd.Series(dtype=str),
                        "debut_h": pd.Series(dtype=float), "fin_h": pd.Series(dtype=float),
                        "retard_h": pd.Series(dtype=float)})


COLONNES_INTERVENTIONS = ["intervention", "zone", "heure_detection_h", "duree_h",
                        "priorite", "echeance_h"]


def _interventions_fournies(table: pd.DataFrame, zones: pd.DataFrame,
                            isolees: set) -> pd.DataFrame:
    """Convertit la table interventions.csv au format interne (r, dur, w, d, ...)."""
    _colonnes(table, COLONNES_INTERVENTIONS, "interventions")
    if table.empty:
        raise ValueError("M4 : la table 'interventions' est vide.")
    if table["intervention"].duplicated().any():
        raise ValueError("M4 : identifiants dupliqués dans 'interventions'.")
    inconnues = sorted(set(table["zone"]) - set(zones.index))
    if inconnues:
        raise ValueError(f"M4 : zones de 'interventions' absentes de nodes : {inconnues}")
    inter = []
    for ligne in table.itertuples(index=False):
        zone = ligne.zone
        z = zones.loc[zone]
        csv_isolee = bool(int(getattr(ligne, "isolee", 0) or 0))
        inter.append({"intervention": str(ligne.intervention), "zone": zone,
                    "node": z["node"], "r": float(ligne.heure_detection_h),
                    "dur": float(ligne.duree_h), "w": max(float(ligne.priorite), 1.0),
                    "d": float(ligne.echeance_h), "isolee": csv_isolee or zone in isolees,
                    "lat": float(z["lat"]), "lon": float(z["lon"])})
    return pd.DataFrame(inter)


# --------------------------------------------------------------------------- #
# Construction de l'instance
# --------------------------------------------------------------------------- #
def construire_instance(data: dict, upstream: dict, params: dict) -> dict:
    """Prépare interventions, équipes, durées, échéances, compétences (sans Gurobi)."""
    p = {**PARAMS_DEFAUT, **(params or {})}
    nodes = data["nodes"]
    _colonnes(nodes, ["node", "zone", "site", "type", "risque", "population",
                    "duree_intervention_h", "lat", "lon"], "nodes")
    zones = nodes[nodes["type"] == "zone"].set_index("zone")
    sites = nodes[nodes["type"] == "site"].set_index("site")

    temps = _amont(upstream, "m8", "temps")
    if temps is None:
        raise ValueError("M4 : il faut les temps de trajet de M8 (sortie 'temps').")
    _colonnes(temps, ["origine", "destination", "temps_min"], "temps")
    t_min = {(o, d): float(t) for o, d, t in
            zip(temps["origine"], temps["destination"], temps["temps_min"])}

    bases_df = _amont(upstream, "m3", "bases")
    if bases_df is None or bases_df.empty:
        raise ValueError("M4 : il faut les bases ouvertes de M3 (sortie 'bases').")
    bases = [b for b in bases_df["base"] if b in sites.index]
    if not bases:
        raise ValueError("M4 : aucune base de M3 n'existe dans nodes.csv (colonne 'site').")

    isolees_df = _amont(upstream, "m8", "isolees")
    isolees = set(isolees_df["zone"]) if isolees_df is not None and len(isolees_df) else set()

    couv = _amont(upstream, "m2", "couverture")
    detection = (dict(zip(couv["zone"], couv["heure_detection_h"]))
                if couv is not None and len(couv) else {})

    # ---- Interventions : zones les plus exposées (population x risque) ----------
    n = max(1, int(round(p["nb_interventions"] * p["facteur_interventions"])))
    exposees = (zones.assign(_prio=zones["population"] * zones["risque"])
                .sort_values(["_prio", "risque"], ascending=False).head(n))
    inter = []
    for rang, (zone, ligne) in enumerate(exposees.iterrows(), start=1):
        r = float(detection.get(zone, p["heure_detection_defaut_h"]))
        dur = float(ligne["duree_intervention_h"])
        risque = float(ligne["risque"])
        marge = max(p["delai_min_h"], p["delai_max_h"] * (1.0 - risque / 10.0))
        inter.append({"intervention": f"I{rang:02d}", "zone": zone, "node": ligne["node"],
                    "r": r, "dur": dur, "w": max(risque, 1.0), "d": r + dur + marge,
                    "isolee": zone in isolees, "lat": float(ligne["lat"]),
                    "lon": float(ligne["lon"])})
    df_i = pd.DataFrame(inter)

    # interventions.csv fourni : la liste du fichier remplace celle construite ci-dessus.
    fournies = data.get("interventions")
    if fournies is None:
        fournies = _amont(upstream, "m4", "interventions")
    if fournies is not None:
        df_i = _interventions_fournies(fournies, zones, isolees)

    # ---- Équipes : nb_equipes réparties à tour de rôle sur les bases ouvertes ----
    # (E1 -> 1re base, E2 -> 2e base, ...) ; les premières sont nautiques.
    equipes = []
    for n_k in range(int(p["nb_equipes"])):
        base = bases[n_k % len(bases)]
        equipes.append({"equipe": f"E{n_k + 1}", "base": base,
                        "node": sites.at[base, "node"],
                        "nautique": int(n_k < int(p["nb_nautiques"])),
                        "lat": float(sites.at[base, "lat"]),
                        "lon": float(sites.at[base, "lon"])})
    df_k = pd.DataFrame(equipes)

    # ---- Trajet(i,k) en heures et compétence(i,k) -------------------------------
    trajet, competent = {}, {}
    for i in df_i.itertuples():
        for k in df_k.itertuples():
            tm = t_min.get((k.node, i.node))
            if k.node == i.node:
                tm = 0.0
            if not i.isolee and tm is not None:
                trajet[i.intervention, k.equipe] = tm / 60.0
                competent[i.intervention, k.equipe] = True
            elif k.nautique:  # pas de route (zone isolée ou coupée) : par l'eau
                km = _haversine_km(k.lat, k.lon, i.lat, i.lon)
                trajet[i.intervention, k.equipe] = km / p["vitesse_nautique_kmh"]
                competent[i.intervention, k.equipe] = True
            else:
                trajet[i.intervention, k.equipe] = 0.0
                competent[i.intervention, k.equipe] = False
    return {"p": p, "interventions": df_i, "equipes": df_k, "trajet": trajet,
            "competent": competent}


# --------------------------------------------------------------------------- #
# Modèle
# --------------------------------------------------------------------------- #
def solve(data: dict, upstream: dict, params: dict) -> dict:
    t0 = time.perf_counter()
    inst = construire_instance(data, upstream, params)
    p, df_i, df_k = inst["p"], inst["interventions"], inst["equipes"]
    trajet, competent = inst["trajet"], inst["competent"]

    # Interventions qu'aucune équipe ne peut traiter : écartées et signalées.
    K = list(df_k["equipe"])
    traitables = [i for i in df_i["intervention"]
                if any(competent[i, k] for k in K)]
    df_non = df_i[~df_i["intervention"].isin(traitables)][["intervention", "zone"]]
    df_i = df_i[df_i["intervention"].isin(traitables)].reset_index(drop=True)
    I = list(df_i["intervention"])
    if not I:
        sorties = {"planning": _planning_vide()}
        check_outputs("m4", sorties)
        return {"status": "infeasible", "objective": None,
                "tables": {"non_traitees": df_non}, "kpis": {"nb_interventions": 0},
                "outputs": sorties}

    r = dict(zip(df_i["intervention"], df_i["r"]))
    dur = dict(zip(df_i["intervention"], df_i["dur"]))
    w = dict(zip(df_i["intervention"], df_i["w"]))
    d = dict(zip(df_i["intervention"], df_i["d"]))

    # Grand M : borne sur n'importe quelle date de début.
    dmax = {i: dur[i] + max(trajet[i, k] for k in K if competent[i, k]) for i in I}
    M = max(r.values()) + sum(dmax.values())

    m = gp.Model("M4_ordonnancement")
    m.Params.OutputFlag = 0
    m.Params.TimeLimit = float(p["time_limit_s"])
    m.Params.MIPGap = float(p["mip_gap"])

    a = m.addVars(I, K, vtype=GRB.BINARY, name="a")
    paires = [(i, j) for idx, i in enumerate(I) for j in I[idx + 1:]]
    z = m.addVars(paires, vtype=GRB.BINARY, name="z")   # z[i,j]=1 : i avant j (i<j)
    S = m.addVars(I, lb=0.0, name="S")
    T = m.addVars(I, lb=0.0, name="T")

    # D(i) : durée totale = durée sur place + trajet de l'équipe choisie (linéaire en a).
    D = {i: dur[i] + gp.quicksum(trajet[i, k] * a[i, k] for k in K) for i in I}

    m.setObjective(gp.quicksum(w[i] * T[i] for i in I)
                   + p["epsilon"] * gp.quicksum(S[i] + D[i] for i in I), GRB.MINIMIZE)

    for i in I:
        m.addConstr(a.sum(i, "*") == 1, name=f"une_equipe[{i}]")
        for k in K:
            if not competent[i, k]:
                m.addConstr(a[i, k] == 0, name=f"competence[{i},{k}]")
        m.addConstr(S[i] >= r[i], name=f"detection[{i}]")
        m.addConstr(T[i] >= S[i] + D[i] - d[i], name=f"retard[{i}]")

    for i, j in paires:
        for k in K:
            memes = M * (2 - a[i, k] - a[j, k])          # inactif si i et j sont sur k
            m.addConstr(S[j] >= S[i] + D[i] - M * (1 - z[i, j]) - memes,
                        name=f"avant[{i},{j},{k}]")        # i avant j
            m.addConstr(S[i] >= S[j] + D[j] - M * z[i, j] - memes,
                        name=f"apres[{i},{j},{k}]")        # j avant i

    # Relaxation linéaire (analyse CH3) : valeur, à comparer à l'optimum entier.
    m.update()
    relaxe = m.relax()
    relaxe.Params.OutputFlag = 0
    relaxe.optimize()
    obj_relax = None   # retard pondéré de la relaxation (sans le terme epsilon)
    if relaxe.Status == GRB.OPTIMAL:
        obj_relax = sum(w[i] * relaxe.getVarByName(f"T[{i}]").X for i in I)

    m.optimize()

    if m.SolCount == 0:
        sorties = {"planning": _planning_vide()}
        check_outputs("m4", sorties)
        return {"status": "infeasible", "objective": None,
                "tables": {"non_traitees": df_non},
                "kpis": {"nb_interventions": len(I), "relaxation": obj_relax},
                "outputs": sorties}

    statut = "optimal" if m.Status == GRB.OPTIMAL else "time_limit"
    lignes = []
    for i in I:
        k = max(K, key=lambda kk: a[i, kk].X)
        debut = float(S[i].X)
        fin = debut + float(dur[i] + trajet[i, k])
        lignes.append({"intervention": i, "equipe": k, "debut_h": round(debut, 4),
                    "fin_h": round(fin, 4),
                    "retard_h": round(max(0.0, fin - d[i]), 4)})
    planning = (pd.DataFrame(lignes).sort_values(["equipe", "debut_h"])
                .reset_index(drop=True))
    planning["debut_h"] = planning["debut_h"].astype(float)
    planning["fin_h"] = planning["fin_h"].astype(float)
    planning["retard_h"] = planning["retard_h"].astype(float)

    retard_pondere = float(sum(w[row.intervention] * row.retard_h
                            for row in planning.itertuples()))
    reponse = [row.debut_h - r[row.intervention] for row in planning.itertuples()]
    gap = float(m.MIPGap) if m.IsMIP else 0.0
    ecart_relax = (100.0 * (retard_pondere - obj_relax) / retard_pondere
                if obj_relax is not None and retard_pondere > 1e-9 else None)

    detail = df_i[["intervention", "zone", "r", "dur", "d", "w", "isolee"]].rename(
        columns={"r": "detection_h", "dur": "duree_h", "d": "echeance_h",
                "w": "priorite", "isolee": "zone_isolee"})
    kpis = {
        "retard_total_pondere": round(retard_pondere, 4),
        "nb_en_retard": int((planning["retard_h"] > 1e-6).sum()),
        "temps_reponse_moyen_h": round(sum(reponse) / len(reponse), 4),
        "temps_reponse_max_h": round(max(reponse), 4),
        "fin_derniere_h": round(float(planning["fin_h"].max()), 4),
        "nb_interventions": len(I),
        "nb_non_traitees": int(len(df_non)),
        "nb_equipes": len(K),
        "gap": round(gap, 6),
        "noeuds_bb": int(m.NodeCount),
        "valeur_relaxation": None if obj_relax is None else round(obj_relax, 4),
        "ecart_relaxation_pct": None if ecart_relax is None else round(ecart_relax, 2),
        "temps_calcul_s": round(time.perf_counter() - t0, 3),
    }
    sorties = {"planning": planning}
    check_outputs("m4", sorties)
    return {"status": statut, "objective": retard_pondere,
            "tables": {"planning": planning, "interventions": detail,
                    "equipes": df_k[["equipe", "base", "nautique"]],
                    "non_traitees": df_non},
            "kpis": kpis, "outputs": sorties}