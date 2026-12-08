import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from .registry import ToolError

INITIAL_STATUS = "ouvert"

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    titre TEXT NOT NULL,
    description TEXT NOT NULL,
    priorite TEXT NOT NULL,
    statut TEXT NOT NULL,
    cree_le TEXT NOT NULL
)
"""


class TicketNotFoundError(ToolError):
    pass


class TicketStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection, connection:
            connection.execute(SCHEMA)

    def _connect(self):
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return closing(connection)

    def create(self, titre, description, priorite):
        created_at = datetime.now().isoformat(timespec="seconds")
        with self._connect() as connection, connection:
            cursor = connection.execute(
                "INSERT INTO tickets (titre, description, priorite, statut, cree_le) "
                "VALUES (?, ?, ?, ?, ?)",
                (titre, description, priorite, INITIAL_STATUS, created_at),
            )
        return self.get(cursor.lastrowid)

    def get(self, ticket_id):
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
        if row is None:
            raise TicketNotFoundError(f"Le ticket n°{ticket_id} n'existe pas.")
        return dict(row)
