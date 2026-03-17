import logging
import pandas as pd
from utils.excel_utils import normaliser_colonnes, clean_text, canon
from io import BytesIO


def nettoyer_positionnement(blob_client):
    """
    Transform and clean the Positionnement sheet
    Returns: cleaned DataFrame with `ggid`, `date` (if present) and cleaned columns
    """
    logging.info("Fonction de nettoyage appelée pour le fichier Positionnement")

    stream = BytesIO()
    blob_data = blob_client.download_blob()
    blob_data.readinto(stream)
    stream.seek(0)

    with pd.ExcelFile(stream, engine="openpyxl") as xls:
        logging.info(f"📑 Feuilles trouvées : {xls.sheet_names}")

        # 1) Sélectionner toutes les feuilles dont le nom commence par "positionnement"
        synthese_sheets = [
            s for s in xls.sheet_names
            if canon(s).startswith("positionnement")
        ]

        if not synthese_sheets:
            raise ValueError("❌ Aucune feuille 'Positionnement' trouvée.")

        logging.info(f"📝 Feuilles Positionnement détectées : {synthese_sheets}")

        # Lecture de la première feuille correspondante
        sheet_name = synthese_sheets[0]
        logging.info(f"📄 Lecture feuille : {sheet_name}")
        df = pd.read_excel(xls, sheet_name=sheet_name, engine="openpyxl")

        # Droppage des lignes/colonnes entièrement vides + normalisation des colonnes
        df = df.dropna(axis=0, how="all").dropna(axis=1, how="all")
        df.columns = normaliser_colonnes(df.columns)

        # Renommage des colonnes reconnues
        renames = {
            "unnamed_5": "dossier",
            "date": "semaine",
            "owner": "owner",
            "client": "client",
            "ggid": "ggid",
            "collaborateur": "talent",
            "statut": "statut"
        }
        df.rename(columns={k: v for k, v in renames.items() if k in df.columns}, inplace=True)

        # Garder uniquement les colonnes d’intérêt
        candidates = ["semaine", "owner", "client", "dossier", "ggid", "talent", "statut"]
        present = [c for c in candidates if c in df.columns]
        df = df[present]

        # Nettoyer les colonnes textuelles pour éviter les problèmes de matching plus tard
        for col in [c for c in ["owner", "client", "dossier", "talent", "statut"] if c in df.columns]:
            df[col] = df[col].apply(clean_text)

        # Normaliser les GGID (extraction de la partie numérique)
        if 'ggid' in df.columns:
            df = df[df['ggid'].notna()]
            df['ggid'] = df['ggid'].astype(str).str.extract(r"(\d+)")[0]
            df = df[df['ggid'].notna()]
            df['ggid'] = df['ggid'].astype(int)

        logging.info(f"✅ Positionnement cleaned: {len(df)} rows")
        return df
