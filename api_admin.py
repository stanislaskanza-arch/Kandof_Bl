# -*- coding: utf-8 -*-
"""Routes API — administration VAD (§4), sandbox prestataires, rapprochement, exports."""
import math

from .core import (q1, qa, param, param_int, err, iso, parties_lagos, date_lagos,
                   cents_depuis_texte, ref_alea)
from .router import route
from .logic import (version_params_at, est_a_jour, admin_creer_membre, changer_parrain,
                    changer_statut_membre, creer_decision_ag, set_param_sys, DEFS_PARAMS,
                    traiter_confirmation_paiement, traiter_echec_paiement, resoudre_retrait,
                    executer_prelevement, annuler_cotisation, rapprochement_enregistrer,
                    analyser_paiements_en_souffrance, resoudre_anomalie, action_anomalie,
                    public_membre, PRESTATAIRES)
from .ledger import solde, sommes_membres, equilibre_globale, totaux
from .core import fmt_usd

LECTURE = ["admin", "gestionnaire", "finance", "audit"]
GESTION = ["admin", "gestionnaire"]
FINANCE = ["admin", "finance"]
EXPORT = ["admin", "finance", "audit"]


# ---------------------------------------------------------------------------
# Synthèses financières (§6) — le solde brut chez un prestataire n'est pas un fonds net VAD
# ---------------------------------------------------------------------------
def _finances():
    sm = sommes_membres()
    dispo = sum(v.get("DISPO", 0) for v in sm.values())
    reserve = sum(v.get("RESERVE", 0) for v in sm.values())
    attente = sum(v.get("AIP_ATTENTE", 0) for v in sm.values())
    min_dispo = min([v.get("DISPO", 0) for v in sm.values()], default=0)
    return {"fonds_vad": solde("FONDS_VAD"),
            "dispo_membres_total": dispo, "reserve_total": reserve, "aip_attente_total": attente,
            "aip_sans_parrain": solde("AIP_SANS_PARRAIN"), "attente_paiements": solde("ATTENTE_PAIEMENTS"),
            "tresorerie": {p: solde("TRESO:%s" % p.upper()) for p in PRESTATAIRES},
            "min_dispo_membre": min_dispo,
            "totaux": totaux(), "equilibre": equilibre_globale(),
            "note": "Les fonds nets VAD excluent les droits membres (disponibles, réserves, AIP en attente) et les comptes d'attente."}


@route("GET", "/api/admin/overview", {"roles": LECTURE})
def _overview(ctx):
    p = parties_lagos()
    v = version_params_at()
    cot = q1("SELECT COUNT(*) AS n, COALESCE(SUM(montant_cents),0) AS t FROM cotisations WHERE periode=? AND statut='reglee'", p["periode"])
    sms_jour = sum(1 for r in qa("SELECT cree_le FROM sms")
                   if parties_lagos(_ts_de(r["cree_le"]))["date"] == p["date"])
    dernier = q1("SELECT * FROM jobs_prelevement ORDER BY id DESC LIMIT 1")
    return {"periode_courante": p["periode"], "date_du_jour": p["date"],
            "membres": {"total": q1("SELECT COUNT(*) AS n FROM membres WHERE role='membre'")["n"],
                        "actifs": q1("SELECT COUNT(*) AS n FROM membres WHERE role='membre' AND statut='actif'")["n"]},
            "cotisations_mois": {"nb": cot["n"], "total_cents": cot["t"]},
            "params": {"version": v["version"], "montant_cents": v["montant_cents"], "taux_aip_bp": v["taux_aip_bp"],
                       "date_effet": v["date_effet"], "decision": v["decision"]},
            "fonds": _finances(),
            "anomalies_ouvertes": q1("SELECT COUNT(*) AS n FROM anomalies WHERE statut='ouverte'")["n"],
            "sms_aujourdhui": sms_jour,
            "dernier_prelevement": dict(dernier) if dernier else None,
            "prochain_25": p["date"][:8] + "25"}


def _ts_de(z):
    import datetime
    return datetime.datetime.fromisoformat(z.replace("Z", "+00:00")).timestamp()


