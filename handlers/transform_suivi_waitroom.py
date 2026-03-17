import logging
import pandas as pd
import unicodedata
import re
from utils.excel_utils import normaliser_colonnes, clean_text
from io import BytesIO


def _canon(s: str) -> str:
    """
    Normalise un nom de feuille Excel :
    - suppression des accents
    - mise en minuscules
    - réduction des espaces successifs
    """
    s = str(s).strip()
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def nettoyer_suivi_waitroom(blob_client):
    """
    Nettoie la feuille 'Suivi Mission' d’un fichier Excel issu d’un blob Azure.

    Opérations réalisées :
    - identification de la feuille contenant 'suivi mission'
    - suppression des lignes / colonnes entièrement vides
    - normalisation des noms de colonnes
    - renommage des colonnes standard (collaborateur → talent)
    - sélection des colonnes utiles
    - nettoyage des colonnes texte
    - conversion des dates
    - normalisation du GGID (extraction des valeurs numériques)

    Retourne :
        Un DataFrame propre contenant : 
        ggid, talent, client, date_debut_mission, date_fin_mission, tjm, cm%, code_projet
    """
    logging.info("🔧 Lancement du nettoyage pour le fichier Suivi Waitroom")

    # Ouverture du flux du fichier Excel
    stream = BytesIO()
    blob_data = blob_client.download_blob()
    blob_data.readinto(stream)
    stream.seek(0)

    with pd.ExcelFile(stream, engine="openpyxl") as xls:
        logging.info(f"📑 Feuilles disponibles : {xls.sheet_names}")

        # Recherche des feuilles contenant "suivi mission"
        synthese_sheets = [
            s for s in xls.sheet_names
            if "suivi mission" in _canon(s)
        ]

        if not synthese_sheets:
            raise ValueError("❌ Aucune feuille 'Suivi Mission' détectée dans le fichier.")

        logging.info(f"📝 Feuilles Suivi Mission identifiées : {synthese_sheets}")

        # Traitement de la première feuille trouvée
        sheet_name = synthese_sheets[0]
        logging.info(f"📄 Lecture de la feuille : {sheet_name}")

        df = pd.read_excel(xls, sheet_name=sheet_name, engine="openpyxl")

        # Suppression de lignes/colonnes vides + normalisation des noms de colonnes
        df = df.dropna(axis=0, how="all").dropna(axis=1, how="all")
        df.columns = normaliser_colonnes(df.columns)

        # Renommage standard des colonnes importantes
        renames = {
            "collaborateur": "talent",
            "date_debut": "date_debut_mission",
            "date_fin": "date_fin_mission"
        }
        df.rename(columns={k: v for k, v in renames.items() if k in df.columns}, inplace=True)

        # Sélection des colonnes pertinentes
        colonnes_souhaitees = [
            "ggid", "talent", "client", 
            "date_debut_mission", "date_fin_mission",
            "tjm", "cm%", "code_projet"
        ]
        presentes = [c for c in colonnes_souhaitees if c in df.columns]
        df = df[presentes]

        # Nettoyage des colonnes texte
        for col in [c for c in ["talent"] if c in df.columns]:
            df[col] = df[col].apply(clean_text)

        # Conversion des colonnes de dates
        if "date_debut_mission" in df.columns:
            df["date_debut_mission"] = pd.to_datetime(
                df["date_debut_mission"], format="%d/%m/%Y", errors="coerce"
            )

        if "date_fin_mission" in df.columns:
            df["date_fin_mission"] = pd.to_datetime(
                df["date_fin_mission"], format="%d/%m/%Y", errors="coerce"
            )

        # Normalisation du GGID : extraction numériques + conversion int
        if "ggid" in df.columns:
            df = df[df["ggid"].notna()]
            df["ggid"] = df["ggid"].astype(str).str.extract(r"(\d+)")[0]
            df = df[df["ggid"].notna()]
            df["ggid"] = df["ggid"].astype(int)

        logging.info(f"✅ Nettoyage terminé : {len(df)} lignes nettoyées")
        return df