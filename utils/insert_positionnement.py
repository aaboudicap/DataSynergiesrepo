import os
import pyodbc
import logging
import datetime
import pandas as pd
from utils.excel_utils import clean_text, safe_date

SQL_CONN_STRING = os.environ.get("DatabaseConnection")


def inserer_positionnement(df):
    """
    Insert Positionnement data into DB (table: fact_positionnement)
    Requires: `ggid` column
    Optional: `semaine`, `owner`, `client`, `dossier`, 'talent', `statut`
    """
    inserted = 0
    ignored = 0
    errors = 0

    if 'ggid' not in df.columns:
        raise ValueError("⚠️ Colonne manquante: ggid")

    with pyodbc.connect(SQL_CONN_STRING) as conn:
        conn.autocommit = False
        cursor = conn.cursor()

        for idx, row in df.iterrows():
            try:
                if row.isnull().all():
                    ignored += 1
                    continue

                ggid = str(row.get('ggid')).strip()
                if not ggid or not ggid.isdigit():
                    logging.warning(f"⏭️ Ligne {idx} ignorée: ggid invalide")
                    ignored += 1
                    continue

                # Prepare fields
                raw_semaine = row.get('semaine') if 'semaine' in df.columns else None
                # Normalize semaine to integer week number
                semaine = None
                if raw_semaine is not None and raw_semaine != '':
                    if isinstance(raw_semaine, (int, float)):
                        try:
                            semaine = int(raw_semaine)
                        except Exception:
                            semaine = None
                    else:
                        dt = safe_date(raw_semaine)
                        if dt is not None:
                            try:
                                semaine = int(pd.to_datetime(dt).isocalendar().week)
                            except Exception:
                                semaine = None
                        else:
                            import re
                            m = re.match(r'^[sS](\d{1,2})(?:[ _/\-]?(\d{4}))?$', str(raw_semaine).strip())
                            if m:
                                try:
                                    semaine = int(m.group(1))
                                except Exception:
                                    semaine = None
                owner = clean_text(row.get('owner')) if 'owner' in df.columns else None
                client = clean_text(row.get('client')) if 'client' in df.columns else None
                dossier = clean_text(row.get('dossier')) if 'dossier' in df.columns else None
                talent = clean_text(row.get('talent')) if 'talent' in df.columns else None
                statut = clean_text(row.get('statut')) if 'statut' in df.columns else None

                # Check existence by ggid (+ semaine if available)
                if semaine is not None:
                    cursor.execute("SELECT id FROM fact_positionnement WHERE ggid = ? AND semaine = ?", ggid, semaine)
                else:
                    cursor.execute("SELECT id FROM fact_positionnement WHERE ggid = ?", ggid)
                existing = cursor.fetchone()

                if not existing:
                    columns = ['ggid']
                    values = [ggid]
                    if semaine is not None:
                        columns.append('semaine'); values.append(semaine)
                    for col in ['owner', 'client', 'dossier', 'talent', 'statut']:
                        if col in df.columns:
                            columns.append(col); values.append(locals()[col])

                    placeholders = ', '.join(['?' for _ in columns])
                    sql = f"INSERT INTO fact_positionnement ({', '.join(columns)}) VALUES ({placeholders})"
                    cursor.execute(sql, *values)
                    inserted += 1
                    logging.info(f"✅ Positionnement inséré pour Ggid {ggid}")
                else:
                    update_set = []
                    update_vals = []
                    for col in ['owner','client','dossier','talent','statut']:
                        if col in df.columns:
                            update_set.append(f"{col} = ?")
                            update_vals.append(locals()[col])

                    if semaine is None:
                        # use ggid only in where
                        update_vals.append(ggid)
                        sql = f"UPDATE fact_positionnement SET {', '.join(update_set)} WHERE ggid = ?"
                    else:
                        update_vals.append(ggid); update_vals.append(semaine)
                        sql = f"UPDATE fact_positionnement SET {', '.join(update_set)} WHERE ggid = ? AND semaine = ?"

                    if update_set:
                        cursor.execute(sql, *update_vals)
                        inserted += 1
                        logging.info(f"✅ Positionnement mis à jour pour Ggid {ggid}")
                    else:
                        ignored += 1

            except Exception as e:
                errors += 1
                logging.error(f"❌ Erreur ligne {idx}: {e}")
                conn.rollback()
                raise

        try:
            conn.commit()
        except Exception as e:
            conn.rollback()
            logging.error(f"❌ Erreur lors du commit: {e}")
            raise

    return {'inserted': inserted, 'ignored': ignored, 'errors': errors}