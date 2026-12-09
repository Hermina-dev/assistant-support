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
- **LLM** : n'importe quelle API compatible OpenAI (Groq, Mistral, OpenAI, Ollama…), choisie dans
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
| `LLM_MAX_RETRIES` | `3` | Nouveaux essais après un quota dépassé (429) ou une erreur passagère |
| `CORPUS_DIR` / `INDEX_DIR` | `data/corpus` / `data/index` | Corpus et index vectoriel |
| `TICKETS_DB` | `data/tickets.db` | Base SQLite des tickets |
| `LOG_FILE` | `logs/agent.jsonl` | Journal des étapes de l'agent |
| `PROMPT_FILE` | `prompts/system_prompt.md` | Prompt système versionné |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `1000` / `150` | Découpage, en caractères |
| `MAX_ITERATIONS` | `5` | Plafond de la boucle de décision par question |
| `MAX_TURNS` | `10` | Tours de conversation gardés en mémoire |

`.env.example` est prêt pour Groq (`LLM_BASE_URL=https://api.groq.com/openai/v1`,
`LLM_MODEL=openai/gpt-oss-120b`) : il ne reste qu'à renseigner `LLM_API_KEY`. Les valeurs de
Mistral et d'OpenAI y figurent en commentaire.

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
| Arguments invalides | Validation Pydantic stricte (types, bornes, valeurs permises, champs inconnus refusés) ; l'erreur détaillée est renvoyée au LLM, qui peut corriger ; rien n'est écrit en base. Si le fournisseur refuse lui-même l'appel contre le schéma (Groq le fait), ce refus est aussi renvoyé au LLM (`appel_outil_refuse`) au lieu de passer pour une panne |
| Outil en échec | Toute exception d'outil devient une observation `{"statut": "erreur", ...}` : l'agent l'explique et la session continue |
| LLM indisponible | Après `LLM_MAX_RETRIES` nouveaux essais (quota dépassé, erreur passagère), les erreurs d'API (réseau, délai, 5xx, authentification) donnent un message de secours ; la question suivante est traitée normalement |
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
| `appel_outil_refuse` | `iteration`, `erreur` (refus du fournisseur, renvoyé au LLM) |
| `reponse` / `reponse_secours` / `plafond_atteint` | `iteration`, `contenu` |

Tous portent `horodatage`, `session` et `evenement`.

## Démonstrations

Les trois conversations ci-dessous sont produites par `assistant demo`, avec le modèle
configuré dans `.env`. Le journal complet est versionné dans
[`logs/demo.jsonl`](logs/demo.jsonl).

<!-- DEMOS:DEBUT -->
### Démonstration 1 — Question sur la documentation, création puis suivi d'un ticket (mémoire de session)

**Utilisateur :** Comment rendre un paramètre de requête optionnel avec FastAPI ?

**Assistant :** Pour rendre un paramètre de requête optionnel, il suffit de lui donner une valeur par défaut `None` (et d’utiliser un type qui accepte `None`, par ex. `str | None` ou `Optional[str]`). FastAPI détecte alors que le paramètre n’est pas requis :

```python
from fastapi import FastAPI
from typing import Optional

app = FastAPI()

@app.get("/items/")
def read_items(q: Optional[str] = None):
    # q sera None si le client ne le fournit pas
    return {"q": q}
```

Dans cet exemple :

* `q` est déclaré comme `Optional[str]` (ou `str | None` en Python 3.10+).  
* La valeur par défaut `= None` indique à FastAPI que le paramètre est optionnel ; il sera alors `None` lorsqu’il n’est pas présent dans la requête.

Cette approche est décrite dans la documentation : « by setting their default to `None` » [source : query-params.md] et « FastAPI will know that the value of `q` is not required because of the default value `= None` » [source : query-params-str-validations.md].

**Utilisateur :** Ouvre un ticket de priorité haute pour qu'on ajoute cet exemple à notre wiki interne.

**Assistant :** Le ticket a bien été créé :

- **Numéro** : 1  
- **Titre** : Ajouter exemple de paramètre de requête optionnel au wiki interne  
- **Priorité** : haute  
- **Statut** : ouvert  

Vous pouvez suivre son évolution ou le mettre à jour si besoin.

**Utilisateur :** Où en est ce ticket ?

**Assistant :** Le ticket **#1** est toujours **ouvert**. Aucun changement n’a encore été enregistré depuis sa création. Vous pouvez le suivre ou le mettre à jour si nécessaire.

<details><summary>Trace de logs (session <code>7cf9dc94</code>)</summary>

