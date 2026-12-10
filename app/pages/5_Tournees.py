"""Page M5 · Tournées de ravitaillement sur les données de démonstration ou importées."""

import sys
from itertools import pairwise
from pathlib import Path
from zipfile import BadZipFile

import pandas as pd
import streamlit as st
from gurobipy import GurobiError
from streamlit_folium import st_folium

RACINE = Path(__file__).resolve().parents[2]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from core.loader import load_file  # noqa: E402
from core.maps import create_map  # noqa: E402
from core.pipeline import run_pipeline  # noqa: E402
from core.ui import (configurer_page, entete, excel_multi_onglets, importer_table,  # noqa: E402
                     ligne_kpi, navigation)
from modules.m5_tournees.entrees import noeud_depot, verifier_reseau_importe  # noqa: E402
from modules.m5_tournees.mocks import (  # noqa: E402
    charger_scenario_flotte_mock,
    construire_trajets,
)
from modules.m5_tournees.model import solve  # noqa: E402

MOCKS = RACINE / "data" / "mocks"
DEMONSTRATION = "Données de démonstration"
IMPORT = "Fichiers importés"
FICHIERS_RESEAU = {
    "nodes": ("Lieux (nodes)", ["node", "nom", "type", "zone", "site", "lat", "lon", "demande_vivres_t"]),
    "roads": ("Routes (roads)", ["origine", "destination", "temps_min", "distance_km", "inondee", "bidirectionnel"]),
    "bases": ("Bases ouvertes (m3_bases)", ["base"]),
}
FICHIERS_FLOTTE = {
    "flotte": ("Camions (m5_flotte)", ["vehicule", "base", "capacite_t", "kwh_par_km"]),
    "approvisionnement": ("Lots de M3 (approvisionnement)", ["zone", "base", "tonnes"]),
}


@st.cache_data(show_spinner=False)
def _charger_mocks():
    return {"nodes": load_file(MOCKS / "nodes.csv"), "roads": load_file(MOCKS / "roads.csv"),
            "bases": load_file(MOCKS / "m3_bases.csv")}


def _importer_entrees(flotte):
    fichiers = {**FICHIERS_RESEAU, **FICHIERS_FLOTTE} if flotte else FICHIERS_RESEAU
    donnees, sources, manquants = {}, [], []
    with st.expander("Importer les fichiers CSV ou Excel", expanded=True):
        st.caption("Importez toutes les tables du même réseau. Les routes inondées sont fermées.")
        for cle, (libelle, colonnes) in fichiers.items():
            try:
                table, source = importer_table(
                    libelle, None, f"m5_import_{cle}", colonnes=colonnes, types=("csv", "xlsx"),
                    aide=f"Colonnes attendues : {', '.join(colonnes)}.",
                )
            except (BadZipFile, KeyError, SyntaxError):
                st.error(f"{libelle} : le classeur Excel est illisible.")
                continue
            if source == "aucun fichier":
                manquants.append(libelle)
            if isinstance(table, pd.DataFrame):
                donnees[cle] = table
                sources.append(source)
        if manquants:
            st.info("Fichiers à fournir : " + ", ".join(manquants) + ".")
        if len(donnees) != len(fichiers):
            return None
        try:
            donnees["nodes"], donnees["roads"] = verifier_reseau_importe(
                donnees["nodes"], donnees["roads"], donnees["bases"],
            )
        except ValueError as erreur:
            st.error(str(erreur))
            return None
        st.caption("Fichiers utilisés : " + ", ".join(sources) + ".")
    return donnees


