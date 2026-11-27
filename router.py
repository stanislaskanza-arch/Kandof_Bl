# -*- coding: utf-8 -*-
"""Routeur HTTP minimal — table de routes, authentification par jeton, RBAC, limites."""
import json
import threading
import time

from .core import q1, iso, err
from .logic import audit

ROUTES = []


def route(methode, modele, opts=None):
    """Décorateur d'enregistrement : @route('POST', '/api/x', {'roles':[...]})"""
    def _dec(fn):
        ROUTES.append({"methode": methode,
                       "segs": [s for s in modele.split("/") if s],
                       "opts": opts or {}, "fn": fn})
        return fn
    return _dec


def matcher(methode, chemin):
    segs = [s for s in chemin.split("/") if s]
    for r in ROUTES:
        if r["methode"] != methode or len(r["segs"]) != len(segs):
            continue
        params = {}
        ok = True
        for s, v in zip(r["segs"], segs):
            if s.startswith(":"):
                params[s[1:]] = v
            elif s != v:
                ok = False
                break
        if ok:
            return r, params
    return None, None


_limitees = {}
_limite_verrou = threading.Lock()


def limite(cle, maxi, fenetre_s):
    now = time.time()
    with _limite_verrou:
        arr = [t for t in _limitees.get(cle, []) if now - t < fenetre_s]
        if len(arr) >= maxi:
            _limitees[cle] = arr
            return False
        arr.append(now)
        _limitees[cle] = arr
        return True


def extraire_jeton(headers):
    h = headers.get("Authorization") or ""
    return h[7:].strip() if h.startswith("Bearer ") else None


def utilisateur(headers):
    t = extraire_jeton(headers)
    if not t:
        return None
    return q1("SELECT m.*, s.expire_le FROM sessions s JOIN membres m ON m.id=s.membre_id "
              "WHERE s.token=? AND s.expire_le>?", t, iso())


def lire_corps(brut):
    if not brut:
        return {}
    if len(brut) > 200000:
        raise err(413, "CORPS_TROP_GRAND", "Corps de requête trop grand.")
    try:
        d = json.loads(brut.decode("utf-8"))
        return d if isinstance(d, dict) else {}
    except (ValueError, UnicodeDecodeError):
        raise err(400, "JSON_INVALIDE", "Corps JSON invalide.")


def dispatcher(methode, chemin, qs, corps, headers, ip):
    """Exécute la route ; retourne (status, dict) ou {'csv': {...}}."""
    r, params = matcher(methode, chemin)
    if not r:
        return 404, {"erreur": {"code": "INTROUVABLE", "message": "Route inconnue."}}
    try:
        user = utilisateur(headers)
        if r["opts"].get("auth") and not user:
            return 401, {"erreur": {"code": "NON_AUTHENTIFIE", "message": "Session absente ou expirée."}}
        roles = r["opts"].get("roles")
        if roles:
            if not user:
                return 401, {"erreur": {"code": "NON_AUTHENTIFIE", "message": "Session absente ou expirée."}}
            if user["role"] not in roles:
                audit(user["id"], "acces_refuse", "route", None,
                      {"route": chemin, "role": user["role"]}, ip)
                return 403, {"erreur": {"code": "ACCES_REFUSE", "message": "Action non autorisée pour votre rôle."}}
        resultat = r["fn"]({"params": params, "corps": corps, "user": user, "ip": ip, "qs": qs, "headers": headers})
        if isinstance(resultat, dict) and "csv" in resultat:
            return resultat
        if isinstance(resultat, tuple):
            return resultat
        return 200, resultat
    except Exception as e:
        status = getattr(e, "status", None)
        if status:
            return status, {"erreur": {"code": getattr(e, "code", "ERREUR"), "message": getattr(e, "message", str(e))}}
        raise
