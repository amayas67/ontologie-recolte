#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
endpoint.py — Serveur « réel » pour l'ontologie « Récolte » (Flask + rdflib + owlrl)
====================================================================================
Évolution du simple endpoint SPARQL statique vers un vrai serveur Linked Data :

  GET  /                          : console SPARQL interactive (SELECT / ASK)
  GET  /hassad                    : les DEUX formulaires hassad.dz (n°1 et n°2),
                                    validés EN DIRECT par le raisonneur OWL 2 RL
  POST /hassad/demande            : formulaire n°1 — éligibilité (carte fellah),
                                    création des triplets + raisonnement + verdict
  POST /hassad/declaration        : formulaire n°2 (stade de maturité compris,
                                    révision 05/12) — cohérence OWL (règle du T2)
  GET/POST /sparql?query=...      : endpoint SPARQL (JSON SPARQL Results + CORS)
  GET  /ontologie-recolte/recolte : NÉGOCIATION DE CONTENU Linked Data
        (text/turtle | application/rdf+xml | application/ld+json | 303 -> HTML)
  GET  /recolte.ttl | /recolte_infere.ttl : fichiers RDF (bon MIME)
                                    (/recolte.owl → redirection vers /recolte.ttl)
  GET  /doc                       : index du vocabulaire
  GET  /doc/<Concept>             : page de ressource déréférençable (+ ?format=ttl)
  GET  /admin?profil=cartes       : back-office — CARTES FELLAH : recensement,
                                    attribution (conversion des déclarations du
                                    bénéficiaire en demandes) et révocation
  GET  /admin/cartes              : cartes recensées (base + web) — JSON
  POST /admin/carte/ajout         : ajouter/attribuer une carte ; si le
                                    bénéficiaire avait fait des déclarations
                                    (sans carte), elles DEVIENNENT DES DEMANDES
  POST /admin/carte/revocation    : révoquer une carte recensée (titre invalide :
                                    refusé au formulaire n°1, lien titulaire coupé)

Le serveur est VIVANT : chaque soumission hassad ACCEPTÉE ajoute ses triplets
assertés au graphe servi par /sparql (persistés dans recolte_web.ttl ET
MIROIRÉS dans recolte.ttl — régénéré à chaque mutation : canon ∪ web,
cf. _persist — la source de vérité UNIQUE depuis la révision du 07/12 ;
recolte.owl, redondance RDF/XML, est supprimé), puis le raisonneur recalcule
les inférences. Une soumission qui rend l'ontologie incohérente est REFUSÉE
(équivalent fonctionnel du test T2).

SYNCHRONISATION BIDIRECTIONNELLE avec recolte.ttl (révision du 07/12) :
  - endpoint → fichier : _persist réécrit recolte.ttl = ASSERTED ∪ web store ;
  - fichier → endpoint : les instances ajoutées À LA MAIN dans recolte.ttl
    (Protégé / éditeur) sont chargées par _load_asserted puis pliées dans le
    graphe vivant par _load_live (fermeture ciblée du delta) : visibles par
    /sparql, l'explorateur et le back-office après redémarrage.

Lancement dev   :  python endpoint.py                -> http://127.0.0.1:5000
Lancement prod  :  gunicorn -b 0.0.0.0:$PORT endpoint:app   (voir Dockerfile)
====================================================================================
"""

import copy
import json
import os
import re
import sys
import threading
from datetime import date

from flask import Flask, request, jsonify, redirect, Response
from rdflib import Graph, URIRef, Literal, BNode
from rdflib.namespace import RDF, RDFS, OWL, XSD, SKOS
import owlrl

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
TTL_PATH = os.path.join(HERE, "recolte.ttl")
INF_TTL = os.path.join(HERE, "recolte_infere.ttl")
WEB_TTL = os.path.join(HERE, "recolte_web.ttl")          # ABox « vivante » (soumissions)

BASE = "https://amayas67.github.io/ontologie-recolte/recolte"
NS = BASE + "#"


def rec(name):
    return URIRef(NS + name)


app = Flask(__name__)
# Back-office admin OUVERT : aucune authentification (choix pédagogique),
# accessible directement par quiconque atteint l'URL /admin.


# --- Chargement des graphes --------------------------------------------------
def _load_asserted():
    """Graphe ASSERTÉ : TOUT recolte.ttl (canon DU BUILD + miroir web + AJOUTS
    MANUELS — la source de vérité unique, révision du 07/12), sinon
    reconstruction par build_and_run.build_ontology(). Les instances ajoutées
    à la main dans le fichier sont donc dans ASSERTED : _persist les
    réécrit, _load_live les plie dans le graphe vivant."""
    g = Graph()
    if os.path.exists(TTL_PATH):
        g.parse(TTL_PATH, format="turtle")
    else:
        import build_and_run as br
        g = br.build_ontology()
    return g


def _expand(g):
    """Fermeture OWL 2 RL + règles R1/R2 (traiteePar INFÉRÉE, diagramme cible)."""
    import build_and_run as br
    br.infer(g)


# --- Fermeture CIBLÉE du delta (optimisation de latence du 06/12) -----------
# Une mutation payait ~15,2 s : DEUX fermetures OWL 2 RL complètes du graphe
# vivant (~7,5 s chacune — owlrl n'a pas de mode incrémental et retraite les
# ~19 600 triplets, schéma TBox compris, alors qu'il est immuable au
# runtime). Or le graphe vivant est DÉJÀ fermé (recolte_infere.ttl = fermeture
# canonique + fermetures des mutations précédentes) et la fermeture OWL RL
# est MONOTONE : fermer (G_fermé + Δ) = G_fermé + fermeture(Δ ∪ supports).
# Le mini-moteur ci-dessous dérive donc les seules inférences NOUVELLES, sur
# le voisinage des individus touchés (racines = sujets/objets des triplets
# ajoutés), avec les règles OWL RL utiles aux gardes et aux lectures des
# routes — chacune précalculée en MAPS depuis le schéma (une seule fois) :
#   - scm-sco       : types super-classes (fermeture transitive subClassOf,
#                     equivalentClass pris dans les deux sens) ;
#   - scm-dom/rng   : typage domain/range des propriétés utilisées ;
#   - prp-inv       : propriétés inverses (aFait, estPorteePar…) ;
#   - prp-spo1      : sous-propriété → super-propriété (moissonCompatibleAvec
#                     ⊑ compatibleAvec) ;
#   - prp-spo2      : chaînes de propriétés (machineCompatibleSuggeree =
#                     concerneParcelle ∘ cultiveeEn ∘ moissonCompatibleAvec⁻) ;
#   - cls-avf/hv    : restrictions ∀ (DemandeMoisson ⊑ ∀faitePar.(aCarte-
#                     Fellah = vrai) → booléen du déclarant, garde T2a) ;
#   - cls-hv2       : le porteur d'une valeur hasValue est typé par la
#                     restriction (carteRevoquee = true → CarteRevoquee) ;
#   - R1/R2         : traiteePar selon le canal (CCLS/AGRODRIVE vs DSA) ;
# le tout en boucles indexées rdflib (pas de re-fermeture du schéma). Les
# gardes et lectures des routes portent toujours sur la copie intégrale T.
# Repli de sécurité : voisinage > 2 500 nœuds (cas pathologique) → fermeture
# owlrl complète — la correction prime sur la latence. Équivalence vérifiée
# par les 84 tests (sections B/E/M : verdicts, conversion, suggestions).

_SCHEMA_PREDS = (
    RDFS.subClassOf, RDFS.subPropertyOf, RDFS.domain, RDFS.range,
    OWL.equivalentClass, OWL.equivalentProperty, OWL.inverseOf,
    OWL.onProperty, OWL.allValuesFrom, OWL.someValuesFrom, OWL.hasValue,
    OWL.disjointWith, OWL.propertyChainAxiom, OWL.unionOf,
    OWL.intersectionOf, OWL.complementOf, OWL.oneOf, RDF.first, RDF.rest,
)
_SCHEMA_TYPES = {
    OWL.Class, OWL.Restriction, OWL.ObjectProperty, OWL.DatatypeProperty,
    OWL.FunctionalProperty, OWL.InverseFunctionalProperty,
    OWL.TransitiveProperty, OWL.SymmetricProperty, OWL.AsymmetricProperty,
    OWL.ReflexiveProperty, OWL.IrreflexiveProperty, RDFS.Datatype, RDFS.Class,
}
_SCHEMA_CACHE = None


def _schema_of(g):
    """Schéma TBox extrait du graphe (axiomes, restrictions bnode, listes
    rdf:List des chaînes) — mis en cache (immuable au runtime)."""
    global _SCHEMA_CACHE
    if _SCHEMA_CACHE is None:
        sch = Graph()
        sch.bind("rec", URIRef(NS))   # ← NS (…/recolte#), pas BASE
        for t in g:
            (sp, pp, op) = t
            if pp in _SCHEMA_PREDS or (pp == RDF.type and op in _SCHEMA_TYPES):
                sch.add(t)
        _SCHEMA_CACHE = sch
    return _SCHEMA_CACHE


def _delta_roots(triples):
    """Racines du voisinage : sujets et objets non littéraux des triplets du
    delta (formulaire, carte, machine, décision, conversion…)."""
    out = set()
    for t in triples:
        if isinstance(t[0], (URIRef, BNode)):
            out.add(t[0])
        if isinstance(t[2], (URIRef, BNode)):
            out.add(t[2])
    return out


_TBOX = None


def _tbox(g):
    """Maps TBox précalculées depuis le schéma en cache : ancêtres de
    classes, restrictions ∀ (héritées), hasValue, chaînes de propriétés,
    domain/range, inverses. Construites UNE fois (schéma immuable)."""
    global _TBOX
    if _TBOX is None:
        sch = _schema_of(g)
        parents = {}
        for c, _, sup in sch.triples((None, RDFS.subClassOf, None)):
            parents.setdefault(c, set()).add(sup)
        # owl:equivalentClass ≡ subClassOf dans les DEUX sens (le raisonneur
        # complet matérialise les types à travers, p. ex. CarteRevoquee ≡
        # restriction hasValue(carteRevoquee = true))
        for a, _, b in sch.triples((None, OWL.equivalentClass, None)):
            parents.setdefault(a, set()).add(b)
            parents.setdefault(b, set()).add(a)
        anc = {}
        for c in parents:
            pile, vus = list(parents[c]), set()
            while pile:
                y = pile.pop()
                if y in vus:
                    continue
                vus.add(y)
                pile.extend(parents.get(y, ()))
            anc[c] = vus
        onprop = {b: pr for b, pr in sch.subject_objects(OWL.onProperty)}
        avf = {b: cls for b, cls in sch.subject_objects(OWL.allValuesFrom)
               if b in onprop}
        hv = {b: (onprop[b], v) for b, v in sch.subject_objects(OWL.hasValue)
              if b in onprop}
        avf_cls = {}
        for c, _, r in sch.triples((None, RDFS.subClassOf, None)):
            if r in avf:
                avf_cls.setdefault(c, []).append((onprop[r], avf[r]))
        avf_flat = {}
        for c in set(list(avf_cls) + list(anc)):
            lst = list(avf_cls.get(c, ()))
            for a in anc.get(c, ()):
                lst.extend(avf_cls.get(a, ()))
            if lst:
                avf_flat[c] = lst
        chains = {}
        for P, _, lst in sch.triples((None, OWL.propertyChainAxiom, None)):
            seq, node = [], lst
            while node is not None and node != RDF.nil:
                first = sch.value(node, RDF.first)
                if first is None:
                    break
                seq.append(first)
                node = sch.value(node, RDF.rest)
            if len(seq) >= 2:
                # (fix du 07/12) RÉSOLUTION DES MAILLONS INVERSES : un
                # maillon bnode portant owl:inverseOf p signifie « suivre p
                # à l'ENVERS » (g.subjects(p, v)). Le suivi direct par
                # g.objects(v, bnode) ne matche jamais rien (l'inverse
                # n'est pas matérialisée sous ce bnode) : la suggestion de
                # machines dépendait d'un artefact de sérialisation (ids
                # _:Nxxx partagés par hasard entre parses) — comportement
                # non-déterministe build à build.
                seq2 = []
                for maillon in seq:
                    if isinstance(maillon, BNode):
                        inv_p = sch.value(maillon, OWL.inverseOf)
                        seq2.append((inv_p, True) if inv_p is not None
                                    else None)
                    else:
                        seq2.append((maillon, False))
                if all(m is not None for m in seq2):
                    chains[P] = seq2
        dom, rng = {}, {}
        for p, c in sch.subject_objects(RDFS.domain):
            dom.setdefault(p, []).append(c)
        for p, c in sch.subject_objects(RDFS.range):
            rng.setdefault(p, []).append(c)
        inv = {}
        for p, q in sch.subject_objects(OWL.inverseOf):
            inv[p] = q
            inv[q] = p
        parents_p = {}
        for p, _, sup in sch.triples((None, RDFS.subPropertyOf, None)):
            parents_p.setdefault(p, set()).add(sup)
        sous_props = {}
        for p in parents_p:
            pile, vus = list(parents_p[p]), set()
            while pile:
                y = pile.pop()
                if y in vus:
                    continue
                vus.add(y)
                pile.extend(parents_p.get(y, ()))
            sous_props[p] = vus
        _TBOX = (anc, avf_flat, hv, chains, dom, rng, inv, sous_props)
    return _TBOX


def _voisinage(g, roots):
    """Nœuds du voisinage de fermeture : 4 sauts en aval des racines (chaîne
    géographique dossier → parcelle → commune → wilaya, culture) puis 2
    niveaux d'arêtes inverses (organismes couvreWilaya, machines
    moissonCompatibleAvec, parcelles cultiveeEn, dossiers concerneParcelle)
    + 1 saut aval des nœuds trouvés (types, nomMachine, statut…)."""
    n, vus = set(roots), set()
    frontier = set(roots)
    for _ in range(4):
        suivants = set()
        for x in frontier:
            if x in vus or not isinstance(x, (URIRef, BNode)):
                continue
            vus.add(x)
            for p, o in g.predicate_objects(x):
                if isinstance(o, (URIRef, BNode)):
                    n.add(o)
                    suivants.add(o)
        frontier = suivants - vus
        if not frontier:
            break
    BACK = (rec("couvreWilaya"), rec("moissonCompatibleAvec"),
            rec("compatibleAvec"), rec("cultiveeEn"), rec("concerneParcelle"))
    for _ in range(2):
        nouveaux = set()
        for x in list(n):
            if not isinstance(x, (URIRef, BNode)):
                continue
            for pred in BACK:
                for src in g.subjects(pred, x):
                    if src not in n:
                        n.add(src)
                        nouveaux.add(src)
        if not nouveaux:
            break
        for src in nouveaux:
            for p, o in g.predicate_objects(src):
                if isinstance(o, (URIRef, BNode)):
                    n.add(o)
    return n


def _infer_fast(g, roots):
    """Applique les règles ciblées au voisinage des racines (cf. commentaire
    de bloc). Retourne False si le voisinage est trop large (repli fermeture
    complète)."""
    anc, avf_flat, hv, chains, dom, rng, inv, sous_props = _tbox(g)
    n = _voisinage(g, roots)
    if len(n) > 2500:
        return False
    dm, dp = rec("DemandeMoisson"), rec("DeclarationProduction")
    ccls, agd, dsa = rec("CCLS"), rec("AGRODRIVE"), rec("DSA")
    tp, cp = rec("traiteePar"), rec("concerneParcelle")
    sd, dw, cw = rec("situeeDans"), rec("dansWilaya"), rec("couvreWilaya")

    # Le SPARQL R1/R2 d'origine (build_and_run) tourne sur le graphe FERMÉ où
    # les types super-classes sont matérialisés : « ?d a rec:DemandeMoisson »
    # y matche aussi les instances des SOUS-CLASSES de DemandeMoisson, et le
    # traiteur du canal peut être typé par une sous-classe de CCLS/AGRODRIVE/
    # DSA. On reproduit ce matching par ensembles de sous-classes — JAMAIS
    # par les super-classes (sinon « Organisme » matcherait les DEUX canaux).
    def _avec_sous(cl):
        return {cl} | {t for t, a in anc.items() if cl in a}

    dm_tous = _avec_sous(dm)
    dp_tous = _avec_sous(dp)
    canal_dm = _avec_sous(ccls) | _avec_sous(agd)
    canal_dp = _avec_sous(dsa)
    for _ in range(3):                       # point fixe léger (2 tours utiles)
        avant = len(g)
        aj = set()
        for x in n:
            for p, o in g.predicate_objects(x):
                q = inv.get(p)
                if q is not None and (o, q, x) not in g:
                    aj.add((o, q, x))
                for sup in sous_props.get(p, ()):   # prp-spo1 : super-propriété
                    if (x, sup, o) not in g:
                        aj.add((x, sup, o))
                for c in dom.get(p, ()):
                    if (x, RDF.type, c) not in g:
                        aj.add((x, RDF.type, c))
                for c in rng.get(p, ()):
                    if isinstance(o, URIRef) and (o, RDF.type, c) not in g:
                        aj.add((o, RDF.type, c))
            for c in g.objects(x, RDF.type):
                for a in anc.get(c, ()):
                    # owl:Thing n'est PAS matérialisé par la fermeture owlrl
                    # du build (0 occurrence dans recolte_infere.ttl) —
                    # équivalence stricte : on ne l'ajoute pas non plus.
                    if a not in (OWL.Thing, OWL.Nothing) \
                            and (x, RDF.type, a) not in g:
                        aj.add((x, RDF.type, a))
                for pr, B in avf_flat.get(c, ()):
                    for y in g.objects(x, pr):
                        if (y, RDF.type, B) not in g:
                            aj.add((y, RDF.type, B))
                if c in hv:
                    pr, v = hv[c]
                    if (x, pr, v) not in g:
                        aj.add((x, pr, v))
        # cls-hv2 (sens inverse) : quiconque PORTE la valeur d'une restriction
        # hasValue est typé par elle — carteRevoquee = true → CarteRevoquee,
        # machineSupprimee = true → MachineSupprimee (disjointe de Machine :
        # la fermeture complète du build dérive ces types, le mini-moteur
        # aussi, sinon l'équivalence O1 échoue).
        for x in n:
            for B, (pr, v) in hv.items():
                if (x, pr, v) in g and (x, RDF.type, B) not in g:
                    aj.add((x, RDF.type, B))
        for P, seq in chains.items():
            for x in n:
                vals = [x]
                for (p, envers) in seq:
                    suivants = set()
                    for v in vals:
                        if envers:            # maillon inverse : g.subjects
                            suivants.update(g.subjects(p, v))
                        else:                 # maillon direct : g.objects
                            suivants.update(g.objects(v, p))
                    vals = suivants
                    if not vals:
                        break
                for z in vals:
                    if (x, P, z) not in g:
                        aj.add((x, P, z))
        for x in n:                          # R1/R2 : canal du diagramme cible
            types_x = set(g.objects(x, RDF.type))
            canal = (canal_dm if types_x & dm_tous
                     else canal_dp if types_x & dp_tous else None)
            if canal:
                for p in g.objects(x, cp):
                    for c in g.objects(p, sd):
                        for w in g.objects(c, dw):
                            for o in g.subjects(cw, w):
                                if any((o, RDF.type, t) in g for t in canal):
                                    if (x, tp, o) not in g:
                                        aj.add((x, tp, o))
        for t in aj:
            g.add(t)
        if len(g) == avant:
            break
    return True


def _expand_delta(g, roots):
    """Fermeture CIBLÉE : dérive les inférences nouvelles sur le voisinage
    des individus touchés (mini-moteur, cf. commentaire de bloc) et les
    réinjecte dans g — le graphe canonique étant déjà fermé, le résultat est
    identique à la fermeture complète (monotonie). Racines vides → rien à
    faire (chargement sans web store : plus de re-fermeture inutile).
    """
    roots = {r for r in roots if isinstance(r, (URIRef, BNode))}
    if not roots:
        return g
    if not _infer_fast(g, roots):
        return _expand(g)                    # repli : correction d'abord
    return g


ALIGN_TTL = os.path.join(HERE, "recolte-alignements.ttl")  # sameAs Wikidata (58 wilayas + communes)


def _load_live():
    """Graphe INFÉRÉ vivant : recolte_infere.ttl (+ recolte_web.ttl si présent)
    + recolte-alignements.ttl (owl:sameAs Wikidata VERSION VÉRIFIÉE : les 58
    wilayas par code officiel P300 DZ-xx, et 1219 communes dont CHAQUE cible
    est typée P31=Q2989398 « commune of Algeria » dans la bonne wilaya —
    requête SPARQL du 04/12/2026 + contrôle automatique type/wilaya par
    ligne ; Aïn Meran exclue : Wikidata la rattache à Relizane alors que
    l'ABox (découpage officiel) la place à Chlef). Les liaisons sameAs sont
    chargées APRÈS la fermeture OWL (les fichiers inférés restent canoniques)
    pour ne pas créer de clones fantômes des entités Wikidata non chargées.
    Les machines retirées du parc (back-office admin : rec:machineSupprimee =
    true, typées MachineSupprimee — disjointe de Machine) voient leurs
    compatibilités culture neutralisées AVANT la fermeture : la chaîne
    machineCompatibleSuggeree ⊑ concerneParcelle ∘ cultiveeEn ∘
    moissonCompatibleAvec⁻ ne peut plus les suggérer. Idem, depuis la révision
    « parc » du 06/12, pour les MACHINES REPRISES par l'ADMINISTRATEUR
    (rec:machineReprise : l'affectation machineAffectee est coupée du graphe
    vivant — la machine redevient disponible ; une machine n'est affectée
    qu'à un seul agriculteur à la fois) et les DÉCISIONS admin du web store
    (statut/machineAffectee/motifRejet : la décision PRIME sur l'ABox
    canonique — sinon la fermeture owlrl identifierait deux valeurs de la
    propriété fonctionnelle statutTraitement par owl:sameAs puis les
    dupliquerait partout). Idem, depuis la révision 05/12, pour les CARTES
    RÉVOQUÉES (rec:carteRevoquee : lien titulaire coupé), les DÉCLARATIONS
    CONVERTIES en demandes (rec:declarationConvertie : type et traiteur
    DSA de l'ABox coupés — quantité et stade CONSERVÉS depuis la révision
    07/12, traiteePar re-inféré par R1 à la fermeture) et
    l'attribution aCarteFellah du back-office (le « vrai » web prime sur le
    « faux » de l'ABox canonique). recolte_infere.ttl reste CANONIQUE
    (fermeture) ; recolte.ttl (TTL UNIQUE depuis la révision du 07/12 :
    recolte.owl, redondance RDF/XML, est supprimé) porte en MIROIR les
    ajouts web de l'endpoint (canon ∪ web store, cf. _persist — le graphe
    vivant, lui, lit recolte_infere.ttl + recolte_web.ttl : les marqueurs
    web gardent la prime sur les liens canoniques).

    SYNCHRONISATION fichier → endpoint (révision du 07/12) : les instances
    ajoutées À LA MAIN dans recolte.ttl ne sont NI dans recolte_infere.ttl
    (fermeture canonique du build) NI dans recolte_web.ttl (soumissions) —
    le DELTA (asserted \\ inféré canonique) est plié ci-dessous dans le
    graphe vivant, puis fermé par la même fermeture ciblée que le web store
    (_expand_delta sur les racines du delta) : types hiérarchiques, R1/R2
    (traiteePar), suggestions de machines et gardes ∀ fonctionnent sur les
    ajouts manuels exactement comme sur les soumissions."""
    global _INF_SNAPSHOT
    if os.path.exists(INF_TTL):
        # recolte_infere.ttl n'est réécrit que par build_and_run.py (processus
        # séparé — l'endpoint est alors redémarré) : parsé UNE FOIS puis copié
        # en mémoire, le rechargement post-commit ne re-parse plus 23 000 lignes.
        if _INF_SNAPSHOT is None:
            snap = Graph()
            snap.parse(INF_TTL, format="turtle")
            _INF_SNAPSHOT = snap
        g = Graph()
        for pfx, uri in _INF_SNAPSHOT.namespaces():
            g.bind(pfx, uri, replace=True)
        for t in _INF_SNAPSHOT:
            g.add(t)
    else:
        import build_and_run as br
        g = br.reason(br.build_ontology())          # exporte aussi recolte_infere.ttl
    web_roots = set()
    if os.path.exists(WEB_TTL):
        w = Graph()
        w.parse(WEB_TTL, format="turtle")
        web_roots = _delta_roots(w)
        for t in w:
            g.add(t)
    # AJOUTS MANUELS (révision du 07/12) : le delta recolte.ttl \\
    # recolte_infere.ttl — tout triplet asserté dans le fichier qui n'est
    # ni dans la fermeture canonique ni dans le web store (plié ci-dessus)
    # — est ajouté au graphe vivant et fermé avec le web store (racines
    # communes).
    if _INF_SNAPSHOT is not None:
        inf_canon = set(_INF_SNAPSHOT)
        delta_manuel = [t for t in ASSERTED if t not in inf_canon]
        if delta_manuel:
            for t in delta_manuel:
                g.add(t)
            web_roots |= _delta_roots(delta_manuel)
        # machines retirées → couper la chaîne d'allocation (compatibilités
        # GÉNÉRALE et SOUS-PROPRIÉTÉ de moisson — révision « parc » du 06/12)
        # ET retirer les suggestions déjà inférées dans recolte_infere.ttl
        # (sinon la fermeture les garde : elles y sont sérialisées).
        supprimees = {s for s in g.subjects(rec("machineSupprimee"), None)}
        if supprimees:
            for m in supprimees:
                for pred in (rec("compatibleAvec"), rec("moissonCompatibleAvec")):
                    for t in list(g.triples((m, pred, None))):
                        g.remove(t)
                for t in list(g.triples((None, rec("machineCompatibleSuggeree"), m))):
                    g.remove(t)
        # MACHINES REPRISES (décision de l'ADMINISTRATEUR, back-office :
        # rec:machineReprise = true — révision « parc » du 06/12) : l'admin
        # a repris la machine qu'il avait affectée à un agriculteur
        # (moisson terminée, besoin ailleurs…) ; l'affectation
        # (machineAffectee) est COUPÉE du graphe vivant — la machine
        # redevient DISPONIBLE et affectable à un autre dossier (une
        # machine = un seul agriculteur à la fois : machineAffectee
        # inverse-fonctionnelle, sans cette coupe deux dossiers pointeraient
        # la même machine et la fermeture prp-ifp les identifierait par
        # owl:sameAs). L'ABox canonique garde l'affectation pour
        # l'historique (Q38/Q45/Q51) ; Q52 vérifie que le canon ne porte
        # aucun marqueur.
        for op in {s for s in g.subjects(rec("machineReprise"), None)}:
            for t in list(g.triples((op, rec("machineAffectee"), None))):
                g.remove(t)
        # CARTES RÉVOQUÉES (back-office admin : rec:carteRevoquee = true,
        # révision 05/12) : le lien titulaire → carte est COUPÉ dans le graphe
        # vivant — possedeCarte ET son inverse estPorteePar (couper un seul
        # des deux ne suffit pas : la fermeture re-materialise l'autre). Le
        # titre reste recensé (historique, typé CarteRevoquee par le
        # raisonneur) mais n'est plus VALABLE : le formulaire n°1 refuse ce
        # numéro et l'admin peut réattribuer un titre au titulaire.
        for c_ in {s for s in g.subjects(rec("carteRevoquee"), None)}:
            for t in list(g.triples((None, rec("possedeCarte"), c_))):
                g.remove(t)
            for t in list(g.triples((c_, rec("estPorteePar"), None))):
                g.remove(t)
        # DÉCLARATIONS CONVERTIES EN DEMANDES (l'admin a attribué une carte
        # fellah à un déclarant : rec:declarationConvertie = true) : le type
        # DeclarationProduction, la quantité (propriété du canal n°2 — son
        # domaine re-typerait l'opération en déclaration) et le traiteur DSA
        # inférés dans l'ABox de base sont coupés du graphe vivant. Sont
        # AUSSI coupés les types BLANK de l'opération (restrictions
        # matérialisées par la fermeture de l'ABox — p.ex. ∀traiteePar.DSA) :
        # sans cette coupe, la nouvelle fermeture re-dériverait l'ancien
        # canal (R1 infère la CCLS → cls-avf la typerait DSA → conflit des
        # disjonctions). Le type DemandeMoisson (web) et le stadeMaturite —
        # collecté par le formulaire n°2 depuis la révision 05/12 — y sont
        # déjà : la fermeture ré-infère traiteePar par R1 (CCLS/AGRODRIVE de
        # la wilaya) et les machines compatibles suggérées (compatibilités
        # assertées à la conversion, comme pour une demande).
        # (révision du 07/12) la quantité estimée est CONSERVÉE par la
        # conversion : quantiteEstimeeQx est portée par OperationRecolte
        # (les deux canaux l'estiment) — comme le stade de maturité.
        for op in {s for s in g.subjects(rec("declarationConvertie"), None)}:
            g.remove((op, RDF.type, rec("DeclarationProduction")))
            for t in list(g.triples((op, RDF.type, None))):
                if isinstance(t[2], BNode):
                    g.remove(t)
            for t in list(g.triples((op, rec("traiteePar"), None))):
                g.remove(t)
        # aCarteFellah : l'ATTRIBUTION d'une carte par l'admin (valeur « vrai »
        # assertée dans recolte_web.ttl) PRIME sur le « faux » de l'ABox
        # canonique — sinon le booléen fonctionnel porterait deux valeurs et
        # le graphe vivant serait incohérent (gardes ASK du T2). Les types
        # BLANK du titulaire (filler ∀faitePar « faux » matérialisé dans
        # l'inféré de base) sont coupés aussi : la fermeture les relirait
        # sinon pour re-materialiser le « faux » (cls-hv).
        for f in set(WEB_STORE.subjects(rec("aCarteFellah"),
                                        Literal(True, datatype=XSD.boolean))):
            for t in list(g.triples((f, rec("aCarteFellah"),
                                     Literal(False, datatype=XSD.boolean)))):
                g.remove(t)
            for t in list(g.triples((f, RDF.type, None))):
                if isinstance(t[2], BNode):
                    g.remove(t)
        # DÉCISIONS ADMIN (statut « traitée »/« rejetée », machineAffectee,
        # motifRejet — révision « parc » du 06/12) : la décision assertée dans
        # recolte_web.ttl PRIME sur la valeur de l'ABox canonique, comme
        # aCarteFellah ci-dessus. Sans cette coupe, décider un dossier de la
        # base (p. ex. re-traiter demande_A12 avec une autre machine) laisse
        # DEUX valeurs sur la propriété FONCTIONNELLE statutTraitement : la
        # fermeture owlrl (prp-fp) identifie alors les deux littéraux par
        # owl:sameAs puis eq-rep les duplique sur TOUTES les opérations (une
        # « traitée » recevrait aussi « en attente » — violations SHACL
        # MaxCount). Unique dans le graphe vivant, la décision reste
        # cohérente avec le raisonnement.
        for pred in (rec("statutTraitement"), rec("machineAffectee"),
                     rec("motifRejet")):
            for op in {s for s in WEB_STORE.subjects(pred, None)}:
                for t in list(g.triples((op, pred, None))):
                    if t not in WEB_STORE:
                        g.remove(t)
        # un dossier REJETÉ par décision web perd son affectation machine
        # (le rejet annule la décision d'affectation de l'admin).
        for op in {s for s in WEB_STORE.subjects(rec("statutTraitement"),
                                                 Literal("rejetée"))}:
            for t in list(g.triples((op, rec("machineAffectee"), None))):
                g.remove(t)
        # fermeture CIBLÉE de la part web uniquement : le graphe canonique
        # (recolte_infere.ttl) est DÉJÀ fermé — la fermeture complète coûtait
        # ~7,5 s par rechargement pour un résultat identique (monotonie).
        _expand_delta(g, web_roots)
        # Garde « canal » (révision « parc » du 06/12) : les suggestions de
        # machines ne concernent que les DEMANDES de moisson (le formulaire
        # n°2 « التصريح بالإنتاج » ne demande pas de machine — invariant Q7).
        # La chaîne OWL est ouverte sur toute opération : quand le
        # back-office ajoute une moissonneuse compatible avec toute une
        # espèce, on restreint ici les suggestions matérialisées aux demandes
        # (une déclaration convertie EST re-typée DemandeMoisson avant la
        # fermeture : elle garde donc ses suggestions).
        for op, m in list(g.subject_objects(rec("machineCompatibleSuggeree"))):
            if (op, RDF.type, rec("DemandeMoisson")) not in g:
                g.remove((op, rec("machineCompatibleSuggeree"), m))
    global _ALIGN_SNAPSHOT
    if os.path.exists(ALIGN_TTL):
        # idem : alignements immuables au runtime — parsés une seule fois
        if _ALIGN_SNAPSHOT is None:
            al = Graph()
            al.parse(ALIGN_TTL, format="turtle")
            _ALIGN_SNAPSHOT = al
        for t in _ALIGN_SNAPSHOT:
            g.add(t)                                # sameAs Wikidata (post-fermeture)
    return g


ASSERTED = _load_asserted()

# WEB_STORE est chargé AVANT le graphe vivant : _load_live() s'y appuie pour
# appliquer les patchs du back-office (cartes révoquées, déclarations
# converties, attribution aCarteFellah) sur l'ABox canonique inférée.
_INF_SNAPSHOT = None       # recolte_infere.ttl parsé une fois (immuable au runtime)
_ALIGN_SNAPSHOT = None     # idem recolte-alignements.ttl

WEB_STORE = Graph()                                  # triplets assertés des soumissions
WEB_STORE.bind("rec", URIRef(NS))    # …/recolte# (le canon du build)
if os.path.exists(WEB_TTL):
    WEB_STORE.parse(WEB_TTL, format="turtle")

LIVE = _load_live()
LOCK = threading.Lock()                              # protège LIVE + compteur d'URIs


def _max_web_id():
    mx = 0
    for s in set(LIVE.subjects()) | set(WEB_STORE.subjects()):
        m = re.search(r"WEB(\d+)$", str(s))
        if m:
            mx = max(mx, int(m.group(1)))
    return mx


_MAX_WEB = _max_web_id()


def _ask(g, body):
    return bool(g.query("PREFIX rec: <" + NS + ">\nASK { " + body + " }").askAnswer)


def _persist():
    """Écriture des ajouts faits via l'endpoint (révision du 06/12, demande
    de l'utilisateur : les ajouts ABox de l'endpoint doivent ÊTRE dans le
    fichier de l'ontologie ; révision du 07/12 : TTL UNIQUE — recolte.owl,
    pure redondance RDF/XML, est supprimé) :
    1. recolte_web.ttl — le store vivant, source du graphe au chargement ;
    2. MIROIR ABox : recolte.ttl (Turtle) est RÉGÉNÉRÉ = ASSERTED ∪ web
       store. ASSERTED charge TOUT recolte.ttl au démarrage (canon + miroir
       web précédent + AJOUTS MANUELS) : les ajouts manuels sont donc
       préservés par le miroir, et toute soumission hassad, carte, décision
       admin ou machine ajoutée apparaît dans le fichier ouvrable dans
       Protégé (le Turtle s'ouvre directement).
       recolte_infere.ttl reste la FERMETURE CANONIQUE (le raisonnement sur
       les données web est recalculé en mémoire par la fermeture ciblée
       _expand_delta à chaque mutation). L'union est un ensemble de
       triplets : réécrire n'accumule JAMAIS de doublon, et
       build_and_run.py replie lui aussi le web store (et les ajouts
       manuels) à l'export pour rester cohérent avec ce miroir."""
    WEB_STORE.serialize(destination=WEB_TTL, format="turtle", encoding="utf-8")
    miroir = Graph()
    for pfx, uri in ASSERTED.namespaces():
        miroir.bind(pfx, uri, replace=True)
    for pfx, uri in WEB_STORE.namespaces():
        miroir.bind(pfx, uri, replace=True)
    for t in ASSERTED:
        miroir.add(t)
    for t in WEB_STORE:
        miroir.add(t)
    miroir.serialize(destination=TTL_PATH, format="turtle", encoding="utf-8")


@app.after_request
def _cors(resp):
    resp.headers["Access-Control-Allow-Origin"] = "*"
    return resp


# --- Helpers métier ----------------------------------------------------------
# ---------------------------------------------------------------------------
# Gardes anti-doublons (audit OWL ↔ endpoint du 07/12). Le raisonneur
# détecte les incohérences ∀/disjonctions (T2a/T2b, mauvais traiteur), mais
# l'OWL 2 RL ne dit RIEN de deux opérations distinctes aux champs égaux :
# les propriétés fonctionnelles contraignent UNE valeur PAR opération, pas
# l'unicité entre opérations. Ces deux gardes ferment l'écart métier.
# ---------------------------------------------------------------------------
def _garde_doublon_dossier(g, farmer, lat, lng, culture, superficie, quantite):
    """L1 — re-soumission IDENTIQUE : le MÊME agriculteur, la MÊME parcelle
    (coordonnées GPS), la MÊME culture/superficie/quantité, dossier NON
    clôturé (en attente ou en cours) → double dépôt accidentel. Retourne le
    triplet (opération, référence, statut) du dossier existant, sinon None."""
    # littéraux GPS TYPÉS decimal (l'ABox porte ^^xsd:decimal : un littéral
    # simple ne matcherait jamais en SPARQL).
    lat_lit = '"' + str(lat).replace('"', '') + '"^^xsd:decimal'
    lng_lit = '"' + str(lng).replace('"', '') + '"^^xsd:decimal'
    q = ('PREFIX rec: <' + NS + '> '
         'PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> '
         'SELECT ?op ?ref ?statut WHERE { '
         '?op rec:faitePar <' + str(farmer) + '> ; '
         '    rec:concerneParcelle ?p ; '
         '    rec:superficieHa ?sup ; '
         '    rec:quantiteEstimeeQx ?qx ; '
         '    rec:statutTraitement ?statut . '
         '?p rec:latitude ' + lat_lit + ' ; '
         '  rec:longitude ' + lng_lit + ' ; '
         '  rec:cultiveeEn ?c . '
         '?c a rec:' + culture + ' . '
         '?op rec:referenceSuivi ?ref . '
         'FILTER(?statut = "en attente" || ?statut = "en cours") '
         'FILTER(ABS(xsd:decimal(?sup) - ' + repr(float(superficie)) + ') < 0.0001) '
         'FILTER(ABS(xsd:decimal(?qx) - ' + repr(float(quantite)) + ') < 0.0001) '
         '} LIMIT 1')
    row = next(iter(g.query(q)), None)
    return (str(row[0]), str(row[1]), str(row[2])) if row else None


def _garde_parcelle_autrui(g, farmer, lat, lng):
    """L2 — CONFLIT FONCIER : des coordonnées GPS déjà portées par la parcelle
    d'une opération d'un AUTRE agriculteur. Une même terre ne peut pas être
    exploitée par deux dossiers d'auteurs différents. Retourne (nom complet,
    référence, statut) du dossier adverse, sinon None."""
    lat_lit = '"' + str(lat).replace('"', '') + '"^^xsd:decimal'
    lng_lit = '"' + str(lng).replace('"', '') + '"^^xsd:decimal'
    q = ('PREFIX rec: <' + NS + '> '
         'SELECT ?prenom ?nom ?ref ?statut WHERE { '
         '?op rec:concerneParcelle ?p ; '
         '    rec:faitePar ?a ; rec:referenceSuivi ?ref ; '
         '    rec:statutTraitement ?statut . '
         '?p rec:latitude ' + lat_lit + ' ; '
         '  rec:longitude ' + lng_lit + ' . '
         '?a rec:prenom ?prenom ; rec:nom ?nom . '
         'FILTER(?a != <' + str(farmer) + '>) '
         'FILTER(?statut = "en attente" || ?statut = "en cours") '
         '} LIMIT 1')
    row = next(iter(g.query(q)), None)
    return ((str(row[0]) + " " + str(row[1])).strip(), str(row[2]),
            str(row[3])) if row else None


def _find_farmer(g, nom, prenom):
    """Réutilise un agriculteur existant (même nom + prénom) sinon None."""
    for s in g.subjects(rec("nom"), Literal(nom)):
        if (s, rec("prenom"), Literal(prenom)) in g:
            return s
    return None


def _find_commune(g, w, wilaya_code, nom_ar):
    """Commune : RÉUTILISE l'individu ABox si la commune y est recensée
    (table COMMUNE_ABOX — nom latin de l'ABox <-> nom arabe officiel du
    formulaire hassad.dz), sinon une commune créée par une soumission
    précédente de CETTE wilaya (même nomZone + même dansWilaya), sinon None."""
    abox_id = COMMUNE_ABOX.get((wilaya_code, nom_ar))
    if abox_id is not None:
        return rec(abox_id)
    for s in g.subjects(rec("nomZone"), Literal(nom_ar)):
        if (s, rec("dansWilaya"), w) in g:
            return s
    return None


def _types_of(g, node, only_rec=True):
    out = []
    for t in g.objects(node, RDF.type):
        if isinstance(t, URIRef) and (not only_rec or str(t).startswith(NS)):
            out.append(str(t).split("#")[-1])
    return sorted(out)


def _new_id(prefix):
    global _MAX_WEB
    _MAX_WEB += 1
    return f"{prefix}_WEB{_MAX_WEB:03d}"


def _params():
    data = request.get_json(silent=True) or {}
    if not data:
        data = request.form.to_dict()
    return data


def _truthy(v):
    return str(v).strip().lower() in ("true", "vrai", "oui", "1", "on", "yes")


def _lit_sparql(v):
    """Littéral SPARQL sécurisé (guillemets échappés) pour la vérification du
    numeroCarte — évite l'injection dans la requête. Littéral simple
    (les numeroCarte de l'ABox sont des Literals sans datatype)."""
    return '"' + str(v).replace('\\', '\\\\').replace('"', '\\"') + '"'


# --- Wilayas et communes RÉELLES d'Algérie (données officielles hassad.dz) ---
# Vérification en direct de hassad.dz (03/12/2026) : la plateforme identifie la
# wilaya par son CODE administratif (le menu « — اختر الولاية — » envoie w.code)
# et charge les communes par wilaya (/api/wilayas/{code}/communes). Les menus
# du formulaire sont NATIONAUX : les 58 wilayas officielles et leurs 1541
# communes — exactement les données servies par le site réel — avec le nom
# arabe officiel et le nom français. Découpage administratif réel : Guelma
# = 24, El Tarf = 36, etc.
# Table importée de build_and_run.py (source de vérité unique : c'est elle
# qui génère le TTL avec les labels bilingues « français (arabe) »).
from build_and_run import WILAYAS_DZ
# (diagramme cible) : l'organisme traitant dépend du CANAL — CCLS pour
# les demandes (ou AGRODRIVE en alternative), DSA pour les déclarations.
# RÈGLE MÉTIER (révision 05/12) : CHACUNE des 58 wilayas a SA DSA et
# EXACTEMENT UN opérateur de moisson — SA CCLS (36 wilayas) OU AGRODRIVE
# (22 wilayas), jamais les deux (les CCLS des wilayas AGRODRIVE sont
# retirées de l'ABox). L'organisme traitant de chaque soumission est INFÉRÉ
# par le raisonneur (R1 pour les demandes, R2 pour les déclarations).
WILAYA_ORGS = {"01": ("CCLS_Adrar", "DSA_Adrar"),
               "02": ("CCLS_Chlef", "DSA_Chlef"),
               "03": ("CCLS_Laghouat", "DSA_Laghouat"),
               "04": ("Agrodrive", "DSA_OumElBouaghi"),
               "05": ("Agrodrive", "DSA_Batna"),
               "06": ("Agrodrive", "DSA_Bejaia"),
               "07": ("CCLS_Biskra", "DSA_Biskra"),
               "08": ("CCLS_Bechar", "DSA_Bechar"),
               "09": ("Agrodrive", "DSA_Blida"),
               "10": ("CCLS_Bouira", "DSA_Bouira"),
               "11": ("CCLS_Tamanrasset", "DSA_Tamanrasset"),
               "12": ("CCLS_Tebessa", "DSA_Tebessa"),
               "13": ("CCLS_Tlemcen", "DSA_Tlemcen"),
               "14": ("Agrodrive", "DSA_Tiaret"),
               "15": ("Agrodrive", "DSA_TiziOuzou"),
               "16": ("Agrodrive", "DSA_Alger"),
               "17": ("Agrodrive", "DSA_Djelfa"),
               "18": ("CCLS_Jijel", "DSA_Jijel"),
               "19": ("Agrodrive", "DSA_Setif"),
               "20": ("CCLS_Saida", "DSA_Saida"),
               "21": ("Agrodrive", "DSA_Skikda"),
               "22": ("Agrodrive", "DSA_SidiBelAbbes"),
               "23": ("Agrodrive", "DSA_Annaba"),
               "24": ("Agrodrive", "DSA_Guelma"),
               "25": ("Agrodrive", "DSA_Constantine"),
               "26": ("CCLS_Medea", "DSA_Medea"),
               "27": ("CCLS_Mostaganem", "DSA_Mostaganem"),
               "28": ("Agrodrive", "DSA_Msila"),
               "29": ("CCLS_Mascara", "DSA_Mascara"),
               "30": ("CCLS_Ouargla", "DSA_Ouargla"),
               "31": ("Agrodrive", "DSA_Oran"),
               "32": ("CCLS_ElBayadh", "DSA_ElBayadh"),
               "33": ("CCLS_Illizi", "DSA_Illizi"),
               "34": ("Agrodrive", "DSA_Bordj"),
               "35": ("Agrodrive", "DSA_Boumerdes"),
               "36": ("Agrodrive", "DSA_ElTarf"),
               "37": ("CCLS_Tindouf", "DSA_Tindouf"),
               "38": ("CCLS_Tissemsilt", "DSA_Tissemsilt"),
               "39": ("CCLS_ElOued", "DSA_ElOued"),
               "40": ("Agrodrive", "DSA_Khenchela"),
               "41": ("Agrodrive", "DSA_SoukAhras"),
               "42": ("CCLS_Tipaza", "DSA_Tipaza"),
               "43": ("Agrodrive", "DSA_Mila"),
               "44": ("CCLS_AinDefla", "DSA_AinDefla"),
               "45": ("CCLS_Naama", "DSA_Naama"),
               "46": ("CCLS_AinTemouchent", "DSA_AinTemouchent"),
               "47": ("CCLS_Ghardaia", "DSA_Ghardaia"),
               "48": ("CCLS_Relizane", "DSA_Relizane"),
               "49": ("CCLS_Timimoun", "DSA_Timimoun"),
               "50": ("CCLS_BordjBadjiMokhtar", "DSA_BordjBadjiMokhtar"),
               "51": ("CCLS_OuledDjellal", "DSA_OuledDjellal"),
               "52": ("CCLS_BeniAbbes", "DSA_BeniAbbes"),
               "53": ("CCLS_InSalah", "DSA_InSalah"),
               "54": ("CCLS_InGuezzam", "DSA_InGuezzam"),
               "55": ("CCLS_Touggourt", "DSA_Touggourt"),
               "56": ("CCLS_Djanet", "DSA_Djanet"),
               "57": ("CCLS_ElMeghair", "DSA_ElMeghair"),
               "58": ("CCLS_ElMeniaa", "DSA_ElMeniaa")}
# Les 1541 communes officielles par wilaya, dans l'ordre EXACT des menus
# du site hassad.dz (noms arabes officiels). Sert au contrôle serveur de la
# paire wilaya <-> commune (sur le site réel, les menus liés rendent toute
# autre combinaison impossible) et au menu « البلدية » du formulaire.
COMMUNES_DZ = {
    "01": ["أدرار", "أولاد أحمد تيمي", "أولف", "إن زغمير", "اقبلي", "السبع", "بودة", "تامست",
           "تامنطيط", "تسابيت", "تيت", "تيمقتن", "رقان", "زاوية كنتة", "سالي", "فنوغيل"],
    "02": ["أبو الحسن", "أم الدروع", "أولاد بن عبد القادر", "أولاد عباس", "أولاد فارس",
           "الأبيض مجاجة", "الحجاج", "الزبوجة", "الشطية", "الشلف", "الصبحة", "الظهرة",
           "الكريمية", "المرسى", "الهرانفة", "بريرة", "بنايرية", "بني بوعتاب", "بني حواء",
           "بني راشد", "بوزغاية", "بوقادير", "تاجنة", "تاوقريت", "تلعصة", "تنس", "حرشون",
           "سنجاس", "سيدي عبد الرحمن", "سيدي عكاشة", "عين مران", "مصدق", "وادي الفضة",
           "وادي سلي", "وادي قوسين"],
    "03": ["أفلو", "الأغواط", "البيضاء", "الحاج مشري", "الحويطة", "الخنق", "العسافية",
           "الغيشة", "بريدة", "بن ناصر بن شهرة", "تاجرونة", "تاجموت", "تاويالة",
           "حاسي الدلاعة", "حاسي الرمل", "سبقاق", "سيدي بوزيد", "سيدي مخلوف", "عين سيدي علي",
           "عين ماضي", "قصر الحيران", "قلتة سيدي سعد", "وادي مرة", "وادي مزي"],
    "04": ["أم البواقي", "أولاد حملة", "أولاد زواي", "أولاد قاسم", "البلالة", "الجازية",
           "الحرملية", "الرحية", "الزرق", "الضلعة", "العامرية", "الفجوج بوغرارة سعودي",
           "بئر الشهداء", "بحير الشرقي", "بريش", "سوق نعمان", "سيقوس", "عين البيضاء",
           "عين الديس", "عين الزيتون", "عين ببوش", "عين فكرون", "عين كرشة", "عين مليلة",
           "فكيرينة", "قصر الصباحي", "مسكيانة", "هنشير تومغني", "وادي نيني"],
    "05": ["أريس", "أولاد سلام", "أولاد سي سليمان", "أولاد عمار", "أولاد عوف", "أولاد فاضل",
           "إشمول", "إمدوكل", "إينوغيسن", "الجزار", "الحاسي", "الرحبات", "الشمرة", "القصبات",
           "القيقبة", "المعذر", "باتنة", "بريكة", "بني فضالة الحقانية", "بوزينة", "بولهيلات",
           "بومقر", "بومية", "بيطام", "تازولت", "تاكسلانت", "تالخمت", "تغرغار", "تكوت",
           "تيغانمين", "تيلاطو", "تيمقاد", "ثنية العابد", "جرمة", "حيدوسة", "رأس العيون",
           "زانة البيضاء", "سريانة", "سفيان", "سقانة", "شير", "عزيل عبد القادر", "عين التوتة",
           "عين جاسر", "عين ياقوت", "عيون العصافير", "غسيرة", "فسديس", "فم الطوب", "قصر بلزمة",
           "كيمل", "لارباع", "لازرو", "لمسان", "مروانة", "معافة", "منعة", "نقاوس",
           "وادي الشعبة", "وادي الطاقة", "وادي الماء"],
    "06": ["أدكار", "أقبو", "أكفادو", "أمالو", "أميزور", "أوزلاقن", "أوقاس", "أيت إسماعيل",
           "أيت رزين", "إغيل علي", "اغرم", "الفلاي", "القصر", "بجاية", "برباشة", "بني جليل",
           "بني كسيلة", "بني معوش", "بني مليكش", "بو جليل", "بوحمزة", "بوخليفة", "تازمالت",
           "تاسكريوت", "تالة حمزة", "تامريجت", "تامقرة", "تاوريرت إغيل", "توجة", "تيزي نبربر",
           "تيشي", "تيفرة", "تيمزريت", "تينبدار", "خراطة", "درقينة", "ذراع القايد", "سمعون",
           "سوق اوفلا", "سوق لإثنين", "سيدي عياد", "سيدي عيش", "شلاطة", "شميني", "صدوق",
           "طيبان", "فرعون", "فناية الماثن", "كنديرة", "مالبو", "مسيسنة", "وادي غير"],
    "07": ["أورلال", "أوماش", "الحاجب", "الحوش", "الغروس", "الفيض", "القنطرة", "المزيرعة",
           "الوطاية", "برانيس", "برج بن عزوز", "بسكرة", "بوشقرون", "جمورة", "خنقة سيدي ناجي",
           "زريبة الوادي", "سيدي عقبة", "شتمة", "طولقة", "عين الناقة", "عين زعطوط", "فوغالة",
           "ليشانة", "ليوة", "مخادمة", "مشونش", "مليلي"],
    "08": ["العبادلة", "القنادسة", "المريجة", "بشار", "بني ونيف", "بوكايس", "تاغيت", "تبلبالة",
           "عرق فراج", "لحمر", "مشرع هواري بومدين", "موغل"],
    "09": ["أولاد يعيش", "الأربعاء", "البليدة", "الشبلي", "الشريعة", "الشفة", "الصومعة",
           "العفرون", "اولاد سلامة", "بن خليل", "بني تامو", "بني مراد", "بوعرفة", "بوعينان",
           "بوفاريك", "بوقرة", "جبابرة", "حمام ملوان", "صوحان", "عين الرمانة", "قرواو",
           "مفتاح", "موزاية", "وادي العلايق", "وادي جر"],
    "10": ["آث  منصور", "أعمر", "أغبالو", "أمشدالة", "أهل القصر", "أولاد راشد", "أيت لعزيز",
           "الأخضرية", "الأسنام", "البويرة", "الحاكمية", "الحجرة الزرقاء", "الخبوزية",
           "الدشمية", "العجيبة", "المعمورة", "المقراني", "الهاشمية", "بئر غبالو", "برج أوخريص",
           "بشلول", "بودربالة", "بوكرم", "تاغزوت", "تاقديت", "جباحية", "حنيف", "حيزر", "ديرة",
           "روراوة", "ريدان", "زبربر", "سحاريج", "سور الغزلان", "سوق الخميس", "شرفة",
           "عين الترك", "عين الحجر", "عين العلوي", "عين بسام", "قادرية", "قرومة", "مزدور",
           "معلة", "وادي البردي"],
    "11": ["أدلس", "ابلسة", "تاظروك", "تمنراست", "عين امقل"],
    "12": ["أم علي", "الحمامات", "الحويجبات", "الشريعة", "العقلة", "العقلة المالحة",
           "العوينات", "الكويف", "الماء الابيض", "المريج", "المزرعة", "الونزة", "بئر الذهب",
           "بئر العاتر", "بئر مقدم", "بجن", "بكارية", "بوخضرة", "بولحاف الدير", "تبسة",
           "ثليجان", "سطح قنطيس", "صفصاف الوسرى", "عين الزرقاء", "فركان", "قريقر", "مرسط",
           "نقرين"],
    "13": ["أولاد رياح", "أولاد ميمون", "البويهي", "الحناية", "الرمشي", "السواحلية", "السواني",
           "العريشة", "العزايل", "الغزوات", "الفحول", "القور", "باب العسة", "بن سكران",
           "بني بهدل", "بني بوسعيد", "بني خلاد", "بني سنوس", "بني صميل", "بني مستر",
           "بني وارسوس", "بوحلو", "تلمسان", "تيانت", "تيرني بني هديل", "جبالة", "حمام بوغرارة",
           "دار يغمراسن", "زناتة", "سبدو", "سبعة شيوخ", "سوق الثلاثاء", "سيدي الجيلالي",
           "سيدي العبدلي", "سيدي مجاهد", "شتوان", "صبرة", "عمير", "عين الكبيرة", "عين النحالة",
           "عين تالوت", "عين غرابة", "عين فتاح", "عين فزة", "عين يوسف", "فلاوسن",
           "مرسى بن مهيدي", "مسيردة الفواقة", "مغنية", "منصورة", "ندرومة", "هنين", "وادي الخضر"],
    "14": ["الرحوية", "الرشايقة", "السبت", "السبعين", "السوقر", "الفايجة", "الناظورة",
           "النعيمة", "بوقرة", "تاقدمت", "تخمرت", "توسنينة", "تيارت", "تيدة", "جبيلات الرصفاء",
           "جيلالي بن عمار", "حمادية", "دحموني", "زمالة  الأمير عبد القادر", "سرغين",
           "سي عبد الغني", "سيدي بختي", "سيدي حسني", "سيدي عبد الرحمن", "سيدي علي ملال",
           "شحيمة", "عين الحديد", "عين الذهب", "عين بوشقيف", "عين دزاريت", "عين كرمس", "فرندة",
           "قرطوفة", "قصر الشلالة", "مادنة", "مدروسة", "مدريسة", "مشرع الصفا", "مغيلة",
           "ملاكو", "مهدية", "وادي ليلي"],
    "15": ["أبي يوسف", "أزفون", "أسي يوسف", "أغريب", "أقرو", "أقني قغران", "أيت  أومالو",
           "أيت بــوادو", "أيت بومهدي", "أيت تودرت", "أيت خليلي", "أيت شافع", "أيت عقـواشة",
           "أيت عيسى ميمون", "أيت محمود", "أيت يحي موسى", "أيت يحيى", "إبودرارن", "إعــكورن",
           "إفــرحــونان", "إفليـــسن", "إمســوحال", "إيجــار", "إيرجـــن", "إيفيغاء",
           "إيلـيــلتـن", "إيلولة أومـــالو", "اقبيل", "الأربعــاء ناث إيراثن",
           "بنــــي زمنزار", "بني دوالة", "بني زيكــي", "بني عيسي", "بني يني", "بوجيمة",
           "بوزقــن", "بوغني", "بونوح", "تادمايت", "تيرمتين", "تيزي راشد", "تيزي غنيف",
           "تيزي نثلاثة", "تيزي وزو", "تيقـزيرت", "تيمـيزار", "ذراع الميزان", "ذراع بن خدة",
           "زكري", "سوق الإثنين", "سيدي نعمان", "صوامـــع", "عزازقة", "عين الحمام",
           "عين الزاوية", "فريحة", "فريقات", "ماكودة", "مشطراس", "معـــاتقة", "مقــلع",
           "مكيرة", "ميزرانـــة", "واسيف", "واضية", "واقنون", "يطــافن"],
    "16": ["ابن عكنون", "الابيار", "الجزائر الوسطى", "الحراش", "الحمامات", "الخرايسية",
           "الدار البيضاء", "الدرارية", "الدويرة", "الرايس حميدو", "الرحمانية", "الرويبة",
           "السحاولة", "الشراقة", "العاشور", "القبة", "القصبة", "الكاليتوس", "المحمدية",
           "المدنية", "المرادية", "المرسى", "المعالمة", "المغارية", "اولاد شبل", "اولاد فايت",
           "بئر توتة", "بئر خادم", "بئر مراد رايس", "باب الزوار", "باب الوادي", "بابا حسن",
           "باش جراح", "براقي", "برج البحري", "برج الكيفان", "بني مسوس", "بوروبة", "بوزريعة",
           "بولوغين بن زيري", "تسالة المرجة", "جسر قسنطينة", "حسين داي", "حيدرة",
           "دالي ابراهيم", "رغاية", "زرالدة", "سطاوالي", "سويدانية", "سيدي امحمد", "سيدي موسى",
           "عين بنيان", "عين طاية", "محمد بلوزداد", "هراوة", "وادي السمار", "وادي قريش"],
    "17": ["أم العظام", "الادريسية", "الجلفة", "الخميس", "الشارف", "القديد", "بن يعقوب",
           "بنهار", "بويرة الأحداب", "بيرين", "تعظميت", "حاسي العش", "حاسي بحبح", "حاسي فدول",
           "حد الصحاري", "دار الشيوخ", "دلدول", "دويس", "زعفران", "زكار", "سد الرحال",
           "سلمانة", "سيدي بايزيد", "سيدي لعجال", "عمورة", "عين الإبل", "عين الشهداء",
           "عين فقه", "عين معبد", "عين وسارة", "فيض البطمة", "قرنيني", "قطارة", "مجبارة",
           "مسعد", "مليليحة"],
    "18": ["أراقن سويسي", "أولاد رابح", "أولاد يحيى خدروش", "الامير عبد القادر",
           "الجمعة بني حبيبي", "السطارة", "الشحنة", "الشقفة", "الطاهير", "العنصر", "العوانة",
           "القنار نشفي", "الميلية", "برج الطهر", "بودريعة بني  ياجيس", "بوراوي بلهادف",
           "بوسيف أولاد عسكر", "تاكسنة", "جيجل", "جيملة", "خيري واد عجول", "زيامة منصورية",
           "سلمى بن زيادة", "سيدي عبد العزيز", "سيدي معروف", "غبالة", "قاوس", "وجانة"],
    "19": ["أوريسيا", "أولاد تبان", "أولاد سي أحمد", "أولاد صابر", "أولاد عدوان",
           "أيت نوال مزادة", "التلة", "الحامة", "الدهامشة", "الرصفة", "الطاية", "العلمة",
           "الولجة", "ايت تيزي", "بئر العرش", "بئر حدادة", "بابور", "بازر سكرة", "بلاعة",
           "بني شبانة", "بني عزيز", "بني فودة", "بني موحلي", "بني ورتيلان", "بني وسين",
           "بوسلام", "بوطالب", "بوعنداس", "بوقاعة", "بيضاء برج", "تاشودة", "تالة إيفاسن",
           "تيزي نبشار", "جميلة", "حربيل", "حمام السخنة", "حمام قرقور", "ذراع قبيلة",
           "سرج الغول", "سطيف", "صالح باي", "عموشة", "عين أرنات", "عين أزال", "عين الحجر",
           "عين الروى", "عين السبت", "عين الكبيرة", "عين عباسة", "عين لقراج", "عين ولمان",
           "قجال", "قصر الابطال", "قلال", "قلتة زرقاء", "قنزات", "ماوكلان", "مزلوق", "معاوية",
           "واد البارد"],
    "20": ["أولاد إبراهيم", "أولاد خالد", "الحساسنة", "المعمورة", "تيرسين", "دوي ثابت",
           "سعيدة", "سيدي احمد", "سيدي بوبكر", "سيدي عمر", "عين الحجر", "عين السخونة",
           "عين السلطان", "مولاي العربي", "هونت", "يوب"],
    "21": ["أم الطوب", "أولاد حبابة", "أولاد عطية", "الحدائق", "الحروش", "الزيتونة", "السبت",
           "الشرايع", "الغدير", "القل", "الكركرة", "المرسى", "الولجة بولبلوط", "بكوش لخضر",
           "بن عزوز", "بني بشير", "بني زيد", "بني ولبان", "بوشطاطة", "بين الويدان", "تمالوس",
           "جندل سعدي محمد", "حمادي كرومة", "خناق مايو", "رمضان جمال", "زردازة", "سكيكدة",
           "سيدي مزغيش", "صالح بو الشعور", "عزابة", "عين بوزيان", "عين زويت", "عين شرشار",
           "عين قشرة", "فلفلة", "قنواع", "مجاز الدشيش", "وادي الزهور"],
    "22": ["الحصيبة", "السهالة الثورة", "الضاية", "العمارنة", "بئر الحمام", "بضرابين المقراني",
           "بلعربي", "بن باديس", "بن عشيبة شلية", "بوجبهة البرج", "بوخنفيس", "تاودموت",
           "تسالة", "تغاليمت", "تفسور", "تلاغ", "تلموني", "تنيرة", "حاسي دحو", "حاسي زهانة",
           "راس الماء", "رجم دموش", "زروالة", "سفيزف", "سيدي ابراهيم", "سيدي بلعباس",
           "سيدي حمادوش", "سيدي خالد", "سيدي دحو الزاير", "سيدي شعيب", "سيدي علي بن يوب",
           "سيدي علي بوسيدي", "سيدي لحسن", "سيدي يعقوب", "شيطوان البلايلة", "طابية", "عين أدن",
           "عين البرد", "عين الثريد", "عين تندمين", "عين قادة", "لمطار", "مرحوم", "مرين",
           "مزاورو", "مسيد", "مصطفى بن ابراهيم", "مكدرة", "مولاي سليسن", "وادي السبع",
           "وادي تاوريرة", "وادي سفيون"],
    "23": ["البوني", "التريعات", "الحجار", "الشرفة", "العلمة", "برحال", "سرايدي", "سيدي عمار",
           "شطايبي", "عنابة", "عين الباردة", "واد العنب"],
    "24": ["الدهوارة", "الركنية", "الفجوج", "برج صباط", "بلخير", "بن جراح", "بني مزلين",
           "بوحشانة", "بوحمدان", "بوشقوف", "بوعاتي محمود", "بومهرة أحمد", "تاملوكة",
           "جبالة الخميسي", "حمام النبايل", "حمام دباغ", "رأس العقبة", "سلاوة عنونة",
           "عين العربي", "عين بن بيضاء", "عين رقادة", "عين صندل", "عين مخلوف", "قالمة",
           "قلعة بوصبع", "لخزارة", "مجاز الصفاء", "مجاز عمار", "نشماية", "هواري بومدين",
           "هيليوبوليس", "وادي الزناتي", "وادي الشحم", "وادي فراغة"],
    "25": ["أبن باديس الهرية", "أولاد رحمون", "ابن زياد", "الخروب", "بني حميدان",
           "بوجريو مسعود", "حامة بوزيان", "ديدوش مراد", "زيغود يوسف", "عين السمارة",
           "عين عبيد", "قسنطينة"],
    "26": ["أم الجليل", "أولاد إبراهيم", "أولاد امعرف", "أولاد بوعشرة", "أولاد دايد",
           "أولاد عنتر", "أولاد هلال", "البرواقية", "الحمدانية", "الحوضان", "الربعية",
           "الزبيرية", "السانق", "السواقي", "الشهبونية", "العزيزية", "العمارية", "العوينات",
           "العيساوية", "القلب الكبير", "الكاف الاخضر", "المدية", "بئر بن عابد", "بعطة",
           "بن شكاو", "بني سليمان", "بوسكن", "بوشراحيل", "بوعيش", "بوعيشون", "بوغار", "بوغزول",
           "تابلاط", "تفراوت", "تمسقيدة", "تيزي مهدي", "ثلاث دوائر", "جواب", "حناشة",
           "خمس جوامع", "دراق", "ذراع السمار", "سدراية", "سغوان", "سي المحجوب", "سيدي الربيع",
           "سيدي دامد", "سيدي زهار", "سيدي زيان", "سيدي نعمان", "شلالة العذاورة", "شنيقل",
           "عزيز", "عوامري", "عين اقصير", "عين بوسيف", "قصر البخاري", "مجبر", "مزغنة",
           "مغراوة", "مفاتحة", "ميهوب", "وادي حربيل", "وزرة"],
    "27": ["أولاد بوغالم", "أولاد مع الله", "الحسيان (بني ياحي", "السوافلية", "الطواهرية",
           "بن عبد المالك رمضان", "بوقيراط", "تزقايت", "حاسي ماماش", "حجاج", "خضرة",
           "خير الدين", "ستيدية", "سور", "سيدي بلعطار", "سيدي علي", "سيدي لخضر", "سيرات",
           "صفصاف", "صيادة", "عشعاشة", "عين بودينار", "عين تادلس", "عين سيدي الشريف",
           "عين نويسي", "فرناقة", "ماسرة", "مزغران", "مستغانم", "منصورة", "نكمارية",
           "وادي الخير"],
    "28": ["أولاد دراج", "أولاد سليمان", "أولاد سيدي ابراهيم", "أولاد عدي لقبالة",
           "أولاد ماضي", "أولاد منصور", "الحوامد", "السوامع", "المسيلة", "المطارفة",
           "المعاضيد", "الهامل", "امجدل", "بئر فضة", "برهوم", "بلعايبة", "بن زوه", "بن سرور",
           "بني يلمان", "بوسعادة", "بوطي السايح", "تارمونت", "تامسة", "جبل مساعد",
           "حمام الضلعة", "خبانة", "خطوطي سد الجير", "دهاهنة", "زرزور", "سليم", "سيدي امحمد",
           "سيدي عامر", "سيدي عيسى", "سيدي هجرس", "شلال", "عين الحجل", "عين الخضراء",
           "عين الريش", "عين الملح", "عين فارس", "محمد بوضياف", "مسيف", "معاريف", "مقرة",
           "مناعة", "ولتام", "ونوغة"],
    "29": ["البرج", "الحشم", "السهايلية", "الشرفاء", "العلايمية", "الغمري", "القرط", "القطنة",
           "القعدة", "المأمونية", "المحمدية", "المطمور", "المنور", "بنيان", "بوحنيفية",
           "بوهني", "تيزي", "تيغنيف", "حسين", "خلوية", "رأس عين عميروش", "زلامطة", "زهانة",
           "سجرارة", "سيدي بوسعيد", "سيدي عبد الجبار", "سيدي عبد المومن", "سيدي قادة", "سيق",
           "عقاز", "عوف", "عين أفرص", "عين فارس", "عين فراح", "عين فكان", "غروس", "غريس",
           "فراقيق", "فروحة", "قرجوم", "ماقضة", "ماوسة", "معسكر", "مقطع الدوز", "نسمط",
           "وادي الأبطال", "وادي التاغية"],
    "30": ["البرمة", "الرويسات", "انقوسة", "حاسي بن عبد الله", "حاسي مسعود", "سيدي خويلد",
           "عين البيضاء", "ورقلة"],
    "31": ["أرزيو", "البراية", "السانية", "العنصر", "الكرمة", "المرسى الكبير", "بئر الجير",
           "بطيوة", "بن فريحة", "بوتليليس", "بوسفر", "بوفاتيس", "حاسي بن عقبة", "حاسي بونيف",
           "حاسي مفسوخ", "سيدي الشحمي", "سيدي بن يبقى", "طفراوي", "عين البية", "عين الترك",
           "عين الكرمة", "قديل", "مرسى الحجاج", "مسرغين", "وادي تليلات", "وهران"],
    "32": ["اربوات", "الأبيض سيدي الشيخ", "البنود", "البيض", "الخيثر", "الشقيق", "الغاسول",
           "الكاف الأحمر", "المحرة", "بريزينة", "بوسمغون", "بوعلام", "بوقطب", "توسمولين",
           "رقاصة", "ستيتن", "سيدي سليمان", "سيدي طيفور", "سيدي عامر", "شلالة", "عين العراك",
           "كراكدة"],
    "33": ["إن أمناس", "إيليزي", "برج عمر إدريس", "دبداب"],
    "34": ["أولاد أبراهم", "أولاد دحمان", "أولاد سيدي ابراهيم", "الحمادية", "الرابطة", "العش",
           "العناصر", "القصور", "القلة", "الماين", "المنصورة", "المهير", "الياشير",
           "بئر قاصد علي", "برج الغدير", "برج بوعريرج", "برج زمورة", "بليمور", "بن داود",
           "تسامرت", "تفرق", "تقلعيت", "تيكستار", "ثنية النصر", "جعافرة", "حرازة", "حسناوة",
           "خليل", "رأس الوادي", "سيدي أمبارك", "عين تاغروت", "عين تسرة", "غيلاسة", "مجانة"],
    "35": ["أعفير", "أولاد عيسى", "أولاد موسى", "أولاد هداج", "الاربعطاش", "الثنية", "الخروبة",
           "الناصرية", "برج منايل", "بغلية", "بن شود", "بني عمران", "بودواو", "بودواو البحري",
           "بوزقزة قدارة", "بومرداس", "تاورقة", "تيجلابين", "تيمزريت", "جنات", "حمادي",
           "خميس الخشنة", "دلس", "زموري", "سوق الحد", "سي مصطفى", "سيدي داود", "شعبة العامر",
           "عمال", "قورصو", "لقاطة", "يسر"],
    "36": ["البسباس", "الذرعـان", "الزيتونة", "السوارخ", "الشافية", "الشط", "الطارف", "العيون",
           "القالة", "بحيرة الطيور", "بريحان", "بن مهيدي", "بوثلجة", "بوحجار", "بوقوس",
           "حمام بني صالح", "رمل السوق", "زريزر", "شبيطة مختار", "شحاني", "عصفور", "عين العسل",
           "عين الكرمة", "وادي الزيتون"],
    "37": ["أم العسل", "تندوف"],
    "38": ["أولاد بسام", "الأربعاء", "الأزهرية", "العيون", "المعاصم", "الملعب", "اليوسفية",
           "برج الأمير عبد القادر", "برج بونعامة", "بني شعيب", "بني لحسن", "بوقائد", "تملاحت",
           "تيسمسيلت", "ثنية الاحد", "خميستي", "سيدي العنتري", "سيدي بوتوشنت", "سيدي سليمان",
           "سيدي عابد", "عماري", "لرجام"],
    "39": ["البياضة", "الحمراية", "الدبيلة", "الرباح", "الرقيبة", "الطالب العربي", "الطريفاوي",
           "العقلة", "المقرن", "النخلة", "الوادي", "اميه وانسة", "بن  قشة", "تغزوت",
           "حاسي خليفة", "حساني عبد الكريم", "دوار الماء", "سيدي عون", "قمار", "كوينين",
           "وادي العلندة", "ورماس"],
    "40": ["أولاد رشاش", "الحامة", "الرميلة", "المحمل", "الولجة", "انسيغة", "بابار", "بغاي",
           "بوحمامة", "تاوزيانت", "جلال", "خنشلة", "خيران", "ششار", "شلية", "طامزة",
           "عين الطويلة", "قايس", "متوسة", "مصارة", "يابوس"],
    "41": ["أم العظايم", "أولاد إدريس", "أولاد مومن", "الحدادة", "الحنانشة", "الخضارة",
           "الدريعة", "الراقوبة", "الزعرورية", "الزوابي", "المراهنة", "المشروحة", "بئر بوحوش",
           "تاورة", "ترقالت", "تيفاش", "خميسة", "سافل الويدان", "سدراتة", "سوق أهراس",
           "سيدي فرج", "عين الزانة", "عين سلطان", "مداوروش", "وادي الكبريت", "ويلان"],
    "42": ["أحمر العين", "أغبال", "الأرهاط", "الحطاطبة", "الداموس", "الشعيبة", "القليعة",
           "الناظور", "بني ميلك", "بواسماعيل", "بورقيقة", "بوهارون", "تيبازة", "حجرة النص",
           "حجوط", "خميستي", "دواودة", "سيدي راشد", "سيدي سميان", "سيدي عامر", "سيدي غيلاس",
           "شرشال", "عين تاقورايت", "فوكة", "قوراية", "مراد", "مسلمون", "مناصر"],
    "43": ["عين البيضاء أحريش", "أحمد راشدي", "أولاد اخلوف", "اعميرة اراس", "التلاغمة",
           "الرواشد", "الشيقارة", "العياضي برباس", "القرارم قوقة", "بن يحي عبد الرحمن",
           "بوحاتم", "تاجنانت", "ترعي باينان", "تسالة لمطاعي", "تسدان حدادة", "تيبرقنت",
           "حمالة", "دراحي بوصلاح", "زغاية", "سيدي خليفة", "سيدي مروان", "شلغوم العيد",
           "عين التين", "عين الملوك", "فرجيوة", "مشيرة", "ميلة", "مينار زارزة",
           "وادي العثمانية", "وادي النجاء", "وادي سقان", "يحي بني قشة"],
    "44": ["الحسانية", "الحسينية", "الروينة", "العامرة", "العبادية", "العطاف", "الماين",
           "المخاطرية", "بئر ولد خليفة", "بربوش", "برج الأمير خالد", "بطحية", "بلعاص",
           "بن علال", "بوراشد", "بومدفع", "تاشتة زقاغة", "تبركانين", "جليدة",
           "جمعة أولاد الشيخ", "جندل", "حمام ريغة", "خميس مليانة", "زدين", "سيدي الأخضر",
           "طارق بن زياد", "عريب", "عين الاشياخ", "عين البنيان", "عين التركي", "عين الدفلى",
           "عين السلطان", "عين بويحيى", "مليانة", "واد الجمعة", "وادي الشرفاء"],
    "45": ["البيوض", "القصدير", "المشرية", "النعامة", "تيوت", "جنين بورزق", "سفيسيفة", "عسلة",
           "عين الصفراء", "عين بن خليل", "مغرار", "مكمن بن عمار"],
    "46": ["أغلال", "أولاد الكيحل", "أولاد بوجمعة", "الأمير عبد القادر", "الحساسنة",
           "العامرية", "المالح", "المساعيد", "بني صاف", "بوزجار", "تارقة", "تامزورة",
           "حاسي الغلة", "حمام بوحجر", "سيدي بن عدة", "سيدي بومدين", "سيدي صافي", "سيدي ورياش",
           "شعبة اللحم", "شنتوف", "عقب الليل", "عين الأربعاء", "عين الطلبة", "عين الكيحل",
           "عين تموشنت", "وادي الصباح", "وادي برقش", "ولهاصة الغرابة"],
    "47": ["العطف", "القرارة", "المنصورة", "بريان", "بونورة", "زلفانة", "سبسب", "ضاية بن ضحوة",
           "غرداية", "متليلي"],
    "48": ["أولاد سيدي الميهوب", "أولاد يعيش", "الحاسي", "الحمادنة", "الرمكة", "القطار",
           "القلعة", "المطمر", "الولجة", "بلعسل بوزقزة", "بن داود", "بني درقن", "بني زنطيس",
           "جديوية", "حد الشكالة", "حمري", "دار بن عبد الله", "زمورة", "سوق الحد",
           "سيدي  خطاب", "سيدي أمحمد بن علي", "سيدي امحمد بن عودة", "سيدي سعادة", "سيدي لزرق",
           "عمي موسى", "عين الرحمة", "عين طارق", "غليزان", "لحلاف", "مازونة", "مديونة",
           "مرجة سيدي عابد", "منداس", "وادي الجمعة", "وادي السلام", "وادي رهيو", "واريزان",
           "يلل"],
    "49": ["أوقروت", "أولاد السعيد", "أولاد عيسى", "المطارفة", "تنركوك", "تيميمون", "دلدول",
           "شروين", "طالمين", "قصر قدور"],
    "50": ["برج باجي مختار", "تيمياوين"],
    "51": ["أولاد جلال", "الدوسن", "الشعيبة", "بسباس", "رأس الميعاد", "سيدي  خالد"],
    "52": ["أولاد خضير", "إقلي", "القصابي", "الواتة", "بن يخلف", "بني عباس", "تامترت",
           "تيمودي", "كرزاز"],
    "53": ["إينغر", "عين صالح", "فقارة الزوى"],
    "54": ["تين زواتين", "عين قزام"],
    "55": ["الحجيرة", "الزاوية العابدية", "الطيبات", "العالية", "المقارين", "المنقر", "النزلة",
           "بلدة اعمر", "بن ناصر", "تبسبست", "تقرت", "تماسين", "سيدي سليمان"],
    "56": ["برج الحواس", "جانت"],
    "57": ["أم الطيور", "المرارة", "المغير", "تندلة", "جامعة", "سطيل", "سيدي خليل", "سيدي عمران"],
    "58": ["المنيعة", "حاسي الفحل", "حاسي القارة"],
}
# Équivalence entre les 1541 communes RECENSÉES dans l'ABox (recolte.ttl
# — couverture nationale) et leur nom officiel arabe tel que le formulaire
# hassad.dz le soumet. Les 25 communes latines de l'ABox d'origine sont
# conservées ; les 1516 autres ont pour ID la translittération du nom arabe
# (voir build_and_run.py). Une soumission RÉUTILISE toujours l'individu
# ABox — aucune commune dupliquée par le flux web.
COMMUNE_ABOX = {
    ("01", "أدرار"): "AdrAr",
    ("01", "أولاد أحمد تيمي"): "AwlAdAhmdtymy",
    ("01", "أولف"): "Awlf",
    ("01", "إن زغمير"): "Inzghmyr",
    ("01", "اقبلي"): "Aqbly",
    ("01", "السبع"): "Alsba",
    ("01", "بودة"): "bwda",
    ("01", "تامست"): "tAmst",
    ("01", "تامنطيط"): "tAmntyt",
    ("01", "تسابيت"): "tsAbyt",
    ("01", "تيت"): "tyt",
    ("01", "تيمقتن"): "tymqtn",
    ("01", "رقان"): "rqAn",
    ("01", "زاوية كنتة"): "zAwyaknta",
    ("01", "سالي"): "sAly",
    ("01", "فنوغيل"): "fnwghyl",
    ("02", "أبو الحسن"): "AbwAlhsn",
    ("02", "أم الدروع"): "AmAldrwa",
    ("02", "أولاد بن عبد القادر"): "AwlAdbnabdAlqAdr",
    ("02", "أولاد عباس"): "AwlAdabAs",
    ("02", "أولاد فارس"): "AwlAdfArs",
    ("02", "الأبيض مجاجة"): "AlAbydmjAja",
    ("02", "الحجاج"): "AlhjAj",
    ("02", "الزبوجة"): "Alzbwja",
    ("02", "الشطية"): "Alshtya",
    ("02", "الشلف"): "Alshlf",
    ("02", "الصبحة"): "Alsbha",
    ("02", "الظهرة"): "Alzhra",
    ("02", "الكريمية"): "Alkrymya",
    ("02", "المرسى"): "Almrsa",
    ("02", "الهرانفة"): "AlhrAnfa",
    ("02", "بريرة"): "bryra",
    ("02", "بنايرية"): "bnAyrya",
    ("02", "بني بوعتاب"): "bnybwatAb",
    ("02", "بني حواء"): "bnyhwA",
    ("02", "بني راشد"): "bnyrAshd",
    ("02", "بوزغاية"): "bwzghAya",
    ("02", "بوقادير"): "bwqAdyr",
    ("02", "تاجنة"): "tAjna",
    ("02", "تاوقريت"): "tAwqryt",
    ("02", "تلعصة"): "tlasa",
    ("02", "تنس"): "tns",
    ("02", "حرشون"): "hrshwn",
    ("02", "سنجاس"): "snjAs",
    ("02", "سيدي عبد الرحمن"): "sydyabdAlrhmn",
    ("02", "سيدي عكاشة"): "sydyakAsha",
    ("02", "عين مران"): "aynmrAn",
    ("02", "مصدق"): "msdq",
    ("02", "وادي الفضة"): "wAdyAlfda",
    ("02", "وادي سلي"): "wAdysly",
    ("02", "وادي قوسين"): "wAdyqwsyn",
    ("03", "أفلو"): "Aflw",
    ("03", "الأغواط"): "AlAghwAt",
    ("03", "البيضاء"): "AlbydA",
    ("03", "الحاج مشري"): "AlhAjmshry",
    ("03", "الحويطة"): "Alhwyta",
    ("03", "الخنق"): "Alkhnq",
    ("03", "العسافية"): "AlasAfya",
    ("03", "الغيشة"): "Alghysha",
    ("03", "بريدة"): "bryda",
    ("03", "بن ناصر بن شهرة"): "bnnAsrbnshhra",
    ("03", "تاجرونة"): "tAjrwna",
    ("03", "تاجموت"): "tAjmwt",
    ("03", "تاويالة"): "tAwyAla",
    ("03", "حاسي الدلاعة"): "hAsyAldlAaa",
    ("03", "حاسي الرمل"): "hAsyAlrml",
    ("03", "سبقاق"): "sbqAq",
    ("03", "سيدي بوزيد"): "sydybwzyd",
    ("03", "سيدي مخلوف"): "sydymkhlwf",
    ("03", "عين سيدي علي"): "aynsydyaly",
    ("03", "عين ماضي"): "aynmAdy",
    ("03", "قصر الحيران"): "qsrAlhyrAn",
    ("03", "قلتة سيدي سعد"): "qltasydysad",
    ("03", "وادي مرة"): "wAdymra",
    ("03", "وادي مزي"): "wAdymzy",
    ("04", "أم البواقي"): "AmAlbwAqy",
    ("04", "أولاد حملة"): "AwlAdhmla",
    ("04", "أولاد زواي"): "AwlAdzwAy",
    ("04", "أولاد قاسم"): "AwlAdqAsm",
    ("04", "البلالة"): "AlblAla",
    ("04", "الجازية"): "AljAzya",
    ("04", "الحرملية"): "Alhrmlya",
    ("04", "الرحية"): "Alrhya",
    ("04", "الزرق"): "Alzrq",
    ("04", "الضلعة"): "Aldlaa",
    ("04", "العامرية"): "AlaAmrya",
    ("04", "الفجوج بوغرارة سعودي"): "AlfjwjbwghrArasawdy",
    ("04", "بئر الشهداء"): "byrAlshhdA",
    ("04", "بحير الشرقي"): "bhyrAlshrqy",
    ("04", "بريش"): "brysh",
    ("04", "سوق نعمان"): "swqnamAn",
    ("04", "سيقوس"): "syqws",
    ("04", "عين البيضاء"): "AinBeida",
    ("04", "عين الديس"): "aynAldys",
    ("04", "عين الزيتون"): "aynAlzytwn",
    ("04", "عين ببوش"): "aynbbwsh",
    ("04", "عين فكرون"): "aynfkrwn",
    ("04", "عين كرشة"): "aynkrsha",
    ("04", "عين مليلة"): "AinMlila",
    ("04", "فكيرينة"): "fkyryna",
    ("04", "قصر الصباحي"): "qsrAlsbAhy",
    ("04", "مسكيانة"): "mskyAna",
    ("04", "هنشير تومغني"): "hnshyrtwmghny",
    ("04", "وادي نيني"): "wAdynyny",
    ("05", "أريس"): "Arris",
    ("05", "أولاد سلام"): "AwlAdslAm",
    ("05", "أولاد سي سليمان"): "AwlAdsyslymAn",
    ("05", "أولاد عمار"): "AwlAdamAr",
    ("05", "أولاد عوف"): "AwlAdawf",
    ("05", "أولاد فاضل"): "AwlAdfAdl",
    ("05", "إشمول"): "Ishmwl",
    ("05", "إمدوكل"): "Imdwkl",
    ("05", "إينوغيسن"): "Iynwghysn",
    ("05", "الجزار"): "AljzAr",
    ("05", "الحاسي"): "AlhAsy",
    ("05", "الرحبات"): "AlrhbAt",
    ("05", "الشمرة"): "Alshmra",
    ("05", "القصبات"): "AlqsbAt",
    ("05", "القيقبة"): "Alqyqba",
    ("05", "المعذر"): "Almadhr",
    ("05", "باتنة"): "bAtna",
    ("05", "بريكة"): "Barika",
    ("05", "بني فضالة الحقانية"): "bnyfdAlaAlhqAnya",
    ("05", "بوزينة"): "bwzyna",
    ("05", "بولهيلات"): "bwlhylAt",
    ("05", "بومقر"): "bwmqr",
    ("05", "بومية"): "bwmya",
    ("05", "بيطام"): "bytAm",
    ("05", "تازولت"): "tAzwlt",
    ("05", "تاكسلانت"): "tAkslAnt",
    ("05", "تالخمت"): "tAlkhmt",
    ("05", "تغرغار"): "tghrghAr",
    ("05", "تكوت"): "tkwt",
    ("05", "تيغانمين"): "tyghAnmyn",
    ("05", "تيلاطو"): "tylAtw",
    ("05", "تيمقاد"): "tymqAd",
    ("05", "ثنية العابد"): "thnyaAlaAbd",
    ("05", "جرمة"): "jrma",
    ("05", "حيدوسة"): "hydwsa",
    ("05", "رأس العيون"): "rAsAlaywn",
    ("05", "زانة البيضاء"): "zAnaAlbydA",
    ("05", "سريانة"): "sryAna",
    ("05", "سفيان"): "sfyAn",
    ("05", "سقانة"): "sqAna",
    ("05", "شير"): "shyr",
    ("05", "عزيل عبد القادر"): "azylabdAlqAdr",
    ("05", "عين التوتة"): "aynAltwta",
    ("05", "عين جاسر"): "aynjAsr",
    ("05", "عين ياقوت"): "aynyAqwt",
    ("05", "عيون العصافير"): "aywnAlasAfyr",
    ("05", "غسيرة"): "ghsyra",
    ("05", "فسديس"): "fsdys",
    ("05", "فم الطوب"): "fmAltwb",
    ("05", "قصر بلزمة"): "qsrblzma",
    ("05", "كيمل"): "kyml",
    ("05", "لارباع"): "lArbAa",
    ("05", "لازرو"): "lAzrw",
    ("05", "لمسان"): "lmsAn",
    ("05", "مروانة"): "mrwAna",
    ("05", "معافة"): "maAfa",
    ("05", "منعة"): "mnaa",
    ("05", "نقاوس"): "Ngaous",
    ("05", "وادي الشعبة"): "wAdyAlshaba",
    ("05", "وادي الطاقة"): "wAdyAltAqa",
    ("05", "وادي الماء"): "wAdyAlmA",
    ("06", "أدكار"): "AdkAr",
    ("06", "أقبو"): "Aqbw",
    ("06", "أكفادو"): "AkfAdw",
    ("06", "أمالو"): "AmAlw",
    ("06", "أميزور"): "Amyzwr",
    ("06", "أوزلاقن"): "AwzlAqn",
    ("06", "أوقاس"): "AwqAs",
    ("06", "أيت إسماعيل"): "AytIsmAayl",
    ("06", "أيت رزين"): "Aytrzyn",
    ("06", "إغيل علي"): "Ighylaly",
    ("06", "اغرم"): "Aghrm",
    ("06", "الفلاي"): "AlflAy",
    ("06", "القصر"): "Alqsr",
    ("06", "بجاية"): "bjAya",
    ("06", "برباشة"): "brbAsha",
    ("06", "بني جليل"): "bnyjlyl",
    ("06", "بني كسيلة"): "bnyksyla",
    ("06", "بني معوش"): "bnymawsh",
    ("06", "بني مليكش"): "bnymlyksh",
    ("06", "بو جليل"): "bwjlyl",
    ("06", "بوحمزة"): "bwhmza",
    ("06", "بوخليفة"): "bwkhlyfa",
    ("06", "تازمالت"): "tAzmAlt",
    ("06", "تاسكريوت"): "tAskrywt",
    ("06", "تالة حمزة"): "tAlahmza",
    ("06", "تامريجت"): "tAmryjt",
    ("06", "تامقرة"): "tAmqra",
    ("06", "تاوريرت إغيل"): "tAwryrtIghyl",
    ("06", "توجة"): "twja",
    ("06", "تيزي نبربر"): "tyzynbrbr",
    ("06", "تيشي"): "tyshy",
    ("06", "تيفرة"): "tyfra",
    ("06", "تيمزريت"): "tymzryt",
    ("06", "تينبدار"): "tynbdAr",
    ("06", "خراطة"): "khrAta",
    ("06", "درقينة"): "drqyna",
    ("06", "ذراع القايد"): "dhrAaAlqAyd",
    ("06", "سمعون"): "smawn",
    ("06", "سوق اوفلا"): "swqAwflA",
    ("06", "سوق لإثنين"): "swqlIthnyn",
    ("06", "سيدي عياد"): "sydyayAd",
    ("06", "سيدي عيش"): "sydyaysh",
    ("06", "شلاطة"): "shlAta",
    ("06", "شميني"): "shmyny",
    ("06", "صدوق"): "sdwq",
    ("06", "طيبان"): "tybAn",
    ("06", "فرعون"): "frawn",
    ("06", "فناية الماثن"): "fnAyaAlmAthn",
    ("06", "كنديرة"): "kndyra",
    ("06", "مالبو"): "mAlbw",
    ("06", "مسيسنة"): "msysna",
    ("06", "وادي غير"): "wAdyghyr",
    ("07", "أورلال"): "AwrlAl",
    ("07", "أوماش"): "AwmAsh",
    ("07", "الحاجب"): "AlhAjb",
    ("07", "الحوش"): "Alhwsh",
    ("07", "الغروس"): "Alghrws",
    ("07", "الفيض"): "Alfyd",
    ("07", "القنطرة"): "Alqntra",
    ("07", "المزيرعة"): "Almzyraa",
    ("07", "الوطاية"): "AlwtAya",
    ("07", "برانيس"): "brAnys",
    ("07", "برج بن عزوز"): "brjbnazwz",
    ("07", "بسكرة"): "bskra",
    ("07", "بوشقرون"): "bwshqrwn",
    ("07", "جمورة"): "jmwra",
    ("07", "خنقة سيدي ناجي"): "khnqasydynAjy",
    ("07", "زريبة الوادي"): "zrybaAlwAdy",
    ("07", "سيدي عقبة"): "sydyaqba",
    ("07", "شتمة"): "shtma",
    ("07", "طولقة"): "twlqa",
    ("07", "عين الناقة"): "aynAlnAqa",
    ("07", "عين زعطوط"): "aynzatwt",
    ("07", "فوغالة"): "fwghAla",
    ("07", "ليشانة"): "lyshAna",
    ("07", "ليوة"): "lywa",
    ("07", "مخادمة"): "mkhAdma",
    ("07", "مشونش"): "mshwnsh",
    ("07", "مليلي"): "mlyly",
    ("08", "العبادلة"): "AlabAdla",
    ("08", "القنادسة"): "AlqnAdsa",
    ("08", "المريجة"): "Almryja",
    ("08", "بشار"): "bshAr",
    ("08", "بني ونيف"): "bnywnyf",
    ("08", "بوكايس"): "bwkAys",
    ("08", "تاغيت"): "tAghyt",
    ("08", "تبلبالة"): "tblbAla",
    ("08", "عرق فراج"): "arqfrAj",
    ("08", "لحمر"): "lhmr",
    ("08", "مشرع هواري بومدين"): "mshrahwArybwmdyn",
    ("08", "موغل"): "mwghl",
    ("09", "أولاد يعيش"): "AwlAdyaysh",
    ("09", "الأربعاء"): "AlArbaA",
    ("09", "البليدة"): "Alblyda",
    ("09", "الشبلي"): "Alshbly",
    ("09", "الشريعة"): "Alshryaa",
    ("09", "الشفة"): "Alshfa",
    ("09", "الصومعة"): "Alswmaa",
    ("09", "العفرون"): "Alafrwn",
    ("09", "اولاد سلامة"): "AwlAdslAma",
    ("09", "بن خليل"): "bnkhlyl",
    ("09", "بني تامو"): "bnytAmw",
    ("09", "بني مراد"): "bnymrAd",
    ("09", "بوعرفة"): "bwarfa",
    ("09", "بوعينان"): "bwaynAn",
    ("09", "بوفاريك"): "bwfAryk",
    ("09", "بوقرة"): "bwqra",
    ("09", "جبابرة"): "jbAbra",
    ("09", "حمام ملوان"): "hmAmmlwAn",
    ("09", "صوحان"): "swhAn",
    ("09", "عين الرمانة"): "aynAlrmAna",
    ("09", "قرواو"): "qrwAw",
    ("09", "مفتاح"): "mftAh",
    ("09", "موزاية"): "mwzAya",
    ("09", "وادي العلايق"): "wAdyAlalAyq",
    ("09", "وادي جر"): "wAdyjr",
    ("10", "آث  منصور"): "Athmnswr",
    ("10", "أعمر"): "Aamr",
    ("10", "أغبالو"): "AghbAlw",
    ("10", "أمشدالة"): "AmshdAla",
    ("10", "أهل القصر"): "AhlAlqsr",
    ("10", "أولاد راشد"): "AwlAdrAshd",
    ("10", "أيت لعزيز"): "Aytlazyz",
    ("10", "الأخضرية"): "AlAkhdrya",
    ("10", "الأسنام"): "AlAsnAm",
    ("10", "البويرة"): "Albwyra",
    ("10", "الحاكمية"): "AlhAkmya",
    ("10", "الحجرة الزرقاء"): "AlhjraAlzrqA",
    ("10", "الخبوزية"): "Alkhbwzya",
    ("10", "الدشمية"): "Aldshmya",
    ("10", "العجيبة"): "Alajyba",
    ("10", "المعمورة"): "Almamwra",
    ("10", "المقراني"): "AlmqrAny",
    ("10", "الهاشمية"): "AlhAshmya",
    ("10", "بئر غبالو"): "byrghbAlw",
    ("10", "برج أوخريص"): "brjAwkhrys",
    ("10", "بشلول"): "bshlwl",
    ("10", "بودربالة"): "bwdrbAla",
    ("10", "بوكرم"): "bwkrm",
    ("10", "تاغزوت"): "tAghzwt",
    ("10", "تاقديت"): "tAqdyt",
    ("10", "جباحية"): "jbAhya",
    ("10", "حنيف"): "hnyf",
    ("10", "حيزر"): "hyzr",
    ("10", "ديرة"): "dyra",
    ("10", "روراوة"): "rwrAwa",
    ("10", "ريدان"): "rydAn",
    ("10", "زبربر"): "zbrbr",
    ("10", "سحاريج"): "shAryj",
    ("10", "سور الغزلان"): "swrAlghzlAn",
    ("10", "سوق الخميس"): "swqAlkhmys",
    ("10", "شرفة"): "shrfa",
    ("10", "عين الترك"): "aynAltrk",
    ("10", "عين الحجر"): "aynAlhjr",
    ("10", "عين العلوي"): "aynAlalwy",
    ("10", "عين بسام"): "aynbsAm",
    ("10", "قادرية"): "qAdrya",
    ("10", "قرومة"): "qrwma",
    ("10", "مزدور"): "mzdwr",
    ("10", "معلة"): "mala",
    ("10", "وادي البردي"): "wAdyAlbrdy",
    ("11", "أدلس"): "Adls",
    ("11", "ابلسة"): "Ablsa",
    ("11", "تاظروك"): "tAzrwk",
    ("11", "تمنراست"): "tmnrAst",
    ("11", "عين امقل"): "aynAmql",
    ("12", "أم علي"): "Amaly",
    ("12", "الحمامات"): "ElHammamet",
    ("12", "الحويجبات"): "AlhwyjbAt",
    ("12", "الشريعة"): "Cheria",
    ("12", "العقلة"): "Alaqla",
    ("12", "العقلة المالحة"): "AlaqlaAlmAlha",
    ("12", "العوينات"): "AlawynAt",
    ("12", "الكويف"): "Alkwyf",
    ("12", "الماء الابيض"): "AlmAAlAbyd",
    ("12", "المريج"): "Almryj",
    ("12", "المزرعة"): "Almzraa",
    ("12", "الونزة"): "Ouenza",
    ("12", "بئر الذهب"): "byrAldhhb",
    ("12", "بئر العاتر"): "BirElAter",
    ("12", "بئر مقدم"): "byrmqdm",
    ("12", "بجن"): "bjn",
    ("12", "بكارية"): "bkArya",
    ("12", "بوخضرة"): "bwkhdra",
    ("12", "بولحاف الدير"): "bwlhAfAldyr",
    ("12", "تبسة"): "tbsa",
    ("12", "ثليجان"): "thlyjAn",
    ("12", "سطح قنطيس"): "sthqntys",
    ("12", "صفصاف الوسرى"): "sfsAfAlwsra",
    ("12", "عين الزرقاء"): "aynAlzrqA",
    ("12", "فركان"): "frkAn",
    ("12", "قريقر"): "qryqr",
    ("12", "مرسط"): "Morsott",
    ("12", "نقرين"): "nqryn",
    ("13", "أولاد رياح"): "AwlAdryAh",
    ("13", "أولاد ميمون"): "AwlAdmymwn",
    ("13", "البويهي"): "Albwyhy",
    ("13", "الحناية"): "AlhnAya",
    ("13", "الرمشي"): "Alrmshy",
    ("13", "السواحلية"): "AlswAhlya",
    ("13", "السواني"): "AlswAny",
    ("13", "العريشة"): "Alarysha",
    ("13", "العزايل"): "AlazAyl",
    ("13", "الغزوات"): "AlghzwAt",
    ("13", "الفحول"): "Alfhwl",
    ("13", "القور"): "Alqwr",
    ("13", "باب العسة"): "bAbAlasa",
    ("13", "بن سكران"): "bnskrAn",
    ("13", "بني بهدل"): "bnybhdl",
    ("13", "بني بوسعيد"): "bnybwsayd",
    ("13", "بني خلاد"): "bnykhlAd",
    ("13", "بني سنوس"): "bnysnws",
    ("13", "بني صميل"): "bnysmyl",
    ("13", "بني مستر"): "bnymstr",
    ("13", "بني وارسوس"): "bnywArsws",
    ("13", "بوحلو"): "bwhlw",
    ("13", "تلمسان"): "tlmsAn",
    ("13", "تيانت"): "tyAnt",
    ("13", "تيرني بني هديل"): "tyrnybnyhdyl",
    ("13", "جبالة"): "jbAla",
    ("13", "حمام بوغرارة"): "hmAmbwghrAra",
    ("13", "دار يغمراسن"): "dAryghmrAsn",
    ("13", "زناتة"): "znAta",
    ("13", "سبدو"): "sbdw",
    ("13", "سبعة شيوخ"): "sbaashywkh",
    ("13", "سوق الثلاثاء"): "swqAlthlAthA",
    ("13", "سيدي الجيلالي"): "sydyAljylAly",
    ("13", "سيدي العبدلي"): "sydyAlabdly",
    ("13", "سيدي مجاهد"): "sydymjAhd",
    ("13", "شتوان"): "shtwAn",
    ("13", "صبرة"): "sbra",
    ("13", "عمير"): "amyr",
    ("13", "عين الكبيرة"): "aynAlkbyra",
    ("13", "عين النحالة"): "aynAlnhAla",
    ("13", "عين تالوت"): "ayntAlwt",
    ("13", "عين غرابة"): "aynghrAba",
    ("13", "عين فتاح"): "aynftAh",
    ("13", "عين فزة"): "aynfza",
    ("13", "عين يوسف"): "aynywsf",
    ("13", "فلاوسن"): "flAwsn",
    ("13", "مرسى بن مهيدي"): "mrsabnmhydy",
    ("13", "مسيردة الفواقة"): "msyrdaAlfwAqa",
    ("13", "مغنية"): "mghnya",
    ("13", "منصورة"): "mnswra",
    ("13", "ندرومة"): "ndrwma",
    ("13", "هنين"): "hnyn",
    ("13", "وادي الخضر"): "wAdyAlkhdr",
    ("14", "الرحوية"): "Alrhwya",
    ("14", "الرشايقة"): "AlrshAyqa",
    ("14", "السبت"): "Alsbt",
    ("14", "السبعين"): "Alsbayn",
    ("14", "السوقر"): "Alswqr",
    ("14", "الفايجة"): "AlfAyja",
    ("14", "الناظورة"): "AlnAzwra",
    ("14", "النعيمة"): "Alnayma",
    ("14", "بوقرة"): "bwqra2",
    ("14", "تاقدمت"): "tAqdmt",
    ("14", "تخمرت"): "tkhmrt",
    ("14", "توسنينة"): "twsnyna",
    ("14", "تيارت"): "tyArt",
    ("14", "تيدة"): "tyda",
    ("14", "جبيلات الرصفاء"): "jbylAtAlrsfA",
    ("14", "جيلالي بن عمار"): "jylAlybnamAr",
    ("14", "حمادية"): "hmAdya",
    ("14", "دحموني"): "dhmwny",
    ("14", "زمالة  الأمير عبد القادر"): "zmAlaAlAmyrabdAlqAdr",
    ("14", "سرغين"): "srghyn",
    ("14", "سي عبد الغني"): "syabdAlghny",
    ("14", "سيدي بختي"): "sydybkhty",
    ("14", "سيدي حسني"): "sydyhsny",
    ("14", "سيدي عبد الرحمن"): "sydyabdAlrhmn2",
    ("14", "سيدي علي ملال"): "sydyalymlAl",
    ("14", "شحيمة"): "shhyma",
    ("14", "عين الحديد"): "aynAlhdyd",
    ("14", "عين الذهب"): "aynAldhhb",
    ("14", "عين بوشقيف"): "aynbwshqyf",
    ("14", "عين دزاريت"): "ayndzAryt",
    ("14", "عين كرمس"): "aynkrms",
    ("14", "فرندة"): "frnda",
    ("14", "قرطوفة"): "qrtwfa",
    ("14", "قصر الشلالة"): "qsrAlshlAla",
    ("14", "مادنة"): "mAdna",
    ("14", "مدروسة"): "mdrwsa",
    ("14", "مدريسة"): "mdrysa",
    ("14", "مشرع الصفا"): "mshraAlsfA",
    ("14", "مغيلة"): "mghyla",
    ("14", "ملاكو"): "mlAkw",
    ("14", "مهدية"): "mhdya",
    ("14", "وادي ليلي"): "wAdylyly",
    ("15", "أبي يوسف"): "Abyywsf",
    ("15", "أزفون"): "Azfwn",
    ("15", "أسي يوسف"): "Asyywsf",
    ("15", "أغريب"): "Aghryb",
    ("15", "أقرو"): "Aqrw",
    ("15", "أقني قغران"): "AqnyqghrAn",
    ("15", "أيت  أومالو"): "AytAwmAlw",
    ("15", "أيت بــوادو"): "AytbwAdw",
    ("15", "أيت بومهدي"): "Aytbwmhdy",
    ("15", "أيت تودرت"): "Ayttwdrt",
    ("15", "أيت خليلي"): "Aytkhlyly",
    ("15", "أيت شافع"): "AytshAfa",
    ("15", "أيت عقـواشة"): "AytaqwAsha",
    ("15", "أيت عيسى ميمون"): "Aytaysamymwn",
    ("15", "أيت محمود"): "Aytmhmwd",
    ("15", "أيت يحي موسى"): "Aytyhymwsa",
    ("15", "أيت يحيى"): "Aytyhya",
    ("15", "إبودرارن"): "IbwdrArn",
    ("15", "إعــكورن"): "Iakwrn",
    ("15", "إفــرحــونان"): "IfrhwnAn",
    ("15", "إفليـــسن"): "Iflysn",
    ("15", "إمســوحال"): "ImswhAl",
    ("15", "إيجــار"): "IyjAr",
    ("15", "إيرجـــن"): "Iyrjn",
    ("15", "إيفيغاء"): "IyfyghA",
    ("15", "إيلـيــلتـن"): "Iylyltn",
    ("15", "إيلولة أومـــالو"): "IylwlaAwmAlw",
    ("15", "اقبيل"): "Aqbyl",
    ("15", "الأربعــاء ناث إيراثن"): "AlArbaAnAthIyrAthn",
    ("15", "بنــــي زمنزار"): "bnyzmnzAr",
    ("15", "بني دوالة"): "bnydwAla",
    ("15", "بني زيكــي"): "bnyzyky",
    ("15", "بني عيسي"): "bnyaysy",
    ("15", "بني يني"): "bnyyny",
    ("15", "بوجيمة"): "bwjyma",
    ("15", "بوزقــن"): "bwzqn",
    ("15", "بوغني"): "bwghny",
    ("15", "بونوح"): "bwnwh",
    ("15", "تادمايت"): "tAdmAyt",
    ("15", "تيرمتين"): "tyrmtyn",
    ("15", "تيزي راشد"): "tyzyrAshd",
    ("15", "تيزي غنيف"): "tyzyghnyf",
    ("15", "تيزي نثلاثة"): "tyzynthlAtha",
    ("15", "تيزي وزو"): "tyzywzw",
    ("15", "تيقـزيرت"): "tyqzyrt",
    ("15", "تيمـيزار"): "tymyzAr",
    ("15", "ذراع الميزان"): "dhrAaAlmyzAn",
    ("15", "ذراع بن خدة"): "dhrAabnkhda",
    ("15", "زكري"): "zkry",
    ("15", "سوق الإثنين"): "swqAlIthnyn",
    ("15", "سيدي نعمان"): "sydynamAn",
    ("15", "صوامـــع"): "swAma",
    ("15", "عزازقة"): "azAzqa",
    ("15", "عين الحمام"): "aynAlhmAm",
    ("15", "عين الزاوية"): "aynAlzAwya",
    ("15", "فريحة"): "fryha",
    ("15", "فريقات"): "fryqAt",
    ("15", "ماكودة"): "mAkwda",
    ("15", "مشطراس"): "mshtrAs",
    ("15", "معـــاتقة"): "maAtqa",
    ("15", "مقــلع"): "mqla",
    ("15", "مكيرة"): "mkyra",
    ("15", "ميزرانـــة"): "myzrAna",
    ("15", "واسيف"): "wAsyf",
    ("15", "واضية"): "wAdya",
    ("15", "واقنون"): "wAqnwn",
    ("15", "يطــافن"): "ytAfn",
    ("16", "ابن عكنون"): "Abnaknwn",
    ("16", "الابيار"): "AlAbyAr",
    ("16", "الجزائر الوسطى"): "AljzAyrAlwsta",
    ("16", "الحراش"): "AlhrAsh",
    ("16", "الحمامات"): "AlhmAmAt",
    ("16", "الخرايسية"): "AlkhrAysya",
    ("16", "الدار البيضاء"): "AldArAlbydA",
    ("16", "الدرارية"): "AldrArya",
    ("16", "الدويرة"): "Aldwyra",
    ("16", "الرايس حميدو"): "AlrAyshmydw",
    ("16", "الرحمانية"): "AlrhmAnya",
    ("16", "الرويبة"): "Alrwyba",
    ("16", "السحاولة"): "AlshAwla",
    ("16", "الشراقة"): "AlshrAqa",
    ("16", "العاشور"): "AlaAshwr",
    ("16", "القبة"): "Alqba",
    ("16", "القصبة"): "Alqsba",
    ("16", "الكاليتوس"): "AlkAlytws",
    ("16", "المحمدية"): "Almhmdya",
    ("16", "المدنية"): "Almdnya",
    ("16", "المرادية"): "AlmrAdya",
    ("16", "المرسى"): "Almrsa2",
    ("16", "المعالمة"): "AlmaAlma",
    ("16", "المغارية"): "AlmghArya",
    ("16", "اولاد شبل"): "AwlAdshbl",
    ("16", "اولاد فايت"): "AwlAdfAyt",
    ("16", "بئر توتة"): "byrtwta",
    ("16", "بئر خادم"): "byrkhAdm",
    ("16", "بئر مراد رايس"): "byrmrAdrAys",
    ("16", "باب الزوار"): "bAbAlzwAr",
    ("16", "باب الوادي"): "bAbAlwAdy",
    ("16", "بابا حسن"): "bAbAhsn",
    ("16", "باش جراح"): "bAshjrAh",
    ("16", "براقي"): "brAqy",
    ("16", "برج البحري"): "brjAlbhry",
    ("16", "برج الكيفان"): "brjAlkyfAn",
    ("16", "بني مسوس"): "bnymsws",
    ("16", "بوروبة"): "bwrwba",
    ("16", "بوزريعة"): "bwzryaa",
    ("16", "بولوغين بن زيري"): "bwlwghynbnzyry",
    ("16", "تسالة المرجة"): "tsAlaAlmrja",
    ("16", "جسر قسنطينة"): "jsrqsntyna",
    ("16", "حسين داي"): "hsyndAy",
    ("16", "حيدرة"): "hydra",
    ("16", "دالي ابراهيم"): "dAlyAbrAhym",
    ("16", "رغاية"): "rghAya",
    ("16", "زرالدة"): "zrAlda",
    ("16", "سطاوالي"): "stAwAly",
    ("16", "سويدانية"): "swydAnya",
    ("16", "سيدي امحمد"): "sydyAmhmd",
    ("16", "سيدي موسى"): "sydymwsa",
    ("16", "عين بنيان"): "aynbnyAn",
    ("16", "عين طاية"): "ayntAya",
    ("16", "محمد بلوزداد"): "mhmdblwzdAd",
    ("16", "هراوة"): "hrAwa",
    ("16", "وادي السمار"): "wAdyAlsmAr",
    ("16", "وادي قريش"): "wAdyqrysh",
    ("17", "أم العظام"): "AmAlazAm",
    ("17", "الادريسية"): "AlAdrysya",
    ("17", "الجلفة"): "Aljlfa",
    ("17", "الخميس"): "Alkhmys",
    ("17", "الشارف"): "AlshArf",
    ("17", "القديد"): "Alqdyd",
    ("17", "بن يعقوب"): "bnyaqwb",
    ("17", "بنهار"): "bnhAr",
    ("17", "بويرة الأحداب"): "bwyraAlAhdAb",
    ("17", "بيرين"): "byryn",
    ("17", "تعظميت"): "tazmyt",
    ("17", "حاسي العش"): "hAsyAlash",
    ("17", "حاسي بحبح"): "hAsybhbh",
    ("17", "حاسي فدول"): "hAsyfdwl",
    ("17", "حد الصحاري"): "hdAlshAry",
    ("17", "دار الشيوخ"): "dArAlshywkh",
    ("17", "دلدول"): "dldwl",
    ("17", "دويس"): "dwys",
    ("17", "زعفران"): "zafrAn",
    ("17", "زكار"): "zkAr",
    ("17", "سد الرحال"): "sdAlrhAl",
    ("17", "سلمانة"): "slmAna",
    ("17", "سيدي بايزيد"): "sydybAyzyd",
    ("17", "سيدي لعجال"): "sydylajAl",
    ("17", "عمورة"): "amwra",
    ("17", "عين الإبل"): "aynAlIbl",
    ("17", "عين الشهداء"): "aynAlshhdA",
    ("17", "عين فقه"): "aynfqh",
    ("17", "عين معبد"): "aynmabd",
    ("17", "عين وسارة"): "aynwsAra",
    ("17", "فيض البطمة"): "fydAlbtma",
    ("17", "قرنيني"): "qrnyny",
    ("17", "قطارة"): "qtAra",
    ("17", "مجبارة"): "mjbAra",
    ("17", "مسعد"): "msad",
    ("17", "مليليحة"): "mlylyha",
    ("18", "أراقن سويسي"): "ArAqnswysy",
    ("18", "أولاد رابح"): "AwlAdrAbh",
    ("18", "أولاد يحيى خدروش"): "AwlAdyhyakhdrwsh",
    ("18", "الامير عبد القادر"): "AlAmyrabdAlqAdr",
    ("18", "الجمعة بني حبيبي"): "Aljmaabnyhbyby",
    ("18", "السطارة"): "AlstAra",
    ("18", "الشحنة"): "Alshhna",
    ("18", "الشقفة"): "Alshqfa",
    ("18", "الطاهير"): "AltAhyr",
    ("18", "العنصر"): "Alansr",
    ("18", "العوانة"): "AlawAna",
    ("18", "القنار نشفي"): "AlqnArnshfy",
    ("18", "الميلية"): "Almylya",
    ("18", "برج الطهر"): "brjAlthr",
    ("18", "بودريعة بني  ياجيس"): "bwdryaabnyyAjys",
    ("18", "بوراوي بلهادف"): "bwrAwyblhAdf",
    ("18", "بوسيف أولاد عسكر"): "bwsyfAwlAdaskr",
    ("18", "تاكسنة"): "tAksna",
    ("18", "جيجل"): "jyjl",
    ("18", "جيملة"): "jymla",
    ("18", "خيري واد عجول"): "khyrywAdajwl",
    ("18", "زيامة منصورية"): "zyAmamnswrya",
    ("18", "سلمى بن زيادة"): "slmabnzyAda",
    ("18", "سيدي عبد العزيز"): "sydyabdAlazyz",
    ("18", "سيدي معروف"): "sydymarwf",
    ("18", "غبالة"): "ghbAla",
    ("18", "قاوس"): "qAws",
    ("18", "وجانة"): "wjAna",
    ("19", "أوريسيا"): "AwrysyA",
    ("19", "أولاد تبان"): "AwlAdtbAn",
    ("19", "أولاد سي أحمد"): "AwlAdsyAhmd",
    ("19", "أولاد صابر"): "AwlAdsAbr",
    ("19", "أولاد عدوان"): "AwlAdadwAn",
    ("19", "أيت نوال مزادة"): "AytnwAlmzAda",
    ("19", "التلة"): "Altla",
    ("19", "الحامة"): "AlhAma",
    ("19", "الدهامشة"): "AldhAmsha",
    ("19", "الرصفة"): "Alrsfa",
    ("19", "الطاية"): "AltAya",
    ("19", "العلمة"): "Alalma",
    ("19", "الولجة"): "Alwlja",
    ("19", "ايت تيزي"): "Ayttyzy",
    ("19", "بئر العرش"): "byrAlarsh",
    ("19", "بئر حدادة"): "byrhdAda",
    ("19", "بابور"): "bAbwr",
    ("19", "بازر سكرة"): "bAzrskra",
    ("19", "بلاعة"): "blAaa",
    ("19", "بني شبانة"): "bnyshbAna",
    ("19", "بني عزيز"): "bnyazyz",
    ("19", "بني فودة"): "bnyfwda",
    ("19", "بني موحلي"): "bnymwhly",
    ("19", "بني ورتيلان"): "bnywrtylAn",
    ("19", "بني وسين"): "bnywsyn",
    ("19", "بوسلام"): "bwslAm",
    ("19", "بوطالب"): "bwtAlb",
    ("19", "بوعنداس"): "bwandAs",
    ("19", "بوقاعة"): "bwqAaa",
    ("19", "بيضاء برج"): "bydAbrj",
    ("19", "تاشودة"): "tAshwda",
    ("19", "تالة إيفاسن"): "tAlaIyfAsn",
    ("19", "تيزي نبشار"): "tyzynbshAr",
    ("19", "جميلة"): "jmyla",
    ("19", "حربيل"): "hrbyl",
    ("19", "حمام السخنة"): "hmAmAlskhna",
    ("19", "حمام قرقور"): "hmAmqrqwr",
    ("19", "ذراع قبيلة"): "dhrAaqbyla",
    ("19", "سرج الغول"): "srjAlghwl",
    ("19", "سطيف"): "styf",
    ("19", "صالح باي"): "sAlhbAy",
    ("19", "عموشة"): "amwsha",
    ("19", "عين أرنات"): "AinArnat",
    ("19", "عين أزال"): "aynAzAl",
    ("19", "عين الحجر"): "aynAlhjr2",
    ("19", "عين الروى"): "aynAlrwa",
    ("19", "عين السبت"): "aynAlsbt",
    ("19", "عين الكبيرة"): "aynAlkbyra2",
    ("19", "عين عباسة"): "aynabAsa",
    ("19", "عين لقراج"): "aynlqrAj",
    ("19", "عين ولمان"): "AinOulmene",
    ("19", "قجال"): "Guidjel",
    ("19", "قصر الابطال"): "qsrAlAbtAl",
    ("19", "قلال"): "qlAl",
    ("19", "قلتة زرقاء"): "qltazrqA",
    ("19", "قنزات"): "qnzAt",
    ("19", "ماوكلان"): "mAwklAn",
    ("19", "مزلوق"): "mzlwq",
    ("19", "معاوية"): "maAwya",
    ("19", "واد البارد"): "wAdAlbArd",
    ("20", "أولاد إبراهيم"): "AwlAdIbrAhym",
    ("20", "أولاد خالد"): "AwlAdkhAld",
    ("20", "الحساسنة"): "AlhsAsna",
    ("20", "المعمورة"): "Almamwra2",
    ("20", "تيرسين"): "tyrsyn",
    ("20", "دوي ثابت"): "dwythAbt",
    ("20", "سعيدة"): "sayda",
    ("20", "سيدي احمد"): "sydyAhmd",
    ("20", "سيدي بوبكر"): "sydybwbkr",
    ("20", "سيدي عمر"): "sydyamr",
    ("20", "عين الحجر"): "aynAlhjr3",
    ("20", "عين السخونة"): "aynAlskhwna",
    ("20", "عين السلطان"): "aynAlsltAn",
    ("20", "مولاي العربي"): "mwlAyAlarby",
    ("20", "هونت"): "hwnt",
    ("20", "يوب"): "ywb",
    ("21", "أم الطوب"): "AmAltwb",
    ("21", "أولاد حبابة"): "AwlAdhbAba",
    ("21", "أولاد عطية"): "AwlAdatya",
    ("21", "الحدائق"): "AlhdAyq",
    ("21", "الحروش"): "Alhrwsh",
    ("21", "الزيتونة"): "Alzytwna",
    ("21", "السبت"): "Alsbt2",
    ("21", "الشرايع"): "AlshrAya",
    ("21", "الغدير"): "Alghdyr",
    ("21", "القل"): "Alql",
    ("21", "الكركرة"): "Alkrkra",
    ("21", "المرسى"): "Almrsa3",
    ("21", "الولجة بولبلوط"): "Alwljabwlblwt",
    ("21", "بكوش لخضر"): "bkwshlkhdr",
    ("21", "بن عزوز"): "bnazwz",
    ("21", "بني بشير"): "bnybshyr",
    ("21", "بني زيد"): "bnyzyd",
    ("21", "بني ولبان"): "bnywlbAn",
    ("21", "بوشطاطة"): "bwshtAta",
    ("21", "بين الويدان"): "bynAlwydAn",
    ("21", "تمالوس"): "tmAlws",
    ("21", "جندل سعدي محمد"): "jndlsadymhmd",
    ("21", "حمادي كرومة"): "hmAdykrwma",
    ("21", "خناق مايو"): "khnAqmAyw",
    ("21", "رمضان جمال"): "rmdAnjmAl",
    ("21", "زردازة"): "zrdAza",
    ("21", "سكيكدة"): "skykda",
    ("21", "سيدي مزغيش"): "sydymzghysh",
    ("21", "صالح بو الشعور"): "sAlhbwAlshawr",
    ("21", "عزابة"): "azAba",
    ("21", "عين بوزيان"): "aynbwzyAn",
    ("21", "عين زويت"): "aynzwyt",
    ("21", "عين شرشار"): "aynshrshAr",
    ("21", "عين قشرة"): "aynqshra",
    ("21", "فلفلة"): "flfla",
    ("21", "قنواع"): "qnwAa",
    ("21", "مجاز الدشيش"): "mjAzAldshysh",
    ("21", "وادي الزهور"): "wAdyAlzhwr",
    ("22", "الحصيبة"): "Alhsyba",
    ("22", "السهالة الثورة"): "AlshAlaAlthwra",
    ("22", "الضاية"): "AldAya",
    ("22", "العمارنة"): "AlamArna",
    ("22", "بئر الحمام"): "byrAlhmAm",
    ("22", "بضرابين المقراني"): "bdrAbynAlmqrAny",
    ("22", "بلعربي"): "blarby",
    ("22", "بن باديس"): "bnbAdys",
    ("22", "بن عشيبة شلية"): "bnashybashlya",
    ("22", "بوجبهة البرج"): "bwjbhaAlbrj",
    ("22", "بوخنفيس"): "bwkhnfys",
    ("22", "تاودموت"): "tAwdmwt",
    ("22", "تسالة"): "tsAla",
    ("22", "تغاليمت"): "tghAlymt",
    ("22", "تفسور"): "tfswr",
    ("22", "تلاغ"): "tlAgh",
    ("22", "تلموني"): "tlmwny",
    ("22", "تنيرة"): "tnyra",
    ("22", "حاسي دحو"): "hAsydhw",
    ("22", "حاسي زهانة"): "hAsyzhAna",
    ("22", "راس الماء"): "rAsAlmA",
    ("22", "رجم دموش"): "rjmdmwsh",
    ("22", "زروالة"): "zrwAla",
    ("22", "سفيزف"): "sfyzf",
    ("22", "سيدي ابراهيم"): "sydyAbrAhym",
    ("22", "سيدي بلعباس"): "sydyblabAs",
    ("22", "سيدي حمادوش"): "sydyhmAdwsh",
    ("22", "سيدي خالد"): "sydykhAld",
    ("22", "سيدي دحو الزاير"): "sydydhwAlzAyr",
    ("22", "سيدي شعيب"): "sydyshayb",
    ("22", "سيدي علي بن يوب"): "sydyalybnywb",
    ("22", "سيدي علي بوسيدي"): "sydyalybwsydy",
    ("22", "سيدي لحسن"): "sydylhsn",
    ("22", "سيدي يعقوب"): "sydyyaqwb",
    ("22", "شيطوان البلايلة"): "shytwAnAlblAyla",
    ("22", "طابية"): "tAbya",
    ("22", "عين أدن"): "aynAdn",
    ("22", "عين البرد"): "aynAlbrd",
    ("22", "عين الثريد"): "aynAlthryd",
    ("22", "عين تندمين"): "ayntndmyn",
    ("22", "عين قادة"): "aynqAda",
    ("22", "لمطار"): "lmtAr",
    ("22", "مرحوم"): "mrhwm",
    ("22", "مرين"): "mryn",
    ("22", "مزاورو"): "mzAwrw",
    ("22", "مسيد"): "msyd",
    ("22", "مصطفى بن ابراهيم"): "mstfabnAbrAhym",
    ("22", "مكدرة"): "mkdra",
    ("22", "مولاي سليسن"): "mwlAyslysn",
    ("22", "وادي السبع"): "wAdyAlsba",
    ("22", "وادي تاوريرة"): "wAdytAwryra",
    ("22", "وادي سفيون"): "wAdysfywn",
    ("23", "البوني"): "Albwny",
    ("23", "التريعات"): "AltryaAt",
    ("23", "الحجار"): "AlhjAr",
    ("23", "الشرفة"): "Alshrfa",
    ("23", "العلمة"): "Alalma2",
    ("23", "برحال"): "brhAl",
    ("23", "سرايدي"): "srAydy",
    ("23", "سيدي عمار"): "sydyamAr",
    ("23", "شطايبي"): "shtAyby",
    ("23", "عنابة"): "anAba",
    ("23", "عين الباردة"): "aynAlbArda",
    ("23", "واد العنب"): "wAdAlanb",
    ("24", "الدهوارة"): "AldhwAra",
    ("24", "الركنية"): "Alrknya",
    ("24", "الفجوج"): "Alfjwj",
    ("24", "برج صباط"): "brjsbAt",
    ("24", "بلخير"): "blkhyr",
    ("24", "بن جراح"): "bnjrAh",
    ("24", "بني مزلين"): "bnymzlyn",
    ("24", "بوحشانة"): "bwhshAna",
    ("24", "بوحمدان"): "bwhmdAn",
    ("24", "بوشقوف"): "bwshqwf",
    ("24", "بوعاتي محمود"): "bwaAtymhmwd",
    ("24", "بومهرة أحمد"): "bwmhraAhmd",
    ("24", "تاملوكة"): "tAmlwka",
    ("24", "جبالة الخميسي"): "jbAlaAlkhmysy",
    ("24", "حمام النبايل"): "hmAmAlnbAyl",
    ("24", "حمام دباغ"): "hmAmdbAgh",
    ("24", "رأس العقبة"): "rAsAlaqba",
    ("24", "سلاوة عنونة"): "slAwaanwna",
    ("24", "عين العربي"): "aynAlarby",
    ("24", "عين بن بيضاء"): "aynbnbydA",
    ("24", "عين رقادة"): "aynrqAda",
    ("24", "عين صندل"): "aynsndl",
    ("24", "عين مخلوف"): "aynmkhlwf",
    ("24", "قالمة"): "GuelmaVille",
    ("24", "قلعة بوصبع"): "qlaabwsba",
    ("24", "لخزارة"): "lkhzAra",
    ("24", "مجاز الصفاء"): "mjAzAlsfA",
    ("24", "مجاز عمار"): "mjAzamAr",
    ("24", "نشماية"): "nshmAya",
    ("24", "هواري بومدين"): "hwArybwmdyn",
    ("24", "هيليوبوليس"): "Heliopolis",
    ("24", "وادي الزناتي"): "wAdyAlznAty",
    ("24", "وادي الشحم"): "wAdyAlshhm",
    ("24", "وادي فراغة"): "wAdyfrAgha",
    ("25", "أبن باديس الهرية"): "AbnbAdysAlhrya",
    ("25", "أولاد رحمون"): "AwlAdrhmwn",
    ("25", "ابن زياد"): "AbnzyAd",
    ("25", "الخروب"): "ElKhroub",
    ("25", "بني حميدان"): "bnyhmydAn",
    ("25", "بوجريو مسعود"): "bwjrywmsawd",
    ("25", "حامة بوزيان"): "HammaBouziane",
    ("25", "ديدوش مراد"): "dydwshmrAd",
    ("25", "زيغود يوسف"): "zyghwdywsf",
    ("25", "عين السمارة"): "aynAlsmAra",
    ("25", "عين عبيد"): "aynabyd",
    ("25", "قسنطينة"): "qsntyna",
    ("26", "أم الجليل"): "AmAljlyl",
    ("26", "أولاد إبراهيم"): "AwlAdIbrAhym2",
    ("26", "أولاد امعرف"): "AwlAdAmarf",
    ("26", "أولاد بوعشرة"): "AwlAdbwashra",
    ("26", "أولاد دايد"): "AwlAddAyd",
    ("26", "أولاد عنتر"): "AwlAdantr",
    ("26", "أولاد هلال"): "AwlAdhlAl",
    ("26", "البرواقية"): "AlbrwAqya",
    ("26", "الحمدانية"): "AlhmdAnya",
    ("26", "الحوضان"): "AlhwdAn",
    ("26", "الربعية"): "Alrbaya",
    ("26", "الزبيرية"): "Alzbyrya",
    ("26", "السانق"): "AlsAnq",
    ("26", "السواقي"): "AlswAqy",
    ("26", "الشهبونية"): "Alshhbwnya",
    ("26", "العزيزية"): "Alazyzya",
    ("26", "العمارية"): "AlamArya",
    ("26", "العوينات"): "AlawynAt2",
    ("26", "العيساوية"): "AlaysAwya",
    ("26", "القلب الكبير"): "AlqlbAlkbyr",
    ("26", "الكاف الاخضر"): "AlkAfAlAkhdr",
    ("26", "المدية"): "Almdya",
    ("26", "بئر بن عابد"): "byrbnaAbd",
    ("26", "بعطة"): "bata",
    ("26", "بن شكاو"): "bnshkAw",
    ("26", "بني سليمان"): "bnyslymAn",
    ("26", "بوسكن"): "bwskn",
    ("26", "بوشراحيل"): "bwshrAhyl",
    ("26", "بوعيش"): "bwaysh",
    ("26", "بوعيشون"): "bwayshwn",
    ("26", "بوغار"): "bwghAr",
    ("26", "بوغزول"): "bwghzwl",
    ("26", "تابلاط"): "tAblAt",
    ("26", "تفراوت"): "tfrAwt",
    ("26", "تمسقيدة"): "tmsqyda",
    ("26", "تيزي مهدي"): "tyzymhdy",
    ("26", "ثلاث دوائر"): "thlAthdwAyr",
    ("26", "جواب"): "jwAb",
    ("26", "حناشة"): "hnAsha",
    ("26", "خمس جوامع"): "khmsjwAma",
    ("26", "دراق"): "drAq",
    ("26", "ذراع السمار"): "dhrAaAlsmAr",
    ("26", "سدراية"): "sdrAya",
    ("26", "سغوان"): "sghwAn",
    ("26", "سي المحجوب"): "syAlmhjwb",
    ("26", "سيدي الربيع"): "sydyAlrbya",
    ("26", "سيدي دامد"): "sydydAmd",
    ("26", "سيدي زهار"): "sydyzhAr",
    ("26", "سيدي زيان"): "sydyzyAn",
    ("26", "سيدي نعمان"): "sydynamAn2",
    ("26", "شلالة العذاورة"): "shlAlaAladhAwra",
    ("26", "شنيقل"): "shnyql",
    ("26", "عزيز"): "azyz",
    ("26", "عوامري"): "awAmry",
    ("26", "عين اقصير"): "aynAqsyr",
    ("26", "عين بوسيف"): "aynbwsyf",
    ("26", "قصر البخاري"): "qsrAlbkhAry",
    ("26", "مجبر"): "mjbr",
    ("26", "مزغنة"): "mzghna",
    ("26", "مغراوة"): "mghrAwa",
    ("26", "مفاتحة"): "mfAtha",
    ("26", "ميهوب"): "myhwb",
    ("26", "وادي حربيل"): "wAdyhrbyl",
    ("26", "وزرة"): "wzra",
    ("27", "أولاد بوغالم"): "AwlAdbwghAlm",
    ("27", "أولاد مع الله"): "AwlAdmaAllh",
    ("27", "الحسيان (بني ياحي"): "AlhsyAnbnyyAhy",
    ("27", "السوافلية"): "AlswAflya",
    ("27", "الطواهرية"): "AltwAhrya",
    ("27", "بن عبد المالك رمضان"): "bnabdAlmAlkrmdAn",
    ("27", "بوقيراط"): "bwqyrAt",
    ("27", "تزقايت"): "tzqAyt",
    ("27", "حاسي ماماش"): "hAsymAmAsh",
    ("27", "حجاج"): "hjAj",
    ("27", "خضرة"): "khdra",
    ("27", "خير الدين"): "khyrAldyn",
    ("27", "ستيدية"): "stydya",
    ("27", "سور"): "swr",
    ("27", "سيدي بلعطار"): "sydyblatAr",
    ("27", "سيدي علي"): "sydyaly",
    ("27", "سيدي لخضر"): "sydylkhdr",
    ("27", "سيرات"): "syrAt",
    ("27", "صفصاف"): "sfsAf",
    ("27", "صيادة"): "syAda",
    ("27", "عشعاشة"): "ashaAsha",
    ("27", "عين بودينار"): "aynbwdynAr",
    ("27", "عين تادلس"): "ayntAdls",
    ("27", "عين سيدي الشريف"): "aynsydyAlshryf",
    ("27", "عين نويسي"): "aynnwysy",
    ("27", "فرناقة"): "frnAqa",
    ("27", "ماسرة"): "mAsra",
    ("27", "مزغران"): "mzghrAn",
    ("27", "مستغانم"): "mstghAnm",
    ("27", "منصورة"): "mnswra2",
    ("27", "نكمارية"): "nkmArya",
    ("27", "وادي الخير"): "wAdyAlkhyr",
    ("28", "أولاد دراج"): "AwlAddrAj",
    ("28", "أولاد سليمان"): "AwlAdslymAn",
    ("28", "أولاد سيدي ابراهيم"): "AwlAdsydyAbrAhym",
    ("28", "أولاد عدي لقبالة"): "AwlAdadylqbAla",
    ("28", "أولاد ماضي"): "AwlAdmAdy",
    ("28", "أولاد منصور"): "AwlAdmnswr",
    ("28", "الحوامد"): "AlhwAmd",
    ("28", "السوامع"): "AlswAma",
    ("28", "المسيلة"): "Almsyla",
    ("28", "المطارفة"): "AlmtArfa",
    ("28", "المعاضيد"): "AlmaAdyd",
    ("28", "الهامل"): "AlhAml",
    ("28", "امجدل"): "Amjdl",
    ("28", "بئر فضة"): "byrfda",
    ("28", "برهوم"): "brhwm",
    ("28", "بلعايبة"): "blaAyba",
    ("28", "بن زوه"): "bnzwh",
    ("28", "بن سرور"): "bnsrwr",
    ("28", "بني يلمان"): "bnyylmAn",
    ("28", "بوسعادة"): "bwsaAda",
    ("28", "بوطي السايح"): "bwtyAlsAyh",
    ("28", "تارمونت"): "tArmwnt",
    ("28", "تامسة"): "tAmsa",
    ("28", "جبل مساعد"): "jblmsAad",
    ("28", "حمام الضلعة"): "hmAmAldlaa",
    ("28", "خبانة"): "khbAna",
    ("28", "خطوطي سد الجير"): "khtwtysdAljyr",
    ("28", "دهاهنة"): "dhAhna",
    ("28", "زرزور"): "zrzwr",
    ("28", "سليم"): "slym",
    ("28", "سيدي امحمد"): "sydyAmhmd2",
    ("28", "سيدي عامر"): "sydyaAmr",
    ("28", "سيدي عيسى"): "sydyaysa",
    ("28", "سيدي هجرس"): "sydyhjrs",
    ("28", "شلال"): "shlAl",
    ("28", "عين الحجل"): "aynAlhjl",
    ("28", "عين الخضراء"): "aynAlkhdrA",
    ("28", "عين الريش"): "aynAlrysh",
    ("28", "عين الملح"): "aynAlmlh",
    ("28", "عين فارس"): "aynfArs",
    ("28", "محمد بوضياف"): "mhmdbwdyAf",
    ("28", "مسيف"): "msyf",
    ("28", "معاريف"): "maAryf",
    ("28", "مقرة"): "mqra",
    ("28", "مناعة"): "mnAaa",
    ("28", "ولتام"): "wltAm",
    ("28", "ونوغة"): "wnwgha",
    ("29", "البرج"): "Albrj",
    ("29", "الحشم"): "Alhshm",
    ("29", "السهايلية"): "AlshAylya",
    ("29", "الشرفاء"): "AlshrfA",
    ("29", "العلايمية"): "AlalAymya",
    ("29", "الغمري"): "Alghmry",
    ("29", "القرط"): "Alqrt",
    ("29", "القطنة"): "Alqtna",
    ("29", "القعدة"): "Alqada",
    ("29", "المأمونية"): "AlmAmwnya",
    ("29", "المحمدية"): "Almhmdya2",
    ("29", "المطمور"): "Almtmwr",
    ("29", "المنور"): "Almnwr",
    ("29", "بنيان"): "bnyAn",
    ("29", "بوحنيفية"): "bwhnyfya",
    ("29", "بوهني"): "bwhny",
    ("29", "تيزي"): "tyzy",
    ("29", "تيغنيف"): "tyghnyf",
    ("29", "حسين"): "hsyn",
    ("29", "خلوية"): "khlwya",
    ("29", "رأس عين عميروش"): "rAsaynamyrwsh",
    ("29", "زلامطة"): "zlAmta",
    ("29", "زهانة"): "zhAna",
    ("29", "سجرارة"): "sjrAra",
    ("29", "سيدي بوسعيد"): "sydybwsayd",
    ("29", "سيدي عبد الجبار"): "sydyabdAljbAr",
    ("29", "سيدي عبد المومن"): "sydyabdAlmwmn",
    ("29", "سيدي قادة"): "sydyqAda",
    ("29", "سيق"): "syq",
    ("29", "عقاز"): "aqAz",
    ("29", "عوف"): "awf",
    ("29", "عين أفرص"): "aynAfrs",
    ("29", "عين فارس"): "aynfArs2",
    ("29", "عين فراح"): "aynfrAh",
    ("29", "عين فكان"): "aynfkAn",
    ("29", "غروس"): "ghrws",
    ("29", "غريس"): "ghrys",
    ("29", "فراقيق"): "frAqyq",
    ("29", "فروحة"): "frwha",
    ("29", "قرجوم"): "qrjwm",
    ("29", "ماقضة"): "mAqda",
    ("29", "ماوسة"): "mAwsa",
    ("29", "معسكر"): "maskr",
    ("29", "مقطع الدوز"): "mqtaAldwz",
    ("29", "نسمط"): "nsmt",
    ("29", "وادي الأبطال"): "wAdyAlAbtAl",
    ("29", "وادي التاغية"): "wAdyAltAghya",
    ("30", "البرمة"): "Albrma",
    ("30", "الرويسات"): "AlrwysAt",
    ("30", "انقوسة"): "Anqwsa",
    ("30", "حاسي بن عبد الله"): "hAsybnabdAllh",
    ("30", "حاسي مسعود"): "hAsymsawd",
    ("30", "سيدي خويلد"): "sydykhwyld",
    ("30", "عين البيضاء"): "aynAlbydA",
    ("30", "ورقلة"): "wrqla",
    ("31", "أرزيو"): "Arzyw",
    ("31", "البراية"): "AlbrAya",
    ("31", "السانية"): "AlsAnya",
    ("31", "العنصر"): "Alansr2",
    ("31", "الكرمة"): "Alkrma",
    ("31", "المرسى الكبير"): "AlmrsaAlkbyr",
    ("31", "بئر الجير"): "byrAljyr",
    ("31", "بطيوة"): "btywa",
    ("31", "بن فريحة"): "bnfryha",
    ("31", "بوتليليس"): "bwtlylys",
    ("31", "بوسفر"): "bwsfr",
    ("31", "بوفاتيس"): "bwfAtys",
    ("31", "حاسي بن عقبة"): "hAsybnaqba",
    ("31", "حاسي بونيف"): "hAsybwnyf",
    ("31", "حاسي مفسوخ"): "hAsymfswkh",
    ("31", "سيدي الشحمي"): "sydyAlshhmy",
    ("31", "سيدي بن يبقى"): "sydybnybqa",
    ("31", "طفراوي"): "tfrAwy",
    ("31", "عين البية"): "aynAlbya",
    ("31", "عين الترك"): "aynAltrk2",
    ("31", "عين الكرمة"): "aynAlkrma",
    ("31", "قديل"): "qdyl",
    ("31", "مرسى الحجاج"): "mrsaAlhjAj",
    ("31", "مسرغين"): "msrghyn",
    ("31", "وادي تليلات"): "wAdytlylAt",
    ("31", "وهران"): "whrAn",
    ("32", "اربوات"): "ArbwAt",
    ("32", "الأبيض سيدي الشيخ"): "AlAbydsydyAlshykh",
    ("32", "البنود"): "Albnwd",
    ("32", "البيض"): "Albyd",
    ("32", "الخيثر"): "Alkhythr",
    ("32", "الشقيق"): "Alshqyq",
    ("32", "الغاسول"): "AlghAswl",
    ("32", "الكاف الأحمر"): "AlkAfAlAhmr",
    ("32", "المحرة"): "Almhra",
    ("32", "بريزينة"): "bryzyna",
    ("32", "بوسمغون"): "bwsmghwn",
    ("32", "بوعلام"): "bwalAm",
    ("32", "بوقطب"): "bwqtb",
    ("32", "توسمولين"): "twsmwlyn",
    ("32", "رقاصة"): "rqAsa",
    ("32", "ستيتن"): "stytn",
    ("32", "سيدي سليمان"): "sydyslymAn",
    ("32", "سيدي طيفور"): "sydytyfwr",
    ("32", "سيدي عامر"): "sydyaAmr2",
    ("32", "شلالة"): "shlAla",
    ("32", "عين العراك"): "aynAlarAk",
    ("32", "كراكدة"): "krAkda",
    ("33", "إن أمناس"): "InAmnAs",
    ("33", "إيليزي"): "Iylyzy",
    ("33", "برج عمر إدريس"): "brjamrIdrys",
    ("33", "دبداب"): "dbdAb",
    ("34", "أولاد أبراهم"): "AwlAdAbrAhm",
    ("34", "أولاد دحمان"): "AwlAddhmAn",
    ("34", "أولاد سيدي ابراهيم"): "AwlAdsydyAbrAhym2",
    ("34", "الحمادية"): "AlhmAdya",
    ("34", "الرابطة"): "AlrAbta",
    ("34", "العش"): "Alash",
    ("34", "العناصر"): "AlanAsr",
    ("34", "القصور"): "Alqswr",
    ("34", "القلة"): "Alqla",
    ("34", "الماين"): "AlmAyn",
    ("34", "المنصورة"): "Mansoura",
    ("34", "المهير"): "Almhyr",
    ("34", "الياشير"): "AlyAshyr",
    ("34", "بئر قاصد علي"): "byrqAsdaly",
    ("34", "برج الغدير"): "brjAlghdyr",
    ("34", "برج بوعريرج"): "brjbwaryrj",
    ("34", "برج زمورة"): "brjzmwra",
    ("34", "بليمور"): "blymwr",
    ("34", "بن داود"): "bndAwd",
    ("34", "تسامرت"): "tsAmrt",
    ("34", "تفرق"): "tfrq",
    ("34", "تقلعيت"): "tqlayt",
    ("34", "تيكستار"): "tykstAr",
    ("34", "ثنية النصر"): "thnyaAlnsr",
    ("34", "جعافرة"): "jaAfra",
    ("34", "حرازة"): "hrAza",
    ("34", "حسناوة"): "hsnAwa",
    ("34", "خليل"): "khlyl",
    ("34", "رأس الوادي"): "rAsAlwAdy",
    ("34", "سيدي أمبارك"): "sydyAmbArk",
    ("34", "عين تاغروت"): "ayntAghrwt",
    ("34", "عين تسرة"): "ayntsra",
    ("34", "غيلاسة"): "ghylAsa",
    ("34", "مجانة"): "Medjana",
    ("35", "أعفير"): "Aafyr",
    ("35", "أولاد عيسى"): "AwlAdaysa",
    ("35", "أولاد موسى"): "AwlAdmwsa",
    ("35", "أولاد هداج"): "AwlAdhdAj",
    ("35", "الاربعطاش"): "AlArbatAsh",
    ("35", "الثنية"): "Althnya",
    ("35", "الخروبة"): "Alkhrwba",
    ("35", "الناصرية"): "AlnAsrya",
    ("35", "برج منايل"): "brjmnAyl",
    ("35", "بغلية"): "bghlya",
    ("35", "بن شود"): "bnshwd",
    ("35", "بني عمران"): "bnyamrAn",
    ("35", "بودواو"): "bwdwAw",
    ("35", "بودواو البحري"): "bwdwAwAlbhry",
    ("35", "بوزقزة قدارة"): "bwzqzaqdAra",
    ("35", "بومرداس"): "bwmrdAs",
    ("35", "تاورقة"): "tAwrqa",
    ("35", "تيجلابين"): "tyjlAbyn",
    ("35", "تيمزريت"): "tymzryt2",
    ("35", "جنات"): "jnAt",
    ("35", "حمادي"): "hmAdy",
    ("35", "خميس الخشنة"): "khmysAlkhshna",
    ("35", "دلس"): "dls",
    ("35", "زموري"): "zmwry",
    ("35", "سوق الحد"): "swqAlhd",
    ("35", "سي مصطفى"): "symstfa",
    ("35", "سيدي داود"): "sydydAwd",
    ("35", "شعبة العامر"): "shabaAlaAmr",
    ("35", "عمال"): "amAl",
    ("35", "قورصو"): "qwrsw",
    ("35", "لقاطة"): "lqAta",
    ("35", "يسر"): "ysr",
    ("36", "البسباس"): "AlbsbAs",
    ("36", "الذرعـان"): "AldhraAn",
    ("36", "الزيتونة"): "Alzytwna2",
    ("36", "السوارخ"): "AlswArkh",
    ("36", "الشافية"): "AlshAfya",
    ("36", "الشط"): "Alsht",
    ("36", "الطارف"): "AltArf",
    ("36", "العيون"): "Alaywn",
    ("36", "القالة"): "AlqAla",
    ("36", "بحيرة الطيور"): "bhyraAltywr",
    ("36", "بريحان"): "bryhAn",
    ("36", "بن مهيدي"): "bnmhydy",
    ("36", "بوثلجة"): "bwthlja",
    ("36", "بوحجار"): "bwhjAr",
    ("36", "بوقوس"): "bwqws",
    ("36", "حمام بني صالح"): "hmAmbnysAlh",
    ("36", "رمل السوق"): "rmlAlswq",
    ("36", "زريزر"): "zryzr",
    ("36", "شبيطة مختار"): "shbytamkhtAr",
    ("36", "شحاني"): "shhAny",
    ("36", "عصفور"): "asfwr",
    ("36", "عين العسل"): "aynAlasl",
    ("36", "عين الكرمة"): "aynAlkrma2",
    ("36", "وادي الزيتون"): "wAdyAlzytwn",
    ("37", "أم العسل"): "AmAlasl",
    ("37", "تندوف"): "tndwf",
    ("38", "أولاد بسام"): "AwlAdbsAm",
    ("38", "الأربعاء"): "AlArbaA2",
    ("38", "الأزهرية"): "AlAzhrya",
    ("38", "العيون"): "Alaywn2",
    ("38", "المعاصم"): "AlmaAsm",
    ("38", "الملعب"): "Almlab",
    ("38", "اليوسفية"): "Alywsfya",
    ("38", "برج الأمير عبد القادر"): "brjAlAmyrabdAlqAdr",
    ("38", "برج بونعامة"): "brjbwnaAma",
    ("38", "بني شعيب"): "bnyshayb",
    ("38", "بني لحسن"): "bnylhsn",
    ("38", "بوقائد"): "bwqAyd",
    ("38", "تملاحت"): "tmlAht",
    ("38", "تيسمسيلت"): "tysmsylt",
    ("38", "ثنية الاحد"): "thnyaAlAhd",
    ("38", "خميستي"): "khmysty",
    ("38", "سيدي العنتري"): "sydyAlantry",
    ("38", "سيدي بوتوشنت"): "sydybwtwshnt",
    ("38", "سيدي سليمان"): "sydyslymAn2",
    ("38", "سيدي عابد"): "sydyaAbd",
    ("38", "عماري"): "amAry",
    ("38", "لرجام"): "lrjAm",
    ("39", "البياضة"): "AlbyAda",
    ("39", "الحمراية"): "AlhmrAya",
    ("39", "الدبيلة"): "Aldbyla",
    ("39", "الرباح"): "AlrbAh",
    ("39", "الرقيبة"): "Alrqyba",
    ("39", "الطالب العربي"): "AltAlbAlarby",
    ("39", "الطريفاوي"): "AltryfAwy",
    ("39", "العقلة"): "Alaqla2",
    ("39", "المقرن"): "Almqrn",
    ("39", "النخلة"): "Alnkhla",
    ("39", "الوادي"): "AlwAdy",
    ("39", "اميه وانسة"): "AmyhwAnsa",
    ("39", "بن  قشة"): "bnqsha",
    ("39", "تغزوت"): "tghzwt",
    ("39", "حاسي خليفة"): "hAsykhlyfa",
    ("39", "حساني عبد الكريم"): "hsAnyabdAlkrym",
    ("39", "دوار الماء"): "dwArAlmA",
    ("39", "سيدي عون"): "sydyawn",
    ("39", "قمار"): "qmAr",
    ("39", "كوينين"): "kwynyn",
    ("39", "وادي العلندة"): "wAdyAlalnda",
    ("39", "ورماس"): "wrmAs",
    ("40", "أولاد رشاش"): "AwlAdrshAsh",
    ("40", "الحامة"): "AlhAma2",
    ("40", "الرميلة"): "Alrmyla",
    ("40", "المحمل"): "Almhml",
    ("40", "الولجة"): "Alwlja2",
    ("40", "انسيغة"): "Ansygha",
    ("40", "بابار"): "bAbAr",
    ("40", "بغاي"): "bghAy",
    ("40", "بوحمامة"): "bwhmAma",
    ("40", "تاوزيانت"): "tAwzyAnt",
    ("40", "جلال"): "jlAl",
    ("40", "خنشلة"): "khnshla",
    ("40", "خيران"): "khyrAn",
    ("40", "ششار"): "Chechar",
    ("40", "شلية"): "shlya",
    ("40", "طامزة"): "tAmza",
    ("40", "عين الطويلة"): "aynAltwyla",
    ("40", "قايس"): "Kais",
    ("40", "متوسة"): "mtwsa",
    ("40", "مصارة"): "msAra",
    ("40", "يابوس"): "yAbws",
    ("41", "أم العظايم"): "AmAlazAym",
    ("41", "أولاد إدريس"): "AwlAdIdrys",
    ("41", "أولاد مومن"): "AwlAdmwmn",
    ("41", "الحدادة"): "AlhdAda",
    ("41", "الحنانشة"): "AlhnAnsha",
    ("41", "الخضارة"): "AlkhdAra",
    ("41", "الدريعة"): "Aldryaa",
    ("41", "الراقوبة"): "AlrAqwba",
    ("41", "الزعرورية"): "Alzarwrya",
    ("41", "الزوابي"): "AlzwAby",
    ("41", "المراهنة"): "AlmrAhna",
    ("41", "المشروحة"): "Almshrwha",
    ("41", "بئر بوحوش"): "byrbwhwsh",
    ("41", "تاورة"): "tAwra",
    ("41", "ترقالت"): "trqAlt",
    ("41", "تيفاش"): "tyfAsh",
    ("41", "خميسة"): "khmysa",
    ("41", "سافل الويدان"): "sAflAlwydAn",
    ("41", "سدراتة"): "Sedrata",
    ("41", "سوق أهراس"): "swqAhrAs",
    ("41", "سيدي فرج"): "sydyfrj",
    ("41", "عين الزانة"): "aynAlzAna",
    ("41", "عين سلطان"): "aynsltAn",
    ("41", "مداوروش"): "Mdaourouch",
    ("41", "وادي الكبريت"): "wAdyAlkbryt",
    ("41", "ويلان"): "wylAn",
    ("42", "أحمر العين"): "AhmrAlayn",
    ("42", "أغبال"): "AghbAl",
    ("42", "الأرهاط"): "AlArhAt",
    ("42", "الحطاطبة"): "AlhtAtba",
    ("42", "الداموس"): "AldAmws",
    ("42", "الشعيبة"): "Alshayba",
    ("42", "القليعة"): "Alqlyaa",
    ("42", "الناظور"): "AlnAzwr",
    ("42", "بني ميلك"): "bnymylk",
    ("42", "بواسماعيل"): "bwAsmAayl",
    ("42", "بورقيقة"): "bwrqyqa",
    ("42", "بوهارون"): "bwhArwn",
    ("42", "تيبازة"): "tybAza",
    ("42", "حجرة النص"): "hjraAlns",
    ("42", "حجوط"): "hjwt",
    ("42", "خميستي"): "khmysty2",
    ("42", "دواودة"): "dwAwda",
    ("42", "سيدي راشد"): "sydyrAshd",
    ("42", "سيدي سميان"): "sydysmyAn",
    ("42", "سيدي عامر"): "sydyaAmr3",
    ("42", "سيدي غيلاس"): "sydyghylAs",
    ("42", "شرشال"): "shrshAl",
    ("42", "عين تاقورايت"): "ayntAqwrAyt",
    ("42", "فوكة"): "fwka",
    ("42", "قوراية"): "qwrAya",
    ("42", "مراد"): "mrAd",
    ("42", "مسلمون"): "mslmwn",
    ("42", "مناصر"): "mnAsr",
    ("43", "أحمد راشدي"): "AhmdrAshdy",
    ("43", "أولاد اخلوف"): "AwlAdAkhlwf",
    ("43", "اعميرة اراس"): "AamyraArAs",
    ("43", "التلاغمة"): "AltlAghma",
    ("43", "الرواشد"): "AlrwAshd",
    ("43", "الشيقارة"): "AlshyqAra",
    ("43", "العياضي برباس"): "AlayAdybrbAs",
    ("43", "القرارم قوقة"): "Grarem",
    ("43", "بن يحي عبد الرحمن"): "bnyhyabdAlrhmn",
    ("43", "بوحاتم"): "bwhAtm",
    ("43", "تاجنانت"): "tAjnAnt",
    ("43", "ترعي باينان"): "traybAynAn",
    ("43", "تسالة لمطاعي"): "tsAlalmtAay",
    ("43", "تسدان حدادة"): "tsdAnhdAda",
    ("43", "تيبرقنت"): "tybrqnt",
    ("43", "حمالة"): "hmAla",
    ("43", "دراحي بوصلاح"): "drAhybwslAh",
    ("43", "زغاية"): "zghAya",
    ("43", "سيدي خليفة"): "sydykhlyfa",
    ("43", "سيدي مروان"): "sydymrwAn",
    ("43", "شلغوم العيد"): "shlghwmAlayd",
    ("43", "عين البيضاء أحريش"): "aynAlbydAAhrysh",
    ("43", "عين التين"): "aynAltyn",
    ("43", "عين الملوك"): "aynAlmlwk",
    ("43", "فرجيوة"): "Ferdjioua",
    ("43", "مشيرة"): "mshyra",
    ("43", "ميلة"): "myla",
    ("43", "مينار زارزة"): "mynArzArza",
    ("43", "وادي العثمانية"): "wAdyAlathmAnya",
    ("43", "وادي النجاء"): "wAdyAlnjA",
    ("43", "وادي سقان"): "wAdysqAn",
    ("43", "يحي بني قشة"): "yhybnyqsha",
    ("44", "الحسانية"): "AlhsAnya",
    ("44", "الحسينية"): "Alhsynya",
    ("44", "الروينة"): "Alrwyna",
    ("44", "العامرة"): "AlaAmra",
    ("44", "العبادية"): "AlabAdya",
    ("44", "العطاف"): "AlatAf",
    ("44", "الماين"): "AlmAyn2",
    ("44", "المخاطرية"): "AlmkhAtrya",
    ("44", "بئر ولد خليفة"): "byrwldkhlyfa",
    ("44", "بربوش"): "brbwsh",
    ("44", "برج الأمير خالد"): "brjAlAmyrkhAld",
    ("44", "بطحية"): "bthya",
    ("44", "بلعاص"): "blaAs",
    ("44", "بن علال"): "bnalAl",
    ("44", "بوراشد"): "bwrAshd",
    ("44", "بومدفع"): "bwmdfa",
    ("44", "تاشتة زقاغة"): "tAshtazqAgha",
    ("44", "تبركانين"): "tbrkAnyn",
    ("44", "جليدة"): "jlyda",
    ("44", "جمعة أولاد الشيخ"): "jmaaAwlAdAlshykh",
    ("44", "جندل"): "jndl",
    ("44", "حمام ريغة"): "hmAmrygha",
    ("44", "خميس مليانة"): "khmysmlyAna",
    ("44", "زدين"): "zdyn",
    ("44", "سيدي الأخضر"): "sydyAlAkhdr",
    ("44", "طارق بن زياد"): "tArqbnzyAd",
    ("44", "عريب"): "aryb",
    ("44", "عين الاشياخ"): "aynAlAshyAkh",
    ("44", "عين البنيان"): "aynAlbnyAn",
    ("44", "عين التركي"): "aynAltrky",
    ("44", "عين الدفلى"): "aynAldfla",
    ("44", "عين السلطان"): "aynAlsltAn2",
    ("44", "عين بويحيى"): "aynbwyhya",
    ("44", "مليانة"): "mlyAna",
    ("44", "واد الجمعة"): "wAdAljmaa",
    ("44", "وادي الشرفاء"): "wAdyAlshrfA",
    ("45", "البيوض"): "Albywd",
    ("45", "القصدير"): "Alqsdyr",
    ("45", "المشرية"): "Almshrya",
    ("45", "النعامة"): "AlnaAma",
    ("45", "تيوت"): "tywt",
    ("45", "جنين بورزق"): "jnynbwrzq",
    ("45", "سفيسيفة"): "sfysyfa",
    ("45", "عسلة"): "asla",
    ("45", "عين الصفراء"): "aynAlsfrA",
    ("45", "عين بن خليل"): "aynbnkhlyl",
    ("45", "مغرار"): "mghrAr",
    ("45", "مكمن بن عمار"): "mkmnbnamAr",
    ("46", "أغلال"): "AghlAl",
    ("46", "أولاد الكيحل"): "AwlAdAlkyhl",
    ("46", "أولاد بوجمعة"): "AwlAdbwjmaa",
    ("46", "الأمير عبد القادر"): "AlAmyrabdAlqAdr2",
    ("46", "الحساسنة"): "AlhsAsna2",
    ("46", "العامرية"): "AlaAmrya2",
    ("46", "المالح"): "AlmAlh",
    ("46", "المساعيد"): "AlmsAayd",
    ("46", "بني صاف"): "bnysAf",
    ("46", "بوزجار"): "bwzjAr",
    ("46", "تارقة"): "tArqa",
    ("46", "تامزورة"): "tAmzwra",
    ("46", "حاسي الغلة"): "hAsyAlghla",
    ("46", "حمام بوحجر"): "hmAmbwhjr",
    ("46", "سيدي بن عدة"): "sydybnada",
    ("46", "سيدي بومدين"): "sydybwmdyn",
    ("46", "سيدي صافي"): "sydysAfy",
    ("46", "سيدي ورياش"): "sydywryAsh",
    ("46", "شعبة اللحم"): "shabaAllhm",
    ("46", "شنتوف"): "shntwf",
    ("46", "عقب الليل"): "aqbAllyl",
    ("46", "عين الأربعاء"): "aynAlArbaA",
    ("46", "عين الطلبة"): "aynAltlba",
    ("46", "عين الكيحل"): "aynAlkyhl",
    ("46", "عين تموشنت"): "ayntmwshnt",
    ("46", "وادي الصباح"): "wAdyAlsbAh",
    ("46", "وادي برقش"): "wAdybrqsh",
    ("46", "ولهاصة الغرابة"): "wlhAsaAlghrAba",
    ("47", "العطف"): "Alatf",
    ("47", "القرارة"): "AlqrAra",
    ("47", "المنصورة"): "Almnswra",
    ("47", "بريان"): "bryAn",
    ("47", "بونورة"): "bwnwra",
    ("47", "زلفانة"): "zlfAna",
    ("47", "سبسب"): "sbsb",
    ("47", "ضاية بن ضحوة"): "dAyabndhwa",
    ("47", "غرداية"): "ghrdAya",
    ("47", "متليلي"): "mtlyly",
    ("48", "أولاد سيدي الميهوب"): "AwlAdsydyAlmyhwb",
    ("48", "أولاد يعيش"): "AwlAdyaysh2",
    ("48", "الحاسي"): "AlhAsy2",
    ("48", "الحمادنة"): "AlhmAdna",
    ("48", "الرمكة"): "Alrmka",
    ("48", "القطار"): "AlqtAr",
    ("48", "القلعة"): "Alqlaa",
    ("48", "المطمر"): "Almtmr",
    ("48", "الولجة"): "Alwlja3",
    ("48", "بلعسل بوزقزة"): "blaslbwzqza",
    ("48", "بن داود"): "bndAwd2",
    ("48", "بني درقن"): "bnydrqn",
    ("48", "بني زنطيس"): "bnyzntys",
    ("48", "جديوية"): "jdywya",
    ("48", "حد الشكالة"): "hdAlshkAla",
    ("48", "حمري"): "hmry",
    ("48", "دار بن عبد الله"): "dArbnabdAllh",
    ("48", "زمورة"): "zmwra",
    ("48", "سوق الحد"): "swqAlhd2",
    ("48", "سيدي  خطاب"): "sydykhtAb",
    ("48", "سيدي أمحمد بن علي"): "sydyAmhmdbnaly",
    ("48", "سيدي امحمد بن عودة"): "sydyAmhmdbnawda",
    ("48", "سيدي سعادة"): "sydysaAda",
    ("48", "سيدي لزرق"): "sydylzrq",
    ("48", "عمي موسى"): "amymwsa",
    ("48", "عين الرحمة"): "aynAlrhma",
    ("48", "عين طارق"): "ayntArq",
    ("48", "غليزان"): "ghlyzAn",
    ("48", "لحلاف"): "lhlAf",
    ("48", "مازونة"): "mAzwna",
    ("48", "مديونة"): "mdywna",
    ("48", "مرجة سيدي عابد"): "mrjasydyaAbd",
    ("48", "منداس"): "mndAs",
    ("48", "وادي الجمعة"): "wAdyAljmaa",
    ("48", "وادي السلام"): "wAdyAlslAm",
    ("48", "وادي رهيو"): "wAdyrhyw",
    ("48", "واريزان"): "wAryzAn",
    ("48", "يلل"): "yll",
    ("49", "أوقروت"): "Awqrwt",
    ("49", "أولاد السعيد"): "AwlAdAlsayd",
    ("49", "أولاد عيسى"): "AwlAdaysa2",
    ("49", "المطارفة"): "AlmtArfa2",
    ("49", "تنركوك"): "tnrkwk",
    ("49", "تيميمون"): "tymymwn",
    ("49", "دلدول"): "dldwl2",
    ("49", "شروين"): "shrwyn",
    ("49", "طالمين"): "tAlmyn",
    ("49", "قصر قدور"): "qsrqdwr",
    ("50", "برج باجي مختار"): "brjbAjymkhtAr",
    ("50", "تيمياوين"): "tymyAwyn",
    ("51", "أولاد جلال"): "AwlAdjlAl",
    ("51", "الدوسن"): "Aldwsn",
    ("51", "الشعيبة"): "Alshayba2",
    ("51", "بسباس"): "bsbAs",
    ("51", "رأس الميعاد"): "rAsAlmyaAd",
    ("51", "سيدي  خالد"): "sydykhAld2",
    ("52", "أولاد خضير"): "AwlAdkhdyr",
    ("52", "إقلي"): "Iqly",
    ("52", "القصابي"): "AlqsAby",
    ("52", "الواتة"): "AlwAta",
    ("52", "بن يخلف"): "bnykhlf",
    ("52", "بني عباس"): "bnyabAs",
    ("52", "تامترت"): "tAmtrt",
    ("52", "تيمودي"): "tymwdy",
    ("52", "كرزاز"): "krzAz",
    ("53", "إينغر"): "Iynghr",
    ("53", "عين صالح"): "aynsAlh",
    ("53", "فقارة الزوى"): "fqAraAlzwa",
    ("54", "تين زواتين"): "tynzwAtyn",
    ("54", "عين قزام"): "aynqzAm",
    ("55", "الحجيرة"): "Alhjyra",
    ("55", "الزاوية العابدية"): "AlzAwyaAlaAbdya",
    ("55", "الطيبات"): "AltybAt",
    ("55", "العالية"): "AlaAlya",
    ("55", "المقارين"): "AlmqAryn",
    ("55", "المنقر"): "Almnqr",
    ("55", "النزلة"): "Alnzla",
    ("55", "بلدة اعمر"): "bldaAamr",
    ("55", "بن ناصر"): "bnnAsr",
    ("55", "تبسبست"): "tbsbst",
    ("55", "تقرت"): "tqrt",
    ("55", "تماسين"): "tmAsyn",
    ("55", "سيدي سليمان"): "sydyslymAn3",
    ("56", "برج الحواس"): "brjAlhwAs",
    ("56", "جانت"): "jAnt",
    ("57", "أم الطيور"): "AmAltywr",
    ("57", "المرارة"): "AlmrAra",
    ("57", "المغير"): "Almghyr",
    ("57", "تندلة"): "tndla",
    ("57", "جامعة"): "jAmaa",
    ("57", "سطيل"): "styl",
    ("57", "سيدي خليل"): "sydykhlyl",
    ("57", "سيدي عمران"): "sydyamrAn",
    ("58", "المنيعة"): "Almnyaa",
    ("58", "حاسي الفحل"): "hAsyAlfhl",
    ("58", "حاسي القارة"): "hAsyAlqAra",
}
# Données injectées dans les menus liés du formulaire (voir hassad()) :
# les mêmes wilayas/communes que ci-dessus, sérialisées en JSON valide
# par json.dumps (jamais d'échappement manuel de littéraux JS).
HASSAD_GEO = {"wilayas": [[c, ar, fr] for c, (fr, ar) in sorted(WILAYAS_DZ.items())],
              "communes": {c: COMMUNES_DZ[c] for c in sorted(COMMUNES_DZ)}}


def _find_wilaya_by_code(g, code):
    """Réutilise une wilaya existante (codeWilaya) sinon None."""
    try:
        lit = Literal(int(code), datatype=XSD.integer)
    except (TypeError, ValueError):
        return None
    for s in g.subjects(rec("codeWilaya"), lit):
        if (s, RDF.type, rec("Wilaya")) in g:
            return s
    return None


def _next_ref(g, prefix):
    """Génère la référence de suivi suivante (إشارة مرجعية) : REQ-2026-0101, DECL-2026-0201…"""
    mx = 0
    for lit in g.objects(None, rec("referenceSuivi")):
        m = re.fullmatch(prefix + r"-2026-(\d{4})", str(lit))
        if m:
            mx = max(mx, int(m.group(1)))
    return f"{prefix}-2026-{mx + 1:04d}"


# Cultures acceptées par les formulaires — révision 1.3 : EXACTEMENT les 5 du
# menu « نوع المحصول » du formulaire hassad.dz réel (fidélité aux captures).
CULTURES = {"BleDur": "blé dur", "BleTendre": "blé tendre", "Orge": "orge",
            "Triticale": "triticale", "Avoine": "avoine"}
# Tables culture -> moissonneuses ADAPTÉES (révision 1.4 — plusieurs machines
# suggérées). Comme l'ABox canonique (MACHINES_ESPECE de build_and_run.py :
# 2 moissonneuses par espèce), une soumission web qui instancie une NOUVELLE
# culture (individu cult_WEB...) enregistre la compatibilité de TOUTE la
# flotte de l'espèce pour cet individu : le raisonneur suggère ENSUITE
# PLUSIEURS machines (chaîne concerneParcelle ∘ cultiveeEn ∘
# compatibleAvec⁻), et c'est à l'ADMINISTRATEUR de choisir laquelle affecter
# (machineAffectee) ou de rejeter. L'ALLOCATION elle-même
# (rec:machineCompatibleSuggeree) n'est jamais assertée : elle reste inférée.
CULTURE_MACHINES = {"BleDur": ["mb_01", "mb_06"], "BleTendre": ["mb_02", "mb_07"],
                    "Orge": ["mb_03", "mb_08"], "Triticale": ["mb_04", "mb_09"],
                    "Avoine": ["mb_05", "mb_10"]}
# Stades de maturité : les 4 valeurs du DIAGRAMME CIBLE (menu du formulaire) :
# laiteux, pateux, complet, pretRecolte — contrôlées par SHACL (sh:in).
STADES = {"laiteux": "نضج لبني (laiteux)", "pateux": "نضج عجيني (pateux)",
          "complet": "نضج كامل (complet)", "pretRecolte": "جاهز للحصاد (prêt à récolter)"}
# Couverture nationale des organismes (assertée dans recolte.ttl — règle du
# 05/12 : une DSA par wilaya + EXACTEMENT UN opérateur, la CCLS locale OU
# AGRODRIVE sur ses 22 wilayas : Bordj, Batna + l'extension de 20 wilayas
# de l'Est et du reste du pays) : les règles
# R1/R2 infèrent traiteePar pour TOUTE soumission, quelle que soit la wilaya.


# =============================================================================
# 1. ENDPOINT SPARQL (inchangé + CORS/OPTIONS)
# =============================================================================
@app.route("/sparql", methods=["GET", "POST", "OPTIONS"])
def sparql():
    if request.method == "OPTIONS":
        return ""
    query = request.values.get("query", "")
    if not query.strip():
        return jsonify({"error": "Paramètre 'query' manquant."}), 400
    try:
        with LOCK:
            qres = LIVE.query(query)
        if qres.type == "ASK":
            return jsonify({"boolean": bool(qres.askAnswer)})
        if qres.type == "SELECT":
            vars_ = [str(v) for v in qres.vars]
            rows = []
            for row in qres:
                obj = {}
                for name, cell in zip(vars_, row):
                    if cell is not None:
                        obj[name] = {
                            "value": str(cell),
                            "type": "uri" if isinstance(cell, URIRef) else "literal",
                        }
                rows.append(obj)
            return jsonify({"vars": vars_, "rows": rows})
        return jsonify({"error": f"Type de requête '{qres.type}' non supporté "
                                 f"(SELECT/ASK uniquement)."}), 400
    except Exception as e:
        return jsonify({"error": str(e)}), 400


# =============================================================================
# 1.bis CORRESPONDANCES EXTERNES — AGROVOC / Wikidata / DBpedia
# =============================================================================
MATCH_PRED = {
    str(SKOS.exactMatch): ("skos:exactMatch", "ok"),
    str(SKOS.closeMatch): ("skos:closeMatch", "mid"),
    str(SKOS.related): ("skos:related", "rel"),
    str(OWL.sameAs): ("owl:sameAs", "same"),
    str(RDFS.seeAlso): ("rdfs:seeAlso", "see"),
}
SOURCE_OF = [
    ("http://aims.fao.org/aos/agrovoc/", "AGROVOC"),
    ("http://www.wikidata.org/entity/", "Wikidata"),
    ("http://dbpedia.org/resource/", "DBpedia"),
]


def _correspondances():
    """Inventaire des correspondances externes du graphe ASSERTÉ (canonique),
    avec la source identifiée par le préfixe de l'URI. 40 liaisons vérifiées
    (voir CORRESPONDANCES-EXTERNES.md) — s'y ajoutent les 58 wilayas +
    1219 communes de _alignements_wikidata() (recolte-alignements.ttl)."""
    rows = []
    for s, p, o in ASSERTED:
        m = MATCH_PRED.get(str(p))
        if not m or not isinstance(o, URIRef):
            continue
        src = next((n for pre, n in SOURCE_OF if str(o).startswith(pre)), "?")
        rows.append({
            "concept": str(s).split("#")[-1],
            "type": m[0],
            "source": src,
            "ressource": str(o),
        })
    return sorted(rows, key=lambda r: (r["source"], r["type"], r["concept"]))


def _alignements_wikidata():
    """Liaisons owl:sameAs du fichier recolte-alignements.ttl (VERSION
    VÉRIFIÉE, chargées dans LIVE après la fermeture OWL) : 58 wilayas
    (P31=Q240601 + P300 DZ-xx) et 1219 communes (P31=Q2989398 « commune of
    Algeria » + bonne wilaya, contrôle automatique par ligne). Retourne
    (wilayas, communes) : listes de dicts {local, label, qid} triées."""
    if not os.path.exists(ALIGN_TTL):
        return [], []
    g = Graph()
    g.parse(ALIGN_TTL, format="turtle")
    wilayas, communes = [], []
    for s, _, o in g.triples((None, OWL.sameAs, None)):
        local = _local(s)
        qid = _local(o)
        if (s, RDF.type, rec("Wilaya")) in ASSERTED:
            lbl = ASSERTED.value(s, RDFS.label) or ""
            code = ASSERTED.value(s, rec("codeWilaya")) or ""
            wilayas.append({"local": local, "label": str(lbl),
                            "code": int(code) if str(code).isdigit() else "",
                            "qid": qid})
        elif (s, RDF.type, rec("Commune")) in ASSERTED:
            lbl = ASSERTED.value(s, RDFS.label) or ASSERTED.value(s, rec("nomZone")) or ""
            w = ASSERTED.value(s, rec("dansWilaya"))
            communes.append({"local": local, "label": str(lbl),
                             "wilaya": _local(w) if w else "", "qid": qid})
    wilayas.sort(key=lambda r: r["code"] if isinstance(r["code"], int) else 99)
    communes.sort(key=lambda r: (r["wilaya"], r["label"]))
    return wilayas, communes


@app.route("/correspondances")
def correspondances():
    """Section dédiée : toutes les liaisons externes établies (JSON avec
    ?format=json, HTML sinon). Chaque ressource externe est ouvrable dans un
    nouvel onglet ; le type de correspondance est explicite."""
    rows = _correspondances()
    wilayas, communes = _alignements_wikidata()
    if request.args.get("format") == "json":
        return jsonify({"total": len(rows) + len(wilayas) + len(communes),
                        "concepts": rows,
                        "wilayas_wikidata": wilayas,
                        "communes_wikidata": communes})
    blocs = []
    for r in rows:
        blocs.append(
            f'<tr><td><a href="/doc/{r["concept"]}"><code>rec:{r["concept"]}</code></a></td>'
            f'<td><span class="badge {r["type"].split(":")[-1] if r["type"].startswith("skos:") else {"owl:sameAs": "same", "rdfs:seeAlso": "see"}[r["type"]]}">{r["type"]}</span></td>'
            f'<td><a href="{r["ressource"]}" target="_blank" rel="noopener"><code>{r["ressource"]}</code> ↗</a></td>'
            f'<td>{r["source"]}</td></tr>')
    lignes_w = "".join(
        f'<tr><td><a href="/doc/{w["local"]}"><code>rec:{w["local"]}</code></a></td>'
        f'<td>{w["code"]:02d}</td><td>{w["label"]}</td>'
        f'<td><span class="badge same">owl:sameAs</span></td>'
        f'<td><a href="https://www.wikidata.org/wiki/{w["qid"]}" target="_blank" rel="noopener"><code>wd:{w["qid"]}</code> ↗</a></td></tr>'
        for w in wilayas)
    lignes_c = "".join(
        f'<tr><td><a href="/doc/{c["local"]}"><code>rec:{c["local"]}</code></a></td>'
        f'<td>{c["wilaya"]}</td><td>{c["label"]}</td>'
        f'<td><span class="badge same">owl:sameAs</span></td>'
        f'<td><a href="https://www.wikidata.org/wiki/{c["qid"]}" target="_blank" rel="noopener"><code>wd:{c["qid"]}</code> ↗</a></td></tr>'
        for c in communes)
    total = len(rows) + len(wilayas) + len(communes)
    return _page("Correspondances externes — Ontologie Récolte", f"""
      <div class="card">
        <h2>Correspondances externes ({total} liaisons vérifiées)</h2>
        <p class="hint">Trois volets : <b>{len(rows)}</b> liaisons conceptuelles
        (AGROVOC, Wikidata, DBpedia — vérifiées le 30/11/2026, méthode et
        candidats rejetés : <a href="https://github.com/amayas67/ontologie-recolte">CORRESPONDANCES-EXTERNES.md</a>),
        <b>{len(wilayas)}</b> wilayas et <b>{len(communes)}</b> communes alignées
        sur Wikidata par <code>owl:sameAs</code> (vérifiées le 04/12/2026 :
        P31=Q240601 + code P300 pour les wilayas, P31=Q2989398 « commune of
        Algeria » + bonne wilaya pour les communes — fichier
        <code>recolte-alignements.ttl</code>).
        Format machine : <a href="?format=json">?format=json</a>.</p>
        <div class="table-wrap"><table>
          <tr><th>Concept local</th><th>Type de correspondance</th>
              <th>Ressource externe (nouvel onglet)</th><th>Source</th></tr>
          {''.join(blocs)}
        </table></div>
      </div>
      <div class="card">
        <h3>Wilayas → Wikidata ({len(wilayas)}/58)</h3>
        <p class="hint">Chaque QID vérifié : P31=Q240601 « wilaya of Algeria »
        et P300 = DZ-01…DZ-58 (code officiel unique).</p>
        <div class="table-wrap"><table>
          <tr><th>Individu local</th><th>Code</th><th>Libellé</th>
              <th>Type</th><th>Entité Wikidata</th></tr>
          {lignes_w}
        </table></div>
      </div>
      <div class="card">
        <h3>Communes → Wikidata ({len(communes)}/1541)</h3>
        <p class="hint">Chaque QID vérifié : P31=Q2989398 « commune of
        Algeria » et rattachement à la bonne wilaya (requête SPARQL du
        04/12/2026 + contrôle automatique type/wilaya par ligne). Les
        communes sans entité Wikidata typée correspondante restent sans
        sameAs — aucune correspondance inventée.</p>
        <div class="table-wrap"><table>
          <tr><th>Individu local</th><th>Wilaya</th><th>Libellé</th>
              <th>Type</th><th>Entité Wikidata</th></tr>
          {lignes_c}
        </table></div>
      </div>
    """, active="/correspondances")


# =============================================================================
# ============================================================================
# 2.bis EXPLORATEUR TBOX / ABOX — navigation conviviale (généré depuis
# scripts/explorer_part.py ; régénérer via scripts/inject_explorer.py)
# ============================================================================
# --- catégories ABox : une entrée par « famille » d'individus ---------------
# (classe, titre, icône, colonnes [(label, source)]) — source : nom de prédicat
# rec: ou clé virtuelle _type/_wilaya/_commune/_parcelle/_culture/_machine/
# _org/_carte/_op/_superficie/_soumission calculée côté serveur.
CATEGORIES = [
    ("agriculteurs", "Agriculteur", "Agriculteurs",
     "Agriculteurs (personnes) — possedeCarte, aCarteFellah, opérations faites"),
    ("cartes", "Carte", "Cartes fellah",
     "Cartes RECENSÉES (classe Carte) — vérifiées à chaque demande"),
    ("wilayas", "Wilaya", "Wilayas",
     "58 wilayas — code, communes rattachées, CCLS · DSA · AGRODRIVE qui la couvrent"),
    ("communes", "Commune", "Communes",
     "1541 communes OFFICIELLES (hassad.dz) — chaîne situeeDans → dansWilaya"),
    ("parcelles", "Parcelle", "Parcelles",
     "Parcelles cultivées — commune, culture, coordonnées GPS"),
    ("cultures", "Culture", "Cultures",
     "Cultures (5 du formulaire) — machines compatibles, parcelles"),
    ("machines", "Machine", "Machines",
     "Parc machines — type réel (MoissonneuseBatteuse, Tracteur…), compatibilités"),
    ("organismes", "Organisme", "Organismes",
     "CCLS (36) · DSA (58) · AGRODRIVE (22 wilayas) — un seul opérateur par wilaya"),
    ("operations", "OperationRecolte", "Opérations",
     "Demandes de moisson et déclarations de production — canal, statut, organisme"),
]

# regroupements de machines par classe réelle (les instances sont typées
# MoissonneuseBatteuse/Tracteur/…, pas Machine directement)
MACHINE_TYPES = ["MoissonneuseBatteuse", "Faucheuse", "RamasseusePresse",
                 "Tracteur", "Remorque"]
ORG_TYPES = ["CCLS", "DSA", "AGRODRIVE"]


def _local(uri):
    """rec:WILAYA -> WILAYA, URI externe -> fragment/dernier segment."""
    s = str(uri)
    if s.startswith(NS):
        return s[len(NS):]
    return s.rstrip("/").split("/")[-1].split("#")[-1]


def _lbl(g, node):
    """Label lisible d'un nœud (rdfs:label, sinon nom local)."""
    if isinstance(node, URIRef):
        l = g.value(node, RDFS.label)
        return str(l) if l is not None else _local(node)
    return str(node)


def _fmt_val(g, node):
    """Valeur sérialisable en JSON : URI -> {'uri','label'} ; littéral -> str."""
    if isinstance(node, URIRef):
        return {"uri": str(node), "label": _lbl(g, node)}
    return str(node)


def _tbox_summary():
    """Vue TBox complète : classes (hiérarchie + axiomes) et propriétés."""
    g = ASSERTED
    named = {s for s in g.subjects(RDF.type, OWL.Class)
             if isinstance(s, URIRef) and str(s).startswith(NS)}

    def restriction_text(r):
        """Formate une restriction OWL en texte lisible."""
        prop = g.value(r, OWL.onProperty)
        ptxt = "rec:" + _local(prop) if prop is not None else "?"
        for key, tpl in ((OWL.someValuesFrom, "∃ %s.%s"),
                         (OWL.allValuesFrom, "∀ %s.%s"),
                         (OWL.hasValue, "%s = %s")):
            v = g.value(r, key)
            if v is not None:
                return tpl % (ptxt, class_expr(v))
        for key, tpl in ((OWL.minCardinality, "≥ %d %s"),
                         (OWL.maxCardinality, "≤ %d %s"),
                         (OWL.cardinality, "= %d %s")):
            v = g.value(r, key)
            if v is not None:
                return tpl % (int(v), ptxt)
        return "restriction sur " + ptxt

    def class_expr(node):
        """Expression de classe (union/intersection) ou nom rec:."""
        if isinstance(node, URIRef):
            return ("rec:" + _local(node)) if str(node).startswith(NS) \
                else _local(node)
        if not isinstance(node, BNode):
            return str(node)                     # littéral (hasValue)
        u = g.value(node, OWL.unionOf)
        if u is not None:
            parts = [class_expr(x) for x in g.items(u)]
            return "(" + " ⊔ ".join(parts) + ")"
        i = g.value(node, OWL.intersectionOf)
        if i is not None:
            parts = [class_expr(x) for x in g.items(i)]
            return "(" + " ⊓ ".join(parts) + ")"
        if (node, RDF.type, OWL.Restriction) in g:
            return restriction_text(node)
        # restriction réifiée par owlrl en bn*** (fermeture du graphe ASSERTÉ
        # au chargement) : on n'affiche pas l'identifiant opaque
        return ""

    classes = []
    for c in sorted(named, key=_local):
        supers, axioms = [], []
        for sup in g.objects(c, RDFS.subClassOf):
            if isinstance(sup, URIRef) and not str(sup).startswith(NS):
                continue                      # owl:Thing implicite ignoré
            if isinstance(sup, URIRef):
                supers.append("rec:" + _local(sup))
            else:
                t = class_expr(sup)
                if t:
                    axioms.append(t)
        # restrictions qualitatives (quelques axiomes importants)
        comment = g.value(c, RDFS.comment)
        classes.append({
            "nom": _local(c),
            "label": str(g.value(c, RDFS.label) or _local(c)),
            "super": supers,
            "axiomes": axioms,
            "comment": str(comment) if comment is not None else "",
            "instances": sum(1 for _ in g.subjects(RDF.type, c)),
        })
    props = []
    for kind, ptype in (("objet", OWL.ObjectProperty),
                        ("données", OWL.DatatypeProperty)):
        for p in sorted((s for s in g.subjects(RDF.type, ptype)
                         if isinstance(s, URIRef) and str(s).startswith(NS)),
                        key=_local):
            dom = [class_expr(d) for d in g.objects(p, RDFS.domain)]
            rng = [class_expr(r) for r in g.objects(p, RDFS.range)]
            inv = [ "rec:" + _local(i) for i in g.objects(p, OWL.inverseOf)]
            func = (p, RDF.type, OWL.FunctionalProperty) in g
            comment = g.value(p, RDFS.comment)
            props.append({
                "nom": _local(p), "kind": kind,
                "label": str(g.value(p, RDFS.label) or _local(p)),
                "domaine": dom, "portee": rng,
                "inverse": inv, "fonctionnelle": func,
                "comment": str(comment) if comment is not None else "",
            })
    return {"classes": classes, "proprietes": props}


def _direct_classes(g, x):
    """Types directs rec: d'un individu (sans raisonnement)."""
    return {str(t)[len(NS):] for t in g.objects(x, RDF.type)
            if isinstance(t, URIRef) and str(t).startswith(NS)}


def _abox_items(categorie, q="", page=1, per=25):
    """Liste paginée d'une catégorie + compte total."""
    g = LIVE
    ql = (q or "").strip().lower()

    def match(*texts):
        if not ql:
            return True
        return any(ql in t.lower() for t in texts if t)

    items, total = [], 0
    if categorie == "agriculteurs":
        for x in sorted(g.subjects(RDF.type, rec("Agriculteur")), key=_local):
            carte = next(g.objects(x, rec("possedeCarte")), None)
            acarte = next(g.objects(x, rec("aCarteFellah")), None)
            nom = g.value(x, rec("nom")) or ""
            prenom = g.value(x, rec("prenom")) or ""
            if not match(_local(x), str(nom), str(prenom)):
                continue
            total += 1
            items.append({"uri": str(x), "nom": str(nom), "prenom": str(prenom),
                          "telephone": str(g.value(x, rec("telephone")) or ""),
                          "carte": _local(carte) if carte is not None else "",
                          "aCarteFellah": str(acarte) if acarte is not None else "",
                          "label": f"{prenom} {nom}".strip() or _local(x)})
    elif categorie == "cartes":
        for x in sorted(g.subjects(RDF.type, rec("Carte")), key=_local):
            num = str(g.value(x, rec("numeroCarte")) or "")
            porteur = next(g.objects(x, rec("estPorteePar")), None)
            porteur_l = _lbl(g, porteur) if porteur is not None else ""
            if not match(_local(x), num, porteur_l):
                continue
            total += 1
            items.append({"uri": str(x), "numero": num,
                          "dateDelivrance": str(g.value(x, rec("dateDelivrance")) or ""),
                          "porteur": porteur_l, "porteurUri": str(porteur) if porteur else "",
                          "label": num or _local(x)})
    elif categorie == "wilayas":
        for x in sorted(g.subjects(RDF.type, rec("Wilaya")),
                        key=lambda w: str(g.value(w, rec("codeWilaya")) or "99")):
            code = str(g.value(x, rec("codeWilaya")) or "")
            nom = str(g.value(x, RDFS.label) or _local(x))
            n_com = sum(1 for c in g.subjects(rec("dansWilaya"), x))
            orgs = sorted(_local(o) for o in set(g.subjects(rec("couvreWilaya"), x)))
            if not match(_local(x), nom, code):
                continue
            total += 1
            items.append({"uri": str(x), "nom": nom, "code": code,
                          "communes": n_com, "organismes": orgs, "label": nom})
    elif categorie == "communes":
        for x in sorted(g.subjects(RDF.type, rec("Commune")), key=_local):
            # label bilingue « latin (arabe) » pour les 25 communes de l'Est,
            # nom arabe officiel sinon ; nomZone reste le 2e champ de recherche.
            nom = _lbl(g, x) or str(g.value(x, rec("nomZone")) or _local(x))
            w = next(g.objects(x, rec("dansWilaya")), None)
            wnom = _lbl(g, w) if w is not None else ""
            n_par = sum(1 for _ in g.subjects(rec("situeeDans"), x))
            if not match(_local(x), nom, wnom,
                         str(g.value(x, rec("nomZone")) or "")):
                continue
            total += 1
            items.append({"uri": str(x), "nom": nom, "wilaya": wnom,
                          "parcelles": n_par, "label": nom})
    elif categorie == "parcelles":
        for x in sorted(g.subjects(RDF.type, rec("Parcelle")), key=_local):
            lab = str(g.value(x, RDFS.label) or _local(x))
            c = next(g.objects(x, rec("situeeDans")), None)
            cul = next(g.objects(x, rec("cultiveeEn")), None)
            lat = g.value(x, rec("latitude"))
            lon = g.value(x, rec("longitude"))
            if not match(_local(x), lab, _lbl(g, c) if c else ""):
                continue
            total += 1
            items.append({"uri": str(x), "nom": lab,
                          "commune": _lbl(g, c) if c is not None else "",
                          "culture": _lbl(g, cul) if cul is not None else "",
                          "gps": (f"{lat}, {lon}" if lat is not None and lon is not None
                                  else "—"),
                          "label": lab})
    elif categorie == "cultures":
        for x in sorted(g.subjects(RDF.type, rec("Culture")), key=_local):
            nom = str(g.value(x, RDFS.label) or _local(x))
            n_par = sum(1 for _ in g.subjects(rec("cultiveeEn"), x))
            machs = sorted(_lbl(g, m) for m in g.subjects(rec("compatibleAvec"), x))
            if not match(_local(x), nom):
                continue
            total += 1
            items.append({"uri": str(x), "nom": nom, "parcelles": n_par,
                          "machines": machs, "label": nom})
    elif categorie == "machines":
        for x in sorted(g.subjects(RDF.type, rec("Machine")), key=_local):
            nom = str(g.value(x, rec("nomMachine")) or _local(x))
            types = sorted(_direct_classes(g, x))
            if not match(_local(x), nom, " ".join(types)):
                continue
            total += 1
            items.append({"uri": str(x), "nom": nom, "type": types, "label": nom})
    elif categorie == "organismes":
        for x in sorted(g.subjects(RDF.type, rec("Organisme")), key=_local):
            nom = str(g.value(x, rec("nomOrganisme")) or _local(x))
            types = sorted(t for t in _direct_classes(g, x) if t != "Organisme")
            wil = sorted(_lbl(g, w) for w in g.objects(x, rec("couvreWilaya")))
            if not match(_local(x), nom, " ".join(types), " ".join(wil)):
                continue
            total += 1
            items.append({"uri": str(x), "nom": nom, "type": types,
                          "wilayas": wil, "label": nom})
    elif categorie == "operations":
        for x in sorted(g.subjects(RDF.type, rec("OperationRecolte")),
                        key=lambda o: str(g.value(o, rec("dateOperation")) or "")):
            types = _direct_classes(g, x)
            canal = ("Demande" if "DemandeMoisson" in types
                     else "Déclaration" if "DeclarationProduction" in types
                     else "Opération")
            agri = next(g.objects(x, rec("faitePar")), None)
            org = next(LIVE.objects(x, rec("traiteePar")), None)
            # TOUTES les machines compatibles suggérées (souvent plusieurs) ;
            # l'affectation définitive (machineAffectee) est une décision admin.
            machs = sorted(LIVE.objects(x, rec("machineCompatibleSuggeree")),
                           key=lambda m: str(LIVE.value(m, rec("nomMachine")) or ""))
            mach = machs[0] if machs else None
            affectee = next(LIVE.objects(x, rec("machineAffectee")), None)
            mach_lbl = (_lbl(g, affectee) if affectee is not None
                        else "; ".join(_lbl(g, m) for m in machs) if machs else "")
            ref = str(g.value(x, rec("referenceSuivi")) or "")
            statut = str(g.value(x, rec("statutTraitement")) or "")
            if not match(_local(x), canal, _lbl(g, agri) if agri else "",
                         _lbl(g, org) if org else "", ref):
                continue
            total += 1
            items.append({"uri": str(x), "canal": canal,
                          "agri": _lbl(g, agri) if agri is not None else "",
                          "agriUri": str(agri) if agri else "",
                          "organisme": _lbl(g, org) if org is not None else "",
                          "organismeUri": str(org) if org else "",
                          "machine": mach_lbl,
                          "machineUri": str(affectee or mach) if (affectee or mach) else "",
                          "nbMachinesSuggerees": len(machs),
                          "machineAffectee": _lbl(g, affectee) if affectee is not None else "",
                          "reference": ref, "statut": statut,
                          "date": str(g.value(x, rec("dateOperation")) or ""),
                          "label": f"{canal} — {ref or _local(x)}"})
    else:
        return {"error": f"Catégorie inconnue : {categorie}"}, 404
    start = (page - 1) * per
    return {"total": total,
            "items": items[start:start + per],
            "page": page, "per": per,
            "pages": max(1, -(-total // per))}


def _individu(uri):
    """Fiche complète d'un individu : types, triplets ASSERTÉS vs INFÉRÉS.
    « Asserté » = recolte.ttl OU soumission hassad (recolte_web.ttl) ; les
    triplets des soumissions sont donc bien côté asserté, pas inféré."""
    x = URIRef(uri)
    if (x, None, None) not in LIVE and (None, None, x) not in LIVE:
        return {"error": f"Individu inconnu : {uri}"}, 404
    asserted = ASSERTED + WEB_STORE                  # union des triplets saisis
    types_assert = sorted(_direct_classes(asserted, x))
    types_inf = sorted(_direct_classes(LIVE, x) - set(_direct_classes(asserted, x)))
    triples_assert = []
    for p, o in sorted(asserted.predicate_objects(x), key=lambda t: _local(t[0])):
        triples_assert.append({"p": _local(p), "v": _fmt_val(asserted, o),
                               "pUri": str(p)})
    triples_inf = []
    for p, o in sorted(LIVE.predicate_objects(x), key=lambda t: _local(t[0])):
        if (x, p, o) in asserted:
            continue
        # bruit de la fermeture owlrl : types anonymes bn*** (restrictions
        # réifiées) et owl:Thing — déjà couverts par typesInferees ci-dessus
        if p == RDF.type and not (isinstance(o, URIRef)
                                  and str(o).startswith(NS)):
            continue
        triples_inf.append({"p": _local(p), "v": _fmt_val(LIVE, o),
                            "pUri": str(p)})
    # objets entrants (qui pointe vers x ?) — inférés inclus
    incoming = []
    for s, p in sorted(LIVE.subject_predicates(x), key=lambda t: (_local(t[0]), _local(t[1]))):
        if (s, p, x) in asserted:
            continue
        incoming.append({"from": _local(s), "fromUri": str(s),
                         "p": _local(p), "pUri": str(p),
                         "fromLabel": _lbl(LIVE, s)})
    label = _lbl(LIVE, x)
    return {"uri": uri, "label": label, "nomLocal": _local(x),
            "typesAssertes": types_assert, "typesInferees": types_inf,
            "typesTous": sorted(_direct_classes(LIVE, x)),
            "assertes": triples_assert, "inferees": triples_inf,
            "entrantesInferees": incoming}


# --- page HTML de l'explorateur ----------------------------------------------
EXPLORER_BODY = """
  <div class="card">
    <div class="xtabs">
      <button id="tab-tbox" class="xtab active" onclick="showTab('tbox')">📘 TBox — le vocabulaire</button>
      <button id="tab-abox" class="xtab" onclick="showTab('abox')">🗂️ ABox — les individus</button>
    </div>

    <!-- ======================= TBOX ======================= -->
    <div id="pane-tbox" class="xpane">
      <p class="hint">La <strong>TBox</strong> (terminologie) : les <strong>25 classes</strong>
      avec leur hiérarchie et leurs axiomes OWL, et les <strong>33 propriétés</strong>
      (14 objet + 19 données) avec domaine, portée et inverse. Recherche instantanée
      dans le nom, le label ou le commentaire.</p>
      <div class="field"><input id="qtbox" type="text" placeholder="🔍 rechercher une classe ou une propriété (ex. carte, wilaya, traiteePar…)"
        oninput="renderTbox()"></div>
      <h2 id="tbox-count" class="xttl"></h2>
      <div id="tbox-classes"></div>
      <div id="tbox-props"></div>
    </div>

    <!-- ======================= ABOX ======================= -->
    <div id="pane-abox" class="xpane" style="display:none">
      <p class="hint">L'<strong>ABox</strong> (assertions) : les individus DU GRAPHE VIVANT
      (recolte_infere.ttl + soumissions hassad), groupés par catégorie — plus de mélange
      entre personnes et zones administratives. Cliquez sur une ligne pour la fiche
      détaillée (triplets assertés <span class="ok">asserté</span> vs inférés
      <span class="inf-badge">inféré</span>).</p>
      <div id="cat-chips" class="chips"></div>
      <div class="xbar">
        <input id="qabox" type="text" class="grow"
          placeholder="🔍 filtrer dans cette catégorie (nom, code, référence…)"
          oninput="aboxDebounce()">
        <span id="abox-status" class="status"></span>
      </div>
      <div id="abox-list" class="table-wrap"></div>
      <div id="abox-pager" class="pager"></div>
    </div>
  </div>

  <!-- ======================= FICHE INDIVIDU (modale) ======================= -->
  <div id="modal" class="modal" onclick="if(event.target===this)closeModal()">
    <div class="mcard">
      <button class="mclose" onclick="closeModal()">✕</button>
      <div id="modal-body"></div>
    </div>
  </div>
"""

EXPLORER_STYLE = """
  /* ---------- explorateur : onglets ---------- */
  .xtabs { display:inline-flex; gap:.25rem; margin-bottom:1rem; background:#fff;
           border:1px solid var(--border); border-radius:999px; padding:.28rem;
           box-shadow:var(--shadow); }
  .xtab { background:transparent; color:var(--fg); border:0; box-shadow:none;
          border-radius:999px; padding:.45rem 1.1rem; font-size:.92rem; font-weight:600; }
  .xtab:hover { background:var(--accent-soft); color:var(--accent); transform:none; box-shadow:none; }
  .xtab.active { background:var(--accent2); color:#fff; }
  .xttl { font-size:.98rem; margin:1rem 0 .45rem; color:var(--accent); font-weight:700; }
  .xpane { margin-top:.4rem; }
  /* ---------- cartes TBox ---------- */
  .tbox-item { border:1px solid var(--border); border-radius:8px; padding:.6rem .85rem;
               margin-bottom:.5rem; background:#fff; transition:all .13s ease; }
  .tbox-item:hover { border-color:var(--accent2); box-shadow:var(--shadow); }
  .tbox-item details { border:0; padding:0; margin:0; }
  .tbox-item details[open] { padding-top:.45rem; border-top:1px dashed var(--border); margin-top:.45rem; }
  .tbox-item summary { cursor:pointer; font-weight:600; list-style:none;
                       display:flex; align-items:center; gap:.45rem; flex-wrap:wrap; }
  .tbox-item summary::-webkit-details-marker { display:none; }
  .tbox-item summary::before { content:"▸"; color:var(--accent2); font-size:.8rem;
                               transition:transform .15s ease; }
  .tbox-item details[open] summary::before { transform:rotate(90deg); }
  .tbox-item .mono { font-family:var(--mono); font-size:.85rem; }
  .tbox-item .sub { color:var(--muted); font-size:.84rem; margin:.3rem 0 0; }
  .kind { font-size:.72rem; font-weight:700; padding:.1rem .5rem; border-radius:999px;
          color:#fff; vertical-align:middle; letter-spacing:.3px; }
  .kind.objet { background:#3a5a8c; }
  .kind.donnees { background:#2f855a; }
  .inst-n { font-size:.74rem; font-weight:600; color:var(--accent);
            background:var(--accent-soft); border:1px solid #cfe4d8; border-radius:999px;
            padding:.06rem .55rem; margin-left:auto; font-variant-numeric:tabular-nums; }
  /* ---------- chips catégories ABox ---------- */
  .chips { display:flex; flex-wrap:wrap; gap:.45rem; margin:.7rem 0; }
  .chip { border:1px solid var(--border-strong); background:#fff; color:var(--fg);
          border-radius:999px; padding:.34rem .95rem; font-size:.86rem; font-weight:500;
          cursor:pointer; transition:all .14s ease; }
  .chip:hover { border-color:var(--accent2); background:var(--accent-soft); }
  .chip.active { background:var(--accent2); color:#fff; border-color:var(--accent2);
                 box-shadow:0 2px 6px rgba(47,133,90,.35); }
  .chip .n { opacity:.7; font-size:.76rem; margin-left:.3rem; font-variant-numeric:tabular-nums; }
  .xbar { display:flex; gap:.55rem; align-items:center; flex-wrap:wrap; margin:.45rem 0 .7rem; }
  .xbar input.grow { flex:1 1 220px; padding:.5rem .7rem; border:1px solid var(--border-strong);
          border-radius:8px; font-size:.94rem; background:#fff; transition:border .15s, box-shadow .15s; }
  .xbar input.grow:focus { outline:none; border-color:var(--accent2);
                           box-shadow:0 0 0 3px rgba(47,133,90,.15); }
  /* ---------- lignes ABox cliquables ---------- */
  tr.rowlink { cursor:pointer; }
  tr.rowlink:hover td { background:var(--accent-soft) !important; }
  .inf-badge { display:inline-block; font-size:.72rem; font-weight:700; color:#8a5a00;
               background:#fdf3e0; border:1px solid #ecd9ae; border-radius:999px;
               padding:.05rem .5rem; }
  .ok-badge { display:inline-block; font-size:.72rem; font-weight:700; color:#1d5c3f;
              background:var(--accent-soft); border:1px solid #bcd9cb; border-radius:999px;
              padding:.05rem .5rem; }
  /* ---------- pagination ---------- */
  .pager { display:flex; gap:.35rem; align-items:center; flex-wrap:wrap; margin:.8rem 0 .2rem; }
  .pager button { padding:.3rem .72rem; font-size:.84rem; border-radius:8px;
                  background:#fff; color:var(--accent); border:1px solid var(--border-strong);
                  box-shadow:none; font-weight:600; }
  .pager button:hover { background:var(--accent-soft); transform:none; box-shadow:none;
                        border-color:var(--accent2); }
  .pager button.cur { background:var(--accent); color:#fff; border-color:var(--accent); }
  .pager button:disabled { opacity:.35; cursor:default; background:#fff; color:var(--muted); }
  /* ---------- modale fiche individu ---------- */
  .modal { display:none; position:fixed; inset:0; background:rgba(15,23,32,.55);
           z-index:50; padding:1rem; overflow-y:auto;
           backdrop-filter:blur(3px); }
  .modal.open { display:block; }
  @keyframes modalIn { from { opacity:0; transform:translateY(14px) scale(.985); }
                       to { opacity:1; transform:none; } }
  .mcard { background:#fff; border-radius:14px; max-width:780px; margin:3vh auto;
           padding:1.4rem 1.5rem; position:relative; box-shadow:var(--shadow-lg);
           animation:modalIn .18s ease-out; }
  .mclose { position:absolute; top:.6rem; right:.6rem; background:#fff; color:var(--red);
            border:1px solid var(--border-strong); border-radius:8px; padding:.15rem .55rem;
            font-size:.95rem; line-height:1.4; box-shadow:none; }
  .mclose:hover { background:var(--red-soft); border-color:var(--red); transform:none; box-shadow:none; }
  @media (prefers-reduced-motion: reduce) {
    * { animation:none !important; transition:none !important; }
  }
"""

EXPLORER_SCRIPT = """
const NS = "__NS__";
const CATS = __CATS_JSON__;
let tboxData = null;
let curCat = "agriculteurs";
let curPage = 1;
let debounceTimer = null;

function esc(s){ const d=document.createElement("div"); d.textContent=s==null?"":String(s); return d.innerHTML; }
function short(u){ return u && u.startsWith(NS) ? "rec:"+u.slice(NS.length) : u; }
function showTab(t){
  for (const x of ["tbox","abox"]) {
    document.getElementById("tab-"+x).classList.toggle("active", x===t);
    document.getElementById("pane-"+x).style.display = x===t ? "" : "none";
  }
}
function closeModal(){ document.getElementById("modal").classList.remove("open"); }

async function fetchJson(url){
  const r = await fetch(url);
  const j = await r.json();
  if (j.error) throw new Error(j.error);
  return j;
}

/* ---------------- TBox ---------------- */
async function loadTbox(){
  if (tboxData) return;
  tboxData = await fetchJson("/explorer/tbox");
  renderTbox();
}
function renderTbox(){
  if (!tboxData) return;
  const q = document.getElementById("qtbox").value.trim().toLowerCase();
  const ok = t => !q || [t.nom, t.label, t.comment].join(" ").toLowerCase().includes(q);
  const cls = tboxData.classes.filter(ok);
  const prp = tboxData.proprietes.filter(ok);
  document.getElementById("tbox-count").textContent =
    cls.length + " classe(s) · " + prp.length + " propriété(s)";
  let h = "";
  for (const c of cls){
    h += "<div class='tbox-item'><details><summary>"
      + "<span class='mono'>rec:" + esc(c.nom) + "</span>"
      + (c.label && c.label!==c.nom ? " — " + esc(c.label) : "")
      + " <span class='inst-n'>" + c.instances + " inst.</span></summary>"
      + (c.super.length ? "<p class='sub'>⊑ " + c.super.map(esc).join(" · ") + "</p>" : "")
      + (c.axiomes.length ? "<p class='sub'>axiomes : " + c.axiomes.map(esc).join(" ; ") + "</p>" : "")
      + (c.comment ? "<p class='sub'>" + esc(c.comment) + "</p>" : "")
      + "</details></div>";
  }
  document.getElementById("tbox-classes").innerHTML = h || "<p class='hint'>aucune classe</p>";
  let hp = "";
  for (const p of prp){
    hp += "<div class='tbox-item'><details><summary>"
      + "<span class='kind " + (p.kind==="objet"?"objet":"donnees") + "'>" + p.kind + "</span> "
      + "<span class='mono'>rec:" + esc(p.nom) + "</span>"
      + (p.fonctionnelle ? " <em class='inf'>fonctionnelle</em>" : "")
      + (p.inverse.length ? " <span class='sub'>↔ " + p.inverse.map(esc).join(", ") + "</span>" : "")
      + "</summary>"
      + "<p class='sub'>domaine : " + (p.domaine.map(esc).join(", ")||"—")
      + " · portée : " + (p.portee.map(esc).join(", ")||"—") + "</p>"
      + (p.comment ? "<p class='sub'>" + esc(p.comment) + "</p>" : "")
      + "</details></div>";
  }
  document.getElementById("tbox-props").innerHTML = hp || "<p class='hint'>aucune propriété</p>";
}

/* ---------------- ABox ---------------- */
const COLS = {
  agriculteurs: ["Agriculteur","Téléphone","Carte","aCarteFellah"],
  cartes: ["Carte","Numéro","Portée par","Délivrée le"],
  wilayas: ["Wilaya","Code","Communes","Organismes (DSA + CCLS ou AGRODRIVE)"],
  communes: ["Commune","Wilaya","Parcelles"],
  parcelles: ["Parcelle","Commune","Culture","GPS (lat, lon)"],
  cultures: ["Culture","Parcelles","Machines compatibles"],
  machines: ["Machine","Type réel"],
  organismes: ["Organisme","Type","Wilayas couvertes"],
  operations: ["Opération","Canal","Agriculteur","Organisme (INFÉRÉ)","Machine (INFÉRÉ)","Statut"],
};
const CELLS = {
  agriculteurs: it => [esc((it.prenom||"")+" "+(it.nom||"")).trim()||esc(it.label), esc(it.telephone),
    it.carte?("<a href='#' onclick=\\"event.preventDefault();openItem('"+it.uri+"')\\"><code>"+esc(it.carte)+"</code></a>"):"—",
    it.aCarteFellah?("<span class='"+(it.aCarteFellah==="true"?"ok-badge":"inf-badge")+"'>"+(it.aCarteFellah==="true"?"vrai":"faux")+"</span>"):"—"],
  cartes: it => ["<a href='#' onclick=\\"event.preventDefault();openItem('"+it.uri+"')\\"><code>"+esc(it.label)+"</code></a>",
    esc(it.numero), esc(it.porteur), esc(it.dateDelivrance)],
  wilayas: it => [esc(it.nom), "<span class='num'>"+esc(it.code)+"</span>", String(it.communes),
    it.organismes.map(o=>"<code>"+esc(o)+"</code>").join(" ")],
  communes: it => [esc(it.nom), esc(it.wilaya), String(it.parcelles)],
  parcelles: it => [esc(it.label), esc(it.commune), esc(it.culture), esc(it.gps)],
  cultures: it => [esc(it.nom), String(it.parcelles), it.machines.map(esc).join(", ")||"—"],
  machines: it => [esc(it.nom), it.type.map(esc).join(", ")],
  organismes: it => [esc(it.nom), it.type.map(esc).join(", "),
    it.wilayas.length>3 ? it.wilayas.length+" wilayas" : it.wilayas.map(esc).join(", ")],
  operations: it => ["<code>"+esc(it.reference||short(it.uri))+"</code>", esc(it.canal), esc(it.agri),
    it.organisme?esc(it.organisme)+" <span class='inf-badge'>inféré</span>":"—",
    it.machineAffectee
      ? esc(it.machineAffectee)+" <span class='inf-badge'>affectée</span>"
      : it.machine?esc(it.machine)+(it.nbMachinesSuggerees>1
          ? " <span class='inf-badge'>"+it.nbMachinesSuggerees+" suggérées (inféré)</span>"
          : " <span class='inf-badge'>inféré</span>"):"—", esc(it.statut)],
};
function aboxDebounce(){
  clearTimeout(debounceTimer);
  debounceTimer = setTimeout(loadAbox, 250);
}
async function loadAbox(resetPage){
  if (resetPage) curPage = 1;
  document.getElementById("abox-status").textContent = "Chargement…";
  const q = encodeURIComponent(document.getElementById("qabox").value.trim());
  const cat = encodeURIComponent(curCat);
  try {
    const d = await fetchJson("/explorer/abox?categorie="+cat+"&q="+q+"&page="+curPage);
    document.getElementById("abox-status").textContent = d.total + " individu(s)";
    const cols = COLS[curCat];
    let h = "<table><thead><tr>" + cols.map(c=>"<th>"+c+"</th>").join("") + "</tr></thead><tbody>";
    for (const it of d.items){
      h += "<tr class='rowlink' onclick=\\"openItem('"+it.uri+"')\\">"
        + CELLS[curCat](it).map(c=>"<td>"+c+"</td>").join("") + "</tr>";
    }
    h += "</tbody></table>";
    document.getElementById("abox-list").innerHTML =
      d.items.length ? h : "<p class='hint'>Aucun individu ne correspond.</p>";
    // pagination
    let p = "<button "+(curPage<=1?"disabled":"")+" onclick='gotoPage("+(curPage-1)+")'>‹ Prev</button>";
    const pages = d.pages;
    for (let i=1;i<=pages;i++){
      if (pages>9 && i>3 && i<pages-1 && Math.abs(i-curPage)>1){ if(i===4) p+="<span>…</span>"; continue; }
      p += "<button class='"+(i===curPage?"cur":"")+"' onclick='gotoPage("+i+")'>"+i+"</button>";
    }
    p += "<button "+(curPage>=pages?"disabled":"")+" onclick='gotoPage("+(curPage+1)+")'>Next ›</button>";
    document.getElementById("abox-pager").innerHTML = p;
    // compteurs des chips
    if (!loadAbox.counts) { loadAbox.counts = {}; }
  } catch(e){
    document.getElementById("abox-status").textContent = "Erreur : "+e.message;
    document.getElementById("abox-list").innerHTML = "";
  }
}
function gotoPage(i){ curPage=i; loadAbox(); }
async function selectCat(c){
  curCat = c; curPage = 1;
  document.getElementById("qabox").value = "";
  document.querySelectorAll(".chip").forEach(x=>x.classList.toggle("active", x.dataset.cat===c));
  await loadAbox(true);
}
async function initChips(){
  const el = document.getElementById("cat-chips");
  el.innerHTML = "";
  for (const [id, cls, titre, desc] of CATS){
    const b = document.createElement("button");
    b.className = "chip" + (id===curCat?" active":"");
    b.dataset.cat = id;
    b.textContent = titre;
    b.title = desc;
    b.onclick = () => selectCat(id);
    el.appendChild(b);
  }
}

/* ---------------- fiche individu ---------------- */
async function openItem(uri){
  const m = document.getElementById("modal");
  const body = document.getElementById("modal-body");
  body.innerHTML = "<p>Chargement…</p>";
  m.classList.add("open");
  try {
    const d = await fetchJson("/explorer/individu?uri="+encodeURIComponent(uri));
    let h = "<h2 style='margin-top:0'><code>"+esc(short(d.uri))+"</code></h2>";
    if (d.label && d.label!==d.nomLocal) h += "<p><strong>"+esc(d.label)+"</strong></p>";
    h += "<p>";
    for (const t of d.typesTous){
      const inf = d.typesInferees.includes(t);
      h += "<span class='kind donnees'>"+esc(t)+"</span> "
         + (inf?"<span class='inf-badge'>type inféré</span> ":"") + " ";
    }
    h += "</p>";
    const triple = t =>
      "<tr><td><code>"+esc(t.p)+"</code></td><td>"
      + (t.v && t.v.uri ? "<a href='#' onclick=\\"event.preventDefault();openItem('"+t.v.uri+"')\\">"+esc(t.v.label)+"</a> <code class='sub'>"+esc(short(t.v.uri))+"</code>"
         : esc(t.v)) + "</td></tr>";
    h += "<h3 class='xttl'>Triplets ASSERTÉS <span class='ok-badge'>recolte.ttl / soumission</span> ("+d.assertes.length+")</h3>";
    h += "<div class='table-wrap'><table>"+d.assertes.map(triple).join("")+"</table></div>";
    h += "<h3 class='xttl'>Triplets INFÉRÉS par le raisonneur <span class='inf-badge'>OWL 2 RL + R1/R2</span> ("+d.inferees.length+")</h3>";
    h += "<div class='table-wrap'><table>"+(d.inferees.length?d.inferees.map(triple).join(""):"<tr><td><em class='inf'>aucun</em></td></tr>")+"</table></div>";
    if (d.entrantesInferees.length){
      h += "<h3 class='xttl'>Relations entrantes INFÉRÉES ("+d.entrantesInferees.length+")</h3>";
      h += "<div class='table-wrap'><table>"
        + d.entrantesInferees.map(r=>"<tr><td><a href='#' onclick=\\"event.preventDefault();openItem('"+r.fromUri+"')\\">"+esc(r.fromLabel||r.from)+"</a></td><td><code>"+esc(r.p)+"</code> →</td><td>cet individu</td></tr>").join("")
        + "</table></div>";
    }
    body.innerHTML = h;
  } catch(e){ body.innerHTML = "<p class='ko'>Erreur : "+esc(e.message)+"</p>"; }
}

/* ---------------- init ---------------- */
loadTbox();
initChips();
loadAbox();
"""

# --- routes de l'explorateur --------------------------------------------------
@app.route("/explorer")
def explorer_page():
    script = (EXPLORER_SCRIPT
              .replace("__NS__", NS)
              .replace("__CATS_JSON__",
                       json.dumps([[c[0], c[1], c[2], c[3]] for c in CATEGORIES],
                                  ensure_ascii=False)))
    body = EXPLORER_BODY
    html = _page("Explorateur TBox / ABox — Ontologie Récolte", body, active="/explorer")
    html = html.replace("<style>" + _STYLE + "</style>",
                        "<style>" + _STYLE + EXPLORER_STYLE + "</style>")
    html = html.replace("</body>", "<script>" + script + "</script></body>")
    return html


@app.route("/explorer/tbox")
def explorer_tbox():
    return jsonify(_tbox_summary())


@app.route("/explorer/abox")
def explorer_abox():
    cat = request.args.get("categorie", "agriculteurs")
    q = request.args.get("q", "")
    try:
        page = max(1, int(request.args.get("page", "1")))
        per = min(100, max(10, int(request.args.get("per", "25"))))
    except ValueError:
        return jsonify({"error": "Paramètres page/per invalides."}), 400
    data = _abox_items(cat, q, page, per)
    if isinstance(data, tuple):
        return jsonify(data[0]), data[1]
    return jsonify(data)


@app.route("/explorer/individu")
def explorer_individu():
    uri = request.args.get("uri", "")
    if not uri:
        return jsonify({"error": "Paramètre 'uri' manquant."}), 400
    data = _individu(uri)
    if isinstance(data, tuple):
        return jsonify(data[0]), data[1]
    return jsonify(data)

# 2. NÉGOCIATION DE CONTENU Linked Data (le « 303 » qui manque à GitHub Pages)
# =============================================================================
RDF_SERIALS = [  # (media type Accept, format rdflib, Content-Type réponse)
    ("text/turtle", "turtle", "text/turtle; charset=utf-8"),
    ("application/rdf+xml", "xml", "application/rdf+xml; charset=utf-8"),
    ("application/ld+json", "json-ld", "application/ld+json; charset=utf-8"),
    ("application/n-triples", "nt", "application/n-triples; charset=utf-8"),
]


def _negotiate(g, doc_url):
    """Renvoie la représentation RDF selon Accept, sinon 303 vers la page HTML."""
    accept = request.headers.get("Accept", "") or ""
    accept_lower = accept.lower()
    if "text/html" in accept_lower or "application/xhtml" in accept_lower:
        return redirect(doc_url, code=303)
    for media, fmt, ctype in RDF_SERIALS:
        if media in accept_lower:
            try:
                body = g.serialize(format=fmt, encoding="utf-8")
            except Exception:
                continue
            return Response(body, mimetype=ctype)
    # */* ou Accept non reconnu : on sert Turtle (usage développeur / curl).
    body = g.serialize(format="turtle", encoding="utf-8")
    return Response(body, mimetype="text/turtle; charset=utf-8")


@app.route("/ontologie-recolte/recolte")
@app.route("/recolte")
def ontology_lod():
    """URI « racine » de l'ontologie : RDF selon Accept, sinon 303 -> console HTML."""
    return _negotiate(ASSERTED, "/")


RDF_FILES = {
    "recolte.ttl": (ASSERTED, "turtle", "text/turtle; charset=utf-8"),
    "recolte_infere.ttl": (LIVE, "turtle", "text/turtle; charset=utf-8"),
}


@app.route("/ontologie-recolte/<fname>")
@app.route("/<fname>")
def rdf_file(fname):
    # (révision du 07/12) recolte.owl est supprimé (TTL unique) : les liens
    # et favoris existants sont redirigés vers le Turtle — même graphe.
    if fname == "recolte.owl":
        return redirect("/ontologie-recolte/recolte.ttl", code=308)
    if fname not in RDF_FILES:
        return jsonify({"error": "Ressource inconnue."}), 404
    g, fmt, ctype = RDF_FILES[fname]
    with LOCK:
        body = g.serialize(format=fmt, encoding="utf-8")
    return Response(body, mimetype=ctype)


# =============================================================================
# 3. PAGES DE RESSOURCES DÉRÉFRENÇABLES (/doc)
# =============================================================================
def _bind_common(g):
    g.bind("rec", URIRef(NS))     # …/recolte# (le canon du build)
    g.bind("rdf", RDF)
    g.bind("rdfs", RDFS)
    g.bind("owl", OWL)
    g.bind("xsd", XSD)
    g.bind("skos", SKOS)
    return g


def _about_triples(node):
    """Triplet où la ressource intervient (sujet ou objet) — description LOD."""
    sub = Graph()
    for t in LIVE.triples((node, None, None)):
        sub.add(t)
    for t in LIVE.triples((None, None, node)):
        sub.add(t)
    return sub


@app.route("/doc")
def doc_index():
    classes, props, individuals = [], [], []
    for s in set(LIVE.subjects(RDF.type, OWL.Class)):
        if isinstance(s, URIRef) and str(s).startswith(NS):
            classes.append(str(s).split("#")[-1])
    for s in set(LIVE.subjects(RDF.type, OWL.ObjectProperty)) | \
             set(LIVE.subjects(RDF.type, OWL.DatatypeProperty)):
        if isinstance(s, URIRef) and str(s).startswith(NS):
            props.append(str(s).split("#")[-1])
    known = set(classes) | set(props)
    class_uris = {URIRef(NS + c) for c in classes}
    for klass in class_uris:
        for s in LIVE.subjects(RDF.type, klass):
            if isinstance(s, URIRef) and str(s).startswith(NS) and \
               str(s).split("#")[-1] not in known:
                individuals.append(str(s).split("#")[-1])

    def ul(items):
        items = sorted(set(items))
        if not items:
            return "<p><em>—</em></p>"
        return "<ul>" + "".join(f'<li><a href="/doc/{i}"><code>{i}</code></a></li>' for i in items) + "</ul>"

    return _page(f"Vocabulaire — Ontologie Récolte", f"""
      <div class="card"><h2>Classes</h2>{ul(classes)}</div>
      <div class="card"><h2>Propriétés</h2>{ul(props)}</div>
      <div class="card"><h2>Individus</h2>{ul(individuals)}</div>
      <p class="hint">Chaque page de ressource est négociée : <code>?format=ttl</code>,
      <code>?format=rdf</code>, <code>?format=jsonld</code> — ou l'en-tête <code>Accept</code>.</p>
    """, active="/doc")


@app.route("/doc/<nom>")
def doc_resource(nom):
    node = URIRef(NS + nom)
    sub = _about_triples(node)
    if len(sub) == 0:
        return _page("404", f'<div class="card"><h2>404</h2>'
                            f'<p>Ressource inconnue : <code>rec:{nom}</code></p></div>',
                     active="/doc"), 404

    fmt = request.args.get("format", "")
    fmtmap = {"ttl": ("turtle", "text/turtle; charset=utf-8"),
              "rdf": ("xml", "application/rdf+xml; charset=utf-8"),
              "jsonld": ("json-ld", "application/ld+json; charset=utf-8")}
    if fmt in fmtmap:
        f, ctype = fmtmap[fmt]
        body = _bind_common(sub).serialize(format=f, encoding="utf-8")
        return Response(body, mimetype=ctype)

    accept = (request.headers.get("Accept", "") or "").lower()
    for media, f, ctype in RDF_SERIALS:
        if media in accept and "text/html" not in accept:
            try:
                body = _bind_common(sub).serialize(format=f, encoding="utf-8")
                return Response(body, mimetype=ctype)
            except Exception:
                continue

    def esc(x):
        s = str(x)
        return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))

    def cell(o):
        if isinstance(o, URIRef):
            local = str(o).split("#")[-1] if str(o).startswith(NS) else str(o)
            if str(o).startswith(NS):
                return f'<a href="/doc/{local}"><code>rec:{local}</code></a>'
            # URI externe : lien cliquable vers la ressource originale
            # (nouvel onglet) ; les correspondances portent un badge de type.
            if str(o).startswith(("http://", "https://")):
                return f'<a href="{esc(o)}" target="_blank" rel="noopener"><code>{esc(o)}</code>↗</a>'
            return f'<code>{esc(o)}</code>'
        return f'<code>{esc(o)}</code>'

    # badge sur les prédicats de correspondance (skos / sameAs / seeAlso)
    MATCH_BADGES = {
        str(SKOS.exactMatch): '<span class="badge ok">skos:exactMatch</span>',
        str(SKOS.closeMatch): '<span class="badge mid">skos:closeMatch</span>',
        str(SKOS.related): '<span class="badge rel">skos:related</span>',
        str(OWL.sameAs): '<span class="badge same">owl:sameAs</span>',
        str(RDFS.seeAlso): '<span class="badge see">rdfs:seeAlso</span>',
    }

    rows_out, rows_in = [], []
    for s, p, o in sorted(sub, key=str):
        pred = MATCH_BADGES.get(str(p)) or cell(p)
        if (s, p, o) not in ASSERTED:
            pred += ' <em class="inf">inféré</em>'
        if s == node and not isinstance(o, BNode):
            rows_out.append(f"<tr><td>{pred}</td><td>{cell(o)}</td></tr>")
        elif o == node and not isinstance(s, BNode):
            rows_in.append(f"<tr><td>{cell(s)}</td><td>{pred}</td></tr>")

    return _page(f"rec:{nom}", f"""
      <div class="card">
        <h2><code>rec:{esc(nom)}</code></h2>
        <p class="hint">URI : <code>{esc(NS + nom)}</code> —
           données : <a href="?format=ttl">Turtle</a> ·
           <a href="?format=rdf">RDF/XML</a> · <a href="?format=jsonld">JSON-LD</a>
           (graphe <strong>inféré</strong> : les faits déduits par le raisonneur apparaissent ici).</p>
        <h3>Propriétés sortantes</h3>
        <div class="table-wrap"><table><tr><th>Prédicat</th><th>Valeur</th></tr>
          {''.join(rows_out) or '<tr><td colspan="2"><em>—</em></td></tr>'}</table></div>
        <h3>Références entrantes</h3>
        <div class="table-wrap"><table><tr><th>Sujet</th><th>Prédicat</th></tr>
          {''.join(rows_in) or '<tr><td colspan="2"><em>—</em></td></tr>'}</table></div>
      </div>
    """, active="/doc")


# =============================================================================
# 4. APPLICATION HASSAD INTERACTIVE (formulaires validés par le raisonneur)
# =============================================================================
@app.route("/hassad/demande", methods=["POST"])
def hassad_demande():
    """Formulaire n°1 : « طلب دراسة الحصاد » — demande d'étude de la moisson.
    Classe Carte : le formulaire collecte nom/prénom/téléphone/wilaya/
    commune/culture/superficie (HECTARES)/stade + GPS OBLIGATOIRE (latitude/
    longitude de la parcelle) + le NUMÉRO DE
    CARTE FELLAH (رقم البطاقة) que le titulaire saisit — le raisonneur vérifie
    alors que la carte est DÉJÀ RECENSÉE dans l'ABox (classe Carte) avec les
    MÊMES informations que le formulaire : même numeroCarte, portée par le
    titulaire (même nom/prénom/téléphone). Il ne demande NI la machine NI
    l'organisme. aCarteFellah = vrai est porté par le titulaire (règle ∀faitePar
    vérifiée par le raisonneur) ; l'unique opérateur de la wilaya (sa CCLS, ou AGRODRIVE sur ses 22 wilayas) étudie la
    demande (règle ∀traiteePar)."""
    d = _params()
    try:
        prenom = str(d.get("prenom", "")).strip()
        nom = str(d.get("nom", "")).strip()
        wilaya_code = str(d.get("wilaya", "")).strip()
        commune = str(d.get("commune", "")).strip()
        culture = str(d.get("culture", "")).strip()
        # numéro de carte fellah (رقم البطاقة) : OBLIGATOIRE pour le canal
        # n°1 (tout demandeur est titulaire) ; c'est LUI que le raisonneur
        # confronte aux Cartes recensées de l'ABox.
        numero_carte = str(d.get("numeroCarte", "")).strip()
        # Le site réel saisit la superficie en HECTARES (المساحة المراد حصادها *هكتار*).
        superficie = float(str(d.get("superficie", "0")).replace(",", "."))
        stade = str(d.get("stade", "")).strip()
        telephone = str(d.get("telephone", "")).strip()
        # (révision du 07/12) quantité estimée (الكمية المقدرة) : collectée
        # par le formulaire n°1 AUSSI — quantiteEstimeeQx [1..1] sur
        # OperationRecolte (les DEUX canaux estiment la production).
        quantite = float(str(d.get("quantite", "0")).replace(",", "."))
        # Validation du site réel : 10 chiffres commençant par 05, 06 ou 07.
        if telephone and not re.fullmatch(r"0[567]\d{8}", telephone):
            return jsonify({"verdict": "REFUSE",
                            "motif": "رقم هاتف غير صالح — numéro invalide "
                                     "(10 chiffres commençant par 05/06/07)."}), 400
        # Géolocalisation OBLIGATOIRE (تحديد موقع القطعة الأرضية — révision
        # demandée : latitude/longitude [1..1] sur toute parcelle, axiome
        # minCardinality de la TBox + SHACL ParcelleShape).
        gps = d.get("gps") or {}
        lat = str(gps.get("lat", "")).strip() if isinstance(gps, dict) else ""
        lng = str(gps.get("lng", "")).strip() if isinstance(gps, dict) else ""
        if not lat or not lng:
            return jsonify({"verdict": "REFUSE",
                            "motif": "تحديد موقع القطعة الأرضية مطلوب — la "
                                     "localisation GPS de la parcelle (latitude "
                                     "ET longitude) est OBLIGATOIRE : une "
                                     "parcelle sans coordonnées n'est pas "
                                     "soumissible (latitude/longitude [1..1])."}), 400
        if not (prenom and nom and wilaya_code and commune and culture and stade):
            return jsonify({"verdict": "REFUSE", "motif": "Champs manquants."}), 400
        if not numero_carte:
            return jsonify({"verdict": "REFUSE",
                            "motif": "رقم البطاقة مطلوب — le numéro de carte fellah est "
                                     "obligatoire pour une demande (canal des "
                                     "titulaires de la carte)."}), 400
        if superficie <= 0:
            return jsonify({"verdict": "REFUSE",
                            "motif": "Superficie invalide (en hectares)."}), 400
        # (révision du 07/12) la quantité estimée est OBLIGATOIRE sur la
        # demande aussi (minCardinality 1 + SHACL OperationRecolteShape).
        if quantite <= 0:
            return jsonify({"verdict": "REFUSE",
                            "motif": "الكمية المقدرة مطلوبة — la quantité estimée "
                                     "(en quintaux) est obligatoire : le demandeur "
                                     "estime sa production (quantiteEstimeeQx "
                                     "[1..1] sur OperationRecolte, révision du "
                                     "07/12 — les deux formulaires la collectent)."}), 400
        if culture not in CULTURES or stade not in STADES:
            return jsonify({"verdict": "REFUSE",
                            "motif": "Valeur hors énumération (les 5 cultures et les "
                                     "4 stades du formulaire hassad.dz uniquement)."}), 400
        # Wilaya et communes RÉELLES (données officielles hassad.dz) : sur le
        # site, les menus liés rendent impossible une paire wilaya/commune
        # qui n'existe pas — le contrôle est identique côté serveur.
        if wilaya_code not in WILAYAS_DZ:
            return jsonify({"verdict": "REFUSE",
                            "motif": "Code wilaya inconnu : « " + wilaya_code +
                                     " » — les 58 wilayas officielles d'Algérie "
                                     "(codes 01 à 58) uniquement."}), 400
        wilaya_fr, wilaya_ar = WILAYAS_DZ[wilaya_code]
        if commune not in COMMUNES_DZ[wilaya_code]:
            return jsonify({"verdict": "REFUSE",
                            "motif": "COMMUNE HORS WILAYA : « " + commune +
                                     " » n'est pas une commune de la wilaya " +
                                     wilaya_code + " (" + wilaya_ar + " — " +
                                     wilaya_fr + "). Sur hassad.dz, le menu "
                                     "« البلدية » n'offre que les communes de "
                                     "la wilaya choisie."}), 400
        wilaya_nom = wilaya_fr
    except Exception as e:
        return jsonify({"verdict": "REFUSE", "motif": f"Données invalides : {e}"}), 400

    with LOCK:
        T = copy.deepcopy(LIVE)
        asserted = Graph()
        _bind_common(asserted)

        # ------------------------------------------------------------------
        # VÉRIFICATION DE LA CARTE PAR LE RAISONNEUR (le cœur du
        # contrôle) : le numéro saisi doit correspondre à une Carte DÉJÀ
        # RECENSÉE dans l'ABox (classe rec:Carte), portée par le titulaire
        # dont les informations (nom, prénom, téléphone) du formulaire sont
        # EXACTEMENT celles de l'agriculteur recensé.
        # ------------------------------------------------------------------
        # (révision 05/12) Une carte RÉVOQUÉE par l'administrateur (back-office
        # /admin?profil=cartes : rec:carteRevoquee = true) n'est plus valable :
        # son lien estPorteePar est coupé dans le graphe vivant — contrôle
        # explicite AVANT la requête de recensement pour un motif clair.
        if _ask(T, '?c a rec:Carte ; rec:numeroCarte ' + _lit_sparql(numero_carte) +
                ' ; rec:carteRevoquee "true"^^xsd:boolean'):
            return jsonify({
                "verdict": "REFUSE",
                "motif": "CARTE RÉVOQUÉE : la carte fellah n° " + numero_carte +
                         " a été révoquée par l'administrateur (rec:carteRevoquee = "
                         "true, typée CarteRevoquee par le raisonneur) — le titre "
                         "n'est plus valable, la demande est refusée. L'administrateur "
                         "peut réattribuer un nouveau titre depuis le back-office "
                         "(/admin?profil=cartes).",
                "uri": None,
                "carte": {"numero": numero_carte, "statut": "révoquée"},
            }), 200
        q_carte = ('PREFIX rec: <' + NS + '> SELECT ?a ?c WHERE { '
                   '?c a rec:Carte ; rec:numeroCarte ' + _lit_sparql(numero_carte) +
                   ' ; rec:estPorteePar ?a . ?a rec:nom ?n ; rec:prenom ?p }')
        carte_row = next(iter(T.query(q_carte)), None)
        if carte_row is None:
            return jsonify({
                "verdict": "REFUSE",
                "motif": "CARTE NON RECENSÉE : aucune carte fellah n° " + numero_carte +
                         " dans l'ABox (requête sur rec:Carte / rec:numeroCarte / "
                         "rec:estPorteePar). Une demande ne peut être déposée que par un "
                         "titulaire dont la carte est déjà recensée (ou une carte "
                         "attribuée par l'administrateur depuis /admin?profil=cartes).",
                "uri": None,
                "carte": {"numero": numero_carte, "statut": "inconnue"},
            }), 200
        titulaire = URIRef(str(carte_row[0]))
        nom_rec = str(next(T.objects(titulaire, rec("nom")), ""))
        prenom_rec = str(next(T.objects(titulaire, rec("prenom")), ""))
        tel_rec = next(T.objects(titulaire, rec("telephone")), None)
        tel_rec = str(tel_rec) if tel_rec is not None else ""
        infos_ok = (nom_rec == nom and prenom_rec == prenom
                    and (not telephone or not tel_rec or tel_rec == telephone))
        if not infos_ok:
            return jsonify({
                "verdict": "REFUSE",
                "motif": "INCOHÉRENCE CARTE/FORMULAIRE : la carte fellah n° " +
                         numero_carte + " est recensée pour " + prenom_rec + " " +
                         nom_rec + " — les informations saisies (nom, prénom, "
                         "téléphone) ne correspondent pas. Refus.",
                "uri": None,
                "carte": {"numero": numero_carte, "statut": "informations divergentes",
                          "titulaireRecense": prenom_rec + " " + nom_rec},
            }), 200

        # Le titulaire recensé EST l'auteur de la demande (même individu URI).
        farmer = titulaire
        reused = True
        carte_uri = URIRef(str(carte_row[1]))
        # Numéro de téléphone du formulaire (رقم الهاتف) : rattaché s'il est fourni.
        if telephone and not any(True for _ in T.objects(farmer, rec("telephone"))):
            t_tel = (farmer, rec("telephone"), Literal(telephone))
            T.add(t_tel); asserted.add(t_tel)

        # Wilaya identifiée par son CODE administratif (comme sur hassad.dz : 19/25/34…).
        w = _find_wilaya_by_code(T, wilaya_code)
        if w is None:
            w = rec(_new_id("wilaya"))
            for t in [(w, RDF.type, rec("Wilaya")), (w, rec("nomZone"), Literal(wilaya_nom)),
                      (w, rec("codeWilaya"), Literal(int(wilaya_code), datatype=XSD.integer))]:
                T.add(t); asserted.add(t)
        c = _find_commune(T, w, wilaya_code, commune)
        if c is None:
            c = rec(_new_id("commune"))
            # (diagramme cible) : commune dansWilaya wilaya [1..1] — le nomZone
            # est le nom officiel arabe soumis par le formulaire hassad.dz.
            for t in [(c, RDF.type, rec("Commune")), (c, rec("nomZone"), Literal(commune)),
                      (c, rec("dansWilaya"), w)]:
                T.add(t); asserted.add(t)
        # (affichage du verdict) nom latin de l'ABox si la commune y est recensée.
        commune_abox_nom = None
        commune_abox_label = None
        if (wilaya_code, commune) in COMMUNE_ABOX:
            commune_abox_nom = str(next(T.objects(c, rec("nomZone")), ""))
            lab = next(T.objects(c, RDFS.label), None)
            commune_abox_label = str(lab) if lab is not None else None
        cult = rec(_new_id("culture"))
        for t in [(cult, RDF.type, rec(culture)),
                  (cult, RDFS.label, Literal("Culture " + CULTURES[culture], lang="fr"))]:
            T.add(t); asserted.add(t)
        # Enregistrement de la compatibilité flotte -> NOUVELLE instance de
        # culture (canal DEMANDE uniquement : les déclarations ne reçoivent pas
        # de machine — scénario 2 du diagramme). L'ALLOCATION reste inférée.
        # Révision « plusieurs machines suggérées » : TOUTES les moissonneuses
        # actives de l'espèce sont déclarées compatibles (2 par espèce, comme
        # l'ABox canonique) — SAUF celles retirées du parc
        # (rec:machineSupprimee) ; s'il n'en reste qu'une, elle seule est
        # suggérée ; s'il n'en reste aucune, la soumission est refusée.
        machines_flotte = []
        for m_id in CULTURE_MACHINES[culture]:
            m = rec(m_id)
            if any(True for _ in T.triples((m, rec("machineSupprimee"), None))):
                continue                     # retirée du parc : plus suggérée
            machines_flotte.append(m)
        if not machines_flotte:
            # repli : moissonneuses actives compatibles avec l'espèce, ajoutées
            # via le back-office (hors dictionnaire CULTURE_MACHINES).
            for m in T.subjects(RDF.type, rec("MoissonneuseBatteuse")):
                if any(True for _ in T.triples((m, rec("machineSupprimee"), None))):
                    continue
                for c_ref in T.objects(m, rec("compatibleAvec")):
                    if (c_ref, RDF.type, rec(culture)) in T:
                        machines_flotte.append(m)
                        break
        if not machines_flotte:
            return jsonify({"verdict": "REFUSE",
                            "motif": "Aucune moissonneuse active compatible avec la "
                                     "culture " + CULTURES[culture] + " dans le parc "
                                     "(machines retirées par la maintenance) : la "
                                     "demande ne peut pas être suggérée."}), 200
        # Enregistrement de la compatibilité flotte -> NOUVELLE instance de
        # culture (canal DEMANDE uniquement : les déclarations ne reçoivent pas
        # de machine — scénario 2 du diagramme). L'ALLOCATION reste inférée.
        # Révision « parc » du 06/12 : la flotte est composée de
        # MOISSONNEUSES-BATTEUSES — la compatibilité passe par la
        # sous-propriété moissonCompatibleAvec (seule suivie par la chaîne de
        # suggestion) ; la fermeture ci-dessous matérialise aussi
        # compatibleAvec (rdfs7) et les suggestions (chaîne).
        for m in machines_flotte:
            t_comp = (m, rec("moissonCompatibleAvec"), cult)
            T.add(t_comp); asserted.add(t_comp)
        # ---- gardes anti-doublons (audit du 07/12) ----
        # L1 : re-soumission IDENTIQUE par le même titulaire (double dépôt).
        dup = _garde_doublon_dossier(T, farmer, lat, lng, culture,
                                     superficie, quantite)
        if dup is not None:
            return jsonify({
                "verdict": "REFUSE",
                "motif": "DOSSIER EN DOUBLON : une demande IDENTIQUE (même "
                         "parcelle GPS, même culture " + CULTURES[culture] +
                         ", même superficie et quantité) est déjà déposée par "
                         "cet agriculteur — référence " + dup[1] +
                         " (" + dup[2] + "). Le raisonneur ne détecte rien "
                         "(deux opérations distinctes aux champs égaux "
                         "restent cohérentes en OWL : les propriétés "
                         "fonctionnelles contraignent une valeur PAR "
                         "opération), mais un double dépôt accidentel est "
                         "refusé. Suivez le dossier existant ou modifiez un "
                         "champ (superficie, quantité, stade).",
                "uri": dup[0], "referenceExistante": dup[1]}), 200
        # L2 : la parcelle aux MÊMES coordonnées est déjà exploitée par un
        # AUTRE agriculteur (conflit foncier).
        autrui = _garde_parcelle_autrui(T, farmer, lat, lng)
        if autrui is not None:
            return jsonify({
                "verdict": "REFUSE",
                "motif": "PARCELLE DÉJÀ DÉCLARÉE PAR UN AUTRE AGRICULTEUR : "
                         "les coordonnées GPS saisies correspondent à une "
                         "parcelle exploitée par " + autrui[0] +
                         " (dossier " + autrui[1] + ", " + autrui[2] +
                         "). Une même terre ne peut pas porter deux dossiers "
                         "d'auteurs différents (conflit foncier) — vérifiez "
                         "les coordonnées de votre parcelle.",
                "referenceExistante": autrui[1]}), 200
        parcelle = rec(_new_id("parcelle"))
        # (diagramme cible) : parcelle situeeDans commune [1..1] ; la
        # superficie reste un champ de l'opération (المساحة المراد حصادها).
        # GPS OBLIGATOIRE : lat/lng sont validés non vides en amont — la
        # parcelle web porte TOUJOURS latitude/longitude [1..1].
        p_triples = [(parcelle, RDF.type, rec("Parcelle")),
                     (parcelle, rec("cultiveeEn"), cult),
                     (parcelle, rec("situeeDans"), c),
                     (parcelle, rec("latitude"), Literal(lat, datatype=XSD.decimal)),
                     (parcelle, rec("longitude"), Literal(lng, datatype=XSD.decimal))]
        for t in p_triples:
            T.add(t); asserted.add(t)
        # Diagramme cible : traiteePar est une relation INFÉRÉE — la plateforme
        # n'attribue plus l'organisme. Règle R1 : parcelle → commune → wilaya ←
        # couvreWilaya d'une CCLS ou d'AGRODRIVE (le « ou » du diagramme).
        demande = rec(_new_id("demande"))
        # Référence de suivi (إشارة مرجعية) + statut initial du workflow (جديد).
        ref = _next_ref(T, "REQ")
        for t in [(demande, RDF.type, rec("DemandeMoisson")),
                  (demande, rec("faitePar"), farmer),
                  (demande, rec("concerneParcelle"), parcelle),
                  # plus de lien direct opération→commune/wilaya — la
                  # géographie passe par la parcelle (situeeDans → dansWilaya).
                  # Champs du formulaire n°1 : superficie (ha) et stade de maturité
                  # (مرحلة نضج الحبوب) portés directement par la demande.
                  (demande, rec("superficieHa"), Literal(str(superficie), datatype=XSD.decimal)),
                  (demande, rec("stadeMaturite"), Literal(stade)),
                  # (révision du 07/12) quantité estimée portée par la
                  # demande comme par la déclaration (OperationRecolte).
                  (demande, rec("quantiteEstimeeQx"),
                   Literal(str(quantite), datatype=XSD.decimal)),
                  (demande, rec("dateOperation"), Literal(date.today().isoformat(), datatype=XSD.date)),
                  (demande, rec("referenceSuivi"), Literal(ref)),
                  # Statut initial du workflow (valeurs françaises du
                  # diagramme cible ; جديد → « en attente »).
                  (demande, rec("statutTraitement"), Literal("en attente"))]:
            T.add(t); asserted.add(t)
        # machineCompatibleSuggeree n'est JAMAIS assertée (chaîne du raisonneur) ;
        # traiteePar est attribuée par la plateforme selon le canal et CONTRAINT
        # par les règles ∀traiteePar du diagramme cible (vérifiées par le
        # raisonneur : un traiteur de mauvais canal est typé dans la mauvaise
        # classe → conflit détecté ci-dessous).

        _expand_delta(T, _delta_roots(asserted))

        # Les machines compatibles suggérées sont une INFÉRENCE : la chaîne
        # concerneParcelle ∘ cultiveeEn ∘ moissonCompatibleAvec⁻ produit TOUTES
        # les machines compatibles avec la culture (souvent plusieurs) — on les
        # lit toutes sur le graphe inféré ; le CHOIX final revient à l'admin.
        machines = sorted(T.objects(demande, rec("machineCompatibleSuggeree")),
                          key=lambda m: str(T.value(m, rec("nomMachine")) or ""))
        machines_list = [{"uri": str(m),
                          "nom": str(T.value(m, rec("nomMachine")) or "inconnue")}
                         for m in machines]
        machine = machines[0] if machines else None
        machine_nom = (str(T.value(machine, rec("nomMachine")) or "inconnue")
                       if machine is not None else None)
        # L'organisme traitant est une INFÉRENCE (lu sur le graphe inféré).
        org = next(T.objects(demande, rec("traiteePar")), None)
        org_nom = (next(T.objects(org, rec("nomOrganisme")), "inconnu")
                   if org is not None else None)
        if org is None:
            return jsonify({"verdict": "REFUSE",
                            "motif": "Aucun organisme compétent : la règle R1 n'a inféré "
                                     "aucune CCLS/AGRODRIVE couvrant la wilaya de la parcelle "
                                     "(" + wilaya_ar + " — " + wilaya_nom + "). Vérifiez la "
                                     "chaîne géographique du diagramme cible (parcelle "
                                     "situeeDans commune dansWilaya wilaya) : la parcelle "
                                     "doit être située dans une commune de cette wilaya.",
                            "uri": str(demande)}), 200

        # (règle T2a du diagramme cible) : le même agriculteur ne peut pas
        # utiliser les DEUX canaux — DemandeMoisson ⊑ ∀faitePar.(aCarteFellah =
        # vrai) matérialise « vrai » chez un déclarant déjà « faux » → clash.
        if _ask(T, f'<{farmer}> rec:aCarteFellah "true"^^xsd:boolean . '
                   f'<{farmer}> rec:aCarteFellah "false"^^xsd:boolean'):
            return jsonify({"verdict": "REFUSE",
                            "motif": "INCOHÉRENCE OWL (règle T2a du diagramme) : cet "
                                     "agriculteur a déjà utilisé le formulaire n°2 "
                                     "(déclaration, aCarteFellah = faux). L'utiliser aussi "
                                     "pour une demande matérialise aCarteFellah = vrai "
                                     "(∀faitePar) → le booléen fonctionnel porte deux "
                                     "valeurs : refus.",
                            "uri": str(demande),
                            "typesAgriculteur": _types_of(T, farmer)}), 200
        # L'organisme traitant doit respecter la règle de canal du diagramme :
        # ∀traiteePar.(CCLS ⊔ AGRODRIVE) — un DSA traitant une demande serait
        # détecté (HermiT) ; requête de garde sur le graphe inféré :
        if _ask(T, f"<{demande}> rec:traiteePar ?o . ?o a rec:DSA"):
            return jsonify({"verdict": "REFUSE",
                            "motif": "Règle ∀traiteePar violée : une demande ne peut pas "
                                     "être traitée par une DSA (CCLS ou AGRODRIVE "
                                     "uniquement).",
                            "uri": str(demande)}), 200
        if machine is None:
            return jsonify({
                "verdict": "REFUSE",
                "motif": "Aucune moissonneuse adaptée à cette culture : le raisonneur "
                         "n'a rien inféré (chaîne concerneParcelle ∘ cultiveeEn ∘ "
                         "compatibleAvec⁻ sans résultat)."}), 200

        for t in asserted:
            LIVE.add(t)
        _expand_delta(LIVE, _delta_roots(asserted))
        for t in asserted:
            WEB_STORE.add(t)
        _persist()
        total = len(LIVE)

    inf = []
    if (farmer, rec("aFait"), demande) in T:
        inf.append("agriculteur aFait demande  (inverse de faitePar — inférée)")
    if machine is not None:
        noms = " + ".join(m["nom"] for m in machines_list)
        inf.append(f"machineCompatibleSuggeree {noms} — INFÉRÉES par le RAISONNEUR "
                   f"(chaîne concerneParcelle ∘ cultiveeEn ∘ moissonCompatibleAvec⁻ : "
                   f"les moissonneuses compatibles avec la culture {CULTURES[culture]} de "
                   f"la parcelle ; {len(machines_list)} suggestion(s) — le choix final "
                   f"revient à l'administrateur)")
    if (parcelle, rec("situeeDans"), c) in T and (c, rec("dansWilaya"), w) in T:
        inf.append("chaîne géographique du diagramme : parcelle situeeDans " + commune +
                   ", " + commune + " dansWilaya " + wilaya_nom + " (" + wilaya_ar + ")")
    if next(T.objects(farmer, rec("aCarteFellah")), None) == Literal(True, datatype=XSD.boolean):
        inf.append("agriculteur aCarteFellah = vrai  (règle ∀faitePar du diagramme cible vérifiée)")
    # la CARTE du demandeur, vérifiée comme déjà recensée dans l'ABox.
    inf.append(f"carte fellah n° {numero_carte} RECENSÉE dans l'ABox (classe rec:Carte) : "
               f"le raisonneur a vérifié que le numéro ET les informations du formulaire "
               f"(nom, prénom, téléphone) correspondent au titulaire recensé "
               f"({prenom_rec} {nom_rec}) — possedeCarte/estPorteePar")

    return jsonify({
        "verdict": "ACCEPTE",
        "motif": "La carte fellah n° " + numero_carte + " est RECENSÉE dans l'ABox avec les "
                 "mêmes informations que le formulaire (vérification par le "
                 "raisonneur) ; le titulaire porte aCarteFellah = vrai (règle ∀faitePar "
                 "du diagramme cible vérifiée) et la règle ∀traiteePar.(CCLS ⊔ AGRODRIVE) "
                 "est respectée.",
        "uri": str(demande),
        "referenceSuivi": ref,
        # (révision du 07/12) quantité estimée collectée par le formulaire n°1
        "quantiteEstimeeQx": str(quantite),
        "statutTraitement": "en attente",
        "machinesCompatiblesSuggerees": {
                           "machines": machines_list,
                           "nb": len(machines_list),
                           "source": "INFÉRÉES par le raisonneur (chaîne de propriétés OWL 2) — "
                                     "jamais saisies par l'agriculteur ; l'administrateur "
                                     "choisit laquelle affecter (machineAffectee) ou rejette "
                                     "le dossier"},
        # champ historique (compatibilité) : première machine suggérée
        "machineCompatibleSuggeree": {"uri": str(machine) if machine is not None else None,
                           "nom": machine_nom,
                           "source": "INFÉRÉE par le raisonneur (chaîne de propriétés OWL 2) — "
                                     "jamais saisie par l'agriculteur ; l'affectation "
                                     "définitive (machineAffectee) revient à l'administrateur"},
        "wilaya": {"nom": wilaya_nom, "nomAr": wilaya_ar,
                   "source": "champ du formulaire (code administratif officiel)"},
        "commune": {"nom": commune, "nomABox": commune_abox_nom,
                    "labelABox": commune_abox_label,
                    "source": "menu lié à la wilaya (nom officiel du site hassad.dz)"},
        "organisme": {"nom": org_nom,
                      "source": "INFÉRÉ par le raisonneur (règle R1 : couvreWilaya de la wilaya de la parcelle) ; "
                                "∀traiteePar.(CCLS ⊔ AGRODRIVE) vérifiée par le raisonneur — jamais choisi par l'agriculteur"},
        "carte": {"numero": numero_carte, "uri": str(carte_uri),
                  "statut": "recensée (vérifiée par le raisonneur)",
                  "titulaire": prenom_rec + " " + nom_rec},
        "agriculteurReutilise": reused,
        "inferences": inf,
        "tripletsAssertes": len(asserted),
        "totalTriplets": total,
        "note": "Soumission ajoutée au graphe vivant : interrogez-la via /sparql (Q1–Q15).",
    })


@app.route("/hassad/declaration", methods=["POST"])
def hassad_declaration():
    """Formulaire n°2 : « التصريح بالإنتاج » — déclaration de production.
    (diagramme cible) « موجّه للفلاحين غير الحائزين على بطاقة الفلاح »
    (destiné aux non-titulaires). aCarteFellah = faux est posé par le canal
    (règle ∀faitePar vérifiée par le raisonneur) ; la DSA de la wilaya traite le
    dossier (règle ∀traiteePar.DSA) ; AUCUNE machine n'est suggérée (scénario 2) ;
    référence de suivi (إشارة مرجعية) et statut « en attente ».
    (révision du 05/12) : le formulaire collecte AUSSI le stade de maturité
    « مرحلة نضج الحبوب » comme le n°1 — stadeMaturite [1..1] sur
    OperationRecolte. Il le faut pour CONVERTIR la déclaration en demande
    quand l'admin attribue une carte fellah au déclarant (back-office :
    rec:declarationConvertie)."""
    d = _params()
    try:
        prenom = str(d.get("prenom", "")).strip()
        nom = str(d.get("nom", "")).strip()
        quantite = float(str(d.get("quantite", "0")).replace(",", "."))
        wilaya_code = str(d.get("wilaya", "")).strip()
        commune = str(d.get("commune", "")).strip()
        culture = str(d.get("culture", "")).strip()
        # (révision du 05/12) stade de maturité — champ « مرحلة نضج الحبوب »
        # collecté par le formulaire n°2 comme par le n°1 (4 valeurs).
        stade = str(d.get("stade", "")).strip()
        # Le site réel saisit la superficie en HECTARES (المساحة *هكتار*).
        superficie = float(str(d.get("superficie", "0")).replace(",", "."))
        telephone = str(d.get("telephone", "")).strip()
        if telephone and not re.fullmatch(r"0[567]\d{8}", telephone):
            return jsonify({"verdict": "REFUSE",
                            "motif": "رقم هاتف غير صالح — numéro invalide "
                                     "(10 chiffres commençant par 05/06/07)."}), 400
        # Géolocalisation OBLIGATOIRE (révision demandée : toute parcelle
        # porte latitude/longitude [1..1]).
        gps = d.get("gps") or {}
        lat = str(gps.get("lat", "")).strip() if isinstance(gps, dict) else ""
        lng = str(gps.get("lng", "")).strip() if isinstance(gps, dict) else ""
        if not lat or not lng:
            return jsonify({"verdict": "REFUSE",
                            "motif": "تحديد موقع القطعة الأرضية مطلوب — la "
                                     "localisation GPS de la parcelle (latitude "
                                     "ET longitude) est OBLIGATOIRE (latitude/"
                                     "longitude [1..1])."}), 400
        if not (prenom and nom and wilaya_code and commune and culture and stade):
            return jsonify({"verdict": "REFUSE", "motif": "Champs manquants."}), 400
        if quantite <= 0 or superficie <= 0:
            return jsonify({"verdict": "REFUSE",
                            "motif": "Quantité ou superficie invalide."}), 400
        if culture not in CULTURES or stade not in STADES:
            return jsonify({"verdict": "REFUSE", "motif": "Culture ou stade de maturité "
                            "hors énumération (les 5 cultures et les 4 stades "
                            "du formulaire hassad.dz uniquement)."}), 400
        # Wilaya et communes RÉELLES (données officielles hassad.dz) : sur le
        # site, les menus liés rendent impossible une paire wilaya/commune
        # qui n'existe pas — le contrôle est identique côté serveur.
        if wilaya_code not in WILAYAS_DZ:
            return jsonify({"verdict": "REFUSE",
                            "motif": "Code wilaya inconnu : « " + wilaya_code +
                                     " » — les 58 wilayas officielles d'Algérie "
                                     "(codes 01 à 58) uniquement."}), 400
        wilaya_fr, wilaya_ar = WILAYAS_DZ[wilaya_code]
        if commune not in COMMUNES_DZ[wilaya_code]:
            return jsonify({"verdict": "REFUSE",
                            "motif": "COMMUNE HORS WILAYA : « " + commune +
                                     " » n'est pas une commune de la wilaya " +
                                     wilaya_code + " (" + wilaya_ar + " — " +
                                     wilaya_fr + "). Sur hassad.dz, le menu "
                                     "« البلدية » n'offre que les communes de "
                                     "la wilaya choisie."}), 400
        wilaya_nom = wilaya_fr
    except Exception as e:
        return jsonify({"verdict": "REFUSE", "motif": f"Données invalides : {e}"}), 400

    with LOCK:
        T = copy.deepcopy(LIVE)
        asserted = Graph()
        _bind_common(asserted)

        farmer = _find_farmer(T, nom, prenom)
        reused = farmer is not None
        if farmer is None:
            # (diagramme cible) : le canal n°2 établit aCarteFellah = faux
            # (règle ∀faitePar : aCarteFellah = faux — jamais demandée au
            # soumetteur ; le raisonneur vérifie les conflits T2b).
            farmer = rec(_new_id("agri"))
            # rdfs:label « prénom nom » : les tables admin affichent le NOM
            # de l'agriculteur (Aziz…), jamais la référence technique
            # (agri_WEB005) du web store.
            for t in [(farmer, RDF.type, rec("Agriculteur")),
                      (farmer, rec("nom"), Literal(nom)),
                      (farmer, rec("prenom"), Literal(prenom)),
                      (farmer, RDFS.label,
                       Literal((prenom + " " + nom).strip())),
                      (farmer, rec("aCarteFellah"), Literal(False, datatype=XSD.boolean))]:
                T.add(t); asserted.add(t)
        if telephone and not any(True for _ in T.objects(farmer, rec("telephone"))):
            t_tel = (farmer, rec("telephone"), Literal(telephone))
            T.add(t_tel); asserted.add(t_tel)

        # Wilaya identifiée par son CODE administratif (comme sur hassad.dz).
        w = _find_wilaya_by_code(T, wilaya_code)
        if w is None:
            w = rec(_new_id("wilaya"))
            for t in [(w, RDF.type, rec("Wilaya")), (w, rec("nomZone"), Literal(wilaya_nom)),
                      (w, rec("codeWilaya"), Literal(int(wilaya_code), datatype=XSD.integer))]:
                T.add(t); asserted.add(t)
        c = _find_commune(T, w, wilaya_code, commune)
        if c is None:
            c = rec(_new_id("commune"))
            # (diagramme cible) : commune dansWilaya wilaya [1..1] — le nomZone
            # est le nom officiel arabe soumis par le formulaire hassad.dz.
            for t in [(c, RDF.type, rec("Commune")), (c, rec("nomZone"), Literal(commune)),
                      (c, rec("dansWilaya"), w)]:
                T.add(t); asserted.add(t)
        # (affichage du verdict) nom latin de l'ABox si la commune y est recensée.
        commune_abox_nom = None
        commune_abox_label = None
        if (wilaya_code, commune) in COMMUNE_ABOX:
            commune_abox_nom = str(next(T.objects(c, rec("nomZone")), ""))
            lab = next(T.objects(c, RDFS.label), None)
            commune_abox_label = str(lab) if lab is not None else None
        cult = rec(_new_id("culture"))
        for t in [(cult, RDF.type, rec(culture)),
                  (cult, RDFS.label, Literal("Culture " + CULTURES[culture], lang="fr"))]:
            T.add(t); asserted.add(t)
        # ---- gardes anti-doublons (audit du 07/12) ----
        # L1 : re-soumission IDENTIQUE par le même déclarant.
        dup = _garde_doublon_dossier(T, farmer, lat, lng, culture,
                                     superficie, quantite)
        if dup is not None:
            return jsonify({
                "verdict": "REFUSE",
                "motif": "DOSSIER EN DOUBLON : une déclaration IDENTIQUE "
                         "(même parcelle GPS, même culture " + CULTURES[culture] +
                         ", même superficie et quantité) est déjà déposée par "
                         "cet agriculteur — référence " + dup[1] +
                         " (" + dup[2] + "). Le raisonneur ne détecte rien "
                         "(deux opérations distinctes aux champs égaux "
                         "restent cohérentes en OWL), mais un double dépôt "
                         "accidentel est refusé. Suivez le dossier existant "
                         "ou modifiez un champ.",
                "uri": dup[0], "referenceExistante": dup[1]}), 200
        # L2 : parcelle déjà exploitée par un autre agriculteur.
        autrui = _garde_parcelle_autrui(T, farmer, lat, lng)
        if autrui is not None:
            return jsonify({
                "verdict": "REFUSE",
                "motif": "PARCELLE DÉJÀ DÉCLARÉE PAR UN AUTRE AGRICULTEUR : "
                         "les coordonnées GPS saisies correspondent à une "
                         "parcelle exploitée par " + autrui[0] +
                         " (dossier " + autrui[1] + ", " + autrui[2] +
                         "). Une même terre ne peut pas porter deux dossiers "
                         "d'auteurs différents (conflit foncier) — vérifiez "
                         "les coordonnées de votre parcelle.",
                "referenceExistante": autrui[1]}), 200
        parcelle = rec(_new_id("parcelle"))
        # superficie portée par la DÉCLARATION (champ du formulaire),
        # plus par la parcelle.
        # PAS de compatibleAvec ici — une déclaration ne reçoit pas de
        # machine (scénario 2 du diagramme cible).
        # GPS OBLIGATOIRE : lat/lng validés non vides en amont [1..1].
        p_triples = [(parcelle, RDF.type, rec("Parcelle")),
                     (parcelle, rec("cultiveeEn"), cult),
                     (parcelle, rec("situeeDans"), c),
                     (parcelle, rec("latitude"), Literal(lat, datatype=XSD.decimal)),
                     (parcelle, rec("longitude"), Literal(lng, datatype=XSD.decimal))]
        for t in p_triples:
            T.add(t); asserted.add(t)
        # Diagramme cible : traiteePar INFÉRÉE (règle R2 : la DSA qui couvre la
        # wilaya de la parcelle) — aucune attribution par la plateforme.
        declar = rec(_new_id("declar"))
        # Référence de suivi (إشارة مرجعية) + statut initial du workflow (جديد).
        ref = _next_ref(T, "DECL")
        for t in [(declar, RDF.type, rec("DeclarationProduction")),
                  (declar, rec("faitePar"), farmer),
                  (declar, rec("concerneParcelle"), parcelle),
                  (declar, rec("superficieHa"), Literal(str(superficie), datatype=XSD.decimal)),
                  # (révision 05/12) champ « مرحلة نضج الحبوب » du formulaire
                  # n°2 : asserté comme au n°1 — la déclaration convertie en
                  # demande (carte attribuée par l'admin) conservera son stade.
                  (declar, rec("stadeMaturite"), Literal(stade)),
                  (declar, rec("quantiteEstimeeQx"), Literal(str(quantite), datatype=XSD.decimal)),
                  (declar, rec("dateOperation"), Literal(date.today().isoformat(), datatype=XSD.date)),
                  (declar, rec("referenceSuivi"), Literal(ref)),
                  (declar, rec("statutTraitement"), Literal("en attente"))]:
            T.add(t); asserted.add(t)

        _expand_delta(T, _delta_roots(asserted))

        # Machine ADAPTÉE à la culture — inférée par le raisonneur pour la
        # déclaration aussi (machineCompatibleSuggeree ⊑ concerneParcelle ∘ cultiveeEn ∘
        # compatibleAvec⁻).
        machine = next(T.objects(declar, rec("machineCompatibleSuggeree")), None)
        machine_nom = (next(T.objects(machine, rec("nomMachine")), "inconnue")
                       if machine is not None else None)
        # Organisme instructeur — INFÉRÉ de la wilaya (chaîne couvreWilaya).
        org = next(T.objects(declar, rec("traiteePar")), None)
        org_nom = (next(T.objects(org, rec("nomOrganisme")), "inconnu")
                   if org is not None else None)
        if org is None:
            return jsonify({"verdict": "REFUSE",
                            "motif": "Aucun organisme compétent : la règle R2 n'a inféré "
                                     "aucune DSA couvrant la wilaya de la parcelle (" +
                                     wilaya_ar + " — " + wilaya_nom + "). Vérifiez la "
                                     "chaîne géographique du diagramme cible (parcelle "
                                     "situeeDans commune dansWilaya wilaya) : la parcelle "
                                     "doit être située dans une commune de cette wilaya.",
                            "uri": str(declar)}), 200

        # (règle T2b du diagramme cible) : un déclarant (aCarteFellah =
        # faux) qui fait aussi une demande matérialiserait « vrai » via
        # DemandeMoisson ⊑ ∀faitePar.(aCarteFellah = vrai) → clash booléen.
        conflit = _ask(T, f'<{farmer}> rec:aCarteFellah "true"^^xsd:boolean . '
                          f'<{farmer}> rec:aCarteFellah "false"^^xsd:boolean')
        if conflit:
            return jsonify({
                "verdict": "REFUSE",
                "motif": "INCOHÉRENCE OWL détectée par le raisonneur (règle T2b du "
                         "diagramme) : cet agriculteur a déjà utilisé le formulaire n°1 "
                         "(aCarteFellah = vrai). Une déclaration matérialiserait "
                         "aCarteFellah = faux (∀faitePar) → le booléen fonctionnel porte "
                         "deux valeurs : refus.",
                "uri": str(declar),
                "typesAgriculteur": _types_of(T, farmer)}), 200
        # Règle de canal : ∀traiteePar.DSA — garde sur le graphe inféré.
        if _ask(T, f"<{declar}> rec:traiteePar ?o . FILTER NOT EXISTS {{ ?o a rec:DSA }}"):
            return jsonify({"verdict": "REFUSE",
                            "motif": "Règle ∀traiteePar.DSA violée : une déclaration doit "
                                     "être traitée par la DSA de sa wilaya.",
                            "uri": str(declar)}), 200

        for t in asserted:
            LIVE.add(t)
        _expand_delta(LIVE, _delta_roots(asserted))
        for t in asserted:
            WEB_STORE.add(t)
        _persist()
        total = len(LIVE)

    inf = []
    if next(T.objects(farmer, rec("aCarteFellah")), None) == Literal(False, datatype=XSD.boolean):
        inf.append("agriculteur aCarteFellah = faux  (canal n°2 : le formulaire n°2 est "
                   "destiné aux non-titulaires de la carte fellah — jamais demandée ; "
                   "règle ∀faitePar du diagramme cible vérifiée)")
    inf.append("stadeMaturite « " + stade + " » asserté sur la déclaration (révision 05/12 : "
               "le formulaire n°2 collecte le champ « مرحلة نضج الحبوب » comme le n°1 — "
               "il sera conservé si l'administrateur attribue une carte fellah au "
               "déclarant et convertit sa déclaration en demande)")
    inf.append("AUCUNE machine compatible suggérée : une déclaration de production n'est pas une demande "
               "de moisson (scénario 2 du diagramme cible)")

    return jsonify({
        "verdict": "ACCEPTE",
        "motif": "Aucune contradiction : le déclarant porte aCarteFellah = faux (canal n°2 "
                 "du diagramme cible) et la règle ∀traiteePar.DSA est respectée.",
        "uri": str(declar),
        "referenceSuivi": ref,
        "statutTraitement": "en attente",
        "stadeMaturite": stade,
        "machineCompatibleSuggeree": {"uri": None, "nom": None,
                           "source": "AUCUNE — une déclaration de production n'est pas une "
                                     "demande de moisson (scénario 2 du diagramme cible)"},
        "wilaya": {"nom": wilaya_nom, "nomAr": wilaya_ar,
                   "source": "champ du formulaire (code administratif officiel)"},
        "commune": {"nom": commune, "nomABox": commune_abox_nom,
                    "labelABox": commune_abox_label,
                    "source": "menu lié à la wilaya (nom officiel du site hassad.dz)"},
        "organisme": {"nom": org_nom,
                      "source": "INFÉRÉ par le raisonneur (règle R2 : la DSA qui couvre la wilaya) ; "
                                "(règle ∀traiteePar.DSA vérifiée par le raisonneur) — "
                                "jamais choisi par l'agriculteur"},
        "agriculteurReutilise": reused,
        "inferences": inf,
        "tripletsAssertes": len(asserted),
        "totalTriplets": total,
        "note": "Soumission ajoutée au graphe vivant : interrogez-la via /sparql (Q1–Q15).",
    })


# =============================================================================
# 5. PAGES HTML (console SPARQL + formulaires hassad)
# =============================================================================
_STYLE = """
  /* ============================================================
     Charte « Récolte » — vert céréale + or, épuré et pro.
     Palette : vert profond #1d5c3f, vert vif #2f855a, or #c9a227,
     fond #f4f6f8, encart vert pâle, texte #1a202c.
     ============================================================ */
  :root {
    --bg:#f4f6f8; --fg:#1a202c; --muted:#5a6572;
    --accent:#1d5c3f; --accent2:#2f855a; --accent-soft:#e9f3ee;
    --gold:#c9a227; --gold-soft:#fbf3d9;
    --border:#dde3ea; --border-strong:#c6cfd9;
    --red:#b03b3b; --red-soft:#fbeeee;
    --shadow:0 1px 2px rgba(16,24,40,.05), 0 4px 14px rgba(16,24,40,.06);
    --shadow-lg:0 10px 40px rgba(16,24,40,.16);
    --radius:10px;
    --mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  }
  * { box-sizing:border-box; }
  html { scroll-behavior:smooth; }
  body { margin:0; font-family:-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
         background:var(--bg); color:var(--fg); line-height:1.55;
         -webkit-font-smoothing:antialiased; }

  /* ---------- entête ---------- */
  header { background:linear-gradient(135deg,#164631 0%,#1d5c3f 55%,#2a7350 100%);
           color:#fff; padding:1.4rem 1.25rem 1.1rem; position:relative; overflow:hidden; }
  header::before { content:"🌾"; position:absolute; right:-1rem; top:-2.2rem; font-size:9rem;
                   opacity:.08; transform:rotate(18deg); pointer-events:none; }
  .headwrap { max-width:1120px; margin:0 auto; padding:0 .25rem; }
  header h1 { margin:0; font-size:clamp(1.15rem,3vw,1.65rem); letter-spacing:.2px; font-weight:700; }
  header h1 .amp { color:#e9c84a; }
  header p { margin:.3rem 0 0; opacity:.85; font-size:clamp(.78rem,2.2vw,.92rem); }
  nav { max-width:1120px; margin:.9rem auto 0; padding:0 1.25rem; display:flex; flex-wrap:wrap; gap:.45rem; }
  nav a { color:#eaf4ee; text-decoration:none; font-size:.84rem; font-weight:500;
          border:1px solid rgba(255,255,255,.28); background:rgba(255,255,255,.07);
          padding:.32rem .75rem; border-radius:999px; transition:all .15s ease; }
  nav a:hover { background:rgba(255,255,255,.18); border-color:rgba(255,255,255,.5); }
  nav a.active { background:#fff; color:var(--accent); border-color:#fff; font-weight:700; }

  main { max-width:1120px; margin:0 auto; padding:1.4rem 1rem 1rem; }

  /* ---------- cartes ---------- */
  .card { background:#fff; border:1px solid var(--border); border-radius:var(--radius);
          padding:1.15rem 1.25rem; margin-bottom:1.1rem; box-shadow:var(--shadow); }
  h2 { font-size:1.12rem; margin:.2rem 0 .7rem; color:var(--accent); }
  h3 { font-size:.98rem; margin:1rem 0 .5rem; color:var(--fg); }

  /* ---------- formulaires ---------- */
  label { font-weight:600; display:block; margin-bottom:.4rem; font-size:.92rem; }
  .field { margin-bottom:.75rem; }
  .field input, .field select { width:100%; padding:.5rem .65rem; border:1px solid var(--border-strong);
          border-radius:8px; font-size:.95rem; background:#fff; color:var(--fg); transition:border .15s, box-shadow .15s; }
  .field input:focus, .field select:focus, textarea:focus {
          outline:none; border-color:var(--accent2); box-shadow:0 0 0 3px rgba(47,133,90,.15); }
  .grid2 { display:grid; grid-template-columns:repeat(auto-fit,minmax(230px,1fr)); gap:0 1.1rem; }
  textarea { width:100%; min-height:150px; font-family:var(--mono); font-size:.88rem; line-height:1.5;
             padding:.7rem; border:1px solid var(--border-strong); border-radius:8px; resize:vertical;
             background:#fcfdfe; color:var(--fg); tab-size:2; }

  /* ---------- boutons ---------- */
  .actions { display:flex; flex-wrap:wrap; gap:.55rem; margin-top:.7rem; align-items:center; }
  button { background:var(--accent2); color:#fff; border:0; border-radius:8px;
           padding:.55rem 1.15rem; font-size:.93rem; font-weight:600; cursor:pointer;
           box-shadow:0 1px 2px rgba(16,24,40,.12); transition:all .15s ease; }
  button:hover { background:var(--accent); filter:none; transform:translateY(-1px);
                 box-shadow:0 3px 8px rgba(29,92,63,.3); }
  button:active { transform:translateY(0); }
  button.ghost { background:#fff; color:var(--accent); border:1px solid var(--border-strong); box-shadow:none; }
  button.ghost:hover { background:var(--accent-soft); border-color:var(--accent2); }

  /* ---------- console SPARQL ---------- */
  .examples { display:flex; flex-wrap:wrap; gap:.4rem; }
  .examples a { font-size:.79rem; color:var(--accent); text-decoration:none; font-weight:500;
                border:1px solid var(--border); background:#fff; padding:.26rem .6rem;
                border-radius:999px; cursor:pointer; transition:all .13s ease; }
  .examples a:hover { background:var(--accent-soft); border-color:var(--accent2); }
  .status { font-size:.84rem; color:var(--muted); margin-left:auto; font-variant-numeric:tabular-nums; }

  /* ---------- tableaux ---------- */
  .table-wrap { overflow-x:auto; border:1px solid var(--border); border-radius:8px; }
  table { border-collapse:collapse; width:100%; font-size:.88rem; }
  th, td { border:0; border-bottom:1px solid var(--border); padding:.5rem .7rem; text-align:left;
           vertical-align:top; word-break:break-word; }
  th { background:var(--accent-soft); color:var(--accent); font-size:.78rem;
       text-transform:uppercase; letter-spacing:.5px; font-weight:700;
       position:sticky; top:0; }
  tr:last-child td { border-bottom:0; }
  tbody tr:nth-child(even) td { background:#fafcfa; }
  code { background:#eef1f4; color:#233; padding:.12rem .35rem; border-radius:5px;
         font-size:.84rem; font-family:var(--mono); }

  /* ---------- verdicts / états ---------- */
  .ask { font-weight:700; font-size:1.02rem; padding:.7rem .9rem; border-radius:8px;
         border-left:4px solid; }
  .ask.true, .ok { color:#1d5c3f; background:var(--accent-soft); border:1px solid #bcd9cb; border-left:4px solid var(--accent2); }
  .ask.false, .ko { color:var(--red); background:var(--red-soft); border:1px solid #e2c2c2; border-left:4px solid var(--red); }
  .verdict h3 { margin:.2rem 0 .4rem; }
  .verdict ul { margin:.4rem 0 0 1.2rem; font-size:.9rem; }
  .hint { font-size:.85rem; color:var(--muted); }
  em.inf { font-size:.75rem; color:#8a6d1a; font-style:italic;
           background:var(--gold-soft); padding:.05rem .35rem; border-radius:4px; }

  /* ---------- badges correspondances ---------- */
  .badge { display:inline-block; font-size:.73rem; font-weight:700; padding:.13rem .5rem;
           border-radius:999px; color:#fff; white-space:nowrap; }
  .badge.ok { background:#2f855a; }   /* skos:exactMatch */
  .badge.mid { background:#3a5a8c; }  /* skos:closeMatch */
  .badge.rel { background:#b08a2e; }  /* skos:related */
  .badge.same { background:#6b21a8; } /* owl:sameAs */
  .badge.see { background:#64707d; }  /* rdfs:seeAlso */

  ul.ressources { columns:2; font-size:.9rem; margin:.4rem 0 0; padding-left:1.3rem; }
  a { color:var(--accent2); text-decoration:none; }
  a:hover { text-decoration:underline; }

  footer { max-width:1120px; margin:0 auto; padding:.4rem 1rem 2.2rem; font-size:.8rem;
           color:var(--muted); border-top:1px solid var(--border); margin-top:1.5rem; }
  footer .fcard { padding-top:1rem; }

  /* barre de défilement discrète */
  ::-webkit-scrollbar { height:8px; width:8px; }
  ::-webkit-scrollbar-thumb { background:#c3ccd6; border-radius:4px; }
  ::-webkit-scrollbar-thumb:hover { background:#a8b4c0; }
  ::-webkit-scrollbar-track { background:transparent; }
"""


FAVICON = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' "
           "viewBox='0 0 64 64'%3E%3Ccircle cx='32' cy='32' r='30' fill='%231d5c3f'/%3E"
           "%3Ctext x='32' y='43' font-size='32' text-anchor='middle'%3E%F0%9F%8C%BE%3C/text%3E%3C/svg%3E")

NAV_LINKS = [
    ("/explorer", "🧭 Explorateur"),
    ("/", "⌨ Console SPARQL"),
    ("/hassad", "📝 Formulaires hassad"),
    ("/admin", "🛠️ Admin"),
    ("/doc", "📖 Vocabulaire"),
    ("/correspondances", "🔗 Correspondances"),
]


def _page(title, body, active="/"):
    """Page HTML commune. `active` = préfixe de route courante (lien nav surligné)."""
    links = "".join(
        f'<a href="{href}"{" class=\"active\"" if href == active else ""}>{lbl}</a>'
        for href, lbl in NAV_LINKS)
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<link rel="icon" href="{FAVICON}">
<style>{_STYLE}</style>
</head>
<body>
<header>
  <div class="headwrap">
    <h1><span aria-hidden="true">🌾</span> Ontologie « Récolte » <span class="amp">·</span> serveur Linked Data</h1>
    <p>Récolte des céréales en Algérie (hassad.dz) — M2 SII — Aziz AMAYAS &amp; Hamza MELISSA</p>
  </div>
  <nav>
    {links}
    <a href="/ontologie-recolte/recolte.ttl">recolte.ttl</a>
  </nav>
</header>
<main>
{body}
</main>
<footer>
  <div class="fcard">
    Négociation de contenu : <code>Accept: text/turtle</code> sur
    <code>/ontologie-recolte/recolte</code> — endpoint <code>GET/POST /sparql?query=...</code>
    (JSON SPARQL Results, CORS) — graphe : <code>recolte_infere.ttl</code> + soumissions
    <code>recolte_web.ttl</code> (ajouts ÉGALEMENT écrits dans
    <code>recolte.ttl</code> — source de vérité unique).
  </div>
</footer>
</body>
</html>"""


HOME_BODY = """
  <div class="card">
    <label for="q">Requête SPARQL (sur le graphe VIVANT : inférences + soumissions hassad)</label>
    <textarea id="q" spellcheck="false"></textarea>
    <div class="actions">
      <button onclick="runQuery()">Exécuter</button>
      <div class="examples" id="ex"></div>
      <span class="status" id="status"></span>
    </div>
  </div>
  <div class="card">
    <label>Résultats</label>
    <div class="table-wrap" id="results"><em>Saisissez une requête puis cliquez sur « Exécuter ».</em></div>
  </div>
"""

# Requêtes d'exemple de la console SPARQL : les versions canoniques de
# queries/Q1-Q15.rq et Q32.rq + les 16 nouvelles Q37-Q52 (révision « requêtes »
# du 05/12 : machines disponibles, machine affectée par personne, avec/sans
# carte, workflow du parc…) + les gardes ASK. Elles sont définies en
# PYTHON puis injectées dans le script de la page par json.dumps (voir
# home_page) : le littéral JS reste valide quels que soient les sauts de
# ligne, guillemets et accents des requêtes. Correctif du bouton
# « Exécuter » : ces requêtes étaient d'abord écrites en dur dans
# HOME_SCRIPT avec des \n ; Python les convertissait en vrais retours à
# la ligne, les littéraux JS étaient coupés -> SyntaxError -> runQuery
# jamais défini -> le bouton ne faisait rien.
HOME_EXAMPLES = {
    "Q1 Demandes": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>


# Q1 — Demandes de moissonneuse-batteuse avec les machines COMPATIBLES
# SUGGÉRÉES par le raisonneur (chaîne concerneParcelle ∘ cultiveeEn ∘
# compatibleAvec⁻ — souvent PLUSIEURS par demande : 2 moissonneuses par
# espèce ; le choix de l'affectation finale revient à l'administrateur),
# par qui, dans quelle wilaya (chemin parcelle → commune → wilaya), surface.
# CORRECTIF du 06/12 (v2, demande de l'utilisateur) : UNE SEULE LIGNE PAR
# DEMANDE — les machines suggérées sont AGRÉGÉES en LISTE dans la colonne
# ?machines (GROUP_CONCAT + COUNT). Avant, la demande/personne était
# répétée autant de fois qu'il y a de machines compatibles (« tout en
# double »).
SELECT ?demande ?agriculteur ?wilaya ?surface
       (COUNT(?m) AS ?nbMachines)
       (GROUP_CONCAT(?machine ; separator=" + ") AS ?machines) WHERE {
  ?demande a rec:DemandeMoisson ; rec:machineCompatibleSuggeree ?m .
  ?m a rec:MoissonneuseBatteuse ; rec:nomMachine ?machine .
  ?demande rec:faitePar ?a . ?a rec:nom ?agriculteur .
  ?demande rec:superficieHa ?surface .
  ?demande rec:concerneParcelle ?p . ?p rec:situeeDans ?c . ?c rec:dansWilaya ?z .
  ?z rec:nomZone ?wilaya .
}
GROUP BY ?demande ?agriculteur ?wilaya ?surface
ORDER BY ?demande""",
    "Q2 Déclarations (sans carte)": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>


# Q2 — Déclarations de production des agriculteurs SANS carte fellah
# (champ aCarteFellah = faux), avec quantité et wilaya.
SELECT ?declaration ?agriculteur ?quantite ?wilaya WHERE {
  ?declaration a rec:DeclarationProduction .
  ?declaration rec:faitePar ?a .
  ?a rec:aCarteFellah false . ?a rec:nom ?agriculteur .
  ?declaration rec:quantiteEstimeeQx ?quantite .
  ?declaration rec:concerneParcelle ?p . ?p rec:situeeDans ?c . ?c rec:dansWilaya ?z .
  ?z rec:nomZone ?wilaya .
}""",
    "Q3 Parcelles blé dur": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>


# Q3 — Parcelles cultivées en blé dur : commune et wilaya via la chaîne
# spatiale situeeDans → dansWilaya.
SELECT ?parcelle ?commune ?wilaya WHERE {
  ?parcelle rec:cultiveeEn ?cu . ?cu a rec:BleDur .
  ?parcelle rec:situeeDans ?c . ?c rec:nomZone ?commune .
  ?c rec:dansWilaya ?z . ?z rec:nomZone ?wilaya .
}""",
    "Q4 Alignements LOD": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>

# Q4 — Alignements Web sémantique de l'ontologie : skos:exactMatch /
# skos:closeMatch / skos:related vers DBpedia, AGROVOC et Wikidata.
# Chaque URI distante a été vérifiée le 30/11/2026 (existence, libellés fr/en,
# portée — voir CORRESPONDANCES-EXTERNES.md). owl:sameAs (individus wilaya) et
# rdfs:seeAlso (documentaire) sont comptés dans Q33.
# Attendu : 28 lignes — 22 exactMatch (6 DBpedia d'origine + 11 AGROVOC
# + 2 Wikidata + 3 DBpedia machines) + 5 closeMatch (3 AGROVOC + 2 Wikidata)
# + 1 related (récolte, Wikidata).
SELECT ?concept ?type ?ressource WHERE {
  ?concept ?type ?ressource .
  FILTER(?type IN (skos:exactMatch, skos:closeMatch, skos:related))
}
ORDER BY ?concept""",
    "Q5 Fédérée Wikidata": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>


# Q5 — Requête FÉDÉRÉE Wikidata : libellé français de la « récolte » (Q213753).
SELECT ?libelle WHERE {
  SERVICE <https://query.wikidata.org/sparql> {
    <http://www.wikidata.org/entity/Q213753> rdfs:label ?libelle .
    FILTER(LANG(?libelle) = "fr")
  }
}""",
    "Q6 Production par wilaya": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>


# Q6 — Production déclarée par wilaya (agrégation : SUM + COUNT).
SELECT ?wilaya (SUM(?qx) AS ?totalQx) (COUNT(?d) AS ?nbDeclarations) WHERE {
  ?d a rec:DeclarationProduction ; rec:quantiteEstimeeQx ?qx .
  ?d rec:concerneParcelle ?p . ?p rec:situeeDans ?c . ?c rec:dansWilaya ?z .
  ?z rec:nomZone ?wilaya .
} GROUP BY ?wilaya ORDER BY DESC(?totalQx)""",
    "Q7 Machines suggérées (INFÉRÉES)": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>


# Q7 — Machines compatibles SUGGÉRÉES par le RAISONNEUR (aucune
# machineCompatibleSuggeree n'est assertée) : opération, culture de la
# parcelle, LISTE des machines suggérées.
# CORRECTIF du 06/12 (v2) : UNE SEULE LIGNE PAR OPÉRATION — machines
# AGRÉGÉES en LISTE (GROUP_CONCAT + COUNT, même agrégat que Q1/Q26).
SELECT ?operation ?culture
       (COUNT(?m) AS ?nbMachines)
       (GROUP_CONCAT(?machine ; separator=" + ") AS ?machines) WHERE {
  ?operation rec:machineCompatibleSuggeree ?m . ?m rec:nomMachine ?machine .
  ?operation rec:concerneParcelle ?p . ?p rec:cultiveeEn ?cu .
  ?cu rdfs:label ?culture .
}
GROUP BY ?operation ?culture
ORDER BY ?operation""",
    "Q8 Organisme par canal (CCLS/DSA)": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>


# Q8 — Organisme traitant par canal : CCLS/AGRODRIVE pour les demandes,
# DSA pour les déclarations (traiteePar INFÉRÉE par les règles R1/R2).
SELECT ?operation ?canal ?organisme ?typeOrganisme WHERE {
  { ?operation a rec:DemandeMoisson . BIND("demande" AS ?canal) }
  UNION
  { ?operation a rec:DeclarationProduction . BIND("déclaration" AS ?canal) }
  ?operation rec:traiteePar ?o .
  ?o rec:nomOrganisme ?organisme ; a ?typeOrganisme .
  FILTER(?typeOrganisme IN (rec:CCLS, rec:AGRODRIVE, rec:DSA))
} ORDER BY ?canal ?operation""",
    "Q9 Charge par organisme": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>


# Q9 — Charge de travail par organisme : nombre de dossiers et surface
# totale à moissonner (agrégation sur traiteePar).
SELECT ?organisme (COUNT(?op) AS ?nbDossiers) (SUM(?sup) AS ?surfaceTotale) WHERE {
  ?op rec:traiteePar ?o ; rec:superficieHa ?sup .
  ?o rec:nomOrganisme ?organisme .
} GROUP BY ?organisme ORDER BY DESC(?nbDossiers)""",
    "Q10 Répartition par statut": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>


# Q10 — Répartition du workflow : nombre d'opérations par statut de
# traitement (« en attente », « en cours », « traitée », « rejetée »).
SELECT ?statut (COUNT(?op) AS ?nbOperations) WHERE {
  ?op rec:statutTraitement ?statut .
} GROUP BY ?statut ORDER BY DESC(?nbOperations)""",
    "Q11 Demandes par stade": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>


# Q11 — Demandes par stade de maturité du grain (les 4 valeurs du menu
# واقعي : laiteux, pateux, complet, pretRecolte).
SELECT ?stade (COUNT(?d) AS ?nbDemandes) (SUM(?sup) AS ?surface) WHERE {
  ?d a rec:DemandeMoisson ; rec:stadeMaturite ?stade ; rec:superficieHa ?sup .
} GROUP BY ?stade""",
    "Q12 Surface par culture": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>


# Q12 — Surface à moissonner par culture (les 5 espèces du formulaire).
SELECT ?espece (COUNT(?op) AS ?nbOperations) (SUM(?sup) AS ?surfaceTotale) WHERE {
  ?op rec:concerneParcelle ?p . ?p rec:cultiveeEn ?cu .
  ?cu a ?espece . ?espece rdfs:subClassOf rec:Culture .
  FILTER(?espece != rec:Culture)
  ?op rec:superficieHa ?sup .
} GROUP BY ?espece ORDER BY DESC(?surfaceTotale)""",
    "Q13 Flotte et suggestions": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>


# Q13 — La flotte : pour chaque moissonneuse-batteuse, la culture à laquelle
# elle est adaptée et le nombre d'allocations INFÉRÉES par le raisonneur.
SELECT ?machine ?espece (COUNT(?op) AS ?nbAllocations) WHERE {
  ?m a rec:MoissonneuseBatteuse ; rec:nomMachine ?machine ; rec:compatibleAvec ?cu .
  ?cu a ?espece . ?espece rdfs:subClassOf rec:Culture .
  FILTER(?espece != rec:Culture)
  OPTIONAL { ?op rec:machineCompatibleSuggeree ?m }
} GROUP BY ?machine ?espece ORDER BY DESC(?nbAllocations) ?machine""",
    "Q14 Parcelles géolocalisées": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>


# Q14 — Parcelles géolocalisées (GPS OBLIGATOIRE sur toute parcelle) :
# commune, wilaya, latitude, longitude.
SELECT ?parcelle ?commune ?wilaya ?latitude ?longitude WHERE {
  ?p a rec:Parcelle ; rec:latitude ?latitude ; rec:longitude ?longitude .
  ?p rec:situeeDans ?c . ?c rec:nomZone ?commune ; rec:dansWilaya ?z . ?z rec:nomZone ?wilaya .
  BIND(?p AS ?parcelle)
} ORDER BY ?parcelle""",
    "Q15 Bilan par agriculteur": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>


# Q15 — Bilan par agriculteur : statut carte fellah, nombre de démarches,
# surface totale, références de suivi (GROUP_CONCAT).
SELECT ?agriculteur ?prenom ?carte (COUNT(?op) AS ?nbDemarches)
       (SUM(?sup) AS ?surfaceTotale) (GROUP_CONCAT(?ref ; separator=", ") AS ?references) WHERE {
  ?a a rec:Agriculteur ; rec:nom ?agriculteur ; rec:prenom ?prenom ; rec:aCarteFellah ?carte .
  ?op rec:faitePar ?a ; rec:superficieHa ?sup ; rec:referenceSuivi ?ref .
} GROUP BY ?agriculteur ?prenom ?carte ORDER BY DESC(?nbDemarches) ?agriculteur""",
    # --- révision « requêtes » du 05/12 : Q37–Q52, versions canoniques
    # de queries/Q37.rq … Q52.rq, exécutables sur le graphe VIVANT
    # (elles voient donc AUSSI les patchs du back-office : cartes
    # attribuées/révoquées, déclarations converties — cf. Q52). ---
    "Q37 Machines disponibles": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

# Q37 — MACHINES DISPONIBLES : le PARC ACTIF (toute rec:Machine, hors
# machines retirées du parc via le back-office — rec:machineSupprimee — qui
# restent recensées pour l'historique). Pour chaque machine : son TYPE (la
# sous-classe directe de rec:Machine, extraite par STRAFTER), les CULTURES
# COMPATIBLES (GROUP_CONCAT des ESPÈCES distinctes de ses rec:compatibleAvec
# — révision « parc » du 06/12 : TOUTE machine a au moins une culture, axiome
# Machine ⊑ ∃compatibleAvec.Culture), le nombre de cultures individuelles et
# le nombre d'affectations DÉCISION admin (rec:machineAffectee — les seules
# assertées, jamais inférées). INVARIANT (révision du 06/12) : une machine
# n'est affectée qu'à AU PLUS UN dossier — un seul agriculteur à la fois
# (machineAffectee inverse-fonctionnelle) — donc ?nbAffectations ∈ {0, 1} ;
# une machine affectée redevient disponible quand l'ADMINISTRATEUR décide
# de la REPRENDRE (rec:machineReprise, back-office). Les OPTIONAL gardent
# les machines sans affectation (matériel d'appoint, dossiers en attente…).
SELECT ?machine ?type
       (GROUP_CONCAT(DISTINCT ?espece ; separator=" ; ") AS ?culturesCompatibles)
       (COUNT(DISTINCT ?culture) AS ?nbCulturesCompatibles)
       (COUNT(DISTINCT ?dossier) AS ?nbAffectations)
WHERE {
  ?m a rec:Machine ; rec:nomMachine ?machine .
  FILTER NOT EXISTS { ?m rec:machineSupprimee "true"^^xsd:boolean }
  ?m a ?t .
  ?t rdfs:subClassOf rec:Machine .
  FILTER(?t != rec:Machine && isIRI(?t))
  BIND(STRAFTER(STR(?t), "#") AS ?type)
  OPTIONAL {
    ?m rec:compatibleAvec ?culture .
    ?culture a ?cl .
    ?cl rdfs:subClassOf rec:Culture .
    FILTER(?cl != rec:Culture && isIRI(?cl))
    BIND(STRAFTER(STR(?cl), "#") AS ?espece)
  }
  OPTIONAL { ?dossier rec:machineAffectee ?m }
}
GROUP BY ?machine ?type
ORDER BY DESC(?nbCulturesCompatibles) ?machine""",
    "Q38 Machine affectée par personne": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>

# Q38 — MACHINE AFFECTÉE PAR PERSONNE : pour chaque agriculteur, la machine
# DÉCISION de l'administrateur (rec:machineAffectee — ASSERTÉE par le
# back-office /admin/decision, JAMAIS inférée) sur ses demandes de moisson,
# avec la référence de suivi (إشارة مرجعية), le statut du dossier et la date.
# Seules les demandes DÉCIDÉES apparaissent (« en attente »/« en cours » =
# pas encore de décision) ; les déclarations (canal n°2) ne reçoivent
# jamais de machine.
SELECT ?agriculteur ?machine ?reference ?statut ?date
WHERE {
  ?d a rec:DemandeMoisson ;
     rec:faitePar ?a ;
     rec:machineAffectee ?m ;
     rec:referenceSuivi ?reference ;
     rec:statutTraitement ?statut ;
     rec:dateOperation ?date .
  ?a rec:nom ?nom ; rec:prenom ?prenom .
  ?m rec:nomMachine ?machine .
  BIND(CONCAT(?prenom, " ", ?nom) AS ?agriculteur)
}
ORDER BY ?agriculteur ?reference
""",
    "Q39 Agriculteurs sans carte": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

# Q39 — AGRICULTEURS SANS CARTE FELLAH (individus non-titulaires, canal n°2
# « التصريح بالإنتاج ») : double contrôle cohérence — aCarteFellah = faux
# (champ du diagramme cible) ET aucun possedeCarte (garde du T2f : un
# non-titulaire ne peut pas porter de titre). Pour chacun : téléphone, nombre
# de déclarations déposées et quantité totale déclarée (SUM des quintaux).
# Les OPTIONAL gardent les non-titulaires sans démarche (0 déclaration).
SELECT ?agriculteur ?telephone (COUNT(DISTINCT ?declaration) AS ?nbDeclarations)
       (COALESCE(SUM(?quantite), 0) AS ?quantiteTotaleQx)
WHERE {
  ?a a rec:Agriculteur ;
     rec:nom ?nom ;
     rec:prenom ?prenom ;
     rec:aCarteFellah "false"^^xsd:boolean .
  FILTER NOT EXISTS { ?a rec:possedeCarte ?carte }
  OPTIONAL { ?a rec:telephone ?telephone }
  OPTIONAL {
    ?declaration a rec:DeclarationProduction ;
                 rec:faitePar ?a ;
                 rec:quantiteEstimeeQx ?quantite .
  }
  BIND(CONCAT(?prenom, " ", ?nom) AS ?agriculteur)
}
GROUP BY ?agriculteur ?telephone
ORDER BY DESC(?nbDeclarations) ?agriculteur
""",
    "Q40 Agriculteurs avec carte": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

# Q40 — AGRICULTEURS AVEC CARTE FELLAH (individus TITULAIRES, canal n°1
# « طلب حاصدة دراسة ») : le numéro de leur carte (rec:numeroCarte — celui
# que le formulaire n°1 vérifie à la soumission), la date de délivrance et le
# nombre de DEMANDES déposées. Une carte RÉVOQUÉE par l'admin
# (rec:carteRevoquee — révision 05/12) ne compte pas : son lien
# possedeCarte/estPorteePar est coupé du graphe vivant (sur l'ABox canonique
# aucune carte n'est révoquée : la requête liste donc les 16 titulaires).
SELECT ?agriculteur ?numeroCarte ?dateDelivrance (COUNT(DISTINCT ?demande) AS ?nbDemandes)
WHERE {
  ?a a rec:Agriculteur ;
     rec:nom ?nom ;
     rec:prenom ?prenom ;
     rec:possedeCarte ?c .
  ?c rec:numeroCarte ?numeroCarte ;
     rec:dateDelivrance ?dateDelivrance .
  FILTER NOT EXISTS { ?c rec:carteRevoquee "true"^^xsd:boolean }
  OPTIONAL { ?demande a rec:DemandeMoisson ; rec:faitePar ?a }
  BIND(CONCAT(?prenom, " ", ?nom) AS ?agriculteur)
}
GROUP BY ?agriculteur ?numeroCarte ?dateDelivrance
ORDER BY ?numeroCarte
""",
    "Q41 Machines jamais affectées": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

# Q41 — MACHINES DISPONIBLES MAIS JAMAIS AFFECTÉES (machines LIBRES) : le
# parc actif moins celles qui portent au moins une DÉCISION admin
# (rec:machineAffectee). C'est la liste des candidats pour les demandes « en
# attente » / « en cours » — complémentaire de Q20 (machines jamais
# SUGGÉRÉES) : ici une machine peut avoir des suggestions mais aucun
# dossier définitif.
SELECT ?machine ?type
WHERE {
  ?m a rec:Machine ; rec:nomMachine ?machine .
  FILTER NOT EXISTS { ?m rec:machineSupprimee "true"^^xsd:boolean }
  ?m a ?t .
  ?t rdfs:subClassOf rec:Machine .
  FILTER(?t != rec:Machine && isIRI(?t))
  BIND(STRAFTER(STR(?t), "#") AS ?type)
  FILTER NOT EXISTS { ?dossier rec:machineAffectee ?m }
}
ORDER BY ?type ?machine
""",
    "Q42 Dossiers rejetés (motif)": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>

# Q42 — DOSSIERS REJETÉS avec leur MOTIF OBLIGATOIRE (rec:motifRejet —
# saisi par l'organisme traitant au moment du refus, back-office
# /admin/decision) : qui a déposé, par quel CANAL (demande ou déclaration),
# la référence de suivi, le motif et l'organisme INFÉRÉ (règle R1/R2 du
# canal — CCLS/AGRODRIVE pour une demande, DSA pour une déclaration).
SELECT ?reference ?canal ?agriculteur ?motif ?organisme
WHERE {
  ?op rec:statutTraitement "rejetée" ;
      rec:motifRejet ?motif ;
      rec:faitePar ?a ;
      rec:referenceSuivi ?reference .
  ?a rec:nom ?nom ; rec:prenom ?prenom .
  BIND(CONCAT(?prenom, " ", ?nom) AS ?agriculteur)
  { ?op a rec:DemandeMoisson . BIND("demande" AS ?canal) }
  UNION
  { ?op a rec:DeclarationProduction . BIND("déclaration" AS ?canal) }
  OPTIONAL { ?op rec:traiteePar ?o . ?o rec:nomOrganisme ?organisme }
}
ORDER BY ?reference
""",
    "Q43 Statuts par canal": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>

# Q43 — STATUTS PAR CANAL : répartition croisée des dossiers (demande de
# moisson / déclaration de production) par statut du workflow (« en
# attente », « en cours », « traitée », « rejetée »), avec la surface totale
# (SUM) — la vue synthétique du back-office, en une seule requête (le UNION
# matérialise le canal car OperationRecolte est abstraite : toute opération
# est une demande OU une déclaration).
SELECT ?canal ?statut (COUNT(?op) AS ?nbDossiers) (SUM(?sup) AS ?surfaceHa)
WHERE {
  ?op rec:statutTraitement ?statut ; rec:superficieHa ?sup .
  { ?op a rec:DemandeMoisson . BIND("demande de moisson" AS ?canal) }
  UNION
  { ?op a rec:DeclarationProduction . BIND("déclaration de production" AS ?canal) }
}
GROUP BY ?canal ?statut
ORDER BY ?canal ?statut
""",
    "Q44 Déclarations par stade": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>

# Q44 — DÉCLARATIONS par stade de maturité (le MIROIR de Q11 pour le canal
# n°2) : révision du 05/12 — le formulaire n°2 « التصريح بالإنتاج » collecte
# désormais le champ « مرحلة نضج الحبوب » comme le n°1 (stadeMaturite [1..1]
# sur OperationRecolte). Nombre de déclarations et quantité totale déclarée
# (SUM des quintaux) par stade. Ce stade est CONSERVÉ quand l'admin attribue
# une carte au déclarant et convertit sa déclaration en demande
# (rec:declarationConvertie).
SELECT ?stade (COUNT(?d) AS ?nbDeclarations) (SUM(?quantite) AS ?quantiteTotaleQx)
WHERE {
  ?d a rec:DeclarationProduction ;
     rec:stadeMaturite ?stade ;
     rec:quantiteEstimeeQx ?quantite .
}
GROUP BY ?stade
ORDER BY DESC(?nbDeclarations)
""",
    "Q45 Travail par machine affectée": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>

# Q45 — TRAVAIL RÉALISÉ par machine AFFECTÉE : pour chaque machine portant
# au moins une DÉCISION admin (rec:machineAffectee — affectation définitive,
# jamais inférée), le nombre de dossiers traités, la surface totale
# moissonnée (SUM des hectares) et la fenêtre de campagne (première et
# dernière date d'opération, MIN/MAX) — le suivi d'exploitation du parc.
SELECT ?machine (COUNT(?op) AS ?nbDossiers) (SUM(?sup) AS ?surfaceHa)
       (MIN(?date) AS ?premiere) (MAX(?date) AS ?derniere)
WHERE {
  ?op rec:machineAffectee ?m ;
      rec:superficieHa ?sup ;
      rec:dateOperation ?date .
  ?m rec:nomMachine ?machine .
}
GROUP BY ?machine
ORDER BY DESC(?surfaceHa)
""",
    "Q46 Agriculteurs multi-wilayas": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>

# Q46 — AGRICULTEURS PRÉSENTS DANS PLUSIEURS WILAYAS : ceux dont les dossiers
# (demandes et/ou déclarations) couvrent des parcelles situées dans des
# wilayas DIFFÉRENTES (COUNT DISTINCT sur la chaîne concerneParcelle ∘
# situeeDans ∘ dansWilaya, HAVING >= 2, GROUP_CONCAT des wilayas). Utile au
# suivi : un même agriculteur peut relever de DEUX organismes différents
# selon la wilaya de la parcelle (l'affectation se décide dossier par
# dossier).
SELECT ?agriculteur (COUNT(DISTINCT ?wilaya) AS ?nbWilayas)
       (GROUP_CONCAT(DISTINCT ?wilaya ; separator=" ; ") AS ?wilayas)
WHERE {
  ?op rec:faitePar ?a ;
      rec:concerneParcelle ?p .
  ?p rec:situeeDans ?c .
  ?c rec:dansWilaya ?z .
  ?z rec:nomZone ?wilaya .
  ?a rec:nom ?nom ; rec:prenom ?prenom .
  BIND(CONCAT(?prenom, " ", ?nom) AS ?agriculteur)
}
GROUP BY ?agriculteur
HAVING(COUNT(DISTINCT ?wilaya) >= 2)
ORDER BY DESC(?nbWilayas) ?agriculteur
""",
    "Q47 Communes multi-parcelles": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>

# Q47 — COMMUNES avec PLUSIEURS parcelles (GROUP BY + HAVING >= 2) : les
# communes où la plateforme gère plusieurs parcelles, avec leur wilaya
# (chaîne situeeDans → dansWilaya) et le nombre de parcelles — utile pour
# repérer les zones de regroupement logistique des moissonneuses.
SELECT ?commune ?wilaya (COUNT(?p) AS ?nbParcelles)
WHERE {
  ?p a rec:Parcelle ; rec:situeeDans ?c .
  ?c rec:nomZone ?commune ; rec:dansWilaya ?z .
  ?z rec:nomZone ?wilaya .
}
GROUP BY ?commune ?wilaya
HAVING(COUNT(?p) >= 2)
ORDER BY DESC(?nbParcelles) ?commune
""",
    "Q48 Wilayas sans opération": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>

# Q48 — WILAYAS SANS AUCUNE OPÉRATION recensée (couverture NON exploitée) :
# les wilayas officielles (58, codeWilaya 01–58) où aucun dossier n'a été
# déposé — aucune parcelle, donc aucune demande ni déclaration (NOT EXISTS
# sur la chaîne concerneParcelle ∘ situeeDans ∘ dansWilaya). Les organismes
# (DSA + CCLS/AGRODRIVE) y couvrent pourtant la wilaya : c'est le potentiel
# de la plateforme, pas un trou de couverture.
SELECT ?code ?wilaya
WHERE {
  ?z a rec:Wilaya ; rec:nomZone ?wilaya ; rec:codeWilaya ?code .
  FILTER NOT EXISTS {
    ?op rec:concerneParcelle ?p .
    ?p rec:situeeDans ?c .
    ?c rec:dansWilaya ?z .
  }
}
ORDER BY ?code
""",
    "Q49 Opérations par mois": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>

# Q49 — CALENDRIER DE CAMPAGNE : répartition MENSUELLE des opérations
# (fonction MONTH sur dateOperation) — nombre de dossiers et surface totale
# par mois, pour dimensionner le parc avant le pic de moisson.
SELECT ?mois (COUNT(?op) AS ?nbOperations) (SUM(?sup) AS ?surfaceHa)
WHERE {
  ?op a rec:OperationRecolte ;
      rec:dateOperation ?date ;
      rec:superficieHa ?sup .
  BIND(MONTH(?date) AS ?mois)
}
GROUP BY ?mois
ORDER BY ?mois
""",
    "Q50 Bilan workflow par dossier": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>

# Q50 — BILAN WORKFLOW COMPLET par dossier (la « vue back-office ») : pour
# chaque opération — référence de suivi (إشارة مرجعية), CANAL (demande /
# déclaration, matérialisé par UNION car OperationRecolte est abstraite),
# agriculteur, wilaya (chaîne situeeDans → dansWilaya), statut du workflow,
# organisme traitant INFÉRÉ (R1/R2 — jamais saisi) et machine AFFECTÉE
# (DÉCISION admin, vide pour les dossiers en attente / en cours / rejetés
# et pour les déclarations).
SELECT ?reference ?canal ?agriculteur ?wilaya ?statut ?organisme ?machineAffectee
WHERE {
  ?op rec:referenceSuivi ?reference ;
      rec:statutTraitement ?statut ;
      rec:faitePar ?a ;
      rec:concerneParcelle ?p .
  ?a rec:nom ?nom ; rec:prenom ?prenom .
  BIND(CONCAT(?prenom, " ", ?nom) AS ?agriculteur)
  ?p rec:situeeDans ?c .
  ?c rec:dansWilaya ?z .
  ?z rec:nomZone ?wilaya .
  { ?op a rec:DemandeMoisson . BIND("demande" AS ?canal) }
  UNION
  { ?op a rec:DeclarationProduction . BIND("déclaration" AS ?canal) }
  OPTIONAL { ?op rec:traiteePar ?o . ?o rec:nomOrganisme ?organisme }
  OPTIONAL { ?op rec:machineAffectee ?ma . ?ma rec:nomMachine ?machineAffectee }
}
ORDER BY ?canal ?reference
""",
    "Q51 Top machines (affectations)": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

# Q51 — TOP 5 MACHINES par nombre d'affectations (ORDER BY DESC + LIMIT) :
# les machines les plus sollicitées par les DÉCISIONS admin
# (rec:machineAffectee — à distinguer des SUGGESTIONS inférées de Q13/Q24 :
# l'affectation est définitive, la suggestion n'est qu'une proposition du
# raisonneur parmi lesquelles l'admin choisit).
SELECT ?machine ?type (COUNT(?op) AS ?nbAffectations)
WHERE {
  ?op rec:machineAffectee ?m .
  ?m rec:nomMachine ?machine .
  ?m a ?t .
  ?t rdfs:subClassOf rec:Machine .
  FILTER(?t != rec:Machine && isIRI(?t))
  BIND(STRAFTER(STR(?t), "#") AS ?type)
}
GROUP BY ?machine ?type
ORDER BY DESC(?nbAffectations) ?machine
LIMIT 5
""",
    "Q52 Garde canon (VIDE)": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

# Q52 — CONTRÔLE D'INTÉGRITÉ DU CANON (doit rester VIDE sur l'ABox
# canonique) : aucune carte RÉVOQUÉE (rec:carteRevoquee) ni déclaration
# CONVERTIE en demande (rec:declarationConvertie). Ces marqueurs du
# back-office (/admin?profil=cartes, révision 05/12) ne vivent que dans
# recolte_web.ttl — l'endpoint les applique au graphe VIVANT à chaque
# chargement sans jamais réécrire recolte.ttl / recolte_infere.ttl. Cette
# requête reste donc vide ici et se remplit côté console SPARQL de l'endpoint
# après une révocation ou une attribution (cf. tests/test_cartes.py).
SELECT ?individu ?marqueur
WHERE {
  { ?individu rec:carteRevoquee "true"^^xsd:boolean .
    BIND("carte révoquée" AS ?marqueur) }
  UNION
  { ?individu rec:declarationConvertie "true"^^xsd:boolean .
    BIND("déclaration convertie en demande" AS ?marqueur) }
}
""",
    "Conflits carte (ASK)": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

# ASK — Conflit de canal (règles T2a/T2b du diagramme cible) : un agriculteur
# porte-t-il aCarteFellah = vrai ET faux à la fois ?
ASK { ?a rec:aCarteFellah "true"^^xsd:boolean ;
      rec:aCarteFellah "false"^^xsd:boolean }""",
    "Conflit organisme (ASK)": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>

# ASK — Incohérence OWL : un organisme serait-il à la fois CCLS et DSA ?
ASK { ?o a rec:CCLS ; a rec:DSA }""",
    "Q32 Cartes fellah recensées": """PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

# Q32 — CARTES FELLAH RECENSÉES DANS L'ABox : chaque carte avec son
# numéro, son titulaire (nom, prénom, téléphone), la date de délivrance et la
# confirmation aCarteFellah = vrai du titulaire. C'est la requête utilisée à la
# soumission du formulaire n°1 : le numéro saisi doit y figurer avec les MÊMES
# informations que le formulaire (nom, prénom, téléphone) — sinon la carte
# n'est pas reconnue recencée. La sous-reqûete d'unicité (commentée en garde
# Q32b dans le build) vérifie qu'aucun numéro n'est recensé en double.
SELECT ?numeroCarte ?nom ?prenom ?telephone ?dateDelivrance WHERE {
  ?c a rec:Carte ;
     rec:numeroCarte   ?numeroCarte ;
     rec:dateDelivrance ?dateDelivrance ;
     rec:estPorteePar   ?a .
  ?a a rec:Agriculteur ;
     rec:aCarteFellah "true"^^xsd:boolean ;
     rec:nom          ?nom ;
     rec:prenom       ?prenom .
  OPTIONAL { ?a rec:telephone ?telephone }
} ORDER BY ?numeroCarte""",
    "Q32 Vérif. carte (ASK)": """PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>

# Q32 (garde du formulaire n°1) : la carte CF-12-2024-karim est-elle recensée
# dans l'ABox, portée par Karim Hamdi ?
ASK {
  ?c a rec:Carte ; rec:numeroCarte "CF-12-2024-karim" ; rec:estPorteePar ?a .
  ?a rec:nom "Hamdi" ; rec:prenom "Karim"
}""",
}

HOME_SCRIPT = """
const examples = __EXAMPLES_JSON__;
const ex = document.getElementById("ex");
for (const [k,v] of Object.entries(examples)) {
  const a = document.createElement("a"); a.textContent = k;
  a.onclick = () => { document.getElementById("q").value = v; };
  ex.appendChild(a);
}
document.getElementById("q").value = examples["Q1 Demandes"];

async function runQuery() {
  const q = document.getElementById("q").value;
  const status = document.getElementById("status");
  const out = document.getElementById("results");
  status.textContent = "Exécution…";
  out.innerHTML = "";
  try {
    const r = await fetch("/sparql", { method:"POST",
      headers:{"Content-Type":"application/x-www-form-urlencoded"},
      body:"query="+encodeURIComponent(q) });
    const j = await r.json();
    if (j.error) { out.innerHTML = "<span class='ask false'>Erreur : "+j.error+"</span>"; status.textContent=""; return; }
    if ("boolean" in j) {
      out.innerHTML = "<div class='ask "+(j.boolean?"true":"false")+"'>ASK = "+(j.boolean?"vrai":"faux")+"</div>";
      status.textContent = "ASK";
    } else {
      const vars = j.vars || [];
      const rows = j.rows || [];
      function short(cell){
        if(cell && cell.type==="uri"){
          let s=cell.value;
          if(s.startsWith("https://amayas67.github.io/ontologie-recolte/recolte#")) return "rec:"+s.split("#")[1];
          if(s.startsWith("http://dbpedia.org/resource/")) return "dbr:"+s.split("/").pop();
          if(s.startsWith("http://www.wikidata.org/entity/")) return "wd:"+s.split("/").pop();
          return s;
        }
        return cell ? cell.value : "";
      }
      let html = "<table><thead><tr>";
      vars.forEach(v => html += "<th>"+v+"</th>");
      html += "</tr></thead><tbody>";
      rows.forEach(row => {
        html += "<tr>";
        vars.forEach(v => { html += "<td>"+short(row[v])+"</td>"; });
        html += "</tr>";
      });
      html += "</tbody></table>";
      out.innerHTML = html;
      status.textContent = rows.length + " résultat(s)";
    }
  } catch(e) { out.innerHTML = "<span class='ask false'>Échec : "+e+"</span>"; status.textContent=""; }
}
"""


# Pages HTML : / et /hassad rendues avec leur script embarqué.
@app.route("/")
def home_page():
    script = HOME_SCRIPT.replace(
        "__EXAMPLES_JSON__", json.dumps(HOME_EXAMPLES, ensure_ascii=False))
    html = _page("Console SPARQL — Ontologie Récolte", HOME_BODY, active="/")
    html = html.replace("</body>", "<script>" + script + "</script></body>")
    return html


HASSAD_BODY = """
  <p class="hint">Les deux démarches officielles <strong>hassad.dz</strong>, reconstituées
  <strong>fidèlement au site vérifié en direct le 28/11/2026</strong> (titres, champs, unités,
  menus liés et workflow identiques), puis validées en direct : chaque soumission crée ses
  triplets, lance le raisonneur <strong>OWL 2 RL</strong> et est <strong>acceptée</strong>
  (ajoutée au graphe vivant, visible dans la console SPARQL) ou <strong>refusée</strong> si
  l'ontologie devient incohérente. Comme sur le site réel : <strong>aucune case machine, aucune
  case carte, aucun choix d'organisme</strong> — la machine est inférée de la culture, le canal
  choisit le statut carte, le CCLS de la wilaya (sinon AGRODRIVE) étudie le dossier, et une
  <strong>référence de suivi (إشارة مرجعية)</strong> avec le statut « Nouvelle » est renvoyée.</p>

  <div class="grid2">
    <div class="card">
      <h2>طلب حاصدة دراسة — Demande d'étude de moissonneuse</h2>
      <p class="hint">« ليس لديك حاصدة؟ قدّم طلبك لحصاد أرضك وستتكفّل التعاونية (CCLS) أو
      (AGRODRIVE) بدراسة طلبك. » — canal de la <strong>demande directe</strong>
      (règle OWL : réservé aux titulaires de la carte fellah). le titulaire saisit son <strong>رقم البطاقة (numéro de carte fellah)</strong> — le
      raisonneur vérifie qu'elle est <strong>déjà recensée dans l'ABox</strong> (classe
      <code>Carte</code>) avec les <strong>mêmes informations</strong> que le formulaire.</p>
      <div class="grid2">
        <div class="field"><label>اللقب — Nom</label><input id="d1_nom" value="Hamdi"></div>
        <div class="field"><label>الاسم — Prénom</label><input id="d1_prenom" value="Karim"></div>
        <div class="field"><label>رقم الهاتف — Téléphone <i>(مُستحسن)</i></label><input id="d1_tel" value="0663000001"></div>
        <div class="field"><label>رقم البطاقة — Numéro de carte fellah *</label>
          <input id="d1_carte" value="CF-12-2024-karim"></div>
        <div class="field"><label>الولاية — Wilaya *</label>
          <select id="d1_wilaya" onchange="fillCommunes('d1')"><option value="">— اختر الولاية —</option></select></div>
        <div class="field"><label>البلدية — Commune *</label>
          <select id="d1_commune"><option value="">— اختر الولاية أولاً —</option></select></div>
        <div class="field"><label>نوع المحصول — Culture *</label>
          <select id="d1_culture"><option value="">— اختر نوع المحصول —</option>
          <option value="BleDur">قمح صلب</option>
          <option value="BleTendre">قمح لين</option>
          <option value="Orge">شعير</option>
          <option value="Triticale">تريتيكال</option>
          <option value="Avoine">شوفان</option></select></div>
        <div class="field"><label>المساحة المراد حصادها (هكتار) *</label>
          <input id="d1_sup" type="number" min="0" step="0.1" value="40"></div>
        <div class="field"><label>الكمية المقدرة (قنطار) * — quantité estimée</label>
          <input id="d1_qx" type="number" min="0" step="1" value="1120"></div>
        <div class="field"><label>مرحلة نضج الحبوب *</label>
          <select id="d1_stade"><option value="">— اختر المرحلة —</option>
          <option value="laiteux">نضج لبني (laiteux)</option>
          <option value="pateux">نضج عجيني (pateux)</option>
          <option value="complet">نضج كامل (complet)</option>
          <option value="pretRecolte">جاهز للحصاد (pretRecolte)</option></select></div>
        <div class="field"><label>تحديد موقع القطعة الأرضية (إلزامي) — latitude *</label>
          <input id="d1_lat" value="35.166"></div>
        <div class="field"><label>longitude *</label>
          <input id="d1_lng" value="8.034"></div>
      </div>
      <div class="actions">
        <button onclick="send('demande')">إرسال طلب الحاصدة — Envoyer</button>
        <span class="examples"><a onclick="t2like()">Règle T2b : déclarante qui demande → refus</a>
        <a onclick="tCarte()">carte non recensée → refus</a>
        <a onclick="tCarte2()">infos divergentes → refus</a></span>
        <span class="status" id="s1"></span>
      </div>
      <div class="verdict" id="v1"></div>
    </div>

    <div class="card">
      <h2>التصريح بالإنتاج — Déclaration de production</h2>
      <p class="hint">« موجّه للفلاحين غير الحائزين على بطاقة الفلاح الراغبين في بيع محصولهم
      للتعاونية. » — canal de la <strong>déclaration</strong> : aCarteFellah = faux est
      établi par le canal lui-même (règle <code>∀faitePar : aCarteFellah = faux</code>
      du diagramme cible) et le dossier est traité par la <strong>DSA</strong> de la
      wilaya (règle <code>∀traiteePar.DSA</code>) — AUCUNE machine n'est suggérée.
      Le stade de maturité est collecté comme au formulaire n°1 (<strong>révision du
      05/12</strong>) : si l'administrateur attribue plus tard une carte fellah au
      déclarant, sa déclaration sera <strong>convertie en demande</strong> et le stade
      sera conservé.</p>
      <div class="grid2">
        <div class="field"><label>اللقب — Nom</label><input id="d2_nom" value="Boudiaf"></div>
        <div class="field"><label>الاسم — Prénom</label><input id="d2_prenom" value="Yamina"></div>
        <div class="field"><label>رقم الهاتف — Téléphone <i>(مُستحسن)</i></label><input id="d2_tel" value="0664000002"></div>
        <div class="field"><label>الولاية — Wilaya *</label>
          <select id="d2_wilaya" onchange="fillCommunes('d2')"><option value="">— اختر الولاية —</option></select></div>
        <div class="field"><label>البلدية — Commune *</label>
          <select id="d2_commune"><option value="">— اختر الولاية أولاً —</option></select></div>
        <div class="field"><label>نوع المحصول — Culture *</label>
          <select id="d2_culture"><option value="">— اختر نوع المحصول —</option>
          <option value="Orge">شعير</option>
          <option value="BleDur">قمح صلب</option>
          <option value="BleTendre">قمح لين</option>
          <option value="Triticale">تريتيكال</option>
          <option value="Avoine">شوفان</option></select></div>
        <div class="field"><label>المساحة (هكتار) *</label>
          <input id="d2_sup" type="number" min="0" step="0.1" value="25"></div>
        <div class="field"><label>الكمية المُقدّرة (قنطار) *</label>
          <input id="d2_qx" type="number" min="0" step="1" value="300"></div>
        <div class="field"><label>مرحلة نضج الحبوب *</label>
          <select id="d2_stade"><option value="">— اختر المرحلة —</option>
          <option value="laiteux">نضج لبني (laiteux)</option>
          <option value="pateux">نضج عجيني (pateux)</option>
          <option value="complet">نضج كامل (complet)</option>
          <option value="pretRecolte">جاهز للحصاد (pretRecolte)</option></select></div>
        <div class="field"><label>تحديد موقع القطعة الأرضية (إلزامي) — latitude *</label>
          <input id="d2_lat" value="35.424"></div>
        <div class="field"><label>longitude *</label>
          <input id="d2_lng" value="7.881"></div>
      </div>
      <div class="actions">
        <button onclick="send('declaration')">إرسال التصريح — Envoyer</button>
        <span class="examples"><a onclick="t2()">Règle T2a : demandeur qui déclare → refus</a></span>
        <span class="status" id="s2"></span>
      </div>
      <div class="verdict" id="v2"></div>
    </div>
  </div>
"""

HASSAD_SCRIPT = """
// Menus « الولاية / البلدية » liés, comme sur hassad.dz : les 58 wilayas
// officielles et leurs 1541 communes — DONNÉES RÉELLES du site (API
// /api/wilayas et /api/wilayas/{code}/communes, relevées le 03/12/2026).
// Le menu wilaya envoie le CODE administratif (comme le site : w.code) et
// le menu commune propose les communes de la wilaya choisie, dans l'ordre
// du site réel, avec leur nom officiel arabe.
const GEO = __GEO_JSON__;
for (const [code, ar, fr] of GEO.wilayas) {
  d1_wilaya.insertAdjacentHTML("beforeend", `<option value="${code}">${code} — ${ar} (${fr})</option>`);
  d2_wilaya.insertAdjacentHTML("beforeend", `<option value="${code}">${code} — ${ar} (${fr})</option>`);
}
function fillCommunes(pre){
  const w = document.getElementById(pre+"_wilaya").value;
  const sel = document.getElementById(pre+"_commune");
  sel.innerHTML = "<option value=''>— اختر البلدية —</option>";
  (GEO.communes[w] || []).forEach(n =>
    sel.insertAdjacentHTML("beforeend", `<option value="${n}">${n}</option>`));
}
// Scénarios du DIAGRAMME CIBLE en valeurs par défaut :
// d1 = karim (carte, 40 ha de blé dur à Bir El Ater — Tébessa 12) ;
// d2 = yamina (sans carte, 300 qx d'orge à El Hammamet).
d1_prenom.value="Karim"; d1_nom.value="Hamdi"; d1_tel.value="0663000001";
d1_wilaya.value = "12"; fillCommunes("d1"); d1_commune.value = "بئر العاتر";
d1_culture.value = "BleDur"; d1_sup.value = 40; d1_stade.value = "pretRecolte";
d1_qx.value = 1120;   // 40 ha de blé dur ≈ 28 qx/ha (révision 07/12)
d1_lat.value = "35.166"; d1_lng.value = "8.034";
d2_prenom.value="Yamina"; d2_nom.value="Boudiaf"; d2_tel.value="0664000002";
d2_wilaya.value = "12"; fillCommunes("d2"); d2_commune.value = "الحمامات";
d2_culture.value = "Orge"; d2_sup.value = 25; d2_qx.value = 300;
// (révision 05/12) stade de maturité du formulaire n°2 — « complet » comme
// l'ABox (declaration1) : la déclaration convertie en demande le conserve.
d2_stade.value = "complet";
d2_lat.value = "35.424"; d2_lng.value = "7.881";

function t2(){ // RÈGLE T2a : karim (demandeur, carte=vrai) déclare aussi →
               // ∀faitePar matérialise aCarteFellah=faux → clash booléen → refus
  d2_prenom.value="Karim"; d2_nom.value="Hamdi"; d2_wilaya.value="12"; fillCommunes("d2");
  d2_commune.value = "الحمامات"; d2_culture.value = "Orge"; d2_sup.value=3.0; d2_qx.value=60;
  d2_stade.value = "complet"; }
function t2like(){ // RÈGLE T2b : yamina (déclarante, carte=faux) demande aussi →
                   // ∀faitePar matérialise aCarteFellah=vrai → clash → refus
  d1_prenom.value="Yamina"; d1_nom.value="Boudiaf"; d1_tel.value="0664000002"; }
function tCarte(){ // VÉRIFICATION DE LA CARTE (classe Carte) :
                   // numéro NON RECENSÉ dans l'ABox → le raisonneur refuse ;
                   // les informations divergentes sont aussi refusées (tCarte2).
  d1_prenom.value="Karim"; d1_nom.value="Hamdi"; d1_tel.value="0663000001";
  d1_carte.value="CF-12-2024-INCONNU"; }
function tCarte2(){ // carte recensée MAIS informations divergentes :
                    // le numéro de karim avec un autre nom → refus.
  d1_prenom.value="Ali"; d1_nom.value="Hamdi"; d1_tel.value="0663000001";
  d1_carte.value="CF-12-2024-karim"; }

function render(target, j){
  const ok = j.verdict === "ACCEPTE";
  let h = "<div class='ask "+(ok?"true":"false")+"'>"+(ok?"✅ ACCEPTÉ":"⛔ REFUSÉ")+"</div>";
  if(ok && j.referenceSuivi)
    h += "<p><strong>🎟️ الإشارة المرجعية — Référence de suivi : "+j.referenceSuivi+
         "</strong> <span class='hint'>(statut initial : "+j.statutTraitement+" / جديد)</span></p>";
  h += "<p>"+j.motif+"</p>";
  if(j.machinesCompatiblesSuggerees && j.machinesCompatiblesSuggerees.machines
     && j.machinesCompatiblesSuggerees.machines.length)
    h += "<p><strong>🚜 Machines compatibles suggérées ("+j.machinesCompatiblesSuggerees.nb+
         ") : "+j.machinesCompatiblesSuggerees.machines.map(m=>m.nom).join(" + ")+
         "</strong><br><span class='hint'>"+j.machinesCompatiblesSuggerees.source+
         "</span></p>";
  else if(j.machineCompatibleSuggeree && j.machineCompatibleSuggeree.nom)
    h += "<p><strong>🚜 Machine compatible suggérée : "+j.machineCompatibleSuggeree.nom+
         "</strong><br><span class='hint'>"+j.machineCompatibleSuggeree.source+"</span></p>";
  if(j.wilaya) h += "<p class='hint'>📍 Wilaya : <strong>"+j.wilaya.nom+(j.wilaya.nomAr ? " ("+j.wilaya.nomAr+")" : "")+
    "</strong> ("+j.wilaya.source+") — Commune : <strong>"+j.commune.nom+
    (j.commune.labelABox ? " — "+j.commune.labelABox+
      (j.commune.nomABox && j.commune.nomABox!==j.commune.nom ? " (commune recensée dans l'ABox : "+j.commune.nomABox+")" : " (commune recensée dans l'ABox)")
     : (j.commune.nomABox && j.commune.nomABox!==j.commune.nom ? " ("+j.commune.nomABox+" — commune recensée dans l'ABox)" : ""))+
    "</strong> ("+j.commune.source+")</p>";
  if(j.carte) h += "<p class='hint'>🎫 Carte fellah : <strong>"+j.carte.numero+"</strong> — "+
    j.carte.statut+(j.carte.titulaire ? " (titulaire recensé : "+j.carte.titulaire+")" : "")+
    " <span class='hint'>(classe rec:Carte de l'ABox)</span></p>";
  if(j.uri) h += "<p class='hint'>URI : <code>"+j.uri+"</code></p>";
  if(j.inferences && j.inferences.length){
    h += "<strong>Ce que le raisonneur a déduit :</strong><ul>";
    j.inferences.forEach(i => h += "<li>"+i+"</li>");
    h += "</ul>";
  }
  if(j.tripletsAssertes) h += "<p class='hint'>Triplets assertés ajoutés : "+j.tripletsAssertes+
     " — graphe vivant : "+j.totalTriplets+" triplets. "+(j.note||"")+"</p>";
  if(j.typesAgriculteur) h += "<p class='hint'>Types de l'agriculteur : "+j.typesAgriculteur.join(", ")+"</p>";
  target.innerHTML = h;
}

async function send(kind){
  const b = {};
  if(kind === "demande"){
    b.prenom=d1_prenom.value; b.nom=d1_nom.value; b.wilaya=d1_wilaya.value;
    b.commune=d1_commune.value; b.culture=d1_culture.value; b.superficie=d1_sup.value;
    b.stade=d1_stade.value; b.telephone=d1_tel.value;
    b.numeroCarte=d1_carte.value;   // رقم البطاقة — vérifiée par le raisonneur
    b.quantite=d1_qx.value;         // الكمية المقدرة — révision 07/12
    b.gps={lat:d1_lat.value.trim(), lng:d1_lng.value.trim()};
    if(!b.gps.lat || !b.gps.lng){   // GPS OBLIGATOIRE (révision demandée)
      v1.innerHTML="<span class='ask false'>⛔ تحديد موقع القطعة الأرضية مطلوب — "+
        "la localisation GPS (latitude ET longitude) de la parcelle est obligatoire.</span>";
      return;
    }
    s1.textContent="Envoi…"; v1.innerHTML="";
    try {
      const r = await fetch("/hassad/demande", {method:"POST",
        headers:{"Content-Type":"application/json"}, body:JSON.stringify(b)});
      render(v1, await r.json()); s1.textContent="";
    } catch(e){ v1.innerHTML="<span class='ask false'>Échec : "+e+"</span>"; s1.textContent=""; }
  } else {
    b.prenom=d2_prenom.value; b.nom=d2_nom.value; b.quantite=d2_qx.value;
    b.wilaya=d2_wilaya.value; b.commune=d2_commune.value; b.culture=d2_culture.value;
    b.superficie=d2_sup.value; b.telephone=d2_tel.value;
    b.stade=d2_stade.value;   // مرحلة نضج الحبوب — révision 05/12
    b.gps={lat:d2_lat.value.trim(), lng:d2_lng.value.trim()};
    if(!b.gps.lat || !b.gps.lng){   // GPS OBLIGATOIRE (révision demandée)
      v2.innerHTML="<span class='ask false'>⛔ تحديد موقع القطعة الأرضية مطلوب — "+
        "la localisation GPS (latitude ET longitude) de la parcelle est obligatoire.</span>";
      return;
    }
    s2.textContent="Envoi…"; v2.innerHTML="";
    try {
      const r = await fetch("/hassad/declaration", {method:"POST",
        headers:{"Content-Type":"application/json"}, body:JSON.stringify(b)});
      render(v2, await r.json()); s2.textContent="";
    } catch(e){ v2.innerHTML="<span class='ask false'>Échec : "+e+"</span>"; s2.textContent=""; }
  }
}
"""


@app.route("/hassad")
def hassad():
    script = HASSAD_SCRIPT.replace(
        "__GEO_JSON__", json.dumps(HASSAD_GEO, ensure_ascii=False))
    html = _page("Formulaires hassad — Ontologie Récolte", HASSAD_BODY, active="/hassad")
    html = html.replace("</body>", "<script>" + script + "</script></body>")
    return html





# -----------------------------------------------------------------------------
# Back-office admin — pages HTML (login, choix du profil, dossiers, machines)
# -----------------------------------------------------------------------------
ADMIN_STYLE = """
  /* ---------- admin ---------- */
  .login-card { max-width:26rem; margin:3rem auto; background:#fff;
    border:1px solid var(--border); border-radius:14px; box-shadow:var(--shadow);
    padding:2rem 2.2rem; }
  .login-card h2 { margin:.2rem 0 1.4rem; font-size:1.25rem; }
  .login-card label { display:block; font-size:.8rem; font-weight:600;
    color:var(--muted); margin:.9rem 0 .3rem; }
  .login-card input { width:100%; box-sizing:border-box; border:1px solid var(--border);
    border-radius:9px; padding:.6rem .8rem; font-size:1rem; }
  .login-err { color:#b91c1c; font-size:.85rem; min-height:1.2rem; margin-top:.6rem; }
  .admin-head { display:flex; flex-wrap:wrap; gap:.6rem; align-items:center;
    justify-content:space-between; margin-bottom:1rem; }
  .admin-head .who { display:inline-flex; align-items:center; gap:.5rem;
    background:var(--accent-soft); border:1px solid var(--accent2);
    color:var(--accent); border-radius:999px; padding:.35rem .9rem;
    font-weight:700; font-size:.9rem; }
  .admin-head a.logout { font-size:.85rem; color:var(--muted); text-decoration:none;
    border:1px solid var(--border); background:#fff; border-radius:999px;
    padding:.35rem .9rem; }
  .org-grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(230px,1fr));
    gap:.6rem; margin:1rem 0; }
  .org-card { display:block; background:#fff; border:1px solid var(--border);
    border-radius:12px; padding:.8rem 1rem; text-decoration:none; color:var(--fg);
    transition:all .13s ease; }
  .org-card:hover { border-color:var(--accent2); box-shadow:var(--shadow);
    transform:translateY(-1px); }
  .org-card .t { font-weight:700; font-size:.93rem; }
  .org-card .badge { float:right; font-size:.7rem; font-weight:700;
    border-radius:999px; padding:.15rem .55rem; }
  .org-card .w { color:var(--muted); font-size:.78rem; margin-top:.25rem; }
  .b-ccls .badge { background:#e9f3ee; color:#1d5c3f; }
  .b-dsa .badge { background:#eef2fb; color:#1e429f; }
  .b-agrodrive .badge { background:#fdf3e0; color:#92600a; }
  .b-maintenance .badge { background:#fbeaea; color:#b91c1c; }
  .maint-entry { display:block; background:#fff; border:1px dashed var(--accent2);
    border-radius:12px; padding:1rem 1.2rem; text-decoration:none; color:var(--accent);
    font-weight:700; margin:1rem 0; transition:all .13s ease; }
  .maint-entry:hover { background:var(--accent-soft); }
  .maint-entry .sub { display:block; color:var(--muted); font-weight:400;
    font-size:.82rem; margin-top:.3rem; }
  table.dossiers { width:100%; border-collapse:collapse; background:#fff;
    border:1px solid var(--border); border-radius:12px; overflow:hidden;
    font-size:.88rem; }
  /* menu de choix parmi les machines compatibles suggérées (décision admin) */
  table.dossiers select.mach-select { width:100%; max-width:15rem; padding:.35rem .45rem;
    border:1px solid var(--border-strong); border-radius:8px; font-size:.82rem;
    background:#fff; }
  table.dossiers th { text-align:left; background:var(--accent); color:#fff;
    padding:.55rem .7rem; font-size:.78rem; letter-spacing:.02em; }
  table.dossiers td { padding:.55rem .7rem; border-top:1px solid var(--border);
    vertical-align:top; }
  .st { display:inline-block; border-radius:999px; padding:.14rem .6rem;
    font-size:.74rem; font-weight:700; }
  .st-attente { background:#fdf3e0; color:#92600a; }
  .st-cours { background:#eef2fb; color:#1e429f; }
  .st-traitee { background:#e9f3ee; color:#1d5c3f; }
  .st-rejetee { background:#fbeaea; color:#b91c1c; }
  .motif { color:#b91c1c; font-size:.78rem; font-style:italic; }
  .act { display:flex; flex-wrap:wrap; gap:.35rem; align-items:center; }
  .act input[type=text] { border:1px solid var(--border); border-radius:8px;
    padding:.3rem .5rem; font-size:.8rem; width:11rem; }
  .b-ok, .b-no { border:0; border-radius:8px; padding:.32rem .8rem;
    font-weight:700; font-size:.8rem; cursor:pointer; }
  .b-ok { background:var(--accent2); color:#fff; }
  .b-ok:hover { background:var(--accent); }
  .b-no { background:#fff; color:#b91c1c; border:1px solid #e5a3a3; }
  .b-no:hover { background:#fbeaea; }
  .hint-mini { color:var(--muted); font-size:.76rem; }
  .machines-box { background:#fff; border:1px solid var(--border);
    border-radius:12px; padding:1.2rem; margin:1rem 0; }
  .machines-box h3 { margin:.2rem 0 .8rem; font-size:1.05rem; }
  .checks { display:flex; flex-wrap:wrap; gap:.5rem; margin:.4rem 0 .8rem; }
  .checks label { display:inline-flex; align-items:center; gap:.35rem;
    background:#fff; border:1px solid var(--border); border-radius:999px;
    padding:.3rem .8rem; font-size:.85rem; cursor:pointer; }
  .checks label:hover { border-color:var(--accent2); }
  .checks input { accent-color:var(--accent2); }
  .add-form input[type=text], .add-form select { border:1px solid var(--border);
    border-radius:9px; padding:.55rem .7rem; font-size:.95rem; }
  @media (max-width:640px){ .act input[type=text]{ width:100%; }
    table.dossiers { font-size:.8rem; } .login-card{ margin:1rem; } }
"""

ADMIN_LOGIN_BODY = ""   # plus de formulaire : accès libre (voir /admin)


def _admin_choix_body():
    """Écran 2 : quel profil endosser — un organisme, les cartes ou la
    maintenance ?"""
    cards = []
    entry_cartes = ('<a class="maint-entry" href="/admin?profil=cartes">🎫 '
                    'Section cartes fellah — recensement'
                    '<span class="sub">Ajouter ou attribuer une carte (les '
                    'déclarations du bénéficiaire deviennent des demandes), '
                    'voir les cartes recensées et révoquer un titre.</span></a>')
    cards.append(entry_cartes)
    entry = ('<a class="maint-entry" href="/admin?profil=maintenance">🧰 '
             'Section maintenance — parc machines'
             '<span class="sub">Ajouter une machine (avec ses compatibilités '
             'culture) ou en retirer une du parc.</span></a>')
    cards.append(entry)
    grid = ['<div class="org-grid">']
    for o in _admin_orgs():
        cls = {"CCLS": "b-ccls", "DSA": "b-dsa",
               "AGRODRIVE": "b-agrodrive"}.get(o["type"], "b-ccls")
        # UN PROFIL PAR WILAYA COUVERTE : chaque carte affiche SA wilaya
        # (AGRODRIVE → 22 cartes « AGRODRIVE — <wilaya> », une par wilaya).
        grid.append(
            f'<a class="org-card {cls}" href="/admin?profil={o["id"]}">'
            f'<span class="badge">{o["type"]}</span>'
            f'<span class="t">{o["nom"]}</span>'
            f'<div class="w">{o["wilayaNom"]}</div></a>')
    grid.append("</div>")
    who = ('<div class="admin-head"><span class="who">🔓 Accès libre — '
           'back-office</span></div>')
    return (who + '<h2>Choisissez votre profil</h2>'
            '<p class="hint">Les organismes traitent les dossiers de leur '
            'wilaya (relation <code>rec:couvreWilaya</code> — les dossiers '
            'listés sont ceux que le raisonneur leur a inférés via '
            '<code>rec:traiteePar</code>, règles R1/R2 du diagramme cible).</p>'
            + "".join(cards) + "".join(grid))


def _admin_org_body(org):
    """Dashboard d'un profil organisme : les dossiers de SA wilaya + décisions.
    (un profil AGRODRIVE par wilaya : le dashboard ne liste que la wilaya
    du profil — filtrage côté serveur dans _admin_dossiers)."""
    multi = org["nbWilayas"] > 1
    who = (f'<div class="admin-head"><span class="who">🔓 {org["type"]} — '
           f'{org["nom"]}</span>'
           f'<a href="/admin">⟲ changer de profil</a></div>')
    couverture = (f'Wilaya couverte : <strong>{org["wilayaNom"]}</strong>'
                  + (f' (AGRODRIVE opère aussi dans {org["nbWilayas"] - 1} autre(s) '
                     f'wilaya(s) — un profil par wilaya, voir « changer de profil »)'
                     if multi else ''))
    return f"""
  {who}
  <h2>Dossiers traités par {org["nom"]}</h2>
  <p class="hint">{couverture} — {org["type"]}.
  Pour chaque demande, le raisonneur suggère les machines COMPATIBLES avec la
  culture de la parcelle (souvent plusieurs — <code>rec:machineCompatibleSuggeree</code>
  inférée) : le menu n'affiche QU'elles. C'est à l'administrateur de choisir
  laquelle AFFECTER (<code>rec:machineAffectee</code>, décision ASSERTÉE) ou de
  REJETER le dossier avec un <strong>motif</strong> obligatoire
  (<code>rec:motifRejet</code>). Les décisions sont persistées dans
  <code>recolte_web.ttl</code> (miroirées dans <code>recolte.ttl</code>)
  et interrogeables via /sparql.</p>
  <p class="hint" id="d-count">Chargement…</p>
  <div id="d-list"></div>
  <script id="org-data" type="application/json">{json.dumps(org["id"])}</script>
"""


def _admin_maintenance_body():
    """Section maintenance : parc machines — ajout (compatibilités culture
    en cases à cocher) et suppression logique."""
    who = ('<div class="admin-head"><span class="who">🔓 🧰 Section '
           'maintenance</span>'
           '<a href="/admin">⟲ changer de profil</a></div>')
    return f"""
  {who}
  <h2>Parc machines — maintenance</h2>
  <p class="hint">Une machine retirée est marquée
  <code>rec:machineSupprimee = true</code> : typée <code>MachineSupprimee</code>
  (classe disjointe de <code>Machine</code>) par le raisonneur, elle n'est
  plus suggérée par la chaîne <code>machineCompatibleSuggeree</code> — les triplets de
  l'ABox canonique ne sont jamais réécrits.</p>
  <div class="machines-box add-form">
    <h3>➕ Ajouter une machine</h3>
    <p style="margin:.2rem 0 .5rem">
      <input type="text" id="m-nom" placeholder="Nom (ex. Case IH Axial 7130)" style="width:16rem">
      <select id="m-type"></select>
    </p>
    <p class="hint" style="margin:.1rem 0 .2rem">Compatibilité avec les cultures
    (cases à cocher — <strong>au moins une OBLIGATOIRE</strong>, axiome
    Machine ⊑ ∃compatibleAvec.Culture ; moissonneuse →
    <code>rec:moissonCompatibleAvec</code>, autre engin →
    <code>rec:compatibleAvec</code>) :</p>
    <div class="checks" id="m-cultures"></div>
    <p class="hint" id="m-add-err" style="color:#b91c1c"></p>
    <button class="btn" onclick="addMachine()">Ajouter au parc</button>
  </div>
  <div class="machines-box">
    <h3>🚜 En cours d'utilisation <span class="hint-mini" id="m-occ-count"></span></h3>
    <p class="hint">Machines AFFECTÉES (rec:machineAffectee) à leur
    agriculteur associé — une machine ne sert qu'<strong>un seul
    agriculteur à la fois</strong> (propriété inverse-fonctionnelle). C'est
    <strong>l'ADMINISTRATEUR qui décide de REPRENDRE</strong> une machine
    (<code>rec:machineReprise = true</code>) : l'affectation est coupée du
    graphe vivant et la machine redevient <strong>disponible</strong> pour
    un autre dossier.</p>
    <div id="m-occ-list">Chargement…</div>
  </div>
  <div class="machines-box">
    <h3>✅ Parc disponible <span class="hint-mini" id="m-count"></span></h3>
    <div id="m-list">Chargement…</div>
  </div>
"""


def _admin_cartes_body():
    """Section cartes fellah (révision du 05/12) : AJOUTER/ATTRIBUER une carte
    (les déclarations du bénéficiaire sont converties en demandes), VOIR les
    cartes recensées (base ABox + web) et RÉVOQUER un titre."""
    who = ('<div class="admin-head"><span class="who">🔓 🎫 Section cartes '
           'fellah</span>'
           '<a href="/admin">⟲ changer de profil</a></div>')
    wilaya_opts = "".join(
        f'<option value="{code}"{" selected" if code == "12" else ""}>'
        f'{code} — {fr}</option>'
        for code, (fr, _ar) in sorted(WILAYAS_DZ.items()))
    return f"""
  {who}
  <h2>Cartes fellah — recensement, attribution et révocation</h2>
  <p class="hint">Trois gestes d'administration du titre <strong>بطاقة الفلاح</strong> :
  <strong>ajouter/attribuer</strong> une carte (le numéro <code>rec:numeroCarte</code>
  est généré au format CF-&lt;wilaya&gt;-&lt;année&gt;-&lt;nom&gt; si le champ est laissé vide) ;
  <strong>voir</strong> les cartes recensées (ABox canonique + web) ; <strong>révoquer</strong>
  un titre (<code>rec:carteRevoquee = true</code> → typée <code>CarteRevoquee</code>,
  le lien <code>possedeCarte</code>/<code>estPorteePar</code> est coupé dans le graphe
  vivant et le formulaire n°1 REFUSE ce numéro). Si le bénéficiaire avait fait des
  <strong>déclarations sans carte</strong>, elles sont <strong>CONVERTIES en demandes</strong>
  (<code>rec:declarationConvertie</code>) : <code>aCarteFellah</code> passe à vrai, la
  quantité disparaît (canal n°1), le stade de maturité collecté depuis la révision est
  conservé, et le raisonneur ré-infère l'organisme (R1 : CCLS/AGRODRIVE de la wilaya au
  lieu de la DSA) et les machines compatibles suggérées. Tout est persisté dans
  <code>recolte_web.ttl</code> et MIROIRÉ dans <code>recolte.ttl</code>
  (l'ABox du fichier reflète les ajouts de l'endpoint) ;
  <code>recolte_infere.ttl</code> reste la fermeture canonique.</p>
  <div class="machines-box add-form">
    <h3>➕ Ajouter / attribuer une carte</h3>
    <p class="hint" style="margin:.1rem 0 .4rem">Si le titulaire existe déjà
    (même nom + prénom), la carte lui est <strong>attribuée</strong> — sinon un
    nouvel agriculteur est recensé. Un déclarant existant voit ses déclarations
    converties en demandes.</p>
    <p style="margin:.2rem 0 .5rem">
      <input type="text" id="c-prenom" placeholder="Prénom (ex. Yamina)" style="width:10rem">
      <input type="text" id="c-nom" placeholder="Nom (ex. Boudiaf)" style="width:10rem">
      <input type="text" id="c-tel" placeholder="Téléphone (05/06/07…)" style="width:10rem">
      <select id="c-wilaya">{wilaya_opts}</select>
    </p>
    <p style="margin:.2rem 0 .5rem">
      <input type="text" id="c-numero" placeholder="N° (CF-12-2026-… — auto si vide)" style="width:14rem">
      <input type="date" id="c-date" value="{date.today().isoformat()}" style="width:10rem">
    </p>
    <p class="hint" id="c-add-err" style="color:#b91c1c;min-height:1.2rem"></p>
    <button class="btn" onclick="addCarte()">Attribuer la carte</button>
  </div>
  <div class="machines-box">
    <h3>🎫 Cartes recensées <span class="hint-mini" id="c-count"></span></h3>
    <div id="c-list">Chargement…</div>
  </div>
"""


ADMIN_SCRIPT = """
// ==== Back-office admin (accès libre) : dossiers + machines + cartes ========
const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g,
  c => ({"&":"&amp;","<":"&lt;",">":"&gt;","'":"&#39;"}[c]));

function stBadge(st){
  const cls = {"en attente":"st-attente","en cours":"st-cours",
               "traitée":"st-traitee","rejetée":"st-rejetee"}[st] || "st-attente";
  return "<span class='st "+cls+"'>"+esc(st)+"</span>";
}

// ---------- dossiers d'un organisme ------------------------------------------
async function loadDossiers(){
  const org = JSON.parse(document.getElementById("org-data").textContent);
  const list = document.getElementById("d-list");
  try {
    const r = await fetch("/admin/dossiers/"+encodeURIComponent(org));
    const j = await r.json();
    if (!j.ok) { list.innerHTML = "<p class='hint'>"+esc(j.erreur)+"</p>"; return; }
    const d = j.dossiers;
    document.getElementById("d-count").textContent =
      d.length + " dossier(s) — " + d.filter(x=>x.statut==="en attente").length +
      " en attente, " + d.filter(x=>x.statut==="rejetée").length + " rejeté(s)";
    if (!d.length) { list.innerHTML = "<p class='hint'>Aucun dossier inféré pour "
      + "cet organisme (règles R1/R2 : aucun dossier dans ses wilayas).</p>"; return; }
    let h = "<table class='dossiers'><thead><tr><th>Réf.</th><th>Canal</th>"
      + "<th>Agriculteur</th><th>Parcelle (commune — wilaya)</th><th>Culture</th>"
      + "<th>Machines compatibles (INFÉRÉES)</th><th>Statut</th><th>Décision</th></tr></thead><tbody>";
    for (const x of d){
      // Machines proposées à l'affectation : le raisonneur suggère les
      // machines COMPATIBLES (chaîne concerneParcelle ∘ cultiveeEn ∘
      // compatibleAvec⁻), l'endpoint n'envoie QUE celles qui sont en plus
      // DISPONIBLES (non affectées à un autre dossier — une machine = un
      // seul agriculteur à la fois) : le menu de décision ne contient
      // QUE ces machines.
      let cellMach = "—";
      if (x.machinesSuggerees && x.machinesSuggerees.length){
        cellMach = "<select id='sel-"+esc(x.id)+"' class='mach-select'>";
        for (const m of x.machinesSuggerees)
          cellMach += "<option value='"+esc(m.uri)+"'>"+esc(m.nom)+" — "+esc(m.type)+"</option>";
        cellMach += "</select><div class='hint-mini'>"
          + x.machinesSuggerees.length + " machine(s) compatible(s) ET "
          + "disponible(s) — inférées, choix de l'admin</div>";
      } else if (x.machineInferree) {
        cellMach = "<div class='hint-mini'>⛔ aucune machine compatible "
          + "DISPONIBLE (toutes occupées) — reprenez-en une via la "
          + "maintenance ou rejetez</div>";
      }
      if (x.machinesOccupees)
        cellMach += "<div class='hint-mini'>⚠ "+x.machinesOccupees
          + " machine(s) compatible(s) OCCUPÉE(S) — non proposée(s) à "
          + "l'affectation</div>";
      if (x.machineAffectee)
        cellMach += "<div class='hint-mini'>✅ affectée : <strong>"
          + esc(x.machineAffectee)+"</strong> (décision admin)</div>";
      h += "<tr><td><code>"+esc(x.reference)+"</code><div class='hint-mini'>"
        + esc(x.date)+"</div></td><td>"+esc(x.canal)+"</td><td>"+esc(x.agriculteur)
        + "</td><td>"+esc(x.commune)+"<div class='hint-mini'>"+esc(x.wilaya)
        + "</div></td><td>"+esc(x.culture)+"<div class='hint-mini'>"
        + esc(x.superficie)+" ha</div></td><td>"+cellMach
        + "</td><td>"+stBadge(x.statut)
        + (x.motifRejet ? "<div class='motif'>« "+esc(x.motifRejet)+" »</div>" : "")
        + "</td><td class='act'>"
        + "<input type=text id='mot-"+esc(x.id)+"' placeholder='Motif (si rejet)'>"
        + "<button class='b-ok' data-uri='"+esc(x.uri)+"' data-dec='accepter' data-sel='sel-"+esc(x.id)+"'>✓ Accepter + affecter</button>"
        + "<button class='b-no' data-uri='"+esc(x.uri)+"' data-dec='rejeter' data-mot='mot-"+esc(x.id)+"'>✗ Rejeter</button>"
        + "</td></tr>";
    }
    list.innerHTML = h + "</tbody></table>";
  } catch(e){
    list.innerHTML = "<p class='hint'>Erreur : "+esc(e.message)+"</p>";
  }
}

async function decide(uri, decision, motif, machine){
  try {
    const r = await fetch("/admin/decision", {method:"POST",
      headers:{"Content-Type":"application/json"},
      body: JSON.stringify({dossier: uri, decision: decision,
                            motif: motif, machine: machine})});
    const j = await r.json();
    if (!j.ok) { alert(j.erreur || "Décision refusée."); return; }
    loadDossiers();                       // rafraîchit statuts + machines affectées
  } catch(e){ alert("Erreur réseau : " + e.message); }
}

// ---------- parc machines -----------------------------------------------------
let MACH = null;
async function loadMachines(){
  try {
    const r = await fetch("/admin/machines");
    const j = await r.json();
    if (!j.ok) { document.getElementById("m-list").innerHTML =
                 "<p class='hint'>"+esc(j.erreur)+"</p>"; return; }
    MACH = j;
    // menu type + cases à cocher culture
    document.getElementById("m-type").innerHTML =
      j.types.map(t => "<option value='"+t+"'>"+t+"</option>").join("");
    document.getElementById("m-cultures").innerHTML =
      j.cultures.map(c => "<label><input type='checkbox' value='"+c.id+"'>"
        + esc(c.nom)+"</label>").join("");
    renderMachines();
  } catch(e){
    document.getElementById("m-list").innerHTML =
      "<p class='hint'>Erreur : "+esc(e.message)+"</p>";
  }
}

function renderMachines(){
  const m = MACH.machines;
  const occupees = m.filter(x => !x.disponible);
  const libres = m.filter(x => x.disponible);
  // ── machines EN COURS D'UTILISATION : agriculteur associé + remise ──
  document.getElementById("m-occ-count").textContent =
    "— " + occupees.length + " affectée(s)";
  if (!occupees.length){
    document.getElementById("m-occ-list").innerHTML =
      "<p class='hint'>Aucune machine affectée : tout le parc est disponible.</p>";
  } else {
    let h = "<table class='dossiers'><thead><tr><th>Machine</th>"
      + "<th>Agriculteur</th><th>Dossier</th><th></th></tr></thead><tbody>";
    for (const x of occupees){
      const o = x.occupation || {};
      h += "<tr><td><strong>"+esc(x.nom)+"</strong><div class='hint-mini'><code>"
        + esc(x.id)+"</code> · "+esc(x.type)+"</div></td><td>"
        + esc(o.agriculteur || "—")+"</td><td>"
        + esc(o.reference || o.dossier || "—")
        + "<div class='hint-mini'>dossier "+esc(o.dossier || "")
        + " · statut "+esc(o.statut || "—")+"</div></td>"
        + "<td><button class='btn' data-lib='"+esc(x.uri)+"'>"
        + "🔁 Reprendre la machine</button></td></tr>";
    }
    document.getElementById("m-occ-list").innerHTML = h + "</tbody></table>";
  }
  // ── parc DISPONIBLE (sans affectation courante) ──
  document.getElementById("m-count").textContent =
    "— " + libres.length + " disponible(s) (base ABox + ajouts web, "
    + "hors machines retirées)";
  if (!libres.length) { document.getElementById("m-list").innerHTML =
    "<p class='hint'>Aucune machine disponible.</p>"; return; }
  let h = "<table class='dossiers'><thead><tr><th>Machine</th><th>Type réel</th>"
    + "<th>Cultures compatibles</th><th></th></tr></thead><tbody>";
  for (const x of libres){
    h += "<tr><td><strong>"+esc(x.nom)+"</strong><div class='hint-mini'><code>"
      + esc(x.id)+"</code></div></td><td>"+esc(x.type)+"</td><td>"
      + (x.cultures.length ? x.cultures.map(esc).join(", ")
                           : "<span class='hint-mini'>aucune</span>")
      + "</td><td><button class='b-no' data-del='"+esc(x.uri)+"'>"
      + "🗑 Retirer du parc</button></td></tr>";
  }
  document.getElementById("m-list").innerHTML = h + "</tbody></table>";
}

async function reprendreMachine(uri){
  if (!confirm("REPRENDRE cette machine (décision de l'ADMINISTRATEUR) ? "
    + "(rec:machineReprise = true — l'affectation est coupée du graphe vivant, "
    + "la machine redevient disponible)")) return;
  try {
    const r = await fetch("/admin/machine/reprise", {method:"POST",
      headers:{"Content-Type":"application/json"},
      body: JSON.stringify({machine: uri})});
    const j = await r.json();
    if (!j.ok) { alert(j.erreur || "Reprise refusée."); return; }
    loadMachines();
  } catch(e){ alert("Erreur réseau : " + e.message); }
}

async function addMachine(){
  const err = document.getElementById("m-add-err");
  err.textContent = "";
  const nom = document.getElementById("m-nom").value;
  const type = document.getElementById("m-type").value;
  const cultures = [...document.querySelectorAll("#m-cultures input:checked")]
    .map(c => c.value);
  if (!nom.trim()) { err.textContent = "Le nom de la machine est obligatoire."; return; }
  if (!cultures.length) { err.textContent =
    "Cochez au moins une culture compatible (rec:compatibleAvec)."; return; }
  try {
    const r = await fetch("/admin/machine/ajout", {method:"POST",
      headers:{"Content-Type":"application/json"},
      body: JSON.stringify({nom: nom, type: type, cultures: cultures})});
    const j = await r.json();
    if (!j.ok) { err.textContent = j.erreur || "Ajout refusé."; return; }
    document.getElementById("m-nom").value = "";
    document.querySelectorAll("#m-cultures input").forEach(c => c.checked = false);
    loadMachines();
  } catch(e){ err.textContent = "Erreur réseau : " + e.message; }
}

async function delMachine(uri){
  if (!confirm("Retirer cette machine du parc ? (marquée rec:machineSupprimee "
    + "= true — elle ne sera plus suggérée pour aucun dossier)")) return;
  try {
    const r = await fetch("/admin/machine/suppression", {method:"POST",
      headers:{"Content-Type":"application/json"},
      body: JSON.stringify({machine: uri})});
    const j = await r.json();
    if (!j.ok) { alert(j.erreur || "Suppression refusée."); return; }
    loadMachines();
  } catch(e){ alert("Erreur réseau : " + e.message); }
}

// ---------- cartes fellah (révision 05/12) ------------------------------------
function carteBadge(st){
  return st === "active"
    ? "<span class='st st-traitee'>active</span>"
    : "<span class='st st-rejetee'>révoquée</span>";
}

async function loadCartes(){
  try {
    const r = await fetch("/admin/cartes");
    const j = await r.json();
    if (!j.ok) { document.getElementById("c-list").innerHTML =
                 "<p class='hint'>"+esc(j.erreur)+"</p>"; return; }
    const c = j.cartes;
    document.getElementById("c-count").textContent =
      "— " + c.length + " carte(s) recensée(s) : " +
      c.filter(x=>x.statut==="active").length + " active(s), " +
      c.filter(x=>x.statut==="révoquée").length + " révoquée(s)";
    if (!c.length) { document.getElementById("c-list").innerHTML =
      "<p class='hint'>Aucune carte recensée.</p>"; return; }
    let h = "<table class='dossiers'><thead><tr><th>N° de carte</th><th>Titulaire</th>"
      + "<th>Téléphone</th><th>Délivrée le</th><th>Source</th><th>Statut</th><th></th>"
      + "</tr></thead><tbody>";
    for (const x of c){
      h += "<tr><td><strong>"+esc(x.numero)+"</strong><div class='hint-mini'><code>"
        + esc(x.id)+"</code></div></td><td>"+esc(x.titulaire)
        + (x.titulaireUri ? "<div class='hint-mini'><code>"
            + esc(x.titulaireUri.split("#").pop())+"</code></div>" : "")
        + "</td><td>"+(x.telephone ? esc(x.telephone) : "—")+"</td><td>"
        + (x.dateDelivrance ? esc(x.dateDelivrance) : "—")+"</td><td>"
        + esc(x.source)+"</td><td>"+carteBadge(x.statut)+"</td><td class='act'>"
        + (x.statut === "active"
            ? "<button class='b-no' data-rev='"+esc(x.uri)+"'>🚫 Révoquer</button>"
            : "<span class='hint-mini'>titre invalide — un nouveau numéro peut être "
              + "réattribué au titulaire</span>")
        + "</td></tr>";
    }
    document.getElementById("c-list").innerHTML = h + "</tbody></table>";
  } catch(e){
    document.getElementById("c-list").innerHTML =
      "<p class='hint'>Erreur : "+esc(e.message)+"</p>";
  }
}

async function addCarte(){
  const err = document.getElementById("c-add-err");
  err.style.color = "#b91c1c";
  err.textContent = "";
  const prenom = document.getElementById("c-prenom").value;
  const nom = document.getElementById("c-nom").value;
  const body = {
    prenom: prenom, nom: nom,
    telephone: document.getElementById("c-tel").value,
    wilaya: document.getElementById("c-wilaya").value,
    numero: document.getElementById("c-numero").value,
    dateDelivrance: document.getElementById("c-date").value,
  };
  if (!prenom.trim() || !nom.trim()) {
    err.textContent = "Nom et prénom du titulaire obligatoires."; return; }
  try {
    const r = await fetch("/admin/carte/ajout", {method:"POST",
      headers:{"Content-Type":"application/json"},
      body: JSON.stringify(body)});
    const j = await r.json();
    if (!j.ok) { err.textContent = j.erreur || "Ajout refusé."; return; }
    let msg = "✅ Carte n° " + j.carte.numero + " recensée pour "
      + j.titulaire.prenom + " " + j.titulaire.nom + ".";
    if (j.declarationsConverties && j.declarationsConverties.length)
      msg += " " + j.declarationsConverties.length + " déclaration(s) convertie(s) "
        + "en demande(s) : " + j.declarationsConverties.map(d => d.reference).join(", ")
        + " — l'organisme traitant et les machines suggérées sont ré-inférés (R1).";
    err.style.color = "#1d5c3f";
    err.textContent = msg;
    document.getElementById("c-numero").value = "";
    loadCartes();
  } catch(e){ err.textContent = "Erreur réseau : " + e.message; }
}

async function revokeCarte(uri){
  if (!confirm("Révoquer cette carte fellah ? Le titre ne sera plus valable "
    + "(le formulaire n°1 refusera ce numéro) ; le titulaire conserve ses "
    + "demandes déjà déposées et peut recevoir une nouvelle carte.")) return;
  try {
    const r = await fetch("/admin/carte/revocation", {method:"POST",
      headers:{"Content-Type":"application/json"},
      body: JSON.stringify({carte: uri})});
    const j = await r.json();
    if (!j.ok) { alert(j.erreur || "Révocation refusée."); return; }
    loadCartes();
  } catch(e){ alert("Erreur réseau : " + e.message); }
}

// branchement selon la page affichée
if (document.getElementById("org-data")) loadDossiers();
if (document.getElementById("m-list")) loadMachines();
if (document.getElementById("c-list")) loadCartes();

// délégation d'événements : boutons de décision, de suppression et de
// révocation (pas d'inline onclick — les URI ne passent jamais dans le HTML
// brut).
document.addEventListener("click", e => {
  const b = e.target.closest("button[data-dec], button[data-del], button[data-rev], button[data-lib]");
  if (!b) return;
  if (b.dataset.dec) {
    const motif = b.dataset.mot
      ? (document.getElementById(b.dataset.mot) || {value:""}).value : "";
    // machine choisie dans le menu des machines compatibles suggérées
    // (uniquement pour « accepter » — le rejet n'affecte rien).
    const sel = b.dataset.sel
      ? (document.getElementById(b.dataset.sel) || {value:""}).value : "";
    decide(b.dataset.uri, b.dataset.dec, motif, sel);
  } else if (b.dataset.del) {
    delMachine(b.dataset.del);
  } else if (b.dataset.lib) {
    reprendreMachine(b.dataset.lib);
  } else if (b.dataset.rev) {
    revokeCarte(b.dataset.rev);
  }
});
"""

# =============================================================================
# BACK-OFFICE ADMIN — traitement des dossiers + maintenance du parc machines
# =============================================================================
# Accès OUVERT : pas de nom d'utilisateur ni de mot de passe (demande
# explicite) — quiconque atteint /admin endosse le rôle d'un organisme ou de
# la section maintenance. Les décisions (statut + motif de rejet) sont
# ASSERTÉES dans le graphe vivant et persistées dans recolte_web.ttl — comme
# les soumissions hassad, elles restent interrogeables via /sparql. La liste
# des dossiers d'un organisme lit rec:traiteePar sur le graphe INFÉRÉ
# (règles R1/R2 du diagramme cible).


def _admin_orgs():
    """Profils du back-office : UN PROFIL PAR WILAYA COUVERTE.
    Les CCLS/DSA (une wilaya chacun) donnent 1 carte ; AGRODRIVE (22
    wilayas) donne 22 cartes « AGRODRIVE — <wilaya> », et chaque profil ne
    liste que les dossiers de SA wilaya (dashboard filtré).
    NB : set() car g.subjects(couvreWilaya, None) rend le sujet une fois
    PAR TRIPLET (Agrodrive y apparaîtrait 22 fois)."""
    g = LIVE
    out = []
    for o in set(g.subjects(rec("couvreWilaya"), None)):
        types = _direct_classes(g, o)
        t = next((t for t in ORG_TYPES if t in types), "Organisme")
        nom = str(g.value(o, rec("nomOrganisme")) or _lbl(g, o))
        wilayas = sorted(g.objects(o, rec("couvreWilaya")), key=_local)
        multi = len(wilayas) > 1
        for w in wilayas:
            wl = _lbl(g, w)                      # « Sétif (سطيف) »
            wl_fr = wl.split(" (")[0] if " (" in wl else _local(w)
            out.append({"uri": str(o),
                        "id": _local(o) if not multi
                        else f"{_local(o)}_{_local(w)}",
                        "nom": nom if not multi else f"{nom} — {wl_fr}",
                        "type": t, "wilaya": str(w), "wilayaNom": wl,
                        "wilayaFr": wl_fr, "nbWilayas": len(wilayas)})
    return sorted(out, key=lambda x: (x["type"], x["nom"]))


def _admin_login_ok():
    """Accès libre : pas d'authentification (retour True, kept pour lisibilité)."""
    return True


@app.route("/admin")
def admin_page():
    """Choix du profil (organisme, cartes fellah ou maintenance) → dashboard.
    Accès libre."""
    def _admin_html(title, body):
        """Page admin commune : charte + ADMIN_STYLE + ADMIN_SCRIPT."""
        html = _page(title, body, active="/admin")
        html = html.replace("<style>" + _STYLE + "</style>",
                            "<style>" + _STYLE + ADMIN_STYLE + "</style>")
        return html.replace("</body>", "<script>" + ADMIN_SCRIPT + "</script></body>")

    profil = request.args.get("profil", "")          # id organisme | "maintenance" | "cartes"
    if profil == "maintenance":
        return _admin_html("Admin · Maintenance — Ontologie Récolte",
                           _admin_maintenance_body())
    if profil == "cartes":
        return _admin_html("Admin · Cartes fellah — Ontologie Récolte",
                           _admin_cartes_body())
    if profil:
        org = next((o for o in _admin_orgs() if o["id"] == profil), None)
        if org is None:
            return redirect("/admin")
        return _admin_html("Admin · " + org["nom"] + " — Ontologie Récolte",
                           _admin_org_body(org))
    return _admin_html("Admin · Choix du profil — Ontologie Récolte",
                       _admin_choix_body())


@app.route("/admin/login", methods=["POST"])
def admin_login():
    """Obsolète (accès libre) : redirige vers /admin pour compatibilité
    d'anciens signets."""
    return jsonify({"ok": True, "libre": True})


@app.route("/admin/logout")
def admin_logout():
    """Obsolète (accès libre) : redirige vers /admin pour compatibilité."""
    return redirect("/admin")


def _admin_dossiers(org_uri, wilaya_uri=None):
    """Dossiers traités par l'organisme (traiteePar INFÉRÉE — R1/R2) :
    demandes de moisson et déclarations de production. Si wilaya_uri est
    donné (profil AGRODRIVE « une carte par wilaya »), seuls les dossiers
    dont la parcelle est dans CETTE wilaya sont listés."""
    g = LIVE
    dossiers = []
    # set() : un dossier traité par CCLS + AGRODRIVE (wilayas doublées) ne
    # doit apparaître qu'UNE fois par organisme (subjects rend 1×/triplet).
    for op in set(g.subjects(rec("traiteePar"), URIRef(org_uri))):
        types = _direct_classes(g, op)
        canal = ("Demande de moisson" if "DemandeMoisson" in types
                 else "Déclaration de production" if "DeclarationProduction" in types
                 else "Opération")
        agri = next(g.objects(op, rec("faitePar")), None)
        parcelle = next(g.objects(op, rec("concerneParcelle")), None)
        commune = next(g.objects(parcelle, rec("situeeDans")), None) \
            if parcelle is not None else None
        wilaya = next(g.objects(commune, rec("dansWilaya")), None) \
            if commune is not None else None
        # FILTRE WILAYA du profil (AGRODRIVE : un profil par wilaya) :
        if wilaya_uri is not None and wilaya != URIRef(wilaya_uri):
            continue
        # NOM HUMAIN de l'agriculteur (« Aziz Belkacem »), PAS la référence
        # technique du web store (agri_WEB005) : prénom + nom, avec repli
        # sur le libellé pour l'ABox canonique.
        nom_agri = "—"
        if agri is not None:
            _p = str(g.value(agri, rec("prenom")) or "")
            _n = str(g.value(agri, rec("nom")) or "")
            nom_agri = (_p + " " + _n).strip() or _lbl(g, agri)
        cult = next(g.objects(parcelle, rec("cultiveeEn")), None) \
            if parcelle is not None else None
        # Machines compatibles suggérées (INFÉRÉES par la chaîne
        # concerneParcelle ∘ cultiveeEn ∘ compatibleAvec⁻ — souvent 2 par
        # espèce). LE MENU DE DÉCISION ne propose QUE les machines
        # DISPONIBLES (révision du 06/12 : une machine = un seul
        # agriculteur à la fois) — une machine déjà affectée à un AUTRE
        # dossier est EXCLUE du choix : l'admin doit d'abord la REPRENDRE
        # via la maintenance (rec:machineReprise) pour qu'elle redevienne
        # proposable. (L'affectation de CE dossier ne compte pas comme
        # « occupée » : une re-décision peut la garder.)
        machs = sorted(g.objects(op, rec("machineCompatibleSuggeree")),
                       key=lambda m: str(g.value(m, rec("nomMachine")) or _lbl(g, m)))
        machines, occupees = [], 0
        for m in machs:
            occupant = next(g.subjects(rec("machineAffectee"), m), None)
            if occupant is not None and occupant != op:
                occupees += 1
                continue          # occupée par un autre dossier : NON proposée
            machines.append({"uri": str(m),
                             "nom": str(g.value(m, rec("nomMachine")) or _lbl(g, m)),
                             "type": next((t for t in MACHINE_TYPES
                                           if t in _direct_classes(g, m)), "Machine")})
        # machineAffectee : la DÉCISION de l'administrateur (assertée, jamais
        # inférée) — lue dans WEB_STORE (les décisions y sont persistées).
        affectee = next(WEB_STORE.objects(op, rec("machineAffectee")), None) \
            or next(g.objects(op, rec("machineAffectee")), None)
        affectee_nom = (str(g.value(affectee, rec("nomMachine")) or _lbl(g, affectee))
                        if affectee is not None else None)
        # statut : la DÉCISION admin (WEB_STORE) prime sur le statut initial
        # (la propriété est fonctionnelle mais l'inféré de base garde la
        # valeur d'origine — g.value() serait non déterministe).
        statut = next(WEB_STORE.objects(op, rec("statutTraitement")), None) \
            or g.value(op, rec("statutTraitement"))
        motif = next(WEB_STORE.objects(op, rec("motifRejet")), None) \
            or g.value(op, rec("motifRejet"))
        dossiers.append({
            "uri": str(op), "id": _local(op), "canal": canal,
            "reference": str(g.value(op, rec("referenceSuivi")) or _local(op)),
            "date": str(g.value(op, rec("dateOperation")) or ""),
            "agriculteur": nom_agri,
            "commune": _lbl(g, commune) if commune is not None else "—",
            "wilaya": _lbl(g, wilaya) if wilaya is not None else "—",
            "culture": _lbl(g, cult) if cult is not None else "—",
            "superficie": str(g.value(op, rec("superficieHa")) or ""),
            # (révision du 07/12) quantité estimée : les DEUX canaux
            "quantite": str(g.value(op, rec("quantiteEstimeeQx")) or ""),
            # machines proposées au CHOIX de l'admin : compatibles ET
            # disponibles (les occupées sont exclues — cf. filtre ci-dessus).
            "machinesSuggerees": machines,
            "machinesOccupees": occupees,
            "machine": affectee_nom if affectee_nom is not None
                       else ("; ".join(m["nom"] for m in machines) if machines else "—"),
            "machineAffectee": affectee_nom,
            "machineInferree": bool(machs),
            "statut": str(statut or ""),
            "motifRejet": str(motif or ""),
        })
    return sorted(dossiers, key=lambda d: (d["statut"] != "en attente",
                                           d["statut"] != "en cours", d["date"]),
                  reverse=False)


@app.route("/admin/dossiers/<org_id>")
def admin_dossiers(org_id):
    """JSON des dossiers d'un profil organisme (traiteePar inférée).
    Id « Agrodrive » (historique) ou « Agrodrive_<Wilaya> » (une carte par
    wilaya) : dans les deux cas le JSON porte la wilaya du profil et la
    liste est filtrée sur cette wilaya pour AGRODRIVE."""
    orgs = _admin_orgs()
    org = next((o for o in orgs if o["id"] == org_id), None)
    if org is None:                      # compat : ancien id « Agrodrive »
        if org_id == "Agrodrive":
            org = next((o for o in orgs if o["id"].startswith("Agrodrive_")), None)
    if org is None:
        return jsonify({"ok": False, "erreur": "Organisme inconnu."}), 404
    return jsonify({"ok": True, "organisme": org,
                    "dossiers": _admin_dossiers(org["uri"], org["wilaya"])})


@app.route("/admin/decision", methods=["POST"])
def admin_decision():
    """Décision de l'administrateur sur un dossier.

    ACCEPTER : exige le CHOIX d'une machine parmi les machines compatibles
    SUGGÉRÉES par le raisonneur (rec:machineCompatibleSuggeree, inférées par
    la chaîne concerneParcelle ∘ cultiveeEn ∘ compatibleAvec⁻) — le back-office
    ne propose QUE ces machines là. L'affectation est ASSERTÉE via
    rec:machineAffectee (jamais inférée : décision humaine) et le statut
    passe à « traitée ».
    REJETER : motif OBLIGATOIRE (rec:motifRejet — propriété du diagramme
    cible, TBox) ; le statut passe à « rejetée »."""
    global LIVE
    d = _params()
    op_uri = str(d.get("dossier", "")).strip()
    decision = str(d.get("decision", "")).strip()
    motif = str(d.get("motif", "")).strip()
    machine_uri = str(d.get("machine", "")).strip()
    if decision not in ("accepter", "rejeter"):
        return jsonify({"ok": False, "erreur": "Décision invalide."}), 400
    if decision == "rejeter" and not motif:
        return jsonify({"ok": False, "erreur":
                        "Un motif est obligatoire pour rejeter un dossier."}), 400
    with LOCK:
        op = URIRef(op_uri)
        if (op, RDF.type, rec("OperationRecolte")) not in LIVE \
           and not any(True for _ in LIVE.triples((op, RDF.type, None))):
            return jsonify({"ok": False, "erreur": "Dossier introuvable."}), 404
        if decision == "accepter":
            # La machine choisie DOIT être l'une des machines compatibles
            # suggérées par le raisonneur POUR CE dossier — l'admin ne peut
            # affecter aucune autre machine (le back-office ne lui montre
            # d'ailleurs que les compatibles).
            suggerees = {str(m) for m in LIVE.objects(op, rec("machineCompatibleSuggeree"))}
            if not suggerees:
                return jsonify({"ok": False, "erreur":
                                "Aucune machine compatible suggérée pour ce dossier "
                                "(déclaration ou culture sans machine) : utilisez "
                                "« rejeter » avec un motif."}), 400
            if not machine_uri or machine_uri not in suggerees:
                return jsonify({"ok": False, "erreur":
                                "Machine invalide : l'affectation doit être choisie "
                                "PARMI les machines compatibles suggérées par le "
                                "raisonneur pour CE dossier (rec:machineCompatible"
                                "Suggeree) — le back-office ne propose que des "
                                "machines compatibles avec la culture de la parcelle."}), 400
            machine_nom = str(LIVE.value(URIRef(machine_uri), rec("nomMachine"))
                              or _lbl(LIVE, URIRef(machine_uri)))
            # RÈGLE « AFFECTATION UNIQUE » (révision « parc » du 06/12) : une
            # machine n'est affectée qu'à AU PLUS UN dossier — UN SEUL
            # agriculteur à la fois (machineAffectee inverse-fonctionnelle).
            # La machine choisie ne doit donc PAS être déjà affectée à un
            # AUTRE dossier : refus explicite — l'ADMINISTRATEUR doit
            # d'abord la REPRENDRE (maintenance machines).
            occupant = next((d for d in LIVE.subjects(rec("machineAffectee"),
                                                     URIRef(machine_uri))
                             if str(d) != str(op)), None)
            if occupant is not None:
                agri = next(LIVE.objects(occupant, rec("faitePar")), None)
                nom_agri = ""
                if agri is not None:
                    nom_agri = (str(LIVE.value(agri, rec("prenom")) or "") + " "
                                + str(LIVE.value(agri, rec("nom")) or "")).strip()
                return jsonify({"ok": False,
                                "erreur": "Machine DÉJÀ affectée : " + machine_nom +
                                          " est affectée au dossier " +
                                          _local(occupant) +
                                          (" (" + nom_agri + ")" if nom_agri else "") +
                                          " — une machine ne sert qu'un seul "
                                          "agriculteur à la fois. L'ADMINISTRATEUR "
                                          "doit d'abord la REPRENDRE (maintenance "
                                          "machines : « Reprendre la machine »)."}), 400
        statut = "traitée" if decision == "accepter" else "rejetée"
        # le triplet statut peut déjà exister (soumission → « en attente ») :
        # on le retire du WEB_STORE puis on ré-asserte la décision.
        for _, _, o in list(WEB_STORE.triples((op, rec("statutTraitement"), None))):
            WEB_STORE.remove((op, rec("statutTraitement"), o))
        for _, _, o in list(WEB_STORE.triples((op, rec("motifRejet"), None))):
            WEB_STORE.remove((op, rec("motifRejet"), o))
        for _, _, o in list(WEB_STORE.triples((op, rec("machineAffectee"), None))):
            WEB_STORE.remove((op, rec("machineAffectee"), o))
        # ré-affecter un dossier dont la machine avait été « reprise » par
        # l'admin : le marqueur est retiré (sinon le chargeur couperait la
        # nouvelle affectation du graphe vivant à chaque rechargement).
        for _, _, o in list(WEB_STORE.triples((op, rec("machineReprise"), None))):
            WEB_STORE.remove((op, rec("machineReprise"), o))
        WEB_STORE.add((op, rec("statutTraitement"), Literal(statut)))
        if decision == "rejeter":
            WEB_STORE.add((op, rec("motifRejet"), Literal(motif)))
        else:
            # DÉCISION admin : l'affectation définitive est ASSERTÉE (jamais
            # inférée) — machineAffectee, choisie parmi les suggérées.
            WEB_STORE.add((op, rec("machineAffectee"), URIRef(machine_uri)))
        _persist()
        # le graphe vivant (assertions + inférences) est rechargé :
        # la décision doit rester cohérente avec le raisonnement.
        LIVE = _load_live()
    return jsonify({"ok": True, "statut": statut,
                    "machineAffectee": machine_nom if decision == "accepter" else "",
                    "motifRejet": motif if decision == "rejeter" else ""})


def _admin_machines():
    """Parc machines complet (base + web, hors machines supprimées) avec,
    pour chaque machine, son OCCUPATION courante (révision « parc » du
    06/12) : le dossier qui porte machineAffectee vers elle et SON
    AGRICULTEUR — une machine n'est affectée qu'à au plus un dossier
    (inverse-fonctionnelle) ; disponible = sans affectation courante (une
    machine REPRISE par l'ADMINISTRATEUR — rec:machineReprise — a son
    affectation coupée du graphe vivant et redevient disponible)."""
    g = LIVE
    out = []
    # les compatibilités pointent vers des INDIVIDUS culture (« Culture blé
    # dur (Parcelle A12) ») : on réduit à l'espèce via la classe directe
    # (rec:BleDur → « blé dur »), comme les menus du formulaire.
    cult_name = {k: v for k, v in CULTURES.items()}
    for m in g.subjects(RDF.type, rec("Machine")):
        if any(True for _ in g.triples((m, rec("machineSupprimee"), None))) or \
           any(True for _ in g.triples((None, rec("machineSupprimee"), m))):
            continue
        types = _direct_classes(g, m)
        t = next((t for t in MACHINE_TYPES if t in types), "Machine")
        # cultures compatibles — espèces distinctes (blé dur, orge…)
        esp = set()
        for c in g.objects(m, rec("compatibleAvec")):
            c_types = _direct_classes(g, c)
            esp_id = next((k for k in CULTURES if k in c_types), None)
            if esp_id is not None:
                esp.add(cult_name[esp_id])
            else:
                lab = g.value(c, RDFS.label)
                esp.add(str(lab) if lab is not None else _local(c))
        # occupation courante : LE dossier (unique — machineAffectee
        # inverse-fonctionnelle) qui pointe cette machine + son agriculteur.
        occupation = None
        op = next(g.subjects(rec("machineAffectee"), m), None)
        if op is not None:
            agri = next(g.objects(op, rec("faitePar")), None)
            nom_agri = prenom_agri = ""
            if agri is not None:
                nom_agri = str(g.value(agri, rec("nom")) or "")
                prenom_agri = str(g.value(agri, rec("prenom")) or "")
            occupation = {
                "dossier": _local(op),
                "reference": str(g.value(op, rec("referenceSuivi")) or _local(op)),
                "agriculteur": (prenom_agri + " " + nom_agri).strip(),
                "statut": str(g.value(op, rec("statutTraitement")) or ""),
            }
        out.append({"uri": str(m), "id": _local(m),
                    "nom": str(g.value(m, rec("nomMachine")) or _lbl(g, m)),
                    "type": t, "cultures": sorted(esp),
                    "disponible": occupation is None,
                    "occupation": occupation})
    return sorted(out, key=lambda x: (not x["disponible"], x["type"], x["nom"]))


@app.route("/admin/machines")
def admin_machines():
    """JSON du parc machines (base + web)."""
    return jsonify({"ok": True, "machines": _admin_machines(),
                    "types": MACHINE_TYPES,
                    "cultures": [{"id": k, "nom": v} for k, v in CULTURES.items()]})


@app.route("/admin/machine/ajout", methods=["POST"])
def admin_machine_ajout():
    """Ajout d'une machine : nom + type réel + compatibilités culture
    (cases cochées → rec:compatibleAvec vers TOUS les individus culture de
    l'espèce — comme mb_01 → compatibleAvec culture_BleDur…). RÈGLE « PARC »
    (révision 06/12) : AU MOINS UNE culture est OBLIGATOIRE (axiome Machine ⊑
    ∃compatibleAvec.Culture + SHACL ParcMachineShape) — sinon refus. Une
    MOISSONNEUSE-BATTEUSE porte la sous-propriété moissonCompatibleAvec
    (seule suivie par la chaîne de suggestion : elle est donc suggérée aux
    demandes de ses espèces) ; le matériel d'appoint porte la propriété
    générale compatibleAvec (compatible mais jamais suggéré)."""
    global LIVE
    d = _params()
    nom = str(d.get("nom", "")).strip()
    mtype = str(d.get("type", "")).strip()
    cultures = d.get("cultures", [])
    if isinstance(cultures, str):
        cultures = [cultures]
    if not nom or not re.fullmatch(r"[\w\s'À-ÿ.-]{2,60}", nom):
        return jsonify({"ok": False,
                        "erreur": "Nom de machine invalide (2 à 60 caractères)."}), 400
    if mtype not in MACHINE_TYPES:
        return jsonify({"ok": False,
                        "erreur": "Type inconnu (choisir dans la liste)."}), 400
    bad = [c for c in cultures if c not in CULTURES]
    if bad:
        return jsonify({"ok": False,
                        "erreur": "Culture inconnue : " + ", ".join(bad)}), 400
    # RÈGLE MÉTIER (axiome + SHACL) : toute machine est compatible avec AU
    # MOINS une culture — la garde serveur fait autorité (le JS du
    # back-office contrôle déjà côté client).
    if not cultures:
        return jsonify({"ok": False,
                        "erreur": "Une machine doit être compatible avec AU MOINS "
                                  "une culture (axiome Machine ⊑ ∃compatibleAvec."
                                  "Culture — cochez au moins une espèce)."}), 400
    with LOCK:
        g = LIVE
        # unicité du nom (base + web) — pas deux machines du même nom.
        if any(str(x) == nom for x in g.objects(None, rec("nomMachine"))):
            return jsonify({"ok": False,
                            "erreur": "Une machine portant ce nom existe déjà."}), 400
        m = rec(_new_id("machine"))
        # compatibilités vers TOUS les individus culture de chaque espèce
        # cochée (l'ABox canonique fait de même : mb_01 est compatible avec
        # chaque culture_BleDur…) ; la moissonneuse porte la sous-propriété
        # que suit la chaîne de suggestion, le matériel d'appoint la
        # propriété générale.
        prop_comp = rec("moissonCompatibleAvec" if mtype == "MoissonneuseBatteuse"
                        else "compatibleAvec")
        t_comp = []
        for c in cultures:
            for cult_ind in set(g.subjects(RDF.type, rec(c))):
                t_comp.append((m, prop_comp, cult_ind))
        triples = [(m, RDF.type, rec(mtype)),
                   (m, RDFS.label, Literal(nom, lang="fr")),
                   (m, rec("nomMachine"), Literal(nom))] + t_comp
        for t in triples:
            WEB_STORE.add(t)
        _persist()
        LIVE = _load_live()
    return jsonify({"ok": True, "uri": str(m), "id": _local(m),
                    "compatibilites": sorted(cultures)})


@app.route("/admin/machine/suppression", methods=["POST"])
def admin_machine_suppression():
    """Suppression logique : la machine reçoit rec:machineSupprimee true —
    les triplets base ne sont PAS réécrits (recolte.ttl reste canonique),
    et le filtre parc/raisonnement l'exclut (elle n'est plus suggérée)."""
    global LIVE
    d = _params()
    m_id = str(d.get("machine", "")).strip()
    with LOCK:
        m = URIRef(NS + m_id) if not m_id.startswith("http") else URIRef(m_id)
        g = LIVE
        if not any(True for _ in g.triples((m, RDF.type, None))):
            return jsonify({"ok": False, "erreur": "Machine introuvable."}), 404
        if (m, RDF.type, rec("Machine")) not in g and \
           not any(t for t in MACHINE_TYPES if (m, RDF.type, rec(t)) in g):
            return jsonify({"ok": False, "erreur": "Cet individu n'est pas une machine."}), 400
        WEB_STORE.add((m, rec("machineSupprimee"), Literal(True)))
        _persist()
        LIVE = _load_live()
    return jsonify({"ok": True})


@app.route("/admin/machine/reprise", methods=["POST"])
def admin_machine_reprise():
    """REPRISE d'une machine (révision « parc » du 06/12) : c'est
    l'ADMINISTRATEUR qui décide de reprendre la machine qu'il avait
    affectée à un agriculteur (moisson terminée, besoin ailleurs…). Le
    DOSSIER concerné reçoit le marqueur rec:machineReprise = true : au
    rechargement, l'affectation (machineAffectee) est coupée du graphe
    VIVANT — la machine redevient DISPONIBLE et affectable à un autre
    dossier (une machine = un seul agriculteur à la fois). L'ABox canonique
    garde l'affectation pour l'historique (Q38/Q45/Q51) ; le dossier reste
    « traitée »."""
    global LIVE
    d = _params()
    m_id = str(d.get("machine", "")).strip()
    with LOCK:
        m = URIRef(NS + m_id) if not m_id.startswith("http") else URIRef(m_id)
        g = LIVE
        if not any(True for _ in g.triples((m, RDF.type, None))):
            return jsonify({"ok": False, "erreur": "Machine introuvable."}), 404
        if (m, RDF.type, rec("Machine")) not in g and \
           not any(t for t in MACHINE_TYPES if (m, RDF.type, rec(t)) in g):
            return jsonify({"ok": False, "erreur": "Cet individu n'est pas une machine."}), 400
        op = next(g.subjects(rec("machineAffectee"), m), None)
        if op is None:
            return jsonify({"ok": False,
                            "erreur": "Cette machine n'a AUCUNE affectation "
                                      "courante (déjà disponible)."}), 400
        agri = next(g.objects(op, rec("faitePar")), None)
        nom_agri = ""
        if agri is not None:
            nom_agri = (str(g.value(agri, rec("prenom")) or "") + " "
                        + str(g.value(agri, rec("nom")) or "")).strip()
        WEB_STORE.add((op, rec("machineReprise"), Literal(True)))
        _persist()
        LIVE = _load_live()
    return jsonify({"ok": True, "machine": _local(m),
                    "dossier": _local(op),
                    "agriculteur": nom_agri})


# =============================================================================
# BACK-OFFICE ADMIN — CARTES FELLAH (révision du 05/12) : recensement,
# attribution (conversion des déclarations du bénéficiaire en demandes) et
# révocation. Comme les décisions machines, tout est ASSERTÉ dans
# recolte_web.ttl ET MIROIRÉ dans recolte.ttl (révisions 06/12 + 07/12 :
# source de vérité UNIQUE en Turtle — les ajouts de l'endpoint sont ÉGALEMENT
# écrits dans le fichier de l'ontologie, cf. _persist ; recolte.owl est
# supprimé). recolte_infere.ttl reste la
# fermeture CANONIQUE — _load_live applique les patchs (lien titulaire coupé
# pour une carte révoquée, type/quantité/traiteur DSA coupés pour une
# déclaration convertie) à chaque chargement du graphe vivant.
# =============================================================================

def _machines_espece_actives(g, espece):
    """Moissonneuses-batteuses ACTIVES de l'espèce (2 par espèce dans la
    base, hors machines retirées du parc ; repli : machines ajoutées via le
    back-office et compatibles avec l'espèce) — la même sélection que le
    formulaire n°1 à la soumission, utilisée par la CONVERSION d'une
    déclaration en demande pour lui donner des machines suggérées."""
    actives = []
    for m_id in CULTURE_MACHINES.get(espece, []):
        m = rec(m_id)
        if any(True for _ in g.triples((m, rec("machineSupprimee"), None))):
            continue
        actives.append(m)
    if not actives:
        for m in g.subjects(RDF.type, rec("MoissonneuseBatteuse")):
            if any(True for _ in g.triples((m, rec("machineSupprimee"), None))):
                continue
            if any((c_ref, RDF.type, rec(espece)) in g
                   for c_ref in g.objects(m, rec("compatibleAvec"))):
                actives.append(m)
    return actives


def _auto_numero_carte(g, wilaya_code, nom, prenom):
    """Numéro au format des cartes du ministère (CF + code wilaya + année +
    nom, cf. l'ABox : CF-12-2024-karim), rendu UNIQUE (suffixe -2, -3… si un
    titre voisin existe déjà) — unicité contrôlée aussi par la garde Q32b."""
    slug = re.sub(r"[^a-z0-9]+", "-", (prenom + " " + nom).lower()).strip("-")
    base = "CF-" + wilaya_code + "-" + str(date.today().year) + "-" + slug
    existants = {str(x) for x in g.objects(None, rec("numeroCarte"))}
    num, i = base, 1
    while num in existants:
        i += 1
        num = base + "-" + str(i)
    return num


def _admin_cartes():
    """Cartes fellah recensées (base ABox + web) : numéro, titulaire,
    téléphone, date de délivrance, source et STATUT (active ou révoquée).
    Une carte révoquée RESTE listée (le titre reste recensé, historique) ;
    son lien estPorteePar est coupé dans le graphe vivant — le titulaire
    historique est alors retrouvé dans l'ABox canonique ou le web store."""
    g = LIVE
    out = []
    for c in g.subjects(RDF.type, rec("Carte")):
        num = str(g.value(c, rec("numeroCarte")) or "")
        if not num:
            continue
        revoquee = any(True for _ in g.objects(c, rec("carteRevoquee")))
        titulaire = next(g.objects(c, rec("estPorteePar")), None)
        if titulaire is None:                     # carte révoquée : lien coupé
            titulaire = next(ASSERTED.subjects(rec("possedeCarte"), c), None) \
                or next(WEB_STORE.subjects(rec("possedeCarte"), c), None)
        nom = prenom = tel = ""
        if titulaire is not None:
            nom = str(g.value(titulaire, rec("nom")) or "")
            prenom = str(g.value(titulaire, rec("prenom")) or "")
            tel = str(g.value(titulaire, rec("telephone")) or "")
        out.append({
            "uri": str(c), "id": _local(c), "numero": num,
            "titulaire": (prenom + " " + nom).strip() or "—",
            "titulaireUri": str(titulaire) if titulaire is not None else None,
            "telephone": tel,
            "dateDelivrance": str(g.value(c, rec("dateDelivrance")) or ""),
            "statut": "révoquée" if revoquee else "active",
            "source": "ABox" if (c, rec("numeroCarte"), None) in ASSERTED else "web",
        })
    return sorted(out, key=lambda x: (x["statut"] != "active", x["numero"]))


@app.route("/admin/cartes")
def admin_cartes():
    """JSON des cartes fellah recensées (base + web, avec leur statut)."""
    return jsonify({"ok": True, "cartes": _admin_cartes()})


@app.route("/admin/carte/ajout", methods=["POST"])
def admin_carte_ajout():
    """Ajout / ATTRIBUTION d'une carte fellah (back-office, révision 05/12).

    - le titulaire est retrouvé par nom + prénom (comme les formulaires),
      sinon un nouvel Agriculteur est recensé ;
    - s'il était NON-titulaire (aCarteFellah = faux, canal n°2), la carte lui
      est attribuée : aCarteFellah passe à VRAI et ses DÉCLARATIONS DE
      PRODUCTION sont CONVERTIES en demandes de moisson (marqueur
      rec:declarationConvertie) — la quantité (canal n°2) est retirée, le
      STADE DE MATURITÉ collecté depuis le formulaire n°2 révisé est conservé
      [1..1], traiteePar est ré-inféré par R1 (CCLS/AGRODRIVE de la wilaya
      au lieu de la DSA) et les machines compatibles deviennent suggérées
      (compatibilités assertées comme pour une demande) ;
    - un titulaire portant déjà une carte ACTIVE est refusé (possedeCarte
      [0..1] fonctionnelle) ; après une RÉVOCATION, un NOUVEAU titre peut
      lui être attribué ;
    - cohérence vérifiée AVANT commit sur une copie du graphe vivant, et
      rollback complet si une garde échoue (comme les soumissions hassad).
    """
    global LIVE
    d = _params()
    prenom = str(d.get("prenom", "")).strip()
    nom = str(d.get("nom", "")).strip()
    telephone = str(d.get("telephone", "")).strip()
    wilaya_code = str(d.get("wilaya", "")).strip()
    numero = str(d.get("numero", "")).strip()
    date_del = str(d.get("dateDelivrance", "")).strip() or date.today().isoformat()
    if not nom or not re.fullmatch(r"[\w\s'À-ÿ.-]{2,60}", nom):
        return jsonify({"ok": False,
                        "erreur": "Nom du titulaire invalide (2 à 60 caractères)."}), 400
    if not prenom or not re.fullmatch(r"[\w\s'À-ÿ.-]{2,60}", prenom):
        return jsonify({"ok": False,
                        "erreur": "Prénom du titulaire invalide (2 à 60 caractères)."}), 400
    if telephone and not re.fullmatch(r"0[567]\d{8}", telephone):
        return jsonify({"ok": False, "erreur":
                        "Téléphone invalide (10 chiffres commençant par 05/06/07)."}), 400
    if wilaya_code not in WILAYAS_DZ:
        return jsonify({"ok": False, "erreur":
                        "Code wilaya inconnu (01 à 58) — il sert au format du numéro "
                        "CF-<wilaya>-<année>-<nom>."}), 400
    if numero and not re.fullmatch(r"[\w-]{4,40}", numero):
        return jsonify({"ok": False, "erreur":
                        "Numéro de carte invalide (4 à 40 caractères : lettres, "
                        "chiffres, tirets)."}), 400
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_del):
        return jsonify({"ok": False, "erreur":
                        "Date de délivrance invalide (format AAAA-MM-JJ)."}), 400
    with LOCK:
        T = copy.deepcopy(LIVE)
        # unicité du numéro : le titre est unique (garde Q32b) — même une
        # carte RÉVOQUÉE garde son numéro recensé (historique).
        if numero and next(T.subjects(rec("numeroCarte"), Literal(numero)), None) is not None:
            return jsonify({"ok": False, "erreur":
                            "Le numéro " + numero + " est déjà recensé (garde "
                            "d'unicité du titre) : choisissez-en un autre ou laissez "
                            "le champ vide pour une génération automatique."}), 400
        # titulaire existant (nom + prénom, comme les formulaires) ?
        farmer = _find_farmer(T, nom, prenom)
        reused = farmer is not None
        web_add, web_remove = [], []
        if reused:
            # possedeCarte [0..1] fonctionnelle : un seul TITRE VALABLE par
            # titulaire (le lien d'une carte révoquée est coupé dans le
            # graphe vivant → la réattribution reste possible).
            carte_active = next(T.objects(farmer, rec("possedeCarte")), None)
            if carte_active is not None:
                num_active = str(T.value(carte_active, rec("numeroCarte")) or "")
                return jsonify({"ok": False, "erreur":
                                "Cet agriculteur possède déjà une carte ACTIVE "
                                "(n° " + num_active + " — possedeCarte [0..1] "
                                "fonctionnelle) : révoquez-la d'abord pour "
                                "réattribuer un nouveau titre."}), 400
        else:
            farmer = rec(_new_id("agri"))
            # rdfs:label « prénom nom » (cf. canal demande : affichage du
            # nom de l'agriculteur, pas de la référence agri_WEBxxx).
            for t in [(farmer, RDF.type, rec("Agriculteur")),
                      (farmer, rec("nom"), Literal(nom)),
                      (farmer, rec("prenom"), Literal(prenom)),
                      (farmer, RDFS.label,
                       Literal((prenom + " " + nom).strip())),
                      (farmer, rec("aCarteFellah"),
                       Literal(True, datatype=XSD.boolean))]:
                T.add(t)
                web_add.append(t)
        if telephone and not any(True for _ in T.objects(farmer, rec("telephone"))):
            t_tel = (farmer, rec("telephone"), Literal(telephone))
            T.add(t_tel)
            web_add.append(t_tel)
        # numéro AUTO si vide (format CF-<wilaya>-<année>-<nom>, unique).
        if not numero:
            numero = _auto_numero_carte(T, wilaya_code, nom, prenom)
        carte = rec(_new_id("carte"))
        for t in [(carte, RDF.type, rec("Carte")),
                  (carte, RDFS.label,
                   Literal("Carte fellah de " + prenom + " " + nom, lang="fr")),
                  (carte, rec("numeroCarte"), Literal(numero)),
                  (carte, rec("dateDelivrance"),
                   Literal(date_del, datatype=XSD.date)),
                  (farmer, rec("possedeCarte"), carte)]:
            T.add(t)
            web_add.append(t)

        # ---- ATTRIBUTION à un déclarant : ses déclarations DEVIENNENT des
        # demandes (l'utilisateur : « ses declarations deviennent des
        # demandes ») — sinon simple recensement d'un nouveau titulaire.
        converties = []
        stades_defaut = []
        if reused:
            # aCarteFellah → VRAI : l'ancien « faux » (ABox canonique ou web)
            # est retiré du graphe de travail ; à la persistance, le « vrai »
            # web PRIME et _load_live coupe le « faux » de l'ABox (sinon le
            # booléen fonctionnel porterait deux valeurs). Les types BLANK du
            # déclarant (filler ∀faitePar « faux » matérialisé par la fermeture)
            # sont coupés aussi : cls-hv les relirait sinon pour re-materialiser
            # le « faux » à la prochaine fermeture.
            for t in list(T.triples((farmer, rec("aCarteFellah"),
                                     Literal(False, datatype=XSD.boolean)))):
                T.remove(t)
                web_remove.append(t)
            for t in list(T.triples((farmer, RDF.type, None))):
                if isinstance(t[2], BNode):
                    T.remove(t)
            t_vrai = (farmer, rec("aCarteFellah"),
                      Literal(True, datatype=XSD.boolean))
            T.add(t_vrai)
            web_add.append(t_vrai)
            for op in sorted(T.subjects(rec("faitePar"), farmer), key=_local):
                if (op, RDF.type, rec("DeclarationProduction")) not in T:
                    continue
                # stade de maturité [1..1] : collecté par le formulaire n°2
                # depuis la révision (et par l'ABox régénérée) — conservé tel
                # quel par la conversion. Repli documenté si absent.
                stade = next(T.objects(op, rec("stadeMaturite")), None)
                if stade is None:
                    stade = Literal("complet")
                    stades_defaut.append(_local(op))
                parcelle = next(T.objects(op, rec("concerneParcelle")), None)
                cult = (next(T.objects(parcelle, rec("cultiveeEn")), None)
                        if parcelle is not None else None)
                espece = next((k for k in CULTURES
                               if cult is not None and (cult, RDF.type, rec(k)) in T),
                              None)
                # canal n°2 → canal n°1 : type et traiteur DSA (ré-inféré
                # par R1). Quantité et stade CONSERVÉS (révision 07/12 :
                # quantiteEstimeeQx est sur OperationRecolte).
                # Les types BLANK de l'opération (restrictions du canal n°2
                # matérialisées, p.ex. ∀traiteePar.DSA) sont coupés aussi :
                # sinon cls-avf re-typerait la CCLS ré-inférée par R1 en DSA
                # (conflit des disjonctions du T2c).
                T.remove((op, RDF.type, rec("DeclarationProduction")))
                web_remove.append((op, RDF.type, rec("DeclarationProduction")))
                for t in list(T.triples((op, RDF.type, None))):
                    if isinstance(t[2], BNode):
                        T.remove(t)
                # (révision du 07/12) quantiteEstimeeQx est CONSERVÉE :
                # portée par OperationRecolte, la demande convertie garde
                # la quantité estimée du déclarant (comme son stade).
                for t in list(T.triples((op, rec("traiteePar"), None))):
                    T.remove(t)                      # DSA inféré de l'ABox
                T.add((op, RDF.type, rec("DemandeMoisson")))
                web_add.append((op, RDF.type, rec("DemandeMoisson")))
                if stade is not None and next(T.objects(op, rec("stadeMaturite")), None) is None:
                    T.add((op, rec("stadeMaturite"), stade))
                    web_add.append((op, rec("stadeMaturite"), stade))
                t_conv = (op, rec("declarationConvertie"), Literal(True))
                T.add(t_conv)
                web_add.append(t_conv)
                # machines compatibles de l'espèce (comme une demande) :
                # la chaîne concerneParcelle ∘ cultiveeEn ∘
                # moissonCompatibleAvec⁻ les SUGGÈRE après la fermeture
                # (révision « parc » du 06/12 : la flotte de moissonneuses
                # porte la SOUS-PROPRIÉTÉ que suit la chaîne).
                machines_conv = []
                if cult is not None and espece is not None:
                    machines_conv = _machines_espece_actives(T, espece)
                    for m in machines_conv:
                        t_comp = (m, rec("moissonCompatibleAvec"), cult)
                        T.add(t_comp)
                        web_add.append(t_comp)
                converties.append({
                    "uri": str(op), "id": _local(op),
                    "reference": str(T.value(op, rec("referenceSuivi")) or _local(op)),
                    "stade": str(stade),
                    # (révision du 07/12) la quantité estimée est conservée
                    "quantite": str(T.value(op, rec("quantiteEstimeeQx")) or ""),
                    "stadeParDefaut": _local(op) in stades_defaut,
                    "machinesSuggerees": [str(T.value(m, rec("nomMachine")) or _local(m))
                                          for m in machines_conv],
                })

        # ---- gardes de cohérence AVANT commit (copie de travail) ----
        _expand_delta(T, _delta_roots(web_add))
        erreur = None
        if _ask(T, '?a rec:aCarteFellah "true"^^xsd:boolean ; '
                    'rec:aCarteFellah "false"^^xsd:boolean'):
            erreur = ("Incohérence : le titulaire porterait aCarteFellah = vrai ET "
                      "faux (conversion refusée).")
        if erreur is None and _ask(T, "?d a rec:DemandeMoisson ; rec:traiteePar ?o . "
                                       "?o a rec:DSA"):
            erreur = ("Incohérence : une demande convertie resterait traitée par une "
                      "DSA (règle ∀traiteePar.(CCLS ⊔ AGRODRIVE)).")
        for info in converties:
            if erreur is not None:
                break
            op = URIRef(info["uri"])
            if (op, RDF.type, rec("DeclarationProduction")) in T:
                erreur = "La déclaration " + info["id"] + " n'a pas été convertie."
            elif next(T.objects(op, rec("stadeMaturite")), None) is None:
                erreur = ("La demande convertie " + info["id"] + " n'a pas de stade "
                          "de maturité.")
            elif next(T.objects(op, rec("traiteePar")), None) is None:
                erreur = ("Aucun organisme inféré (R1) pour la demande convertie "
                          + info["id"] + ".")
        if erreur is not None:
            return jsonify({"ok": False, "erreur": erreur}), 400

        # ---- commit : WEB_STORE + rechargement du graphe vivant ----
        for t in web_remove:
            if t in WEB_STORE:
                WEB_STORE.remove(t)
        for t in web_add:
            WEB_STORE.add(t)
        _persist()
        LIVE = _load_live()
        # garde finale sur le graphe vivant rechargé (rollback sinon).
        if _ask(LIVE, '?a rec:aCarteFellah "true"^^xsd:boolean ; '
                      'rec:aCarteFellah "false"^^xsd:boolean') \
           or _ask(LIVE, "?d a rec:DemandeMoisson ; rec:traiteePar ?o . ?o a rec:DSA"):
            for t in web_add:
                WEB_STORE.remove(t)
            for t in web_remove:
                WEB_STORE.add(t)
            _persist()
            LIVE = _load_live()
            return jsonify({"ok": False, "erreur":
                            "La conversion a été annulée : le graphe vivant "
                            "rechargé serait incohérent (gardes du T2)."}), 500

    inferences = []
    if reused:
        inferences.append("aCarteFellah passé à VRAI pour le titulaire "
                          "(« vrai » web prime sur le « faux » de l'ABox — "
                          "_load_live coupe l'ancienne valeur).")
        if converties:
            inferences.append(
                str(len(converties)) + " déclaration(s) de production CONVERTIE(S) "
                "en demande(s) de moisson (rec:declarationConvertie) : quantité "
                "retirée (canal n°1), stade de maturité conservé, organisme "
                "RÉ-INFÉRÉ par R1 (CCLS/AGRODRIVE de la wilaya, plus la DSA) et "
                "machines compatibles suggérées par le raisonneur.")
        else:
            inferences.append("Aucune déclaration à convertir (aucun dossier du "
                              "canal n°2 pour ce titulaire).")
    else:
        inferences.append("Nouvel agriculteur recensé (titulaire, aCarteFellah = "
                          "vrai) avec sa carte.")
    return jsonify({
        "ok": True,
        "carte": {"uri": str(carte), "numero": numero,
                  "dateDelivrance": date_del,
                  "statut": "recensée (active)"},
        "titulaire": {"uri": str(farmer), "nom": nom, "prenom": prenom,
                      "telephone": telephone, "dejaInscrit": reused},
        "declarationsConverties": converties,
        "stadesParDefaut": stades_defaut,
        "inferences": inferences,
        "note": "Carte persistée dans recolte_web.ttl et MIROIRÉE dans "
                "recolte.ttl (l'ABox du fichier reflète les ajouts de "
                "l'endpoint) : interrogeable via /sparql (Q32), "
                "vérifiée par le raisonneur à chaque soumission du "
                "formulaire n°1.",
    })


@app.route("/admin/carte/revocation", methods=["POST"])
def admin_carte_revocation():
    """Révocation d'une carte fellah recensée (révision 05/12) : le titre
    RESTE recensé (historique — typé CarteRevoquee, sous-classe de Carte)
    mais n'est plus VALABLE. rec:carteRevoquee = true est persisté dans
    recolte_web.ttl ; _load_live coupe le lien possedeCarte/estPorteePar du
    graphe vivant (le raisonneur ne le re-materialise pas) et le formulaire
    n°1 REFUSE ce numéro (« CARTE RÉVOQUÉE »). Le titulaire garde
    aCarteFellah = vrai — ses demandes déjà déposées restent valides — et un
    NOUVEAU titre peut lui être attribué (/admin/carte/ajout)."""
    global LIVE
    d = _params()
    c_id = str(d.get("carte", "")).strip()
    with LOCK:
        c = URIRef(c_id) if c_id.startswith("http") else rec(c_id)
        if not any(True for _ in LIVE.triples((c, RDF.type, rec("Carte")))):
            return jsonify({"ok": False, "erreur": "Carte introuvable."}), 404
        if any(True for _ in LIVE.objects(c, rec("carteRevoquee"))):
            return jsonify({"ok": False, "erreur":
                            "Cette carte est déjà révoquée."}), 400
        numero = str(LIVE.value(c, rec("numeroCarte")) or "")
        titulaire = next(LIVE.objects(c, rec("estPorteePar")), None)
        titulaire_nom = _lbl(LIVE, titulaire) if titulaire is not None else None
        WEB_STORE.add((c, rec("carteRevoquee"), Literal(True)))
        _persist()
        LIVE = _load_live()
        if _ask(LIVE, '?a rec:aCarteFellah "true"^^xsd:boolean ; '
                      'rec:aCarteFellah "false"^^xsd:boolean'):
            WEB_STORE.remove((c, rec("carteRevoquee"), Literal(True)))
            _persist()
            LIVE = _load_live()
            return jsonify({"ok": False, "erreur":
                            "Révocation annulée : le graphe vivant serait "
                            "incohérent."}), 500
    return jsonify({
        "ok": True,
        "carte": {"uri": str(c), "numero": numero, "statut": "révoquée"},
        "titulaire": titulaire_nom,
        "inferences": [
            "rec:carteRevoquee = true → la carte est typée CarteRevoquee par "
            "le raisonneur (hasValue) : le titre reste recensé mais N'EST PLUS "
            "VALABLE.",
            "Le lien possedeCarte/estPorteePar est coupé du graphe vivant : la "
            "carte sort des cartes actives et de la requête Q32 (estPorteePar).",
            "Le formulaire n°1 REFUSE désormais ce numéro (« CARTE RÉVOQUÉE "
            "» — garde du raisonneur) ; le titulaire peut recevoir une nouvelle "
            "carte via /admin?profil=cartes.",
        ],
    })


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"[SERVEUR] Graphe vivant : {len(LIVE)} triplets "
          f"(asserté {len(ASSERTED)} + inférences + web {len(WEB_STORE)}).")
    print(f"[SERVEUR] http://127.0.0.1:{port}  (dev Flask) — prod : gunicorn endpoint:app")
    app.run(host="0.0.0.0", port=port, debug=False)
