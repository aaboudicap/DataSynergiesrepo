import os
import pyodbc
import logging
import pandas as pd
from utils.excel_utils import clean_text, safe_date

SQL_CONN_STRING = os.environ.get("DatabaseConnection")


def inserer_planning_dispo(df):
    """
    Insert Planning dispo data into the database
    """
    inserted_count = 0
    ignored_count = 0
    error_count = 0

    # Require `talent` and `ggid` columns
    if 'talent' not in df.columns:
        raise ValueError("⚠️ Colonne manquante: talent")
    if 'ggid' not in df.columns:
        raise ValueError("⚠️ Colonne manquante: ggid")

    with pyodbc.connect(SQL_CONN_STRING) as conn:
        conn.autocommit = False  # 🔒 Démarre une transaction
        cursor = conn.cursor()
        
        for index, row in df.iterrows():
            try:
                # Skip completely empty rows
                if row.isnull().all():
                    logging.info(f"⏭️ Ligne {index} ignorée car vide.")
                    ignored_count += 1
                    continue
                
                # Use `talent` (required)
                talent = clean_text(row.get('talent', '')) or ''
                if not talent:
                    logging.warning(f"⏭️ Ligne {index} ignorée: talent vide")
                    ignored_count += 1
                    continue
                
                talent = row.get('talent')  # Use 'talent' if available, else fallback to display_name
                ggid = row.get('ggid')
                grade = row.get('grade')
                site = row.get('site')
                date_dispo = safe_date(row.get('date_dispo'))
                anglais = row.get('anglais')
                mobilite = row.get('mobilite')
                
                # Get days (s11 to s35)
                days_data = {}
                for i in range(11, 36):
                    day_val = row.get(f's{i}', 0)
                    # Convert to int, handle NaN and empty strings
                    if pd.isna(day_val) or day_val == '':
                        days_data[f's{i}'] = 0
                    else:
                        try:
                            days_data[f's{i}'] = int(day_val)
                        except (ValueError, TypeError):
                            days_data[f's{i}'] = 0
                
                # Check if record exists by `talent` and `date_dispo`
                if date_dispo is None:
                    cursor.execute("""
                        SELECT ggid FROM dim_planning_dispo
                        WHERE talent = ? """,
                        talent)
                else:
                    cursor.execute("""
                        SELECT ggid FROM dim_planning_dispo
                        WHERE talent = ? """,
                        talent, date_dispo)
                    existing_record = cursor.fetchone()

                if not existing_record:
                    # Build insert statement with talent
                    columns = ['ggid', 'talent', 'grade', 'site', 'date_dispo', 'anglais', 'mobilite']
                    values = [ggid, talent, grade, site, date_dispo, anglais, mobilite]

                    # Add day columns
                    for i in range(11, 36):
                        columns.append(f's{i}')
                        values.append(days_data.get(f's{i}', 0))
                    
                    placeholders = ', '.join(['?' for _ in columns])
                    sql = f"INSERT INTO dim_planning_dispo ({', '.join(columns)}) VALUES ({placeholders})"

                    cursor.execute(sql, *values)
                    inserted_count += 1
                    logging.info(f"INSERT COLS: {columns}")
                    logging.info(f"INSERT VALUES: {values}")
                    logging.info(f"✅ Planning dispo inséré pour {ggid} - {talent}")
                else:
                    # Update existing record
                    update_set = []
                    update_values = []

                    updates = {
                        'ggid': ggid,
                        'talent': talent,
                        'grade': grade,
                        'site': site,
                        'anglais': anglais,
                        'mobilite': mobilite
                    }

                    for col, val in updates.items():
                        if val is not None:
                            update_set.append(f"{col} = ?")
                            update_values.append(val)

                    # Add day columns
                    for i in range(11, 36):
                        update_set.append(f"s{i} = ?")
                        update_values.append(days_data.get(f's{i}', 0))

                    # Use talent in WHERE clause — handle NULL date_dispo specially
                    if date_dispo is None:
                        update_values.extend([talent])
                        sql = f"UPDATE dim_planning_dispo SET {', '.join(update_set)} WHERE talent = ?"
                    else:
                        update_values.extend([talent, date_dispo])
                        sql = f"UPDATE dim_planning_dispo SET {', '.join(update_set)} WHERE talent = ?"

                    cursor.execute(sql, *update_values)
                    inserted_count += 1
                    logging.info(f"✅ Planning dispo mis à jour pour {ggid} - {talent}")

            except Exception as e:
                error_count += 1
                logging.error(f"❌ Erreur ligne {index}: {str(e)}")
                conn.rollback()
                raise
        
        try:
            conn.commit()  # 💾 Commit la transaction
            logging.info(f"✅ Transaction commitée: {inserted_count} insérés, {ignored_count} ignorés, {error_count} erreurs")
        except Exception as e:
            conn.rollback()
            logging.error(f"❌ Erreur lors du commit: {str(e)}")
            raise
    
    return {
        'inserted': inserted_count,
        'ignored': ignored_count,
        'errors': error_count
    }