def _afficher_indicateurs(resultat):
    kpis = resultat["kpis"]
    temps = kpis.get("temps_calcul_s")
    ligne_kpi([
        ("Distance totale", f"{kpis['distance_km']:.1f} km"),
        ("Charge livrée", f"{kpis['charge_t']:.1f} t"),
        ("Énergie estimée", f"{kpis['kwh']:.1f} kWh"),
        ("Statut", "Optimal" if resultat["status"] == "optimal" else "Temps limite"),
        ("Temps de calcul", "—" if temps is None else f"{float(temps):.2f} s"),
    ])
    if resultat["status"] == "time_limit":
        st.warning(f"Tournée réalisable, gap du solveur de {kpis['gap']:.1%}.")
    tables = {nom: table for nom, table in (resultat.get("tables") or {}).items()
              if isinstance(table, pd.DataFrame)}
    if tables:
        st.download_button(
            "Exporter tous les résultats (Excel)", excel_multi_onglets(tables, kpis),
            file_name="m5_tournees.xlsx", type="primary",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )


def _afficher_tournee(tournee, nodes, bases, distances, chemins, livraisons=None):
    tournee = tournee.sort_values("ordre")
    parcours = tournee["point"].tolist()
    etapes = list(pairwise(parcours))

    # Pour la carte, développer chaque étape en nœuds routiers sans modifier les arrêts livrés.
    trace = [parcours[0]]
    for paire in etapes:
        trace.extend(chemins[paire][1:])
    vehicule = tournee["vehicule"].iat[0]
    base_tournee = tournee["base"].iat[0]
    trace_carte = pd.DataFrame({
        "vehicule": vehicule,
        "base": base_tournee,
        "ordre": range(1, len(trace) + 1),
        "point": trace,
    })

    carte, arrets = st.columns([3, 2], gap="large")
    with carte:
        st.subheader("Carte de la tournée")
        st_folium(
            create_map(nodes, bases=bases.loc[bases["base"].eq(base_tournee)], tournees=trace_carte),
            height=490,
            use_container_width=True,
            returned_objects=[],
            key="m5_carte" if livraisons is None else f"m5_carte_flotte_{vehicule}",
        )
        st.caption("La distance suit les chemins les plus rapides sur les routes ouvertes.")

    with arrets:
        st.subheader("Ordre des arrêts")
        noms = nodes.set_index("node")["nom"]
        distances_par_paire = distances.set_index(["origine", "destination"])["distance_km"]
        tableau = pd.DataFrame({
            "Étape": tournee["ordre"].tolist(),
            "Nœud": parcours,
            "Lieu": noms.loc[parcours].tolist(),
            "Distance (km)": [None, *(distances_par_paire.at[paire] for paire in etapes)],
        })
        colonnes = ["Étape", "Lieu", "Distance (km)"]
        if livraisons is not None:
            tableau["Livré (t)"] = tableau["Nœud"].map(livraisons.set_index("point")["tonnes"])
            colonnes.append("Livré (t)")
        st.dataframe(
            tableau,
            hide_index=True,
            width="stretch",
            column_order=colonnes,
            column_config={
                "Étape": st.column_config.NumberColumn(width=50),
                "Lieu": st.column_config.TextColumn(width=165),
                "Distance (km)": st.column_config.NumberColumn("km", format="%.1f", width=64),
                "Livré (t)": st.column_config.NumberColumn(format="%.1f", width=74),
            },
        )
        st.download_button(
            "Télécharger les arrêts (CSV)",
            tableau.to_csv(index=False),
            file_name="m5_tournee.csv" if livraisons is None else f"m5_tournee_{vehicule}.csv",
            mime="text/csv",
        )

    if livraisons is None:
        st.subheader("Distance par étape")
        st.bar_chart(tableau.dropna(subset=["Distance (km)"]), x="Étape", y="Distance (km)")


