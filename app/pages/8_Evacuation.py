"""Page M8 — Réseau routier inondé : plus courts chemins, zones isolées, PLNE.

Structure « page type » : 1) données, 2) paramètres, 3) résolution (automatique,
M8 prend moins d'une seconde), 4) KPI, 5) trajet + carte, 6) avant / après,
7) tableaux + export.

« Avant inondation » = même réseau sans aucun effet de l'eau (aucune route
ralentie ni coupée). « Après » = le réglage choisi dans la barre latérale.

Si « Tout résoudre » a été lancé depuis l'accueil, la page démarre sur le même
gouvernorat et les mêmes paramètres M8 que le scénario choisi (lus dans
st.session_state["pipeline"]) : ses chiffres sont alors ceux de la chaîne.
"""

import io
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from streamlit_folium import st_folium

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from core.loader import LISTE_GOUVERNORATS, load_directory  # noqa: E402
from core.pipeline import fusionner_params  # noqa: E402
from core.ui import importer_table  # noqa: E402
from modules.m8_evacuation.carte import (COULEUR_ABRI, COULEUR_ACCESSIBLE,  # noqa: E402
                                         COULEUR_APRES,
                                         COULEUR_AVANT, COULEUR_COUPEE, COULEUR_EAU,
                                         COULEUR_ISOLEE, carte_evacuation, positions)
from modules.m8_evacuation.graphe import routes_a_couper  # noqa: E402
from modules.m8_evacuation.importation import (  # noqa: E402
    COLONNES_NODES, COLONNES_ROADS, preparer_import)
from modules.m8_evacuation.model import PARAMS_DEFAUT, abris_par_type, solve  # noqa: E402

BASE = RACINE / "data" / "base"
MOCKS = RACINE / "data" / "mocks"
CRUES = {
    "s0": "Crue moyenne (S0) : routes inondées ralenties",
    "s1": "Crue centennale (S1 proposé) : routes très exposées coupées",
    "tout": "Crue centennale, ancienne version : toutes les routes inondées coupées",
}
REEL = "Tunisie — un gouvernorat (data/base)"
FICTIF = "Ville fictive (data/mocks)"
IMPORT = "Importer vos fichiers (CSV, Excel ou JSON)"

st.set_page_config(page_title="M8 — Réseau routier inondé", layout="wide")
st.title("Réseau routier inondé")
st.caption("Module M8. Temps de trajet par Dijkstra, zones isolées par BFS, "
           "chemins contrôlés par une PLNE résolue avec Gurobi.")
constat = st.empty()  # la phrase-résultat, remplie une fois M8 calculé


# ---- 1) Données -------------------------------------------------------------
@st.cache_data(show_spinner="Chargement des données…")
def _donnees(source: str, gouvernorat: str):
    """(sélection, réseau routier complet, tous les nœuds pour les positions)."""
    if source == FICTIF:
        nodes = pd.read_csv(MOCKS / "nodes.csv")
        return nodes, pd.read_csv(MOCKS / "roads.csv"), nodes
    tous = pd.read_csv(BASE / "nodes.csv")
    selection = load_directory(BASE, gouvernorat=gouvernorat)["nodes"]
    return selection, pd.read_csv(BASE / "roads.csv"), tous


@st.cache_data(show_spinner="Calcul des plus courts chemins…")
def _m8(selection: pd.DataFrame, roads: pd.DataFrame, tous: pd.DataFrame, facteur: float,
        toutes_coupees: bool, coupure, centre: str, paires_plne: int, abris=None,
        inondes=()):
    return solve({"nodes": selection, "roads": roads, "nodes_reseau": tous}, {},
                 {"facteur_inondation": facteur, "routes_coupees": toutes_coupees,
                  "risque_coupure": coupure, "centre_node": centre,
                  "paires_plne": paires_plne,
                  "abris": list(abris) if abris is not None else None,
                  "sites_inondes": list(inondes)})


# ---- Scénario lancé depuis l'accueil (« Tout résoudre ») --------------------
execution = st.session_state.get("pipeline") or {}
# Paramètres M8 réellement utilisés par la chaîne (mêmes règles que run_pipeline, ex. S5)
accueil = fusionner_params(execution.get("params"))["m8"] if execution else {}
if accueil.get("risque_coupure") is not None:
    crue_accueil = "s1"
