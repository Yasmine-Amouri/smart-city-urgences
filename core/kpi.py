"""KPI de M6 pour le tableau de bord."""


def kpis_m6(resultat: dict) -> dict:
    """Résumé de M6 : coût, énergie délestée et énergie délestée critique."""
    return dict(resultat.get("kpis", {}))