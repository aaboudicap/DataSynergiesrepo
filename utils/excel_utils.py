from decimal import Decimal, InvalidOperation
import pandas as pd
import re
import unicodedata
import datetime
import logging

def enlever_accents(s):
    return ''.join(
        c for c in unicodedata.normalize('NFD', s)
        if unicodedata.category(c) != 'Mn'
    )
    
def normaliser_colonnes(colonnes):
    return [
        re.sub(r'\s+', '_', enlever_accents(col.strip().lower()))
        for col in colonnes
    ]


def normaliser_colonnes_activité(colonnes):
    colonnes_nettoyees = []
    for col in colonnes:
        # Supprimer le préfixe entre crochets comme [Leave], [Busy], etc.
        col_sans_prefixe = re.sub(r"\[.*?\]\s*", "", col)
        # Enlever les accents
        col_sans_accents = ''.join(
            c for c in unicodedata.normalize('NFD', col_sans_prefixe)
            if unicodedata.category(c) != 'Mn'
        )
        # Nettoyer : minuscules, remplacer espaces et tirets par des underscores
        col_normalise = col_sans_accents.strip().lower().replace("-", "_").replace(" ", "_")
        colonnes_nettoyees.append(col_normalise)
    return colonnes_nettoyees

def split_nom_prenom(fullname):
    if not isinstance(fullname, str):
        return pd.Series(["", ""])

    mots = fullname.split()

    noms = [m for m in mots if m.isupper()]
    prenoms = [m for m in mots if any(c.islower() for c in m)]

    if len(prenoms) == 0:
        nom = mots[0]
        prenom = mots[1] if len(mots) > 1 else ""
    else:
        nom = " ".join(noms)
        prenom = " ".join(prenoms)

    return pd.Series([nom, prenom])


# def corriger_date(val):

#     # 1️⃣ Cas déjà propre (Timestamp, datetime) → on renvoie direct
#     if isinstance(val, (pd.Timestamp, datetime.datetime, datetime.date)):
#         return pd.to_datetime(val, errors='coerce')

#     # 2️⃣ Si string vide ou NaN → renvoyer NaT
#     if val is None or (isinstance(val, float) and pd.isna(val)):
#         return pd.NaT

#     # 3️⃣ Cas chaîne : on nettoie
#     if isinstance(val, str):
#         val = val.strip()
#         if not val:
#             return pd.NaT

#         # Essais multi-formats
#         for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
#             try:
#                 return pd.to_datetime(val, format=fmt)
#             except ValueError:
#                 pass

#     # 4️⃣ Dernier recours : tentative automatique
#     if isinstance(val, (int, float)):
#         d = pd.to_datetime(val, origin="1899-12-30", unit="d", errors='coerce')
#         if not pd.isna(d):
#             return d
        
#     return pd.to_datetime(val, errors='coerce')



def corriger_date(val):
    # 1) Already datetime-like
    if isinstance(val, (pd.Timestamp, datetime.datetime, datetime.date)):
        return pd.to_datetime(val, errors='coerce')

    # 2) Missing or NaN
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return pd.NaT

    # 3) Excel serial number (float or int)
    if isinstance(val, (int, float)):
        d = pd.to_datetime(val, origin='1899-12-30', unit='d', errors='coerce')
        if not pd.isna(d):
            return d

    # 4) String
    if isinstance(val, str):
        val = val.strip()
        if not val:
            return pd.NaT

        # Try known formats
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
            try:
                return pd.to_datetime(val, format=fmt)
            except ValueError:
                pass

        # Try general parser
        d = pd.to_datetime(val, errors='coerce')
        if not pd.isna(d):
            return d

    # 5) Final fallback
    return pd.to_datetime(val, errors='coerce')

    

def email_to_nom_prenom(email:str) -> str:
    """
    Convertit un email de type prenom.nom@outlook.com → 'Prénom Nom'
    Gère aussi les prénoms composés avec des tirets.
    """
    try:
        local_part = email.split("@")[0]
        parts = re.split(r"[._-]", local_part)
        parts = [p.capitalize() for p in parts if p]

        if len(parts) == 0:
            return ""

        # Regrouper prénom composé (si tiret) et nom
        if len(parts) >= 2:
            prenom = " ".join(parts[:-1])
            nom = parts[-1]
            return f"{prenom} {nom}"
        else:
            return parts[0]
    except Exception:
        return ""


