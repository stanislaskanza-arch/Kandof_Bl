# -*- coding: utf-8 -*-
"""
Logique métier VAD — cotisations, AIP, portefeuille, retraits, prélèvement du 25,
régularisation, corrections, paramètres AG versionnés (cahier des charges §2, §5, §6).

Chaque opération financière est :
- atomique (transaction réentrante, BEGIN IMMEDIATE / SAVEPOINT) ;
- idempotente par clés métier : (membre, mois), (prestataire, référence),
  un seul droit AIP par cotisation, réservation de retrait unique (§7) ;
- journalisée dans l'audit.
"""
import datetime
import json
import re
import sqlite3

from .core import (q1, qa, qr, qr_mod, transaction, param, param_int, err, Erreur,
                   parties_lagos, date_lagos, iso, mois_precedent, mois_suivant, mois_inclus,
                   RE_PERIODE, fmt_usd, arrondi_aip, norm_telephone, hash_mdp, mdp_valide,
                   secret_mfa, jeton, ref_alea, code_invitation, json_compact)
from .ledger import ecrire, solde, solde_membre, mem

PRESTATAIRES = ["airtel", "orange", "mpesa"]

# Modèle de SMS approuvé dans les échanges VAD (§9) — aucun solde ni code confidentiel.
SMS_ECHEC_PRELEVEMENT = ("VAD — Votre cotisation du mois n'a pas pu être prélevée. "
                         "Veuillez approvisionner votre portefeuille Kandof_Bl ou régler par mobile money. "
                         "Si vous avez déjà payé, consultez votre historique.")


# ---------------------------------------------------------------------------
# Journal d'audit et file d'anomalies (§4, §8)
# ---------------------------------------------------------------------------
def audit(acteur_id, action, objet_type=None, objet_id=None, details=None, ip=None, ts=None):
    qr("INSERT INTO audit (acteur_id, action, objet_type, objet_id, details, ip, cree_le) VALUES (?,?,?,?,?,?,?)",
       acteur_id, action, objet_type, objet_id,
       json_compact(details) if details else None, ip, iso(ts))


def anomalie_creer(type_, ref_type, ref_id, description, ts=None):
    aid = qr("INSERT INTO anomalies (type, ref_type, ref_id, description, cree_le) VALUES (?,?,?,?,?)",
             type_, ref_type, ref_id, description, iso(ts))
    audit(None, "anomalie_creee", "anomalie", aid, {"type": type_}, None, ts)
    return aid


# ---------------------------------------------------------------------------
# Paramètres AG versionnés (R05, T11)
# ---------------------------------------------------------------------------
def version_params_at(ts=None):
    d = date_lagos(ts)
    v = q1("SELECT * FROM parametres_ag WHERE date_effet <= ? ORDER BY date_effet DESC, version DESC LIMIT 1", d)
    if not v:
        raise err(500, "PARAMETRES_ABSENTS", "Aucune version de paramètres applicable.")
    return v


def creer_decision_ag(montant_cents, taux_bp, date_effet, decision, note, acteur_id, ts=None):
    def _():
        if not isinstance(montant_cents, int) or montant_cents <= 0:
            raise err(400, "MONTANT_INVALIDE", "Montant de cotisation invalide.")
        if not isinstance(taux_bp, int) or not (0 < taux_bp <= 5000):
            raise err(400, "TAUX_INVALIDE", "Taux AIP invalide (plafonné à 50 % dans cette démonstration).")
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", str(date_effet or "")):
            raise err(400, "DATE_INVALIDE", "Date d'effet invalide (AAAA-MM-JJ).")
        if date_effet < date_lagos(ts):
            raise err(400, "DATE_PASSEE", "La date d'effet doit être ≥ aujourd'hui (règle provisoire de démonstration).")
        if not str(decision or "").strip():
            raise err(400, "DECISION_REQUISE", "La référence de la décision d'assemblée est requise.")
        v = (q1("SELECT COALESCE(MAX(version),0) AS v FROM parametres_ag")["v"] or 0) + 1
        vid = qr("INSERT INTO parametres_ag (version, montant_cents, taux_aip_bp, date_effet, decision, note, auteur_id, cree_le) "
                 "VALUES (?,?,?,?,?,?,?,?)", v, montant_cents, taux_bp, date_effet, decision.strip(), note or None, acteur_id, iso(ts))
        audit(acteur_id, "parametre_ag_cree", "parametres_ag", vid,
              {"version": v, "montant_cents": montant_cents, "taux_aip_bp": taux_bp, "date_effet": date_effet}, None, ts)
        return q1("SELECT * FROM parametres_ag WHERE id=?", vid)
    return transaction(_)


DEFS_PARAMS = {
    "regle_a_jour": {"type": "enum", "valeurs": ["mois_courant", "mois_precedent"]},
    "depot_autorise": {"type": "enum", "valeurs": ["oui", "non"]},
    "depot_min_cents": {"type": "int", "min": 1, "max": 1000000},
    "depot_max_cents": {"type": "int", "min": 100, "max": 10000000},
    "retrait_min_cents": {"type": "int", "min": 1, "max": 1000000},
    "retrait_max_cents": {"type": "int", "min": 100, "max": 10000000},
    "retrait_plafond_jour_cents": {"type": "int", "min": 100, "max": 100000000},
    "retrait_frais_bp": {"type": "int", "min": 0, "max": 1000},
    "invitation_validite_jours": {"type": "int", "min": 1, "max": 365},
    "mode_demo": {"type": "enum", "valeurs": ["oui", "non"]},
    "mfa_demo_assistance": {"type": "enum", "valeurs": ["oui", "non"]},
}


def set_param_sys(cle, valeur, acteur_id, ts=None):
    def _():
        d = DEFS_PARAMS.get(cle)
        if not d:
            raise err(400, "CLE_INCONNUE", "Paramètre inconnu.")
        v = valeur
        if d["type"] == "enum":
            if v not in d["valeurs"]:
                raise err(400, "VALEUR_INVALIDE", "Valeur non autorisée pour %s." % cle)
        else:
            try:
                v = int(v)
            except (TypeError, ValueError):
                raise err(400, "VALEUR_INVALIDE", "Valeur numérique attendue pour %s." % cle)
            if not (d["min"] <= v <= d["max"]):
                raise err(400, "VALEUR_INVALIDE", "Valeur hors bornes pour %s." % cle)
        qr("INSERT INTO parametres_systeme (cle, valeur, maj_le, maj_par) VALUES (?,?,?,?) "
           "ON CONFLICT(cle) DO UPDATE SET valeur=excluded.valeur, maj_le=excluded.maj_le, maj_par=excluded.maj_par",
           cle, str(v), iso(ts), acteur_id)
        audit(acteur_id, "parametre_systeme", "parametre", None, {cle: v}, None, ts)
        return {"cle": cle, "valeur": str(v)}
    return transaction(_)


# ---------------------------------------------------------------------------
# Régularité du parrain (R04) — définition provisoire, décision ouverte n°2
# ---------------------------------------------------------------------------
def est_a_jour(membre_id, ts=None):
    m = q1("SELECT * FROM membres WHERE id=?", membre_id)
    if not m:
        raise err(404, "MEMBRE_INTROUVABLE", "Membre introuvable.")
    p = parties_lagos(ts)
    regle = param("regle_a_jour", "mois_courant")
    fin = p["periode"] if regle == "mois_courant" else mois_precedent(p["periode"])
    dues = mois_inclus(m["mois_adhesion"], fin) if m["mois_adhesion"] <= fin else []
    payes = {r["periode"] for r in qa("SELECT periode FROM cotisations WHERE membre_id=? AND statut='reglee'", membre_id)}
    impayes = [x for x in dues if x not in payes]
    return {"a_jour": not impayes, "regle": regle, "depuis": m["mois_adhesion"], "jusque": fin,
            "impayes": impayes, "nb_dues": len(dues)}


