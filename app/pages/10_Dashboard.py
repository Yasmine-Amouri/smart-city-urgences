"""Tableau de bord — KPI de toute la chaîne (M1 → M7)."""
import sys
from io import BytesIO
from pathlib import Path

import pandas as pd
import streamlit as st

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from core.pipeline import resume, run_pipeline  # noqa: E402

st.title("Tableau de bord — KPI de la chaîne")
st.caption("Résultats de la chaîne complète sur la ville fictive (données mock de la chaîne).")


@st.cache_data(show_spinner="Exécution de la chaîne…")
def chaine():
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


resultats = chaine()

st.subheader("Statut des modules")
st.dataframe(resume(resultats).astype(str), width="stretch")

st.subheader("KPI par module")
for module, res in resultats.items():
    with st.expander(f"{module} — {res.get('status')}"):
        kpis = res.get("kpis") or {}
        if kpis:
            tableau = pd.DataFrame(list(kpis.items()), columns=["indicateur", "valeur"])
            st.dataframe(tableau.astype(str), width="stretch")
        else:
            st.write("Pas encore de KPI pour ce module.")

st.subheader("Export de toute la chaîne")
fichier = excel_chaine(resultats)
if fichier:
    st.download_button(
        "Télécharger les résultats de la chaîne (Excel)",
        data=fichier,
        file_name="chaine_smart_city.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )