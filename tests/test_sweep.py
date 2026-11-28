# -*- coding: utf-8 -*-
"""
Sweep API : appelle chaque route avec des corps plausibles et vérifie
que les réponses sont sérialisables (pas de Row brut) et au statut attendu.
Exécution : python3 -m tests.test_sweep   (base temporaire isolée)
"""
import json
import os
import sys
import tempfile

if "VAD_DB" not in os.environ:
    _tmp = os.path.join(tempfile.gettempdir(), "vad-sweep.sqlite")
    for f in (_tmp, _tmp + "-wal", _tmp + "-shm"):
        if os.path.exists(f):
            os.remove(f)
    os.environ["VAD_DB"] = _tmp

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app.seed as seed  # noqa: E402
seed.semer()

import app.api  # noqa: F401,E402
import app.api_admin  # noqa: F401,E402
from app.core import qr, iso, transaction, jeton  # noqa: E402
from app.logic import admin_creer_membre, creer_paiement_depot, traiter_confirmation_paiement  # noqa: E402
from app.router import dispatcher  # noqa: E402


def scrub(o, chemin=""):
    if isinstance(o, dict):
        for k, v in o.items():
            scrub(v, chemin + "/" + str(k))
    elif isinstance(o, list):
        for i, v in enumerate(o):
            scrub(v, chemin + "[%d]" % i)
    elif hasattr(o, "keys") and not isinstance(o, (str, int, float, bool, type(None))):
        raise AssertionError("Row brut à %s : %r" % (chemin, dict(o)))


def session(mid):
    t = jeton()
    transaction(lambda: qr("INSERT INTO sessions (token, membre_id, cree_le, expire_le) VALUES (?,?,?,?)",
                           t, mid, iso(), "2099-01-01T00:00:00Z"))
    return t


# Membre supplémentaire : adhésion 2026-11 (non réglée) + dépôt 50 USD
extra = admin_creer_membre("Sweep", "Extra", "+243820029999", "motdepasse1", 101, "membre", 1)
pa = creer_paiement_depot(extra["id"], 5000, "airtel", extra["telephone"])
traiter_confirmation_paiement(pa["id"], reference_prestataire="SWEEP-DEP")

TOKENS = {
    "membre": session(111),          # à jour, dépôt portefeuille
    "membre2": session(100),         # fondatrice, à jour, 200 USD
    "membre3": session(extra["id"]), # mois courant non réglé, 50 USD disponibles
    "membre4": session(141),         # en retard (10, 11), aucun disponible
    "admin": session(1), "gestion": session(2), "finance": session(3), "audit": session(4),
}