```json
{"horodatage": "2026-12-09T15:42:21.992", "session": "7cf9dc94", "evenement": "question", "contenu": "Comment rendre un paramètre de requête optionnel avec FastAPI ?"}
{"horodatage": "2026-12-09T15:42:22.454", "session": "7cf9dc94", "evenement": "llm", "iteration": 1, "outils_demandes": ["rechercher_documentation"], "texte": null, "duree_ms": 461.4}
{"horodatage": "2026-12-09T15:42:22.905", "session": "7cf9dc94", "evenement": "outil", "iteration": 1, "outil": "rechercher_documentation", "arguments": {"k": 4, "requete": "FastAPI optional query parameter"}, "statut": "ok", "resultat": "{\"statut\": \"ok\", \"resultat\": {\"passages\": [{\"source\": \"query-params.md\", \"section\": \"Query Parameters > Optional parameters\", \"texte\": \"The same way, you can declare optional query parameters, by setting their default to `None`:\\n\\nIn this case, the function parameter `q` will be optional, and will be `None` by default.\\n\\nAlso notice that **FastAPI** is smart enough to notice that the path parameter `item_id` is a path parameter and `q` is not, so, it's a query parameter.\", \"score\": 0.838}, {\"source\": \"query-params-str-validations.md\", \"section\": \"Query Parameters and String Validations\", \"texte\": \"**FastAPI** allows you to declare additional information and validation for your parameters.\\n\\nLet's take this application as example:\\n\\nThe query parameter `q` is of type `str | None`, that …", "duree_ms": 450.7}
{"horodatage": "2026-12-09T15:42:24.146", "session": "7cf9dc94", "evenement": "llm", "iteration": 2, "outils_demandes": [], "texte": "Pour rendre un paramètre de requête optionnel, il suffit de lui donner une valeur par défaut `None` (et d’utiliser un type qui accepte `None`, par ex. `str | None` ou `Optional[str]`). FastAPI détecte alors que le paramètre n’est pas requis :\n\n```python\nfrom fastapi import FastAPI\nfrom typing import Optional\n\napp = FastAPI()\n\n@app.get(\"/items/\")\ndef read_items(q: Optional[str] = None):\n    # q sera None si le client ne le fournit pas\n    return {\"q\": q}\n```\n\nDans cet exemple :\n\n* `q` est déclaré comme `Optional[str]` (ou `str | None` en Python 3.10+).  \n* La valeur par défaut `= None` indique à FastAPI que le paramètre est optionnel ; il sera alors `None` lorsqu’il n’est pas présent dans la requête.\n\nCette approche est décrite dans la documentation : « by setting their default to `None` » [source : query-params.md] et « FastAPI will know that the value of `q` is not required because of the default value `= None` » [source : query-params-str-validations.md].", "duree_ms": 1213.5}
{"horodatage": "2026-12-09T15:42:24.146", "session": "7cf9dc94", "evenement": "reponse", "iteration": 2, "contenu": "Pour rendre un paramètre de requête optionnel, il suffit de lui donner une valeur par défaut `None` (et d’utiliser un type qui accepte `None`, par ex. `str | None` ou `Optional[str]`). FastAPI détecte alors que le paramètre n’est pas requis :\n\n```python\nfrom fastapi import FastAPI\nfrom typing import Optional\n\napp = FastAPI()\n\n@app.get(\"/items/\")\ndef read_items(q: Optional[str] = None):\n    # q sera None si le client ne le fournit pas\n    return {\"q\": q}\n```\n\nDans cet exemple :\n\n* `q` est déclaré comme `Optional[str]` (ou `str | None` en Python 3.10+).  \n* La valeur par défaut `= None` indique à FastAPI que le paramètre est optionnel ; il sera alors `None` lorsqu’il n’est pas présent dans la requête.\n\nCette approche est décrite dans la documentation : « by setting their default to `None` » [source : query-params.md] et « FastAPI will know that the value of `q` is not required because of the default value `= None` » [source : query-params-str-validations.md]."}
{"horodatage": "2026-12-09T15:42:24.147", "session": "7cf9dc94", "evenement": "question", "contenu": "Ouvre un ticket de priorité haute pour qu'on ajoute cet exemple à notre wiki interne."}
{"horodatage": "2026-12-09T15:42:24.659", "session": "7cf9dc94", "evenement": "llm", "iteration": 1, "outils_demandes": ["creer_ticket"], "texte": null, "duree_ms": 512.2}
{"horodatage": "2026-12-09T15:42:24.702", "session": "7cf9dc94", "evenement": "outil", "iteration": 1, "outil": "creer_ticket", "arguments": {"description": "Demande d'ajouter un exemple de paramètre de requête optionnel dans FastAPI au wiki interne. L'exemple doit montrer comment déclarer un paramètre de type Optional[str] avec une valeur par défaut None, incluant le code Python illustratif. Priorité élevée pour mise à jour rapide du documentation interne.", "priorite": "haute", "titre": "Ajouter exemple de paramètre de requête optionnel au wiki interne"}, "statut": "ok", "resultat": {"statut": "ok", "resultat": {"id": 1, "titre": "Ajouter exemple de paramètre de requête optionnel au wiki interne", "description": "Demande d'ajouter un exemple de paramètre de requête optionnel dans FastAPI au wiki interne. L'exemple doit montrer comment déclarer un paramètre de type Optional[str] avec une valeur par défaut None, incluant le code Python illustratif. Priorité élevée pour mise à jour rapide du documentation interne.", "priorite": "haute", "statut": "ouvert", "cree_le": "2026-12-09T15:42:24"}}, "duree_ms": 41.8}
{"horodatage": "2026-12-09T15:42:25.279", "session": "7cf9dc94", "evenement": "llm", "iteration": 2, "outils_demandes": [], "texte": "Le ticket a bien été créé :\n\n- **Numéro** : 1  \n- **Titre** : Ajouter exemple de paramètre de requête optionnel au wiki interne  \n- **Priorité** : haute  \n- **Statut** : ouvert  \n\nVous pouvez suivre son évolution ou le mettre à jour si besoin.", "duree_ms": 577.2}
{"horodatage": "2026-12-09T15:42:25.280", "session": "7cf9dc94", "evenement": "reponse", "iteration": 2, "contenu": "Le ticket a bien été créé :\n\n- **Numéro** : 1  \n- **Titre** : Ajouter exemple de paramètre de requête optionnel au wiki interne  \n- **Priorité** : haute  \n- **Statut** : ouvert  \n\nVous pouvez suivre son évolution ou le mettre à jour si besoin."}
{"horodatage": "2026-12-09T15:42:25.280", "session": "7cf9dc94", "evenement": "question", "contenu": "Où en est ce ticket ?"}
{"horodatage": "2026-12-09T15:42:25.692", "session": "7cf9dc94", "evenement": "llm", "iteration": 1, "outils_demandes": ["consulter_ticket"], "texte": null, "duree_ms": 411.4}
{"horodatage": "2026-12-09T15:42:25.693", "session": "7cf9dc94", "evenement": "outil", "iteration": 1, "outil": "consulter_ticket", "arguments": {"ticket_id": 1}, "statut": "ok", "resultat": {"statut": "ok", "resultat": {"id": 1, "titre": "Ajouter exemple de paramètre de requête optionnel au wiki interne", "description": "Demande d'ajouter un exemple de paramètre de requête optionnel dans FastAPI au wiki interne. L'exemple doit montrer comment déclarer un paramètre de type Optional[str] avec une valeur par défaut None, incluant le code Python illustratif. Priorité élevée pour mise à jour rapide du documentation interne.", "priorite": "haute", "statut": "ouvert", "cree_le": "2026-12-09T15:42:24"}}, "duree_ms": 0.9}
{"horodatage": "2026-12-09T15:42:25.972", "session": "7cf9dc94", "evenement": "llm", "iteration": 2, "outils_demandes": [], "texte": "Le ticket **#1** est toujours **ouvert**. Aucun changement n’a encore été enregistré depuis sa création. Vous pouvez le suivre ou le mettre à jour si nécessaire.", "duree_ms": 278.2}
{"horodatage": "2026-12-09T15:42:25.972", "session": "7cf9dc94", "evenement": "reponse", "iteration": 2, "contenu": "Le ticket **#1** est toujours **ouvert**. Aucun changement n’a encore été enregistré depuis sa création. Vous pouvez le suivre ou le mettre à jour si nécessaire."}
```

</details>

### Démonstration 2 — Demande hors périmètre

**Utilisateur :** Donne-moi une recette de blanquette de veau.

**Assistant :** Je ne traite que les questions techniques sur FastAPI et la gestion de tickets de support. Je ne peux donc pas fournir de recette de cuisine.

<details><summary>Trace de logs (session <code>74ff5c60</code>)</summary>

```json
{"horodatage": "2026-12-09T15:42:26.010", "session": "74ff5c60", "evenement": "question", "contenu": "Donne-moi une recette de blanquette de veau."}
{"horodatage": "2026-12-09T15:42:26.475", "session": "74ff5c60", "evenement": "llm", "iteration": 1, "outils_demandes": [], "texte": "Je ne traite que les questions techniques sur FastAPI et la gestion de tickets de support. Je ne peux donc pas fournir de recette de cuisine.", "duree_ms": 463.8}
{"horodatage": "2026-12-09T15:42:26.475", "session": "74ff5c60", "evenement": "reponse", "iteration": 1, "contenu": "Je ne traite que les questions techniques sur FastAPI et la gestion de tickets de support. Je ne peux donc pas fournir de recette de cuisine."}
```

</details>

### Démonstration 3 — Erreur d'outil et argument invalide

**Utilisateur :** Quel est l'état du ticket 9999 ?

**Assistant :** Le ticket n° 9999 n’existe pas. Vérifiez le numéro du ticket ou indiquez‑moi si vous souhaitez ouvrir un nouveau ticket de support.

**Utilisateur :** Crée alors un ticket intitulé exactement « CORS », priorité normale : la page sur les CORS ne dit pas comment autoriser tous les domaines.

**Assistant :** Le titre que vous avez indiqué (« CORS ») ne respecte pas la contrainte minimale de 5 caractères requise pour créer un ticket.  
Pouvez‑vous préciser un titre un peu plus long (par exemple : « CORS – autoriser tous les domaines ») ?

<details><summary>Trace de logs (session <code>8feacd49</code>)</summary>

```json
{"horodatage": "2026-12-09T15:42:26.513", "session": "8feacd49", "evenement": "question", "contenu": "Quel est l'état du ticket 9999 ?"}
{"horodatage": "2026-12-09T15:42:26.921", "session": "8feacd49", "evenement": "llm", "iteration": 1, "outils_demandes": ["consulter_ticket"], "texte": null, "duree_ms": 406.9}
{"horodatage": "2026-12-09T15:42:26.922", "session": "8feacd49", "evenement": "outil", "iteration": 1, "outil": "consulter_ticket", "arguments": {"ticket_id": 9999}, "statut": "erreur", "resultat": {"statut": "erreur", "erreur": "Le ticket n°9999 n'existe pas."}, "duree_ms": 0.6}
{"horodatage": "2026-12-09T15:42:32.290", "session": "8feacd49", "evenement": "llm", "iteration": 2, "outils_demandes": [], "texte": "Le ticket n° 9999 n’existe pas. Vérifiez le numéro du ticket ou indiquez‑moi si vous souhaitez ouvrir un nouveau ticket de support.", "duree_ms": 5367.7}
{"horodatage": "2026-12-09T15:42:32.290", "session": "8feacd49", "evenement": "reponse", "iteration": 2, "contenu": "Le ticket n° 9999 n’existe pas. Vérifiez le numéro du ticket ou indiquez‑moi si vous souhaitez ouvrir un nouveau ticket de support."}
{"horodatage": "2026-12-09T15:42:32.290", "session": "8feacd49", "evenement": "question", "contenu": "Crée alors un ticket intitulé exactement « CORS », priorité normale : la page sur les CORS ne dit pas comment autoriser tous les domaines."}
{"horodatage": "2026-12-09T15:42:40.916", "session": "8feacd49", "evenement": "appel_outil_refuse", "iteration": 1, "erreur": "Tool call validation failed: tool call validation failed: parameters for tool creer_ticket did not match schema: errors: [`/titre`: minLength: got 4, want 5]"}
{"horodatage": "2026-12-09T15:42:51.379", "session": "8feacd49", "evenement": "llm", "iteration": 2, "outils_demandes": [], "texte": "Le titre que vous avez indiqué (« CORS ») ne respecte pas la contrainte minimale de 5 caractères requise pour créer un ticket.  \nPouvez‑vous préciser un titre un peu plus long (par exemple : « CORS – autoriser tous les domaines ») ?", "duree_ms": 10462.8}
{"horodatage": "2026-12-09T15:42:51.379", "session": "8feacd49", "evenement": "reponse", "iteration": 2, "contenu": "Le titre que vous avez indiqué (« CORS ») ne respecte pas la contrainte minimale de 5 caractères requise pour créer un ticket.  \nPouvez‑vous préciser un titre un peu plus long (par exemple : « CORS – autoriser tous les domaines ») ?"}
```

</details>
<!-- DEMOS:FIN -->

## Tests (module A5)

```bash
pytest
```

Cette seule commande lance les 91 tests unitaires et d'intégration (LLM simulé, sans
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
