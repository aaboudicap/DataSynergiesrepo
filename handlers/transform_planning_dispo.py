import logging
import pandas as pd
import unicodedata
import re
from utils.excel_utils import normaliser_colonnes
from io import BytesIO


def _canon(s: str) -> str:
    """Normalize sheet name: lowercase, strip accents, spaces."""
    s = str(s).strip()
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def nettoyer_planning_dispo(blob_client):
    """
    Transform and clean the Planning dispo data from Excel file.
    """
    logging.info("Fonction de nettoyage appelée pour le fichier Planning dispo")

    # --------------------------------------------------------------
    # 1) Télécharger proprement le fichier en mémoire
    # --------------------------------------------------------------
    blob_data = blob_client.download_blob().readall()
    logging.info(f"📦 Taille du fichier téléchargé : {len(blob_data)} octets")

    if len(blob_data) == 0:
        raise ValueError("❌ Le fichier téléchargé est vide.")

    stream = BytesIO(blob_data)

    # --------------------------------------------------------------
    # 2) Liste des feuilles
    # --------------------------------------------------------------
    with pd.ExcelFile(stream, engine="openpyxl") as xls:

        logging.info(f"📑 Feuilles trouvées dans le fichier : {xls.sheet_names}")

        synthese_sheets = [
            s for s in xls.sheet_names
            if "planning" in _canon(s) and "dispo" in _canon(s)
        ]

        if not synthese_sheets:
            raise ValueError("❌ Aucune feuille 'Planning dispo...' trouvée.")

        logging.info(f"📝 Feuilles Planning dispo détectées : {synthese_sheets}")

        # ----------------------------------------------------------
        # 3) Traitement de chaque feuille détectée
        # ----------------------------------------------------------
        df_final = None

        for sheet_name in synthese_sheets:

            logging.info(f"📄 Lecture feuille : {sheet_name}")

            # Première lecture SANS header pour détecter la ligne "Prenom Nom"
            df_raw = pd.read_excel(
                xls,
                sheet_name=sheet_name,
                header=None,
                engine="openpyxl"
            )

            if df_raw is None or df_raw.shape[0] == 0:
                logging.warning(f"⚠ Feuille '{sheet_name}' vide ou illisible.")
                continue

            # Chercher la ligne contenant "Prenom Nom"
            matches = df_raw[df_raw.eq("Prenom Nom").any(axis=1)]
            if matches.empty:
                logging.warning(f"⚠ Pas de colonne 'Prenom Nom' dans la feuille '{sheet_name}'.")
                continue

            header_row = matches.index[0]
            logging.info(f"🔎 Ligne d’en-tête détectée : {header_row}")

            # Relire la feuille AVEC le bon header
            stream.seek(0)  # revenir au début du fichier
            df = pd.read_excel(
                stream,
                sheet_name=sheet_name,
                header=header_row,
                engine="openpyxl"
            )

            # ------------------------------------------------------
            # 4) Nettoyage du dataframe
            # ------------------------------------------------------
            df = df.dropna(axis=0, how="all").dropna(axis=1, how="all")
            df.columns = normaliser_colonnes(df.columns)

            # Log des colonnes après nettoyage initial
            logging.info(f"📋 Colonnes actuelles : {list(df.columns)}")
            
            # Renommages - ajout de "talent" pour la colonne "prenom_nom"
            column_renames = {
                "unnamed_4": "grade",
                "unnamed:_4": "grade",
                "unnamed_5": "site",
                "unnamed:_5": "site",
                "unnamed_31": "date_dispo",
                "unnamed:_31": "date_dispo",
                "unnamed_33": "anglais",
                "unnamed:_33": "anglais",
                "unnamed_34": "mobilite",
                "unnamed:_34": "mobilite",
                "prenom_nom" : "talent"
            }
            df.rename(columns=column_renames, inplace=True)                 


    # 7) Conversion de la date
        if "date_dispo" in df.columns:
            df["date_dispo"] = pd.to_datetime(df["date_dispo"], format="%d/%m/%Y", errors="coerce")


            # Conversion S11 → S35 en 0/1
            columns_s11_s35 = [f"s{i}" for i in range(11, 36)]
            existing = [c for c in columns_s11_s35 if c in df.columns]
            if existing:
                df[existing] = df[existing].fillna(0).astype(int)


            logging.info(f"✅ Feuille '{sheet_name}' nettoyée ({len(df)} lignes)")

            df_final = df  # garder la dernière feuille traitée

    # 10) Normalisation du GGID si présent
        if "ggid" in df.columns:
            df['ggid'] = df['ggid'].astype(str).str.extract(r"(\d+)")[0]
            df = df[df['ggid'].notna()]
            df['ggid'] = df['ggid'].astype(str).str.zfill(8)
        else:
            raise ValueError("❌ 'ggid' colonne introuvable après normalisation GGID")

    if df_final is None:
        raise ValueError("❌ Aucune donnée Planning dispo n'a pu être extraite.")

    # Remplir les valeurs manquantes d'anglais et mobilité par "non" si ces colonnes existent
    for col in ["anglais", "mobilite"]:
        if col in df_final.columns:
            df_final[col] = df_final[col].fillna("non")

    if "date_dispo" not in df_final.columns:
        raise ValueError(f"❌ Colonne 'date_dispo' introuvable. Colonnes disponibles : {list(df_final.columns)}")
    

        # Supprimer les colonnes parasites connues
    cols_to_drop = ["talent_id","unnamed_32", "unnamed:_32", "unnamed_35", "unnamed:_35", "unnamed:_3",'unnamed_3']
    df.drop(columns=[c for c in cols_to_drop if c in df.columns], inplace=True, errors="ignore")
    
    logging.info(f"📌 Aprés dropping, colonnes finales: colonnes={list(df.columns)}")
    logging.info(f" Types données dans la df finale:\n{df.dtypes}")
    logging.info(df[['talent','grade','site','date_dispo']].dtypes)

    df_final = df_final.drop_duplicates(subset=["talent", "date_dispo"], keep="last")

    return df_final
