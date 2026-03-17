import os
import pyodbc
import logging
import pandas as pd
from utils.excel_utils import safe_date, mettre_a_jour_actifs
import unicodedata

SQL_CONN_STRING = os.environ.get("DatabaseConnection")



def normalize_name(name):
    if pd.isna(name):
        return ''
    name = str(name).strip().lower()
    name = unicodedata.normalize('NFKD', name).encode('ASCII', 'ignore').decode('utf-8')
    return ' '.join(name.split())  # supprime les espaces multiples


def inserer_data_pwi_ressource(df):
    with pyodbc.connect(SQL_CONN_STRING) as conn:
        conn.autocommit = False 
        cursor = conn.cursor()
        
        try:
            mettre_a_jour_actifs(df, cursor)

            for index, row in df.iterrows(): 
                if row.isnull().all():
                    logging.info(f"⏭️ Ligne {index} ignorée car vide.")
                    continue

                ggid = str(row['ggid']).strip().zfill(8)
                date_entree = safe_date(row['date_entree']) if 'date_entree' in row else None

                manager = row["manager"] if "manager" in row else None
                list_access = row["list_access"] if "list_access" in row else None

                ggid_manager = None
                if pd.notna(manager):
                    manager_clean = normalize_name(manager)
                    cursor.execute("SELECT ggid, prenom, nom FROM dim_collaborateur")
                    for ggid_cand, prenom, nom in cursor.fetchall():
                        full_name_clean = normalize_name(f"{prenom} {nom}")
                        if manager_clean == full_name_clean:
                            ggid_manager = ggid_cand
                            logging.info(f"🔗 Manager trouvé : '{manager}' → GGID {ggid_manager} (nom complet : '{prenom} {nom}')")
                            break
                    if not ggid_manager:
                        logging.warning(f"⚠️ Aucun ggid trouvé pour le manager '{manager}' (nettoyé : '{manager_clean}')")

                
                hrbp = row['hrbp'] if 'hrbp' in row else None
                hras = row['hras'] if 'hras' in row else None
                id_entite =None
                
                cursor.execute("SELECT * FROM dim_collaborateur WHERE ggid = ?", ggid)
                

                row_result = cursor.fetchone()

                if row_result:
                    columns = [column[0] for column in cursor.description]
                    existing_collab = dict(zip(columns, row_result))   
                else:
                    existing_collab = None
                    
                logging.debug(f"Insertion de {ggid} avec données : {row.to_dict()}")

                if not existing_collab:
                    cursor.execute("""
                                   INSERT INTO dim_collaborateur (ggid, nom, prenom, adresse_mail, date_entree,id_entite, role, grade, local_grade,
                                hras, hrbp, manager, ggid_manager, sp2_lead,list_access, highlights_skills, list_language, professional_group, actif)
                                   VALUES (?, ?, ?, ?, ?, ?,?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                                   ggid, row['nom'], row['prenom'], row['adresse_mail'],date_entree, id_entite, row['role'], row['grade'], row['local_grade'],
                                    hras, hrbp, manager, ggid_manager, row['sp2_lead'],list_access, row['highlights_skills'], row['list_language'],row['professional_group'], 1)
                    logging.info(f"✅ Collaborateur {ggid} inséré.")

                else: 
                    
                    cursor.execute("UPDATE dim_collaborateur SET actif = 1 WHERE ggid = ?", ggid)

                    update_fields = []
                    update_values = []
                    def add_if_missing(col_name, new_value, db_value):
                        if new_value != db_value:
                            update_fields.append(f"{col_name} = ?")
                            update_values.append(new_value)


                    add_if_missing("list_access", list_access, existing_collab.get('list_access'))
                    add_if_missing("ggid_manager", ggid_manager, existing_collab.get('ggid_manager'))
                    add_if_missing("grade", row['grade'], existing_collab.get('grade'))
                    add_if_missing("local_grade", row['local_grade'], existing_collab.get('local_grade'))
                    add_if_missing("role", row['role'], existing_collab.get('role'))
                    add_if_missing("list_language", row['list_language'], existing_collab.get('list_language'))
                    add_if_missing("manager", manager, existing_collab.get('manager'))
                    add_if_missing("hras", hras, existing_collab.get('hras'))
                    add_if_missing("hrbp", hrbp, existing_collab.get('hrbp'))
                    add_if_missing("sp2_lead", row['sp2_lead'], existing_collab.get('sp2_lead'))
                    add_if_missing("highlights_skills", row['highlights_skills'], existing_collab.get('highlights_skills'))
                    add_if_missing("date_entree", date_entree, existing_collab.get('date_entree'))
                    add_if_missing("adresse_mail", row['adresse_mail'], existing_collab.get('adresse_mail'))
                    add_if_missing("id_entite", id_entite, existing_collab.get('id_entite'))
                    add_if_missing("professional_group",row['professional_group'], existing_collab.get('professional_group'))

                    if update_fields:
                        update_query = f"UPDATE dim_collaborateur SET {', '.join(update_fields)} WHERE ggid = ?"
                        cursor.execute(update_query, *update_values, ggid)
                        logging.info(f"🔄 Collaborateur {ggid} mis à jour avec les nouvelles infos.")
                    else:
                        logging.info(f"⏭️ Collaborateur {ggid} déjà complet — aucune mise à jour nécessaire.")
                

            conn.commit()
            logging.info("✅ Toutes les données ont été insérées avec succès.")


        except Exception as e: 
            conn.rollback()
            
            logging.error(f"Erreur lors de l'insertion de {ggid} : {e}")

            logging.error(f"❌ Échec du traitement à la ligne {index + 2} : {e}")
            
            logging.error(f"🧵 Données de la ligne fautive : {row}")

            raise
    
