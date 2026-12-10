"""Page Scénarios S0–S5 : relance la chaîne complète pour chaque scénario et met les KPI côte à côte.

Structure « page type » (plan, section 7) : 1) choix des données (gouvernorat, scénarios),
2) paramètres, 3) bouton Lancer, 4) KPI en haut, 5) graphiques comparatifs,
6) tableaux + export.

Chaque scénario est un fichier JSON de data/scenarios/ qui modifie quelques paramètres
(voir core/scenarios.py). Les résultats sont gardés dans st.session_state["scenarios"].
"""

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from core.loader import LISTE_GOUVERNORATS  # noqa: E402
from core.scenarios import (REFERENCE, charger_scenario, comparer, lancer_scenario,  # noqa: E402
                            lister_scenarios, modifications, statuts)
from core.ui import configurer_page, entete, ligne_kpi, navigation, tableaux_et_export  # noqa: E402

COULEUR_REFERENCE = "#7f8c9a"
COULEUR_SCENARIO = "#3fa9d4"

# Tableau du plan (section 8) : ce que chaque scénario cherche à montrer.
LECTURE = {
    "S0": ("Tous", "Point de comparaison."),
    "S1": ("M8, M3, M5", "Les temps de trajet et les retards d'intervention restent-ils acceptables ?"),
    "S2": ("M6, M7", "Quelles charges sont délestées ? Les hôpitaux tiennent-ils ?"),
    "S3": ("M1 puis tous", "Quelles catégories perdent le plus ? Quelles contraintes deviennent actives ?"),
    "S4": ("M5, M6", "Le mix bascule-t-il vers les batteries et le solaire ?"),
    "S5": ("M3, M4, M5", "Combien coûte la perte d'une base en temps de réponse ?"),
}
# Indicateurs affichés par défaut dans la carte des écarts (KPI demandés par le plan).
INDICATEURS_CLES = [
    "Zones isolées (M8)", "Population couverte par les capteurs (%, M2)",
    "Temps de réponse moyen base→zone (min, M3)", "Vivres non livrés (t, M3)",
    "Retard total pondéré (M4)", "Interventions en retard (M4)", "Distance des tournées (km, M5)",
    "Énergie délestée (kWh, M6)", "Coût de l'énergie (DT, M6)", "Bornes installées (M7)",
]

configurer_page("Scénarios S0–S5")
navigation()
entete("", "Comparaison des scénarios",
       "La chaîne complète est relancée pour chaque scénario ; les KPI sont mis côte à côte")

# ---- 1) Données -------------------------------------------------------------
tous = lister_scenarios()
with st.expander("1. Données", expanded=True):
    c1, c2 = st.columns([1, 3])
    gouv = c1.selectbox("Gouvernorat", LISTE_GOUVERNORATS,
                        index=LISTE_GOUVERNORATS.index("Tunis"))
    noms = c2.multiselect(
        "Scénarios à comparer", tous, default=tous,
        format_func=lambda s: charger_scenario(s)["nom"],
        help=f"{REFERENCE} est la référence des écarts : gardez-le pour voir les variations.")
    description = pd.DataFrame([{
        "scénario": charger_scenario(s)["nom"],
        "modules les plus touchés": LECTURE.get(s, ("", ""))[0],
        "question à analyser": LECTURE.get(s, ("", ""))[1],
        "ce qui change": charger_scenario(s)["description"],
    } for s in tous])
    st.dataframe(description, hide_index=True, width="stretch")
    for s in noms:
        for remarque in charger_scenario(s)["remarques"]:
            st.info(f"**{s}** — {remarque}")

# ---- 2) Paramètres ----------------------------------------------------------
with st.sidebar:
    st.header("2. Paramètres")
    limite_m4 = st.slider("Limite de temps de M4 (s)", 1, 30, 5,
                          help="Sur Tunis M4 atteint sa limite de temps (relaxation faible) : "
                               "une limite courte accélère la comparaison sans changer le planning.")
    st.caption(f"≈ {len(noms) * (limite_m4 + 4)} s pour {len(noms)} scénario(s) sur Tunis.")
    lancer = st.button("3. Lancer les scénarios", type="primary", width="stretch",
                       disabled=not noms)

