# Kandof_Bl — Plateforme VAD
# Image unique : API JSON + PWA. Python 3.12 + SQLite, aucune dépendance externe.
#
# Variables d'environnement reconnues par server.py :
#   PORT      — port d'écoute (la plupart des plateformes l'injectent ; défaut 3000)
#   VAD_DB    — chemin de la base SQLite (défaut /app/data/vad.sqlite)
#   VAD_SEED  — semage si base vide : "full" (défaut, 50 membres de démo),
#               "staff" (personnel admin uniquement — lancement réel), "off" (rien)
FROM python:3.12-slim

WORKDIR /app

COPY server.py ./
COPY app/ app/
COPY public/ public/

RUN mkdir -p /app/data

ENV PYTHONUNBUFFERED=1 \
    PORT=8000 \
    VAD_DB=/app/data/vad.sqlite

# La base (et donc tout l'historique financier) vit dans ce volume :
# à monter pour que les données survivent aux redéploiements.
VOLUME ["/app/data"]

EXPOSE 8000

CMD ["python3", "server.py"]