# ---------------------------------------------------------------------------
# Membres (§4)
# ---------------------------------------------------------------------------
@route("GET", "/api/admin/membres", {"roles": LECTURE})
def _membres(ctx):
    recherche = (ctx["qs"].get("q") or "").strip().lower()
    sm = sommes_membres()
    affs = {r["filleul_id"]: r["parrain_id"] for r in qa("SELECT filleul_id, parrain_id FROM affiliations WHERE fin IS NULL")}
    tous = qa("SELECT id, matricule, nom, prenom, telephone, role, statut, mois_adhesion, cree_le FROM membres ORDER BY id")
    noms = {m["id"]: m for m in tous}
    out = []
    for m in tous:
        if recherche and recherche not in "%s %s %s %s" % (m["matricule"], m["nom"], m["prenom"], m["telephone"]):
            continue
        pid = affs.get(m["id"])
        s = sm.get(m["id"], {})
        parrain = noms.get(pid) if pid else None
        out.append({"id": m["id"], "matricule": m["matricule"], "nom": m["nom"], "prenom": m["prenom"],
                    "telephone": m["telephone"], "role": m["role"], "statut": m["statut"],
                    "mois_adhesion": m["mois_adhesion"], "cree_le": m["cree_le"],
                    "parrain": {"matricule": parrain["matricule"], "prenom": parrain["prenom"], "nom": parrain["nom"]} if parrain else None,
                    "a_jour": est_a_jour(m["id"])["a_jour"],
                    "disponible": s.get("DISPO", 0), "reserve": s.get("RESERVE", 0), "aip_attente": s.get("AIP_ATTENTE", 0)})
    return {"membres": out}


@route("GET", "/api/admin/membres/:id", {"roles": LECTURE})
def _membre(ctx):
    mid = int(ctx["params"]["id"])
    m = q1("SELECT * FROM membres WHERE id=?", mid)
    if not m:
        raise err(404, "MEMBRE_INTROUVABLE", "Membre introuvable.")
    affs = qa("SELECT a.*, m.matricule AS parrain_matricule, m.prenom AS parrain_prenom, m.nom AS parrain_nom "
              "FROM affiliations a JOIN membres m ON m.id=a.parrain_id WHERE a.filleul_id=? ORDER BY a.id DESC", mid)
    return {"membre": public_membre(m),
            "portefeuille": {"disponible": solde("MEM:%d:DISPO" % mid), "reserve": solde("MEM:%d:RESERVE" % mid),
                             "aip_attente": solde("MEM:%d:AIP_ATTENTE" % mid)},
            "cotisations": [dict(r) for r in qa("SELECT id, periode, montant_cents, taux_aip_bp, source, statut, motif_annulation, cree_le FROM cotisations WHERE membre_id=? ORDER BY periode DESC", mid)],
            "paiements": [dict(r) for r in qa("SELECT id, genre, prestataire, reference, periode, montant_cents, statut, cree_le FROM paiements WHERE membre_id=? ORDER BY id DESC LIMIT 50", mid)],
            "retraits": [dict(r) for r in qa("SELECT id, montant_cents, frais_cents, prestataire, destinataire, statut, cree_le FROM retraits WHERE membre_id=? ORDER BY id DESC LIMIT 50", mid)],
            "consentements": [dict(r) for r in qa("SELECT id, actif, horodatage, contexte FROM consentements WHERE membre_id=? ORDER BY id DESC LIMIT 10", mid)],
            "droits_aip": [dict(r) for r in qa("SELECT d.*, c.periode FROM droits_aip d JOIN cotisations c ON c.id=d.cotisation_id WHERE d.parrain_id=? ORDER BY d.id DESC", mid)],
            "affiliations": [dict(r) for r in affs],
            "invitations": [dict(r) for r in qa("SELECT id, code, utilise_par, utilise_le, expire_le FROM invitations WHERE parrain_id=? ORDER BY id DESC LIMIT 20", mid)]}


@route("POST", "/api/admin/membres", {"roles": GESTION})
def _creer_membre(ctx):
    c = ctx["corps"]
    m = admin_creer_membre(c.get("nom"), c.get("prenom"), c.get("telephone"), c.get("mot_de_passe"),
                           c.get("parrain_id") or None, c.get("role") or "membre", ctx["user"]["id"])
    return {"membre": public_membre(m)}