def echeancier(membre_id, ts=None):
    """Échéancier affiché : de l'adhésion à la période courante, payé ou dû."""
    m = q1("SELECT * FROM membres WHERE id=?", membre_id)
    p = parties_lagos(ts)
    mois = mois_inclus(m["mois_adhesion"], p["periode"])
    cots = {r["periode"]: r for r in qa("SELECT id, periode, montant_cents, source, statut, cree_le FROM cotisations WHERE membre_id=?", membre_id)}
    return [{"periode": x, "cotisation": (dict(cots[x]) if x in cots else None), "courant": x == p["periode"]} for x in reversed(mois)]


# ---------------------------------------------------------------------------
# AIP (R02–R04) : création unique par cotisation, attente, régularisation
# ---------------------------------------------------------------------------
def debloquer_aip_parrain(parrain_id, ts=None, interne=False):
    def _():
        aj = est_a_jour(parrain_id, ts)
        if not aj["a_jour"]:
            return []
        rows = qa("SELECT * FROM droits_aip WHERE parrain_id=? AND statut='attente' ORDER BY id", parrain_id)
        out = []
        for d in rows:
            ec = ecrire("aip_deblocage",
                        [{"compte": mem(parrain_id, "AIP_ATTENTE"), "debit": d["montant_cents"]},
                         {"compte": mem(parrain_id, "DISPO"), "credit": d["montant_cents"]}],
                        ref_id=d["id"],
                        memo="Déblocage AIP après régularisation — droit #%d (aucun nouveau droit)" % d["id"], ts=ts)
            qr_mod("UPDATE droits_aip SET statut='disponible', debloque_le=?, ecriture_deblocage_id=? WHERE id=? AND statut='attente'",
                   iso(ts), ec, d["id"])
            out.append({"droit_id": d["id"], "montant_cents": d["montant_cents"]})
        if out:
            audit(parrain_id, "aip_debloquee", "membre", parrain_id, {"droits": out}, None, ts)
        return out
    return _() if interne else transaction(_)


def _valider_periode(m, periode, ts):
    p = parties_lagos(ts)
    if not RE_PERIODE.match(str(periode or "")):
        raise err(400, "PERIODE_INVALIDE", "Période invalide (format AAAA-MM).")
    if periode > p["periode"]:
        raise err(400, "PERIODE_FUTURE", "Impossible de payer une période future.")
    if periode < m["mois_adhesion"]:
        raise err(400, "PERIODE_AVANT_ADHESION", "Période antérieure à l'adhésion (%s)." % m["mois_adhesion"])


def payer_cotisation(membre_id, periode, source, paiement=None, ts=None, acteur_id=None, ip=None):
    """Règle centrale : ventilation unique VAD + AIP (R02/R03), contrôle du parrain (R04),
    unicité membre/mois (R08), aucun découvert (R08)."""
    def _():
        m = q1("SELECT * FROM membres WHERE id=?", membre_id)
        if not m:
            raise err(404, "MEMBRE_INTROUVABLE", "Membre introuvable.")
        if m["statut"] != "actif":
            raise err(403, "MEMBRE_SUSPENDU", "Membre suspendu : opération refusée.")
        _valider_periode(m, periode, ts)
        if q1("SELECT id FROM cotisations WHERE membre_id=? AND periode=? AND statut='reglee'", membre_id, periode):
            raise err(409, "MOIS_DEJA_PAYE", "Ce mois est déjà réglé — unicité membre/mois.")
        if source == "mobile_money" and not paiement:
            raise err(500, "INCOHERENCE", "Cotisation mobile money sans paiement lié.")
        params = version_params_at(ts)
        montant = params["montant_cents"]
        if source != "mobile_money":
            dispo = solde_membre(membre_id, "DISPO")
            if dispo < montant:
                raise err(402, "SOLDE_INSUFFISANT",
                          "Solde disponible insuffisant (%s disponible, %s requis). Aucun débit partiel ni découvert (R08)."
                          % (fmt_usd(dispo), fmt_usd(montant)))
        aff = q1("SELECT * FROM affiliations WHERE filleul_id=? AND fin IS NULL", membre_id)
        parrain = q1("SELECT * FROM membres WHERE id=?", aff["parrain_id"]) if aff else None
        statut_droit = None
        motif_droit = None
        if parrain:
            if parrain["statut"] != "actif":
                statut_droit, motif_droit = "attente", "Parrain suspendu"
            elif est_a_jour(parrain["id"], ts)["a_jour"]:
                statut_droit = "disponible"
            else:
                statut_droit = "attente"
                motif_droit = "Parrain non à jour (règle appliquée : %s — définition provisoire, décision ouverte n°2)" % param("regle_a_jour", "mois_courant")
        aip = arrondi_aip(montant, params["taux_aip_bp"])
        vad = montant - aip
        lignes = []
        if source == "mobile_money":
            lignes.append({"compte": "TRESO:%s" % paiement["prestataire"].upper(), "debit": montant})
        else:
            lignes.append({"compte": mem(membre_id, "DISPO"), "debit": montant})
        lignes.append({"compte": "FONDS_VAD", "credit": vad})
        if parrain:
            lignes.append({"compte": mem(parrain["id"], "AIP_ATTENTE" if statut_droit == "attente" else "DISPO"), "credit": aip})
        else:
            lignes.append({"compte": "AIP_SANS_PARRAIN", "credit": aip})
        ec = ecrire("cotisation", lignes,
                    memo="Cotisation %s — %s (%s)" % (periode, m["matricule"], source), ts=ts)
        cot_id = qr("INSERT INTO cotisations (membre_id, periode, montant_cents, taux_aip_bp, source, paiement_id, ecriture_id, cree_le) "
                    "VALUES (?,?,?,?,?,?,?,?)", membre_id, periode, montant, params["taux_aip_bp"], source,
                    paiement["id"] if paiement else None, ec, iso(ts))
        qr("UPDATE ecritures SET ref_id=? WHERE id=?", cot_id, ec)
        droit_id = None
        if parrain:
            droit_id = qr("INSERT INTO droits_aip (cotisation_id, parrain_id, filleul_id, montant_cents, taux_bp, statut, motif, ecriture_id, cree_le) "
                          "VALUES (?,?,?,?,?,?,?,?,?)", cot_id, parrain["id"], membre_id, aip, params["taux_aip_bp"],
                          statut_droit, motif_droit, ec, iso(ts))
        else:
            anomalie_creer("aip_sans_parrain", "cotisation", cot_id,
                           "Part AIP (%s) de la cotisation %s de %s sans parrain — placée provisoirement en compte d'attente. "
                           "Décision VAD requise (décision ouverte n°3)." % (fmt_usd(aip), periode, m["matricule"]), ts)
        if paiement:
            qr_mod("UPDATE paiements SET statut='confirme', maj_le=? WHERE id=? AND statut IN ('en_cours','a_rapprocher')",
                   iso(ts), paiement["id"])
        deblocages = debloquer_aip_parrain(membre_id, ts, interne=True)
        audit(acteur_id if acteur_id is not None else membre_id, "cotisation_payee", "cotisation", cot_id,
              {"periode": periode, "source": source, "montant_cents": montant, "aip_cents": aip,
               "statut_aip": statut_droit, "deblocages": len(deblocages)}, ip, ts)
        return {"cotisation_id": cot_id, "periode": periode, "montant_cents": montant,
                "taux_aip_bp": params["taux_aip_bp"], "ventilation": {"vad_cents": vad, "aip_cents": aip},
                "source": source, "droit_aip_id": droit_id, "statut_aip": statut_droit, "deblocages": deblocages}
    return transaction(_)


