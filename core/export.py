"""Export Excel des résultats de M6 (une feuille par tableau)."""
from io import BytesIO

import pandas as pd


def exporter_m6_excel(resultat: dict) -> bytes:
    """Renvoie un fichier Excel (bytes) avec une feuille par tableau de M6."""
    tampon = BytesIO()
    with pd.ExcelWriter(tampon) as writer:
        for nom, tableau in resultat.get("tables", {}).items():
            tableau.to_excel(writer, sheet_name=nom[:31], index=False)
    return tampon.getvalue()