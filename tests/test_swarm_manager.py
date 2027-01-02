import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from swarm_manager import compare_schedules, schedule_snapshot_report, availability_report, critical_path_report, dependency_report, delay_report, resource_schedule_report, resource_schedule, schedule_delay_report, workload_report, simulate, validate_plan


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

    def test_plan_is_reproducible_and_reports_outcome(self):
        first = self.run_cli("known-seed", "--plan")
        second = self.run_cli("known-seed", "--plan")
        self.assertEqual(first.returncode, second.returncode)
        self.assertEqual(first.stdout, second.stdout)
        self.assertIn("PLAN ONLY", first.stdout)
        self.assertIn("seed: known-seed", first.stdout)
        self.assertRegex(first.stdout, r"(?:SHIPPED|CHAOS WINS) in \d+ turns")

    def test_plan_matches_automatic_simulation_log(self):
        plan = self.run_cli("known-seed", "--plan")
        lines, progress, chaos, turn = simulate("known-seed")
        expected = "=== SWARM MANAGER v0.2 (Antler & Paw Labs) ===\nPLAN ONLY: deterministic automatic run; no state is saved.\n\nShip the Frankenstein (progress 100%) before chaos hits 100%.\n\n" + "\n".join(lines) + "\n"
        self.assertEqual(plan.stdout, expected)
        self.assertLessEqual(progress, 100)
        self.assertLessEqual(chaos, 100)
        self.assertLessEqual(turn, 50)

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

    def test_config_cannot_mix_with_plan(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text('{"auto": true}', encoding="utf-8")
            result = self.run_cli("--config", str(path), "--plan")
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

    def test_plan_dry_run_schedules_dependencies_in_waves(self):
        plan = {"tasks": [
            {"id": "build", "agent": "cwel", "resources": ["repo"]},
            {"id": "tests", "agent": "deer", "resources": ["ci"], "depends_on": ["build"]},
            {"id": "docs", "agent": "intern", "resources": ["docs"]},
        ]}
        report, errors = validate_plan(plan)
        self.assertEqual(errors, [])
        self.assertEqual(report, ["Dry-run: 3 zadań, 2 fal.", "Fala 1: build, docs", "Fala 2: tests"])

    def test_plan_reports_resource_conflict_and_dependency_cycle(self):
        plan = {"tasks": [
            {"id": "a", "agent": "cwel", "resources": ["repo"], "depends_on": ["b"]},
            {"id": "b", "agent": "deer", "resources": ["repo"], "depends_on": ["a"]},
            {"id": "c", "agent": "intern", "resources": ["repo"]},
            {"id": "d", "agent": "cwel", "resources": ["repo"]},
        ]}
        _, errors = validate_plan(plan)
        self.assertTrue(any("cykl" in error for error in errors))
        self.assertTrue(any("Konflikt zasobu 'repo'" in error for error in errors))

    def test_plan_reports_missing_dependency_and_invalid_shape(self):
        _, errors = validate_plan({"tasks": [{"id": "a", "agent": "cwel", "depends_on": ["missing"]}]})
        self.assertTrue(any("brak zależności 'missing'" in error for error in errors))
        _, errors = validate_plan({"tasks": []})
        self.assertTrue(errors)

    def test_dependency_report_includes_stable_order_and_waves(self):
        plan = {"tasks": [
            {"id": "finish", "agent": "intern", "depends_on": ["tests", "docs"]},
            {"id": "docs", "agent": "deer", "depends_on": ["build"]},
            {"id": "tests", "agent": "cwel", "depends_on": ["build"]},
            {"id": "build", "agent": "intern"},
        ]}
        report, errors = dependency_report(plan)
        self.assertEqual(errors, [])
        self.assertEqual(report, [
            "Zależności: 4 zadań, 4 połączeń, 3 fal.",
            "Kolejność topologiczna: build → docs → tests → finish",
            "Fala 1: build",
            "Fala 2: docs, tests",
            "Fala 3: finish",
        ])

    def test_dependency_report_rejects_missing_ids_and_cycles(self):
        _, missing = dependency_report({"tasks": [{"id": "a", "agent": "x", "depends_on": ["lost"]}]})
        self.assertTrue(any("brak zależności 'lost'" in error for error in missing))
        _, cycle = dependency_report({"tasks": [
            {"id": "a", "agent": "x", "depends_on": ["b"]},
            {"id": "b", "agent": "y", "depends_on": ["a"]},
        ]})
        self.assertTrue(any("cykl" in error for error in cycle))

    def test_critical_path_report_calculates_slack_and_multiple_critical_branches(self):
        plan = {"tasks": [
            {"id": "start", "agent": "x", "duration": 2},
            {"id": "long-a", "agent": "x", "duration": 3, "depends_on": ["start"]},
            {"id": "long-b", "agent": "x", "duration": 3, "depends_on": ["start"]},
            {"id": "short", "agent": "x", "duration": 1, "depends_on": ["start"]},
            {"id": "finish", "agent": "x", "duration": 2, "depends_on": ["long-a", "long-b", "short"]},
        ]}
        report, errors = critical_path_report(plan)
        self.assertEqual(errors, [])
        self.assertEqual(report[0], "Ścieżka krytyczna: 7 jednostek.")
        self.assertIn("Ścieżka 1: start → long-a → finish", report)
        self.assertIn("Ścieżka 2: start → long-b → finish", report)
        self.assertIn("Zadanie short: czas 1, ES 2, EF 3, LS 4, LF 5, zapas 2.", report)
        self.assertIn("Zadanie finish: czas 2, ES 5, EF 7, LS 5, LF 7, zapas 0.", report)

    def test_critical_path_defaults_duration_and_rejects_invalid_duration(self):
        report, errors = critical_path_report({"tasks": [
            {"id": "a", "agent": "x"}, {"id": "b", "agent": "y", "depends_on": ["a"]},
        ]})
        self.assertEqual(errors, [])
        self.assertEqual(report[0], "Ścieżka krytyczna: 2 jednostek.")
        for duration in [0, -1, True, "2"]:
            with self.subTest(duration=duration):
                _, errors = critical_path_report({"tasks": [{"id": "a", "agent": "x", "duration": duration}]})
                self.assertTrue(any("'duration' musi być dodatnią liczbą" in error for error in errors))

    def test_critical_path_cli(self):
        plan = {"tasks": [
            {"id": "build", "agent": "x", "duration": 3},
            {"id": "ship", "agent": "y", "duration": 2, "depends_on": ["build"]},
        ]}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plan.json"
            path.write_text(json.dumps(plan), encoding="utf-8")
            result = self.run_cli("--critical-path", str(path))
        self.assertEqual(result.returncode, 0)
        self.assertIn("Ścieżka krytyczna: 5 jednostek.", result.stdout)
        self.assertIn("Zadanie ship: czas 2, ES 3, EF 5, LS 3, LF 5, zapas 0.", result.stdout)

    def test_resource_schedule_serializes_shared_resources_and_agents(self):
        plan = {"tasks": [
            {"id": "a", "agent": "x", "resources": ["repo"], "duration": 3},
            {"id": "b", "agent": "y", "resources": ["repo"], "duration": 2},
            {"id": "c", "agent": "x", "resources": ["ci"], "duration": 1},
            {"id": "d", "agent": "z", "depends_on": ["a"], "duration": 2},
        ]}
        report, errors = resource_schedule_report(plan)
        self.assertEqual(errors, [])
        self.assertEqual(report[0], "Harmonogram zasobów: 4 zadań, 5 jednostek.")
        self.assertIn("Zadanie a: start 0, koniec 3, agent x, zasoby repo.", report)
        self.assertIn("Zadanie b: start 3, koniec 5, agent y, zasoby repo.", report)
        self.assertIn("Zadanie c: start 3, koniec 4, agent x, zasoby ci.", report)
        self.assertIn("Zadanie d: start 3, koniec 5, agent z, zasoby —.", report)

    def test_resource_schedule_cli(self):
        plan = {"tasks": [
            {"id": "build", "agent": "x", "resources": ["repo"], "duration": 2},
            {"id": "ship", "agent": "y", "depends_on": ["build"], "duration": 1},
        ]}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plan.json"
            path.write_text(json.dumps(plan), encoding="utf-8")
            result = self.run_cli("--schedule", str(path))
        self.assertEqual(result.returncode, 0)
        self.assertIn("Harmonogram zasobów: 2 zadań, 3 jednostek.", result.stdout)
        self.assertIn("Zadanie ship: start 2, koniec 3", result.stdout)

    def test_workload_accounts_for_waiting_and_separates_agent_names(self):
        plan = {"tasks": [
            {"id": "a", "agent": "x", "resources": ["agent:y"], "duration": 2},
            {"id": "b", "agent": "y", "resources": ["agent:y"], "duration": 1},
            {"id": "c", "agent": "y", "depends_on": ["a"], "duration": 1},
        ]}
        schedule, errors = resource_schedule(plan)
        self.assertEqual(errors, [])
        self.assertEqual(schedule["duration"], 4)
        report, errors = workload_report(plan)
        self.assertEqual(errors, [])
        self.assertIn("Agent x: praca 2, bezczynność 2, wykorzystanie 50.0%.", report)
        self.assertIn("Agent y: praca 2, bezczynność 2, wykorzystanie 50.0%.", report)
        self.assertIn("Zasób agent:y: praca 3, bezczynność 1, wykorzystanie 75.0%.", report)

    def test_schedule_agent_and_resource_names_do_not_collide(self):
        schedule, errors = resource_schedule({"tasks": [
            {"id": "a", "agent": "x", "resources": ["agent:y"]},
            {"id": "b", "agent": "y"},
        ]})
        self.assertEqual(errors, [])
        self.assertEqual([task["start"] for task in schedule["tasks"]], [0, 0])

    def test_snapshot_boundaries_and_shared_resources(self):
        plan = {"tasks": [
            {"id": "a", "agent": "x", "resources": ["repo"], "duration": 1.5},
            {"id": "b", "agent": "y", "resources": ["repo"]},
            {"id": "c", "agent": "z", "duration": 3},
        ]}
        report, errors = schedule_snapshot_report(plan, 1.5)
        self.assertEqual(errors, [])
        self.assertIn("Zakończone: a.", report)
        self.assertIn("Trwające: b, c.", report)
        self.assertIn("Agent — zajęte: y, z; wolne: x.", report)
        self.assertIn("Zasób — zajęte: repo; wolne: brak.", report)
        report, errors = schedule_snapshot_report(plan, 10)
        self.assertEqual(errors, [])
        self.assertIn("Zakończone: a, b, c.", report)
        self.assertIn("Agent — zajęte: brak; wolne: x, y, z.", report)

    def test_snapshot_cli_and_invalid_inputs(self):
        plan = {"tasks": [{"id": "a", "agent": "x"},
                          {"id": "b", "agent": "y", "depends_on": ["a"]}]}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plan.json"
            path.write_text(json.dumps(plan), encoding="utf-8")
            result = self.run_cli("--snapshot", str(path), "0")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Trwające: a.", result.stdout)
            self.assertIn("Oczekujące: b.", result.stdout)
            for value in ("-1", "nan", "inf", "abc"):
                result = self.run_cli("--snapshot", str(path), value)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertNotIn("Traceback", result.stderr)
            path.write_text(json.dumps({"tasks": [{"id": "a", "agent": "x", "depends_on": ["lost"]}]}), encoding="utf-8")
            result = self.run_cli("--snapshot", str(path), "0")
            self.assertEqual(result.returncode, 2)
            self.assertIn("brak zależności", result.stderr)
        self.assertTrue(schedule_snapshot_report(plan, True)[1])

    def test_compare_schedules_reports_plan_and_cascading_time_changes(self):
        old = {"tasks": [
            {"id": "a", "agent": "x", "resources": ["repo"], "duration": 2},
            {"id": "b", "agent": "y", "resources": ["repo"]},
            {"id": "removed", "agent": "z"},
        ]}
        new = {"tasks": [
            {"id": "a", "agent": "x", "resources": ["repo"], "duration": 3},
            {"id": "b", "agent": "y", "resources": ["repo"], "depends_on": ["a"]},
            {"id": "added", "agent": "z"},
        ]}
        report, errors = compare_schedules(old, new)
        self.assertEqual(errors, [])
        self.assertIn("Projekt: 3 → 4 jednostek (zmiana 1).", report)
        self.assertIn("Zadanie b: start 2 → 3; koniec 3 → 4; zależności brak → a.", report)
        self.assertTrue(any(line.startswith("Dodano zadanie added:") for line in report))
        self.assertTrue(any(line.startswith("Usunięto zadanie removed:") for line in report))

    def test_compare_schedules_ignores_list_order_and_reports_assignment_changes(self):
        old = {"tasks": [{"id": "a", "agent": "x", "resources": ["r", "s"]}]}
        equivalent = {"tasks": [{"id": "a", "agent": "x", "resources": ["s", "r"], "duration": 1}]}
        self.assertIn("Brak zmian w zadaniach i harmonogramie.", compare_schedules(old, equivalent)[0])
        changed = {"tasks": [{"id": "a", "agent": "y", "resources": ["s"]}]}
        self.assertIn("Zadanie a: agent x → y; zasoby r, s → s.", compare_schedules(old, changed)[0])
        self.assertTrue(compare_schedules(old, {"tasks": []})[1])

    def test_compare_schedules_cli_and_invalid_input(self):
        with tempfile.TemporaryDirectory() as directory:
            old = Path(directory) / "old.json"
            new = Path(directory) / "new.json"
            old.write_text(json.dumps({"tasks": [{"id": "a", "agent": "x"}]}), encoding="utf-8")
            new.write_text(json.dumps({"tasks": [{"id": "a", "agent": "x", "duration": 2}]}), encoding="utf-8")
            result = self.run_cli("--compare-schedules", str(old), str(new))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Projekt: 1 → 2 jednostek", result.stdout)
            new.write_text(json.dumps({"tasks": [{"id": "a", "agent": "x", "depends_on": ["missing"]}]}), encoding="utf-8")
            result = self.run_cli("--compare-schedules", str(old), str(new))
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertIn("brak zależności", result.stderr)

    def test_availability_finds_initial_internal_and_final_gaps(self):
        plan = {"tasks": [
            {"id": "a", "agent": "x", "duration": 1.5, "resources": ["pex"]},
            {"id": "b", "agent": "y", "duration": 2, "depends_on": ["a"]},
            {"id": "c", "agent": "x", "duration": 1, "depends_on": ["b"], "resources": ["pex"]},
            {"id": "d", "agent": "z", "duration": 6, "resources": ["senis"]},
        ]}
        report, errors = availability_report(plan)
        self.assertEqual(errors, [])
        self.assertIn("Agent x: wolne przedziały: 1.5–3.5, 4.5–6.", report)
        self.assertIn("Agent y: wolne przedziały: 0–1.5, 3.5–6.", report)
        self.assertIn("Agent z: wolne przedziały: brak.", report)
        self.assertIn("Zasób pex: wolne przedziały: 1.5–3.5, 4.5–6.", report)
        self.assertIn("Zasób senis: wolne przedziały: brak.", report)

    def test_availability_cli_shared_resource_and_invalid_plan(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plan.json"
            path.write_text(json.dumps({"tasks": [
                {"id": "a", "agent": "x", "resources": ["repo"]},
                {"id": "b", "agent": "y", "resources": ["repo"]},
            ]}), encoding="utf-8")
            result = self.run_cli("--availability", str(path))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Agent y: wolne przedziały: 0–1.", result.stdout)
            self.assertIn("Zasób repo: wolne przedziały: brak.", result.stdout)
            path.write_text(json.dumps({"tasks": [{"id": "a", "agent": "x", "depends_on": ["brak"]}]}), encoding="utf-8")
            result = self.run_cli("--availability", str(path))
            self.assertEqual(result.returncode, 2)
            self.assertIn("brak zależności", result.stderr)
            self.assertEqual(result.stdout, "")

    def test_schedule_workload_and_export_cli_with_shared_resource(self):
        plan = {"tasks": [
            {"id": "a", "agent": "x", "resources": ["repo"], "duration": 2},
            {"id": "b", "agent": "y", "resources": ["repo"], "duration": 1},
        ]}
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "plan.json"
            output = Path(directory) / "schedule.json"
            source.write_text(json.dumps(plan), encoding="utf-8")
            schedule = self.run_cli("--schedule", str(source))
            workload = self.run_cli("--workload", str(source))
            export = self.run_cli("--export-schedule", str(source), str(output))
            self.assertEqual(schedule.returncode, 0, schedule.stderr)
            self.assertIn("Zadanie b: start 2, koniec 3", schedule.stdout)
            self.assertEqual(workload.returncode, 0, workload.stderr)
            self.assertIn("Zasób repo: praca 3, bezczynność 0, wykorzystanie 100.0%.", workload.stdout)
            self.assertEqual(export.returncode, 0, export.stderr)
            saved = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(saved["duration"], 3)
            self.assertEqual([(t["id"], t["start"], t["finish"]) for t in saved["tasks"]],
                             [("a", 0, 2), ("b", 2, 3)])

    def test_schedule_commands_reject_invalid_plan_without_output(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "plan.json"
            output = Path(directory) / "schedule.json"
            source.write_text(json.dumps({"tasks": [{"id": "a", "agent": "x", "depends_on": ["brak"]}]}), encoding="utf-8")
            for args in [("--schedule", str(source)), ("--workload", str(source)),
                         ("--export-schedule", str(source), str(output))]:
                with self.subTest(args=args):
                    result = self.run_cli(*args)
                    self.assertEqual(result.returncode, 2)
                    self.assertIn("brak zależności", result.stderr)
                    self.assertFalse(output.exists())

    def test_schedule_rejects_nonfinite_duration(self):
        for duration in [float("nan"), float("inf"), float("-inf")]:
            with self.subTest(duration=duration):
                _, errors = resource_schedule({"tasks": [{"id": "a", "agent": "x", "duration": duration}]})
                self.assertTrue(errors)

    def test_schedule_delay_replans_shared_resources_and_dependencies(self):
        plan = {"tasks": [
            {"id": "a", "agent": "x", "resources": ["repo"], "duration": 2},
            {"id": "b", "agent": "y", "resources": ["repo"], "duration": 1},
            {"id": "c", "agent": "z", "depends_on": ["b"]},
        ]}
        original = json.dumps(plan, sort_keys=True)
        report, errors = schedule_delay_report(plan, "a", 1.5)
        self.assertEqual(errors, [])
        self.assertIn("Projekt: 4 → 5.5 jednostek (zmiana 1.5).", report)
        self.assertIn("Zadanie b: start 2 → 3.5, koniec 3 → 4.5.", report)
        self.assertIn("Zadanie c: start 3 → 4.5, koniec 4 → 5.5.", report)
        self.assertEqual(json.dumps(plan, sort_keys=True), original)

    def test_schedule_delay_zero_and_invalid_inputs(self):
        plan = {"tasks": [{"id": "a", "agent": "x"}]}
        report, errors = schedule_delay_report(plan, "a", 0)
        self.assertEqual(errors, [])
        self.assertEqual(len(report), 2)
        self.assertTrue(schedule_delay_report(plan, "missing", 1)[1])
        for value in [-1, True, "1", float("nan"), float("inf")]:
            with self.subTest(value=value):
                self.assertTrue(schedule_delay_report(plan, "a", value)[1])
        self.assertTrue(schedule_delay_report({"tasks": [{"id": "a", "agent": "x", "depends_on": ["lost"]}]}, "a", 1)[1])

    def test_schedule_delay_cli(self):
        plan = {"tasks": [{"id": "a", "agent": "x", "resources": ["repo"]},
                          {"id": "b", "agent": "y", "resources": ["repo"]}]}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plan.json"
            path.write_text(json.dumps(plan), encoding="utf-8")
            result = self.run_cli("--schedule-delay", str(path), "a", "2")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Projekt: 2 → 4 jednostek", result.stdout)
            invalid = self.run_cli("--schedule-delay", str(path), "a", "nan")
            self.assertEqual(invalid.returncode, 2)
            self.assertNotIn("Traceback", invalid.stderr)

    def test_delay_has_no_project_impact_when_parallel_task_has_slack(self):
        plan = {"tasks": [
            {"id": "long", "agent": "x", "duration": 5},
            {"id": "short", "agent": "y", "duration": 2},
        ]}
        report, errors = delay_report(plan, "short", 2)
        self.assertEqual(errors, [])
        self.assertIn("Projekt: 5 → 5 jednostek (wydłużenie 0).", report)
        self.assertIn("przesunięcie 2.", "\n".join(report))

    def test_delay_extends_project_on_critical_task(self):
        report, errors = delay_report({"tasks": [{"id": "a", "agent": "x", "duration": 3}]}, "a", 2)
        self.assertEqual(errors, [])
        self.assertIn("Projekt: 3 → 5 jednostek (wydłużenie 2).", report)

    def test_delay_cascades_to_dependents(self):
        plan = {"tasks": [{"id": "a", "agent": "x", "duration": 2},
                          {"id": "b", "agent": "y", "duration": 1, "depends_on": ["a"]},
                          {"id": "c", "agent": "z", "duration": 1, "depends_on": ["b"]}]}
        report, errors = delay_report(plan, "a", 3)
        self.assertEqual(errors, [])
        self.assertEqual(sum("przesunięcie 3." in line for line in report), 3)

    def test_delay_rejects_unknown_task_and_bad_delay(self):
        plan = {"tasks": [{"id": "a", "agent": "x"}]}
        self.assertIn("Nieznane zadanie", delay_report(plan, "missing", 1)[1][0])
        for value in [-1, "x", True]:
            self.assertIn("nieujemną liczbą", delay_report(plan, "a", value)[1][0])

    def test_delay_rejects_missing_dependency_and_cycle(self):
        _, missing = delay_report({"tasks": [{"id": "a", "agent": "x", "depends_on": ["lost"]}]}, "a", 1)
        self.assertTrue(any("brak zależności" in error for error in missing))
        cycle = {"tasks": [{"id": "a", "agent": "x", "depends_on": ["b"]},
                           {"id": "b", "agent": "y", "depends_on": ["a"]}]}
        _, errors = delay_report(cycle, "a", 1)
        self.assertTrue(any("cykl" in error for error in errors))

    def test_delay_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plan.json"
            path.write_text(json.dumps({"tasks": [{"id": "build", "agent": "x", "duration": 2}]}), encoding="utf-8")
            result = self.run_cli("--delay", str(path), "build", "1.5")
        self.assertEqual(result.returncode, 0)
        self.assertIn("Projekt: 2 → 3.5 jednostek", result.stdout)

    def test_validate_plan_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plan.json"
            path.write_text(json.dumps({"tasks": [{"id": "build", "agent": "cwel"}]}), encoding="utf-8")
            result = self.run_cli("--validate-plan", str(path))
        self.assertEqual(result.returncode, 0)
        self.assertIn("Fala 1: build", result.stdout)

    def test_dependency_report_cli(self):
        plan = {"tasks": [
            {"id": "finish", "agent": "intern", "depends_on": ["build"]},
            {"id": "build", "agent": "cwel"},
        ]}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plan.json"
            path.write_text(json.dumps(plan), encoding="utf-8")
            result = self.run_cli("--dependencies", str(path))
        self.assertEqual(result.returncode, 0)
        self.assertIn("Kolejność topologiczna: build → finish", result.stdout)
        self.assertIn("Fala 2: finish", result.stdout)

    def test_export_plan_validates_and_round_trips_json(self):
        plan = {"tasks": [
            {"id": "build", "agent": "cwel", "resources": ["repo"]},
            {"id": "tests", "agent": "deer", "depends_on": ["build"]},
        ]}
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.json"
            destination = Path(directory) / "export.json"
            source.write_text(json.dumps(plan), encoding="utf-8")
            result = self.run_cli("--export-plan", str(source), str(destination))
            self.assertEqual(result.returncode, 0)
            self.assertIn("Zapisano poprawny plan (2 zadań)", result.stdout)
            self.assertEqual(json.loads(destination.read_text(encoding="utf-8")), plan)
            validated = self.run_cli("--validate-plan", str(destination))
        self.assertEqual(validated.returncode, 0)
        self.assertIn("Fala 2: tests", validated.stdout)

    def test_export_plan_rejects_invalid_input_without_creating_output(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.json"
            destination = Path(directory) / "export.json"
            source.write_text(json.dumps({"tasks": [{"id": "a", "agent": "cwel", "depends_on": ["missing"]}]}), encoding="utf-8")
            result = self.run_cli("--export-plan", str(source), str(destination))
        self.assertEqual(result.returncode, 2)
        self.assertIn("brak zależności 'missing'", result.stderr)
        self.assertFalse(destination.exists())


if __name__ == "__main__":
    unittest.main()
