"""Crée les données d'entrée de M6 dans data/mocks/ (à lancer une seule fois)."""
from pathlib import Path

import pandas as pd

DOSSIER = Path(__file__).resolve().parents[1] / "data" / "mocks"
PERIODES = range(1, 13)  # 12 périodes de 2 h

# Sources : poste = identifiant de site (même format que m6_puissance_dispo.csv)
sources = pd.DataFrame([
    {"source": "reseau", "poste": "S01", "cout_dt_kwh": 0.20, "carburant": 0},
    {"source": "solaire", "poste": "S01", "cout_dt_kwh": 0.00, "carburant": 0},
    {"source": "groupe", "poste": "S02", "cout_dt_kwh": 0.60, "carburant": 1},
])

# Capacité (kW) de chaque source à chaque période
solaire = [0, 0, 20, 60, 90, 110, 110, 100, 70, 30, 0, 0]
reseau = [300, 300, 300, 0, 0, 0, 0, 0, 300, 300, 300, 300]  # 0 = inondé (périodes 4 à 8)
capacites = []
for t in PERIODES:
    capacites.append({"source": "reseau", "periode": t, "capacite_kw": reseau[t - 1]})
    capacites.append({"source": "solaire", "periode": t, "capacite_kw": solaire[t - 1]})
    capacites.append({"source": "groupe", "periode": t, "capacite_kw": 100})
capacites = pd.DataFrame(capacites)

# Sites critiques : priorite 1 = jamais délesté
sites = pd.DataFrame([
    {"site": "H01", "nom": "Hôpital", "priorite": 1, "penalite_dt_kwh": 1000},
    {"site": "C01", "nom": "Centre de commandement", "priorite": 1, "penalite_dt_kwh": 1000},
    {"site": "P01", "nom": "Station de pompage", "priorite": 2, "penalite_dt_kwh": 50},
    {"site": "A01", "nom": "Abri", "priorite": 3, "penalite_dt_kwh": 10},
])
demande_par_site = {"H01": 60, "C01": 30, "P01": 40, "A01": 20}  # kW, constant
demande = pd.DataFrame([
    {"site": s, "periode": t, "demande_kw": kw}
    for s, kw in demande_par_site.items() for t in PERIODES
])

# Postes électriques : mêmes identifiants que les sites de M2 (S01 à S06), attendus par M7
postes = pd.DataFrame({"poste": [f"S0{i}" for i in range(1, 7)]})

DOSSIER.mkdir(parents=True, exist_ok=True)
postes.to_csv(DOSSIER / "m6_postes.csv", index=False)
sources.to_csv(DOSSIER / "m6_sources.csv", index=False)
capacites.to_csv(DOSSIER / "m6_capacites.csv", index=False)
sites.to_csv(DOSSIER / "m6_sites.csv", index=False)
demande.to_csv(DOSSIER / "m6_demande.csv", index=False)
print("Fichiers M6 créés dans", DOSSIER)