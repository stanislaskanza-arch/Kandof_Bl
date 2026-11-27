# Mise en ligne — GitHub + Railway (guide pas à pas)

Objectif : une **URL publique** (ex. `https://plateforme-vad.up.railway.app`) que vos
correspondants distants ouvrent sur leur téléphone ou leur ordinateur pour vérifier
l'application, et une chaîne d'évolution : **vous modifiez → vous poussez → Railway
redéploie tout seul** (les tests tournent à chaque envoi).

Aucun argent réel : le plan gratuit/trial de Railway suffit pour la vérification
(ensuite ~5 USD/mois avec le volume de données).

---

## Étape 1 — Créer le compte GitHub (5 min)

1. Ouvrir <https://github.com/signup> — saisir un courriel, un mot de passe fort.
2. Nom d'utilisateur conseillé : `kandof-bl` (il apparaîtra dans l'URL du code).

## Étape 2 — Créer le dépôt et y envoyer le projet

Deux méthodes — choisissez LA plus simple pour vous.

### Méthode A — glisser-déposer sur le site (la plus simple, 3 min)

1. Sur GitHub : bouton **+** (en haut à droite) → **New repository**.
2. Nom du dépôt : `plateforme-vad` · Visibilité : **Private** (recommandé) · **Create repository**.
3. Sur la page qui s'affiche, cliquer **uploading an existing file**.
4. Sur votre ordinateur : télécharger `vad-app.zip` (fourni dans cet espace de travail),
   le décompresser, puis **glisser-déposer TOUS les fichiers et dossiers** décompressés
   (sauf le dossier `data/` s'il existe) dans la zone de dépôt GitHub.
   ⚠️ Glisser le *contenu* du dossier `vad-app/`, pas le dossier lui-même.
5. Message : « Version initiale » → **Commit changes**.
   (Dossier par dossier si besoin : `app/`, `public/`, `tests/`, `.github/`, puis les
   fichiers racine : `Dockerfile`, `docker-compose.yml`, `Procfile`, `server.py`,
   `README.md`, `.gitignore`, `.dockerignore`.)

### Méthode B — en ligne de commande (propre, 5 min)

```bash
# après avoir décompressé vad-app.zip (le dépôt git est déjà initialisé dedans)
cd vad-app
git add -A
git commit -m "Version initiale — plateforme VAD"
git remote add origin https://github.com/VOTRE-UTILISATEUR/plateforme-vad.git
git branch -M main
git push -u origin main        # GitHub demandera votre identifiant + un Personal Access Token
```

> Pour le mot de passe : GitHub n'accepte plus le mot de passe en clair — créer un jeton
> sur <https://github.com/settings/tokens> (*Fine-grained*, dépôt `plateforme-vad`,
> permission **Contents: Read and write**) et le coller quand git le demande.
> Sur téléphone/ordinateur sans ligne de commande, l'application **GitHub Desktop**
> (<https://desktop.github.com>) fait la même chose en 3 clics.

## Étape 3 — Déployer sur Railway (10 min)

1. Ouvrir <https://railway.app> → **Login with GitHub** (autoriser Railway).
2. **New Project** → **Deploy from GitHub repo** → sélectionner `plateforme-vad`
   (première fois : bouton *Configure GitHub App* → autoriser le dépôt).
3. Railway détecte le `Dockerfile` et construit tout seul (~1 min). La première
   exécution crée la base et la sème avec les 50 membres de démonstration.
4. **Variables** (onglet *Variables* du service) → *New Variable* :
   - `VAD_SEED` = `full` (démo 50 membres — pour la vérification par les correspondants)
     *plus tard, pour le lancement réel : `staff`*
5. **Volume obligatoire** (sinon les données sont effacées à chaque redéploiement) :
   onglet du service → **Volumes** → *Create Volume* → chemin de montage :
   **`/app/data`** → attacher au service.
6. **URL publique** : onglet *Settings* → *Networking* → **Generate Domain** →
   Railway affiche l'adresse finale, ex. `https://plateforme-vad-production.up.railway.app`.
7. Ouvrir l'URL : l'écran de connexion avec le tableau des comptes de démonstration
   doit apparaître. ✅

## Étape 4 — Vérification par les correspondants distants

Envoyez-leur l'URL + ce tableau (mot de passe partout : `demo1234`) :

| Compte | Ce qu'ils voient |
|---|---|
| `VAD-0100` | Fondatrice — AIP reçues de 10 filleuls, dépôt, retraits |
| `VAD-0107` | Parrain en retard — AIP de ses filleuls **en attente** (règle R04) |
| `VAD-0133` / `VAD-0149` | Prélèvement du 25 avec consentement (échec SMS / débité) |
| `VAD-0001` | Administration complète (code MFA : bouton « Codes MFA démo ») |

Sur téléphone : ouvrir l'URL dans Safari (iPhone) ou Chrome (Android) →
**Partager → Ajouter à l'écran d'accueil** → l'application s'installe comme une
vraie app avec son icône (PWA).

⚠️ Pendant la phase de vérification, **ne mettez pas de vraies sommes** : les
prestataires mobile money sont simulés (boutons « Simulateur »), c'est voulu.

## Étape 5 — Faire évoluer l'application

```bash
# modifier le code, puis :
git add -A && git commit -m "Description du changement" && git push
```

- Railway **redéploie automatiquement** à chaque `git push` sur `main`.
- Les **tests tournent à chaque push** (GitHub Actions, onglet *Actions* du dépôt) :
  balayage 49 cas + acceptation T01–T14. Un ❌ rouge = ne pas déployer.
- Les données du volume `/app/data` **ne sont pas effacées** par les redéploiements.
- Après évolution du schéma : la base persiste — prévoir une migration (le développeur
  saura ; le point d'entrée est `app/core.py`).

## Passage au lancement réel (quand la vérification est validée)

1. Variables Railway : `VAD_SEED` = `staff` + **recréer une base vierge**
   (supprimer le volume, redéployer, recréer le volume — ou demander au développeur).
2. Se connecter en `VAD-0001` → **changer les 4 mots de passe staff** (par défaut `demo1234`).
3. Admin → Paramètres système : `mode_demo` = `non`, `mfa_demo_assistance` = `non`.
4. Activer les sauvegardes : Railway (plan payant) ou script externe qui copie
   chaque nuit `data/vad.sqlite` hors du serveur, chiffré, restauré et testé une fois.

## Coûts

| Période | Coût |
|---|---|
| Vérification (trial Railway) | 0 USD — crédit d'essai inclus |
| Ensuite, plan Hobby + volume | ~5 USD/mois |
| GitHub dépôt privé | 0 USD |
