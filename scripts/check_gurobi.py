"""Contrôle l’installation Gurobi avec deux programmes linéaires de test."""

import argparse
import math
import sys


def verifier_programme_lineaire(gp, env, nombre_variables: int) -> bool:
    with gp.Model(env=env) as modele:
        variables = modele.addVars(nombre_variables, lb=0.0, ub=1.0, vtype=gp.GRB.CONTINUOUS)
        modele.setObjective(variables.sum(), gp.GRB.MAXIMIZE)
        modele.optimize()
        return modele.Status == gp.GRB.OPTIMAL and math.isclose(
            modele.ObjVal, nombre_variables, rel_tol=1e-9
        )


def main() -> int:
    analyseur = argparse.ArgumentParser(description=__doc__)
    analyseur.add_argument(
        "--require-large",
        action="store_true",
        help="exiger la résolution du modèle à 2 001 variables (code 2 si licence limitée)",
    )
    args = analyseur.parse_args()

    try:
        import gurobipy as gp
    except ImportError:
        print(
            "Impossible d’importer gurobipy. Exécutez python -m pip install -r requirements.txt "
            "dans l’environnement Python du projet.",
            file=sys.stderr,
        )
        return 1

    try:
        with gp.Env(empty=True) as env:
            env.setParam("OutputFlag", 0)
            env.start()
            if not verifier_programme_lineaire(gp, env, 1):
                print("Gurobi n’a pas trouvé l’optimum attendu du petit modèle.", file=sys.stderr)
                return 1
            print("Gurobi a résolu le petit modèle.", flush=True)

            try:
                grand_modele_resolu = verifier_programme_lineaire(gp, env, 2001)
            except gp.GurobiError as erreur:
                if erreur.errno != gp.GRB.Error.SIZE_LIMIT_EXCEEDED:
                    raise
                print(
                    "La licence actuelle permet les petits modèles. Pour résoudre le modèle à "
                    "2 001 variables, activez une licence académique Gurobi sans limite de taille.",
                    file=sys.stderr if args.require_large else sys.stdout,
                )
                return 2 if args.require_large else 0

            if not grand_modele_resolu:
                print("Gurobi n’a pas trouvé l’optimum attendu à 2 001 variables.", file=sys.stderr)
                return 1
            print("Gurobi a résolu le modèle à 2 001 variables.")
            return 0

    except gp.GurobiError as erreur:
        if erreur.errno == gp.GRB.Error.NO_LICENSE:
            print(
                "Gurobi ne trouve pas de licence utilisable. Activez une licence Gurobi et "
                "vérifiez sa configuration. Pour un fichier de licence hors emplacement standard, "
                "pointez GRB_LICENSE_FILE vers ce fichier.",
                file=sys.stderr,
            )
        else:
            print(f"Échec de la vérification Gurobi (code {erreur.errno}).", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
