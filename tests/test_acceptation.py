# -*- coding: utf-8 -*-
"""
Tests d'acceptation T01–T14 (cahier des charges §10) — environnement fictif, aucun argent réel.
Exécution : python3 -m tests.test_acceptation
Construit ses propres membres de test sur le réseau de démonstration (VAD-0100…0149).
"""
import os
import sys
import tempfile
import threading

if "VAD_DB" not in os.environ:
    _tmp = os.path.join(tempfile.gettempdir(), "vad-accept.sqlite")
    for f in (_tmp, _tmp + "-wal", _tmp + "-shm"):
        if os.path.exists(f):
            os.remove(f)
    os.environ["VAD_DB"] = _tmp

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app.seed as seed  # noqa: E402
seed.semer()

import app.api  # noqa: F401,E402
import app.api_admin  # noqa: F401,E402
from app.core import q1, qa, iso, transaction, qr, jeton, date_lagos  # noqa: E402
from app.ledger import equilibre_globale, totaux, solde, solde_membre, sommes_membres  # noqa: E402
from app.logic import (admin_creer_membre, creer_invitation, inscrire, creer_paiement_cotisation,  # noqa: E402
                       creer_paiement_depot, traiter_confirmation_paiement, traiter_echec_paiement,
                       payer_cotisation, demander_retrait, resoudre_retrait, executer_prelevement,
                       annuler_cotisation, creer_decision_ag, consentement_enregistrer)
from app.router import dispatcher  # noqa: E402

RESULTATS = []
TEL_TEST = 3000


def verif(ref, nom, condition, detail=""):
    RESULTATS.append((ref, nom, bool(condition), detail))
    print("%-4s %-52s %s %s" % (ref, nom, "OK" if condition else "ÉCHEC", ("— " + detail) if detail and not condition else ""))


def membre_test(prenom, parrain_id=None):
    """Crée un membre de test (mois d'adhésion = période courante → non réglée)."""
    global TEL_TEST
    TEL_TEST += 1
    return admin_creer_membre("Test", prenom, "+2438299%05d" % TEL_TEST, "motdepasse8",
                              parrain_id, "membre", 1)


def depot(mid, montant):
    pa = creer_paiement_depot(mid, montant, "airtel", q1("SELECT telephone FROM membres WHERE id=?", mid)["telephone"])
    traiter_confirmation_paiement(pa["id"], reference_prestataire="TEST-DEP")


def sess(mid):
    t = jeton()
    transaction(lambda: qr("INSERT INTO sessions (token, membre_id, cree_le, expire_le) VALUES (?,?,?,?)",
                           t, mid, iso(), "2099-01-01T00:00:00Z"))
    return t


# ---------------------------------------------------------------------------
# T01 — Cotisation externe : filleul + parrain à jour → 1 cotisation, 1 USD AIP disponible, 9 USD VAD
# ---------------------------------------------------------------------------
def t01():
    f = membre_test("Henri", parrain_id=101)  # parrain à jour dans les données de démonstration
    avant_fonds = solde("FONDS_VAD")
    avant_treso = solde("TRESO:AIRTEL")
    avant_debits = totaux()["debits"]
    pa = creer_paiement_cotisation(f["id"], "2026-11", "airtel", f["telephone"])
    r = traiter_confirmation_paiement(pa["id"], reference_prestataire="MPX-1", payload={"canal": "test"})
    cot = q1("SELECT * FROM cotisations WHERE membre_id=?", f["id"])
    droit = q1("SELECT * FROM droits_aip WHERE cotisation_id=?", cot["id"])
    verif("T01", "une seule cotisation confirmée (10 USD)",
          cot and cot["montant_cents"] == 1000 and cot["statut"] == "reglee")
    verif("T01", "AIP du parrain : 1 USD disponible", droit and droit["montant_cents"] == 100 and droit["statut"] == "disponible")
    verif("T01", "ventilation 9 USD fonds VAD (écriture)", solde("FONDS_VAD") == avant_fonds + 900)
    verif("T01", "trésorerie Airtel +10 USD", solde("TRESO:AIRTEL") == avant_treso + 1000)
    verif("T01", "grand livre équilibré après opération",
          equilibre_globale() and totaux()["debits"] == avant_debits + 1000)
    return f


