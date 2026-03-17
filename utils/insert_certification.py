import os
import pyodbc
import logging
import pandas as pd
from utils.excel_utils import safe_date, clean_text

SQL_CONN_STRING = os.environ.get("DatabaseConnection")


def inserer_certifications(df):
    
    required_columns = [
        'ggid', 'nom', 'prenom', 'certification', 'theme',
        'date_passage', 'statut_validite',
        'entite_niveau_1', 'entite_niveau_2',
        'entite_niveau_3', 'entite_niveau_4',
        'pu_code', 'etablissement', 'source',
        'semaine_certif', 'mois_certif', 'annee_certif'
    ]
    missing_columns = [col for col in required_columns if col not in df.columns]
    if missing_columns:
        raise ValueError(f"⚠️ Colonnes manquantes dans le fichier certifications : {missing_columns}")

    with pyodbc.connect(SQL_CONN_STRING) as conn:
        conn.autocommit = False
        cursor = conn.cursor()

        try:
            for index, row in df.iterrows():

                # --------------------------------------
                # Skip righe interamente vuote
                # --------------------------------------
                if row.isnull().all():
                    logging.info(f"⏭️ Ligne {index} ignorée car vide.")
                    continue

                ggid = str(row['ggid']).strip().zfill(8)

                # --------------------------------------
                # ENTITE — Normalisation + recherche ou création
                # --------------------------------------
                entite_vals = tuple(
                    '' if pd.isna(val) else str(val).strip()
                    for val in (
                        row['entite_niveau_1'], row['entite_niveau_2'],
                        row.get('entite_niveau_3', ''), row.get('entite_niveau_4', ''),
                        row.get('pu_code', ''), row.get('etablissement', '')
                    )
                )

                cursor.execute("""
                    SELECT id_entite
                    FROM dim_entites
                    WHERE entite_niveau_1 = ? AND entite_niveau_2 = ?
                      AND entite_niveau_3 = ? AND entite_niveau_4 = ?
                      AND pu_code = ? AND etablissement = ?
                """, *entite_vals)

                ent_row = cursor.fetchone()

                if ent_row:
                    id_entite = ent_row[0]
                else:
                    cursor.execute("""
                        INSERT INTO dim_entites
                        (entite_niveau_1, entite_niveau_2, entite_niveau_3,
                         entite_niveau_4, pu_code, etablissement)
                        OUTPUT INSERTED.id_entite
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, *entite_vals)

                    id_entite = cursor.fetchone()[0]
                    logging.info(f"✅ Nouvelle entité insérée avec ID {id_entite}")

                # --------------------------------------
                # COLLABORATEUR — Insert o Update
                # --------------------------------------
                cursor.execute("SELECT id_entite FROM dim_collaborateur WHERE ggid = ?", ggid)
                collab = cursor.fetchone()

                if collab:
                    current_id_entite = collab[0]

                    # aggiorna id_entite + info base se diverso
                    if current_id_entite != id_entite:
                        cursor.execute("""
                            UPDATE dim_collaborateur
                            SET id_entite = ?, nom = ?, prenom = ?
                            WHERE ggid = ?
                        """, id_entite, row['nom'], row['prenom'], ggid)
                        logging.info(f"🔁 Collaborateur {ggid} mis à jour (nouvelle entité {id_entite})")

                else:
                    cursor.execute("""
                        INSERT INTO dim_collaborateur
                        (ggid, nom, prenom, id_entite)
                        VALUES (?, ?, ?, ?)
                    """, ggid, row['nom'], row['prenom'], id_entite)
                    logging.info(f"✅ Collaborateur {ggid} inséré avec entité {id_entite}")

                # --------------------------------------
                # DEDUPLICATION CERTIFICATION
                # Chiave naturale = (ggid, libelle_certification, date_obtention)
                # --------------------------------------
                libelle = clean_text(row['certification'])
                date_obtention = safe_date(row['date_passage'])

                if date_obtention is None:
                    logging.warning(f"⚠️ Date invalide ligne {index+2} — certification ignorée.")
                    continue

                cursor.execute("""
                    SELECT 1
                    FROM dim_certification
                    WHERE ggid = ? AND libelle_certification = ? AND date_obtention = ?
                """, ggid, libelle, date_obtention)

                exists = cursor.fetchone()

                if exists:
                    logging.info(f"⏭️ Certification déjà existante pour GGID {ggid} : {libelle}")
                    continue

                # --------------------------------------
                # INSERT dans dim_certification
                # --------------------------------------
                cursor.execute("""
                    INSERT INTO dim_certification (
                        ggid,
                        libelle_certification,
                        domaine,
                        date_obtention,
                        statut_validite,
                        entite_niveau_1,
                        entite_niveau_2,
                        entite_niveau_3,
                        entite_niveau_4,
                        pu_code,
                        etablissement,
                        source,
                        semaine_certif,
                        mois_certif,
                        annee_certif
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,?,?,?,?)
                """,
                ggid,
                libelle,
                clean_text(row['theme']),
                date_obtention,
                clean_text(row['statut_validite']),
                row.get('entite_niveau_1'),
                row.get('entite_niveau_2'),
                row.get('entite_niveau_3'),
                row.get('entite_niveau_4'),
                row.get('pu_code'),
                row.get('etablissement')
                )

                logging.info(f"✅ Certification insérée pour GGID {ggid}")

            conn.commit()
            logging.info("🎉 Toutes les certifications ont été insérées avec succès.")

        except Exception as e:
            conn.rollback()
            logging.error(f"❌ Erreur pendant l'insertion : {e}")
            raise
