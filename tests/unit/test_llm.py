from types import SimpleNamespace

import httpx
import openai
import pytest

from agent import InvalidToolCallError, LLMUnavailableError, OpenAICompatibleLLM

REQUEST = httpx.Request("POST", "https://api.example.test/v1/chat/completions")


class FakeCompletions:
    def __init__(self, outcome):
        self.outcome = outcome
        self.received = None

    def create(self, **parameters):
        self.received = parameters
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


def fake_client(outcome):
    completions = FakeCompletions(outcome)
    return SimpleNamespace(chat=SimpleNamespace(completions=completions)), completions


def completion(content=None, tool_calls=None):
    message = SimpleNamespace(content=content, tool_calls=tool_calls)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def test_chat_returns_a_final_answer():
    client, completions = fake_client(completion(content="Bonjour"))
    llm = OpenAICompatibleLLM(client, "modele-test")

    reply = llm.chat([{"role": "user", "content": "Salut"}], tools=[{"type": "function"}])

    assert reply == {"content": "Bonjour", "tool_calls": []}
    assert completions.received["model"] == "modele-test"
    assert completions.received["tools"] == [{"type": "function"}]
    assert completions.received["temperature"] == 0


def test_chat_normalises_tool_calls():
    call = SimpleNamespace(
        id="abc", function=SimpleNamespace(name="consulter_ticket", arguments='{"ticket_id": 1}')
    )
    client, _ = fake_client(completion(tool_calls=[call]))

    reply = OpenAICompatibleLLM(client, "m").chat([], [])

    assert reply["tool_calls"] == [
        {"id": "abc", "name": "consulter_ticket", "arguments": '{"ticket_id": 1}'}
    ]


@pytest.mark.parametrize(
    "error",
    [
        openai.APIConnectionError(request=REQUEST),
        openai.APITimeoutError(request=REQUEST),
        openai.InternalServerError(
            "service indisponible", response=httpx.Response(503, request=REQUEST), body=None
        ),
        openai.AuthenticationError(
            "clé invalide", response=httpx.Response(401, request=REQUEST), body=None
        ),
    ],
)
def test_chat_turns_api_failures_into_llm_unavailable(error):
    client, _ = fake_client(error)

    with pytest.raises(LLMUnavailableError) as raised:
        OpenAICompatibleLLM(client, "m").chat([], [])

    assert type(error).__name__ in str(raised.value)


def bad_request(code, message):
    return openai.BadRequestError(
        f"Error code: 400 - {message}",
        response=httpx.Response(400, request=REQUEST),
        body={"message": message, "code": code},
    )


def test_tool_call_rejected_by_the_provider_is_not_an_outage():
    message = "tool call validation failed: [`/titre`: minLength: got 4, want 5]"
    client, _ = fake_client(bad_request("tool_use_failed", message))

    with pytest.raises(InvalidToolCallError) as raised:
        OpenAICompatibleLLM(client, "m").chat([], [])

    assert str(raised.value) == message


def test_other_bad_requests_stay_llm_unavailable():
    client, _ = fake_client(bad_request("context_length_exceeded", "too long"))

    with pytest.raises(LLMUnavailableError):
        OpenAICompatibleLLM(client, "m").chat([], [])


def test_from_settings_configures_the_openai_client(settings):
    settings.llm_base_url = "http://localhost:11434/v1"
    settings.llm_api_key = ""
    settings.llm_model = "qwen3"
    settings.llm_timeout = 12
    settings.llm_max_retries = 4

    llm = OpenAICompatibleLLM.from_settings(settings)

    assert str(llm._client.base_url) == "http://localhost:11434/v1/"
    assert llm._client.api_key == "non-renseignee"
    assert llm._client.timeout == 12
    assert llm._client.max_retries == 4
    assert llm._model == "qwen3"