# ---------------------------------------------------------------------------
# T07 — Rejeu prestataire : une confirmation reçue plusieurs fois → un seul effet
# ---------------------------------------------------------------------------
def t07(filleul):
    pa = q1("SELECT * FROM paiements WHERE membre_id=? ORDER BY id DESC LIMIT 1", filleul["id"])
    avant = (totaux()["debits"], q1("SELECT COUNT(*) AS n FROM cotisations WHERE membre_id=?", filleul["id"])["n"])
    r1 = traiter_confirmation_paiement(pa["id"], reference_prestataire="REJEU-1")
    r2 = traiter_confirmation_paiement(pa["id"], reference_prestataire="REJEU-2", payload={"x": 2})
    apres = (totaux()["debits"], q1("SELECT COUNT(*) AS n FROM cotisations WHERE membre_id=?", filleul["id"])["n"])
    verif("T07", "notification rejouée : aucun double crédit", avant == apres and r1.get("deja_traite") and r2.get("deja_traite"))
    verif("T07", "aucun double droit AIP", q1("SELECT COUNT(*) AS n FROM droits_aip d JOIN cotisations c ON c.id=d.cotisation_id WHERE c.membre_id=?", filleul["id"])["n"] == 1)


# ---------------------------------------------------------------------------
# T02 — Parrain non à jour : AIP en attente, régularisation → déblocage unique
# ---------------------------------------------------------------------------
def t02():
    f = membre_test("Léa", parrain_id=107)  # 107 : en retard sur 10 et 11 (données de démo)
    base107 = solde_membre(107, "DISPO")  # AIP déjà acquises pour les mois où il était à jour
    pa = creer_paiement_cotisation(f["id"], "2026-11", "orange", f["telephone"])
    traiter_confirmation_paiement(pa["id"], reference_prestataire="MPX-2")
    droit = q1("SELECT * FROM droits_aip d JOIN cotisations c ON c.id=d.cotisation_id WHERE c.membre_id=?", f["id"])
    verif("T02", "cotisation du filleul : AIP réservée en ATTENTE (non retirable)",
          droit and droit["statut"] == "attente" and solde_membre(107, "AIP_ATTENTE") == 500)
    verif("T02", "l'AIP en attente ne va pas au disponible du parrain (dette distincte)",
          droit["statut"] == "attente" and solde_membre(107, "DISPO") == base107)
    # Régularisation du parrain : dépôt puis paiement des 2 mois impayés
    depot(107, 3000)
    payer_cotisation(107, "2026-10", "portefeuille")
    payer_cotisation(107, "2026-11", "portefeuille")
    droit2 = q1("SELECT * FROM droits_aip WHERE id=?", droit["id"])
    deblocs = qa("SELECT * FROM ecritures WHERE ref_type='aip_deblocage' AND ref_id=?", droit["id"])
    verif("T02", "régularisation : déblocage UNIQUE du droit (aucun nouveau droit)",
          droit2["statut"] == "disponible" and len(deblocs) == 1 and droit2["montant_cents"] == 100)
    verif("T02", "AIP débloquées au disponible du parrain (5 droits : 4 du réseau + 1 du test)",
          solde_membre(107, "DISPO") == base107 + 3000 - 2000 + 500)
    verif("T02", "compartiment AIP attente vidé pour ce parrain", solde_membre(107, "AIP_ATTENTE") == 0)


# ---------------------------------------------------------------------------
# T03 — Impayé filleul : aucune cotisation confirmée → aucune AIP générée
# ---------------------------------------------------------------------------
def t03():
    f = membre_test("Yannick", parrain_id=101)
    avant = q1("SELECT COUNT(*) AS n FROM droits_aip WHERE parrain_id=101")["n"]
    pa = creer_paiement_cotisation(f["id"], "2026-11", "mpesa", f["telephone"])
    traiter_echec_paiement(pa["id"])
    apres = q1("SELECT COUNT(*) AS n FROM droits_aip WHERE parrain_id=101")["n"]
    verif("T03", "paiement échoué : aucune AIP pour ce mois",
          avant == apres and q1("SELECT COUNT(*) AS n FROM cotisations WHERE membre_id=?", f["id"])["n"] == 0)
    verif("T03", "statut paiement = échoué, aucune écriture financière",
          q1("SELECT statut FROM paiements WHERE id=?", pa["id"])["statut"] == "echoue")


