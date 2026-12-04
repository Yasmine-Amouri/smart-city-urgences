"""Page M3 — Bases de secours (PLNE) + réseau radio (Kruskal).

Structure « page type » : 1) données, 2) paramètres, 3) Résoudre,
4) KPI, 5) carte et graphiques, 6) tableaux + export.
"""

import io
import json
import sys
from pathlib import Path

import folium
import pandas as pd
import plotly.express as px
import streamlit as st
from streamlit_folium import st_folium

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from core.loader import LISTE_GOUVERNORATS, load_directory  # noqa: E402
from modules.m2_capteurs.model import solve as solve_m2  # noqa: E402
from modules.m3_bases.model import PARAMS_DEFAUT, solve  # noqa: E402

MOCKS = RACINE / "data" / "mocks"
# Pas de rouge : il est réservé aux zones sans route ou non desservies.
COULEURS = ["#1f77b4", "#ff7f0e", "#2ca02c", "#9467bd", "#8c564b", "#e377c2",
            "#17becf", "#bcbd22", "#7f7f7f"]

st.set_page_config(page_title="M3 — Bases de secours", layout="wide")
st.title("M3 — Bases de secours et réseau radio")
st.caption("PLNE de couverture par ensembles (CH3) + arbre couvrant minimal (Kruskal)")


# ---- 1) Données -------------------------------------------------------------
BASE = RACINE / "data" / "base"


def _csv(fichier, defaut):
    return pd.read_csv(fichier) if fichier is not None else pd.read_csv(MOCKS / defaut)


@st.cache_data(show_spinner="Chargement du gouvernorat…")
def _donnees_reelles(gouvernorat: str):
    """Zones et sites du gouvernorat (core.loader) + réseau routier COMPLET."""
    nodes_g = load_directory(BASE, gouvernorat=gouvernorat)["nodes"]
    return nodes_g, pd.read_csv(BASE / "roads.csv")


@st.cache_data(show_spinner="Couverture des capteurs (M2)…")
def _couverture_m2(nodes_g: pd.DataFrame, b_capteurs: float):
    """Sortie M2 sur le même extrait, pour exiger 2 bases dans les zones non couvertes."""
    params_m2 = json.loads((MOCKS / "m2_params.json").read_text(encoding="utf-8"))
    res = solve_m2({"nodes": nodes_g}, {"budgets": {"B_capteurs": b_capteurs}}, params_m2)
    return res["outputs"]["couverture"]


budgets_m1 = json.loads((MOCKS / "m1_budgets.json").read_text(encoding="utf-8"))
params_mock = {**PARAMS_DEFAUT,
               **json.loads((MOCKS / "m3_params.json").read_text(encoding="utf-8"))}

with st.expander("1. Données", expanded=True):
    source = st.radio("Jeu de données", ["Tunisie — un gouvernorat (data/base)",
                                         "Ville fictive (data/mocks)"], horizontal=True)
    reel = source.startswith("Tunisie")
    data = {}
    if reel:
        gouv = st.selectbox("Gouvernorat", LISTE_GOUVERNORATS,
                            index=LISTE_GOUVERNORATS.index("Grand Tunis"))
        nodes, data["roads"] = _donnees_reelles(gouv)
        st.caption("Zones et sites filtrés par `core.loader` (40 zones, 8 sites). Temps de trajet "
                   "provisoires calculés sur tout le réseau routier en attendant M8 ; couverture "
                   "des capteurs calculée par M2 sur le même extrait.")
        upstream = {}
        try:
            upstream["couverture"] = _couverture_m2(nodes, float(budgets_m1["B_capteurs"]))
        except Exception as e:  # M2 indisponible : M3 tourne sans cette information
            st.warning(f"M2 non exécuté ({e}) : pas d'exigence de 2 bases liée aux capteurs.")
    else:
        st.write("Mocks communs de `data/mocks/`. Vous pouvez importer vos fichiers.")
        c1, c2, c3 = st.columns(3)
        f_nodes = c1.file_uploader("nodes.csv (zones + sites)", type="csv")
        f_temps = c2.file_uploader("Temps M8 (origine, destination, temps_min)", type="csv")
        f_iso = c3.file_uploader("Zones isolées M8 (zone)", type="csv")
        f_cov = c1.file_uploader("Couverture M2 (zone, couverte, …)", type="csv")
        nodes = _csv(f_nodes, "nodes.csv")
        upstream = {
            "temps": _csv(f_temps, "m8_temps.csv"),
            "isolees": _csv(f_iso, "m8_isolees.csv"),
            "couverture": _csv(f_cov, "m2_couverture.csv"),
        }

