"""Page M4 — Ordonnancement des interventions (PLM, machines parallèles).

Structure « page type » : 1) données, 2) paramètres, 3) Résoudre, 4) KPI,
5) diagramme de Gantt, 6) tableaux + export.

Deux jeux de données :
- Tunisie : la chaîne M1 → M8 → M2 → M3 tourne d'abord sur le gouvernorat
(core/pipeline.py) ; M4 reçoit alors les vraies sorties amont.
- Ville fictive : mocks de data/mocks/, chaque table peut être remplacée par
un fichier importé (CSV, Excel ou JSON).

Le calcul n'est lancé qu'au clic sur « Résoudre » (et une première fois à
l'ouverture de la page) : le solveur peut prendre jusqu'à la limite de temps.
"""

import json
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from gurobipy import GurobiError

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from core.loader import LISTE_GOUVERNORATS  # noqa: E402
from core.ui import (configurer_page, entete, importer_table, kpis_solveur,  # noqa: E402
                    ligne_kpi, navigation, tableaux_et_export)
from modules.m4_ordonnancement.model import PARAMS_DEFAUT, solve  # noqa: E402

MOCKS = RACINE / "data" / "mocks"
REEL = "Tunisie — un gouvernorat (chaîne M1 → M3)"
FICTIF = "Ville fictive (data/mocks)"

# Couleurs du thème (.streamlit/config.toml)
C_TRAJET = "#9aabb2"    # trajet de l'équipe (gris)
C_A_TEMPS = "#5cc08a"   # intervention terminée avant l'échéance
C_RETARD = "#ff6b6b"    # intervention en retard
C_ECHEANCE = "#e6c14f"  # échéance
C_FOND = "#0d1c24"

configurer_page("M4 — Ordonnancement des interventions")
entete("M4", "Ordonnancement des interventions",
    "Quelle équipe traite quelle intervention, et dans quel ordre, pour minimiser le retard "
    "total pondéré par l'urgence (équipes = machines parallèles, interventions = jobs).")
navigation()


def _espaces(x) -> str:
    """Séparateur de milliers : espace."""
    return f"{x:,.2f}".replace(",", " ")


# ---- 1) Données -------------------------------------------------------------
@st.cache_data(show_spinner="Exécution de la chaîne M1 → M3 sur le gouvernorat…")
def _chaine(gouvernorat: str):
    """Entrées de M4 sur données réelles : on lance la chaîne jusqu'à M3 (sans M4 ni après)."""
    from core.pipeline import charger_donnees, charger_solveurs, resume, run_pipeline
    amont = ("m1", "m8", "m2", "m3")
    solveurs = {m: (s if m in amont else None) for m, s in charger_solveurs().items()}
    data = charger_donnees(gouvernorat)
    resultats = run_pipeline(data=data, solveurs=solveurs)
    upstream = {}
    for module in amont:
        sorties = resultats[module].get("outputs") or {}
        if sorties:
            upstream[module] = sorties
            upstream.update(sorties)
    etat = resume({m: resultats[m] for m in amont})
    return data["nodes"], upstream, etat