# (méthode, chemin, qs, corps, jeton, statut_attendu)
CAS = [
    ("GET", "/api/health", {}, None, None),
    ("GET", "/api/auth/assistance-mfa", {}, None, None),
    ("GET", "/api/me", {}, None, "membre"),
    ("GET", "/api/me/aip", {}, None, "membre"),
    ("GET", "/api/me/paiements", {}, None, "membre"),
    ("GET", "/api/me/retraits", {}, None, "membre"),
    ("GET", "/api/me/notifications", {}, None, "membre"),
    ("GET", "/api/me/invitations", {}, None, "membre"),
    ("GET", "/api/auth/session", {}, None, "membre"),
    ("POST", "/api/me/invitations", {}, {}, "membre"),
    ("GET", "/api/me/recu/cotisation/1", {}, None, "membre2", 200),   # propriétaire (VAD-0100)
    ("GET", "/api/me/recu/cotisation/1", {}, None, "membre", 403),    # reçu d'autrui
    ("POST", "/api/me/prelevement", {}, {"actif": False}, "membre"),
    ("POST", "/api/me/numero-retrait", {}, {"numero": "+243820020188"}, "membre"),
    ("POST", "/api/me/mot-de-passe", {}, {"ancien": "demo1234", "nouveau": "demo1234"}, "membre"),
    ("POST", "/api/me/cotisations", {}, {"periode": "2026-11", "source": "mobile_money", "prestataire": "orange"}, "membre4", 200),
    ("POST", "/api/me/cotisations", {}, {"periode": "2026-11", "source": "portefeuille"}, "membre3", 200),
    ("POST", "/api/me/cotisations", {}, {"periode": "2026-11", "source": "portefeuille"}, "membre3", 409),  # déjà payé
    ("POST", "/api/me/cotisations", {}, {"periode": "2026-11", "source": "portefeuille"}, "membre2", 409),  # déjà payé
    ("POST", "/api/me/cotisations", {}, {"periode": "2026-11", "source": "portefeuille"}, "membre4", 402),  # solde nul
    ("POST", "/api/me/depots", {}, {"montant_cents": 1500, "prestataire": "airtel"}, "membre"),
    ("POST", "/api/me/retraits", {}, {"montant_cents": 800, "prestataire": "airtel"}, "membre2", 200),
    ("POST", "/api/me/retraits", {}, {"montant_cents": 999999, "prestataire": "airtel"}, "membre2", 400),  # plafond
    ("POST", "/api/me/retraits", {}, {"montant_cents": 800, "prestataire": "airtel"}, "membre4", 402),     # aucun disponible
    ("GET", "/api/admin/overview", {}, None, "admin"),
    ("GET", "/api/admin/membres", {}, None, "gestion"),
    ("GET", "/api/admin/membres", {"q": "tshimanga"}, None, "gestion"),
    ("GET", "/api/admin/membres/107", {}, None, "gestion"),
    ("POST", "/api/admin/membres", {}, {"nom": "Test", "prenom": "Nouveau", "telephone": "+243829998888",
                                        "mot_de_passe": "motdepasse1", "parrain_id": 101, "role": "membre"}, "gestion"),
    ("POST", "/api/admin/membres/141/parrain", {}, {"parrain_id": 120}, "gestion"),
    ("POST", "/api/admin/membres/141/parrain", {}, {"parrain_id": 115}, "gestion"),
    ("GET", "/api/admin/parametres-ag", {}, None, "audit"),
    ("POST", "/api/admin/parametres-ag", {}, {"montant_cents": 1500, "taux_aip_bp": 1000,
                                              "date_effet": "2027-01-01", "decision": "AG test"}, "finance"),
    ("GET", "/api/admin/parametres-systeme", {}, None, "gestion"),
    ("POST", "/api/admin/parametres-systeme", {}, {"cle": "regle_a_jour", "valeur": "mois_precedent"}, "admin"),
    ("GET", "/api/admin/finances", {}, None, "audit"),
    ("GET", "/api/admin/grand-livre", {}, None, "admin"),
    ("GET", "/api/admin/grand-livre", {"page": "2", "ref_type": "cotisation"}, None, "admin"),
    ("GET", "/api/admin/paiements", {}, None, "gestion"),
    ("GET", "/api/admin/retraits", {}, None, "gestion"),
    ("POST", "/api/admin/prelevement", {}, {"periode": "2026-11"}, "finance"),
    ("GET", "/api/admin/prelevement", {}, None, "gestion"),
    ("GET", "/api/admin/anomalies", {}, None, "gestion"),
    ("GET", "/api/admin/sms", {}, None, "gestion"),
    ("GET", "/api/admin/audit", {}, None, "audit"),
    ("GET", "/api/admin/rapprochements", {}, None, "finance"),
    ("POST", "/api/admin/rapprochement", {}, {"prestataire": "airtel", "releve_cents": "45100"}, "finance"),
    ("GET", "/api/admin/overview", {}, None, "membre", 403),                                       # RBAC
    ("POST", "/api/admin/parametres-systeme", {}, {"cle": "mode_demo", "valeur": "non"}, "gestion", 403),  # RBAC
]

# Cas sans 6e élément → 200 attendu
CAS = [c if len(c) == 6 else c + (200,) for c in CAS]


def principal():
    echecs = []
    for methode, chemin, qs, corps, qui, voulu in CAS:
        headers = {"Authorization": "Bearer " + TOKENS[qui]} if qui else {}
        try:
            brut = dispatcher(methode, chemin, qs, corps or {}, headers, "127.0.0.1")
            if isinstance(brut, dict) and "csv" in brut:
                print("%-4s %-46s %-9s → 200 (csv %s)" % (methode, chemin, qui, brut["csv"]["nom"]))
                continue
            status, obj = brut
            scrub(obj)
            if status != voulu:
                echecs.append("%s %s [%s] → %d au lieu de %d : %s" % (methode, chemin, qui, status, voulu,
                               json.dumps(obj, ensure_ascii=False)[:160]))
            print("%-4s %-46s %-9s → %d %s" % (methode, chemin, qui or "anonyme", status,
                                               "" if status < 400 else json.dumps(obj, ensure_ascii=False)[:110]))
        except Exception as e:
            echecs.append("%s %s [%s] → EXCEPTION %r" % (methode, chemin, qui, e))
    print()
    if echecs:
        print("ÉCHECS :")
        for e in echecs:
            print("  " + e)
        sys.exit(1)
    print("SWEEP OK — %d cas, statuts conformes, aucune réponse non sérialisable." % len(CAS))


if __name__ == "__main__":
    principal()
