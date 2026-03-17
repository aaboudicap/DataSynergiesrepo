import os
import pyodbc
import logging
import pandas as pd
from utils.excel_utils import clean_text

SQL_CONN_STRING = os.environ.get("DatabaseConnection")

def safe_date(val):
    return None if pd.isna(val) else val

def inserer_data_formation(df):
    required_columns = ['ggid', 'nom', 'prenom', 'adresse_mail', 'grade']
    missing_columns = [col for col in required_columns if col not in df.columns]
    if missing_columns:
        raise ValueError(f"⚠️ Colonnes manquantes dans le fichier : {missing_columns}")

    with pyodbc.connect(SQL_CONN_STRING) as conn:
        conn.autocommit = False 
        cursor = conn.cursor()

        try:
            for index, row in df.iterrows():   
                if row.isnull().all():
                    logging.info(f"⏭️ Ligne {index} ignorée car vide.")
                    continue

                ggid = str(row['ggid']).strip().zfill(8)
                # helper to sanitize string/NA values -> None
                def _clean(v):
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

                sexe = _clean(row.get('sexe'))
                list_access = _clean(row.get('list_access'))
                sp2_lead = _clean(row.get('sp2_lead'))
                staffing_manager = _clean(row.get('staffing_manager'))
                rrh = _clean(row.get('rrh'))
                reviewer = _clean(row.get('reviewer'))
                manager = _clean(row.get('manager'))
                hrbp = _clean(row.get('hrbp'))
                hras = _clean(row.get('hras'))
                date_formation = safe_date(row.get('date_formation'))
                date_debut = safe_date(row.get('date_debut'))
                date_entree = safe_date(row.get('date_entree'))
                logging.info(f"🔍 Tentative d'insertion à la ligne {index} : {row.to_dict()}")



                entite_vals = (
                    row['entite_niveau_1'], row['entite_niveau_2'],
                    row['entite_niveau_3'], row['entite_niveau_4'],
                    row.get('pu_code', ''), row.get('etablissement', '')
                )
                cursor.execute("""SELECT id_entite FROM dim_entites WHERE
                    entite_niveau_1 = ? AND entite_niveau_2 = ? AND entite_niveau_3 = ? AND entite_niveau_4 = ? AND pu_code = ? AND etablissement = ?""",
                    *entite_vals)
                entite_row = cursor.fetchone()

                if entite_row:
                    id_entite = entite_row[0]
                else:
                    cursor.execute("""INSERT INTO dim_entites (
                        entite_niveau_1, entite_niveau_2, entite_niveau_3, entite_niveau_4, pu_code, etablissement)
                        OUTPUT INSERTED.id_entite
                        VALUES (?, ?, ?, ?, ?, ?)""", *entite_vals)
                    id_entite = cursor.fetchone()[0]
                    logging.info(f"✅ Entité insérée avec ID {id_entite}")


                cursor.execute("SELECT ggid FROM dim_collaborateur WHERE ggid = ?", ggid)
                row_result = cursor.fetchone()

                if row_result:
                    columns = [column[0] for column in cursor.description]
                    existing_collab = dict(zip(columns, row_result))   
                else:
                    existing_collab = None


                if not existing_collab:
                    # Ensure values used for insert are sanitized
                    nom_val = _clean(row.get('nom'))
                    prenom_val = _clean(row.get('prenom'))
                    mail_val = _clean(row.get('adresse_mail'))
                    grade_val = _clean(row.get('grade'))
                    role_val = _clean(row.get('role'))

                    # id_entite should be None or int
                    try:
                        id_entite = int(id_entite) if id_entite is not None else None
                    except Exception:
                        id_entite = None

                    cursor.execute("""
                        INSERT INTO dim_collaborateur (ggid, nom, prenom, adresse_mail, date_entree, sexe, grade, role, reviewer, manager, list_access, id_entite, hras, hrbp, sp2_lead, staffing_manager, rrh )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        ggid, nom_val, prenom_val, mail_val, date_entree,
                        sexe, grade_val, role_val, reviewer, manager, list_access, id_entite, hras, hrbp ,sp2_lead, staffing_manager, rrh)
                    logging.info(f"✅ Collaborateur {ggid} inséré.")
                else: 
                    update_fields = []
                    update_values = []
                            

                    champs_verifier = ['sexe', 'grade', 'role', 'date_entree', 'reviewer', 'manager', 'hras', 'hrbp', 'sp2_lead', 'staffing_manager', 'rrh', 'list_access', 'id_entite','professional_group']

                    
                    def clean(val):
                        return val.strip() if isinstance(val, str) else val
                    
                    
                    # Dictionnaire des nouvelles valeurs nettoyées
                    valeurs_nouvelles = {champ: clean(row.get(champ)) for champ in champs_verifier}

                    # Ajout des champs à mettre à jour si différents
                    for champ in champs_verifier:
                        nouvelle_valeur = valeurs_nouvelles[champ]
                        ancienne_valeur = existing_collab.get(champ)
                        if nouvelle_valeur and nouvelle_valeur != ancienne_valeur:
                            update_fields.append(f"{champ} = ?")
                            update_values.append(nouvelle_valeur)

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

                # ACLH should be numeric (float) or None
                aclh_raw = row.get('duree_H')
                try:
                    aclh = None if pd.isna(aclh_raw) else float(aclh_raw)
                except Exception:
                    try:
                        aclh = float(str(aclh_raw).strip())
                    except Exception:
                        aclh = None

                # sanitize text fields
                completion_statut = _clean(row.get('completion_statut'))
                source = _clean(row.get('source'))
                if id_formation is None:
                    logging.error(f"❌ id_formation est NULL pour GGID {ggid} et libelle '{libelle}' — insertion annulée.")
                    continue 

                # Ensure semaine/mois/annee are integers or None
                def _to_int(v):
                    try:
                        if pd.isna(v):
                            return None
                    except Exception:
                        pass
                    if v is None:
                        return None
                    s = str(v).strip()
                    if s == "":
                        return None
                    try:
                        # handle floats like '2025.0'
                        if '.' in s:
                            return int(float(s))
                        return int(s)
                    except Exception:
                        try:
                            return int(float(s))
                        except Exception:
                            return None

                semaine = _to_int(row.get('semaine_formation'))
                mois = _to_int(row.get('mois_formation'))
                annee = _to_int(row.get('annee_formation'))

                
                if date_formation is None:
                    cursor.execute("""
                        SELECT ACLH FROM fact_formations
                        WHERE ggid = ? AND id_formation = ? AND date_formation IS NULL
                    """, ggid, id_formation)

                else:
                    cursor.execute("""  
                                SELECT ACLH FROM fact_formations
                                WHERE ggid = ? AND id_formation = ? AND date_formation = ?
                    """, ggid, id_formation, date_formation)

                formation_exist = cursor.fetchone()

                if not formation_exist:

                    cursor.execute("""
                                    insert into fact_formations(ggid, id_formation, date_formation, date_debut, ACLH, completion_statut, source, semaine_formation, mois_formation, annee_formation)
                                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                                    ggid, id_formation, date_formation, date_debut,
                                    aclh, completion_statut, source, semaine, mois, annee)

                    logging.info(f"✅ Formation suivie insérée pour GGID {ggid}, formation {id_formation}") 
                else:
                    aclh_base = formation_exist[0]
                    update_field_fact = []
                    update_values_fact= []

                    if aclh is not None and aclh != aclh_base:
                        update_field_fact.append("ACLH = ?")
                        update_values_fact.append(aclh)

                    
                    update_field_fact += ["source = ?", "semaine_formation = ?", "mois_formation = ?", "annee_formation = ?"]
                    update_values_fact += [source, semaine, mois, annee]

                    if update_field_fact:
                        update_query = f"""
                            UPDATE fact_formations
                            SET {', '.join(update_field_fact)}
                            WHERE ggid = ? AND id_formation = ? AND date_formation = ? AND semaine_formation = ? AND mois_formation = ? AND annee_formation = ?
                        """
                        update_values_fact += [ggid, id_formation, date_formation, semaine, mois, annee]
                        cursor.execute(update_query, *update_values_fact)
                        logging.info(f"🔁 Formation mise à jour pour GGID {ggid}, formation {id_formation}")
                    else:
                        logging.info(f"⏭️ Aucune mise à jour nécessaire pour GGID {ggid}, formation {id_formation}")

            conn.commit()
            logging.info("✅ Toutes les données ont été insérées avec succès.")

        except Exception as e:
            conn.rollback()
            logging.error(f"❌ Échec du traitement à la ligne {index + 2} : {e}")
            
            logging.error(f"🧵 Données de la ligne fautive : {row}")

            raise