elif accueil.get("routes_coupees"):
    crue_accueil = "tout"
else:
    crue_accueil = "s0"


with st.expander("Données", expanded=False):
    source = st.radio("Jeu de données", [REEL, FICTIF, IMPORT], horizontal=True)
    gouv = ""
    if source == IMPORT:
        st.markdown("Deux fichiers : les **lieux** (zones, sites, carrefours) et les "
                    "**routes**. Sans fichier importé, la ville fictive sert d'exemple. "
                    "Téléchargez-la comme modèle :")
        m1, m2, _ = st.columns([1, 1, 2])
        m1.download_button("Modèle des lieux (CSV)", (MOCKS / "nodes.csv").read_bytes(),
                           "modele_lieux.csv", mime="text/csv")
        m2.download_button("Modèle des routes (CSV)", (MOCKS / "roads.csv").read_bytes(),
                           "modele_routes.csv", mime="text/csv")
        i1, i2 = st.columns(2)
        with i1:
            nodes_imp, src_nodes = importer_table(
                "Lieux (node, nom, type, zone, population)", MOCKS / "nodes.csv", "m8_nodes",
                colonnes=COLONNES_NODES,
                aide="type = zone, site ou carrefour. Facultatif : site, lat, lon, risque.")
        with i2:
            roads_imp, src_roads = importer_table(
                "Routes (origine, destination, temps_min, distance_km)", MOCKS / "roads.csv",
                "m8_roads", colonnes=COLONNES_ROADS,
                aide="Facultatif : inondee (0/1), bidirectionnel (0/1).")
        if not isinstance(nodes_imp, pd.DataFrame) or not isinstance(roads_imp, pd.DataFrame):
            st.stop()  # importer_table a déjà affiché l'erreur
        nodes_imp, roads_imp, erreurs, remarques = preparer_import(nodes_imp, roads_imp)
        for e in erreurs:
            st.error(e)
        if erreurs:
            st.stop()
        for r in remarques:
            st.info(r)
        st.caption(f"Fichiers utilisés : {src_nodes} et {src_roads}.")
        selection, roads, tous = nodes_imp, roads_imp, nodes_imp
    elif source == REEL:
        gouv_defaut = execution.get("gouvernorat")
        if gouv_defaut not in LISTE_GOUVERNORATS:
            gouv_defaut = "Tunis"
        gouv = st.selectbox("Gouvernorat", LISTE_GOUVERNORATS,
                            index=LISTE_GOUVERNORATS.index(gouv_defaut))
    if source != IMPORT:
        selection, roads, tous = _donnees(source, gouv)
    nb_inondees = int((roads["inondee"] == 1).sum())
    st.caption(f"{(selection['type'] == 'zone').sum()} zones et "
               f"{(selection['type'] == 'site').sum()} sites sélectionnés. Les chemins sont "
               f"calculés sur le réseau routier complet ({len(roads)} routes dont "
               f"{nb_inondees} inondées)"
               + (", sinon le graphe serait coupé aux limites du gouvernorat." if source == REEL
                  else "."))

zones = selection[selection["type"] == "zone"].sort_values("population", ascending=False)
noms = tous.set_index("node")["nom"].to_dict()  # aussi les carrefours hors sélection
types = selection.set_index("node")["type"].to_dict()


def _libelle(n: str) -> str:
    return f"{noms.get(n, '?')} ({types.get(n, '?')} {n})"


def _fr(x: float, decimales: int = 1) -> str:
    """Nombre à la française : 1 234,5 (espace insécable pour les milliers)."""
    return f"{x:,.{decimales}f}".replace(",", "\u202f").replace(".", ",")