# ---------------------------------------------------------------------------
# T04 / T05 — Prélèvement du 25
# ---------------------------------------------------------------------------
def t04_t05():
    m4 = membre_test("Dieudonné", parrain_id=101)
    depot(m4["id"], 2000)
    consentement_enregistrer(m4["id"], True, "Test T04 — consentement actif")
    m5 = membre_test("Bibiche", parrain_id=101)
    depot(m5["id"], 400)
    consentement_enregistrer(m5["id"], True, "Test T05")
    m6 = membre_test("Rachidi", parrain_id=101)
    consentement_enregistrer(m6["id"], True, "Test T04")
    consentement_enregistrer(m6["id"], False, "Test T04 — révocation avant exécution")
    r1 = executer_prelevement("2026-11", acteur_id=1)
    cots4 = q1("SELECT COUNT(*) AS n FROM cotisations WHERE membre_id=? AND periode='2026-11' AND statut='reglee'", m4["id"])["n"]
    verif("T04", "consentement actif + fonds suffisants : un seul débit mensuel", cots4 == 1)
    r2 = executer_prelevement("2026-11", acteur_id=1)  # relance : unicité même en concurrence/relance
    cots4b = q1("SELECT COUNT(*) AS n FROM cotisations WHERE membre_id=? AND periode='2026-11' AND statut='reglee'", m4["id"])["n"]
    verif("T04", "relance du job : aucun second prélèvement d'un mois déjà payé",
          cots4b == 1 and all(e["matricule"] != m4["matricule"] for e in r2["debits"]))
    cots6 = q1("SELECT COUNT(*) AS n FROM cotisations WHERE membre_id=?", m6["id"])["n"]
    verif("T04", "consentement révoqué avant exécution : aucun débit automatique", cots6 == 0)
    verif("T04", "sans consentement : exclu du job", r1["sans_consentement"] >= 40)
    # T05 — insuffisance : dépôt 4 USD < 10 USD, pas de débit partiel ni découvert, SMS approuvé
    d_avant = solde_membre(m5["id"], "DISPO")
    echecs = [e for e in r1["echecs"] if e["matricule"] == m5["matricule"]]
    verif("T05", "disponible insuffisant : aucun débit partiel ni découvert",
          d_avant == 400 and q1("SELECT COUNT(*) AS n FROM cotisations WHERE membre_id=?", m5["id"])["n"] == 0 and len(echecs) == 1)
    sms = qa("SELECT * FROM sms WHERE membre_id=?", m5["id"])
    verif("T05", "événement SMS d'échec produit (modèle approuvé, sans solde ni code)",
          len(sms) == 1 and "n'a pas pu être prélevée" in sms[0]["message"] and "400" not in sms[0]["message"])
    r3 = executer_prelevement("2026-11", acteur_id=1)
    sms2 = q1("SELECT COUNT(*) AS n FROM sms WHERE membre_id=?", m5["id"])["n"]
    verif("T05", "SMS anti-doublon : relance sans nouveau message", sms2 == 1 and r3["sms_crees"] == 0)
    return m4, m5


# ---------------------------------------------------------------------------
# T06 — Course concurrente : paiement manuel et tâche automatique simultanés
# ---------------------------------------------------------------------------
def t06():
    f = membre_test("Sarah", parrain_id=101)
    consentement_enregistrer(f["id"], True, "Test T06")
    depot(f["id"], 2000)
    pa = creer_paiement_cotisation(f["id"], "2026-11", "mpesa", f["telephone"])
    resultat = {}

    def voie_mobile():
        resultat["mobile"] = traiter_confirmation_paiement(pa["id"], reference_prestataire="MPX-5")

    def voie_auto():
        resultat["auto"] = executer_prelevement("2026-11", acteur_id=1)

    t1 = threading.Thread(target=voie_mobile)
    t2 = threading.Thread(target=voie_auto)
    t1.start(); t2.start(); t1.join(); t2.join()
    n_cots = q1("SELECT COUNT(*) AS n FROM cotisations WHERE membre_id=? AND periode='2026-11' AND statut='reglee'", f["id"])["n"]
    n_droits = q1("SELECT COUNT(*) AS n FROM droits_aip d JOIN cotisations c ON c.id=d.cotisation_id WHERE c.membre_id=?", f["id"])["n"]
    verif("T06", "un seul règlement du mois malgré la concurrence", n_cots == 1 and n_droits == 1)
    mobile_gagnant = "cotisation" in (resultat.get("mobile") or {})
    verif("T06", "aucun double débit : disponible débité au plus une fois (voie mobile : trésorerie, voie auto : portefeuille)",
          solde_membre(f["id"], "DISPO") == (2000 if mobile_gagnant else 1000))
    double_debit = False
    if "suspense" in (resultat.get("mobile") or {}):
        # fonds arrivés en second : en compte d'attente + anomalie — jamais perdus, jamais convertis en dépôt
        double_debit = solde("ATTENTE_PAIEMENTS") >= 1000 and q1("SELECT COUNT(*) AS n FROM anomalies WHERE type='paiement_mois_deja_paye'")["n"] >= 1
    verif("T06", "fonds concurrents conservés et tracés (compte d'attente + anomalie), jamais perdus",
          double_debit or mobile_gagnant)
    verif("T06", "grand livre équilibré après course", equilibre_globale())


