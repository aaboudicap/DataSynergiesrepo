import os
import pyodbc
import logging
import pandas as pd
from utils.excel_utils import clean_text, safe_date

SQL_CONN_STRING = os.environ.get("DatabaseConnection")


def _clean(v):
    """Nettoie string / NA → None"""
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
    """Convertit en float ou None"""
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


def inserer_suivi_waitroom(df):
    """
    Insert/update table: dim_suivi_waitroom
    Colonnes nécessaires :
        ggid, talent, client, date_debut_mission, date_fin_mission,
        tjm, cm%, code_projet
    """

    required_cols = [
        "ggid", "talent", "client", "date_debut_mission", "date_fin_mission",
        "tjm", "cm%", "code_projet"
    ]

    missing = [c for c in required_cols if c not in df.columns]
    if missing:
        raise ValueError(f"⚠️ Colonnes manquantes dans df : {missing}")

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

                # Formatage GGID
                ggid = str(row.get("ggid")).strip()
                if not ggid.isdigit():
                    logging.warning(f"⏭️ Ligne {idx} ignorée (ggid invalide)")
                    ignored += 1
                    continue

                ggid = ggid.zfill(8)

                # Extraction champs
                talent = _clean(row.get("talent"))
                client = _clean(row.get("client"))
                date_debut = safe_date(row.get("date_debut_mission"))
                date_fin = safe_date(row.get("date_fin_mission"))
                tjm = _to_float(row.get("tjm"))
                cm = _to_float(row.get("cm%"))

                if cm is not None:
                
                    if cm > 1:
                        cm = cm / 100.0

                code_projet = _clean(row.get("code_projet"))

                # Check if record exists by ggid + date_debut_mission
                cursor.execute("SELECT id FROM dim_suivi_waitroom WHERE ggid = ? and date_debut_mission = ?", ggid, date_debut)
                existing = cursor.fetchone()

                if not existing:
                    # INSERT
                    sql = """
                        INSERT INTO dim_suivi_waitroom
                        (ggid, talent, client, date_debut_mission, date_fin_mission, tjm, cm_pct, code_projet)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """
                    cursor.execute(sql, ggid, talent, client, date_debut, date_fin, tjm, cm, code_projet)
                    inserted += 1
                    logging.info(f"✅ Suivi Waitroom inséré pour GGID {ggid}")

                else:
                    # UPDATE
                    id_row = existing[0]
                    update_set = []
                    update_vals = []

                    if talent is not None:
                        update_set.append("talent = ?")
                        update_vals.append(talent)

                    if client is not None:
                        update_set.append("client = ?")
                        update_vals.append(client)

                    if date_debut is not None:
                        update_set.append("date_debut_mission = ?")
                        update_vals.append(date_debut)

                    if date_fin is not None:
                        update_set.append("date_fin_mission = ?")
                        update_vals.append(date_fin)

                    if tjm is not None:
                        update_set.append("tjm = ?")
                        update_vals.append(tjm)

                    if cm is not None:
                        update_set.append("cm_pct = ?")
                        update_vals.append(cm)

                    if code_projet is not None:
                        update_set.append("code_projet = ?")
                        update_vals.append(code_projet)

                    if update_set:
                        update_vals.append(id_row)
                        sql = f"UPDATE dim_suivi_waitroom SET {', '.join(update_set)} WHERE id = ?"
                        cursor.execute(sql, *update_vals)
                        updated += 1
                        logging.info(f"🔄 Suivi Waitroom mis à jour pour GGID {ggid}")
                    else:
                        ignored += 1

            except Exception as e:
                errors += 1
                logging.error(f"❌ Erreur ligne {idx}: {e}")
                conn.rollback()
                raise

        try:
            conn.commit()
            logging.info(
                f"📌 Démarrage terminé : {inserted} insérés, {updated} MAJ, {ignored} ignorés"
            )
        except Exception as e:
            conn.rollback()
            logging.error(f"❌ Erreur commit : {e}")
            raise

    return {
        "inserted": inserted,
        "updated": updated,
        "ignored": ignored,
        "errors": errors,
        "status": "success" if errors == 0 else "failed"
    }