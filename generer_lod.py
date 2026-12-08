#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""generer_lod.py — Documentation HTML Linked Data de l'ontologie Récolte.

Révision « LOD Pages » du 08/12 (demande de l'utilisateur) : rendre TOUTES
les URI de l'ontologie accessibles sur le Web via GitHub Pages, sans
modifier le moindre identifiant.

PRINCIPE
  Le namespace local est https://amayas67.github.io/ontologie-recolte/recolte#
  et l'IRI de l'ontologie est …/recolte. GitHub Pages (Jekyll, pretty URLs)
  sert recolte.html à l'URL https://amayas67.github.io/ontologie-recolte/recolte
  — c'est donc CE document qui répond à l'IRI de l'ontologie, et chaque
  URI à fragment (…/recolte#declar_B03) y trouve l'ancre id="declar_B03" :
  le navigateur affiche la fiche et s'y positionne directement.

ENTRÉES (aucune modification, lecture seule)
  - recolte.ttl              : le canon (TBox + ABox)
  - recolte-alignements.ttl  : owl:sameAs Wikidata (wilayas + communes)

SORTIES
  - recolte.html : une fiche par ressource NOMMÉE du namespace local
    (ontologie, classes, propriétés objet/données, individus), ancre
    = fragment exact de l'URI, liens internes cliquables, liens externes
    (AGROVOC, Wikidata, DBpedia…) sortants, restrictions OWL rendues en
    lisible (cardinalités, ∀/∃, hasValue, chaînes de propriétés).
  - recolte.owl  : export RDF/XML du canon (statique, pour Protégé et la
    demande n°6 : le fichier reste accessible sur Pages ; le TTL reste la
    source de vérité — cf. révision 07/12).

AUCUN backend : pages statiques compatibles GitHub Pages.
Le fichier est volontairement mono-document (pas de Jekyll _data) pour
rester déployable tel quel."""

import html
import os
import re
from collections import defaultdict

from rdflib import Graph, URIRef, BNode, Literal
from rdflib.namespace import RDF, RDFS, OWL, XSD

HERE = os.path.dirname(os.path.abspath(__file__))
TTL = os.path.join(HERE, "recolte.ttl")
ALIGN = os.path.join(HERE, "recolte-alignements.ttl")
OUT_HTML = os.path.join(HERE, "recolte.html")
OUT_OWL = os.path.join(HERE, "recolte.owl")

SITE = "https://amayas67.github.io/ontologie-recolte"
BASE = SITE + "/recolte"          # IRI de l'ontologie (NE PAS MODIFIER)
NS = BASE + "#"                   # namespace local (NE PAS MODIFIER)

# --- Chargement (lecture seule) ---------------------------------------------
g = Graph()
g.parse(TTL, format="turtle")
align = Graph()
if os.path.exists(ALIGN):
    align.parse(ALIGN, format="turtle")

# --- Recensement des ressources locales nommées -----------------------------
# Toute URI du namespace citée en sujet ou objet (l'ontologie elle-même
# incluse). Les blank nodes ne sont pas des ressources adressables : elles
# sont rendues À L'INTÉRIEUR de la fiche de leur classe/propriété hôte.
ressources = set()
for s, p, o in g:
    for x in (s, o):
        if isinstance(x, URIRef) and (str(x).startswith(NS) or str(x) == BASE):
            ressources.add(x)
for s, p, o in align:
    for x in (s, o):
        if isinstance(x, URIRef) and str(x).startswith(NS):
            ressources.add(x)

frag = lambda u: str(u)[len(NS):] if str(u).startswith(NS) else None


def _kind(u):
    """Catégorie d'affichage d'une ressource locale."""
    if str(u) == BASE:
        return "ontology"
    # str() sur les types pour la comparaison (rdflib URIRef == str est
    # toujours faux : bug de la 1re passe — les classes étaient affichées
    # « Individu »)
    types = {str(t) for t in g.objects(u, RDF.type)}
    if str(OWL.Class) in types or str(RDFS.Class) in types:
        return "class"
    if str(OWL.ObjectProperty) in types:
        return "oprop"
    if str(OWL.DatatypeProperty) in types:
        return "dprop"
    if str(OWL.AnnotationProperty) in types:
        return "aprop"
    return "individual"


# Annotations à afficher en tête de fiche (prédicat → libellé français)
ANNOTATIONS = [
    (RDFS.label, "Libellé"),
    (RDFS.comment, "Commentaire"),
    (RDFS.seeAlso, "Voir aussi"),
    (OWL.versionInfo, "Version"),
    (OWL.equivalentProperty, "Propriété équivalente"),
]

# Propriétés de la TBox affichées dans les fiches (prédicat → libellé)
TBOX_ROWS = [
    (RDFS.subClassOf, "Sous-classe de"),
    (RDFS.subPropertyOf, "Sous-propriété de"),
    (RDFS.domain, "Domaine"),
    (RDFS.range, "Portée (range)"),
    (OWL.inverseOf, "Propriété inverse"),
    (OWL.equivalentClass, "Classe équivalente"),
    (OWL.disjointWith, "Disjointe de"),
    (OWL.propertyChainAxiom, "Chaîne de propriétés"),
    (OWL.FunctionalProperty, "Fonctionnelle"),
    (OWL.InverseFunctionalProperty, "Inverse-fonctionnelle"),
    (OWL.TransitiveProperty, "Transitive"),
    (OWL.SymmetricProperty, "Symétrique"),
]

# libellés courts des prédicats externes usuels pour les fiches individus
PRED_SHORT = {
    str(RDF.type): "type",
    str(RDFS.label): "label",
    str(RDFS.comment): "commentaire",
    str(RDFS.seeAlso): "voir aussi",
    str(OWL.sameAs): "identique à (sameAs)",
    str(OWL.versionInfo): "version",
}


def short_pred(p):
    p = str(p)
    if p in PRED_SHORT:
        return PRED_SHORT[p]
    if p.startswith(NS):
        return frag(p)
    return re.sub(r"^.*[/#]", "", p)


# --- Rendu -------------------------------------------------------------------
def esc(x):
    return html.escape(str(x), quote=True)


def anchor_id(u):
    """Ancre HTML exacte : le fragment de l'URI, échappé pour HTML.
    (fragments du canon : ASCII [A-Za-z0-9_] — échappement de sécurité)."""
    f = frag(u)
    return esc(f) if f is not None else esc("ontologie")


def link_uri(u):
    """Lien cliquable : interne si local (ancre), externe sinon."""
    s = str(u)
    if s.startswith(NS) and URIRef(s) in ressources:
        f = frag(s)
        return (f'<a class="l" href="#{esc(f)}">{esc(f)}</a>')
    if s == BASE:
        return f'<a class="l" href="#ontologie">ontologie</a>'
    label = re.sub(r"^.*[/#]", "", s) or s
    cls = "ext"
    if "agrovoc" in s:
        cls += " agrovoc"
    elif "wikidata" in s:
        cls += " wikidata"
    return f'<a class="{cls}" href="{esc(s)}" target="_blank" rel="noopener">{esc(label)}</a>'


def render_term(t):
    """Valeur d'un triplet : URI locale = lien interne, URI externe = lien
    sortant, littéral = texte avec datatype, bnode = rendu lisible."""
    if isinstance(t, URIRef):
        return link_uri(t)
    if isinstance(t, Literal):
        v = esc(t)
        dt = f" ^^{esc(str(t.datatype).split('#')[-1])}" if t.datatype else ""
        lang = f" @{t.language}" if t.language else ""
        return f"<code>{v}</code><small>{dt}{lang}</small>"
    return f"<em>(nœud anonyme)</em>"


def render_restriction(bn):
    """Restriction OWL rendue en lisible : minCardinality, ∀, ∃, hasValue…"""
    onp = next(g.objects(bn, OWL.onProperty), None)
    parts = []
    if onp is not None:
        parts.append(link_uri(onp))
    if (bn, OWL.minCardinality, None) in g:
        parts.append("≥ " + esc(next(g.objects(bn, OWL.minCardinality))))
    if (bn, OWL.maxCardinality, None) in g:
        parts.append("≤ " + esc(next(g.objects(bn, OWL.maxCardinality))))
    avf = next(g.objects(bn, OWL.allValuesFrom), None)
    if avf is not None:
        parts.append("uniquement des " + link_uri(avf))
    svf = next(g.objects(bn, OWL.someValuesFrom), None)
    if svf is not None:
        parts.append("au moins un(e) " + link_uri(svf))
    hv = next(g.objects(bn, OWL.hasValue), None)
    if hv is not None:
        parts.append("valeur " + render_term(hv))
    if not parts:
        # restriction exotique : montrer les couples prédicat/valeur bruts
        parts = [f"{short_pred(p)} {render_term(o)}"
                 for p, o in g.predicate_objects(bn)]
    return "<em>restriction :</em> " + " ; ".join(parts)


def render_list(bn):
    """Liste RDF (unionOf/intersectionOf/propertyChainAxiom)."""
    items = []
    for it in g.items(bn):
        if isinstance(it, BNode):
            # maillon inverse d'une chaîne (bnode owl:inverseOf p)
            inv = next(g.objects(it, OWL.inverseOf), None)
            if inv is not None:
                items.append("inverse de " + link_uri(inv))
            else:
                items.append(render_restriction(it))
        else:
            items.append(link_uri(it))
    return " ∘ ".join(items) if items else "<em>(liste vide)</em>"


def tbox_object(u, p, o):
    """Objet d'un triplet TBox, rendu selon sa nature."""
    if isinstance(o, BNode):
        if (o, OWL.unionOf, None) in g:
            return "<em>union de</em> ( " + render_list(
                next(g.objects(o, OWL.unionOf))) + " )"
        if (o, OWL.intersectionOf, None) in g:
            return "<em>intersection de</em> ( " + render_list(
                next(g.objects(o, OWL.intersectionOf))) + " )"
        if (o, OWL.inverseOf, None) in g:
            return "inverse de " + link_uri(
                next(g.objects(o, OWL.inverseOf)))
        return render_restriction(o)
    return render_term(o)


def card(u, kind):
    """Fiche HTML complète d'une ressource."""
    uri = str(u)
    a_id = anchor_id(u)
    # titre lisible
    label = next((g.value(u, RDFS.label) for _ in [0]
                  if g.value(u, RDFS.label) is not None), None)
    if kind == "ontology":
        titre = "Ontologie Récolte"
        sous = BASE
    else:
        titre = frag(u) if kind != "class" and kind != "individual" else (
            frag(u))
        sous = uri
    types = sorted({str(t) for t in g.objects(u, RDF.type)})
    type_lbl = {"ontology": "Ontologie (owl:Ontology)",
                "class": "Classe OWL",
                "oprop": "Propriété objet",
                "dprop": "Propriété de données",
                "aprop": "Propriété d'annotation",
                "individual": "Individu"}
    h = [f'<section class="fiche" id="{a_id}" data-uri="{esc(uri)}">']
    h.append(f'<h3>{esc(str(label) if label else titre)}</h3>'
             if label else f'<h3>{esc(titre)}</h3>')
    h.append(f'<p class="kind">{type_lbl[kind]}</p>')
    h.append(f'<p class="uri">{esc(uri)}</p>')
    # types rdf explicites (hors owl:NamedIndividual génériques)
    inter = [t for t in types
             if t not in (str(OWL.NamedIndividual),)]
    if inter:
        tl = []
        for t in inter:
            tu = URIRef(t)
            if str(tu).startswith(NS) and tu in ressources:
                tl.append(link_uri(tu))
            else:
                tl.append(f'<a class="ext" href="{esc(t)}" target="_blank" '
                          f'rel="noopener">{esc(t.split("#")[-1])}</a>')
        h.append('<p class="types">type : ' + " ; ".join(tl) + "</p>")

    # annotations
    rows = []
    for p, lbl in ANNOTATIONS:
        for o in sorted(g.objects(u, p), key=str):
            rows.append((lbl, render_term(o)))
    # TBox
    for p, lbl in TBOX_ROWS:
        for o in g.objects(u, p):
            rows.append((lbl, tbox_object(u, p, o)))
    # alignements externes (sameAs Wikidata)
    for o in sorted(align.objects(u, OWL.sameAs), key=str):
        rows.append(("Correspondance externe", render_term(o)))
    # toute autre propriété (individus : valeurs assertion ; classes :
    # rien de plus) — on liste les prédicats non encore affichés
    shown = {str(p) for p, _ in ANNOTATIONS} | {str(p) for p, _ in TBOX_ROWS}
    shown |= {str(RDF.type), str(OWL.sameAs)}
    others = defaultdict(list)
    for p, o in g.predicate_objects(u):
        if str(p) in shown or isinstance(p, BNode):
            continue
        others[p].append(o)
    for p in sorted(others, key=str):
        for o in sorted(others[p], key=str):
            plbl = short_pred(p)
            if str(p).startswith(NS):
                plbl = link_uri(p)
            else:
                plbl = f'<a class="ext" href="{esc(p)}" target="_blank" ' \
                       f'rel="noopener">{esc(short_pred(p))}</a>'
            rows.append((plbl, render_term(o)))
    # relations entrantes (qui pointe cette ressource ?) — synthèse utile
    # pour la navigation (limitée aux prédicats du namespace)
    incoming = defaultdict(set)
    for s, p, o in g:
        if o == u and isinstance(s, URIRef) and str(s).startswith(NS):
            incoming[p].add(s)
    if incoming:
        inc = []
        for p in sorted(incoming, key=str):
            srcs = sorted(link_uri(s) for s in incoming[p])
            inc.append(f"{link_uri(p)} ← " + ", ".join(srcs[:12])
                       + ("…" if len(srcs) > 12 else ""))
        rows.append(("Relations entrantes", "<br>".join(inc)))

    if rows:
        h.append("<table>")
        for lbl, val in rows:
            h.append(f"<tr><th>{lbl}</th><td>{val}</td></tr>")
        h.append("</table>")
    h.append("</section>")
    return "\n".join(h)


# --- Assemblage du document --------------------------------------------------
ordre = {"ontology": 0, "class": 1, "oprop": 2, "dprop": 3, "aprop": 4,
         "individual": 5}
sections = {k: [] for k in ordre}
for u in sorted(ressources, key=lambda x: (ordre[_kind(x)], str(x))):
    sections[_kind(u)].append(u)

titres = {"ontology": "Ontologie", "class": "Classes OWL",
          "oprop": "Propriétés objet", "dprop": "Propriétés de données",
          "aprop": "Propriétés d'annotation", "individual": "Individus"}

n_fiches = 0
body = []
sommaire = []
for k in ("ontology", "class", "oprop", "dprop", "aprop", "individual"):
    if not sections[k]:
        continue
    ancre = "section-" + k
    sommaire.append(f'<a href="#{ancre}">{titres[k]} '
                    f'({len(sections[k])})</a>')
    body.append(f'<h2 id="{ancre}">{titres[k]} '
                f'<small>({len(sections[k])})</small></h2>')
    for u in sections[k]:
        body.append(card(u, k))
        n_fiches += 1

doc = f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ontologie Récolte — répertoire des ressources (LOD)</title>
<meta name="description" content="Documentation HTML de toutes les URI de l'ontologie Récolte : classes, propriétés et individus, avec ancre par fragment d'URI.">
<style>
:root {{ --border:#d8d8de; --bg:#fafafa; --accent:#2f6f4e; --code:#f4f4f6; }}
* {{ box-sizing:border-box; }}
body {{ font-family:system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;
       margin:0; color:#1c1c22; background:#fff; line-height:1.55; }}
header {{ background:var(--bg); border-bottom:1px solid var(--border);
         padding:1rem 1.2rem; }}
header h1 {{ margin:0; font-size:1.25rem; }}
header p {{ margin:.2rem 0 0; color:#555; font-size:.9rem; }}
nav {{ padding:.6rem 1.2rem; background:#fff; border-bottom:1px solid var(--border);
      font-size:.9rem; display:flex; flex-wrap:wrap; gap:.4rem .9rem; }}
nav a {{ color:var(--accent); text-decoration:none; }}
main {{ padding:1rem 1.2rem; max-width:60rem; }}
h2 {{ font-size:1.05rem; margin:1.6rem 0 .6rem; color:var(--accent);
     border-bottom:2px solid var(--accent); padding-bottom:.2rem; }}
.fiche {{ border:1px solid var(--border); border-radius:8px;
         margin:.7rem 0; padding:.8rem 1rem; background:#fff;
         scroll-margin-top:5rem; }}
.fiche:target {{ outline:3px solid #ffd54f; }}
.fiche h3 {{ margin:0 0 .1rem; font-size:1rem; }}
.fiche .kind {{ margin:0; color:var(--accent); font-size:.8rem;
               font-weight:600; text-transform:uppercase; letter-spacing:.03em; }}
.fiche .uri {{ margin:.1rem 0 .4rem; font-size:.78rem; color:#666;
              word-break:break-all; }}
.fiche .types {{ font-size:.82rem; margin:.2rem 0 .4rem; }}
table {{ border-collapse:collapse; width:100%; font-size:.85rem; }}
th, td {{ border:1px solid var(--border); padding:.3rem .5rem;
         text-align:left; vertical-align:top; }}
th {{ background:var(--code); width:11rem; }}
a.l {{ color:var(--accent); text-decoration:none; border-bottom:1px dotted; }}
a.ext {{ color:#27408b; text-decoration:none; border-bottom:1px dotted; }}
a.ext.wikidata {{ color:#337ab7; }}
a.ext.agrovoc {{ color:#1a7f37; }}
code {{ background:var(--code); padding:.05rem .3rem; border-radius:4px;
       font-size:.85em; }}
small {{ color:#777; }}
footer {{ border-top:1px solid var(--border); padding:1rem 1.2rem;
         font-size:.82rem; color:#555; background:var(--bg); }}
@media (max-width:640px) {{
  th {{ width:auto; display:block; }}
  th, td {{ display:block; width:100%; }}
  main {{ padding:.8rem; }}
}}
</style>
</head>
<body>
<header>
  <h1>🌾 Ontologie « Récolte » — répertoire des ressources</h1>
  <p>Documentation Linked Data : chaque URI <code>{esc(BASE)}#…</code> pointe
     vers la fiche correspondante de ce document (ancre = fragment exact).</p>
</header>
<nav>
  <a href="../index.html">← Documentation</a>
  {' '.join(sommaire)}
  <a href="recolte.ttl">recolte.ttl</a>
  <a href="recolte.owl">recolte.owl</a>
  <a href="recolte_infere.ttl">recolte_infere.ttl</a>
</nav>
<main>
<p id="ontologie-note" class="note" style="font-size:.9rem;color:#555">
Ce document répond à l'IRI de l'ontologie
<code>{esc(BASE)}</code> (GitHub Pages, Jekyll pretty URL :
<code>recolte.html</code> est servi à <code>/recolte</code>). Une URI à
fragment — p. ex. <code>{esc(BASE)}#declar_B03</code> — ouvre ce document
et positionne le navigateur sur la fiche <code>declar_B03</code>.
Les fichiers RDF (<code>recolte.ttl</code>, <code>recolte.owl</code>,
<code>recolte_infere.ttl</code>) restent téléchargeables à leurs URL
habituelles.</p>
{chr(10).join(body)}
</main>
<footer>
  Ontologie « Récolte » — M2 SII, Aziz AMAYAS &amp; Hamza MELISSA —
  généré par <code>generer_lod.py</code> (rdflib, statique, sans backend).
  {n_fiches} fiches.
</footer>
</body>
</html>
"""

with open(OUT_HTML, "w", encoding="utf-8") as f:
    f.write(doc)

# --- Export RDF/XML (recolte.owl) -------------------------------------------
gowl = Graph()
for pfx, uri in g.namespaces():
    gowl.bind(pfx, uri, replace=True)
for t in g:
    gowl.add(t)
for s, p, o in align:
    gowl.add(t) if False else None
gowl.serialize(destination=OUT_OWL, format="xml", encoding="utf-8")

print(f"[LOD] ressources locales détectées : {len(ressources)}")
print(f"[LOD] fiches HTML générées         : {n_fiches}")
print(f"[LOD] recolte.html                 : {os.path.getsize(OUT_HTML)} octets")
print(f"[LOD] recolte.owl (RDF/XML)        : {os.path.getsize(OUT_OWL)} octets")