# Noms de colonnes lisibles (affichage et export ; les sorties de M8 gardent les leurs)
LIBELLES = {
    "origine": "Origine", "destination": "Destination", "temps_min": "Temps (min)",
    "distance_km": "Distance (km)", "chemin": "Itinéraire (nœuds)", "zone": "Zone",
    "node": "Nœud", "nom": "Nom", "atteignable_depuis_centre": "Atteignable depuis le centre",
    "peut_rejoindre_centre": "Peut rejoindre le centre", "isolee": "Isolée",
    "avant_min": "Avant (min)", "apres_min": "Après (min)", "retard_min": "Retard (min)",
    "etat": "État", "temps_dijkstra_min": "Dijkstra (min)", "temps_plne_min": "PLNE (min)",
    "temps_relaxation_min": "Relaxation linéaire (min)",
    "relaxation_entiere": "Relaxation déjà entière", "identiques": "Mêmes temps",
    "nb_arcs_sous_graphe": "Arcs du sous-graphe", "calcul_dijkstra_s": "Calcul Dijkstra (s)",
    "calcul_plne_s": "Calcul Gurobi (s)", "abri": "Abri", "abri_node": "Nœud de l'abri",
    "abri_nom": "Nom de l'abri",
}
KPI_LIBELLES = {
    "centre_node": "Centre de commandement", "nb_noeuds_graphe": "Nœuds du graphe",
    "nb_arcs_graphe": "Arcs du graphe", "nb_routes_inondees": "Routes inondées",
    "traitement_inondation": "Traitement des routes inondées",
    "nb_lieux_selectionnes": "Lieux sélectionnés", "nb_paires_reliees": "Trajets possibles",
    "nb_zones_isolees": "Zones isolées", "temps_moyen_min": "Temps moyen (min)",
    "temps_max_min": "Temps maximal (min)", "verification_plne": "Contrôle par Gurobi",
    "temps_calcul_s": "Temps de calcul (s)", "nb_routes_coupees": "Routes coupées",
    "temps_moyen_abri_min": "Temps moyen jusqu'à l'abri (min)",
    "temps_max_abri_min": "Temps maximal jusqu'à l'abri (min)",
    "nb_zones_sans_abri": "Zones sans abri accessible",
    "sites_inondes": "Sites inondés (retirés des abris)",
}


def _lisible(df: pd.DataFrame) -> pd.DataFrame:
    return df.rename(columns=LIBELLES)


# ---- 2) Paramètres ----------------------------------------------------------
with st.sidebar:
    st.header("Paramètres")
    crue = st.radio("Inondation", list(CRUES), index=list(CRUES).index(crue_accueil),
                    format_func=CRUES.get,
                    help="La crue centennale proposée coupe seulement les routes inondées "
                         "entre deux zones très exposées ; l'ancienne version les coupait "
                         "toutes (35 % du réseau).")
    toutes_coupees = crue == "tout"
    coupure = None
    if crue == "s1":
        coupure = st.slider("Couper une route si ses deux bouts ont un risque ≥", 6, 10,
                            int(accueil.get("risque_coupure") or 10),
                            help="Risque d'inondation des zones, de 6 à 10 dans les données. "
                                 "Les sites ont un risque 0 : leurs routes ne sont jamais "
                                 "coupées. Avec ces données, un seuil de 9 ou moins coupe "
                                 "déjà toutes les routes inondées.")
    facteur_defaut = 2.0 if crue == "s1" else float(PARAMS_DEFAUT["facteur_inondation"])
    if execution and crue == crue_accueil:  # même réglage que la chaîne de l'accueil
        facteur_defaut = float(accueil.get("facteur_inondation",
                                           PARAMS_DEFAUT["facteur_inondation"]))
    facteur = st.slider("Ralentissement d'une route inondée (×)", 1.0, 5.0, facteur_defaut,
                        0.1, disabled=toutes_coupees, key=f"facteur_{crue}",
                        help="Temps de parcours d'une route inondée non coupée multiplié "
                             "par ce facteur.")
    liste_centres = zones["node"].tolist()
    centre_accueil = accueil.get("centre_node")
    centre = st.selectbox("Centre de commandement", liste_centres,
                          index=liste_centres.index(centre_accueil)
                          if centre_accueil in liste_centres else 0,
                          format_func=_libelle,
                          help="Par défaut : la zone la plus peuplée (comme M3).")
    paires_plne = st.number_input("Vérification PLNE : nombre de trajets", 0, 5,
                                  int(PARAMS_DEFAUT["paires_plne"]),
                                  help="Les N trajets les plus longs depuis le centre sont "
                                       "recalculés par Gurobi. 0 = pas de vérification.")
    sites_sel = selection[selection["type"] == "site"]
    par_type = abris_par_type(sites_sel)
    if accueil.get("abris") == "tous":
        par_type = sites_sel["site"].tolist()
    elif isinstance(accueil.get("abris"), list):
        par_type = [s for s in accueil["abris"] if s in set(sites_sel["site"])]
    choix_abris = st.multiselect(
        "Sites servant d'abri", sites_sel["site"].tolist(), default=par_type,
        format_func=lambda s: sites_sel.set_index("site").at[s, "nom"],
        help="Les données n'ont pas de type « abri ». Par défaut : les sites qui peuvent "
             "accueillir des évacués (hôpitaux, centres de santé, protection civile, "
             "casernes), sans les cabinets, laboratoires ni pharmacies.")
    abris = tuple(choix_abris) if choix_abris else ("aucun",)
    inondes = tuple(st.multiselect(
        "Sites inondés (scénario S5)", sites_sel["site"].tolist(),
        default=[s for s in accueil.get("sites_inondes") or [] if s in set(sites_sel["site"])],
        format_func=lambda s: sites_sel.set_index("site").at[s, "nom"],
        help="Une base de secours inondée ne sert plus d'abri. Dans « Tout résoudre », "
             "les sites interdits de M3 sont automatiquement inondés ici."))
    afficher_routes = st.checkbox("Dessiner les routes sur la carte", True,
                                  help="Décocher si la carte est lente.")

