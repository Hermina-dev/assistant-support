import hashlib
import json
import math
import re

from agent import LLMUnavailableError

DIMENSIONS = 64
WORD = re.compile(r"[a-zà-ÿ0-9_]+")

CORPUS = {
    "query-params.md": (
        "# Query Parameters\n\n"
        "Function parameters that are not path parameters are query parameters.\n\n"
        "## Optional parameters\n\n"
        "Declare an optional query parameter by setting its default to None."
    ),
    "security/oauth2.md": (
        "# OAuth2 with Password\n\n"
        "Use OAuth2PasswordBearer to receive a bearer token and secure your API."
    ),
    "cors.md": (
        "# CORS\n\n"
        "Use CORSMiddleware and allow_origins to accept requests from other domains."
    ),
}


class FakeEmbedder:
    """Sac de mots haché : déterministe, hors ligne, assez fidèle pour classer."""

    def embed(self, texts):
        return [self._vector(text) for text in texts]

    def _vector(self, text):
        vector = [0.0] * DIMENSIONS
        for word in WORD.findall(text.lower()):
            digest = hashlib.md5(word.encode("utf-8")).digest()
            vector[digest[0] % DIMENSIONS] += 1.0
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]


class ScriptedLLM:
    """LLM simulé : rejoue des réponses écrites à l'avance et garde les appels reçus."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def chat(self, messages, tools):
        self.calls.append({"messages": [dict(message) for message in messages], "tools": tools})
        if not self.replies:
            raise AssertionError("Le LLM simulé n'a plus de réponse préparée.")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def answer(text):
    return {"content": text, "tool_calls": []}


def tool_call(name, arguments, call_id="appel-1"):
    return {
        "content": None,
        "tool_calls": [{"id": call_id, "name": name, "arguments": json.dumps(arguments)}],
    }


def unavailable():
    return LLMUnavailableError("APIConnectionError : Connection error.")


def tool_messages(llm_call):
    return [json.loads(m["content"]) for m in llm_call["messages"] if m["role"] == "tool"]
