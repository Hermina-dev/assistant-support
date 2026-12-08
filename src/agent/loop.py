import json
import time

from .journal import readable_arguments, shorten
from .llm import LLMUnavailableError

UNAVAILABLE_MESSAGE = (
    "Le service de génération de réponses est indisponible pour le moment. "
    "Réessayez dans quelques instants."
)
LIMIT_MESSAGE = (
    "Je n'ai pas pu terminer le traitement en {limit} étapes. "
    "Pouvez-vous reformuler ou préciser votre demande ?"
)


def elapsed_ms(start):
    return round((time.perf_counter() - start) * 1000, 1)


def recent_turns(history, max_turns):
    # On coupe toujours au début d'un tour (message utilisateur) : un message
    # « tool » séparé de l'appel qui l'a demandé est rejeté par les API.
    user_positions = [index for index, message in enumerate(history) if message["role"] == "user"]
    if len(user_positions) <= max_turns:
        return list(history)
    return history[user_positions[-max_turns]:]


def assistant_message(reply):
    return {
        "role": "assistant",
        "content": reply["content"] or "",
        "tool_calls": [
            {
                "id": call["id"],
                "type": "function",
                "function": {"name": call["name"], "arguments": call["arguments"]},
            }
            for call in reply["tool_calls"]
        ],
    }


class Agent:
    def __init__(self, llm, tools, journal, system_prompt, max_iterations=5, max_turns=10):
        self.llm = llm
        self.tools = tools
        self.journal = journal
        self.system_prompt = system_prompt
        self.max_iterations = max_iterations
        self.max_turns = max_turns
        self.history = []

    def ask(self, question):
        self.history.append({"role": "user", "content": question})
        self.journal.write("question", contenu=question)
        for iteration in range(1, self.max_iterations + 1):
            reply = self._call_llm(iteration)
            if reply is None:
                return self._finish(UNAVAILABLE_MESSAGE, iteration, "reponse_secours")
            if not reply["tool_calls"]:
                return self._finish(reply["content"] or "", iteration, "reponse")
            self.history.append(assistant_message(reply))
            for call in reply["tool_calls"]:
                self._run_tool(call, iteration)
        message = LIMIT_MESSAGE.format(limit=self.max_iterations)
        return self._finish(message, self.max_iterations, "plafond_atteint")

    def _context(self):
        system = {"role": "system", "content": self.system_prompt}
        return [system] + recent_turns(self.history, self.max_turns)

    def _call_llm(self, iteration):
        start = time.perf_counter()
        try:
            reply = self.llm.chat(self._context(), self.tools.schemas())
        except LLMUnavailableError as error:
            self.journal.write(
                "erreur_llm", iteration=iteration, erreur=str(error), duree_ms=elapsed_ms(start)
            )
            return None
        self.journal.write(
            "llm",
            iteration=iteration,
            outils_demandes=[call["name"] for call in reply["tool_calls"]],
            texte=reply["content"],
            duree_ms=elapsed_ms(start),
        )
        return reply

    def _run_tool(self, call, iteration):
        start = time.perf_counter()
        result = self.tools.run(call["name"], call["arguments"])
        self.journal.write(
            "outil",
            iteration=iteration,
            outil=call["name"],
            arguments=readable_arguments(call["arguments"]),
            statut=result["statut"],
            resultat=shorten(result),
            duree_ms=elapsed_ms(start),
        )
        self.history.append({
            "role": "tool",
            "tool_call_id": call["id"],
            "content": json.dumps(result, ensure_ascii=False, default=str),
        })

    def _finish(self, answer, iteration, event):
        self.history.append({"role": "assistant", "content": answer})
        self.journal.write(event, iteration=iteration, contenu=answer)
        return answer
