"""M7 — Bornes de recharge des véhicules d'urgence (PLM, contrainte de charge fixe).

Rôle : choisir où ouvrir des stations de recharge et combien de bornes y mettre,
pour que les véhicules électriques (tournées de M5 + flotte de secours des bases
de M3) puissent recharger là où l'électricité tient encore (M6). Dernier maillon
de la chaîne M1 → M8 → M2 → M3 → M4 → M6 → M5 → M7.

Notion du cours : contrainte de charge fixe x <= M·y (CH3), l'exemple des
« n usines » avec un coût d'installation, appliqué aux stations.

Ensembles :
    S        sites candidats (data["nodes"], type = "site")
    V        véhicules électriques : ceux de M5 (sortie conso) + la flotte de
             secours rattachée à chaque base ouverte par M3 (m7_flotte.csv)
    T        périodes 1..12 (2 h chacune)
    A(v)     stations reliées par la route à la base de v (temps M8), au plus
             les k plus proches ; site exclu (12) retiré
    T(v)     périodes où v est disponible pour recharger (fenêtre de temps)

Paramètres :
    f(s)     coût fixe d'ouverture de la station (nodes.cout_fixe_borne)
    c_b      coût d'une borne ; P_b puissance d'une borne (kW) ; Δ durée d'une période (h)
    N_max    nombre maximal de bornes par station (le « grand M » de la charge fixe)
    K(s,t)   puissance disponible au poste du site (M6, sinon capacite_borne_kw × profil)
    b(v)     énergie à recharger (kWh) : consommation M5 ou besoin de la flotte
    p_v      puissance maximale acceptée par le véhicule (kW)
    π(t)     prix du kWh à la période t ; d(v,s) distance aller-retour base -> station (M8)
    r(v,s)   minutes au-delà de temps_acces_max pour aller recharger en s
    B        budget B_recharge (M1)

Variables :
    y(s)     binaire : ouvrir la station s
    n(s)     entière : nombre de bornes installées en s
    z(v,s)   binaire : v recharge à la station s
    w(v,s,t) binaire : v occupe une borne de s pendant t
    e(v,s,t) >= 0 continue : énergie fournie à v en s pendant t (kWh)
    q(s,t)   >= 0 continue : énergie délivrée par la station s pendant t (kWh)
    nf(v)    >= 0 : énergie non fournie ; nr(v) in [0,1] : véhicule sans station
    -> binaires + entières + continues : PLM.

Objectif :
    min Σ f(s)·y(s) + c_b·Σ n(s) + Σ π(t)·q(s,t) + c_km·Σ d(v,s)·z(v,s)
        + P_acc·Σ r(v,s)·z(v,s) + P_kwh·Σ nf(v) + P_v·Σ nr(v)

Contraintes :
    (1) Σ_{s∈A(v)} z(v,s) + nr(v) = 1           chaque véhicule a une station
    (2) z(v,s) <= y(s)                          station ouverte (« si… alors »)
    (3) w(v,s,t) <= z(v,s)                      charge seulement à sa station
    (4) e(v,s,t) <= min(P_b, p_v)·Δ·w(v,s,t)    une borne à la fois
    (5) Σ_{s,t} e(v,s,t) + nf(v) = b(v)         énergie fournie >= consommation (M5)
    (6) Σ_v w(v,s,t) <= n(s)                    pas plus de véhicules que de bornes
    (7) q(s,t) = Σ_v e(v,s,t)
    (8) q(s,t) <= P_b·Δ·n(s)                    puissance des bornes installées
    (9) q(s,t) <= K(s,t)·Δ                      puissance disponible au poste (M6)
    (10) n(s) <= N_max·y(s) ; n(s) >= y(s)      CHARGE FIXE
    (11) Σ f(s)·y(s) + c_b·Σ n(s) <= B          budget M1 (sac à dos)
    (12) y(s) = 0 si le site est en zone inondable, isolé (M8) ou interdit (S5)

« Station proche de la base » est une contrainte souple : P_acc (5 000 DT par
minute de trop) la rend quasi obligatoire sans rendre le modèle irréalisable.
Les pénalités P_v (1e6) > P_kwh (1e4 DT/kWh) gardent le modèle toujours
réalisable : ce qui manque (budget, puissance) est chiffré et signalé au lieu
de bloquer la chaîne, comme dans M3.
"""

