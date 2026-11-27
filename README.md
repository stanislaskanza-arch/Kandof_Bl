# Kandof_Bl — Plateforme VAD (démonstration fonctionnelle)

Application web **et** mobile (PWA installable) pour l'association VAD, construite d'après le
cahier des charges « Kandof_Bl — Cahier des charges initial » v0.1 (25 novembre 2026).

> ⚠️ **Environnement de démonstration** — mobile money et SMS **simulés**, aucun argent réel,
> aucun prérequis réglementaire levé (avis juridique, contrats prestataires, capacités USD : §8 et §12 du cahier des charges).
> La dénomination ASBL ou AIP ne vaut pas autorisation réglementaire.

---

## Démarrage

Aucune dépendance externe : **Python 3.11+ uniquement** (stdlib + SQLite intégré).

```bash
cd vad-app
python3 server.py                # http://localhost:3000  (PORT=xxxx pour changer)
```

La base `data/vad.sqlite` est créée et **semée automatiquement** avec un réseau fictif de
**50 membres répartis sur 4 niveaux de parrainage** : 1 fondatrice (sans parrain), 10 parrains
directs, 20 parrains intermédiaires et 19 filleuls. Le seed paie les cotisations **mois par mois,
parrains avant filleuls** : 273 cotisations réglées, **262 droits AIP générés** (258 disponibles,
4 en attente pour le parrain en retard), ~262 USD d'AIP versées, fonds nets VAD ~2 457 USD.

### Comptes de démonstration (mot de passe : `demo1234`)