def split_talent(fullname):
    if not isinstance(fullname, str):
        return pd.Series(["", ""])

    mots = fullname.strip().split()

      # Cas où il y a au moins un mot avec minuscule => on peut distinguer
    if any(any(c.islower() for c in mot) for mot in mots):
        noms = [m for m in mots if m.isupper()]
        prenoms = [m for m in mots if any(c.islower() for c in m)]
        nom = " ".join(noms)
        prenom = " ".join(prenoms)
    else:
          # Cas où tout est en MAJUSCULE => on suppose le dernier mot est le nom
        nom = mots[-1]
        prenom = " ".join(mots[:-1]) if len(mots) > 1 else ""

    return pd.Series([nom, prenom])
    
def clean_text(text):
    if pd.isna(text):
        return None
    return unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode("ascii").strip()


def extraire_semaine_annee_mois(val):
    # Convertit quel que soit le type : str, Timestamp, datetime, None…
    date = pd.to_datetime(val, errors='coerce')
    if pd.isna(date):
        return None, None, None
    semaine = int(date.strftime("%V"))  # semaine ISO
    annee   = int(date.strftime("%G"))  # année ISO
    mois    = int(date.month)

    return semaine, annee, mois


# def extraire_semaine_annee_mois(date_val):
#     """
#     Accepte une date sous plusieurs formats : str, datetime, float (Excel), Timestamp, etc.
#     Renvoie (semaine, année, mois) ou (None, None, None) si indéterminable.
#     """
#     if pd.isna(date_val):
#         return None, None, None
#     # Normalize to a pandas.Timestamp where possible
#     try:
#         if isinstance(date_val, (pd.Timestamp, datetime.datetime)):
#             d = pd.Timestamp(date_val)
#         elif isinstance(date_val, (float, int)):
#             # Excel float -> datetime
#             d = pd.to_datetime(date_val, origin='1899-12-30', unit='d', errors='coerce')
#             if pd.isna(d):
#                 logging.warning(f"⚠️ Impossible de convertir le float {date_val} en date")
#                 return None, None, None
#         else:
#             d = pd.to_datetime(str(date_val), errors='coerce')
#             if pd.isna(d):
#                 logging.warning(f"⚠️ Impossible de convertir la date '{date_val}' en Timestamp")
#                 return None, None, None

#         # d.isocalendar() can return different shapes depending on pandas/python version
#         iso = d.isocalendar()
#         semaine = None
#         # Prefer attribute access
#         if hasattr(iso, 'week'):
#             semaine = int(iso.week)
#         # tuple-like (year, week, weekday)
#         elif isinstance(iso, (tuple, list)) and len(iso) >= 2:
#             semaine = int(iso[1])
#         # pandas may return a Series with a 'week' key
#         elif isinstance(iso, pd.Series) and 'week' in iso:
#             semaine = int(iso['week'])
#         else:
#             # As a last resort, use the datetime.date() isocalendar
#             semaine = int(d.date().isocalendar()[1])

#         return semaine, int(d.year), int(d.month)
#     except Exception as e:
#         logging.warning(f"⚠️ Erreur lors de l'extraction de semaine/année/mois : {e}")
#         return None, None, None



def safe_date(val):
    if pd.isna(val):
        return None

    # Return pandas Timestamp for datetime/date-like inputs
    if isinstance(val, (pd.Timestamp, datetime.datetime, datetime.date)):
        return pd.to_datetime(val)

    # Try numeric (Excel serial) conversion
    if isinstance(val, (int, float)):
        try:
            d = pd.to_datetime(val, origin='1899-12-30', unit='d', errors='coerce')
            if not pd.isna(d):
                return d
        except Exception:
            pass

    # If string, try pandas parser first, then accept week strings like 'S03' or 'S03-2026'
    if isinstance(val, str):
        s = val.strip()
        # try general parser
        d = pd.to_datetime(s, errors='coerce')
        if not pd.isna(d):
            return d

        # Try week string like S03 or S03-2026 -> return the Monday of that ISO week
        import re
        m = re.match(r'^[sS](\d{1,2})(?:[ _/\-]?(\d{4}))?$', s)
        if m:
            week = int(m.group(1))
            year = int(m.group(2)) if m.group(2) else datetime.date.today().year
            try:
                date_val = datetime.date.fromisocalendar(year, week, 1)
                return pd.to_datetime(date_val)
            except Exception:
                return None

    return None