@route("POST", "/api/admin/membres/:id/statut", {"roles": GESTION})
def _statut(ctx):
    return changer_statut_membre(int(ctx["params"]["id"]), ctx["corps"].get("statut"), ctx["user"]["id"])


@route("POST", "/api/admin/membres/:id/parrain", {"roles": GESTION})
def _parrain(ctx):
    corps = ctx["corps"]
    return changer_parrain(int(ctx["params"]["id"]), int(corps.get("parrain_id")), ctx["user"]["id"])


@route("POST", "/api/admin/cotisations/:id/annuler", {"roles": FINANCE})
def _annuler(ctx):
    return annuler_cotisation(int(ctx["params"]["id"]), ctx["corps"].get("motif") or "Correction", ctx["user"]["id"])


# ---------------------------------------------------------------------------
# Paramètres AG versionnés (R05) et paramètres système provisoires (§11)
# ---------------------------------------------------------------------------
@route("GET", "/api/admin/parametres-ag", {"roles": LECTURE})
def _params_ag(ctx):
    return {"versions": [dict(r) for r in qa("SELECT * FROM parametres_ag ORDER BY date_effet DESC, version DESC")],
            "actuelle_version": version_params_at()["version"], "date_du_jour": date_lagos()}


@route("POST", "/api/admin/parametres-ag", {"roles": FINANCE})
def _creer_ag(ctx):
    c = ctx["corps"]
    montant = c.get("montant_cents")
    if isinstance(montant, str):
        montant = cents_depuis_texte(montant)
    taux = c.get("taux_aip_bp")
    if isinstance(taux, str):
        taux = int(float(taux.replace(",", ".")))
    v = creer_decision_ag(int(montant or 0), int(taux or 0), c.get("date_effet"), c.get("decision"),
                          c.get("note"), ctx["user"]["id"])
    return {"version": dict(v)}


@route("GET", "/api/admin/parametres-systeme", {"roles": LECTURE})
def _params_sys(ctx):
    return {"params": [{"cle": k, "valeur": param(k, ""), "definition": v} for k, v in DEFS_PARAMS.items()]}


@route("POST", "/api/admin/parametres-systeme", {"roles": ["admin"]})
def _modif_param(ctx):
    return set_param_sys(ctx["corps"].get("cle"), ctx["corps"].get("valeur"), ctx["user"]["id"])


# ---------------------------------------------------------------------------
# Finances et grand livre (§6)
# ---------------------------------------------------------------------------
@route("GET", "/api/admin/finances", {"roles": LECTURE})
def _get_finances(ctx):
    return _finances()


@route("GET", "/api/admin/grand-livre", {"roles": LECTURE})
def _grand_livre(ctx):
    page = max(1, int(ctx["qs"].get("page", 1) or 1))
    ref = ctx["qs"].get("ref_type")
    where, args = ("WHERE ref_type=?", [ref]) if ref else ("", [])
    total = q1("SELECT COUNT(*) AS n FROM ecritures " + where, *args)["n"]
    entrees = qa("SELECT * FROM ecritures %s ORDER BY id DESC LIMIT 30 OFFSET %d" % (where, (page - 1) * 30), *args)
    ids = [e["id"] for e in entrees]
    par_ec = {}
    if ids:
        for l in qa("SELECT l.*, c.code, c.libelle, c.nature FROM lignes l JOIN comptes c ON c.id=l.compte_id "
                    "WHERE l.ecriture_id IN (%s) ORDER BY l.id" % ",".join("?" * len(ids)), *ids):
            par_ec.setdefault(l["ecriture_id"], []).append(
                {"code": l["code"], "libelle": l["libelle"], "nature": l["nature"],
                 "debit": l["debit_cents"], "credit": l["credit_cents"]})
    return {"entrees": [{"id": e["id"], "ref_type": e["ref_type"], "ref_id": e["ref_id"], "memo": e["memo"],
                         "annule_id": e["annule_id"], "cree_le": e["cree_le"], "lignes": par_ec.get(e["id"], []),
                         "equilibree": sum(x["debit"] for x in par_ec.get(e["id"], [])) == sum(x["credit"] for x in par_ec.get(e["id"], []))}
                        for e in entrees],
            "page": page, "pages": max(1, math.ceil(total / 30)), "total": total,
            "equilibre_globale": equilibre_globale(), "totaux": totaux()}


