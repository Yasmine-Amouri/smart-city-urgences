"""M3 — Partie B : réseau radio de coût minimal (arbre couvrant minimal).

Algorithme de Kruskal codé à la main, avec une structure union-find
(compression de chemin + union par rang). Aucune dépendance à networkx :
networkx sert seulement dans les tests, pour vérifier le coût total.
"""

from __future__ import annotations


class UnionFind:
    """Partition des sommets en composantes connexes (union-find)."""

    def __init__(self, sommets):
        self.parent = {s: s for s in sommets}
        self.rang = {s: 0 for s in sommets}

    def find(self, s):
        """Renvoie le représentant de la composante de s (avec compression de chemin)."""
        racine = s
        while self.parent[racine] != racine:
            racine = self.parent[racine]
        while self.parent[s] != racine:
            self.parent[s], s = racine, self.parent[s]
        return racine

    def union(self, a, b) -> bool:
        """Fusionne les composantes de a et b. Renvoie False si elles étaient déjà fusionnées."""
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        if self.rang[ra] < self.rang[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        if self.rang[ra] == self.rang[rb]:
            self.rang[ra] += 1
        return True


def kruskal(sommets, aretes):
    """Arbre couvrant de coût minimal d'un graphe non orienté.

    Args:
        sommets: liste des identifiants de sommets.
        aretes: liste de triplets (a, b, cout).

    Returns:
        (arbre, trace)
        - arbre : liste des arêtes retenues (a, b, cout), dans l'ordre d'ajout ;
        - trace : une ligne par arête examinée, pour le rapport
          {"etape", "a", "b", "cout", "decision", "composantes"}.

    Lève ValueError si le graphe n'est pas connexe (aucun arbre couvrant).
    """
    sommets = list(sommets)
    uf = UnionFind(sommets)
    # Tri par coût croissant ; à coût égal, ordre alphabétique pour un résultat stable.
    triees = sorted(aretes, key=lambda e: (e[2], str(e[0]), str(e[1])))

    arbre, trace = [], []
    for etape, (a, b, cout) in enumerate(triees, start=1):
        if len(arbre) == len(sommets) - 1:
            break  # l'arbre est complet : n - 1 arêtes
        acceptee = uf.union(a, b)
        if acceptee:
            arbre.append((a, b, cout))
        trace.append({
            "etape": etape,
            "a": a,
            "b": b,
            "cout": float(cout),
            "decision": "retenue" if acceptee else "rejetée (cycle)",
            "composantes": _composantes(uf, sommets),
        })

    if len(sommets) > 1 and len(arbre) != len(sommets) - 1:
        raise ValueError(
            "Kruskal : le graphe n'est pas connexe, aucun arbre couvrant n'existe "
            f"({len(arbre)} arêtes retenues pour {len(sommets)} sommets)."
        )
    return arbre, trace


def _composantes(uf: UnionFind, sommets) -> str:
    """Texte lisible des composantes, ex. "{CC, S02} {S03} {S06}"."""
    groupes = {}
    for s in sommets:
        groupes.setdefault(uf.find(s), []).append(str(s))
    blocs = sorted("{" + ", ".join(sorted(g)) + "}" for g in groupes.values())
    return " ".join(blocs)