sites_ids = nodes.loc[nodes["type"] == "site", "site"].tolist()
zones_ids = nodes.loc[nodes["type"] == "zone", "zone"].tolist()
zones_nodes = nodes.loc[nodes["type"] == "zone"].sort_values("population", ascending=False)

# ---- 2) Paramètres ----------------------------------------------------------
with st.sidebar:
    st.header("2. Paramètres")
    budget = st.number_input("Budget bases B_bases (DT, M1)", 0.0, 2e6,
                             float(budgets_m1["B_bases"]), step=10000.0)
    t_max = st.slider("T_max (min)", 5.0, 60.0, 30.0 if reel else float(params_mock["T_max_min"]),
                      1.0)
    seuil = st.slider("Risque élevé à partir de", 1, 10, int(params_mock["seuil_risque_eleve"]))
    interdits = st.multiselect("Sites interdits (ex. S5 : base inondée)", sites_ids)
    isolees_plus = st.multiselect("Zones isolées supplémentaires", zones_ids)
    epsilon = st.number_input("ε (DT / minute)", 0.0, 1000.0, float(params_mock["epsilon"]))
    if reel:
        st.subheader("Inondation (temps provisoires)")
        facteur = st.slider("Ralentissement des routes inondées (×)", 1.0, 5.0,
                            float(PARAMS_DEFAUT["facteur_inondation"]), 0.1)
        coupees = st.checkbox("Routes inondées coupées (crue centennale, S1)", False)
    st.subheader("Réseau radio")
    options_centre = zones_nodes["node"].tolist()
    defaut_centre = params_mock["centre_node"] if not reel else options_centre[0]
    centre = st.selectbox("Nœud du centre de commandement", options_centre,
                          index=options_centre.index(defaut_centre)
                          if defaut_centre in options_centre else 0,
                          format_func=lambda n: f"{n} — "
                          f"{zones_nodes.set_index('node').at[n, 'nom']}")
    cout_km = st.number_input("Coût au km (DT)", 0.0, 1e5, float(params_mock["cout_radio_km"]))
    relais = st.number_input("Coût d'un relais (DT)", 0.0, 1e6, float(params_mock["cout_relais_dt"]))
    lancer = st.button("3. Résoudre", type="primary", use_container_width=True)

params = {**params_mock, "T_max_min": t_max, "seuil_risque_eleve": seuil,
          "sites_interdits": interdits, "epsilon": epsilon, "centre_node": centre,
          "cout_radio_km": cout_km, "cout_relais_dt": relais}
if reel:
    params.update({"facteur_inondation": facteur, "routes_coupees": coupees})
if isolees_plus:
    deja = set(upstream["isolees"]["zone"]) if "isolees" in upstream else set()
    upstream["isolees"] = pd.DataFrame({"zone": sorted(deja | set(isolees_plus))})
upstream["budgets"] = {**budgets_m1, "B_bases": budget}
data["nodes"] = nodes
cle = (source, json.dumps(params, sort_keys=True, default=str), budget,
       tuple(isolees_plus), len(nodes), tuple(sites_ids))

