"""Contrat de données entre les modules — Projet RO Smart City (gestion des urgences).

Règle d'équipe : ce fichier est la seule référence des formats échangés.
- Les mocks de data/mocks/ sont écrits à partir de ce contrat.
- Chaque solve() appelle check_outputs() avant de rendre ses résultats.
- Changer un format = modifier ce fichier dans une pull request + prévenir
  les modules listés dans "utilise_par".

Conventions communes :
- Identifiants : zones "Z0001".., noeuds du graphe "N0001"..,
  sites candidats "S0001".., véhicules "V1".., équipes "E1"..,
  interventions "I01"..  (les mocks de data/mocks/ gardent "Z01", "N01"...)
- Un même lieu a deux identifiants dans data/base/nodes.csv :
  son NŒUD dans le graphe routier ("N0001", colonne node, seul identifiant
  utilisé par roads.csv) et sa ZONE ("Z0001", colonne zone) ou son SITE
  ("S0001", colonne site). Ex. : N0001 = Z0001 (Tunis), N2323 = S0001.
  Chaque sortie précise ci-dessous lequel elle utilise ; la correspondance
  N <-> Z <-> S se fait avec les colonnes node / zone / site de nodes.csv.
- Périodes : entiers 1..12 (une période = 2 h).
- Unités : temps de trajet en minutes, horaires en heures depuis le début de
  la crise, puissance en kW, énergie en kWh, distances en km, argent en DT.
"""

from typing import Optional, TypedDict

import pandas as pd


class ModuleResult(TypedDict):
    """Ce que renvoie chaque solve(data, upstream, params) -> ModuleResult.

    C'est un dictionnaire ordinaire (on lit resultat["kpis"]) : le TypedDict
    sert seulement de référence et d'aide à l'autocomplétion.

    - status    : "optimal", "time_limit" (solution trouvée avant la limite de
                  temps) ou "infeasible". Le pipeline ajoute "non_implemente"
                  (model.py sans solve) et "erreur" (solve a levé une exception).
    - objective : valeur de la fonction objectif (None si pas de solution).
    - tables    : DataFrames à afficher dans la page du module.
    - kpis      : indicateurs pour le tableau de bord, ex. {"gap": 0.0}.
    - outputs   : sorties transmises aux modules aval ; leur format est donné
                  par CONTRACTS ci-dessous et vérifié par check_outputs().
    """
    status: str
    objective: Optional[float]
    tables: dict
    kpis: dict
    outputs: dict