with st.expander("1. Données reçues de M2, M3 et M8", expanded=False):
    source = st.radio("Jeu de données", [FICTIF, REEL], horizontal=True, key="m4_source")
    if source == REEL:
        gouv = st.selectbox("Gouvernorat", LISTE_GOUVERNORATS,
                            index=LISTE_GOUVERNORATS.index("Tunis"))
        try:
            nodes, upstream, etat = _chaine(gouv)
        except Exception as erreur:  # licence Gurobi, données… : message lisible
            st.error(f"La chaîne amont n'a pas pu tourner : {erreur}")
            st.stop()
        upstream = dict(upstream)
        empreinte = ("reel", gouv)
        st.caption("Statut des modules amont : si M3 ne renvoie aucune base, M4 ne peut pas "
                "former d'équipes.")
        st.dataframe(etat, hide_index=True, width="stretch")
    else:
        st.write("Mocks communs de `data/mocks/`. Vous pouvez importer vos propres fichiers.")
        c1, c2, c3 = st.columns(3)
        with c1:
            nodes, _ = importer_table(
                "Zones et sites (nodes)", MOCKS / "nodes.csv", "m4_nodes",
                colonnes=["node", "zone", "site", "type", "risque", "population",
                        "duree_intervention_h", "lat", "lon"])
            bases, _ = importer_table("Bases ouvertes M3 (base)", MOCKS / "m3_bases.csv",
                                    "m4_bases", colonnes=["base"])
        with c2:
            temps, _ = importer_table(
                "Temps M8 (origine, destination, temps_min)", MOCKS / "m8_temps.csv",
                "m4_temps", colonnes=["origine", "destination", "temps_min"])
            isolees, _ = importer_table("Zones isolées M8 (zone)", MOCKS / "m8_isolees.csv",
                                        "m4_isolees", colonnes=["zone"])
        with c3:
            couverture, _ = importer_table(
                "Détection M2 (zone, heure_detection_h)", MOCKS / "m2_couverture.csv",
                "m4_couverture", colonnes=["zone", "heure_detection_h"])
        if any(t is None for t in (nodes, bases, temps)):
            st.stop()  # importer_table a déjà affiché l'erreur
        upstream = {"bases": bases, "temps": temps}
        for cle_amont, valeur in (("isolees", isolees), ("couverture", couverture)):
            if valeur is not None:
                upstream[cle_amont] = valeur
        empreinte = ("fictif", *(int(pd.util.hash_pandas_object(t, index=False).sum())
                                 for t in (nodes, *upstream.values())))

    st.markdown("**Ce que M4 reçoit**")
    isolees_df = upstream.get("isolees")
    couv_df = upstream.get("couverture")
    ligne_kpi([
        ("Zones", int((nodes["type"] == "zone").sum())),
        ("Bases ouvertes (M3)", len(upstream["bases"])),
        ("Zones isolées (M8)", 0 if isolees_df is None else len(isolees_df)),
        ("Paires de temps de trajet (M8)", len(upstream["temps"])),
    ])
    onglets_donnees = st.tabs(["Bases (M3)", "Zones isolées (M8)", "Détection (M2)",
                            "Temps de trajet (M8)"])
    for onglet, table in zip(onglets_donnees,
                            [upstream["bases"], isolees_df, couv_df, upstream["temps"]]):
        with onglet:
            if isinstance(table, pd.DataFrame) and len(table):
                st.dataframe(table, hide_index=True, width="stretch", height=240)
            else:
                st.caption("Table vide ou absente : M4 utilise ses valeurs par défaut "
                        "(pas de zone isolée, détection à l'heure 0).")

zones_nodes = nodes[nodes["type"] == "zone"]
noms_zones = zones_nodes.set_index("zone")["nom"].to_dict() if "nom" in zones_nodes else {}

# ---- 2) Paramètres ----------------------------------------------------------
with st.sidebar:
    st.header("2. Paramètres")
    st.subheader("Interventions")
    nb_inter = st.slider("Nombre d'interventions", 4, 15, int(PARAMS_DEFAUT["nb_interventions"]),
                        help="Les zones les plus exposées (population × risque). "
                            "Taille conseillée : 10 à 15.")
    facteur = st.slider("Facteur d'interventions", 1.0, 2.0,
                        float(PARAMS_DEFAUT["facteur_interventions"]), 0.1,
                        help="S1 (crue centennale) : 1,6 soit 60 % d'interventions en plus.")
    delai = st.slider("Délai maximal avant échéance (h)", 1.0, 12.0,
                    float(PARAMS_DEFAUT["delai_max_h"]), 0.5,
                    help="Échéance = détection + durée + délai × (1 − risque / 10).")
    isolees_plus = st.multiselect(
        "Zones isolées supplémentaires (simulation)", zones_nodes["zone"].tolist(),
        format_func=lambda z: f"{z} — {noms_zones[z]}" if z in noms_zones else z,
        help="Une zone isolée n'est accessible que par une équipe nautique.")
    st.subheader("Équipes")
    nb_equipes = st.slider("Nombre d'équipes", 2, 6, int(PARAMS_DEFAUT["nb_equipes"]),
                        help="Réparties à tour de rôle sur les bases ouvertes par M3.")
    nb_naut = st.slider("dont équipes nautiques", 0, nb_equipes,
                        min(int(PARAMS_DEFAUT["nb_nautiques"]), nb_equipes),
                        help="Seules capables d'atteindre une zone isolée.")
    st.subheader("Solveur")
    limite = st.slider("Limite de temps (s)", 2, 60, int(PARAMS_DEFAUT["time_limit_s"]))
    lancer = st.button("3. Résoudre", type="primary", width="stretch")

params = {"nb_interventions": nb_inter, "facteur_interventions": facteur, "delai_max_h": delai,
        "nb_equipes": nb_equipes, "nb_nautiques": nb_naut, "time_limit_s": limite}
