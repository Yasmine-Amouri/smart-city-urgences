import io
import json
from pathlib import Path
from typing import Any, Optional, Union
import numpy as np
import pandas as pd

GOUVERNORAT_CENTERS: dict[str, tuple[float, float, float]] = {
    "grand tunis": (36.8065, 10.1815, 18.0),
    "tunis": (36.8002, 10.1858, 12.0),
    "ariana": (36.8625, 10.1956, 15.0),
    "ben arous": (36.7517, 10.2245, 18.0),
    "la manouba": (36.8113, 10.0947, 22.0),
    "manouba": (36.8113, 10.0947, 22.0),
    "nabeul": (36.4561, 10.7376, 35.0),
    "zaghouan": (36.3995, 10.1446, 30.0),
    "bizerte": (37.2744, 9.8739, 35.0),
    "beja": (36.7256, 9.1817, 35.0),
    "béja": (36.7256, 9.1817, 35.0),
    "jendouba": (36.5011, 8.7802, 35.0),
    "le kef": (36.1742, 8.7049, 35.0),
    "kef": (36.1742, 8.7049, 35.0),
    "siliana": (36.0850, 9.3708, 35.0),
    "sousse": (35.8256, 10.6369, 30.0),
    "monastir": (35.7643, 10.8113, 25.0),
    "mahdia": (35.5047, 11.0622, 35.0),
    "sfax": (34.7406, 10.7603, 40.0),
    "kairouan": (35.6781, 10.0963, 40.0),
    "kasserine": (35.1676, 8.8365, 45.0),
    "sidi bouzid": (35.0382, 9.4849, 45.0),
    "gabes": (33.8815, 10.0982, 45.0),
    "gabès": (33.8815, 10.0982, 45.0),
    "medenine": (33.3549, 10.5055, 55.0),
    "médenine": (33.3549, 10.5055, 55.0),
    "tataouine": (32.9297, 10.4518, 70.0),
    "gafsa": (34.4250, 8.7842, 45.0),
    "tozeur": (33.9197, 8.1335, 45.0),
    "kebili": (33.7044, 8.9690, 55.0),
    "kébili": (33.7044, 8.9690, 55.0),
}

LISTE_GOUVERNORATS: list[str] = [
    "Grand Tunis", "Tunis", "Ariana", "Ben Arous", "La Manouba",
    "Nabeul", "Zaghouan", "Bizerte", "Béja", "Jendouba", "Le Kef",
    "Siliana", "Sousse", "Monastir", "Mahdia", "Sfax", "Kairouan",
    "Kasserine", "Sidi Bouzid", "Gabès", "Médenine", "Tataouine",
    "Gafsa", "Tozeur", "Kébili",
]


def load_file(source: Union[str, Path, Any], filename: Optional[str] = None) -> Union[pd.DataFrame, dict, list]:
    """Charge un fichier CSV, Excel (.xlsx/.xls) ou JSON depuis un chemin ou un objet uploadé Streamlit."""
    if isinstance(source, (str, Path)):
        path = Path(source)
        if not path.exists():
            raise FileNotFoundError(f"Fichier introuvable : {path}")
        ext = path.suffix.lower()
        file_obj: Any = path
    else:
        name = filename or getattr(source, "name", "")
        if not name:
            raise ValueError("Impossible de déterminer l'extension : précisez 'filename'.")
        ext = Path(name).suffix.lower()
        file_obj = source

    if ext == ".csv":
        return pd.read_csv(file_obj)
    if ext in {".xlsx", ".xls"}:
        return pd.read_excel(file_obj)
    if ext == ".json":
        if isinstance(file_obj, Path):
            with open(file_obj, "r", encoding="utf-8") as f:
                return json.load(f)
        raw = file_obj.read()
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        return json.loads(raw)
    raise ValueError(f"Format non supporté : '{ext}'. Formats acceptés : .csv, .xlsx, .xls, .json")