# ---------------------------------------------------------------------------
# T08 — Solde retirable : AIP en attente et réserves exclus ; deux retraits concurrents
# ---------------------------------------------------------------------------
def t08():
    # membre en retard sans dépôt → tout retrait refusé
    try:
        demander_retrait(141, 500, "airtel")
        refuse = False
    except Exception as e:
        refuse = getattr(e, "code", "") in ("SOLDE_INSUFFISANT",)
    verif("T08", "demande s'appuyant sur des fonds non disponibles refusée", refuse)
    # VAD-0100 : dépôt 200 USD + AIP reçues de ses 10 filleuls directs
    base = solde_membre(100, "DISPO")
    # deux retraits concurrents de 150 USD → un seul passe
    res = {}
    def r1():
        try:
            res["a"] = demander_retrait(100, 15000, "airtel")
        except Exception as e:
            res["a"] = e
    def r2():
        try:
            res["b"] = demander_retrait(100, 15000, "orange")
        except Exception as e:
            res["b"] = e
    t1 = threading.Thread(target=r1); t2 = threading.Thread(target=r2)
    t1.start(); t2.start(); t1.join(); t2.join()
    ok = [v for v in (res["a"], res["b"]) if hasattr(v, "keys")]
    verif("T08", "deux retraits concurrents ne dépensent pas le même disponible",
          len(ok) == 1 and solde_membre(100, "RESERVE") == 15000 and solde_membre(100, "DISPO") == base - 15000)
    verif("T08", "réservation atomique : une écriture de réservation par retrait accepté",
          len(ok) == 1 and q1("SELECT COUNT(*) AS n FROM ecritures WHERE ref_type='retrait_reservation' AND ref_id=?", ok[0]["id"])["n"] == 1)
    return ok[0], base


# ---------------------------------------------------------------------------
# T09 — Délai de réponse : réserve conservée, rapprochement, pas d'instruction aveugle
# ---------------------------------------------------------------------------
def t09(retrait, base):
    r = resoudre_retrait(retrait["id"], "inconnu")
    verif("T09", "résultat inconnu : réserve conservée (statut à rapprocher)",
          r["statut"] == "a_rapprocher" and solde_membre(100, "RESERVE") == 15000)
    verif("T09", "anomalie de rapprochement ouverte, aucune nouvelle instruction aveugle",
          q1("SELECT COUNT(*) AS n FROM anomalies WHERE type='retrait_resultat_inconnu' AND ref_id=?", retrait["id"])["n"] == 1)
    verif("T09", "le disponible suivant exclut la réserve", solde_membre(100, "DISPO") == base - 15000)
    r2 = resoudre_retrait(retrait["id"], "confirmer")  # dénouement après rapprochement
    verif("T09", "dénouement : réserve soldée une seule fois, décaissement confirmé",
          r2["statut"] == "confirme" and solde_membre(100, "RESERVE") == 0)


