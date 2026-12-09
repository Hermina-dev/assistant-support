import json

START_MARKER = "<!-- DEMOS:DEBUT -->"
END_MARKER = "<!-- DEMOS:FIN -->"

CONVERSATIONS = [
    (
        "Question sur la documentation, création puis suivi d'un ticket (mémoire de session)",
        [
            "Comment rendre un paramètre de requête optionnel avec FastAPI ?",
            "Ouvre un ticket de priorité haute pour qu'on ajoute cet exemple à notre wiki interne.",
            "Où en est ce ticket ?",
        ],
    ),
    (
        "Demande hors périmètre",
        ["Donne-moi une recette de blanquette de veau."],
    ),
    (
        "Erreur d'outil et argument invalide",
        [
            "Quel est l'état du ticket 9999 ?",
            "Crée alors un ticket intitulé exactement « CORS », priorité normale : la page "
            "sur les CORS ne dit pas comment autoriser tous les domaines.",
        ],
    ),
]


def run_demos(build_agent):
    sections = []
    for number, (title, questions) in enumerate(CONVERSATIONS, start=1):
        agent = build_agent()
        exchanges = [(question, agent.ask(question)) for question in questions]
        sections.append(render_conversation(number, title, exchanges, agent.journal.read()))
    return "\n\n".join(sections)


def render_conversation(number, title, exchanges, records):
    lines = [f"### Démonstration {number} — {title}", ""]
    for question, answer in exchanges:
        lines += [f"**Utilisateur :** {question}", "", f"**Assistant :** {answer}", ""]
    lines += [
        f"<details><summary>Trace de logs (session <code>{records[0]['session']}</code>)</summary>",
        "",
        "```json",
    ]
    lines += [json.dumps(record, ensure_ascii=False) for record in records]
    lines += ["```", "", "</details>"]
    return "\n".join(lines)


def update_readme(readme_path, content):
    text = readme_path.read_text(encoding="utf-8")
    before, start, rest = text.partition(START_MARKER)
    _, end, after = rest.partition(END_MARKER)
    if not start or not end:
        raise ValueError(f"Marqueurs {START_MARKER} / {END_MARKER} absents de {readme_path}")
    readme_path.write_text(f"{before}{START_MARKER}\n{content}\n{END_MARKER}{after}", encoding="utf-8")