def filter_by_gouvernorat(
    dataset: dict[str, Any],
    gouvernorat: str,
    max_zones: int = 40,
    max_sites: int = 8,
) -> dict[str, Any]:
    """Filtre nodes et roads sur un gouvernorat (<= 40 zones locales, 6-10 sites, zéro doublon Gouvernorat)."""
    if "nodes" not in dataset:
        raise ValueError("Le dataset doit contenir une table 'nodes'.")

    nodes: pd.DataFrame = dataset["nodes"].copy()
    key = gouvernorat.strip().lower().removeprefix("gouvernorat ").strip()

    if key in GOUVERNORAT_CENTERS:
        lat_c, lon_c, rayon_km = GOUVERNORAT_CENTERS[key]
    else:
        match = nodes[nodes["nom"].astype(str).str.lower().str.contains(key, na=False)]
        if match.empty:
            raise ValueError(f"Gouvernorat '{gouvernorat}' introuvable. Choix valides : {LISTE_GOUVERNORATS}")
        lat_c = float(match["lat"].iloc[0])
        lon_c = float(match["lon"].iloc[0])
        rayon_km = 30.0

    def dist_km(df: pd.DataFrame) -> np.ndarray:
        return np.hypot((df["lat"].to_numpy() - lat_c) * 111.0, (df["lon"].to_numpy() - lon_c) * 89.0)

    # 1. Garder les zones fines (exclure les agrégats "Gouvernorat ...")
    mask_zones = (nodes["type"] == "zone") & (~nodes["nom"].astype(str).str.startswith("Gouvernorat ", na=False))
    zones = nodes.loc[mask_zones].copy()
    zones["_dist_km"] = dist_km(zones)

    local_zones = zones.loc[zones["_dist_km"] <= rayon_km].copy()
    if len(local_zones) < 10:
        local_zones = zones.sort_values("_dist_km").head(max_zones).copy()
    else:
        local_zones["_prio"] = local_zones["population"] * local_zones["risque"]
        local_zones = local_zones.sort_values("_prio", ascending=False).head(max_zones).drop(columns=["_prio"])
    local_zones = local_zones.drop(columns=["_dist_km"])

    # 2. Garder les max_sites (6-10) sites candidats les plus proches du gouvernorat
    sites = nodes.loc[nodes["type"] == "site"].copy()
    sites["_dist_km"] = dist_km(sites)
    sites = sites.sort_values("_dist_km").head(max_sites).drop(columns=["_dist_km"])

    sub_nodes = pd.concat([local_zones, sites], ignore_index=True)
    valid_ids = set(sub_nodes["node"].tolist())

    out: dict[str, Any] = dict(dataset)
    out["nodes"] = sub_nodes

    # 3. Filtrer les routes internes
    if "roads" in dataset:
        roads: pd.DataFrame = dataset["roads"].copy()
        u_col = "u" if "u" in roads.columns else ("from" if "from" in roads.columns else str(roads.columns[0]))
        v_col = "v" if "v" in roads.columns else ("to" if "to" in roads.columns else str(roads.columns[1]))
        out["roads"] = roads.loc[roads[u_col].isin(valid_ids) & roads[v_col].isin(valid_ids)].copy()

    return out


filter_by_delegation = filter_by_gouvernorat


def load_directory(
    directory: Union[str, Path],
    gouvernorat: Optional[str] = None,
    delegation: Optional[str] = None,
    max_zones: int = 40,
    max_sites: int = 8,
) -> dict[str, Any]:
    """Charge automatiquement tous les fichiers CSV, Excel et JSON d'un dossier dans un dictionnaire."""
    dir_path = Path(directory)
    if not dir_path.is_dir():
        raise NotADirectoryError(f"Dossier introuvable : {dir_path}")

    dataset: dict[str, Any] = {}
    for file_path in sorted(dir_path.iterdir()):
        if file_path.is_file() and file_path.suffix.lower() in {".csv", ".xlsx", ".xls", ".json"}:
            dataset[file_path.stem] = load_file(file_path)

    cible = gouvernorat or delegation
    if cible:
        dataset = filter_by_gouvernorat(dataset, gouvernorat=cible, max_zones=max_zones, max_sites=max_sites)

    return dataset


def validate_columns(df: pd.DataFrame, required_columns: list[str], table_name: str = "DataFrame") -> None:
    """Vérifie que toutes les colonnes attendues sont présentes dans un DataFrame."""
    missing = [col for col in required_columns if col not in df.columns]
    if missing:
        raise ValueError(f"Colonnes manquantes dans '{table_name}' : {missing}")


def export_data(data: Union[pd.DataFrame, dict, list], fmt: str = "csv") -> bytes:
    """Sérialise un DataFrame ou un dictionnaire en bytes (CSV, Excel ou JSON) pour le téléchargement Streamlit."""
    fmt = fmt.lower().lstrip(".")
    if fmt == "csv":
        df = data if isinstance(data, pd.DataFrame) else pd.DataFrame(data)
        return df.to_csv(index=False).encode("utf-8")
    if fmt in {"xlsx", "excel"}:
        df = data if isinstance(data, pd.DataFrame) else pd.DataFrame(data)
        buffer = io.BytesIO()
        with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
            df.to_excel(writer, index=False)
        return buffer.getvalue()
    if fmt == "json":
        if isinstance(data, pd.DataFrame):
            return data.to_json(orient="records", indent=2, force_ascii=False).encode("utf-8")
        return json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")
    raise ValueError(f"Format d'export non supporté : '{fmt}'.")