# ---------------------------------------------------------------------------
# T10 — Échec définitif : restitution unique ; succès tardif traçable
# ---------------------------------------------------------------------------
def t10(base):
    rt = demander_retrait(100, 2000, "orange")
    r = resoudre_retrait(rt["id"], "echec")
    verif("T10", "échec définitif : réserve restituée au disponible (retrait confirmé en T09 déjà décaissé)",
          r["statut"] == "echoue" and solde_membre(100, "DISPO") == base - 15000 and solde_membre(100, "RESERVE") == 0)
    double = False
    try:
        resoudre_retrait(rt["id"], "echec")
    except Exception as e:
        double = getattr(e, "code", "") == "ETAT_INVALIDE"
    verif("T10", "restitution impossible deux fois (garde d'état)", double)
    tardif = resoudre_retrait(rt["id"], "succes_tardif")
    verif("T10", "un succès tardif ne peut pas être ignoré : anomalie ouverte (T10)",
          tardif.get("anomalie") and q1("SELECT COUNT(*) AS n FROM anomalies WHERE type='succes_apres_echec_retrait' AND ref_id=?", rt["id"])["n"] == 1)


# ---------------------------------------------------------------------------
# T11 — Décision AG : nouvelle version à sa date d'effet, passé inchangé
# ---------------------------------------------------------------------------
def t11():
    cot_old = q1("SELECT montant_cents, taux_aip_bp FROM cotisations WHERE id=1")
    v = creer_decision_ag(1500, 1000, date_lagos(), "AG extraordinaire de test", None, acteur_id=1)
    params = q1("SELECT * FROM parametres_ag WHERE version=?", v["version"])
    verif("T11", "version créée avec date d'effet et auteur", params and params["montant_cents"] == 1500)
    cot_old2 = q1("SELECT montant_cents, taux_aip_bp FROM cotisations WHERE id=1")
    verif("T11", "opérations passées inchangées (montant et taux historiques)",
          cot_old == cot_old2 and cot_old2["montant_cents"] == 1000 and cot_old2["taux_aip_bp"] == 1000)
    f = membre_test("Rachel", parrain_id=101)
    depot(f["id"], 3000)
    payer_cotisation(f["id"], "2026-11", "portefeuille")
    cot_new = q1("SELECT montant_cents, taux_aip_bp FROM cotisations WHERE membre_id=?", f["id"])
    verif("T11", "nouvelle version applicable dès sa date d'effet (15 USD / 10 %)",
          cot_new["montant_cents"] == 1500 and cot_new["taux_aip_bp"] == 1000)
    verif("T11", "AIP calculée au nouveau montant : 1.50 USD",
          q1("SELECT d.montant_cents AS m FROM droits_aip d JOIN cotisations c ON c.id=d.cotisation_id WHERE c.membre_id=?", f["id"])["m"] == 150)


# ---------------------------------------------------------------------------
# T12 — Comptabilité : écritures équilibrées, disponible jamais négatif, cohérence métier
# ---------------------------------------------------------------------------
def t12():
    t = totaux()
    sm = sommes_membres()
    min_dispo = min([v.get("DISPO", 0) for v in sm.values()], default=0)
    neg_res = min([v.get("RESERVE", 0) for v in sm.values()], default=0)
    verif("T12", "total débits = total crédits (partie double)", t["debits"] == t["credits"])
    verif("T12", "chaque écriture équilibrée (contrôle intégral)", equilibre_globale())
    verif("T12", "disponible jamais négatif", min_dispo >= 0, "min=%d" % min_dispo)
    verif("T12", "aucun compartiment réservé négatif", neg_res >= 0)
    fonds = solde("FONDS_VAD")
    cot_tot = q1("SELECT COALESCE(SUM(montant_cents),0) AS t FROM cotisations WHERE statut='reglee'")["t"]
    aip_tot = q1("SELECT COALESCE(SUM(montant_cents),0) AS t FROM droits_aip WHERE statut!='annule'")["t"]
    sans_parrain = q1("SELECT COALESCE(SUM(l.credit_cents),0) AS t FROM lignes l JOIN comptes c ON c.id=l.compte_id WHERE c.code='AIP_SANS_PARRAIN'")["t"]
    verif("T12", "cohérence métier : fonds VAD = cotisations − AIP (avec parrain) − AIP sans parrain",
          fonds == cot_tot - aip_tot - sans_parrain,
          "fonds=%d cot=%d aip=%d sp=%d" % (fonds, cot_tot, aip_tot, sans_parrain))


