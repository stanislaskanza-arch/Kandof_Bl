# -*- coding: utf-8 -*-
"""Routes API — santé, authentification, espace membre, simulateur de démonstration."""
import datetime

from .core import (q1, qa, qr, param, param_int, iso, parties_lagos, err, transaction,
                   mdp_valide, norm_telephone, jeton, cents_depuis_texte)
from .router import route, limite, extraire_jeton
from . import logic
from .logic import (inscrire, creer_invitation, est_a_jour, echeancier, version_params_at,
                    payer_cotisation, creer_paiement_cotisation, creer_paiement_depot,
                    traiter_confirmation_paiement, traiter_echec_paiement, demander_retrait,
                    resoudre_retrait, consentement_enregistrer, consentement_actuel,
                    changer_numero_retrait, changer_mdp, recu_cotisation, public_membre,
                    PRESTATAIRES)
from .ledger import solde_membre
from .core import code_totp  # réexport pratique


def _ouvrir_session(membre_id):
    token = jeton()
    exp = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=12)).isoformat().replace("+00:00", "Z")

    def _():
        qr("INSERT INTO sessions (token, membre_id, cree_le, expire_le) VALUES (?,?,?,?)", token, membre_id, iso(), exp)
    transaction(_)
    return token


def _paiement_public(pa):
    return {"id": pa["id"], "genre": pa["genre"], "reference": pa["reference"], "periode": pa["periode"],
            "montant_cents": pa["montant_cents"], "prestataire": pa["prestataire"], "statut": pa["statut"],
            "cree_le": pa["cree_le"], "maj_le": pa["maj_le"]}


# ---------------------------------------------------------------------------
# Santé et authentification (§8 : comptes individuels, MFA admin, anti-marteau)
# ---------------------------------------------------------------------------
@route("GET", "/api/health")
def _health(ctx):
    return {"ok": True, "app": "Kandof_Bl — Plateforme VAD", "version": "0.1.0-démo",
            "periode_courante": parties_lagos()["periode"]}


@route("POST", "/api/auth/inscription")
def _inscription(ctx):
    c = ctx["corps"]
    m = inscrire(c.get("code"), c.get("nom"), c.get("prenom"), c.get("telephone"), c.get("mot_de_passe"), ip=ctx["ip"])
    return {"token": _ouvrir_session(m["id"]), "membre": public_membre(m)}


@route("POST", "/api/auth/connexion")
def _connexion(ctx):
    ip = ctx["ip"]
    if not limite("login|" + str(ip), 12, 300):
        raise err(429, "TROP_DE_TENTATIVES", "Trop de tentatives. Réessayez dans quelques minutes.")
    c = ctx["corps"]
    ident = str(c.get("identifiant") or "").strip()
    m = None
    tel = norm_telephone(ident)
    if tel:
        m = q1("SELECT * FROM membres WHERE telephone=?", tel)
    if not m and ident:
        m = q1("SELECT * FROM membres WHERE UPPER(matricule)=?", ident.upper())
    if not m or not mdp_valide(c.get("mot_de_passe") or "", m["mot_de_passe"]):
        logic.audit(m["id"] if m else None, "connexion_echec", "membre", m["id"] if m else None, {}, ip)
        raise err(401, "IDENTIFIANTS_INVALIDES", "Identifiants invalides.")
    if m["statut"] != "actif":
        raise err(403, "COMPTE_SUSPENDU", "Compte suspendu : contactez l'administration VAD.")
    if m["role"] != "membre":
        if not c.get("code_mfa"):
            raise err(401, "CODE_MFA_REQUIS", "Second facteur (code MFA) requis pour les comptes d'administration.")
        from .core import totp_valide
        if not m["mfa_secret"] or not totp_valide(m["mfa_secret"], c.get("code_mfa")):
            logic.audit(m["id"], "connexion_mfa_echec", "membre", m["id"], {}, ip)
            raise err(401, "CODE_MFA_INVALIDE", "Code MFA invalide ou expiré.")
    token = _ouvrir_session(m["id"])
    logic.audit(m["id"], "connexion", "membre", m["id"], {}, ip)
    return {"token": token, "membre": public_membre(m)}


