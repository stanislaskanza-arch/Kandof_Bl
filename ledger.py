# -*- coding: utf-8 -*-
"""
Grand livre en partie double (cahier des charges §6).

Compartiments :
- TRESO:{PRESTATAIRE}      → trésorerie chez un prestataire (actif)
- FONDS_VAD                → fonds nets de l'association (capitaux)
- MEM:{id}:DISPO           → disponible membre (passif)
- MEM:{id}:RESERVE         → réservé pour opération en cours (passif)
- MEM:{id}:AIP_ATTENTE     → AIP en attente, non retirable (passif)
- AIP_SANS_PARRAIN         → compte d'attente des parts AIP sans parrain (passif)
- ATTENTE_PAIEMENTS        → paiements confirmés à traiter (passif)

Les soldes sont toujours calculables depuis les écritures (§7) ; aucune
écriture n'est jamais supprimée — toute correction passe par contrepassation.
"""
from .core import q1, qr, err, fmt_usd, cache_tx_chercher, cache_tx_stocke

_FIXES = {
    "FONDS_VAD": ("Fonds nets VAD", "capitaux"),
    "AIP_SANS_PARRAIN": ("AIP sans parrain — compte d'attente (décision VAD requise)", "passif"),
    "ATTENTE_PAIEMENTS": ("Paiements à traiter — compte d'attente", "passif"),
}


def _decrire_compte(code):
    if code.startswith("MEM:"):
        _, mid, compart = code.split(":")
        m = q1("SELECT matricule, prenom, nom FROM membres WHERE id=?", int(mid))
        noms = "%s %s (%s)" % (m["prenom"], m["nom"], m["matricule"]) if m else "membre #%s" % mid
        libs = {
            "DISPO": "Portefeuille disponible",
            "RESERVE": "Réservé pour opération",
            "AIP_ATTENTE": "AIP en attente",
        }
        return "%s — %s" % (libs.get(compart, compart), noms), "passif", int(mid)
    if code.startswith("TRESO:"):
        return "Trésorerie %s" % code[6:], "actif", None
    if code in _FIXES:
        return _FIXES[code][0], _FIXES[code][1], None
    raise err(500, "COMPTE_INCONNU", "Compte inconnu : %s" % code)


def compte_par_code(code):
    c = cache_tx_chercher(code)
    if c:
        return c
    c = q1("SELECT * FROM comptes WHERE code=?", code)
    if not c:
        libelle, nature, mid = _decrire_compte(code)
        cid = qr("INSERT INTO comptes (code, libelle, nature, membre_id) VALUES (?,?,?,?)", code, libelle, nature, mid)
        c = q1("SELECT * FROM comptes WHERE id=?", cid)
        cache_tx_stocke(code, c)
    else:
        cache_tx_stocke(code, c)
    return c


def mem(mid, compart):
    return "MEM:%d:%s" % (mid, compart)


def ecrire(ref_type, lignes, ref_id=None, memo="", annule_id=None, ts=None):
    """Enregistre une écriture équilibrée. lignes = [{'compte':code,'debit':c,'credit':c}].
    Retourne l'identifiant de l'écriture. Lève une erreur si Σ débits ≠ Σ crédits."""
    total_d = 0
    total_c = 0
    resolues = []
    for l in lignes:
        d = int(l.get("debit", 0) or 0)
        c = int(l.get("credit", 0) or 0)
        if d < 0 or c < 0:
            raise err(400, "MONTANT_NEGATIF", "Montant négatif interdit dans une écriture.")
        if d == 0 and c == 0:
            continue
        cpt = compte_par_code(l["compte"])
        total_d += d
        total_c += c
        resolues.append((cpt["id"], d, c))
    if not resolues:
        raise err(400, "ECRITURE_VIDE", "Écriture sans mouvement.")
    if total_d != total_c:
        raise err(500, "ECRITURE_DESEQUILIBREE",
                  "Écriture déséquilibrée : débits %s ≠ crédits %s." % (fmt_usd(total_d), fmt_usd(total_c)))
    from .core import iso
    eid = qr("INSERT INTO ecritures (ref_type, ref_id, memo, annule_id, cree_le) VALUES (?,?,?,?,?)",
             ref_type, ref_id, memo, annule_id, iso(ts))
    for cid, d, c in resolues:
        qr("INSERT INTO lignes (ecriture_id, compte_id, debit_cents, credit_cents) VALUES (?,?,?,?)", eid, cid, d, c)
    return eid


def solde(code_ou_id):
    c = q1("SELECT * FROM comptes WHERE id=?", code_ou_id) if isinstance(code_ou_id, int) else compte_par_code(code_ou_id)
    r = q1("SELECT COALESCE(SUM(debit_cents),0) AS d, COALESCE(SUM(credit_cents),0) AS c FROM lignes WHERE compte_id=?", c["id"])
    return (r["d"] - r["c"]) if c["nature"] == "actif" else (r["c"] - r["d"])


def solde_membre(mid, compart):
    return solde(mem(mid, compart))


def equilibre_globale():
    r = q1("""SELECT COUNT(*) AS n FROM ecritures e
              WHERE (SELECT COALESCE(SUM(debit_cents),0) FROM lignes WHERE ecriture_id=e.id)
                  != (SELECT COALESCE(SUM(credit_cents),0) FROM lignes WHERE ecriture_id=e.id)""")
    return r["n"] == 0


def totaux():
    r = q1("SELECT COALESCE(SUM(debit_cents),0) AS d, COALESCE(SUM(credit_cents),0) AS c, COUNT(*) AS n FROM lignes")
    e = q1("SELECT COUNT(*) AS n FROM ecritures")
    return {"debits": r["d"], "credits": r["c"], "lignes": r["n"], "ecritures": e["n"]}


def sommes_membres():
    """Soldes par compartiment pour tous les membres : {membre_id: {'DISPO':…,'RESERVE':…,'AIP_ATTENTE':…}}."""
    out = {}
    for r in qa_brute(
        """SELECT c.membre_id AS membre_id, c.code AS code,
                  COALESCE(SUM(l.debit_cents),0) AS d, COALESCE(SUM(l.credit_cents),0) AS c
           FROM comptes c JOIN lignes l ON l.compte_id = c.id
           WHERE c.code LIKE 'MEM:%'
           GROUP BY c.id"""):
        compart = r["code"].split(":")[2]
        out.setdefault(r["membre_id"], {})[compart] = r["c"] - r["d"]  # passif
    return out


def qa_brute(sql):
    from .core import conn
    cur = conn.execute(sql)
    rows = cur.fetchall()
    cur.close()
    return rows
