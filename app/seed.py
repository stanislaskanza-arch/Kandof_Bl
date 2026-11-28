# -*- coding: utf-8 -*-
"""
Données de démonstration — semées uniquement si la base est vide.

Réseau de 50 membres réparti sur 4 niveaux de parrainage direct :
- VAD-0100 : fondatrice, sans parrain (décision ouverte n°3 → compte d'attente AIP)
- VAD-0101…0110 : parrains directs de la fondatrice
- VAD-0111…0130 : parrains intermédiaires (2 filleuls chacun)
- VAD-0131…0149 : filleuls de niveau 3

Toutes les opérations passent par les fonctions métier : cotisations historiques
payées mois par mois (parrains avant filleuls → AIP disponibles, R04), trois membres
en retard (AIP de leurs filleuls en attente), dépôts portefeuille, consentements du 25.

Comptes : membres VAD-0100…VAD-0149 et personnel VAD-0001…0004 — mot de passe demo1234.
"""
import datetime
import os

from .core import q1, qr, transaction, iso
from .core import hash_mdp, secret_mfa, mois_inclus
from .logic import (creer_paiement_cotisation, traiter_confirmation_paiement, creer_paiement_depot,
                    payer_cotisation, consentement_enregistrer, creer_invitation, audit)
from .ledger import totaux

MDP_DEMO = "demo1234"

PERIODES = None  # rempli au semage : 2026-01 → 2026-11


def deja_seme():
    return q1("SELECT COUNT(*) AS n FROM membres")["n"] > 0


PERSONNEL = [
    ("Système", "Admin VAD", "+243800000001", "admin"),
    ("Mbuyi", "Grace", "+243800000002", "gestionnaire"),
    ("Kasongo", "Olivier", "+243800000003", "finance"),
    ("Mpiana", "Sylvie", "+243800000004", "audit"),
]

# (id, prénom, nom, mois d'adhésion, parrain, niveau)
RESEAU = [
    (100, "Albertine", "Bofenda", "2026-01", None, 0),
    (101, "Patrick", "Ilunga", "2026-02", 100, 1),
    (102, "Chantal", "Mbombo", "2026-02", 100, 1),
    (103, "Serge", "Mukendi", "2026-02", 100, 1),
    (104, "Nathalie", "Lokwa", "2026-03", 100, 1),
    (105, "Jean-Pierre", "Kalala", "2026-03", 100, 1),
    (106, "Béatrice", "Nsona", "2026-03", 100, 1),
    (107, "Fabrice", "Tshimanga", "2026-03", 100, 1),
    (108, "Gloire", "Mavungu", "2026-04", 100, 1),
    (109, "Esther", "Kankolongo", "2026-04", 100, 1),
    (110, "Désiré", "Ngoy", "2026-04", 100, 1),
    (111, "Sylvie", "Kabeya", "2026-04", 101, 2),
    (112, "Trésor", "Bulaya", "2026-04", 101, 2),
    (113, "Aline", "Mputu", "2026-05", 102, 2),
    (114, "Guy", "Mbayo", "2026-05", 102, 2),
    (115, "Prisca", "Luboya", "2026-05", 103, 2),
    (116, "Élie", "Ngandu", "2026-05", 103, 2),
    (117, "Rachelle", "Tumba", "2026-06", 104, 2),
    (118, "Christian", "Kimbala", "2026-06", 104, 2),
    (119, "Denise", "Ntumba", "2026-06", 105, 2),
    (120, "Omer", "Bafwafwa", "2026-06", 105, 2),
    (121, "Joséphine", "Luyindula", "2026-06", 106, 2),
    (122, "Blaise", "Mukombo", "2026-06", 106, 2),
    (123, "Sarah", "Ngalula", "2026-07", 107, 2),
    (124, "Emmanuel", "Tshitungi", "2026-07", 107, 2),
    (125, "Rebecca", "Kasongo", "2026-07", 108, 2),
    (126, "Freddy", "Mulamba", "2026-07", 108, 2),
    (127, "Diane", "Bope", "2026-07", 109, 2),
    (128, "Michel", "Kakesa", "2026-07", 109, 2),
    (129, "Léontine", "Makiese", "2026-07", 110, 2),
    (130, "Papy", "Kabongo", "2026-08", 110, 2),
    (131, "Nadine", "Mwadi", "2026-08", 111, 3),
    (132, "Augustin", "Ngoyi", "2026-08", 111, 3),
    (133, "Charmante", "Mbala", "2026-08", 111, 3),
    (134, "Éric", "Lumbala", "2026-08", 112, 3),
    (135, "Vanie", "Bilakala", "2026-08", 112, 3),
    (136, "Bénédicte", "Kazoni", "2026-08", 113, 3),
    (137, "Junior", "Kalonji", "2026-08", 113, 3),
    (138, "Miriam", "Ndaya", "2026-08", 114, 3),
    (139, "Franck", "Lomboto", "2026-08", 114, 3),
    (140, "Gédéon", "Mawanzi", "2026-09", 115, 3),
    (141, "Perpétue", "Mwamba", "2026-09", 115, 3),
    (142, "Achille", "Busanga", "2026-09", 116, 3),
    (143, "Graziella", "Ngimbi", "2026-09", 116, 3),
    (144, "Odon", "Mulumba", "2026-10", 117, 3),
    (145, "Josiane", "Kaseya", "2026-10", 117, 3),
    (146, "Willy", "Tshibola", "2026-10", 118, 3),
    (147, "Marcelline", "Bakambana", "2026-10", 118, 3),
    (148, "Didier", "Kapangala", "2026-10", 119, 3),
    (149, "Solange", "Mpoyi", "2026-10", 119, 3),
]