# ---------------------------------------------------------------------------
# T13 — Accès : isolation membre et refus admin tracé
# ---------------------------------------------------------------------------
def t13():
    tok111, tok100, tok_ges = sess(111), sess(100), sess(2)
    st, obj = dispatcher("GET", "/api/me/recu/cotisation/1", {}, {}, {"Authorization": "Bearer " + tok111}, "test")
    verif("T13", "un membre ne peut pas lire le reçu d'un autre (cotisation de VAD-0100)", st == 403)
    st_ok, _ = dispatcher("GET", "/api/me/recu/cotisation/1", {}, {}, {"Authorization": "Bearer " + tok100}, "test")
    verif("T13", "le propriétaire lit son propre reçu", st_ok == 200)
    st2, _ = dispatcher("POST", "/api/admin/membres/111/statut", {}, {"statut": "suspendu"},
                        {"Authorization": "Bearer " + tok_ges}, "test")
    verif("T13", "rôle gestionnaire : suspension autorisée (RBAC)", st2 == 200)
    st3, _ = dispatcher("POST", "/api/admin/parametres-systeme", {}, {"cle": "mode_demo", "valeur": "non"},
                        {"Authorization": "Bearer " + tok_ges}, "test")
    verif("T13", "action réservée à l'admin : refusée pour le gestionnaire", st3 == 403)
    trace = q1("SELECT COUNT(*) AS n FROM audit WHERE action='acces_refuse'")
    verif("T13", "refus d'accès tracé dans le journal d'audit", trace["n"] >= 1)
    transaction(lambda: qr("UPDATE membres SET statut='actif' WHERE id=111"))
    st4, _ = dispatcher("GET", "/api/admin/membres/100", {}, {}, {"Authorization": "Bearer " + tok111}, "test")
    verif("T13", "un membre ne peut pas ouvrir le détail admin d'un autre", st4 == 403)


# ---------------------------------------------------------------------------
# T14 — Correction : contrepassation liée, original conservé
# ---------------------------------------------------------------------------
def t14():
    # 141 (en retard sur 10 et 11) règle novembre après dépôt, puis la cotisation est annulée
    depot(141, 4000)
    dispo_avant = solde_membre(141, "DISPO")
    r = payer_cotisation(141, "2026-11", "portefeuille")
    cot = q1("SELECT * FROM cotisations WHERE id=?", r["cotisation_id"])
    droit = q1("SELECT * FROM droits_aip WHERE cotisation_id=?", cot["id"])
    a = annuler_cotisation(cot["id"], "Test T14 — annulation", acteur_id=3)
    ec_orig = q1("SELECT * FROM ecritures WHERE id=?", cot["ecriture_id"])
    ec_ann = q1("SELECT * FROM ecritures WHERE id=?", a["ecriture_contrepassation"])
    verif("T14", "annulation par contrepassation liée (annule_id), original non effacé",
          ec_ann["annule_id"] == ec_orig["id"] and ec_orig["id"] == cot["ecriture_id"])
    verif("T14", "cotisation marquée annulée (statut, pas suppression)",
          q1("SELECT statut FROM cotisations WHERE id=?", cot["id"])["statut"] == "annulee")
    verif("T14", "droit AIP lié annulé, jamais réattribué aux fonds VAD",
          q1("SELECT statut FROM droits_aip WHERE id=?", droit["id"])["statut"] == "annule")
    verif("T14", "fonds restitués au compartiment d'origine (montant historique de la cotisation)",
          solde_membre(141, "DISPO") == dispo_avant)
    verif("T14", "grand livre équilibré après contrepassation", equilibre_globale())
    r2 = payer_cotisation(141, "2026-11", "portefeuille")
    verif("T14", "après annulation, la période peut être réglée à nouveau (nouvelle écriture)",
          q1("SELECT statut FROM cotisations WHERE id=?", r2["cotisation_id"])["statut"] == "reglee")


def principal():
    print("=== Tests d'acceptation T01–T14 — données fictives, base isolée ===\n")
    f = t01()
    t07(f)
    t02()
    t03()
    t04_t05()
    t06()
    rt, base = t08()
    t09(rt, base)
    t10(base)
    t11()
    t12()
    t13()
    t14()
    echecs = [r for r in RESULTATS if not r[2]]
    print("\n=== BILAN : %d/%d vérifications OK ===" % (len(RESULTATS) - len(echecs), len(RESULTATS)))
    if echecs:
        for ref, nom, _, detail in echecs:
            print("  ÉCHEC %s : %s %s" % (ref, nom, detail))
        sys.exit(1)
    print("Tous les scénarios d'acceptation du cahier des charges passent (environnement de démonstration).")


if __name__ == "__main__":
    principal()