# ---- 3) Résolution (avant et après inondation) ------------------------------
try:
    apres = _m8(selection, roads, tous, float(facteur), toutes_coupees, coupure, centre,
                int(paires_plne), abris, inondes)
    avant = _m8(selection, roads, tous, 1.0, False, None, centre, 0, abris)
except (ValueError, KeyError, TypeError) as e:
    st.error(f"M8 n'a pas pu tourner : {e}")
    st.stop()

ka, kv = apres["kpis"], avant["kpis"]

# ---- Lien avec l'accueil : mêmes paramètres que la chaîne ? -----------------
# On compare des résultats qui dépendent de chaque paramètre (crue, facteur, centre, abris).
KPI_COMPARES = ("centre_node", "nb_routes_coupees", "nb_zones_isolees", "nb_paires_reliees",
                "temps_moyen_min", "temps_moyen_abri_min", "sites_inondes")


def _arrondi(valeur):
    return round(valeur, 6) if isinstance(valeur, float) else valeur


if execution:
    m8_chaine = (execution.get("resultats") or {}).get("m8", {}).get("kpis", {})
    reglage_chaine = {k: _arrondi(m8_chaine.get(k)) for k in KPI_COMPARES}
    reglage_page = {k: _arrondi(ka.get(k)) for k in KPI_COMPARES}
    meme_lieu = source == REEL and gouv == execution.get("gouvernorat")
    if meme_lieu and reglage_page == reglage_chaine:
        st.info(f"Scénario {execution.get('scenario', '?')} lancé depuis l'accueil "
                f"({execution.get('gouvernorat')}) : la page affiche les mêmes résultats M8 "
                "que la chaîne. Changez les paramètres à gauche pour explorer.")
    else:
        st.warning(f"Les paramètres de la page ne sont plus ceux du scénario "
                   f"{execution.get('scenario', '?')} lancé depuis l'accueil "
                   f"({execution.get('gouvernorat')}) : les chiffres ci-dessous diffèrent de "
                   "ceux de la chaîne et du tableau de bord.")
ta, tv = apres["tables"], avant["tables"]
n_lieux = ka["nb_lieux_selectionnes"]

# ---- Phrase-résultat en tête de page ----------------------------------------
lieu = {REEL: gouv, FICTIF: "Ville fictive"}.get(source, "Vos données")
fois = _fr(facteur, 1).removesuffix(",0")
scenario = {"s0": f"crue moyenne (routes inondées × {fois})",
            "s1": "crue centennale",
            "tout": "crue centennale, toutes routes inondées coupées"}[crue]
