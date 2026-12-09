# Stratégie de tests

## 1. Objectifs

Les tests doivent garantir, sans réseau ni clé d'API, que :

- le corpus est correctement lu, nettoyé et découpé ;
- chaque outil fait ce qu'il annonce et rejette les arguments invalides ;
- l'agent enchaîne correctement raisonnement, appel d'outil, observation et réponse ;
- aucune panne (outil, argument, LLM) n'interrompt une session.

Ils s'exécutent en une seule commande, en une quinzaine de secondes, et produisent leur rapport de couverture.

## 2. Niveaux de tests

| Niveau | Ce qui est testé | Composants réels | Composants simulés | Dossier |
| --- | --- | --- | --- | --- |
| Unitaire | Une fonction ou une classe isolée : ingestion, découpage, base vectorielle, outils, client LLM, journal, configuration | Code testé, SQLite et Chroma dans un dossier temporaire | Modèle d'embedding, client OpenAI | `tests/unit/` |
| Intégration | L'agent complet, de la question à la réponse, et les commandes `ingest`, `search`, `chat`, `demo` | Boucle de décision, registre et outils, Chroma, SQLite, journal, prompt système versionné | LLM (réponses rejouées), modèle d'embedding | `tests/integration/` |

Il n'y a pas de test de bout en bout contre un vrai LLM dans la suite automatique : sa réponse n'est ni déterministe ni gratuite. Ce niveau est couvert par les trois démonstrations du README, rejouables avec `assistant demo`, dont les logs sont versionnés dans `logs/demo.jsonl`.

## 3. Doubles de test

| Double | Rôle | Pourquoi |
| --- | --- | --- |
| `ScriptedLLM` (`tests/fakes.py`) | Rejoue une liste de réponses préparées (appel d'outil, réponse finale ou exception) et garde chaque requête reçue | Réponses déterministes ; permet de vérifier ce que l'agent envoie au LLM (historique, observations, outils proposés) |
| `FakeEmbedder` (`tests/fakes.py`) | Sac de mots haché sur 64 dimensions | Évite le téléchargement du modèle ONNX (80 Mo) et reste assez discriminant pour vérifier le classement des passages |
| Faux client OpenAI (`tests/unit/test_llm.py`) | Renvoie une réponse ou lève une vraie exception du SDK `openai` | Vérifie la normalisation des réponses et la traduction des pannes en `LLMUnavailableError` |

Chroma et SQLite ne sont **pas** simulés : ils tournent dans le dossier temporaire de chaque test (`tmp_path`), ce qui teste réellement la persistance et les requêtes.

## 4. Périmètre couvert

| Module | Tests | Points vérifiés |
| --- | --- | --- |
| `ingestion/loader.py` | `test_ingestion.py` (4) | Nettoyage de la syntaxe propre à la doc FastAPI, lecture récursive, fichiers ignorés, dossier absent, corpus réel ≥ 30 pages |
| `ingestion/chunker.py` | `test_chunker.py` (12) | Titres de section hiérarchiques, `#` de code ignorés, taille maximale, chevauchement, couverture complète du texte, coupe sur paragraphe, paramètres invalides, identifiants uniques |
| `rag/` | `test_rag.py` (8) | Pertinence du premier passage, limite `k`, requête vide, index vide, reconstruction de l'index |
| `tools/` | `test_tools.py` (27) | Les trois outils un par un : cas nominal, valeurs par défaut, arguments invalides sans écriture en base, ticket introuvable, outil inconnu, JSON illisible, panne inattendue, schémas JSON exposés au LLM |
| `agent/llm.py` | `test_llm.py` (9) | Réponse finale, appels d'outils, quatre types de panne d'API, appel d'outil refusé par le fournisseur distingué d'une panne, configuration du client (délai, nouveaux essais) |
| `agent/journal.py`, `agent/loop.py`, `settings.py` | `test_journal_settings.py` (8) | Une ligne JSON par étape, filtrage par session, troncature, fenêtre de mémoire par tours complets, lecture de l'environnement et du prompt |
| Agent complet | `integration/test_agent.py` (14) | Réponse appuyée sur la recherche, contenu des logs, mémoire sur plusieurs tours, fenêtre de mémoire, refus hors périmètre, boucle bornée, appels multiples, cas d'erreur, appel refusé par le fournisseur renvoyé au LLM |
| Ligne de commande | `integration/test_cli.py` (9) | `ingest`, `search`, `chat` (saisie simulée, arrêt propre), `demo` (README et logs générés), commande inconnue |

## 5. Cas d'erreur exigés

| Cas | Tests | Comportement attendu |
| --- | --- | --- |
| Outil en échec | `test_tool_failure_does_not_stop_the_agent`, `test_unexpected_tool_crash_does_not_stop_the_agent`, `test_registry_turns_an_unexpected_tool_crash_into_an_error` | L'erreur devient une observation `{"statut": "erreur", ...}` transmise au LLM, l'étape est journalisée en erreur, l'agent répond |
| Argument invalide | `test_invalid_argument_is_reported_to_the_llm_which_corrects_it`, `test_create_ticket_tool_rejects_invalid_arguments_without_writing`, `test_search_tool_rejects_invalid_arguments`, `test_get_ticket_tool_rejects_invalid_ids`, `test_tool_call_rejected_by_the_provider_is_fed_back_to_the_llm`, `test_tool_call_rejected_by_the_provider_is_not_an_outage` | La validation Pydantic refuse l'appel, rien n'est écrit, le LLM reçoit le détail et peut corriger. Un refus du fournisseur (Groq valide aussi les arguments) suit le même chemin : il est renvoyé au LLM, journalisé `appel_outil_refuse`, et n'est pas traité comme une panne |
| LLM indisponible | `test_llm_unavailable_gives_a_fallback_answer_and_the_session_goes_on`, `test_llm_unavailable_after_a_tool_call`, `test_chat_turns_api_failures_into_llm_unavailable` | Message de secours, événement `erreur_llm` journalisé, la session reste utilisable à la question suivante |

## 6. Hors périmètre

- La **qualité** des réponses d'un vrai LLM : elle n'est pas déterministe ; elle est observée dans les démonstrations.
- Le modèle d'embedding ONNX lui-même : on ne teste que l'adaptateur `LocalEmbedder`.
- La disponibilité des fournisseurs (Groq, Mistral, OpenAI, Ollama).

## 7. Outils

- **pytest** : exécution, fixtures (`tmp_path`, `monkeypatch`, `capsys`), paramétrage des cas.
- **pytest-cov** (coverage.py) : couverture des lignes et des branches de `src/`.
- Configuration dans `pyproject.toml` (`[tool.pytest.ini_options]`) : chemins d'import, options de couverture, seuil.

## 8. Exécution

```bash
pytest
```

Cette commande lance les 91 tests, affiche la couverture ligne à ligne, écrit le rapport dans
[`docs/couverture.md`](couverture.md) et **échoue si la couverture de `src/` passe sous 70 %**
(`--cov-fail-under=70`).

## 9. Résultats

Au 09/12/2026 : **91 tests réussis, couverture de `src/` à 99 %** (lignes et branches),
détail dans [`docs/couverture.md`](couverture.md).