# ---------------------------------------------------------------------------
# Paiements mobile money (simulés) et dépôts portefeuille (§5)
# ---------------------------------------------------------------------------
def creer_paiement_cotisation(membre_id, periode, prestataire, telephone, ts=None, acteur_id=None, ip=None):
    def _():
        m = q1("SELECT * FROM membres WHERE id=?", membre_id)
        if not m or m["statut"] != "actif":
            raise err(403, "MEMBRE_INACTIF", "Membre absent ou suspendu.")
        if prestataire not in PRESTATAIRES:
            raise err(400, "PRESTATAIRE_INCONNU", "Prestataire non pris en charge (R10 : Airtel, Orange, M-Pesa).")
        _valider_periode(m, periode, ts)
        if q1("SELECT id FROM cotisations WHERE membre_id=? AND periode=? AND statut='reglee'", membre_id, periode):
            raise err(409, "MOIS_DEJA_PAYE", "Ce mois est déjà réglé.")
        montant = version_params_at(ts)["montant_cents"]
        reference = ref_alea("PAY-" + prestataire[:4].upper())
        pid = qr("INSERT INTO paiements (genre, prestataire, reference, membre_id, periode, montant_cents, telephone, statut, cree_le, maj_le) "
                 "VALUES ('cotisation',?,?,?,?,?,?,'en_cours',?,?)", prestataire, reference, membre_id, periode, montant,
                 telephone, iso(ts), iso(ts))
        audit(membre_id, "paiement_cree", "paiement", pid, {"periode": periode, "prestataire": prestataire,
             "montant_cents": montant, "reference": reference}, ip, ts)
        return q1("SELECT * FROM paiements WHERE id=?", pid)
    return transaction(_)


def creer_paiement_depot(membre_id, montant_cents, prestataire, telephone, ts=None, acteur_id=None, ip=None):
    def _():
        m = q1("SELECT * FROM membres WHERE id=?", membre_id)
        if not m or m["statut"] != "actif":
            raise err(403, "MEMBRE_INACTIF", "Membre absent ou suspendu.")
        if param("depot_autorise", "oui") != "oui":
            raise err(403, "DEPOTS_DESACTIVES", "Les dépôts autonomes sont désactivés (paramètre provisoire).")
        if prestataire not in PRESTATAIRES:
            raise err(400, "PRESTATAIRE_INCONNU", "Prestataire non pris en charge.")
        mn, mx = param_int("depot_min_cents", 100), param_int("depot_max_cents", 50000)
        if not isinstance(montant_cents, int) or montant_cents < mn:
            raise err(400, "MONTANT_TROP_BAS", "Dépôt minimum : %s (paramètre provisoire)." % fmt_usd(mn))
        if montant_cents > mx:
            raise err(400, "MONTANT_TROP_HAUT", "Dépôt maximum : %s (paramètre provisoire)." % fmt_usd(mx))
        reference = ref_alea("DEP-" + prestataire[:4].upper())
        pid = qr("INSERT INTO paiements (genre, prestataire, reference, membre_id, periode, montant_cents, telephone, statut, cree_le, maj_le) "
                 "VALUES ('depot',?,?,?,NULL,?,?, 'en_cours',?,?)", prestataire, reference, membre_id, montant_cents, telephone, iso(ts), iso(ts))
        audit(membre_id, "depot_cree", "paiement", pid, {"montant_cents": montant_cents, "reference": reference}, ip, ts)
        return q1("SELECT * FROM paiements WHERE id=?", pid)
    return transaction(_)


def traiter_confirmation_paiement(paiement_id, reference_prestataire=None, payload=None, ts=None, acteur_id=None):
    """Confirmation « prestataire » — idempotente (T07) : une notification reçue
    plusieurs fois ne crédite ni dépôt, ni cotisation, ni AIP deux fois."""
    def _():
        pa = q1("SELECT * FROM paiements WHERE id=?", paiement_id)
        if not pa:
            raise err(404, "PAIEMENT_INTROUVABLE", "Paiement introuvable.")
        n = qr_mod("UPDATE paiements SET statut='confirme', reference_prestataire=COALESCE(?,reference_prestataire), "
                   "payload=COALESCE(?,payload), maj_le=? WHERE id=? AND statut IN ('en_cours','a_rapprocher')",
                   reference_prestataire, json_compact(payload) if payload else None, iso(ts), paiement_id)
        if n == 0:
            if pa["statut"] == "confirme":
                return {"deja_traite": True, "paiement_id": paiement_id}
            if pa["statut"] == "echoue":
                anomalie_creer("succes_apres_echec", "paiement", paiement_id,
                               "Confirmation reçue pour un paiement déjà marqué échoué (#%d) — à rapprocher, aucun mouvement automatique." % paiement_id, ts)
                audit(acteur_id, "paiement_succes_tardif", "paiement", paiement_id, {}, None, ts)
                return {"anomalie": True, "paiement_id": paiement_id}
            raise err(409, "ETAT_INVALIDE", "État du paiement incompatible avec la confirmation.")
        if pa["genre"] == "depot":
            if param("depot_autorise", "oui") != "oui":
                qr_mod("UPDATE paiements SET statut='a_rapprocher', maj_le=? WHERE id=?", iso(ts), paiement_id)
                anomalie_creer("depot_desactive", "paiement", paiement_id,
                               "Dépôt confirmé alors que les dépôts autonomes sont désactivés (paramètre provisoire).", ts)
                return {"a_rapprocher": True, "paiement_id": paiement_id}
            ec = ecrire("depot",
                        [{"compte": "TRESO:%s" % pa["prestataire"].upper(), "debit": pa["montant_cents"]},
                         {"compte": mem(pa["membre_id"], "DISPO"), "credit": pa["montant_cents"]}],
                        ref_id=paiement_id, memo="Dépôt portefeuille %s" % pa["reference"], ts=ts)
            audit(acteur_id or pa["membre_id"], "depot_confirme", "paiement", paiement_id,
                  {"montant_cents": pa["montant_cents"]}, None, ts)
            return {"depot": True, "ecriture_id": ec, "paiement_id": paiement_id}
        if pa["montant_cents"] != version_params_at(ts)["montant_cents"]:
            anomalie_creer("ecart_montant", "paiement", paiement_id,
                           "Montant initié (%s) différent du montant courant applicable (%s) — à vérifier (décision ouverte : date applicable du montant)."
                           % (fmt_usd(pa["montant_cents"]), fmt_usd(version_params_at(ts)["montant_cents"])), ts)
        try:
            r = payer_cotisation(membre_id=pa["membre_id"], periode=pa["periode"], source="mobile_money",
                                 paiement=pa, ts=ts, acteur_id=acteur_id)
            audit(acteur_id or pa["membre_id"], "paiement_confirme", "paiement", paiement_id,
                  {"cotisation_id": r["cotisation_id"]}, None, ts)
            return {"cotisation": r, "paiement_id": paiement_id}
        except Erreur as e:
            if e.code == "MOIS_DEJA_PAYE":
                # Fonds reçus pour un mois déjà réglé : compte d'attente + anomalie.
                # Un paiement destiné à une cotisation ne crée JAMAIS un dépôt automatique (§5).
                ec = ecrire("paiement_en_suspense",
                            [{"compte": "TRESO:%s" % pa["prestataire"].upper(), "debit": pa["montant_cents"]},
                             {"compte": "ATTENTE_PAIEMENTS", "credit": pa["montant_cents"]}],
                            ref_id=paiement_id, memo="Paiement confirmé mais mois déjà réglé — compte d'attente", ts=ts)
                anomalie_creer("paiement_mois_deja_paye", "ecriture", ec,
                               "Paiement %s confirmé alors que la cotisation %s était déjà réglée. Fonds en compte d'attente : "
                               "remboursement ou conversion en dépôt à décider par VAD — aucun dépôt automatique (§5)." % (pa["reference"], pa["periode"]), ts)
                return {"suspense": True, "paiement_id": paiement_id}
            qr_mod("UPDATE paiements SET statut='a_rapprocher', maj_le=? WHERE id=?", iso(ts), paiement_id)
            anomalie_creer("paiement_bloque", "paiement", paiement_id,
                           "Paiement confirmé mais traitement bloqué : %s" % e.message, ts)
            return {"a_rapprocher": True, "paiement_id": paiement_id}
    return transaction(_)


