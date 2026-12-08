# RAPPORT — Partie 01 : Création de l'ontologie « Récolte »

**Module :** Ontologies et Web Sémantique — M2 SII
**Enseignante :** Mme AIT YAKOUB
**Auteurs :** Aziz AMAYAS & Hamza MELISSA
**Année :** 2026
**Version de l'ontologie :** 3.2 — **correspondances externes vérifiées**
(AGROVOC, Wikidata, DBpedia — 40 liaisons conceptuelles + 1 277 `owl:sameAs` Wikidata
(58 wilayas, 1 219 communes — voir `CORRESPONDANCES-EXTERNES.md` §2.4 et
`recolte-alignements.ttl`) sur la
base 3.1 — **classe `Carte`** (carte fellah recensée dans l'ABox : le numéro saisi au
formulaire n°1 est vérifié par le raisonneur), elle-même sur la base 3.0
**alignée sur le diagramme cible de l'équipe**
(`ontologie-recolte-diagramme-et-scenarios.html`) : champ **`aCarteFellah : boolean [1..1]`**
sur l'agriculteur, règles **∀faitePar** par canal, organismes de traitement par canal
(**CCLS/AGRODRIVE** pour les demandes, **DSA** — nouvelle classe — pour les déclarations),
géographie **`situeeDans` → `dansWilaya`**, stades **laiteux/pateux/complet/pretRecolte**
(collectés par les DEUX formulaires depuis la révision du 05/12 — condition de la
conversion déclaration→demande), statuts français. **ABox riche : 1900 individus** (58 wilayas, 1541 communes — les 1541 communes
officielles d'Algérie, données hassad.dz : 25 communes latines du diagramme cible
+ 1516 communes au nom arabe officiel, 30 agriculteurs,
**16 cartes fellah recensées**, 40 parcelles (**toutes géolocalisées — GPS obligatoire [1..1]**), 18 machines, 95 organismes (58 DSA + 36 CCLS + AGRODRIVE sur 22 wilayas — règle « un seul opérateur par wilaya »), 40 opérations — dont
les **deux scénarios du diagramme**, karim/demande1 et yamina/declaration1 à Tébessa ; chaque demande porte sa quantité estimée depuis la révision du 07/12 — demande1 : 1120 qx de blé dur).
**56 requêtes de compétence** (dont Q32 : cartes recensées ; Q33–Q36 : correspondances
externes et requêtes fédérées ; Q37–Q52 : machines disponibles, machine affectée par
personne, avec/sans carte, workflow — révision du 05/12 ; **Q53–Q56 : ontologies
externes — révision du 07/12**).
27 classes, 15 relations, 22 attributs ; **8397 triplets assertés** (dont 40 correspondances externes conceptuelles, 25
commentaires métier ; s'ajoutent 1 277 `owl:sameAs` Wikidata vérifiés dans
`recolte-alignements.ttl`, chargés post-fermeture) → graphe inféré enrichi par le
raisonneur (matérialisation des fillers hasValue, chaîne d'allocation machine, subsomptions).

---

## 1. Spécification des besoins

Conformément à **METHONTOLOGY**, la spécification couvre les cinq aspects demandés.

### 1.1 Domaine de connaissance

La récolte des céréales en Algérie telle qu'encadrée par la plateforme **hassad.dz** : deux
formulaires réels — la **demande d'étude de la moisson** (n°1, طلب دراسة الحصاد) et la
**déclaration de production** (n°2, التصريح بالإنتاج, destinée aux non-titulaires de la carte
fellah). Le diagramme cible de l'équipe fixe la structure : `OperationRecolte` **abstraite**
(superficie, date, référence de suivi, statut), `DemandeMoisson` (stade de maturité :
**laiteux, pateux, complet, pretRecolte**), `DeclarationProduction` (quantité estimée en
quintaux — et le même stade de maturité depuis la révision du 05/12), `Agriculteur` (**aCarteFellah : boolean [1..1]**, nom, prénom, téléphone), `Parcelle`
(GPS optionnel), géographie **`situeeDans` (Parcelle→Commune) puis `dansWilaya`
(Commune→Wilaya)**, les 5 cultures du menu نوع المحصول, 5 catégories de machines et **trois
organismes** : CCLS, AGRODRIVE et **DSA** (Direction des services agricoles — les déclarations
lui sont adressées).

### 1.2 Objectif

Modéliser en OWL 2 DL les concepts, relations et **règles ∀ du diagramme** pour qu'un
raisonneur vérifie seul : (1) **∀faitePar** — une demande exige `aCarteFellah = vrai`, une
déclaration exige `aCarteFellah = faux` ; (1b) **la carte fellah est recensée** — le
`numeroCarte` saisi au formulaire n°1 doit correspondre à une instance de `Carte` de l'ABox,
portée par le titulaire dont les informations (nom, prénom, téléphone) sont exactement celles
du formulaire ; (2) **∀traiteePar** — une demande est traitée par
**CCLS ⊔ AGRODRIVE**, une déclaration par la **DSA** ; (3) **machineCompatibleSuggeree** est inférée de la
culture de la parcelle (chaîne de propriétés). Ensuite intégrer au Web sémantique : endpoint
SPARQL, formulaires validés en direct, alignements DBpedia/Wikidata.

### 1.3 Utilisateurs

Les services du ministère et les CCLS/DSA qui instruisent les dossiers ; les agriculteurs qui
remplissent les formulaires ; les applications tierces (SPARQL) ; le public académique du module.

### 1.4 Sources d'informations

Le **diagramme cible de l'équipe** (classes, attributs, cardinalités, règles ∀, deux scénarios),
les captures des formulaires hassad.dz (29/11/2026), l'ITGC (vocabulaire cultural) et
DBpedia/Wikidata pour les alignements.

### 1.5 Portée

**Inclus :** les deux formulaires ; les 5 cultures ; les acteurs et 3 types d'organismes ;
commune → wilaya ; 5 catégories de machines ; workflow (référence, statut) ; les règles ∀ et
la chaîne d'allocation. **Exclu :** logistique post-récolte, prix, météo, transformation.

### 1.6 Les quinze questions de compétence

| # | Question | Attendu (ABox) |
|---|---|---|
| Q1 (20 lignes) | Demandes avec les machines **inférées** : qui, wilaya (chemin parcelle→commune→wilaya), surface + **LISTE des machines suggérées** (GROUP_CONCAT — une ligne par demande, correctif doublons du 06/12) | 20 lignes |
| Q2 (20 lignes) | Déclarations des agriculteurs **sans carte** (`aCarteFellah = faux`) avec quantité et wilaya | 20 lignes |
| Q3 (12 lignes) | Parcelles de blé dur : commune et wilaya (chaîne spatiale) | 12 lignes |
| Q4 | Alignements DBpedia/Wikidata | 28 lignes |
| Q5 | Requête **fédérée** Wikidata : libellé FR de « récolte » | 1 ligne |
| Q6 | Production déclarée par wilaya (SUM + COUNT) | 10 wilayas |
| Q7 | Machines **inférées** par opération (culture + LISTE des machines, GROUP_CONCAT) | 20 lignes |
| Q8 | Organisme par canal : CCLS/AGRODRIVE (demandes), DSA (déclarations) | 40 lignes |
| Q9 | Charge par organisme : nb dossiers + surface totale | 12 organismes |
| Q10 | Répartition des opérations par statut du workflow | 4 statuts |
| Q11 | Demandes par stade de maturité (les 4 valeurs) | 4 stades |
| Q12 | Surface par culture (5 espèces) | 5 lignes |
| Q13 | Flotte : machine ↔ culture adaptée ↔ nb d'allocations inférées | 11 lignes |
| Q14 | Parcelles géolocalisées (GPS **obligatoire**) avec commune et wilaya | 40 lignes |
| Q15 | Bilan par agriculteur : carte, nb démarches, surface, références | 30 lignes |

### 1.7 Les règles ∀ du diagramme cible

| Règle | Axiome OWL |
|---|---|
| Demande → titulaires | `DemandeMoisson ⊑ ∀faitePar.(Agriculteur ⊓ aCarteFellah = vrai)` |
| Déclaration → non-titulaires | `DeclarationProduction ⊑ ∀faitePar.(Agriculteur ⊓ aCarteFellah = faux)` |
| Demande traitée par CCLS ou AGRODRIVE | `DemandeMoisson ⊑ ∀traiteePar.(CCLS ⊔ AGRODRIVE)` |
| Déclaration traitée par la DSA | `DeclarationProduction ⊑ ∀traiteePar.DSA` |

Les règles carte fellah sont **exécutables par owlrl** : le filler `hasValue` est matérialisé,
donc un agriculteur soumis aux deux canaux porte les deux littéraux d'un booléen
**fonctionnel [1..1]** → clash détecté par requête `ASK` (test T2). La règle DSA est
matérialisée par owlrl (le traiteur d'une déclaration est **typé DSA** — un CCLS utilisé sur
une déclaration devient `CCLS ∧ DSA`, classes disjointes) ; le filler `unionOf (CCLS ⊔
AGRODRIVE)` côté demande n'est pas matérialisé par owlrl (profil RL) — HermiT le vérifie.
`traiteePar` est **INFÉRÉE** (relation en pointillés du diagramme cible) par deux règles
SWRL-équivalentes (R1 : demande → CCLS/AGRODRIVE couvrant la wilaya de la parcelle ; R2 :
déclaration → DSA couvrant cette wilaya), exécutées après la fermeture OWL RL
(`build_and_run.infer`). Les axiomes ∀traiteePar restent des contraintes de **cohérence**
(une inférence par chaîne OWL pure serait incohérente : CCLS et DSA couvrent la
même wilaya pour des canaux différents, cf. §5.3).

---

## 2. Conceptualisation

### 2.1 Glossaire (extrait)

| Terme | Description |
|---|---|
| OperationRecolte | Racine **abstraite** : superficieHa [1..1], quantiteEstimeeQx [1..1] (révision 07/12 — les deux canaux), dateOperation [0..1], referenceSuivi [1..1], statutTraitement [1..1]. |
| DemandeMoisson | Formulaire n°1 : stadeMaturite ∈ {laiteux, pateux, complet, pretRecolte} [1..1] ; quantiteEstimeeQx collectée aussi (révision 07/12). |
| DeclarationProduction | Formulaire n°2 : stadeMaturite [1..1] (révision 05/12) ; quantiteEstimeeQx [1..1] — portée par OperationRecolte depuis la révision 07/12. |
| CarteRevoquee | Sous-classe de Carte (hasValue carteRevoquee = vrai, révision 05/12) : titre recensé mais NON valable après révocation par l'admin. |
| Agriculteur | nom [1..1], prenom [1..1], telephone [0..1], **aCarteFellah [1..1]**, possedeCarte [0..1]. |
| **Carte** | **numeroCarte [1..1]** (رقم البطاقة), dateDelivrance [0..1] ; portée par exactement un titulaire (estPorteePar) — **recensée dans l'ABox**, c'est elle que le raisonneur vérifie à la soumission d'une demande. |
| Parcelle | **latitude/longitude [1..1] — GPS OBLIGATOIRE** (révision : une parcelle sans localisation n'est pas soumissible ; axiome minCardinality + SHACL ParcelleShape) ; situeeDans [1..1] ; cultiveeEn [1..1]. |
| Commune / Wilaya | dansWilaya [1..1] ; codeWilaya. |
| DSA | Direction des services agricoles — traite les déclarations (nouvelle sous-classe d'Organisme). |
| machineCompatibleSuggeree | **INFÉRÉES (souvent PLUSIEURS — 2 par espèce)** par le raisonneur (chaîne `concerneParcelle ∘ cultiveeEn ∘ compatibleAvec⁻`) — jamais saisies : ce sont des SUGGESTIONS entre lesquelles l'ADMINISTRATEUR choisit (`machineAffectee`, décision assertée) ou qu'il refuse (rejet avec motif). |
| machineAffectee | Affectation définitive — **DÉCISION de l'administrateur**, ASSERTÉE (jamais inférée). |
| traiteePar | **INFÉRÉE** (règles R1/R2 : parcelle → commune → wilaya ← organisme du canal) ; ∀traiteePar = contrainte de cohérence. |
| stadeMaturite | Champ des formulaires n°1 ET n°2 (révision 05/12) : laiteux, pateux, complet, pretRecolte (SHACL). |
| carteRevoquee | Marqueur de révocation du titre (back-office admin, révision 05/12) : la carte reste recensée mais n'est plus valable. |
| declarationConvertie | Marqueur de conversion déclaration→demande (attribution d'une carte au déclarant, révision 05/12). |
| statutTraitement | Workflow : en attente, en cours, traitée, rejetée (SHACL). |

### 2.2 Hiérarchie et diagramme des relations

![Figure 1](sortie/01_hierarchie_classes.png)

**Figure 1.** Hiérarchie racinée par `owl:Thing` — `OperationRecolte` **abstraite**
(⊑ `DemandeMoisson ⊔ DeclarationProduction`, décomposition exhaustive), 5 cultures et
5 catégories de machines disjointes, **CCLS/AGRODRIVE/DSA** disjointes.

![Figure 2](sortie/02_tbox_relations.png)

**Figure 2.** Relations binaires : `faitePar` [F] ⇄ `aFait`, `concerneParcelle` [F] ⇄
`concerneePar`, `cultiveeEn` [F] ⇄ `estCultiveeSur`, **`situeeDans` [F] (Parcelle→Commune)**,
**`dansWilaya` [F] (Commune→Wilaya)**, `couvreWilaya` (Organisme→Wilaya), `traiteePar`
(INFÉRÉE par R1/R2, contrainte ∀traiteePar), **`machineCompatibleSuggeree` (INFÉRÉE — chaîne)**, `machineAffectee` (décision admin), `compatibleAvec`.

### 2.3 Dictionnaire, relations et attributs

| Concept | Instances | Relations |
|---|---|---|
| OperationRecolte | 40 opérations (20 demandes + 20 déclarations) | faitePar, concerneParcelle, traiteePar, machineCompatibleSuggeree (inférées, souvent 2), machineAffectee (décision admin) |
| Agriculteur | 30 (16 titulaires, 14 sans carte) | aFait (inverse) ; possedeCarte |
| **Carte** | **16 recensées** — une par titulaire, karim → CF-12-2024-karim | estPorteePar (inverse, inférée) |
| Parcelle | 40 (dont parcelle1, parcelle2 des scénarios) — toutes avec GPS | cultiveeEn, situeeDans, latitude/longitude [1..1] |
| Culture (5 espèces) | 10 instances | estCultiveeSur ; compatibleAvec (côté machine) |
| Wilaya / Commune | 58 wilayas / 1541 communes | dansWilaya |
| Machine (5 catégories) | 10 (6 moissonneuses + 4 engins) | compatibleAvec, machineCompatibleSuggeree (inférée) |
| Organisme (CCLS/AGRODRIVE/DSA) | 95 : 58 DSA (une par wilaya) + 36 CCLS + AGRODRIVE (22 wilayas) — EXACTEMENT UN opérateur de moisson par wilaya (CCLS *ou* AGRODRIVE) | couvreWilaya |

**Attributs (20)** : nom, prenom, telephone, **aCarteFellah** (Agriculteur) ;
**numeroCarte [1..1], dateDelivrance, carteRevoquee** (Carte) ; superficieHa,
dateOperation, referenceSuivi, statutTraitement, **stadeMaturite**,
**declarationConvertie**, **quantiteEstimeeQx** [1..1] — les deux canaux, révision 07/12 (OperationRecolte) ; latitude, longitude (Parcelle) ;
nomZone, codeWilaya (zones) ; nomMachine, nomOrganisme.

### 2.4 Les DEUX scénarios du diagramme (dans l'ABox)

**Scénario 1** — `karim` (Agriculteur, **aCarteFellah = vrai**) saisit son numéro de carte
**CF-12-2024-karim** au formulaire n°1 : le raisonneur vérifie que la **Carte**
`carte_karim` est **recensée dans l'ABox** (numeroCarte + titulaire karim Hamdi — mêmes
nom/prénom/téléphone que le formulaire), puis soumet `demande1`
(DemandeMoisson : **superficieHa = 40**, stade = **pretRecolte**, statut = « en attente »,
référence REQ-2026-0001) sur `parcelle1` (**BleDur**), **situeeDans Bir El Ater**,
**dansWilaya Tébessa** (code **12**) ; **CCLS Tébessa** (qui `couvreWilaya` Tébessa) traite le
dossier ; **le raisonneur INFÈRE `demande1 machineCompatibleSuggeree moissonneuse1`** (Claas Tucano 570,
compatibleAvec la culture de blé dur).

**Scénario 2** — `yamina` (Agriculteur, **aCarteFellah = faux**) soumet `declaration1`
(DeclarationProduction : **superficieHa = 25**, **quantiteEstimeeQx = 300**, statut
« en attente », référence DECL-2026-0001) sur `parcelle2` (**Orge**) à **El Hammamet**
(Tébessa) ; **DSA Tébessa** traite la déclaration ; **AUCUNE machine n'est suggérée** (une
déclaration n'est pas une demande de moisson — la table `compatibleAvec` ne couvre que les
cultures des demandes).

Ces deux scénarios sont rejoués à l'identique dans l'ABox et vérifiés par T1 (28 vérifications).

---

### 2.5 Correspondances externes (Web sémantique)

Inventaire complet, méthode de vérification (endpoints officiels interrogés le 30/11/2026)
et candidats **rejetés** : voir `CORRESPONDANCES-EXTERNES.md`. Résumé :

| Concept local | Type | Cible vérifiée | Justification courte |
|---|---|---|---|
| BleDur / BleTendre / Orge / Avoine | `skos:exactMatch` | AGROVOC c_11456 / c_14386 / c_823 / c_5287 | même espèce (libellés fr/en vérifiés) |
| Agriculteur | `skos:exactMatch` | AGROVOC c_2805 + Wikidata Q131512 | même catégorie d'acteur |
| Parcelle | `skos:exactMatch` + `skos:closeMatch` | AGROVOC c_fdfbb37f + Wikidata Q683595 | parcelle agricole ≈ land parcel (cadastre) |
| Wilaya (classe) | `skos:exactMatch` | Wikidata **Q240601** « wilaya d'Algérie » | concept exact (P31 de nos instances vérifié) |
| Wilayas (10 individus) | `owl:sameAs` | Q215452, Q266411, Q232043, Q235727, Q213950, Q235723, Q235705, Q237164, Q236772, Q267224 | les MÊMES entités administratives |
| Culture | `skos:closeMatch` | AGROVOC c_1972 « plante de culture » + Wikidata Q235352 « crop » | plante ≈ culture-en-cours (≠) |
| OperationRecolte | `skos:related` + `skos:closeMatch` | Wikidata Q213753 + AGROVOC c_3500 « harvesting » | processus ≈ dossier administratif |
| Commune | `skos:closeMatch` | AGROVOC c_1786 | commune générique ≈ commune algérienne |
| MoissonneuseBatteuse / Tracteur / RamasseusePresse / Remorque / Faucheuse | `skos:exactMatch` | DBpedia (Combine_harvester, Tractor, Baler, Trailer_(vehicle)) + AGROVOC c_1775 / c_7847 / c_793 / c_7860 / c_4963 | mêmes machines |
| OperationRecolte / Wilaya | `rdfs:seeAlso` | DBpedia Harvest / Provinces_of_Algeria | documentaire (≠ correspondance) |

Politique : `owl:equivalentClass` **jamais** (aucune classe externe n'a exactement la même
extension ET la même signification) ; `skos:exactMatch` seulement à extension identique ;
`skos:closeMatch` pour les proches (processus, plante, commune générique) ; `owl:sameAs`
uniquement pour les 10 individus-wilaya (P31 vérifié) ; rien n'est aligné sur la seule
ressemblance de nom. Rejets documentés : « Harvest » = album de Neil Young (le bon QID est
Q213753), AGROVOC c_1426 = « cement », « Trailer » = film (retenu : `Trailer_(vehicle)`),
Triticale absent d'AGROVOC (seulement le produit c_7949), `Carte`/CCLS/AGRODRIVE/DSA
volontairement non alignés (institutions algériennes sans équivalent réel).

Requêtes dédiées : **Q33** (inventaire des 40 liaisons conceptuelles par source et
type), **Q34**
(AGROVOC), **Q35** (fédérée AGROVOC — libellés FR des concepts FAO), **Q36** (fédérée
Wikidata — libellés FR des 10 wilayas) ; les fédérées sont tolérées hors ligne et le
endpoint expose la section `/correspondances` (JSON ou HTML). Point d'attention
documenté : les liaisons `owl:sameAs` sont retirées pendant la fermeture OWL 2 RL puis
réinjectées (les règles `eq-ref`/`eq-rep` d'owlrl créeraient des clones fantômes des
entités Wikidata non chargées) — les comptes des requêtes métier restent inchangés.

## 3. Formalisation (logiques de description)

Constructeurs : **ALC** (intersection, union, ∃/∀), **F** (fonctionnelles), **I** (inverses),
**R** (chaînes de propriétés), **O** (hasValue), **D** (datatypes) — sous-langage de
**SROIQ(D)** = OWL 2 DL. Raisonnement exécuté par **OWL 2 RL** (`owlrl`) ; validation DL de
référence HermiT.

### 3.1 TBox

| Concept | Définition |
|---|---|
| OperationRecolte | ⊤ primitif, **abstraite** : ⊑ (DemandeMoisson ⊔ DeclarationProduction) |
| DemandeMoisson | ⊑ ∀faitePar.(Agriculteur ⊓ aCarteFellah value vrai) ; ⊑ ∀traiteePar.(CCLS ⊔ AGRODRIVE) |
| DeclarationProduction | ⊑ ∀faitePar.(Agriculteur ⊓ aCarteFellah value faux) ; ⊑ ∀traiteePar.DSA |
| **Carte** | ⊤ primitif ; **numeroCarte fonctionnel [1..1]** ; disjointe de Wilaya, Commune, Machine, OperationRecolte ; cohérence (3b) : titulaire → ∃possedeCarte.Carte, non-titulaire → ¬∃possedeCarte |
| Agriculteur / Parcelle / Culture / Zones / Machine / Organisme | ⊤ primitifs ; sous-classes disjointes (5 cultures, 5 machines, 3 organismes ; Wilaya ⊥ Commune ; Demande ⊥ Déclaration) |
| **Chaîne** | `machineCompatibleSuggeree ⊑ concerneParcelle ∘ cultiveeEn ∘ compatibleAvec⁻` ; `machineAffectee` : AUCUNE chaîne (décision admin) |

**Fonctionnelles** : faitePar, concerneParcelle, cultiveeEn, **situeeDans**, **dansWilaya**,
**aCarteFellah**, **possedeCarte [0..1]**, superficieHa, stadeMaturite, quantiteEstimeeQx (OperationRecolte — révision 07/12),
**Gardes endpoint au-delà de l'OWL (audit du 07/12)** : l'OWL 2 RL détecte les incohérences ∀/disjonctions (canaux croisés T2a/T2b, mauvais traiteur ∀traiteePar, double typage) — mais PAS deux opérations distinctes aux champs égaux (les propriétés fonctionnelles contraignent une valeur PAR opération). L'endpoint complète donc le raisonneur : re-soumission IDENTIQUE d'un dossier (même auteur, parcelle GPS, culture, superficie, quantité, statut ouvert) refusée comme double dépôt, et coordonnées GPS déjà portées par la parcelle d'un AUTRE agriculteur refusées comme conflit foncier.
dateOperation, referenceSuivi, statutTraitement, **numeroCarte**. **Inverses** : aFait,
concerneePar, estCultiveeSur, **estPorteePar**.

### 3.2 ABox (1900 individus, 8354 triplets assertés)

58 wilayas — les 10 wilayas de l'Est (Tébessa **12**, Sétif 19, Constantine 25, Bordj Bou Arreridj 34, Batna 05, Khenchela 40, Oum El Bouaghi 04, Guelma 24, Souk Ahras 41, Mila 43) et les 48 autres wilayas officielles (Adrar 01 … El Meniaa 58, codes administratifs réels, couverture nationale CCLS/DSA conforme aux menus du site hassad.dz), 1541 communes
— les 25 communes latines du diagramme cible (Bir El Ater, El Hammamet, Chéria ;
Aïn Arnat, Aïn Oulmene, Guidjel ; Mansoura, Medjana ; El Khroub, Hamma Bouziane)
+ les 1516 autres communes officielles (identifiant translittéré, nomZone =
nom arabe soumis par le formulaire hassad.dz), 30 agriculteurs (karim, yamina + 28), **16 cartes fellah
RECENSÉES (carte_karim porte numeroCarte « CF-12-2024-karim » et dateDelivrance
2024-03-15 ; les 14 non-titulaires n'en ont aucune)**, 40 parcelles, 40 cultures,
18 machines, 95 organismes (règle du 05/12 : chaque wilaya a SA DSA et EXACTEMENT UN opérateur — sa CCLS (36) OU AGRODRIVE, qui couvre **22 wilayas** — Bordj Bou Arreridj, Batna et l'extension de 20 wilayas : Sétif, Constantine, Khenchela, Oum El Bouaghi, Guelma, Souk Ahras, Mila, Alger, Blida, Boumerdès, Béjaïa, Tizi Ouzou, Skikda, Annaba, El Tarf, M'Sila, Djelfa, Tiaret, Sidi Bel Abbès, Oran — Tébessa reste « CCLS seule » pour le scénario 1 du diagramme), **40 opérations**, **40 parcelles toutes géolocalisées (GPS [1..1])**. **AUCUNE machineCompatibleSuggeree n'est assertée** :
les 39 suggestions des demandes sont inférées (chaîne — une à deux machines
par demande) ; les déclarations n'en reçoivent pas
(scénario 2). Les 4 stades et les 4 statuts du workflow sont couverts.

---

## 4. Implémentation

Importable dans Protégé sans erreur (**1714 triplets**, 27 classes,
15 ObjectProperties, 22 DatatypeProperties — révision 05/12 : `CarteRevoquee`,
`carteRevoquee`, `declarationConvertie`, `stadeMaturite` sur `OperationRecolte`). **SHACL** (`recolte-shapes.ttl`) garantit la
complétude des champs (aCarteFellah [1..1], nom, prénom ; commune/parcelle/auteur [1..1] ;
superficie ; stade ∈ les 4 valeurs du diagramme — **demandes ET déclarations depuis la
révision 05/12** ; statut ∈ « en attente / en cours / traitée /
rejetée » ; quantité pour le formulaire n°2 ; machineCompatibleSuggeree ≤ 1 MoissonneuseBatteuse, machineAffectee ≤ 1 Machine (décision admin) ;
**CarteShape — numeroCarte [1..1] (datatype string), une seule dateDelivrance,
exactement un titulaire par la propriété inverse possedeCarte**).

### 4.1 Tests (T1, T2, T3 — tous RÉUSSIS)

- **T1 (28 vérifications — dont 5 sur les cartes)** : 16 cartes recensées (une par titulaire, aucune
  pour les non-titulaires) ; karim possedeCarte carte_karim et l'inverse estPorteePar est
  INFÉRÉE ; la requête de vérification retrouve la carte de karim par son numéro (mêmes
  nom/prénom que le formulaire) ; aucun numeroCarte en double ; + scénarios 1 et 2 exacts (machine inférée pour demande1 ; AUCUNE
  machine pour declaration1), chaîne d'allocation, subsomptions, inverses, matérialisation des
  fillers hasValue (chaque auteur de demande porte vrai, chaque déclarant faux), règle
  ∀traiteePar.DSA, couverture couvreWilaya, cohérence (ASK carte = faux ; ASK CCLS∧DSA = faux).
- **T2 (6 conflits, 0 faux positif)** : (f) **une carte recensée attribuée à yamina
  (non-titulaire)** : la garde « non-titulaire-avec-carte » détecte la violation de la
  contrainte (3b) ; (g) **un numeroCarte recensé en double** (une 2e carte avec le
  numéro de karim) : la garde d'unicité du titre le détecte ; (a) karim (demandeur) déclare → **faux matérialisé** →
  clash vrai∧faux ; (b) yamina (déclarante) demande → **vrai matérialisé** → clash ; (c)
  déclaration traitée par une CCLS → le raisonneur **type la CCLS « DSA »** → CCLS∧DSA ;
  (d) demande traitée par une DSA → requête structurée (HermiT pour le filler unionOf) ;
  (e) 2e demande du même canal → aucun faux positif.

![Figure 5](sortie/05_raisonneur_conflit.png)

**Figure 5.** Scénario T2a rejoué : `declar_BAD` faitePar karim — le filler hasValue « faux »
est matérialisé par le raisonneur, le booléen fonctionnel porte vrai **et** faux →
`ASK conflit = True`.

- **T3** : un agriculteur sans champ `aCarteFellah` n'obtient RIEN par OWL (monde ouvert) ;
  la garde SPARQL le détecte et **SHACL rejette** le graphe (champ [1..1] exigé), sans faux
  positif sur le graphe normal.

### 4.2 Les 56 requêtes (Q1–Q56)

Exécutées sur le graphe inféré — résultats conformes aux attendus du §1.6 (Q1 : 39, Q2 : 20,
Q3 : 12, Q4 : 7, Q6 : 10 wilayas, Q7 : 39, Q8 : 58, Q9 : 21, Q10 : 4, Q11 : 4, Q12 : 5,
Q13 : 11, **Q14 : 40 parcelles géolocalisées (GPS obligatoire)**, Q15 : 30 ; extension ABox
riche — Q16 : 10 wilayas, Q17 : 10, Q18 : 10
agriculteurs multi-démarches, **Q19 : 0 (VIDE — le GPS est désormais obligatoire, le contrôle qualité reste en place pour le détecter)**, Q20 : 7 machines hors allocation,
Q21 : 25 opérations juin-juillet, Q22 : 8 déclarations > 100 qx, **Q23 : 18 demandes des 22 wilayas AGRODRIVE, traitées par AGRODRIVE seul (CCLS retirée — un opérateur par wilaya)**,
Q24 : 11 moissonneuses, Q25 : 2 (16 carte / 14 sans), Q26 : 19 demandes à deux machines,
Q27 : 2 (20 REQ / 20 DECL), Q28 : 5 espèces, Q29 : 0 et Q30 : 0 (contrôles — graphe propre),
Q31 : 5 ; **Q32 : 16 cartes fellah recensées (numéro, titulaire, nom/prénom,
téléphone, date de délivrance — la requête utilisée à la soumission)** ; Q5 fédérée :
« récolte » ; **Q33 : 40 correspondances conceptuelles (22 exactMatch + 5 closeMatch + 1 related
+ 10 sameAs + 2 seeAlso), Q34 : 14 correspondances AGROVOC, Q35 fédérée AGROVOC (libellés
FR des concepts FAO), Q36 fédérée Wikidata (libellés FR des 10 wilayas — repli hors ligne
documenté)**). Trois familles : **chaînes et inférences**
(Q1, Q3, Q7, Q13), **agrégations métier** (Q6, Q9, Q10, Q11, Q12, Q15), **Web sémantique**
(Q4, Q5) et **workflow/canaux** (Q2, Q8, Q14) et **cartes** (Q32) et **correspondances externes** (Q33–Q36, dont 2 fédérées avec repli).

**Q37–Q52 (révision « requêtes » du 05/12, à la demande de l'utilisateur)** — SEIZE nouvelles
requêtes exécutées sur le même graphe inféré : **Q37 machines DISPONIBLES** (18 : type par
STRAFTER, cultures compatibles, affectations — hors machines retirées), **Q38 machine
AFFECTÉE PAR PERSONNE** (6 décisions admin : agriculteur, machine, référence, statut, date),
**Q39 agriculteurs SANS carte** (14 : double contrôle aCarteFellah = faux ∧ ¬∃possedeCarte,
nb de déclarations, quantité totale), **Q40 agriculteurs AVEC carte** (16 titulaires : numéro,
date de délivrance, nb de demandes), **Q41 machines disponibles jamais affectées** (12 —
complément de Q20), **Q42 dossiers REJETÉS avec motif obligatoire** (3 : canal, organisme
inféré), **Q43 statuts par canal** (7 combinaisons demande/déclaration × statut), **Q44
déclarations par stade de maturité** (4 — miroir de Q11 pour le canal n°2, révision
« cartes & stades »), **Q45 travail réalisé par machine affectée** (6 : SUM surface, MIN/MAX
dates — une machine par dossier), **Q46 agriculteurs multi-wilayas** (4 : COUNT DISTINCT + HAVING + GROUP_CONCAT),
**Q47 communes multi-parcelles** (14 : HAVING ≥ 2), **Q48 wilayas sans aucune opération**
(48 des 58 : couverture non exploitée, NOT EXISTS), **Q49 calendrier mensuel** (4 mois :
MONTH + COUNT + SUM), **Q50 bilan workflow complet** (40 dossiers : référence, canal,
agriculteur, wilaya, statut, organisme INFÉRÉ, machine affectée), **Q51 top machines par
affectations** (5 : ORDER BY DESC + LIMIT 5 — 6 machines affectées, une
affectation chacune), **Q52 garde d'intégrité du canon** (VIDE :
aucune carte révoquée ni déclaration convertie dans recolte.ttl — ces marqueurs vivent dans
recolte_web.ttl, cf. §4.3). Pour donner du contenu canonique aux requêtes de DÉCISION
(Q38/Q42/Q45/Q51), l'ABox porte désormais les décisions admin : `machineAffectee` sur les 6
demandes « traitée » (parmi les machines suggérées, vérifié par T1) et `motifRejet` sur les 3
dossiers « rejetée ».

**Q53–Q56 (révision « ontologies externes » du 07/12, à la demande de l'utilisateur)** —
QUATRE nouvelles requêtes qui **exploitent** les alignements LOD dans des scénarios
métier (au-delà de l'inventaire Q33–Q36) : **Q53** la couverture des organismes par
wilaya **projetée avec l'entité Wikidata alignée** (owl:sameAs de
recolte-alignements.ttl, cibles P31 = Q240601 vérifiées — 20 lignes : l'identifiant
externe devient une donnée du tableau de bord) ; **Q54** la « carte d'identité LOD »
de chaque concept instancié avec SES correspondances AGROVOC et DBpedia (27 lignes) ;
**Q55** requête FÉDÉRÉE Wikidata sur les communes exploitées (libellés arabes via
SERVICE query.wikidata.org — tolérée hors ligne, partie locale vérifiée : 25
communes alignées) ; **Q56** requête FÉDÉRÉE DBpedia des machines/cultures alignées
(libellés FR/EN/AR via SERVICE dbpedia.org/sparql — 23 lignes en ligne). Note
technique Q56 : le push-down VALUES de rdflib n'envoie qu'une seule liaison quand
la variable locale est multi-valuée (un concept a des exactMatch AGROVOC ET
DBpedia : c'est un concept AGROVOC qui partait au SERVICE, d'où 0 ligne) — les
IRIs cibles sont donc bornées par un bloc VALUES INLINE dans le SERVICE, qui
corrige aussi le FILTER(STRSTARTS) préfixe non fiable sur l'endpoint DBpedia.

**Révision « parc machines » du 06/12** — trois règles nouvelles. (1) **Q37 montre les
CULTURES COMPATIBLES elles-mêmes** (GROUP_CONCAT des espèces distinctes) et pas seulement
leur nombre. (2) **Toute machine est compatible avec AU MOINS une culture** : axiome TBox
`Machine ⊑ ∃compatibleAvec.Culture`, forme SHACL `ParcMachineShape` (minCount 1 via
alternativePath), vérification T1 (36) et garde serveur du back-office
(`/admin/machine/ajout` refuse une machine sans culture cochée) ; le matériel d'appoint
(tracteurs, presses, remorque, faucheuses) porte la propriété GÉNÉRALE `compatibleAvec`
(polyvalent selon l'engin), les 11 moissonneuses la SOUS-PROPRIÉTÉ `moissonCompatibleAvec`
(rdfs:subPropertyOf compatibleAvec, domaine MoissonneuseBatteuse) — **la chaîne de
suggestion ne suit QUE cette sous-propriété** : seules les moissonneuses-batteuses restent
suggérées aux demandes (invariant Q1/Q7/Q13/Q24/Q26 inchangé : 39/39/11/11/19), les engins
compatibles ne sont jamais suggérés (le formulaire n°1 demande une moissonneuse). (3) Un
correctif de cohérence du graphe vivant : les DÉCISIONS admin du web store (statut,
machineAffectee, motifRejet) PRIMENT sur les valeurs de l'ABox canonique au chargement —
sans cette coupe, deux valeurs sur la propriété fonctionnelle `statutTraitement` faisait
identifier les littéraux par owl:sameAs (prp-fp) puis les dupliquer partout (eq-rep) :
chaque opération « traitée » recevait aussi « en attente » (31 violations SHACL MaxCount,
détectées par la nouvelle vérification L7). Tests : section L (8 vérifications) — refus
sans culture, ajout d'un tracteur (compatible, jamais suggéré), ajout d'une moissonneuse
(SUGGÉRÉE aux demandes d'orge par la chaîne), SHACL vivant conforme, retrait logique.

**Affectation unique et remise de machine (même révision, complément)** — une machine
n'est affectée qu'à **UN SEUL agriculteur à la fois** : `machineAffectee` est déclarée
**inverse-fonctionnelle** (prp-ifp : deux dossiers pointant la même machine seraient
identifiés — la redistribution de l'ABox donne 6 machines DISTINCTES aux 6 demandes
« traitée », donc ?nbAffectations de Q37 ∈ {0, 1}), la forme SHACL
`AffectationUniqueShape` (chemin inverse `sh:inversePath rec:machineAffectee`,
maxCount 1 par machine) et la vérification T1 (37) l'imposent aux données, et la garde
de `/admin/decision` **refuse** d'affecter une machine déjà occupée (message citant le
dossier et l'agriculteur concernés). Le back-office (profil maintenance) montre
désormais DEUX listes : les machines **affectées (en cours d'utilisation)** avec
l'agriculteur associé et le dossier (bouton « 🔁 Reprendre la machine »), et le
parc **disponible**. **C'est l'ADMINISTRATEUR qui décide de REPRENDRE** une
machine (pas l'agriculteur qui la rend) : la reprise
(`POST /admin/machine/reprise`) pose le marqueur `rec:machineReprise = true`
sur le dossier — au rechargement, l'affectation est coupée du graphe VIVANT
(la machine redevient disponible et ré-affectable, le dossier reste
« traitée ») tandis que l'ABox canonique garde l'affectation pour
l'historique (Q38/Q45/Q51) — Q52 vérifie que le canon ne porte aucun de ces
marqueurs. Un dossier rejeté par décision web perd aussi son affectation.
Le MENU DE DÉCISION, lui, ne propose que les machines COMPATIBLES ET
DISPONIBLES : les machines suggérées par le raisonneur mais déjà affectées
à un autre dossier sont exclues du choix (message « ⛔ aucune machine
compatible DISPONIBLE — reprenez-en une via la maintenance ou rejetez »
lorsque toutes le sont, avec le décompte des occupées) ; une machine
reprise par l'admin y réapparaît aussitôt. Les tables admin affichent
également le **NOM** de l'agriculteur (« Karim Hamdi ») — `rdfs:label`
« prénom nom » posé à la création d'un agriculteur web — et jamais sa
référence technique (`agri_WEB005`). Tests : section M (10 vérifications)
— refus d'une machine occupée, menu filtré aux disponibles (M3b) et nom
affiché, occupation visible avec agriculteur, reprise par l'admin,
ré-apparition dans le menu (M5b), ré-affectation, Q37 live sans aucun
doublon d'affectation, SHACL vivant conforme.

### 4.3 Endpoint et formulaires

`endpoint.py` publie l'ontologie (console SPARQL avec les **requêtes pré-remplies (Q1–Q15,
Q32 + les 16 nouvelles Q37–Q52)**,
négociation de contenu, /doc) et les **deux formulaires hassad** pré-remplis avec les
scénarios du diagramme (karim à Bir El Ater/Tébessa 12 ; yamina à El Hammamet) : soumissions
validées en direct par le raisonneur (**le champ numeroCarte est OBLIGATOIRE au formulaire n°1 et le raisonneur vérifie
la carte recensée** — numéro inconnu, informations divergentes ou doublon → REFUS ; T2a/T2b :
refus si les deux canaux ; règle ∀traiteePar par canal), statut initial « en attente »,
référence de suivi générée. Vérifications champ par champ (verdicts, carte,
graphe vivant, Linked Data — désormais dans `tests/test_cartes.py`, 84/84).
**Correctif requêtes du 06/12 (v2, demande de l'utilisateur)** : la première
requête d'exemple (« Q1 Demandes ») répétait chaque demande/personne autant
de fois qu'elle avait de machines compatibles suggérées (2 par espèce —
v1 : lignes identiques car la machine était liée sans être projetée ; v2
provisoire : une ligne par machine). Désormais les machines suggérées sont
AGRÉGÉES en LISTE (`GROUP_CONCAT` + `COUNT`, colonne `?machines`) : UNE
SEULE LIGNE PAR DEMANDE — « demande_A12 | Mansouri | Sétif | 12.5 | 2 |
Claas Lexion 570 + Claas Tucano 440 ». La même agrégation est appliquée à
Q7 (machines suggérées par opération), dans les fichiers `queries/Q1.rq` /
`Q7.rq` ET leurs copies embarquées dans la console ; un audit des 52
requêtes (graphe canon + graphe vivant avec scénario web complet) confirme
que Q1/Q7 étaient les seules requêtes à répéter une entité par machine —
contrôles négatifs Q19/Q29/Q30/Q52 volontairement vides. Régression
garantie par les tests J5/J6 (86/86 au total).

**Miroir ABox (révision du 06/12, demande de l'utilisateur)** : les ajouts faits
depuis l'endpoint doivent être ÉGALEMENT écrits dans les fichiers owl/ttl de
l'ontologie. Chaque mutation (soumission hassad, carte, décision admin, machine)
régénère désormais `recolte.ttl` (Turtle — depuis le 07/12, source de vérité UNIQUE : `recolte.owl`, pure redondance RDF/XML du même graphe, est supprimé et redirigé en 308 vers le Turtle) comme union
**canon ∪ web store** (`_persist`) : les nouveaux individus (agriculteurs, cartes,
dossiers, machines) et les marqueurs du workflow sont visibles dans les fichiers
ouvrables dans Protégé, à côté des données canoniques. `recolte_infere.ttl` reste
la **fermeture canonique** : le raisonnement sur les données web est recalculé en
mémoire par l'endpoint (`_expand`), et le graphe vivant continue de lire
`recolte_infere.ttl` + `recolte_web.ttl` (les marqueurs web gardent la prime sur
les liens canoniques — p. ex. une machine reprise). L'union étant un ensemble de
triplets, réécrire n'accumule jamais de doublon ; `build_and_run.py` replie lui
aussi le web store à l'export (`[EXPORT] + recolte_web.ttl plié dans l'ABox`) pour
rester cohérent avec ce miroir. Tests : section N — présence des triplets web
dans `recolte.ttl`, canon préservé, fermeture non polluée, fichiers
restaurés à l'octet près en sortie de tests ; **synchro bidirectionnelle**
(section S, révision du 07/12) : une instance ajoutée À LA MAIN dans
`recolte.ttl` est chargée par l'endpoint (ASSERTED lit tout le fichier, le
delta est plié dans le graphe vivant et fermé par la fermeture ciblée :
`traiteePar` R1, suggestions de machines, gardes) et un rebuild de
`build_and_run.py` préserve les ajouts manuels (export = build ∪ web ∪
manuel).

**Documentation LOD de toutes les URI (révision du 08/12, demande de
l'utilisateur)** : chaque URI de l'ontologie est désormais résolvable en
HTML sur GitHub Pages. `generer_lod.py` (rdflib seul, aucun backend) parse
le canon `recolte.ttl` + les alignements et produit `recolte.html` : une
fiche par ressource nommée du namespace (1 ontologie, 27 classes, 16
propriétés objet, 23 propriétés de données, 1 878 individus — 1 945
fiches), l'ancre HTML étant le fragment exact de l'URI (`id="declar_B03"`).
Publié sur Pages, `recolte.html` est servi à `/recolte` (pretty URL Jekyll,
vérifié : le site sert déjà les `.html` sans extension) : l'IRI de
l'ontologie répond en HTML et `…/recolte#declar_B03` ouvre la fiche.
Chaque fiche affiche l'URI complète, le libellé, le type, les relations
(sous-classes, domaines/portées, restrictions OWL rendues lisibles,
assertions des individus, relations entrantes) et les correspondances
externes (`owl:sameAs` Wikidata, AGROVOC) en liens sortants ; les liens
entre ressources locales sont des ancres cliquables. Le script régénère
aussi `recolte.owl` (RDF/XML) comme export STATIQUE pour Protégé — le TTL
reste la source de vérité (révision 07/12 inchangée) et les fichiers RDF
restent servis à leurs URL (`text/turtle`). Namespace, IRI, requêtes
SPARQL, alignements et SHACL : inchangés. Validé par la section L des
tests (fiches = URI attendues, ancres sans doublon, liens internes
intacts, owl = canon par signature, ttl non modifié) et les 56 requêtes.

**Optimisation de latence (révision du 06/12, demande de l'utilisateur : ~15 s
par ajout de carte / machine / formulaire)**. Profilage cProfile : la mutation
payait **deux fermetures OWL 2 RL complètes** du graphe vivant (~7,5 s chacune —
owlrl n'a pas de mode incrémental et retraite les ~19 600 triplets, schéma TBox
compris, alors qu'il est immuable) : une pour le contrôle de cohérence sur la
copie de travail, une cachée dans le `_load_live()` du rechargement post-commit.
Or le graphe vivant est **déjà fermé** (recolte_infere.ttl + fermetures
précédentes) et la fermeture OWL RL est **monotone** : fermer (G_fermé + Δ) =
G_fermé + fermeture(Δ ∪ supports). L'endpoint remplace donc la re-fermeture
complète par une **fermeture ciblée du delta** (`_expand_delta`) : les axiomes
TBox sont extraits une fois (cache) et précalculés en **maps** (super-classes,
restrictions ∀ héritées + hasValue, chaînes de propriétés, domain/range,
inverses, sous-propriétés) ; les règles utiles aux gardes et aux lectures des
routes (scm-sco avec equivalentClass, scm-dom/rng, prp-inv, prp-spo1/2,
cls-avf/hv/hv2, R1/R2 traiteePar selon le canal) s'appliquent en boucles
indexées rdflib sur le **voisinage** des
individus touchés (4 sauts aval — chaîne géographique dossier → parcelle →
commune → wilaya — et 2 niveaux d'arêtes inverses : organismes couvreWilaya,
machines moissonCompatibleAvec, parcelles cultiveeEn, dossiers concerneParcelle) ;
`recolte_infere.ttl` et les alignements (immuables au runtime) sont parsés une
seule fois puis copiés en mémoire. Résultat mesuré : **~15,2 s → ~1,2 s par
mutation** (13×), import de l'endpoint ~9 s → ~1,2 s. **Équivalence prouvée**
(test O1) : sur le graphe vivant complet, la fermeture owlrl complète ne retire
AUCUN fait réel et n'ajoute que des types bnode cosmétiques (restrictions ∀ que
les routes coupent de toute façon) ; repli de sécurité : voisinage > 2 500
nœuds → fermeture owlrl complète (la correction prime). Latence vérifiée par le
test O2 (< 10 s, marge CI).

Le **back-office admin** (`/admin`, accès libre) propose **UN PROFIL PAR WILAYA COUVERTE**
(*révisions v2+v3 du 05/12*, à la demande de l'utilisateur) : 116 cartes — 36 CCLS et
58 DSA plus **22 cartes « AGRODRIVE — <wilaya> »**, une par wilaya couverte
par l'opérateur. Le dashboard de chaque profil AGRODRIVE ne liste que les dossiers de
SA wilaya (filtre serveur sur la chaîne parcelle → commune → `dansWilaya`), l'en-tête
précisant que l'opérateur couvre 22 wilayas au total ; l'ancien id `Agrodrive` reste
résolu par compatibilité. Historique : la v1 dédoublonnait les sujets (`set()` sur
`Graph.subjects()`, qui rend le sujet une fois par triplet `couvreWilaya` — la carte
était dupliquée 22 fois) en une seule carte « 22 wilayas » ; la v2 éclate cette carte
en 22 profils par wilaya (règle « EXACTEMENT UN opérateur (CCLS ou AGRODRIVE) + une DSA par wilaya » garantie à la construction de l'ABox et contrôlée par `build_and_run.py` à chaque build — T1/T2/T3, cf. §5).

La **révision v4 du 05/12** (« cartes & stades », à la demande de l'utilisateur) ajoute au
back-office la **section cartes fellah** (`/admin?profil=cartes`) : l'administrateur peut
**AJOUTER/ATTRIBUER** une carte (numéro auto `CF-<wilaya>-<année>-<nom>` si le champ est
vide, unicité contrôlée), **VOIR** les cartes recensées (base + web, avec statut
actif/révoquée) et **RÉVOQUER** un titre (`rec:carteRevoquee = true` → typée
`CarteRevoquee` par le raisonneur : le titre reste recensé mais n'est plus valable — le lien
`possedeCarte`/`estPorteePar` est coupé du graphe vivant et le formulaire n°1 REFUSE le
numéro « CARTE RÉVOQUÉE » ; un nouveau titre reste réattribuable). **Si le bénéficiaire
avait fait des déclarations SANS carte, elles DEViennent des DEMANDES**
(`rec:declarationConvertie`) : `aCarteFellah` passe à vrai (le « vrai » web prime sur le
« faux » de l'ABox, sinon le booléen fonctionnel porterait deux valeurs), le type
`DeclarationProduction`, la quantité et le traiteur DSA inférés de l'ABox sont coupés du
graphe vivant (types BLANK compris : les restrictions matérialisées re-dériveraient
l'ancien canal), le **stade de maturité — désormais collecté par le formulaire n°2 — est
conservé** [1..1], `traiteePar` est ré-inféré par R1 (CCLS/AGRODRIVE de la wilaya) et les
machines compatibles deviennent suggérées. La cohérence est vérifiée AVANT commit sur une
copie du graphe (rollback complet sinon) : tout
vit dans `recolte_web.ttl` — **MIROIRÉ depuis le 06/12 dans `recolte.ttl`**
(TTL unique depuis le 07/12 ; cf. §4.3 ; la console SPARQL voit la conversion : la 1ère requête
d'exemple « Q1 Demandes » liste les demandes converties). Vérifié par
`tests/test_cartes.py` — **86/86** : yamina (ABox, déclaration1 → CCLS Tébessa + 2
machines suggérées), Salima (web), Brahim (2 déclarations, dont une via AGRODRIVE Sétif),
refus (carte active, doublon, wilaya, T2b après conversion), révocation/réattribution et
SHACL sur le graphe vivant.

---

## 5. Test & validation

### 5.1 Limites

- `owlrl` (OWL 2 RL) ne matérialise pas le filler `unionOf (CCLS ⊔ AGRODRIVE)` : la violation
  « demande traitée par une DSA » est détectée par requête structurée et serait signalée par
  HermiT ; la direction DSA est, elle, pleinement matérialisée.
- `traiteePar` est **inférée** par les règles R1/R2 (équivalents SWRL, exécutés en SPARQL
  INSERT par `build_and_run.infer`) et non par une chaîne OWL pure : une chaîne donnerait aussi
  l'organisme de l'autre canal (CCLS et DSA couvrent la même wilaya) et violerait les axiomes
  ∀traiteePar ; les règles filtrent par type d'organisme. Les axiomes ∀ restent actifs et
  détectent un traiteur de mauvais canal saisi à la main (T2c/T2d).
- Monde ouvert : un agriculteur sans démarche ni champ carte n'est pas classé — SHACL + garde
  SPARQL prennent le relais.
- la contrainte « non-titulaire ⊑ ¬∃possedeCarte » est une contrainte de
  cohérence détectée par garde SPARQL (le filler someValuesFrom du titulaire est contraint
  côté TBox, mais owlrl ne matérialise pas la négation) ; l'unicité du numeroCarte est aussi
  une garde (OWL fonctionnel contraindrait le même littéral, pas deux cartes au même numéro).

---

## Conclusion

La partie 01 suit les cinq étapes de METHONTOLOGY avec une spécification ancrée sur le
**diagramme cible de l'équipe** et les formulaires réels ; une conceptualisation complète ;
une formalisation SROIQ(D) dont les règles ∀ du diagramme sont **exécutables** (fillers
hasValue matérialisés, typage DSA, chaîne d'allocation) ; une implémentation reproductible ;
des tests tous réussis (T1 : 37, T2 : 6 conflits + 0 faux positif, T3 ; **52 requêtes**,
dont Q33–Q36 consacrées aux correspondances externes ; /correspondances vérifiée ;
**endpoint vivant + révisions « cartes & stades » (05/12), « parc machines »,
« correctif requêtes », « miroir ABox » et « optimisation de latence » (06/12) :
tests/test_cartes.py 86/86**) —
**dont la vérification de la carte fellah recensée** ; et l'ontologie est alignée sur le
Web sémantique : **40 correspondances conceptuelles vérifiées** (AGROVOC, Wikidata,
DBpedia) complétées par **1 277 `owl:sameAs` Wikidata vérifiés** (58 wilayas +
1 219 communes, type P31 contrôlé —
méthode, inventaire et rejets dans `CORRESPONDANCES-EXTERNES.md`). L'ABox riche rejoue les deux scénarios du diagramme et les étend à dix
wilayas ; la **classe Carte** rend la vérification du titre à la soumission
démonstrative, chaque carte étant recensée et vérifiable par le raisonneur.