def harmoniser_etablissement(site):
    if not isinstance(site, str):
        return site

    site_normalise = site.strip().lower()

    correspondances = {
        "issy-les-moulineaux": "ISSY-LES-MOULINEAUX : 145-147 quai du président roosevelt (92130)",
        "lille": "LILLE : 7 avenue marie-louise delwaulle (59160)"
    }

    for cle, adresse in correspondances.items():
        if cle in site_normalise:
            return adresse

    return site.title()  # Pour garder les autres propres

def tronquer_chaine(texte, longueur_max):
    if isinstance(texte, str):
        return texte[:longueur_max]
    return texte
            
def mettre_a_jour_actifs(df, cursor):
    logging.info("🔄 Début de la mise a jour des statuts actifs/inactifs")
    # Récupérer les ggid de la base
    cursor.execute("SELECT ggid FROM dim_collaborateur")
    ggids_base = set(row[0] for row in cursor.fetchall())

    # Récupérer les ggid du fichier

    ggids_fichier = set(df['ggid'].astype(int))

    # Identifier les ggid à activer ou désactiver
    ggids_actifs = ggids_base.intersection(ggids_fichier)
    ggids_inactifs = ggids_base.difference(ggids_fichier)

    # Mettre à jour les actifs
    for ggid in ggids_actifs:
        cursor.execute("UPDATE dim_collaborateur SET actif = 1 WHERE ggid = ?", ggid)

    # Mettre à jour les inactifs
    for ggid in ggids_inactifs:
        cursor.execute("UPDATE dim_collaborateur SET actif = 0 WHERE ggid = ?", ggid)

    logging.info(f"🔄 {len(ggids_actifs)} collaborateurs activés, {len(ggids_inactifs)} désactivés.")


def nettoyer_texte_sql(val):
    if pd.isna(val):
        return None
    val = str(val).strip()
    return None if val.lower() in ["", "n/a", "na", "none"] else val

def _smart_title(s: str) -> str:
    """
    Met en 'Title Case' en respectant les traits d’union.
    Ex: 'jean-pierre' -> 'Jean-Pierre'; "anne marie" -> "Anne Marie"
    """
    parts = []
    for word in s.split():
        sub = [w[:1].upper() + w[1:].lower() if w else w for w in word.split("-")]
        parts.append("-".join(sub))
    return " ".join(parts)

def _is_upper_token(tok: str) -> bool:
    """
    True si le token est 'visuellement' en MAJUSCULES (apostrophes/traits d’union ignorés).
    Ex: "DUPONT" -> True, "O'CONNOR" -> True, "De" -> False, "Dupont" -> False
    """
    t = tok.replace("'", "").replace("-", "")
    return t.isupper() and any(c.isalpha() for c in t)

def split_nom_prenom_signature(fullname):
    if not isinstance(fullname, str) or not fullname.strip():
        return pd.Series(["", ""])

    # 1) Normalisation espace
    s = " ".join(fullname.strip().split())

    # 2) Format "NOM, Prénom(s)"
    if "," in s:
        left, right = [x.strip() for x in s.split(",", 1)]
        nom = left.upper()
        prenom = _smart_title(right)
        return pd.Series([nom, prenom])

    # 3) Découpage
    tokens = s.split(" ")
    upper_flags = [_is_upper_token(t) for t in tokens]

    # 4) Cas 2 tokens explicite
    if len(tokens) == 2:
        t1, t2 = tokens
        u1, u2 = upper_flags
        if u2 and not u1:          
            return pd.Series([t2.upper(), _smart_title(t1)])
        if u1 and not u2:       
            return pd.Series([t1.upper(), _smart_title(t2)])
        return pd.Series([t2.upper(), _smart_title(t1)])

    # 5) Tout en MAJUSCULES (longueur >= 3)
    if all(upper_flags) and len(tokens) >= 2:
        nom = tokens[-1].upper()
        prenom = _smart_title(" ".join(t.lower() for t in tokens[:-1]))
        return pd.Series([nom, prenom])

    # 6) Bloc MAJ à la fin -> NOM en fin
    if any(upper_flags):
        i = len(tokens) - 1
        while i >= 0 and upper_flags[i]:
            i -= 1
        if i < len(tokens) - 1:
            prenom_tokens = tokens[:i+1]
            nom_tokens = tokens[i+1:]
            return pd.Series([" ".join(nom_tokens).upper(), _smart_title(" ".join(prenom_tokens))])
        i = 0
        while i < len(tokens) and upper_flags[i]:
            i += 1
        if i > 0:
            nom_tokens = tokens[:i]
            prenom_tokens = tokens[i:]
            return pd.Series([" ".join(nom_tokens).upper(), _smart_title(" ".join(prenom_tokens))])

    # 7) Fallback: dernier mot = NOM, le reste = PRÉNOM composé
    nom = tokens[-1].upper()
    prenom = _smart_title(" ".join(tokens[:-1]))
    return pd.Series([nom, prenom])


