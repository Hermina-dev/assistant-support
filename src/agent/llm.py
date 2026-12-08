import openai


class LLMUnavailableError(Exception):
    pass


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
            max_retries=1,
        )
        return cls(client, settings.llm_model)

    def chat(self, messages, tools):
        try:
            response = self._client.chat.completions.create(
                model=self._model, messages=messages, tools=tools, temperature=0
            )
        except openai.APIError as error:
            raise LLMUnavailableError(f"{type(error).__name__} : {error}") from error
        message = response.choices[0].message
        return {
            "content": message.content,
            "tool_calls": [
                {"id": call.id, "name": call.function.name, "arguments": call.function.arguments}
                for call in message.tool_calls or []
            ],
        }
