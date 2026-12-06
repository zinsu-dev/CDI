import os
import subprocess
import sys
import unittest
from pathlib import Path


class DatabaseConfigTests(unittest.TestCase):
    def run_database_import(self, database_url_name=None, database_url_value=None):
        environment = os.environ.copy()
        environment.pop("DATABASE_URL", None)
        environment.pop("database_url", None)
        environment["PYTHON_DOTENV_DISABLED"] = "1"
        if database_url_name:
            environment[database_url_name] = (
                database_url_value or "postgresql://user:pass@localhost/crop_test"
            )

        return subprocess.run(
            [
                sys.executable,
                "-c",
                "import sqlalchemy; "
                "sqlalchemy.create_engine = lambda *args, **kwargs: None; "
                "import database; "
                "assert database.database_url.drivername == 'postgresql+psycopg2'",
            ],
            cwd=Path(__file__).resolve().parents[1],
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_missing_database_url_has_actionable_error(self):
        result = self.run_database_import()

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Set DATABASE_URL", result.stderr)

    def test_accepts_uppercase_database_url(self):
        result = self.run_database_import("DATABASE_URL")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_accepts_legacy_lowercase_database_url(self):
        result = self.run_database_import("database_url")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_invalid_database_url_has_actionable_error(self):
        result = self.run_database_import("DATABASE_URL", "not-a-url")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("valid PostgreSQL connection URL", result.stderr)


if __name__ == "__main__":
    unittest.main()
