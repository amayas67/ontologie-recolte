# Correspondances externes — inventaire préalable et politique d'alignement

**Ontologie « Récolte » (projet Hassad) — « intégration Web sémantique »**
M2 SII — Aziz AMAYAS & Hamza MELISSA

---

## 1. Objectif et méthode

Ce document est l'**inventaire des correspondances** établi AVANT toute modification de
l'ontologie. Chaque correspondance retenue repose sur une **vérification réelle** du
concept distant, réalisée le **30/11/2026** par interrogation directe des sources
officielles (script `verify_URIs.py` + `verify_URIs_pass2.py`, résultats dans
`verification_URIs.txt` / `verification_URIs_pass2.txt` du dossier de travail) :

| Source | Service interrogé | Ce qui a été vérifié |
|---|---|---|
| **AGROVOC (FAO)** | endpoint SPARQL `http://agrovoc.fao.org/sparql` | existence du concept, libellés `skos:prefLabel` en/fr, portée du concept |
| **Wikidata** | API `wbsearchentities` + endpoint `query.wikidata.org/sparql` | QID, libellé FR, description, `wdt:P31` (classe de l'entité) |
| **DBpedia** | endpoint `https://dbpedia.org/sparql` | existence de l'article (libellé EN), désambiguïsation des articles à risque |

Aucune correspondance n'a été créée sur la seule base d'un nom similaire : la
**définition et le domaine** de chaque ressource candidate ont été confrontés à la
signification du concept local (les pièges rencontrés sont documentés au §3).

## 2. Inventaire des correspondances retenues

### 2.1 Concepts déjà alignés dans l'ontologie — CONSERVÉS sans modification (7)

| Concept local | Correspondance | Ressource | Justification |
|---|---|---|---|
| `BleDur` | `skos:exactMatch` | `dbpedia:Durum` | le blé dur (Triticum durum) — article vérifié |
| `BleTendre` | `skos:exactMatch` | `dbpedia:Bread_wheat` | le blé tendre / froment |
| `Orge` | `skos:exactMatch` | `dbpedia:Barley` | l'orge |
| `Avoine` | `skos:exactMatch` | `dbpedia:Oat` | l'avoine |
| `Triticale` | `skos:exactMatch` | `dbpedia:Triticale` | le triticale |
| `MoissonneuseBatteuse` | `skos:exactMatch` | `dbpedia:Combine_harvester` | la moissonneuse-batteuse |
| `OperationRecolte` | `skos:related` | `wd:Q213753` « récolte — process of people gathering mature crops » | lié au processus, sans équivalence stricte (dossier métier ≠ processus) |

### 2.2 AGROVOC (FAO) — correspondances ajoutées (15)

Pour les **cultures**, `skos:exactMatch` est justifié : le concept AGROVOC et la classe
locale dénotent la **même espèce cultivée** (libellé officiel fr/en vérifié). Pour les
**machines**, idem : le concept AGROVOC désigne exactement le même engin.

| Concept local | Type | URI AGROVOC vérifiée | Libellés officiels | Justification |
|---|---|---|---|---|
| `BleDur` | `skos:exactMatch` | `http://aims.fao.org/aos/agrovoc/c_11456` | « hard wheat » (en) / « blé dur » (fr) | même espèce cultivée |
| `BleTendre` | `skos:exactMatch` | `http://aims.fao.org/aos/agrovoc/c_14386` | « soft wheat » (en) / « blé tendre » (fr) | même espèce cultivée |
| `Orge` | `skos:exactMatch` | `http://aims.fao.org/aos/agrovoc/c_823` | « barley » (en) / « orge » (fr) | même espèce |
| `Avoine` | `skos:exactMatch` | `http://aims.fao.org/aos/agrovoc/c_5287` | « oats » (en) / « avoine » (fr) | même espèce |
| `Agriculteur` | `skos:exactMatch` | `http://aims.fao.org/aos/agrovoc/c_2805` | « farmers » (en) / « agriculteur » (fr) | même catégorie d'acteur |
| `Parcelle` | `skos:exactMatch` | `http://aims.fao.org/aos/agrovoc/c_fdfbb37f` | « parcels » (en) / « parcelle » (fr) | même unité de terre agricole |
| `MoissonneuseBatteuse` | `skos:exactMatch` | `http://aims.fao.org/aos/agrovoc/c_1775` | « combine harvesters » (en) / « moissonneuse batteuse » (fr) | même machine |
| `Tracteur` | `skos:exactMatch` | `http://aims.fao.org/aos/agrovoc/c_7847` | « tractors » (en) / « tracteur » (fr) | même machine |
| `RamasseusePresse` | `skos:exactMatch` | `http://aims.fao.org/aos/agrovoc/c_793` | « balers » (en) / « ramasseuse presse » (fr) | même machine |
| `Remorque` | `skos:exactMatch` | `http://aims.fao.org/aos/agrovoc/c_7860` | « trailers » (en) / « remorque » (fr) | même machine |
| `Faucheuse` | `skos:exactMatch` | `http://aims.fao.org/aos/agrovoc/c_4963` | « mowers » (en) / « faucheuse » (fr) | même machine |
| `OperationRecolte` | `skos:closeMatch` | `http://aims.fao.org/aos/agrovoc/c_3500` | « harvesting » (en) / « récolte » (fr) | le processus FAO ≈ mais ≠ l'opération-dossier locale (dossier administratif avec statut, référence…) |
| `Culture` | `skos:closeMatch` | `http://aims.fao.org/aos/agrovoc/c_1972` | « crops » (en) / « plante de culture » (fr) | la plante cultivée ≈ mais ≠ la culture-en-cours locale (une culture = une plantation sur une parcelle, datée, avec superficie) |
| `Commune` | `skos:closeMatch` | `http://aims.fao.org/aos/agrovoc/c_1786` | « communes » (en) / « commune » (fr) | la commune générique ≈ la commune algérienne (spécialisation locale, pas d'équivalence stricte) |
| `Triticale` | *(aucune — rejeté, voir §3)* | — | — | AGROVOC n'a que le concept PRODUIT c_7949 « triticales (produit) » |

### 2.3 Wikidata — correspondances de classes ajoutées (4)

| Concept local | Type | URI Wikidata vérifiée | Libellé / description vérifiés | Justification |
|---|---|---|---|---|
| `Wilaya` | `skos:exactMatch` | `http://www.wikidata.org/entity/Q240601` | « wilaya d'Algérie » — type of administrative entity | le Wikidata item dénote exactement la wilaya algérienne (toutes nos instances wilaya ont `P31 = Q240601` côté Wikidata) |
| `Agriculteur` | `skos:exactMatch` | `http://www.wikidata.org/entity/Q131512` | « agriculteur ou agricultrice » — person engaged in agriculture | même signification exacte |
| `Culture` | `skos:closeMatch` | `http://www.wikidata.org/entity/Q235352` | « culture » — plant cultivated for food, animal feed, fiber | la plante cultivée ≈ la culture-en-cours locale (nuance identique à AGROVOC c_1972) |
| `Parcelle` | `skos:closeMatch` | `http://www.wikidata.org/entity/Q683595` | « parcelle » — area of land described by a single entry in a land register | la parcelle cadastrale ≈ la parcelle agricole locale (celle-ci n'est pas forcément cadastrale) |

### 2.4 Wikidata — `owl:sameAs` sur les INDIVIDUS wilaya (58) et communes (1219)

Chaque individu `rec:Wilaya` **aligné** de l'ABox dénote **exactement la même entité administrative**
que l'entité Wikidata (vérifié : chaque QID a `wdt:P31 = wd:Q240601`, wilaya d'Algérie,
et le code officiel `P300` = `DZ-01`…`DZ-58` unique par wilaya).
C'est le cas d'usage légitime d'`owl:sameAs` — uniquement pour des individus.

**Mise à jour du 04/12/2026 — extension vérifiée à toute l'Algérie** (fichier
`recolte-alignements.ttl`, chargé par l'endpoint après la fermeture OWL) :

- **58/58 wilayas** alignées (les 10 de l'Est ci-dessous + les 48 complétées) :
  pour chaque QID, `P31 = wd:Q240601` ET `P300 = DZ-xx` (code officiel) contrôlés ;
- **1219/1541 communes** alignées : chaque cible est **typée `P31 = wd:Q2989398`
  « commune of Algeria »** et rattachée à la **bonne wilaya** (requête SPARQL du
  04/12/2026 sur les 1584 entités typées, puis rapprochement par label arabe
  normalisé — diacritiques, variantes alef/ya/ta marbuta, qualificatif
  « ، الجزائر » retiré — et **contrôle automatique type + wilaya sur chaque
  ligne générée**). Cas particuliers : la commune d'Adrar (`Q131624555` n'a pas de
  label arabe sur Wikidata — vérifiée à l'API : `P31=Q2989398`, `P131 = Adrar
  District`) ; **Aïn Meran est exclue** (Wikidata la rattache à Relizane alors
  que le découpage officiel la place à Chlef — conflit non tranchable, prudence) ;
- **321 communes restent sans `sameAs`** : aucune entité Wikidata typée
  « commune » ne leur correspond (couverture Wikidata incomplète, ex. la
  wilaya de Laghouat n'a que 14 de ses 24 communes typées). Aucune
  correspondance n'est inventée ;
- pièges rencontrés et écartés par le contrôle : **dairas** homonymes de leur
  commune-chef-lieu (ex. Tébessa : la daira `Q3019933` vs la commune
  `Q984575` — c'est la commune qui est retenue), villes typées `Q515` sans
  le type commune, labels qualifiés « ، الجزائر ».

Les 10 premières lignes (wilayas de l'Est, scénarios du diagramme) :

| Individu local | code | Entité Wikidata (vérifiée P31 = Q240601) |
|---|---|---|
| `rec:Batna` | 5 | `wd:Q215452` « Batna » |
| `rec:BordjBouArreridj` | 34 | `wd:Q266411` « Bordj Bou Arreridj » |
| `rec:Constantine` | 25 | `wd:Q232043` « Constantine » |
| `rec:Guelma` | 24 | `wd:Q235727` « Guelma » |
| `rec:Khenchela` | 40 | `wd:Q213950` « Khenchela » |
| `rec:Mila` | 43 | `wd:Q235723` « Mila » |
| `rec:OumElBouaghi` | 4 | `wd:Q235705` « Oum El Bouaghi » |
| `rec:Setif` | 19 | `wd:Q237164` « Sétif » |
| `rec:SoukAhras` | 41 | `wd:Q236772` « Souk Ahras » |
| `rec:Tebessa` | 12 | `wd:Q267224` « Tébessa » |

### 2.5 DBpedia — correspondances de machines ajoutées (3)

| Concept local | Type | Article vérifié | Justification |
|---|---|---|---|
| `Tracteur` | `skos:exactMatch` | `dbpedia:Tractor` | le tracteur agricole (article vérifié) |
| `RamasseusePresse` | `skos:exactMatch` | `dbpedia:Baler` | la presse à balles |
| `Remorque` | `skos:exactMatch` | `dbpedia:Trailer_(vehicle)` | la remorque ROUTIÈRE — l'article `dbpedia:Trailer` seul est le film, il a été rejeté |

### 2.6 Annotations documentaires ajoutées

- **`rdfs:comment` (français)** sur chaque classe (25) : une définition métier concise
  (ce que la classe dénote, son rôle dans les deux démarches hassad.dz). Les
  `rdfs:label` existants ne sont **pas modifiés** (aucun renommage).
- **`rdfs:seeAlso` (2)** : `OperationRecolte` → `dbpedia:Harvest` (article encyclopédique
  documentaire — il complète sans affirmer d'équivalence) et `Wilaya` →
  `dbpedia:Provinces_of_Algeria` (contexte administratif). Une description textuelle
  n'est **pas** une correspondance sémantique : ces liens n'affirment rien.

## 3. Correspondances candidates REJETÉES (et pourquoi)

C'est la partie la plus importante de l'inventaire : les pièges réels rencontrés lors de
la vérification, documentés pour justifier les choix.

| Candidat rejeté | Motif (vérifié) |
|---|---|
| `Triticale` → AGROVOC `c_7949` | Le concept AGROVOC est **« triticales (produit) »** (le grain commercialisé), pas la plante cultivée ; « triticale »@en n'existe pas dans AGROVOC. Une équivalence plante↔produit serait fausse. Triticale garde uniquement `dbpedia:Triticale`. |
| `Culture` → AGROVOC `c_1426` | **c_1426 = « cement » / « ciment »** — piège d'identifiant (numérotation AGROVOC non continue). Le concept correct est `c_1972` « crops / plante de culture », retenu en `closeMatch`. |
| `OperationRecolte` → Wikidata `Q537983` | **Q537983 = l'album « Harvest » de Neil Young** — piège de la recherche lexicale. Le bon item est `Q213753` « récolte », déjà présent en `skos:related`. |
| `Commune` → Wikidata `Q2755372` | C'est un **article-liste** (« list of communes of Algeria »), pas un concept — aligner une classe sur une page de liste serait une erreur de catégorie. |
| `Faucheuse` → DBpedia `Mower` | L'article Wikipedia « Mower » est majoritairement la **tondeuse (pelouse)** ; le concept FAO `c_4963` « faucheuse » est exact — il suffit. |
| `Remorque` → DBpedia `Trailer` | L'article « Trailer » est la **bande-annonce** cinématographique ; l'article véhiculaire existe : `Trailer_(vehicle)`, retenu à la place. |
| `Parcelle` → Wikidata `Q3395383` | « agricultural land » est **plus large** (tout le terrain agricole) que la parcelle individuelle ; `Q683595` « parcelle » (lot individualisé) est le bon candidat, en `closeMatch` (cadastre ≠ parcelle agricole). |
| `Carte` / `CCLS` / `AGRODRIVE` / `DSA` / `DemandeMoisson` / `DeclarationProduction` | Institutions, titres administratifs et formulaires **algériens** : aucun équivalent réel dans AGROVOC/Wikidata/DBpedia. **Volontairement non alignés** — créer une correspondance approximative dégraderait l'interopérabilité au lieu de l'améliorer. |

## 4. Politique d'alignement suivie

1. `owl:equivalentClass` : **jamais utilisé** — aucune classe externe OWL candidate
   n'a exactement la même extension ET la même signification que nos classes.
2. `rdfs:subClassOf` externe : **non utilisé** — les concepts externes sont des SKOS
   concepts (AGROVOC) ou des items Wikidata, pas des classes OWL ; les alignements
   traversent les schémas via `skos:*`, la hiérarchie locale reste inchangée.
3. `skos:exactMatch` : les 5 céréales (hors Triticale/AGROVOC), les 5 machines,
   `Agriculteur`, `Parcelle`, `Wilaya` — même extension dans le contexte du vocabulaire.
4. `skos:closeMatch` : `OperationRecolte`, `Culture`, `Commune`, `Parcelle`(WD) —
   proches sans équivalence stricte (processus/plante/commune générique).
5. `owl:sameAs` : **uniquement** les 10 individus wilaya (même entité administrative,
   `P31` vérifié).
6. `rdfs:seeAlso` : 2 liens documentaires (`Harvest`, `Provinces of Algeria`) —
   sans prétention d'équivalence.

## 5. Compatibilité et préservation

- **Namespace conservé** : `https://amayas67.github.io/ontologie-recolte/recolte#`.
- **Aucune classe supprimée ni renommée** ; les 25 classes, 13 relations, 18 attributs
  et 224 individus restent identiques ; **aucune restriction OWL modifiée**.
- Les 7 alignements existants restent strictement identiques.
- Les ajouts ne touchent que : correspondances (`skos:*`, `owl:sameAs`),
  annotations (`rdfs:comment`, `rdfs:seeAlso`) et `owl:versionInfo`.
- **`owl:sameAs` et la fermeture OWL 2 RL locale** : owlrl applique les règles
  `eq-ref`/`eq-rep` (réflexivité, symétrie, transfert des types et des propriétés
  à travers `sameAs`). Matérialisées telles quelles, elles créeraient des
  **clones fantômes** des entités Wikidata non chargées localement — chaque wilaya
  matcherait aussi son QID et les résultats des requêtes métier doubleraient
  (constaté : Q1 passait de 39 à 78 lignes). Choix retenu, documenté dans
  `build_and_run.py` (`infer`) : les liaisons `sameAs` sont **retirées pendant**
  la fermeture OWL 2 RL puis **réinjectées à l'identique** dans le graphe inféré.
  Elles restent donc interrogables (Q33, Q36, endpoint `/sparql`) mais le
  raisonnement local ne mixe pas des entités distantes non chargées — c'est la
  pratique standard : appliquer `eq-rep` n'a de sens que si le graphe distant est
  réellement réuni au graphe local.
- Impact sur les tests : **T1/T2/T3 restent inchangés et tous réussis**
  (vérifié après régénération) ; les comptes attendus des requêtes métier
  (Q1 : 39, Q3 : 12, Q14 : 22…) sont **inchangés**.

## 6. Exploitation (interface + SPARQL)

- `index.html` : section « Correspondances externes » refondue (filtre par source et
  par type, URI cliquables dans un nouvel onglet, date de vérification) ;
- endpoint `/doc/<ressource>` : les correspondances apparaissent avec un badge de type
  et un lien externe ouvrant la ressource originale ;
- requêtes **Q33** (inventaire des correspondances par source), **Q34** (AGROVOC),
  **Q35** (fédérée AGROVOC : libellés FR des concepts alignés), **Q36** (fédérée
  Wikidata : libellés FR des wilayas alignées via `owl:sameAs`) — les requêtes
  fédérées gèrent l'indisponibilité des services distants (le graphe local reste
  exploitable sans réseau : repli documenté dans les commentaires des `.rq`) ;
- **révision du 07/12 — requêtes d'EXPLOITATION métier des alignements (Q53–Q56)** :
  **Q53** projette l'entité Wikidata dans la couverture organisme × wilaya (le QID
  devient une colonne du tableau de bord), **Q54** dresse la carte d'identité LOD
  multi-sources de chaque concept instancié (AGROVOC + DBpedia), **Q55** fédère
  Wikidata sur les COMMUNES exploitées (libellés arabes), **Q56** fédère DBpedia
  pour la fiche multilingue FR/EN/AR des machines et cultures alignées. Note
  technique Q56 : le push-down VALUES de rdflib n'envoie qu'une liaison quand la
  variable locale est multi-valuée (exactMatch AGROVOC ET DBpedia sur le même
  concept) — les IRIs cibles sont bornées par un bloc VALUES INLINE dans le
  SERVICE (contournement documenté dans `queries/Q56.rq`).
