"""M8 — Théorie des graphes : réseau routier inondé.

Rôle : représenter la ville comme un graphe et en tirer ce dont les autres
modules ont besoin, malgré les routes inondées :
- temps   : temps (et distance) de trajet entre chaque paire de lieux
            sélectionnés -> M3, M4, M5, M7 ;
- chemins : itinéraire correspondant (nœuds séparés par ">") -> cartes ;
- isolees : zones coupées du centre de commandement -> M3, M4, M7 ;
- tables["abris"] : itinéraire de chaque zone vers l'abri le plus proche (carte, KPI
            « temps d'accès aux abris » des scénarios). Un site inondé
            (params["sites_inondes"], scénario S5) ne sert plus d'abri.

Méthodes : Dijkstra (dijkstra.py) et BFS (bfs.py), codés à la main.
Vérification : le même plus court chemin écrit en PLNE et résolu par Gurobi
(plne.py) sur quelques paires ; tableau tables["verification_plne"].

Zone isolée : une équipe doit pouvoir y ALLER depuis le centre et en REVENIR.
On fait donc deux BFS depuis le centre, sur le graphe (zones atteignables) et
sur le graphe inversé (zones qui peuvent rejoindre le centre). Une zone est
isolée si elle manque à l'un des deux. Avec des routes toutes à double sens
les deux BFS donnent le même résultat, mais la définition reste juste si un
fichier importé contient des routes à sens unique.
"""

from __future__ import annotations

import time

import pandas as pd

from core.contracts import ModuleResult, check_outputs
from core.loader import validate_columns
from modules.m8_evacuation.bfs import bfs
from modules.m8_evacuation.dijkstra import dijkstra, reconstruire_chemin
from modules.m8_evacuation.graphe import (construire_graphe, inverser, nombre_arcs,
                                          routes_a_couper)
from modules.m8_evacuation.plne import COLONNES as COLONNES_PLNE
from modules.m8_evacuation.plne import comparer_avec_dijkstra

PARAMS_DEFAUT = {
    "facteur_inondation": 1.5,  # crue moyenne (S0) : temps d'un arc inondé × 1,5
    "routes_coupees": False,    # crue centennale (S1) : arcs inondés supprimés
    "centre_node": None,        # None => zone la plus peuplée de la sélection (comme M3)
    "paires_plne": 3,           # vérification Gurobi : centre -> N zones les plus loin (0 = non)
    "risque_coupure": None,     # ex. 10 : seules les routes inondées entre deux lieux de
                                # risque >= 10 sont coupées, les autres ralenties (proposition S1)
    "abris": None,              # None = sites qui peuvent accueillir (abris_par_type) ;
                                # "tous" = tous les sites ; ou une liste d'identifiants
    "sites_inondes": [],        # S5 : sites inondés (ex. ["S0051"]), retirés des abris.
                                # Dans la chaîne, recopié depuis m3.sites_interdits
                                # (core/pipeline.py, fusionner_params).
}

# Option 2 (en attendant l'avis du groupe) : un abri doit avoir des locaux et du
# personnel. Les vrais abris (écoles, salles de sport) ne sont pas dans les données.
MOTS_ABRI = ["hopital", "hospital", "chu", "clinique", "centre de sante", "csb",
             "centre medical", "medical", "centre hospitalier", "dispensaire", "maternite",
             "protection civil", "securite civile", "pompiers", "caserne", "fire station",
             "samu", "urgence", "poste secours", "zone d'incendie", "traumatologie",
             "sanitary", "disponceur", "protection maternelle",
             "مستشفى", "مستشفي", "مستوصف", "مركز الصحة", "مركز صحة", "حماية المدنية", "مصحة"]
MOTS_EXCLUS = ["cabinet", "ordre des", "laboratoire", "analyse", "pharmacie", "optique",
               "imagerie", "dyalise", "dialyse", "جراحة التجميل"]


def _sans_accents(texte: str) -> str:
    import unicodedata
    decompose = unicodedata.normalize("NFKD", str(texte).lower())
    return "".join(c for c in decompose if not unicodedata.combining(c))


def abris_par_type(sites: pd.DataFrame) -> list:
    """Sites qui peuvent accueillir des évacués, d'après leur nom.

    Garde hôpitaux, centres de santé, protection civile, casernes… et retire
    cabinets, laboratoires, pharmacies… Si aucun site ne correspond (ville
    fictive : « Station … »), tous les sites servent d'abri.
    """
    garde = []
    for site, nom in zip(sites["site"], sites["nom"]):
        n = _sans_accents(nom)
        if any(m in n for m in MOTS_ABRI) and not any(m in n for m in MOTS_EXCLUS):
            garde.append(site)
    return garde or list(sites["site"])


COLONNES_ABRIS = ["zone", "node", "nom", "abri", "abri_node", "abri_nom", "temps_min",
                  "distance_km", "chemin"]


