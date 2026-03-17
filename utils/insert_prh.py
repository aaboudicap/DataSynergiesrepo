import os
import pyodbc
import logging
import pandas as pd
from utils.excel_utils import clean_text,safe_date

SQL_CONN_STRING = os.environ.get("DatabaseConnection")


def inserer_data_pepsrh(df):
    
    inserted_count = 0
    ignored_count = 0
    error_count = 0

    required_columns = ['ggid', 'nom','prenom','libelle_catalogue', 'date_debut_previsionnelle', 'date_fin_previsionnelle']
    missing_columns = [col for col in required_columns if col not in df.columns]
    if missing_columns:
        raise ValueError(f"⚠️ Colonnes manquantes dans le fichier : {missing_columns}")

    with pyodbc.connect(SQL_CONN_STRING) as conn:
        conn.autocommit = False  # Démarre une transaction
        cursor = conn.cursor()
        for index, row in df.iterrows():
            try:    
                if row.isnull().all():
                    logging.info(f"⏭️ Ligne {index} ignorée car vide.")
                    ignored_count += 1
                    continue
                ggid = str(row['ggid']).strip().zfill(8)
                rrh = row['rrh'] if 'rrh' in row else None
                sexe = row['sexe'] if 'sexe' in row else None
                role = row['role'] if 'role' in row else None
                adresse_mail = row['adresse_mail'] if 'adresse_mail' in row else None
                hras = row['hras'] if 'hras' in row else None
                entite_vals = (
                    row.get('entite_niveau_1'), row.get('entite_niveau_2'),
                    row.get('entite_niveau_3'), row.get('entite_niveau_4'),
                    row.get('pu_code', ''), row.get('etablissement', '')
                )
                cursor.execute("""
                    SELECT id_entite FROM dim_entites WHERE
                    entite_niveau_1 = ? AND entite_niveau_2 = ? AND entite_niveau_3 = ? AND entite_niveau_4 = ? AND pu_code = ? AND etablissement = ?""",
                    *entite_vals)
                entite_row = cursor.fetchone()
                if entite_row:
                    id_entite = entite_row[0]
                else:
                    cursor.execute("""
                        INSERT INTO dim_entites (entite_niveau_1, entite_niveau_2, entite_niveau_3, entite_niveau_4, pu_code, etablissement)
                        OUTPUT INSERTED.id_entite
                        VALUES (?, ?, ?, ?, ?, ?)""", *entite_vals)
                    id_entite = cursor.fetchone()[0]
                    logging.info(f"✅ Entité insérée avec ID {id_entite}")


                cursor.execute("SELECT * FROM dim_collaborateur WHERE ggid = ?", ggid)
                row_result = cursor.fetchone()

                
                if row_result:
                    columns = [column[0] for column in cursor.description]
                    existing_collab = dict(zip(columns, row_result))   
                else:
                    existing_collab = None

                if not existing_collab:
                    cursor.execute("""
                                INSERT INTO dim_collaborateur (ggid, nom, prenom, adresse_mail,id_entite, grade, sexe, role, rrh, hras, manager)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                                ggid, row.get('nom'), row.get('prenom'),
                                row.get('adresse_mail'),id_entite, row.get('grade'), row.get('sexe'), row.get('role'),
                                row.get('rrh'), row.get('hras'), row.get('Manager'))
                    logging.info(f"✅ collaborateur insérée avec ID {ggid}")

                else: 
                    update_fields = []
                    update_values = []
                    def add_if_missing(col_name, new_value, db_value):
                        if new_value and (db_value is None or db_value == ''):
                            update_fields.append(f"{col_name} = ?")
                            update_values.append(new_value)
                
                    add_if_missing("rrh", rrh, existing_collab.get('rrh'))
                    add_if_missing("sexe", sexe, existing_collab.get('sexe'))
                    add_if_missing("role", role, existing_collab.get('role'))
                    add_if_missing("adresse_mail", adresse_mail, existing_collab.get('adresse_mail'))
                    add_if_missing("hras", hras, existing_collab.get('hras'))


                    if update_fields:
                        update_query = f"UPDATE dim_collaborateur SET {', '.join(update_fields)} WHERE ggid = ?"
                        cursor.execute(update_query, *update_values, ggid)
                        logging.info(f"🔄 Collaborateur {ggid} mis à jour avec les nouvelles infos.")
                    else:
                        logging.info(f"⏭️ Collaborateur {ggid} déjà complet — aucune mise à jour nécessaire.")

                libelle = clean_text(row['libelle_catalogue'])

                cursor.execute("SELECT id_formation FROM dim_catalogue_formations WHERE libelle_catalogue = ?", libelle)
                formation_row = cursor.fetchone()
                if formation_row:
                    id_formation = formation_row[0]

                else:
                    domaine = row.get('domaine')
                    type_formation=row.get('type_formation')
                    sous_domaine = row.get('sous_domaine')
                    nom_plateforme = row.get('nom_plateforme')
                    dispositif = row.get('dispositif')
                    est_certifiante = row.get('est_certifiante')
                    
                    cursor.execute("""
                        INSERT INTO dim_catalogue_formations (libelle_catalogue, type_formation, est_certifiante, domaine, sous_domaine, nom_plateforme, dispositif)
                        OUTPUT INSERTED.id_formation
                        VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        libelle, type_formation, est_certifiante, domaine,
                        sous_domaine, nom_plateforme, dispositif)

                    id_formation = cursor.fetchone()[0]
                    logging.info(f"✅ Formation insérée avec ID {id_formation} pour libellé : {libelle}")

                    
                cursor.execute("""
                    SELECT 1 FROM fact_formations_previsionnelles
                    WHERE ggid = ? AND id_formation = ?
                """, ggid, id_formation)

                if cursor.fetchone():
                    logging.info(f"🔁 Formation prévisionnelle déjà enregistrée pour ggid {ggid}")
                    continue 

                else:  
                    try:                         
                        source = str(row.get('source') or '').strip()
                        if not source:
                            logging.warning(f"⚠️ Ligne {index + 2} ignorée : champ 'source' vide ou invalide.")
                            continue

                        semaine_debut = int(row.get('semaine_debut')) if pd.notna(row.get('semaine_debut')) else None
                        mois_debut = int(row.get('mois_debut')) if pd.notna(row.get('mois_debut')) else None
                        annee_debut = int(row.get('annee_debut')) if pd.notna(row.get('annee_debut')) else None

                        semaine_fin = int(row.get('semaine_fin')) if pd.notna(row.get('semaine_fin')) else None
                        mois_fin = int(row.get('mois_fin')) if pd.notna(row.get('mois_fin')) else None
                        annee_fin = int(row.get('annee_fin')) if pd.notna(row.get('annee_fin')) else None
                    except ValueError as e:
                          logging.warning(f"⚠️ Valeur invalide pour semaine/mois/année à la ligne {index + 2} : {e}")
                          continue
                    logging.debug(f"Ligne {index + 2} — nb_jours brut : {row.get('nb_jours')} (type: {type(row.get('nb_jours'))})")
                    cursor.execute("""
                                INSERT INTO fact_formations_previsionnelles (
                                ggid, id_formation, statut_demande, priorite, date_debut_previsionnelle, 
                                date_fin_previsionnelle, nb_jours, source, semaine_debut, mois_debut, annee_debut, semaine_fin, mois_fin, annee_fin
                                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                                
                                ggid, id_formation,
                                row.get('statut_demande'),
                                row.get('priorite'),
                                safe_date(row.get('date_debut_previsionnelle')),
                                safe_date(row.get('date_fin_previsionnelle')),
                                row.get('nb_jours'),
                                source, semaine_debut, mois_debut, annee_debut, semaine_fin, mois_fin, annee_fin)
                    
                    logging.debug(f"""
                    Ligne {index + 2} — Paramètres d'insertion :
                    ggid: {ggid} ({type(ggid)})
                    id_formation: {id_formation} ({type(id_formation)})
                    statut_demande: {row.get('statut_demande')} ({type(row.get('statut_demande'))})
                    priorite: {row.get('priorite')} ({type(row.get('priorite'))})
                    date_debut_previsionnelle: {safe_date(row.get('date_debut_previsionnelle'))}
                    date_fin_previsionnelle: {safe_date(row.get('date_fin_previsionnelle'))}
                    nb_jours: {row.get('nb_jours')} ({type(row.get('nb_jours'))})
                    source: {source}
                    semaine_debut: {semaine_debut} ({type(semaine_debut)})
                    mois_debut: {mois_debut} ({type(mois_debut)})
                    annee_debut: {annee_debut} ({type(annee_debut)})
                    semaine_fin: {semaine_fin} ({type(semaine_fin)})
                    mois_fin: {mois_fin} ({type(mois_fin)})
                    annee_fin: {annee_fin} ({type(annee_fin)})
                    """)

                    logging.info(f"✅ Ligne {index + 2} insérée pour GGID {ggid}")
                    inserted_count +=1

            except Exception as e:
                conn.rollback()
                logging.error(f"❌ Échec du traitement à la ligne {index + 2} : {e}")
                error_count += 1
                raise

        conn.commit()
        logging.info("✅ Toutes les données ont été insérées avec succès.")

            
    logging.info(f"📊 Résumé : {inserted_count} lignes insérées, {ignored_count} ignorées, {error_count} erreurs.")

