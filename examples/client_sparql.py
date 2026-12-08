#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
examples/client_sparql.py — application tierce minimale : interroge l'endpoint SPARQL du projet
avec la seule bibliothèque standard. Serveur à lancer avant : python endpoint.py

    python examples/client_sparql.py [http://127.0.0.1:5000]
"""
import json
import sys
import urllib.parse
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5000"
PREFIX = "PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>\n"


def sparql(query):
    data = urllib.parse.urlencode({"query": PREFIX + query}).encode()
    with urllib.request.urlopen(urllib.request.Request(BASE + "/sparql", data=data)) as r:
        return json.load(r)


def short(cell):
    return cell["value"].split("#")[-1]


# 1. SELECT : demandes de moissonneuse-batteuse, auteur, wilaya (graphe inféré)
res = sparql("""SELECT ?demande ?nom ?wilaya WHERE {
  ?demande a rec:DemandeMoisson ; rec:machineCompatibleSuggeree ?m ; rec:faitePar ?a ; rec:concerneParcelle ?p .
  ?m a rec:MoissonneuseBatteuse .
  ?a rec:nom ?nom . ?p rec:localiseDans ?z . ?z a rec:Wilaya ; rec:nomZone ?wilaya }""")
print("Demandes de moissonneuse-batteuse :")
for row in res["rows"]:
    print("  ", short(row["demande"]), "|", row["nom"]["value"], "|", row["wilaya"]["value"])

# 2. SELECT avec agrégat : production déclarée par wilaya
res = sparql("""SELECT ?wilaya (SUM(?q) AS ?total) WHERE {
  ?d a rec:DeclarationProduction ; rec:quantiteEstimeeQx ?q ; rec:concerneParcelle ?p .
  ?p rec:localiseDans ?z . ?z a rec:Wilaya ; rec:nomZone ?wilaya } GROUP BY ?wilaya""")
print("Production par wilaya (qx) :")
for row in res["rows"]:
    print("  ", row["wilaya"]["value"], "|", row["total"]["value"])

# 3. ASK : le graphe est-il cohérent (aucun agriculteur à la fois avec et sans carte) ?
conflit = sparql("ASK { ?a a rec:AgriculteurAvecCarte ; a rec:AgriculteurSansCarte }")["boolean"]
print("Conflit avec/sans carte :", conflit)