def _abris(nodes: pd.DataFrame, df_temps: pd.DataFrame, df_chemins: pd.DataFrame,
           abris, inondes=()) -> pd.DataFrame:
    """Pour chaque zone, l'abri le plus rapide à rejoindre (sens zone -> abri : on évacue).

    Les données n'ont pas de type « abri » : par défaut, les sites qui peuvent
    accueillir (abris_par_type) ; abris="tous" pour tous les sites, ou une liste.
    Les sites inondés (scénario S5) sont ensuite retirés, quel que soit ce choix.
    Une zone sans aucun abri atteignable garde abri = None.
    """
    zones = nodes[nodes["type"] == "zone"][["zone", "node", "nom"]]
    sites = nodes[nodes["type"] == "site"]
    if "site" not in sites.columns:  # fichier sans sites : aucune zone n'a d'abri
        sites = sites.assign(site=pd.Series(dtype=object))
    if abris is None:
        sites = sites[sites["site"].isin(abris_par_type(sites))]
    elif abris != "tous":
        sites = sites[sites["site"].isin(abris)]
    sites = sites[~sites["site"].isin(list(inondes))]
    vers_site = dict(zip(sites["node"], sites["site"]))
    noms = dict(zip(sites["node"], sites["nom"]))

    t = df_temps[df_temps["origine"].isin(zones["node"]) & df_temps["destination"].isin(vers_site)]
    plus_proche = t.loc[t.groupby("origine")["temps_min"].idxmin()] if len(t) else t
    plus_proche = plus_proche.merge(df_chemins, on=["origine", "destination"], how="left")
    plus_proche = plus_proche.rename(columns={"origine": "node", "destination": "abri_node"})
    plus_proche["abri"] = plus_proche["abri_node"].map(vers_site)
    plus_proche["abri_nom"] = plus_proche["abri_node"].map(noms)
    return zones.merge(plus_proche, on="node", how="left")[COLONNES_ABRIS].reset_index(drop=True)


def _sites_inondes(nodes: pd.DataFrame, demandes) -> list:
    """Sites inondés (S5) présents dans la sélection ; un seul identifiant est accepté aussi."""
    if isinstance(demandes, str):
        demandes = [demandes]
    presents = set(nodes["site"].dropna()) if "site" in nodes.columns else set()
    return [s for s in (demandes or []) if s in presents]


def _verifier_plne(graphe, centre: str, df_temps: pd.DataFrame, n: int):
    """Compare Dijkstra et la PLNE (plne.py) sur les n trajets les plus longs depuis le centre.

    Ne fait jamais échouer M8 : sans Gurobi, le tableau est vide et le KPI
    explique pourquoi.
    """
    vide = pd.DataFrame(columns=COLONNES_PLNE)
    if n <= 0:
        return vide, "non demandée"
    depuis = df_temps[df_temps["origine"] == centre].nlargest(n, "temps_min")
    try:
        comp = comparer_avec_dijkstra(graphe, list(zip(depuis["origine"], depuis["destination"])))
    except Exception as erreur:  # pas de gurobipy, licence absente…
        return vide, f"indisponible ({type(erreur).__name__}: {erreur})"
    if comp.empty:
        return comp, "aucune paire reliée"
    ok = bool(comp["identiques"].all()) and bool(comp["relaxation_entiere"].all())
    return comp, "OK : mêmes temps, relaxation entière" if ok else "ÉCART : voir le tableau"


def _traitement(p: dict, nb_coupees: int, inondees: int) -> str:
    """Phrase courte pour les KPI : ce qu'on a fait des routes inondées."""
    if p["risque_coupure"] is not None:
        return (f"coupées entre deux lieux de risque >= {p['risque_coupure']:g} "
                f"({nb_coupees}), les autres ralenties × {p['facteur_inondation']:g}")
    if p["routes_coupees"]:
        return f"toutes coupées ({nb_coupees})"
    return f"ralenties × {p['facteur_inondation']:g}"


def _centre(zones: pd.DataFrame, centre_node) -> str:
    if centre_node is not None:
        return centre_node
    if zones.empty:
        raise ValueError("M8 : aucune zone dans data['nodes'] pour placer le centre.")
    return zones.sort_values("population", ascending=False)["node"].iloc[0]