from __future__ import annotations

import math
import time
from pathlib import Path

import gurobipy as gp
import pandas as pd
from gurobipy import GRB

from core.contracts import check_outputs
from core.loader import validate_columns

RACINE = Path(__file__).resolve().parents[2]
FLOTTE_DEFAUT = RACINE / "data" / "mocks" / "m7_flotte.csv"

PARAMS_DEFAUT = {
    "B_recharge": 150000.0,          # budget de repli si M1 n'est pas fourni (DT)
    "cout_borne_dt": 6000.0,         # c_b : coût d'une borne
    "puissance_borne_kw": 50.0,      # P_b
    "nb_max_bornes": 6,              # N_max (grand M de la charge fixe)
    "duree_periode_h": 2.0,          # Δ
    "nb_periodes": 12,
    "prix_kwh_dt": 0.35,             # prix de base du kWh
    "profil_prix": None,             # multiplicateurs par période (None = 1)
    "facteur_puissance": 1.0,        # sans M6 : part de la puissance du poste disponible (S2)
    "profil_puissance": None,        # sans M6 : multiplicateurs par période (None = 1)
    "temps_acces_max_min": 20.0,     # station « proche » de la base (aller-retour, minutes)
    "penalite_acces_dt_min": 5000.0, # P_acc : par minute au-delà de temps_acces_max
    "nb_stations_par_vehicule": 8,   # k : au plus k stations candidates par véhicule ; réduit
                                     # automatiquement si la licence refuse la taille du modèle
    "cout_km_dt": 2.0,               # coût d'un km pour aller recharger
    "vitesse_kmh": 40.0,             # sans M8 : temps = distance / vitesse
    "facteur_detour": 1.3,           # sans M8 : distance route ≈ vol d'oiseau × 1,3
    "seuil_inondable": 10,           # site dans une zone de risque >= seuil : interdit
    "sites_interdits": [],           # ex. ["S0001"] (S5)
    "penalite_kwh_dt": 10000.0,      # P_kwh : kWh non fourni
    "penalite_vehicule_dt": 1e6,     # P_v : véhicule sans station
    "time_limit_s": 60,
}


# --------------------------------------------------------------------------- #
# Lecture des entrées
# --------------------------------------------------------------------------- #
def _amont(upstream: dict, module: str, cle: str):
    """Lit une sortie amont, que upstream soit « à plat » ou rangé par module."""
    if not upstream:
        return None
    if isinstance(upstream.get(module), dict) and cle in upstream[module]:
        return upstream[module][cle]
    return upstream.get(cle)


def _haversine_km(lat1, lon1, lat2, lon2) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _profil(valeurs, nb: int, nom: str) -> list[float]:
    if valeurs is None:
        return [1.0] * nb
    valeurs = [float(v) for v in valeurs]
    if len(valeurs) != nb:
        raise ValueError(f"M7 : {nom} doit avoir {nb} valeurs (une par période), "
                         f"{len(valeurs)} reçues.")
    if any(v < 0 for v in valeurs):
        raise ValueError(f"M7 : {nom} ne peut pas contenir de valeur négative.")
    return valeurs