# ---- 3) Calcul --------------------------------------------------------------
cle = (gouv, tuple(noms), limite_m4)
if lancer and noms:
    from core.pipeline import charger_donnees
    debut = time.perf_counter()
    data = charger_donnees(gouv)
    par_scenario, durees, erreurs = {}, {}, {}
    barre = st.progress(0.0, text="Préparation…")
    for i, nom in enumerate(noms):
        barre.progress(i / len(noms), text=f"Scénario {nom} ({i + 1}/{len(noms)})…")
        t0 = time.perf_counter()
        try:
            par_scenario[nom] = lancer_scenario(nom, extra={"m4": {"time_limit_s": limite_m4}},
                                                data=data)
        except Exception as erreur:  # données, licence : le scénario est signalé, pas les autres
            par_scenario[nom], erreurs[nom] = {}, str(erreur)
        durees[nom] = time.perf_counter() - t0
    barre.empty()
    st.session_state["scenarios"] = {
        "cle": cle, "gouvernorat": gouv, "par_scenario": par_scenario, "durees": durees,
        "erreurs": erreurs, "duree_totale": time.perf_counter() - debut}

execution = st.session_state.get("scenarios")
if not execution:
    st.info("Choisissez le gouvernorat et les scénarios, puis cliquez sur « Lancer les "
            "scénarios » dans la barre latérale.")
    st.stop()
if execution["cle"] != cle:
    st.warning("Le gouvernorat, les scénarios ou la limite de temps ont changé depuis le dernier "
               "calcul : cliquez sur « Lancer les scénarios » pour mettre à jour. "
               "Les résultats ci-dessous sont ceux du calcul précédent.")

par_scenario = execution["par_scenario"]
noms_calcules = list(par_scenario)
tableau = comparer(par_scenario)
etat = statuts(par_scenario) if any(par_scenario.values()) else pd.DataFrame()

# ---- 4) KPI -----------------------------------------------------------------
nb_modules = int(etat.notna().sum().sum()) if len(etat) else 0
nb_ok = int(etat.isin(["optimal", "time_limit"]).sum().sum()) if len(etat) else 0
nb_erreurs = int((etat == "erreur").sum().sum()) + len(execution["erreurs"]) if len(etat) \
    else len(execution["erreurs"])
ligne_kpi([
    ("Scénarios calculés", f"{len(noms_calcules) - len(execution['erreurs'])}/{len(noms_calcules)}"),
    ("Modules résolus", f"{nb_ok}/{nb_modules}"),
    ("Modules en erreur", nb_erreurs),
    ("Durée totale", f"{execution['duree_totale']:.0f} s", f"sur {execution['gouvernorat']}"),
])
for nom, message in execution["erreurs"].items():
    st.error(f"Scénario {nom} : {message}")
if nb_erreurs and len(etat):
    pb = [f"{s}/{m}" for s in etat.columns for m in etat.index if etat.at[m, s] == "erreur"]
    if pb:
        st.warning("Modules en erreur : " + ", ".join(pb) +
                   ". Leurs KPI sont vides dans le tableau.")
if tableau.empty:
    st.error("Aucun indicateur disponible : tous les scénarios ont échoué.")
    st.stop()

# ---- 5) Graphiques ----------------------------------------------------------
st.subheader("Un indicateur, tous les scénarios")
indicateur = st.selectbox("Indicateur", tableau["Indicateur"].tolist(),
                          index=tableau["Indicateur"].tolist().index("Retard total pondéré (M4)")
                          if "Retard total pondéré (M4)" in set(tableau["Indicateur"]) else 0)