def clean_ressource_code(x: str) -> str:
    """
    Nettoie et normalise un code ressource selon les règles suivantes :
    
    1. Si le code contient un underscore "_", on ne garde que la partie située après.
       Exemple : "ABC_00718227" → "00718227"

    2. On sépare un éventuel préfixe alphabétique du reste.
       Exemple :
           "EXTER009"  → prefix="EXTER", digits="009"
           "00718227" → prefix="",      digits="00718227"

    3. On conserve uniquement les chiffres dans la partie numérique.

    4. Si un préfixe est présent :
         → on conserve les zéros initiaux (EXTER009 → EXTER009)
         → si aucune partie numérique n'est trouvée, on force "0" (EXTER → EXTER0)

       Si aucun préfixe n'est présent :
         → on supprime tous les zéros initiaux
         → si le résultat est vide, on renvoie "0"

    Retourne :
        Le code normalisé sous forme de chaîne.
    """
    s = str(x)

    # 1) Si un "_" existe, garder uniquement ce qui suit
    if "_" in s:
        s = s.split("_", 1)[1]

    # 2) Séparation en (préfixe alphabétique) + (reste)
    m = re.match(r"^([A-Za-z]*)(.*)$", s)
    if not m:
        return s
    prefix, rest = m.groups()

    # 3) Extraction des seuls chiffres dans la partie numérique
    digits = re.sub(r"\D", "", rest)

    if prefix:
        # Cas avec préfixe → on garde les zéros initiaux intacts
        digits = digits if digits else "0"
        return prefix + digits

    else:
        # Cas sans préfixe → on retire tous les zéros initiaux
        digits = digits.lstrip("0")
        return digits if digits else "0"
    


def _sanitize_columns(cols):
    """Make column names SQL-safe: replace spaces/symbols, dedupe."""
    out = []
    seen = set()
    for c in cols:
        cc = str(c).strip().replace("[", "").replace("]", "")
        cc = re.sub(r"[^\w]+", "_", cc)
        cc = re.sub(r"_+", "_", cc).strip("_")
        if not cc:
            cc = "COL"
        base = cc
        i = 2
        while cc.lower() in seen:
            cc = f"{base}_{i}"
            i += 1
        seen.add(cc.lower())
        out.append(cc)
    return out


def _infer_sql_type(series: pd.Series):
    """Map pandas dtype to SQL Server type."""
    import pandas.api.types as ptypes
    if ptypes.is_integer_dtype(series):
        return "INT"
    if ptypes.is_float_dtype(series):
        return "DECIMAL(28,4)"
    if ptypes.is_bool_dtype(series):
        return "BIT"
    if ptypes.is_datetime64_any_dtype(series):
        return "DATETIME2"
    # Try numeric-looking strings
    sample = series.dropna().astype(str).head(20).tolist()
    if sample and all(re.fullmatch(r"-?\d+([.,]\d+)?", s.replace(" ", "")) for s in sample):
        return "DECIMAL(28,4)"
    return "NVARCHAR(255)"