def traiter_echec_paiement(paiement_id, ts=None, acteur_id=None):
    def _():
        pa = q1("SELECT * FROM paiements WHERE id=?", paiement_id)
        if not pa:
            raise err(404, "PAIEMENT_INTROUVABLE", "Paiement introuvable.")
        n = qr_mod("UPDATE paiements SET statut='echoue', maj_le=? WHERE id=? AND statut='en_cours'", iso(ts), paiement_id)
        if n == 0:
            if pa["statut"] == "echoue":
                return {"deja_traite": True, "paiement_id": paiement_id}
            anomalie_creer("echec_apres_confirmation", "paiement", paiement_id,
                           "Échec reçu pour un paiement déjà confirmé (#%d) — à rapprocher, aucun mouvement automatique." % paiement_id, ts)
            return {"anomalie": True, "paiement_id": paiement_id}
        audit(acteur_id or pa["membre_id"], "paiement_echoue", "paiement", paiement_id, {}, None, ts)
        return {"echec": True, "paiement_id": paiement_id}
    return transaction(_)


# ---------------------------------------------------------------------------
# Retraits (R09) : réserve atomique avant appel prestataire, sans validation manuelle
# ---------------------------------------------------------------------------
def demander_retrait(membre_id, montant_cents, prestataire, ts=None, acteur_id=None, ip=None):
    def _():
        m = q1("SELECT * FROM membres WHERE id=?", membre_id)
        if not m or m["statut"] != "actif":
            raise err(403, "MEMBRE_INACTIF", "Membre absent ou suspendu.")
        if prestataire not in PRESTATAIRES:
            raise err(400, "PRESTATAIRE_INCONNU", "Prestataire non pris en charge (R10).")
        if not isinstance(montant_cents, int) or montant_cents <= 0:
            raise err(400, "MONTANT_INVALIDE", "Montant de retrait invalide.")
        mn, mx = param_int("retrait_min_cents", 100), param_int("retrait_max_cents", 50000)
        if montant_cents < mn:
            raise err(400, "MONTANT_TROP_BAS", "Retrait minimum : %s (paramètre provisoire)." % fmt_usd(mn))
        if montant_cents > mx:
            raise err(400, "MONTANT_TROP_HAUT", "Retrait maximum : %s (paramètre provisoire)." % fmt_usd(mx))
        frais = arrondi_aip(montant_cents, param_int("retrait_frais_bp", 0))
        total = montant_cents + frais
        dispo = solde_membre(membre_id, "DISPO")
        if total > dispo:
            raise err(402, "SOLDE_INSUFFISANT",
                      "Disponible insuffisant (%s disponible pour %s demandés). Les réserves et l'AIP en attente ne sont pas retirable (§6, R09)."
                      % (fmt_usd(dispo), fmt_usd(total)))
        plafond = param_int("retrait_plafond_jour_cents", 50000)
        p = parties_lagos(ts)
        deja = q1("SELECT COALESCE(SUM(montant_cents+frais_cents),0) AS t FROM retraits WHERE membre_id=? AND jour=? "
                  "AND statut IN ('soumis','confirme','a_rapprocher')", membre_id, p["date"])["t"]
        if deja + total > plafond:
            raise err(400, "PLAFOND_JOURNALIER", "Plafond journalier de retraits atteint (%s, paramètre provisoire)." % fmt_usd(plafond))
        destinataire = m["numero_retrait"] or m["telephone"]
        ec = ecrire("retrait_reservation",
                    [{"compte": mem(membre_id, "DISPO"), "debit": total},
                     {"compte": mem(membre_id, "RESERVE"), "credit": total}],
                    memo="Réservation pour retrait — %s" % m["matricule"], ts=ts)
        rid = qr("INSERT INTO retraits (membre_id, montant_cents, frais_cents, prestataire, destinataire, statut, "
                 "reference_prestataire, ecriture_reservation_id, jour, cree_le, maj_le) "
                 "VALUES (?,?,?,?,?,'soumis',?,?,?,?,?)", membre_id, montant_cents, frais, prestataire, destinataire,
                 ref_alea("RET-" + prestataire[:4].upper()), ec, p["date"], iso(ts), iso(ts))
        qr("UPDATE ecritures SET ref_id=? WHERE id=?", rid, ec)
        audit(membre_id, "retrait_demande", "retrait", rid,
              {"montant_cents": montant_cents, "frais_cents": frais, "prestataire": prestataire}, ip, ts)
        return q1("SELECT * FROM retraits WHERE id=?", rid)
    return transaction(_)


