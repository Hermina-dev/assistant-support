# Source du corpus

- Logiciel : FastAPI (licence MIT)
- Documentation : section « Tutorial - User Guide » de la documentation officielle anglaise
- Dépôt : https://github.com/fastapi/fastapi, dossier `docs/en/docs/tutorial/`
- Commit : `0124309edd2a59c8413716739e267c4f4e6e2d14`
- Extraction : 08/12/2026, 51 pages Markdown copiées telles quelles dans `data/corpus/`

Les exemples de code de la documentation sont inclus par des directives
`{* ../../docs_src/... *}` qui pointent vers des fichiers hors corpus ; l'ingestion
les retire (voir `src/ingestion/loader.py`).
