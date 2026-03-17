import logging
import pandas as pd
from utils.excel_utils import enlever_accents,normaliser_colonnes_activité, split_talent, extraire_semaine_annee_mois,harmoniser_etablissement
from io import BytesIO


def nettoyer_fichier_activites(blob_client):
    logging.info("Fonction de nettoyage appelée pour le fichier whoz activités")
    # Tu peux aussi tester avec un logging si tu préfères :
    # logging.info("Fonction de nettoyage appelée")
    
    stream = BytesIO()
    blob_data = blob_client.download_blob()
    blob_data.readinto(stream)
    stream.seek(0)

    df_activites = pd.read_excel(stream)

    df_activites.columns = normaliser_colonnes_activité(df_activites.columns)

    df_activites['ggid'] = df_activites['ggid'].astype(pd.Int64Dtype()).astype(str).str.zfill(8)

    df_activites.rename(columns={
        "resource_practice":"entite_niveau_2",
        "resource_sub_practic": "entite_niveau_3",
        "resource_practice_su" : "entite_niveau_4",
        "production_unit" : "pu_code",
        "mentor":"manager",
        "talent_city":"etablissement",
        "work-study":"work_study",
        "therapeutic_half-time": "therapeutic_half_time"
    }, inplace=True)


    #Dictionnaire de correspondance pour entite_niveau_2
    mapping_entite_niveau_2 = {
        "MANAGED SERVICES": "MS",
        "PNC": "P&C",
        "P&C": "P&C",
        "CORE": "CORE"
    }

    # Fonction d'harmonisation
    def harmoniser_entite_niveau_2(val):
        if isinstance(val, str):
            val = val.upper().strip()
            return mapping_entite_niveau_2.get(val, ''.join(m[0].upper() for m in val.split()))
        return ''

    # Application de la fonction
    df_activites['entite_niveau_2'] = df_activites['entite_niveau_2'].apply(harmoniser_entite_niveau_2)


    df_activites['etablissement']=df_activites['etablissement'].apply(harmoniser_etablissement)

    if 'talent' in df_activites.columns: 
        idx = df_activites.columns.get_loc("talent")
        nouvelles_colonnes = df_activites['talent'].apply(split_talent)
        nouvelles_colonnes.columns = ['nom', 'prenom']
        df_activites.drop(columns=['talent'], inplace=True)
        df_activites.insert(idx, 'nom', nouvelles_colonnes['nom'])
        df_activites.insert(idx + 1, 'prenom', nouvelles_colonnes['prenom'])

    
    def nettoyer_nom_mentor(nom):
      if isinstance(nom, str):
        nom_sans_accents = enlever_accents(nom)
        return ' '.join(mot.capitalize() for mot in nom_sans_accents.strip().split())
      return nom

    df_activites['manager'] = df_activites['manager'].apply(nettoyer_nom_mentor)
    df_activites = df_activites[~df_activites.apply(lambda row: row.astype(str).str.contains("Filtres appliqués", case=False, na=False)).any(axis=1)]
    df_activites = df_activites[~df_activites.apply(lambda row: row.astype(str).str.contains("Total", case=False, na=False)).any(axis=1)]

    df_activites = df_activites[df_activites['ggid'].notna()]
    df_activites = df_activites[df_activites['ggid'].astype(str).str.isdigit()]
    df_activites.reset_index(drop=True, inplace=True)
    df_activites = df_activites[df_activites['mois'].notna()]
    
    # # Extraire year_activity et month_activity from mois
    # df_activites['year_activite'] = pd.to_datetime(df_activites['mois']).dt.year
    # df_activites['month_activite'] = pd.to_datetime(df_activites['mois']).dt.month
    
    df_activites['source'] = blob_client.blob_name
    

    # Add validation before extracting date information
    if pd.isna(df_activites['mois'].iloc[0]) or not isinstance(df_activites['mois'].iloc[0], str):
        logging.warning(f"⚠️ Première valeur 'mois' est invalide : {df_activites['mois'].iloc[0]} (type: {type(df_activites['mois'].iloc[0])})")
        # Convert to string if it's a numeric value
        mois_value = str(df_activites['mois'].iloc[0]) if pd.notna(df_activites['mois'].iloc[0]) else None
    else:
        mois_value = df_activites['mois'].iloc[0]

    if mois_value:
        semaine, annee, mois_file = extraire_semaine_annee_mois(mois_value)
        df_activites['semaine_activite'] = semaine
        df_activites['annee_activite'] = annee
        df_activites['mois_activite'] = mois_file
    else:
        logging.error("❌ Impossible d'extraire les informations de date - la colonne 'mois' est vide")
        raise ValueError("La colonne 'mois' ne contient pas de données valides")

    # semaine, annee, mois_file = extraire_semaine_annee_mois(df_activites['mois'].iloc[0])
    # df_activites['semaine_activite'] = semaine
    # df_activites['annee_activite'] = annee
    # df_activites['mois_activite'] = mois_file

    df_activites['entite_niveau_1']='CIS'
    
    df_activites = df_activites[~df_activites['ggid'].duplicated(keep='first')]
    logging.info(f"Après suppression des doublons:\n{df_activites.head(20)}")
    
    logging.info(f"✅ Fichier nettoyé, nombre de lignes : {len(df_activites)}")

    return df_activites