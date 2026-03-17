import logging
import pandas as pd
from utils.excel_utils import normaliser_colonnes, corriger_date
from io import BytesIO


def nettoyer_suivi_mission(blob_client):
    """
    Transform and clean the Suivi Mission sheet
    Returns cleaned DataFrame with `ggid`, `talent`, `mentor`, `last_connection_date`,
    `profile_last_modified_date`, `rate`, `profile_status`

    """
    logging.info("Fonction de nettoyage appelée pour le fichier Suivi Mission")
    
    stream = BytesIO()
    blob_data = blob_client.download_blob()
    blob_data.readinto(stream)
    stream.seek(0)

    df = pd.read_excel(stream)
    
    # Normliser les noms de colonnes pour faciliter les manipulations
    df.columns = normaliser_colonnes(df.columns)
    
    logging.info(f"Colonnes après normalisation: {df.columns.tolist()}")

    # Renommage des colonnes connues pour standardiser les noms
    df = df.rename(columns={
        "external_id": "ggid",
        "name": "talent",
        "talent_mentor": "mentor",
        "talent_last_connection_date": "last_connection_date",
        "profile_last_modified_date": "profile_last_modified_date",
        "inizialization_rate": "rate",
        "profile_status": "profile_status",
    })
    
    logging.info(f"Colonnes après rename: {df.columns.tolist()}")

    # Selectionner uniquement les colonnes d’intérêt pour éviter les problèmes de type et de données parasites
    columns_to_keep = ["ggid", "talent", "mentor","last_connection_date", "profile_last_modified_date", "rate", "profile_status"]
    
    # Verifier que toutes les colonnes nécessaires sont présentes avant de filtrer
    missing_columns = [col for col in columns_to_keep if col not in df.columns]
    if missing_columns:
        raise ValueError(f"⚠️ Colonne manquantes : {missing_columns}")
    
    df = df[columns_to_keep]

    # Nettoyage initiale 
    # supprimer les lignes contenant "Filtres appliqués" dans n'importe quelle colonne
    df = df[~df.apply(lambda row: row.astype(str).str.contains("Filtres appliqués", case=False, na=False)).any(axis=1)]
    
    # Nettoyage GGID
    df = df[df['ggid'].notna()]
    df = df[df['ggid'].astype(str).str.strip() != '']
    df = df[df['ggid'].astype(str).str.isdigit()]
    
    logging.info(f"Lignes après nettoyage GGID: {len(df)}")

    # Nettoyage et normalisation des données restantes
    try:
        df["ggid"] = df["ggid"].astype(str)
    except Exception as e:
        logging.error(f"Erreur dans la conversion GGID: {e}")
        logging.error(f"Valeurs GGID problématiques: {df['ggid'].unique()}")
        raise

    # Conversion des dates et nettoyage des autres champs
    df["last_connection_date"] = pd.to_datetime(df["last_connection_date"], errors="coerce")
    df["profile_last_modified_date"] = pd.to_datetime(df["profile_last_modified_date"], errors="coerce")

    # Ajouter une étape de correction des dates pour gérer les formats inattendus ou les erreurs de lecture
    df["last_connection_date"] = df["last_connection_date"].apply(corriger_date)
    df["profile_last_modified_date"] = df["profile_last_modified_date"].apply(corriger_date)

    # Convertir rate en float
    df["rate"] = pd.to_numeric(df["rate"], errors="coerce")

    # Convertir profile_status en string
    df["profile_status"] = df["profile_status"].astype(str)

    # Réinitialiser les indices
    df.reset_index(drop=True, inplace=True)

    logging.info(f"Fichier suivi_mission nettoyé: {len(df)} lignes élaborées")

    return df