# ---- 3) Résolution ----------------------------------------------------------
if lancer or st.session_state.get("m3_cle") != cle:
    st.session_state["m3_cle"] = cle
    try:
        st.session_state["m3_resultat"] = solve(data, upstream, params)
        st.session_state.pop("m3_erreur", None)
    except (RuntimeError, ValueError) as e:
        st.session_state["m3_erreur"] = str(e)
        st.session_state.pop("m3_resultat", None)

if "m3_erreur" in st.session_state:
    st.error(st.session_state["m3_erreur"])
    st.stop()

res = st.session_state["m3_resultat"]
k, tables = res["kpis"], res["tables"]

# ---- 4) KPI -----------------------------------------------------------------
c = st.columns(3)
c[0].metric("Statut", res["status"], f"{k['temps_calcul_s']:.2f} s · gap {k['gap_mip_pct']:.2f} %",
            delta_color="off")
c[1].metric("Bases ouvertes", k["nb_bases"])
c[2].metric("Coût des bases", f"{k['cout_bases_dt']:,.0f} DT",
            f"reste {k['budget_restant_dt']:,.0f} DT", delta_color="off")
c = st.columns(3)
c[0].metric("Réseau radio", f"{k['cout_radio_dt']:,.0f} DT", f"{k['nb_liaisons_radio']} liaisons",
            delta_color="off")
c[1].metric("Temps moyen", f"{k['temps_moyen_min']:.1f} min")
c[2].metric("Temps max", f"{k['temps_max_min']:.0f} min", f"T_max = {t_max:g} min",
            delta_color="off")
st.caption(f"Temps de trajet : {k['source_temps']} · modèle : {k['nb_variables']} variables, "
           f"{k['nb_contraintes']} contraintes · centre de commandement : {k['centre_node']}")
if k["zones_sans_redondance"]:
    st.warning(f"{k['zones_sans_redondance']} zone(s) n'ont pas la seconde base exigée "
               "(budget insuffisant) — voir la colonne manque_redondance.")
if k["zones_non_desservies"]:
    st.error(f"{k['zones_non_desservies']} zone(s) non desservie(s) : budget insuffisant pour "
             "leur ouvrir une base (rattachées à la base ouverte la plus proche).")
if k["penurie_t"] > 0:
    st.warning(f"Vivres : {k['penurie_t']:,.1f} t non livrées sur {k['demande_vivres_t']:,.1f} t "
               "(capacité des bases ouvertes insuffisante) — voir l'onglet Approvisionnement.")
if k["zones_hors_delai"]:
    st.info(f"{k['zones_hors_delai']} zone(s) sans base à moins de T_max : rattachée(s) "
            "à la base ouverte la plus proche par la route.")
if k["zones_sans_route"]:
    st.info(f"{k['zones_sans_route']} zone(s) sans accès routier (M8) : rattachée(s) à la "
            "base ouverte la plus proche, accès nautique (M4).")

# ---- 5) Carte ---------------------------------------------------------------
st.subheader("Carte : bases, affectation des zones et arbre radio")
pos = {r.zone: (r.lat, r.lon) for r in nodes[nodes["type"] == "zone"].itertuples()}
pos.update({r.site: (r.lat, r.lon) for r in nodes[nodes["type"] == "site"].itertuples()})
pos.update({r.sommet: (r.lat, r.lon) for r in tables["sommets_radio"].itertuples()})

carte = folium.Map(location=[nodes["lat"].mean(), nodes["lon"].mean()], zoom_start=12,
                   tiles="OpenStreetMap")
bases = tables["bases"]["base"].tolist()
couleur = {b: COULEURS[i % len(COULEURS)] for i, b in enumerate(bases)}

g_aff = folium.FeatureGroup("Affectation zone → base")
for r in tables["affectation"].itertuples():
    if r.base in pos:
        folium.PolyLine([pos[r.zone], pos[r.base]], color=couleur.get(r.base, "gray"),
                        weight=2, dash_array="6", tooltip=f"{r.zone} → {r.base}").add_to(g_aff)
    folium.CircleMarker(
        pos[r.zone], radius=7, fill=True, fill_opacity=0.8,
        color="red" if not (r.mode_acces == "route" or r.mode_acces.startswith("hors"))
        else couleur.get(r.base, "gray"),
        tooltip=f"{r.zone} — {r.nom} | base {r.base} | {r.mode_acces}",
    ).add_to(g_aff)