# ---------------------------------------------------------------------------
# Sandbox prestataires (paiements + retraits) — stand-in des intégrations réelles (§7)
# ---------------------------------------------------------------------------
@route("GET", "/api/admin/paiements", {"roles": LECTURE})
def _paiements(ctx):
    rows = qa("SELECT p.*, m.matricule, m.prenom, m.nom FROM paiements p JOIN membres m ON m.id=p.membre_id ORDER BY p.id DESC LIMIT 200")
    statut = ctx["qs"].get("statut")
    return {"paiements": [dict(r) for r in rows if not statut or r["statut"] == statut]}


@route("POST", "/api/sandbox/paiements/:id", {"roles": FINANCE})
def _sandbox_paiement(ctx):
    pid = int(ctx["params"]["id"])
    action = ctx["corps"].get("action")
    if action == "confirmer":
        return traiter_confirmation_paiement(pid, reference_prestataire=ref_alea("MPX"),
                                             payload={"canal": "sandbox_admin"}, acteur_id=ctx["user"]["id"])
    if action == "echouer":
        return traiter_echec_paiement(pid, acteur_id=ctx["user"]["id"])
    if action == "doublon":
        return traiter_confirmation_paiement(pid, reference_prestataire="DOUBLON",
                                             payload={"canal": "rejeu_sandbox"}, acteur_id=ctx["user"]["id"])
    raise err(400, "ACTION_INCONNUE", "Action inconnue (confirmer, echouer, doublon).")


@route("GET", "/api/admin/retraits", {"roles": LECTURE})
def _retraits(ctx):
    rows = qa("SELECT r.*, m.matricule, m.prenom, m.nom FROM retraits r JOIN membres m ON m.id=r.membre_id ORDER BY r.id DESC LIMIT 200")
    statut = ctx["qs"].get("statut")
    return {"retraits": [dict(r) for r in rows if not statut or r["statut"] == statut]}


@route("POST", "/api/sandbox/retraits/:id", {"roles": FINANCE})
def _sandbox_retrait(ctx):
    rid = int(ctx["params"]["id"])
    action = ctx["corps"].get("action")
    correspondance = {"confirmer": "confirmer", "echec": "echec", "inconnu": "inconnu", "succes_tardif": "succes_tardif"}
    if action not in correspondance:
        raise err(400, "ACTION_INCONNUE", "Action inconnue (confirmer, echec, inconnu, succes_tardif).")
    return resoudre_retrait(rid, correspondance[action], acteur_id=ctx["user"]["id"])


# ---------------------------------------------------------------------------
# Prélèvement du 25 (R07) — suivi des tâches (§4)
# ---------------------------------------------------------------------------
@route("POST", "/api/admin/prelevement", {"roles": FINANCE})
def _exec_prelevement(ctx):
    return executer_prelevement(ctx["corps"].get("periode"), ctx["user"]["id"])


@route("GET", "/api/admin/prelevement", {"roles": LECTURE})
def _get_prelevement(ctx):
    return {"executions": [dict(r) for r in qa("SELECT * FROM jobs_prelevement ORDER BY id DESC LIMIT 30")]}


# ---------------------------------------------------------------------------
# File d'anomalies (§4) et SMS (§9)
# ---------------------------------------------------------------------------
@route("GET", "/api/admin/anomalies", {"roles": LECTURE})
def _anomalies(ctx):
    statut = ctx["qs"].get("statut")
    rows = qa("SELECT * FROM anomalies ORDER BY id DESC LIMIT 200")
    return {"anomalies": [dict(r) for r in rows if not statut or r["statut"] == statut]}


@route("POST", "/api/admin/anomalies/:id/resoudre", {"roles": GESTION})
def _resoudre_anomalie(ctx):
    return resoudre_anomalie(int(ctx["params"]["id"]), ctx["corps"].get("note"), ctx["user"]["id"])


@route("POST", "/api/admin/anomalies/:id/action", {"roles": FINANCE})
def _action_anomalie(ctx):
    return action_anomalie(int(ctx["params"]["id"]), ctx["corps"].get("action"), ctx["user"]["id"])


