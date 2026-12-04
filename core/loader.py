import io
import json
from pathlib import Path
from typing import Any, Union
import pandas as pd


def load_file(source: Union[str, Path, Any], filename: str = None) -> Union[pd.DataFrame, dict, list]:
    """Charge un fichier CSV, Excel (.xlsx/.xls) ou JSON depuis un chemin ou un objet uploadé Streamlit.

    Args:
        source: Chemin du fichier (str ou Path) ou objet file-like (ex: st.UploadedFile).
        filename: Nom du fichier (obligatoire si source est un flux brut sans attribut .name).

    Returns:
        pd.DataFrame pour CSV/Excel, ou dict/list pour JSON.
    """
    if isinstance(source, (str, Path)):
        path = Path(source)
        if not path.exists():
            raise FileNotFoundError(f"Fichier introuvable : {path}")
        ext = path.suffix.lower()
        file_obj = path
    else:
        name = filename or getattr(source, "name", "")
        if not name:
            raise ValueError("Impossible de déterminer l'extension : précisez 'filename'.")
        ext = Path(name).suffix.lower()
        file_obj = source

    if ext == ".csv":
        return pd.read_csv(file_obj)
    elif ext in {".xlsx", ".xls"}:
        return pd.read_excel(file_obj)
    elif ext == ".json":
        if isinstance(file_obj, Path):
            with open(file_obj, "r", encoding="utf-8") as f:
                return json.load(f)
        raw = file_obj.read()
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        return json.loads(raw)
    else:
        raise ValueError(f"Format non supporté : '{ext}'. Formats acceptés : .csv, .xlsx, .xls, .json")


def load_directory(directory: Union[str, Path]) -> dict:
    """Charge automatiquement tous les fichiers CSV, Excel et JSON d'un dossier dans un dictionnaire.

    Exemple: load_directory('data/base') -> {'nodes': DataFrame, 'roads': DataFrame, ...}
    """
    dir_path = Path(directory)
    if not dir_path.is_dir():
        raise NotADirectoryError(f"Dossier introuvable : {dir_path}")

    dataset = {}
    for file_path in sorted(dir_path.iterdir()):
        if file_path.is_file() and file_path.suffix.lower() in {".csv", ".xlsx", ".xls", ".json"}:
            dataset[file_path.stem] = load_file(file_path)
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
        if not isinstance(data, pd.DataFrame):
            data = pd.DataFrame(data)
        return data.to_csv(index=False).encode("utf-8")
    elif fmt in {"xlsx", "excel"}:
        if not isinstance(data, pd.DataFrame):
            data = pd.DataFrame(data)
        buffer = io.BytesIO()
        with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
            data.to_excel(writer, index=False)
        return buffer.getvalue()
    elif fmt == "json":
        if isinstance(data, pd.DataFrame):
            return data.to_json(orient="records", indent=2, force_ascii=False).encode("utf-8")
        return json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")
    else:
        raise ValueError(f"Format d'export non supporté : '{fmt}'.")
