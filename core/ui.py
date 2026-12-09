"""Mise en page commune des pages Streamlit (squelette de l'IHM).

Chaque page de module suit la même « page type » (plan, section 7) :
    1) import ou choix des données   -> importer_table()
    2) paramètres modifiables        -> barre latérale de la page
    3) bouton Résoudre
    4) KPI en haut                   -> kpis_solveur() + ligne_kpi()
    5) carte ou graphique
    6) tableau des résultats + export -> tableaux_et_export()

Le thème (couleurs, police) est dans .streamlit/config.toml ; ce module ne
fait que la structure, pour que les dix pages se ressemblent.

Utilisation minimale dans une page :

    from core.ui import configurer_page, entete, importer_table, kpis_solveur
    configurer_page("M7 — Bornes de recharge")
    entete("M7", "Bornes de recharge", "Où ouvrir les stations de recharge")
    nodes, source = importer_table("Sites et zones", MOCKS / "nodes.csv", "m7_nodes",
                                   colonnes=["node", "type", "lat", "lon"])
"""

from __future__ import annotations

import io
import math
from pathlib import Path
from typing import Iterable, Optional, Sequence, Union

import pandas as pd
import streamlit as st
from streamlit.errors import StreamlitAPIException

from core.loader import load_file, validate_columns

RACINE = Path(__file__).resolve().parents[1]

# (fichier de la page, libellé) : une seule liste pour l'accueil et la navigation.
PAGES = [
    ("pages/1_Budget.py", "M1 · Budget de préparation"),
    ("pages/8_Evacuation.py", "M8 · Réseau routier inondé"),
    ("pages/2_Capteurs.py", "M2 · Capteurs d'inondation"),
    ("pages/3_Bases.py", "M3 · Bases de secours + radio"),
    ("pages/4_Ordonnancement.py", "M4 · Ordonnancement des interventions"),
    ("pages/6_Energie.py", "M6 · Énergie de crise"),
    ("pages/5_Tournees.py", "M5 · Tournées de ravitaillement"),
    ("pages/7_Recharge.py", "M7 · Bornes de recharge"),
    ("pages/9_Scenarios.py", "Scénarios S0–S5"),
    ("pages/10_Dashboard.py", "Tableau de bord"),
]

_CSS = """
<style>
div[data-testid="stMetric"] {
    background: var(--secondary-background-color, #142a34);
    border: 1px solid rgba(63, 169, 212, 0.25);
    border-radius: 6px;
    padding: 0.55rem 0.8rem;
}
div[data-testid="stMetricLabel"] p { font-size: 0.8rem; opacity: 0.8; }
</style>
"""

_STATUTS = {
    "optimal": "Optimal",
    "time_limit": "Limite de temps",
    "infeasible": "Irréalisable",
    "non_implemente": "Non implémenté",
    "erreur": "Erreur",
}


def page_existe(chemin: str) -> bool:
    """Une page vide (0 octet) n'est pas encore faite : on ne la propose pas."""
    fichier = RACINE / "app" / chemin
    return fichier.exists() and fichier.stat().st_size > 0


def configurer_page(titre: str) -> None:
    """set_page_config commun (à appeler en premier) + style des cartes KPI."""
    st.set_page_config(page_title=titre, layout="wide")
    st.markdown(_CSS, unsafe_allow_html=True)


def entete(module: str, titre: str, sous_titre: str = "") -> None:
    """Titre de page : « M7 — Bornes de recharge », sous-titre, pastilles."""
    st.title(f"{module} — {titre}" if module else titre)
    if sous_titre:
        st.caption(sous_titre)


def navigation(titre: str = "Modules") -> None:
    """Liens vers les pages existantes, dans l'ordre de la chaîne (barre latérale)."""
    with st.sidebar.expander(titre, expanded=False):
        for chemin, libelle in PAGES:
            if not page_existe(chemin):
                continue
            try:
                st.page_link(chemin, label=libelle)
            except StreamlitAPIException:
                # Page lancée seule (streamlit run app/pages/x.py, ou AppTest) :
                # les autres pages ne sont pas enregistrées, on n'affiche pas le lien.
                return


