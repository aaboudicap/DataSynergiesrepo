import os
import pyodbc
import logging
import pandas as pd
from utils.excel_utils import clean_text, safe_date

SQL_CONN_STRING = os.environ.get("DatabaseConnection")


def _clean(v):
    """Helper per pulire i valori string/NA -> None"""
    try:
        if pd.isna(v):
            return None
    except Exception:
        pass
    if isinstance(v, str):
        s = v.strip()
        if s == "" or s.lower() in {"nan", "none", "n/a"}:
            return None
        return s
    return v


def inserer_assignment(df):
    """
    Insert Assignment data into DB (table: dim_assignment)
    Requires: `ggid`, `talent`, `mentor`, `talent_request_code`, `client`, 'date_debut',`date_fin`, 'grade'
    """
    
    required_columns = ['ggid', 'talent', 'mentor', 'talent_request_code', 'client', 'date_debut', 'date_fin', 'grade']
    missing_columns = [col for col in required_columns if col not in df.columns]
    if missing_columns:
        raise ValueError(f"⚠️ Colonnes manquantes : {missing_columns}")
    
    inserted = 0
    updated = 0
    ignored = 0
    errors = 0

    with pyodbc.connect(SQL_CONN_STRING) as conn:
        conn.autocommit = False
        cursor = conn.cursor()

        for idx, row in df.iterrows():
            try:
                if row.isnull().all():
                    ignored += 1
                    continue

                # Format GGID
                ggid = str(row.get('ggid')).strip().zfill(8)
                if not ggid.isdigit():
                    logging.warning(f"⏭️ Ligne {idx} ignorée: ggid invalide")
                    ignored += 1
                    continue

                # Prepare fields
                talent = _clean(row.get('talent'))
                mentor = _clean(row.get('mentor'))
                talent_request_code = _clean(row.get('talent_request_code'))
                client = _clean(row.get('client'))
                date_debut = safe_date(row.get('date_debut'))
                date_fin = safe_date(row.get('date_fin'))
                grade = _clean(row.get('grade'))
                source = _clean(row.get('source')) if 'source' in df.columns else None

                # Check existence by ggid + talent_request_code + date_fin
                if date_fin is None:
                    cursor.execute(
                        "SELECT id FROM dim_assignment WHERE ggid = ? AND talent_request_code = ? AND date_debut IS NULL AND date_fin IS NULL",
                        ggid, talent_request_code
                    )
                else:
                    cursor.execute(
                        "SELECT id FROM dim_assignment WHERE ggid = ? AND talent_request_code = ? AND date_debut = ? AND date_fin = ?",
                        ggid, talent_request_code, date_debut, date_fin
                    )

                existing = cursor.fetchone()

                if not existing:
                    # INSERT new record
                    columns = ['ggid', 'talent', 'mentor', 'talent_request_code', 'client', 'date_debut', 'date_fin', 'grade']
                    values = [ggid, talent, mentor, talent_request_code, client, date_debut, date_fin, grade]

                    if source is not None:
                        columns.append('source')
                        values.append(source)

                    placeholders = ', '.join(['?' for _ in columns])
                    sql = f"INSERT INTO dim_assignment ({', '.join(columns)}) VALUES ({placeholders})"
                    cursor.execute(sql, *values)
                    inserted += 1
                    logging.info(f"✅ Assignment inséré pour GGID {ggid}, code {talent_request_code}")

                else:
                    # UPDATE existing record
                    id_assignment = existing[0]
                    update_set = []
                    update_vals = []

                    if talent is not None:
                        update_set.append("talent = ?")
                        update_vals.append(talent)
                    
                    if mentor is not None:
                        update_set.append("mentor = ?")
                        update_vals.append(mentor)
                    
                    if client is not None:
                        update_set.append("client = ?")
                        update_vals.append(client)
                    
                    if grade is not None:
                        update_set.append("grade = ?")
                        update_vals.append(grade)
                    
                    if source is not None:
                        update_set.append("source = ?")
                        update_vals.append(source)

                    if update_set:
                        update_vals.append(id_assignment)
                        sql = f"UPDATE dim_assignment SET {', '.join(update_set)} WHERE id = ?"
                        cursor.execute(sql, *update_vals)
                        updated += 1
                        logging.info(f"🔄 Assignment mis à jour pour GGID {ggid}")
                    else:
                        ignored += 1

            except Exception as e:
                errors += 1
                logging.error(f"❌ Erreur ligne {idx}: {e}")
                conn.rollback()
                raise

        try:
            conn.commit()
            logging.info(f"✅ Insertion terminée: {inserted} inséré(s), {updated} mis à jour, {ignored} ignoré(s)")
        except Exception as e:
            conn.rollback()
            logging.error(f"❌ Erreur lors du commit: {e}")
            raise

    return {
        'inserted': inserted,
        'updated': updated,
        'ignored': ignored,
        'errors': errors,
        'status': 'success' if errors == 0 else 'failed'
    }