@route("POST", "/api/auth/deconnexion", {"auth": True})
def _deconnexion(ctx):
    t = extraire_jeton(ctx["headers"])
    if t:
        qr("DELETE FROM sessions WHERE token=?", t)
    return {"deconnecte": True}


@route("GET", "/api/auth/session", {"auth": True})
def _session(ctx):
    return {"membre": public_membre(ctx["user"])}


@route("GET", "/api/auth/assistance-mfa")
def _assistance_mfa(ctx):
    """Panneau de démonstration uniquement — NE JAMAIS activer en production."""
    if param("mfa_demo_assistance", "non") != "oui":
        raise err(404, "DESACTIVE", "Assistance MFA désactivée.")
    rows = qa("SELECT matricule, role, mfa_secret FROM membres WHERE role!='membre' AND statut='actif' ORDER BY id")
    import time as _t
    return {"demo": True, "codes": [{"matricule": r["matricule"], "role": r["role"],
                                     "code": code_totp(r["mfa_secret"])} for r in rows if r["mfa_secret"]]}


# ---------------------------------------------------------------------------
# Espace membre
# ---------------------------------------------------------------------------
@route("GET", "/api/me", {"auth": True})
def _me(ctx):
    u = ctx["user"]
    p = parties_lagos()
    v = version_params_at()
    prochaine = q1("SELECT version, montant_cents, taux_aip_bp, date_effet, decision FROM parametres_ag "
                   "WHERE date_effet > ? ORDER BY date_effet ASC LIMIT 1", p["date"])
    aj = est_a_jour(u["id"])
    return {
        "membre": public_membre(u),
        "periode_courante": p["periode"],
        "portefeuille": {"disponible": solde_membre(u["id"], "DISPO"),
                         "reserve": solde_membre(u["id"], "RESERVE"),
                         "aip_attente": solde_membre(u["id"], "AIP_ATTENTE")},
        "cotisations": [dict(r) for r in qa("SELECT id, periode, montant_cents, taux_aip_bp, source, statut, cree_le "
                                            "FROM cotisations WHERE membre_id=? ORDER BY periode DESC", u["id"])],
        "a_jour": aj,
        "echeancier": echeancier(u["id"]),
        "params": {"version": v["version"], "montant_cents": v["montant_cents"], "taux_aip_bp": v["taux_aip_bp"],
                   "date_effet": v["date_effet"], "decision": v["decision"],
                   "prochaine": dict(prochaine) if prochaine else None},
        "consentement": consentement_actuel(u["id"]),
        "prelevement_jour": 25,
        "regles": {"retrait_min_cents": param_int("retrait_min_cents", 100),
                   "retrait_max_cents": param_int("retrait_max_cents", 50000),
                   "retrait_plafond_jour_cents": param_int("retrait_plafond_jour_cents", 50000),
                   "retrait_frais_bp": param_int("retrait_frais_bp", 0),
                   "depot_autorise": param("depot_autorise", "oui") == "oui",
                   "depot_min_cents": param_int("depot_min_cents", 100),
                   "depot_max_cents": param_int("depot_max_cents", 50000),
                   "invitation_validite_jours": param_int("invitation_validite_jours", 7),
                   "prestataires": PRESTATAIRES, "regle_a_jour": aj["regle"]},
        "mode_demo": param("mode_demo", "non") == "oui",
    }


@route("GET", "/api/me/aip", {"auth": True})
def _me_aip(ctx):
    u = ctx["user"]
    droits = [dict(r) for r in qa(
        "SELECT d.id, d.montant_cents, d.taux_bp, d.statut, d.motif, d.cree_le, d.debloque_le, c.periode, "
        "m.matricule AS filleul_matricule, m.prenom AS filleul_prenom "
        "FROM droits_aip d JOIN cotisations c ON c.id=d.cotisation_id JOIN membres m ON m.id=d.filleul_id "
        "WHERE d.parrain_id=? ORDER BY d.id DESC", u["id"])]
    return {"droits": droits,
            "resume": {"disponible_cents": sum(d["montant_cents"] for d in droits if d["statut"] == "disponible"),
                       "attente_cents": sum(d["montant_cents"] for d in droits if d["statut"] == "attente")},
            "ma_regularite": est_a_jour(u["id"]),
            "note": "Informations filleuls limitées au nécessaire (prénom + matricule). AIP = part initiale sur la cotisation "
                    "effectivement payée par le filleul direct (R02) — pas une aide supplémentaire."}


