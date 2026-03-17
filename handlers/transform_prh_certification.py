import logging
import pandas as pd
from io import BytesIO
from utils.excel_utils import (
    normaliser_colonnes,
    split_nom_prenom,
    corriger_date,
    nettoyer_texte_sql,
    extraire_semaine_annee_mois
)

def _strip_nbsp(x):
    if isinstance(x, str):
        return x.replace("\xa0", " ").strip()
    return x

def _normalize_whitespace_per_column(df):
    """
    Normalizza NBSP/trim solo sulle colonne testuali, senza usare applymap.
    Compatibile anche quando df non è un pandas.DataFrame 'puro'.
    """
    try:
        import pandas.api.types as ptypes
        for col in df.columns:
            col_data = df[col]
            is_string_like = False
            try:
                is_string_like = ptypes.is_string_dtype(col_data) or ptypes.is_object_dtype(col_data)
            except Exception:
                pass

            if is_string_like:
                try:
                    df[col] = col_data.map(_strip_nbsp)
                except Exception:
                    
                    df[col] = [ _strip_nbsp(v) for v in col_data ]
            else:
                
                continue
    except Exception:
        
        for col in df.columns:
            try:
                df[col] = [ _strip_nbsp(v) for v in df[col] ]
            except Exception:
                
                pass
    return df


def nettoyer_prh_certification(blob_client):
    logging.info("Fonction de nettoyage appelée pour le fichier PRH certifications")

    # --------------------------
    # Chargement du fichier
    # --------------------------
    stream = BytesIO()
    blob_data = blob_client.download_blob()
    blob_data.readinto(stream)
    stream.seek(0)

    df = pd.read_excel(stream, dtype=str, engine="openpyxl")

    # --------------------------
    # Normalisation des colonnes
    # --------------------------
    df.columns = normaliser_colonnes(df.columns)

    df.rename(columns={
    "theme_de_certification": "theme",
    "date_de_passage": "date_passage",
    "statut_de_validite": "statut_validite"

}, inplace=True)

    # --------------------------
    # Suppression lignes parasites (bandeau filtres, totaux)
    # --------------------------
    df = df[
        ~df.apply(
            lambda row: row.astype(str).str.contains("Filtres appliqués", case=False, na=False),
            axis=1,
        )
    ]
    df = df[
        ~df.apply(
            lambda row: row.astype(str).str.contains("Total", case=False, na=False),
            axis=1,
        )
    ]

    # --------------------------
    # Normalisation globale NBSP/trim (senza applymap)
    # --------------------------
    df = _normalize_whitespace_per_column(df)

    # --------------------------
    # Nettoyage GGID (pad à 8 + filtre digits)
    # --------------------------
    if "ggid" in df.columns:
        df["ggid"] = (
            df["ggid"]
            .astype(str)
            .str.replace(r"[ \u00A0]", "", regex=True)
            .str.strip()
        )
        df = df[df["ggid"].notna()]
        df = df[df["ggid"].str.isdigit()]
        # Padding sans utiliser zfill directement pour éviter les problèmes avec les types non standard de DataFrame
        df["ggid"] = df["ggid"].str.zfill(8)
    else:
        logging.warning("Colonne 'ggid' absente du fichier PRH certifications")

    # --------------------------
    # Split NOM / PRÉNOM depuis 'nom_prenom'
    # --------------------------
    if "nom_prenom" in df.columns:
        idx = df.columns.get_loc("nom_prenom")
        nouvelles_colonnes = df["nom_prenom"].astype(str).apply(split_nom_prenom)
        try:
            nouvelles_colonnes.columns = ["nom", "prenom"]
        except Exception:
            nouvelles_colonnes = nouvelles_colonnes.apply(lambda x: pd.Series(x, index=["nom", "prenom"]))
        df.drop(columns=["nom_prenom"], inplace=True)
        df.insert(idx, "nom", nouvelles_colonnes["nom"])
        df.insert(idx + 1, "prenom", nouvelles_colonnes["prenom"])

    # --------------------------
    # Correction dates (safe)
    # --------------------------
    if "date_de_passage" in df.columns:
        df["date_de_passage"] = df["date_de_passage"].apply(
            lambda x: corriger_date(x) if pd.notna(x) and str(x).strip() else pd.NaT
        )

    # --------------------------
    # Nettoyage colonnes texte
    # --------------------------
    colonnes_texte = [
        "certification",
        "theme_de_certification",
        "statut_de_validite",
        "entite_niveau_1",
        "entite_niveau_2",
        "entite_niveau_3",
        "entite_niveau_4",
        "pu_code",
        "etablissement",
    ]
    for col in colonnes_texte:
        if col in df.columns:
            try:
                df[col] = df[col].apply(lambda v: nettoyer_texte_sql(v) if isinstance(v, str) else v)
            except Exception:
                # Fallback se apply non disponibile: ciclo esplicito
                df[col] = [ nettoyer_texte_sql(v) if isinstance(v, str) else v for v in df[col] ]

    # --------------------------
    # Filtres de sûreté + reset index
    # --------------------------
    if "ggid" in df.columns:
        df = df[df["ggid"].notna() & df["ggid"].str.isdigit()]
    df.reset_index(drop=True, inplace=True)

    # --------------------------
    # Ajout source + semaine/annee/mois
    # --------------------------
    df["source"] = blob_client.blob_name


    semaine, annee, mois = extraire_semaine_annee_mois(df["date_passage"].iloc[0])
    df["semaine_certif"] = semaine
    df["annee_certif"] = annee
    df["mois_certif"] = mois

    # Default opzionale per entite_niveau_1
    if "entite_niveau_1" not in df.columns:
        df["entite_niveau_1"] = "CIS"

    logging.info(f"✅ Fichier PRH certifications nettoyé, lignes : {len(df)}")
    return df