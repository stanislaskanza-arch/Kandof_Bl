#!/usr/bin/env bash
# Kandof_Bl — remet le dépôt en structure propre puis l'envoie sur GitHub.
# Usage : bash setup.sh   (dans le terminal du Codespace)
set -e

# 0. Se placer dans le dépôt (le cloner s'il manque)
REP=$(git rev-parse --show-toplevel 2>/dev/null || true)
if [ -z "$REP" ]; then
  git clone https://github.com/stanislaskanza-arch/Kandof_Bl /workspaces/Kandof_Bl || true
  REP=/workspaces/Kandof_Bl
fi
cd "$REP"
echo "== Dépôt : $REP =="

# 1. Ranger les fichiers à plat dans leurs dossiers
mkdir -p app public tests .github/workflows
for f in api.py api_admin.py core.py ledger.py logic.py router.py seed.py __init__.py; do
  if [ -f "$f" ]; then mv -f "$f" app/; fi
done
for f in admin.js app.css app.js sw.js index.html icon.svg manifest.webmanifest apple-touch-icon.png icon-192.png icon-512.png icon-maskable-512.png; do
  if [ -f "$f" ]; then mv -f "$f" public/; fi
done
for f in test_acceptation.py test_sweep.py; do
  if [ -f "$f" ]; then mv -f "$f" tests/; fi
done
if [ -f ci.yml ]; then mv -f ci.yml .github/workflows/ci.yml; fi

# 2. Recréer les fichiers cachés (jamais arrivés via l'upload web)
cat > .gitignore <<'EOF'
# Base de données locale (ne jamais versionner les données financières)
data/
*.sqlite
*.sqlite-wal
*.sqlite-shm

# Python
__pycache__/
*.pyc

# Environnement
.env
.venv/

# Exports locaux
*.tar.gz
*.zip
EOF
cat > .dockerignore <<'EOF'
# Ne pas embarquer dans l'image
data/
*.sqlite
*.sqlite-wal
*.sqlite-shm
__pycache__/
*.pyc
tests/
.git/
.venv/
*.md
EOF

# 3. Supprimer tout le reste (fichiers internes Git, zips, doublons)
find . -mindepth 1 -maxdepth 1 ! -name '.git' ! -name 'app' ! -name 'public' ! -name 'tests' \
  ! -name '.github' ! -name 'server.py' ! -name 'Dockerfile' ! -name 'docker-compose.yml' \
  ! -name 'Procfile' ! -name 'README.md' ! -name 'DEPLOYER-GITHUB-RAILWAY.md' \
  ! -name '.gitignore' ! -name '.dockerignore' ! -name 'setup.sh' -exec rm -rf {} +

# 4. Vérifications avant envoi
MANQUE=0
for f in app/core.py app/api.py app/api_admin.py app/ledger.py app/logic.py app/router.py app/seed.py app/__init__.py \
         public/index.html public/sw.js public/app.js public/admin.js public/manifest.webmanifest \
         tests/test_sweep.py tests/test_acceptation.py .github/workflows/ci.yml \
         Dockerfile docker-compose.yml Procfile server.py README.md; do
  if [ ! -f "$f" ]; then echo "!!! FICHIER MANQUANT : $f"; MANQUE=1; fi
done
if [ "$MANQUE" = "1" ]; then echo "!!! STRUCTURE INCOMPLETE — n'envoie rien. Copie TOUTES les lignes ci-dessus et colle-les à l'assistant."; exit 1; fi
python3 -m py_compile app/*.py server.py && echo "== Python OK =="

# 5. Envoi vers GitHub
git config user.email "stanislaskanza-arch@users.noreply.github.com"
git config user.name "stanislaskanza-arch"
git add -A
git commit -m "Projet complet — structure propre (app, public, tests, Docker)" || echo "(rien à changer)"
git push -u origin main && echo "=== ENVOI REUSSI — répondez « réussi » à l'assistant ==="