upstream_m4 = dict(upstream)
if isolees_plus:
    deja = set(isolees_df["zone"]) if isinstance(isolees_df, pd.DataFrame) else set()
    upstream_m4["isolees"] = pd.DataFrame({"zone": sorted(deja | set(isolees_plus))})
cle = (empreinte, json.dumps(params, sort_keys=True), tuple(isolees_plus))

# ---- 3) Résolution ----------------------------------------------------------
if lancer or ("m4_resultat" not in st.session_state and "m4_erreur" not in st.session_state):
    st.session_state["m4_cle_resolue"] = cle
    try:
        with st.spinner(f"Résolution du PLM avec Gurobi (limite {limite} s)…"):
            st.session_state["m4_resultat"] = solve({"nodes": nodes}, upstream_m4, params)
        st.session_state.pop("m4_erreur", None)
    except GurobiError as erreur:
        st.session_state["m4_erreur"] = (
            "Gurobi n'a pas pu résoudre le modèle" + (f" ({erreur})" if str(erreur) else "")
            + ". La licence d'évaluation limite la taille : réduisez le nombre d'interventions, "
            "le facteur ou le nombre d'équipes.")
        st.session_state.pop("m4_resultat", None)
    except (RuntimeError, ValueError) as erreur:
        st.session_state["m4_erreur"] = str(erreur)
        st.session_state.pop("m4_resultat", None)

if "m4_erreur" in st.session_state:
    st.error(st.session_state["m4_erreur"])
    st.stop()

if st.session_state.get("m4_cle_resolue") != cle:
    st.info("Les données ou les paramètres ont changé depuis le dernier calcul : "
            "cliquez sur « Résoudre » pour mettre à jour les résultats ci-dessous.")

res = st.session_state["m4_resultat"]
k, tables = res["kpis"], res["tables"]

if res["objective"] is None:
    st.error("Aucun planning réalisable : aucune équipe ne peut atteindre les zones "
            "retenues (zones isolées sans équipe nautique, ou zones sans route depuis les bases).")
    if len(tables.get("non_traitees", [])):
        st.dataframe(tables["non_traitees"], hide_index=True, width="stretch")
    st.stop()

# ---- 4) KPI -----------------------------------------------------------------
# M4 exprime le gap en fraction (0,25 = 25 %) ; core.ui l'affiche en pourcentage.
kpis_solveur({**res, "kpis": {**k, "gap_mip_pct": 100.0 * k["gap"]}}, "h pondérées")
ligne_kpi([
    ("Interventions planifiées", k["nb_interventions"], f"{k['nb_equipes']} équipes"),
    ("En retard", k["nb_en_retard"], f"sur {k['nb_interventions']}"),
    ("Temps de réponse moyen", f"{k['temps_reponse_moyen_h']:.2f} h",
    f"max {k['temps_reponse_max_h']:.2f} h"),
    ("Fin de la dernière intervention", f"{k['fin_derniere_h']:.2f} h"),
])
relax = k.get("valeur_relaxation")
if relax is not None:
    faible = " (les contraintes à grand M rendent la relaxation très faible)" if relax < 1e-6 else ""
    noeuds = f"{k['noeuds_bb']:,}".replace(",", " ")
    ecart = k.get("ecart_relaxation_pct")  # None si aucun retard (rien à comparer)
    ecart_txt = "écart sans objet (aucun retard)" if ecart is None else \
        f"écart avec l'entier {ecart:.2f} %"
    st.caption(f"Analyse CH3 : relaxation linéaire = {_espaces(relax)}, {ecart_txt}{faible} · "
            f"{noeuds} nœuds de branch-and-bound.")
if res["status"] == "time_limit":
    st.warning(f"La limite de temps a été atteinte avant la preuve d'optimalité (gap "
               f"{100 * k['gap']:.2f} %). Le planning est valide ; augmentez la limite de temps "
            "pour tenter de le prouver.")
if k["nb_non_traitees"]:
    st.warning(f"{k['nb_non_traitees']} intervention(s) écartée(s) : aucune équipe ne peut "
            "atteindre la zone (voir l'onglet Non traitées).")

# ---- 5) Diagramme de Gantt --------------------------------------------------
st.subheader("Diagramme de Gantt : une ligne par équipe, une barre par intervention")
planning = tables["planning"]
detail = tables["interventions"].set_index("intervention")
equipes = tables["equipes"].set_index("equipe")