if ka["nb_zones_isolees"]:
    constat.subheader(f"{lieu}, {scenario} : {ka['nb_zones_isolees']} zones sur {len(zones)} "
                      "sont coupées du centre de commandement.")
elif kv["temps_moyen_min"] and ka["temps_moyen_min"]:
    hausse = 100 * (ka["temps_moyen_min"] / kv["temps_moyen_min"] - 1)
    constat.subheader(f"{lieu}, {scenario} : aucune zone isolée, mais les trajets prennent "
                      f"{hausse:.0f} % de temps en plus.")

# ---- 4) KPI -----------------------------------------------------------------


def _ecart(n: int, suffixe: str = ""):
    """Delta affiché seulement s'il y a un changement par rapport à avant l'inondation."""
    return f"{n:+d}{suffixe}".replace("-", "−") if n else None


c = st.columns(4)
c[0].metric("Zones isolées", f"{ka['nb_zones_isolees']} sur {len(zones)}",
            _ecart(ka["nb_zones_isolees"] - kv["nb_zones_isolees"]), delta_color="inverse")
c[1].metric("Trajets possibles", f"{_fr(ka['nb_paires_reliees'], 0)} sur "
            f"{_fr(n_lieux * (n_lieux - 1), 0)}",
            _ecart(ka["nb_paires_reliees"] - kv["nb_paires_reliees"]), delta_color="normal")
moy_a, moy_v = ka["temps_moyen_min"], kv["temps_moyen_min"]
c[2].metric("Temps moyen d'un trajet", f"{_fr(moy_a)} min" if moy_a else "—",
            f"+{_fr(moy_a - moy_v)} min" if moy_a and moy_v and moy_a > moy_v
            else (f"−{_fr(moy_v - moy_a)} min" if moy_a and moy_v and moy_a < moy_v else None),
            delta_color="inverse")
nb_coupees = ka["nb_routes_coupees"]
c[3].metric("Routes inondées", _fr(ka["nb_routes_inondees"], 0),
            f"{_fr(nb_coupees, 0)} coupées" + ("" if toutes_coupees else f", autres × {fois}")
            if nb_coupees else f"temps × {fois}", delta_color="off")
controle = ka["verification_plne"]
if controle.startswith("OK"):
    controle = ("réussi, Gurobi trouve les mêmes temps que Dijkstra et la relaxation "
                "linéaire est déjà entière")
st.caption(f"Graphe de {_fr(ka['nb_noeuds_graphe'], 0)} nœuds et "
           f"{_fr(ka['nb_arcs_graphe'], 0)} arcs, calculé en {_fr(ka['temps_calcul_s'], 2)} s. "
           f"Contrôle par Gurobi : {controle}.")
if ka["nb_zones_isolees"] and ka["nb_paires_reliees"] < kv["nb_paires_reliees"]:
    st.warning("Le temps moyen ne compte que les trajets encore possibles : quand des zones "
               "sont isolées, il peut baisser alors que la situation est pire. "
               "Regardez aussi le nombre de zones isolées.")

# ---- Temps depuis le centre, avant / après (sert au trajet par défaut et à la partie 6)
depuis_v = tv["temps"][tv["temps"]["origine"] == ka["centre_node"]][["destination", "temps_min"]]
depuis_a = ta["temps"][ta["temps"]["origine"] == ka["centre_node"]][["destination", "temps_min"]]
comparaison = (zones[["node", "zone", "nom"]]
               .merge(depuis_v.rename(columns={"destination": "node", "temps_min": "avant_min"}),
                      on="node", how="left")
               .merge(depuis_a.rename(columns={"destination": "node", "temps_min": "apres_min"}),
                      on="node", how="left"))
comparaison = comparaison[comparaison["node"] != ka["centre_node"]]
comparaison["retard_min"] = comparaison["apres_min"] - comparaison["avant_min"]
comparaison["etat"] = comparaison["apres_min"].map(
    lambda t: "isolée" if pd.isna(t) else "accessible")

