import json

from pydantic import ValidationError


class ToolError(Exception):
    pass


class Tool:
    def __init__(self, name, description, arguments_model, function):
        self.name = name
        self.description = description
        self.arguments_model = arguments_model
        self.function = function

    def schema(self):
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.arguments_model.model_json_schema(),
            },
        }


def failure(message):
    return {"statut": "erreur", "erreur": message}


def parse_arguments(raw_arguments):
    if isinstance(raw_arguments, dict):
        return raw_arguments
    arguments = json.loads(raw_arguments or "{}")
    if not isinstance(arguments, dict):
        raise ValueError("un objet JSON est attendu")
    return arguments


def describe_validation_error(error):
    problems = []
    for item in error.errors():
        field = ".".join(str(part) for part in item["loc"]) or "arguments"
        problems.append(f"{field} : {item['msg']}")
    return "; ".join(problems)


class ToolRegistry:
    def __init__(self, tools):
        self._tools = {tool.name: tool for tool in tools}

    def names(self):
        return list(self._tools)

    def schemas(self):
        return [tool.schema() for tool in self._tools.values()]

    def run(self, name, raw_arguments):
        tool = self._tools.get(name)
        if tool is None:
            return failure(f"Outil inconnu : {name}. Outils disponibles : {', '.join(self._tools)}.")
        try:
            arguments = tool.arguments_model.model_validate(parse_arguments(raw_arguments))
        except ValidationError as error:
            return failure(f"Arguments invalides pour {name} : {describe_validation_error(error)}")
        except ValueError as error:
            return failure(f"Arguments illisibles pour {name} : {error}")
        try:
            return {"statut": "ok", "resultat": tool.function(arguments)}
        except ToolError as error:
            return failure(str(error))
        except Exception as error:
            # Une panne d'outil devient une observation pour le LLM : l'agent
            # doit pouvoir l'expliquer à l'utilisateur au lieu de s'arrêter.
            return failure(f"L'outil {name} a échoué : {error}")
