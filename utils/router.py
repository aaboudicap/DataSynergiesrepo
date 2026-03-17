from io import BytesIO
import logging
import os
import pandas as pd

#assignment mission
from handlers.transform_assignment import nettoyer_assignment
from utils.insert_assignment import inserer_assignment
#suivi mission
from utils.insert_suivi_mission_whoz import inserer_suivi_mission
from handlers.transform_suivi_mission_whoz import nettoyer_suivi_mission
# formations
from handlers.transform_formation_real import nettoyer_fichier_formation_realiser
from handlers.transform_formation_tt import nettoyer_formation_tt
from handlers.transform_formations_obl import nettoyer_fichier_formation
from utils.insert_formation import inserer_data_formation
# pepsrh
from handlers.transform_prh import nettoyer_pepsrh
from utils.insert_prh import inserer_data_pepsrh
# ressource
from handlers.transform_ressource import nettoyer_ressource
from utils.insert_ressource import inserer_data_pwi_ressource
# activites
from handlers.transform_whz_activites import nettoyer_fichier_activites
from utils.insert_activites import inserer_data_disponibilites
#certifications
from handlers.transform_prh_certification import nettoyer_prh_certification
from utils.insert_certification import inserer_certifications
# positionnement 
from handlers.transform_positionnement import nettoyer_positionnement
from utils.insert_positionnement import inserer_positionnement
# demarrage
from handlers.transform_demarrage import nettoyer_demarrage
from utils.insert_demarrage import inserer_demarrage
# planning dispo (now routed via process_three_handlers)

from utils.process_three_handlers import process_three_handlers


connection_string = os.environ.get("DatabaseConnection")


def archiver_fichier(blob_client, filename, container_client):
    archive_blob_name = f"archive/{filename}"
    archive_blob_client = container_client.get_blob_client(archive_blob_name)
 
    # 1 - Télécharger contenu fichier original
    data = blob_client.download_blob().readall()
 
    # 2️ - Upload dans archive/
    archive_blob_client.upload_blob(data, overwrite=True)
    logging.info(f"✅ Archivé sous : {archive_blob_name}")
 
    # 3️ - Supprimer fichier original
    blob_client.delete_blob()
    logging.info(f"🗑️ Supprimé : {filename}")
 
    # 4️ - Retention : ne garder que les 4 derniers fichiers du même type
    # Détection du "type" du fichier (avant le premier '_')
    file_type = filename.split("_")[0]
 
    # Lister TOUS les fichiers déjà archivés
    archived_blobs = container_client.list_blobs(name_starts_with="archive/")
 
    # Filtrer ceux du même type
    same_type_files = [
        b for b in archived_blobs if os.path.basename(b.name).startswith(file_type)
    ]
 
    # Trier par date de modification (plus récent → plus vieux)
    same_type_files_sorted = sorted(
        same_type_files, key=lambda x: x.last_modified, reverse=True
    )
 
    # Garder les 4 derniers et supprimer ceux au-delà
    for old_blob in same_type_files_sorted[4:]:
        logging.info(f"♻️ Suppression ancien fichier : {old_blob.name}")
        container_client.delete_blob(old_blob.name)
 
    logging.info(f"📦 Conservation limitée à 4 fichiers pour type {file_type}")
 