def resoudre_retrait(retrait_id, action, ts=None, acteur_id=None):
    """Sandbox prestataire : confirmer / échec définitif / résultat inconnu (T09, T10)."""
    def _():
        r = q1("SELECT * FROM retraits WHERE id=?", retrait_id)
        if not r:
            raise err(404, "RETRAIT_INTROUVABLE", "Retrait introuvable.")
        total = r["montant_cents"] + r["frais_cents"]
        mid = r["membre_id"]
        if r["statut"] == "soumis":
            if action == "confirmer":
                ec = ecrire("retrait_confirmation",
                            [{"compte": mem(mid, "RESERVE"), "debit": total},
                             {"compte": "TRESO:%s" % r["prestataire"].upper(), "credit": r["montant_cents"]},
                             {"compte": "FONDS_VAD", "credit": r["frais_cents"]}],
                            ref_id=retrait_id, memo="Décaissement confirmé — retrait #%d" % retrait_id, ts=ts)
                qr_mod("UPDATE retraits SET statut='confirme', maj_le=? WHERE id=? AND statut='soumis'", iso(ts), retrait_id)
                audit(acteur_id, "retrait_confirme", "retrait", retrait_id, {"montant_cents": r["montant_cents"]}, None, ts)
                return {"statut": "confirme", "ecriture_id": ec}
            if action == "echec":
                ec = ecrire("retrait_restitution",
                            [{"compte": mem(mid, "RESERVE"), "debit": total},
                             {"compte": mem(mid, "DISPO"), "credit": total}],
                            ref_id=retrait_id, memo="Restitution de réserve — retrait #%d échoué" % retrait_id, ts=ts)
                qr_mod("UPDATE retraits SET statut='echoue', maj_le=? WHERE id=? AND statut='soumis'", iso(ts), retrait_id)
                audit(acteur_id, "retrait_echec", "retrait", retrait_id, {}, None, ts)
                return {"statut": "echoue", "ecriture_id": ec}
            if action == "inconnu":
                qr_mod("UPDATE retraits SET statut='a_rapprocher', maj_le=? WHERE id=? AND statut='soumis'", iso(ts), retrait_id)
                anomalie_creer("retrait_resultat_inconnu", "retrait", retrait_id,
                               "Décaissement soumis sans réponse du prestataire — réserve conservée (%s), rapprochement requis avant toute nouvelle instruction (T09)."
                               % fmt_usd(total), ts)
                audit(acteur_id, "retrait_inconnu", "retrait", retrait_id, {}, None, ts)
                return {"statut": "a_rapprocher"}
            raise err(400, "ACTION_INCONNUE", "Action inconnue pour un retrait soumis.")
        if r["statut"] == "a_rapprocher":
            if action in ("confirmer", "echec"):
                if action == "confirmer":
                    ec = ecrire("retrait_rapprochement",
                                [{"compte": mem(mid, "RESERVE"), "debit": total},
                                 {"compte": "TRESO:%s" % r["prestataire"].upper(), "credit": r["montant_cents"]},
                                 {"compte": "FONDS_VAD", "credit": r["frais_cents"]}],
                                ref_id=retrait_id, memo="Décaissement confirmé après rapprochement — retrait #%d" % retrait_id, ts=ts)
                    nouveau = "confirme"
                else:
                    ec = ecrire("retrait_rapprochement",
                                [{"compte": mem(mid, "RESERVE"), "debit": total},
                                 {"compte": mem(mid, "DISPO"), "credit": total}],
                                ref_id=retrait_id, memo="Restitution après rapprochement — retrait #%d" % retrait_id, ts=ts)
                    nouveau = "echoue"
                qr_mod("UPDATE retraits SET statut=?, maj_le=? WHERE id=? AND statut='a_rapprocher'", nouveau, iso(ts), retrait_id)
                qr_mod("UPDATE anomalies SET statut='resolue', resolution=?, resolue_par=?, resolue_le=? "
                       "WHERE type='retrait_resultat_inconnu' AND ref_id=? AND statut='ouverte'",
                       "rapprochement : " + nouveau, acteur_id, iso(ts), retrait_id)
                audit(acteur_id, "retrait_rapproche", "retrait", retrait_id, {"resultat": nouveau}, None, ts)
                return {"statut": nouveau, "ecriture_id": ec}
            raise err(400, "ACTION_INCONNUE", "Action inconnue pour un retrait à rapprocher.")
        if r["statut"] == "echoue" and action == "succes_tardif":
            anomalie_creer("succes_apres_echec_retrait", "retrait", retrait_id,
                           "Succès signalé après l'échec définitif du retrait #%d — ne peut pas être ignoré ; à traiter manuellement (T10)." % retrait_id, ts)
            audit(acteur_id, "retrait_succes_tardif", "retrait", retrait_id, {}, None, ts)
            return {"anomalie": True}
        raise err(409, "ETAT_INVALIDE", "Action impossible en l'état actuel du retrait.")
    return transaction(_)


# ---------------------------------------------------------------------------
# Prélèvement du 25 (R07, R08) — unicité même en relance (T04, T05, T06)
# ---------------------------------------------------------------------------
def sms_echec_prelevement(m, periode, ts=None):
    cle = "echec_prelevement:%d:%s" % (m["id"], periode)
    if q1("SELECT id FROM sms WHERE cle_dedup=?", cle):
        return False
    try:
        sid = qr("INSERT INTO sms (membre_id, type, cle_dedup, message, statut, valide, cree_le, envoye_le) "
                 "VALUES (?,?,?,?,?,?,?,?)", m["id"], "echec_prelevement", cle, SMS_ECHEC_PRELEVEMENT,
                 "envoye", "Modèle approuvé VAD — envoi simulé", iso(ts), iso(ts))
        audit(m["id"], "sms_cree", "sms", sid, {"type": "echec_prelevement", "periode": periode}, None, ts)
        return True
    except sqlite3.IntegrityError:
        return False  # course concurrente — le SMS existe déjà (anti-doublon)


def executer_prelevement(periode, acteur_id, ts=None):
    def _():
        p = parties_lagos(ts)
        if periode != p["periode"]:
            raise err(400, "PERIODE_NON_COURANTE", "Le prélèvement ne s'exécute que sur la période en cours (%s)." % p["periode"])
        membres = qa("SELECT * FROM membres WHERE statut='actif' AND role='membre' ORDER BY id")
        resume = {"periode": periode, "evalues": 0, "deja_payes": 0, "debits": [], "echecs": [],
                  "sans_consentement": 0, "sms_crees": 0, "erreurs": []}
        for m in membres:
            resume["evalues"] += 1
            cons = q1("SELECT * FROM consentements WHERE membre_id=? ORDER BY id DESC LIMIT 1", m["id"])
            if not cons or not cons["actif"]:
                resume["sans_consentement"] += 1
                continue
            if q1("SELECT id FROM cotisations WHERE membre_id=? AND periode=? AND statut='reglee'", m["id"], periode):
                resume["deja_payes"] += 1
                continue
            try:
                r = payer_cotisation(membre_id=m["id"], periode=periode, source="prelevement", ts=ts, acteur_id=acteur_id)
                resume["debits"].append({"matricule": m["matricule"], "cotisation_id": r["cotisation_id"]})
            except Erreur as e:
                if e.code == "SOLDE_INSUFFISANT":
                    cree = sms_echec_prelevement(m, periode, ts)
                    if cree:
                        resume["sms_crees"] += 1
                    resume["echecs"].append({"matricule": m["matricule"], "motif": "insuffisance du disponible", "sms_cree": cree})
                else:
                    resume["erreurs"].append({"matricule": m["matricule"], "erreur": e.message})
                    anomalie_creer("prelevement_erreur", "membre", m["id"],
                                   "Prélèvement %s de %s en erreur : %s" % (periode, m["matricule"], e.message), ts)
        qr("INSERT INTO jobs_prelevement (periode, execute_le, acteur_id, resume) VALUES (?,?,?,?)",
           periode, iso(ts), acteur_id, json_compact(resume))
        audit(acteur_id, "prelevement_execute", "periode", None,
              {"periode": periode, "debits": len(resume["debits"]), "echecs": len(resume["echecs"])}, None, ts)
        return resume
    return transaction(_)