def _trajets(nodes_sites: pd.DataFrame, temps: pd.DataFrame | None, p: dict):
    """Fonction (site_a, site_b) -> (temps aller-retour min, distance aller-retour km).

    Avec M8 : temps et distance des plus courts chemins (paires de NŒUDS) ; une
    paire absente dans un sens = pas de route. Sans M8 : vol d'oiseau × détour.
    """
    noeud = dict(zip(nodes_sites["site"], nodes_sites["node"]))
    coord = {s: (float(r.lat), float(r.lon)) for s, r in nodes_sites.set_index("site").iterrows()}
    table = {}
    if temps is not None:
        validate_columns(temps, ["origine", "destination", "temps_min"], "temps (M8)")
        avec_km = "distance_km" in temps.columns
        utiles = set(noeud.values())
        sous = temps[temps["origine"].isin(utiles) & temps["destination"].isin(utiles)]
        for r in sous.itertuples(index=False):
            km = float(r.distance_km) if avec_km else float("nan")
            table[(r.origine, r.destination)] = (float(r.temps_min), km)

    def trajet(a: str, b: str):
        if a == b:
            return 0.0, 0.0
        if temps is None:
            km = _haversine_km(*coord[a], *coord[b]) * float(p["facteur_detour"])
            return 2 * km / float(p["vitesse_kmh"]) * 60.0, 2 * km
        aller, retour = table.get((noeud[a], noeud[b])), table.get((noeud[b], noeud[a]))
        if aller is None or retour is None:
            return None
        km = aller[1] + retour[1]
        if math.isnan(km):  # temps sans distance : estimation à partir de la vitesse
            km = (aller[0] + retour[0]) / 60.0 * float(p["vitesse_kmh"])
        return aller[0] + retour[0], km

    return trajet


def _vehicules(upstream: dict, sites: list[str], flotte: pd.DataFrame, p: dict,
               nb_t: int) -> pd.DataFrame:
    """Une ligne par véhicule : M5 (conso) + flotte de secours de chaque base ouverte."""
    lignes = []
    conso = _amont(upstream, "m5", "conso")
    if conso is not None and len(conso):
        validate_columns(conso, ["vehicule", "base", "distance_km", "kwh"], "conso (M5)")
        for r in conso.itertuples(index=False):
            # Le camion part au début de la crise et recharge après son retour.
            heures = float(r.distance_km) / float(p["vitesse_kmh"])
            debut = min(nb_t, math.ceil(heures / float(p["duree_periode_h"])) + 1)
            lignes.append({"vehicule": str(r.vehicule), "type": "tournee_M5",
                           "base": str(r.base), "besoin_kwh": float(r.kwh),
                           "puissance_max_kw": float(p["puissance_borne_kw"]),
                           "periode_debut": debut, "periode_limite": nb_t})

    bases = _amont(upstream, "m3", "bases")
    if bases is not None and len(bases) and flotte is not None and len(flotte):
        validate_columns(flotte, ["type", "nb_par_base", "besoin_kwh", "puissance_max_kw",
                                  "periode_debut", "periode_limite"], "flotte")
        pris = {int(v[1:]) for v in (l["vehicule"] for l in lignes)
                if v.startswith("V") and v[1:].isdigit()}
        numero = max(pris, default=0)
        for base in bases["base"].astype(str):
            for f in flotte.itertuples(index=False):
                for _ in range(int(f.nb_par_base)):
                    numero += 1
                    lignes.append({"vehicule": f"V{numero}", "type": str(f.type), "base": base,
                                   "besoin_kwh": float(f.besoin_kwh),
                                   "puissance_max_kw": float(f.puissance_max_kw),
                                   "periode_debut": max(1, int(f.periode_debut)),
                                   "periode_limite": min(nb_t, int(f.periode_limite))})

    df = pd.DataFrame(lignes, columns=["vehicule", "type", "base", "besoin_kwh",
                                       "puissance_max_kw", "periode_debut", "periode_limite"])
    if df.empty:
        raise ValueError("M7 : aucun véhicule à recharger. Il faut la consommation de M5 "
                         "(sortie conso) ou les bases ouvertes de M3 avec une flotte.")
    inconnues = set(df["base"]) - set(sites)
    if inconnues:
        raise ValueError(f"M7 : base(s) inconnue(s) dans les sites candidats : {sorted(inconnues)}")
    return df