# ---- 5) Trajet + carte ------------------------------------------------------
st.subheader("Trajet entre deux lieux")
lieux = selection["node"].tolist()
c1, c2 = st.columns(2)
origine = c1.selectbox("Origine", lieux, index=lieux.index(centre), format_func=_libelle)
autres = [n for n in lieux if n != origine]
# Par défaut : la zone la plus retardée par l'inondation (la plus parlante à montrer)
plus_retardee = comparaison.dropna(subset=["retard_min"]).nlargest(1, "retard_min")["node"]
defaut = autres[-1]
if len(plus_retardee) and plus_retardee.iloc[0] in autres:
    defaut = plus_retardee.iloc[0]
destination = c2.selectbox("Destination", autres, index=autres.index(defaut), format_func=_libelle)


def _trajet(tables: dict):
    """(temps, km, liste de nœuds) pour origine -> destination, ou None si pas de route."""
    t = tables["temps"]
    ligne = t[(t["origine"] == origine) & (t["destination"] == destination)]
    if ligne.empty:
        return None
    ch = tables["chemins"]
    chemin = ch[(ch["origine"] == origine) & (ch["destination"] == destination)]["chemin"]
    return float(ligne["temps_min"].iloc[0]), float(ligne["distance_km"].iloc[0]), \
        chemin.iloc[0].split(">")


trajet_a, trajet_v = _trajet(ta), _trajet(tv)
c = st.columns(3)
if trajet_v:
    c[0].metric("Avant inondation", f"{_fr(trajet_v[0])} min", f"{_fr(trajet_v[1])} km",
                delta_color="off")
if trajet_a:
    retard = trajet_a[0] - trajet_v[0] if trajet_v else None
    c[1].metric("Après inondation", f"{_fr(trajet_a[0])} min",
                f"+{_fr(retard)} min" if retard else None, delta_color="inverse")
    c[2].metric("Tronçons de route", len(trajet_a[2]) - 1, f"{_fr(trajet_a[1])} km",
                delta_color="off")
    with st.expander(f"Itinéraire détaillé ({len(trajet_a[2]) - 1} tronçons)"):
        st.markdown(" → ".join(noms.get(n, n) for n in trajet_a[2]))
else:
    c[1].error("Aucune route après l'inondation : trajet impossible (équipe nautique, M4).")

risques = dict(zip(tous["node"], tous["risque"])) if "risque" in tous.columns else {}
masque_coupees = routes_a_couper(roads, toutes_coupees, risques, coupure)
vue = st.radio("Sur la carte", ["Trajet choisi", "Évacuation de chaque zone vers son abri"],
               horizontal=True)
vue_abris = vue != "Trajet choisi"
chemins_abris = [c.split(">") for c in ta["abris"]["chemin"].dropna()] if vue_abris else None
try:
    carte = carte_evacuation(positions(tous), selection, roads, ta["accessibilite"],
                             ka["centre_node"], masque_coupees,
                             chemin_apres=trajet_a[2] if trajet_a and not vue_abris else None,
                             chemin_avant=trajet_v[2] if trajet_v and not vue_abris else None,
                             afficher_routes=afficher_routes, chemins_abris=chemins_abris)
    st_folium(carte, height=560, use_container_width=True, returned_objects=[])
except (KeyError, ValueError):  # fichier importé sans lat / lon
    st.info("Pas de carte : il faut les colonnes « lat » et « lon » dans le fichier des lieux.")


def _pastille(couleur: str, texte: str, forme: str = "ligne") -> str:
    if forme == "point":
        dessin = (f"<span style='display:inline-block;width:11px;height:11px;border-radius:50%;"
                  f"background:{couleur};vertical-align:-1px'></span>")
    elif forme == "tirets":
        dessin = (f"<span style='display:inline-block;width:22px;border-top:3px dashed {couleur};"
                  "vertical-align:3px'></span>")
    else:
        dessin = (f"<span style='display:inline-block;width:22px;border-top:4px solid {couleur};"
                  "vertical-align:3px'></span>")
    return f"<span style='margin-right:18px;white-space:nowrap'>{dessin}&nbsp;{texte}</span>"


