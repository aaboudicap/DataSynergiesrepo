import pandas as pd
from utils.excel_utils import normaliser_colonnes, split_talent, harmoniser_etablissement, clean_text, tronquer_chaine,nettoyer_texte_sql
import logging
from io import BytesIO
import re


mapping_entites = {
  "meroux": ("GRAND EST", "EST Nord"),
  "schiltigheim": ("GRAND EST", "EST Nord"),
  "nancy": ("GRAND EST", "EST Nord"),
  "metz": ("GRAND EST", "EST Nord"),
  "lille": ("GRAND EST", "Est Nord"),
  "issy-les-moulineaux": ("GRAND EST", "Est Nord")
}
def definir_entites_niveaux(etab):
   if not isinstance(etab, str):
      return pd.Series(["", ""])
   etab_normalise = etab.strip().lower()
   return pd.Series(mapping_entites.get(etab_normalise, ("", "")))


def nettoyer_ressource(blob_client):
  logging.info("Fonction de nettoyage appelée pour le fichier ressource")
  stream = BytesIO()
  blob_data = blob_client.download_blob()
  blob_data.readinto(stream)
  stream.seek(0)

  df = pd.read_excel(stream)
  df.columns = normaliser_colonnes(df.columns)
  df['ggid'] = df['ggid'].astype(pd.Int64Dtype()).astype(str).str.zfill(8)
  def extraire_entites(valeur):
    if isinstance(valeur, str):
        morceaux = valeur.strip().split(" ")
        if len(morceaux) >= 3:
            entite_1 = morceaux[0]  # CIS
            entite_2 = ' '.join(morceaux[2:])  # tout ce qui vient après "FR"
            return pd.Series([entite_1, entite_2])
    return pd.Series(["", ""])
    
    
  df = df[~df['workspace'].astype(str).str.contains("Total", case=False, na=False)]

  
  def trouver_access_pour_workspace(row):
      workspace = str(row['workspace']) if pd.notna(row['workspace']) else ""
      access_list = str(row['list_access']).split('\n') if pd.notna(row['list_access']) else []

      for access in access_list:
          if workspace in access:
              match = re.search(r'\(([^)]+)\)', access)
              if match:
                  return match.group(1)
      return None  # ou "UNKNOWN"

  df['list_access'] = df.apply(trouver_access_pour_workspace, axis=1)

  idx = df.columns.get_loc('workspace')
  nouvelles_colonnes = df['workspace'].apply(extraire_entites)
  nouvelles_colonnes.columns = ['entite_niveau_1', 'entite_niveau_2']
  df.drop(columns=['workspace'], inplace=True)
  df.insert(idx, 'entite_niveau_1', nouvelles_colonnes['entite_niveau_1'])
  df.insert(idx + 1, 'entite_niveau_2', nouvelles_colonnes['entite_niveau_2'])

  df.rename(columns={
        "production_unit":"pu_code",
        "talent_emails":"adresse_mail",
        "talent_entry_date":"date_entree",
        "highlighted_skills":"highlights_skills",
        "assistant":"hras",
        "mentor":"manager",
        "talent_office":"etablissement"

    }, inplace=True)

  if 'talent' in df.columns: 
        idx = df.columns.get_loc("talent")
        nouvelles_colonnes = df['talent'].apply(split_talent)
        nouvelles_colonnes.columns = ['nom', 'prenom']
        df.drop(columns=['talent'], inplace=True)
        df.insert(idx, 'nom', nouvelles_colonnes['nom'])
        df.insert(idx + 1, 'prenom', nouvelles_colonnes['prenom'])




  nouvelles_entites = df['etablissement'].apply(definir_entites_niveaux)
  nouvelles_entites.columns = ['entite_niveau_3', 'entite_niveau_4']
  df = pd.concat([df, nouvelles_entites], axis=1)
  df['etablissement'] = df['etablissement'].apply(harmoniser_etablissement)
  df = df[~df.apply(lambda row: row.astype(str).str.contains("Filtres appliqués", case=False, na=False)).any(axis=1)]

  df = df[df['ggid'].notna()]
  df = df[df['ggid'].astype(str).str.isdigit()]

  df.reset_index(drop=True, inplace=True)

  
  df['ggid'] = df['ggid'].astype(int)


  colonnes_role = ["hras", "sp2_lead", "local_grade","highlights_skills","role", "list_language", "hrbp", "professional_group"] 
  for col in colonnes_role:
      if col in df.columns:
          df[col] = df[col].apply(clean_text)


  longueur_max = 500 # à adapter selon la définition de ta colonne SQL
  df['highlights_skills'] = df['highlights_skills'].apply(lambda x: tronquer_chaine(x, longueur_max))

  return df