| Matricule | Rôle | Particularité |
|---|---|---|
| VAD-0100 | membre | **fondatrice, sans parrain** → part AIP en compte d'attente ; parraine à jour de 10 filleuls, ~88 USD d'AIP reçues ; portefeuille 200 USD |
| VAD-0107 | membre | parrain **non à jour** (10-11 impayés) → AIP de ses filleuls **en attente** (R04) |
| VAD-0111 / 0115 / 0120 | membres | parrains intermédiaires, dépôts portefeuille |
| VAD-0133 | membre | consentement du 25 actif + dépôt 4 USD → échec d'insuffisance + SMS |
| VAD-0149 | membre | consentement du 25 actif + dépôt 25 USD → débité au prélèvement |
| VAD-0108 | membre | consentement **révoqué** → aucun prélèvement |
| VAD-0001 | admin | **MFA requis** (bouton « Codes MFA démo » sur l'écran de connexion) |
| VAD-0002 / 0003 / 0004 | gestionnaire / finance / audit | MFA requis, droits distincts (RBAC) |

### Installation mobile (PWA)

Ouvrir l'application dans un navigateur mobile puis « **Ajouter à l'écran d'accueil** » :
l'app se lance en plein écran, avec icône et coloration de barre d'état (`manifest.webmanifest`,
`sw.js` fournis — service worker actif en HTTPS).

---

## Couverture du cahier des charges

| § CDC | Exigence | Réalisation |
|---|---|---|
| 2 | R01–R03 cotisation 10 USD, AIP 10 %, ventilation unique | Paramètres **AG versionnés** ; ventilation 9/1 écrite en une seule transaction |
| 2 | R04 parrain à jour, AIP en attente puis déblocage unique | `droits_aip` à états (attente/disponible/annulé), déblocage par régularisation, sans nouveau droit |
| 2 | R05 révision annuelle sans toucher au passé | Table `parametres_ag` versionnée avec date d'effet, auteur, justificatif |
| 2 | R06 mobile money ou portefeuille interne | Deux voies de cotisation, référence puis reçu après confirmation fiable |
| 2 | R07 prélèvement du 25 consenté et révocable | Consentements **versionnés** avec preuve et horodatage |
| 2 | R08 aucun découvert, aucun double prélèvement, SMS | Contrôles + unicité membre/mois + SMS anti-doublon (modèle approuvé §9, sans solde ni code) |
| 2 | R09 retraits automatiques sur disponible | Réservation atomique avant appel prestataire, plafonds et frais paramétrés |
| 2 | R10 Airtel / Orange / M-Pesa | Adaptateurs de démonstration isolés, USD uniquement |
| 3 | Parcours membre (adhérer → retirer) | 8 écrans membre : accueil, cotiser, prélèvement, AIP, retrait, inviter, historique, profil |
| 3 | Invitation, auto-parrainage et cycles interdits | Codes d'invitation expirables ; `changer_parrain` refuse auto-parrainage et cycles |
| 4 | Administration, AG, finances, exceptions, rapports | 14 écrans admin : membres, AG, finances, grand livre, sandbox ×2, prélèvement, rapprochement, anomalies, SMS, audit, paramètres, exports |
| 5 | Flux financiers (dépôt ≠ cotisation, suspense, réserves) | Paiement confirmé pour un mois déjà réglé → **compte d'attente + anomalie**, jamais un dépôt automatique |
| 6 | Partie double, cents, soldes calculables, contrepassation | Grand livre intégral ; `ecritures` ↔ `lignes` ; toute annulation = écriture liée `annule_id` |
| 6 | Compartiments | Disponible / Réservé / AIP en attente / Fonds nets VAD / comptes d'attente (sans parrain, paiements) |
| 7 | Architecture, idempotence, états | SQLite WAL + transactions réentrantes + garde d'état conditionnelle ; clés uniques (membre/mois, prestataire/référence, AIP/cotisation) |
| 8 | Auth, MFA, RBAC, audit, anti-marteau | scrypt, sessions 12 h, TOTP admin, 4 rôles, limites de tentatives, journal d'audit intégral |
| 9 | SMS approuvé, déclencheur 25, anti-doublon | File `sms` avec clé de déduplication ; échec livraison ≠ échec paiement (statuts distincts) |
| 10 | **T01–T14** | Suite automatisée : **55/55 vérifications OK** (voir ci-dessous) |
| 11 | Décisions ouvertes | Chaque choix provisoire est un **paramètre système** documenté, modifiable et journalisé (écran admin « Paramètres système ») |

## Tests

```bash
python3 -m tests.test_sweep          # 49 cas API : sérialisation, erreurs, RBAC
python3 -m tests.test_acceptation    # T01–T14 : 55 vérifications, concurrence incluse
```

Scénarios couverts : cotisation externe (T01), parrain non à jour + régularisation (T02),
impayé sans AIP (T03), prélèvement du 25 et révocation (T04), insuffisance + SMS (T05),
course concurrente manuel/automatique (T06), rejeu prestataire (T07), solde retirable et
retraits concurrents (T08), résultat inconnu → rapprochement (T09), échec définitif et
succès tardif (T10), décision AG versionnée (T11), équilibre comptable (T12), isolation
des accès (T13), contrepassation (T14).

## Décisions ouvertes (§11) — traitement provisoire transparent

| Décision ouverte | Choix de démonstration (modifiable en admin, journalisé) |
|---|---|
| n°2 — « à jour » | `regle_a_jour` = **mois_courant** : toutes les périodes dues jusqu'au mois en cours réglées. Un paiement tardif couvre explicitement le mois choisi par le membre ; les arriérés réglés débloquent les AIP les plus anciennes d'abord. |
| n°3 — cotisation sans parrain | Part AIP placée en **compte d'attente `AIP_SANS_PARRAIN`** + anomalie ouverte ; action admin provisoire « transférer aux fonds VAD » tracée. Aucune règle inventée. |
| n°1 — prestataires | Adaptateurs **simulés** (sandbox) : la couche réelle attend un prestataire contractuel avec capacités USD vérifiées. |
| Arrêts divers | Dépôts autonomes, min/max, plafonds journaliers, frais, validité des invitations : paramètres système étiquetés « provisoire ». |

## Structure

```
vad-app/
├── server.py              Serveur HTTP (API + SPA), en-têtes de sécurité
├── app/
│   ├── core.py            DB, transactions réentrantes, temps Lagos, TOTP, scrypt, cents
│   ├── ledger.py          Grand livre en partie double (écritures, soldes, contrôles)
│   ├── logic.py           Métier : cotisations, AIP, retraits, prélèvement, corrections, AG
│   ├── router.py          Table de routes, RBAC, limites
│   ├── api.py             Routes membre + authentification + simulateur
│   ├── api_admin.py       Routes administration + sandbox + exports CSV
│   └── seed.py            Données de démonstration cohérentes
├── public/                PWA (app.js membre, admin.js, sw.js, manifest)
├── tests/                 test_sweep.py (49 cas) + test_acceptation.py (T01–T14)
└── data/vad.sqlite        Base de démonstration (créée au premier lancement)
```

## Déploiement permanent (production)

L'application est une **image Docker unique** (Python 3.12 + SQLite, aucune dépendance).
La base vit dans un **volume** `/app/data` — les données survivent aux redéploiements.

Variables d'environnement :

| Variable | Valeurs | Usage |
|---|---|---|
| `PORT` | défaut `3000` | Injecté automatiquement par Railway/Render/Fly |
| `VAD_DB` | défaut `data/vad.sqlite` | Chemin de la base SQLite |
| `VAD_SEED` | `full` (défaut) / `staff` / `off` | `full` : démo 50 membres · `staff` : personnel admin seul (lancement réel) · `off` : base vierge |

### Option A — Railway / Render / Fly.io (~0–5 USD/mois)

1. Envoyer le projet sur GitHub (`git init && git add -A && git commit && git remote add origin … && git push`).
2. Railway : *New Project → Deploy from GitHub repo* — le `Dockerfile` est détecté tout seul
   (Render : *New Web Service*, Runtime *Docker*). Aucune commande de démarrage à saisir.
3. Ajouter un **volume** monté sur `/app/data` (Railway : *Volumes* ; Render : *Disks*).
   **Sans volume, la base est recréée à chaque déploiement.**
4. Définir la variable `VAD_SEED` (`staff` pour un lancement réel, `full` pour la démo).
5. L'URL HTTPS publique est générée ; l'installer sur un téléphone : ouvrir l'URL dans
   Safari/Chrome → *Partager → Ajouter à l'écran d'accueil* (icônes PNG fournies).

### Option B — VPS Ubuntu (Docker + Caddy, ~5 USD/mois)

```bash
# sur le serveur
sudo apt update && sudo apt install -y docker.io docker-compose-plugin caddy
scp -r vad-app/ root@MON_SERVEUR:/opt/vad && ssh root@MON_SERVEUR
cd /opt/vad && docker compose up -d --build

# HTTPS automatique : /etc/caddy/Caddyfile
vad.mondomaine.org {
    reverse_proxy 127.0.0.1:8000
}
systemctl reload caddy
```

### Check-list de mise en production (lancement réel)

1. `VAD_SEED=staff` à la première exécution — aucun membre de démonstration.
2. **Changer immédiatement les mots de passe** des comptes VAD-0001…0004 (par défaut `demo1234`).
3. Admin → Paramètres système : `mode_demo = non` et `mfa_demo_assistance = non`
   (simulateur de paiement et panneau de codes MFA désactivés).
4. Créer les vrais comptes staff (MFA : application d'authentification — TOTP standard).
5. **Sauvegardes** : copier chiffré chaque nuit `data/vad.sqlite` (avec `-wal`/`-shm`),
   restaurer au moins une fois pour vérifier ; conserver hors du serveur.
6. HTTPS obligatoire (Caddy ci-dessus le fait automatiquement) — jamais de mot de passe en clair.
7. L'app est une **PWA** : chaque membre l'installe depuis son téléphone, aucune boutique d'app.

### Export du projet (pour un développeur / Kandof_Bl)

```bash
cd /home/user && tar --exclude=vad-app/data --exclude=vad-app/__pycache__ \
  --exclude=vad-app/tests/__pycache__ -czf vad-app.tar.gz vad-app/
# ou sans ligne de commande : tout sélectionner sauf vad-app/data/ et les __pycache__
```

## Limites et étapes suivantes (§12 du cahier des charges)

5. **Aucun argent réel** : les prestataires sont simulés ; intégrer les vraies API exige
   contrat, environnements de test officiels et preuve des capacités USD (décision ouverte n°1).
6. **Avis juridique et comptable** requis sur le mécanisme AIP lié au recrutement (RDC puis
   chaque pays), la conservation des fonds et le KYC/AML — condition préalable au moindre franc.
7. **Décisions VAD à arrêter** : définition finale de « à jour », sort des cotisations sans
   parrain, frais, calendrier d'exécution du 25, limites de retrait (écrans prêts, valeurs provisoires).
8. **Intégration réelle des prestataires mobile money** (contrat, environnements de test officiels,
   preuve des capacités USD) et supervision des écarts de rapprochement.
