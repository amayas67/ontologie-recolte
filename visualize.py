#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
visualize.py — Génération des 5 schémas Graphviz de l'ontologie « Récolte » (M2 SII).

Produit dans ./sortie/ :
    01_hierarchie_classes.{dot,png,svg}   — taxonomie (subClassOf, ⊥ disjoints)
    02_tbox_relations.{dot,png,svg}       — ObjectProperties (domaine → range, F/inv)
    03_abox_faits.{dot,png,svg}           — ABox (individus, rdf:type, relations, littéraux)
    04_raisonneur_inferences.{dot,png,svg} — DIFF réel asserté/inféré (arêtes inférées en vert)
    05_raisonneur_conflit.{dot,png,svg}   — scénario T2 re-joué (titre = booléen calculé)

Pré-requis : avoir lancé `python build_and_run.py`. Lancer : `python visualize.py`.
"""
import os
import copy
import shutil
import subprocess

import graphviz
from rdflib import RDF, RDFS, OWL, URIRef
import owlrl

from build_and_run import build_ontology, reason, rec, REC_NS, PREFIX

HERE = os.path.dirname(os.path.abspath(__file__))
SORTIE = os.path.join(HERE, "sortie")
FONT = "DejaVu Sans"

C_PRIMITIVE = "#E8F1FB"
C_ABSTRACT  = "#D7CCC8"
C_DEFINED   = "#FDB462"
C_THING     = "#CFD8DC"
C_INDIVIDU  = "#D9EAD3"
C_LITERAL   = "#FFF2CC"
C_ASSERT    = "#555555"
C_INFERED   = "#1E8449"
C_DISJOINT  = "#C0392B"
C_CONFLICT  = "#C0392B"
C_RELATION  = "#1F6FB2"


def render(g, name):
    os.makedirs(SORTIE, exist_ok=True)
    dot_path = os.path.join(SORTIE, name + ".dot")
    g.save(filename=dot_path)
    if shutil.which("dot"):
        for fmt in ("png", "svg"):
            out = os.path.join(SORTIE, f"{name}.{fmt}")
            subprocess.run(["dot", f"-T{fmt}", dot_path, "-o", out], check=True)
        print(f"  [OK] {name}  -> .dot + .png + .svg")
    else:
        print(f"  [dot absent] {name} : .dot écrit.")


def base_graph(name, title):
    return graphviz.Digraph(
        name=name,
        graph_attr={"label": title, "labelloc": "t", "fontsize": "16",
                    "fontname": FONT, "bgcolor": "white", "rankdir": "TB",
                    "splines": "spline", "nodesep": "0.35", "ranksep": "0.55"},
        node_attr={"fontname": FONT, "fontsize": "11", "shape": "box",
                   "style": "filled", "fillcolor": C_PRIMITIVE, "color": "#34495E"},
        edge_attr={"fontname": FONT, "fontsize": "10", "color": C_ASSERT},
    )


def cls_node(g, cid, label, abstract=False, fill=None):
    g.node(cid, label,
           fillcolor=(fill if fill else (C_ABSTRACT if abstract else C_PRIMITIVE)),
           style=("filled,bold" if abstract else "filled"),
           penwidth=("2.2" if abstract else "1"))


# ------------------------------------------------------------------------------
# Schéma 01 — Hiérarchie des classes (diagramme cible : pas de classe définie,
# OperationRecolte abstraite, DSA ajouté)
# ------------------------------------------------------------------------------
def schema_01():
    g = base_graph("01_hierarchie_classes",
                   "Figure 1 — Hiérarchie des classes (subClassOf)  ·  "
                   "gris = abstraite  ·  pointillé rouge ⊥ disjoint")
    g.node("Thing", "owl:Thing", shape="box", style="filled,bold",
           fillcolor=C_THING, penwidth="2")
    g.attr(rankdir="LR")

    racines = ["OperationRecolte", "Agriculteur", "Carte", "Parcelle", "Culture",
               "ZoneAdministrative", "Machine", "Organisme"]
    for c in racines:
        lbl = "rec:" + c + ("\\n(abstraite)" if c == "OperationRecolte" else "")
        cls_node(g, c, lbl, abstract=(c == "OperationRecolte"))
        g.edge(c, "Thing", arrowhead="empty", color=C_ASSERT)

    cls_node(g, "DemandeMoisson", "rec:DemandeMoisson\\n(stadeMaturite)")
    cls_node(g, "DeclarationProduction", "rec:DeclarationProduction\\n(quantiteEstimeeQx)")
    g.edge("DemandeMoisson", "OperationRecolte", arrowhead="empty")
    g.edge("DeclarationProduction", "OperationRecolte", arrowhead="empty")
    # OperationRecolte abstraite : toute opération est une demande ou une déclaration
    g.edge("OperationRecolte", "DemandeMoisson", label="⊑ (DemandeMoisson ⊔\\n DeclarationProduction)",
           style="dashed", color="#8D6E63", fontcolor="#6D4C41", constraint="false")

    for c in ("BleDur", "BleTendre", "Orge", "Triticale", "Avoine"):
        cls_node(g, c, "rec:" + c)
        g.edge(c, "Culture", arrowhead="empty")
    cls_node(g, "Wilaya", "rec:Wilaya\\n(codeWilaya)")
    cls_node(g, "Commune", "rec:Commune")
    g.edge("Wilaya", "ZoneAdministrative", arrowhead="empty")
    g.edge("Commune", "ZoneAdministrative", arrowhead="empty")
    for c in ("CCLS", "AGRODRIVE", "DSA"):
        cls_node(g, c, "rec:" + c)
        g.edge(c, "Organisme", arrowhead="empty")
    for c in ("MoissonneuseBatteuse", "Tracteur", "RamasseusePresse", "Remorque", "Faucheuse"):
        cls_node(g, c, "rec:" + c)
        g.edge(c, "Machine", arrowhead="empty")

    disjoints = [("DemandeMoisson", "DeclarationProduction"),
                 ("Carte", "Wilaya"), ("Carte", "Machine"), ("Carte", "OperationRecolte"),
                 ("BleDur", "BleTendre"), ("BleDur", "Orge"),
                 ("Orge", "Triticale"), ("Triticale", "Avoine"),
                 ("Avoine", "BleTendre"),
                 ("Wilaya", "Commune"),
                 ("CCLS", "DSA"), ("AGRODRIVE", "DSA")]
    for a, b in disjoints:
        g.edge(a, b, style="dashed", color=C_DISJOINT, arrowhead="none",
               label="⊥", fontcolor=C_DISJOINT, constraint="false")
    render(g, "01_hierarchie_classes")


# ------------------------------------------------------------------------------
# Schéma 02 — ObjectProperties (géographie situeeDans/dansWilaya du diagramme)
# ------------------------------------------------------------------------------
def schema_02():
    g = base_graph("02_tbox_relations",
                   "Figure 2 — Relations binaires (ObjectProperties) : concept source → "
                   "concept cible  ·  [F] fonctionnelle  ·  inv : inverse")
    g.attr(rankdir="LR")
    union_org = g  # noop pour lisibilité
    g.node("UnionOrg", "CCLS ⊔ AGRODRIVE\\n(filler de la règle ∀traiteePar\\ndu formulaire n°1)",
           shape="box", style="filled,rounded", fillcolor="#ECEFF1", color="#78909C")
    for c, lbl, abstract in [("OperationRecolte", "rec:OperationRecolte", True),
                             ("DemandeMoisson", "rec:DemandeMoisson", False),
                             ("DeclarationProduction", "rec:DeclarationProduction", False),
                             ("Agriculteur", "rec:Agriculteur\\n(aCarteFellah)", False),
                             ("Carte", "rec:Carte\\n(numeroCarte)", False),
                             ("Parcelle", "rec:Parcelle\\n(latitude, longitude)", False),
                             ("Commune", "rec:Commune", False),
                             ("Wilaya", "rec:Wilaya", False),
                             ("Machine", "rec:Machine", False),
                             ("Organisme", "rec:Organisme", False),
                             ("Culture", "rec:Culture", False)]:
        cls_node(g, c, lbl, abstract=abstract)

    def prop(src, dst, name, extras=""):
        g.edge(src, dst, label=f"{name}{extras}", color=C_RELATION,
               fontcolor=C_RELATION, penwidth="1.4")

    prop("OperationRecolte", "Agriculteur", "faitePar", "\\n[F] inv:aFait")
    prop("Agriculteur", "Carte", "possedeCarte",
         "\\n[F] [0..1] inv:estPorteePar\\n(carte fellah recensée)")
    prop("OperationRecolte", "Parcelle", "concerneParcelle", "\\n[F] inv:concerneePar")
    prop("Parcelle", "Culture", "cultiveeEn", "\\n[F] inv:estCultiveeSur")
    prop("Parcelle", "Commune", "situeeDans", "\\n[F] (champ du diagramme cible)")
    prop("Commune", "Wilaya", "dansWilaya", "\\n[F]")
    prop("Organisme", "Wilaya", "couvreWilaya", "\\n(couverture par wilaya)")
    prop("OperationRecolte", "Organisme", "traiteePar",
         "\\n(INFÉRÉE par R1/R2 selon le canal —\\n∀traiteePar = cohérence)")
    prop("DemandeMoisson", "UnionOrg", "∀traiteePar", "\\n(règle du diagramme : CCLS ou AGRODRIVE)")
    prop("OperationRecolte", "Machine", "machineCompatibleSuggeree",
         "\\n(INFÉRÉE — chaîne concerneParcelle ∘ cultiveeEn ∘ compatibleAvec⁻)")
    prop("Machine", "Culture", "compatibleAvec", "\\n(machine adaptée à la culture)")
    prop("OperationRecolte", "Machine", "machineAffectee",
         "\\n(décision admin — ASSERTÉE, jamais inférée)")
    render(g, "02_tbox_relations")


# ------------------------------------------------------------------------------
# Schéma 03 — ABox générée depuis le graphe (224 individus ; extrait : les DEUX scénarios du diagramme)
# ------------------------------------------------------------------------------
def schema_03(g_assert):
    individus = {s for s, o in g_assert.subject_objects(RDF.type)
                 if str(s).startswith(REC_NS) and str(o).startswith(REC_NS)}
    g = base_graph("03_abox_faits",
                   f"Figure 3 — ABox : {len(individus)} individus (ellipses), rdf:type "
                   "(pointillé), relations (bleu), littéraux principaux (notes)")
    g.attr(rankdir="LR", nodesep="0.2", ranksep="0.45", overlap="false")

    LITS = {"aCarteFellah", "nom", "prenom", "telephone", "nomZone", "codeWilaya",
            "superficieHa", "stadeMaturite", "quantiteEstimeeQx", "dateOperation",
            "nomMachine", "nomOrganisme", "referenceSuivi", "statutTraitement"}

    def local(uri):
        s = str(uri)
        return s[len(REC_NS):] if s.startswith(REC_NS) else qname(uri)

    def qname(uri):
        s = str(uri)
        return s if not s.startswith(REC_NS) else "rec:" + s[len(REC_NS):]

    classes_domaine = {o for s, o in g_assert.subject_objects(RDF.type)
                       if str(o).startswith(REC_NS)}
    for c in sorted(classes_domaine, key=str):
        g.node("C_" + local(c), "rec:" + local(c), shape="box", style="filled,rounded",
               fillcolor=C_PRIMITIVE, color="#7F8C8D")
    for i in sorted(individus, key=str):
        g.node(local(i), local(i), shape="ellipse", style="filled",
               fillcolor=C_INDIVIDU, color="#1E7E34")
    for s, o in g_assert.subject_objects(RDF.type):
        if str(s).startswith(REC_NS) and str(o).startswith(REC_NS):
            g.edge(local(s), "C_" + local(o), style="dotted", color="#AAAAAA", arrowhead="vee")
    for s, p, o in g_assert:
        ps = str(p)
        if not ps.startswith(REC_NS) or not str(s).startswith(REC_NS):
            continue
        prop_name = ps[len(REC_NS):]
        if str(o).startswith(REC_NS):
            g.edge(local(s), local(o), label=prop_name, color=C_RELATION,
                   fontcolor=C_RELATION, fontsize="9")
        elif prop_name in LITS:
            g.node(f"L_{local(s)}_{prop_name}", f"{prop_name} = {o}", shape="note",
                   style="filled", fillcolor=C_LITERAL, color="#B7950B", fontsize="9")
            g.edge(local(s), f"L_{local(s)}_{prop_name}", color="#B7950B",
                   arrowhead="none", style="dotted")
    render(g, "03_abox_faits")


# ------------------------------------------------------------------------------
# Schéma 04 — Inférences du raisonneur (DIFF réel asserté/inféré)
# ------------------------------------------------------------------------------
def schema_04(g_assert, g_inf):
    g = base_graph("04_raisonneur_inferences",
                   "Figure 4 — Inférences du raisonneur owlrl  ·  "
                   "vert pointillé = arête absente du graphe asserté, présente après inférence")
    g.attr(rankdir="LR")
    acteur = ["karim", "yamina", "demande1", "declaration1", "parcelle1",
              "culture_BleDur_P1", "moissonneuse1", "declar_B03", "mb_01",
              "culture_BleDur_A12", "mb_03", "parcelle_A12",
              "Agrodrive", "mb_06"]
    for n in acteur:
        g.node(n, n, shape="ellipse", style="filled", fillcolor=C_INDIVIDU, color="#1E7E34")
    for c, lab in [("C_M", "rec:Machine"), ("C_O", "rec:OperationRecolte")]:
        g.node(c, lab, shape="box", style="filled,rounded", fillcolor=C_PRIMITIVE,
               color="#7F8C8D")

    g.node("L_mb", "rdf:type MoissonneuseBatteuse (asserté)", shape="note", style="filled",
           fillcolor=C_LITERAL, color="#B7950B", fontsize="9")
    g.edge("mb_01", "L_mb", color="#B7950B", arrowhead="none", style="dotted")
    # prémisses assertées (gris fin)
    g.edge("demande1", "karim", label="faitePar\\n(asserté — canal n°1, aCarteFellah = vrai)",
           color="#AAAAAA", fontcolor="#888888", constraint="false")
    g.edge("declaration1", "yamina", label="faitePar\\n(asserté — canal n°2, aCarteFellah = faux)",
           color="#AAAAAA", fontcolor="#888888", constraint="false")
    g.edge("demande1", "parcelle1", label="concerneParcelle\\n(asserté)", color="#AAAAAA",
           fontcolor="#888888")
    g.edge("parcelle1", "culture_BleDur_P1", label="cultiveeEn\\n(asserté)", color="#AAAAAA",
           fontcolor="#888888")
    g.edge("moissonneuse1", "culture_BleDur_P1", label="compatibleAvec\\n(asserté)", color="#AAAAAA",
           fontcolor="#888888")
    g.edge("demande1", "parcelle1", label="", color="#AAAAAA", style="invis")

    inferees = [
        ("moissonneuse1", "C_M", "rdf:type\\n(inféré : MoissonneuseBatteuse ⊑ Machine)"),
        ("declar_B03", "C_O", "rdf:type\\n(inféré : DeclarationProduction ⊑ OperationRecolte)"),
        ("karim", "demande1", "aFait\\n(inféré : inverse de faitePar)"),
        ("demande1", "moissonneuse1",
         "machineCompatibleSuggeree\\n(INFÉRÉE : chaîne concerneParcelle ∘ cultiveeEn ∘ compatibleAvec⁻"
         " — scénario 1 du diagramme)"),
        ("demande_A12", "mb_01",
         "machineCompatibleSuggeree\\n(INFÉRÉE : blé dur → Claas Lexion 570)"),
        ("demande_A12", "mb_06",
         "machineCompatibleSuggeree\\n(2ᵉ machine INFÉRÉE : la chaîne suggère TOUTES les"
         " machines compatibles — le CHOIX revient à l'admin, machineAffectee)"),
        ("demande_A12", "Agrodrive",
         "traiteePar\\n(INFÉRÉE : règle R1 — AGRODRIVE couvre désormais 22 wilayas, dont Sétif ;\\n"
         "la CCLS de Sétif est RETIRÉE : un SEUL opérateur par wilaya — règle du 05/12)"),
        ("declar_B03", "mb_03",
         "machineCompatibleSuggeree\\n(AUCUNE : les déclarations ne reçoivent pas de machine"
         " — scénario 2)"),
    ]
    triples = {
        ("moissonneuse1", "C_M"): (rec("moissonneuse1"), RDF.type, rec("Machine")),
        ("declar_B03", "C_O"): (rec("declar_B03"), RDF.type, rec("OperationRecolte")),
        ("karim", "demande1"): (rec("karim"), rec("aFait"), rec("demande1")),
        ("demande1", "moissonneuse1"): (rec("demande1"), rec("machineCompatibleSuggeree"), rec("moissonneuse1")),
        ("demande_A12", "mb_01"): (rec("demande_A12"), rec("machineCompatibleSuggeree"), rec("mb_01")),
        ("demande_A12", "mb_06"): (rec("demande_A12"), rec("machineCompatibleSuggeree"), rec("mb_06")),
        ("demande_A12", "Agrodrive"): (rec("demande_A12"), rec("traiteePar"), rec("Agrodrive")),
    }
    for src, dst, label in inferees:
        if (src, dst) in triples:
            t = triples[(src, dst)]
            if not ((t in g_inf) and (t not in g_assert)):
                continue
        elif src == "declar_B03" and dst == "mb_03":
            # vérification négative : AUCUNE machineCompatibleSuggeree inférée pour les déclarations
            if any(True for _ in g_inf.objects(rec("declar_B03"), rec("machineCompatibleSuggeree"))):
                continue
        g.edge(src, dst, label=label, color=C_INFERED, fontcolor=C_INFERED,
               style="dashed", penwidth="2")
    render(g, "04_raisonneur_inferences")


# ------------------------------------------------------------------------------
# Schéma 05 — Conflit T2 (titre = booléen calculé)
# ------------------------------------------------------------------------------
def schema_05(g_assert):
    g_conf = copy.deepcopy(g_assert)
    g_conf.add((rec("declar_BAD"), RDF.type, rec("DeclarationProduction")))
    g_conf.add((rec("declar_BAD"), rec("faitePar"), rec("karim")))
    owlrl.DeductiveClosure(owlrl.OWLRL_Semantics).expand(g_conf)
    TRUE = __import__("rdflib").Literal(True, datatype=__import__("rdflib").XSD.boolean)
    FALSE = __import__("rdflib").Literal(False, datatype=__import__("rdflib").XSD.boolean)
    conflit = bool(g_conf.query(
        PREFIX + 'ASK { ?a rec:aCarteFellah "true"^^xsd:boolean ; '
                 'rec:aCarteFellah "false"^^xsd:boolean }'))
    karim_vrai = (rec("karim"), rec("aCarteFellah"), TRUE) in g_conf
    karim_faux = (rec("karim"), rec("aCarteFellah"), FALSE) in g_conf

    titre = (f"Figure 5 — Scénario T2a : declar_BAD (DeclarationProduction, faitePar karim)\\n"
             f"ASK conflit = {conflit}  →  ABox INCONSISTANTE "
             f"(aCarteFellah vrai={karim_vrai}, faux={karim_faux})")
    g = base_graph("05_raisonneur_conflit", titre)
    g.attr(rankdir="TB")

    g.node("declar_BAD", "declar_BAD", shape="ellipse", style="filled",
           fillcolor=C_INDIVIDU, color="#1E7E34")
    g.node("demande1", "demande1", shape="ellipse", style="filled",
           fillcolor=C_INDIVIDU, color="#1E7E34")
    g.node("karim", "karim", shape="ellipse", style="filled",
           fillcolor="#FADBD8", color=C_CONFLICT, penwidth="2")
    g.node("DM", "rec:DemandeMoisson\\n(formulaire n°1)", shape="box",
           style="filled,rounded", fillcolor=C_PRIMITIVE)
    g.node("DP", "rec:DeclarationProduction\\n(formulaire n°2)", shape="box",
           style="filled,rounded", fillcolor=C_PRIMITIVE)
    g.node("AVC", "∀faitePar : aCarteFellah = vrai\\n(fillers hasValue du diagramme)", shape="box",
           style="filled,bold", fillcolor=C_DEFINED)
    g.node("ASC", "∀faitePar : aCarteFellah = faux\\n(fillers hasValue du diagramme)", shape="box",
           style="filled,bold", fillcolor=C_DEFINED)
    g.node("L_vrai", 'aCarteFellah = vrai  (asserté — canal n°1)', shape="note",
           style="filled", fillcolor=C_LITERAL, color="#B7950B", fontsize="9")
    g.node("L_faux", 'aCarteFellah = faux  (INFÉRÉ par le raisonneur —\\n'
           'matérialisation du filler hasValue)', shape="note", style="filled",
           fillcolor=C_LITERAL, color="#B7950B", fontsize="9")

    g.edge("demande1", "DM", label="rdf:type\\n(asserté)", style="dashed", color="#7F8C8D")
    g.edge("demande1", "karim", label="faitePar (asserté — canal n°1)",
           color="#AAAAAA", fontcolor="#888888")
    g.edge("declar_BAD", "DP", label="rdf:type\\n(asserté)", style="dashed", color="#7F8C8D")
    g.edge("declar_BAD", "karim", label="faitePar  ◀ assertion conflictuelle (canal n°2)",
           color=C_CONFLICT, fontcolor=C_CONFLICT, penwidth="2.2")
    g.edge("karim", "AVC", label="∈ filler vrai\\n(règle ∀faitePar de la demande)",
           color=C_INFERED, fontcolor=C_INFERED, style="dashed", penwidth="2")
    g.edge("karim", "ASC", label="∈ filler faux\\n(règle ∀faitePar de la déclaration)",
           color=C_INFERED, fontcolor=C_INFERED, style="dashed", penwidth="2")
    g.edge("karim", "L_vrai", color="#B7950B", arrowhead="none", style="dotted")
    g.edge("karim", "L_faux", color=C_INFERED, style="dashed")
    g.edge("AVC", "ASC", label="⊥ même booléen\\nfonctionnel [1..1]", style="dashed",
           color=C_DISJOINT, fontcolor=C_DISJOINT, arrowhead="none", dir="none",
           constraint="false")
    render(g, "05_raisonneur_conflit")


def main():
    print("=" * 72)
    print("GÉNÉRATION DES 5 SCHÉMAS (diagramme cible)")
    print("=" * 72)
    g = build_ontology()
    g_inf = copy.deepcopy(g)
    owlrl.DeductiveClosure(owlrl.OWLRL_Semantics).expand(g_inf)
    schema_01()
    schema_02()
    schema_03(g)
    schema_04(g, g_inf)
    schema_05(g)
    print("\n" + "=" * 72)
    print("BILAN : 5 schémas générés dans ./sortie/ (Figures 1–5 du rapport).")


if __name__ == "__main__":
    main()