legende = [
    _pastille(COULEUR_ABRI, "évacuation vers l'abri le plus proche") if vue_abris else "",
    _pastille(COULEUR_APRES, "trajet après inondation") if not vue_abris else "",
    _pastille(COULEUR_AVANT, "trajet avant", "tirets") if not vue_abris else "",
    _pastille(COULEUR_EAU, "route inondée ralentie") if not toutes_coupees else "",
    _pastille(COULEUR_COUPEE, "route inondée coupée", "tirets") if nb_coupees else "",
    _pastille(COULEUR_ACCESSIBLE, "zone accessible", "point"),
    _pastille(COULEUR_ISOLEE, "zone isolée", "point"),
]
st.markdown(f"<div style='font-size:14px;line-height:2'>{''.join(legende)}</div>",
            unsafe_allow_html=True)

# ---- 6) Avant / après depuis le centre ---------------------------------------
reliees = comparaison.dropna(subset=["apres_min"]).nlargest(15, "retard_min")
if reliees.empty:
    st.subheader("Plus aucune zone n'est reliée au centre par la route.")
else:
    pire = reliees.iloc[0]
    st.subheader(f"Depuis le centre, {pire['nom']} est la plus retardée : "
                 f"{_fr(pire['avant_min'], 0)} → {_fr(pire['apres_min'], 0)} min.")
g1, g2 = st.columns([3, 2])
with g1:
    if not reliees.empty:
        # Haltères avant -> après, triées : le retard se lit à la longueur du trait.
        ordre = reliees.sort_values("retard_min")
        fig = go.Figure()
        for r in ordre.itertuples(index=False):
            fig.add_trace(go.Scatter(x=[r.avant_min, r.apres_min], y=[r.nom, r.nom],
                                     mode="lines", line=dict(color="#2c4a57", width=4),
                                     hoverinfo="skip", showlegend=False))
        fig.add_trace(go.Scatter(x=ordre["avant_min"], y=ordre["nom"], mode="markers",
                                 name="avant", marker=dict(color=COULEUR_AVANT, size=10)))
        fig.add_trace(go.Scatter(x=ordre["apres_min"], y=ordre["nom"], mode="markers+text",
                                 name="après", marker=dict(color=COULEUR_APRES, size=12),
                                 text=[f"+{_fr(d)}" for d in ordre["retard_min"]],
                                 textposition="middle right",
                                 textfont=dict(color=COULEUR_APRES, size=13)))
        fig.update_layout(height=max(320, 30 * len(ordre) + 80),
                          margin=dict(l=10, r=40, t=30, b=40),
                          xaxis_title="minutes depuis le centre", yaxis_title=None,
                          legend=dict(orientation="h", y=1.08, x=0),
                          plot_bgcolor="rgba(0,0,0,0)")
        fig.update_xaxes(gridcolor="#1f3a46", zeroline=False)
        st.plotly_chart(fig, width="stretch")
with g2:
    isolees = comparaison[comparaison["etat"] == "isolée"]
    if isolees.empty:
        st.success("Aucune zone isolée : toutes restent reliées au centre, à l'aller comme "
                   "au retour.")
    else:
        st.markdown(f"**{len(isolees)} zone{'s' if len(isolees) > 1 else ''} "
                    f"isolée{'s' if len(isolees) > 1 else ''}**")
        st.dataframe(_lisible(isolees[["zone", "nom", "avant_min"]]), hide_index=True,
                     width="stretch")
        st.caption("Ces zones ne sont plus reliées au centre par la route : M3 les exclut des "
                   "sites, M4 leur envoie une équipe nautique.")

# ---- 7) Évacuation vers l'abri le plus proche -------------------------------
abris_a = ta["abris"]
sans_abri = ka["nb_zones_sans_abri"]
moy_abri, max_abri = ka["temps_moyen_abri_min"], ka["temps_max_abri_min"]
if moy_abri is None:
    st.subheader("Aucune zone ne peut rejoindre un abri par la route.")
elif sans_abri:
    st.subheader(f"{sans_abri} zone{'s' if sans_abri > 1 else ''} sans abri accessible ; "
                 f"les autres rejoignent le leur en {_fr(moy_abri)} min en moyenne.")
