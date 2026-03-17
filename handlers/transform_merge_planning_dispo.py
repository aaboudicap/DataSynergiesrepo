import logging
import pandas as pd
import unicodedata
import re
from pandas import errors
from utils.excel_utils import normaliser_colonnes
from io import BytesIO


def _canon(s: str) -> str:
    """
    Normalise un nom de feuille Excel :
    - mise en minuscules
    - suppression des accents
    - réduction des espaces
    """
    s = str(s).strip()
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def _clean_sheet(xls: pd.ExcelFile, sheet_name: str) -> pd.DataFrame:
    """
    Nettoie une feuille de planning de disponibilités en appliquant les règles suivantes :
    - détection automatique de la ligne d'en-tête via la cellule "Prenom Nom"
    - normalisation complète des noms de colonnes via normaliser_colonnes()
    - renommage intelligent des colonnes Unnamed_XX vers les colonnes réelles attendues
    - détection automatique des colonnes dates (date_dispo, interview)
    - détection automatique des colonnes ggid et talent_id si elles ne sont pas explicitement nommées
    - conversion robuste des colonnes S1..S35 en indicateurs binaires (0/1)
    """

    logging.info(f"📄 Traitement de la feuille : {sheet_name}")

    # --- Étape 1 : lecture brute pour identifier la ligne d'en-tête ---
    df_raw = pd.read_excel(xls, sheet_name=sheet_name, header=None, engine="openpyxl")
    if df_raw is None or df_raw.shape[0] == 0:
        raise ValueError(f"Feuille '{sheet_name}' vide ou illisible.")

    # Recherche de la ligne contenant "Prenom Nom"
    matches = df_raw[df_raw.eq("Prenom Nom").any(axis=1)]
    if matches.empty:
        raise ValueError(f"⚠️ Aucun intitulé 'Prenom Nom' dans la feuille '{sheet_name}'.")
    header_row = matches.index[0]

    logging.info(f"🔎 Ligne d'en-tête détectée : {header_row}")

    # --- Étape 2 : relecture avec la bonne ligne d'en-tête ---
    df = pd.read_excel(xls, sheet_name=sheet_name, header=header_row, engine="openpyxl")

    # Nettoyage initial : suppression lignes/colonnes vides et normalisation des colonnes
    df = df.dropna(axis=0, how="all").dropna(axis=1, how="all")
    df.columns = normaliser_colonnes(df.columns)

    # --- Étape 3 : détection/renommage de talent_id ---
    if "talent_id" not in df.columns:
        alte = next((c for c in df.columns if re.fullmatch(r"unnamed_0(_\d+)?", c)), None)
        if alte:
            df.rename(columns={alte: "talent_id"}, inplace=True)

    if "talent_id" not in df.columns:
        logging.warning("⚠️ Colonne 'talent_id' absente après normalisation.")
    else:
        logging.info("🆔 Colonne 'talent_id' détectée.")

    logging.info(f"📋 Colonnes normalisées : {list(df.columns)}")

    # --- Étape 4 : uniformisation des variantes de 'prenom_nom' ---
    df.columns = [
        "prenom_nom" if re.fullmatch(r"prenom[_\s]*nom", c.strip()) else c
        for c in df.columns
    ]

    # --- Étape 5 : application du mapping spécifique à chaque workbook Sxx ---
    COLUMN_MAP = {
        "planningdispo": ("unnamed:_32", "unnamed:_36", "unnamed:_27", None),
        "s01": ("unnamed:_36", "unnamed:_40", "unnamed:_41", None),
        "s02": ("unnamed:_35", "unnamed:_39", "unnamed:_40", None),
        "s03": ("unnamed:_34", "unnamed:_38", "unnamed:_39", None),
        "s04": ("unnamed:_33", "unnamed:_37", "unnamed:_38", None),
        "s05": ("unnamed:_32", "unnamed:_36", "unnamed:_37", None),
        "s06": ("unnamed:_31", "unnamed:_35", "unnamed:_36", None),
        "s07": ("unnamed:_30", "unnamed:_34", "unnamed:_35", None),
        "s08": ("unnamed:_35", "unnamed:_38", "unnamed:_39", None),
    }

    canon = sheet_name.lower().replace(" ", "")

    if canon in COLUMN_MAP:
        date_col, anglais_col, mob_col, ggid_col = COLUMN_MAP[canon]
        mapping = {}

        if date_col in df.columns:
            mapping[date_col] = "date_dispo"
        if anglais_col in df.columns:
            mapping[anglais_col] = "anglais"
        if mob_col in df.columns:
            mapping[mob_col] = "mobilite"
        if ggid_col in df.columns:
            mapping[ggid_col] = "ggid"

        df.rename(columns=mapping, inplace=True)
    else:
        logging.warning(f"⚠️ Aucun mapping spécifique pour {sheet_name}")

    # Renommages communs
    df.rename(columns={
        "unnamed_3": "interview",
        "unnamed:_3": "interview",
        "unnamed_4": "grade",
        "unnamed:_4": "grade",
        "unnamed_5": "site",
        "unnamed:_5": "site",
        "prenom_nom": "talent"
    }, inplace=True)

    logging.info(f"📌 Colonnes après mapping : {list(df.columns)}")

    # --- Étape 6 : détection automatique de date_dispo ---
    if "date_dispo" not in df.columns:
        logging.warning(f"Recherche automatique de date_dispo dans {sheet_name}…")
        for col in df.columns:
            if col.startswith("unnamed"):
                test = pd.to_datetime(df[col], format="%d/%m/%Y", errors="coerce")
                if test.notna().sum() > 0:
                    df.rename(columns={col: "date_dispo"}, inplace=True)
                    logging.info(f"➡️ date_dispo trouvée : {col}")
                    break

    if "date_dispo" in df.columns:
        df["date_dispo"] = pd.to_datetime(df["date_dispo"], format="%d/%m/%Y", errors="coerce")

    # --- Étape 7 : détection automatique de interview ---
    if "interview" not in df.columns:
        logging.warning(f"Recherche automatique de interview dans {sheet_name}…")
        for col in df.columns:
            if col.startswith("unnamed_2"):
                test = pd.to_datetime(df[col], format="%d/%m/%Y", errors="coerce")
                if test.notna().sum() > 0:
                    df.rename(columns={col: "interview"}, inplace=True)
                    logging.info(f"➡️ interview trouvée : {col}")
                    break

    if "interview" in df.columns:
        df["interview"] = pd.to_datetime(df["interview"], format="%d/%m/%Y", errors="coerce")

    # --- Étape 8 : détection automatique de prenom_nom si absent ---
    if "prenom_nom" not in df.columns:
        for c in df.select_dtypes(include=["object"]).columns:
            if df[c].astype(str).str.contains(r"\b[A-Za-z]+\s+[A-Za-z]+\b").sum() > 5:
                df.rename(columns={c: "prenom_nom"}, inplace=True)
                break

    if "prenom_nom" not in df.columns:
        raise ValueError(f"❌ Impossible d’identifier prenom_nom dans {sheet_name}")

    # --- Étape 9 : conversion des colonnes S1..S35 ---
    week_cols = [f"s{i}" for i in range(1, 36)]
    for col in [c for c in week_cols if c in df.columns]:
        df[col] = df[col].apply(lambda v: 1 if pd.notna(v) and str(v).strip() not in ["", "0", "nan"] else 0)

    # --- Étape 10 : détection automatique de ggid ---
    if "ggid" not in df.columns:
        ggid_src = next((c for c in df.columns if "ggid" in c.lower()), None)
        if ggid_src:
            df.rename(columns={ggid_src: "ggid"}, inplace=True)
        else:
            for col in df.columns:
                if col.startswith("unnamed"):
                    test = df[col].astype(str).str.fullmatch(r"\d{8}")
                    if test is not None and test.sum() > len(df) * 0.8:
                        df.rename(columns={col: "ggid"}, inplace=True)
                        break

    # --- Étape 11 : validations finales ---
    if "talent_id" not in df.columns:
        raise ValueError(f"❌ talent_id manquant dans {sheet_name}")

    if "ggid" not in df.columns:
        raise ValueError(f"❌ ggid manquant dans {sheet_name}")

    df.rename(columns={"prenom_nom": "talent"}, inplace=True)

    logging.info(f"➡️ Feuille '{sheet_name}' nettoyée ({len(df)} lignes)")
    return df