# ---------------------------------------------------------------------------
# Corrections : contrepassation traçable, jamais de suppression (T14, §6)
# ---------------------------------------------------------------------------
def annuler_cotisation(cotisation_id, motif, acteur_id, ts=None):
    def _():
        cot = q1("SELECT * FROM cotisations WHERE id=?", cotisation_id)
        if not cot:
            raise err(404, "COTISATION_INTROUVABLE", "Cotisation introuvable.")
        if cot["statut"] != "reglee" or q1("SELECT id FROM ecritures WHERE annule_id=?", cot["ecriture_id"]):
            raise err(409, "DEJA_ANNULEE", "Cette cotisation est déjà annulée.")
        lignes_o = qa("SELECT l.*, c.code AS code FROM lignes l JOIN comptes c ON c.id=l.compte_id WHERE l.ecriture_id=?",
                      cot["ecriture_id"])
        for l in lignes_o:
            if l["code"].startswith("MEM:"):
                futur = solde(l["compte_id"]) + l["debit_cents"] - l["credit_cents"]
                if futur < 0:
                    raise err(409, "SOLDE_NEGATIF",
                              "La contrepassation rendrait un compartiment membre négatif (%s) — AIP déjà retirée ? "
                              "Traitement à définir (décision ouverte, §11)." % l["code"])
            if l["code"] == "FONDS_VAD":
                if solde("FONDS_VAD") - l["credit_cents"] + l["debit_cents"] < 0:
                    raise err(409, "FONDS_NEGATIF", "La contrepassation rendrait les fonds nets VAD négatifs — traitement à définir.")
        inv = [{"compte": l["code"], "debit": l["credit_cents"], "credit": l["debit_cents"]} for l in lignes_o]
        ec = ecrire("annulation_cotisation", inv, ref_id=cotisation_id, annule_id=cot["ecriture_id"],
                    memo="Contrepassation de l'écriture #%d — cotisation #%d : %s" % (cot["ecriture_id"], cotisation_id, motif), ts=ts)
        qr("UPDATE cotisations SET statut='annulee', motif_annulation=? WHERE id=?", motif, cotisation_id)
        qr_mod("UPDATE droits_aip SET statut='annule' WHERE cotisation_id=? AND statut IN ('attente','disponible')", cotisation_id)
        for l in lignes_o:
            if l["code"].startswith("TRESO:") and solde(l["code"]) < 0:
                anomalie_creer("tresorerie_negative", "compte", None,
                               "Trésorerie %s négative après contrepassation — fonds potentiellement déjà décaissés, à rapprocher." % l["code"], ts)
        audit(acteur_id, "annulation_cotisation", "cotisation", cotisation_id,
              {"motif": motif, "ecriture_contrepassation": ec}, None, ts)
        return {"annulee": True, "ecriture_contrepassation": ec}
    return transaction(_)


# ---------------------------------------------------------------------------
# Adhésion, invitations, parrainage (§3, décision ouverte n°3)
# ---------------------------------------------------------------------------
def prochain_matricule():
    n = q1("SELECT COALESCE(MAX(CAST(SUBSTR(matricule,5) AS INTEGER)),0) AS mx FROM membres WHERE matricule LIKE 'VAD-%'")["mx"]
    return "VAD-%04d" % ((n or 0) + 1)


def creer_invitation(parrain_id, ts=None):
    def _():
        m = q1("SELECT * FROM membres WHERE id=? AND statut='actif'", parrain_id)
        if not m:
            raise err(403, "MEMBRE_INACTIF", "Invitations réservées aux membres actifs.")
        jours = param_int("invitation_validite_jours", 7)
        expire = datetime.datetime.fromtimestamp(ts or __import__("time").time(), datetime.timezone.utc) + datetime.timedelta(days=jours)
        for _essai in range(6):
            code = code_invitation()
            if not q1("SELECT id FROM invitations WHERE code=?", code):
                break
        iid = qr("INSERT INTO invitations (code, parrain_id, cree_le, expire_le) VALUES (?,?,?,?)",
                 code, parrain_id, iso(ts), expire.isoformat().replace("+00:00", "Z"))
        audit(parrain_id, "invitation_creee", "invitation", iid, {"code": code}, None, ts)
        return q1("SELECT * FROM invitations WHERE id=?", iid)
    return transaction(_)


def inscrire(code, nom, prenom, telephone, mot_de_passe, ts=None, ip=None):
    def _():
        c = str(code or "").strip().upper()
        inv = q1("SELECT * FROM invitations WHERE UPPER(code)=? AND utilise_par IS NULL", c) if c else None
        if not inv:
            raise err(400, "CODE_INVALIDE", "Code d'invitation inconnu ou déjà utilisé.")
        expire = datetime.datetime.fromisoformat(inv["expire_le"].replace("Z", "+00:00"))
        now = datetime.datetime.fromtimestamp(ts or __import__("time").time(), datetime.timezone.utc)
        if expire < now:
            raise err(400, "CODE_EXPIRE", "Ce code d'invitation a expiré.")
        if not str(nom or "").strip() or not str(prenom or "").strip():
            raise err(400, "CHAMPS_REQUIS", "Nom et prénom requis.")
        tel = norm_telephone(telephone)
        if not tel:
            raise err(400, "TELEPHONE_INVALIDE", "Numéro de téléphone invalide.")
        if q1("SELECT id FROM membres WHERE telephone=?", tel):
            raise err(409, "TELEPHONE_EXISTANT", "Ce numéro est déjà inscrit.")
        if len(str(mot_de_passe or "")) < 8:
            raise err(400, "MOT_DE_PASSE_COURT", "Mot de passe : 8 caractères minimum.")
        parrain = q1("SELECT * FROM membres WHERE id=? AND statut='actif'", inv["parrain_id"])
        if not parrain:
            raise err(400, "PARRAIN_INACTIF", "Le parrain associé à ce code n'est pas actif.")
        p = parties_lagos(ts)
        mid = qr("INSERT INTO membres (matricule, nom, prenom, telephone, mot_de_passe, role, statut, mois_adhesion, numero_retrait, cree_le) "
                 "VALUES (?,?,?,?,?,'membre','actif',?,?,?)", prochain_matricule(), nom.strip(), prenom.strip(), tel,
                 hash_mdp(mot_de_passe), p["periode"], tel, iso(ts))
        qr("INSERT INTO affiliations (filleul_id, parrain_id, debut, source) VALUES (?,?,?,?)", mid, parrain["id"], iso(ts), "invitation")
        qr("UPDATE invitations SET utilise_par=?, utilise_le=? WHERE id=?", mid, iso(ts), inv["id"])
        audit(mid, "inscription", "membre", mid, {"parrain": parrain["matricule"]}, ip, ts)
        return q1("SELECT * FROM membres WHERE id=?", mid)
    return transaction(_)


def admin_creer_membre(nom, prenom, telephone, mot_de_passe, parrain_id, role, acteur_id, ts=None):
    def _():
        if role not in ("membre", "gestionnaire", "finance", "audit"):
            raise err(400, "ROLE_INVALIDE", "Rôle invalide.")
        tel = norm_telephone(telephone)
        if not tel:
            raise err(400, "TELEPHONE_INVALIDE", "Numéro de téléphone invalide.")
        if q1("SELECT id FROM membres WHERE telephone=?", tel):
            raise err(409, "TELEPHONE_EXISTANT", "Ce numéro est déjà inscrit.")
        if len(str(mot_de_passe or "")) < 8:
            raise err(400, "MOT_DE_PASSE_COURT", "Mot de passe : 8 caractères minimum.")
        parrain = None
        if parrain_id:
            parrain = q1("SELECT * FROM membres WHERE id=? AND statut='actif'", parrain_id)
            if not parrain or parrain["role"] != "membre":
                raise err(400, "PARRAIN_INVALIDE", "Parrain invalide.")
        p = parties_lagos(ts)
        mid = qr("INSERT INTO membres (matricule, nom, prenom, telephone, mot_de_passe, role, statut, mois_adhesion, numero_retrait, mfa_secret, cree_le) "
                 "VALUES (?,?,?,?,?,?,?,?,?,?,?)", prochain_matricule(), nom.strip(), prenom.strip(), tel, hash_mdp(mot_de_passe),
                 role, "actif", p["periode"], tel, secret_mfa() if role != "membre" else None, iso(ts))
        if parrain:
            qr("INSERT INTO affiliations (filleul_id, parrain_id, debut, source) VALUES (?,?,?,?)", mid, parrain["id"], iso(ts), "admin")
        audit(acteur_id, "membre_cree", "membre", mid, {"role": role, "parrain": parrain["matricule"] if parrain else None,
             "sans_parrain": not parrain}, None, ts)
        return q1("SELECT * FROM membres WHERE id=?", mid)
    return transaction(_)


