import logging
import pandas as pd
from utils.excel_utils import normaliser_colonnes, split_nom_prenom, corriger_date, email_to_nom_prenom,extraire_semaine_annee_mois, nettoyer_texte_sql
from io import BytesIO


def nettoyer_pepsrh(blob_client):
    logging.info("Fonction de nettoyage appelée pour le fichier pepsrh")

    stream = BytesIO()
    blob_data = blob_client.download_blob()
    blob_data.readinto(stream)
    stream.seek(0)

    df = pd.read_excel(stream)

    df.columns = normaliser_colonnes(df.columns)
    df['ggid'] = df['ggid'].astype(str).str.zfill(8)

    if 'nom_prenom' in df.columns:
        idx = df.columns.get_loc("nom_prenom")  #  MODIF: nom_prénom devient nom_prenom
        nouvelles_colonnes = df['nom_prenom'].apply(split_nom_prenom)
        nouvelles_colonnes.columns = ['nom', 'prenom']
        df.drop(columns=['nom_prenom'], inplace=True)
        df.insert(idx, 'nom', nouvelles_colonnes['nom'])
        df.insert(idx + 1, 'prenom', nouvelles_colonnes['prenom'])

    colonnes_role = ["rrh", "assistante", "manager"]  
    for col in colonnes_role:
        if col in df.columns:
            df[col] = df[col].apply(email_to_nom_prenom)

    df.rename(columns={
        "libelle_catalogue_formation":"libelle_catalogue",
        "certifiante_oui/non":"est_certifiante",
        "assistante":"hras",
        "statut_de_la_demande":"statut_demande",
        "sous-domaine" : "sous_domaine"
    }, inplace=True)

    def convertir_oui_non_en_bit(val):
        if isinstance(val, str):
            return 1 if val.strip().lower() in ['oui', 'true', '1'] else 0
        return int(bool(val))
        
    if 'est_certifiante' in df.columns:
        df['est_certifiante'] = df['est_certifiante'].apply(convertir_oui_non_en_bit)

    colonnes_texte = ['domaine', 'sous_domaine']
    for col in colonnes_texte:
        if col in df.columns:
            df[col] = df[col].apply(nettoyer_texte_sql)

    df['nb_jours'] = pd.to_numeric(df['nb_jours'], errors='coerce').fillna(0).astype(float).round(2)

    df = df[~df.apply(lambda row: row.astype(str).str.contains("Filtres appliqués", case=False, na=False)).any(axis=1)]
    df = df[df['ggid'].notna()]
    df = df[df['ggid'].astype(str).str.isdigit()]
    df.reset_index(drop=True, inplace=True)
    df['source'] = blob_client.blob_name
    

    # Aojuter les colonnes de semaine, mois, année à partir de la date de début prévisionnelle
    semaine_debut, annee_debut, mois_debut = extraire_semaine_annee_mois(df['date_debut_previsionnelle'].iloc[0])
    df['semaine_debut'] = semaine_debut
    df['annee_debut'] = annee_debut
    df['mois_debut'] = mois_debut

    df['semaine_debut'] = pd.to_numeric(df['semaine_debut'], errors='coerce')
    df['mois_debut'] = pd.to_numeric(df['mois_debut'], errors='coerce')
    df['annee_debut'] = pd.to_numeric(df['annee_debut'], errors='coerce')

    # Aojuter les colonnes de semaine, mois, année à partir de la date de fin prévisionnelle
    semaine_fin, annee_fin, mois_fin = extraire_semaine_annee_mois(df['date_fin_previsionnelle'].iloc[0])
    df['semaine_fin'] = semaine_fin
    df['annee_fin'] = annee_fin
    df['mois_fin'] = mois_fin

    df['semaine_fin'] = pd.to_numeric(df['semaine_fin'], errors='coerce')
    df['mois_fin'] = pd.to_numeric(df['mois_fin'], errors='coerce')
    df['annee_fin'] = pd.to_numeric(df['annee_fin'], errors='coerce')
    
    
    return df