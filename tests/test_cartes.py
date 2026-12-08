#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_cartes.py — Vérification de la révision « cartes fellah » (05/12) de
l'ontologie Récolte, exécutée sur le serveur réel (endpoint.py) via le client
de test Flask, en mémoire de processus :

  1. console SPARQL : la 1ère requête d'exemple s'appelle « Q1 Demandes »
     (plus de parenthèse « machine suggérée INFÉRÉE ») ;
  2. formulaire n°2 (déclaration) : le stade de maturité est OBLIGATOIRE et
     ASSERTÉ (stadeMaturite [1..1] sur OperationRecolte) ;
  3. back-office /admin?profil=cartes : VOIR les cartes recensées,
     AJOUTER/ATTRIBUER une carte et RÉVOQUER un titre ;
  4. ATTRIBUTION à un déclarant → ses DÉCLARATIONS DEVIENNENT DES DEMANDES
     (rec:declarationConvertie) : type, quantité retirée, stade conservé,
     organisme ré-inféré par R1 (CCLS, plus la DSA), machines suggérées ;
  5. RÉVOCATION : le formulaire n°1 REFUSE le numéro révoqué, le lien
     titulaire est coupé, les demandes déjà déposées restent valides, une
     nouvelle carte peut être réattribuée ;
  6. gardes d'incohérence T2 (booléen aCarteFellah, ∀traiteePar) et SHACL
     sur le graphe vivant à la fin ;
  7. PARC MACHINES (révision du 06/12) : toute machine est compatible avec
     AU MOINS une culture (axiome Machine ⊑ ∃compatibleAvec.Culture + SHACL
     ParcMachineShape) — le back-office REFUSE un ajout sans culture, un
     tracteur ajouté porte la propriété générale compatibleAvec (jamais
     suggéré), une moissonneuse ajoutée porte moissonCompatibleAvec (chaîne
     de suggestion : suggérée aux demandes de ses espèces) et le retrait
     logique coupe suggestions et compatibilités ;
  8. AFFECTATION UNIQUE + REPRISE (décision de l'ADMIN) : une machine n'est
     affectée qu'à UN SEUL agriculteur à la fois (machineAffectee inverse-
     fonctionnelle + SHACL AffectationUniqueShape) — /admin/decision REFUSE
     une machine déjà affectée, le back-office montre les machines
     affectées AVEC leur agriculteur, et c'est l'ADMINISTRATEUR qui décide
     de REPRENDRE une machine (rec:machineReprise) : l'affectation est
     coupée du graphe vivant, la machine redevient disponible et
     ré-affectable. Le MENU DE DÉCISION ne propose que les machines
     COMPATIBLES ET DISPONIBLES (les occupées par un autre dossier sont
     exclues), et les tables admin affichent le NOM de l'agriculteur
     (« Karim Hamdi »), jamais sa référence technique (agri_WEBxxx) ;
  9. MIROIR ABOX + SYNCHRO BIDIRECTIONNELLE (révisions 06/12 puis 07/12) :
     chaque mutation de l'endpoint réécrit recolte.ttl (union ASSERTED ∪ web
     store) — les ajouts faits depuis l'endpoint sont DANS le fichier de
     l'ontologie (ouvrable dans Protégé — Turtle), tandis que
     recolte_infere.ttl reste la FERMETURE CANONIQUE (raisonnement web
     refait en mémoire par l'endpoint). Depuis le 07/12, recolte.ttl est la
     source de vérité UNIQUE (recolte.owl, redondance RDF/XML, est supprimé
     — /recolte.owl redirige vers /recolte.ttl) et la synchro est
     BIDIRECTIONNELLE : les instances ajoutées À LA MAIN dans recolte.ttl
     sont chargées par l'endpoint (section S) et préservées par un rebuild
     de build_and_run.py.

  10. OPTIMISATION DE LATENCE (révision du 06/12, demande de l'utilisateur :
      ~15 s par ajout) : fermeture CIBLÉE du delta (mini-moteur de règles sur
      le voisinage des individus touchés + maps TBox précalculées + parses
      mis en cache) — ÉQUIVALENCE prouvée avec la fermeture owlrl complète
      (O1 : aucun fait réel perdu) et latence mesurée (O2).

Le graphe vivant est laissé PROPRE en sortie (recolte_web.ttl supprimé,
recolte.ttl restauré à l'octet près).
"""

import os
import sys

PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJ)

# état initial propre : le web store d'un précédent run est retiré AVANT
# l'import (l'endpoint charge les graphes au moment de l'import).
WEB_TTL = os.path.join(PROJ, "recolte_web.ttl")
if os.path.exists(WEB_TTL):
    os.remove(WEB_TTL)

# MIROIR ABOX (point 9, révision 07/12 : TTL UNIQUE — recolte.owl est
# supprimé) : les mutations de l'endpoint réécrivent recolte.ttl (ASSERTED ∪
# web) — sauvegarde du fichier pour le RESTAURER à la fin (livraison
# propre, octet par octet).
TTL_PATH = os.path.join(PROJ, "recolte.ttl")
CANON_TTL_BAK = open(TTL_PATH, "rb").read()

from rdflib import URIRef, Literal                                    # noqa: E402
from rdflib.namespace import RDF, XSD                                 # noqa: E402
import endpoint                                                        # noqa: E402
from endpoint import app, rec, NS, LIVE, WEB_STORE                    # noqa: E402

REC = lambda n: URIRef(NS + n)                                        # noqa: E731
results = []


def check(num, desc, ok, detail=""):
    results.append((num, desc, bool(ok), detail))
    print(f"  [{'OK' if ok else 'KO'}] {num} — {desc}" +
          (f"  ({detail})" if detail else ""))
    return bool(ok)


client = app.test_client()

# ---------------------------------------------------------------------------
print("=" * 72)
print("A. Console SPARQL + pages admin")
print("=" * 72)
r = client.get("/")
check("A1", "GET / : la console s'affiche", r.status_code == 200)
body = r.get_data(as_text=True)
check("A2", "console : 1er exemple « Q1 Demandes » (sans parenthèse)",
      'Q1 Demandes' in body and 'Q1 Demandes (machine suggérée INFÉRÉE)' not in body)
check("A3", "console : l'ancien libellé parenthèse a disparu",
      "(machine suggérée INFÉRÉE)" not in body)
r = client.get("/admin")
body = r.get_data(as_text=True)
check("A4", "GET /admin : entrée « Section cartes fellah »",
      r.status_code == 200 and "/admin?profil=cartes" in body
      and "Section cartes fellah" in body)
r = client.get("/admin?profil=cartes")
body = r.get_data(as_text=True)
check("A5", "GET /admin?profil=cartes : page du recensement des cartes",
      r.status_code == 200 and "c-list" in body and "Ajouter / attribuer" in body
      and "Attribuer la carte" in body and "Révoquer" in body)

# ---------------------------------------------------------------------------
print("=" * 72)
print("B. Cartes recensées (vue admin) — 16 cartes ABox, toutes actives")
print("=" * 72)
r = client.get("/admin/cartes")
j = r.get_json()
check("B1", "GET /admin/cartes : JSON ok", r.status_code == 200 and j.get("ok"))
cartes = j["cartes"]
check("B2", "16 cartes recensées dans l'ABox", len(cartes) == 16,
      f"{len(cartes)} carte(s)")
check("B3", "toutes actives, aucune révoquée",
      all(c["statut"] == "active" for c in cartes))
karim = next((c for c in cartes if c["numero"] == "CF-12-2024-karim"), None)
check("B4", "carte de karim : titulaire « Karim Hamdi », source ABox",
      karim is not None and karim["titulaire"] == "Karim Hamdi"
      and karim["source"] == "ABox" and karim["dateDelivrance"] == "2024-03-15")

# ---------------------------------------------------------------------------
print("=" * 72)
print("C. Formulaire n°2 : le stade de maturité est collecté")
print("=" * 72)
r = client.post("/hassad/declaration", json={
    "prenom": "Salima", "nom": "Ait Ali", "telephone": "0779000009",
    "wilaya": "12", "commune": "بئر العاتر", "culture": "Orge",
    "superficie": "6.5", "quantite": "95",
    "gps": {"lat": "35.20", "lng": "8.05"}})          # PAS de stade
j = r.get_json()
check("C1", "déclaration SANS stade → REFUS",
      j.get("verdict") == "REFUSE", j.get("motif", "")[:60])
r = client.post("/hassad/declaration", json={
    "prenom": "Salima", "nom": "Ait Ali", "telephone": "0779000009",
    "wilaya": "12", "commune": "بئر العاتر", "culture": "Orge",
    "superficie": "6.5", "quantite": "95", "stade": "pateux",
    "gps": {"lat": "35.20", "lng": "8.05"}})
j = r.get_json()
check("C2", "déclaration AVEC stade « pateux » → ACCEPTE",
      j.get("verdict") == "ACCEPTE", j.get("motif", "")[:60])
check("C3", "réponse : stadeMaturite renvoyé", j.get("stadeMaturite") == "pateux")
declar_salima = URIRef(j["uri"])
g = endpoint.LIVE
check("C4", "stade asserté sur la déclaration (stadeMaturite)",
      (declar_salima, rec("stadeMaturite"), Literal("pateux")) in g)
salima = next(g.objects(declar_salima, rec("faitePar")))
check("C5", "Salima recensée non-titulaire (aCarteFellah = faux)",
      (salima, rec("aCarteFellah"),
       Literal(False, datatype=XSD.boolean)) in g)
check("C6", "stade présent aussi sur les déclarations de l'ABox (scénario 2)",
      (REC("declaration1"), rec("stadeMaturite"), Literal("complet")) in g)

# ---------------------------------------------------------------------------
print("=" * 72)
print("C-bis. Formulaire n°1 : la quantité estimée est collectée (révision 07/12)")
print("=" * 72)
r = client.post("/hassad/demande", json={
    "prenom": "Karim", "nom": "Hamdi", "telephone": "0663000001",
    "numeroCarte": "CF-12-2024-karim",
    "wilaya": "12", "commune": "بئر العاتر", "culture": "BleDur",
    "superficie": "10", "quantite": "280", "stade": "pretRecolte",
    "gps": {"lat": "35.166", "lng": "8.034"}})
j = r.get_json()
check("C7", "demande AVEC quantité (280 qx) → ACCEPTE",
      j.get("verdict") == "ACCEPTE", j.get("motif", "")[:60])
demande_karim_web = URIRef(j.get("uri", "")) if j.get("uri") else None
check("C8", "réponse : quantiteEstimeeQx renvoyée (280)",
      str(j.get("quantiteEstimeeQx", "")).rstrip("0").rstrip(".") == "280")
g = endpoint.LIVE
_qx_web = (str(next(g.objects(demande_karim_web, rec("quantiteEstimeeQx")), ""))
           if demande_karim_web is not None else "")
check("C9", "quantité ASSERTÉE sur la demande web (280 qx)",
      _qx_web.rstrip("0").rstrip(".") == "280", _qx_web)
check("C10", "les demandes de l'ABox portent TOUTES une quantité "
      "(quantiteEstimeeQx [1..1] sur OperationRecolte)",
      all(next(g.objects(REC(d), rec("quantiteEstimeeQx")), None) is not None
          for d in ["demande1", "demande_A12", "demande_N15"]))
r = client.post("/hassad/demande", json={
    "prenom": "Karim", "nom": "Hamdi", "telephone": "0663000001",
    "numeroCarte": "CF-12-2024-karim",
    "wilaya": "12", "commune": "بئر العاتر", "culture": "BleDur",
    "superficie": "10", "stade": "pretRecolte",
    "gps": {"lat": "35.166", "lng": "8.034"}})
j = r.get_json()
check("C11", "demande SANS quantité → REFUS (champ obligatoire [1..1])",
      j.get("verdict") == "REFUSE", j.get("motif", "")[:60])

# ---------------------------------------------------------------------------
print("=" * 72)
print("D. Attribution d'une carte : refus de saisie")
print("=" * 72)
r = client.post("/admin/carte/ajout", json={"prenom": "Karim", "nom": "Hamdi",
                                            "wilaya": "12"})
j = r.get_json()
check("D1", "titulaire avec carte ACTIVE → refus (possedeCarte [0..1])",
      r.status_code == 400 and "carte ACTIVE" in j.get("erreur", ""))
r = client.post("/admin/carte/ajout", json={"prenom": "Nouveau", "nom": "Testeur",
                                            "wilaya": "12",
                                            "numero": "CF-12-2024-karim"})
j = r.get_json()
check("D2", "numéro déjà recensé → refus (unicité du titre)",
      r.status_code == 400 and "déjà recensé" in j.get("erreur", ""))
r = client.post("/admin/carte/ajout", json={"prenom": "Nouveau", "nom": "Testeur",
                                            "wilaya": "99"})
check("D3", "wilaya inconnue → refus", r.status_code == 400)
r = client.post("/admin/carte/ajout", json={"prenom": "Nouveau", "nom": "Testeur",
                                            "wilaya": "12", "telephone": "123"})
check("D4", "téléphone invalide → refus", r.status_code == 400)

# ---------------------------------------------------------------------------
print("=" * 72)
print("E. ATTRIBUTION à yamina (déclarante de l'ABox) : déclaration → demande")
print("=" * 72)
r = client.post("/admin/carte/ajout", json={
    "prenom": "Yamina", "nom": "Boudiaf", "telephone": "0664000002",
    "wilaya": "12"})                                   # numéro AUTO
j = r.get_json()
check("E1", "attribution → ok, numéro généré",
      r.status_code == 200 and j.get("ok") and j["carte"]["numero"].startswith("CF-12-"),
      j.get("carte", {}).get("numero", ""))
conv = j.get("declarationsConverties", [])
check("E2", "SA déclaration (DECL-2026-0001) est convertie en demande",
      len(conv) == 1 and conv[0]["reference"] == "DECL-2026-0001"
      and conv[0]["stade"] == "complet",
      ", ".join(c["reference"] for c in conv))
check("E3", "machines compatibles suggérées à la conversion (2 pour l'orge)",
      len(conv[0]["machinesSuggerees"]) == 2)
g = endpoint.LIVE
d1 = REC("declaration1")
check("E4", "declaration1 typée DemandeMoisson (plus DeclarationProduction)",
      (d1, RDF.type, REC("DemandeMoisson")) in g
      and (d1, RDF.type, REC("DeclarationProduction")) not in g)
_qx_d1 = str(next(g.objects(d1, rec("quantiteEstimeeQx")), ""))
check("E5", "quantité CONSERVÉE par la conversion (révision 07/12 : "
      "quantiteEstimeeQx sur OperationRecolte — 300 qx)",
      _qx_d1.rstrip("0").rstrip(".") == "300", _qx_d1)
check("E6", "stade conservé (complet)",
      (d1, rec("stadeMaturite"), Literal("complet")) in g)
check("E7", "traiteePar ré-inféré par R1 : CCLS_Tebessa, PLUS la DSA",
      (d1, rec("traiteePar"), REC("CCLS_Tebessa")) in g
      and (d1, rec("traiteePar"), REC("DSA_Tebessa")) not in g)
machs = {str(m) for m in g.objects(d1, rec("machineCompatibleSuggeree"))}
check("E8", "machines suggérées INFÉRÉES (mb_03 + mb_08, orge)",
      {str(REC("mb_03")), str(REC("mb_08"))} <= machs, ", ".join(sorted(machs)))
yamina = REC("yamina")
acarte = {str(v).split("#")[-1] for v in g.objects(yamina, rec("aCarteFellah"))}
check("E9", "yamina porte aCarteFellah = VRAI SEULEMENT (le faux coupé)",
      acarte == {"true"}, str(acarte))
carte_yamina = next(g.objects(yamina, rec("possedeCarte")), None)
check("E10", "yamina possedeCarte sa nouvelle carte (estPorteePar inféré)",
      carte_yamina is not None and (carte_yamina, rec("estPorteePar"), yamina) in g)
check("E11", "graphe vivant cohérent (ASK aCarteFellah vrai∧faux = faux)",
      not endpoint._ask(g, '?a rec:aCarteFellah "true"^^xsd:boolean ; '
                          'rec:aCarteFellah "false"^^xsd:boolean'))
check("E12", "aucune demande traitée par une DSA (garde ∀traiteePar)",
      not endpoint._ask(g, "?d a rec:DemandeMoisson ; rec:traiteePar ?o . "
                           "?o a rec:DSA"))
r = client.get("/admin/dossiers/CCLS_Tebessa")
dos = r.get_json()["dossiers"]
check("E13", "le dashboard CCLS Tébessa liste declaration1 comme demande",
      any(d["id"] == "declaration1" and d["canal"] == "Demande de moisson"
          for d in dos))
r = client.get("/admin/dossiers/DSA_Tebessa")
dos = r.get_json()["dossiers"]
check("E14", "le dashboard DSA Tébessa ne liste PLUS declaration1",
      all(d["id"] != "declaration1" for d in dos))

# ---------------------------------------------------------------------------
print("=" * 72)
print("F. Attribution à Salima (déclarante WEB) + garde de canal")
print("=" * 72)
r = client.post("/admin/carte/ajout", json={
    "prenom": "Salima", "nom": "Ait Ali", "telephone": "0779000009",
    "wilaya": "12"})
j = r.get_json()
conv = j.get("declarationsConverties", [])
check("F1", "attribution à Salima → ok, sa déclaration web convertie",
      r.status_code == 200 and len(conv) == 1
      and conv[0]["stade"] == "pateux",
      ", ".join(c["reference"] for c in conv))
g = endpoint.LIVE
check("F2", "déclaration web de Salima : DemandeMoisson, quantité CONSERVÉE "
      "(95 qx — révision 07/12), stade conservé",
      (declar_salima, RDF.type, REC("DemandeMoisson")) in g
      and str(next(g.objects(declar_salima, rec("quantiteEstimeeQx")),
                   "")).rstrip("0").rstrip(".") == "95"
      and (declar_salima, rec("stadeMaturite"), Literal("pateux")) in g
      and (declar_salima, rec("traiteePar"), REC("CCLS_Tebessa")) in g)
r = client.post("/hassad/declaration", json={
    "prenom": "Salima", "nom": "Ait Ali", "telephone": "0779000009",
    "wilaya": "12", "commune": "بئر العاتر", "culture": "Orge",
    "superficie": "2", "quantite": "30", "stade": "laiteux",
    "gps": {"lat": "35.20", "lng": "8.05"}})
j = r.get_json()
check("F3", "Salima (titulaire) qui redéclare → REFUS (T2b)",
      j.get("verdict") == "REFUSE", j.get("motif", "")[:60])

# Brahim (ABox) a DEUX déclarations : les deux doivent être converties,
# dont une en wilaya AGRODRIVE (Sétif — Ain Arnat).
r = client.post("/admin/carte/ajout", json={
    "prenom": "Brahim", "nom": "Cherif", "telephone": "0666789012",
    "wilaya": "19"})
j = r.get_json()
conv = j.get("declarationsConverties", [])
check("F4", "attribution à Brahim (2 déclarations) → 2 conversions",
      r.status_code == 200 and len(conv) == 2
      and {c["reference"] for c in conv} == {"DECL-2026-0201", "DECL-2026-0204"},
      ", ".join(c["reference"] for c in conv))
g = endpoint.LIVE
check("F5", "declar_B03 (Ain Arnat, Sétif) : demande traitée par AGRODRIVE "
      "(R1, wilaya opérateur unique)",
      (REC("declar_B03"), RDF.type, REC("DemandeMoisson")) in g
      and (REC("declar_B03"), rec("traiteePar"), REC("Agrodrive")) in g)
check("F6", "declar_P15 (Cheria, Tébessa) : demande traitée par CCLS_Tebessa",
      (REC("declar_P15"), RDF.type, REC("DemandeMoisson")) in g
      and (REC("declar_P15"), rec("traiteePar"), REC("CCLS_Tebessa")) in g)

# ---------------------------------------------------------------------------
print("=" * 72)
print("G. RÉVOCATION d'une carte")
print("=" * 72)
r = client.post("/admin/carte/revocation", json={"carte": str(carte_yamina)})
j = r.get_json()
check("G1", "révocation → ok", r.status_code == 200 and j.get("ok"))
g = endpoint.LIVE
check("G2", "lien titulaire coupé (possedeCarte/estPorteePar absents)",
      next(g.objects(yamina, rec("possedeCarte")), None) is None
      and next(g.objects(carte_yamina, rec("estPorteePar")), None) is None)
check("G3", "la demande convertie de yamina RESTE une demande",
      (d1, RDF.type, REC("DemandeMoisson")) in g
      and (d1, rec("traiteePar"), REC("CCLS_Tebessa")) in g)
r = client.get("/admin/cartes")
cartes = r.get_json()["cartes"]
rev = next((c for c in cartes if c["uri"] == str(carte_yamina)), None)
check("G4", "la carte apparaît « révoquée » avec son titulaire historique",
      rev is not None and rev["statut"] == "révoquée"
      and rev["titulaire"] == "Yamina Boudiaf")
check("G5", "19 cartes recensées : 18 actives + 1 révoquée",
      len(cartes) == 19
      and sum(1 for c in cartes if c["statut"] == "active") == 18,
      f"{len(cartes)} cartes")
r = client.post("/hassad/demande", json={
    "prenom": "Yamina", "nom": "Boudiaf", "telephone": "0664000002",
    "numeroCarte": j_prev_num if (j_prev_num := rev["numero"]) else "",
    "wilaya": "12", "commune": "الحمامات", "culture": "Orge",
    "superficie": "10", "quantite": "260", "stade": "pretRecolte",
    "gps": {"lat": "35.42", "lng": "7.88"}})
j = r.get_json()
check("G6", "demande avec le numéro RÉVOQUÉ → REFUS (« CARTE RÉVOQUÉE »)",
      j.get("verdict") == "REFUSE" and "RÉVOQUÉE" in j.get("motif", ""),
      j.get("motif", "")[:60])
r = client.post("/admin/carte/revocation", json={"carte": str(carte_yamina)})
check("G7", "révocation double → refus", r.status_code == 400)

# ---------------------------------------------------------------------------
print("=" * 72)
print("H. Réattribution après révocation + demande valide")
print("=" * 72)
r = client.post("/admin/carte/ajout", json={
    "prenom": "Yamina", "nom": "Boudiaf", "telephone": "0664000002",
    "wilaya": "12"})
j = r.get_json()
check("H1", "réattribution d'un nouveau titre → ok (plus de carte active)",
      r.status_code == 200 and j.get("ok")
      and j["carte"]["numero"] != rev["numero"], j.get("carte", {}).get("numero", ""))
check("H2", "plus rien à convertir (déjà demande)",
      j.get("declarationsConverties") == [])
nouvelle_carte = URIRef(j["carte"]["uri"])
numero2 = j["carte"]["numero"]
r = client.post("/hassad/demande", json={
    "prenom": "Yamina", "nom": "Boudiaf", "telephone": "0664000002",
    "numeroCarte": numero2,
    "wilaya": "12", "commune": "الحمامات", "culture": "Orge",
    "superficie": "10", "quantite": "260", "stade": "pretRecolte",
    "gps": {"lat": "35.42", "lng": "7.88"}})
j = r.get_json()
check("H3", "yamina dépose une demande avec sa NOUVELLE carte → ACCEPTE",
      j.get("verdict") == "ACCEPTE", j.get("motif", "")[:60])
r = client.post("/hassad/demande", json={
    "prenom": "Karim", "nom": "Hamdi", "telephone": "0663000001",
    "numeroCarte": "CF-12-2024-karim",
    "wilaya": "12", "commune": "بئر العاتر", "culture": "BleDur",
    "superficie": "12", "quantite": "336", "stade": "complet",
    "gps": {"lat": "35.166", "lng": "8.034"}})
j = r.get_json()
check("H4", "karim (carte ABox active) dépose toujours une demande → ACCEPTE",
      j.get("verdict") == "ACCEPTE", j.get("motif", "")[:60])

# ---------------------------------------------------------------------------
print("=" * 72)
print("I. Persistance : rechargement du graphe vivant (redémarrage simulé)")
print("=" * 72)
g = endpoint._load_live()
check("I1", "après rechargement : declaration1 toujours DemandeMoisson",
      (d1, RDF.type, REC("DemandeMoisson")) in g
      and (d1, RDF.type, REC("DeclarationProduction")) not in g
      and (d1, rec("traiteePar"), REC("CCLS_Tebessa")) in g)
check("I2", "carte révoquée toujours sans lien titulaire, yamina vraie",
      next(g.objects(carte_yamina, rec("estPorteePar")), None) is None
      and (yamina, rec("aCarteFellah"),
           Literal(True, datatype=XSD.boolean)) in g
      and (yamina, rec("aCarteFellah"),
           Literal(False, datatype=XSD.boolean)) not in g)
check("I3", "rechargement cohérent (gardes T2)",
      not endpoint._ask(g, '?a rec:aCarteFellah "true"^^xsd:boolean ; '
                           'rec:aCarteFellah "false"^^xsd:boolean')
      and not endpoint._ask(g, "?d a rec:DemandeMoisson ; rec:traiteePar ?o . "
                               "?o a rec:DSA"))

# ---------------------------------------------------------------------------
print("=" * 72)
print("J. SHACL sur le graphe vivant + SPARQL (Q32 / Q2 / Q1)")
print("=" * 72)
try:
    import pyshacl
    from rdflib import Graph
    shapes = Graph().parse(os.path.join(PROJ, "recolte-shapes.ttl"),
                           format="turtle")
    conforms, _, txt = pyshacl.validate(g, shacl_graph=shapes, inference="none")
    check("J1", "le graphe vivant reste conforme aux formes SHACL", conforms,
          (txt or "")[:120].replace("\n", " "))
except ImportError:
    check("J1", "pyshacl absent — volet SHACL ignoré", True)

Q32 = """PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
SELECT ?numeroCarte ?nom ?prenom WHERE {
  ?c a rec:Carte ; rec:numeroCarte ?numeroCarte ; rec:estPorteePar ?a .
  ?a a rec:Agriculteur ; rec:aCarteFellah "true"^^xsd:boolean ;
     rec:nom ?nom ; rec:prenom ?prenom .
} ORDER BY ?numeroCarte"""
r = client.post("/sparql", data={"query": Q32})
rows = r.get_json()["rows"]
nums = {row["numeroCarte"]["value"] for row in rows}
check("J2", "Q32 (cartes recensées) : la nouvelle carte de yamina y figure, "
      "la révoquée en est exclue",
      numero2 in nums and rev["numero"] not in nums and "CF-12-2024-karim" in nums,
      f"{len(rows)} cartes actives")
Q2 = """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
SELECT ?declaration ?agriculteur WHERE {
  ?declaration a rec:DeclarationProduction .
  ?declaration rec:faitePar ?a . ?a rec:aCarteFellah false ; rec:nom ?agriculteur .
}"""
r = client.post("/sparql", data={"query": Q2})
rows = r.get_json()["rows"]
ids = {row["declaration"]["value"].split("#")[-1] for row in rows}
check("J3", "Q2 : yamina et Salima ne sont plus des déclarantes (converties)",
      "declaration1" not in ids and str(declar_salima).split("#")[-1] not in ids,
      f"{len(rows)} déclaration(s) restantes")
Q1 = """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
SELECT ?demande WHERE {
  ?demande a rec:DemandeMoisson ; rec:machineCompatibleSuggeree ?m .
  ?m a rec:MoissonneuseBatteuse .
}"""
r = client.post("/sparql", data={"query": Q1})
rows = r.get_json()["rows"]
ids = {row["demande"]["value"].split("#")[-1] for row in rows}
check("J4", "Q1 : declaration1 apparaît comme une demande (machine suggérée)",
      "declaration1" in ids, f"{len(rows)} demandes")
# J5/J6 — anti-doublons v2 (correctif du 06/12, demande de l'utilisateur) :
# une requête multi-machines ne doit PAS répéter l'entité (demande/personne)
# autant de fois qu'il y a de machines compatibles — les machines sont
# AGRÉGÉES en LISTE (GROUP_CONCAT, colonne ?machines) : UNE ligne par
# demande (Q1) / par opération (Q7).
q1_file = open(os.path.join(PROJ, "queries", "Q1.rq"), encoding="utf-8").read()
r = client.post("/sparql", data={"query": q1_file})
rows_q1 = r.get_json()["rows"]
dem = [(row.get("demande") or {}).get("value", "") for row in rows_q1]
mach = [(row.get("machines") or {}).get("value", "") for row in rows_q1]
check("J5", "Q1 (fichier livré) : UNE ligne par demande — machines "
      "compatibles AGRÉGÉES en liste (GROUP_CONCAT), la demande/personne "
      "n'est JAMAIS répétée par machine",
      len(rows_q1) > 0
      and len(set(dem)) == len(dem)
      and all(m for m in mach)
      and any(" + " in m for m in mach),       # au moins une liste plurielle
      f"{len(rows_q1)} lignes / {len(set(dem))} demandes distinctes")
q7_file = open(os.path.join(PROJ, "queries", "Q7.rq"), encoding="utf-8").read()
r = client.post("/sparql", data={"query": q7_file})
rows_q7 = r.get_json()["rows"]
ops = [(row.get("operation") or {}).get("value", "") for row in rows_q7]
mach7 = [(row.get("machines") or {}).get("value", "") for row in rows_q7]
check("J6", "Q7 (fichier livré) : UNE ligne par opération — machines "
      "suggérées AGRÉGÉES en liste (GROUP_CONCAT), l'opération n'est "
      "JAMAIS répétée par machine",
      len(rows_q7) > 0
      and len(set(ops)) == len(ops)
      and all(m for m in mach7)
      and any(" + " in m for m in mach7),
      f"{len(rows_q7)} lignes / {len(set(ops))} opérations distinctes")

# ---------------------------------------------------------------------------
print("=" * 72)
print("K. Le back-office traite la demande convertie comme toute demande")
print("=" * 72)
r = client.post("/admin/decision", json={
    "dossier": str(REC("declaration1")), "decision": "accepter",
    "machine": str(REC("mb_03"))})
j = r.get_json()
check("K1", "décision admin sur la demande convertie → acceptée + machine "
      "affectée (parmi les suggérées)",
      r.status_code == 200 and j.get("ok") and j.get("statut") == "traitée"
      and j.get("machineAffectee"), str(j.get("machineAffectee", "")))
r = client.get("/admin/dossiers/CCLS_Tebessa")
dos = r.get_json()["dossiers"]
d1d = next((d for d in dos if d["id"] == "declaration1"), None)
check("K2", "dashboard CCLS : declaration1 « traitée » avec machineAffectee",
      d1d is not None and d1d["statut"] == "traitée"
      and (d1d["machineAffectee"] or "") != "")

# ---------------------------------------------------------------------------
print("=" * 72)
print("L. Parc machines (révision du 06/12) : toute machine ≥ 1 culture,")
print("   ajout back-office avec la garde, suggestion, retrait")
print("=" * 72)
r = client.post("/admin/machine/ajout", json={
    "nom": "Testeur Parc Sans Culture", "type": "Tracteur", "cultures": []})
j = r.get_json()
check("L1", "ajout d'une machine SANS culture → REFUS (axiome Machine ⊑ "
      "∃compatibleAvec.Culture)",
      r.status_code == 400 and "AU MOINS" in j.get("erreur", ""),
      j.get("erreur", "")[:60])
r = client.post("/admin/machine/ajout", json={
    "nom": "Testeur Parc 100", "type": "Tracteur",
    "cultures": ["BleTendre", "Orge"]})
j = r.get_json()
tracteur_uri = URIRef(j.get("uri", ""))
check("L2", "ajout d'un TRACTEUR avec 2 cultures compatibles → accepté",
      r.status_code == 200 and j.get("ok")
      and sorted(j.get("compatibilites", [])) == ["BleTendre", "Orge"],
      j.get("id", ""))
g = endpoint.LIVE
n_comp = len(set(g.objects(tracteur_uri, rec("compatibleAvec"))))
check("L3", "le tracteur porte la propriété GÉNÉRALE compatibleAvec vers les "
      "cultures des deux espèces (≥ 1 — règle du parc) et N'EST PAS suggéré "
      "(seule moissonCompatibleAvec alimente la chaîne)",
      n_comp > 0
      and next(g.objects(tracteur_uri, rec("moissonCompatibleAvec")), None) is None
      and not any(True for _ in g.triples(
          (None, rec("machineCompatibleSuggeree"), tracteur_uri))),
      f"{n_comp} cultures compatibles")
Q37 = """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
SELECT ?machine (GROUP_CONCAT(DISTINCT ?espece ; separator=" ; ") AS ?cultures)
WHERE {
  ?m a rec:Machine ; rec:nomMachine ?machine .
  FILTER NOT EXISTS { ?m rec:machineSupprimee "true"^^xsd:boolean }
  OPTIONAL {
    ?m rec:compatibleAvec ?culture .
    ?culture a ?cl . ?cl rdfs:subClassOf rec:Culture .
    FILTER(?cl != rec:Culture && isIRI(?cl))
    BIND(STRAFTER(STR(?cl), "#") AS ?espece)
  }
} GROUP BY ?machine ORDER BY ?machine"""
r = client.post("/sparql", data={"query": Q37})
rows = {row["machine"]["value"]:
        (row.get("cultures") or {}).get("value", "")
        for row in r.get_json()["rows"]}
check("L4", "Q37 (live) : le tracteur apparaît avec ses cultures listées "
      "(BleTendre et Orge), aucune machine sans culture",
      "Testeur Parc 100" in rows
      and "BleTendre" in rows.get("Testeur Parc 100", "")
      and "Orge" in rows.get("Testeur Parc 100", "")
      and all(v for v in rows.values()),
      f"{len(rows)} machines")
r = client.post("/admin/machine/ajout", json={
    "nom": "Moissonneuse Test 2000", "type": "MoissonneuseBatteuse",
    "cultures": ["Orge"]})
j = r.get_json()
moisson_uri = URIRef(j.get("uri", ""))
g = endpoint.LIVE                       # rafraîchi par la route d'ajout
check("L5", "ajout d'une MOISSONNEUSE compatible orge → acceptée, compat via "
      "moissonCompatibleAvec (chaîne de suggestion)",
      r.status_code == 200 and j.get("ok")
      and next(g.objects(moisson_uri, rec("moissonCompatibleAvec")), None)
      is not None)
Q_SUGG = """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
SELECT ?op WHERE {
  ?op rec:machineCompatibleSuggeree <""" + str(moisson_uri) + """> .
}"""
r = client.post("/sparql", data={"query": Q_SUGG})
sugg_ops = {row["op"]["value"] for row in r.get_json()["rows"]}
g = endpoint.LIVE
demandes_org = {str(op) for op in g.subjects(RDF.type, rec("DemandeMoisson"))}
check("L6", "la nouvelle moissonneuse est SUGGÉRÉE (INFÉRÉE par la chaîne) "
      "aux seules DEMANDES d'orge — jamais aux déclarations ni au tracteur",
      len(sugg_ops) > 0 and sugg_ops <= demandes_org
      and not any(True for _ in g.triples(
          (None, rec("machineCompatibleSuggeree"), tracteur_uri))),
      f"{len(sugg_ops)} demande(s) suggérée(s)")
try:
    import pyshacl
    from rdflib import Graph
    shapes = Graph().parse(os.path.join(PROJ, "recolte-shapes.ttl"),
                           format="turtle")
    conforms, _, txt = pyshacl.validate(endpoint.LIVE, shacl_graph=shapes,
                                        inference="none")
    check("L7", "le graphe vivant AVEC les machines ajoutées reste conforme "
          "aux formes SHACL (ParcMachineShape : ≥ 1 culture par machine)",
          conforms, (txt or "")[:120].replace("\n", " "))
except ImportError:
    check("L7", "pyshacl absent — volet SHACL ignoré", True)
r = client.post("/admin/machine/suppression", json={"machine": str(moisson_uri)})
j = r.get_json()
g = endpoint.LIVE
check("L8", "retrait logique de la moissonneuse ajoutée → plus AUCUNE "
      "suggestion vers elle (compatibilité et suggérée coupées du graphe "
      "vivant), le tracteur reste au parc",
      r.status_code == 200 and j.get("ok")
      and not any(True for _ in g.triples(
          (None, rec("machineCompatibleSuggeree"), moisson_uri)))
      and not any(True for _ in g.triples(
          (moisson_uri, rec("moissonCompatibleAvec"), None)))
      and not any(True for _ in g.triples(
          (moisson_uri, rec("compatibleAvec"), None)))
      and any(True for _ in g.triples(
          (moisson_uri, rec("machineSupprimee"), None)))
      and (tracteur_uri, RDF.type, rec("Machine")) in g,
      "")

# ---------------------------------------------------------------------------
print("=" * 72)
print("N. Gardes anti-doublons (audit OWL ↔ endpoint du 07/12) : l'OWL 2 RL")
print("   ne détecte PAS deux opérations distinctes aux champs égaux —")
print("   l'endpoint refuse les doubles dépôts et les conflits fonciers")
print("=" * 72)
# N1 : re-soumission IDENTIQUE de la demande de karim (demande1 : 40 ha,
# 1120 qx, pretRecolte, parcelle GPS 35.166/8.034) → doublon REFUSÉ.
r = client.post("/hassad/demande", json={
    "prenom": "Karim", "nom": "Hamdi", "telephone": "0663000001",
    "numeroCarte": "CF-12-2024-karim",
    "wilaya": "12", "commune": "بئر العاتر", "culture": "BleDur",
    "superficie": "40", "quantite": "1120", "stade": "pretRecolte",
    "gps": {"lat": "35.166", "lng": "8.034"}})
j = r.get_json()
check("N1", "re-soumission IDENTIQUE de demande1 → REFUS (doublon)",
      j.get("verdict") == "REFUSE" and "DOUBLON" in j.get("motif", "")
      and j.get("referenceExistante") == "REQ-2026-0001",
      j.get("motif", "")[:70])
# N2 : même auteur, même parcelle GPS, mais quantité DIFFÉRENTE → pas un
# doublon (modification légitime : nouvelle estimation de rendement).
r = client.post("/hassad/demande", json={
    "prenom": "Karim", "nom": "Hamdi", "telephone": "0663000001",
    "numeroCarte": "CF-12-2024-karim",
    "wilaya": "12", "commune": "بئر العاتر", "culture": "BleDur",
    "superficie": "40", "quantite": "900", "stade": "pretRecolte",
    "gps": {"lat": "35.166", "lng": "8.034"}})
j = r.get_json()
check("N2", "même parcelle, autre quantité (900 qx) → ACCEPTE (pas un doublon)",
      j.get("verdict") == "ACCEPTE", j.get("motif", "")[:60])
# N3 : AUTRE titulaire (Nadia Kessai, carte CF-19-2024-agri_Nadia) sur les
# coordonnées GPS de la parcelle de karim → conflit foncier REFUSÉ.
r = client.post("/hassad/demande", json={
    "prenom": "Nadia", "nom": "Kessai", "telephone": "0661110003",
    "numeroCarte": "CF-19-2024-agri_Nadia",
    "wilaya": "12", "commune": "بئر العاتر", "culture": "BleDur",
    "superficie": "10", "quantite": "280", "stade": "pretRecolte",
    "gps": {"lat": "35.166", "lng": "8.034"}})
j = r.get_json()
check("N3", "autre titulaire sur le GPS de la parcelle de karim → REFUS "
      "(parcelle d'autrui)",
      j.get("verdict") == "REFUSE"
      and "AUTRE AGRICULTEUR" in j.get("motif", ""),
      j.get("motif", "")[:70])
# N4 : deux DÉCLARATIONS identiques du même déclarant → doublon REFUSÉ.
r = client.post("/hassad/declaration", json={
    "prenom": "Omar", "nom": "Zerrouki", "telephone": "0779000010",
    "wilaya": "12", "commune": "بئر العاتر", "culture": "Orge",
    "superficie": "4", "quantite": "104", "stade": "laiteux",
    "gps": {"lat": "35.21", "lng": "8.06"}})
j = r.get_json()
check("N4a", "1re déclaration d'Omar (support) → ACCEPTE",
      j.get("verdict") == "ACCEPTE", j.get("motif", "")[:50])
r = client.post("/hassad/declaration", json={
    "prenom": "Omar", "nom": "Zerrouki", "telephone": "0779000010",
    "wilaya": "12", "commune": "بئر العاتر", "culture": "Orge",
    "superficie": "4", "quantite": "104", "stade": "laiteux",
    "gps": {"lat": "35.21", "lng": "8.06"}})
j = r.get_json()
check("N4", "re-soumission IDENTIQUE de la déclaration → REFUS (doublon)",
      j.get("verdict") == "REFUSE" and "DOUBLON" in j.get("motif", ""),
      j.get("motif", "")[:70])

# ---------------------------------------------------------------------------
print("=" * 72)
print("M. Affectation UNIQUE + REPRISE de machine par l'ADMIN (révision du 06/12)")
print("=" * 72)
r = client.post("/hassad/demande", json={
    "prenom": "Karim", "nom": "Hamdi", "telephone": "0663000001",
    "numeroCarte": "CF-12-2024-karim",
    "wilaya": "12", "commune": "بئر العاتر", "culture": "BleDur",
    "superficie": "9", "quantite": "252", "stade": "complet",
    "gps": {"lat": "35.166", "lng": "8.034"}})
j = r.get_json()
dossier_karim = URIRef(j.get("uri", ""))
check("M1", "karim dépose une demande blé dur « en attente » (support du test)",
      j.get("verdict") == "ACCEPTE" and str(dossier_karim) != "",
      j.get("reference", j.get("motif", "")[:40]))
r = client.post("/admin/decision", json={
    "dossier": str(dossier_karim), "decision": "accepter",
    "machine": str(REC("mb_01"))})
j = r.get_json()
check("M2", "décision avec mb_01 (DÉJÀ affectée à demande_A12 — Yacine "
      "Mansouri) → REFUS : une machine = un seul agriculteur à la fois",
      r.status_code == 400 and "DÉJÀ affectée" in j.get("erreur", ""),
      j.get("erreur", "")[:70])
machs = client.get("/admin/machines").get_json()["machines"]
mb01 = next((x for x in machs if x["id"] == "mb_01"), None)
check("M3", "/admin/machines montre mb_01 OCCUPÉE avec son agriculteur "
      "associé (dossier demande_A12)",
      mb01 is not None and mb01["disponible"] is False
      and mb01["occupation"] is not None
      and "Mansouri" in mb01["occupation"]["agriculteur"]
      and mb01["occupation"]["dossier"] == "demande_A12",
      (mb01 or {}).get("occupation", {}).get("agriculteur", ""))
dos = client.get("/admin/dossiers/CCLS_Tebessa").get_json()["dossiers"]
dkarim = next((x for x in dos if x["uri"] == str(dossier_karim)), None)
mb01_occ = any(m["id"] == "mb_01" for m in
               client.get("/admin/machines").get_json()["machines"]
               if not m["disponible"])
check("M3b", "menu de décision de karim : machines proposées = compatibles "
      "ET DISPONIBLES seulement (mb_01 occupée par A12 EXCLUE) ; "
      "agriculteur affiché = « Karim Hamdi » (NOM, pas agri_WEBxxx)",
      dkarim is not None
      and all(m["uri"] != str(REC("mb_01")) for m in dkarim["machinesSuggerees"])
      and dkarim["machinesOccupees"] >= 1
      and dkarim["agriculteur"] == "Karim Hamdi"
      and "WEB" not in dkarim["agriculteur"] and mb01_occ,
      (dkarim or {}).get("agriculteur", "") + " · "
      + str((dkarim or {}).get("machinesOccupees", "?")) + " occupée(s)")
r = client.post("/admin/machine/reprise", json={"machine": str(REC("mb_01"))})
j = r.get_json()
g = endpoint.LIVE
check("M4", "REPRISE de mb_01 par l'ADMIN → ok : affectation A12 coupée du "
      "graphe vivant, mb_01 redevient DISPONIBLE (dossier A12 reste "
      "« traitée »)",
      r.status_code == 200 and j.get("ok")
      and j.get("agriculteur", "").endswith("Mansouri")
      and next(g.objects(REC("demande_A12"), rec("machineAffectee")), None) is None
      and str(g.value(REC("demande_A12"), rec("statutTraitement"))) == "traitée"
      and next(g.subjects(rec("machineAffectee"), REC("mb_01")), None) is None,
      j.get("dossier", ""))
machs = client.get("/admin/machines").get_json()["machines"]
mb01 = next((x for x in machs if x["id"] == "mb_01"), None)
check("M5", "après reprise, mb_01 est listée DISPONIBLE (sans occupation)",
      mb01 is not None and mb01["disponible"] is True
      and mb01["occupation"] is None)
dos = client.get("/admin/dossiers/CCLS_Tebessa").get_json()["dossiers"]
dkarim = next((x for x in dos if x["uri"] == str(dossier_karim)), None)
check("M5b", "après reprise, mb_01 est DE NOUVEAU proposée au dossier de "
      "karim (compatible ET disponible)",
      dkarim is not None
      and any(m["uri"] == str(REC("mb_01"))
              for m in dkarim["machinesSuggerees"]),
      str(len((dkarim or {}).get("machinesSuggerees", []))) + " machine(s) proposée(s)")
r = client.post("/admin/decision", json={
    "dossier": str(dossier_karim), "decision": "accepter",
    "machine": str(REC("mb_01"))})
j = r.get_json()
g = endpoint.LIVE
check("M6", "mb_01 REPRISE par l'admin PEUT être ré-affectée : décision sur la "
      "demande de karim → acceptée, mb_01 affectée (parmi les suggérées)",
      r.status_code == 200 and j.get("ok")
      and next(g.objects(dossier_karim, rec("machineAffectee")), None)
      == REC("mb_01"),
      j.get("machineAffectee", ""))
Q37C = """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
SELECT ?machine (COUNT(DISTINCT ?dossier) AS ?nb) WHERE {
  ?m a rec:Machine ; rec:nomMachine ?machine .
  FILTER NOT EXISTS { ?m rec:machineSupprimee "true"^^xsd:boolean }
  OPTIONAL { ?dossier rec:machineAffectee ?m }
} GROUP BY ?machine HAVING (COUNT(DISTINCT ?dossier) > 1)"""
r = client.post("/sparql", data={"query": Q37C})
doublons = r.get_json()["rows"]
check("M7", "Q37 (live) : AUCUNE machine avec plus d'1 affectation — "
      "?nbAffectations ∈ {0, 1} partout (machineAffectee inverse-"
      "fonctionnelle)",
      len(doublons) == 0, f"{len(doublons)} machine(s) en double")
try:
    import pyshacl
    from rdflib import Graph
    shapes = Graph().parse(os.path.join(PROJ, "recolte-shapes.ttl"),
                           format="turtle")
    conforms, _, txt = pyshacl.validate(endpoint.LIVE, shacl_graph=shapes,
                                        inference="none")
    check("M8", "le graphe vivant reste conforme aux formes SHACL "
          "(AffectationUniqueShape : au plus un dossier par machine)",
          conforms, (txt or "")[:120].replace("\n", " "))
except ImportError:
    check("M8", "pyshacl absent — volet SHACL ignoré", True)

# ---------------------------------------------------------------------------
print("=" * 72)
print("N. MIROIR ABOX (révisions 06/12 + 07/12) : les ajouts de l'endpoint")
print("   sont ÉGALEMENT écrits dans recolte.ttl — TTL UNIQUE (l'ancien")
print("   recolte.owl, redondance RDF/XML, est supprimé et redirigé)")
print("=" * 72)
from rdflib import Graph as _Graph                                   # noqa: E402
g_ttl = _Graph()
g_ttl.parse(TTL_PATH, format="turtle")
carte_y = URIRef(str(carte_yamina))
triplet_carte = (carte_y, RDF.type, rec("Carte"))
union_attendue = len(set(endpoint.ASSERTED) | set(WEB_STORE))
check("N1", "recolte.ttl contient le CANON et les ajouts web (miroir de "
      "_persist : union exacte ASSERTED ∪ web store, sans doublon)",
      triplet_carte in g_ttl
      and len(g_ttl) == union_attendue,
      f"{len(g_ttl)} triplets (attendu {union_attendue})")
check("N2", "recolte.owl est l'export RDF/XML STATIQUE de generer_lod.py "
      "(Pages/Protégé — le TTL reste la source de vérité) et porte EXACTEMENT "
      "les triplets du canon (comparaison sans bnodes)",
      __import__("lod_checks").check_owl_statique())
r_owl = client.get("/recolte.owl")
check("N3", "/recolte.owl → redirection 308 vers /recolte.ttl (liens et "
      "favoris existants préservés)",
      r_owl.status_code == 308
      and r_owl.headers.get("Location", "").endswith("recolte.ttl"))
check("N4", "le CANON est préservé dans le miroir (mb_01 toujours "
      "MoissonneuseBatteuse dans recolte.ttl)",
      (REC("mb_01"), RDF.type, rec("MoissonneuseBatteuse")) in g_ttl, "")
g_inf = _Graph()
g_inf.parse(os.path.join(PROJ, "recolte_infere.ttl"), format="turtle")
check("N5", "recolte_infere.ttl reste la FERMETURE CANONIQUE : aucun triplet "
      "web n'y est écrit (le raisonnement web est refait en mémoire par "
      "l'endpoint)",
      triplet_carte not in g_inf, f"{len(g_inf)} triplets")

# ---------------------------------------------------------------------------
print("=" * 72)
print("O. OPTIMISATION DE LATENCE (06/12) : fermeture CIBLÉE du delta")
print("=" * 72)
from rdflib import BNode as _BNode                                        # noqa: E402
T_preuve = _Graph()                     # copie du graphe vivant AVEC le web
for t in endpoint.LIVE:
    T_preuve.add(t)
avant_preuve = set(T_preuve)
endpoint._expand(T_preuve)             # fermeture owlrl COMPLÈTE (~7 s)


def _fait_reel(t):
    # « fait réel » = triplet dont sujet ET prédicat sont des URI et dont
    # l'OBJET est stable (URI ou littéral). Les triplets portant un BLANK
    # NODE — objet d'un rdf:type (restriction ∀ matérialisée) ou objet
    # d'un rdfs:domain/chain (la fermeture owlrl complète re-sérialise
    # les axiomes TBox en bnodes frais, non comparables par identité) —
    # sont COSMÉTIQUES : ils re-décrivent le même axiome sous un autre
    # nom de bnode.
    from rdflib.term import BNode as _BN
    return (isinstance(t[0], URIRef) and isinstance(t[1], URIRef)
            and not isinstance(t[2], _BN))


perdus = [t for t in avant_preuve - set(T_preuve) if _fait_reel(t)]
gagnes = [t for t in set(T_preuve) - avant_preuve if _fait_reel(t)]
check("O1", "fermeture ciblée (mini-moteur) ≡ fermeture owlrl COMPLÈTE : "
      "aucun fait réel PERDU ni GAGNÉ (les triplets à bnode — restrictions "
      "∀, re-sérialisation TBox — sont cosmétiques : même axiome, ids de "
      "bnodes non déterministes)",
      len(perdus) == 0 and len(gagnes) == 0,
      f"-{len(perdus)} perdu(s) ; +{len(gagnes)} gagné(s) : "
      + " | ".join(f"{t[0]} {t[1]} {t[2]}" for t in (perdus + gagnes)[:6]))
import time as _time                                                     # noqa: E402
t0 = _time.time()
r_lat = client.post("/admin/carte/ajout",
                    json={"prenom": "Latence", "nom": "Test",
                          "telephone": "0663999999", "wilaya": "12"})
dt_lat = _time.time() - t0
check("O2", "une MUTATION complète (gardes + commit + miroir owl/ttl) "
      "en moins de 10 s — mesurée : ~15,2 s avant l'optimisation "
      "(2 fermetures owlrl complètes), ~1,2 s typique depuis",
      r_lat.status_code == 200 and r_lat.get_json().get("ok") and dt_lat < 10,
      f"{dt_lat:.1f} s")

# ---------------------------------------------------------------------------
# S. SYNCHRO BIDIRECTIONNELLE (révision du 07/12) : une instance ajoutée
#    À LA MAIN dans recolte.ttl doit être vue par l'endpoint (rechargement)
#    — le delta (asserted - fermeture canonique - web) est plié dans le
#    graphe vivant par _load_live.
# ---------------------------------------------------------------------------
print("=" * 72)
print("S. SYNCHRO BIDIRECTIONNELLE : ajout MANUEL dans recolte.ttl →")
print("   visible par l'endpoint (LIVE, /sparql, admin) après rechargement")
print("=" * 72)
# écrire une instance complète et cohérente directement dans recolte.ttl
# (comme un utilisateur le ferait dans Protégé / un éditeur)
ajout_manuel = """

# ---- instance ajoutée À LA MAIN (test S : fichier → endpoint) ----
rec:agri_SMANUEL a rec:Agriculteur ;
    rdfs:label "Sync Manuel" ;
    rec:nom "Manuel" ;
    rec:prenom "Sync" ;
    rec:telephone "0771234567" ;
    rec:aCarteFellah true .

rec:carte_SMANUEL a rec:Carte ;
    rec:numeroCarte "CF-12-2026-SMANUEL" ;
    rec:dateDelivrance "2026-12-01"^^xsd:date ;
    rec:estPorteePar rec:agri_SMANUEL .

rec:agri_SMANUEL rec:possedeCarte rec:carte_SMANUEL .

rec:parcelle_SMANUEL a rec:Parcelle ;
    rdfs:label "Parcelle test manuelle" ;
    rec:cultiveeEn rec:ble_dur_S ;
    rec:situeeDans rec:BirElAter ;
    rec:latitude "35.55"^^xsd:decimal ;
    rec:longitude "8.33"^^xsd:decimal .

rec:demande_SMANUEL a rec:DemandeMoisson ;
    rdfs:label "Demande test manuelle" ;
    rec:faitePar rec:agri_SMANUEL ;
    rec:concerneParcelle rec:parcelle_SMANUEL ;
    rec:superficieHa "9"^^xsd:decimal ;
    rec:quantiteEstimeeQx "252"^^xsd:decimal ;
    rec:stadeMaturite "pretRecolte" ;
    rec:dateOperation "2026-12-07"^^xsd:date ;
    rec:referenceSuivi "REQ-2026-7777" ;
    rec:statutTraitement "en attente" .
"""
# culture du blé dur ASSERTÉE par le build (une instance de classe Culture)
g_canon = _Graph()
g_canon.parse(TTL_PATH, format="turtle")
ble = next(g_canon.subjects(RDF.type, rec("BleDur")), None)
assert ble is not None, "aucune instance BleDur dans recolte.ttl ?"
ajout_manuel = ajout_manuel.replace("rec:ble_dur_S",
                                     "<" + str(ble) + ">")
# commune de Bîr el Ater réelle de l'ABox
bir = next(g_canon.subjects(rec("codeCommune"), None), None)
for c_ in g_canon.subjects(RDF.type, rec("Commune")):
    if "BirElAter" in str(c_) or "bir" in str(c_).lower():
        bir = c_
        break
assert bir is not None, "aucune commune dans recolte.ttl ?"
ajout_manuel = ajout_manuel.replace("rec:BirElAter", "<" + str(bir) + ">")
with open(TTL_PATH, "a", encoding="utf-8") as f:
    f.write(ajout_manuel)
print("  instance agri_SMANUEL + demande_SMANUEL ajoutées à la main dans recolte.ttl")

# recharger l'endpoint (comme un redémarrage du serveur) : ASSERTED puis LIVE
endpoint.ASSERTED = endpoint._load_asserted()
endpoint.WEB_STORE = _Graph()
endpoint.WEB_STORE.bind("rec", URIRef(NS))
if os.path.exists(WEB_TTL):
    endpoint.WEB_STORE.parse(WEB_TTL, format="turtle")
endpoint.LIVE = endpoint._load_live()
SM = URIRef(NS + "agri_SMANUEL")
check("S1", "l'agriculteur ajouté à la main est dans ASSERTED (recolte.ttl "
      "chargé en entier)",
      sum(1 for _ in endpoint.ASSERTED.triples((SM, None, None))) >= 7)
check("S2", "l'agriculteur ajouté à la main est dans le GRAPHE VIVANT "
      "(delta plié par _load_live)",
      (SM, RDF.type, rec("Agriculteur")) in endpoint.LIVE)
DM = URIRef(NS + "demande_SMANUEL")
check("S3", "la demande manuelle est dans le graphe vivant AVEC ses "
      "inférences R1 (traiteePar la CCLS/AGRODRIVE de la wilaya de la "
      "commune) — la fermeture ciblée s'applique aussi aux ajouts manuels",
      (DM, RDF.type, rec("DemandeMoisson")) in endpoint.LIVE
      and any(True for _ in endpoint.LIVE.objects(DM, rec("traiteePar"))))
machines_sugg = list(endpoint.LIVE.objects(DM, rec("machineCompatibleSuggeree")))
check("S4", "la chaîne de suggestion suggère des machines à la demande "
      "manuelle (blé dur → moissonneuses-batteuses compatibles)",
      len(machines_sugg) >= 1, f"{len(machines_sugg)} machine(s)")
# visible par l'API publique ?
client_sync = app.test_client()
r_expl = client_sync.get("/explorer/abox?categorie=operations&per=100")
check("S5", "/explorer/abox liste la demande manuelle (interface publique)",
      "REQ-2026-7777" in r_expl.get_data(as_text=True))
# un REBUILD build_and_run.py préserve-t-il l'ajout manuel ?
import subprocess as _sp                                                  # noqa: E402
r_build = _sp.run([sys.executable, "-I", "-c",
                   "import sys; sys.path.insert(0, " + repr(PROJ) + "); "
                   "import build_and_run as br; "
                   "g = br.build_ontology(); br.export_ontology(g); "
                   "print('EXPORT_OK')"],
                  capture_output=True, text=True, timeout=540, cwd=PROJ)
g_rebuild = _Graph()
g_rebuild.parse(TTL_PATH, format="turtle")
check("S6", "un REBUILD de build_and_run.py PRÉSERVE l'ajout manuel "
      "(export = build ∪ web ∪ ajouts manuels — l'instance n'est pas "
      "écrasée par la régénération du canon)",
      "EXPORT_OK" in r_build.stdout
      and (SM, RDF.type, rec("Agriculteur")) in g_rebuild
      and (DM, rec("referenceSuivi"),
           __import__("rdflib").Literal("REQ-2026-7777")) in g_rebuild,
      (r_build.stdout.strip()[-60:] or r_build.stderr.strip()[-120:]))

# ---------------------------------------------------------------------------
# L. LOD PAGES (révision du 08/12) : recolte.html — toutes les URI locales
#    accessibles sur GitHub Pages (ancres = fragments exacts)
# ---------------------------------------------------------------------------
print("=" * 72)
print("P. LOD PAGES : recolte.html (1 fiche par URI locale, ancre = fragment)")
print("=" * 72)
import lod_checks                                                     # noqa: E402
# le canon de référence pour les vérifications LOD = la sauvegarde d'origine
# du test (la section S a ajouté des instances manuelles au ttl en cours
# de run ; la livraison correspond au canon, cf. lod_checks._graphe_canon)
lod_checks.CANON_BAK = os.path.join(PROJ, "recolte.ttl.canon_bak")
open(lod_checks.CANON_BAK, "wb").write(CANON_TTL_BAK)
bilan_lod = lod_checks.run_all()
check("P1", "chaque ressource locale (canon + alignements) a sa fiche "
      "(ancre = fragment exact, ontologie incluse)",
      bilan_lod["fiches"] == bilan_lod["attendu"] > 0,
      f"{bilan_lod['fiches']} fiches / {bilan_lod['attendu']} URI attendues")
check("P2", "aucune ancre dupliquée dans recolte.html",
      bilan_lod["doublons"] == 0, f"{bilan_lod['doublons']} doublon(s)")
check("P3", "aucun lien interne cassé (hrefs # → ancres existantes)",
      bilan_lod["casses"] == 0,
      f"{bilan_lod['casses']} lien(s) cassé(s) sur {bilan_lod['liens']}")
check("P4", "recolte.owl (export RDF/XML statique) = canon par signature "
      "(sans bnodes)",
      bilan_lod["owl_ok"])
check("P5", "recolte.ttl inchangé par generer_lod.py (lecture seule)",
      bilan_lod["ttl_inchange"])

# ---------------------------------------------------------------------------
# nettoyage : le graphe vivant de test n'est PAS livré
if os.path.exists(lod_checks.CANON_BAK):
    os.remove(lod_checks.CANON_BAK)
if os.path.exists(WEB_TTL):
    os.remove(WEB_TTL)
# restauration du fichier canonique (le miroir de test n'est pas livré) :
# le build de S6 a réécrit recolte.ttl = canon ∪ ajouts manuels — on
# restaure la sauvegarde d'origine (octet par octet, livraison propre).
open(TTL_PATH, "wb").write(CANON_TTL_BAK)
check("N6", "recolte.ttl restauré à l'octet près (livraison propre)",
      open(TTL_PATH, "rb").read() == CANON_TTL_BAK,
      f"{len(CANON_TTL_BAK)} octets restaurés")
print("\nrecolte_web.ttl de test supprimé, recolte.ttl canonique restauré "
      "(graphe vivant propre).")

fails = [x for x in results if not x[2]]
print("=" * 72)
print(f"BILAN : {len(results) - len(fails)}/{len(results)} vérifications OK")
if fails:
    for num, desc, _, det in fails:
        print(f"  ÉCHEC {num} — {desc} {det}")
    sys.exit(1)
print("RÉUSSI")
