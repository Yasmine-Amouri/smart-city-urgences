"""Accueil de l'application Smart City : présentation, choix du scénario,
bouton « Tout résoudre » et accès aux pages des modules.

Le bouton lance l'orchestrateur (core/pipeline.py) sur un gouvernorat. Les
résultats sont gardés dans st.session_state["pipeline"] pour que le tableau de
bord et la page de comparaison des scénarios puissent les relire.
"""

import json
import sys
import time
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.loader import LISTE_GOUVERNORATS  # noqa: E402
from core.ui import PAGES, configurer_page, ligne_kpi, page_existe  # noqa: E402

SCENARIOS = ROOT / "data" / "scenarios"
NOMS_SCENARIOS = {
    "S0": "Référence — crue moyenne",
    "S1": "Crue centennale",
    "S2": "Panne de la centrale principale",
    "S3": "Budget réduit de 20 %",
    "S4": "Carburant +30 %",
    "S5": "Base de secours inondée",
}
MODULES = {"m1": "Budget", "m8": "Réseau inondé", "m2": "Capteurs", "m3": "Bases",
           "m4": "Ordonnancement", "m6": "Énergie", "m5": "Tournées", "m7": "Recharge"}

configurer_page("Smart City — Urgences")
st.title("Smart City — Gestion des urgences")
st.write(
    "Cette application regroupe les modules de préparation aux inondations et "
    "de gestion des urgences. Choisissez une page dans le menu à gauche."
)
st.markdown(
    "Une **inondation majeure** sert de fil rouge : huit modèles d'optimisation "
    "(Python + Gurobi) préparent la ville, protègent les infrastructures critiques "
    "et gèrent l'intervention. Les sorties de chaque module alimentent les suivants :"
)
st.code("M1 Budget → M8 Réseau inondé → M2 Capteurs → M3 Bases → M4 Ordonnancement\n"
        "  → M6 Énergie → M5 Tournées → M7 Recharge", language=None)


# ---- Tout résoudre ----------------------------------------------------------
def _params_scenario(fichier: Path) -> dict:
    """Paramètres d'un scénario rangés par module ({"m3": {...}, ...}).

    Accepte aussi {"params": {"m3": {...}}}. Un fichier vide ({}) = paramètres
    par défaut. Le moteur de scénarios (core/scenarios.py) pourra remplacer
    cette lecture quand il sera prêt.
    """
    contenu = json.loads(fichier.read_text(encoding="utf-8") or "{}")
    contenu = contenu.get("params", contenu) if isinstance(contenu, dict) else {}
    return {m: v for m, v in contenu.items() if m in MODULES and isinstance(v, dict)}


st.header("Tout résoudre")
fichiers = sorted(SCENARIOS.glob("S*.json"))
c1, c2, c3 = st.columns([2, 2, 1])
gouv = c1.selectbox("Gouvernorat", LISTE_GOUVERNORATS, index=LISTE_GOUVERNORATS.index("Tunis"))
choix = c2.selectbox("Scénario", fichiers,
                     format_func=lambda f: f"{f.stem} — {NOMS_SCENARIOS.get(f.stem, f.stem)}")
c3.write("")
lancer = c3.button("Tout résoudre", type="primary", width="stretch")

if lancer and choix is not None:
    from core.pipeline import resume, run_pipeline
    try:
        params = _params_scenario(choix)
    except (OSError, ValueError) as erreur:
        st.error(f"Scénario {choix.name} illisible : {erreur}")
        st.stop()
    debut = time.perf_counter()
    with st.spinner(f"Chaîne complète sur {gouv}, scénario {choix.stem}…"):
        try:
            resultats = run_pipeline(gouvernorat=gouv, params=params)
        except Exception as erreur:  # données ou licence : on l'explique sans planter
            st.error(f"La chaîne s'est arrêtée : {erreur}")
            st.stop()
    st.session_state["pipeline"] = {
        "gouvernorat": gouv, "scenario": choix.stem, "params": params,
        "resultats": resultats, "resume": resume(resultats),
        "duree_s": round(time.perf_counter() - debut, 2),
    }

execution = st.session_state.get("pipeline")
if execution:
    res = execution["resultats"]
    tab = execution["resume"].copy()
    ok = tab["statut"].isin(["optimal", "time_limit"]).sum()
    st.success(f"Scénario {execution['scenario']} sur {execution['gouvernorat']} : "
               f"{ok}/{len(tab)} modules résolus en {execution['duree_s']} s.")
    m7 = res.get("m7", {}).get("kpis", {})
    m3 = res.get("m3", {}).get("kpis", {})
    m5 = res.get("m5", {}).get("kpis", {})
    ligne_kpi([
        ("Bases ouvertes (M3)", m3.get("nb_bases", "—")),
        ("Temps de réponse moyen (M3)",
         f"{m3['temps_moyen_min']:.1f} min" if "temps_moyen_min" in m3 else "—"),
        ("Distance des tournées (M5)",
         f"{m5['distance_km']:.1f} km" if "distance_km" in m5 else "—"),
        ("Bornes installées (M7)", m7.get("nb_bornes", "—")),
    ])
    tab.insert(1, "nom", tab["module"].map(MODULES))
    st.dataframe(tab, hide_index=True, width="stretch",
                 column_config={"objectif": st.column_config.NumberColumn(format="%.2f"),
                                "temps_s": st.column_config.NumberColumn("temps (s)",
                                                                          format="%.3f")})
    st.download_button("Résumé de la chaîne (CSV)", tab.to_csv(index=False).encode("utf-8"),
                       file_name=f"chaine_{execution['scenario']}.csv", mime="text/csv")
else:
    st.caption("Choisissez un gouvernorat et un scénario, puis lancez toute la chaîne. "
               "Un module pas encore codé ou en erreur ne bloque pas les autres.")

# ---- Pages des modules ------------------------------------------------------
st.header("Modules")
colonnes = st.columns(3)
for i, (chemin, libelle, classe) in enumerate(PAGES):
    with colonnes[i % 3].container(border=True):
        st.markdown(f"**{libelle}**  \n<small>{classe}</small>", unsafe_allow_html=True)
        if page_existe(chemin):
            st.page_link(chemin, label="Ouvrir la page", icon="➡️")
        else:
            st.caption("Page à venir")

st.subheader("Par où commencer ?")
st.markdown(
    "- **Budget** : répartir le budget de préparation entre les catégories.\n"
    "- **Bases** : choisir les bases de secours et visualiser les résultats sur une carte.\n"
    "- **Recharge** : ouvrir les stations de recharge des véhicules électriques."
)
st.page_link("pages/5_Tournees.py", label="M5 — Calculer une tournée de ravitaillement")
st.page_link("pages/7_Recharge.py", label="M7 — Placer les bornes de recharge")

if execution:
    with st.expander("Détail des erreurs de la dernière exécution"):
        erreurs = pd.DataFrame([{"module": m, "erreur": r.get("erreur")}
                                for m, r in execution["resultats"].items() if r.get("erreur")])
        if len(erreurs):
            st.dataframe(erreurs, hide_index=True, width="stretch")
        else:
            st.write("Aucune erreur.")
