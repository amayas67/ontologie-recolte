#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""lod_checks.py — vérifications de la documentation LOD (révision 08/12).

Importé par tests/test_cartes.py (section L + N2) : valide recolte.html
(fiches, ancres, liens internes) et l'export statique recolte.owl contre
le canon — sans modifier quoi que ce soit."""

import os
import re

from rdflib import Graph, URIRef, BNode

PROJ = os.path.dirname(os.path.abspath(__file__))


def _graphe_canon():
    """Le CANON de référence : la sauvegarde du test (CANON_TTL_BAK,
    octets du recolte.ttl d'origine) si fournie par l'appelant, sinon le
    ttl du disque MOINS le web store. La section S du test APPEND des
    instances manuelles au ttl avant sa restauration : la documentation
    LOD livrée (recolte.html) correspond au CANON, pas à l'état intermédiaire
    du test."""
    g = Graph()
    bak = os.environ.get("LOD_CANON_BAK") or globals().get("CANON_BAK")
    if bak and os.path.exists(bak):
        g.parse(bak, format="turtle")
        return g
    g.parse(os.path.join(PROJ, "recolte.ttl"), format="turtle")
    web = Graph()
    web_path = os.path.join(PROJ, "recolte_web.ttl")
    if os.path.exists(web_path):
        web.parse(web_path, format="turtle")
        canon = Graph()
        for t in g:
            if t not in web:
                canon.add(t)
        g = canon
    return g


def _attendu():
    """URI locales nommées attendues : canon + alignements + ontologie."""
    g = _graphe_canon()
    NS = "https://amayas67.github.io/ontologie-recolte/recolte#"
    BASE = "https://amayas67.github.io/ontologie-recolte/recolte"
    attendu = set()
    for s, p, o in g:
        for x in (s, o):
            if isinstance(x, URIRef) and (str(x).startswith(NS)
                                          or str(x) == BASE):
                attendu.add(str(x))
    if os.path.exists(os.path.join(PROJ, "recolte-alignements.ttl")):
        a = Graph()
        a.parse(os.path.join(PROJ, "recolte-alignements.ttl"),
                format="turtle")
        for s, p, o in a:
            for x in (s, o):
                if isinstance(x, URIRef) and str(x).startswith(NS):
                    attendu.add(str(x))
    return attendu


def check_owl_statique():
    """recolte.owl = export RDF/XML du canon (comparaison sans bnodes).

    Même précaution que _attendu : retirer le web store du miroir ttl si
    le test tourne après des mutations de l'endpoint."""
    try:
        t = _graphe_canon()
        w = Graph()
        w.parse(os.path.join(PROJ, "recolte.owl"), format="xml")
    except Exception:
        return False

    def sig(tr):
        return tuple("BN" if isinstance(x, BNode) else str(x) for x in tr)

    return {sig(x) for x in t} == {sig(x) for x in w}


def run_all():
    """Toutes les vérifications LOD → dict de compteurs pour la section L."""
    doc = open(os.path.join(PROJ, "recolte.html"), encoding="utf-8").read()
    attendu = _attendu()
    ids = re.findall(
        r'<section class="fiche" id="([^"]+)" data-uri="([^"]+)">', doc)
    fiches = len(ids)
    ancres = [i[0] for i in ids]
    doublons = len(ancres) - len(set(ancres))
    # correspondance URI ↔ ancre
    ok_pairs = all(
        (u == "https://amayas67.github.io/ontologie-recolte/recolte"
         and i == "ontologie")
        or u == "https://amayas67.github.io/ontologie-recolte/recolte#" + i
        for i, u in ids)
    tous_presents = {u for _, u in ids} == attendu and ok_pairs
    # liens internes
    all_ids = set(ancres) | set(re.findall(r'id="(section-[a-z]+)"', doc))
    liens = re.findall(r'href="#([^"]+)"', doc)
    casses = len([h for h in liens if h not in all_ids])
    # ttl inchangé : re-parse simple (le contenu exact est vérifié par N6)
    ttl_ok = True
    try:
        Graph().parse(os.path.join(PROJ, "recolte.ttl"), format="turtle")
    except Exception:
        ttl_ok = False
    return {"fiches": fiches if tous_presents else -1,
            "attendu": len(attendu),
            "doublons": doublons,
            "liens": len(liens), "casses": casses,
            "owl_ok": check_owl_statique(),
            "ttl_inchange": ttl_ok}