def _descendants(mid):
    vus = set()
    front = [mid]
    while front:
        rows = qa("SELECT filleul_id FROM affiliations WHERE parrain_id IN (%s) AND fin IS NULL" % ",".join("?" * len(front)), *front)
        suiv = [r["filleul_id"] for r in rows if r["filleul_id"] not in vus]
        vus.update(suiv)
        front = suiv
    return vus


def changer_parrain(filleul_id, nouveau_parrain_id, acteur_id, ts=None):
    def _():
        f = q1("SELECT * FROM membres WHERE id=?", filleul_id)
        if not f:
            raise err(404, "MEMBRE_INTROUVABLE", "Membre introuvable.")
        if nouveau_parrain_id == filleul_id:
            raise err(400, "AUTO_PARRAINAGE", "L'auto-parrainage est interdit (§3).")
        np = q1("SELECT * FROM membres WHERE id=? AND statut='actif'", nouveau_parrain_id)
        if not np or np["role"] != "membre":
            raise err(400, "PARRAIN_INVALIDE", "Nouveau parrain invalide.")
        if nouveau_parrain_id in _descendants(filleul_id):
            raise err(400, "CYCLE_PARRAINAGE", "Interdit : ce membre est dans la descendance du filleul (cycles exclus, §3).")
        cur = q1("SELECT * FROM affiliations WHERE filleul_id=? AND fin IS NULL", filleul_id)
        if cur:
            qr("UPDATE affiliations SET fin=? WHERE id=?", iso(ts), cur["id"])
        qr("INSERT INTO affiliations (filleul_id, parrain_id, debut, source) VALUES (?,?,?,?)", filleul_id, nouveau_parrain_id, iso(ts), "admin")
        audit(acteur_id, "parrain_change", "membre", filleul_id,
              {"ancien": cur["parrain_id"] if cur else None, "nouveau": nouveau_parrain_id}, None, ts)
        return {"parrain_id": nouveau_parrain_id}
    return transaction(_)


def changer_statut_membre(membre_id, statut, acteur_id, ts=None):
    def _():
        m = q1("SELECT * FROM membres WHERE id=?", membre_id)
        if not m:
            raise err(404, "MEMBRE_INTROUVABLE", "Membre introuvable.")
        if statut not in ("actif", "suspendu"):
            raise err(400, "STATUT_INVALIDE", "Statut invalide.")
        if m["statut"] == statut:
            return {"statut": statut, "inchangé": True}
        qr("UPDATE membres SET statut=? WHERE id=?", statut, membre_id)
        audit(acteur_id, "membre_statut", "membre", membre_id, {"de": m["statut"], "vers": statut}, None, ts)
        deblocages = []
        if statut == "actif":
            deblocages = debloquer_aip_parrain(membre_id, ts, interne=True)
        return {"statut": statut, "deblocages": deblocages}
    return transaction(_)


# ---------------------------------------------------------------------------
# Consentement au prélèvement (R07) — versionné avec preuve et horodatage
# ---------------------------------------------------------------------------
def consentement_enregistrer(membre_id, actif, contexte, ts=None, ip=None):
    def _():
        cid = qr("INSERT INTO consentements (membre_id, actif, horodatage, contexte) VALUES (?,?,?,?)",
                 membre_id, 1 if actif else 0, iso(ts), contexte or "")
        audit(membre_id, "consentement", "consentement", cid, {"actif": bool(actif)}, ip, ts)
        return {"actif": bool(actif), "horodatage": iso(ts), "id": cid}
    return transaction(_)


def consentement_actuel(membre_id):
    cons = q1("SELECT * FROM consentements WHERE membre_id=? ORDER BY id DESC LIMIT 1", membre_id)
    return {"actif": bool(cons["actif"]) if cons else False,
            "horodatage": cons["horodatage"] if cons else None,
            "historique": [dict(x) for x in qa("SELECT id, actif, horodatage, contexte FROM consentements WHERE membre_id=? ORDER BY id DESC LIMIT 10", membre_id)]}


def changer_numero_retrait(membre_id, numero, ts=None, ip=None):
    def _():
        tel = norm_telephone(numero)
        if not tel:
            raise err(400, "TELEPHONE_INVALIDE", "Numéro de retrait invalide.")
        qr("UPDATE membres SET numero_retrait=? WHERE id=?", tel, membre_id)
        audit(membre_id, "numero_retrait_change", "membre", membre_id, {"numero": tel}, ip, ts)
        return {"numero_retrait": tel}
    return transaction(_)


def changer_mdp(membre_id, ancien, nouveau, ts=None, ip=None):
    def _():
        m = q1("SELECT * FROM membres WHERE id=?", membre_id)
        if not m or not mdp_valide(ancien or "", m["mot_de_passe"]):
            raise err(401, "IDENTIFIANTS_INVALIDES", "Ancien mot de passe incorrect.")
        if len(str(nouveau or "")) < 8:
            raise err(400, "MOT_DE_PASSE_COURT", "Nouveau mot de passe : 8 caractères minimum.")
        qr("UPDATE membres SET mot_de_passe=? WHERE id=?", hash_mdp(nouveau), membre_id)
        audit(membre_id, "mot_de_passe_change", "membre", membre_id, {}, ip, ts)
        return {"ok": True}
    return transaction(_)


# ---------------------------------------------------------------------------
# Rapprochement prestataires et file d'anomalies (§4, §8)
# ---------------------------------------------------------------------------
def rapprochement_enregistrer(prestataire, releve_cents, acteur_id, ts=None):
    def _():
        if prestataire not in PRESTATAIRES:
            raise err(400, "PRESTATAIRE_INCONNU", "Prestataire inconnu.")
        gl = solde("TRESO:%s" % prestataire.upper())
        ecart = int(releve_cents) - gl
        rid = qr("INSERT INTO rapprochements (prestataire, periode, solde_livre_cents, releve_cents, ecart_cents, conforme, cree_par, cree_le) "
                 "VALUES (?,?,?,?,?,?,?,?)", prestataire, parties_lagos(ts)["periode"], gl, int(releve_cents), ecart,
                 1 if ecart == 0 else 0, acteur_id, iso(ts))
        if ecart != 0:
            anomalie_creer("ecart_rapprochement", "rapprochement", rid,
                           "Écart de rapprochement %s : grand livre %s vs relevé prestataire %s (écart %s)."
                           % (prestataire, fmt_usd(gl), fmt_usd(releve_cents), fmt_usd(ecart)), ts)
        audit(acteur_id, "rapprochement", "rapprochement", rid,
              {"prestataire": prestataire, "ecart_cents": ecart}, None, ts)
        return {"prestataire": prestataire, "solde_livre_cents": gl, "releve_cents": int(releve_cents),
                "ecart_cents": ecart, "conforme": ecart == 0}
    return transaction(_)


