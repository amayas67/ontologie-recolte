#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_and_run.py
================================================================================
Projet : Ontologie « Récolte » — récolte des céréales en Algérie (plateforme hassad.dz)
Module : Ontologies et Web Sémantique (M2 SII) — Enseignante : Mme AIT YAKOUB
Auteurs : Aziz AMAYAS, Hamza MELISSA
Méthodologie : METHONTOLOGY. Formalisme : Logiques de description (OWL 2 DL / SROIQ(D)).

Alignée sur le DIAGRAMME CIBLE fourni par l'équipe
(ontologie-recolte-diagramme-et-scenarios.html) :
  1. Agriculteur porte le champ aCarteFellah : boolean [1..1] (plus de classes
     définies AgriculteurAvecCarte/SansCarte). Les règles du diagramme sont
     axiomatisées par allValuesFrom + hasValue :
       DemandeMoisson ⊑ ∀faitePar.(Agriculteur ⊓ aCarteFellah = vrai)
       DeclarationProduction ⊑ ∀faitePar.(Agriculteur ⊓ aCarteFellah = faux)
  2. L'organisme traitant dépend du canal :
       DemandeMoisson ⊑ ∀traiteePar.(CCLS ⊔ AGRODRIVE)
       DeclarationProduction ⊑ ∀traiteePar.DSA   (DSA = Direction des services
       agricoles — NOUVELLE sous-classe d'Organisme). traiteePar est INFÉRÉE
       (relation en pointillés du diagramme) : parcelle → commune → wilaya
       puis l'organisme du bon canal qui couvreWilaya cette wilaya (règles
       R1/R2, équivalentes SWRL, §3). Les ∀traiteePar restent des contraintes
       de COHÉRENCE : un traiteur de mauvais canal saisi à la main est détecté.
  3. La géographie suit le diagramme : parcelle situeeDans commune [1..1],
     commune dansWilaya wilaya [1..1] (plus de localiseDans transitive, plus
     de concerneCommune/concerneWilaya sur l'opération).
  4. stadeMaturite (OperationRecolte) ∈ {laiteux, pateux, complet, pretRecolte} ;
     statutTraitement ∈ {"en attente", "en cours", "traitée", "rejetée"}.
     (Révision du 05/12 : le stade de maturité est désormais collecté par les
     DEUX formulaires hassad.dz — demandes ET déclarations [1..1]. Il le faut
     pour CONVERTIR une déclaration en demande quand l'administrateur
     attribue une carte fellah à un déclarant : la demande exige le stade.)
  5. machineCompatibleSuggeree est INFÉRÉE par la chaîne
       machineCompatibleSuggeree ⊑ concerneParcelle ∘ cultiveeEn ∘ compatibleAvec⁻
     pour les DEMANDES (scénario 1 : demande1 → moissonneuse1) ; les
     déclarations (scénario 2) n'en reçoivent pas — la table compatibleAvec
     ne couvre que les cultures des demandes. La chaîne infère TOUTES les
     machines compatibles avec la culture (souvent DEUX par espèce) : le
     raisonneur ne fait que SUGGÉRER. La propriété renommée dit ce qu'elle
     est : une SUGGESTION de machine COMPATIBLE, déduite du raisonnement.
     L'AFFECTATION définitive (machineAffectee) est une DÉCISION de
     l'administrateur : il choisit UNE des machines suggérées (ou rejette le
     dossier avec motif) — propriété séparée, ASSERTÉE par lui, JAMAIS
     inférée par le raisonneur (aucune chaîne ne la produit).
  6. OperationRecolte est ABSTRAITE : ⊑ (DemandeMoisson ⊔ DeclarationProduction).
  6b. CLASSE Carte — la carte fellah devient un INDIVIDU recensé dans
      l'ABox : numeroCarte : string [1..1] (l'identifiant administratif que
      l'agriculteur saisit dans le formulaire n°1), dateDelivrance : date [0..1],
      et la relation possedeCarte : Agriculteur → Carte [0..1] (fonctionnelle,
      inverse estPorteePar) ; aCarteFellah = vrai ssi l'agriculteur possède une
      carte. À la soumission d'une DEMANDE, le raisonneur vérifie que le numéro
      saisi correspond bien à une Carte déjà recensée (mêmes nom/prénom et
      même numéro) : la cohérence titulaire/non-titulaire reste assurée par les
      règles ∀faitePar.
  6bb. REVENU ADMIN SUR LES CARTES (back-office, révision du 05/12) :
      - rec:carteRevoquee : boolean — l'administrateur peut RÉVOQUER une carte
        recensée : la carte reste dans l'ABox (historique) mais n'est plus
        valable (typée CarteRevoquee, sous-classe de Carte — pas de disjonction :
        le titre reste recensé) ; l'endpoint coupe le lien possedeCarte/
        estPorteePar dans le graphe vivant et le formulaire n°1 REFUSE ce
        numéro (« carte révoquée »).
      - rec:declarationConvertie : boolean — marqueur de la CONVERSION d'une
        déclaration en demande (l'admin attribue une carte à un déclarant :
        aCarteFellah passe à vrai, ses déclarations deviennent des demandes —
        quantiteEstimeeQx et stadeMaturite conservés [1..1] (la quantité est
        portée par OperationRecolte depuis la révision du 07/12 : les DEUX
        canaux l'estiment), traiteePar ré-inféré par R1 du DSA vers le
        CCLS/AGRODRIVE de la wilaya). L'ABox canonique n'est jamais réécrite :
        le back-office n'écrit que dans recolte_web.ttl.
  6c. WEB SÉMANTIQUE — correspondances externes VÉRIFIÉES le 30/11/2026
      (méthode, inventaire complet et candidats rejetés : CORRESPONDANCES-EXTERNES.md) :
        - AGROVOC (FAO) : 11 skos:exactMatch (4 céréales, Agriculteur, Parcelle,
          5 machines) + 3 skos:closeMatch (récolte/harvesting, culture/crops,
          commune/communes) ;
        - Wikidata : 2 skos:exactMatch (Wilaya → Q240601 wilaya d'Algérie,
          Agriculteur → Q131512 farmer) + 2 skos:closeMatch (Culture → Q235352
          crop, Parcelle → Q683595 land parcel) ;
        - owl:sameAs sur les 10 individus-wilaya (mêmes entités administratives,
          chaque QID vérifié wdt:P31 = wd:Q240601) ;
        - DBpedia : 3 skos:exactMatch de plus (Tracteur→Tractor, RamasseusePresse
          →Baler, Remorque→Trailer_(vehicle) — « Trailer » seul est le film) ;
        - rdfs:seeAlso documentaires (Harvest, Provinces_of_Algeria) ;
        - rdfs:comment (fr) sur les 25 classes — labels et structure INCHANGÉS.
      Aucun owl:equivalentClass : aucune ressource externe n'a exactement la même
      extension ET la même signification (politique détaillée au §4 du MD).
  7. ABox RICHE : 384 individus — 58 wilayas (les 10 wilayas de l'Est rejouant
     les DEUX scénarios du diagramme — karim/demande1 à Bir El Ater ;
     yamina/declaration1 à El Hammamet, wilaya de Tébessa, code 12 — PLUS les
     48 autres wilayas OFFICIELLES d'Algérie : couverture NATIONALE du réseau
     CCLS/DSA, conforme aux menus réels du site hassad.dz), 1541 communes (les 1541 communes officielles des 58 wilayas, données hassad.dz),
     30 agriculteurs, 16 cartes fellah, 40 parcelles, 40 cultures, 18 machines,
     117 organismes → 95 après la révision du 05/12 (règle « EXACTEMENT UN
     opérateur par wilaya » : 36 CCLS + 58 DSA + AGRODRIVE couvrant 22
     wilayas : Bordj, Batna et l'extension de 20 wilayas — les CCLS des 22
     wilayas AGRODRIVE sont retirées),
     40 opérations.
  8. TRENTE-SIX requêtes de compétence (queries/Q1.rq … Q36.rq) sur le graphe
    inféré — dont 2 contrôles automatiques qui doivent rester VIDES (cohérence
    de canal Q29, complétude de l'inférence Q30) et 4 sur les correspondances
    externes (Q33 inventaire, Q34 AGROVOC, Q35 fédérée AGROVOC, Q36 fédérée
    Wikidata — avec repli hors ligne documenté).
  9. (révision « requêtes » du 05/12) SEIZE requêtes NOUVELLES Q37–Q52 :
    machines disponibles, machine affectée par personne, agriculteurs avec /
    sans carte, machines libres, dossiers rejetés avec motif, statuts par
    canal, déclarations par stade, travail réalisé par machine, agriculteurs
    multi-wilayas, communes multi-parcelles, wilayas non exploitées,
    calendrier mensuel, bilan workflow complet, top machines, garde « ABox
    canonique sans patch web ». L'ABox porte AUSSI les DÉCISIONS admin
    correspondantes : machineAffectee sur les demandes « traitée » (parmi les
    machines suggérées, assertée) et motifRejet sur les dossiers « rejetée ».
 10. (révision « parc » du 06/12) RÈGLE MÉTIER : TOUTE machine est compatible
    avec AU MOINS une culture (axiome Machine ⊑ ∃compatibleAvec.Culture +
    SHACL ParcMachineShape minCount 1 + garde du back-office
    /admin/machine/ajout) ; les compatibilités de MOISSON passent par la
    sous-propriété moissonCompatibleAvec (la chaîne de suggestion ne la suit
    qu'elle : seules les moissonneuses-batteuses sont suggérées), le matériel
    d'appoint porte la propriété générale compatibleAvec.

Tests : T1 (inférences + cohérence), T2 (4 conflits métier), T3 (monde ouvert + SHACL).
================================================================================
"""

import os
import sys
import copy
from rdflib import Graph, Namespace, RDF, RDFS, OWL, XSD, URIRef, BNode, Literal
from rdflib.collection import Collection
import owlrl

HERE = os.path.dirname(os.path.abspath(__file__))

# 58 wilayas officielles : code → (nom français, nom arabe officiel) —
# données hassad.dz (API /api/wilayas, relevées le 03/12/2026). Sert au
# label bilingue « français (arabe) » des wilayas dans le TTL exporté ;
# endpoint.py importe cette table pour ses menus et ses verdicts.
WILAYAS_DZ = {
    "01": ("Adrar", "أدرار"),
    "02": ("Chlef", "الشلف"),
    "03": ("Laghouat", "الأغواط"),
    "04": ("Oum El Bouaghi", "أم البواقي"),
    "05": ("Batna", "باتنة"),
    "06": ("Béjaïa", "بجاية"),
    "07": ("Biskra", "بسكرة"),
    "08": ("Béchar", "بشار"),
    "09": ("Blida", "البليدة"),
    "10": ("Bouira", "البويرة"),
    "11": ("Tamanrasset", "تمنراست"),
    "12": ("Tébessa", "تبسة"),
    "13": ("Tlemcen", "تلمسان"),
    "14": ("Tiaret", "تيارت"),
    "15": ("Tizi Ouzou", "تيزي وزو"),
    "16": ("Alger", "الجزائر"),
    "17": ("Djelfa", "الجلفة"),
    "18": ("Jijel", "جيجل"),
    "19": ("Sétif", "سطيف"),
    "20": ("Saïda", "سعيدة"),
    "21": ("Skikda", "سكيكدة"),
    "22": ("Sidi Bel Abbès", "سيدي بلعباس"),
    "23": ("Annaba", "عنابة"),
    "24": ("Guelma", "قالمة"),
    "25": ("Constantine", "قسنطينة"),
    "26": ("Médéa", "المدية"),
    "27": ("Mostaganem", "مستغانم"),
    "28": ("M'Sila", "المسيلة"),
    "29": ("Mascara", "معسكر"),
    "30": ("Ouargla", "ورقلة"),
    "31": ("Oran", "وهران"),
    "32": ("El Bayadh", "البيض"),
    "33": ("Illizi", "إليزي"),
    "34": ("Bordj Bou Arreridj", "برج بوعريريج"),
    "35": ("Boumerdès", "بومرداس"),
    "36": ("El Tarf", "الطارف"),
    "37": ("Tindouf", "تندوف"),
    "38": ("Tissemsilt", "تيسمسيلت"),
    "39": ("El Oued", "الوادي"),
    "40": ("Khenchela", "خنشلة"),
    "41": ("Souk Ahras", "سوق أهراس"),
    "42": ("Tipaza", "تيبازة"),
    "43": ("Mila", "ميلة"),
    "44": ("Aïn Defla", "عين الدفلة"),
    "45": ("Naâma", "النعامة"),
    "46": ("Aïn Témouchent", "عين تيموشنت"),
    "47": ("Ghardaïa", "غرداية"),
    "48": ("Relizane", "غليزان"),
    "49": ("Timimoun", "تيميمون"),
    "50": ("Bordj Badji Mokhtar", "برج باجي مختار"),
    "51": ("Ouled Djellal", "أولاد جلال"),
    "52": ("Béni Abbès", "بني عباس"),
    "53": ("In Salah", "عين صالح"),
    "54": ("In Guezzam", "عين قزام"),
    "55": ("Touggourt", "تقرت"),
    "56": ("Djanet", "جانت"),
    "57": ("El M'Ghair", "المغير"),
    "58": ("El Meniaa", "المنيعة"),
}

TTL_PATH = os.path.join(HERE, "recolte.ttl")
INF_TTL_PATH = os.path.join(HERE, "recolte_infere.ttl")
QUERIES_DIR = os.path.join(HERE, "queries")
REC_NS = "https://amayas67.github.io/ontologie-recolte/recolte#"
REC = Namespace(REC_NS)
PREFIX = "PREFIX rec: <" + REC_NS + ">\n"
STADES_VALEURS = ["laiteux", "pateux", "complet", "pretRecolte"]


def rec(name):
    return URIRef(REC_NS + name)


# -----------------------------------------------------------------------------
# 1. Construction du graphe asserté (TBox + ABox)
# -----------------------------------------------------------------------------
def build_ontology():
    g = Graph()
    g.bind("rec", REC)
    g.bind("owl", OWL)
    g.bind("rdfs", RDFS)
    g.bind("xsd", XSD)

    ont = URIRef("https://amayas67.github.io/ontologie-recolte/recolte")
    g.add((ont, RDF.type, OWL.Ontology))
    g.add((ont, RDFS.label, Literal("Ontologie Récolte (diagramme cible + Web sémantique)", "fr")))

    # 1.a Classes (27 : 25 du diagramme cible + MachineSupprimee, retrait
    #      logique du parc — back-office admin de l'endpoint — et CarteRevoquee,
    #      titre invalide conservé pour l'historique, révision du 05/12)
    OperationRecolte = rec("OperationRecolte")
    DemandeMoisson = rec("DemandeMoisson")
    DeclarationProduction = rec("DeclarationProduction")
    Agriculteur = rec("Agriculteur")
    Parcelle = rec("Parcelle")
    Culture = rec("Culture")
    BleDur, BleTendre, Orge, Triticale, Avoine = (rec(x) for x in
                                                  ("BleDur", "BleTendre", "Orge", "Triticale", "Avoine"))
    ZoneAdministrative, Wilaya, Commune = (rec(x) for x in ("ZoneAdministrative", "Wilaya", "Commune"))
    Machine = rec("Machine")
    MoissonneuseBatteuse, Tracteur, RamasseusePresse, Remorque, Faucheuse = (
        rec(x) for x in ("MoissonneuseBatteuse", "Tracteur", "RamasseusePresse", "Remorque", "Faucheuse"))
    Organisme, CCLS, AGRODRIVE, DSA = (rec(x) for x in ("Organisme", "CCLS", "AGRODRIVE", "DSA"))
    Carte = rec("Carte")

    classes_ordre = [
        (OperationRecolte, "Opération de récolte (abstraite)"),
        (DemandeMoisson, "Demande d'une moissonneuse-batteuse (formulaire hassad.dz n°1)"),
        (DeclarationProduction, "Déclaration de production en quintaux (formulaire hassad.dz n°2)"),
        (Agriculteur, "Agriculteur"),
        (Carte, "Carte fellah (بطاقة الفلاح) — titre individuel recensé dans l'ABox"),
        (Parcelle, "Parcelle agricole"),
        (Culture, "Culture"), (BleDur, "Blé dur"), (BleTendre, "Blé tendre"), (Orge, "Orge"),
        (Triticale, "Triticale"), (Avoine, "Avoine"),
        (ZoneAdministrative, "Zone administrative"), (Wilaya, "Wilaya"), (Commune, "Commune"),
        (Machine, "Machine agricole"),
        (MoissonneuseBatteuse, "Moissonneuse-batteuse"), (Tracteur, "Tracteur"),
        (RamasseusePresse, "Ramasseuse-presse"), (Remorque, "Remorque"), (Faucheuse, "Faucheuse"),
        (Organisme, "Organisme"), (CCLS, "CCLS"), (AGRODRIVE, "AGRODRIVE"),
        (DSA, "DSA (Direction des services agricoles)"),
    ]
    for c, lbl in classes_ordre:
        g.add((c, RDF.type, OWL.Class))
        g.add((c, RDFS.label, Literal(lbl, "fr")))

    subs = [
        (DemandeMoisson, OperationRecolte), (DeclarationProduction, OperationRecolte),
        (BleDur, Culture), (BleTendre, Culture), (Orge, Culture),
        (Avoine, Culture), (Triticale, Culture),
        (Wilaya, ZoneAdministrative), (Commune, ZoneAdministrative),
        (MoissonneuseBatteuse, Machine), (Tracteur, Machine), (RamasseusePresse, Machine),
        (Remorque, Machine), (Faucheuse, Machine),
        (CCLS, Organisme), (AGRODRIVE, Organisme), (DSA, Organisme),
    ]
    for sub, sup in subs:
        g.add((sub, RDFS.subClassOf, sup))

    # 1.b ObjectProperties (12)
    def obj_prop(name, label, domain=None, range_=None, inverse=None, functional=False):
        p = rec(name)
        g.add((p, RDF.type, OWL.ObjectProperty))
        g.add((p, RDFS.label, Literal(label, "fr")))
        if domain is not None:
            g.add((p, RDFS.domain, domain))
        if range_ is not None:
            g.add((p, RDFS.range, range_))
        if functional:
            g.add((p, RDF.type, OWL.FunctionalProperty))
        if inverse:
            inv = rec(inverse)
            g.add((p, OWL.inverseOf, inv))
            g.add((inv, RDF.type, OWL.ObjectProperty))
            g.add((inv, OWL.inverseOf, p))
            g.add((inv, RDFS.label, Literal("inverse de " + label, "fr")))
        return p

    obj_prop("faitePar", "faite par", OperationRecolte, Agriculteur, inverse="aFait", functional=True)
    obj_prop("concerneParcelle", "concerne la parcelle", OperationRecolte, Parcelle,
             inverse="concerneePar", functional=True)
    obj_prop("cultiveeEn", "cultivée en", Parcelle, Culture, inverse="estCultiveeSur", functional=True)
    # Carte fellah : la relation Agriculteur → Carte [0..1] (fonctionnelle :
    # au plus une carte par agriculteur ; un agriculteur sans carte n'a pas la
    # relation). Inverse : estPorteePar. aCarteFellah = vrai ⟺ possedeCarte une
    # Carte ; les DEUX restent cohérents (règle R3 d'inférence, §3).
    obj_prop("possedeCarte", "possède la carte fellah (بطاقة الفلاح)", Agriculteur, Carte,
             inverse="estPorteePar", functional=True)
    # Géographie du diagramme cible : situeeDans (Parcelle→Commune) et
    # dansWilaya (Commune→Wilaya), toutes deux fonctionnelles [1..1].
    obj_prop("situeeDans", "située dans (commune)", Parcelle, Commune, functional=True)
    obj_prop("dansWilaya", "dans la wilaya", Commune, Wilaya, functional=True)
    obj_prop("couvreWilaya", "couvre la wilaya", Organisme, Wilaya)
    # traiteePar : INFÉRÉE (relation en pointillés du diagramme) — jamais saisie.
    # Règles R1/R2 (§3, équivalentes SWRL) : l'organisme du bon canal qui
    # couvre la wilaya de la parcelle. Contraintes ∀traiteePar : §1.d.
    tp = obj_prop("traiteePar", "traitée par (INFÉRÉE selon le canal et la wilaya)",
                  OperationRecolte, Organisme)
    g.add((tp, RDFS.comment, Literal(
        "R1: DemandeMoisson(?d) ^ concerneParcelle(?d,?p) ^ situeeDans(?p,?c) ^ "
        "dansWilaya(?c,?w) ^ couvreWilaya(?o,?w) ^ (CCLS(?o) v AGRODRIVE(?o)) -> traiteePar(?d,?o). "
        "R2: DeclarationProduction(?d) ^ ... ^ couvreWilaya(?o,?w) ^ DSA(?o) -> traiteePar(?d,?o).", "fr")))
    # machineCompatibleSuggeree : INFÉRÉE par le raisonneur — jamais saisie.
    # C'est la SUGGESTION de machine adaptée à la culture de la parcelle ;
    # l'AFFECTATION définitive (machineAffectee, ci-dessous) est une décision
    # de l'administrateur, ASSERTÉE — jamais déduite.
    obj_prop("machineCompatibleSuggeree",
             "machine compatible suggérée (INFÉRÉE par le raisonneur)",
             OperationRecolte, Machine)
    # machineAffectee : DÉCISION de l'administrateur — propriété ASSERTÉE
    # (back-office), jamais inférée : aucune chaîne de propriétés ne la
    # produit. Le raisonneur ne fait que suggérer les machines compatibles
    # (machineCompatibleSuggeree) ; affecter la machine définitive reste un
    # choix humain.
    ma = obj_prop("machineAffectee",
                  "machine affectée (DÉCISION de l'administrateur — assertée)",
                  OperationRecolte, Machine)
    # (révision « parc » du 06/12) UNE MACHINE = UN SEUL AGRICULTEUR À LA
    # FOIS : machineAffectee est INVERSE-FONCTIONNELLE — chaque machine
    # n'est affectée qu'à AU PLUS UN dossier (prp-ifp : deux dossiers
    # pointant la même machine seraient identifiés). Pour réaffecter une
    # machine, l'ADMINISTRATEUR marque d'abord le dossier « machine
    # reprise » (rec:machineReprise, cf. marqueurs) : l'affectation est
    # coupée du graphe vivant et la machine redevient disponible. Vérifié
    # par T1 (37), la forme SHACL AffectationUniqueShape et la garde de
    # /admin/decision.
    g.add((ma, RDF.type, OWL.InverseFunctionalProperty))
    g.add((ma, RDFS.comment, Literal(
        "Affectation DÉFINITIVE d'une machine à une opération : décision de "
        "l'administrateur, ASSERTÉE dans le graphe (jamais inférée par le "
        "raisonneur). Le raisonnement ne produit que machineCompatibleSuggeree "
        "(machines compatibles avec la culture de la parcelle) — c'est à "
        "l'administrateur de choisir parmi elles. Une machine n'est affectée "
        "qu'à UN SEUL agriculteur à la fois (propriété inverse-fonctionnelle : "
        "au plus un dossier par machine).", "fr")))
    obj_prop("compatibleAvec", "machine adaptée à (compatible avec)", Machine, Culture)
    # SPÉCIALISATION de la compatibilité de MOISSON : la chaîne de
    # suggestion (§4) ne suit QUE cette sous-propriété, donc SEULES les
    # moissonneuses-batteuses sont suggérées aux demandes (contrainte aussi
    # portée par la forme SHACL des suggestions) ; le matériel d'appoint
    # (tracteurs, presses, remorques, faucheuses) porte la propriété
    # GÉNÉRALE compatibleAvec — compatible avec au moins une culture sans
    # jamais être suggéré (le formulaire n°1 demande une moissonneuse).
    mca = obj_prop("moissonCompatibleAvec",
                   "moissonneuse-batteuse adaptée à (compatible avec — suggestions)",
                   MoissonneuseBatteuse, Culture)
    g.add((mca, RDFS.subPropertyOf, rec("compatibleAvec")))

    # 1.c DatatypeProperties (22)
    def data_prop(name, label, domain, datatype, functional=False):
        p = rec(name)
        g.add((p, RDF.type, OWL.DatatypeProperty))
        g.add((p, RDFS.label, Literal(label, "fr")))
        g.add((p, RDFS.domain, domain))
        g.add((p, RDFS.range, datatype))
        if functional:
            g.add((p, RDF.type, OWL.FunctionalProperty))
        return p

    data_prop("nom", "nom (اللقب)", Agriculteur, XSD.string, functional=True)
    data_prop("prenom", "prénom (الاسم)", Agriculteur, XSD.string, functional=True)
    data_prop("telephone", "téléphone (رقم الهاتف)", Agriculteur, XSD.string, functional=True)
    data_prop("aCarteFellah", "a la carte fellah (بطاقة الفلاح)", Agriculteur, XSD.boolean,
              functional=True)
    # attributs de la Carte fellah (classe Carte du diagramme).
    data_prop("numeroCarte", "numéro de la carte fellah (رقم البطاقة)", Carte, XSD.string,
              functional=True)
    data_prop("dateDelivrance", "date de délivrance de la carte (تاريخ الإصدار)", Carte, XSD.date,
              functional=True)
    data_prop("superficieHa", "superficie en hectares (المساحة)", OperationRecolte, XSD.decimal,
              functional=True)
    # (révision du 05/12) le stade de maturité est collecté par les DEUX
    # formulaires (champ « مرحلة نضج الحبوب » du n°1 ET désormais du n°2) :
    # le domaine passe de DemandeMoisson à OperationRecolte (abstraite —
    # toute opération est une demande OU une déclaration, toutes deux
    # concernées). Obligatoire [1..1] sur les DEUX canaux (§2c + SHACL) :
    # une déclaration convertie en demande (attribution d'une carte par
    # l'admin) porte déjà son stade, condition de la conversion.
    data_prop("stadeMaturite", "stade de maturité du grain (مرحلة نضج الحبوب)", OperationRecolte,
              XSD.string, functional=True)
    # (révision du 07/12) le domaine passe de DeclarationProduction à
    # OperationRecolte : la quantité estimée (الكمية المقدرة) est collectée
    # par les DEUX formulaires — le titulaire d'une carte estime aussi sa
    # production au moment de sa demande de moissonneuse (rendement attendu
    # × superficie). Obligatoire [1..1] sur les deux canaux (§2c + SHACL),
    # conservée par la conversion déclaration → demande.
    data_prop("quantiteEstimeeQx", "quantité estimée en quintaux (الكمية المقدرة)",
              OperationRecolte, XSD.decimal, functional=True)
    # latitude/longitude (GPS) : OBLIGATOIRES sur une parcelle [1..1] —
    # révision demandée : le formulaire hassad.dz exige la localisation de la
    # parcelle (fonctionnelles : une seule paire de coordonnées par parcelle).
    data_prop("latitude", "latitude (GPS obligatoire)", Parcelle, XSD.decimal,
              functional=True)
    data_prop("longitude", "longitude (GPS obligatoire)", Parcelle, XSD.decimal,
              functional=True)
    data_prop("dateOperation", "date de l'opération", OperationRecolte, XSD.date, functional=True)
    data_prop("referenceSuivi", "référence de suivi (إشارة مرجعية)", OperationRecolte, XSD.string,
              functional=True)
    data_prop("statutTraitement", "statut de traitement du dossier", OperationRecolte, XSD.string,
              functional=True)
    # motif du rejet — saisi par l'organisme traitant (back-office admin de
    # l'endpoint) quand il refuse un dossier ; vide/absent sinon.
    data_prop("motifRejet", "motif du rejet du dossier (سبب الرفض)", OperationRecolte, XSD.string,
              functional=True)
    data_prop("nomZone", "nom de la zone", ZoneAdministrative, XSD.string)
    data_prop("codeWilaya", "code wilaya", Wilaya, XSD.integer)
    data_prop("nomMachine", "nom de la machine", Machine, XSD.string)
    data_prop("nomOrganisme", "nom de l'organisme", Organisme, XSD.string)
    # retrait logique d'une machine du parc (section maintenance du back-office
    # admin de l'endpoint) : la machine reste dans l'ABox (historique) mais
    # devient MachineSupprimee — classe disjointe de Machine — et n'est plus
    # suggérée par la chaîne machineCompatibleSuggeree ni listée dans le
    # parc actif ; ses affectations définitives (machineAffectee) sont
    # retirées du graphe vivant par l'endpoint.
    data_prop("machineSupprimee", "machine retirée du parc (sécurité/panne)",
              Machine, XSD.boolean, functional=True)
    # (révision du 05/12) REVENU ADMIN sur les cartes fellah (back-office) :
    # une carte recensée peut être RÉVOQUÉE — le titre reste recensé
    # (historique) mais n'est plus valable : le raisonneur la type
    # CarteRevoquee (hasValue, cf. §4c) et l'endpoint refuse son numéro au
    # formulaire n°1 ; l'ABox canonique n'est jamais réécrite (marqueur web).
    data_prop("carteRevoquee", "carte révoquée par l'administrateur (بطاقة ملغاة)",
              Carte, XSD.boolean, functional=True)
    # marqueur de la CONVERSION d'une déclaration en demande : posé par le
    # back-office quand l'admin attribue une carte à un déclarant (§6bb) ;
    # l'endpoint s'en sert pour couper, dans le graphe vivant, le type
    # DeclarationProduction / la quantité / le traiteur DSA de l'ABox de base.
    data_prop("declarationConvertie", "déclaration convertie en demande (carte attribuée)",
              OperationRecolte, XSD.boolean, functional=True)
    # (révision « parc » du 06/12) marqueur de REPRISE d'une machine : c'est
    # l'ADMINISTRATEUR qui décide de REPRENDRE la machine qu'il avait
    # affectée à un agriculteur (moisson terminée, besoin ailleurs…) ;
    # posé par le back-office, il coupe l'affectation (machineAffectee)
    # du graphe vivant — la machine redevient DISPONIBLE et affectable à
    # un autre dossier (une machine = un seul agriculteur à la fois,
    # machineAffectee inverse-fonctionnelle). L'ABox canonique garde
    # l'affectation pour l'historique (Q38/Q45/Q51) ; Q52 vérifie que le
    # canon ne porte AUCUN marqueur vivant.
    data_prop("machineReprise", "machine reprise par l'administrateur (décision back-office)",
              OperationRecolte, XSD.boolean, functional=True)

    # 1.d AXIOMES — le diagramme cible
    def restriction(on_prop, kind, value):
        r = BNode()
        g.add((r, RDF.type, OWL.Restriction))
        g.add((r, OWL.onProperty, on_prop))
        g.add((r, kind, value))
        return r

    def intersection_of(classes):
        head = BNode()
        Collection(g, head, list(classes))
        node = BNode()
        g.add((node, OWL.intersectionOf, head))
        return node

    faitePar = rec("faitePar")
    traiteePar = rec("traiteePar")
    aCarteFellah = rec("aCarteFellah")

    # (1) Règles carte fellah du diagramme : ∀faitePar avec filler hasValue.
    hv_true = restriction(aCarteFellah, OWL.hasValue, Literal(True, datatype=XSD.boolean))
    filler_true = intersection_of([Agriculteur, hv_true])
    g.add((DemandeMoisson, RDFS.subClassOf, restriction(faitePar, OWL.allValuesFrom, filler_true)))
    hv_false = restriction(aCarteFellah, OWL.hasValue, Literal(False, datatype=XSD.boolean))
    filler_false = intersection_of([Agriculteur, hv_false])
    g.add((DeclarationProduction, RDFS.subClassOf,
           restriction(faitePar, OWL.allValuesFrom, filler_false)))

    # (2) Règles d'organisme du diagramme : ∀traiteePar par canal.
    org_union_node = BNode()
    Collection(g, org_union_node, [CCLS, AGRODRIVE])
    org_union = BNode()
    g.add((org_union, OWL.unionOf, org_union_node))
    g.add((DemandeMoisson, RDFS.subClassOf, restriction(traiteePar, OWL.allValuesFrom, org_union)))
    g.add((DeclarationProduction, RDFS.subClassOf,
           restriction(traiteePar, OWL.allValuesFrom, DSA)))

    # (2b) stadeMaturite ∈ {laiteux, pateux, complet, pretRecolte} (énumération
    #      de données du diagramme : DataOneOf), et non plus une chaîne libre.
    stade_lits = Collection(g, BNode(), [Literal(v) for v in STADES_VALEURS])
    stade_dt = BNode()
    g.add((stade_dt, RDF.type, RDFS.Datatype))
    g.add((stade_dt, OWL.oneOf, stade_lits.uri))
    g.remove((rec("stadeMaturite"), RDFS.range, XSD.string))
    g.add((rec("stadeMaturite"), RDFS.range, stade_dt))

    # (2c) Cardinalités [1..1] du diagramme : fonctionnalité (max 1, déjà posée)
    #      + minCardinality 1 (le formulaire rend le champ obligatoire).
    #      Parcelle : cultiveeEn, situeeDans ET latitude/longitude — le GPS
    #      de la parcelle est OBLIGATOIRE (révision demandée : une parcelle
    #      sans localisation n'est pas soumissible).
    for cls, props in [
        (OperationRecolte, ["superficieHa", "referenceSuivi", "statutTraitement",
                            "faitePar", "concerneParcelle"]),
        (Agriculteur, ["nom", "prenom", "aCarteFellah"]),
        (Parcelle, ["cultiveeEn", "situeeDans", "latitude", "longitude"]),
        (Commune, ["dansWilaya"]),
        # (révision du 07/12) la quantité estimée est AUSSI obligatoire sur
        # les demandes [1..1] : le formulaire n°1 collecte le rendement
        # attendu — les deux canaux quantifient la production.
        (OperationRecolte, ["quantiteEstimeeQx"]),
        (DemandeMoisson, ["stadeMaturite"]),
        # (révision du 05/12) le stade est AUSSI obligatoire sur les
        # déclarations [1..1] : le formulaire n°2 le collecte — il faut qu'une
        # déclaration convertie en demande porte déjà son stade.
        # quantiteEstimeeQx : couvert ci-dessus par OperationRecolte
        # (super-classe) — pas de doublon de restriction.
        (DeclarationProduction, ["stadeMaturite"]),
        (Carte, ["numeroCarte"]),
    ]:
        for pn in props:
            r = BNode()
            g.add((r, RDF.type, OWL.Restriction))
            g.add((r, OWL.onProperty, rec(pn)))
            g.add((r, OWL.minCardinality, Literal(1, datatype=XSD.nonNegativeInteger)))
            g.add((cls, RDFS.subClassOf, r))

    # (3) OperationRecolte ABSTRAITE : toute opération est une demande ou une
    #     déclaration (décomposition exhaustive — pas d'instance directe).
    op_union_node = BNode()
    Collection(g, op_union_node, [DemandeMoisson, DeclarationProduction])
    op_union = BNode()
    g.add((op_union, OWL.unionOf, op_union_node))
    g.add((OperationRecolte, RDFS.subClassOf, op_union))

    # (3b)  COHÉRENCE carte fellah : un titulaire (aCarteFellah = vrai)
    #      POSSEDE exactement une carte, et un non-titulaire n'en possède AUCUNE.
    #      (a) titulaire → ∃possedeCarte.Carte  : matérialisé par la règle R3
    #          (build_and_run.infer) qui crée/attache la carte des titulaires
    #          sans carte assertée — ici la contrainte OWL ∃ seulement.
    #      (b) non-titulaire → ¬∃possedeCarte : restriction allValuesFrom
    #          owl:Nothing sur possedeCarte (un possesseur de carte avec
    #          aCarteFellah = faux est détecté par la garde SPARQL T2f).
    g.add((intersection_of([Agriculteur, restriction(rec("aCarteFellah"), OWL.hasValue,
                                                       Literal(True, datatype=XSD.boolean))]),
           RDFS.subClassOf,
           restriction(rec("possedeCarte"), OWL.someValuesFrom, Carte)))
    # (3c)  Carte disjointe des zones administratives et des autres
    #      classes métier (elle n'est ni une personne ni un lieu ni un dossier).
    g.add((Carte, OWL.disjointWith, Wilaya))
    g.add((Carte, OWL.disjointWith, Commune))
    g.add((Carte, OWL.disjointWith, OperationRecolte))
    g.add((Carte, OWL.disjointWith, Machine))

    # (4) Chaîne de SUGGESTION de machine compatible (le cœur du
    #     raisonnement) : machineCompatibleSuggeree uniquement —
    #     l'affectation définitive (machineAffectee) n'est JAMAIS produite
    #     par le raisonneur, c'est une décision de l'administrateur.
    #     Révision « parc » du 06/12 : la chaîne suit la SOUS-PROPRIÉTÉ
    #     moissonCompatibleAvec⁻ (pas la générale compatibleAvec⁻) — seules
    #     les moissonneuses-batteuses sont suggérées, alors que TOUTE
    #     machine du parc porte au moins une compatibleAvec (axiome
    #     d'existence ci-dessous).
    cultiveeEn = rec("cultiveeEn")
    inv_compat = BNode()
    g.add((inv_compat, OWL.inverseOf, rec("moissonCompatibleAvec")))
    g.add((rec("moissonCompatibleAvec"), OWL.inverseOf, inv_compat))
    chain = BNode()
    Collection(g, chain, [rec("concerneParcelle"), cultiveeEn, inv_compat])
    g.add((rec("machineCompatibleSuggeree"), OWL.propertyChainAxiom, chain))

    # (4c) (révision « parc » du 06/12) TOUTE machine est compatible avec AU
    #      MOINS une culture : axiome d'EXISTENCE Machine ⊑
    #      ∃compatibleAvec.Culture (vérifié par T1, la forme SHACL
    #      ParcMachineShape et la garde du back-office
    #      /admin/machine/ajout — « au moins une culture cochée »). Le
    #      matériel d'appoint satisfait l'axiome par ses compatibleAvec
    #      assertées, les moissonneuses par moissonCompatibleAvec (sous-
    #      propriété : l'axiome est satisfait par inférence rdfs7).
    g.add((Machine, RDFS.subClassOf,
           restriction(rec("compatibleAvec"), OWL.someValuesFrom, Culture)))

    # (4b) Retrait logique du parc (back-office admin) : quiconque porte
    # machineSupprimee = vrai est typé MachineSupprimee (hasValue), classe
    # disjointe de Machine — la machine retirée n'est plus une Machine du
    # parc actif et la chaîne de suggestion ne la sélectionne plus.
    MachineSupprimee = rec("MachineSupprimee")
    g.add((MachineSupprimee, RDF.type, OWL.Class))
    g.add((MachineSupprimee, RDFS.label, Literal("Machine retirée du parc", "fr")))
    g.add((MachineSupprimee, RDFS.subClassOf, Machine))
    g.add((MachineSupprimee,
           OWL.equivalentClass,
           restriction(rec("machineSupprimee"), OWL.hasValue,
                       Literal(True, datatype=XSD.boolean))))
    g.add((Machine, OWL.disjointWith, MachineSupprimee))
    g.add((MachineSupprimee, OWL.disjointWith, Machine))

    # (4c) Carte révoquée (back-office admin, révision du 05/12) : quiconque
    #     porte carteRevoquee = vrai est typé CarteRevoquee (hasValue), sous-
    #     classe NON disjointe de Carte — le titre reste recensé (historique)
    #     mais n'est plus VALABLE : l'endpoint coupe le lien possedeCarte/
    #     estPorteePar dans le graphe vivant et refuse ce numéro au
    #     formulaire n°1. Réciproquement une carte sans le marqueur est une
    #     carte ACTIVE (l'admin peut réattribuer un titre après révocation).
    CarteRevoquee = rec("CarteRevoquee")
    g.add((CarteRevoquee, RDF.type, OWL.Class))
    g.add((CarteRevoquee, RDFS.label, Literal("Carte fellah révoquée (invalide)", "fr")))
    g.add((CarteRevoquee, RDFS.subClassOf, Carte))
    g.add((CarteRevoquee,
           OWL.equivalentClass,
           restriction(rec("carteRevoquee"), OWL.hasValue,
                       Literal(True, datatype=XSD.boolean))))

    # (5) Disjonctions (Partition / Disjoint-Decomposition).
    g.add((DemandeMoisson, OWL.disjointWith, DeclarationProduction))
    g.add((DeclarationProduction, OWL.disjointWith, DemandeMoisson))
    g.add((Wilaya, OWL.disjointWith, Commune))
    g.add((Commune, OWL.disjointWith, Wilaya))
    machines_node = BNode()
    Collection(g, machines_node, [MoissonneuseBatteuse, Tracteur, RamasseusePresse, Remorque, Faucheuse])
    adc_m = BNode()
    g.add((adc_m, RDF.type, OWL.AllDisjointClasses))
    g.add((adc_m, OWL.members, machines_node))
    cultures_node = BNode()
    Collection(g, cultures_node, [BleDur, BleTendre, Orge, Triticale, Avoine])
    adc = BNode()
    g.add((adc, RDF.type, OWL.AllDisjointClasses))
    g.add((adc, OWL.members, cultures_node))
    orgs_node = BNode()
    Collection(g, orgs_node, [CCLS, AGRODRIVE, DSA])
    adc_o = BNode()
    g.add((adc_o, RDF.type, OWL.AllDisjointClasses))
    g.add((adc_o, OWL.members, orgs_node))

    # Alignements LOD d'origine (CONSERVÉS à l'identique) — l'enrichissement
    # (AGROVOC, Wikidata, DBpedia, sameAs) est ajouté dans enrich_external().
    SKOS = Namespace("http://www.w3.org/2004/02/skos/core#")
    DBP = Namespace("http://dbpedia.org/resource/")
    g.bind("skos", SKOS)
    g.add((OperationRecolte, SKOS.related, URIRef("http://www.wikidata.org/entity/Q213753")))
    for cls, uri in [(BleDur, "Durum"), (BleTendre, "Bread_wheat"), (Orge, "Barley"),
                     (Triticale, "Triticale"), (Avoine, "Oat"),
                     (MoissonneuseBatteuse, "Combine_harvester")]:
        g.add((cls, SKOS.exactMatch, DBP[uri]))

    # 1.f INDIVIDUS — ABox riche (73) avec les DEUX scénarios du diagramme.
    def indiv(uri, types, labels=None):
        for t in types:
            g.add((uri, RDF.type, t))
        if labels:
            g.add((uri, RDFS.label, Literal(labels, "fr")))
        return uri

    # 58 wilayas — les 10 wilayas de l'Est (dont Tébessa, code 12, les DEUX
    # scénarios du diagramme) + les 48 autres wilayas OFFICIELLES d'Algérie
    # (codes administratifs réels 01-58, comme les menus du site hassad.dz) :
    # chaque wilaya est couverte par sa CCLS et sa DSA (voir organismes).
    wilayas_data = [
        ("Tebessa", "Tébessa", 12), ("Setif", "Sétif", 19),
        ("Constantine", "Constantine", 25), ("BordjBouArreridj", "Bordj Bou Arreridj", 34),
        ("Batna", "Batna", 5), ("Khenchela", "Khenchela", 40),
        ("OumElBouaghi", "Oum El Bouaghi", 4), ("Guelma", "Guelma", 24),
        ("SoukAhras", "Souk Ahras", 41), ("Mila", "Mila", 43),
        ("Adrar", "Adrar", 1),
        ("Chlef", "Chlef", 2),
        ("Laghouat", "Laghouat", 3),
        ("Bejaia", "Béjaïa", 6),
        ("Biskra", "Biskra", 7),
        ("Bechar", "Béchar", 8),
        ("Blida", "Blida", 9),
        ("Bouira", "Bouira", 10),
        ("Tamanrasset", "Tamanrasset", 11),
        ("Tlemcen", "Tlemcen", 13),
        ("Tiaret", "Tiaret", 14),
        ("TiziOuzou", "Tizi Ouzou", 15),
        ("Alger", "Alger", 16),
        ("Djelfa", "Djelfa", 17),
        ("Jijel", "Jijel", 18),
        ("Saida", "Saïda", 20),
        ("Skikda", "Skikda", 21),
        ("SidiBelAbbes", "Sidi Bel Abbès", 22),
        ("Annaba", "Annaba", 23),
        ("Medea", "Médéa", 26),
        ("Mostaganem", "Mostaganem", 27),
        ("Msila", "M'Sila", 28),
        ("Mascara", "Mascara", 29),
        ("Ouargla", "Ouargla", 30),
        ("Oran", "Oran", 31),
        ("ElBayadh", "El Bayadh", 32),
        ("Illizi", "Illizi", 33),
        ("Boumerdes", "Boumerdès", 35),
        ("ElTarf", "El Tarf", 36),
        ("Tindouf", "Tindouf", 37),
        ("Tissemsilt", "Tissemsilt", 38),
        ("ElOued", "El Oued", 39),
        ("Tipaza", "Tipaza", 42),
        ("AinDefla", "Aïn Defla", 44),
        ("Naama", "Naâma", 45),
        ("AinTemouchent", "Aïn Témouchent", 46),
        ("Ghardaia", "Ghardaïa", 47),
        ("Relizane", "Relizane", 48),
        ("Timimoun", "Timimoun", 49),
        ("BordjBadjiMokhtar", "Bordj Badji Mokhtar", 50),
        ("OuledDjellal", "Ouled Djellal", 51),
        ("BeniAbbes", "Béni Abbès", 52),
        ("InSalah", "In Salah", 53),
        ("InGuezzam", "In Guezzam", 54),
        ("Touggourt", "Touggourt", 55),
        ("Djanet", "Djanet", 56),
        ("ElMeghair", "El M'Ghair", 57),
        ("ElMeniaa", "El Meniaa", 58),
    ]
    for w_id, w_nom, w_code in wilayas_data:
        # label bilingue « français (arabe) » ; nomZone garde le nom français
        # seul (clé fonctionnelle : soumissions hassad + requêtes SPARQL).
        w_ar = WILAYAS_DZ[f"{w_code:02d}"][1]
        w_uri = indiv(rec(w_id), [Wilaya], f"{w_nom} ({w_ar})")
        g.add((w_uri, rec("nomZone"), Literal(w_nom)))
        g.add((w_uri, rec("codeWilaya"), Literal(w_code, datatype=XSD.integer)))
    Tebessa, Setif = rec("Tebessa"), rec("Setif")
    Constantine, BordjBouArreridj = rec("Constantine"), rec("BordjBouArreridj")
    Batna, Khenchela = rec("Batna"), rec("Khenchela")
    OumElBouaghi, Guelma = rec("OumElBouaghi"), rec("Guelma")
    SoukAhras, Mila = rec("SoukAhras"), rec("Mila")

    # 1541 communes OFFICIELLES d'Algérie (données hassad.dz : les 58 wilayas
    # et leurs communes, noms arabes officiels tels que le formulaire les
    # soumet). Les 25 communes de l'Est d'abord — elles gardent leur ID latin
    # et leur libellé français (les 40 parcelles et les scénarios du diagramme
    # y réfèrent) — puis les 1516 autres, ID translittéré du nom arabe,
    # nomZone = nom arabe officiel (voir COMMUNES_DZ dans endpoint.py).
    communes = [
        (rec("BirElAter"), "Bir El Ater", "بئر العاتر", rec("Tebessa")),
        (rec("ElHammamet"), "El Hammamet", "الحمامات", rec("Tebessa")),
        (rec("Cheria"), "Chéria", "الشريعة", rec("Tebessa")),
        (rec("Morsott"), "Morsott", "مرسط", rec("Tebessa")),
        (rec("Ouenza"), "Ouenza", "الونزة", rec("Tebessa")),
        (rec("AinArnat"), "Aïn Arnat", "عين أرنات", rec("Setif")),
        (rec("AinOulmene"), "Aïn Oulmene", "عين ولمان", rec("Setif")),
        (rec("Guidjel"), "Guidjel", "قجال", rec("Setif")),
        (rec("Mansoura"), "Mansoura", "المنصورة", rec("BordjBouArreridj")),
        (rec("Medjana"), "Medjana", "مجانة", rec("BordjBouArreridj")),
        (rec("ElKhroub"), "El Khroub", "الخروب", rec("Constantine")),
        (rec("HammaBouziane"), "Hamma Bouziane", "حامة بوزيان", rec("Constantine")),
        (rec("Barika"), "Barika", "بريكة", rec("Batna")),
        (rec("Arris"), "Arris", "أريس", rec("Batna")),
        (rec("Ngaous"), "Ngaous", "نقاوس", rec("Batna")),
        (rec("Kais"), "Kais", "قايس", rec("Khenchela")),
        (rec("Chechar"), "Chechar", "ششار", rec("Khenchela")),
        (rec("AinMlila"), "Aïn M'lila", "عين مليلة", rec("OumElBouaghi")),
        (rec("AinBeida"), "Aïn Beida", "عين البيضاء", rec("OumElBouaghi")),
        (rec("GuelmaVille"), "Guelma", "قالمة", rec("Guelma")),
        (rec("Heliopolis"), "Héliopolis", "هيليوبوليس", rec("Guelma")),
        (rec("Sedrata"), "Sedrata", "سدراتة", rec("SoukAhras")),
        (rec("Mdaourouch"), "M'daourouch", "مداوروش", rec("SoukAhras")),
        (rec("Ferdjioua"), "Ferdjioua", "فرجيوة", rec("Mila")),
        (rec("Grarem"), "Grarem Gouga", "القرارم قوقة", rec("Mila")),
    ]
    # les 1516 autres communes officielles (ID translittéré, nomZone arabe)
    communes += [
        (rec("AdrAr"), "أدرار", "", rec("Adrar")),
        (rec("AwlAdAhmdtymy"), "أولاد أحمد تيمي", "", rec("Adrar")),
        (rec("Awlf"), "أولف", "", rec("Adrar")),
        (rec("Inzghmyr"), "إن زغمير", "", rec("Adrar")),
        (rec("Aqbly"), "اقبلي", "", rec("Adrar")),
        (rec("Alsba"), "السبع", "", rec("Adrar")),
        (rec("bwda"), "بودة", "", rec("Adrar")),
        (rec("tAmst"), "تامست", "", rec("Adrar")),
        (rec("tAmntyt"), "تامنطيط", "", rec("Adrar")),
        (rec("tsAbyt"), "تسابيت", "", rec("Adrar")),
        (rec("tyt"), "تيت", "", rec("Adrar")),
        (rec("tymqtn"), "تيمقتن", "", rec("Adrar")),
        (rec("rqAn"), "رقان", "", rec("Adrar")),
        (rec("zAwyaknta"), "زاوية كنتة", "", rec("Adrar")),
        (rec("sAly"), "سالي", "", rec("Adrar")),
        (rec("fnwghyl"), "فنوغيل", "", rec("Adrar")),
        (rec("AbwAlhsn"), "أبو الحسن", "", rec("Chlef")),
        (rec("AmAldrwa"), "أم الدروع", "", rec("Chlef")),
        (rec("AwlAdbnabdAlqAdr"), "أولاد بن عبد القادر", "", rec("Chlef")),
        (rec("AwlAdabAs"), "أولاد عباس", "", rec("Chlef")),
        (rec("AwlAdfArs"), "أولاد فارس", "", rec("Chlef")),
        (rec("AlAbydmjAja"), "الأبيض مجاجة", "", rec("Chlef")),
        (rec("AlhjAj"), "الحجاج", "", rec("Chlef")),
        (rec("Alzbwja"), "الزبوجة", "", rec("Chlef")),
        (rec("Alshtya"), "الشطية", "", rec("Chlef")),
        (rec("Alshlf"), "الشلف", "", rec("Chlef")),
        (rec("Alsbha"), "الصبحة", "", rec("Chlef")),
        (rec("Alzhra"), "الظهرة", "", rec("Chlef")),
        (rec("Alkrymya"), "الكريمية", "", rec("Chlef")),
        (rec("Almrsa"), "المرسى", "", rec("Chlef")),
        (rec("AlhrAnfa"), "الهرانفة", "", rec("Chlef")),
        (rec("bryra"), "بريرة", "", rec("Chlef")),
        (rec("bnAyrya"), "بنايرية", "", rec("Chlef")),
        (rec("bnybwatAb"), "بني بوعتاب", "", rec("Chlef")),
        (rec("bnyhwA"), "بني حواء", "", rec("Chlef")),
        (rec("bnyrAshd"), "بني راشد", "", rec("Chlef")),
        (rec("bwzghAya"), "بوزغاية", "", rec("Chlef")),
        (rec("bwqAdyr"), "بوقادير", "", rec("Chlef")),
        (rec("tAjna"), "تاجنة", "", rec("Chlef")),
        (rec("tAwqryt"), "تاوقريت", "", rec("Chlef")),
        (rec("tlasa"), "تلعصة", "", rec("Chlef")),
        (rec("tns"), "تنس", "", rec("Chlef")),
        (rec("hrshwn"), "حرشون", "", rec("Chlef")),
        (rec("snjAs"), "سنجاس", "", rec("Chlef")),
        (rec("sydyabdAlrhmn"), "سيدي عبد الرحمن", "", rec("Chlef")),
        (rec("sydyakAsha"), "سيدي عكاشة", "", rec("Chlef")),
        (rec("aynmrAn"), "عين مران", "", rec("Chlef")),
        (rec("msdq"), "مصدق", "", rec("Chlef")),
        (rec("wAdyAlfda"), "وادي الفضة", "", rec("Chlef")),
        (rec("wAdysly"), "وادي سلي", "", rec("Chlef")),
        (rec("wAdyqwsyn"), "وادي قوسين", "", rec("Chlef")),
        (rec("Aflw"), "أفلو", "", rec("Laghouat")),
        (rec("AlAghwAt"), "الأغواط", "", rec("Laghouat")),
        (rec("AlbydA"), "البيضاء", "", rec("Laghouat")),
        (rec("AlhAjmshry"), "الحاج مشري", "", rec("Laghouat")),
        (rec("Alhwyta"), "الحويطة", "", rec("Laghouat")),
        (rec("Alkhnq"), "الخنق", "", rec("Laghouat")),
        (rec("AlasAfya"), "العسافية", "", rec("Laghouat")),
        (rec("Alghysha"), "الغيشة", "", rec("Laghouat")),
        (rec("bryda"), "بريدة", "", rec("Laghouat")),
        (rec("bnnAsrbnshhra"), "بن ناصر بن شهرة", "", rec("Laghouat")),
        (rec("tAjrwna"), "تاجرونة", "", rec("Laghouat")),
        (rec("tAjmwt"), "تاجموت", "", rec("Laghouat")),
        (rec("tAwyAla"), "تاويالة", "", rec("Laghouat")),
        (rec("hAsyAldlAaa"), "حاسي الدلاعة", "", rec("Laghouat")),
        (rec("hAsyAlrml"), "حاسي الرمل", "", rec("Laghouat")),
        (rec("sbqAq"), "سبقاق", "", rec("Laghouat")),
        (rec("sydybwzyd"), "سيدي بوزيد", "", rec("Laghouat")),
        (rec("sydymkhlwf"), "سيدي مخلوف", "", rec("Laghouat")),
        (rec("aynsydyaly"), "عين سيدي علي", "", rec("Laghouat")),
        (rec("aynmAdy"), "عين ماضي", "", rec("Laghouat")),
        (rec("qsrAlhyrAn"), "قصر الحيران", "", rec("Laghouat")),
        (rec("qltasydysad"), "قلتة سيدي سعد", "", rec("Laghouat")),
        (rec("wAdymra"), "وادي مرة", "", rec("Laghouat")),
        (rec("wAdymzy"), "وادي مزي", "", rec("Laghouat")),
        (rec("AmAlbwAqy"), "أم البواقي", "", rec("OumElBouaghi")),
        (rec("AwlAdhmla"), "أولاد حملة", "", rec("OumElBouaghi")),
        (rec("AwlAdzwAy"), "أولاد زواي", "", rec("OumElBouaghi")),
        (rec("AwlAdqAsm"), "أولاد قاسم", "", rec("OumElBouaghi")),
        (rec("AlblAla"), "البلالة", "", rec("OumElBouaghi")),
        (rec("AljAzya"), "الجازية", "", rec("OumElBouaghi")),
        (rec("Alhrmlya"), "الحرملية", "", rec("OumElBouaghi")),
        (rec("Alrhya"), "الرحية", "", rec("OumElBouaghi")),
        (rec("Alzrq"), "الزرق", "", rec("OumElBouaghi")),
        (rec("Aldlaa"), "الضلعة", "", rec("OumElBouaghi")),
        (rec("AlaAmrya"), "العامرية", "", rec("OumElBouaghi")),
        (rec("AlfjwjbwghrArasawdy"), "الفجوج بوغرارة سعودي", "", rec("OumElBouaghi")),
        (rec("byrAlshhdA"), "بئر الشهداء", "", rec("OumElBouaghi")),
        (rec("bhyrAlshrqy"), "بحير الشرقي", "", rec("OumElBouaghi")),
        (rec("brysh"), "بريش", "", rec("OumElBouaghi")),
        (rec("swqnamAn"), "سوق نعمان", "", rec("OumElBouaghi")),
        (rec("syqws"), "سيقوس", "", rec("OumElBouaghi")),
        (rec("aynAldys"), "عين الديس", "", rec("OumElBouaghi")),
        (rec("aynAlzytwn"), "عين الزيتون", "", rec("OumElBouaghi")),
        (rec("aynbbwsh"), "عين ببوش", "", rec("OumElBouaghi")),
        (rec("aynfkrwn"), "عين فكرون", "", rec("OumElBouaghi")),
        (rec("aynkrsha"), "عين كرشة", "", rec("OumElBouaghi")),
        (rec("fkyryna"), "فكيرينة", "", rec("OumElBouaghi")),
        (rec("qsrAlsbAhy"), "قصر الصباحي", "", rec("OumElBouaghi")),
        (rec("mskyAna"), "مسكيانة", "", rec("OumElBouaghi")),
        (rec("hnshyrtwmghny"), "هنشير تومغني", "", rec("OumElBouaghi")),
        (rec("wAdynyny"), "وادي نيني", "", rec("OumElBouaghi")),
        (rec("AwlAdslAm"), "أولاد سلام", "", rec("Batna")),
        (rec("AwlAdsyslymAn"), "أولاد سي سليمان", "", rec("Batna")),
        (rec("AwlAdamAr"), "أولاد عمار", "", rec("Batna")),
        (rec("AwlAdawf"), "أولاد عوف", "", rec("Batna")),
        (rec("AwlAdfAdl"), "أولاد فاضل", "", rec("Batna")),
        (rec("Ishmwl"), "إشمول", "", rec("Batna")),
        (rec("Imdwkl"), "إمدوكل", "", rec("Batna")),
        (rec("Iynwghysn"), "إينوغيسن", "", rec("Batna")),
        (rec("AljzAr"), "الجزار", "", rec("Batna")),
        (rec("AlhAsy"), "الحاسي", "", rec("Batna")),
        (rec("AlrhbAt"), "الرحبات", "", rec("Batna")),
        (rec("Alshmra"), "الشمرة", "", rec("Batna")),
        (rec("AlqsbAt"), "القصبات", "", rec("Batna")),
        (rec("Alqyqba"), "القيقبة", "", rec("Batna")),
        (rec("Almadhr"), "المعذر", "", rec("Batna")),
        (rec("bAtna"), "باتنة", "", rec("Batna")),
        (rec("bnyfdAlaAlhqAnya"), "بني فضالة الحقانية", "", rec("Batna")),
        (rec("bwzyna"), "بوزينة", "", rec("Batna")),
        (rec("bwlhylAt"), "بولهيلات", "", rec("Batna")),
        (rec("bwmqr"), "بومقر", "", rec("Batna")),
        (rec("bwmya"), "بومية", "", rec("Batna")),
        (rec("bytAm"), "بيطام", "", rec("Batna")),
        (rec("tAzwlt"), "تازولت", "", rec("Batna")),
        (rec("tAkslAnt"), "تاكسلانت", "", rec("Batna")),
        (rec("tAlkhmt"), "تالخمت", "", rec("Batna")),
        (rec("tghrghAr"), "تغرغار", "", rec("Batna")),
        (rec("tkwt"), "تكوت", "", rec("Batna")),
        (rec("tyghAnmyn"), "تيغانمين", "", rec("Batna")),
        (rec("tylAtw"), "تيلاطو", "", rec("Batna")),
        (rec("tymqAd"), "تيمقاد", "", rec("Batna")),
        (rec("thnyaAlaAbd"), "ثنية العابد", "", rec("Batna")),
        (rec("jrma"), "جرمة", "", rec("Batna")),
        (rec("hydwsa"), "حيدوسة", "", rec("Batna")),
        (rec("rAsAlaywn"), "رأس العيون", "", rec("Batna")),
        (rec("zAnaAlbydA"), "زانة البيضاء", "", rec("Batna")),
        (rec("sryAna"), "سريانة", "", rec("Batna")),
        (rec("sfyAn"), "سفيان", "", rec("Batna")),
        (rec("sqAna"), "سقانة", "", rec("Batna")),
        (rec("shyr"), "شير", "", rec("Batna")),
        (rec("azylabdAlqAdr"), "عزيل عبد القادر", "", rec("Batna")),
        (rec("aynAltwta"), "عين التوتة", "", rec("Batna")),
        (rec("aynjAsr"), "عين جاسر", "", rec("Batna")),
        (rec("aynyAqwt"), "عين ياقوت", "", rec("Batna")),
        (rec("aywnAlasAfyr"), "عيون العصافير", "", rec("Batna")),
        (rec("ghsyra"), "غسيرة", "", rec("Batna")),
        (rec("fsdys"), "فسديس", "", rec("Batna")),
        (rec("fmAltwb"), "فم الطوب", "", rec("Batna")),
        (rec("qsrblzma"), "قصر بلزمة", "", rec("Batna")),
        (rec("kyml"), "كيمل", "", rec("Batna")),
        (rec("lArbAa"), "لارباع", "", rec("Batna")),
        (rec("lAzrw"), "لازرو", "", rec("Batna")),
        (rec("lmsAn"), "لمسان", "", rec("Batna")),
        (rec("mrwAna"), "مروانة", "", rec("Batna")),
        (rec("maAfa"), "معافة", "", rec("Batna")),
        (rec("mnaa"), "منعة", "", rec("Batna")),
        (rec("wAdyAlshaba"), "وادي الشعبة", "", rec("Batna")),
        (rec("wAdyAltAqa"), "وادي الطاقة", "", rec("Batna")),
        (rec("wAdyAlmA"), "وادي الماء", "", rec("Batna")),
        (rec("AdkAr"), "أدكار", "", rec("Bejaia")),
        (rec("Aqbw"), "أقبو", "", rec("Bejaia")),
        (rec("AkfAdw"), "أكفادو", "", rec("Bejaia")),
        (rec("AmAlw"), "أمالو", "", rec("Bejaia")),
        (rec("Amyzwr"), "أميزور", "", rec("Bejaia")),
        (rec("AwzlAqn"), "أوزلاقن", "", rec("Bejaia")),
        (rec("AwqAs"), "أوقاس", "", rec("Bejaia")),
        (rec("AytIsmAayl"), "أيت إسماعيل", "", rec("Bejaia")),
        (rec("Aytrzyn"), "أيت رزين", "", rec("Bejaia")),
        (rec("Ighylaly"), "إغيل علي", "", rec("Bejaia")),
        (rec("Aghrm"), "اغرم", "", rec("Bejaia")),
        (rec("AlflAy"), "الفلاي", "", rec("Bejaia")),
        (rec("Alqsr"), "القصر", "", rec("Bejaia")),
        (rec("bjAya"), "بجاية", "", rec("Bejaia")),
        (rec("brbAsha"), "برباشة", "", rec("Bejaia")),
        (rec("bnyjlyl"), "بني جليل", "", rec("Bejaia")),
        (rec("bnyksyla"), "بني كسيلة", "", rec("Bejaia")),
        (rec("bnymawsh"), "بني معوش", "", rec("Bejaia")),
        (rec("bnymlyksh"), "بني مليكش", "", rec("Bejaia")),
        (rec("bwjlyl"), "بو جليل", "", rec("Bejaia")),
        (rec("bwhmza"), "بوحمزة", "", rec("Bejaia")),
        (rec("bwkhlyfa"), "بوخليفة", "", rec("Bejaia")),
        (rec("tAzmAlt"), "تازمالت", "", rec("Bejaia")),
        (rec("tAskrywt"), "تاسكريوت", "", rec("Bejaia")),
        (rec("tAlahmza"), "تالة حمزة", "", rec("Bejaia")),
        (rec("tAmryjt"), "تامريجت", "", rec("Bejaia")),
        (rec("tAmqra"), "تامقرة", "", rec("Bejaia")),
        (rec("tAwryrtIghyl"), "تاوريرت إغيل", "", rec("Bejaia")),
        (rec("twja"), "توجة", "", rec("Bejaia")),
        (rec("tyzynbrbr"), "تيزي نبربر", "", rec("Bejaia")),
        (rec("tyshy"), "تيشي", "", rec("Bejaia")),
        (rec("tyfra"), "تيفرة", "", rec("Bejaia")),
        (rec("tymzryt"), "تيمزريت", "", rec("Bejaia")),
        (rec("tynbdAr"), "تينبدار", "", rec("Bejaia")),
        (rec("khrAta"), "خراطة", "", rec("Bejaia")),
        (rec("drqyna"), "درقينة", "", rec("Bejaia")),
        (rec("dhrAaAlqAyd"), "ذراع القايد", "", rec("Bejaia")),
        (rec("smawn"), "سمعون", "", rec("Bejaia")),
        (rec("swqAwflA"), "سوق اوفلا", "", rec("Bejaia")),
        (rec("swqlIthnyn"), "سوق لإثنين", "", rec("Bejaia")),
        (rec("sydyayAd"), "سيدي عياد", "", rec("Bejaia")),
        (rec("sydyaysh"), "سيدي عيش", "", rec("Bejaia")),
        (rec("shlAta"), "شلاطة", "", rec("Bejaia")),
        (rec("shmyny"), "شميني", "", rec("Bejaia")),
        (rec("sdwq"), "صدوق", "", rec("Bejaia")),
        (rec("tybAn"), "طيبان", "", rec("Bejaia")),
        (rec("frawn"), "فرعون", "", rec("Bejaia")),
        (rec("fnAyaAlmAthn"), "فناية الماثن", "", rec("Bejaia")),
        (rec("kndyra"), "كنديرة", "", rec("Bejaia")),
        (rec("mAlbw"), "مالبو", "", rec("Bejaia")),
        (rec("msysna"), "مسيسنة", "", rec("Bejaia")),
        (rec("wAdyghyr"), "وادي غير", "", rec("Bejaia")),
        (rec("AwrlAl"), "أورلال", "", rec("Biskra")),
        (rec("AwmAsh"), "أوماش", "", rec("Biskra")),
        (rec("AlhAjb"), "الحاجب", "", rec("Biskra")),
        (rec("Alhwsh"), "الحوش", "", rec("Biskra")),
        (rec("Alghrws"), "الغروس", "", rec("Biskra")),
        (rec("Alfyd"), "الفيض", "", rec("Biskra")),
        (rec("Alqntra"), "القنطرة", "", rec("Biskra")),
        (rec("Almzyraa"), "المزيرعة", "", rec("Biskra")),
        (rec("AlwtAya"), "الوطاية", "", rec("Biskra")),
        (rec("brAnys"), "برانيس", "", rec("Biskra")),
        (rec("brjbnazwz"), "برج بن عزوز", "", rec("Biskra")),
        (rec("bskra"), "بسكرة", "", rec("Biskra")),
        (rec("bwshqrwn"), "بوشقرون", "", rec("Biskra")),
        (rec("jmwra"), "جمورة", "", rec("Biskra")),
        (rec("khnqasydynAjy"), "خنقة سيدي ناجي", "", rec("Biskra")),
        (rec("zrybaAlwAdy"), "زريبة الوادي", "", rec("Biskra")),
        (rec("sydyaqba"), "سيدي عقبة", "", rec("Biskra")),
        (rec("shtma"), "شتمة", "", rec("Biskra")),
        (rec("twlqa"), "طولقة", "", rec("Biskra")),
        (rec("aynAlnAqa"), "عين الناقة", "", rec("Biskra")),
        (rec("aynzatwt"), "عين زعطوط", "", rec("Biskra")),
        (rec("fwghAla"), "فوغالة", "", rec("Biskra")),
        (rec("lyshAna"), "ليشانة", "", rec("Biskra")),
        (rec("lywa"), "ليوة", "", rec("Biskra")),
        (rec("mkhAdma"), "مخادمة", "", rec("Biskra")),
        (rec("mshwnsh"), "مشونش", "", rec("Biskra")),
        (rec("mlyly"), "مليلي", "", rec("Biskra")),
        (rec("AlabAdla"), "العبادلة", "", rec("Bechar")),
        (rec("AlqnAdsa"), "القنادسة", "", rec("Bechar")),
        (rec("Almryja"), "المريجة", "", rec("Bechar")),
        (rec("bshAr"), "بشار", "", rec("Bechar")),
        (rec("bnywnyf"), "بني ونيف", "", rec("Bechar")),
        (rec("bwkAys"), "بوكايس", "", rec("Bechar")),
        (rec("tAghyt"), "تاغيت", "", rec("Bechar")),
        (rec("tblbAla"), "تبلبالة", "", rec("Bechar")),
        (rec("arqfrAj"), "عرق فراج", "", rec("Bechar")),
        (rec("lhmr"), "لحمر", "", rec("Bechar")),
        (rec("mshrahwArybwmdyn"), "مشرع هواري بومدين", "", rec("Bechar")),
        (rec("mwghl"), "موغل", "", rec("Bechar")),
        (rec("AwlAdyaysh"), "أولاد يعيش", "", rec("Blida")),
        (rec("AlArbaA"), "الأربعاء", "", rec("Blida")),
        (rec("Alblyda"), "البليدة", "", rec("Blida")),
        (rec("Alshbly"), "الشبلي", "", rec("Blida")),
        (rec("Alshryaa"), "الشريعة", "", rec("Blida")),
        (rec("Alshfa"), "الشفة", "", rec("Blida")),
        (rec("Alswmaa"), "الصومعة", "", rec("Blida")),
        (rec("Alafrwn"), "العفرون", "", rec("Blida")),
        (rec("AwlAdslAma"), "اولاد سلامة", "", rec("Blida")),
        (rec("bnkhlyl"), "بن خليل", "", rec("Blida")),
        (rec("bnytAmw"), "بني تامو", "", rec("Blida")),
        (rec("bnymrAd"), "بني مراد", "", rec("Blida")),
        (rec("bwarfa"), "بوعرفة", "", rec("Blida")),
        (rec("bwaynAn"), "بوعينان", "", rec("Blida")),
        (rec("bwfAryk"), "بوفاريك", "", rec("Blida")),
        (rec("bwqra"), "بوقرة", "", rec("Blida")),
        (rec("jbAbra"), "جبابرة", "", rec("Blida")),
        (rec("hmAmmlwAn"), "حمام ملوان", "", rec("Blida")),
        (rec("swhAn"), "صوحان", "", rec("Blida")),
        (rec("aynAlrmAna"), "عين الرمانة", "", rec("Blida")),
        (rec("qrwAw"), "قرواو", "", rec("Blida")),
        (rec("mftAh"), "مفتاح", "", rec("Blida")),
        (rec("mwzAya"), "موزاية", "", rec("Blida")),
        (rec("wAdyAlalAyq"), "وادي العلايق", "", rec("Blida")),
        (rec("wAdyjr"), "وادي جر", "", rec("Blida")),
        (rec("Athmnswr"), "آث  منصور", "", rec("Bouira")),
        (rec("Aamr"), "أعمر", "", rec("Bouira")),
        (rec("AghbAlw"), "أغبالو", "", rec("Bouira")),
        (rec("AmshdAla"), "أمشدالة", "", rec("Bouira")),
        (rec("AhlAlqsr"), "أهل القصر", "", rec("Bouira")),
        (rec("AwlAdrAshd"), "أولاد راشد", "", rec("Bouira")),
        (rec("Aytlazyz"), "أيت لعزيز", "", rec("Bouira")),
        (rec("AlAkhdrya"), "الأخضرية", "", rec("Bouira")),
        (rec("AlAsnAm"), "الأسنام", "", rec("Bouira")),
        (rec("Albwyra"), "البويرة", "", rec("Bouira")),
        (rec("AlhAkmya"), "الحاكمية", "", rec("Bouira")),
        (rec("AlhjraAlzrqA"), "الحجرة الزرقاء", "", rec("Bouira")),
        (rec("Alkhbwzya"), "الخبوزية", "", rec("Bouira")),
        (rec("Aldshmya"), "الدشمية", "", rec("Bouira")),
        (rec("Alajyba"), "العجيبة", "", rec("Bouira")),
        (rec("Almamwra"), "المعمورة", "", rec("Bouira")),
        (rec("AlmqrAny"), "المقراني", "", rec("Bouira")),
        (rec("AlhAshmya"), "الهاشمية", "", rec("Bouira")),
        (rec("byrghbAlw"), "بئر غبالو", "", rec("Bouira")),
        (rec("brjAwkhrys"), "برج أوخريص", "", rec("Bouira")),
        (rec("bshlwl"), "بشلول", "", rec("Bouira")),
        (rec("bwdrbAla"), "بودربالة", "", rec("Bouira")),
        (rec("bwkrm"), "بوكرم", "", rec("Bouira")),
        (rec("tAghzwt"), "تاغزوت", "", rec("Bouira")),
        (rec("tAqdyt"), "تاقديت", "", rec("Bouira")),
        (rec("jbAhya"), "جباحية", "", rec("Bouira")),
        (rec("hnyf"), "حنيف", "", rec("Bouira")),
        (rec("hyzr"), "حيزر", "", rec("Bouira")),
        (rec("dyra"), "ديرة", "", rec("Bouira")),
        (rec("rwrAwa"), "روراوة", "", rec("Bouira")),
        (rec("rydAn"), "ريدان", "", rec("Bouira")),
        (rec("zbrbr"), "زبربر", "", rec("Bouira")),
        (rec("shAryj"), "سحاريج", "", rec("Bouira")),
        (rec("swrAlghzlAn"), "سور الغزلان", "", rec("Bouira")),
        (rec("swqAlkhmys"), "سوق الخميس", "", rec("Bouira")),
        (rec("shrfa"), "شرفة", "", rec("Bouira")),
        (rec("aynAltrk"), "عين الترك", "", rec("Bouira")),
        (rec("aynAlhjr"), "عين الحجر", "", rec("Bouira")),
        (rec("aynAlalwy"), "عين العلوي", "", rec("Bouira")),
        (rec("aynbsAm"), "عين بسام", "", rec("Bouira")),
        (rec("qAdrya"), "قادرية", "", rec("Bouira")),
        (rec("qrwma"), "قرومة", "", rec("Bouira")),
        (rec("mzdwr"), "مزدور", "", rec("Bouira")),
        (rec("mala"), "معلة", "", rec("Bouira")),
        (rec("wAdyAlbrdy"), "وادي البردي", "", rec("Bouira")),
        (rec("Adls"), "أدلس", "", rec("Tamanrasset")),
        (rec("Ablsa"), "ابلسة", "", rec("Tamanrasset")),
        (rec("tAzrwk"), "تاظروك", "", rec("Tamanrasset")),
        (rec("tmnrAst"), "تمنراست", "", rec("Tamanrasset")),
        (rec("aynAmql"), "عين امقل", "", rec("Tamanrasset")),
        (rec("Amaly"), "أم علي", "", rec("Tebessa")),
        (rec("AlhwyjbAt"), "الحويجبات", "", rec("Tebessa")),
        (rec("Alaqla"), "العقلة", "", rec("Tebessa")),
        (rec("AlaqlaAlmAlha"), "العقلة المالحة", "", rec("Tebessa")),
        (rec("AlawynAt"), "العوينات", "", rec("Tebessa")),
        (rec("Alkwyf"), "الكويف", "", rec("Tebessa")),
        (rec("AlmAAlAbyd"), "الماء الابيض", "", rec("Tebessa")),
        (rec("Almryj"), "المريج", "", rec("Tebessa")),
        (rec("Almzraa"), "المزرعة", "", rec("Tebessa")),
        (rec("byrAldhhb"), "بئر الذهب", "", rec("Tebessa")),
        (rec("byrmqdm"), "بئر مقدم", "", rec("Tebessa")),
        (rec("bjn"), "بجن", "", rec("Tebessa")),
        (rec("bkArya"), "بكارية", "", rec("Tebessa")),
        (rec("bwkhdra"), "بوخضرة", "", rec("Tebessa")),
        (rec("bwlhAfAldyr"), "بولحاف الدير", "", rec("Tebessa")),
        (rec("tbsa"), "تبسة", "", rec("Tebessa")),
        (rec("thlyjAn"), "ثليجان", "", rec("Tebessa")),
        (rec("sthqntys"), "سطح قنطيس", "", rec("Tebessa")),
        (rec("sfsAfAlwsra"), "صفصاف الوسرى", "", rec("Tebessa")),
        (rec("aynAlzrqA"), "عين الزرقاء", "", rec("Tebessa")),
        (rec("frkAn"), "فركان", "", rec("Tebessa")),
        (rec("qryqr"), "قريقر", "", rec("Tebessa")),
        (rec("nqryn"), "نقرين", "", rec("Tebessa")),
        (rec("AwlAdryAh"), "أولاد رياح", "", rec("Tlemcen")),
        (rec("AwlAdmymwn"), "أولاد ميمون", "", rec("Tlemcen")),
        (rec("Albwyhy"), "البويهي", "", rec("Tlemcen")),
        (rec("AlhnAya"), "الحناية", "", rec("Tlemcen")),
        (rec("Alrmshy"), "الرمشي", "", rec("Tlemcen")),
        (rec("AlswAhlya"), "السواحلية", "", rec("Tlemcen")),
        (rec("AlswAny"), "السواني", "", rec("Tlemcen")),
        (rec("Alarysha"), "العريشة", "", rec("Tlemcen")),
        (rec("AlazAyl"), "العزايل", "", rec("Tlemcen")),
        (rec("AlghzwAt"), "الغزوات", "", rec("Tlemcen")),
        (rec("Alfhwl"), "الفحول", "", rec("Tlemcen")),
        (rec("Alqwr"), "القور", "", rec("Tlemcen")),
        (rec("bAbAlasa"), "باب العسة", "", rec("Tlemcen")),
        (rec("bnskrAn"), "بن سكران", "", rec("Tlemcen")),
        (rec("bnybhdl"), "بني بهدل", "", rec("Tlemcen")),
        (rec("bnybwsayd"), "بني بوسعيد", "", rec("Tlemcen")),
        (rec("bnykhlAd"), "بني خلاد", "", rec("Tlemcen")),
        (rec("bnysnws"), "بني سنوس", "", rec("Tlemcen")),
        (rec("bnysmyl"), "بني صميل", "", rec("Tlemcen")),
        (rec("bnymstr"), "بني مستر", "", rec("Tlemcen")),
        (rec("bnywArsws"), "بني وارسوس", "", rec("Tlemcen")),
        (rec("bwhlw"), "بوحلو", "", rec("Tlemcen")),
        (rec("tlmsAn"), "تلمسان", "", rec("Tlemcen")),
        (rec("tyAnt"), "تيانت", "", rec("Tlemcen")),
        (rec("tyrnybnyhdyl"), "تيرني بني هديل", "", rec("Tlemcen")),
        (rec("jbAla"), "جبالة", "", rec("Tlemcen")),
        (rec("hmAmbwghrAra"), "حمام بوغرارة", "", rec("Tlemcen")),
        (rec("dAryghmrAsn"), "دار يغمراسن", "", rec("Tlemcen")),
        (rec("znAta"), "زناتة", "", rec("Tlemcen")),
        (rec("sbdw"), "سبدو", "", rec("Tlemcen")),
        (rec("sbaashywkh"), "سبعة شيوخ", "", rec("Tlemcen")),
        (rec("swqAlthlAthA"), "سوق الثلاثاء", "", rec("Tlemcen")),
        (rec("sydyAljylAly"), "سيدي الجيلالي", "", rec("Tlemcen")),
        (rec("sydyAlabdly"), "سيدي العبدلي", "", rec("Tlemcen")),
        (rec("sydymjAhd"), "سيدي مجاهد", "", rec("Tlemcen")),
        (rec("shtwAn"), "شتوان", "", rec("Tlemcen")),
        (rec("sbra"), "صبرة", "", rec("Tlemcen")),
        (rec("amyr"), "عمير", "", rec("Tlemcen")),
        (rec("aynAlkbyra"), "عين الكبيرة", "", rec("Tlemcen")),
        (rec("aynAlnhAla"), "عين النحالة", "", rec("Tlemcen")),
        (rec("ayntAlwt"), "عين تالوت", "", rec("Tlemcen")),
        (rec("aynghrAba"), "عين غرابة", "", rec("Tlemcen")),
        (rec("aynftAh"), "عين فتاح", "", rec("Tlemcen")),
        (rec("aynfza"), "عين فزة", "", rec("Tlemcen")),
        (rec("aynywsf"), "عين يوسف", "", rec("Tlemcen")),
        (rec("flAwsn"), "فلاوسن", "", rec("Tlemcen")),
        (rec("mrsabnmhydy"), "مرسى بن مهيدي", "", rec("Tlemcen")),
        (rec("msyrdaAlfwAqa"), "مسيردة الفواقة", "", rec("Tlemcen")),
        (rec("mghnya"), "مغنية", "", rec("Tlemcen")),
        (rec("mnswra"), "منصورة", "", rec("Tlemcen")),
        (rec("ndrwma"), "ندرومة", "", rec("Tlemcen")),
        (rec("hnyn"), "هنين", "", rec("Tlemcen")),
        (rec("wAdyAlkhdr"), "وادي الخضر", "", rec("Tlemcen")),
        (rec("Alrhwya"), "الرحوية", "", rec("Tiaret")),
        (rec("AlrshAyqa"), "الرشايقة", "", rec("Tiaret")),
        (rec("Alsbt"), "السبت", "", rec("Tiaret")),
        (rec("Alsbayn"), "السبعين", "", rec("Tiaret")),
        (rec("Alswqr"), "السوقر", "", rec("Tiaret")),
        (rec("AlfAyja"), "الفايجة", "", rec("Tiaret")),
        (rec("AlnAzwra"), "الناظورة", "", rec("Tiaret")),
        (rec("Alnayma"), "النعيمة", "", rec("Tiaret")),
        (rec("bwqra2"), "بوقرة", "", rec("Tiaret")),
        (rec("tAqdmt"), "تاقدمت", "", rec("Tiaret")),
        (rec("tkhmrt"), "تخمرت", "", rec("Tiaret")),
        (rec("twsnyna"), "توسنينة", "", rec("Tiaret")),
        (rec("tyArt"), "تيارت", "", rec("Tiaret")),
        (rec("tyda"), "تيدة", "", rec("Tiaret")),
        (rec("jbylAtAlrsfA"), "جبيلات الرصفاء", "", rec("Tiaret")),
        (rec("jylAlybnamAr"), "جيلالي بن عمار", "", rec("Tiaret")),
        (rec("hmAdya"), "حمادية", "", rec("Tiaret")),
        (rec("dhmwny"), "دحموني", "", rec("Tiaret")),
        (rec("zmAlaAlAmyrabdAlqAdr"), "زمالة  الأمير عبد القادر", "", rec("Tiaret")),
        (rec("srghyn"), "سرغين", "", rec("Tiaret")),
        (rec("syabdAlghny"), "سي عبد الغني", "", rec("Tiaret")),
        (rec("sydybkhty"), "سيدي بختي", "", rec("Tiaret")),
        (rec("sydyhsny"), "سيدي حسني", "", rec("Tiaret")),
        (rec("sydyabdAlrhmn2"), "سيدي عبد الرحمن", "", rec("Tiaret")),
        (rec("sydyalymlAl"), "سيدي علي ملال", "", rec("Tiaret")),
        (rec("shhyma"), "شحيمة", "", rec("Tiaret")),
        (rec("aynAlhdyd"), "عين الحديد", "", rec("Tiaret")),
        (rec("aynAldhhb"), "عين الذهب", "", rec("Tiaret")),
        (rec("aynbwshqyf"), "عين بوشقيف", "", rec("Tiaret")),
        (rec("ayndzAryt"), "عين دزاريت", "", rec("Tiaret")),
        (rec("aynkrms"), "عين كرمس", "", rec("Tiaret")),
        (rec("frnda"), "فرندة", "", rec("Tiaret")),
        (rec("qrtwfa"), "قرطوفة", "", rec("Tiaret")),
        (rec("qsrAlshlAla"), "قصر الشلالة", "", rec("Tiaret")),
        (rec("mAdna"), "مادنة", "", rec("Tiaret")),
        (rec("mdrwsa"), "مدروسة", "", rec("Tiaret")),
        (rec("mdrysa"), "مدريسة", "", rec("Tiaret")),
        (rec("mshraAlsfA"), "مشرع الصفا", "", rec("Tiaret")),
        (rec("mghyla"), "مغيلة", "", rec("Tiaret")),
        (rec("mlAkw"), "ملاكو", "", rec("Tiaret")),
        (rec("mhdya"), "مهدية", "", rec("Tiaret")),
        (rec("wAdylyly"), "وادي ليلي", "", rec("Tiaret")),
        (rec("Abyywsf"), "أبي يوسف", "", rec("TiziOuzou")),
        (rec("Azfwn"), "أزفون", "", rec("TiziOuzou")),
        (rec("Asyywsf"), "أسي يوسف", "", rec("TiziOuzou")),
        (rec("Aghryb"), "أغريب", "", rec("TiziOuzou")),
        (rec("Aqrw"), "أقرو", "", rec("TiziOuzou")),
        (rec("AqnyqghrAn"), "أقني قغران", "", rec("TiziOuzou")),
        (rec("AytAwmAlw"), "أيت  أومالو", "", rec("TiziOuzou")),
        (rec("AytbwAdw"), "أيت بــوادو", "", rec("TiziOuzou")),
        (rec("Aytbwmhdy"), "أيت بومهدي", "", rec("TiziOuzou")),
        (rec("Ayttwdrt"), "أيت تودرت", "", rec("TiziOuzou")),
        (rec("Aytkhlyly"), "أيت خليلي", "", rec("TiziOuzou")),
        (rec("AytshAfa"), "أيت شافع", "", rec("TiziOuzou")),
        (rec("AytaqwAsha"), "أيت عقـواشة", "", rec("TiziOuzou")),
        (rec("Aytaysamymwn"), "أيت عيسى ميمون", "", rec("TiziOuzou")),
        (rec("Aytmhmwd"), "أيت محمود", "", rec("TiziOuzou")),
        (rec("Aytyhymwsa"), "أيت يحي موسى", "", rec("TiziOuzou")),
        (rec("Aytyhya"), "أيت يحيى", "", rec("TiziOuzou")),
        (rec("IbwdrArn"), "إبودرارن", "", rec("TiziOuzou")),
        (rec("Iakwrn"), "إعــكورن", "", rec("TiziOuzou")),
        (rec("IfrhwnAn"), "إفــرحــونان", "", rec("TiziOuzou")),
        (rec("Iflysn"), "إفليـــسن", "", rec("TiziOuzou")),
        (rec("ImswhAl"), "إمســوحال", "", rec("TiziOuzou")),
        (rec("IyjAr"), "إيجــار", "", rec("TiziOuzou")),
        (rec("Iyrjn"), "إيرجـــن", "", rec("TiziOuzou")),
        (rec("IyfyghA"), "إيفيغاء", "", rec("TiziOuzou")),
        (rec("Iylyltn"), "إيلـيــلتـن", "", rec("TiziOuzou")),
        (rec("IylwlaAwmAlw"), "إيلولة أومـــالو", "", rec("TiziOuzou")),
        (rec("Aqbyl"), "اقبيل", "", rec("TiziOuzou")),
        (rec("AlArbaAnAthIyrAthn"), "الأربعــاء ناث إيراثن", "", rec("TiziOuzou")),
        (rec("bnyzmnzAr"), "بنــــي زمنزار", "", rec("TiziOuzou")),
        (rec("bnydwAla"), "بني دوالة", "", rec("TiziOuzou")),
        (rec("bnyzyky"), "بني زيكــي", "", rec("TiziOuzou")),
        (rec("bnyaysy"), "بني عيسي", "", rec("TiziOuzou")),
        (rec("bnyyny"), "بني يني", "", rec("TiziOuzou")),
        (rec("bwjyma"), "بوجيمة", "", rec("TiziOuzou")),
        (rec("bwzqn"), "بوزقــن", "", rec("TiziOuzou")),
        (rec("bwghny"), "بوغني", "", rec("TiziOuzou")),
        (rec("bwnwh"), "بونوح", "", rec("TiziOuzou")),
        (rec("tAdmAyt"), "تادمايت", "", rec("TiziOuzou")),
        (rec("tyrmtyn"), "تيرمتين", "", rec("TiziOuzou")),
        (rec("tyzyrAshd"), "تيزي راشد", "", rec("TiziOuzou")),
        (rec("tyzyghnyf"), "تيزي غنيف", "", rec("TiziOuzou")),
        (rec("tyzynthlAtha"), "تيزي نثلاثة", "", rec("TiziOuzou")),
        (rec("tyzywzw"), "تيزي وزو", "", rec("TiziOuzou")),
        (rec("tyqzyrt"), "تيقـزيرت", "", rec("TiziOuzou")),
        (rec("tymyzAr"), "تيمـيزار", "", rec("TiziOuzou")),
        (rec("dhrAaAlmyzAn"), "ذراع الميزان", "", rec("TiziOuzou")),
        (rec("dhrAabnkhda"), "ذراع بن خدة", "", rec("TiziOuzou")),
        (rec("zkry"), "زكري", "", rec("TiziOuzou")),
        (rec("swqAlIthnyn"), "سوق الإثنين", "", rec("TiziOuzou")),
        (rec("sydynamAn"), "سيدي نعمان", "", rec("TiziOuzou")),
        (rec("swAma"), "صوامـــع", "", rec("TiziOuzou")),
        (rec("azAzqa"), "عزازقة", "", rec("TiziOuzou")),
        (rec("aynAlhmAm"), "عين الحمام", "", rec("TiziOuzou")),
        (rec("aynAlzAwya"), "عين الزاوية", "", rec("TiziOuzou")),
        (rec("fryha"), "فريحة", "", rec("TiziOuzou")),
        (rec("fryqAt"), "فريقات", "", rec("TiziOuzou")),
        (rec("mAkwda"), "ماكودة", "", rec("TiziOuzou")),
        (rec("mshtrAs"), "مشطراس", "", rec("TiziOuzou")),
        (rec("maAtqa"), "معـــاتقة", "", rec("TiziOuzou")),
        (rec("mqla"), "مقــلع", "", rec("TiziOuzou")),
        (rec("mkyra"), "مكيرة", "", rec("TiziOuzou")),
        (rec("myzrAna"), "ميزرانـــة", "", rec("TiziOuzou")),
        (rec("wAsyf"), "واسيف", "", rec("TiziOuzou")),
        (rec("wAdya"), "واضية", "", rec("TiziOuzou")),
        (rec("wAqnwn"), "واقنون", "", rec("TiziOuzou")),
        (rec("ytAfn"), "يطــافن", "", rec("TiziOuzou")),
        (rec("Abnaknwn"), "ابن عكنون", "", rec("Alger")),
        (rec("AlAbyAr"), "الابيار", "", rec("Alger")),
        (rec("AljzAyrAlwsta"), "الجزائر الوسطى", "", rec("Alger")),
        (rec("AlhrAsh"), "الحراش", "", rec("Alger")),
        (rec("AlhmAmAt"), "الحمامات", "", rec("Alger")),
        (rec("AlkhrAysya"), "الخرايسية", "", rec("Alger")),
        (rec("AldArAlbydA"), "الدار البيضاء", "", rec("Alger")),
        (rec("AldrArya"), "الدرارية", "", rec("Alger")),
        (rec("Aldwyra"), "الدويرة", "", rec("Alger")),
        (rec("AlrAyshmydw"), "الرايس حميدو", "", rec("Alger")),
        (rec("AlrhmAnya"), "الرحمانية", "", rec("Alger")),
        (rec("Alrwyba"), "الرويبة", "", rec("Alger")),
        (rec("AlshAwla"), "السحاولة", "", rec("Alger")),
        (rec("AlshrAqa"), "الشراقة", "", rec("Alger")),
        (rec("AlaAshwr"), "العاشور", "", rec("Alger")),
        (rec("Alqba"), "القبة", "", rec("Alger")),
        (rec("Alqsba"), "القصبة", "", rec("Alger")),
        (rec("AlkAlytws"), "الكاليتوس", "", rec("Alger")),
        (rec("Almhmdya"), "المحمدية", "", rec("Alger")),
        (rec("Almdnya"), "المدنية", "", rec("Alger")),
        (rec("AlmrAdya"), "المرادية", "", rec("Alger")),
        (rec("Almrsa2"), "المرسى", "", rec("Alger")),
        (rec("AlmaAlma"), "المعالمة", "", rec("Alger")),
        (rec("AlmghArya"), "المغارية", "", rec("Alger")),
        (rec("AwlAdshbl"), "اولاد شبل", "", rec("Alger")),
        (rec("AwlAdfAyt"), "اولاد فايت", "", rec("Alger")),
        (rec("byrtwta"), "بئر توتة", "", rec("Alger")),
        (rec("byrkhAdm"), "بئر خادم", "", rec("Alger")),
        (rec("byrmrAdrAys"), "بئر مراد رايس", "", rec("Alger")),
        (rec("bAbAlzwAr"), "باب الزوار", "", rec("Alger")),
        (rec("bAbAlwAdy"), "باب الوادي", "", rec("Alger")),
        (rec("bAbAhsn"), "بابا حسن", "", rec("Alger")),
        (rec("bAshjrAh"), "باش جراح", "", rec("Alger")),
        (rec("brAqy"), "براقي", "", rec("Alger")),
        (rec("brjAlbhry"), "برج البحري", "", rec("Alger")),
        (rec("brjAlkyfAn"), "برج الكيفان", "", rec("Alger")),
        (rec("bnymsws"), "بني مسوس", "", rec("Alger")),
        (rec("bwrwba"), "بوروبة", "", rec("Alger")),
        (rec("bwzryaa"), "بوزريعة", "", rec("Alger")),
        (rec("bwlwghynbnzyry"), "بولوغين بن زيري", "", rec("Alger")),
        (rec("tsAlaAlmrja"), "تسالة المرجة", "", rec("Alger")),
        (rec("jsrqsntyna"), "جسر قسنطينة", "", rec("Alger")),
        (rec("hsyndAy"), "حسين داي", "", rec("Alger")),
        (rec("hydra"), "حيدرة", "", rec("Alger")),
        (rec("dAlyAbrAhym"), "دالي ابراهيم", "", rec("Alger")),
        (rec("rghAya"), "رغاية", "", rec("Alger")),
        (rec("zrAlda"), "زرالدة", "", rec("Alger")),
        (rec("stAwAly"), "سطاوالي", "", rec("Alger")),
        (rec("swydAnya"), "سويدانية", "", rec("Alger")),
        (rec("sydyAmhmd"), "سيدي امحمد", "", rec("Alger")),
        (rec("sydymwsa"), "سيدي موسى", "", rec("Alger")),
        (rec("aynbnyAn"), "عين بنيان", "", rec("Alger")),
        (rec("ayntAya"), "عين طاية", "", rec("Alger")),
        (rec("mhmdblwzdAd"), "محمد بلوزداد", "", rec("Alger")),
        (rec("hrAwa"), "هراوة", "", rec("Alger")),
        (rec("wAdyAlsmAr"), "وادي السمار", "", rec("Alger")),
        (rec("wAdyqrysh"), "وادي قريش", "", rec("Alger")),
        (rec("AmAlazAm"), "أم العظام", "", rec("Djelfa")),
        (rec("AlAdrysya"), "الادريسية", "", rec("Djelfa")),
        (rec("Aljlfa"), "الجلفة", "", rec("Djelfa")),
        (rec("Alkhmys"), "الخميس", "", rec("Djelfa")),
        (rec("AlshArf"), "الشارف", "", rec("Djelfa")),
        (rec("Alqdyd"), "القديد", "", rec("Djelfa")),
        (rec("bnyaqwb"), "بن يعقوب", "", rec("Djelfa")),
        (rec("bnhAr"), "بنهار", "", rec("Djelfa")),
        (rec("bwyraAlAhdAb"), "بويرة الأحداب", "", rec("Djelfa")),
        (rec("byryn"), "بيرين", "", rec("Djelfa")),
        (rec("tazmyt"), "تعظميت", "", rec("Djelfa")),
        (rec("hAsyAlash"), "حاسي العش", "", rec("Djelfa")),
        (rec("hAsybhbh"), "حاسي بحبح", "", rec("Djelfa")),
        (rec("hAsyfdwl"), "حاسي فدول", "", rec("Djelfa")),
        (rec("hdAlshAry"), "حد الصحاري", "", rec("Djelfa")),
        (rec("dArAlshywkh"), "دار الشيوخ", "", rec("Djelfa")),
        (rec("dldwl"), "دلدول", "", rec("Djelfa")),
        (rec("dwys"), "دويس", "", rec("Djelfa")),
        (rec("zafrAn"), "زعفران", "", rec("Djelfa")),
        (rec("zkAr"), "زكار", "", rec("Djelfa")),
        (rec("sdAlrhAl"), "سد الرحال", "", rec("Djelfa")),
        (rec("slmAna"), "سلمانة", "", rec("Djelfa")),
        (rec("sydybAyzyd"), "سيدي بايزيد", "", rec("Djelfa")),
        (rec("sydylajAl"), "سيدي لعجال", "", rec("Djelfa")),
        (rec("amwra"), "عمورة", "", rec("Djelfa")),
        (rec("aynAlIbl"), "عين الإبل", "", rec("Djelfa")),
        (rec("aynAlshhdA"), "عين الشهداء", "", rec("Djelfa")),
        (rec("aynfqh"), "عين فقه", "", rec("Djelfa")),
        (rec("aynmabd"), "عين معبد", "", rec("Djelfa")),
        (rec("aynwsAra"), "عين وسارة", "", rec("Djelfa")),
        (rec("fydAlbtma"), "فيض البطمة", "", rec("Djelfa")),
        (rec("qrnyny"), "قرنيني", "", rec("Djelfa")),
        (rec("qtAra"), "قطارة", "", rec("Djelfa")),
        (rec("mjbAra"), "مجبارة", "", rec("Djelfa")),
        (rec("msad"), "مسعد", "", rec("Djelfa")),
        (rec("mlylyha"), "مليليحة", "", rec("Djelfa")),
        (rec("ArAqnswysy"), "أراقن سويسي", "", rec("Jijel")),
        (rec("AwlAdrAbh"), "أولاد رابح", "", rec("Jijel")),
        (rec("AwlAdyhyakhdrwsh"), "أولاد يحيى خدروش", "", rec("Jijel")),
        (rec("AlAmyrabdAlqAdr"), "الامير عبد القادر", "", rec("Jijel")),
        (rec("Aljmaabnyhbyby"), "الجمعة بني حبيبي", "", rec("Jijel")),
        (rec("AlstAra"), "السطارة", "", rec("Jijel")),
        (rec("Alshhna"), "الشحنة", "", rec("Jijel")),
        (rec("Alshqfa"), "الشقفة", "", rec("Jijel")),
        (rec("AltAhyr"), "الطاهير", "", rec("Jijel")),
        (rec("Alansr"), "العنصر", "", rec("Jijel")),
        (rec("AlawAna"), "العوانة", "", rec("Jijel")),
        (rec("AlqnArnshfy"), "القنار نشفي", "", rec("Jijel")),
        (rec("Almylya"), "الميلية", "", rec("Jijel")),
        (rec("brjAlthr"), "برج الطهر", "", rec("Jijel")),
        (rec("bwdryaabnyyAjys"), "بودريعة بني  ياجيس", "", rec("Jijel")),
        (rec("bwrAwyblhAdf"), "بوراوي بلهادف", "", rec("Jijel")),
        (rec("bwsyfAwlAdaskr"), "بوسيف أولاد عسكر", "", rec("Jijel")),
        (rec("tAksna"), "تاكسنة", "", rec("Jijel")),
        (rec("jyjl"), "جيجل", "", rec("Jijel")),
        (rec("jymla"), "جيملة", "", rec("Jijel")),
        (rec("khyrywAdajwl"), "خيري واد عجول", "", rec("Jijel")),
        (rec("zyAmamnswrya"), "زيامة منصورية", "", rec("Jijel")),
        (rec("slmabnzyAda"), "سلمى بن زيادة", "", rec("Jijel")),
        (rec("sydyabdAlazyz"), "سيدي عبد العزيز", "", rec("Jijel")),
        (rec("sydymarwf"), "سيدي معروف", "", rec("Jijel")),
        (rec("ghbAla"), "غبالة", "", rec("Jijel")),
        (rec("qAws"), "قاوس", "", rec("Jijel")),
        (rec("wjAna"), "وجانة", "", rec("Jijel")),
        (rec("AwrysyA"), "أوريسيا", "", rec("Setif")),
        (rec("AwlAdtbAn"), "أولاد تبان", "", rec("Setif")),
        (rec("AwlAdsyAhmd"), "أولاد سي أحمد", "", rec("Setif")),
        (rec("AwlAdsAbr"), "أولاد صابر", "", rec("Setif")),
        (rec("AwlAdadwAn"), "أولاد عدوان", "", rec("Setif")),
        (rec("AytnwAlmzAda"), "أيت نوال مزادة", "", rec("Setif")),
        (rec("Altla"), "التلة", "", rec("Setif")),
        (rec("AlhAma"), "الحامة", "", rec("Setif")),
        (rec("AldhAmsha"), "الدهامشة", "", rec("Setif")),
        (rec("Alrsfa"), "الرصفة", "", rec("Setif")),
        (rec("AltAya"), "الطاية", "", rec("Setif")),
        (rec("Alalma"), "العلمة", "", rec("Setif")),
        (rec("Alwlja"), "الولجة", "", rec("Setif")),
        (rec("Ayttyzy"), "ايت تيزي", "", rec("Setif")),
        (rec("byrAlarsh"), "بئر العرش", "", rec("Setif")),
        (rec("byrhdAda"), "بئر حدادة", "", rec("Setif")),
        (rec("bAbwr"), "بابور", "", rec("Setif")),
        (rec("bAzrskra"), "بازر سكرة", "", rec("Setif")),
        (rec("blAaa"), "بلاعة", "", rec("Setif")),
        (rec("bnyshbAna"), "بني شبانة", "", rec("Setif")),
        (rec("bnyazyz"), "بني عزيز", "", rec("Setif")),
        (rec("bnyfwda"), "بني فودة", "", rec("Setif")),
        (rec("bnymwhly"), "بني موحلي", "", rec("Setif")),
        (rec("bnywrtylAn"), "بني ورتيلان", "", rec("Setif")),
        (rec("bnywsyn"), "بني وسين", "", rec("Setif")),
        (rec("bwslAm"), "بوسلام", "", rec("Setif")),
        (rec("bwtAlb"), "بوطالب", "", rec("Setif")),
        (rec("bwandAs"), "بوعنداس", "", rec("Setif")),
        (rec("bwqAaa"), "بوقاعة", "", rec("Setif")),
        (rec("bydAbrj"), "بيضاء برج", "", rec("Setif")),
        (rec("tAshwda"), "تاشودة", "", rec("Setif")),
        (rec("tAlaIyfAsn"), "تالة إيفاسن", "", rec("Setif")),
        (rec("tyzynbshAr"), "تيزي نبشار", "", rec("Setif")),
        (rec("jmyla"), "جميلة", "", rec("Setif")),
        (rec("hrbyl"), "حربيل", "", rec("Setif")),
        (rec("hmAmAlskhna"), "حمام السخنة", "", rec("Setif")),
        (rec("hmAmqrqwr"), "حمام قرقور", "", rec("Setif")),
        (rec("dhrAaqbyla"), "ذراع قبيلة", "", rec("Setif")),
        (rec("srjAlghwl"), "سرج الغول", "", rec("Setif")),
        (rec("styf"), "سطيف", "", rec("Setif")),
        (rec("sAlhbAy"), "صالح باي", "", rec("Setif")),
        (rec("amwsha"), "عموشة", "", rec("Setif")),
        (rec("aynAzAl"), "عين أزال", "", rec("Setif")),
        (rec("aynAlhjr2"), "عين الحجر", "", rec("Setif")),
        (rec("aynAlrwa"), "عين الروى", "", rec("Setif")),
        (rec("aynAlsbt"), "عين السبت", "", rec("Setif")),
        (rec("aynAlkbyra2"), "عين الكبيرة", "", rec("Setif")),
        (rec("aynabAsa"), "عين عباسة", "", rec("Setif")),
        (rec("aynlqrAj"), "عين لقراج", "", rec("Setif")),
        (rec("qsrAlAbtAl"), "قصر الابطال", "", rec("Setif")),
        (rec("qlAl"), "قلال", "", rec("Setif")),
        (rec("qltazrqA"), "قلتة زرقاء", "", rec("Setif")),
        (rec("qnzAt"), "قنزات", "", rec("Setif")),
        (rec("mAwklAn"), "ماوكلان", "", rec("Setif")),
        (rec("mzlwq"), "مزلوق", "", rec("Setif")),
        (rec("maAwya"), "معاوية", "", rec("Setif")),
        (rec("wAdAlbArd"), "واد البارد", "", rec("Setif")),
        (rec("AwlAdIbrAhym"), "أولاد إبراهيم", "", rec("Saida")),
        (rec("AwlAdkhAld"), "أولاد خالد", "", rec("Saida")),
        (rec("AlhsAsna"), "الحساسنة", "", rec("Saida")),
        (rec("Almamwra2"), "المعمورة", "", rec("Saida")),
        (rec("tyrsyn"), "تيرسين", "", rec("Saida")),
        (rec("dwythAbt"), "دوي ثابت", "", rec("Saida")),
        (rec("sayda"), "سعيدة", "", rec("Saida")),
        (rec("sydyAhmd"), "سيدي احمد", "", rec("Saida")),
        (rec("sydybwbkr"), "سيدي بوبكر", "", rec("Saida")),
        (rec("sydyamr"), "سيدي عمر", "", rec("Saida")),
        (rec("aynAlhjr3"), "عين الحجر", "", rec("Saida")),
        (rec("aynAlskhwna"), "عين السخونة", "", rec("Saida")),
        (rec("aynAlsltAn"), "عين السلطان", "", rec("Saida")),
        (rec("mwlAyAlarby"), "مولاي العربي", "", rec("Saida")),
        (rec("hwnt"), "هونت", "", rec("Saida")),
        (rec("ywb"), "يوب", "", rec("Saida")),
        (rec("AmAltwb"), "أم الطوب", "", rec("Skikda")),
        (rec("AwlAdhbAba"), "أولاد حبابة", "", rec("Skikda")),
        (rec("AwlAdatya"), "أولاد عطية", "", rec("Skikda")),
        (rec("AlhdAyq"), "الحدائق", "", rec("Skikda")),
        (rec("Alhrwsh"), "الحروش", "", rec("Skikda")),
        (rec("Alzytwna"), "الزيتونة", "", rec("Skikda")),
        (rec("Alsbt2"), "السبت", "", rec("Skikda")),
        (rec("AlshrAya"), "الشرايع", "", rec("Skikda")),
        (rec("Alghdyr"), "الغدير", "", rec("Skikda")),
        (rec("Alql"), "القل", "", rec("Skikda")),
        (rec("Alkrkra"), "الكركرة", "", rec("Skikda")),
        (rec("Almrsa3"), "المرسى", "", rec("Skikda")),
        (rec("Alwljabwlblwt"), "الولجة بولبلوط", "", rec("Skikda")),
        (rec("bkwshlkhdr"), "بكوش لخضر", "", rec("Skikda")),
        (rec("bnazwz"), "بن عزوز", "", rec("Skikda")),
        (rec("bnybshyr"), "بني بشير", "", rec("Skikda")),
        (rec("bnyzyd"), "بني زيد", "", rec("Skikda")),
        (rec("bnywlbAn"), "بني ولبان", "", rec("Skikda")),
        (rec("bwshtAta"), "بوشطاطة", "", rec("Skikda")),
        (rec("bynAlwydAn"), "بين الويدان", "", rec("Skikda")),
        (rec("tmAlws"), "تمالوس", "", rec("Skikda")),
        (rec("jndlsadymhmd"), "جندل سعدي محمد", "", rec("Skikda")),
        (rec("hmAdykrwma"), "حمادي كرومة", "", rec("Skikda")),
        (rec("khnAqmAyw"), "خناق مايو", "", rec("Skikda")),
        (rec("rmdAnjmAl"), "رمضان جمال", "", rec("Skikda")),
        (rec("zrdAza"), "زردازة", "", rec("Skikda")),
        (rec("skykda"), "سكيكدة", "", rec("Skikda")),
        (rec("sydymzghysh"), "سيدي مزغيش", "", rec("Skikda")),
        (rec("sAlhbwAlshawr"), "صالح بو الشعور", "", rec("Skikda")),
        (rec("azAba"), "عزابة", "", rec("Skikda")),
        (rec("aynbwzyAn"), "عين بوزيان", "", rec("Skikda")),
        (rec("aynzwyt"), "عين زويت", "", rec("Skikda")),
        (rec("aynshrshAr"), "عين شرشار", "", rec("Skikda")),
        (rec("aynqshra"), "عين قشرة", "", rec("Skikda")),
        (rec("flfla"), "فلفلة", "", rec("Skikda")),
        (rec("qnwAa"), "قنواع", "", rec("Skikda")),
        (rec("mjAzAldshysh"), "مجاز الدشيش", "", rec("Skikda")),
        (rec("wAdyAlzhwr"), "وادي الزهور", "", rec("Skikda")),
        (rec("Alhsyba"), "الحصيبة", "", rec("SidiBelAbbes")),
        (rec("AlshAlaAlthwra"), "السهالة الثورة", "", rec("SidiBelAbbes")),
        (rec("AldAya"), "الضاية", "", rec("SidiBelAbbes")),
        (rec("AlamArna"), "العمارنة", "", rec("SidiBelAbbes")),
        (rec("byrAlhmAm"), "بئر الحمام", "", rec("SidiBelAbbes")),
        (rec("bdrAbynAlmqrAny"), "بضرابين المقراني", "", rec("SidiBelAbbes")),
        (rec("blarby"), "بلعربي", "", rec("SidiBelAbbes")),
        (rec("bnbAdys"), "بن باديس", "", rec("SidiBelAbbes")),
        (rec("bnashybashlya"), "بن عشيبة شلية", "", rec("SidiBelAbbes")),
        (rec("bwjbhaAlbrj"), "بوجبهة البرج", "", rec("SidiBelAbbes")),
        (rec("bwkhnfys"), "بوخنفيس", "", rec("SidiBelAbbes")),
        (rec("tAwdmwt"), "تاودموت", "", rec("SidiBelAbbes")),
        (rec("tsAla"), "تسالة", "", rec("SidiBelAbbes")),
        (rec("tghAlymt"), "تغاليمت", "", rec("SidiBelAbbes")),
        (rec("tfswr"), "تفسور", "", rec("SidiBelAbbes")),
        (rec("tlAgh"), "تلاغ", "", rec("SidiBelAbbes")),
        (rec("tlmwny"), "تلموني", "", rec("SidiBelAbbes")),
        (rec("tnyra"), "تنيرة", "", rec("SidiBelAbbes")),
        (rec("hAsydhw"), "حاسي دحو", "", rec("SidiBelAbbes")),
        (rec("hAsyzhAna"), "حاسي زهانة", "", rec("SidiBelAbbes")),
        (rec("rAsAlmA"), "راس الماء", "", rec("SidiBelAbbes")),
        (rec("rjmdmwsh"), "رجم دموش", "", rec("SidiBelAbbes")),
        (rec("zrwAla"), "زروالة", "", rec("SidiBelAbbes")),
        (rec("sfyzf"), "سفيزف", "", rec("SidiBelAbbes")),
        (rec("sydyAbrAhym"), "سيدي ابراهيم", "", rec("SidiBelAbbes")),
        (rec("sydyblabAs"), "سيدي بلعباس", "", rec("SidiBelAbbes")),
        (rec("sydyhmAdwsh"), "سيدي حمادوش", "", rec("SidiBelAbbes")),
        (rec("sydykhAld"), "سيدي خالد", "", rec("SidiBelAbbes")),
        (rec("sydydhwAlzAyr"), "سيدي دحو الزاير", "", rec("SidiBelAbbes")),
        (rec("sydyshayb"), "سيدي شعيب", "", rec("SidiBelAbbes")),
        (rec("sydyalybnywb"), "سيدي علي بن يوب", "", rec("SidiBelAbbes")),
        (rec("sydyalybwsydy"), "سيدي علي بوسيدي", "", rec("SidiBelAbbes")),
        (rec("sydylhsn"), "سيدي لحسن", "", rec("SidiBelAbbes")),
        (rec("sydyyaqwb"), "سيدي يعقوب", "", rec("SidiBelAbbes")),
        (rec("shytwAnAlblAyla"), "شيطوان البلايلة", "", rec("SidiBelAbbes")),
        (rec("tAbya"), "طابية", "", rec("SidiBelAbbes")),
        (rec("aynAdn"), "عين أدن", "", rec("SidiBelAbbes")),
        (rec("aynAlbrd"), "عين البرد", "", rec("SidiBelAbbes")),
        (rec("aynAlthryd"), "عين الثريد", "", rec("SidiBelAbbes")),
        (rec("ayntndmyn"), "عين تندمين", "", rec("SidiBelAbbes")),
        (rec("aynqAda"), "عين قادة", "", rec("SidiBelAbbes")),
        (rec("lmtAr"), "لمطار", "", rec("SidiBelAbbes")),
        (rec("mrhwm"), "مرحوم", "", rec("SidiBelAbbes")),
        (rec("mryn"), "مرين", "", rec("SidiBelAbbes")),
        (rec("mzAwrw"), "مزاورو", "", rec("SidiBelAbbes")),
        (rec("msyd"), "مسيد", "", rec("SidiBelAbbes")),
        (rec("mstfabnAbrAhym"), "مصطفى بن ابراهيم", "", rec("SidiBelAbbes")),
        (rec("mkdra"), "مكدرة", "", rec("SidiBelAbbes")),
        (rec("mwlAyslysn"), "مولاي سليسن", "", rec("SidiBelAbbes")),
        (rec("wAdyAlsba"), "وادي السبع", "", rec("SidiBelAbbes")),
        (rec("wAdytAwryra"), "وادي تاوريرة", "", rec("SidiBelAbbes")),
        (rec("wAdysfywn"), "وادي سفيون", "", rec("SidiBelAbbes")),
        (rec("Albwny"), "البوني", "", rec("Annaba")),
        (rec("AltryaAt"), "التريعات", "", rec("Annaba")),
        (rec("AlhjAr"), "الحجار", "", rec("Annaba")),
        (rec("Alshrfa"), "الشرفة", "", rec("Annaba")),
        (rec("Alalma2"), "العلمة", "", rec("Annaba")),
        (rec("brhAl"), "برحال", "", rec("Annaba")),
        (rec("srAydy"), "سرايدي", "", rec("Annaba")),
        (rec("sydyamAr"), "سيدي عمار", "", rec("Annaba")),
        (rec("shtAyby"), "شطايبي", "", rec("Annaba")),
        (rec("anAba"), "عنابة", "", rec("Annaba")),
        (rec("aynAlbArda"), "عين الباردة", "", rec("Annaba")),
        (rec("wAdAlanb"), "واد العنب", "", rec("Annaba")),
        (rec("AldhwAra"), "الدهوارة", "", rec("Guelma")),
        (rec("Alrknya"), "الركنية", "", rec("Guelma")),
        (rec("Alfjwj"), "الفجوج", "", rec("Guelma")),
        (rec("brjsbAt"), "برج صباط", "", rec("Guelma")),
        (rec("blkhyr"), "بلخير", "", rec("Guelma")),
        (rec("bnjrAh"), "بن جراح", "", rec("Guelma")),
        (rec("bnymzlyn"), "بني مزلين", "", rec("Guelma")),
        (rec("bwhshAna"), "بوحشانة", "", rec("Guelma")),
        (rec("bwhmdAn"), "بوحمدان", "", rec("Guelma")),
        (rec("bwshqwf"), "بوشقوف", "", rec("Guelma")),
        (rec("bwaAtymhmwd"), "بوعاتي محمود", "", rec("Guelma")),
        (rec("bwmhraAhmd"), "بومهرة أحمد", "", rec("Guelma")),
        (rec("tAmlwka"), "تاملوكة", "", rec("Guelma")),
        (rec("jbAlaAlkhmysy"), "جبالة الخميسي", "", rec("Guelma")),
        (rec("hmAmAlnbAyl"), "حمام النبايل", "", rec("Guelma")),
        (rec("hmAmdbAgh"), "حمام دباغ", "", rec("Guelma")),
        (rec("rAsAlaqba"), "رأس العقبة", "", rec("Guelma")),
        (rec("slAwaanwna"), "سلاوة عنونة", "", rec("Guelma")),
        (rec("aynAlarby"), "عين العربي", "", rec("Guelma")),
        (rec("aynbnbydA"), "عين بن بيضاء", "", rec("Guelma")),
        (rec("aynrqAda"), "عين رقادة", "", rec("Guelma")),
        (rec("aynsndl"), "عين صندل", "", rec("Guelma")),
        (rec("aynmkhlwf"), "عين مخلوف", "", rec("Guelma")),
        (rec("qlaabwsba"), "قلعة بوصبع", "", rec("Guelma")),
        (rec("lkhzAra"), "لخزارة", "", rec("Guelma")),
        (rec("mjAzAlsfA"), "مجاز الصفاء", "", rec("Guelma")),
        (rec("mjAzamAr"), "مجاز عمار", "", rec("Guelma")),
        (rec("nshmAya"), "نشماية", "", rec("Guelma")),
        (rec("hwArybwmdyn"), "هواري بومدين", "", rec("Guelma")),
        (rec("wAdyAlznAty"), "وادي الزناتي", "", rec("Guelma")),
        (rec("wAdyAlshhm"), "وادي الشحم", "", rec("Guelma")),
        (rec("wAdyfrAgha"), "وادي فراغة", "", rec("Guelma")),
        (rec("AbnbAdysAlhrya"), "أبن باديس الهرية", "", rec("Constantine")),
        (rec("AwlAdrhmwn"), "أولاد رحمون", "", rec("Constantine")),
        (rec("AbnzyAd"), "ابن زياد", "", rec("Constantine")),
        (rec("bnyhmydAn"), "بني حميدان", "", rec("Constantine")),
        (rec("bwjrywmsawd"), "بوجريو مسعود", "", rec("Constantine")),
        (rec("dydwshmrAd"), "ديدوش مراد", "", rec("Constantine")),
        (rec("zyghwdywsf"), "زيغود يوسف", "", rec("Constantine")),
        (rec("aynAlsmAra"), "عين السمارة", "", rec("Constantine")),
        (rec("aynabyd"), "عين عبيد", "", rec("Constantine")),
        (rec("qsntyna"), "قسنطينة", "", rec("Constantine")),
        (rec("AmAljlyl"), "أم الجليل", "", rec("Medea")),
        (rec("AwlAdIbrAhym2"), "أولاد إبراهيم", "", rec("Medea")),
        (rec("AwlAdAmarf"), "أولاد امعرف", "", rec("Medea")),
        (rec("AwlAdbwashra"), "أولاد بوعشرة", "", rec("Medea")),
        (rec("AwlAddAyd"), "أولاد دايد", "", rec("Medea")),
        (rec("AwlAdantr"), "أولاد عنتر", "", rec("Medea")),
        (rec("AwlAdhlAl"), "أولاد هلال", "", rec("Medea")),
        (rec("AlbrwAqya"), "البرواقية", "", rec("Medea")),
        (rec("AlhmdAnya"), "الحمدانية", "", rec("Medea")),
        (rec("AlhwdAn"), "الحوضان", "", rec("Medea")),
        (rec("Alrbaya"), "الربعية", "", rec("Medea")),
        (rec("Alzbyrya"), "الزبيرية", "", rec("Medea")),
        (rec("AlsAnq"), "السانق", "", rec("Medea")),
        (rec("AlswAqy"), "السواقي", "", rec("Medea")),
        (rec("Alshhbwnya"), "الشهبونية", "", rec("Medea")),
        (rec("Alazyzya"), "العزيزية", "", rec("Medea")),
        (rec("AlamArya"), "العمارية", "", rec("Medea")),
        (rec("AlawynAt2"), "العوينات", "", rec("Medea")),
        (rec("AlaysAwya"), "العيساوية", "", rec("Medea")),
        (rec("AlqlbAlkbyr"), "القلب الكبير", "", rec("Medea")),
        (rec("AlkAfAlAkhdr"), "الكاف الاخضر", "", rec("Medea")),
        (rec("Almdya"), "المدية", "", rec("Medea")),
        (rec("byrbnaAbd"), "بئر بن عابد", "", rec("Medea")),
        (rec("bata"), "بعطة", "", rec("Medea")),
        (rec("bnshkAw"), "بن شكاو", "", rec("Medea")),
        (rec("bnyslymAn"), "بني سليمان", "", rec("Medea")),
        (rec("bwskn"), "بوسكن", "", rec("Medea")),
        (rec("bwshrAhyl"), "بوشراحيل", "", rec("Medea")),
        (rec("bwaysh"), "بوعيش", "", rec("Medea")),
        (rec("bwayshwn"), "بوعيشون", "", rec("Medea")),
        (rec("bwghAr"), "بوغار", "", rec("Medea")),
        (rec("bwghzwl"), "بوغزول", "", rec("Medea")),
        (rec("tAblAt"), "تابلاط", "", rec("Medea")),
        (rec("tfrAwt"), "تفراوت", "", rec("Medea")),
        (rec("tmsqyda"), "تمسقيدة", "", rec("Medea")),
        (rec("tyzymhdy"), "تيزي مهدي", "", rec("Medea")),
        (rec("thlAthdwAyr"), "ثلاث دوائر", "", rec("Medea")),
        (rec("jwAb"), "جواب", "", rec("Medea")),
        (rec("hnAsha"), "حناشة", "", rec("Medea")),
        (rec("khmsjwAma"), "خمس جوامع", "", rec("Medea")),
        (rec("drAq"), "دراق", "", rec("Medea")),
        (rec("dhrAaAlsmAr"), "ذراع السمار", "", rec("Medea")),
        (rec("sdrAya"), "سدراية", "", rec("Medea")),
        (rec("sghwAn"), "سغوان", "", rec("Medea")),
        (rec("syAlmhjwb"), "سي المحجوب", "", rec("Medea")),
        (rec("sydyAlrbya"), "سيدي الربيع", "", rec("Medea")),
        (rec("sydydAmd"), "سيدي دامد", "", rec("Medea")),
        (rec("sydyzhAr"), "سيدي زهار", "", rec("Medea")),
        (rec("sydyzyAn"), "سيدي زيان", "", rec("Medea")),
        (rec("sydynamAn2"), "سيدي نعمان", "", rec("Medea")),
        (rec("shlAlaAladhAwra"), "شلالة العذاورة", "", rec("Medea")),
        (rec("shnyql"), "شنيقل", "", rec("Medea")),
        (rec("azyz"), "عزيز", "", rec("Medea")),
        (rec("awAmry"), "عوامري", "", rec("Medea")),
        (rec("aynAqsyr"), "عين اقصير", "", rec("Medea")),
        (rec("aynbwsyf"), "عين بوسيف", "", rec("Medea")),
        (rec("qsrAlbkhAry"), "قصر البخاري", "", rec("Medea")),
        (rec("mjbr"), "مجبر", "", rec("Medea")),
        (rec("mzghna"), "مزغنة", "", rec("Medea")),
        (rec("mghrAwa"), "مغراوة", "", rec("Medea")),
        (rec("mfAtha"), "مفاتحة", "", rec("Medea")),
        (rec("myhwb"), "ميهوب", "", rec("Medea")),
        (rec("wAdyhrbyl"), "وادي حربيل", "", rec("Medea")),
        (rec("wzra"), "وزرة", "", rec("Medea")),
        (rec("AwlAdbwghAlm"), "أولاد بوغالم", "", rec("Mostaganem")),
        (rec("AwlAdmaAllh"), "أولاد مع الله", "", rec("Mostaganem")),
        (rec("AlhsyAnbnyyAhy"), "الحسيان (بني ياحي", "", rec("Mostaganem")),
        (rec("AlswAflya"), "السوافلية", "", rec("Mostaganem")),
        (rec("AltwAhrya"), "الطواهرية", "", rec("Mostaganem")),
        (rec("bnabdAlmAlkrmdAn"), "بن عبد المالك رمضان", "", rec("Mostaganem")),
        (rec("bwqyrAt"), "بوقيراط", "", rec("Mostaganem")),
        (rec("tzqAyt"), "تزقايت", "", rec("Mostaganem")),
        (rec("hAsymAmAsh"), "حاسي ماماش", "", rec("Mostaganem")),
        (rec("hjAj"), "حجاج", "", rec("Mostaganem")),
        (rec("khdra"), "خضرة", "", rec("Mostaganem")),
        (rec("khyrAldyn"), "خير الدين", "", rec("Mostaganem")),
        (rec("stydya"), "ستيدية", "", rec("Mostaganem")),
        (rec("swr"), "سور", "", rec("Mostaganem")),
        (rec("sydyblatAr"), "سيدي بلعطار", "", rec("Mostaganem")),
        (rec("sydyaly"), "سيدي علي", "", rec("Mostaganem")),
        (rec("sydylkhdr"), "سيدي لخضر", "", rec("Mostaganem")),
        (rec("syrAt"), "سيرات", "", rec("Mostaganem")),
        (rec("sfsAf"), "صفصاف", "", rec("Mostaganem")),
        (rec("syAda"), "صيادة", "", rec("Mostaganem")),
        (rec("ashaAsha"), "عشعاشة", "", rec("Mostaganem")),
        (rec("aynbwdynAr"), "عين بودينار", "", rec("Mostaganem")),
        (rec("ayntAdls"), "عين تادلس", "", rec("Mostaganem")),
        (rec("aynsydyAlshryf"), "عين سيدي الشريف", "", rec("Mostaganem")),
        (rec("aynnwysy"), "عين نويسي", "", rec("Mostaganem")),
        (rec("frnAqa"), "فرناقة", "", rec("Mostaganem")),
        (rec("mAsra"), "ماسرة", "", rec("Mostaganem")),
        (rec("mzghrAn"), "مزغران", "", rec("Mostaganem")),
        (rec("mstghAnm"), "مستغانم", "", rec("Mostaganem")),
        (rec("mnswra2"), "منصورة", "", rec("Mostaganem")),
        (rec("nkmArya"), "نكمارية", "", rec("Mostaganem")),
        (rec("wAdyAlkhyr"), "وادي الخير", "", rec("Mostaganem")),
        (rec("AwlAddrAj"), "أولاد دراج", "", rec("Msila")),
        (rec("AwlAdslymAn"), "أولاد سليمان", "", rec("Msila")),
        (rec("AwlAdsydyAbrAhym"), "أولاد سيدي ابراهيم", "", rec("Msila")),
        (rec("AwlAdadylqbAla"), "أولاد عدي لقبالة", "", rec("Msila")),
        (rec("AwlAdmAdy"), "أولاد ماضي", "", rec("Msila")),
        (rec("AwlAdmnswr"), "أولاد منصور", "", rec("Msila")),
        (rec("AlhwAmd"), "الحوامد", "", rec("Msila")),
        (rec("AlswAma"), "السوامع", "", rec("Msila")),
        (rec("Almsyla"), "المسيلة", "", rec("Msila")),
        (rec("AlmtArfa"), "المطارفة", "", rec("Msila")),
        (rec("AlmaAdyd"), "المعاضيد", "", rec("Msila")),
        (rec("AlhAml"), "الهامل", "", rec("Msila")),
        (rec("Amjdl"), "امجدل", "", rec("Msila")),
        (rec("byrfda"), "بئر فضة", "", rec("Msila")),
        (rec("brhwm"), "برهوم", "", rec("Msila")),
        (rec("blaAyba"), "بلعايبة", "", rec("Msila")),
        (rec("bnzwh"), "بن زوه", "", rec("Msila")),
        (rec("bnsrwr"), "بن سرور", "", rec("Msila")),
        (rec("bnyylmAn"), "بني يلمان", "", rec("Msila")),
        (rec("bwsaAda"), "بوسعادة", "", rec("Msila")),
        (rec("bwtyAlsAyh"), "بوطي السايح", "", rec("Msila")),
        (rec("tArmwnt"), "تارمونت", "", rec("Msila")),
        (rec("tAmsa"), "تامسة", "", rec("Msila")),
        (rec("jblmsAad"), "جبل مساعد", "", rec("Msila")),
        (rec("hmAmAldlaa"), "حمام الضلعة", "", rec("Msila")),
        (rec("khbAna"), "خبانة", "", rec("Msila")),
        (rec("khtwtysdAljyr"), "خطوطي سد الجير", "", rec("Msila")),
        (rec("dhAhna"), "دهاهنة", "", rec("Msila")),
        (rec("zrzwr"), "زرزور", "", rec("Msila")),
        (rec("slym"), "سليم", "", rec("Msila")),
        (rec("sydyAmhmd2"), "سيدي امحمد", "", rec("Msila")),
        (rec("sydyaAmr"), "سيدي عامر", "", rec("Msila")),
        (rec("sydyaysa"), "سيدي عيسى", "", rec("Msila")),
        (rec("sydyhjrs"), "سيدي هجرس", "", rec("Msila")),
        (rec("shlAl"), "شلال", "", rec("Msila")),
        (rec("aynAlhjl"), "عين الحجل", "", rec("Msila")),
        (rec("aynAlkhdrA"), "عين الخضراء", "", rec("Msila")),
        (rec("aynAlrysh"), "عين الريش", "", rec("Msila")),
        (rec("aynAlmlh"), "عين الملح", "", rec("Msila")),
        (rec("aynfArs"), "عين فارس", "", rec("Msila")),
        (rec("mhmdbwdyAf"), "محمد بوضياف", "", rec("Msila")),
        (rec("msyf"), "مسيف", "", rec("Msila")),
        (rec("maAryf"), "معاريف", "", rec("Msila")),
        (rec("mqra"), "مقرة", "", rec("Msila")),
        (rec("mnAaa"), "مناعة", "", rec("Msila")),
        (rec("wltAm"), "ولتام", "", rec("Msila")),
        (rec("wnwgha"), "ونوغة", "", rec("Msila")),
        (rec("Albrj"), "البرج", "", rec("Mascara")),
        (rec("Alhshm"), "الحشم", "", rec("Mascara")),
        (rec("AlshAylya"), "السهايلية", "", rec("Mascara")),
        (rec("AlshrfA"), "الشرفاء", "", rec("Mascara")),
        (rec("AlalAymya"), "العلايمية", "", rec("Mascara")),
        (rec("Alghmry"), "الغمري", "", rec("Mascara")),
        (rec("Alqrt"), "القرط", "", rec("Mascara")),
        (rec("Alqtna"), "القطنة", "", rec("Mascara")),
        (rec("Alqada"), "القعدة", "", rec("Mascara")),
        (rec("AlmAmwnya"), "المأمونية", "", rec("Mascara")),
        (rec("Almhmdya2"), "المحمدية", "", rec("Mascara")),
        (rec("Almtmwr"), "المطمور", "", rec("Mascara")),
        (rec("Almnwr"), "المنور", "", rec("Mascara")),
        (rec("bnyAn"), "بنيان", "", rec("Mascara")),
        (rec("bwhnyfya"), "بوحنيفية", "", rec("Mascara")),
        (rec("bwhny"), "بوهني", "", rec("Mascara")),
        (rec("tyzy"), "تيزي", "", rec("Mascara")),
        (rec("tyghnyf"), "تيغنيف", "", rec("Mascara")),
        (rec("hsyn"), "حسين", "", rec("Mascara")),
        (rec("khlwya"), "خلوية", "", rec("Mascara")),
        (rec("rAsaynamyrwsh"), "رأس عين عميروش", "", rec("Mascara")),
        (rec("zlAmta"), "زلامطة", "", rec("Mascara")),
        (rec("zhAna"), "زهانة", "", rec("Mascara")),
        (rec("sjrAra"), "سجرارة", "", rec("Mascara")),
        (rec("sydybwsayd"), "سيدي بوسعيد", "", rec("Mascara")),
        (rec("sydyabdAljbAr"), "سيدي عبد الجبار", "", rec("Mascara")),
        (rec("sydyabdAlmwmn"), "سيدي عبد المومن", "", rec("Mascara")),
        (rec("sydyqAda"), "سيدي قادة", "", rec("Mascara")),
        (rec("syq"), "سيق", "", rec("Mascara")),
        (rec("aqAz"), "عقاز", "", rec("Mascara")),
        (rec("awf"), "عوف", "", rec("Mascara")),
        (rec("aynAfrs"), "عين أفرص", "", rec("Mascara")),
        (rec("aynfArs2"), "عين فارس", "", rec("Mascara")),
        (rec("aynfrAh"), "عين فراح", "", rec("Mascara")),
        (rec("aynfkAn"), "عين فكان", "", rec("Mascara")),
        (rec("ghrws"), "غروس", "", rec("Mascara")),
        (rec("ghrys"), "غريس", "", rec("Mascara")),
        (rec("frAqyq"), "فراقيق", "", rec("Mascara")),
        (rec("frwha"), "فروحة", "", rec("Mascara")),
        (rec("qrjwm"), "قرجوم", "", rec("Mascara")),
        (rec("mAqda"), "ماقضة", "", rec("Mascara")),
        (rec("mAwsa"), "ماوسة", "", rec("Mascara")),
        (rec("maskr"), "معسكر", "", rec("Mascara")),
        (rec("mqtaAldwz"), "مقطع الدوز", "", rec("Mascara")),
        (rec("nsmt"), "نسمط", "", rec("Mascara")),
        (rec("wAdyAlAbtAl"), "وادي الأبطال", "", rec("Mascara")),
        (rec("wAdyAltAghya"), "وادي التاغية", "", rec("Mascara")),
        (rec("Albrma"), "البرمة", "", rec("Ouargla")),
        (rec("AlrwysAt"), "الرويسات", "", rec("Ouargla")),
        (rec("Anqwsa"), "انقوسة", "", rec("Ouargla")),
        (rec("hAsybnabdAllh"), "حاسي بن عبد الله", "", rec("Ouargla")),
        (rec("hAsymsawd"), "حاسي مسعود", "", rec("Ouargla")),
        (rec("sydykhwyld"), "سيدي خويلد", "", rec("Ouargla")),
        (rec("aynAlbydA"), "عين البيضاء", "", rec("Ouargla")),
        (rec("wrqla"), "ورقلة", "", rec("Ouargla")),
        (rec("Arzyw"), "أرزيو", "", rec("Oran")),
        (rec("AlbrAya"), "البراية", "", rec("Oran")),
        (rec("AlsAnya"), "السانية", "", rec("Oran")),
        (rec("Alansr2"), "العنصر", "", rec("Oran")),
        (rec("Alkrma"), "الكرمة", "", rec("Oran")),
        (rec("AlmrsaAlkbyr"), "المرسى الكبير", "", rec("Oran")),
        (rec("byrAljyr"), "بئر الجير", "", rec("Oran")),
        (rec("btywa"), "بطيوة", "", rec("Oran")),
        (rec("bnfryha"), "بن فريحة", "", rec("Oran")),
        (rec("bwtlylys"), "بوتليليس", "", rec("Oran")),
        (rec("bwsfr"), "بوسفر", "", rec("Oran")),
        (rec("bwfAtys"), "بوفاتيس", "", rec("Oran")),
        (rec("hAsybnaqba"), "حاسي بن عقبة", "", rec("Oran")),
        (rec("hAsybwnyf"), "حاسي بونيف", "", rec("Oran")),
        (rec("hAsymfswkh"), "حاسي مفسوخ", "", rec("Oran")),
        (rec("sydyAlshhmy"), "سيدي الشحمي", "", rec("Oran")),
        (rec("sydybnybqa"), "سيدي بن يبقى", "", rec("Oran")),
        (rec("tfrAwy"), "طفراوي", "", rec("Oran")),
        (rec("aynAlbya"), "عين البية", "", rec("Oran")),
        (rec("aynAltrk2"), "عين الترك", "", rec("Oran")),
        (rec("aynAlkrma"), "عين الكرمة", "", rec("Oran")),
        (rec("qdyl"), "قديل", "", rec("Oran")),
        (rec("mrsaAlhjAj"), "مرسى الحجاج", "", rec("Oran")),
        (rec("msrghyn"), "مسرغين", "", rec("Oran")),
        (rec("wAdytlylAt"), "وادي تليلات", "", rec("Oran")),
        (rec("whrAn"), "وهران", "", rec("Oran")),
        (rec("ArbwAt"), "اربوات", "", rec("ElBayadh")),
        (rec("AlAbydsydyAlshykh"), "الأبيض سيدي الشيخ", "", rec("ElBayadh")),
        (rec("Albnwd"), "البنود", "", rec("ElBayadh")),
        (rec("Albyd"), "البيض", "", rec("ElBayadh")),
        (rec("Alkhythr"), "الخيثر", "", rec("ElBayadh")),
        (rec("Alshqyq"), "الشقيق", "", rec("ElBayadh")),
        (rec("AlghAswl"), "الغاسول", "", rec("ElBayadh")),
        (rec("AlkAfAlAhmr"), "الكاف الأحمر", "", rec("ElBayadh")),
        (rec("Almhra"), "المحرة", "", rec("ElBayadh")),
        (rec("bryzyna"), "بريزينة", "", rec("ElBayadh")),
        (rec("bwsmghwn"), "بوسمغون", "", rec("ElBayadh")),
        (rec("bwalAm"), "بوعلام", "", rec("ElBayadh")),
        (rec("bwqtb"), "بوقطب", "", rec("ElBayadh")),
        (rec("twsmwlyn"), "توسمولين", "", rec("ElBayadh")),
        (rec("rqAsa"), "رقاصة", "", rec("ElBayadh")),
        (rec("stytn"), "ستيتن", "", rec("ElBayadh")),
        (rec("sydyslymAn"), "سيدي سليمان", "", rec("ElBayadh")),
        (rec("sydytyfwr"), "سيدي طيفور", "", rec("ElBayadh")),
        (rec("sydyaAmr2"), "سيدي عامر", "", rec("ElBayadh")),
        (rec("shlAla"), "شلالة", "", rec("ElBayadh")),
        (rec("aynAlarAk"), "عين العراك", "", rec("ElBayadh")),
        (rec("krAkda"), "كراكدة", "", rec("ElBayadh")),
        (rec("InAmnAs"), "إن أمناس", "", rec("Illizi")),
        (rec("Iylyzy"), "إيليزي", "", rec("Illizi")),
        (rec("brjamrIdrys"), "برج عمر إدريس", "", rec("Illizi")),
        (rec("dbdAb"), "دبداب", "", rec("Illizi")),
        (rec("AwlAdAbrAhm"), "أولاد أبراهم", "", rec("BordjBouArreridj")),
        (rec("AwlAddhmAn"), "أولاد دحمان", "", rec("BordjBouArreridj")),
        (rec("AwlAdsydyAbrAhym2"), "أولاد سيدي ابراهيم", "", rec("BordjBouArreridj")),
        (rec("AlhmAdya"), "الحمادية", "", rec("BordjBouArreridj")),
        (rec("AlrAbta"), "الرابطة", "", rec("BordjBouArreridj")),
        (rec("Alash"), "العش", "", rec("BordjBouArreridj")),
        (rec("AlanAsr"), "العناصر", "", rec("BordjBouArreridj")),
        (rec("Alqswr"), "القصور", "", rec("BordjBouArreridj")),
        (rec("Alqla"), "القلة", "", rec("BordjBouArreridj")),
        (rec("AlmAyn"), "الماين", "", rec("BordjBouArreridj")),
        (rec("Almhyr"), "المهير", "", rec("BordjBouArreridj")),
        (rec("AlyAshyr"), "الياشير", "", rec("BordjBouArreridj")),
        (rec("byrqAsdaly"), "بئر قاصد علي", "", rec("BordjBouArreridj")),
        (rec("brjAlghdyr"), "برج الغدير", "", rec("BordjBouArreridj")),
        (rec("brjbwaryrj"), "برج بوعريرج", "", rec("BordjBouArreridj")),
        (rec("brjzmwra"), "برج زمورة", "", rec("BordjBouArreridj")),
        (rec("blymwr"), "بليمور", "", rec("BordjBouArreridj")),
        (rec("bndAwd"), "بن داود", "", rec("BordjBouArreridj")),
        (rec("tsAmrt"), "تسامرت", "", rec("BordjBouArreridj")),
        (rec("tfrq"), "تفرق", "", rec("BordjBouArreridj")),
        (rec("tqlayt"), "تقلعيت", "", rec("BordjBouArreridj")),
        (rec("tykstAr"), "تيكستار", "", rec("BordjBouArreridj")),
        (rec("thnyaAlnsr"), "ثنية النصر", "", rec("BordjBouArreridj")),
        (rec("jaAfra"), "جعافرة", "", rec("BordjBouArreridj")),
        (rec("hrAza"), "حرازة", "", rec("BordjBouArreridj")),
        (rec("hsnAwa"), "حسناوة", "", rec("BordjBouArreridj")),
        (rec("khlyl"), "خليل", "", rec("BordjBouArreridj")),
        (rec("rAsAlwAdy"), "رأس الوادي", "", rec("BordjBouArreridj")),
        (rec("sydyAmbArk"), "سيدي أمبارك", "", rec("BordjBouArreridj")),
        (rec("ayntAghrwt"), "عين تاغروت", "", rec("BordjBouArreridj")),
        (rec("ayntsra"), "عين تسرة", "", rec("BordjBouArreridj")),
        (rec("ghylAsa"), "غيلاسة", "", rec("BordjBouArreridj")),
        (rec("Aafyr"), "أعفير", "", rec("Boumerdes")),
        (rec("AwlAdaysa"), "أولاد عيسى", "", rec("Boumerdes")),
        (rec("AwlAdmwsa"), "أولاد موسى", "", rec("Boumerdes")),
        (rec("AwlAdhdAj"), "أولاد هداج", "", rec("Boumerdes")),
        (rec("AlArbatAsh"), "الاربعطاش", "", rec("Boumerdes")),
        (rec("Althnya"), "الثنية", "", rec("Boumerdes")),
        (rec("Alkhrwba"), "الخروبة", "", rec("Boumerdes")),
        (rec("AlnAsrya"), "الناصرية", "", rec("Boumerdes")),
        (rec("brjmnAyl"), "برج منايل", "", rec("Boumerdes")),
        (rec("bghlya"), "بغلية", "", rec("Boumerdes")),
        (rec("bnshwd"), "بن شود", "", rec("Boumerdes")),
        (rec("bnyamrAn"), "بني عمران", "", rec("Boumerdes")),
        (rec("bwdwAw"), "بودواو", "", rec("Boumerdes")),
        (rec("bwdwAwAlbhry"), "بودواو البحري", "", rec("Boumerdes")),
        (rec("bwzqzaqdAra"), "بوزقزة قدارة", "", rec("Boumerdes")),
        (rec("bwmrdAs"), "بومرداس", "", rec("Boumerdes")),
        (rec("tAwrqa"), "تاورقة", "", rec("Boumerdes")),
        (rec("tyjlAbyn"), "تيجلابين", "", rec("Boumerdes")),
        (rec("tymzryt2"), "تيمزريت", "", rec("Boumerdes")),
        (rec("jnAt"), "جنات", "", rec("Boumerdes")),
        (rec("hmAdy"), "حمادي", "", rec("Boumerdes")),
        (rec("khmysAlkhshna"), "خميس الخشنة", "", rec("Boumerdes")),
        (rec("dls"), "دلس", "", rec("Boumerdes")),
        (rec("zmwry"), "زموري", "", rec("Boumerdes")),
        (rec("swqAlhd"), "سوق الحد", "", rec("Boumerdes")),
        (rec("symstfa"), "سي مصطفى", "", rec("Boumerdes")),
        (rec("sydydAwd"), "سيدي داود", "", rec("Boumerdes")),
        (rec("shabaAlaAmr"), "شعبة العامر", "", rec("Boumerdes")),
        (rec("amAl"), "عمال", "", rec("Boumerdes")),
        (rec("qwrsw"), "قورصو", "", rec("Boumerdes")),
        (rec("lqAta"), "لقاطة", "", rec("Boumerdes")),
        (rec("ysr"), "يسر", "", rec("Boumerdes")),
        (rec("AlbsbAs"), "البسباس", "", rec("ElTarf")),
        (rec("AldhraAn"), "الذرعـان", "", rec("ElTarf")),
        (rec("Alzytwna2"), "الزيتونة", "", rec("ElTarf")),
        (rec("AlswArkh"), "السوارخ", "", rec("ElTarf")),
        (rec("AlshAfya"), "الشافية", "", rec("ElTarf")),
        (rec("Alsht"), "الشط", "", rec("ElTarf")),
        (rec("AltArf"), "الطارف", "", rec("ElTarf")),
        (rec("Alaywn"), "العيون", "", rec("ElTarf")),
        (rec("AlqAla"), "القالة", "", rec("ElTarf")),
        (rec("bhyraAltywr"), "بحيرة الطيور", "", rec("ElTarf")),
        (rec("bryhAn"), "بريحان", "", rec("ElTarf")),
        (rec("bnmhydy"), "بن مهيدي", "", rec("ElTarf")),
        (rec("bwthlja"), "بوثلجة", "", rec("ElTarf")),
        (rec("bwhjAr"), "بوحجار", "", rec("ElTarf")),
        (rec("bwqws"), "بوقوس", "", rec("ElTarf")),
        (rec("hmAmbnysAlh"), "حمام بني صالح", "", rec("ElTarf")),
        (rec("rmlAlswq"), "رمل السوق", "", rec("ElTarf")),
        (rec("zryzr"), "زريزر", "", rec("ElTarf")),
        (rec("shbytamkhtAr"), "شبيطة مختار", "", rec("ElTarf")),
        (rec("shhAny"), "شحاني", "", rec("ElTarf")),
        (rec("asfwr"), "عصفور", "", rec("ElTarf")),
        (rec("aynAlasl"), "عين العسل", "", rec("ElTarf")),
        (rec("aynAlkrma2"), "عين الكرمة", "", rec("ElTarf")),
        (rec("wAdyAlzytwn"), "وادي الزيتون", "", rec("ElTarf")),
        (rec("AmAlasl"), "أم العسل", "", rec("Tindouf")),
        (rec("tndwf"), "تندوف", "", rec("Tindouf")),
        (rec("AwlAdbsAm"), "أولاد بسام", "", rec("Tissemsilt")),
        (rec("AlArbaA2"), "الأربعاء", "", rec("Tissemsilt")),
        (rec("AlAzhrya"), "الأزهرية", "", rec("Tissemsilt")),
        (rec("Alaywn2"), "العيون", "", rec("Tissemsilt")),
        (rec("AlmaAsm"), "المعاصم", "", rec("Tissemsilt")),
        (rec("Almlab"), "الملعب", "", rec("Tissemsilt")),
        (rec("Alywsfya"), "اليوسفية", "", rec("Tissemsilt")),
        (rec("brjAlAmyrabdAlqAdr"), "برج الأمير عبد القادر", "", rec("Tissemsilt")),
        (rec("brjbwnaAma"), "برج بونعامة", "", rec("Tissemsilt")),
        (rec("bnyshayb"), "بني شعيب", "", rec("Tissemsilt")),
        (rec("bnylhsn"), "بني لحسن", "", rec("Tissemsilt")),
        (rec("bwqAyd"), "بوقائد", "", rec("Tissemsilt")),
        (rec("tmlAht"), "تملاحت", "", rec("Tissemsilt")),
        (rec("tysmsylt"), "تيسمسيلت", "", rec("Tissemsilt")),
        (rec("thnyaAlAhd"), "ثنية الاحد", "", rec("Tissemsilt")),
        (rec("khmysty"), "خميستي", "", rec("Tissemsilt")),
        (rec("sydyAlantry"), "سيدي العنتري", "", rec("Tissemsilt")),
        (rec("sydybwtwshnt"), "سيدي بوتوشنت", "", rec("Tissemsilt")),
        (rec("sydyslymAn2"), "سيدي سليمان", "", rec("Tissemsilt")),
        (rec("sydyaAbd"), "سيدي عابد", "", rec("Tissemsilt")),
        (rec("amAry"), "عماري", "", rec("Tissemsilt")),
        (rec("lrjAm"), "لرجام", "", rec("Tissemsilt")),
        (rec("AlbyAda"), "البياضة", "", rec("ElOued")),
        (rec("AlhmrAya"), "الحمراية", "", rec("ElOued")),
        (rec("Aldbyla"), "الدبيلة", "", rec("ElOued")),
        (rec("AlrbAh"), "الرباح", "", rec("ElOued")),
        (rec("Alrqyba"), "الرقيبة", "", rec("ElOued")),
        (rec("AltAlbAlarby"), "الطالب العربي", "", rec("ElOued")),
        (rec("AltryfAwy"), "الطريفاوي", "", rec("ElOued")),
        (rec("Alaqla2"), "العقلة", "", rec("ElOued")),
        (rec("Almqrn"), "المقرن", "", rec("ElOued")),
        (rec("Alnkhla"), "النخلة", "", rec("ElOued")),
        (rec("AlwAdy"), "الوادي", "", rec("ElOued")),
        (rec("AmyhwAnsa"), "اميه وانسة", "", rec("ElOued")),
        (rec("bnqsha"), "بن  قشة", "", rec("ElOued")),
        (rec("tghzwt"), "تغزوت", "", rec("ElOued")),
        (rec("hAsykhlyfa"), "حاسي خليفة", "", rec("ElOued")),
        (rec("hsAnyabdAlkrym"), "حساني عبد الكريم", "", rec("ElOued")),
        (rec("dwArAlmA"), "دوار الماء", "", rec("ElOued")),
        (rec("sydyawn"), "سيدي عون", "", rec("ElOued")),
        (rec("qmAr"), "قمار", "", rec("ElOued")),
        (rec("kwynyn"), "كوينين", "", rec("ElOued")),
        (rec("wAdyAlalnda"), "وادي العلندة", "", rec("ElOued")),
        (rec("wrmAs"), "ورماس", "", rec("ElOued")),
        (rec("AwlAdrshAsh"), "أولاد رشاش", "", rec("Khenchela")),
        (rec("AlhAma2"), "الحامة", "", rec("Khenchela")),
        (rec("Alrmyla"), "الرميلة", "", rec("Khenchela")),
        (rec("Almhml"), "المحمل", "", rec("Khenchela")),
        (rec("Alwlja2"), "الولجة", "", rec("Khenchela")),
        (rec("Ansygha"), "انسيغة", "", rec("Khenchela")),
        (rec("bAbAr"), "بابار", "", rec("Khenchela")),
        (rec("bghAy"), "بغاي", "", rec("Khenchela")),
        (rec("bwhmAma"), "بوحمامة", "", rec("Khenchela")),
        (rec("tAwzyAnt"), "تاوزيانت", "", rec("Khenchela")),
        (rec("jlAl"), "جلال", "", rec("Khenchela")),
        (rec("khnshla"), "خنشلة", "", rec("Khenchela")),
        (rec("khyrAn"), "خيران", "", rec("Khenchela")),
        (rec("shlya"), "شلية", "", rec("Khenchela")),
        (rec("tAmza"), "طامزة", "", rec("Khenchela")),
        (rec("aynAltwyla"), "عين الطويلة", "", rec("Khenchela")),
        (rec("mtwsa"), "متوسة", "", rec("Khenchela")),
        (rec("msAra"), "مصارة", "", rec("Khenchela")),
        (rec("yAbws"), "يابوس", "", rec("Khenchela")),
        (rec("AmAlazAym"), "أم العظايم", "", rec("SoukAhras")),
        (rec("AwlAdIdrys"), "أولاد إدريس", "", rec("SoukAhras")),
        (rec("AwlAdmwmn"), "أولاد مومن", "", rec("SoukAhras")),
        (rec("AlhdAda"), "الحدادة", "", rec("SoukAhras")),
        (rec("AlhnAnsha"), "الحنانشة", "", rec("SoukAhras")),
        (rec("AlkhdAra"), "الخضارة", "", rec("SoukAhras")),
        (rec("Aldryaa"), "الدريعة", "", rec("SoukAhras")),
        (rec("AlrAqwba"), "الراقوبة", "", rec("SoukAhras")),
        (rec("Alzarwrya"), "الزعرورية", "", rec("SoukAhras")),
        (rec("AlzwAby"), "الزوابي", "", rec("SoukAhras")),
        (rec("AlmrAhna"), "المراهنة", "", rec("SoukAhras")),
        (rec("Almshrwha"), "المشروحة", "", rec("SoukAhras")),
        (rec("byrbwhwsh"), "بئر بوحوش", "", rec("SoukAhras")),
        (rec("tAwra"), "تاورة", "", rec("SoukAhras")),
        (rec("trqAlt"), "ترقالت", "", rec("SoukAhras")),
        (rec("tyfAsh"), "تيفاش", "", rec("SoukAhras")),
        (rec("khmysa"), "خميسة", "", rec("SoukAhras")),
        (rec("sAflAlwydAn"), "سافل الويدان", "", rec("SoukAhras")),
        (rec("swqAhrAs"), "سوق أهراس", "", rec("SoukAhras")),
        (rec("sydyfrj"), "سيدي فرج", "", rec("SoukAhras")),
        (rec("aynAlzAna"), "عين الزانة", "", rec("SoukAhras")),
        (rec("aynsltAn"), "عين سلطان", "", rec("SoukAhras")),
        (rec("wAdyAlkbryt"), "وادي الكبريت", "", rec("SoukAhras")),
        (rec("wylAn"), "ويلان", "", rec("SoukAhras")),
        (rec("AhmrAlayn"), "أحمر العين", "", rec("Tipaza")),
        (rec("AghbAl"), "أغبال", "", rec("Tipaza")),
        (rec("AlArhAt"), "الأرهاط", "", rec("Tipaza")),
        (rec("AlhtAtba"), "الحطاطبة", "", rec("Tipaza")),
        (rec("AldAmws"), "الداموس", "", rec("Tipaza")),
        (rec("Alshayba"), "الشعيبة", "", rec("Tipaza")),
        (rec("Alqlyaa"), "القليعة", "", rec("Tipaza")),
        (rec("AlnAzwr"), "الناظور", "", rec("Tipaza")),
        (rec("bnymylk"), "بني ميلك", "", rec("Tipaza")),
        (rec("bwAsmAayl"), "بواسماعيل", "", rec("Tipaza")),
        (rec("bwrqyqa"), "بورقيقة", "", rec("Tipaza")),
        (rec("bwhArwn"), "بوهارون", "", rec("Tipaza")),
        (rec("tybAza"), "تيبازة", "", rec("Tipaza")),
        (rec("hjraAlns"), "حجرة النص", "", rec("Tipaza")),
        (rec("hjwt"), "حجوط", "", rec("Tipaza")),
        (rec("khmysty2"), "خميستي", "", rec("Tipaza")),
        (rec("dwAwda"), "دواودة", "", rec("Tipaza")),
        (rec("sydyrAshd"), "سيدي راشد", "", rec("Tipaza")),
        (rec("sydysmyAn"), "سيدي سميان", "", rec("Tipaza")),
        (rec("sydyaAmr3"), "سيدي عامر", "", rec("Tipaza")),
        (rec("sydyghylAs"), "سيدي غيلاس", "", rec("Tipaza")),
        (rec("shrshAl"), "شرشال", "", rec("Tipaza")),
        (rec("ayntAqwrAyt"), "عين تاقورايت", "", rec("Tipaza")),
        (rec("fwka"), "فوكة", "", rec("Tipaza")),
        (rec("qwrAya"), "قوراية", "", rec("Tipaza")),
        (rec("mrAd"), "مراد", "", rec("Tipaza")),
        (rec("mslmwn"), "مسلمون", "", rec("Tipaza")),
        (rec("mnAsr"), "مناصر", "", rec("Tipaza")),
        (rec("aynAlbydAAhrysh"), "عين البيضاء أحريش", "", rec("Mila")),
        (rec("AhmdrAshdy"), "أحمد راشدي", "", rec("Mila")),
        (rec("AwlAdAkhlwf"), "أولاد اخلوف", "", rec("Mila")),
        (rec("AamyraArAs"), "اعميرة اراس", "", rec("Mila")),
        (rec("AltlAghma"), "التلاغمة", "", rec("Mila")),
        (rec("AlrwAshd"), "الرواشد", "", rec("Mila")),
        (rec("AlshyqAra"), "الشيقارة", "", rec("Mila")),
        (rec("AlayAdybrbAs"), "العياضي برباس", "", rec("Mila")),
        (rec("bnyhyabdAlrhmn"), "بن يحي عبد الرحمن", "", rec("Mila")),
        (rec("bwhAtm"), "بوحاتم", "", rec("Mila")),
        (rec("tAjnAnt"), "تاجنانت", "", rec("Mila")),
        (rec("traybAynAn"), "ترعي باينان", "", rec("Mila")),
        (rec("tsAlalmtAay"), "تسالة لمطاعي", "", rec("Mila")),
        (rec("tsdAnhdAda"), "تسدان حدادة", "", rec("Mila")),
        (rec("tybrqnt"), "تيبرقنت", "", rec("Mila")),
        (rec("hmAla"), "حمالة", "", rec("Mila")),
        (rec("drAhybwslAh"), "دراحي بوصلاح", "", rec("Mila")),
        (rec("zghAya"), "زغاية", "", rec("Mila")),
        (rec("sydykhlyfa"), "سيدي خليفة", "", rec("Mila")),
        (rec("sydymrwAn"), "سيدي مروان", "", rec("Mila")),
        (rec("shlghwmAlayd"), "شلغوم العيد", "", rec("Mila")),
        (rec("aynAltyn"), "عين التين", "", rec("Mila")),
        (rec("aynAlmlwk"), "عين الملوك", "", rec("Mila")),
        (rec("mshyra"), "مشيرة", "", rec("Mila")),
        (rec("myla"), "ميلة", "", rec("Mila")),
        (rec("mynArzArza"), "مينار زارزة", "", rec("Mila")),
        (rec("wAdyAlathmAnya"), "وادي العثمانية", "", rec("Mila")),
        (rec("wAdyAlnjA"), "وادي النجاء", "", rec("Mila")),
        (rec("wAdysqAn"), "وادي سقان", "", rec("Mila")),
        (rec("yhybnyqsha"), "يحي بني قشة", "", rec("Mila")),
        (rec("AlhsAnya"), "الحسانية", "", rec("AinDefla")),
        (rec("Alhsynya"), "الحسينية", "", rec("AinDefla")),
        (rec("Alrwyna"), "الروينة", "", rec("AinDefla")),
        (rec("AlaAmra"), "العامرة", "", rec("AinDefla")),
        (rec("AlabAdya"), "العبادية", "", rec("AinDefla")),
        (rec("AlatAf"), "العطاف", "", rec("AinDefla")),
        (rec("AlmAyn2"), "الماين", "", rec("AinDefla")),
        (rec("AlmkhAtrya"), "المخاطرية", "", rec("AinDefla")),
        (rec("byrwldkhlyfa"), "بئر ولد خليفة", "", rec("AinDefla")),
        (rec("brbwsh"), "بربوش", "", rec("AinDefla")),
        (rec("brjAlAmyrkhAld"), "برج الأمير خالد", "", rec("AinDefla")),
        (rec("bthya"), "بطحية", "", rec("AinDefla")),
        (rec("blaAs"), "بلعاص", "", rec("AinDefla")),
        (rec("bnalAl"), "بن علال", "", rec("AinDefla")),
        (rec("bwrAshd"), "بوراشد", "", rec("AinDefla")),
        (rec("bwmdfa"), "بومدفع", "", rec("AinDefla")),
        (rec("tAshtazqAgha"), "تاشتة زقاغة", "", rec("AinDefla")),
        (rec("tbrkAnyn"), "تبركانين", "", rec("AinDefla")),
        (rec("jlyda"), "جليدة", "", rec("AinDefla")),
        (rec("jmaaAwlAdAlshykh"), "جمعة أولاد الشيخ", "", rec("AinDefla")),
        (rec("jndl"), "جندل", "", rec("AinDefla")),
        (rec("hmAmrygha"), "حمام ريغة", "", rec("AinDefla")),
        (rec("khmysmlyAna"), "خميس مليانة", "", rec("AinDefla")),
        (rec("zdyn"), "زدين", "", rec("AinDefla")),
        (rec("sydyAlAkhdr"), "سيدي الأخضر", "", rec("AinDefla")),
        (rec("tArqbnzyAd"), "طارق بن زياد", "", rec("AinDefla")),
        (rec("aryb"), "عريب", "", rec("AinDefla")),
        (rec("aynAlAshyAkh"), "عين الاشياخ", "", rec("AinDefla")),
        (rec("aynAlbnyAn"), "عين البنيان", "", rec("AinDefla")),
        (rec("aynAltrky"), "عين التركي", "", rec("AinDefla")),
        (rec("aynAldfla"), "عين الدفلى", "", rec("AinDefla")),
        (rec("aynAlsltAn2"), "عين السلطان", "", rec("AinDefla")),
        (rec("aynbwyhya"), "عين بويحيى", "", rec("AinDefla")),
        (rec("mlyAna"), "مليانة", "", rec("AinDefla")),
        (rec("wAdAljmaa"), "واد الجمعة", "", rec("AinDefla")),
        (rec("wAdyAlshrfA"), "وادي الشرفاء", "", rec("AinDefla")),
        (rec("Albywd"), "البيوض", "", rec("Naama")),
        (rec("Alqsdyr"), "القصدير", "", rec("Naama")),
        (rec("Almshrya"), "المشرية", "", rec("Naama")),
        (rec("AlnaAma"), "النعامة", "", rec("Naama")),
        (rec("tywt"), "تيوت", "", rec("Naama")),
        (rec("jnynbwrzq"), "جنين بورزق", "", rec("Naama")),
        (rec("sfysyfa"), "سفيسيفة", "", rec("Naama")),
        (rec("asla"), "عسلة", "", rec("Naama")),
        (rec("aynAlsfrA"), "عين الصفراء", "", rec("Naama")),
        (rec("aynbnkhlyl"), "عين بن خليل", "", rec("Naama")),
        (rec("mghrAr"), "مغرار", "", rec("Naama")),
        (rec("mkmnbnamAr"), "مكمن بن عمار", "", rec("Naama")),
        (rec("AghlAl"), "أغلال", "", rec("AinTemouchent")),
        (rec("AwlAdAlkyhl"), "أولاد الكيحل", "", rec("AinTemouchent")),
        (rec("AwlAdbwjmaa"), "أولاد بوجمعة", "", rec("AinTemouchent")),
        (rec("AlAmyrabdAlqAdr2"), "الأمير عبد القادر", "", rec("AinTemouchent")),
        (rec("AlhsAsna2"), "الحساسنة", "", rec("AinTemouchent")),
        (rec("AlaAmrya2"), "العامرية", "", rec("AinTemouchent")),
        (rec("AlmAlh"), "المالح", "", rec("AinTemouchent")),
        (rec("AlmsAayd"), "المساعيد", "", rec("AinTemouchent")),
        (rec("bnysAf"), "بني صاف", "", rec("AinTemouchent")),
        (rec("bwzjAr"), "بوزجار", "", rec("AinTemouchent")),
        (rec("tArqa"), "تارقة", "", rec("AinTemouchent")),
        (rec("tAmzwra"), "تامزورة", "", rec("AinTemouchent")),
        (rec("hAsyAlghla"), "حاسي الغلة", "", rec("AinTemouchent")),
        (rec("hmAmbwhjr"), "حمام بوحجر", "", rec("AinTemouchent")),
        (rec("sydybnada"), "سيدي بن عدة", "", rec("AinTemouchent")),
        (rec("sydybwmdyn"), "سيدي بومدين", "", rec("AinTemouchent")),
        (rec("sydysAfy"), "سيدي صافي", "", rec("AinTemouchent")),
        (rec("sydywryAsh"), "سيدي ورياش", "", rec("AinTemouchent")),
        (rec("shabaAllhm"), "شعبة اللحم", "", rec("AinTemouchent")),
        (rec("shntwf"), "شنتوف", "", rec("AinTemouchent")),
        (rec("aqbAllyl"), "عقب الليل", "", rec("AinTemouchent")),
        (rec("aynAlArbaA"), "عين الأربعاء", "", rec("AinTemouchent")),
        (rec("aynAltlba"), "عين الطلبة", "", rec("AinTemouchent")),
        (rec("aynAlkyhl"), "عين الكيحل", "", rec("AinTemouchent")),
        (rec("ayntmwshnt"), "عين تموشنت", "", rec("AinTemouchent")),
        (rec("wAdyAlsbAh"), "وادي الصباح", "", rec("AinTemouchent")),
        (rec("wAdybrqsh"), "وادي برقش", "", rec("AinTemouchent")),
        (rec("wlhAsaAlghrAba"), "ولهاصة الغرابة", "", rec("AinTemouchent")),
        (rec("Alatf"), "العطف", "", rec("Ghardaia")),
        (rec("AlqrAra"), "القرارة", "", rec("Ghardaia")),
        (rec("Almnswra"), "المنصورة", "", rec("Ghardaia")),
        (rec("bryAn"), "بريان", "", rec("Ghardaia")),
        (rec("bwnwra"), "بونورة", "", rec("Ghardaia")),
        (rec("zlfAna"), "زلفانة", "", rec("Ghardaia")),
        (rec("sbsb"), "سبسب", "", rec("Ghardaia")),
        (rec("dAyabndhwa"), "ضاية بن ضحوة", "", rec("Ghardaia")),
        (rec("ghrdAya"), "غرداية", "", rec("Ghardaia")),
        (rec("mtlyly"), "متليلي", "", rec("Ghardaia")),
        (rec("AwlAdsydyAlmyhwb"), "أولاد سيدي الميهوب", "", rec("Relizane")),
        (rec("AwlAdyaysh2"), "أولاد يعيش", "", rec("Relizane")),
        (rec("AlhAsy2"), "الحاسي", "", rec("Relizane")),
        (rec("AlhmAdna"), "الحمادنة", "", rec("Relizane")),
        (rec("Alrmka"), "الرمكة", "", rec("Relizane")),
        (rec("AlqtAr"), "القطار", "", rec("Relizane")),
        (rec("Alqlaa"), "القلعة", "", rec("Relizane")),
        (rec("Almtmr"), "المطمر", "", rec("Relizane")),
        (rec("Alwlja3"), "الولجة", "", rec("Relizane")),
        (rec("blaslbwzqza"), "بلعسل بوزقزة", "", rec("Relizane")),
        (rec("bndAwd2"), "بن داود", "", rec("Relizane")),
        (rec("bnydrqn"), "بني درقن", "", rec("Relizane")),
        (rec("bnyzntys"), "بني زنطيس", "", rec("Relizane")),
        (rec("jdywya"), "جديوية", "", rec("Relizane")),
        (rec("hdAlshkAla"), "حد الشكالة", "", rec("Relizane")),
        (rec("hmry"), "حمري", "", rec("Relizane")),
        (rec("dArbnabdAllh"), "دار بن عبد الله", "", rec("Relizane")),
        (rec("zmwra"), "زمورة", "", rec("Relizane")),
        (rec("swqAlhd2"), "سوق الحد", "", rec("Relizane")),
        (rec("sydykhtAb"), "سيدي  خطاب", "", rec("Relizane")),
        (rec("sydyAmhmdbnaly"), "سيدي أمحمد بن علي", "", rec("Relizane")),
        (rec("sydyAmhmdbnawda"), "سيدي امحمد بن عودة", "", rec("Relizane")),
        (rec("sydysaAda"), "سيدي سعادة", "", rec("Relizane")),
        (rec("sydylzrq"), "سيدي لزرق", "", rec("Relizane")),
        (rec("amymwsa"), "عمي موسى", "", rec("Relizane")),
        (rec("aynAlrhma"), "عين الرحمة", "", rec("Relizane")),
        (rec("ayntArq"), "عين طارق", "", rec("Relizane")),
        (rec("ghlyzAn"), "غليزان", "", rec("Relizane")),
        (rec("lhlAf"), "لحلاف", "", rec("Relizane")),
        (rec("mAzwna"), "مازونة", "", rec("Relizane")),
        (rec("mdywna"), "مديونة", "", rec("Relizane")),
        (rec("mrjasydyaAbd"), "مرجة سيدي عابد", "", rec("Relizane")),
        (rec("mndAs"), "منداس", "", rec("Relizane")),
        (rec("wAdyAljmaa"), "وادي الجمعة", "", rec("Relizane")),
        (rec("wAdyAlslAm"), "وادي السلام", "", rec("Relizane")),
        (rec("wAdyrhyw"), "وادي رهيو", "", rec("Relizane")),
        (rec("wAryzAn"), "واريزان", "", rec("Relizane")),
        (rec("yll"), "يلل", "", rec("Relizane")),
        (rec("Awqrwt"), "أوقروت", "", rec("Timimoun")),
        (rec("AwlAdAlsayd"), "أولاد السعيد", "", rec("Timimoun")),
        (rec("AwlAdaysa2"), "أولاد عيسى", "", rec("Timimoun")),
        (rec("AlmtArfa2"), "المطارفة", "", rec("Timimoun")),
        (rec("tnrkwk"), "تنركوك", "", rec("Timimoun")),
        (rec("tymymwn"), "تيميمون", "", rec("Timimoun")),
        (rec("dldwl2"), "دلدول", "", rec("Timimoun")),
        (rec("shrwyn"), "شروين", "", rec("Timimoun")),
        (rec("tAlmyn"), "طالمين", "", rec("Timimoun")),
        (rec("qsrqdwr"), "قصر قدور", "", rec("Timimoun")),
        (rec("brjbAjymkhtAr"), "برج باجي مختار", "", rec("BordjBadjiMokhtar")),
        (rec("tymyAwyn"), "تيمياوين", "", rec("BordjBadjiMokhtar")),
        (rec("AwlAdjlAl"), "أولاد جلال", "", rec("OuledDjellal")),
        (rec("Aldwsn"), "الدوسن", "", rec("OuledDjellal")),
        (rec("Alshayba2"), "الشعيبة", "", rec("OuledDjellal")),
        (rec("bsbAs"), "بسباس", "", rec("OuledDjellal")),
        (rec("rAsAlmyaAd"), "رأس الميعاد", "", rec("OuledDjellal")),
        (rec("sydykhAld2"), "سيدي  خالد", "", rec("OuledDjellal")),
        (rec("AwlAdkhdyr"), "أولاد خضير", "", rec("BeniAbbes")),
        (rec("Iqly"), "إقلي", "", rec("BeniAbbes")),
        (rec("AlqsAby"), "القصابي", "", rec("BeniAbbes")),
        (rec("AlwAta"), "الواتة", "", rec("BeniAbbes")),
        (rec("bnykhlf"), "بن يخلف", "", rec("BeniAbbes")),
        (rec("bnyabAs"), "بني عباس", "", rec("BeniAbbes")),
        (rec("tAmtrt"), "تامترت", "", rec("BeniAbbes")),
        (rec("tymwdy"), "تيمودي", "", rec("BeniAbbes")),
        (rec("krzAz"), "كرزاز", "", rec("BeniAbbes")),
        (rec("Iynghr"), "إينغر", "", rec("InSalah")),
        (rec("aynsAlh"), "عين صالح", "", rec("InSalah")),
        (rec("fqAraAlzwa"), "فقارة الزوى", "", rec("InSalah")),
        (rec("tynzwAtyn"), "تين زواتين", "", rec("InGuezzam")),
        (rec("aynqzAm"), "عين قزام", "", rec("InGuezzam")),
        (rec("Alhjyra"), "الحجيرة", "", rec("Touggourt")),
        (rec("AlzAwyaAlaAbdya"), "الزاوية العابدية", "", rec("Touggourt")),
        (rec("AltybAt"), "الطيبات", "", rec("Touggourt")),
        (rec("AlaAlya"), "العالية", "", rec("Touggourt")),
        (rec("AlmqAryn"), "المقارين", "", rec("Touggourt")),
        (rec("Almnqr"), "المنقر", "", rec("Touggourt")),
        (rec("Alnzla"), "النزلة", "", rec("Touggourt")),
        (rec("bldaAamr"), "بلدة اعمر", "", rec("Touggourt")),
        (rec("bnnAsr"), "بن ناصر", "", rec("Touggourt")),
        (rec("tbsbst"), "تبسبست", "", rec("Touggourt")),
        (rec("tqrt"), "تقرت", "", rec("Touggourt")),
        (rec("tmAsyn"), "تماسين", "", rec("Touggourt")),
        (rec("sydyslymAn3"), "سيدي سليمان", "", rec("Touggourt")),
        (rec("brjAlhwAs"), "برج الحواس", "", rec("Djanet")),
        (rec("jAnt"), "جانت", "", rec("Djanet")),
        (rec("AmAltywr"), "أم الطيور", "", rec("ElMeghair")),
        (rec("AlmrAra"), "المرارة", "", rec("ElMeghair")),
        (rec("Almghyr"), "المغير", "", rec("ElMeghair")),
        (rec("tndla"), "تندلة", "", rec("ElMeghair")),
        (rec("jAmaa"), "جامعة", "", rec("ElMeghair")),
        (rec("styl"), "سطيل", "", rec("ElMeghair")),
        (rec("sydykhlyl"), "سيدي خليل", "", rec("ElMeghair")),
        (rec("sydyamrAn"), "سيدي عمران", "", rec("ElMeghair")),
        (rec("Almnyaa"), "المنيعة", "", rec("ElMeniaa")),
        (rec("hAsyAlfhl"), "حاسي الفحل", "", rec("ElMeniaa")),
        (rec("hAsyAlqAra"), "حاسي القارة", "", rec("ElMeniaa")),
    ]
    for c_uri, c_nom, c_nom_ar, c_wilaya in communes:
        # label bilingue « latin (arabe) » pour les 25 communes de l'Est ;
        # les 1516 autres gardent leur nom arabe officiel seul (c'est déjà
        # le nom hassad.dz). nomZone garde le nom seul (clé fonctionnelle).
        if c_nom_ar:
            indiv(c_uri, [Commune], f"{c_nom} ({c_nom_ar})")
        else:
            indiv(c_uri, [Commune], c_nom)
        g.add((c_uri, rec("nomZone"), Literal(c_nom)))
        g.add((c_uri, rec("dansWilaya"), c_wilaya))
    BirElAter, ElHammamet, Cheria = rec("BirElAter"), rec("ElHammamet"), rec("Cheria")
    Morsott, Ouenza = rec("Morsott"), rec("Ouenza")
    AinArnat, AinOulmene, Guidjel = rec("AinArnat"), rec("AinOulmene"), rec("Guidjel")
    Mansoura, ElKhroub, Medjana = rec("Mansoura"), rec("ElKhroub"), rec("Medjana")
    HammaBouziane, Barika = rec("HammaBouziane"), rec("Barika")
    Arris, Ngaous = rec("Arris"), rec("Ngaous")
    Kais, Chechar = rec("Kais"), rec("Chechar")
    AinMlila, AinBeida = rec("AinMlila"), rec("AinBeida")
    GuelmaVille, Heliopolis = rec("GuelmaVille"), rec("Heliopolis")
    Sedrata, Mdaourouch = rec("Sedrata"), rec("Mdaourouch")
    Ferdjioua, Grarem = rec("Ferdjioua"), rec("Grarem")

    # 30 agriculteurs (16 avec la carte fellah, 14 sans) — dont les 2 acteurs
    # des scénarios du diagramme : karim (carte) et yamina (sans carte).
    agriculteurs = [
        (rec("karim"), "Karim Hamdi", "Hamdi", "Karim", "0663000001", True),
        (rec("yamina"), "Yamina Boudiaf", "Boudiaf", "Yamina", "0664000002", False),
        (rec("agri_Yacine"), "Yacine Mansouri", "Mansouri", "Yacine", "0555123456", True),
        (rec("agri_Hocine"), "Hocine Bouzid", "Bouzid", "Hocine", "0661223344", True),
        (rec("agri_Sofiane"), "Sofiane Belkacem", "Belkacem", "Sofiane", "0770234567", True),
        (rec("agri_Fatiha"), "Fatiha Zerrouki", "Zerrouki", "Fatiha", "0550345678", True),
        (rec("agri_Lamia"), "Lamia Boudjema", "Boudjema", "Lamia", "0555456789", True),
        (rec("agri_Brahim"), "Brahim Cherif", "Cherif", "Brahim", "0666789012", False),
        (rec("agri_Meriem"), "Meriem Haddad", "Haddad", "Meriem", "0661456789", False),
        (rec("agri_Amine"), "Amine Benali", "Benali", "Amine", "0772567890", False),
        (rec("agri_Nabil"), "Nabil Mecheri", "Mecheri", "Nabil", "0661110001", True),
        (rec("agri_Samir"), "Samir Guenoun", "Guenoun", "Samir", "0661110002", True),
        (rec("agri_Nadia"), "Nadia Kessai", "Kessai", "Nadia", "0661110003", True),
        (rec("agri_Rachid"), "Rachid Bounab", "Bounab", "Rachid", "0661110004", True),
        (rec("agri_Houria"), "Houria Sadaoui", "Sadaoui", "Houria", "0661110005", True),
        (rec("agri_Kamel"), "Kamel Rezgui", "Rezgui", "Kamel", "0661110006", True),
        (rec("agri_Farida"), "Farida Bouhali", "Bouhali", "Farida", "0661110007", True),
        (rec("agri_Tarek"), "Tarek Zitouni", "Zitouni", "Tarek", "0661110008", True),
        (rec("agri_Souad"), "Souad Amrani", "Amrani", "Souad", "0661110009", True),
        (rec("agri_Mourad"), "Mourad Khelifi", "Khelifi", "Mourad", "0661110010", True),
        (rec("agri_Leila"), "Leila Brahimi", "Brahimi", "Leila", "0771110011", False),
        (rec("agri_Adel"), "Adel Terchi", "Terchi", "Adel", "0771110012", False),
        (rec("agri_Sabrina"), "Sabrina Ferhat", "Ferhat", "Sabrina", "0771110013", False),
        (rec("agri_Youcef"), "Youcef Gharbi", "Gharbi", "Youcef", "0771110014", False),
        (rec("agri_Hanane"), "Hanane Belkhir", "Belkhir", "Hanane", "0771110015", False),
        (rec("agri_Djamel"), "Djamel Ould Ali", "Ould Ali", "Djamel", "0771110016", False),
        (rec("agri_Nawel"), "Nawel Chibane", "Chibane", "Nawel", "0771110017", False),
        (rec("agri_Rachida"), "Rachida Bensalem", "Bensalem", "Rachida", "0771110018", False),
        (rec("agri_Abdelkrim"), "Abdelkrim Metiri", "Metiri", "Abdelkrim", "0771110019", False),
        (rec("agri_Wassila"), "Wassila Bouziane", "Bouziane", "Wassila", "0771110020", False),
    ]
    for a_uri, lbl, nom, pre, tel, carte in agriculteurs:
        indiv(a_uri, [Agriculteur], lbl)
        g.add((a_uri, rec("nom"), Literal(nom)))
        g.add((a_uri, rec("prenom"), Literal(pre)))
        g.add((a_uri, rec("telephone"), Literal(tel)))
        g.add((a_uri, rec("aCarteFellah"), Literal(carte, datatype=XSD.boolean)))

    # Cartes fellah RECENSÉES dans l'ABox : une instance de Carte par
    # TITULAIRE (aCarteFellah = vrai), liée par possedeCarte. Le numeroCarte
    # suit le format réel des cartes du ministère (CF + code wilaya + série) ;
    # karim porte la carte du scénario 1 (numeroCarte "CF-12-2024-0157",
    # délivrée à Tébessa). Les 14 non-titulaires n'ont PAS de carte.
    for a_uri, lbl, nom, pre, tel, carte in agriculteurs:
        if not carte:
            continue
        a_id = str(a_uri).split("#")[-1]
        w_code = "12" if a_id == "karim" else "19"
        c_uri = indiv(rec("carte_" + a_id), [Carte],
                      "Carte fellah de " + lbl)
        g.add((a_uri, rec("possedeCarte"), c_uri))
        g.add((c_uri, rec("numeroCarte"), Literal("CF-" + w_code + "-2024-" + a_id)))
        g.add((c_uri, rec("dateDelivrance"), Literal("2024-03-15", datatype=XSD.date)))

    # 40 parcelles (40 cultures individuelles) — les 2 du diagramme d'abord
    # (parcelle1 blé dur / Bir El Ater, parcelle2 orge / El Hammamet), puis les
    # 8 agriculteurs d'abord, puis 30 au total. Chaque tuple porte l'ESPÈCE : elle
    # type la culture individuelle et pilote compatibleAvec (cf. plus bas).
    # TOUTES les parcelles portent latitude/longitude [1..1] : le GPS est
    # OBLIGATOIRE (révision demandée) — une parcelle sans localisation n'est
    # plus soumissible (axiome minCardinality + SHACL).
    parcelles = [
        (rec("parcelle1"), "Parcelle 1 (scénario 1)", "culture_BleDur_P1", BleDur,
         BirElAter, "35.166", "8.034"),
        (rec("parcelle2"), "Parcelle 2 (scénario 2)", "culture_Orge_P2", Orge,
         ElHammamet, "35.424", "7.881"),
        (rec("parcelle_A12"), "Parcelle A12", "culture_BleDur_A12", BleDur,
         AinArnat, "36.19", "5.32"),
        (rec("parcelle_C07"), "Parcelle C07", "culture_BleTendre_C07", BleTendre,
         AinOulmene, "36.14", "5.44"),
        (rec("parcelle_G01"), "Parcelle G01", "culture_Triticale_G01", Triticale,
         Medjana, "36.07", "4.65"),
        (rec("parcelle_F01"), "Parcelle F01", "culture_Avoine_F01", Avoine,
         Guidjel, "36.10", "5.47"),
        (rec("parcelle_H03"), "Parcelle H03", "culture_BleDur_H03", BleDur,
         HammaBouziane, "36.46", "6.60"),
        (rec("parcelle_J02"), "Parcelle J02", "culture_Avoine_J02", Avoine,
         Mansoura, "36.06", "4.77"),
        (rec("parcelle_B03"), "Parcelle B03", "culture_Orge_B03", Orge,
         AinArnat, "36.18", "5.30"),
        (rec("parcelle_P15"), "Parcelle P15", "culture_Orge_P15", Orge,
         Cheria, "35.28", "8.14"),
        (rec("parcelle_N01"), "Parcelle N01", "culture_BleTendre_N01", BleTendre,
         Morsott, "35.90", "8.10"),
        (rec("parcelle_N02"), "Parcelle N02", "culture_Orge_N02", Orge,
         Ouenza, "34.35", "8.03"),
        (rec("parcelle_N03"), "Parcelle N03", "culture_BleDur_N03", BleDur,
         Cheria, "35.27", "8.15"),
        (rec("parcelle_N04"), "Parcelle N04", "culture_Avoine_N04", Avoine,
         AinArnat, "36.21", "5.31"),
        (rec("parcelle_N05"), "Parcelle N05", "culture_Triticale_N05", Triticale,
         Guidjel, "36.08", "5.49"),
        (rec("parcelle_N06"), "Parcelle N06", "culture_BleDur_N06", BleDur,
         ElKhroub, "36.28", "6.62"),
        (rec("parcelle_N07"), "Parcelle N07", "culture_BleTendre_N07", BleTendre,
         HammaBouziane, "36.47", "6.61"),
        (rec("parcelle_N08"), "Parcelle N08", "culture_Orge_N08", Orge,
         Barika, "35.55", "5.02"),
        (rec("parcelle_N09"), "Parcelle N09", "culture_BleDur_N09", BleDur,
         Arris, "35.26", "6.34"),
        (rec("parcelle_N10"), "Parcelle N10", "culture_Avoine_N10", Avoine,
         Ngaous, "35.72", "5.51"),
        (rec("parcelle_N11"), "Parcelle N11", "culture_Triticale_N11", Triticale,
         Kais, "35.71", "7.06"),
        (rec("parcelle_N12"), "Parcelle N12", "culture_BleDur_N12", BleDur,
         Chechar, "34.45", "7.05"),
        (rec("parcelle_N13"), "Parcelle N13", "culture_BleTendre_N13", BleTendre,
         AinMlila, "36.04", "6.33"),
        (rec("parcelle_N14"), "Parcelle N14", "culture_Orge_N14", Orge,
         AinBeida, "34.42", "7.42"),
        (rec("parcelle_N15"), "Parcelle N15", "culture_BleDur_N15", BleDur,
         GuelmaVille, "36.45", "7.42"),
        (rec("parcelle_N16"), "Parcelle N16", "culture_Avoine_N16", Avoine,
         Heliopolis, "36.52", "7.44"),
        (rec("parcelle_N17"), "Parcelle N17", "culture_Triticale_N17", Triticale,
         Sedrata, "35.71", "7.96"),
        (rec("parcelle_N18"), "Parcelle N18", "culture_BleTendre_N18", BleTendre,
         Mdaourouch, "34.90", "7.85"),
        (rec("parcelle_N19"), "Parcelle N19", "culture_Orge_N19", Orge,
         Ferdjioua, "36.37", "6.07"),
        (rec("parcelle_N20"), "Parcelle N20", "culture_BleDur_N20", BleDur,
         Grarem, "36.15", "5.90"),
        (rec("parcelle_N21"), "Parcelle N21", "culture_BleTendre_N21", BleTendre,
         AinMlila, "36.05", "6.35"),
        (rec("parcelle_N22"), "Parcelle N22", "culture_Orge_N22", Orge,
         Kais, "35.70", "7.07"),
        (rec("parcelle_N23"), "Parcelle N23", "culture_BleDur_N23", BleDur,
         Sedrata, "35.70", "7.95"),
        (rec("parcelle_N24"), "Parcelle N24", "culture_Avoine_N24", Avoine,
         Ferdjioua, "36.36", "6.08"),
        (rec("parcelle_N25"), "Parcelle N25", "culture_Triticale_N25", Triticale,
         GuelmaVille, "36.46", "7.43"),
        (rec("parcelle_N26"), "Parcelle N26", "culture_BleDur_N26", BleDur,
         Morsott, "35.91", "8.11"),
        (rec("parcelle_N27"), "Parcelle N27", "culture_Orge_N27", Orge,
         Ouenza, "34.32", "8.00"),
        (rec("parcelle_N28"), "Parcelle N28", "culture_Avoine_N28", Avoine,
         ElKhroub, "36.27", "6.63"),
        (rec("parcelle_N29"), "Parcelle N29", "culture_BleTendre_N29", BleTendre,
         Barika, "35.58", "4.98"),
        (rec("parcelle_N30"), "Parcelle N30", "culture_BleDur_N30", BleDur,
         Chechar, "34.46", "7.06"),
    ]
    cult_de_parcelle, espece_de_culture = {}, {}
    for p_uri, lbl, cult_id, espece, comm, lat, lon in parcelles:
        indiv(p_uri, [Parcelle], lbl)
        espece_lbl = {BleDur: "blé dur", BleTendre: "blé tendre", Orge: "orge",
                      Triticale: "triticale", Avoine: "avoine"}[espece]
        cult = indiv(rec(cult_id), [Culture, espece],
                     "Culture " + espece_lbl + " (" + lbl + ")")
        g.add((p_uri, rec("cultiveeEn"), cult))
        g.add((p_uri, rec("situeeDans"), comm))
        # GPS obligatoire : les 40 parcelles portent leur localisation.
        g.add((p_uri, rec("latitude"), Literal(lat, datatype=XSD.decimal)))
        g.add((p_uri, rec("longitude"), Literal(lon, datatype=XSD.decimal)))
        cult_de_parcelle[p_uri] = cult
        espece_de_culture[cult] = espece

    # 18 machines : moissonneuse1 (scénario 1) + 10 moissonneuses-batteuses
    # (2 par espèce — mb_01..mb_05 d'abord, mb_06..mb_10 extension) + 7 engins.
    machines = [
        (rec("moissonneuse1"), MoissonneuseBatteuse, "Claas Tucano 570"),
        (rec("mb_01"), MoissonneuseBatteuse, "Claas Lexion 570"),
        (rec("mb_02"), MoissonneuseBatteuse, "New Holland TC5.90"),
        (rec("mb_03"), MoissonneuseBatteuse, "Claas Lexion 550"),
        (rec("mb_04"), MoissonneuseBatteuse, "New Holland CX6.80"),
        (rec("mb_05"), MoissonneuseBatteuse, "John Deere T560"),
        (rec("mb_06"), MoissonneuseBatteuse, "Claas Tucano 440"),
        (rec("mb_07"), MoissonneuseBatteuse, "New Holland CX5.80"),
        (rec("mb_08"), MoissonneuseBatteuse, "John Deere S660"),
        (rec("mb_09"), MoissonneuseBatteuse, "Claas Lexion 630"),
        (rec("mb_10"), MoissonneuseBatteuse, "New Holland TC5.80"),
        (rec("tracteur_01"), Tracteur, "Massey Ferguson 440 X4"),
        (rec("tracteur_02"), Tracteur, "Massey Ferguson 5713"),
        (rec("presse_01"), RamasseusePresse, "Claas Rollant 374"),
        (rec("presse_02"), RamasseusePresse, "Claas Variant 385"),
        (rec("remorque_01"), Remorque, "Remorque benne 8 tonnes"),
        (rec("faucheuse_01"), Faucheuse, "John Deere 228A"),
        (rec("faucheuse_02"), Faucheuse, "Claas Disco 3200"),
    ]
    for m_uri, cl, nom_m in machines:
        indiv(m_uri, [cl], nom_m)
        g.add((m_uri, rec("nomMachine"), Literal(nom_m)))

    # 95 organismes — RÈGLE MÉTIER (révision du 05/12) : TOUTE wilaya a sa DSA
    # (déclarations) et EXACTEMENT UN SEUL opérateur de moisson : SA CCLS, OU
    # AGRODRIVE si l'opérateur national la couvre (jamais les deux — une
    # wilaya ne peut pas avoir CCLS + AGRODRIVE). AGRODRIVE couvre 22 wilayas
    # : Bordj Bou Arreridj et Batna depuis l'origine, PLUS les 20 wilayas de
    # l'extension (les 7 autres wilayas de l'Est hors Tébessa — cette dernière
    # garde le scénario 1 « CCLS Tébessa seule » du diagramme — et 13 grandes
    # wilayas du reste du pays). Les CCLS des 22 wilayas AGRODRIVE sont donc
    # RETIRÉES : 36 CCLS (58 − 22) + 58 DSA + AGRODRIVE.
    AGRODRIVE_WILAYAS = [
        # extension Est (7 — Tébessa exclue : scénario 1 du diagramme)
        Setif, Constantine, Khenchela, OumElBouaghi, Guelma, SoukAhras, Mila,
        # extension reste du pays (13)
        rec("Alger"), rec("Blida"), rec("Boumerdes"), rec("Bejaia"),
        rec("TiziOuzou"), rec("Skikda"), rec("Annaba"), rec("ElTarf"),
        rec("Msila"), rec("Djelfa"), rec("Tiaret"), rec("SidiBelAbbes"),
        rec("Oran"),
    ]
    AGD_LOCALS = {str(w) for w in AGRODRIVE_WILAYAS} | {
        str(BordjBouArreridj), str(Batna)}
    organismes = [
        (rec("CCLS_Tebessa"), CCLS, "CCLS Tébessa", [Tebessa]),
        (rec("CCLS_Adrar"), CCLS, "CCLS Adrar", [rec("Adrar")]),
        (rec("CCLS_Chlef"), CCLS, "CCLS Chlef", [rec("Chlef")]),
        (rec("CCLS_Laghouat"), CCLS, "CCLS Laghouat", [rec("Laghouat")]),
        (rec("CCLS_Biskra"), CCLS, "CCLS Biskra", [rec("Biskra")]),
        (rec("CCLS_Bechar"), CCLS, "CCLS Béchar", [rec("Bechar")]),
        (rec("CCLS_Bouira"), CCLS, "CCLS Bouira", [rec("Bouira")]),
        (rec("CCLS_Tamanrasset"), CCLS, "CCLS Tamanrasset", [rec("Tamanrasset")]),
        (rec("CCLS_Tlemcen"), CCLS, "CCLS Tlemcen", [rec("Tlemcen")]),
        (rec("CCLS_Jijel"), CCLS, "CCLS Jijel", [rec("Jijel")]),
        (rec("CCLS_Saida"), CCLS, "CCLS Saïda", [rec("Saida")]),
        (rec("CCLS_Medea"), CCLS, "CCLS Médéa", [rec("Medea")]),
        (rec("CCLS_Mostaganem"), CCLS, "CCLS Mostaganem", [rec("Mostaganem")]),
        (rec("CCLS_Mascara"), CCLS, "CCLS Mascara", [rec("Mascara")]),
        (rec("CCLS_Ouargla"), CCLS, "CCLS Ouargla", [rec("Ouargla")]),
        (rec("CCLS_ElBayadh"), CCLS, "CCLS El Bayadh", [rec("ElBayadh")]),
        (rec("CCLS_Illizi"), CCLS, "CCLS Illizi", [rec("Illizi")]),
        (rec("CCLS_Tindouf"), CCLS, "CCLS Tindouf", [rec("Tindouf")]),
        (rec("CCLS_Tissemsilt"), CCLS, "CCLS Tissemsilt", [rec("Tissemsilt")]),
        (rec("CCLS_ElOued"), CCLS, "CCLS El Oued", [rec("ElOued")]),
        (rec("CCLS_Tipaza"), CCLS, "CCLS Tipaza", [rec("Tipaza")]),
        (rec("CCLS_AinDefla"), CCLS, "CCLS Aïn Defla", [rec("AinDefla")]),
        (rec("CCLS_Naama"), CCLS, "CCLS Naâma", [rec("Naama")]),
        (rec("CCLS_AinTemouchent"), CCLS, "CCLS Aïn Témouchent", [rec("AinTemouchent")]),
        (rec("CCLS_Ghardaia"), CCLS, "CCLS Ghardaïa", [rec("Ghardaia")]),
        (rec("CCLS_Relizane"), CCLS, "CCLS Relizane", [rec("Relizane")]),
        (rec("CCLS_Timimoun"), CCLS, "CCLS Timimoun", [rec("Timimoun")]),
        (rec("CCLS_BordjBadjiMokhtar"), CCLS, "CCLS Bordj Badji Mokhtar", [rec("BordjBadjiMokhtar")]),
        (rec("CCLS_OuledDjellal"), CCLS, "CCLS Ouled Djellal", [rec("OuledDjellal")]),
        (rec("CCLS_BeniAbbes"), CCLS, "CCLS Béni Abbès", [rec("BeniAbbes")]),
        (rec("CCLS_InSalah"), CCLS, "CCLS In Salah", [rec("InSalah")]),
        (rec("CCLS_InGuezzam"), CCLS, "CCLS In Guezzam", [rec("InGuezzam")]),
        (rec("CCLS_Touggourt"), CCLS, "CCLS Touggourt", [rec("Touggourt")]),
        (rec("CCLS_Djanet"), CCLS, "CCLS Djanet", [rec("Djanet")]),
        (rec("CCLS_ElMeghair"), CCLS, "CCLS El M'Ghair", [rec("ElMeghair")]),
        (rec("CCLS_ElMeniaa"), CCLS, "CCLS El Meniaa", [rec("ElMeniaa")]),
        (rec("DSA_Tebessa"), DSA, "DSA Tébessa", [Tebessa]),
        (rec("DSA_Setif"), DSA, "DSA Sétif", [Setif]),
        (rec("DSA_Bordj"), DSA, "DSA Bordj Bou Arreridj", [BordjBouArreridj]),
        (rec("DSA_Constantine"), DSA, "DSA Constantine", [Constantine]),
        (rec("DSA_Batna"), DSA, "DSA Batna", [Batna]),
        (rec("DSA_Khenchela"), DSA, "DSA Khenchela", [Khenchela]),
        (rec("DSA_OumElBouaghi"), DSA, "DSA Oum El Bouaghi", [OumElBouaghi]),
        (rec("DSA_Guelma"), DSA, "DSA Guelma", [Guelma]),
        (rec("DSA_SoukAhras"), DSA, "DSA Souk Ahras", [SoukAhras]),
        (rec("DSA_Mila"), DSA, "DSA Mila", [Mila]),
        (rec("DSA_Adrar"), DSA, "DSA Adrar", [rec("Adrar")]),
        (rec("DSA_Chlef"), DSA, "DSA Chlef", [rec("Chlef")]),
        (rec("DSA_Laghouat"), DSA, "DSA Laghouat", [rec("Laghouat")]),
        (rec("DSA_Bejaia"), DSA, "DSA Béjaïa", [rec("Bejaia")]),
        (rec("DSA_Biskra"), DSA, "DSA Biskra", [rec("Biskra")]),
        (rec("DSA_Bechar"), DSA, "DSA Béchar", [rec("Bechar")]),
        (rec("DSA_Blida"), DSA, "DSA Blida", [rec("Blida")]),
        (rec("DSA_Bouira"), DSA, "DSA Bouira", [rec("Bouira")]),
        (rec("DSA_Tamanrasset"), DSA, "DSA Tamanrasset", [rec("Tamanrasset")]),
        (rec("DSA_Tlemcen"), DSA, "DSA Tlemcen", [rec("Tlemcen")]),
        (rec("DSA_Tiaret"), DSA, "DSA Tiaret", [rec("Tiaret")]),
        (rec("DSA_TiziOuzou"), DSA, "DSA Tizi Ouzou", [rec("TiziOuzou")]),
        (rec("DSA_Alger"), DSA, "DSA Alger", [rec("Alger")]),
        (rec("DSA_Djelfa"), DSA, "DSA Djelfa", [rec("Djelfa")]),
        (rec("DSA_Jijel"), DSA, "DSA Jijel", [rec("Jijel")]),
        (rec("DSA_Saida"), DSA, "DSA Saïda", [rec("Saida")]),
        (rec("DSA_Skikda"), DSA, "DSA Skikda", [rec("Skikda")]),
        (rec("DSA_SidiBelAbbes"), DSA, "DSA Sidi Bel Abbès", [rec("SidiBelAbbes")]),
        (rec("DSA_Annaba"), DSA, "DSA Annaba", [rec("Annaba")]),
        (rec("DSA_Medea"), DSA, "DSA Médéa", [rec("Medea")]),
        (rec("DSA_Mostaganem"), DSA, "DSA Mostaganem", [rec("Mostaganem")]),
        (rec("DSA_Msila"), DSA, "DSA M'Sila", [rec("Msila")]),
        (rec("DSA_Mascara"), DSA, "DSA Mascara", [rec("Mascara")]),
        (rec("DSA_Ouargla"), DSA, "DSA Ouargla", [rec("Ouargla")]),
        (rec("DSA_Oran"), DSA, "DSA Oran", [rec("Oran")]),
        (rec("DSA_ElBayadh"), DSA, "DSA El Bayadh", [rec("ElBayadh")]),
        (rec("DSA_Illizi"), DSA, "DSA Illizi", [rec("Illizi")]),
        (rec("DSA_Boumerdes"), DSA, "DSA Boumerdès", [rec("Boumerdes")]),
        (rec("DSA_ElTarf"), DSA, "DSA El Tarf", [rec("ElTarf")]),
        (rec("DSA_Tindouf"), DSA, "DSA Tindouf", [rec("Tindouf")]),
        (rec("DSA_Tissemsilt"), DSA, "DSA Tissemsilt", [rec("Tissemsilt")]),
        (rec("DSA_ElOued"), DSA, "DSA El Oued", [rec("ElOued")]),
        (rec("DSA_Tipaza"), DSA, "DSA Tipaza", [rec("Tipaza")]),
        (rec("DSA_AinDefla"), DSA, "DSA Aïn Defla", [rec("AinDefla")]),
        (rec("DSA_Naama"), DSA, "DSA Naâma", [rec("Naama")]),
        (rec("DSA_AinTemouchent"), DSA, "DSA Aïn Témouchent", [rec("AinTemouchent")]),
        (rec("DSA_Ghardaia"), DSA, "DSA Ghardaïa", [rec("Ghardaia")]),
        (rec("DSA_Relizane"), DSA, "DSA Relizane", [rec("Relizane")]),
        (rec("DSA_Timimoun"), DSA, "DSA Timimoun", [rec("Timimoun")]),
        (rec("DSA_BordjBadjiMokhtar"), DSA, "DSA Bordj Badji Mokhtar", [rec("BordjBadjiMokhtar")]),
        (rec("DSA_OuledDjellal"), DSA, "DSA Ouled Djellal", [rec("OuledDjellal")]),
        (rec("DSA_BeniAbbes"), DSA, "DSA Béni Abbès", [rec("BeniAbbes")]),
        (rec("DSA_InSalah"), DSA, "DSA In Salah", [rec("InSalah")]),
        (rec("DSA_InGuezzam"), DSA, "DSA In Guezzam", [rec("InGuezzam")]),
        (rec("DSA_Touggourt"), DSA, "DSA Touggourt", [rec("Touggourt")]),
        (rec("DSA_Djanet"), DSA, "DSA Djanet", [rec("Djanet")]),
        (rec("DSA_ElMeghair"), DSA, "DSA El M'Ghair", [rec("ElMeghair")]),
        (rec("DSA_ElMeniaa"), DSA, "DSA El Meniaa", [rec("ElMeniaa")]),
        (rec("Agrodrive"), AGRODRIVE, "AGRODRIVE", [BordjBouArreridj, Batna]),
    ]
    for o_uri, cl, nom_o, wilayas in organismes:
        indiv(o_uri, [cl], nom_o)
        g.add((o_uri, rec("nomOrganisme"), Literal(nom_o)))
        for w in wilayas:
            g.add((o_uri, rec("couvreWilaya"), w))
    # Extension AGRODRIVE : +20 wilayas (7 de l'Est hors Tébessa + 13 du
    # reste du pays, cf. AGRODRIVE_WILAYAS) — assertées APRÈS la liste pour
    # ne pas toucher les lignes canoniques. Règle métier (révision 05/12) :
    # TOUTE wilaya garde sa DSA puis a EXACTEMENT UN opérateur — SA CCLS ou
    # AGRODRIVE (jamais les deux) : les 22 CCLS des wilayas AGRODRIVE ont été
    # retirées de la liste ci-dessus, remplacées par l'opérateur national.
    for w in AGRODRIVE_WILAYAS:
        g.add((rec("Agrodrive"), rec("couvreWilaya"), w))

    # 40 opérations (20 demandes + 20 déclarations) — les DEUX scénarios du
    # diagramme d'abord :
    #   scénario 1 : karim (carte) → demande1, 40 ha, pretRecolte, Bir El Ater,
    #                CCLS Tébessa (+ AGRODRIVE non couvrante ici), machine
    #                INFÉRÉE moissonneuse1 ;
    #   scénario 2 : yamina (sans carte) → declaration1, 25 ha, 300 qx,
    #                El Hammamet, DSA Tébessa, SANS machine.
    operations = [
        (rec("demande1"), DemandeMoisson, rec("karim"), rec("parcelle1"), BirElAter,
         "40", "pretRecolte", "2026-06-20", "REQ-2026-0001", "en attente"),
        (rec("declaration1"), DeclarationProduction, rec("yamina"), rec("parcelle2"), ElHammamet,
         "25", "300", "2026-06-21", "DECL-2026-0001", "en attente"),
        (rec("demande_A12"), DemandeMoisson, rec("agri_Yacine"), rec("parcelle_A12"), AinArnat,
         "12.5", "complet", "2026-07-08", "REQ-2026-0101", "traitée"),
        (rec("demande_C07"), DemandeMoisson, rec("agri_Hocine"), rec("parcelle_C07"), AinOulmene,
         "8.2", "pateux", "2026-07-09", "REQ-2026-0102", "en cours"),
        (rec("demande_G01"), DemandeMoisson, rec("agri_Sofiane"), rec("parcelle_G01"), Medjana,
         "2.8", "laiteux", "2026-07-10", "REQ-2026-0103", "en attente"),
        (rec("demande_F01"), DemandeMoisson, rec("agri_Fatiha"), rec("parcelle_F01"), Guidjel,
         "5.8", "pretRecolte", "2026-07-11", "REQ-2026-0104", "traitée"),
        (rec("declar_B03"), DeclarationProduction, rec("agri_Brahim"), rec("parcelle_B03"), AinArnat,
         "3.0", "60", "2026-07-12", "DECL-2026-0201", "traitée"),
        (rec("declar_H03"), DeclarationProduction, rec("agri_Meriem"), rec("parcelle_H03"), HammaBouziane,
         "4.2", "110", "2026-07-14", "DECL-2026-0202", "en cours"),
        (rec("declar_J02"), DeclarationProduction, rec("agri_Amine"), rec("parcelle_J02"), Mansoura,
         "3.6", "80", "2026-07-15", "DECL-2026-0203", "en attente"),
        (rec("declar_P15"), DeclarationProduction, rec("agri_Brahim"), rec("parcelle_P15"), Cheria,
         "2.1", "45", "2026-07-16", "DECL-2026-0204", "rejetée"),
        (rec("demande_N01"), DemandeMoisson, rec("agri_Nabil"), rec("parcelle_N01"), Morsott,
         "18.0", "complet", "2026-06-22", "REQ-2026-0105", "en attente"),
        (rec("demande_N02"), DemandeMoisson, rec("agri_Samir"), rec("parcelle_N08"), Barika,
         "22.5", "pretRecolte", "2026-06-24", "REQ-2026-0106", "en cours"),
        (rec("demande_N03"), DemandeMoisson, rec("agri_Nadia"), rec("parcelle_N12"), Chechar,
         "9.8", "laiteux", "2026-06-26", "REQ-2026-0107", "traitée"),
        (rec("demande_N04"), DemandeMoisson, rec("agri_Rachid"), rec("parcelle_N06"), ElKhroub,
         "14.2", "pretRecolte", "2026-06-28", "REQ-2026-0108", "en attente"),
        (rec("demande_N05"), DemandeMoisson, rec("agri_Houria"), rec("parcelle_N14"), AinBeida,
         "11.0", "complet", "2026-06-30", "REQ-2026-0109", "en cours"),
        (rec("demande_N06"), DemandeMoisson, rec("agri_Kamel"), rec("parcelle_N15"), GuelmaVille,
         "16.4", "pateux", "2026-07-02", "REQ-2026-0110", "en attente"),
        (rec("demande_N07"), DemandeMoisson, rec("agri_Farida"), rec("parcelle_N18"), Mdaourouch,
         "7.3", "pretRecolte", "2026-07-04", "REQ-2026-0111", "traitée"),
        (rec("demande_N08"), DemandeMoisson, rec("agri_Tarek"), rec("parcelle_N19"), Ferdjioua,
         "5.6", "laiteux", "2026-07-06", "REQ-2026-0112", "en attente"),
        (rec("demande_N09"), DemandeMoisson, rec("agri_Souad"), rec("parcelle_N10"), Ngaous,
         "13.9", "complet", "2026-07-18", "REQ-2026-0113", "en cours"),
        (rec("demande_N10"), DemandeMoisson, rec("agri_Mourad"), rec("parcelle_N17"), Sedrata,
         "10.5", "pretRecolte", "2026-07-20", "REQ-2026-0114", "en attente"),
        (rec("demande_N11"), DemandeMoisson, rec("agri_Yacine"), rec("parcelle_N04"), AinArnat,
         "6.2", "laiteux", "2026-07-22", "REQ-2026-0115", "traitée"),
        (rec("demande_N12"), DemandeMoisson, rec("agri_Fatiha"), rec("parcelle_N16"), Heliopolis,
         "4.4", "complet", "2026-07-24", "REQ-2026-0116", "en attente"),
        (rec("demande_N13"), DemandeMoisson, rec("agri_Hocine"), rec("parcelle_N20"), Grarem,
         "20.8", "pateux", "2026-07-26", "REQ-2026-0117", "en cours"),
        (rec("demande_N14"), DemandeMoisson, rec("agri_Sofiane"), rec("parcelle_N05"), Guidjel,
         "3.9", "pretRecolte", "2026-07-28", "REQ-2026-0118", "en attente"),
        (rec("demande_N15"), DemandeMoisson, rec("agri_Lamia"), rec("parcelle_N13"), AinMlila,
         "8.7", "laiteux", "2026-07-30", "REQ-2026-0119", "traitée"),
        (rec("declar_N01"), DeclarationProduction, rec("agri_Leila"), rec("parcelle_N02"), Ouenza,
         "12.0", "95", "2026-08-02", "DECL-2026-0205", "traitée"),
        (rec("declar_N02"), DeclarationProduction, rec("agri_Adel"), rec("parcelle_N03"), Cheria,
         "17.5", "130", "2026-08-04", "DECL-2026-0206", "en attente"),
        (rec("declar_N03"), DeclarationProduction, rec("agri_Sabrina"), rec("parcelle_N07"), HammaBouziane,
         "9.4", "78", "2026-08-06", "DECL-2026-0207", "en cours"),
        (rec("declar_N04"), DeclarationProduction, rec("agri_Youcef"), rec("parcelle_N09"), Arris,
         "28.0", "210", "2026-08-08", "DECL-2026-0208", "en attente"),
        (rec("declar_N05"), DeclarationProduction, rec("agri_Hanane"), rec("parcelle_N11"), Kais,
         "8.1", "62", "2026-08-10", "DECL-2026-0209", "rejetée"),
        (rec("declar_N06"), DeclarationProduction, rec("agri_Djamel"), rec("parcelle_N21"), AinMlila,
         "6.3", "45", "2026-08-12", "DECL-2026-0210", "en attente"),
        (rec("declar_N07"), DeclarationProduction, rec("agri_Nawel"), rec("parcelle_N22"), Kais,
         "10.7", "88", "2026-08-14", "DECL-2026-0211", "en cours"),
        (rec("declar_N08"), DeclarationProduction, rec("agri_Rachida"), rec("parcelle_N23"), Sedrata,
         "19.0", "145", "2026-08-16", "DECL-2026-0212", "en attente"),
        (rec("declar_N09"), DeclarationProduction, rec("agri_Abdelkrim"), rec("parcelle_N24"), Ferdjioua,
         "7.2", "52", "2026-08-18", "DECL-2026-0213", "rejetée"),
        (rec("declar_N10"), DeclarationProduction, rec("agri_Wassila"), rec("parcelle_N25"), GuelmaVille,
         "12.8", "97", "2026-08-20", "DECL-2026-0214", "traitée"),
        (rec("declar_N11"), DeclarationProduction, rec("agri_Leila"), rec("parcelle_N26"), Morsott,
         "21.0", "160", "2026-09-01", "DECL-2026-0215", "en attente"),
        (rec("declar_N12"), DeclarationProduction, rec("agri_Adel"), rec("parcelle_N27"), Ouenza,
         "14.5", "110", "2026-09-03", "DECL-2026-0216", "en cours"),
        (rec("declar_N13"), DeclarationProduction, rec("agri_Sabrina"), rec("parcelle_N28"), ElKhroub,
         "9.9", "70", "2026-09-05", "DECL-2026-0217", "en attente"),
        (rec("declar_N14"), DeclarationProduction, rec("agri_Youcef"), rec("parcelle_N29"), Barika,
         "11.3", "84", "2026-09-07", "DECL-2026-0218", "traitée"),
        (rec("declar_N15"), DeclarationProduction, rec("agri_Hanane"), rec("parcelle_N30"), Chechar,
         "15.6", "118", "2026-09-09", "DECL-2026-0219", "en attente"),
    ]
    # Stades de maturité des DÉCLARATIONS (révision du 05/12 : le formulaire
    # n°2 « التصريح بالإنتاج » collecte désormais le champ « مرحلة نضج الحبوب »
    # comme le n°1 — stadeMaturite [1..1] sur OperationRecolte). Nécessaire à
    # la CONVERSION d'une déclaration en demande quand l'admin attribue une
    # carte au déclarant : une demande doit porter son stade. Le scénario 2
    # (yamina, 300 qx d'orge à El Hammamet) garde « complet » — la valeur du
    # formulaire reconstitué ; les autres déclarations couvrent les 4 stades.
    stades_declar = {
        rec("declaration1"): "complet",
        rec("declar_B03"): "complet",
        rec("declar_H03"): "pateux",
        rec("declar_J02"): "laiteux",
        rec("declar_P15"): "pretRecolte",
        rec("declar_N01"): "complet",
        rec("declar_N02"): "pretRecolte",
        rec("declar_N03"): "pateux",
        rec("declar_N04"): "laiteux",
        rec("declar_N05"): "complet",
        rec("declar_N06"): "pretRecolte",
        rec("declar_N07"): "laiteux",
        rec("declar_N08"): "complet",
        rec("declar_N09"): "pateux",
        rec("declar_N10"): "pretRecolte",
        rec("declar_N11"): "complet",
        rec("declar_N12"): "laiteux",
        rec("declar_N13"): "pateux",
        rec("declar_N14"): "pretRecolte",
        rec("declar_N15"): "complet",
    }
    # (révision du 07/12) Quantités estimées des DEMANDES : la quantité
    # (الكمية المقدرة) est collectée par les DEUX formulaires — le demandeur
    # estime sa production comme le déclarant. Valeurs RÉALISTES : rendement
    # moyen par espèce (blé dur 28, blé tendre 30, orge 26, triticale 32,
    # avoine 24 qx/ha — plages céréalières algériennes) × superficie du
    # dossier. demande1 (karim) : 40 ha de blé dur → 1120 qx.
    # valeurs en CHAÎNES : Literal(int, datatype=xsd:decimal) garde un
    # value Python int que pyshacl refuse pour sh:datatype xsd:decimal —
    # seules les chaînes donnent un Decimal propre.
    quantites_demandes = {
        rec("demande1"): "1120", rec("demande_A12"): "350", rec("demande_C07"): "246",
        rec("demande_G01"): "90", rec("demande_F01"): "139", rec("demande_N01"): "540",
        rec("demande_N02"): "585", rec("demande_N03"): "274", rec("demande_N04"): "398",
        rec("demande_N05"): "286", rec("demande_N06"): "459", rec("demande_N07"): "219",
        rec("demande_N08"): "146", rec("demande_N09"): "334", rec("demande_N10"): "336",
        rec("demande_N11"): "149", rec("demande_N12"): "106", rec("demande_N13"): "582",
        rec("demande_N14"): "125", rec("demande_N15"): "261",
    }
    for o_uri, cl, a_uri, p_uri, c_uri, sup, sq, dt, ref, statut in operations:
        indiv(o_uri, [cl], o_uri.split("#")[-1])
        g.add((o_uri, rec("faitePar"), a_uri))
        g.add((o_uri, rec("concerneParcelle"), p_uri))
        g.add((o_uri, rec("superficieHa"), Literal(sup, datatype=XSD.decimal)))
        # (révision du 05/12) le stade de maturité est porté par les DEUX
        # canaux : les déclarations l'assertent comme les demandes (champ du
        # formulaire n°2 désormais, conversion possible). Pour une demande,
        # le stade est le champ sq du tuple ; pour une déclaration, il vient
        # de stades_declar et sq est la quantité en quintaux.
        stade = sq if cl is DemandeMoisson else stades_declar[o_uri]
        g.add((o_uri, rec("stadeMaturite"), Literal(stade)))
        # (révision du 07/12) la quantité estimée est portée par les DEUX
        # canaux : quantiteEstimeeQx [1..1] sur OperationRecolte. Pour une
        # demande, elle vient de quantites_demandes (rendement × superficie) ;
        # pour une déclaration, sq est la quantité en quintaux.
        qx = quantites_demandes[o_uri] if cl is DemandeMoisson else sq
        g.add((o_uri, rec("quantiteEstimeeQx"), Literal(qx, datatype=XSD.decimal)))
        g.add((o_uri, rec("dateOperation"), Literal(dt, datatype=XSD.date)))
        g.add((o_uri, rec("referenceSuivi"), Literal(ref)))
        g.add((o_uri, rec("statutTraitement"), Literal(statut)))
        # traiteePar : NON assertée — inférée par les règles R1/R2 (diagramme cible).

    # Table compatibleAvec — GÉNÉRÉE depuis les données : uniquement les
    # cultures des DEMANDES (les déclarations du scénario 2 ne reçoivent pas
    # de machine). Chaque espèce a 2 moissonneuses compatibles ; la culture du
    # scénario 1 garde SA machine dédiée (moissonneuse1) uniquement.
    MACHINES_ESPECE = {
        BleDur: ["mb_01", "mb_06"], BleTendre: ["mb_02", "mb_07"],
        Orge: ["mb_03", "mb_08"], Triticale: ["mb_04", "mb_09"],
        Avoine: ["mb_05", "mb_10"],
    }
    g.add((rec("moissonneuse1"), rec("moissonCompatibleAvec"), rec("culture_BleDur_P1")))
    for o_uri, cl, a_uri, p_uri, c_uri, sup, sq, dt, ref, statut in operations:
        if cl is not DemandeMoisson:
            continue
        cult = cult_de_parcelle[p_uri]
        if cult == rec("culture_BleDur_P1"):
            continue  # scénario 1 : moissonneuse1 dédiée uniquement
        for m_id in MACHINES_ESPECE[espece_de_culture[cult]]:
            g.add((rec(m_id), rec("moissonCompatibleAvec"), cult))

    # (révision « parc » du 06/12) RÈGLE MÉTIER : TOUTE machine du parc est
    # compatible avec AU MOINS une culture (axiome Machine ⊑
    # ∃compatibleAvec.Culture du TBox + SHACL ParcMachineShape). Le matériel
    # d'appoint porte la propriété GÉNÉRALE compatibleAvec — polyvalent ou
    # spécialisé selon l'engin — et la chaîne de suggestion ne le suit pas
    # (elle ne suit QUE moissonCompatibleAvec, réservée aux moissonneuses) :
    # un tracteur est compatible mais jamais « suggéré » à une demande.
    ENGINS_ESPECES = {
        "tracteur_01": [BleDur, BleTendre, Orge, Triticale, Avoine],
        "tracteur_02": [BleDur, BleTendre, Orge, Triticale, Avoine],
        "presse_01": [BleDur, BleTendre, Orge],       # paille des céréales
        "presse_02": [BleDur, BleTendre, Orge],
        "remorque_01": [BleDur, BleTendre, Orge, Triticale, Avoine],  # transport
        "faucheuse_01": [BleTendre, Orge, Avoine],    # céréales fourragères
        "faucheuse_02": [BleTendre, Orge, Avoine],
    }
    cultures_par_espece = {}
    for cult, esp in espece_de_culture.items():
        cultures_par_espece.setdefault(esp, []).append(cult)
    for m_id, especes_engin in ENGINS_ESPECES.items():
        for esp in especes_engin:
            for cult in cultures_par_espece[esp]:
                g.add((rec(m_id), rec("compatibleAvec"), cult))

    # (révision « requêtes » du 05/12) DÉCISIONS ADMIN ASSERTÉES dans l'ABox,
    # pour que les requêtes Q38/Q42/Q45/Q51 (machine affectée, motif de rejet)
    # aient du contenu canonique : une demande « traitée » porte sa
    # machineAffectee — une machine SUGGÉRÉE de l'espèce, comme le
    # back-office (/admin/decision) qui n'affecte QUE parmi les suggérées —
    # et un dossier « rejetée » porte son motifRejet (saisi par l'organisme
    # traitant). Les statuts « en attente » / « en cours » restent SANS
    # décision : c'est le workflow vivant de l'endpoint. Les déclarations ne
    # reçoivent jamais de machine (canal n°2).
    # (révision « parc » du 06/12) UNE MACHINE = UN SEUL AGRICULTEUR À LA
    # FOIS : les 6 demandes « traitée » (2 par espèce : blé dur, blé tendre,
    # avoine) reçoivent 6 machines DISTINCTES (2 moissonneuses par espèce —
    # la première puis la seconde) : chaque machine porte AU PLUS UNE
    # affectation, conforme à machineAffectee inverse-fonctionnelle (T1 37,
    # SHACL AffectationUniqueShape, garde /admin/decision).
    motifs_rejet = {
        rec("declar_N05"): "Rendement déclaré improbable au regard de la "
                           "superficie de la parcelle (contrôle DSA).",
        rec("declar_N09"): "Déclaration déposée hors délai de campagne "
                           "(dossier clos par la DSA).",
        rec("declar_P15"): "Parcelle non identifiée au registre agricole de "
                           "la commune (DSA Tébessa).",
    }
    machines_utilisees = set()
    for o_uri, cl, a_uri, p_uri, c_uri, sup, sq, dt, ref, statut in operations:
        if statut == "traitée" and cl is DemandeMoisson:
            cult = cult_de_parcelle[p_uri]
            if cult == rec("culture_BleDur_P1"):
                machine_id = "moissonneuse1"
            else:
                libres = [mid for mid in MACHINES_ESPECE[espece_de_culture[cult]]
                          if mid not in machines_utilisees]
                machine_id = (libres[0] if libres
                              else MACHINES_ESPECE[espece_de_culture[cult]][0])
            machines_utilisees.add(machine_id)
            g.add((o_uri, rec("machineAffectee"), rec(machine_id)))
        elif statut == "rejetée" and o_uri in motifs_rejet:
            g.add((o_uri, rec("motifRejet"), Literal(motifs_rejet[o_uri])))

    # 1.e Enrichissement Web sémantique : correspondances externes
    #     AGROVOC / Wikidata / DBpedia + annotations — rien d'existant modifié.
    enrich_external(g)

    return g


# -----------------------------------------------------------------------------
# 1.f Enrichissement Web sémantique — correspondances externes vérifiées
# -----------------------------------------------------------------------------
# Toutes les URI distantes ont été VÉRIFIÉES le 30/11/2026 par interrogation des
# sources officielles (endpoint SPARQL AGROVOC, API + endpoint Wikidata, endpoint
# DBpedia) : existence, libellés fr/en et portée du concept. La méthode complète,
# l'inventaire et les candidats REJETÉS sont documentés dans
# CORRESPONDANCES-EXTERNES.md. Règles : skos:exactMatch si même extension dans le
# vocabulaire distant ; skos:closeMatch si proche sans équivalence stricte ;
# owl:sameAs uniquement pour les individus-wilaya (mêmes entités administratives,
# P31 vérifié côté Wikidata) ; rdfs:seeAlso pour le documentaire, sans prétention
# d'équivalence. Aucune classe, propriété, restriction ou individu existant
# n'est modifié ici (la fonction n'ajoute que des triplets d'alignement).
AGRO = Namespace("http://aims.fao.org/aos/agrovoc/")
WD = Namespace("http://www.wikidata.org/entity/")

# rdfs:comment (fr) ajoutés aux classes — une définition métier concise ; les
# rdfs:label existants ne sont PAS touchés (aucun renommage).
COMMENTS = [
    ("OperationRecolte",
     "Classe racine ABSTRAITE des deux démarches de la campagne moisson-battage : "
     "toute opération est une demande (formulaire n°1) ou une déclaration "
     "(formulaire n°2) ; porte la superficie, la date, la référence de suivi et le "
     "statut de traitement."),
    ("DemandeMoisson",
     "Demande d'une moissonneuse-batteuse (formulaire hassad.dz n°1) : réservée aux "
     "titulaires de la carte fellah (∀faitePar) ; le stade de maturité du grain est "
     "obligatoire ; la machine et l'organisme sont INFÉRÉS par le raisonneur."),
    ("DeclarationProduction",
     "Déclaration de production en quintaux (formulaire hassad.dz n°2) : réservée "
     "aux non-titulaires de la carte fellah (∀faitePar) ; le dossier est traité par "
     "la DSA de la wilaya (∀traiteePar.DSA). Depuis la révision du 05/12, elle "
     "porte AUSSI le stade de maturité du grain [1..1] : quand l'administrateur "
     "attribue une carte fellah au déclarant, la déclaration est CONVERTIE en "
     "demande (marqueur rec:declarationConvertie) et le stade est conservé."),
    ("Agriculteur",
     "Agriculteur inscrit sur la plateforme hassad.dz : porte aCarteFellah [1..1] ; "
     "titulaire ⟺ exactement une Carte recensée (possedeCarte)."),
    ("Carte",
     "Carte fellah : titre individuel RECENSÉ dans l'ABox (numeroCarte [1..1], "
     "dateDelivrance) et porté par exactement un titulaire ; vérifié par le "
     "raisonneur à chaque soumission du formulaire n°1. Aucun équivalent externe "
     "(titre administratif algérien) — volontairement non aligné."),
    ("Parcelle",
     "Parcelle agricole cultivée : une seule culture à la fois (cultiveeEn [1..1]) "
     "et une commune (situeeDans [1..1]) ; géolocalisation OBLIGATOIRE "
     "(latitude/longitude [1..1] — une parcelle sans localisation n'est pas "
     "soumissible)."),
    ("Culture",
     "Culture en cours sur une parcelle (une plantation datée, avec superficie) ; "
     "les 5 espèces du formulaire hassad.dz en sont des sous-classes disjointes."),
    ("BleDur", "Espèce de céréale du menu hassad.dz — le blé dur (Triticum durum)."),
    ("BleTendre", "Espèce de céréale du menu hassad.dz — le blé tendre (froment)."),
    ("Orge", "Espèce de céréale du menu hassad.dz — l'orge (Hordeum vulgare)."),
    ("Triticale", "Espèce de céréale du menu hassad.dz — le triticale (hybride "
     "blé × seigle)."),
    ("Avoine", "Espèce de céréale du menu hassad.dz — l'avoine (Avena sativa)."),
    ("ZoneAdministrative",
     "Zone administrative algérienne (wilaya ou commune) : porte le nom officiel "
     "(nomZone)."),
    ("Wilaya",
     "Wilaya algérienne (division administrative de 1er niveau), code officiel "
     "codeWilaya ; chaque wilaya de l'ABox est owl:sameAs à son entité Wikidata "
     "(vérifiée P31 = Q240601)."),
    ("Commune",
     "Commune algérienne : rattachée à exactement une wilaya (dansWilaya [1..1])."),
    ("Machine",
     "Machine agricole de la flotte : 5 catégories disjointes ; la compatibilité "
     "avec les cultures (compatibleAvec) pilote la SUGGESTION inférée "
     "(machineCompatibleSuggeree)."),
    ("MoissonneuseBatteuse",
     "Moissonneuse-batteuse : seule catégorie suggérée aux demandes (chaîne "
     "machineCompatibleSuggeree du diagramme cible)."),
    ("Tracteur", "Engin agricole de la flotte (traction) — jamais suggéré aux "
     "demandes : il ne moissonne pas."),
    ("RamasseusePresse", "Engin agricole de la flotte (pressage des balles) — "
     "jamais suggéré aux demandes."),
    ("Remorque", "Engin agricole de la flotte (transport) — jamais suggéré aux "
     "demandes."),
    ("Faucheuse", "Engin agricole de la flotte (fauchage) — jamais suggéré aux "
     "demandes."),
    ("Organisme",
     "Organisme institutionnel traitant les dossiers ; trois canaux disjoints : "
     "CCLS, AGRODRIVE (demandes) et DSA (déclarations)."),
    ("CCLS", "Coopérative des céréales et légumes secs : traite les demandes de sa "
     "couverture wilaya (∀traiteePar, canal n°1)."),
    ("AGRODRIVE", "Prestataire privé : traite aussi les demandes (∀traiteePar, "
     "canal n°1 — le « ou » du diagramme cible)."),
    ("DSA", "Direction des services agricoles de la wilaya : traite les "
     "déclarations de production (∀traiteePar.DSA)."),
]


def enrich_external(g):
    """ajoute les correspondances externes vérifiées + annotations fr.
    Lecture seule sur tout ce qui existe : seuls des triplets sont ajoutés."""
    SKOS = Namespace("http://www.w3.org/2004/02/skos/core#")
    DBP = Namespace("http://dbpedia.org/resource/")
    g.bind("agro", AGRO)
    g.bind("wd", WD)

    # — AGROVOC (FAO) : exactMatch = même extension dans le vocabulaire FAO.
    for name, cid in [
        ("BleDur", "c_11456"),           # hard wheat / blé dur
        ("BleTendre", "c_14386"),        # soft wheat / blé tendre
        ("Orge", "c_823"),               # barley / orge
        ("Avoine", "c_5287"),            # oats / avoine
        ("Agriculteur", "c_2805"),       # farmers / agriculteur
        ("Parcelle", "c_fdfbb37f"),      # parcels / parcelle
        ("MoissonneuseBatteuse", "c_1775"),   # combine harvesters
        ("Tracteur", "c_7847"),          # tractors / tracteur
        ("RamasseusePresse", "c_793"),   # balers / ramasseuse presse
        ("Remorque", "c_7860"),          # trailers / remorque
        ("Faucheuse", "c_4963"),         # mowers / faucheuse
    ]:
        g.add((rec(name), SKOS.exactMatch, AGRO[cid]))
    # — AGROVOC : closeMatch (proches sans équivalence stricte — nuance documentée).
    for name, cid in [
        ("OperationRecolte", "c_3500"),  # harvesting / récolte : processus ≈ dossier
        ("Culture", "c_1972"),           # crops / plante de culture ≈ culture-en-cours
        ("Commune", "c_1786"),           # communes génériques ≈ commune algérienne
    ]:
        g.add((rec(name), SKOS.closeMatch, AGRO[cid]))

    # — Wikidata : classes (P31 vérifié pour l'usage sameAs des individus).
    g.add((rec("Wilaya"), SKOS.exactMatch, WD["Q240601"]))     # wilaya d'Algérie
    g.add((rec("Agriculteur"), SKOS.exactMatch, WD["Q131512"]))  # farmer
    g.add((rec("Culture"), SKOS.closeMatch, WD["Q235352"]))    # crop (plante)
    g.add((rec("Parcelle"), SKOS.closeMatch, WD["Q683595"]))   # land parcel
    # — owl:sameAs : les 10 wilayas = les MÊMES entités administratives Wikidata
    #   (chaque QID vérifié wdt:P31 = wd:Q240601 le 30/11/2026).
    for name, qid in [
        ("Batna", "Q215452"), ("BordjBouArreridj", "Q266411"),
        ("Constantine", "Q232043"), ("Guelma", "Q235727"),
        ("Khenchela", "Q213950"), ("Mila", "Q235723"),
        ("OumElBouaghi", "Q235705"), ("Setif", "Q237164"),
        ("SoukAhras", "Q236772"), ("Tebessa", "Q267224"),
    ]:
        g.add((rec(name), OWL.sameAs, WD[qid]))

    # — DBpedia : machines (articles vérifiés ; « Trailer » seul = le film,
    #   l'article véhiculaire est Trailer_(vehicle) ; « Mower » = tondeuse → rejeté).
    for name, uri in [("Tracteur", "Tractor"), ("RamasseusePresse", "Baler"),
                      ("Remorque", "Trailer_(vehicle)")]:
        g.add((rec(name), SKOS.exactMatch, DBP[uri]))
    # — rdfs:seeAlso : documentaire uniquement (ne constituent PAS des
    #   correspondances — l'article encyclopédique complète sans équivalence).
    g.add((rec("OperationRecolte"), RDFS.seeAlso, DBP["Harvest"]))
    g.add((rec("Wilaya"), RDFS.seeAlso, DBP["Provinces_of_Algeria"]))

    # — Annotations rdfs:comment (fr) sur les 25 classes ; labels inchangés.
    for name, cmt in COMMENTS:
        g.add((rec(name), RDFS.comment, Literal(cmt, "fr")))

    # — Version de l'ontologie (métadonnée, la structure reste inchangée).
    ont = URIRef("https://amayas67.github.io/ontologie-recolte/recolte")
    g.add((ont, OWL.versionInfo, Literal(
        "correspondances externes AGROVOC / Wikidata / DBpedia "
        "(URI vérifiées le 30/11/2026, voir CORRESPONDANCES-EXTERNES.md)", "fr")))


# -----------------------------------------------------------------------------
# 2. Export
# -----------------------------------------------------------------------------
def export_ontology(g):
    """Exporte l'ABox assertée en Turtle (recolte.ttl) — TTL UNIQUE
    (révision du 07/12, demande de l'utilisateur : recolte.owl était une
    pure redondance, même graphe en RDF/XML — il est supprimé, Protégé
    ouvre recolte.ttl directement).

    Ce qui est exporté : build ∪ web store ∪ ajouts manuels.
      - MIROIR WEB (révision du 06/12) : si un graphe vivant recolte_web.ttl
        existe (soumissions de l'endpoint), il est PLIÉ dans l'export (même
        union canon ∪ web que endpoint._persist).
      - AJOUTS MANUELS (révision du 07/12) : les instances ajoutées À LA MAIN
        dans recolte.ttl existant (Protégé / éditeur) sont PRÉSERVÉES — un
        rebuild ne les écrase plus. Ils sont détectés par différence
        ensembliste avec l'ANCIEN recolte.ttl (triplets ∉ build ∉ web) ;
        la fermeture canonique recolte_infere.ttl n'est PAS une source (ses
        triplets inférés seraient dupliqués à l'infini à chaque rebuild) et
        les fichiers d'alignements/shapes restent hors du canon.

    La FERMETURE (recolte_infere.ttl, via reason()) reste CANONIQUE :
    calculée sur le g passé en argument. L'union est un ensemble de
    triplets : aucun doublon possible."""
    g_export = Graph()
    for pfx, uri in g.namespaces():
        g_export.bind(pfx, uri, replace=True)
    for t in g:
        g_export.add(t)

    # (a) miroir web : les soumissions de l'endpoint
    web_path = os.path.join(HERE, "recolte_web.ttl")
    n_web = 0
    if os.path.exists(web_path):
        w = Graph()
        w.parse(web_path, format="turtle")
        for pfx, uri in w.namespaces():
            g_export.bind(pfx, uri, replace=True)
        for t in w:
            g_export.add(t)
        n_web = len(w)
        print(f"[EXPORT] + recolte_web.ttl plié dans l'ABox exportée "
              f"({n_web} triplets web — miroir de l'endpoint)")

    # (b) ajouts MANUELS du recolte.ttl existant : triplets ni dans le
    #     build, ni dans le web store (l'ancien miroir = canon ∪ web, donc
    #     tout triplet hors build ∪ web y est un ajout manuel).
    #     Deux pièges de comparaison ensembliste (identité stricte rdflib) :
    #     - les BLANK NODES de la TBox (restrictions) reçoivent des ids
    #       Nxxx NON-DÉTERMINISTES à chaque build : ils ne matchent jamais
    #       le build courant et seraient pris pour des ajouts manuels alors
    #       qu'ils sont du canon régénéré → les ajouts manuels ne portent
    #       QUE des URI (une instance saisie dans Protégé/éditeur), on
    #       ignore donc les triplets contenant un bnode ;
    #     - les LITTÉRAUX décimaux : le parse Turtle de '106.0' et le build
    #       qui écrit Literal('106') (même valeur xsd:decimal, forme
    #       lexicale différente) ne matchent pas → comparaison par valeur
    #       numérique pour les littéraux.
    n_manuel = 0
    if os.path.exists(TTL_PATH):
        ancien = Graph()
        ancien.parse(TTL_PATH, format="turtle")
        known = set(g)
        if os.path.exists(web_path):
            known |= set(w)

        def _same_term(a, b):
            if a == b:
                return True
            try:
                return (isinstance(a, Literal) and isinstance(b, Literal)
                        and a.datatype == b.datatype
                        and float(a) == float(b))
            except (TypeError, ValueError):
                return False

        for t in ancien:
            if any(isinstance(x, BNode) for x in t):
                continue                        # TBox bnode : canon régénéré
            if not any(all(_same_term(x, y) for x, y in zip(t, u)) or
                       t == u for u in known):
                g_export.add(t)
                n_manuel += 1
        if n_manuel:
            print(f"[EXPORT] + {n_manuel} triplet(s) ajoutés À LA MAIN dans "
                  f"recolte.ttl — PRÉSERVÉS (source de vérité unique)")

    g_export.serialize(destination=TTL_PATH, format="turtle", encoding="utf-8")
    print(f"[EXPORT] recolte.ttl   ({os.path.getsize(TTL_PATH)} octets)")


# -----------------------------------------------------------------------------
# 3. Raisonnement (OWL 2 RL via owlrl)
# -----------------------------------------------------------------------------
RULE_R1 = PREFIX + """INSERT { ?d rec:traiteePar ?o } WHERE {
  ?d a rec:DemandeMoisson ; rec:concerneParcelle ?p .
  ?p rec:situeeDans ?c . ?c rec:dansWilaya ?w . ?o rec:couvreWilaya ?w .
  { ?o a rec:CCLS } UNION { ?o a rec:AGRODRIVE } }"""
RULE_R2 = PREFIX + """INSERT { ?d rec:traiteePar ?o } WHERE {
  ?d a rec:DeclarationProduction ; rec:concerneParcelle ?p .
  ?p rec:situeeDans ?c . ?c rec:dansWilaya ?w . ?o rec:couvreWilaya ?w . ?o a rec:DSA }"""
# VÉRIFICATION DE LA CARTE RECENSÉE (contrôle à la soumission d'une
# demande) : l'agriculteur saisit son numéro de carte dans le formulaire n°1 ;
# le raisonneur vérifie alors sur le graphe inféré que CE numéro correspond à
# une Carte déjà recensée dans l'ABox, portée par le titulaire dont les
# informations (nom, prénom, téléphone) sont celles du formulaire. Trois
# contrôles (requêtes exécutées par l'endpoint, cf. endpoint.py) :
#   VERIF_CARTES_OK    : la carte correspond — titulaire, numéro et infos ;
#   VERIF_CARTES_DUP   : numéro de carte recensé en DOUBLE (titre unique) ;
#   VERIF_CARTES_BAD   : numéro inconnu / infos incohérentes avec la carte.
VERIF_CARTES_OK = PREFIX + """SELECT ?a ?c ?n WHERE {
  ?c a rec:Carte ; rec:numeroCarte ?num ; rec:estPorteePar ?a .
  ?a rec:nom ?n ; rec:prenom ?p ; rec:aCarteFellah "true"^^xsd:boolean .
  FILTER(?num = "%s") }"""
VERIF_CARTES_DUP = PREFIX + """SELECT ?c1 ?c2 ?num WHERE {
  ?c1 a rec:Carte ; rec:numeroCarte ?num . ?c2 a rec:Carte ; rec:numeroCarte ?num .
  FILTER(?c1 != ?c2) }"""


def infer(g):
    """Fermeture OWL 2 RL + règles R1/R2 (traiteePar INFÉRÉE) + R3 (titulaire →
    carte possédée, cf. (3b)) jusqu'au point fixe.
    R1/R2 sont les équivalents SWRL : parcelle -> commune -> wilaya <- organisme
    du bon canal (CCLS/AGRODRIVE pour une demande, DSA pour une déclaration).
    Une chaîne OWL pure ne convient pas : elle donnerait aussi les organismes de
    l'autre canal, ce que les restrictions ∀traiteePar du diagramme interdisent.

    owl:sameAs (alignement des wilayas vers Wikidata) est RETIRÉ pendant la
    fermeture OWL 2 RL : owlrl applique eq-ref/eq-rep (réflexivité, symétrie,
    transfert des types et des propriétés) et créerait des clones fantômes des
    entités Wikidata NON chargées localement — chaque wilaya matcherait aussi son
    QID et les résultats des requêtes métier doubleraient (Q1 : 78 au lieu de 39).
    Les liaisons sameAs sont RÉINJECTÉES à l'identique à la fin : elles restent
    interrogables (Q33, Q36) sans polluer le raisonnement local ; les boucles
    réflexives eq-ref (s sameAs s — trivialement vraies) sont nettoyées.
    Choix documenté : CORRESPONDANCES-EXTERNES.md, §5."""
    TP = rec("traiteePar")
    sameas = [t for t in g.triples((None, OWL.sameAs, None)) if t[0] != t[2]]
    for t in sameas:
        g.remove(t)
    for _ in range(10):                      # point fixe : plus de traiteePar nouvelle
        owlrl.DeductiveClosure(owlrl.OWLRL_Semantics).expand(g)
        avant = sum(1 for _ in g.triples((None, TP, None)))
        g.update(RULE_R1)
        g.update(RULE_R2)
        if sum(1 for _ in g.triples((None, TP, None))) == avant:
            break
    for t in list(g.triples((None, OWL.sameAs, None))):
        if t[0] == t[2]:
            g.remove(t)                      # eq-ref : s sameAs s (bruit)
    for t in sameas:
        g.add(t)                             # les 10 liaisons assertées
    return g


def reason(g):
    g_inf = copy.deepcopy(g)
    infer(g_inf)
    g_inf.serialize(destination=INF_TTL_PATH, format="turtle", encoding="utf-8")
    print(f"[RAISONNEMENT] recolte_infere.ttl ({os.path.getsize(INF_TTL_PATH)} octets)")
    return g_inf


ASK_CARTE = PREFIX + 'ASK { ?a rec:aCarteFellah "true"^^xsd:boolean ; ' \
                      'rec:aCarteFellah "false"^^xsd:boolean }'
ASK_ORG = PREFIX + "ASK { ?o a rec:CCLS ; a rec:DSA }"
ASK_ORG_AGD = PREFIX + "ASK { ?o a rec:AGRODRIVE ; a rec:DSA }"


# -----------------------------------------------------------------------------
# 4. Test T1 : inférences attendues + cohérence
# -----------------------------------------------------------------------------
def test_T1(g, g_inf):
    print("\n" + "=" * 70)
    print("TEST T1 — Inférences attendues + cohérence du graphe normal")
    print("=" * 70)
    checks = [
        ("SCÉNARIO 1 : demande1 machineCompatibleSuggeree moissonneuse1 (INFÉRÉE par la chaîne —"
         " aucune assertion)",
         (rec("demande1"), rec("machineCompatibleSuggeree"), rec("moissonneuse1")) in g_inf
         and (rec("demande1"), rec("machineCompatibleSuggeree"), rec("moissonneuse1")) not in g),
        ("SCÉNARIO 2 : declaration1 SANS machine suggérée (la table compatibleAvec ne couvre"
         " que les cultures des demandes)",
         next(g_inf.objects(rec("declaration1"), rec("machineCompatibleSuggeree")), None) is None),
        ("SCÉNARIO 1 : karim aCarteFellah = vrai (asserté) et demande1 faitePar karim",
         (rec("karim"), rec("aCarteFellah"), Literal(True, datatype=XSD.boolean)) in g),
        ("SCÉNARIO 1 : demande1 traiteePar CCLS_Tebessa (INFÉRÉE : parcelle → commune →"
         " wilaya ← CCLS ; aucune assertion) et PAS la DSA",
         (rec("demande1"), rec("traiteePar"), rec("CCLS_Tebessa")) in g_inf
         and (rec("demande1"), rec("traiteePar"), None) not in g
         and (rec("demande1"), rec("traiteePar"), rec("DSA_Tebessa")) not in g_inf),
        ("SCÉNARIO 2 : yamina aCarteFellah = faux ; declaration1 traiteePar DSA_Tebessa"
         " (INFÉRÉE par la wilaya) et PAS la CCLS",
         (rec("yamina"), rec("aCarteFellah"), Literal(False, datatype=XSD.boolean)) in g
         and (rec("declaration1"), rec("traiteePar"), rec("DSA_Tebessa")) in g_inf
         and (rec("declaration1"), rec("traiteePar"), None) not in g
         and (rec("declaration1"), rec("traiteePar"), rec("CCLS_Tebessa")) not in g_inf),
        ("La couverture : CCLS_Tebessa couvreWilaya Tébessa (code 12)",
         (rec("CCLS_Tebessa"), rec("couvreWilaya"), rec("Tebessa")) in g),
        ("mb_01 rdf:type Machine (MoissonneuseBatteuse ⊑ Machine)",
         (rec("mb_01"), RDF.type, rec("Machine")) in g_inf),
        ("declar_B03 rdf:type OperationRecolte (DeclarationProduction ⊑ OperationRecolte)",
         (rec("declar_B03"), RDF.type, rec("OperationRecolte")) in g_inf),
        ("demande_A12 machineCompatibleSuggeree mb_01 (INFÉRÉE — blé dur → Claas Lexion 570)",
         (rec("demande_A12"), rec("machineCompatibleSuggeree"), rec("mb_01")) in g_inf),
        ("demande_G01 machineCompatibleSuggeree mb_04 (INFÉRÉE — triticale → New Holland CX6.80)",
         (rec("demande_G01"), rec("machineCompatibleSuggeree"), rec("mb_04")) in g_inf),
        ("karim aFait demande1 (inverse de faitePar)",
         (rec("karim"), rec("aFait"), rec("demande1")) in g_inf),
        ("Chaîne géographique du diagramme : parcelle1 situeeDans Bir El Ater,"
         " Bir El Ater dansWilaya Tébessa",
         (rec("parcelle1"), rec("situeeDans"), rec("BirElAter")) in g
         and (rec("BirElAter"), rec("dansWilaya"), rec("Tebessa")) in g),
        ("Contrainte ∀traiteePar.DSA : tout traiteur d'une déclaration est typé DSA"
         " (requête : aucune déclaration traitée par un non-DSA)",
         not bool(g_inf.query(PREFIX + "ASK { ?d a rec:DeclarationProduction ; rec:traiteePar ?o . "
                                        "FILTER NOT EXISTS { ?o a rec:DSA } }"))),
        ("Contrainte ∀faitePar : tout auteur de demande porte aCarteFellah = vrai"
         " (matérialisé par le raisonneur)",
         all((a, rec("aCarteFellah"), Literal(True, datatype=XSD.boolean)) in g_inf
             for d, a in g.subject_objects(rec("faitePar"))
             if (d, RDF.type, rec("DemandeMoisson")) in g)),
        ("Contrainte ∀faitePar : tout déclarant porte aCarteFellah = faux (matérialisé)",
         all((a, rec("aCarteFellah"), Literal(False, datatype=XSD.boolean)) in g_inf
             for d, a in g.subject_objects(rec("faitePar"))
             if (d, RDF.type, rec("DeclarationProduction")) in g)),
        ("AGRODRIVE traite demande_G01 (Medjana, Bordj Bou Arreridj) — le « ou »"
         " du diagramme, INFÉRÉE ; la CCLS y est REMPLACÉE par AGRODRIVE"
         " (règle 05/12 : un seul opérateur par wilaya)",
         (rec("demande_G01"), rec("traiteePar"), rec("Agrodrive")) in g_inf
         and (rec("demande_G01"), rec("traiteePar"), rec("CCLS_Bordj")) not in g_inf
         and next(g.objects(rec("CCLS_Bordj"), rec("nomOrganisme")), None) is None),
        ("Référence de suivi REQ-2026-0001 sur demande1 (champ du workflow réel)",
         (rec("demande1"), rec("referenceSuivi"), Literal("REQ-2026-0001")) in g),
        ("ABox RICHE : 1900 individus — 58 wilayas, 1541 communes, 30 "
         "agriculteurs, 40 parcelles, 40 cultures, 18 machines, 95 organismes"
         " (36 CCLS + 58 DSA + AGRODRIVE), 40 opérations",
         len(list(g.subjects(RDF.type, rec("Wilaya")))) == 58
         and len(list(g.subjects(RDF.type, rec("CCLS")))) == 36
         and len(list(g.subjects(RDF.type, rec("DSA")))) == 58
         and len(list(g.subjects(RDF.type, rec("Commune")))) == 1541
         and len(list(g.subjects(RDF.type, rec("Agriculteur")))) == 30
         and len(list(g.subjects(RDF.type, rec("Parcelle")))) == 40
         and len(list(g.subjects(RDF.type, rec("DemandeMoisson")))) == 20
         and len(list(g.subjects(RDF.type, rec("DeclarationProduction")))) == 20),
        ("Cartes RECENSÉES : 16 instances de Carte — une par titulaire"
         " (aCarteFellah = vrai), AUCUNE pour les 14 non-titulaires",
         len(list(g.subjects(RDF.type, rec("Carte")))) == 16
         and len(list(g.subjects(RDF.type, rec("Carte")))) == len(
             list(g.subjects(rec("possedeCarte"), None))),
         ),
        ("Cartes : chaque titulaire possedeCarte SA carte (karim → carte_karim,"
         " numeroCarte CF-12-2024-karim) et l'inverse estPorteePar est INFÉRÉE",
         (rec("karim"), rec("possedeCarte"), rec("carte_karim")) in g
         and (rec("carte_karim"), rec("estPorteePar"), rec("karim")) in g_inf
         and (rec("carte_karim"), rec("numeroCarte"), Literal("CF-12-2024-karim")) in g),
        ("Cartes : yamina (non-titulaire) ne possède AUCUNE carte",
         next(g.objects(rec("yamina"), rec("possedeCarte")), None) is None),
        ("CONTRÔLE de recensement : la requête de vérification retrouve la"
         " carte de karim par son numéro (mêmes nom/prénom que le formulaire)",
         len(list(g_inf.query(VERIF_CARTES_OK % "CF-12-2024-karim"))) == 1),
        ("CONTRÔLE d'unicité : AUCUN numeroCarte recensé en double (titre"
         " unique — requête VERIF_CARTES_DUP vide)",
         len(list(g_inf.query(VERIF_CARTES_DUP))) == 0),
        ("Les 40 opérations ont TOUTES un organisme inféré par les règles R1/R2"
         " (couverture : DSA par wilaya + CCLS partout + AGRODRIVE sur 22 wilayas)",
         all(next(g_inf.objects(d, rec("traiteePar")), None) is not None
             for d in list(g.subjects(RDF.type, rec("DemandeMoisson")))
             + list(g.subjects(RDF.type, rec("DeclarationProduction"))))),
        ("COUVERTURE NATIONALE conforme (règle 05/12) : CHACUNE des 58 wilayas"
         " a sa DSA et EXACTEMENT UN opérateur de moisson — SA CCLS (36 wilayas)"
         " OU AGRODRIVE (22 wilayas), JAMAIS les deux",
         all(
             any((o, rec("couvreWilaya"), w) in g for o in g.subjects(RDF.type, rec("DSA")))
             and (any((o, rec("couvreWilaya"), w) in g for o in g.subjects(RDF.type, rec("CCLS")))
                  .__xor__((rec("Agrodrive"), rec("couvreWilaya"), w) in g))
             for w in g.subjects(RDF.type, rec("Wilaya")))
         and len(set(g_inf.objects(rec("Agrodrive"), rec("couvreWilaya")))) == 22
         and len(list(g.subjects(RDF.type, rec("CCLS")))) == 36),
        ("GPS OBLIGATOIRE : les 40 parcelles portent TOUTES latitude ET "
         "longitude [1..1] (axiome minCardinality + SHACL ParcelleShape)",
         all(next(g_inf.objects(p, rec("latitude")), None) is not None
             and next(g_inf.objects(p, rec("longitude")), None) is not None
             for p in g.subjects(RDF.type, rec("Parcelle")))),
        ("Les 20 demandes ont TOUTES AU MOINS UNE machine compatible suggérée "
         "(19 en ont DEUX — la chaîne infère TOUTES les machines compatibles ; "
         "l'admin choisit via machineAffectee) ; les 20 déclarations AUCUNE",
         all(next(g_inf.objects(d, rec("machineCompatibleSuggeree")), None) is not None
             for d in g.subjects(RDF.type, rec("DemandeMoisson")))
         and all(next(g_inf.objects(d, rec("machineCompatibleSuggeree")), None) is None
                 for d in g.subjects(RDF.type, rec("DeclarationProduction")))),
        ("PLUSIEURS machines suggérées : demande_A12 → mb_01 + mb_06 (deux "
         "suggestions inférées, choix laissé à l'administrateur)",
         {(rec("demande_A12"), rec("machineCompatibleSuggeree"), rec("mb_01")),
          (rec("demande_A12"), rec("machineCompatibleSuggeree"), rec("mb_06"))}
         <= set(g_inf.triples((rec("demande_A12"), rec("machineCompatibleSuggeree"), None)))),
        ("Le « ou AGRODRIVE » (règle 05/12) : les demandes des 22 wilayas"
         " AGRODRIVE sont traitées par AGRODRIVE SEUL (la CCLS locale est"
         " RETIRÉE — un seul opérateur par wilaya). Exemples : Batna"
         " (demande_N02), Bordj (demande_G01) et l'EXTENSION Sétif"
         " (demande_A12, Aïn Arnat) — Tébessa reste « CCLS seule » "
         "(scénario 1 : demande1 → CCLS Tébessa uniquement)",
         (rec("demande_N02"), rec("traiteePar"), rec("Agrodrive")) in g_inf
         and next((t for t in g_inf.objects(rec("demande_N02"), rec("traiteePar"))
                   if (t, RDF.type, rec("CCLS")) in g_inf), None) is None
         and (rec("demande_G01"), rec("traiteePar"), rec("Agrodrive")) in g_inf
         and next((t for t in g_inf.objects(rec("demande_G01"), rec("traiteePar"))
                   if (t, RDF.type, rec("CCLS")) in g_inf), None) is None
         and (rec("demande_A12"), rec("traiteePar"), rec("Agrodrive")) in g_inf
         and next((t for t in g_inf.objects(rec("demande_A12"), rec("traiteePar"))
                   if (t, RDF.type, rec("CCLS")) in g_inf), None) is None
         and (rec("demande1"), rec("traiteePar"), rec("CCLS_Tebessa")) in g_inf
         and (rec("demande1"), rec("traiteePar"), rec("Agrodrive")) not in g_inf),
        ("STADES des DEUX canaux (révision 05/12) : les 40 opérations — 20 "
         "demandes ET 20 déclarations — portent TOUTES un stadeMaturite de "
         "l'énumération {laiteux, pateux, complet, pretRecolte} (le formulaire "
         "n°2 collecte désormais le champ : condition de la conversion "
         "déclaration → demande)",
         all(next(g_inf.objects(d, rec("stadeMaturite")), None)
             in [Literal(v) for v in STADES_VALEURS]
             for d in list(g.subjects(RDF.type, rec("DemandeMoisson")))
             + list(g.subjects(RDF.type, rec("DeclarationProduction"))))),
        ("SCÉNARIO 2 CONVERTISSABLE : declaration1 (yamina, non-titulaire) "
         "porte son stade « complet » — l'admin peut lui attribuer une carte "
         "fellah (back-office) : sa déclaration deviendra une demande",
         (rec("declaration1"), rec("stadeMaturite"), Literal("complet")) in g),
        ("DÉCISIONS ADMIN ASSERTÉES (révision « requêtes » 05/12) : chaque "
         "demande « traitée » (6) porte UNE machineAffectee et chaque dossier "
         "« rejetée » (3) son motifRejet ; « en attente »/« en cours » et les "
         "déclarations restent SANS décision",
         all(next(g_inf.objects(d, rec("machineAffectee")), None) is not None
             for d, s in ((d, str(next(g.objects(d, rec("statutTraitement")))))
                          for d in g.subjects(RDF.type, rec("DemandeMoisson")))
             if s == "traitée")
         and all(next(g.objects(d, rec("machineAffectee")), None) is None
                 for d, s in ((d, str(next(g.objects(d, rec("statutTraitement")))))
                              for d in g.subjects(RDF.type, rec("DemandeMoisson")))
                 if s != "traitée")
         and all(next(g.objects(o, rec("motifRejet")), None) is not None
                 for o in g.subjects(RDF.type, rec("OperationRecolte"))
                 if str(next(g.objects(o, rec("statutTraitement")))) == "rejetée")),
        ("machineAffectee TOUJOURS parmi les machines suggérées (le choix de "
         "l'admin est restreint aux compatibles INFÉRÉES — back-office)",
         all((d, rec("machineCompatibleSuggeree"), m) in g_inf
             for d, m in g_inf.subject_objects(rec("machineAffectee")))),
        ("RÈGLE « PARC » (révision du 06/12) : TOUTE machine (18) est "
         "compatible avec AU MOINS une culture (axiome Machine ⊑ "
         "∃compatibleAvec.Culture — SHACL ParcMachineShape + garde du "
         "back-office), les suggestions restent MOISSONNEUSES-SEULES (la "
         "chaîne ne suit que la sous-propriété moissonCompatibleAvec)",
         all(next(g_inf.objects(m, rec("compatibleAvec")), None) is not None
             for m in g_inf.subjects(RDF.type, rec("Machine")))
         and not any((m, rec("machineCompatibleSuggeree"), None) in g_inf
                     for m in g_inf.subjects(RDF.type, rec("Machine"))
                     if (m, RDF.type, rec("MoissonneuseBatteuse")) not in g_inf)),
        ("RÈGLE « AFFECTATION UNIQUE » (révision du 06/12) : une machine "
         "n'est affectée qu'à AU PLUS UN dossier — UN SEUL agriculteur à la "
         "fois (machineAffectee INVERSE-FONCTIONNELLE + SHACL "
         "AffectationUniqueShape + garde /admin/decision ; "
         "l'ADMINISTRATEUR reprend la machine via rec:machineReprise — "
         "décision back-office)",
         all(sum(1 for _ in g_inf.subjects(rec("machineAffectee"), m)) <= 1
             for m in g_inf.subjects(RDF.type, rec("Machine")))),
        ("Graphe COHÉRENT (ASK carte vrai∧faux = faux)",
         not bool(g_inf.query(ASK_CARTE))),
        ("Graphe COHÉRENT (ASK organisme CCLS∧DSA = faux ; AGRODRIVE∧DSA = faux)",
         not bool(g_inf.query(ASK_ORG)) and not bool(g_inf.query(ASK_ORG_AGD))),
    ]
    ok = True
    for desc, res in checks:
        ok = ok and res
        print(f"  [{'OK' if res else 'KO'}] {desc}")
    print(f"  -> T1 : {'REUSSI' if ok else 'ECHEC'}")
    return ok


# -----------------------------------------------------------------------------
# 5. Test T2 : les QUATRE conflits métier du diagramme cible
# -----------------------------------------------------------------------------
def test_T2(g):
    print("\n" + "=" * 70)
    print("TEST T2 — Les QUATRE conflits métier (règles ∀ du diagramme cible)")
    print("=" * 70)
    # (a) Un demandeur (carte = vrai) DÉCLARE : le filler hasValue faux est
    #     matérialisé par le raisonneur → vrai ∧ faux = clash.
    ga = copy.deepcopy(g)
    ga.add((rec("declar_BAD"), RDF.type, rec("DeclarationProduction")))
    ga.add((rec("declar_BAD"), rec("faitePar"), rec("karim")))
    infer(ga)
    conflit_a = bool(ga.query(ASK_CARTE))
    print(f"  (a) karim (demandeur, carte=vrai) déclare : ASK carte vrai∧faux = {conflit_a}")

    # (b) Une déclarante (carte = faux) fait une DEMANDE : filler vrai matérialisé.
    gb = copy.deepcopy(g)
    gb.add((rec("demande_BAD"), RDF.type, rec("DemandeMoisson")))
    gb.add((rec("demande_BAD"), rec("faitePar"), rec("yamina")))
    infer(gb)
    conflit_b = bool(gb.query(ASK_CARTE))
    print(f"  (b) yamina (déclarante, carte=faux) demande : ASK carte vrai∧faux = {conflit_b}")

    # (c) Une déclaration traitée par une CCLS : ∀traiteePar.DSA matérialise
    #     le typage DSA sur la CCLS → CCLS ∧ DSA (AllDisjointClasses).
    gc = copy.deepcopy(g)
    gc.add((rec("declar_BAD2"), RDF.type, rec("DeclarationProduction")))
    gc.add((rec("declar_BAD2"), rec("traiteePar"), rec("CCLS_Tebessa")))
    infer(gc)
    conflit_c = bool(gc.query(ASK_ORG))
    print(f"  (c) déclaration traitée par CCLS Tébessa : ASK organisme CCLS∧DSA = {conflit_c}")

    # (d) Une demande traitée par une DSA : le filler unionOf (CCLS ⊔ AGRODRIVE)
    #     n'est pas matérialisé par owlrl (profil RL) — la violation est détectée
    #     par requête structurée sur le graphe inféré et serait signalée par
    #     HermiT (profil DL complet).
    gd = copy.deepcopy(g)
    gd.add((rec("demande_BAD2"), RDF.type, rec("DemandeMoisson")))
    gd.add((rec("demande_BAD2"), rec("traiteePar"), rec("DSA_Setif")))
    infer(gd)
    conflit_d = bool(gd.query(PREFIX + "ASK { ?d a rec:DemandeMoisson ; rec:traiteePar ?o . "
                                       "?o a rec:DSA }"))
    print(f"  (d) demande traitée par DSA Sétif : requête « demande traitée par DSA » = {conflit_d}")

    # (e) Garde-fou : une 2e demande du même demandeur ne crée AUCUN conflit.
    ge = copy.deepcopy(g)
    ge.add((rec("demande_2"), RDF.type, rec("DemandeMoisson")))
    ge.add((rec("demande_2"), rec("faitePar"), rec("karim")))
    infer(ge)
    faux_positif = bool(ge.query(ASK_CARTE))
    print(f"  (e) 2e demande de karim : ASK conflit = {faux_positif} (attendu : False)")

    # (f) Carte fellah : une carte recensée attribuée à yamina
    #     (non-titulaire, aCarteFellah = faux) → la contrainte (3b)
    #     « non-titulaire ⊑ ¬∃possedeCarte » est violée : la garde SPARQL
    #     détecte le titulaire portant une carte sans être titulaire.
    gf = copy.deepcopy(g)
    gf.add((rec("yamina"), rec("possedeCarte"), rec("carte_karim")))
    infer(gf)
    conflit_f = bool(gf.query(PREFIX + 'ASK { ?a rec:aCarteFellah "false"^^xsd:boolean ; '
                                      'rec:possedeCarte ?c . ?c a rec:Carte }'))
    print(f"  (f) carte recensée donnée à yamina (non-titulaire) : garde "
          f"non-titulaire-avec-carte = {conflit_f}")

    # (g) numéro de carte recensé en DOUBLE (une 2e carte avec le
    #     numéro de karim) : la garde d'unicité du titre le détecte.
    gg = copy.deepcopy(g)
    gg.add((rec("carte_DOUBLON"), RDF.type, rec("Carte")))
    gg.add((rec("carte_DOUBLON"), rec("numeroCarte"), Literal("CF-12-2024-karim")))
    infer(gg)
    conflit_g = len(list(gg.query(VERIF_CARTES_DUP))) > 0
    print(f"  (g) 2e carte avec le numéro de karim : garde doublon = {conflit_g}")

    ok = (conflit_a and conflit_b and conflit_c and conflit_d
          and not faux_positif and conflit_f and conflit_g)
    print(f"  -> T2 : {'REUSSI (6 conflits détectés, 0 faux positif)' if ok else 'ECHEC'}")
    return ok


# -----------------------------------------------------------------------------
# 6. Test T3 : monde ouvert + SHACL
# -----------------------------------------------------------------------------
GARDE_ATTRIBUT = PREFIX + "ASK { ?a a rec:Agriculteur . FILTER NOT EXISTS { ?a rec:aCarteFellah ?v } }"


def _shacl(graph):
    try:
        import pyshacl
    except ImportError:
        return None
    from rdflib import Graph as G
    shapes = G().parse(os.path.join(HERE, "recolte-shapes.ttl"), format="turtle")
    conforms, _, _ = pyshacl.validate(graph, shacl_graph=shapes, inference="none")
    return conforms


def test_T3(g):
    print("\n" + "=" * 70)
    print("TEST T3 — Monde ouvert + complétude SHACL")
    print("=" * 70)
    from rdflib import Literal as L
    g3 = copy.deepcopy(g)
    x = rec("agri_X")
    g3.add((x, RDF.type, rec("Agriculteur")))
    g3.add((x, rec("nom"), L("X")))
    # OWL (monde ouvert) : aucune inférence sur le champ absent.
    infer(g3)
    pas_de_valeur = next(g3.objects(x, rec("aCarteFellah")), None) is None
    conflit = not bool(g3.query(ASK_CARTE))
    garde_x = bool(g3.query(GARDE_ATTRIBUT))
    garde_normal = bool(g.query(GARDE_ATTRIBUT))
    shacl_normal = _shacl(g)
    shacl_x = _shacl(g3)
    print(f"  OWL monde ouvert : aucun aCarteFellah déduit pour agri_X : {pas_de_valeur}"
          f" ; aucun conflit : {conflit}")
    print(f"  Garde SPARQL détecte agri_X : {garde_x} (faux positif sur graphe normal : {garde_normal})")
    print(f"  SHACL conforme (normal / avec agri_X sans champ) : {shacl_normal} / {shacl_x}"
          f"  (None = pyshacl absent)")
    ok = pas_de_valeur and conflit and garde_x and not garde_normal
    if shacl_x is not None:
        ok = ok and (shacl_x is False) and (shacl_normal is True)
    print(f"  -> T3 : {'REUSSI' if ok else 'ECHEC'}")
    return ok


# -----------------------------------------------------------------------------
# 7. Requêtes de compétence Q1–Q52 (fichiers queries/*.rq)
# -----------------------------------------------------------------------------
FEDEREES = {"Q5", "Q35", "Q36", "Q55", "Q56"}   # tolérées hors ligne (services distants)
EXPECTED = {
    "Q1": "20 demandes (UNE ligne par demande) : qui, wilaya, surface + "
           "LISTE des machines compatibles (GROUP_CONCAT) — corrigé doublons 06/12",
    "Q2": "20 déclarations d'agriculteurs SANS carte fellah (canal n°2)",
    "Q3": "12 parcelles blé dur avec commune et wilaya (chaîne spatiale)",
    "Q4": "28 correspondances skos (6+3 DBpedia, 11+3 AGROVOC, 2+2 Wikidata, 1 related)",
    "Q5": "requête fédérée Wikidata : libellé FR de la « récolte »",
    "Q6": "production ESTIMÉE par wilaya (SUM/COUNT) — les DEUX canaux "
          "depuis la révision du 07/12 (quantiteEstimeeQx sur "
          "OperationRecolte) — 10 wilayas",
    "Q7": "machines SUGGÉRÉES par opération : 20 lignes, LISTE des machines "
           "par opération (GROUP_CONCAT — les déclarations n'en reçoivent pas)",
    "Q8": "organisme INFÉRÉ par canal : CCLS/AGRODRIVE pour les demandes (demande_G01 : AGRODRIVE seul, CCLS retirée — règle un opérateur/wilaya), DSA pour les déclarations",
    "Q9": "charge par organisme : nb dossiers + surface totale",
    "Q10": "répartition des 40 opérations par statut de traitement (4 statuts)",
    "Q11": "demandes par stade de maturité (laiteux/pateux/complet/pretRecolte)",
    "Q12": "surface par culture (les 5 espèces du formulaire)",
    "Q13": "flotte : machine ↔ culture adaptée ↔ nb d'allocations inférées",
    "Q14": "les 40 parcelles géolocalisées (GPS OBLIGATOIRE) avec commune et wilaya",
    "Q15": "bilan par agriculteur : carte, nb démarches, surface, références",
    "Q16": "opérations par wilaya (COUNT sur la chaîne spatiale) — 10 wilayas",
    "Q17": "superficie MAX par wilaya (agrégat MAX + COUNT)",
    "Q18": "agriculteurs ayant déposé PLUSIEURS démarches (HAVING >= 2, GROUP_CONCAT)",
    "Q19": "parcelles SANS coordonnées GPS (FILTER NOT EXISTS) — contrôle de qualité : VIDE car le GPS est désormais OBLIGATOIRE [1..1]",
    "Q20": "machines jamais suggérées (NOT EXISTS sur machineCompatibleSuggeree) — tracteurs, presses…",
    "Q21": "opérations de juin–juillet 2026 (FILTER sur la date) — tri chronologique",
    "Q22": "opérations > 100 quintaux (FILTER numérique) avec commune et "
           "wilaya — les DEUX canaux depuis la révision du 07/12",
    "Q23": "le « ou AGRODRIVE » : dossiers traités par AGRODRIVE seul dans les "
           "18 wilayas actives (sur 22 couvertes — CCLS retirée)",
    "Q24": "flotte : nb de cultures compatibles + suggestions par moissonneuse",
    "Q25": "répartition des 30 agriculteurs selon la carte fellah (GROUP BY booléen)",
    "Q26": "demandes avec DEUX moissonneuses compatibles suggérées (HAVING >= 2)",
    "Q27": "références de suivi par préfixe REQ-/DECL- (workflow réel, MIN/MAX)",
    "Q28": "bilan par espèce : nb parcelles + surface travaillée (SUM)",
    "Q29": "CONTRÔLE DE COHÉRENCE (doit rester VIDE) : agriculteur dans les deux canaux",
    "Q30": "CONTRÔLE DE COMPLÉTUDE (doit rester VIDE) : opération sans organisme inféré",
    "Q31": "top 5 des plus grandes superficies (ORDER BY DESC + LIMIT)",
    "Q32": "CARTES FELLAH RECENSÉES : numéro, titulaire, nom/prénom, "
           "date de délivrance + AUCUN doublon (titre unique)",
    "Q33": "INVENTAIRE des correspondances externes par source et type "
           "(skos + owl:sameAs + rdfs:seeAlso) : 40 liaisons conceptuelles "
           "vérifiées (les 1 277 sameAs wilayas/communes vivent dans "
           "recolte-alignements.ttl, chargé par l'endpoint)",
    "Q34": "correspondances AGROVOC (FAO) : 11 exactMatch + 3 closeMatch "
           "avec libellés du concept local",
    "Q35": "requête FÉDÉRÉE AGROVOC : libellés FR/EN des concepts FAO "
           "alignés (SERVICE agrovoc.fao.org — repli hors ligne documenté)",
    "Q36": "requête FÉDÉRÉE Wikidata : libellés FR des 10 wilayas alignées "
           "par owl:sameAs (SERVICE query.wikidata.org — repli hors ligne)",
    # --- révision « requêtes » du 05/12 : Q37–Q52 (16 nouvelles) ---
    "Q37": "MACHINES DISPONIBLES (parc actif, hors retirées) : type, CULTURES "
           "compatibles (espèces, GROUP_CONCAT), nb de cultures individuelles "
           "et nb d'affectations (≤ 1 par machine : un seul agriculteur à la "
           "fois — révision parc)",
    "Q38": "MACHINE AFFECTÉE PAR PERSONNE : décision admin (rec:machineAffectee) "
           "par agriculteur, avec référence, statut et date",
    "Q39": "AGRICULTEURS SANS CARTE (canal n°2) : téléphone, nb de déclarations "
           "et quantité totale déclarée",
    "Q40": "AGRICULTEURS AVEC CARTE (titulaires) : numéro, date de délivrance "
           "et nb de demandes déposées",
    "Q41": "MACHINES DISPONIBLES JAMAIS AFFECTÉES (libres — NOT EXISTS)",
    "Q42": "DOSSIERS REJETÉS avec motif obligatoire (rec:motifRejet) + canal "
           "et organisme traitant",
    "Q43": "STATUTS PAR CANAL : répartition croisée demande/déclaration × "
           "statut du workflow (COUNT + SUM)",
    "Q44": "DÉCLARATIONS par stade de maturité (miroir de Q11 pour le canal "
           "n°2 — révision 05/12 : le formulaire n°2 collecte le champ)",
    "Q45": "TRAVAIL RÉALISÉ par machine affectée : dossiers, surface totale "
           "(SUM), première/dernière date (MIN/MAX)",
    "Q46": "AGRICULTEURS PRÉSENTS DANS PLUSIEURS WILAYAS (COUNT DISTINCT + "
           "HAVING + GROUP_CONCAT) : leurs dossiers relèvent d'organismes "
           "différents selon la parcelle",
    "Q47": "COMMUNES avec PLUSIEURS parcelles (GROUP BY + HAVING >= 2)",
    "Q48": "WILAYAS SANS AUCUNE OPÉRATION recensée (couverture non exploitée, "
           "NOT EXISTS) — la plupart des 58 wilayas",
    "Q49": "CALENDRIER DE CAMPAGNE : opérations par mois (MONTH, COUNT, SUM)",
    "Q50": "BILAN WORKFLOW COMPLET par dossier : référence, canal, "
           "agriculteur, wilaya, statut, organisme INFÉRÉ, machine affectée",
    "Q51": "TOP 5 machines par nombre d'affectations (ORDER BY DESC + LIMIT) — "
           "une machine n'est affectée qu'à AU PLUS un dossier (révision parc)",
    "Q52": "CONTRÔLE (VIDE sur l'ABox canonique) : aucune carte révoquée, "
           "déclaration convertie ni machine reprise — ces marqueurs vivent "
           "dans le graphe vivant recolte_web.ttl (back-office /admin, "
           "révision parc ; miroirés dans recolte.ttl/.owl mais absents de "
           "cette fermeture canonique)",
    # --- révision « ontologies externes » du 07/12 : Q53–Q56 (4 nouvelles) ---
    "Q53": "WIKIDATA (local) : couverture des organismes par wilaya AVEC "
           "l'entité Wikidata alignée (owl:sameAs, P31 = Q240601 vérifié) — "
           "l'identifiant externe projeté dans un tableau de bord métier",
    "Q54": "MULTI-SOURCES (local) : carte d'identité LOD des concepts "
           "instanciés — chaque culture/machine avec SES correspondances "
           "AGROVOC (FAO) et DBpedia",
    "Q55": "requête FÉDÉRÉE Wikidata (COMMUNES) : entités alignées "
           "(P31 = Q2989398 vérifié) + libellé ARABE officiel "
           "(SERVICE query.wikidata.org — repli hors ligne documenté)",
    "Q56": "requête FÉDÉRÉE DBpedia (machines) : fiche encyclopédique FR "
           "des types de machines alignés — libellé + résumé "
           "(SERVICE dbpedia.org/sparql — repli hors ligne documenté)",
}


def run_queries(g_inf):
    print("\n" + "=" * 70)
    print("REQUÊTES DE COMPÉTENCE (Q1–Q52, sur le graphe inféré)")
    print("=" * 70)
    bilan = {}
    for i in range(1, 57):
        qid = f"Q{i}"
        path = os.path.join(QUERIES_DIR, qid + ".rq")
        query = open(path, encoding="utf-8").read()
        print(f"\n--- {qid} ---  ({EXPECTED.get(qid, '')})")
        if qid in FEDEREES:
            try:
                qres = g_inf.query(query)
                rows = [tuple(str(x) for x in row) for row in qres]
                for r in rows:
                    print("  " + " | ".join(r))
                bilan[qid] = len(rows) > 0
            except Exception as e:
                print(f"  {qid} non exécutée (hors ligne / timeout) : {e}")
                bilan[qid] = True  # fédérée : tolérée hors ligne
            continue
        try:
            qres = g_inf.query(query)
            rows = [tuple(str(x) for x in row) for row in qres]
            for r in rows[:12]:
                print("  " + " | ".join(r))
            if len(rows) > 12:
                print(f"  … ({len(rows)} lignes au total)")
            bilan[qid] = len(rows)
        except Exception as e:
            print(f"  ERREUR : {e}")
            bilan[qid] = -1
    return bilan


def main():
    print("=" * 70)
    print("PROJET ONTOLOGIE « RÉCOLTE » — build_and_run.py (Carte + Web sémantique)")
    print("M2 SII — Ontologies et Web Sémantique — Mme AIT YAKOUB")
    print("Auteurs : Aziz AMAYAS, Hamza MELISSA")
    print("=" * 70)
    g = build_ontology()
    print(f"[BUILD] Ontologie assertée construite : {len(g)} triplets.")
    n_ind = len({s for s, o in g.subject_objects(RDF.type)
                 if str(s).startswith(REC_NS) and str(o).startswith(REC_NS)})
    print(f"[BUILD] ABox riche : {n_ind} individus.")
    export_ontology(g)
    g_inf = reason(g)

    t1 = test_T1(g, g_inf)
    t2 = test_T2(g)
    t3 = test_T3(g)
    bilan = run_queries(g_inf)
    print("\nBILAN DES REQUÊTES :", ", ".join(f"{k}={v}" for k, v in bilan.items()))
    print("\nBILAN FINAL : T1=" + ("REUSSI" if t1 else "ECHEC")
          + " | T2=" + ("REUSSI" if t2 else "ECHEC")
          + " | T3=" + ("REUSSI" if t3 else "ECHEC"))
    return 0 if (t1 and t2 and t3) else 1


if __name__ == "__main__":
    sys.exit(main())