def merge_planning_dispo(blob_client):
    """
    Fusionne toutes les feuilles Sxx / PlanningDispo d'un même fichier Excel :
    - applique _clean_sheet() à chaque feuille
    - concatène les résultats
    - homogénéise les ggid et colonnes de disponibilité
    - applique une agrégation finale par ggid
    """

    logging.info("Début du merge des workbooks Planning Dispo…")

    blob_data = blob_client.download_blob().readall()
    if len(blob_data) == 0:
        raise ValueError("Fichier téléchargé vide.")

    stream = BytesIO(blob_data)
    all_dfs = []

    # Priorité des workbooks
    WORKBOOK_PRIORITY = {
        "planningdispo": 9,
        "s08": 8,
        "s07": 7,
        "s06": 6,
        "s05": 5,
        "s04": 4,
        "s03": 3,
        "s02": 2,
        "s01": 1,
    }

    with pd.ExcelFile(stream, engine="openpyxl") as xls:
        sheet_names = sorted(xls.sheet_names, key=lambda s: s.lower())
        order = 0

        for sheet in sheet_names:
            canon = _canon(sheet)
            if ("planning" in canon and "dispo" in canon) or re.match(r"^s\d+", canon):

                try:
                    df = _clean_sheet(xls, sheet)

                    if "ggid" not in df.columns:
                        raise ValueError(f"'ggid' manquant après nettoyage dans {sheet}")

                    df["_sheet_priority"] = WORKBOOK_PRIORITY.get(canon, 0)
                    df["_sheet_order"] = order
                    all_dfs.append(df)
                    order += 1

                except Exception as exc:
                    logging.error(f"Erreur lors du traitement de {sheet} : {exc}", exc_info=True)

    if not all_dfs:
        raise ValueError("Aucune feuille exploitable.")

    # Concaténation totale
    df_all = pd.concat(all_dfs, ignore_index=True)
    logging.info(f"Concaténation OK : {len(df_all)} lignes")

    # Normalisation du ggid
    df_all["ggid"] = df_all["ggid"].astype(str).str.extract(r"(\d+)")[0]
    df_all = df_all[df_all["ggid"].notna()]
    df_all["ggid"] = df_all["ggid"].astype(str).str.zfill(8)

    # Conversion semaines en 0/1
    week_cols = [c for c in df_all.columns if re.fullmatch(r"s\d+", c)]
    for col in week_cols:
        df_all[col] = df_all[col].apply(
            lambda v: 1 if pd.notna(v) and str(v).strip() not in ["", "0", "nan", "NaN"] else 0
        )

    # Vérification des colonnes critiques
    required = ["talent_id", "ggid", "date_dispo"]
    missing = [c for c in required if c not in df_all.columns]
    if missing:
        raise ValueError(f"Colonnes manquantes après concat: {missing}")

    # --- Agrégation finale ---
    def _combine(group: pd.DataFrame) -> pd.Series:
        ggid_value = group.name
        group_sorted = group.sort_values("_sheet_priority", ascending=False)

        out = {
            "ggid": ggid_value,
            "talent_id": group_sorted["talent_id"].iloc[0],
            "date_dispo": group_sorted["date_dispo"].iloc[0],
        }

        for col in ["talent", "interview", "grade", "site", "anglais", "mobilite"]:
            vals = group_sorted[col].dropna()
            out[col] = vals.iloc[0] if len(vals) > 0 else None

        for col in week_cols:
            out[col] = group_sorted[col].max()

        return pd.Series(out)

    df_all_reset = df_all.reset_index(drop=True)
    df_agg = df_all_reset.groupby("ggid", as_index=False, dropna=False, group_keys=False).apply(_combine)

    # Valeurs par défaut
    for col in ["anglais", "mobilite"]:
        df_agg[col] = df_agg[col].fillna("non")

    df_agg.drop(columns=["_sheet_priority", "_sheet_order"], inplace=True, errors="ignore")

    logging.info(f"Merge Planning Dispo terminé : {len(df_agg)} lignes.")
    return df_agg