ligne = tableau.set_index("Indicateur").loc[indicateur, noms_calcules]
barres = pd.DataFrame({"scénario": ligne.index, "valeur": ligne.to_numpy(dtype=float)})
fig = px.bar(barres, x="scénario", y="valeur", text_auto=".4g", title=indicateur,
             color=barres["scénario"].eq(REFERENCE).map({True: "Référence", False: "Scénario"}),
             color_discrete_map={"Référence": COULEUR_REFERENCE, "Scénario": COULEUR_SCENARIO})
fig.update_layout(legend_title_text="", yaxis_title=None, xaxis_title=None)
st.plotly_chart(fig, width="stretch")

st.subheader(f"Écart à la référence {REFERENCE} (%)")
variation = pd.DataFrame()
if REFERENCE in noms_calcules and len(noms_calcules) > 1:
    base = tableau.set_index("Indicateur")
    ref = base[REFERENCE].astype(float)
    autres = [n for n in noms_calcules if n != REFERENCE]
    variation = pd.DataFrame({n: np.where(ref.abs() > 1e-9,
                                          (base[n].astype(float) - ref) / ref.abs() * 100, np.nan)
                              for n in autres}, index=base.index)
    choix = st.multiselect("Indicateurs", variation.index.tolist(),
                           default=[i for i in INDICATEURS_CLES if i in variation.index])
    if not choix:
        st.caption("Sélectionnez au moins un indicateur.")
    else:
        z, texte = [], []
        for ind in choix:
            ligne_z, ligne_t = [], []
            for n in autres:
                v, r = float(base.at[ind, n]), float(ref[ind])
                if np.isnan(v) or np.isnan(r):
                    valeur_z, valeur_t = np.nan, "n/d"
                elif abs(r) > 1e-9:
                    pct = (v - r) / abs(r) * 100
                    valeur_z, valeur_t = pct, f"{int(round(pct)):+d} %"
                elif abs(v) > 1e-9:  # référence nulle : variation absolue, couleur maximale
                    valeur_z, valeur_t = (100.0 if v > 0 else -100.0), f"{v:+g}"
                else:
                    valeur_z, valeur_t = 0.0, "0"
                ligne_z.append(valeur_z)
                ligne_t.append(valeur_t)
            z.append(ligne_z)
            texte.append(ligne_t)
        heat = go.Figure(go.Heatmap(
            z=z, x=autres, y=choix, zmin=-100, zmax=100, zmid=0, colorscale="RdBu_r",
            colorbar=dict(title="%"), text=texte, texttemplate="%{text}",
            hovertemplate="%{y}<br>%{x} : %{text}<extra></extra>"))
        heat.update_yaxes(autorange="reversed")
        heat.update_layout(height=70 + 34 * len(choix), margin=dict(l=10, t=10))
        st.plotly_chart(heat, width="stretch")
        st.caption("Bleu : baisse, rouge : hausse ; la couleur est bornée à ±100 % mais le texte "
                   "donne la vraie valeur. Quand la référence vaut 0, la cellule donne la variation "
                   "absolue (« +12 ») en couleur maximale. Une hausse n'est pas toujours "
                   "défavorable (couverture des capteurs, bornes installées).")
else:
    st.caption(f"Gardez {REFERENCE} et au moins un autre scénario pour voir les écarts.")

# ---- 6) Tableaux + export ---------------------------------------------------
st.subheader("Résultats")
modifs = pd.concat([modifications(charger_scenario(s)).assign(scénario=s) for s in noms_calcules],
                   ignore_index=True)[["scénario", "module", "paramètre", "valeur"]]
modifs["valeur"] = modifs["valeur"].astype(str)
tables = {"comparaison": tableau.round(3)}
if not variation.empty:
    tables["variation_pct"] = variation.round(1).reset_index()
if len(etat):
    tables["statuts"] = etat.reset_index(names="module")
tables["modifications"] = modifs
tableaux_et_export(tables, None, "scenarios_comparaison",
                   libelles={"comparaison": "Comparaison", "variation_pct": "Écarts (%)",
                             "statuts": "Statuts des modules", "modifications": "Paramètres modifiés"})
