import os
import pandas as pd
import pyodbc
import logging
from utils.excel_utils import clean_text, safe_date
import datetime

SQL_CONN_STRING = os.environ.get("DatabaseConnection")


def inserer_demarrage(df):
    """
    Insert Démarrage data into DB (table: fact_demarrage)
    Requires: `ggid` and `date_demarrage`
    Optional: `semaine`, `assistante`, `dossier`, `demand_owner`
    """
    inserted = 0
    ignored = 0
    errors = 0

    if 'ggid' not in df.columns or 'date_demarrage' not in df.columns:
        raise ValueError("⚠️ Colonnes manquantes: il faut `ggid` et `date_demarrage`")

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

                date_demarrage = safe_date(row.get('date_demarrage'))
                # Normalize to Python date to avoid pyodbc/SQL Server conversion issues
                if date_demarrage is pd.NaT or date_demarrage is None:
                    logging.warning(f"⏭️ Ligne {idx} ignorée: date_demarrage invalide")
                    ignored += 1
                    continue
                # If pandas Timestamp or datetime, convert to date
                if isinstance(date_demarrage, pd.Timestamp):
                    date_demarrage = date_demarrage.to_pydatetime().date()
                elif isinstance(date_demarrage, datetime.datetime):
                    date_demarrage = date_demarrage.date()

                raw_semaine = row.get('semaine') if 'semaine' in df.columns else None
                # Normalize semaine to an integer week number.
                semaine = None
                if raw_semaine is not None and raw_semaine != '':
                    # If it's already numeric, use it
                    if isinstance(raw_semaine, (int, float)):
                        try:
                            semaine = int(raw_semaine)
                        except Exception:
                            semaine = None
                    else:
                        # Try parsing as a date -> convert to ISO week number
                        dt = safe_date(raw_semaine)
                        if dt is not None:
                            try:
                                semaine = int(pd.to_datetime(dt).isocalendar().week)
                            except Exception:
                                semaine = None
                        else:
                            # Try week string like S03 or S03-2026
                            import re
                            m = re.match(r'^[sS](\d{1,2})(?:[ _/\-]?(\d{4}))?$', str(raw_semaine).strip())
                            if m:
                                try:
                                    semaine = int(m.group(1))
                                except Exception:
                                    semaine = None
                assistante = clean_text(row.get('assistante')) if 'assistante' in df.columns else None
                dossier = clean_text(row.get('dossier')) if 'dossier' in df.columns else None
                demand_owner = clean_text(row.get('demand_owner')) if 'demand_owner' in df.columns else None

                # Check if exists
                cursor.execute("SELECT id FROM fact_demarrage WHERE ggid = ? AND date_demarrage = ?", ggid, date_demarrage)
                existing = cursor.fetchone()

                if not existing:
                    columns = ['ggid', 'date_demarrage']
                    values = [ggid, date_demarrage]
                    for col, val in [('semaine', semaine), ('assistante', assistante), ('dossier', dossier), ('demand_owner', demand_owner)]:
                        if val is not None:
                            columns.append(col); values.append(val)

                    placeholders = ', '.join(['?' for _ in columns])
                    sql = f"INSERT INTO fact_demarrage ({', '.join(columns)}) VALUES ({placeholders})"
                    cursor.execute(sql, *values)
                    inserted += 1
                    logging.info(f"✅ Démarrage inséré pour Ggid {ggid}")
                else:
                    update_set = []
                    update_vals = []
                    for col, val in [('semaine', semaine), ('assistante', assistante), ('dossier', dossier), ('demand_owner', demand_owner)]:
                        if val is not None:
                            update_set.append(f"{col} = ?")
                            update_vals.append(val)

                    update_vals.extend([ggid, date_demarrage])
                    if update_set:
                        sql = f"UPDATE fact_demarrage SET {', '.join(update_set)} WHERE ggid = ? AND date_demarrage = ?"
                        cursor.execute(sql, *update_vals)
                        inserted += 1
                        logging.info(f"✅ Démarrage mis à jour pour Ggid {ggid}")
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