@route("GET", "/api/me/paiements", {"auth": True})
def _me_paiements(ctx):
    return {"paiements": [dict(r) for r in qa(
        "SELECT id, genre, prestataire, reference, periode, montant_cents, statut, cree_le, maj_le "
        "FROM paiements WHERE membre_id=? ORDER BY id DESC LIMIT 100", ctx["user"]["id"])]}


@route("GET", "/api/me/retraits", {"auth": True})
def _me_retraits(ctx):
    return {"retraits": [dict(r) for r in qa(
        "SELECT id, montant_cents, frais_cents, prestataire, destinataire, statut, reference_prestataire, cree_le, maj_le "
        "FROM retraits WHERE membre_id=? ORDER BY id DESC LIMIT 100", ctx["user"]["id"])]}


@route("GET", "/api/me/notifications", {"auth": True})
def _me_notifications(ctx):
    return {"sms": [dict(r) for r in qa(
        "SELECT id, type, message, statut, valide, cree_le, envoye_le FROM sms WHERE membre_id=? "
        "ORDER BY id DESC LIMIT 100", ctx["user"]["id"])]}


@route("GET", "/api/me/invitations", {"auth": True})
def _me_invitations(ctx):
    return {"invitations": [dict(r) for r in qa(
        "SELECT id, code, utilise_par, utilise_le, cree_le, expire_le FROM invitations WHERE parrain_id=? "
        "ORDER BY id DESC LIMIT 50", ctx["user"]["id"])]}


@route("POST", "/api/me/invitations", {"auth": True})
def _creer_invitation(ctx):
    return {"invitation": dict(creer_invitation(ctx["user"]["id"]))}


@route("POST", "/api/me/cotisations", {"auth": True})
def _cotiser(ctx):
    u = ctx["user"]
    c = ctx["corps"]
    periode = c.get("periode")
    source = c.get("source")
    if source == "portefeuille":
        r = payer_cotisation(u["id"], periode, "portefeuille", acteur_id=u["id"], ip=ctx["ip"])
        return {"recu": recu_cotisation(r["cotisation_id"], ctx["user"])}
    if source == "mobile_money":
        tel = norm_telephone(c.get("telephone") or u["telephone"])
        if not tel:
            raise err(400, "TELEPHONE_INVALIDE", "Numéro mobile money invalide.")
        pa = creer_paiement_cotisation(u["id"], periode, c.get("prestataire"), tel, acteur_id=u["id"], ip=ctx["ip"])
        return {"paiement": _paiement_public(pa), "montant_cents": version_params_at()["montant_cents"],
                "message": "Demande de paiement %s enregistrée — confirmation du prestataire attendue (simulation)." % pa["reference"]}
    raise err(400, "SOURCE_INVALIDE", "Source de paiement invalide (mobile money ou portefeuille, R06).")


@route("POST", "/api/me/depots", {"auth": True})
def _depot(ctx):
    u = ctx["user"]
    c = ctx["corps"]
    montant = c.get("montant_cents")
    if isinstance(montant, str):
        montant = cents_depuis_texte(montant)
    pa = creer_paiement_depot(u["id"], montant, c.get("prestataire"), u["telephone"], acteur_id=u["id"], ip=ctx["ip"])
    return {"paiement": _paiement_public(pa)}


