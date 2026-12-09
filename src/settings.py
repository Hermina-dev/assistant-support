import os
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent


def project_path(name, default):
    return ROOT_DIR / os.getenv(name, default)


class Settings:
    def __init__(self):
        load_dotenv(ROOT_DIR / ".env")
        self.llm_base_url = os.getenv("LLM_BASE_URL", "https://api.mistral.ai/v1")
        self.llm_api_key = os.getenv("LLM_API_KEY", "")
        self.llm_model = os.getenv("LLM_MODEL", "mistral-small-latest")
        self.llm_timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "60"))
        self.llm_max_retries = int(os.getenv("LLM_MAX_RETRIES", "3"))
        self.corpus_dir = project_path("CORPUS_DIR", "data/corpus")
        self.index_dir = project_path("INDEX_DIR", "data/index")
        self.tickets_db = project_path("TICKETS_DB", "data/tickets.db")
        self.log_file = project_path("LOG_FILE", "logs/agent.jsonl")
        self.prompt_file = project_path("PROMPT_FILE", "prompts/system_prompt.md")
        self.chunk_size = int(os.getenv("CHUNK_SIZE", "1000"))
        self.chunk_overlap = int(os.getenv("CHUNK_OVERLAP", "150"))
        self.max_iterations = int(os.getenv("MAX_ITERATIONS", "5"))
        self.max_turns = int(os.getenv("MAX_TURNS", "10"))

    def system_prompt(self):
        return self.prompt_file.read_text(encoding="utf-8")
