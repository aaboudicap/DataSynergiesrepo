# import logging
# import pandas as pd
# import unicodedata
# import re

# from pandas import errors
# from utils.excel_utils import normaliser_colonnes, split_talent
# from io import BytesIO


# def _canon(s: str) -> str:
#     """Normalise le nom de la feuille : mise en minuscules, suppression des accents et réduction des espaces."""
#     s = str(s).strip()
#     s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
#     s = re.sub(r"\s+", " ", s).strip().lower()
#     return s


# def _clean_sheet(xls: pd.ExcelFile, sheet_name: str) -> pd.DataFrame:
#     """
#     Lit une feuille unique et applique le même nettoyage que dans
#     ``transform_planning_dispo``.

#     Le DataFrame retourné aura des colonnes normalisées et la colonne
#     ``prenom_nom`` sera séparée en ``nom`` / ``prenom``.
#     Les colonnes de semaines sont laissées telles quelles (elles seront normalisées plus tard).
#     """
#     logging.info(f"📄 traitement feuille individuelle : {sheet_name}")

#     # Lecture sans en-tête pour identifier la ligne d’en-tête
#     df_raw = pd.read_excel(xls, sheet_name=sheet_name, header=None, engine="openpyxl")
#     if df_raw is None or df_raw.shape[0] == 0:
#         raise ValueError(f"Feuille '{sheet_name}' vide ou illisible.")

#     # Recherche de la ligne contenant "Prenom Nom"
#     matches = df_raw[df_raw.eq("Prenom Nom").any(axis=1)]
#     if matches.empty:
#         raise ValueError(f"Pas de colonne 'Prenom Nom' dans la feuille '{sheet_name}'.")

#     header_row = matches.index[0]
#     logging.info(f"🔎 Ligne d’entête détectée ({sheet_name}) : {header_row}")

#     # Relecture avec la bonne ligne d’en-tête
#     df = pd.read_excel(xls, sheet_name=sheet_name, header=header_row, engine="openpyxl")
#     df = df.dropna(axis=0, how="all").dropna(axis=1, how="all")
#     df.columns = normaliser_colonnes(df.columns)

#     # Renommage de colonnes anonymes courantes
#     column_renames = {
#         "unnamed_2": "interview",
#         "unnamed:_2": "interview",
#         "unnamed_3": "grade",
#         "unnamed:_3": "grade",
#         "unnamed_4": "site",
#         "unnamed:_4": "site",
#         "unnamed_34": "date_dispo",
#         "unnamed:_34": "date_dispo",
#         "unnamed_38": "anglais",
#         "unnamed:_38": "anglais",
#         "unnamed_39": "mobilite",
#         "unnamed:_39": "mobilite",
#     }
#     df.rename(columns=column_renames, inplace=True)

#     # Suppression de colonnes parasites connues
#     cols_to_drop = [
#         "unnamed_0", "unnamed:_0", "unnamed_35", "unnamed:_35",
#         "unnamed_36", "unnamed:_36", "unnamed_37", "unnamed:_37",
#         "unnamed_40", "unnamed:_40"
#     ]
#     df.drop(columns=[c for c in cols_to_drop if c in df.columns], inplace=True, errors="ignore")

#     # Séparation de prenom_nom en nom / prenom
#     if "prenom_nom" in df.columns:
#         idx = df.columns.get_loc("prenom_nom")
#         new_cols = df["prenom_nom"].apply(split_talent)
#         new_cols.columns = ["nom", "prenom"]
#         df.drop(columns=["prenom_nom"], inplace=True)
#         df.insert(idx, "nom", new_cols["nom"])
#         df.insert(idx + 1, "prenom", new_cols["prenom"])

#     # Conversion des dates de disponibilité et d’interview
#     if "date_dispo" in df.columns and "interview" in df.columns:
#         df["date_dispo"] = pd.to_datetime(df["date_dispo"], format="%d/%m/%Y", errors="coerce")
#         df["interview"] = pd.to_datetime(df["interview"], format="%d/%m/%Y", errors="coerce")
#     return df


# def merge_planning_dispo(blob_client):
#     """
#     Nettoie et fusionne plusieurs feuilles "S" contenues dans un même fichier Excel.

#     Le blob doit contenir un classeur Excel avec des feuilles S01..S08
#     (ou noms similaires). Chaque feuille est nettoyée individuellement puis
#     toutes les lignes sont concaténées. Après concaténation, les données sont
#     regroupées par ``nom``, ``prenom`` et ``date_dispo`` :

#     - les colonnes texte conservent la dernière valeur non nulle selon l’ordre des feuilles
#     - les colonnes de semaines sont fusionnées par OR logique
#     - le DataFrame final peut être utilisé par ``insert_planning_dispo``.
#     """
#     logging.info("Fonction de merge appelée pour les plusieurs workbooks Planning dispo")

#     # Téléchargement du blob
#     blob_data = blob_client.download_blob().readall()
#     if len(blob_data) == 0:
#         raise ValueError("Le fichier téléchargé est vide.")

#     stream = BytesIO(blob_data)
#     all_dfs = []

#     with pd.ExcelFile(stream, engine="openpyxl") as xls:
#         names = sorted(xls.sheet_names, key=lambda s: s.lower())
#         order = 0
#         for sheet in names:
#             # On accepte soit les feuilles contenant planning/dispo, soit celles nommées S01..Sxx
#             if ("planning" in _canon(sheet) and "dispo" in _canon(sheet)) or re.match(r"^s\d+", _canon(sheet)):
#                 try:
#                     df = _clean_sheet(xls, sheet)
#                     df["_sheet_order"] = order
#                     all_dfs.append(df)
#                     order += 1
#                 except Exception as exc:
#                     logging.warning(f"Impossible de traiter la feuille {sheet}: {exc}")

#     if not all_dfs:
#         raise ValueError("Aucune feuille valide n'a pu être lue.")

#     df_all = pd.concat(all_dfs, ignore_index=True)

#     # Normalisation des colonnes de semaines (IP+ ou toute valeur non vide → 1)
#     week_cols = [c for c in df_all.columns if re.fullmatch(r"s\d+", c)]
#     for c in week_cols:
#         df_all[c] = df_all[c].apply(lambda v: 1 if pd.notna(v) and str(v).strip() != "" else 0)

#     # Agrégation par nom/prenom/date_dispo
#     def _combine(group: pd.DataFrame) -> pd.Series:
#         out = {}
#         # On garde la première valeur (identique dans un même groupe)
#         out["nom"] = group["nom"].iloc[0]
#         out["prenom"] = group["prenom"].iloc[0]
#         out["date_dispo"] = group["date_dispo"].iloc[0]

#         # Colonnes texte → dernière valeur non nulle selon l’ordre des feuilles
#         for col in ["interview", "grade", "site", "anglais", "mobilite"]:
#             vals = group[col].dropna()
#             out[col] = vals.iloc[-1] if not vals.empty else None

#         # Colonnes Sxx → OR logique
#         for col in week_cols:
#             out[col] = group[col].max()

#         return pd.Series(out)

#     df_agg = df_all.sort_values(["nom", "prenom", "date_dispo", "_sheet_order"])\
#                    .groupby(["nom", "prenom", "date_dispo"], as_index=False)\
#                    .apply(_combine)

#     # Valeurs par défaut pour anglais/mobilite
#     for col in ["anglais", "mobilite"]:
#         if col in df_agg.columns:
#             df_agg[col] = df_agg[col].fillna("non")

#     # Suppression de la colonne helper
#     df_agg.drop(columns=["_sheet_order"], inplace=True, errors="ignore")

#     return df_agg