def _afficher_flotte_demo():
    st.caption("Ville fictive · Allocations M3 et trajets M8")
    if st.sidebar.button("Calculer les tournées de la flotte", type="primary", width="stretch"):
        try:
            with st.spinner("Calcul des allocations et des tournées…"):
                data, params = charger_scenario_flotte_mock(MOCKS)
                resultats = run_pipeline(data=data, params=params)
        except (OSError, RuntimeError, ValueError) as erreur:
            st.session_state["m5_calcul_flotte"] = (None, None, str(erreur))
        else:
            st.session_state["m5_calcul_flotte"] = (data, resultats, None)

    calcul = st.session_state.get("m5_calcul_flotte")
    if calcul is None:
        st.info("Lancez le calcul pour afficher les tournées de la flotte de démonstration.")
        return

    data, resultats, erreur = calcul
    if erreur is not None:
        st.error(f"Impossible de calculer la flotte de démonstration. {erreur}")
        return

    resultat = resultats["m5"]
    if resultat["status"] not in {"optimal", "time_limit"}:
        erreur = resultat.get("erreur")
        for module in ("m8", "m3", "m5"):
            cause = resultats[module].get("erreur") or ""
            if cause.startswith("GurobiError:"):
                erreur = (
                    f"Gurobi n’a pas pu résoudre le modèle {module.upper()}. "
                    "Vérifiez l’installation et la licence."
                )
                break
        st.error(erreur or "Aucune tournée réalisable pour la flotte de démonstration.")
        return

    m8 = resultats["m8"]["outputs"]
    chemins = {
        (ligne.origine, ligne.destination): ligne.chemin.split(">")
        for ligne in m8["chemins"].itertuples(index=False)
    }
    _afficher_resultats_flotte(
        resultat, data["nodes"], resultats["m3"]["outputs"]["bases"], m8["temps"], chemins,
    )


def _afficher_resultats_flotte(resultat, nodes, bases, distances, chemins):
    _afficher_indicateurs(resultat)
    outputs = resultat["outputs"]
    livraisons = resultat["tables"]["livraisons"]
    charges = livraisons.groupby(["vehicule", "base"], as_index=False)["tonnes"].sum()
    camions = outputs["conso"].merge(charges, on=["vehicule", "base"], validate="one_to_one")
    if camions.empty:
        st.info("Aucun véhicule n’a de livraison à effectuer.")
        return

    st.subheader("Résultats par véhicule")
    st.dataframe(
        camions[["vehicule", "base", "tonnes", "distance_km", "kwh"]],
        hide_index=True,
        width="stretch",
        column_config={
            "vehicule": "Véhicule",
            "base": "Base",
            "tonnes": st.column_config.NumberColumn("Livré (t)", format="%.1f"),
            "distance_km": st.column_config.NumberColumn("Distance (km)", format="%.1f"),
            "kwh": st.column_config.NumberColumn("Énergie (kWh)", format="%.1f"),
        },
    )
    st.download_button(
        "Télécharger le bilan de la flotte (CSV)", camions.to_csv(index=False),
        file_name="m5_bilan_flotte.csv", mime="text/csv",
    )
    st.subheader("Distance par véhicule")
    st.bar_chart(camions.rename(columns={"vehicule": "Véhicule", "distance_km": "Distance (km)"}),
                 x="Véhicule", y="Distance (km)")
    vehicule = st.selectbox("Véhicule à afficher", sorted(camions["vehicule"]))
    _afficher_tournee(
        outputs["tournees"].loc[outputs["tournees"]["vehicule"].eq(vehicule)],
        nodes, bases, distances, chemins,
        livraisons.loc[livraisons["vehicule"].eq(vehicule)],
    )


def _formulaire_tournee(nodes, bases, demo):
    sites = nodes.loc[nodes["type"].eq("site")].set_index("site")
    zones = nodes.loc[nodes["type"].eq("zone")].set_index("node")
    bases_ouvertes = bases["base"].tolist()
    base_defaut = bases_ouvertes.index("S02") if demo and "S02" in bases_ouvertes else 0
    points_defaut = [point for point in ("N01", "N05", "N08") if point in zones.index] if demo else []

    with st.sidebar.form("m5_parametres_demo" if demo else "m5_parametres_import"):
        st.subheader("Paramètres de la tournée")
        base = st.selectbox(
            "Base de départ", bases_ouvertes, index=base_defaut,
            format_func=lambda site: f"{site} · {sites.at[site, 'nom']}",
        )
        points = st.multiselect(
            "Zones à livrer", zones.index.tolist(), default=points_defaut,
            format_func=lambda point: f"{zones.at[point, 'zone']} · {zones.at[point, 'nom']}",
        )
        capacite = st.number_input("Capacité utile (t)", min_value=0.0, value=35.0, step=1.0)
        consommation = st.number_input(
            "Consommation (kWh/km)", min_value=0.0, value=1.2, step=0.1, format="%.2f",
        )
        lancer = st.form_submit_button("Calculer la tournée", type="primary", width="stretch")

    return lancer, {"base": base, "points": points, "vehicule": "V1",
                    "capacite_t": capacite, "kwh_par_km": consommation}


