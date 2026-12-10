"""Tableau de bord — KPI de toute la chaîne (M1 → M7).

Affiche la dernière exécution lancée depuis l'accueil (même scénario, même
gouvernorat). Sans exécution, il lance la référence S0 sur Tunis.
"""
import sys
from io import BytesIO
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from core.pipeline import resume, run_pipeline  # noqa: E402

st.title("Tableau de bord — KPI de la chaîne")


@st.cache_data(show_spinner="Exécution de la chaîne de référence (S0, Tunis)…")
def chaine_reference():
    return run_pipeline()


def excel_chaine(resultats):
    """Un onglet par tableau de chaque module (nom : module_tableau, 31 caractères max)."""
    tampon = BytesIO()
    with pd.ExcelWriter(tampon) as writer:
        for module, res in resultats.items():
            for nom, tableau in (res.get("tables") or {}).items():
                if isinstance(tableau, pd.DataFrame) and not tableau.empty:
                    tableau.to_excel(writer, sheet_name=f"{module}_{nom}"[:31], index=False)
    return tampon.getvalue()


execution = st.session_state.get("pipeline")
if execution:
    resultats = execution["resultats"]
    st.caption(f"Scénario {execution['scenario']} sur {execution['gouvernorat']} "
               "(dernière exécution lancée depuis l'accueil).")
else:
    resultats = chaine_reference()
    st.caption("Aucune exécution lancée depuis l'accueil : résultats de la référence S0 sur Tunis. "
               "Lancez « Tout résoudre » sur l'accueil pour voir un autre scénario.")

st.subheader("Statut des modules")
tableau_statut = resume(resultats)
st.dataframe(tableau_statut.astype(str), width="stretch")

st.subheader("Temps de calcul par module")
temps = tableau_statut.dropna(subset=["temps_s"])
if not temps.empty:
    st.plotly_chart(px.bar(temps, x="module", y="temps_s",
                           labels={"module": "Module", "temps_s": "Temps (s)"}))

st.subheader("KPI par module")
modules_avec_kpi = [m for m, r in resultats.items()
                    if any(isinstance(v, (int, float)) for v in (r.get("kpis") or {}).values())]
if modules_avec_kpi:
    choisi = st.selectbox("Module", modules_avec_kpi,
                          format_func=lambda m: f"{m} — {resultats[m].get('status')}")
    kpis = resultats[choisi].get("kpis") or {}
    numeriques = pd.DataFrame(
        [(k, float(v)) for k, v in kpis.items() if isinstance(v, (int, float))
         and not isinstance(v, bool)],
        columns=["indicateur", "valeur"])
    st.plotly_chart(px.bar(numeriques, x="indicateur", y="valeur",
                           labels={"indicateur": "Indicateur", "valeur": "Valeur"}))
    st.dataframe(pd.DataFrame(list(kpis.items()), columns=["indicateur", "valeur"])
                 .astype(str), width="stretch")
else:
    st.write("Aucun module n'a produit de KPI numériques.")

st.subheader("Export de toute la chaîne")
fichier = excel_chaine(resultats)
if fichier:
    st.download_button(
        "Télécharger les résultats de la chaîne (Excel)",
        data=fichier,
        file_name="chaine_smart_city.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )