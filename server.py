#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Kandof_Bl — Plateforme VAD (démonstration).
Serveur web unique : API JSON + application web mobile-first (PWA).

Démarrage : python3 server.py   (PORT=3000 par défaut, VAD_DB pour une base dédiée)
Aucune dépendance externe : Python 3.11+ et SQLite uniquement.
"""
import json
import os
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core import err, Erreur  # noqa: E402
from app.router import dispatcher  # noqa: E402
import app.api  # noqa: F401,E402  (enregistrement des routes)
import app.api_admin  # noqa: F401,E402
import app.seed  # noqa: E402

PORT = int(os.environ.get("PORT", "3000"))
PUBLIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "public")

MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".webmanifest": "application/manifest+json",
    ".png": "image/png",
    ".json": "application/json; charset=utf-8",
    ".ico": "image/x-icon",
    ".txt": "text/plain; charset=utf-8",
}

ENTETES_SECURITE = [
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "same-origin"),
    ("Content-Security-Policy",
     "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
     "connect-src 'self'; frame-ancestors *; base-uri 'self'"),
]


def fichier_statique(chemin):
    """Servir un fichier de public/ — anti-traversée de répertoire."""
    racine = os.path.realpath(PUBLIC)
    cible = os.path.realpath(os.path.join(racine, chemin.lstrip("/")))
    if not cible.startswith(racine + os.sep) and cible != racine:
        return None
    if not os.path.isfile(cible):
        return None
    return cible


class Handler(BaseHTTPRequestHandler):
    server_version = "KandofBlVAD/0.1"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # journal compact
        sys.stdout.write("%s - %s\n" % (self.address_string(), fmt % args))
        sys.stdout.flush()

    def _envoyer(self, status, corps_bytes, type_contenu="application/json; charset=utf-8", extra=None):
        self.send_response(status)
        self.send_header("Content-Type", type_contenu)
        self.send_header("Content-Length", str(len(corps_bytes)))
        self.send_header("Cache-Control", "no-store")
        for k, v in ENTETES_SECURITE:
            self.send_header(k, v)
        for k, v in (extra or []):
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(corps_bytes)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, status, obj):
        self._envoyer(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def do_GET(self):
        self._traiter("GET")

    def do_POST(self):
        self._traiter("POST")

    def do_HEAD(self):
        self._traiter("HEAD")

    def _traiter(self, methode):
        u = urlparse(self.path)
        ip = (self.headers.get("X-Forwarded-For") or "").split(",")[0].strip() or self.client_address[0]
        try:
            if u.path.startswith("/api/"):
                corps = {}
                if methode == "POST":
                    longueur = int(self.headers.get("Content-Length") or 0)
                    corps = self.rfile.read(min(longueur, 200000))
                from app.router import lire_corps
                resultat = dispatcher(methode, u.path, {k: v[0] for k, v in parse_qs(u.query).items()},
                                      lire_corps(corps), self.headers, ip)
                if isinstance(resultat, dict) and "csv" in resultat:
                    csv = resultat["csv"]
                    data = csv["contenu"].encode("utf-8")
                    self._envoyer(200, data, "text/csv; charset=utf-8",
                                  extra=[("Content-Disposition", 'attachment; filename="%s"' % csv["nom"])])
                    return
                status, obj = resultat
                self._json(status, obj)
                return
            # Fichiers statiques + application mono-page
            if methode != "GET":
                self._json(405, {"erreur": {"code": "METHODE", "message": "Méthode non autorisée."}})
                return
            cible = u.path if u.path != "/" else "/index.html"
            fichier = fichier_statique(cible)
            if not fichier:
                fichier = fichier_statique("/index.html")  # repli SPA
            if not fichier:
                self._json(404, {"erreur": {"code": "INTROUVABLE", "message": "Ressource introuvable."}})
                return
            with open(fichier, "rb") as f:
                contenu = f.read()
            ext = os.path.splitext(fichier)[1].lower()
            cache = "no-cache" if ext in (".html", ".js", ".css") else "max-age=300"
            self._envoyer(200, contenu, MIME.get(ext, "application/octet-stream"),
                          extra=[("Cache-Control", cache)])
        except Erreur as e:
            self._json(e.status, {"erreur": {"code": e.code, "message": e.message}})
        except Exception:
            traceback.print_exc()
            self._json(500, {"erreur": {"code": "ERREUR_INATTENDUE", "message": "Erreur interne."}})


def principal():
    from app.core import DB_PATH
    semé = app.seed.semer()
    serveur = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    serveur.daemon_threads = True
    print("Kandof_Bl — Plateforme VAD (démonstration) : http://0.0.0.0:%d" % PORT)
    print("Base : %s%s" % (DB_PATH, "  [données de démonstration semées]" if semé else ""))
    sys.stdout.flush()
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    principal()