def _puissance(df_s: pd.DataFrame, upstream: dict, p: dict, periodes: list[int]):
    """K(s,t) en kW : M6 (poste = site ou nœud), sinon capacité du site × profil."""
    profil = _profil(p["profil_puissance"], len(periodes), "profil_puissance")
    repli = {(s, t): float(df_s.at[s, "capacite_borne_kw"]) * float(p["facteur_puissance"])
             * profil[t - 1] for s in df_s.index for t in periodes}
    dispo = _amont(upstream, "m6", "puissance_dispo")
    if dispo is None or not len(dispo):
        return repli, "capacité des sites × profil (M6 absent)"
    validate_columns(dispo, ["poste", "periode", "kw_dispo"], "puissance_dispo (M6)")
    vers_site = {**{s: s for s in df_s.index}, **dict(zip(df_s["node"], df_s.index))}
    k, trouves = dict(repli), set()
    for r in dispo.itertuples(index=False):
        s = vers_site.get(str(r.poste))
        if s is not None and int(r.periode) in periodes:
            if s not in trouves:  # le premier enregistrement d'un site remplace tout son repli
                for t in periodes:
                    k[s, t] = 0.0
                trouves.add(s)
            k[s, int(r.periode)] += max(0.0, float(r.kw_dispo))
    if not trouves:
        return repli, "capacité des sites × profil (postes M6 sans site correspondant)"
    return k, f"M6 ({len(trouves)} poste(s) sur {len(df_s)} site(s))"


def _sites_exclus(df_s: pd.DataFrame, data: dict, upstream: dict, p: dict) -> dict[str, str]:
    """{site: raison} pour la contrainte (12)."""
    raisons = {s: "interdit (scénario)" for s in p["sites_interdits"] if s in df_s.index}
    isolees_df = _amont(upstream, "m8", "isolees")
    isolees = set(isolees_df["zone"]) if isolees_df is not None and len(isolees_df) else set()
    ref = data.get("nodes_reseau", data["nodes"])
    zones = ref[ref["type"] == "zone"].drop_duplicates("zone").set_index("zone")
    for s in df_s.index:
        z = df_s.at[s, "zone"]
        if s in raisons or pd.isna(z):
            continue
        if z in isolees:
            raisons[s] = f"zone {z} isolée (M8)"
        elif z in zones.index and float(zones.at[z, "risque"]) >= float(p["seuil_inondable"]):
            raisons[s] = f"zone {z} inondable (risque {zones.at[z, 'risque']:g})"
    return raisons


