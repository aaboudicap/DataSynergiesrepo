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


def _to_float(v):
    """Converte un valore a float o ritorna None"""
    try:
        if pd.isna(v):
            return None
    except Exception:
        pass
    if v is None:
        return None
    try:
        return float(v)
    except Exception:
        return None


def inserer_suivi_mission(df):
    """
    Insert Suivi Mission data into DB (table: dim_suivi_mission)
    Requires: `ggid`, `talent`, `mentor`, `last_connection_date`, `profile_last_modified_date`, `rate`, 'profile_status'
    """
    
    required_columns = ['ggid', 'talent', 'mentor', 'last_connection_date', 'profile_last_modified_date', 'rate', 'profile_status',]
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
                last_connection_date = safe_date(row.get('last_connection_date'))
                profile_last_modified_date = safe_date(row.get('profile_last_modified_date'))
                rate = _to_float(row.get('rate'))
                profile_status = _clean(row.get('profile_status'))

                # Check existence by ggid
                cursor.execute(
                    "SELECT id FROM dim_suivi_mission WHERE ggid = ?",
                    ggid
                )

                existing = cursor.fetchone()

                if not existing:
                    # INSERT new record
                    sql = """INSERT INTO dim_suivi_mission 
                            (ggid, talent, mentor, last_connection_date, profile_last_modified_date, rate, profile_status) 
                            VALUES (?, ?, ?, ?, ?, ?, ?)"""
                    cursor.execute(sql, ggid, talent, mentor, last_connection_date, profile_last_modified_date, rate, profile_status)
                    inserted += 1
                    logging.info(f"✅ Suivi Mission inséré pour GGID {ggid} et status {profile_status}")

                else:
                    # UPDATE existing record
                    id_suivi = existing[0]
                    update_set = []
                    update_vals = []

                    if talent is not None:
                        update_set.append("talent = ?")
                        update_vals.append(talent)
                    
                    if mentor is not None:
                        update_set.append("mentor = ?")
                        update_vals.append(mentor)
                    
                    if last_connection_date is not None:
                        update_set.append("last_connection_date = ?")
                        update_vals.append(last_connection_date)
                    
                    if profile_last_modified_date is not None:
                        update_set.append("profile_last_modified_date = ?")
                        update_vals.append(profile_last_modified_date)
                    
                    if rate is not None:
                        update_set.append("rate = ?")
                        update_vals.append(rate)
                    
                    
                    if profile_status is not None:         
                        update_set.append("profile_status = ?")
                        update_vals.append(profile_status)


                    if update_set:
                        update_vals.append(id_suivi)
                        sql = f"UPDATE dim_suivi_mission SET {', '.join(update_set)} WHERE id = ?"
                        cursor.execute(sql, *update_vals)
                        updated += 1
                        logging.info(f"🔄 Suivi Mission mis à jour pour GGID {ggid} et status {profile_status}")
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