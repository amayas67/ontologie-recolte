# Ontologie « Récolte » — M2 SII

Ontologie OWL 2 DL modélisant la **récolte des céréales en Algérie** — les **5 cultures du
formulaire en ligne** (blé dur, blé tendre, orge, triticale, avoine) — ancrée sur la plateforme
officielle **[hassad.dz](https://hassad.dz)** et **alignée sur le diagramme cible de l'équipe**. **Classe `Carte`** — la carte fellah est recensée dans l'ABox
(`numeroCarte` [1..1], `possedeCarte`/`estPorteePar`) ; à la soumission d'une DEMANDE
l'agriculteur saisit son **numéro de carte (رقم البطاقة)** et le raisonneur vérifie
qu'elle est **déjà recensée** avec les **mêmes informations** que le formulaire. **Champ `aCarteFellah : boolean [1..1]`** + règles `∀faitePar` (demande = titulaires,
déclaration = non-titulaires) ; organismes par canal (**CCLS/AGRODRIVE** pour les demandes,
**DSA** pour les déclarations ; `traiteePar` **INFÉRÉE** par les règles R1/R2 d'après la wilaya, contraintes `∀traiteePar` de cohérence) ; géographie `situeeDans` (Parcelle→Commune)
puis `dansWilaya` (Commune→Wilaya) ; stades `laiteux/pateux/complet/pretRecolte` (énumération DataOneOf) — collectés par les **DEUX formulaires depuis la
révision du 05/12** (`stadeMaturite` [1..1] sur `OperationRecolte` : une déclaration attribuée
d'une carte est **convertible en demande**) ; statuts
français (« en attente », « en cours », « traitée », « rejetée ») ; `machineCompatibleSuggeree`
**INFÉRÉES** par la chaîne `concerneParcelle ∘ cultiveeEn ∘ compatibleAvec⁻` : le raisonneur
suggère SOUVENT PLUSIEURS machines compatibles (2 par espèce) — le back-office admin n'affiche
QU'ELLES ; `machineAffectee` = affectation définitive, **DÉCISION de l'administrateur** qui
choisit UNE des machines suggérées (ou rejette le dossier avec motif) — assertée, jamais
inférée. **REVENU ADMIN SUR LES CARTES (révision 05/12)** : le back-office
`/admin?profil=cartes` **ajoute/attribue** des cartes (numéro auto `CF-<wilaya>-<année>-<nom>`),
**voit** les cartes recensées (base + web) et **révoque** un titre (`rec:carteRevoquee` →
`CarteRevoquee`, lien titulaire coupé, numéro refusé au formulaire n°1) ; l'attribution à un
déclarant **convertit ses déclarations en demandes** (`rec:declarationConvertie` : quantité
retirée, stade conservé, organisme ré-inféré par R1, machines suggérées). **GPS des parcelles OBLIGATOIRE** : latitude/longitude [1..1] (axiome minCardinality +
SHACL `ParcelleShape`). **ABox riche : 1900 individus — 58 wilayas officielles et leurs 1541 communes (données hassad.dz), chacune couverte par sa DSA et EXACTEMENT UN opérateur de moisson — sa CCLS (36 wilayas) OU AGRODRIVE (22 wilayas : Bordj, Batna + 20 nouvelles dont Sétif, Constantine, Alger, Oran…), jamais les deux (dont 16 cartes fellah recensées)**
(dont les DEUX scénarios du diagramme : karim/demande1 et yamina/declaration1 à Tébessa).
**Révision « parc » du 06/12** : toute machine est compatible avec AU MOINS une culture
(axiome `Machine ⊑ ∃compatibleAvec.Culture` + SHACL `ParcMachineShape` + garde du
back-office) ; les moissonneuses portent la sous-propriété `moissonCompatibleAvec`
(seule suivie par la chaîne de suggestion — les engins compatibles ne sont jamais suggérés) ;
**une machine n'est affectée qu'à UN SEUL agriculteur à la fois**
(`machineAffectee` inverse-fonctionnelle + SHACL `AffectationUniqueShape` + garde
`/admin/decision` ; le **menu de décision ne propose que les machines
compatibles ET disponibles** — une machine déjà affectée à un autre dossier
est exclue du choix, le back-office montre les machines affectées avec leur
agriculteur associé (le **NOM** de l'agriculteur, jamais sa référence
`agri_WEBxxx`), et c'est l'**ADMINISTRATEUR** qui décide de les
**REPRENDRE** — `rec:machineReprise`, la machine redevient disponible et
réapparaît dans le menu).
**56 requêtes de compétence** (queries/Q1.rq … Q56.rq — Q32 : cartes recensées ;
**Q37–Q52, révision « requêtes » du 05/12** : machines disponibles, machine affectée
par personne, agriculteurs avec/sans carte, machines jamais affectées, dossiers rejetés
avec motif, statuts par canal, déclarations par stade, travail réalisé par machine,
agriculteurs multi-wilayas, communes multi-parcelles, wilayas non exploitées, calendrier
mensuel, bilan workflow complet, top machines, garde « ABox canonique sans patch web » ;
**Q53–Q56, révision « ontologies externes » du 07/12** : couverture des organismes par
wilaya AVEC l'entité Wikidata alignée (Q53), carte d'identité LOD multi-sources des
concepts — AGROVOC + DBpedia (Q54), fédérée Wikidata COMMUNES avec libellés arabes
(Q55), fédérée DBpedia des machines/cultures alignées en FR/EN/AR (Q56) —
l'ABox porte aussi les DÉCISIONS admin correspondantes : `machineAffectee` sur les
demandes « traitée », `motifRejet` sur les dossiers « rejetée »).

## Arborescence du dépôt

```
ontologie-recolte/
├── build_and_run.py        # construit l'ontologie, exporte, raisonne, teste, requête
├── visualize.py            # génère les 5 schémas Graphviz (sortie/*.dot + .png + .svg)
├── endpoint.py             # SERVEUR Linked Data réel (SPARQL + LOD + hassad interactif)
├── Dockerfile              # déploiement réel : image Docker autonome (gunicorn)
├── render.yaml             # déploiement réel : Render.com (TLS + domaine permanents)
├── requirements.txt        # rdflib, owlrl, flask, gunicorn
├── requirements-dev.txt    # pyshacl (volet SHACL de T3, optionnel)
├── recolte-shapes.ttl      # formes SHACL : aCarteFellah [1..1], CarteShape (numeroCarte [1..1], titulaire si carte ACTIVE), stade de maturité des DEUX formulaires, stades et statuts du diagramme cible, ParcMachineShape (toute machine ≥ 1 culture compatible), AffectationUniqueShape (une machine = un seul agriculteur à la fois)
├── generer_lod.py          # génère recolte.html (1 fiche par URI locale, ancre = fragment — /recolte sur Pages) + l'export statique recolte.owl (RDF/XML)
├── recolte.html            # documentation LOD de toutes les URI (servie à /recolte par GitHub Pages/Jekyll pretty URL — ancre par fragment : …/recolte#declar_B03 y ouvre la fiche)
├── recolte.ttl             # ontologie assertée (Turtle) — SOURCE DE VÉRITÉ UNIQUE : canon ∪ web ∪ ajouts manuels (miroir _persist, ouvrable dans Protégé) ; l'ancien recolte.owl (redondance RDF/XML) est supprimé depuis le 07/12
├── recolte_infere.ttl      # graphe après inférence (fermeture CANONIQUE — chargé par l'endpoint)
├── recolte_web.ttl         # (généré) store vivant des soumissions — source du miroir ci-dessus
├── index.html              # documentation publiée (GitHub Pages)
├── queries/                # Q1.rq … Q56.rq (56 requêtes de compétence)
├── sortie/                 # 5 schémas Graphviz (Figures 1–5 du rapport)
├── tests/                  # test_cartes.py (86/86 : stades, cartes admin, conversion, parc machines, affectation unique + reprise, requêtes sans doublons, miroir ABox, équivalence + latence), guide Protégé, captures
├── README.md
└── RAPPORT.md              # rapport complet (Partie 01 + Partie 02)
```

## Installation

```bash
python -m venv venv && source venv/bin/activate   # optionnel
pip install -r requirements.txt
```

## Exécution

### 1. Construire, raisonner, tester, requêter
```bash
python build_and_run.py
```
Produit `recolte.ttl` (TTL unique), `recolte_infere.ttl`, puis affiche :

`python generer_lod.py` régénère la documentation LOD `recolte.html`
(une fiche par URI locale du canon + alignements : ontologie, classes,
propriétés, individus — ancre = fragment exact, liens internes cliquables,
correspondances Wikidata/AGROVOC sortantes) et l'export statique
`recolte.owl` (RDF/XML pour Protégé ; le TTL reste la source de vérité).
Sur GitHub Pages, `recolte.html` est servi à l'URL `/recolte` : l'IRI de
l'ontologie `…/ontologie-recolte/recolte` répond donc en HTML, et chaque
URI à fragment (`…/recolte#declar_B03`) positionne le navigateur sur la
fiche correspondante. Aucun backend : pages 100 % statiques.
- **T1** : 37 vérifications — les DEUX scénarios du diagramme (dont 5 vérifications
  sur les cartes recensées : une par titulaire, inverses estPorteePar, numéro
  retrouvé par la requête de vérification, unicité des numerosCarte) (machine inférée pour demande1,
  AUCUNE machine pour declaration1), **stades de maturité sur les DEUX canaux (révision 05/12 :
  les 40 opérations — 20 demandes ET 20 déclarations — portent un stade de l'énumération,
  declaration1 « complet » donc convertible en demande)**, matérialisation des fillers hasValue (∀faitePar), règle
  ∀traiteePar.DSA, couverture couvreWilaya, **DÉCISIONS admin assertées (machineAffectee
  sur les demandes « traitée », motifRejet sur les « rejetée » — machineAffectee toujours
  parmi les machines suggérées)**, cohérence (ASK carte et organisme = faux) ;
- **T2** : les SIX conflits métier — les 4 du diagramme (demandeur qui déclare, déclarante
  qui demande, déclaration traitée par une CCLS, demande traitée par une DSA) + 2 conflits de cartes
  (carte recensée donnée à une non-titulaire ; numéro de carte recensé en double) + aucun
  faux positif sur la réutilisation du même canal ;
- **Q1–Q56** : les requêtes de compétence sur le graphe inféré (chaînes/inférences, agrégations,
  fédérées Wikidata/DBpedia, workflow) — dont **Q37–Q52 (révision « requêtes » du 05/12)** :
  Q37 machines disponibles (18 : type, CULTURES compatibles listées par
  GROUP_CONCAT, nb de cultures, affectations — ≤ 1 par machine, une seule
  affectation par agriculteur à la fois), Q38 machine
  affectée par personne (6 décisions), Q39/Q40 agriculteurs sans/avec carte (14/16),
  Q41 machines jamais affectées (12), Q42 dossiers rejetés avec motif (3), Q43 statuts
  par canal (7), Q44 déclarations par stade (4), Q45 travail réalisé par machine (6),
  Q46 agriculteurs multi-wilayas (4), Q47 communes multi-parcelles (14), Q48 wilayas
  sans opération (48), Q49 calendrier mensuel (4 mois), Q50 bilan workflow complet
  (40 dossiers), Q51 top machines par affectations (5), Q52 garde « ABox canonique
  sans patch web » (VIDE) ;

### 2. Générer les 5 schémas Graphviz
```bash
python visualize.py
```
Produit dans `sortie/` : `01_hierarchie_classes`, `02_tbox_relations`, `03_abox_faits`,
`04_raisonneur_inferences`, `05_raisonneur_conflit` (sources `.dot` + rendus `.png` et `.svg`),
intégrés comme **Figures 1–5** du rapport et de la documentation. Re-quiert `dot` (Graphviz) dans
le PATH pour le rendu PNG/SVG ; sinon seuls les `.dot` sont écrits.

### 3. Lancer le serveur Linked Data réel
```bash
python endpoint.py           # dev -> http://127.0.0.1:5000
# production (WSGI) :
gunicorn --workers 1 --threads 4 -b 0.0.0.0:$PORT endpoint:app
```

| Route | Rôle |
|---|---|
| `GET /` | Console SPARQL interactive (**35 exemples cliquables** : Q1–Q15, **Q37–Q52** — machines disponibles, machine affectée par personne, avec/sans carte… — Q32 + 2 gardes ASK) |
| `GET /hassad` | **Les deux formulaires hassad.dz** (5 cultures, wilaya+commune, **GPS obligatoires** et **stade de maturité et quantité estimée des DEUX canaux (révision 07/12) ; gardes anti-doublons (audit OWL ↔ endpoint du 07/12) : re-soumission identique refusée (double dépôt) et coordonnées GPS déjà portées par la parcelle d'un AUTRE agriculteur refusées (conflit foncier)**, machines suggérées inférées), validés en direct par le raisonneur OWL 2 RL |
| `POST /hassad/demande` | Formulaire n°1 fidèle au site (hectares, wilaya par code, **GPS obligatoire**) : triplets + **machines compatibles INFÉRÉES (liste)** + référence de suivi + statut « Nouvelle » + verdict ; **carte révoquée → refus explicite** |
| `POST /hassad/declaration` | Formulaire n°2 fidèle au site (hectares, quintaux, **GPS obligatoire**, **stade de maturité** depuis la révision 05/12) : cohérence OWL (scénario T2) + garde monde ouvert + référence de suivi |
| `GET/POST /sparql` | Endpoint SPARQL (JSON simplifié `{vars, rows}` / `{boolean}`, pas le format W3C + CORS) sur le **graphe vivant** |
| `GET /admin` | **Back-office admin** — **accès libre, sans identifiants** : choix d'un organisme (CCLS/DSA/AGRODRIVE), de la **section cartes fellah** ou de la **section maintenance** |
| `GET /admin?profil=cartes` | **Section cartes fellah** (révision 05/12) : recensement des cartes, ajout/attribut et révocation |
| `GET /admin/cartes` | **Cartes fellah recensées** (base ABox + web) : numéro, titulaire, date, source, **statut actif/révoquée** — JSON |
| `POST /admin/carte/ajout` | **Ajouter/attribuer une carte** (numéro auto `CF-<wilaya>-<année>-<nom>` si vide) ; si le bénéficiaire avait fait des **déclarations sans carte, elles DEVIENNENT DES DEMANDES** (`rec:declarationConvertie` : quantité retirée, **stade conservé**, organisme ré-inféré par R1, machines suggérées) — cohérence vérifiée avant commit, rollback sinon |
| `POST /admin/carte/revocation` | **Révoquer une carte** : `rec:carteRevoquee = true` → typée `CarteRevoquee` (le titre reste recensé mais **n'est plus valable** : lien titulaire coupé, formulaire n°1 refuse le numéro, nouvelle carte réattribuable) |
| `GET /admin/dossiers/<org>` | Dossiers traités par l'organisme (`rec:traiteePar` **inférée** R1/R2) — JSON |
| `POST /admin/decision` | **Accepter en affectant une machine choisie PARMI les machines compatibles suggérées** (→ `rec:machineAffectee` + `statutTraitement "traitée"`) ou **rejeter avec motif obligatoire** (→ `"rejetée"` + `rec:motifRejet`), persisté dans `recolte_web.ttl` et **miroiré dans `recolte.ttl`**. **Garde « affectation unique » : refuse une machine DÉJÀ affectée à un autre dossier** (une machine = un seul agriculteur à la fois) |
| `GET /admin/machines` | Parc machines actif (base + web, hors machines retirées) — JSON, avec **occupation courante** (dossier + agriculteur associé) et disponibilité |
| `POST /admin/machine/ajout` | Ajouter une machine : nom + type réel + **compatibilités culture cochées** (≥ 1 OBLIGATOIRE — axiome `Machine ⊑ ∃compatibleAvec.Culture`) ; moissonneuse → sous-propriété `rec:moissonCompatibleAvec` (participe à la suggestion inférée), autre engin → `rec:compatibleAvec` (jamais suggéré) |
| `POST /admin/machine/suppression` | Retrait logique : `rec:machineSupprimee = true` → typée `MachineSupprimee` (disjointe de `Machine`), **n'est plus suggérée** pour les nouveaux dossiers |
| `POST /admin/machine/reprise` | **Reprise de machine (décision de l'ADMIN)** : `rec:machineReprise = true` sur le dossier → l'affectation est coupée du graphe vivant, la machine redevient **disponible** (l'historique canonique est conservé) |
| `GET /ontologie-recolte/recolte` | **Négociation de contenu** : Turtle / RDF-XML / JSON-LD selon `Accept`, sinon **303** vers la console |
| `GET /doc` · `GET /doc/<Concept>` | Vocabulaire déréférençable (pages HTML + `?format=ttl|rdf|jsonld`) |

Chaque soumission **acceptée** enrichit le graphe servi par `/sparql` (persisté dans
`recolte_web.ttl` et **MIROIRÉ dans `recolte.ttl`** (source de vérité unique depuis le 07/12 : `recolte.owl`, redondance RDF/XML, est supprimé — `/recolte.owl` redirige vers `/recolte.ttl`) — les ajouts de
l'endpoint sont écrits dans les fichiers owl/ttl de l'ontologie) ; une soumission qui
rend l'ontologie **incohérente est refusée**.
**Latence** : ~15,2 s → **~1,2 s par mutation** (fermeture **ciblée du delta** —
mini-moteur de règles équivalent à la fermeture owlrl complète, preuve O1 ;
maps TBox précalculées, parses mis en cache, repli owlrl complet au-delà de
2 500 nœuds).
Vérifié : **86/86** tests automatisés (`python tests/test_cartes.py` : verdicts hassad champ
par champ, machine et wilaya inférées, gardes d'incohérence, Q6/Q7, négociation de
contenu, `/doc`, cartes admin, conversion, parc machines, affectation unique + reprise,
requêtes sans doublons, **miroir ABox**, **équivalence fermeture ciblée/fermeture
complète + latence mesurée**) ; la règle « un seul opérateur CCLS/AGRODRIVE
+ une DSA par wilaya » (58 DSA + 36 CCLS + AGRODRIVE (22)) et le GPS obligatoire sont
garantis à la construction de l'ABox et contrôlés à chaque `build_and_run.py` (T1/T2/T3),
et **back-office v2 du 05/12 — UN PROFIL PAR WILAYA** : 116 cartes sur `/admin`
(36 CCLS + 58 DSA + **22 cartes « AGRODRIVE — <wilaya> »**, une par wilaya couverte) ;
le dashboard de chaque profil AGRODRIVE ne liste que les dossiers de SA wilaya
(`/admin?profil=Agrodrive_Setif` → uniquement Sétif, filtre serveur sur la chaîne
parcelle → commune → `dansWilaya`) ; l'ancien id `Agrodrive` reste résolu
(compatibilité des signets, premier profil wilaya).
**+ 86/86 tests des révisions « cartes & stades » (05/12), « parc machines », « correctif requêtes », « miroir ABox » et « optimisation de latence » (06/12)**
(`python tests/test_cartes.py`, client Flask en mémoire) : stade de maturité
obligatoire au formulaire n°2 et sur les 20 déclarations de l'ABox ; back-office
cartes (liste 16 + ajout avec numéro auto + refus carte active/doublon/wilaya) ;
**attribution à un déclarant → conversion de ses déclarations en demandes**
(yamina ABox : type, quantité retirée, stade conservé, CCLS ré-inférée par R1
au lieu de la DSA, 2 machines suggérées ; Salima web ; Brahim 2 déclarations
dont une via AGRODRIVE Sétif) ; titulaire qui redéclare → refus T2b ;
**révocation** (lien coupé, « CARTE RÉVOQUÉE » au formulaire n°1, réattribution
d'un nouveau numéro, demandes existantes conservées) ; décision admin possible
sur une demande convertie ; rechargement du graphe vivant (redémarrage simulé)
et SHACL conformes.

#### Déploiement en ligne (au choix)
```bash
# Docker — image autonome (PORT 8000)
docker build -t ontologie-recolte . && docker run -p 8000:8000 ontologie-recolte

# Render.com — gratuit, TLS inclus : pousser le dépôt puis « New + » → Blueprint ;
# le fichier render.yaml décrit déjà le service (gunicorn).
```

#### Correspondances externes Wikidata (`owl:sameAs`)

- **`recolte-alignements.ttl`** : 1 277 liaisons `owl:sameAs` vérifiées vers
  Wikidata — **58/58 wilayas** (P31=Q240601 + P300 `DZ-01`…`DZ-58`) et
  **1 219/1 541 communes** dont chaque cible est **typée `P31=Q2989398`
  « commune of Algeria »** et rattachée à la **bonne wilaya** (contrôle
  automatique type + wilaya sur chaque ligne). Cas particuliers : la commune
  d'Adrar (Q131624555, sans label arabe sur Wikidata) a été vérifiée à l'API
  (P31=Q2989398, P131=Adrar District) ; Aïn Meran est **exclue** (Wikidata la
  rattache à Relizane, le découpage officiel la place à Chlef). Les 321
  communes sans entité Wikidata typée correspondante restent volontairement
  sans `sameAs` (aucune correspondance inventée).
- Chargé par l'endpoint **après** la fermeture OWL 2 RL (pas de clones
  fantômes), interrogeable via `/sparql` :

```sparql
PREFIX rec: <https://amayas67.github.io/ontologie-recolte/recolte#>
PREFIX owl: <http://www.w3.org/2002/07/owl#>
SELECT ?c ?w WHERE { ?c a rec:Commune ; owl:sameAs ?w } LIMIT 10
```

### 4. Tests de consistance
```bash
python build_and_run.py        # T1/T2/T3 + exports recolte.ttl / .owl / recolte_infere.ttl
python tests/test_cartes.py    # 84/84 — endpoint vivant (formulaires, admin, requêtes, miroir)
```
`build_and_run.py` construit l'ontologie, l'exporte (Turtle + RDF/XML) et vérifie
T1 (inférences), T2 (détection de conflits), T3 (SHACL + limite du monde ouvert).
Le volet SHACL de T3 demande `pip install -r requirements-dev.txt` (sinon il est ignoré
et signalé `None`).
`tests/test_cartes.py` (**86/86**) couvre les formulaires et le graphe vivant : verdicts
hassad champ par champ, négociation de contenu, `/doc`, cartes admin, conversion
déclaration→demande, révocation/réattribution, parc machines, affectation unique +
reprise, requêtes sans doublons, **miroir ABox** (ajouts de l'endpoint écrits dans
`recolte.ttl`), **synchro bidirectionnelle** (ajout manuel dans `recolte.ttl` visible par l'endpoint : section S), **équivalence de la fermeture ciblée avec la
fermeture owlrl complète + latence mesurée** ; il laisse la sortie propre (`recolte_web.ttl` supprimé,
`recolte.ttl` restauré à l'octet près).

## Publication sur GitHub Pages — `ACTION HUMAIN`

L'agent a préparé tous les fichiers ; les commandes ci-dessous sont à exécuter par l'étudiant
sur sa machine, sur son compte **`amayas67`**.

```bash
# 1. Initialiser et versionner le dépôt local
git init
git add .
git commit -m "Ontologie Récolte — M2 SII (METHONTOLOGY, OWL 2 DL)"
git branch -M main

# 2. Créer le dépôt distant (depuis le navigateur ou gh CLI) :
#    https://github.com/new  ->  Owner: amayas67  ->  Name: ontologie-recolte  (Public, sans README)
#    Puis lier et pousser :
git remote add origin https://github.com/amayas67/ontologie-recolte.git
git push -u origin main
```

Activation de GitHub Pages :
1. Sur GitHub : **Settings → Pages**.
2. **Source : Deploy from a branch** → branche **`main`** → dossier **`/ (root)`** → **Save**.
3. Attendre ~1 min ; le site est publié à `https://amayas67.github.io/ontologie-recolte/`.
4. Vérifier que `https://amayas67.github.io/ontologie-recolte/recolte.ttl`
   est accessible : l'URI de l'ontologie (`…/recolte`) correspond alors à l'URL Pages.

> Limite assumée : GitHub Pages sert des fichiers **statiques** — pas de négociation de contenu
> 303 « vraie » Linked Data. Cette limite est **levée** par le serveur réel `endpoint.py`
> (§3 ci-dessus) : déployable en ligne via Docker ou Render pour un endpoint permanent.

## Validation dans Protégé + HermiT — `ACTION HUMAIN`

Voir le guide pas-à-pas : [`tests/PROTEGE_GUIDE.md`](tests/PROTEGE_GUIDE.md).
Résumé : ouvrir `recolte.ttl` dans Protégé (Fichier → Ouvrir — le Turtle se charge directement) → **Reasoner → HermiT → Start reasoner** → vérifier
la hiérarchie inférée (T1) et le conflit (T2). Déposer les 3 captures dans `tests/captures/`.

## Limites (honnêtes)

- GitHub Pages = vitrine statique (pas de 303 LOD) ; le serveur `endpoint.py` fournit la vraie
  négociation de contenu, déployable via Docker/Render (une instance hébergée à provisionner).
- `owlrl` = OWL 2 RL (sous-ensemble d'OWL 2 DL) ; la référence DL complète est HermiT dans Protégé.
- L'inconsistance **n'est pas levée en exception** par owlrl : détectée par requête `ASK`.
- Hypothèse du **monde ouvert**.
- Périmètre : ni stockage, ni prix, ni météo, ni transformation industrielle.

## Licence

Projet universitaire — usage pédagogique (M2 SII).
