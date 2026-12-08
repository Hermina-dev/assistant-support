# Assistant de support technique FastAPI

Assistant agentique en ligne de commande qui répond aux questions techniques sur
**FastAPI** à partir de sa documentation officielle, crée des tickets de support et en
suit l'état.

Travail réalisé pour l'épreuve de rattrapage du Mastère Data & IA (MD5) :
**socle commun, module A1 (Création d'agent) et module A5 (Tests logiciels).**

## Sommaire

1. [Fonctionnement](#fonctionnement)
2. [Installation](#installation)
3. [Configuration](#configuration)
4. [Lancement](#lancement)
5. [L'agent (module A1)](#lagent-module-a1)
6. [Démonstrations](#démonstrations)
7. [Tests (module A5)](#tests-module-a5)
8. [Structure du dépôt](#structure-du-dépôt)

## Fonctionnement

```
question ──► Agent ──► LLM (tool calling) ──► réponse
               │  ▲
     appel     │  │ observation
     d'outil   ▼  │
          ToolRegistry ── validation Pydantic
           ├── rechercher_documentation ──► Retriever ──► Chroma (51 pages, 589 passages)
           ├── creer_ticket ─────────────► SQLite
           └── consulter_ticket ─────────► SQLite
               │
               └──► logs/agent.jsonl (une ligne JSON par étape)
```

- **Corpus** : 51 pages du tutoriel officiel FastAPI (`data/corpus/`, source et commit dans
  [`data/SOURCE.md`](data/SOURCE.md)).
- **Ingestion** : nettoyage de la syntaxe propre à la doc, découpage par section puis par
  taille (1 000 caractères, chevauchement de 150), coupe de préférence entre deux paragraphes.
- **Recherche** : embeddings locaux `all-MiniLM-L6-v2` (ONNX, fournis par Chroma, sans clé
  d'API), similarité cosinus dans Chroma.
- **LLM** : n'importe quelle API compatible OpenAI (Mistral, OpenAI, Ollama…), choisie dans
  `.env`, sans changer le code.
- **Orchestration** : boucle de décision écrite à la main (`src/agent/loop.py`), sans
  framework.

## Installation

Prérequis : Python 3.10 ou plus récent, Git.

```bash
git clone <url-du-depot> assistant-support
cd assistant-support
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux / macOS
source .venv/bin/activate

pip install -r requirements.lock
pip install -e . --no-deps
```

`requirements.lock` fixe la version exacte de chaque dépendance ; `pyproject.toml` déclare les
dépendances directes. La commande `assistant` est alors disponible (sinon :
`python src/main.py …`).

## Configuration

```bash
cp .env.example .env      # Windows : copy .env.example .env
```

Puis renseigner au minimum la clé du LLM. Toutes les variables sont documentées dans
[`.env.example`](.env.example) :

| Variable | Défaut | Rôle |
| --- | --- | --- |
| `LLM_BASE_URL` | `https://api.mistral.ai/v1` | Adresse de l'API compatible OpenAI |
| `LLM_API_KEY` | vide | Clé d'API (inutile avec Ollama) |
| `LLM_MODEL` | `mistral-small-latest` | Modèle utilisé (il doit gérer le tool calling) |
| `LLM_TIMEOUT_SECONDS` | `60` | Délai maximal d'un appel au LLM |
| `CORPUS_DIR` / `INDEX_DIR` | `data/corpus` / `data/index` | Corpus et index vectoriel |
| `TICKETS_DB` | `data/tickets.db` | Base SQLite des tickets |
| `LOG_FILE` | `logs/agent.jsonl` | Journal des étapes de l'agent |
| `PROMPT_FILE` | `prompts/system_prompt.md` | Prompt système versionné |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `1000` / `150` | Découpage, en caractères |
| `MAX_ITERATIONS` | `5` | Plafond de la boucle de décision par question |
| `MAX_TURNS` | `10` | Tours de conversation gardés en mémoire |

Exemple avec un modèle local : `LLM_BASE_URL=http://localhost:11434/v1`,
`LLM_API_KEY=ollama`, `LLM_MODEL=qwen3` après `ollama pull qwen3`.

## Lancement

```bash
assistant ingest                          # découpe et indexe le corpus (à faire une fois)
assistant chat                            # conversation ; « quitter » pour sortir
assistant search "query parameters" -k 3  # teste la recherche seule, sans LLM
assistant demo                            # rejoue les 3 démonstrations et met à jour ce README
```

La première ingestion télécharge le modèle d'embedding (80 Mo, mis en cache dans
`~/.cache/chroma`).

## L'agent (module A1)

### Outils

| Outil | Arguments (validés par Pydantic) | Résultat |
| --- | --- | --- |
| `rechercher_documentation` | `requete` (3 à 300 caractères, en anglais), `k` (1 à 8, défaut 4) | Passages avec source, section, texte et score |
| `creer_ticket` | `titre` (5 à 120 car.), `description` (10 à 2 000 car.), `priorite` (`basse`, `normale`, `haute`, `critique` ; défaut `normale`) | Ticket créé, statut `ouvert` |
| `consulter_ticket` | `ticket_id` (entier ≥ 1) | Ticket (titre, description, priorité, statut, date) |

Le schéma JSON transmis au LLM est généré à partir du modèle Pydantic qui valide les
arguments : déclaration et validation ne peuvent pas diverger.

### Boucle de décision

Pour chaque question (`Agent.ask`, `src/agent/loop.py`) :

1. le LLM reçoit le prompt système, l'historique de la session et la liste des outils ;
2. s'il demande un ou plusieurs outils, chacun est validé puis exécuté, et son résultat est
   ajouté à l'historique comme observation ;
3. on recommence jusqu'à ce que le LLM réponde sans appeler d'outil ;
4. au-delà de `MAX_ITERATIONS` tours, l'agent s'arrête et demande de reformuler.

### Mémoire

L'historique complet (questions, appels d'outils, observations, réponses) est conservé
pendant toute la session. Seuls les `MAX_TURNS` derniers tours sont envoyés au LLM ; la
coupe se fait toujours au début d'un tour, pour ne jamais séparer un appel d'outil de son
résultat.

### Garde-fous

| Risque | Parade |
| --- | --- |
| Demande hors périmètre | Le prompt système ([`prompts/system_prompt.md`](prompts/system_prompt.md)) limite l'assistant à FastAPI et aux tickets et impose un refus sans appel d'outil |
| Arguments invalides | Validation Pydantic stricte (types, bornes, valeurs permises, champs inconnus refusés) ; l'erreur détaillée est renvoyée au LLM, qui peut corriger ; rien n'est écrit en base |
| Outil en échec | Toute exception d'outil devient une observation `{"statut": "erreur", ...}` : l'agent l'explique et la session continue |
| LLM indisponible | Les erreurs d'API (réseau, délai, 5xx, authentification) donnent un message de secours ; la question suivante est traitée normalement |
| Boucle infinie | Nombre d'itérations plafonné |
| Réponse inventée | Le prompt impose de s'appuyer sur les passages, de citer les sources et de dire quand la documentation ne répond pas |

### Journalisation

Chaque étape est écrite dans `logs/agent.jsonl` (une ligne JSON par événement, filtrable
par `session`) :

| Événement | Champs |
| --- | --- |
| `question` | `contenu` |
| `llm` | `iteration`, `outils_demandes`, `texte`, `duree_ms` |
| `outil` | `iteration`, `outil`, `arguments`, `statut`, `resultat` (tronqué à 800 caractères), `duree_ms` |
| `erreur_llm` | `iteration`, `erreur`, `duree_ms` |
| `reponse` / `reponse_secours` / `plafond_atteint` | `iteration`, `contenu` |

Tous portent `horodatage`, `session` et `evenement`.

## Démonstrations

Les trois conversations ci-dessous sont produites par `assistant demo`, avec le modèle
configuré dans `.env`. Le journal complet est versionné dans
[`logs/demo.jsonl`](logs/demo.jsonl).

<!-- DEMOS:DEBUT -->
_À générer avec `assistant demo` une fois la clé du LLM renseignée dans `.env`._
<!-- DEMOS:FIN -->

## Tests (module A5)

```bash
pytest
```

Cette seule commande lance les 88 tests unitaires et d'intégration (LLM simulé, sans
réseau), affiche la couverture et échoue sous 70 %. Couverture actuelle de `src/` : **99 %**.

- Stratégie : [`docs/strategie-tests.md`](docs/strategie-tests.md)
- Rapport de couverture : [`docs/couverture.md`](docs/couverture.md)

## Structure du dépôt

```
assistant-support/
├── README.md
├── .env.example            variables de configuration
├── pyproject.toml          dépendances, commande `assistant`, configuration pytest
├── requirements.lock       versions exactes des dépendances
├── docs/
│   ├── strategie-tests.md  module A5
│   └── couverture.md       rapport de couverture (généré par pytest)
├── prompts/
│   └── system_prompt.md    prompt système versionné
├── src/
│   ├── main.py             ligne de commande
│   ├── settings.py         lecture de la configuration
│   ├── demo.py             démonstrations
│   ├── ingestion/          lecture, nettoyage et découpage du corpus
│   ├── rag/                embeddings, index Chroma, recherche
│   ├── agent/              boucle de décision, client LLM, journal
│   └── tools/              registre, outils, base des tickets
├── data/
│   ├── SOURCE.md           provenance du corpus
│   └── corpus/             51 pages de la documentation FastAPI
├── logs/
│   └── demo.jsonl          journal des démonstrations
└── tests/
    ├── fakes.py            LLM simulé, embedder factice
    ├── conftest.py         fixtures
    ├── unit/
    └── integration/
```