def route_file(filename, blob_client, container_client):
    name = filename.lower()
    logging.info(f"🧭 Routing du fichier : {filename}")

    # ---------------------------------------------------
    # WHZ
    # ---------------------------------------------------
    if name.startswith("whz"):
        logging.info("🔧 Handler WHZ sélectionné")
        try:
            df = nettoyer_fichier_activites(blob_client)
            inserer_data_disponibilites(df)
            logging.info("✅ Nettoyage du fichier Whoz activité terminé avec succès")
            archiver_fichier(blob_client, filename, container_client)
            logging.info(f"✅ Archivage terminé avec succès pour le fichier : {filename}")
        except Exception as e:
            logging.error(f"❌ Le traitement du fichier {filename} a échoué : {e}")
        return

    # ---------------------------------------------------
    # PRH CERTIFICATIONS
    # ---------------------------------------------------
    if name.startswith("prh_cert"):
        logging.info("🎓 Handler PRH Certifications sélectionné")
        try:
            df = nettoyer_prh_certification(blob_client)
            inserer_certifications(df)
            logging.info("✅ Nettoyage du fichier PRH Certification terminé avec succès")
            archiver_fichier(blob_client, filename, container_client)
            logging.info(f"✅ Archivage terminé avec succès pour le fichier : {filename}")
        except Exception as e:
            logging.error(f"❌ Le traitement PRH Certification du fichier {filename} a échoué : {e}")
        return

    # ---------------------------------------------------
    # PRH FORMATIONS
    # ---------------------------------------------------
    
    if name.startswith("prh_formation"):
        logging.info("🔧 Handler PRH Formations sélectionné")
        try:   
            df= nettoyer_pepsrh(blob_client)
            inserer_data_pepsrh(df)
            logging.info("✅ Nettoyage du fichier PEPSRH Formation terminé avec succés")
            archiver_fichier(blob_client, filename, container_client)
            logging.info(f"✅ Archivage terminé avec succès pour le fichier : {filename}")
        except Exception as e:
            logging.error(f"❌ Le traitement du fichier {filename} a échoué : {e}")
        return    
    
    # ---------------------------------------------------
    # PWI FORMATIONS OBLIGATOIRES
    # ---------------------------------------------------

    elif name.startswith("pwi"):
        if "obligatoire" in name:
            logging.info("🔧 Handler PWI Obligatoires sélectionné")
            try:
                df= nettoyer_fichier_formation(blob_client)
                inserer_data_formation(df)
                logging.info(f"✅ Traitement terminé avec succès pour le fichier : {filename}")
                archiver_fichier(blob_client, filename, container_client)
                logging.info(f"✅ Archivage terminé avec succès pour le fichier : {filename}")
            except Exception as e:
                logging.error(f"❌ Le traitement du fichier {filename} a échoué : {e}")
            return

    # ---------------------------------------------------
    # PWI FORMATIONS REALISÉES
    # ---------------------------------------------------
        elif "realisé" in name or "réalisées" in name:
            logging.info("🔧 Handler PWI Réalisées sélectionné")
            try:
                df= nettoyer_fichier_formation_realiser(blob_client)
                inserer_data_formation(df)
                logging.info(f"✅ Traitement terminé avec succès pour le fichier : {filename}")
                archiver_fichier(blob_client, filename, container_client)
                logging.info(f"✅ Archivage terminé avec succès pour le fichier : {filename}")
            except Exception as e:
                logging.error(f"❌ Le traitement du fichier {filename} a échoué : {e}")
            return
        
    # ---------------------------------------------------
    # PWI FORMATIONS TT
    # ---------------------------------------------------

        elif "TT" in name or "tt" in name:
            logging.info("🔧 Handler PWI formation télétravail sélectionné")
            try:   
                print("fichier formation télétravail")
                df= nettoyer_formation_tt(blob_client)
                inserer_data_formation(df)

                logging.info("✅ Nettoyage du fichier formation télétravail terminé")
                archiver_fichier(blob_client, filename, container_client)
                logging.info(f"✅ Archivage terminé avec succès pour le fichier : {filename}")
            except Exception as e:
                logging.error(f"❌ Le traitement du fichier {filename} a échoué : {e}")
            return
        
    
    # ---------------------------------------------------
    # PWI RESSOURCES
    # ---------------------------------------------------
        elif "ressources" in name:
            logging.info("🔧 Handler PWI ressource selectionné")
            try:   
                print("fichier power BI Ressource")
                df= nettoyer_ressource(blob_client)
                inserer_data_pwi_ressource(df)

                logging.info("✅ Nettoyage du fichier ressource terminé")
                archiver_fichier(blob_client, filename, container_client)
                logging.info(f"✅ Archivage terminé avec succès pour le fichier : {filename}")
            except Exception as e:
                logging.error(f"❌ Le traitement du fichier {filename} a échoué : {e}")
            return
        
    # ---------------------------------------------------
    # PWI RESSOURCE ASSIGNMENT
    # ---------------------------------------------------
        elif "assignment" in name:
            logging.info("🔧 Handler PWI Assignment sélectionné")
            try:   
                print("fichier Ressource Assignment")
                df= nettoyer_assignment(blob_client)
                inserer_assignment(df)

                logging.info("✅ Nettoyage du fichier assignment terminé")
                archiver_fichier(blob_client, filename, container_client)
                logging.info(f"✅ Archivage terminé avec succès pour le fichier : {filename}")
            except Exception as e:
                logging.error(f"❌ Le traitement du fichier {filename} a échoué : {e}")
            return
        

    # ---------------------------------------------------
    # PWI SUIVI MISSION
    # ---------------------------------------------------
        elif "suivi" in name or "mission" in name:
            logging.info("🔧 Handler PWI Suivi Mission sélectionné")
            try:   
                print("fichier Ressource Assignment")
                df= nettoyer_suivi_mission(blob_client)
                inserer_suivi_mission(df)

                logging.info("✅ Nettoyage du fichier suivi mission terminé")
                archiver_fichier(blob_client, filename, container_client)
                logging.info(f"✅ Archivage terminé avec succès pour le fichier : {filename}")
            except Exception as e:
                logging.error(f"❌ Le traitement du fichier {filename} a échoué : {e}")
            return


    # # ---------------------------------------------------
    # # Positionnement
    # # ---------------------------------------------------
    # if "positionnement" in name or name.startswith("positionnement"):
    #     logging.info("🔧 Handler Positionnement sélectionné")
    #     try:
    #         df = nettoyer_positionnement(blob_client)
    #         inserer_positionnement(df)
    #         logging.info(f"✅ Traitement Positionnement terminé avec succès pour le fichier : {filename}")
    #         archiver_fichier(blob_client, filename, container_client)
    #         logging.info(f"✅ Archivage terminé avec succès pour le fichier : {filename}")
    #     except Exception as e:
    #         logging.error(f"❌ Le traitement Positionnement du fichier {filename} a échoué : {e}")
    #     return

    # # ---------------------------------------------------
    # # Démarrage
    # # ---------------------------------------------------
    # if "demarrage" in name or "démarrage" in name:
    #     logging.info("🔧 Handler Démarrage sélectionné")
    #     try:
    #         df = nettoyer_demarrage(blob_client)
    #         inserer_demarrage(df)
    #         logging.info(f"✅ Traitement Démarrage terminé avec succès pour le fichier : {filename}")
    #         archiver_fichier(blob_client, filename, container_client)
    #         logging.info(f"✅ Archivage terminé avec succès pour le fichier : {filename}")
    #     except Exception as e:
    #         logging.error(f"❌ Le traitement Démarrage du fichier {filename} a échoué : {e}")
    #     return

    # ---------------------------------------------------
    # Fichiers Waitroom ou Planning Dispo (traités via process_three_handlers)
    # ---------------------------------------------------
    if ("planning" in name and "dispo" in name) or "planning_dispo" in name or "wait room" in name:
        logging.info("🔧 Handler Planning Dispo sélectionné (process three handlers)")
        try:
            summary = process_three_handlers(blob_client, filename, container_client)
            logging.info(f"📋 Résumé traitements: {summary}")
            if summary.get("archived"):
                logging.info(f"✅ Archivage terminé avec succès pour le fichier : {filename}")
            else:
                logging.info(f"ℹ️ Le fichier {filename} n'a pas été archivé (vérifier i risultati).")
        except Exception as e:
            logging.error(f"❌ Le traitement Planning Dispo du fichier {filename} a échoué : {e}")
        return

    # ---------------------------------------------------
    # Aucun handler trouvé
    # ---------------------------------------------------
    logging.warning(f"❗ Aucun handler trouvé pour le fichier : {filename}")

