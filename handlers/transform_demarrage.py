import logging
import pandas as pd
import unicodedata
import re
from utils.excel_utils import normaliser_colonnes, clean_text
from io import BytesIO


def _canon(s: str) -> str:
    """Normalise le nom de la feuille : mise en minuscule, suppression des accents, espaces réduits."""
    s = str(s).strip()
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def nettoyer_demarrage(blob_client):
    """
    Transforme et nettoie la feuille 'Démarrage 2026'.
    Retourne un DataFrame nettoyé contenant les colonnes :
    `ggid`, `semaine`, `assistante`, `dossier`, `demand_owner`, `date_demarrage`.
    """
    logging.info("Fonction de nettoyage appelée pour le fichier Démarrage 2026")

    # Lecture du fichier depuis le blob en mémoire
    stream = BytesIO()
    blob_data = blob_client.download_blob()
    blob_data.readinto(stream)
    stream.seek(0)

    # Ouverture du fichier Excel
    with pd.ExcelFile(stream, engine="openpyxl") as xls:
        logging.info(f"📑 Feuilles trouvées : {xls.sheet_names}")

        # 1) Sélectionner toutes les feuilles dont le nom contient "demarrage"
        synthese_sheets = [
            s for s in xls.sheet_names
            if "demarrage" in _canon(s)
        ]

        # Vérification : aucune feuille trouvée
        if not synthese_sheets:
            raise ValueError("❌ Aucune feuille 'Démarrage' trouvée.")

        logging.info(f"📝 Feuilles Démarrage détectées : {synthese_sheets}")

        # Pour l’instant, on traite uniquement la première feuille correspondante
        sheet_name = synthese_sheets[0]
        logging.info(f"📄 Lecture feuille : {sheet_name}")

        df = pd.read_excel(xls, sheet_name=sheet_name, engine="openpyxl")

        # Suppression des lignes/colonnes entièrement vides + normalisation des colonnes
        df = df.dropna(axis=0, how="all").dropna(axis=1, how="all")
        df.columns = normaliser_colonnes(df.columns)

        # Renommage des colonnes reconnues
        renames = {
            "do": "demand_owner",
            "date_démarrage": "date_demarrage",
            "date_demarrage": "date_demarrage",
            "assistante": "assistante",
            "semaine": "semaine",
            "dossier": "dossier",
            "ggid": "ggid"
        }
        df.rename(columns={k: v for k, v in renames.items() if k in df.columns}, inplace=True)

        # Sélection des colonnes utiles
        candidates = ["ggid", "semaine", "assistante", "dossier", "demand_owner", "date_demarrage"]
        present = [c for c in candidates if c in df.columns]
        df = df[present]

        # Nettoyage texte sur les colonnes pertinentes
        for col in [c for c in ["assistante", "dossier", "demand_owner"] if c in df.columns]:
            df[col] = df[col].apply(clean_text)

        # Conversion des dates
        if 'date_demarrage' in df.columns:
            df['date_demarrage'] = pd.to_datetime(df['date_demarrage'], format="%d/%m/%Y", errors="coerce")

        # Normalisation du GGID
        if 'ggid' in df.columns:
            df = df[df['ggid'].notna()]
            df['ggid'] = df['ggid'].astype(str).str.extract(r"(\d+)")[0]
            df = df[df['ggid'].notna()]
            df['ggid'] = df['ggid'].astype(int)

        logging.info(f"✅ Démarrage cleaned: {len(df)} rows")
        return df