def analyser_paiements_en_souffrance(acteur_id, ts=None):
    def _():
        limite = (ts or __import__("time").time()) - 30 * 60
        n = 0
        for pa in qa("SELECT id, reference, cree_le FROM paiements WHERE statut='en_cours'"):
            cree = datetime.datetime.fromisoformat(pa["cree_le"].replace("Z", "+00:00")).timestamp()
            if cree < limite:
                if qr_mod("UPDATE paiements SET statut='a_rapprocher', maj_le=? WHERE id=? AND statut='en_cours'", iso(ts), pa["id"]):
                    anomalie_creer("paiement_en_souffrance", "paiement", pa["id"],
                                   "Paiement %s sans confirmation du prestataire depuis plus de 30 minutes — mis à rapprocher." % pa["reference"], ts)
                    n += 1
        audit(acteur_id, "analyse_souffrance", None, None, {"mises_a_rapprocher": n}, None, ts)
        return {"mises_a_rapprocher": n}
    return transaction(_)


def resoudre_anomalie(anomalie_id, note, acteur_id, ts=None):
    def _():
        a = q1("SELECT * FROM anomalies WHERE id=?", anomalie_id)
        if not a:
            raise err(404, "ANOMALIE_INTROUVABLE", "Anomalie introuvable.")
        if a["statut"] != "ouverte":
            raise err(409, "DEJA_RESOLUE", "Anomalie déjà résolue.")
        qr_mod("UPDATE anomalies SET statut='resolue', resolution='manuelle', note_resolution=?, resolue_par=?, resolue_le=? WHERE id=?",
               note or "", acteur_id, iso(ts), anomalie_id)
        audit(acteur_id, "anomalie_resolue", "anomalie", anomalie_id, {"note": note}, None, ts)
        return {"resolue": True}
    return transaction(_)


def action_anomalie(anomalie_id, action, acteur_id, ts=None):
    """Résolutions structurées des cas en compte d'attente (§5 : décision VAD requise)."""
    def _():
        a = q1("SELECT * FROM anomalies WHERE id=?", anomalie_id)
        if not a:
            raise err(404, "ANOMALIE_INTROUVABLE", "Anomalie introuvable.")
        if a["statut"] != "ouverte":
            raise err(409, "DEJA_RESOLUE", "Anomalie déjà résolue.")
        if a["type"] == "paiement_mois_deja_paye" and action in ("rembourser", "convertir_depot"):
            lignes = qa("SELECT l.*, c.code AS code FROM lignes l JOIN comptes c ON c.id=l.compte_id WHERE l.ecriture_id=?", a["ref_id"])
            montant = next(l["credit_cents"] for l in lignes if l["code"] == "ATTENTE_PAIEMENTS")
            treso = next(l["code"] for l in lignes if l["code"].startswith("TRESO:"))
            if action == "rembourser":
                ec = ecrire("remboursement",
                            [{"compte": "ATTENTE_PAIEMENTS", "debit": montant}, {"compte": treso, "credit": montant}],
                            ref_id=a["id"], memo="Remboursement au prestataire — anomalie #%d" % a["id"], ts=ts)
                texte = "remboursé au prestataire"
            else:
                ref_id_paiement = q1("SELECT ref_id FROM ecritures WHERE id=?", a["ref_id"])["ref_id"]
                pa = q1("SELECT * FROM paiements WHERE id=?", ref_id_paiement)
                ec = ecrire("conversion_depot",
                            [{"compte": "ATTENTE_PAIEMENTS", "debit": montant}, {"compte": mem(pa["membre_id"], "DISPO"), "credit": montant}],
                            ref_id=a["id"], memo="Conversion en dépôt sur décision admin — anomalie #%d" % a["id"], ts=ts)
                texte = "converti en dépôt du membre"
            qr_mod("UPDATE anomalies SET statut='resolue', resolution=?, resolue_par=?, resolue_le=? WHERE id=?", action, acteur_id, iso(ts), anomalie_id)
            audit(acteur_id, "anomalie_resolue", "anomalie", anomalie_id, {"action": action, "montant_cents": montant}, None, ts)
            return {"resolue": True, "action": action, "montant_cents": montant, "resultat": texte}
        if a["type"] == "aip_sans_parrain" and action == "transferer_fonds_vad":
            cot = q1("SELECT * FROM cotisations WHERE id=?", a["ref_id"])
            if not cot:
                raise err(409, "INCOHERENCE", "Cotisation liée introuvable.")
            aip = arrondi_aip(cot["montant_cents"], cot["taux_aip_bp"])
            if solde("AIP_SANS_PARRAIN") < aip:
                raise err(409, "INCOHERENCE", "Compte d'attente insuffisant pour ce transfert.")
            ec = ecrire("transfert_sans_parrain",
                        [{"compte": "AIP_SANS_PARRAIN", "debit": aip}, {"compte": "FONDS_VAD", "credit": aip}],
                        ref_id=a["id"], memo="Transfert provisoire vers fonds VAD — anomalie #%d (décision VAD requise)" % a["id"], ts=ts)
            qr_mod("UPDATE anomalies SET statut='resolue', resolution='transferer_fonds_vad', note_resolution=?, resolue_par=?, resolue_le=? WHERE id=?",
                   "Provisoire — décision ouverte n°3 en attente", acteur_id, iso(ts), anomalie_id)
            audit(acteur_id, "anomalie_resolue", "anomalie", anomalie_id, {"action": action, "montant_cents": aip}, None, ts)
            return {"resolue": True, "action": action, "montant_cents": aip}
        raise err(400, "ACTION_NON_DISPONIBLE", "Action non disponible pour ce type d'anomalie.")
    return transaction(_)


# ---------------------------------------------------------------------------
# Reçus et projections publiques
# ---------------------------------------------------------------------------
def recu_cotisation(cotisation_id, user):
    cot = q1("SELECT c.*, m.matricule, m.nom, m.prenom FROM cotisations c JOIN membres m ON m.id=c.membre_id WHERE c.id=?", cotisation_id)
    if not cot:
        raise err(404, "COTISATION_INTROUVABLE", "Cotisation introuvable.")
    if user["role"] == "membre" and cot["membre_id"] != user["id"]:
        raise err(403, "ACCES_REFUSE", "Ce reçu n'appartient pas à votre compte.")
    aip = arrondi_aip(cot["montant_cents"], cot["taux_aip_bp"])
    pa = q1("SELECT reference, prestataire, reference_prestataire FROM paiements WHERE id=?", cot["paiement_id"]) if cot["paiement_id"] else None
    droit = q1("SELECT statut FROM droits_aip WHERE cotisation_id=?", cot["id"])
    return {"id": cot["id"], "periode": cot["periode"], "montant_cents": cot["montant_cents"],
            "taux_aip_bp": cot["taux_aip_bp"], "source": cot["source"], "statut": cot["statut"],
            "ventilation": {"vad_cents": cot["montant_cents"] - aip, "aip_cents": aip},
            "membre": {"matricule": cot["matricule"], "nom": cot["nom"], "prenom": cot["prenom"]},
            "paiement": dict(pa) if pa else None, "statut_aip": droit["statut"] if droit else None,
            "cree_le": cot["cree_le"],
            "note": "Reçu de démonstration — aucun encaissement réel n'a été effectué."}


def public_membre(m):
    return {"id": m["id"], "matricule": m["matricule"], "nom": m["nom"], "prenom": m["prenom"],
            "telephone": m["telephone"], "role": m["role"], "statut": m["statut"],
            "mois_adhesion": m["mois_adhesion"], "numero_retrait": m["numero_retrait"]}
