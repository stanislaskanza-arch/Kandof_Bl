# -*- coding: utf-8 -*-
"""
Kandof_Bl — Plateforme VAD (démonstration)
Noyau : base de données, transactions réentrantes, paramètres système, utilitaires.

Règles structurantes (cahier des charges §6) :
- montants exacts en cents USD (entiers), jamais en virgule flottante ;
- grand livre en partie double : Σ débits = Σ crédits pour chaque écriture ;
- transactions atomiques (BEGIN IMMEDIATE + SAVEPOINT imbriqués) ;
- fuseau opérationnel Africa/Lagos (UTC+1, aucune heure d'été) — provisoire, §11.
"""
import base64
import datetime
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import struct
import threading
import time
import zlib

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.environ.get("VAD_DATA_DIR") or os.path.join(RACINE, "data")
os.makedirs(DATA_DIR, exist_ok=True)
DB_PATH = os.environ.get("VAD_DB") or os.path.join(DATA_DIR, "vad.sqlite")

FUSEAU = datetime.timezone(datetime.timedelta(hours=1))  # Africa/Lagos — provisoire (§11)

_verrou = threading.RLock()
_profondeur = 0

# Caches de comptes par niveau de transaction : toute row créée pendant une
# transaction qui échoue est jetée avec elle — jamais de « compte fantôme »
# référencé après un ROLLBACK (garantie d'intégrité du grand livre, §7).
_cache_global = {}
_tx_caches = []  # pile : un dict par niveau de transaction() actif


def cache_tx_chercher(code):
    """Recherche un compte : cache validé → caches de transaction (du plus récent)."""
    c = _cache_global.get(code)
    if c:
        return c
    for tx in reversed(_tx_caches):
        c = tx.get(code)
        if c:
            return c
    return None


def cache_tx_stocke(code, row):
    """Stocke une row créée : dans le cache global si hors transaction, sinon au sommet de pile."""
    if _tx_caches:
        _tx_caches[-1][code] = row
    else:
        _cache_global[code] = row


def cache_tx_promouvoir():
    """COMMIT : les comptes créés deviennent validés."""
    for tx in _tx_caches:
        _cache_global.update(tx)
    _tx_caches.clear()


def cache_tx_jeter():
    """ROLLBACK : les comptes créés pendant la transaction n'existent plus."""
    _tx_caches.clear()

conn = sqlite3.connect(DB_PATH, check_same_thread=False)
conn.row_factory = sqlite3.Row
conn.isolation_level = None  # autocommit : transactions gérées manuellement
conn.execute("PRAGMA journal_mode=WAL")
conn.execute("PRAGMA foreign_keys=ON")
conn.execute("PRAGMA busy_timeout=8000")

# ---------------------------------------------------------------------------
# Schéma relationnel — contraintes d'unicité = clés d'idempotence métier (§7)
# ---------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS membres (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  matricule TEXT UNIQUE NOT NULL,
  nom TEXT NOT NULL,
  prenom TEXT NOT NULL,
  telephone TEXT UNIQUE NOT NULL,
  mot_de_passe TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'membre' CHECK (role IN ('membre','gestionnaire','finance','audit','admin')),
  statut TEXT NOT NULL DEFAULT 'actif' CHECK (statut IN ('actif','suspendu')),
  mois_adhesion TEXT NOT NULL,
  numero_retrait TEXT,
  mfa_secret TEXT,
  cree_le TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS affiliations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  filleul_id INTEGER NOT NULL REFERENCES membres(id),
  parrain_id INTEGER NOT NULL REFERENCES membres(id),
  debut TEXT NOT NULL,
  fin TEXT,
  source TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_aff_active ON affiliations(filleul_id) WHERE fin IS NULL;
