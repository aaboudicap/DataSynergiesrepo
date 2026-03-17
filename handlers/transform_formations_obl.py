import logging
import pandas as pd
from utils.excel_utils import normaliser_colonnes, split_nom_prenom, corriger_date, email_to_nom_prenom, extraire_semaine_annee_mois
from io import BytesIO


def nettoyer_fichier_formation(blob_client):
    logging.info("Fonction de nettoyage appelée pour le fichier formation obligatoires")

    stream = BytesIO()
    blob_data = blob_client.download_blob()
    blob_data.readinto(stream)
    stream.seek(0)

    df = pd.read_excel(stream)
    df.columns = normaliser_colonnes(df.columns)

    df['ggid'] = df['ggid'].astype(str).str.zfill(8)

    if 'nom_prenom' in df.columns:
        idx = df.columns.get_loc("nom_prenom")  # 🔧 MODIF: nom_prénom devient nom_prenom
        nouvelles_colonnes = df['nom_prenom'].apply(split_nom_prenom)
        nouvelles_colonnes.columns = ['nom', 'prenom']
        df.drop(columns=['nom_prenom'], inplace=True)
        df.insert(idx, 'nom', nouvelles_colonnes['nom'])
        df.insert(idx + 1, 'prenom', nouvelles_colonnes['prenom'])

    # Corriger les colonnes de date si elles existent
    colonnes_date = ["date_d'entree", "realise_le", "assigne_le"]  
    for col in colonnes_date:
        if col in df.columns:
            df[col] = df[col].apply(corriger_date)

    # Renommage final
    df.rename(columns={
        "date_d'entree": "date_entree",        
        "realise_le": "date_formation",       
        "assigne_le": "date_debut", 
        "topic": "libelle_catalogue",
        "completion_status": "completion_statut",
        "entité_niveau_1": "entite_niveau_1",
        "entité_niveau_2": "entite_niveau_2",
        "entité_niveau_3": "entite_niveau_3",
        "entité_niveau_4": "entite_niveau_4"
    }, inplace=True)
    colonnes_role = ["manager", "reviewer", "hrbp", "hras"]  
    for col in colonnes_role:
        if col in df.columns:
            df[col] = df[col].apply(email_to_nom_prenom)

    df['type_formation']= "formation obligatoire"
    df['est_certifiante']= False
    df['source'] = blob_client.blob_name
    
    semaine, annee, mois = extraire_semaine_annee_mois(df['date_formation'].iloc[0])
    df['semaine_formation'] = semaine
    df['annee_formation'] = annee
    df['mois_formation'] = mois

    
    # Nettoyage final
    df = df[~df.apply(lambda row: row.astype(str).str.contains("Filtres appliqués", case=False, na=False)).any(axis=1)]
    df = df[df['ggid'].notna()]
    df = df[df['ggid'].astype(str).str.isdigit()]
    df.reset_index(drop=True, inplace=True)

    return df