def importer_table(libelle: str, defaut: Optional[Union[str, Path]], cle: str,
                   colonnes: Optional[Iterable[str]] = None,
                   types: Sequence[str] = ("csv", "xlsx", "xls", "json"),
                   aide: Optional[str] = None):
    """Composant « import de fichier » commun à toutes les pages.

    Propose un fichier CSV / Excel / JSON ; sans import, charge le fichier par
    défaut. Vérifie les colonnes demandées et affiche une erreur claire.

    Returns:
        (table, source) : DataFrame (ou dict pour un JSON non tabulaire), et le
        nom du fichier utilisé. (None, message) si le chargement échoue.
    """
    fichier = st.file_uploader(libelle, type=list(types), key=cle, help=aide)
    try:
        if fichier is not None:
            table, source = load_file(fichier), fichier.name
        elif defaut is not None:
            table, source = load_file(defaut), Path(defaut).name
        else:
            return None, "aucun fichier"
        if isinstance(table, list):
            table = pd.DataFrame(table)
        if colonnes and isinstance(table, pd.DataFrame):
            validate_columns(table, list(colonnes), source)
    except (OSError, ValueError) as erreur:
        st.error(f"{libelle} : {erreur}")
        return None, str(erreur)
    return table, source


def _format(valeur) -> str:
    if valeur is None or (isinstance(valeur, float) and math.isnan(valeur)):
        return "—"
    if isinstance(valeur, bool):
        return "oui" if valeur else "non"
    if isinstance(valeur, int):
        return f"{valeur:,}".replace(",", " ")
    if isinstance(valeur, float):
        return f"{valeur:,.2f}".replace(",", " ")
    return str(valeur)


def ligne_kpi(items: Sequence[tuple]) -> None:
    """Une rangée de cartes KPI : [(libellé, valeur), (libellé, valeur, delta), ...]."""
    colonnes = st.columns(len(items))
    for col, item in zip(colonnes, items):
        libelle, valeur, *reste = item
        texte = valeur if isinstance(valeur, str) else _format(valeur)
        col.metric(libelle, texte, reste[0] if reste else None, delta_color="off")


def kpis_solveur(resultat: dict, objectif_unite: str = "") -> None:
    """Rangée standard en haut de page : statut, objectif, temps de calcul, gap."""
    k = resultat.get("kpis", {})
    gap = k.get("gap_mip_pct", k.get("gap"))
    temps = k.get("temps_calcul_s", resultat.get("temps_s"))
    obj = resultat.get("objective")
    ligne_kpi([
        ("Statut", _STATUTS.get(resultat.get("status"), str(resultat.get("status")))),
        ("Objectif", "—" if obj is None else f"{_format(float(obj))} {objectif_unite}".strip()),
        ("Temps de calcul", "—" if temps is None else f"{float(temps):.2f} s"),
        ("Gap MIP", "—" if gap is None else f"{float(gap):.2f} %"),
    ])


def calques_en_dernier(carte) -> None:
    """Remet le contrôle des calques (LayerControl) à la fin de la carte Folium.

    core.maps.create_map l'ajoute déjà ; un FeatureGroup ajouté ensuite par une page
    serait cité par son script avant d'être créé : erreur JavaScript, et
    st_folium affiche une carte de hauteur nulle.
    """
    import folium

    for nom, enfant in list(carte._children.items()):
        if isinstance(enfant, folium.LayerControl):
            del carte._children[nom]
            carte.add_child(enfant, name=nom)


def excel_multi_onglets(tables: dict, kpis: Optional[dict] = None) -> bytes:
    """Classeur Excel : un onglet par table (+ un onglet kpis)."""
    tampon = io.BytesIO()
    with pd.ExcelWriter(tampon, engine="openpyxl") as xl:
        for nom, df in tables.items():
            if isinstance(df, pd.DataFrame):
                df.to_excel(xl, sheet_name=str(nom)[:31], index=False)
        if kpis:
            (pd.DataFrame({"kpi": list(kpis), "valeur": [str(v) for v in kpis.values()]})
             .to_excel(xl, sheet_name="kpis", index=False))
    return tampon.getvalue()


def tableaux_et_export(tables: dict, kpis: Optional[dict], nom_fichier: str,
                       libelles: Optional[dict] = None) -> None:
    """Onglets de résultats + boutons d'export Excel (tout) et CSV (onglet choisi)."""
    noms = [n for n, df in tables.items() if isinstance(df, pd.DataFrame)]
    if not noms:
        st.info("Aucun tableau à afficher.")
        return
    libelles = libelles or {}
    onglets = st.tabs([libelles.get(n, n) for n in noms])
    for onglet, nom in zip(onglets, noms):
        with onglet:
            st.dataframe(tables[nom], width="stretch", hide_index=True)
            st.download_button(f"CSV · {libelles.get(nom, nom)}",
                               tables[nom].to_csv(index=False).encode("utf-8"),
                               file_name=f"{nom_fichier}_{nom}.csv", mime="text/csv",
                               key=f"csv_{nom_fichier}_{nom}")
    st.download_button(
        "Exporter tous les résultats (Excel)", excel_multi_onglets(tables, kpis),
        file_name=f"{nom_fichier}.xlsx", type="primary",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