# Pour chaque module : ses sorties, et pour chaque sortie ses colonnes et types.
# "dict" = dictionnaire Python (pas un DataFrame), avec ses clés obligatoires.
CONTRACTS = {
    "m1": {  # Budget (PL)
        "budgets": {
            "type": "dict",
            "cles": {"B_capteurs": float, "B_bases": float,
                     "B_energie": float, "B_recharge": float},
            "utilise_par": ["m2", "m3", "m6", "m7"],
        },
        "allocation": {
            "colonnes": {"projet": str, "categorie": str, "zone": str,
                         "fraction": float, "montant_dt": float},
            "utilise_par": ["kpi"],
        },
    },
    "m8": {  # Théorie des graphes
        "temps": {
            # origine / destination = identifiants de NŒUDS ("N0001"),
            # pas de zone ni de site. Orienté : A -> B peut différer de B -> A
            # (routes à sens unique). Paire absente = pas de route.
            # distance_km = longueur du chemin le plus RAPIDE (pas le plus court
            # en km), utilisée par M5 pour les tournées et l'énergie consommée.
            "colonnes": {"origine": str, "destination": str, "temps_min": float,
                         "distance_km": float},
            "utilise_par": ["m3", "m4", "m5", "m7"],
        },
        "chemins": {
            # origine / destination / chemin = identifiants de NŒUDS
            "colonnes": {"origine": str, "destination": str,
                         "chemin": str},  # ex. "N0001>N0004>N0007"
            "utilise_par": ["cartes"],
        },
        "isolees": {
            # zone = identifiant de ZONE ("Z0001"), pas de nœud
            "colonnes": {"zone": str},
            "utilise_par": ["m3", "m4", "m7"],
        },
    },
    "m2": {  # Capteurs (PLNE)
        "capteurs": {
            "colonnes": {"site": str},
            "utilise_par": ["cartes"],
        },
        "couverture": {
            "colonnes": {"zone": str, "couverte": int,  # 0 ou 1
                         "heure_detection_h": float},
            "utilise_par": ["m3", "m4"],
        },
    },
    "m3": {  # Bases + réseau radio (PLNE + Kruskal)
        "bases": {
            "colonnes": {"base": str},  # identifiant de site "S.."
            "utilise_par": ["m4", "m5", "m7"],
        },
        "affectation": {
            "colonnes": {"zone": str, "base": str},
            "utilise_par": ["m4", "m5"],
        },
        "liaisons_radio": {
            "colonnes": {"base_a": str, "base_b": str, "cout_dt": float},
            "utilise_par": ["kpi", "cartes"],
        },
    },
    "m4": {  # Ordonnancement (PLM)
        "planning": {
            "colonnes": {"intervention": str, "equipe": str, "debut_h": float,
                         "fin_h": float, "retard_h": float},
            "utilise_par": ["kpi"],
        },
    },
    "m6": {  # Production d'énergie (PL)
        "production": {
            "colonnes": {"source": str, "periode": int, "kw": float},
            "utilise_par": ["kpi"],
        },
        "puissance_dispo": {
            "colonnes": {"poste": str, "periode": int, "kw_dispo": float},
            "utilise_par": ["m7"],
        },
        "delestage": {
            "colonnes": {"site": str, "periode": int, "kwh": float},
            "utilise_par": ["kpi"],
        },
    },
    "m5": {  # Tournées (PLNE)
        "tournees": {
            "colonnes": {"vehicule": str, "base": str, "ordre": int, "point": str},
            "utilise_par": ["cartes"],
        },
        "conso": {
            "colonnes": {"vehicule": str, "base": str,
                         "distance_km": float, "kwh": float},
            "utilise_par": ["m7"],
        },
    },
    "m7": {  # Bornes de recharge (PLM)
        "stations": {
            "colonnes": {"site": str, "nb_bornes": int},
            "utilise_par": ["kpi", "cartes"],
        },
        "plan_recharge": {
            "colonnes": {"vehicule": str, "site": str, "periode": int, "kwh": float},
            "utilise_par": ["kpi"],
        },
    },
}


def check_outputs(module: str, outputs: dict) -> None:
    """Vérifie que les sorties d'un module respectent le contrat.

    Lève une erreur claire à la première différence :
    sortie manquante, clé ou colonne manquante, colonne en trop, mauvais type.
    """
    attendu = CONTRACTS[module]
    for nom, spec in attendu.items():
        if nom not in outputs:
            raise ValueError(f"{module} : sortie manquante '{nom}'")
        valeur = outputs[nom]

        if spec.get("type") == "dict":
            manquantes = set(spec["cles"]) - set(valeur)
            if manquantes:
                raise ValueError(f"{module} / {nom} : clés manquantes {sorted(manquantes)}")
            continue

        if not isinstance(valeur, pd.DataFrame):
            raise TypeError(f"{module} / {nom} : un DataFrame est attendu")
        colonnes = spec["colonnes"]
        manquantes = set(colonnes) - set(valeur.columns)
        en_trop = set(valeur.columns) - set(colonnes)
        if manquantes:
            raise ValueError(f"{module} / {nom} : colonnes manquantes {sorted(manquantes)}")
        if en_trop:
            raise ValueError(f"{module} / {nom} : colonnes en trop {sorted(en_trop)}")
        for col, typ in colonnes.items():
            if len(valeur) == 0:
                break
            if typ is str and not pd.api.types.is_string_dtype(valeur[col]) \
                    and not pd.api.types.is_object_dtype(valeur[col]):
                raise TypeError(f"{module} / {nom} / {col} : texte attendu")
            if typ in (int, float) and not pd.api.types.is_numeric_dtype(valeur[col]):
                raise TypeError(f"{module} / {nom} / {col} : nombre attendu")


def check_mocks(mocks: dict) -> None:
    """Vérifie que tous les mocks de data/mocks/ respectent aussi le contrat.

    mocks = {"m1": {...sorties...}, "m8": {...}, ...}
    """
    for module, outputs in mocks.items():
        check_outputs(module, outputs)