CREATE TABLE IF NOT EXISTS invitations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT UNIQUE NOT NULL,
  parrain_id INTEGER NOT NULL REFERENCES membres(id),
  utilise_par INTEGER REFERENCES membres(id),
  utilise_le TEXT,
  cree_le TEXT NOT NULL,
  expire_le TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS parametres_ag (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  version INTEGER UNIQUE NOT NULL,
  montant_cents INTEGER NOT NULL,
  taux_aip_bp INTEGER NOT NULL,
  date_effet TEXT NOT NULL,
  decision TEXT NOT NULL,
  note TEXT,
  auteur_id INTEGER,
  cree_le TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS parametres_systeme (
  cle TEXT PRIMARY KEY,
  valeur TEXT NOT NULL,
  maj_le TEXT,
  maj_par INTEGER
);
CREATE TABLE IF NOT EXISTS consentements (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  membre_id INTEGER NOT NULL REFERENCES membres(id),
  actif INTEGER NOT NULL,
  horodatage TEXT NOT NULL,
  contexte TEXT
);
CREATE TABLE IF NOT EXISTS paiements (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  genre TEXT NOT NULL DEFAULT 'cotisation' CHECK (genre IN ('cotisation','depot')),
  prestataire TEXT NOT NULL,
  reference TEXT NOT NULL,
  membre_id INTEGER NOT NULL REFERENCES membres(id),
  periode TEXT,
  montant_cents INTEGER NOT NULL,
  telephone TEXT,
  statut TEXT NOT NULL DEFAULT 'en_cours' CHECK (statut IN ('en_cours','confirme','echoue','a_rapprocher')),
  reference_prestataire TEXT,
  payload TEXT,
  cree_le TEXT NOT NULL,
  maj_le TEXT,
  UNIQUE (prestataire, reference)
);
CREATE TABLE IF NOT EXISTS cotisations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  membre_id INTEGER NOT NULL REFERENCES membres(id),
  periode TEXT NOT NULL,
  montant_cents INTEGER NOT NULL,
  taux_aip_bp INTEGER NOT NULL,
  source TEXT NOT NULL CHECK (source IN ('mobile_money','portefeuille','prelevement')),
  paiement_id INTEGER,
  ecriture_id INTEGER NOT NULL REFERENCES ecritures(id),
  statut TEXT NOT NULL DEFAULT 'reglee' CHECK (statut IN ('reglee','annulee')),
  motif_annulation TEXT,
  cree_le TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_cot_active ON cotisations(membre_id, periode) WHERE statut='reglee';
CREATE INDEX IF NOT EXISTS idx_cot_membre ON cotisations(membre_id);
CREATE TABLE IF NOT EXISTS droits_aip (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  cotisation_id INTEGER NOT NULL UNIQUE REFERENCES cotisations(id),
  parrain_id INTEGER NOT NULL REFERENCES membres(id),
  filleul_id INTEGER NOT NULL REFERENCES membres(id),
  montant_cents INTEGER NOT NULL,
  taux_bp INTEGER NOT NULL,
  statut TEXT NOT NULL CHECK (statut IN ('attente','disponible','annule')),
  motif TEXT,
  ecriture_id INTEGER NOT NULL REFERENCES ecritures(id),
  debloque_le TEXT,
  ecriture_deblocage_id INTEGER REFERENCES ecritures(id),
  cree_le TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_droits_parrain ON droits_aip(parrain_id, statut);
CREATE TABLE IF NOT EXISTS comptes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT UNIQUE NOT NULL,
  libelle TEXT NOT NULL,
  nature TEXT NOT NULL CHECK (nature IN ('actif','passif','capitaux')),
  membre_id INTEGER
);
CREATE TABLE IF NOT EXISTS ecritures (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ref_type TEXT NOT NULL,
  ref_id INTEGER,
  memo TEXT,
  annule_id INTEGER UNIQUE REFERENCES ecritures(id),
  cree_le TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS lignes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ecriture_id INTEGER NOT NULL REFERENCES ecritures(id),
  compte_id INTEGER NOT NULL REFERENCES comptes(id),
  debit_cents INTEGER NOT NULL DEFAULT 0 CHECK (debit_cents >= 0),
  credit_cents INTEGER NOT NULL DEFAULT 0 CHECK (credit_cents >= 0)
);
CREATE INDEX IF NOT EXISTS idx_lignes_ec ON lignes(ecriture_id);
CREATE INDEX IF NOT EXISTS idx_lignes_cpt ON lignes(compte_id);
CREATE TABLE IF NOT EXISTS retraits (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  membre_id INTEGER NOT NULL REFERENCES membres(id),
  montant_cents INTEGER NOT NULL,
  frais_cents INTEGER NOT NULL DEFAULT 0,
  prestataire TEXT NOT NULL,
  destinataire TEXT NOT NULL,
  statut TEXT NOT NULL DEFAULT 'soumis' CHECK (statut IN ('soumis','confirme','echoue','a_rapprocher')),
  reference_prestataire TEXT,
  ecriture_reservation_id INTEGER NOT NULL REFERENCES ecritures(id),
  jour TEXT NOT NULL,
  cree_le TEXT NOT NULL,
  maj_le TEXT
);
CREATE INDEX IF NOT EXISTS idx_retraits_membre ON retraits(membre_id);
CREATE TABLE IF NOT EXISTS sms (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  membre_id INTEGER NOT NULL REFERENCES membres(id),
  type TEXT NOT NULL,
  cle_dedup TEXT UNIQUE NOT NULL,
  message TEXT NOT NULL,
  statut TEXT NOT NULL DEFAULT 'en_file' CHECK (statut IN ('en_file','envoye','echec_livraison')),
  valide TEXT,
  cree_le TEXT NOT NULL,
  envoye_le TEXT
);
CREATE TABLE IF NOT EXISTS anomalies (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  type TEXT NOT NULL,
  ref_type TEXT,
  ref_id INTEGER,
  description TEXT NOT NULL,
  statut TEXT NOT NULL DEFAULT 'ouverte' CHECK (statut IN ('ouverte','resolue')),
  resolution TEXT,
  note_resolution TEXT,
  resolue_par INTEGER,
  resolue_le TEXT,
  cree_le TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  acteur_id INTEGER,
  action TEXT NOT NULL,
  objet_type TEXT,
  objet_id INTEGER,
  details TEXT,
  ip TEXT,
  cree_le TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_date ON audit(cree_le);
CREATE TABLE IF NOT EXISTS jobs_prelevement (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  periode TEXT NOT NULL,
  execute_le TEXT NOT NULL,
  acteur_id INTEGER,
  resume TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rapprochements (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  prestataire TEXT NOT NULL,
  periode TEXT,
  solde_livre_cents INTEGER NOT NULL,
  releve_cents INTEGER NOT NULL,
  ecart_cents INTEGER NOT NULL,
  conforme INTEGER NOT NULL,
  cree_par INTEGER,
  cree_le TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
  token TEXT PRIMARY KEY,
  membre_id INTEGER NOT NULL REFERENCES membres(id),
  cree_le TEXT NOT NULL,
  expire_le TEXT NOT NULL
);
"""

conn.executescript(SCHEMA)


# ---------------------------------------------------------------------------
# Requêtes et transactions
# ---------------------------------------------------------------------------
def q1(sql, *params):
    cur = conn.execute(sql, params)
    r = cur.fetchone()
    cur.close()
    return r


def qa(sql, *params):
    cur = conn.execute(sql, params)
    r = cur.fetchall()
    cur.close()
    return r


def qr(sql, *params):
    """Écriture simple — à n'utiliser qu'à l'intérieur d'une transaction()."""
    cur = conn.execute(sql, params)
    return cur.lastrowid


def qr_mod(sql, *params):
    """Écriture conditionnelle retournant le nombre de lignes affectées
    (garde d'état : ne modifie que si la condition WHERE est satisfaite)."""
    cur = conn.execute(sql, params)
    n = cur.rowcount
    cur.close()
    return n


def transaction(fn):
    """Transaction réentrante : BEGIN IMMEDIATE au niveau 0, SAVEPOINT imbriqués.
    Une erreur dans une opération imbriquée annule ses écritures partielles
    sans invalider la transaction englobante (rapprochements, corrections).
    Les caches de comptes sont promus au COMMIT et jetés au ROLLBACK."""
    global _profondeur
    with _verrou:
        if _profondeur == 0:
            _tx_caches.clear()
            conn.execute("BEGIN IMMEDIATE")
            try:
                _profondeur = 1
                _tx_caches.append({})
                r = fn()
                conn.execute("COMMIT")
                cache_tx_promouvoir()
                return r
            except BaseException:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                cache_tx_jeter()
                raise
            finally:
                _profondeur = 0
        sp = "sp%d" % (_profondeur + 1)
        _profondeur += 1
        conn.execute("SAVEPOINT %s" % sp)
        _tx_caches.append({})
        try:
            r = fn()
            conn.execute("RELEASE %s" % sp)
            # Les créations du niveau restent visibles : fusion dans le niveau parent.
            enfant = _tx_caches.pop()
            _tx_caches[-1].update(enfant)
            _profondeur -= 1
            return r
        except BaseException:
            try:
                conn.execute("ROLLBACK TO %s" % sp)
                conn.execute("RELEASE %s" % sp)
            except sqlite3.Error:
                pass
            # Ce niveau est annulé : jeter son cache (et les niveaux plus récents).
            del _tx_caches[_profondeur - 1:]
            _profondeur -= 1
            raise


def param(cle, defaut=None):
    r = q1("SELECT valeur FROM parametres_systeme WHERE cle=?", cle)
    return r["valeur"] if r else defaut


def param_int(cle, defaut=0):
    try:
        return int(param(cle, defaut))
    except (TypeError, ValueError):
        return defaut


# ---------------------------------------------------------------------------
# Erreur applicative
# ---------------------------------------------------------------------------
class Erreur(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def err(status, code, message):
    return Erreur(status, code, message)


# ---------------------------------------------------------------------------
# Temps (Africa/Lagos) et périodes
# ---------------------------------------------------------------------------
def date_lagos(ts=None):
    return datetime.datetime.fromtimestamp(ts if ts is not None else time.time(), FUSEAU).strftime("%Y-%m-%d")


def parties_lagos(ts=None):
    d = date_lagos(ts)
    return {"date": d, "periode": d[:7], "jour": int(d[8:10])}


def iso(ts=None):
    dt = datetime.datetime.fromtimestamp(ts if ts is not None else time.time(), datetime.timezone.utc)
    return dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def mois_suivant(periode):
    a, m = (int(x) for x in periode.split("-"))
    return "%d-01" % (a + 1) if m == 12 else "%d-%02d" % (a, m + 1)


def mois_precedent(periode):
    a, m = (int(x) for x in periode.split("-"))
    return "%d-12" % (a - 1) if m == 1 else "%d-%02d" % (a, m - 1)


def mois_inclus(de, a):
    """Liste inclusive de périodes 'YYYY-MM' de `de` à `a` ([] si de > a)."""
    out = []
    cur = de
    while cur <= a:
        out.append(cur)
        cur = mois_suivant(cur)
        if len(out) > 1200:
            raise err(500, "PLAGE_EXCESSIVE", "Plage de mois excessive.")
    return out


RE_PERIODE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


# ---------------------------------------------------------------------------
# Montants — entiers en cents uniquement
# ---------------------------------------------------------------------------
def fmt_usd(cents):
    sgn = "-" if cents < 0 else ""
    c = abs(int(cents))
    return "%s%d.%02d USD" % (sgn, c // 100, c % 100)


def cents_depuis_texte(texte):
    s = str(texte or "").strip().replace(" ", "").replace(",", ".")
    if not re.match(r"^\d+(\.\d{1,2})?$", s):
        return None
    return int(round(float(s) * 100))


def arrondi_aip(montant_cents, taux_bp):
    """Arrondi au cent le plus proche — règle provisoire, à valider par VAD (§11)."""
    return (montant_cents * taux_bp + 5000) // 10000


# ---------------------------------------------------------------------------
# Téléphones (normalisation RDC), mots de passe, TOTP
# ---------------------------------------------------------------------------
def norm_telephone(brut):
    s = re.sub(r"[\s.\-()]", "", str(brut or ""))
    if s.startswith("00"):
        s = "+" + s[2:]
    elif s.startswith("0"):
        s = "+243" + s[1:]
    elif re.match(r"^243\d+$", s):
        s = "+" + s
    if not re.match(r"^\+\d{9,15}$", s):
        return None
    return s


def hash_mdp(mdp):
    sel = secrets.token_hex(16)
    h = hashlib.scrypt(str(mdp).encode("utf-8"), salt=sel.encode(), n=16384, r=8, p=1, dklen=32).hex()
    return "%s:%s" % (sel, h)


def mdp_valide(mdp, stocke):
    try:
        sel, h = str(stocke).split(":")
    except ValueError:
        return False
    t = hashlib.scrypt(str(mdp).encode("utf-8"), salt=sel.encode(), n=16384, r=8, p=1, dklen=32)
    return hmac.compare_digest(t.hex(), h)


B32 = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"


def b32_encode(b):
    return base64.b32encode(b).decode().rstrip("=")


def b32_decode(s):
    s = re.sub(r"[^A-Za-z2-7]", "", str(s or "")).upper()
    return base64.b32decode(s + "=" * ((8 - len(s) % 8) % 8))


def code_totp(secret_b32, ts=None):
    cle = b32_decode(secret_b32)
    cptr = struct.pack(">Q", int((ts if ts is not None else time.time()) // 30))
    h = hmac.new(cle, cptr, hashlib.sha1).digest()
    off = h[-1] & 0x0F
    n = ((h[off] & 0x7F) << 24) | (h[off + 1] << 16) | (h[off + 2] << 8) | h[off + 3]
    return "%06d" % (n % 1000000)


def totp_valide(secret_b32, code):
    if not re.match(r"^\d{6}$", str(code or "")):
        return False
    return any(code_totp(secret_b32, time.time() + d * 30) == code for d in (0, -30, 30))


def secret_mfa():
    return b32_encode(secrets.token_bytes(15))


def jeton():
    return secrets.token_hex(24)


def ref_alea(prefixe):
    return "%s-%s-%s" % (prefixe, date_lagos().replace("-", ""), secrets.token_hex(3).upper())


def code_invitation():
    return "KD" + "".join(B32[secrets.randbelow(32)] for _ in range(6))


def json_compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