# --------------------------------------------------------------------------- #
# Modèle
# --------------------------------------------------------------------------- #
def solve(data: dict, upstream: dict, params: dict) -> dict:
    """Résout M7 et renvoie un ModuleResult (core/contracts.py).

    Args:
        data: {"nodes": zones + sites, "nodes_reseau" (optionnel, pour le risque des
            zones), "flotte" (optionnel, sinon data/mocks/m7_flotte.csv)}.
        upstream: à plat ou par module : "conso" (M5), "bases" (M3), "temps" et
            "isolees" (M8), "puissance_dispo" (M6), "budgets" (M1). Tous optionnels,
            mais il faut au moins M5 ou M3 pour avoir des véhicules.
        params: voir PARAMS_DEFAUT.
    """
    p = {**PARAMS_DEFAUT, **(params or {})}
    t0 = time.perf_counter()

    nodes = data["nodes"]
    validate_columns(nodes, ["node", "type", "site", "zone", "lat", "lon", "nom",
                             "capacite_borne_kw", "cout_fixe_borne"], "nodes")
    df_s = nodes[nodes["type"] == "site"].drop_duplicates("site").set_index("site")
    sites = list(df_s.index)
    if not sites:
        raise ValueError("M7 : aucun site candidat dans nodes.")

    nb_t = int(p["nb_periodes"])
    periodes = list(range(1, nb_t + 1))
    delta = float(p["duree_periode_h"])
    prix = [float(p["prix_kwh_dt"]) * m for m in _profil(p["profil_prix"], nb_t, "profil_prix")]
    Pb, Nmax, cb = float(p["puissance_borne_kw"]), int(p["nb_max_bornes"]), float(p["cout_borne_dt"])
    f = {s: float(df_s.at[s, "cout_fixe_borne"]) for s in sites}

    budgets = _amont(upstream, "m1", "budgets")
    budget = float(budgets["B_recharge"]) if budgets and "B_recharge" in budgets \
        else float(p["B_recharge"])

    flotte = data.get("flotte")
    if flotte is None and FLOTTE_DEFAUT.exists():
        flotte = pd.read_csv(FLOTTE_DEFAUT)
    veh = _vehicules(upstream, sites, flotte, p, nb_t)
    V = list(veh["vehicule"])
    vinfo = veh.set_index("vehicule")

    temps = _amont(upstream, "m8", "temps")
    source_temps = "M8" if temps is not None else "vol d'oiseau × détour (M8 absent)"
    trajet = _trajets(df_s.reset_index(), temps, p)
    K, source_puissance = _puissance(df_s, upstream, p, periodes)
    exclus = _sites_exclus(df_s, data, upstream, p)
    autorises = [s for s in sites if s not in exclus]

    # ---- A(v) : stations accessibles, T(v) : fenêtre de recharge ------------
    # Toute station reliée par la route est candidate ; au-delà du temps d'accès
    # maximal, chaque minute de trop est pénalisée (station « proche » de la base).
    # Interdire un site ne fait donc que retirer une option : l'optimum ne peut
    # pas baisser.
    candidats, D, retard = {}, {}, {}
    limite_acces = float(p["temps_acces_max_min"])
    for v in V:
        base = vinfo.at[v, "base"]
        accessibles = []
        for s in autorises:
            tr = trajet(base, s)
            if tr is not None:
                accessibles.append((tr[0], s))
                D[v, s] = tr
                retard[v, s] = max(0.0, tr[0] - limite_acces)
        candidats[v] = [s for _, s in sorted(accessibles)]
    Tv = {v: [t for t in periodes
              if vinfo.at[v, "periode_debut"] <= t <= vinfo.at[v, "periode_limite"]] for v in V}
    pmax = {v: min(Pb, float(vinfo.at[v, "puissance_max_kw"])) * delta for v in V}

    def construire(A: dict):
        """Construit le PLM pour les ensembles A(v) donnés."""
        cle_vst = [(v, s, t) for v in V for s in A[v] for t in Tv[v]]
        cle_vs = [(v, s) for v in V for s in A[v]]
        m = gp.Model("M7_Recharge")
        m.Params.OutputFlag = 0
        m.Params.TimeLimit = float(p["time_limit_s"])

        y = m.addVars(sites, vtype=GRB.BINARY, name="y")
        n = m.addVars(sites, lb=0, ub=Nmax, vtype=GRB.INTEGER, name="n")
        z = m.addVars(cle_vs, vtype=GRB.BINARY, name="z")
        w = m.addVars(cle_vst, vtype=GRB.BINARY, name="w")
        e = m.addVars(cle_vst, lb=0.0, name="e")
        q = m.addVars(sites, periodes, lb=0.0, name="q")
        nf = m.addVars(V, lb=0.0, name="non_fourni")
        nr = m.addVars(V, lb=0.0, ub=1.0, name="sans_station")

        cout_install = gp.quicksum(f[s] * y[s] + cb * n[s] for s in sites)
        m.setObjective(
            cout_install
            + gp.quicksum(prix[t - 1] * q[s, t] for s in sites for t in periodes)
            + float(p["cout_km_dt"]) * gp.quicksum(D[v, s][1] * z[v, s] for v, s in cle_vs)
            + float(p["penalite_acces_dt_min"])
            * gp.quicksum(retard[v, s] * z[v, s] for v, s in cle_vs)
            + float(p["penalite_kwh_dt"]) * nf.sum()
            + float(p["penalite_vehicule_dt"]) * nr.sum(),
            GRB.MINIMIZE,
        )
        for v in V:
            m.addConstr(gp.quicksum(z[v, s] for s in A[v]) + nr[v] == 1, name=f"station_{v}")
            m.addConstr(gp.quicksum(e[v, s, t] for s in A[v] for t in Tv[v]) + nf[v]
                        == float(vinfo.at[v, "besoin_kwh"]), name=f"energie_{v}")
            for s in A[v]:
                m.addConstr(z[v, s] <= y[s], name=f"ouverte_{v}_{s}")
                for t in Tv[v]:
                    m.addConstr(w[v, s, t] <= z[v, s], name=f"sa_station_{v}_{s}_{t}")
                    m.addConstr(e[v, s, t] <= pmax[v] * w[v, s, t], name=f"borne_{v}_{s}_{t}")
        for s in sites:
            for t in periodes:
                en_charge = [v for v in V if s in A[v] and t in Tv[v]]
                m.addConstr(q[s, t] == gp.quicksum(e[v, s, t] for v in en_charge),
                            name=f"livre_{s}_{t}")
                if en_charge:
                    m.addConstr(gp.quicksum(w[v, s, t] for v in en_charge) <= n[s],
                                name=f"bornes_libres_{s}_{t}")
                m.addConstr(q[s, t] <= Pb * delta * n[s], name=f"puissance_bornes_{s}_{t}")
                m.addConstr(q[s, t] <= K[s, t] * delta, name=f"poste_{s}_{t}")
            m.addConstr(n[s] <= Nmax * y[s], name=f"charge_fixe_{s}")
            m.addConstr(n[s] >= y[s], name=f"au_moins_une_borne_{s}")
        m.addConstr(cout_install <= budget, name="budget_recharge")
        for s in exclus:
            m.addConstr(y[s] == 0, name=f"exclu_{s}")
        return m, y, n, z, w, e, q, nf, nr, cle_vs, cle_vst

    # Licence Gurobi restreinte (2 000 variables) : si le modèle est refusé pour sa
    # taille, on garde moins de stations candidates par véhicule (les plus proches).
    k_max = max([len(c) for c in candidats.values()] + [1])
    k = min(int(p["nb_stations_par_vehicule"]), k_max)
    while True:
        A = {v: candidats[v][:k] for v in V}
        m, y, n, z, w, e, q, nf, nr, cle_vs, cle_vst = construire(A)
        try:
            m.optimize()
            break
        except gp.GurobiError as erreur:
            taille = m.NumVars
            m.dispose()
            if erreur.errno != 10010 or k <= 1:  # 10010 = modèle trop grand pour la licence
                raise RuntimeError(f"M7 : Gurobi a refusé le modèle ({taille} variables) : "
                                   f"{erreur}") from erreur
            k -= 1
    if m.SolCount == 0:
        raise RuntimeError(f"M7 : pas de solution trouvée (statut Gurobi {m.Status}).")
    statut = "optimal" if m.Status == GRB.OPTIMAL else "time_limit"

    # ---- Lecture de la solution --------------------------------------------
    ouvertes = [s for s in sites if y[s].X > 0.5]
    nb_bornes = {s: int(round(n[s].X)) for s in sites}
    station_de = {v: next((s for s in A[v] if z[v, s].X > 0.5), None) for v in V}
    hors_delai = [v for v in V if station_de[v] and retard[v, station_de[v]] > 1e-9]

    df_stations = pd.DataFrame({"site": ouvertes,
                                "nb_bornes": [nb_bornes[s] for s in ouvertes]},
                               columns=["site", "nb_bornes"])
    df_stations["nb_bornes"] = df_stations["nb_bornes"].astype(int)
    df_plan = pd.DataFrame(
        [{"vehicule": v, "site": s, "periode": int(t), "kwh": round(e[v, s, t].X, 3)}
         for v, s, t in cle_vst if e[v, s, t].X > 1e-6],
        columns=["vehicule", "site", "periode", "kwh"],
    ).sort_values(["vehicule", "periode"], ignore_index=True)
    df_plan["periode"] = df_plan["periode"].astype(int)
    df_plan["kwh"] = df_plan["kwh"].astype(float)

    outputs = {"stations": df_stations, "plan_recharge": df_plan}
    check_outputs("m7", outputs)

    # ---- Analyse CH3 : relaxation, arrondi, Branch and Bound ---------------
    analyse = _analyse_relaxation(m, y, n, sites, budget, f, cb)

    # ---- Tables détaillées --------------------------------------------------
    fourni = df_plan.groupby("vehicule")["kwh"].sum()
    lignes_v = []
    for v in V:
        s = station_de[v]
        tr = D.get((v, s)) if s else None
        lignes_v.append({
            "vehicule": v, "type": vinfo.at[v, "type"], "base": vinfo.at[v, "base"],
            "station": s, "temps_aller_retour_min": round(tr[0], 1) if tr else None,
            "distance_aller_retour_km": round(tr[1], 2) if tr else None,
            "fenetre": f"P{vinfo.at[v, 'periode_debut']}–P{vinfo.at[v, 'periode_limite']}",
            "besoin_kwh": float(vinfo.at[v, "besoin_kwh"]),
            "fourni_kwh": round(float(fourni.get(v, 0.0)), 3),
            "non_fourni_kwh": round(nf[v].X, 3),
            "stations_candidates": ", ".join(A[v]),
            "hors_delai": int(v in hors_delai),
        })
    df_veh = pd.DataFrame(lignes_v)

    lignes_c = []
    for s in sites:
        for t in periodes:
            lignes_c.append({"site": s, "periode": t, "kwh": round(q[s, t].X, 3),
                             "capacite_bornes_kwh": Pb * delta * nb_bornes[s],
                             "dispo_poste_kwh": round(K[s, t] * delta, 3),
                             "prix_kwh_dt": round(prix[t - 1], 4),
                             "vehicules_en_charge": sum(1 for v in V if s in A[v] and t in Tv[v]
                                                        and w[v, s, t].X > 0.5)})
    df_charge = pd.DataFrame(lignes_c)
    energie_site = df_charge.groupby("site")["kwh"].sum()

    df_sites = pd.DataFrame([{
        "site": s, "nom": df_s.at[s, "nom"], "node": df_s.at[s, "node"],
        "ouverte": int(s in ouvertes), "nb_bornes": nb_bornes[s],
        "cout_fixe_dt": f[s], "cout_bornes_dt": cb * nb_bornes[s],
        "exclu": exclus.get(s, ""),
        "puissance_moy_kw": round(sum(K[s, t] for t in periodes) / nb_t, 1),
        "energie_kwh": round(float(energie_site.get(s, 0.0)), 3),
        "vehicules": ", ".join(v for v in V if station_de[v] == s),
        "lat": float(df_s.at[s, "lat"]), "lon": float(df_s.at[s, "lon"]),
    } for s in sites])

    cout_inst = sum(f[s] for s in ouvertes) + cb * sum(nb_bornes.values())
    cout_energie = sum(prix[t - 1] * q[s, t].X for s in sites for t in periodes)
    cout_depl = float(p["cout_km_dt"]) * sum(D[v, s][1] * z[v, s].X for v, s in cle_vs)
    besoin = float(veh["besoin_kwh"].sum())
    non_fourni = sum(nf[v].X for v in V)
    pic = df_charge.groupby("periode")["kwh"].sum().max() / delta if len(df_charge) else 0.0
    kpis = {
        "nb_stations": len(ouvertes),
        "nb_bornes": int(sum(nb_bornes.values())),
        "nb_vehicules": len(V),
        "cout_installation_dt": round(cout_inst, 2),
        "cout_energie_dt": round(cout_energie, 2),
        "cout_deplacement_dt": round(cout_depl, 2),
        "cout_total_dt": round(cout_inst + cout_energie + cout_depl, 2),
        "budget_recharge_dt": budget,
        "budget_restant_dt": round(budget - cout_inst, 2),
        "energie_demandee_kwh": round(besoin, 3),
        "energie_fournie_kwh": round(besoin - non_fourni, 3),
        "energie_non_fournie_kwh": round(non_fourni, 3),
        "taux_couverture_pct": round(100 * (besoin - non_fourni) / besoin, 2) if besoin else 100.0,
        "vehicules_sans_station": int(sum(1 for v in V if station_de[v] is None)),
        "vehicules_hors_delai": len(hors_delai),
        "sites_exclus": len(exclus),
        "stations_candidates_par_vehicule": k,
        "pic_puissance_kw": round(float(pic), 2),
        "objectif_plm": float(m.ObjVal),
        "objectif_relaxation": analyse["objectif_relaxation"],
        "ecart_relaxation_pct": analyse["ecart_relaxation_pct"],
        "arrondi_realisable": analyse["arrondi_realisable"],
        "objectif_arrondi": analyse["objectif_arrondi"],
        "noeuds_branch_and_bound": analyse["noeuds_bb"],
        "gap_mip_pct": analyse["gap_mip_pct"],
        "nb_variables": int(m.NumVars),
        "nb_variables_entieres": int(m.NumIntVars),
        "nb_contraintes": int(m.NumConstrs),
        "source_temps": source_temps,
        "source_puissance": source_puissance,
        "temps_calcul_s": round(time.perf_counter() - t0, 3),
    }

    return {
        "status": statut,
        "objective": float(m.ObjVal),
        "tables": {
            "stations": df_stations,
            "plan_recharge": df_plan,
            "sites": df_sites,
            "vehicules": df_veh,
            "charge_par_periode": df_charge,
            "relaxation": analyse["table"],
        },
        "kpis": kpis,
        "outputs": outputs,
    }