g_aff.add_to(carte)

g_radio = folium.FeatureGroup("Arbre radio (Kruskal)")
for r in tables["liaisons_radio"].itertuples():
    folium.PolyLine([pos[r.base_a], pos[r.base_b]], color="black", weight=4,
                    tooltip=f"{r.base_a} — {r.base_b} : {r.cout_dt:,.0f} DT").add_to(g_radio)
g_radio.add_to(carte)

g_sites = folium.FeatureGroup("Sites candidats")
for r in tables["sites"].itertuples():
    if r.ouverte:
        icone = folium.Icon(color="blue", icon="home")
    elif r.interdit:
        icone = folium.Icon(color="red", icon="ban", prefix="fa")
    else:
        icone = folium.Icon(color="lightgray", icon="circle", prefix="fa")
    folium.Marker((r.lat, r.lon), icon=icone,
                  tooltip=f"{r.site} — {r.nom} | {r.cout_fixe_dt:,.0f} DT"
                          f"{' | ouverte' if r.ouverte else ''}").add_to(g_sites)
cc = tables["sommets_radio"].query("type == 'centre'").iloc[0]
folium.Marker((cc.lat, cc.lon), icon=folium.Icon(color="black", icon="star"),
              tooltip=f"Centre de commandement ({cc.sommet})").add_to(g_sites)
g_sites.add_to(carte)
carte.fit_bounds([[nodes["lat"].min(), nodes["lon"].min()],
                  [nodes["lat"].max(), nodes["lon"].max()]])
folium.LayerControl().add_to(carte)
st_folium(carte, height=520, use_container_width=True, returned_objects=[])

# ---- Graphiques -------------------------------------------------------------
g1, g2 = st.columns(2)
with g1:
    aff = tables["affectation"].dropna(subset=["temps_min"])
    fig = px.bar(aff, x="zone", y="temps_min", color="base", title="Temps base → zone (min)",
                 color_discrete_map=couleur)
    fig.add_hline(y=params["T_max_min"], line_dash="dash", annotation_text="T_max")
    st.plotly_chart(fig, use_container_width=True)
with g2:
    rel = tables["relaxation"].melt(id_vars="site", value_vars=["y_relaxation", "y_entier"],
                                    var_name="solution", value_name="y")
    fig = px.bar(rel, x="site", y="y", color="solution", barmode="group",
                 title=f"Relaxation linéaire vs entier (écart {k['ecart_relaxation_pct']:.2f} %, "
                       f"{k['noeuds_branch_and_bound']} nœuds B&B)")
    st.plotly_chart(fig, use_container_width=True)

# ---- 6) Tableaux + export ---------------------------------------------------
st.subheader("Résultats")
onglets = st.tabs(["Affectation", "Sites", "Approvisionnement", "Liaisons radio",
                   "Trace de Kruskal", "Arêtes candidates", "Relaxation"])
for onglet, nom in zip(onglets, ["affectation", "sites", "approvisionnement", "liaisons_radio",
                                 "trace_kruskal", "aretes_candidates", "relaxation"]):
    with onglet:
        st.dataframe(tables[nom], use_container_width=True, hide_index=True)

tampon = io.BytesIO()
with pd.ExcelWriter(tampon, engine="openpyxl") as xl:
    for nom, df in tables.items():
        df.to_excel(xl, sheet_name=nom[:31], index=False)
    pd.DataFrame([k]).T.rename(columns={0: "valeur"}).to_excel(xl, sheet_name="kpis")
st.download_button("Exporter (Excel)", tampon.getvalue(), "m3_resultats.xlsx",
                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
