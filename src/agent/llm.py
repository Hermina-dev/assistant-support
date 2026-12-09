import openai


class LLMUnavailableError(Exception):
    pass


class InvalidToolCallError(Exception):
    pass


def is_rejected_tool_call(error):
    # Certains fournisseurs (Groq) valident eux-mêmes les arguments d'outil contre
    # le schéma et refusent la réponse du modèle : ce n'est pas une panne.
    return isinstance(error, openai.BadRequestError) and error.code == "tool_use_failed"


def error_detail(error):
    body = error.body if isinstance(error.body, dict) else {}
    return body.get("message") or str(error)


class OpenAICompatibleLLM:
    def __init__(self, client, model):
        self._client = client
        self._model = model

    @classmethod
    def from_settings(cls, settings):
        client = openai.OpenAI(
            base_url=settings.llm_base_url,
            # Le SDK refuse une clé absente ; Ollama n'en demande aucune.
            api_key=settings.llm_api_key or "non-renseignee",
            timeout=settings.llm_timeout,
            max_retries=settings.llm_max_retries,
        )
        return cls(client, settings.llm_model)

    def chat(self, messages, tools):
        try:
            response = self._client.chat.completions.create(
                model=self._model, messages=messages, tools=tools, temperature=0
            )
        except openai.APIError as error:
            if is_rejected_tool_call(error):
                raise InvalidToolCallError(error_detail(error)) from error
            raise LLMUnavailableError(f"{type(error).__name__} : {error}") from error
        message = response.choices[0].message
        return {
            "content": message.content,
            "tool_calls": [
                {"id": call.id, "name": call.function.name, "arguments": call.function.arguments}
                for call in message.tool_calls or []
            ],
        }
