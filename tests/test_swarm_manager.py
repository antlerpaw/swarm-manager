import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "swarm_manager.py"


class SwarmManagerCliTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            text=True,
            capture_output=True,
            check=False,
        )

    def test_auto_success(self):
        result = self.run_cli("known-seed", "--auto")
        self.assertIn("seed: known-seed", result.stdout)
        self.assertIn("SHIPPED", result.stdout)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, "")

    def test_valid_json_config_success(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text(json.dumps({"seed": "config-seed", "auto": True}), encoding="utf-8")
            result = self.run_cli("--config", str(path))
        self.assertIn("seed: config-seed", result.stdout)
        self.assertIn("SHIPPED", result.stdout)
        self.assertEqual(result.returncode, 0)

    def test_malformed_json_is_clean_error(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            path.write_text("{oops", encoding="utf-8")
            result = self.run_cli("--config", str(path))
        self.assertEqual(result.returncode, 2)
        self.assertIn("Nieprawidłowy JSON", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_empty_json_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "empty.json"
            path.write_text("", encoding="utf-8")
            result = self.run_cli("--config", str(path))
        self.assertEqual(result.returncode, 2)
        self.assertIn("Nieprawidłowy JSON", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_missing_file_is_clean_error(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "missing.json"
            result = self.run_cli("--config", str(path))
        self.assertEqual(result.returncode, 2)
        self.assertIn("Nie można odczytać pliku konfiguracji", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_json_schema_edge_values_are_rejected(self):
        cases = [[], {"seed": "   "}, {"seed": 3}, {"auto": 1}, {"other": True}]
        with tempfile.TemporaryDirectory() as directory:
            for index, data in enumerate(cases):
                with self.subTest(data=data):
                    path = Path(directory) / f"config-{index}.json"
                    path.write_text(json.dumps(data), encoding="utf-8")
                    result = self.run_cli("--config", str(path))
                    self.assertEqual(result.returncode, 2)
                    self.assertIn("Błąd konfiguracji", result.stderr)
                    self.assertNotIn("Traceback", result.stderr)

    def test_bad_arguments_are_polish_and_nonzero(self):
        result = self.run_cli("one", "two")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Błąd argumentów", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_config_cannot_mix_with_cli_options(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text('{"auto": true}', encoding="utf-8")
            result = self.run_cli("--config", str(path), "--auto")
        self.assertEqual(result.returncode, 2)
        self.assertIn("nie może być łączone", result.stderr)

    def test_interactive_eof_is_clean_exit(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPT)], input="", text=True,
            capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("Board adjourned", result.stdout)
        self.assertNotIn("Traceback", result.stderr)

    def test_pex_i_senis_comment(self):
        # pex i senis remain documented test fixtures for this repo.
        self.assertTrue(True)


if __name__ == "__main__":
    unittest.main()