def solve(data: dict, upstream: dict, params: dict) -> ModuleResult:
    """Temps de trajet, chemins et zones isolées sur le graphe routier inondé.

    Args:
        data: "nodes" (lieux sélectionnés, ex. un gouvernorat) et "roads"
            (réseau routier COMPLET : le filtrer découpe le graphe). Facultatif :
            "nodes_reseau" (tous les nœuds du réseau, pour le risque des deux bouts
            de chaque route avec risque_coupure ; sinon on prend "nodes").
        upstream: non utilisé (M8 tourne juste après M1).
        params: voir PARAMS_DEFAUT.
    """
    del upstream
    debut = time.perf_counter()
    p = {**PARAMS_DEFAUT, **(params or {})}

    nodes, roads = data["nodes"], data["roads"]
    validate_columns(nodes, ["node", "nom", "type", "zone", "population"], "nodes")
    validate_columns(roads, ["origine", "destination", "temps_min", "distance_km"], "roads")

    reseau = data.get("nodes_reseau", nodes)
    risque = dict(zip(reseau["node"], reseau["risque"])) if "risque" in reseau.columns else {}
    coupure = p["risque_coupure"]
    graphe = construire_graphe(roads, p["facteur_inondation"], p["routes_coupees"],
                               risque, coupure)
    nb_coupees = int(routes_a_couper(roads, p["routes_coupees"], risque, coupure).sum())
    selection = [n for n in nodes["node"] if n in graphe]

    # ---- Plus courts chemins (Dijkstra depuis chaque lieu sélectionné) ------
    lignes_temps, lignes_chemins = [], []
    for origine in selection:
        temps, km, pred = dijkstra(graphe, origine)
        for destination in selection:
            if destination == origine or destination not in temps:
                continue  # paire absente = pas de route
            lignes_temps.append((origine, destination, temps[destination], km[destination]))
            lignes_chemins.append((origine, destination,
                                   ">".join(reconstruire_chemin(pred, destination))))
    df_temps = pd.DataFrame(lignes_temps,
                            columns=["origine", "destination", "temps_min", "distance_km"])
    df_chemins = pd.DataFrame(lignes_chemins, columns=["origine", "destination", "chemin"])

    # ---- Connexité (BFS aller depuis le centre + BFS retour vers le centre) --
    zones = nodes[nodes["type"] == "zone"]
    centre = _centre(zones, p["centre_node"])
    if centre not in graphe:
        raise ValueError(f"M8 : le centre {centre} n'est relié à aucune route.")
    aller = bfs(graphe, centre)
    retour = bfs(inverser(graphe), centre)
    df_acces = pd.DataFrame({
        "zone": zones["zone"].to_numpy(),
        "node": zones["node"].to_numpy(),
        "nom": zones["nom"].to_numpy(),
        "atteignable_depuis_centre": zones["node"].isin(aller).to_numpy(),
        "peut_rejoindre_centre": zones["node"].isin(retour).to_numpy(),
    })
    df_acces["isolee"] = ~(df_acces["atteignable_depuis_centre"]
                           & df_acces["peut_rejoindre_centre"])
    df_isolees = df_acces.loc[df_acces["isolee"], ["zone"]].reset_index(drop=True)

    outputs = {"temps": df_temps, "chemins": df_chemins, "isolees": df_isolees}
    check_outputs("m8", outputs)

    # ---- Évacuation : chaque zone vers l'abri le plus proche -----------------
    inondes = _sites_inondes(nodes, p["sites_inondes"])
    df_abris = _abris(nodes, df_temps, df_chemins, p["abris"], inondes)
    t_abri = df_abris["temps_min"].dropna()

    # ---- Vérification de Dijkstra par la PLNE (Gurobi) ----------------------
    df_plne, verif_plne = _verifier_plne(graphe, centre, df_temps, int(p["paires_plne"]))

    inondees = int((roads["inondee"] == 1).sum()) if "inondee" in roads.columns else 0
    kpis = {
        "centre_node": centre,
        "nb_noeuds_graphe": len(graphe),
        "nb_arcs_graphe": nombre_arcs(graphe),
        "nb_routes_inondees": inondees,
        "nb_routes_coupees": nb_coupees,
        "traitement_inondation": _traitement(p, nb_coupees, inondees),
        "nb_lieux_selectionnes": len(selection),
        "nb_paires_reliees": len(df_temps),
        "nb_zones_isolees": len(df_isolees),
        "temps_moyen_min": float(df_temps["temps_min"].mean()) if len(df_temps) else None,
        "temps_max_min": float(df_temps["temps_min"].max()) if len(df_temps) else None,
        "temps_moyen_abri_min": float(t_abri.mean()) if len(t_abri) else None,
        "temps_max_abri_min": float(t_abri.max()) if len(t_abri) else None,
        "nb_zones_sans_abri": int(df_abris["abri"].isna().sum()),
        "sites_inondes": ", ".join(inondes) if inondes else "aucun",
        "verification_plne": verif_plne,
        "temps_calcul_s": round(time.perf_counter() - debut, 3),
    }
    return {
        "status": "optimal",  # Dijkstra donne la solution exacte
        "objective": None,    # pas de fonction objectif unique : un problème par paire
        "tables": {"temps": df_temps, "chemins": df_chemins, "accessibilite": df_acces,
                   "abris": df_abris,
                   "verification_plne": df_plne},
        "kpis": kpis,
        "outputs": outputs,
    }
