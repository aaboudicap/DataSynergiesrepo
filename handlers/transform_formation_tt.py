import logging
import pandas as pd
from utils.excel_utils import normaliser_colonnes, split_nom_prenom, corriger_date, email_to_nom_prenom, extraire_semaine_annee_mois
from io import BytesIO


def nettoyer_formation_tt(blob_client):
    logging.info("Fonction de nettoyage appelée pour le fichier formation spéciale Télétravail")
    # Tu peux aussi tester avec un logging si tu préfères :
    # logging.info("Fonction de nettoyage appelée")
    
    stream = BytesIO()
    blob_data = blob_client.download_blob()
    blob_data.readinto(stream)
    stream.seek(0)

    df = pd.read_excel(stream)
    # Normaliser les noms de colonnes
    df.columns = normaliser_colonnes(df.columns)

    # Renommer les colonnes pour harmoniser avec le modèle cible
    df.rename(columns={
        "matricule": "ggid",
        "date_d'entree_groupe": "date_entree",
        "libelle_module": "libelle_catalogue",
        "statut_de_realisation": "completion_statut",
        "date_de_realisation": "date_formation",
    }, inplace=True)

    # Formatage du GGID sur 8 chiffres
    df['ggid'] = df['ggid'].astype(str).str.zfill(8)

    # Séparer nom et prénom si la colonne existe
    if 'nom_prenom' in df.columns:
        idx = df.columns.get_loc("nom_prenom")
        nouvelles_colonnes = df['nom_prenom'].apply(split_nom_prenom)
        nouvelles_colonnes.columns = ['nom', 'prenom']
        df.drop(columns=['nom_prenom'], inplace=True)
        df.insert(idx, 'nom', nouvelles_colonnes['nom'])
        df.insert(idx + 1, 'prenom', nouvelles_colonnes['prenom'])

    # Nettoyer les colonnes contenant des emails
    colonnes_email = ["manager", "carriere_manager", "hrbp", "hras"]
    for col in colonnes_email:
        if col in df.columns:
            df[col] = df[col].apply(email_to_nom_prenom)

    # Corriger les colonnes de date
    colonnes_dates = ["date_entree", "date_formation"]
    for col in colonnes_dates:
        if col in df.columns:
            df[col] = df[col].apply(corriger_date)

    # Ajouter des colonnes constantes
    df["type_formation"] = "formation télétravail"
    df["est_certifiante"] = False
    df['source'] = blob_client.blob_name

    semaine, annee, mois = extraire_semaine_annee_mois(df['date_formation'].iloc[0])
    df['semaine_formation'] = semaine
    df['annee_formation'] = annee
    df['mois_formation'] = mois

    df = df[~df.apply(lambda row: row.astype(str).str.contains("Filtres appliqués", case=False, na=False)).any(axis=1)]
    df = df[df['ggid'].notna()]
    df = df[df['ggid'].astype(str).str.isdigit()]
    df.reset_index(drop=True, inplace=True)

    return df