# Mois non payés (membres en retard — leurs filleuls génèrent des AIP en attente, R04)
IMPAYES = {
    107: ["2026-10", "2026-11"],   # parrain : les AIP de ses filleuls (123, 124) restent en attente
    126: ["2026-11"],
    141: ["2026-10", "2026-11"],
}

# Novembre non réglé dans l'historique : réglé par le prélèvement du 25 (consentement actif)
SANS_25 = {133, 149}   # 133 : dépôt insuffisant (4 USD) → SMS d'échec ; 149 : sera débité

# Dépôts portefeuille (cents, horodatage)
DEPOTS = {
    100: (20000, "2026-11-18T09:00:00Z"),
    111: (6000, "2026-11-18T09:10:00Z"),
    115: (5000, "2026-11-18T09:20:00Z"),
    120: (4000, "2026-11-18T09:30:00Z"),
    131: (3000, "2026-11-18T09:40:00Z"),
    142: (1500, "2026-11-18T09:50:00Z"),
    133: (400, "2026-11-19T10:00:00Z"),
    149: (2500, "2026-11-19T10:10:00Z"),
}

# Consentements du prélèvement du 25 (R07) — versionnés
CONSENTS = {
    100: [("2026-06-21T09:00:00Z", True)],
    108: [("2026-07-01T09:00:00Z", True), ("2026-09-15T14:00:00Z", False)],  # révoqué
    111: [("2026-07-10T09:00:00Z", True)],
    115: [("2026-08-05T09:00:00Z", True)],
    120: [("2026-09-01T09:00:00Z", True)],
    131: [("2026-09-12T09:00:00Z", True)],
    142: [("2026-10-02T09:00:00Z", True)],
    133: [("2026-11-21T09:00:00Z", True)],
    149: [("2026-11-21T10:00:00Z", True)],
}

INVITATIONS = [100, 100, 111, 149]

PRESTAS = ["airtel", "orange", "mpesa"]


def _ts(z):
    return datetime.datetime.fromisoformat(z.replace("Z", "+00:00")).timestamp()


