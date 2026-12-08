import argparse
import uuid

from agent import Agent, Journal, OpenAICompatibleLLM
from demo import run_demos, update_readme
from ingestion import load_documents
from rag import ChromaStore, LocalEmbedder, Retriever, build_index
from settings import ROOT_DIR, Settings
from tools import TicketStore, ToolRegistry, build_tools

EXIT_WORDS = {"quitter", "exit", "quit"}


def ingest(settings, embedder):
    documents = load_documents(settings.corpus_dir)
    store = ChromaStore(settings.index_dir)
    count = build_index(documents, embedder, store, settings.chunk_size, settings.chunk_overlap)
    print(f"{len(documents)} pages découpées en {count} passages, indexés dans {settings.index_dir}")


def search(settings, embedder, query, k):
    retriever = Retriever(embedder, ChromaStore(settings.index_dir))
    for passage in retriever.search(query, k):
        print(f"\n[{passage['score']}] {passage['source']} — {passage['section']}")
        print(passage["texte"][:300])


def build_agent(settings, llm, embedder, log_file=None):
    retriever = Retriever(embedder, ChromaStore(settings.index_dir))
    tools = ToolRegistry(build_tools(retriever, TicketStore(settings.tickets_db)))
    journal = Journal(log_file or settings.log_file, uuid.uuid4().hex[:8])
    return Agent(
        llm,
        tools,
        journal,
        settings.system_prompt(),
        settings.max_iterations,
        settings.max_turns,
    )


def chat(agent, read=None):
    read = read or input
    print("Assistant FastAPI — tapez « quitter » pour sortir.")
    while True:
        try:
            question = read("\nVous > ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if question.lower() in EXIT_WORDS:
            break
        if question:
            print(f"\nAssistant > {agent.ask(question)}")


def demo(settings, llm, embedder):
    log_file = ROOT_DIR / "logs" / "demo.jsonl"
    log_file.unlink(missing_ok=True)
    content = run_demos(lambda: build_agent(settings, llm, embedder, log_file))
    update_readme(ROOT_DIR / "README.md", content)
    print(f"Démonstrations écrites dans README.md, journal complet dans {log_file}")


def parse_arguments(argv):
    parser = argparse.ArgumentParser(description="Assistant de support technique FastAPI")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("ingest", help="découper et indexer le corpus")
    commands.add_parser("chat", help="discuter avec l'assistant")
    search_parser = commands.add_parser("search", help="tester la recherche documentaire seule")
    search_parser.add_argument("query")
    search_parser.add_argument("-k", type=int, default=4)
    commands.add_parser("demo", help="rejouer les trois démonstrations et mettre à jour le README")
    return parser.parse_args(argv)


def main(argv=None, settings=None, llm=None, embedder=None):
    arguments = parse_arguments(argv)
    settings = settings or Settings()
    embedder = embedder or LocalEmbedder()
    if arguments.command == "ingest":
        ingest(settings, embedder)
    elif arguments.command == "search":
        search(settings, embedder, arguments.query, arguments.k)
    else:
        llm = llm or OpenAICompatibleLLM.from_settings(settings)
        if arguments.command == "chat":
            chat(build_agent(settings, llm, embedder))
        else:
            demo(settings, llm, embedder)


if __name__ == "__main__":
    main()