@route("POST", "/api/me/prelevement", {"auth": True})
def _consentement(ctx):
    c = ctx["corps"]
    actif = bool(c.get("actif"))
    contexte = ("Consentement au prélèvement mensuel du 25 (R07) : montant du mois, jour 25, règle d'insuffisance (R08) "
                "présentées. Autorisation révocable à tout moment."
                if actif else "Révocation du consentement au prélèvement mensuel (R07) — horodatage conservé.")
    return consentement_enregistrer(ctx["user"]["id"], actif, contexte, ip=ctx["ip"])


@route("POST", "/api/me/retraits", {"auth": True})
def _retrait(ctx):
    c = ctx["corps"]
    montant = c.get("montant_cents")
    if isinstance(montant, str):
        montant = cents_depuis_texte(montant)
    r = demander_retrait(ctx["user"]["id"], montant, c.get("prestataire"), acteur_id=ctx["user"]["id"], ip=ctx["ip"])
    return {"retrait": dict(r)}


@route("POST", "/api/me/numero-retrait", {"auth": True})
def _numero_retrait(ctx):
    return changer_numero_retrait(ctx["user"]["id"], ctx["corps"].get("numero"), ip=ctx["ip"])


@route("POST", "/api/me/mot-de-passe", {"auth": True})
def _mdp(ctx):
    c = ctx["corps"]
    return changer_mdp(ctx["user"]["id"], c.get("ancien"), c.get("nouveau"), ip=ctx["ip"])


@route("GET", "/api/me/recu/cotisation/:id", {"auth": True})
def _recu(ctx):
    return {"recu": recu_cotisation(int(ctx["params"]["id"]), ctx["user"])}


# ---------------------------------------------------------------------------
# Simulateur de démonstration (mode_demo) — stand-in du prestataire côté membre
# ---------------------------------------------------------------------------
@route("POST", "/api/demo/paiements/:id/:action", {"auth": True})
def _demo_paiement(ctx):
    if param("mode_demo", "non") != "oui":
        raise err(404, "DESACTIVE", "Simulateur désactivé.")
    pid = int(ctx["params"]["id"])
    action = ctx["params"]["action"]
    pa = q1("SELECT * FROM paiements WHERE id=?", pid)
    if not pa:
        raise err(404, "PAIEMENT_INTROUVABLE", "Paiement introuvable.")
    if pa["membre_id"] != ctx["user"]["id"] and ctx["user"]["role"] == "membre":
        raise err(403, "ACCES_REFUSE", "Ce paiement ne vous appartient pas.")
    if action == "confirmer":
        return traiter_confirmation_paiement(pid, reference_prestataire=ref_alea_demo(pa["prestataire"]),
                                             payload={"canal": "simulation_membre"}, acteur_id=ctx["user"]["id"])
    if action == "echouer":
        return traiter_echec_paiement(pid, acteur_id=ctx["user"]["id"])
    if action == "doublon":
        return traiter_confirmation_paiement(pid, reference_prestataire="DOUBLON",
                                             payload={"canal": "simulation_rejeu"}, acteur_id=ctx["user"]["id"])
    raise err(400, "ACTION_INCONNUE", "Action inconnue.")


@route("POST", "/api/demo/retraits/:id/:action", {"auth": True})
def _demo_retrait(ctx):
    if param("mode_demo", "non") != "oui":
        raise err(404, "DESACTIVE", "Simulateur désactivé.")
    rid = int(ctx["params"]["id"])
    action = ctx["params"]["action"]
    r = q1("SELECT * FROM retraits WHERE id=?", rid)
    if not r:
        raise err(404, "RETRAIT_INTROUVABLE", "Retrait introuvable.")
    if r["membre_id"] != ctx["user"]["id"] and ctx["user"]["role"] == "membre":
        raise err(403, "ACCES_REFUSE", "Ce retrait ne vous appartient pas.")
    correspondance = {"confirmer": "confirmer", "echec": "echec", "inconnu": "inconnu"}
    if action not in correspondance:
        raise err(400, "ACTION_INCONNUE", "Action inconnue.")
    return resoudre_retrait(rid, correspondance[action], acteur_id=ctx["user"]["id"])


def ref_alea_demo(prestataire):
    from .core import ref_alea
    return ref_alea("MP-" + prestataire[:4].upper())