def _ligne(equipe: str) -> str:
    """Libellé de la ligne d'une équipe : « E1 · S0215 (nautique) »."""
    e = equipes.loc[equipe]
    return f"{equipe} · {e['base']}" + (" (nautique)" if e["nautique"] else "")


fig = go.Figure()
vus = set()


def _legende(nom: str) -> bool:
    """Une seule entrée de légende par type de barre."""
    premiere = nom not in vus
    vus.add(nom)
    return premiere


for ligne in planning.itertuples(index=False):
    d = detail.loc[ligne.intervention]
    y = _ligne(ligne.equipe)
    trajet = max(0.0, ligne.fin_h - ligne.debut_h - float(d["duree_h"]))
    sur_place = ligne.fin_h - ligne.debut_h - trajet
    en_retard = ligne.retard_h > 1e-6
    survol = (f"<b>{ligne.intervention}</b> — zone {d['zone']}"
            f"<br>début {ligne.debut_h:.2f} h · fin {ligne.fin_h:.2f} h"
            f"<br>trajet {trajet:.2f} h · sur place {sur_place:.2f} h"
            f"<br>échéance {d['echeance_h']:.2f} h · retard {ligne.retard_h:.2f} h"
            f"<br>priorité {d['priorite']:.0f}"
            + ("<br>zone isolée (accès nautique)" if d["zone_isolee"] else ""))
    fig.add_trace(go.Bar(
        y=[y], x=[trajet], base=[ligne.debut_h], orientation="h",
        marker=dict(color=C_TRAJET), name="Trajet", legendgroup="trajet",
        showlegend=_legende("Trajet"), hovertemplate=survol + "<extra></extra>"))
    nom = "En retard" if en_retard else "À l'heure"
    fig.add_trace(go.Bar(
        y=[y], x=[sur_place], base=[ligne.debut_h + trajet], orientation="h",
        marker=dict(color=C_RETARD if en_retard else C_A_TEMPS,
                    line=dict(color=C_FOND, width=1)),
        text=[ligne.intervention], textposition="inside", insidetextanchor="middle",
        textfont=dict(color=C_FOND), name=nom, legendgroup=nom,
        showlegend=_legende(nom), hovertemplate=survol + "<extra></extra>"))
    fig.add_trace(go.Scatter(
        y=[y], x=[d["echeance_h"]], mode="markers",
        marker=dict(symbol="diamond", size=9, color=C_ECHEANCE,
                    line=dict(color=C_FOND, width=1)),
        name="Échéance", legendgroup="echeance", showlegend=_legende("Échéance"),
        hovertemplate=f"Échéance de {ligne.intervention} : {d['echeance_h']:.2f} h<extra></extra>"))

ordre = [_ligne(e) for e in equipes.index]  # toutes les équipes, même sans intervention
fig.update_layout(
    barmode="overlay", template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)", height=140 + 70 * len(ordre),
    margin=dict(l=10, r=10, t=10, b=10), legend=dict(orientation="h", y=-0.25, title_text=""),
    xaxis=dict(title="Heures depuis le début de la crise", rangemode="tozero",
            gridcolor="#25414d"),
    yaxis=dict(categoryorder="array", categoryarray=ordre, autorange="reversed",
            title="", gridcolor="#25414d"),
)
st.plotly_chart(fig, width="stretch")
st.caption("Gris : trajet depuis la base · vert : intervention terminée avant l'échéance · "
        "rouge : en retard · losange jaune : échéance. Une intervention ne commence jamais "
        "avant sa détection par M2.")

# ---- 6) Tableaux + export ---------------------------------------------------
st.subheader("Résultats")
planning_detaille = (planning
                    .merge(detail[["zone", "priorite", "echeance_h"]].reset_index(),
                            on="intervention")
                    .merge(equipes[["base", "nautique"]].reset_index(), on="equipe"))
planning_detaille = planning_detaille[["intervention", "zone", "equipe", "base", "nautique",
                                "debut_h", "fin_h", "echeance_h", "retard_h", "priorite"]]
tables_affichees = {"planning": planning_detaille, "interventions": tables["interventions"],
                    "equipes": tables["equipes"]}
if len(tables.get("non_traitees", [])):
    tables_affichees["non_traitees"] = tables["non_traitees"]
tableaux_et_export(
    tables_affichees, k, "m4_ordonnancement",
    libelles={"planning": "Planning", "interventions": "Interventions", "equipes": "Équipes",
        "non_traitees": "Non traitées"},
)