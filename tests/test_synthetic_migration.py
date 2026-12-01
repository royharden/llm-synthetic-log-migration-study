"""Exercise the pinned LLM migration sequence with fixed, synthetic rows."""

import hashlib
import os
from pathlib import Path
from types import ModuleType
import unittest

from sqlite_utils import Database


MIGRATIONS_SHA256 = "6b9c1ab975631b505ab74d61bd73c0b407fa1d92258e1cfeda4932110bc44656"


def load_pinned_migrations():
    checkout = os.environ.get("LLM_UPSTREAM")
    if not checkout:
        raise RuntimeError("Set LLM_UPSTREAM to the pinned LLM checkout")
    path = Path(checkout) / "llm" / "migrations.py"
    source = path.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(source).hexdigest() != MIGRATIONS_SHA256:
        raise RuntimeError("LLM migrations.py does not match the reference pin")
    migrations = ModuleType("pinned_llm_migrations")
    exec(compile(source, str(path), "exec"), migrations.__dict__)
    # Keep the sequence centered on the legacy response-log schema.
    names = [apply.__name__ for apply in migrations.MIGRATIONS]
    end_index = names.index("m013_usage") + 1
    migrations.MIGRATIONS = migrations.MIGRATIONS[:end_index]
    return migrations


def echo(prompt):
    return f"Echo: {prompt}"


class SyntheticLogMigrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.migrations = load_pinned_migrations()

    def setUp(self):
        self.db = Database(memory=True)
        self.addCleanup(self.db.conn.close)
        self.migrations.ensure_migrations_table(self.db)
        # Build the older schema with the original migration functions.
        for apply in self.migrations.MIGRATIONS:
            apply(self.db)
            self.db["_llm_migrations"].insert(
                {"name": apply.__name__, "applied_at": "2024-01-01T00:00:00+00:00"}
            )
            if apply.__name__ == "m010_create_new_log_tables":
                break
        self.db["conversations"].insert(
            {"id": "thread-1", "name": "Synthetic notes", "model": "echo"}
        )
        self.db["responses"].insert_all(
            [
                {
                    "id": "example-2",
                    "model": "echo",
                    "conversation_id": "thread-1",
                    "datetime_utc": "2024-01-01T12:01:00+00:00",
                    "prompt": "Bonjour, caf\u00e9",
                    "response": echo("Bonjour, caf\u00e9"),
                },
                {
                    "id": "example-1",
                    "model": "archive",
                    "conversation_id": "thread-1",
                    "datetime_utc": "2024-01-01T12:00:00+00:00",
                    "prompt": None,
                    "response": "",
                },
                {
                    "id": "example-3",
                    "model": "echo",
                    "conversation_id": "thread-1",
                    "datetime_utc": "2024-01-01T12:01:00+00:00",
                    "prompt": "Garden notes",
                    "response": echo("Garden notes"),
                },
            ]
        )

    def test_migration_preserves_rows_and_is_repeatable(self):
        self.assertNotIn("input_tokens", self.db["responses"].columns_dict)
        self.migrations.migrate(self.db)
        self.assertIn("input_tokens", self.db["responses"].columns_dict)
        applied = {
            row["name"] for row in self.db["_llm_migrations"].rows
        }
        self.assertEqual(applied, {apply.__name__ for apply in self.migrations.MIGRATIONS})

        self.migrations.migrate(self.db)
        self.assertEqual(self.db["_llm_migrations"].count, len(applied))
        rows = self.db.conn.execute(
            "SELECT id, prompt, response FROM responses ORDER BY id"
        ).fetchall()
        self.assertEqual(
            rows,
            [
                ("example-1", None, ""),
                ("example-2", "Bonjour, caf\u00e9", "Echo: Bonjour, caf\u00e9"),
                ("example-3", "Garden notes", "Echo: Garden notes"),
            ],
        )

    def test_fixed_filter_and_timestamp_order(self):
        self.migrations.migrate(self.db)
        query = """
            SELECT id FROM responses
            WHERE conversation_id = ? AND model = ?
            ORDER BY datetime_utc, id
        """
        self.assertEqual(
            self.db.conn.execute(query, ("thread-1", "echo")).fetchall(),
            [("example-2",), ("example-3",)],
        )
        self.assertEqual(
            self.db.conn.execute(query, ("thread-1", "archive")).fetchall(),
            [("example-1",)],
        )
        self.assertEqual(
            self.db.conn.execute(query, ("thread-2", "echo")).fetchall(), []
        )
        self.assertEqual(
            self.db.conn.execute(
                "SELECT id FROM responses ORDER BY datetime_utc, id"
            ).fetchall(),
            [("example-1",), ("example-2",), ("example-3",)],
        )


if __name__ == "__main__":
    unittest.main()