def _calculer_local(donnees, params):
    nodes, roads, bases = donnees["nodes"], donnees["roads"], donnees["bases"]
    if "flotte" in donnees:
        lots = donnees["approvisionnement"]
        arrets = set(nodes.loc[nodes["site"].isin(lots["base"]) | nodes["zone"].isin(lots["zone"]), "node"])
    else:
        arrets = {noeud_depot(nodes, params["base"]), *params["points"]}
    distances, chemins = construire_trajets(roads, arrets)
    resultat = solve({**donnees, "distances": distances}, {"m3": {"bases": bases}}, params)
    return resultat, distances, chemins


def _afficher_calcul_local(donnees, cle, demo):
    flotte = "flotte" in donnees
    if flotte:
        lancer = st.sidebar.button("Calculer les tournées de la flotte", type="primary", width="stretch")
        params = {}
    else:
        lancer, params = _formulaire_tournee(donnees["nodes"], donnees["bases"], demo)

    calcul = st.session_state.get(cle)
    if calcul is not None and any(not table.equals(calcul[0][nom]) for nom, table in donnees.items()):
        st.session_state.pop(cle)
        calcul = None
    if lancer or (demo and calcul is None):
        with st.spinner("Calcul des tournées…"):
            try:
                resultat = _calculer_local(donnees, params)
            except GurobiError:
                calcul = (donnees, None, "Gurobi n’a pas pu résoudre le modèle. Vérifiez l’installation et la licence.")
            except (RuntimeError, ValueError) as erreur:
                calcul = (donnees, None, str(erreur))
            else:
                calcul = (donnees, resultat, None)
        st.session_state[cle] = calcul

    if calcul is None:
        st.info("Lancez le calcul dans la barre latérale pour afficher les résultats.")
        return
    _, sortie, erreur = calcul
    if erreur is not None:
        st.error(erreur)
        return

    resultat, distances, chemins = sortie
    nodes, bases = donnees["nodes"], donnees["bases"]
    if flotte:
        _afficher_resultats_flotte(resultat, nodes, bases, distances, chemins)
    else:
        _afficher_indicateurs(resultat)
        _afficher_tournee(resultat["outputs"]["tournees"], nodes, bases, distances, chemins)


configurer_page("M5 — Tournées de ravitaillement")
entete("M5", "Tournées de ravitaillement",
       "Ordre de passage des camions entre la base et les zones à livrer, sur les routes "
       "laissées ouvertes par l’inondation.")
navigation()
mode = st.sidebar.radio("Mode de calcul M5", ["Un véhicule", "Flotte"])
jeu = st.sidebar.radio("Jeu de données", [DEMONSTRATION, IMPORT])
flotte = mode == "Flotte"
if jeu == DEMONSTRATION:
    if flotte:
        _afficher_flotte_demo()
        st.stop()
    st.caption("Ville fictive · Routes inondées fermées")
    try:
        donnees = _charger_mocks()
    except (OSError, ValueError) as erreur:
        st.error(f"Impossible de charger les données de démonstration. {erreur}")
        st.stop()
    _afficher_calcul_local(donnees, "m5_demo_un_vehicule", demo=True)
else:
    cle = "m5_flotte_importee" if flotte else "m5_tournee_importee"
    donnees = _importer_entrees(flotte)
    if donnees is None:
        st.session_state.pop(cle, None)
        st.stop()
    _afficher_calcul_local(donnees, cle, demo=False)