def create_table_from_df_if_missing(conn, table_name: str, df: pd.DataFrame):
    """
    Create [schema].[table] if it doesn't exist, inferring columns from DataFrame.
    Does NOT alter an existing table.
    """
    if df is None or df.empty:
        return

    cols = list(df.columns)
    safe_cols = _sanitize_columns(cols)

    col_defs = []
    for raw, safe in zip(cols, safe_cols):
        sql_type = _infer_sql_type(df[raw])
        col_defs.append(f"[{safe}] {sql_type}")

    create_sql = f"""
IF NOT EXISTS (
    SELECT * FROM sys.objects 
    WHERE object_id = OBJECT_ID(N'{table_name}') AND type = 'U'
)
BEGIN
    CREATE TABLE {table_name} (
        {', '.join(col_defs)}
    );
END
"""
    cur = conn.cursor()
    cur.execute(create_sql)
    conn.commit()

# ------------------------------------------------------------
# MISSING API: insert_dataframe_generic
# ------------------------------------------------------------
def insert_dataframe_generic(conn, table_name: str, df: pd.DataFrame) -> int:
    """
    Insert all columns of DataFrame into {table_name}.
    Column names are sanitized to match create_table_from_df_if_missing().
    """
    if df is None or df.empty:
        return 0

    df = df.copy()

    # Sanitize column names consistently
    raw_cols = list(df.columns)
    safe_cols = _sanitize_columns(raw_cols)
    df.columns = safe_cols

    placeholders = ", ".join(["?"] * len(df.columns))
    cols_escaped = ", ".join([f"[{c}]" for c in df.columns])
    sql = f"INSERT INTO {table_name} ({cols_escaped}) VALUES ({placeholders})"

    cur = conn.cursor()
    cur.fast_executemany = True
    # Replace NaN with None for pyodbc
    cur.executemany(sql, df.where(pd.notna(df), None).values.tolist())
    conn.commit()
    return len(df)



def _canon(s: str) -> str:
    return re.sub(r"[_\s]+"," ", str(s)).strip().lower()

def canon(s: str) -> str:
    """normalise sans accents / espaces / casse"""
    s = str(s).replace("\xa0", " ")
    s = unicodedata.normalize("NFKD", s).encode("ascii","ignore").decode("ascii")
    s = re.sub(r"[_\s]+"," ", s).strip().lower()
    return s

def _to_decimal_2(x):
    """
    Convertit des strings comme:
      '84,17 %' -> 84.17
      '84.17%'  -> 84.17
      '+1.0 Pts' -> 1.00
      '- 9,1 Pts' -> -9.10
      '495.00' -> 495.00
    Renvoie float (2 décimales) ou None.
    """
    if x is None:
        return None
    s = str(x).strip()
    if s == "" or s.lower() in {"na", "nan", "none", "-", "—"}:
        return None
    s = s.replace("\xa0", " ")
    # enlever 'Pts' / 'pt' / 'points'
    s = re.sub(r"\bpts?\b", "", s, flags=re.I)
    s = re.sub(r"\bpoints?\b", "", s, flags=re.I)
    # enlever %
    s = s.replace("%", "")
    # remplace virgule par point
    s = s.replace(",", ".")
    # enlever espaces multiples
    s = re.sub(r"\s+", "", s)
    # gérer + ou - séparés
    s = s.replace("+", "")
    try:
        val = Decimal(s)
        return float(val.quantize(Decimal("1.00")))
    except (InvalidOperation, ValueError):
        return None
    


def to_decimal_safe(x, scale=2):
    """
    Convert value to Decimal for SQL insertion; handle None and invalid formats.
    
    Args:
        x: Value to convert (can be str, float, Decimal, None, etc.)
        scale: Number of decimal places (default 2)
    
    Returns:
        Decimal with proper scale, or None if conversion fails or value is empty/NA
    """
    if x is None:
        return None
    
    try:
        if pd.isna(x):
            return None
    except Exception:
        pass
    
    s = str(x).strip()
    if not s or s.lower() in {"na", "nan", "none", ""}:
        return None
    
    # Replace comma with dot for French decimal notation
    s = s.replace(",", ".")
    
    try:
        d = Decimal(s)
        q = Decimal("1." + "0" * scale)
        return d.quantize(q)
    except (InvalidOperation, ValueError):
        logging.warning(f"⚠️ Could not convert '{x}' to Decimal(scale={scale}), returning None")
        return None