@route("GET", "/api/admin/sms", {"roles": LECTURE})
def _sms(ctx):
    rows = qa("SELECT s.*, m.matricule, m.prenom, m.nom FROM sms s JOIN membres m ON m.id=s.membre_id ORDER BY s.id DESC LIMIT 200")
    return {"sms": [dict(r) for r in rows],
            "note": "Envoi simulé — aucun SMS réel. Ne jamais confondre échec de livraison et échec de paiement (§9)."}


@route("GET", "/api/admin/audit", {"roles": LECTURE})
def _audit(ctx):
    recherche = (ctx["qs"].get("q") or "").strip().lower()
    rows = qa("SELECT a.*, m.matricule FROM audit a LEFT JOIN membres m ON m.id=a.acteur_id ORDER BY a.id DESC LIMIT 300")
    out = []
    for r in rows:
        if recherche and recherche not in "%s %s %s" % (r["action"], r["objet_type"] or "", r["details"] or "").lower():
            continue
        out.append(dict(r))
    return {"journal": out}


# ---------------------------------------------------------------------------
# Rapprochement (§4, §8)
# ---------------------------------------------------------------------------
@route("POST", "/api/admin/rapprochement", {"roles": FINANCE})
def _rapprochement(ctx):
    c = ctx["corps"]
    releve = c.get("releve_cents")
    if isinstance(releve, str):
        releve = cents_depuis_texte(releve)
    return rapprochement_enregistrer(c.get("prestataire"), int(releve or 0), ctx["user"]["id"])


@route("GET", "/api/admin/rapprochements", {"roles": LECTURE})
def _rapprochements(ctx):
    return {"rapprochements": [dict(r) for r in qa("SELECT * FROM rapprochements ORDER BY id DESC LIMIT 100")],
            "soldes": {p: solde("TRESO:%s" % p.upper()) for p in PRESTATAIRES}}


@route("POST", "/api/admin/paiements/souffrance", {"roles": FINANCE})
def _souffrance(ctx):
    return analyser_paiements_en_souffrance(ctx["user"]["id"])


# ---------------------------------------------------------------------------
# Exports CSV (§4 : exports de rapprochement et de cotisations)
# ---------------------------------------------------------------------------
@route("GET", "/api/admin/export/:nom", {"roles": EXPORT})
def _export(ctx):
    nom = ctx["params"]["nom"]
    if nom == "cotisations.csv":
        lignes = ["matricule;nom;prenom;periode;montant_usd;taux_aip_pct;source;statut;cree_le"]
        for r in qa("SELECT c.*, m.matricule, m.nom, m.prenom FROM cotisations c JOIN membres m ON m.id=c.membre_id ORDER BY c.id"):
            lignes.append(";".join([r["matricule"], r["nom"], r["prenom"], r["periode"],
                                    "%.2f" % (r["montant_cents"] / 100), "%.1f" % (r["taux_aip_bp"] / 100),
                                    r["source"], r["statut"], r["cree_le"]]))
    elif nom == "grand-livre.csv":
        lignes = ["ecriture;date;ref_type;ref_id;compte;debit;credit;memo"]
        for e in qa("SELECT e.*, l.debit_cents, l.credit_cents, c.code FROM ecritures e "
                    "JOIN lignes l ON l.ecriture_id=e.id JOIN comptes c ON c.id=l.compte_id "
                    "WHERE e.id > (SELECT COALESCE(MAX(id),0)-5000 FROM ecritures) ORDER BY e.id, l.id"):
            lignes.append(";".join([str(e["id"]), e["cree_le"], e["ref_type"], str(e["ref_id"] or ""),
                                    e["code"], str(e["debit_cents"]), str(e["credit_cents"]),
                                    (e["memo"] or "").replace(";", ",")]))
    elif nom == "rapprochement.csv":
        lignes = ["prestataire;solde_livre_usd;note"]
        for p in PRESTATAIRES:
            lignes.append("%s;%.2f;solde grand livre du compte de trésorerie" % (p, solde("TRESO:%s" % p.upper()) / 100))
    else:
        raise err(404, "EXPORT_INCONNU", "Export inconnu.")
    from .logic import audit
    audit(ctx["user"]["id"], "export", "export", None, {"nom": nom})
    return {"csv": {"nom": nom, "contenu": "\n".join(lignes) + "\n"}}
