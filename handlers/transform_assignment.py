import logging
import pandas as pd
import re
from io import BytesIO
from utils.excel_utils import normaliser_colonnes, corriger_date

def nettoyer_assignment(blob_client):
    """
    Nettoie et éclate les assignments multiples contenus dans la colonne 'list_positions'.
    - Extrait tous les blocs '(ASSIGNED-...)' pour chaque ligne
    - Explode: 1 ligne par assignment
    - Extrait: talent_request_code, client, date_debut, date_fin
    - Normalise: ggid (8 chiffres), dates
    - Ajoute: source
    - Retourne: colonnes prêtes pour l'insertion SQL
    
    Output columns:
      ['ggid','talent','mentor','grade','talent_request_code','client','date_debut','date_fin','source']
    """
    logging.info("Fonction de nettoyage appelée pour le fichier assignment")

    # 1) Lecture du blob
    stream = BytesIO()
    blob_data = blob_client.download_blob()
    blob_data.readinto(stream)
    stream.seek(0)

    df = pd.read_excel(stream)

    # 2) Normaliser les noms de colonnes
    df.columns = normaliser_colonnes(df.columns)
    logging.info(f"Colonnes disponibles: {df.columns.tolist()}")

    # 3) Colonnes minimales attendues
    columns_to_keep = ["ggid", "talent", "mentor", "grade", "list_positions"]
    missing_columns = [col for col in columns_to_keep if col not in df.columns]
    if missing_columns:
        raise ValueError(f"Colonnes manquantes dans le fichier : {missing_columns}")

    df = df[columns_to_keep].copy()

    # 4) Pré-nettoyage du texte 'list_positions'
    #    - Remplacer encodages éventuels '->' HTML
    #    - Normaliser espaces
    df["list_positions"] = (
        df["list_positions"]
        .astype(str)
        .str.replace(r"-&gt;", "->", regex=True)
        .str.replace("\u2192", "→", regex=False)  # normalise toutes les flèches en '→'
        .str.replace("\xa0", " ", regex=False)
        .str.replace(r"\s+", " ", regex=True)
        .str.strip()
    )

    # 5) Trouver tous les blocs "(ASSIGNED-...)" par ligne
    #    Pattern non-greedy avec lookahead jusqu'au prochain "(ASSIGNED" ou fin de chaîne.
    #    DOTALL pour capturer si le texte s'étale sur plusieurs lignes.
    pattern_block = r"\(ASSIGNED.*?(?=\s*\(ASSIGNED|$)"
    df["assigned_blocks"] = df["list_positions"].str.findall(
        pattern_block, flags=re.IGNORECASE | re.DOTALL
    )

    # 6) Explode: 1 ligne par assignment
    n_rows_before = len(df)
    df_exp = df.explode("assigned_blocks", ignore_index=True)
    # Filtrer les lignes sans bloc (NaN)
    df_exp = df_exp[df_exp["assigned_blocks"].notna()].copy()
    n_rows_after = len(df_exp)
    logging.info(f"Explode assignments: {n_rows_before} lignes source -> {n_rows_after} lignes (assignments)")

    # 7) Extraire les champs à partir de chaque bloc
    #    Exemples attendus:
    #    (ASSIGNED-07/10/2025) 77TCHR [Client XYZ] → 31/12/2026
    #    Remarques:
    #     - date_debut: entre '(ASSIGNED-' et ')'
    #     - TR code: juste après la ')', >=4-5 alphanum (adapte si nécessaire)
    #     - client: [entre crochets]
    #     - date_fin: après flèche '→' ou '->'

    df_exp["talent_request_code"] = df_exp["assigned_blocks"].str.extract(
        r"\)\s*([A-Z0-9]{4,})\b", flags=re.IGNORECASE, expand=False
    )

    df_exp["client"] = df_exp["assigned_blocks"].str.extract(
        r"[A-Z0-9]{4,}\s*\[([^\]]+)\]", flags=re.IGNORECASE, expand=False
    )

    df_exp["date_debut"] = df_exp["assigned_blocks"].str.extract(
        r"\(ASSIGNED[-\s]*([0-9]{2}/[0-9]{2}/[0-9]{4})\)", expand=False
    )

    df_exp["date_fin"] = df_exp["assigned_blocks"].str.extract(
        r"(?:→|->)\s*([0-9]{2}/[0-9]{2}/[0-9]{4})", expand=False
    )

    # 8) Normalisations
    # GGID sur 8 chiffres (on extrait uniquement les digits)
    df_exp["ggid"] = (
        df_exp["ggid"]
        .astype(str)
        .str.extract(r"(\d+)", expand=False)
        .str.zfill(8)
    )

    # Conversions dates
    df_exp["date_debut"] = pd.to_datetime(df_exp["date_debut"], format="%d/%m/%Y", errors="coerce")
    df_exp["date_fin"]   = pd.to_datetime(df_exp["date_fin"],   format="%d/%m/%Y", errors="coerce")

    # Corriger date_fin si nécessaire (ex: 31/13/2026 -> corriger_date)
    df_exp["date_fin"] = df_exp["date_fin"].apply(corriger_date)
    df_exp["date_debut"] = df_exp["date_debut"].apply(corriger_date)

    # Renommer cohérent (si besoin) - ici talent/mentor sont déjà ok
    # df_exp.rename(columns={"Talent":"talent","Mentor":"mentor"}, inplace=True)  # déjà normalisé via normaliser_colonnes

    # 9) Nettoyage des lignes bruitées
    # Supprimer les lignes qui contiennent "Filtres appliqués"
    mask_filtre = df_exp.apply(
        lambda row: row.astype(str).str.contains("Filtres appliqués", case=False, na=False)
                    .any(),
        axis=1
    )
    df_exp = df_exp[~mask_filtre].copy()

    # Supprimer GGID vides ou non numériques
    df_exp = df_exp[df_exp["ggid"].notna()]
    df_exp = df_exp[df_exp["ggid"].astype(str).str.isdigit()]

    # 10) Colonnes finales + source
    df_exp["source"] = blob_client.blob_name

    cols_finales = [
        "ggid", "talent", "mentor", "grade",
        "talent_request_code", "client",
        "date_debut", "date_fin",
        "source"
    ]
    # Garder uniquement ces colonnes si elles existent
    missing_final = [c for c in cols_finales if c not in df_exp.columns]
    if missing_final:
        logging.warning(f"Colonnes finales manquantes mais attendues: {missing_final}")
    df_exp = df_exp[[c for c in cols_finales if c in df_exp.columns]].copy()

    # Drop doublons exacts (même assignment répété)
    df_exp.drop_duplicates(
        subset=["ggid", "talent_request_code", "date_debut", "date_fin"],
        keep="first",
        inplace=True
    )

    # 11) Réinitialiser l’index
    df_exp.reset_index(drop=True, inplace=True)

    logging.info(f"Fichier assignment nettoyé: {len(df_exp)} lignes (assignments) traitées")
    return df_exp