def _analyse_relaxation(m, y, n, sites, budget, f, cb) -> dict:
    """Relaxation linéaire, arrondi de (y, n) et statistiques de Branch and Bound (CH3).

    Avec une contrainte de charge fixe n <= N_max·y, la relaxation choisit
    y = n / N_max : elle ne paie qu'une fraction du coût fixe, d'où un écart
    important avec la solution entière. L'arrondi au plus proche de (y, n) est
    ensuite fixé dans une copie du modèle pour voir s'il reste réalisable et ce
    qu'il coûte.
    """
    noeuds = int(m.NodeCount)
    gap = float(m.MIPGap) * 100 if m.IsMIP else 0.0
    obj_entier = float(m.ObjVal)

    relax = m.relax()
    relax.Params.OutputFlag = 0
    relax.optimize()
    ok = relax.Status == GRB.OPTIMAL
    obj_lp = float(relax.ObjVal) if ok else float("nan")
    y_lp = {s: relax.getVarByName(y[s].VarName).X for s in sites} if ok else {}
    n_lp = {s: relax.getVarByName(n[s].VarName).X for s in sites} if ok else {}

    y_arr = {s: int(v >= 0.5) for s, v in y_lp.items()}
    n_arr = {s: int(math.floor(v + 0.5)) for s, v in n_lp.items()}
    cout_arr = sum(f[s] * y_arr.get(s, 0) + cb * n_arr.get(s, 0) for s in sites)
    realisable, obj_arr = False, None
    if ok:
        essai = m.copy()
        essai.Params.OutputFlag = 0
        for s in sites:
            vy, vn = essai.getVarByName(y[s].VarName), essai.getVarByName(n[s].VarName)
            vy.LB = vy.UB = y_arr[s]
            vn.LB = vn.UB = n_arr[s]
        essai.optimize()
        realisable = essai.SolCount > 0
        obj_arr = round(float(essai.ObjVal), 2) if realisable else None

    table = pd.DataFrame([{
        "site": s,
        "y_relaxation": round(y_lp.get(s, float("nan")), 4) + 0.0,  # évite « -0.0 »
        "n_relaxation": round(n_lp.get(s, float("nan")), 4) + 0.0,
        "y_arrondi": y_arr.get(s), "n_arrondi": n_arr.get(s),
        "y_entier": int(y[s].X > 0.5), "n_entier": int(round(n[s].X)),
    } for s in sites])
    ecart = (obj_entier - obj_lp) / obj_entier * 100 if obj_entier else 0.0
    return {
        "objectif_relaxation": round(obj_lp, 2),
        "ecart_relaxation_pct": round(ecart, 2) + 0.0,
        "noeuds_bb": noeuds,
        "gap_mip_pct": round(gap, 4),
        "arrondi_realisable": bool(realisable and cout_arr <= budget + 1e-6),
        "objectif_arrondi": obj_arr,
        "table": table,
    }