def semer():
    """Sème les données si la base est vide. Variable d'environnement VAD_SEED :
    - "full" (défaut) : personnel + réseau de démonstration de 50 membres ;
    - "staff" : personnel administratif uniquement (lancement réel, base vierge) ;
    - "off" : aucun semage (base 100 % vierge — les comptes staff sont alors créés
      hors ligne puis copiés, ou via admin_creer_membre)."""
    if deja_seme():
        return False
    mode = (os.environ.get("VAD_SEED") or "full").strip().lower()
    if mode in ("off", "0", "no", "non"):
        return False

    def _():
        global PERIODES
        PERIODES = mois_inclus("2026-01", "2026-11")

        # Paramètres AG versionnés (R05) : version courante + version à venir (démo T11)
        qr("INSERT INTO parametres_ag (version, montant_cents, taux_aip_bp, date_effet, decision, note, auteur_id, cree_le) "
           "VALUES (1, 1000, 1000, '2026-01-01', 'AG constitutive', "
           "'R01–R03 : cotisation 10 USD par membre et par mois ; AIP = 10 % de la cotisation effectivement payée par le filleul direct.', 1, ?)",
           iso())
        qr("INSERT INTO parametres_ag (version, montant_cents, taux_aip_bp, date_effet, decision, note, auteur_id, cree_le) "
           "VALUES (2, 1200, 1200, '2027-01-01', 'AG annuelle (démo)', "
           "'Version à venir — démonstration du versionnage (R05 / T11). Ne s''applique pas avant la date d''effet.', 1, ?)",
           iso())

        # Paramètres système — valeurs provisoires, décision VAD requise (§11)
        for cle, val in [("regle_a_jour", "mois_courant"), ("depot_autorise", "oui"),
                         ("depot_min_cents", "100"), ("depot_max_cents", "50000"),
                         ("retrait_min_cents", "100"), ("retrait_max_cents", "50000"),
                         ("retrait_plafond_jour_cents", "50000"), ("retrait_frais_bp", "0"),
                         ("invitation_validite_jours", "7"), ("mode_demo", "oui"),
                         ("mfa_demo_assistance", "oui")]:
            qr("INSERT INTO parametres_systeme (cle, valeur, maj_le) VALUES (?,?,?)", cle, val, iso())

        # Comptes administratifs (MFA requis à la connexion)
        for i, (nom, prenom, tel, role) in enumerate(PERSONNEL):
            qr("INSERT INTO membres (id, matricule, nom, prenom, telephone, mot_de_passe, role, statut, mois_adhesion, "
               "numero_retrait, mfa_secret, cree_le) VALUES (?,?,?,?,?,?,?,'actif','2026-01',?,?,?)",
               i + 1, "VAD-%04d" % (i + 1), nom, prenom, tel, hash_mdp(MDP_DEMO), role, tel, secret_mfa(), iso())

        if mode == "staff":
            audit(None, "seed_initialisation", None, None, {"mode": "staff", "totaux": totaux()})
            return True  # lancement réel : personnel seul, aucun membre de démonstration

        # Réseau de 50 membres
        for mid, prenom, nom, mois, parrain, _niveau in RESEAU:
            tel = "+2438200201%02d" % (mid - 100)
            qr("INSERT INTO membres (id, matricule, nom, prenom, telephone, mot_de_passe, role, statut, mois_adhesion, "
               "numero_retrait, cree_le) VALUES (?,?,?,?,?,?,'membre','actif',?,?,?)",
               mid, "VAD-%04d" % mid, nom, prenom, tel, hash_mdp(MDP_DEMO), mois, tel, iso())
            if parrain:
                qr("INSERT INTO affiliations (filleul_id, parrain_id, debut, source) VALUES (?,?,?,'seed')",
                   mid, parrain, mois + "-01T08:00:00Z")

        # Cotisations historiques : mois par mois, parrains avant filleuls (niveau croissant)
        # → au moment où un filleul paie, son parrain est à jour → AIP disponible (R04).
        compteur = {"k": 0}
        for mois in PERIODES:
            payeurs = []
            for mid, _p, _n, adhesion, _par, niveau in RESEAU:
                if mois < adhesion or mois in IMPAYES.get(mid, []):
                    continue
                if mois == "2026-11" and mid in SANS_25:
                    continue  # novembre réglé par le prélèvement du 25
                payeurs.append((niveau, mid))
            for _niveau, mid in sorted(payeurs):
                ts = _ts("%s-05T10:00:00Z" % mois)
                mb = q1("SELECT telephone FROM membres WHERE id=?", mid)
                pa = creer_paiement_cotisation(mid, mois, PRESTAS[compteur["k"] % 3], mb["telephone"], ts=ts, acteur_id=mid)
                traiter_confirmation_paiement(pa["id"], reference_prestataire=iso(ts)[:19],
                                              payload={"canal": "simulation_donnees_demo"}, ts=ts)
                compteur["k"] += 1

        # Dépôts portefeuille + consentements
        for mid, (montant, z) in DEPOTS.items():
            ts = _ts(z)
            mb = q1("SELECT telephone FROM membres WHERE id=?", mid)
            pa = creer_paiement_depot(mid, montant, PRESTAS[0], mb["telephone"], ts=ts, acteur_id=mid)
            traiter_confirmation_paiement(pa["id"], reference_prestataire=iso(ts)[:19],
                                          payload={"canal": "simulation_donnees_demo"}, ts=ts)
        for mid, liste in CONSENTS.items():
            for z, actif in liste:
                consentement_enregistrer(mid, actif, "Données de démonstration (preuve d'horodatage conservée)", ts=_ts(z))

        # Invitations de démonstration
        for pid in INVITATIONS:
            creer_invitation(pid)

        audit(None, "seed_initialisation", None, None,
              {"mode": "full", "totaux": totaux(), "membres": len(RESEAU), "cotisations": compteur["k"]})
        return True
    return transaction(_)