else:
    pire_abri = abris_a.loc[abris_a["temps_min"].idxmax()]
    st.subheader(f"Chaque zone rejoint un abri en {_fr(moy_abri)} min en moyenne ; "
                 f"au pire {_fr(max_abri)} min ({pire_abri['nom']}).")
st.caption("Abri = site le plus rapide à rejoindre depuis la zone, parmi ceux qui peuvent "
           "accueillir (hôpital, centre de santé, protection civile, caserne ; liste modifiable "
           "dans la barre latérale). Les données n'ont pas de type « abri ». "
           "Choisissez « Évacuation "
           "de chaque zone vers son abri » au-dessus de la carte pour voir les itinéraires.")
if inondes:
    noms_inondes = ", ".join(noms.get(n, s) for s, n in zip(sites_sel["site"], sites_sel["node"])
                             if s in inondes)
    st.caption(f"Sites inondés, retirés des abris (scénario S5) : {noms_inondes}.")
c = st.columns(3)
moy_abri_v = kv["temps_moyen_abri_min"]
c[0].metric("Temps moyen jusqu'à l'abri", f"{_fr(moy_abri)} min" if moy_abri else "—",
            f"+{_fr(moy_abri - moy_abri_v)} min" if moy_abri and moy_abri_v
            and moy_abri > moy_abri_v else None, delta_color="inverse")
c[1].metric("Temps maximal", f"{_fr(max_abri)} min" if max_abri else "—")
c[2].metric("Zones sans abri accessible", f"{sans_abri} sur {len(zones)}",
            _ecart(sans_abri - kv["nb_zones_sans_abri"]), delta_color="inverse")
par_abri = (abris_a.dropna(subset=["abri"]).groupby("abri_nom")
            .agg(zones=("zone", "count"), temps_moyen_min=("temps_min", "mean"))
            .sort_values("zones", ascending=False).reset_index())
g1, g2 = st.columns([2, 3])
with g1:
    st.markdown("**Zones accueillies par abri**")
    st.dataframe(par_abri.rename(columns={"abri_nom": "Abri", "zones": "Zones",
                                          "temps_moyen_min": "Temps moyen (min)"}),
                 hide_index=True, width="stretch")
with g2:
    st.markdown("**Les zones les plus loin de leur abri**")
    plus_loin = abris_a.sort_values("temps_min", ascending=False, na_position="first").head(10)
    st.dataframe(_lisible(plus_loin[["nom", "abri_nom", "temps_min", "distance_km"]]),
                 hide_index=True, width="stretch")

# ---- 8) Tableaux + export ---------------------------------------------------
st.subheader("Résultats")
onglets = st.tabs(["Accessibilité", "Avant / après", "Temps", "Chemins", "Vérification PLNE",
                   "Abris"])
contenus = [ta["accessibilite"], comparaison, ta["temps"], ta["chemins"],
            ta["verification_plne"], ta["abris"]]
for onglet, df in zip(onglets, contenus):
    with onglet:
        st.dataframe(_lisible(df), width="stretch", hide_index=True)
with onglets[4]:
    st.caption("Même plus court chemin résolu par Gurobi sur un sous-graphe autour du chemin "
               "de Dijkstra (licence limitée à 2000 variables). "
               "« Relaxation déjà entière » : avec x "
               "continu entre 0 et 1, Gurobi trouve déjà une solution entière (matrice "
               "d'incidence totalement unimodulaire).")

tampon = io.BytesIO()
with pd.ExcelWriter(tampon, engine="openpyxl") as xl:
    for nom, df in [("Accessibilité", ta["accessibilite"]), ("Avant-après", comparaison),
                    ("Temps", ta["temps"]), ("Chemins", ta["chemins"]),
                    ("Vérification PLNE", ta["verification_plne"]), ("Abris", ta["abris"])]:
        _lisible(df).to_excel(xl, sheet_name=nom, index=False)
    pd.DataFrame({"Indicateur": [KPI_LIBELLES.get(k, k) for k in ka],
                  "Valeur": list(ka.values())}).to_excel(xl, sheet_name="Indicateurs",
                                                         index=False)
st.download_button("Exporter (Excel)", tampon.getvalue(), "m8_resultats.xlsx",
                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
