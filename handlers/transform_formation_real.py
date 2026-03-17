import logging
import pandas as pd
from utils.excel_utils import normaliser_colonnes, split_nom_prenom, corriger_date, extraire_semaine_annee_mois
from io import BytesIO


def nettoyer_fichier_formation_realiser(blob_client):
    logging.info("Fonction de nettoyage appelée pour le fichier formation réalisées")
    stream = BytesIO()
    blob_data = blob_client.download_blob()
    blob_data.readinto(stream)
    stream.seek(0)

    df = pd.read_excel(stream)
    df.columns = normaliser_colonnes(df.columns)
    df['ggid'] = df['ggid'].astype(pd.Int64Dtype()).astype(str).str.zfill(8)

    if 'nom_prenom' in df.columns:
        idx = df.columns.get_loc("nom_prenom")
        nouvelles_colonnes = df['nom_prenom'].apply(split_nom_prenom)
        nouvelles_colonnes.columns = ['nom', 'prenom']
        df.drop(columns=['nom_prenom'], inplace=True)
        df.insert(idx, 'nom', nouvelles_colonnes['nom'])
        df.insert(idx + 1, 'prenom', nouvelles_colonnes['prenom'])

    colonnes_date = ["date_debut", "date_de_fin"]
    for col in colonnes_date:
        if col in df.columns:
            df[col] = df[col].apply(corriger_date)

    df.rename(columns={  # ce bloc doit être en dehors du `if` pour s'exécuter même si 'nom_prénom' n'existe pas
        "libelle_activite": "libelle_catalogue",
        "type_d'activite": "type_formation",
        "duree_en_heures": "duree_H",
        "date_de_fin": "date_formation",
        "plateforme": "nom_plateforme",
        "modalite":"dispositif"
    }, inplace=True)


    df['source'] = blob_client.blob_name
    
    semaine, annee, mois = extraire_semaine_annee_mois(df['date_formation'].iloc[0])
    df['semaine_formation'] = semaine
    df['annee_formation'] = annee
    df['mois_formation'] = mois

    df = df[df['duree_H'].notna()]
    df = df[df['ggid'].astype(str).str.isdigit()]

    if 'duree_H' in df.columns:
        df['duree_H'] = pd.to_numeric(df['duree_H'], errors='coerce')  
        df['duree_H'] = df['duree_H'].round(2) 

    for col in ['date_debut', 'date_formation']:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors='coerce')  # remplace les erreurs par NaT

    # Remplacement des NaN/NaT par None (compatible avec SQL Server si champs nullable)
    df = df.where(pd.notnull(df), None)

    # Nettoyage des chaînes de caractères (évite les valeurs comme 'nan' ou 'None' en texte)
    for col in df.select_dtypes(include='object').columns:
        df[col] = df[col].astype(str).replace({'nan': None, 'None': None}).str.strip()


    return df
