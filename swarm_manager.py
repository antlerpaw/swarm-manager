#!/usr/bin/env python3
"""Swarm Manager v0.2 - Antler & Paw Labs
Manage 3 AI agents building a Frankenstein. Ship before chaos hits 100%.
Usage: swarm_manager.py [seed] [--auto] [--plan]
"""
import hashlib
import json
import math
import random
import argparse
import sys
from collections import defaultdict
from pathlib import Path

AGENTS = [
    ("cwel", "puppygirl", 3, 2),
    ("debil", "deer", 2, 1),
    ("frankenstein-jr", "intern", 4, 4),
]
TASKS = {
    "1": ("build feature", 7, 8),
    "2": ("write tests", 3, -6),
    "3": ("ship it friday", 12, 22),
    "4": ("document the monster", 4, -3),
    "5": ("coffee break", 0, -10),
}


def validate_plan(plan: object) -> tuple[list[str], list[str]]:
    """Validate a declarative task plan and return a dry-run order and errors.

    Each task has an id, agent, resource list, optional positive ``duration``
    (default 1), and optional ``depends_on`` ids.
    Resources are exclusive within a wave; dependencies determine the earliest
    wave in which a task can run.
    """
    errors: list[str] = []
    if not isinstance(plan, dict) or set(plan) != {"tasks"}:
        return [], ["Plan musi być obiektem zawierającym wyłącznie pole 'tasks'."]
    tasks = plan["tasks"]
    if not isinstance(tasks, list) or not tasks:
        return [], ["Pole 'tasks' musi być niepustą listą."]
    by_id: dict[str, dict] = {}
    for index, task in enumerate(tasks):
        where = f"tasks[{index}]"
        if not isinstance(task, dict):
            errors.append(f"{where}: oczekiwano obiektu zadania.")
            continue
        if set(task) - {"id", "agent", "resources", "depends_on", "duration"}:
            errors.append(f"{where}: nieznane pola: {', '.join(sorted(set(task) - {'id', 'agent', 'resources', 'depends_on', 'duration'}))}.")
        task_id, agent = task.get("id"), task.get("agent")
        resources, deps = task.get("resources", []), task.get("depends_on", [])
        duration = task.get("duration", 1)
        if isinstance(duration, bool) or not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration <= 0:
            errors.append(f"Zadanie '{task_id}': 'duration' musi być dodatnią liczbą.")
        if not isinstance(task_id, str) or not task_id.strip():
            errors.append(f"{where}: 'id' musi być niepustym tekstem.")
            continue
        if task_id in by_id:
            errors.append(f"Zduplikowane id zadania '{task_id}'.")
            continue
        if not isinstance(agent, str) or not agent.strip():
            errors.append(f"Zadanie '{task_id}': 'agent' musi być niepustym tekstem.")
        if not isinstance(resources, list) or any(not isinstance(r, str) or not r.strip() for r in resources):
            errors.append(f"Zadanie '{task_id}': 'resources' musi być listą niepustych tekstów.")
            resources = []
        if len(resources) != len(set(resources)):
            errors.append(f"Zadanie '{task_id}': zasób występuje więcej niż raz.")
        if not isinstance(deps, list) or any(not isinstance(d, str) for d in deps):
            errors.append(f"Zadanie '{task_id}': 'depends_on' musi być listą id.")
            deps = []
        by_id[task_id] = {"agent": agent, "resources": resources, "depends_on": deps, "duration": duration}

    for task_id, task in by_id.items():
        for dep in task["depends_on"]:
            if dep not in by_id:
                errors.append(f"Zadanie '{task_id}': brak zależności '{dep}'.")
            elif dep == task_id:
                errors.append(f"Zadanie '{task_id}': zależność od samego siebie tworzy cykl.")

    # Check resource collisions among tasks that can begin immediately.
    initial_owners: dict[str, str] = {}
    for task_id, task in by_id.items():
        if task["depends_on"]:
            continue
        for resource in task["resources"]:
            if resource in initial_owners:
                errors.append(f"Konflikt zasobu '{resource}' w tej samej fali: zadania '{initial_owners[resource]}' i '{task_id}'.")
            else:
                initial_owners[resource] = task_id

    # Kahn-style scheduling: all ready tasks form one wave, with exclusive resources.
    remaining = set(by_id)
    completed: set[str] = set()
    waves: list[list[str]] = []
    while remaining:
        ready = sorted(t for t in remaining if all(d in completed for d in by_id[t]["depends_on"] if d in by_id))
        if not ready:
            if not any("cykl" in e for e in errors):
                errors.append("Wykryto cykl zależności między zadaniami.")
            break
        wave: list[str] = []
        owners: dict[str, str] = {}
        for task_id in ready:
            conflicts = [(resource, owners[resource]) for resource in by_id[task_id]["resources"] if resource in owners]
            if conflicts:
                resource, other = conflicts[0]
                errors.append(f"Konflikt zasobu '{resource}' w tej samej fali: zadania '{other}' i '{task_id}'.")
                continue
            wave.append(task_id)
            for resource in by_id[task_id]["resources"]:
                owners[resource] = task_id
        if not wave:
            break
        waves.append(wave)
        completed.update(wave)
        remaining.difference_update(wave)
    report = [f"Fala {i}: " + ", ".join(wave) for i, wave in enumerate(waves, 1)]
    report.insert(0, f"Dry-run: {len(by_id)} zadań, {len(waves)} fal.")
    return report, errors


def dependency_report(plan: object) -> tuple[list[str], list[str]]:
    """Return a deterministic dependency graph report and validation errors."""
    _, errors = validate_plan(plan)
    if errors:
        return [], errors
    by_id = {task["id"]: task for task in plan["tasks"]}
    indegree = {task_id: len(task.get("depends_on", [])) for task_id, task in by_id.items()}
    dependents: dict[str, list[str]] = defaultdict(list)
    for task_id, task in by_id.items():
        for dependency in task.get("depends_on", []):
            dependents[dependency].append(task_id)
    ready = sorted(task_id for task_id, count in indegree.items() if count == 0)
    order: list[str] = []
    levels: dict[str, int] = {}
    while ready:
        task_id = ready.pop(0)
        order.append(task_id)
        levels[task_id] = 1 + max((levels[dep] for dep in by_id[task_id].get("depends_on", [])), default=0)
        for child in sorted(dependents[task_id]):
            indegree[child] -= 1
            if indegree[child] == 0:
                ready.append(child)
                ready.sort()
    if len(order) != len(by_id):
        return [], ["Wykryto cykl zależności między zadaniami: " + ", ".join(sorted(set(by_id) - set(order))) + "."]
    waves: dict[int, list[str]] = defaultdict(list)
    for task_id in order:
        waves[levels[task_id]].append(task_id)
    report = ["Kolejność topologiczna: " + " → ".join(order)]
    report.extend(f"Fala {level}: " + ", ".join(waves[level]) for level in sorted(waves))
    links = sum(len(task.get("depends_on", [])) for task in by_id.values())
    report.insert(0, f"Zależności: {len(by_id)} zadań, {links} połączeń, {len(waves)} fal.")
    return report, []


def critical_path_report(plan: object) -> tuple[list[str], list[str]]:
    """Calculate a deterministic CPM report; durations default to one unit."""
    _, errors = validate_plan(plan)
    if errors:
        return [], errors
    by_id = {task["id"]: task for task in plan["tasks"]}
    children: dict[str, list[str]] = defaultdict(list)
    indegree = {task_id: len(task.get("depends_on", [])) for task_id, task in by_id.items()}
    for task_id, task in by_id.items():
        for dependency in task.get("depends_on", []):
            children[dependency].append(task_id)
    ready = sorted(task_id for task_id, count in indegree.items() if count == 0)
    order: list[str] = []
    earliest_start: dict[str, int | float] = {}
    earliest_finish: dict[str, int | float] = {}
    while ready:
        task_id = ready.pop(0)
        task = by_id[task_id]
        earliest_start[task_id] = max((earliest_finish[dep] for dep in task.get("depends_on", [])), default=0)
        earliest_finish[task_id] = earliest_start[task_id] + task.get("duration", 1)
        order.append(task_id)
        for child in sorted(children[task_id]):
            indegree[child] -= 1
            if indegree[child] == 0:
                ready.append(child)
                ready.sort()
    if len(order) != len(by_id):
        return [], ["Wykryto cykl zależności między zadaniami."]
    project_duration = max(earliest_finish.values())
    latest_finish: dict[str, int | float] = {}
    latest_start: dict[str, int | float] = {}
    for task_id in reversed(order):
        latest_finish[task_id] = min((latest_start[child] for child in children[task_id]), default=project_duration)
        latest_start[task_id] = latest_finish[task_id] - by_id[task_id].get("duration", 1)
    slack = {task_id: latest_start[task_id] - earliest_start[task_id] for task_id in order}
    critical = [task_id for task_id in order if slack[task_id] == 0]
    critical_children = {
        task_id: [child for child in children[task_id] if slack[child] == 0]
        for task_id in critical
    }
    critical_starts = [task_id for task_id in critical if not any(slack[dep] == 0 for dep in by_id[task_id].get("depends_on", []))]
    paths: list[list[str]] = []
    def collect_paths(task_id: str, prefix: list[str]) -> None:
        path = prefix + [task_id]
        if not critical_children[task_id]:
            if earliest_finish[task_id] == project_duration:
                paths.append(path)
            return
        for child in critical_children[task_id]:
            collect_paths(child, path)
    for task_id in critical_starts:
        collect_paths(task_id, [])
    fmt = lambda value: str(int(value)) if value == int(value) else str(value)
    report = [f"Ścieżka krytyczna: {project_duration} jednostek."]
    report.extend(f"Ścieżka {index}: " + " → ".join(path) for index, path in enumerate(paths, 1))
    report.extend(
        f"Zadanie {task_id}: czas {fmt(by_id[task_id].get('duration', 1))}, "
        f"ES {fmt(earliest_start[task_id])}, EF {fmt(earliest_finish[task_id])}, "
        f"LS {fmt(latest_start[task_id])}, LF {fmt(latest_finish[task_id])}, "
        f"zapas {fmt(slack[task_id])}."
        for task_id in order
    )
    return report, []


def delay_report(plan: object, task_id: str, days: object) -> tuple[list[str], list[str]]:
    """Simulate a delay to one task and report schedule movement."""
    _, errors = validate_plan(plan)
    if errors:
        return [], errors
    if task_id not in {task["id"] for task in plan["tasks"]}:
        return [], [f"Nieznane zadanie '{task_id}'."]
    if isinstance(days, bool) or not isinstance(days, (int, float)) or days < 0:
        return [], ["Opóźnienie musi być nieujemną liczbą."]
    by_id = {task["id"]: task for task in plan["tasks"]}

    def schedule(extra: int | float) -> tuple[list[str], dict[str, int | float], dict[str, int | float], int | float, list[str]]:
        children: dict[str, list[str]] = defaultdict(list)
        indegree = {key: len(value.get("depends_on", [])) for key, value in by_id.items()}
        for key, value in by_id.items():
            for dep in value.get("depends_on", []):
                children[dep].append(key)
        ready = sorted(key for key, count in indegree.items() if count == 0)
        order: list[str] = []
        starts: dict[str, int | float] = {}
        finishes: dict[str, int | float] = {}
        while ready:
            key = ready.pop(0)
            starts[key] = max((finishes[dep] for dep in by_id[key].get("depends_on", [])), default=0)
            if key == task_id:
                starts[key] += extra
            finishes[key] = starts[key] + by_id[key].get("duration", 1)
            order.append(key)
            for child in sorted(children[key]):
                indegree[child] -= 1
                if indegree[child] == 0:
                    ready.append(child)
                    ready.sort()
        if len(order) != len(by_id):
            return [], {}, {}, 0, ["Wykryto cykl zależności między zadaniami."]
        return order, starts, finishes, max(finishes.values()), []

    order, before, before_finish, old_end, errors = schedule(0)
    if errors:
        return [], errors
    _, after, after_finish, new_end, errors = schedule(days)
    if errors:
        return [], errors
    fmt = lambda value: str(int(value)) if value == int(value) else str(value)
    report = [f"Symulacja opóźnienia zadania {task_id}: {fmt(days)} jednostek.",
              f"Projekt: {fmt(old_end)} → {fmt(new_end)} jednostek (wydłużenie {fmt(new_end - old_end)})."]
    report.extend(f"Zadanie {key}: start {fmt(before[key])} → {fmt(after[key])}, "
                  f"koniec {fmt(before_finish[key])} → {fmt(after_finish[key])}, "
                  f"przesunięcie {fmt(after[key] - before[key])}."
                  for key in sorted(order) if after[key] != before[key])
    report.append("Ścieżka krytyczna po opóźnieniu:")
    critical, _ = critical_path_report({"tasks": [dict(task, duration=task.get("duration", 1) + (days if task["id"] == task_id else 0)) for task in plan["tasks"]]})
    report.extend(critical)
    return report, []


def resource_schedule(plan: object) -> tuple[dict, list[str]]:
    """Build a deterministic schedule with exclusive agents and resources."""
    _, errors = validate_plan(plan)
    # This report resolves collisions in time, so resource conflicts are inputs
    # to schedule rather than validation failures. Keep all structural errors.
    errors = [error for error in errors if not error.startswith("Konflikt zasobu ")]
    if errors:
        return {}, errors
    by_id = {task["id"]: task for task in plan["tasks"]}
    remaining = set(by_id)
    finish: dict[str, int | float] = {}
    reservations: list[tuple[int | float, int | float, tuple[str, str], str]] = []
    starts: dict[str, int | float] = {}
    while remaining:
        ready = sorted(task_id for task_id in remaining
                       if all(dep in finish for dep in by_id[task_id].get("depends_on", [])))
        for task_id in ready:
            task = by_id[task_id]
            duration = task.get("duration", 1)
            resources = {("zasób", name) for name in task.get("resources", [])} | {("agent", task["agent"])}
            start = max((finish[dep] for dep in task.get("depends_on", [])), default=0)
            while True:
                conflicts = [(end, used) for begin, end, used, _ in reservations
                             if used in resources and start < end and start + duration > begin]
                if not conflicts:
                    break
                start = min(end for end, _ in conflicts)
            starts[task_id] = start
            finish[task_id] = start + duration
            reservations.extend((start, finish[task_id], resource, task_id) for resource in resources)
            remaining.remove(task_id)
    entries = [{"id": task_id, "agent": by_id[task_id]["agent"],
                "resources": by_id[task_id].get("resources", []),
                "start": starts[task_id], "finish": finish[task_id]}
               for task_id in sorted(by_id, key=lambda item: (starts[item], item))]
    return {"duration": max(finish.values()), "tasks": entries}, []


def resource_schedule_report(plan: object) -> tuple[list[str], list[str]]:
    """Format the resource schedule for the command line."""
    schedule, errors = resource_schedule(plan)
    if errors:
        return [], errors
    fmt = lambda value: str(int(value)) if value == int(value) else str(value)
    report = [f"Harmonogram zasobów: {len(schedule['tasks'])} zadań, {fmt(schedule['duration'])} jednostek."]
    report.extend(f"Zadanie {task['id']}: start {fmt(task['start'])}, koniec {fmt(task['finish'])}, "
                  f"agent {task['agent']}, zasoby {', '.join(task['resources']) or '—'}."
                  for task in schedule["tasks"])
    return report, []


def compare_schedules(old_plan: object, new_plan: object) -> tuple[list[str], list[str]]:
    """Compare two independently scheduled plan versions by task ID."""
    old_schedule, old_errors = resource_schedule(old_plan)
    new_schedule, new_errors = resource_schedule(new_plan)
    if old_errors or new_errors:
        return [], ([f"Pierwszy plan: {error}" for error in old_errors] +
                    [f"Drugi plan: {error}" for error in new_errors])
    fmt = lambda value: str(int(value)) if value == int(value) else str(value)
    old = {task["id"]: task for task in old_schedule["tasks"]}
    new = {task["id"]: task for task in new_schedule["tasks"]}
    old_input = {task["id"]: task for task in old_plan["tasks"]}
    new_input = {task["id"]: task for task in new_plan["tasks"]}
    report = [f"Projekt: {fmt(old_schedule['duration'])} → {fmt(new_schedule['duration'])} jednostek "
              f"(zmiana {fmt(new_schedule['duration'] - old_schedule['duration'])})."]
    for task_id in sorted(old.keys() | new.keys()):
        if task_id not in old:
            report.append(f"Dodano zadanie {task_id}: start {fmt(new[task_id]['start'])}, koniec {fmt(new[task_id]['finish'])}.")
        elif task_id not in new:
            report.append(f"Usunięto zadanie {task_id}: start {fmt(old[task_id]['start'])}, koniec {fmt(old[task_id]['finish'])}.")
        else:
            changes = []
            for field, label in (("start", "start"), ("finish", "koniec")):
                if old[task_id][field] != new[task_id][field]:
                    changes.append(f"{label} {fmt(old[task_id][field])} → {fmt(new[task_id][field])}")
            if old[task_id]["agent"] != new[task_id]["agent"]:
                changes.append(f"agent {old[task_id]['agent']} → {new[task_id]['agent']}")
            for field, label in (("resources", "zasoby"), ("depends_on", "zależności")):
                before = sorted(set(old_input[task_id].get(field, [])))
                after = sorted(set(new_input[task_id].get(field, [])))
                if before != after:
                    changes.append(f"{label} {', '.join(before) or 'brak'} → {', '.join(after) or 'brak'}")
            if changes:
                report.append(f"Zadanie {task_id}: " + "; ".join(changes) + ".")
    if len(report) == 1:
        report.append("Brak zmian w zadaniach i harmonogramie.")
    return report, []


def schedule_delay_report(plan: object, task_id: str, delay: object) -> tuple[list[str], list[str]]:
    """Replan after a task takes longer, including shared pex i senis resources."""
    before, errors = resource_schedule(plan)
    if errors:
        return [], errors
    if task_id not in {task["id"] for task in plan["tasks"]}:
        return [], [f"Nieznane zadanie '{task_id}'."]
    if (isinstance(delay, bool) or not isinstance(delay, (int, float))
            or not math.isfinite(delay) or delay < 0):
        return [], ["Opóźnienie musi być nieujemną skończoną liczbą."]
    tasks = [dict(task) for task in plan["tasks"]]
    for task in tasks:
        if task["id"] == task_id:
            task["duration"] = task.get("duration", 1) + delay
    after, errors = resource_schedule({"tasks": tasks})
    if errors:
        return [], errors
    old = {task["id"]: task for task in before["tasks"]}
    new = {task["id"]: task for task in after["tasks"]}
    fmt = lambda value: str(int(value)) if value == int(value) else str(value)
    report = [f"Wydłużenie zadania {task_id}: {fmt(delay)} jednostek.",
              f"Projekt: {fmt(before['duration'])} → {fmt(after['duration'])} jednostek "
              f"(zmiana {fmt(after['duration'] - before['duration'])})."]
    for key in sorted(old):
        if (old[key]["start"], old[key]["finish"]) != (new[key]["start"], new[key]["finish"]):
            report.append(f"Zadanie {key}: start {fmt(old[key]['start'])} → {fmt(new[key]['start'])}, "
                          f"koniec {fmt(old[key]['finish'])} → {fmt(new[key]['finish'])}.")
    return report, []


def workload_report(plan: object) -> tuple[list[str], list[str]]:
    """Summarize occupied and idle time over the resource schedule."""
    schedule, errors = resource_schedule(plan)
    if errors:
        return [], errors
    totals: dict[tuple[str, str], float] = defaultdict(float)
    for task in schedule["tasks"]:
        duration = task["finish"] - task["start"]
        totals[("Agent", task["agent"])] += duration
        for resource in task["resources"]:
            totals[("Zasób", resource)] += duration
    project = schedule["duration"]
    fmt = lambda value: str(int(value)) if value == int(value) else str(value)
    report = [f"Obciążenie w harmonogramie: {fmt(project)} jednostek."]
    for (kind, name), busy in sorted(totals.items()):
        report.append(f"{kind} {name}: praca {fmt(busy)}, bezczynność {fmt(project - busy)}, wykorzystanie {busy / project * 100:.1f}%.")
    return report, []


def availability_report(plan: object) -> tuple[list[str], list[str]]:
    """List idle intervals within the resource schedule's project duration."""
    schedule, errors = resource_schedule(plan)
    if errors:
        return [], errors
    occupied: dict[tuple[str, str], list[tuple[float, float]]] = defaultdict(list)
    for task in schedule["tasks"]:
        interval = (task["start"], task["finish"])
        occupied[("Agent", task["agent"])].append(interval)
        for resource in task["resources"]:
            occupied[("Zasób", resource)].append(interval)
    fmt = lambda value: str(int(value)) if value == int(value) else str(value)
    report = [f"Dostępność w harmonogramie: 0–{fmt(schedule['duration'])} jednostek."]
    for (kind, name), intervals in sorted(occupied.items()):
        gaps = []
        end = 0
        for start, finish in sorted(intervals):
            if start > end:
                gaps.append(f"{fmt(end)}–{fmt(start)}")
            end = max(end, finish)
        if end < schedule["duration"]:
            gaps.append(f"{fmt(end)}–{fmt(schedule['duration'])}")
        report.append(f"{kind} {name}: wolne przedziały: {', '.join(gaps) if gaps else 'brak'}.")
    return report, []


def schedule_snapshot_report(plan: object, moment: float) -> tuple[list[str], list[str]]:
    """Report task and resource state at a point in the planned schedule."""
    if isinstance(moment, bool) or not isinstance(moment, (int, float)) or not math.isfinite(moment) or moment < 0:
        return [], ["Chwila musi być nieujemną, skończoną liczbą."]
    schedule, errors = resource_schedule(plan)
    if errors:
        return [], errors
    fmt = lambda value: str(int(value)) if value == int(value) else str(value)
    states = {"Zakończone": [], "Trwające": [], "Oczekujące": []}
    all_items = {"Agent": set(), "Zasób": set()}
    busy = {"Agent": set(), "Zasób": set()}
    for task in schedule["tasks"]:
        state = "Zakończone" if task["finish"] <= moment else ("Trwające" if task["start"] <= moment else "Oczekujące")
        states[state].append(task["id"])
        all_items["Agent"].add(task["agent"])
        all_items["Zasób"].update(task["resources"])
        if state == "Trwające":
            busy["Agent"].add(task["agent"])
            busy["Zasób"].update(task["resources"])
    report = [f"Stan harmonogramu w chwili {fmt(moment)} (koniec projektu {fmt(schedule['duration'])})."]
    for state, ids in states.items():
        report.append(f"{state}: {', '.join(sorted(ids)) or 'brak'}.")
    for kind in ("Agent", "Zasób"):
        report.append(f"{kind} — zajęte: {', '.join(sorted(busy[kind])) or 'brak'}; wolne: {', '.join(sorted(all_items[kind] - busy[kind])) or 'brak'}.")
    return report, []


def read_plan(path: str, *, allow_resource_conflicts: bool = False) -> dict:
    """Load a plan file and reject malformed JSON with a concise message."""
    try:
        with Path(path).open("r", encoding="utf-8") as handle:
            plan = json.load(handle)
    except OSError as exc:
        raise ValueError(f"Nie można odczytać pliku planu '{path}': {exc.strerror or exc}") from None
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Nieprawidłowy JSON w pliku planu '{path}': {exc}") from None
    _, errors = validate_plan(plan)
    if allow_resource_conflicts:
        errors = [error for error in errors if not error.startswith("Konflikt zasobu ")]
    if errors:
        raise ValueError("Plan zawiera błędy:\n- " + "\n- ".join(errors))
    return plan


def mission_modifier(seed: str) -> tuple[str, int, int]:
    h = int(hashlib.sha256(seed.encode()).hexdigest(), 16)
    mods = [
        ("deadline friday: +progress, +chaos", 2, 2),
        ("calm forest: -chaos", 0, -3),
        ("puppygirl energy: +progress", 3, 0),
        ("deer wisdom: balanced", 1, -1),
    ]
    return mods[h % len(mods)]


def bar(label: str, value: int) -> str:
    filled = max(0, min(20, value // 5))
    return f"{label:9} [{'#' * filled}{'.' * (20 - filled)}] {value}%"


class PolishParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        self.exit(2, f"Błąd argumentów: {message}\n")


def simulate(seed: str, auto: bool = True) -> tuple[list[str], int, int, int]:
    """Run one deterministic simulation and return its log and final state."""
    rng = random.Random(seed)
    mod_name, mod_prog, mod_chaos = mission_modifier(seed)
    progress, chaos, turn = 0, 10, 0
    lines = [f"seed: {seed} | mission modifier: {mod_name}"]
    choices = list(TASKS)

    while progress < 100 and chaos < 100 and turn < 50:
        turn += 1
        chaos = min(100, chaos + 4)
        lines.append(f"-- turn {turn} -- (entropy +4 chaos)")
        lines.extend((bar("progress", progress), bar("chaos", chaos)))
        for name, role, speed, ch in AGENTS:
            if auto:
                choice = rng.choice(choices)
            else:
                lines.extend(f"  {k}. {v[0]} (+{v[1]} prog, {v[2]:+d} chaos)" for k, v in TASKS.items())
                try:
                    choice = input(f"{name} ({role}) task [1-5]: ").strip()
                except EOFError:
                    lines.append("Board adjourned. Frankenstein waits.")
                    return lines, progress, chaos, turn
                if choice not in TASKS:
                    choice = "5"
            task, prog, ch_task = TASKS[choice]
            gain = max(0, prog + speed + mod_prog + rng.randint(-2, 2)) if prog else 0
            delta = ch_task + ch + mod_chaos + rng.randint(-2, 2)
            progress = min(100, progress + gain)
            chaos = max(0, min(100, chaos + delta))
            lines.append(f"  {name}: {task} -> +{gain} progress, {delta:+d} chaos")
            if name == "frankenstein-jr" and rng.random() < 0.30:
                if rng.random() < 0.5:
                    progress = min(100, progress + 15)
                    chaos = max(0, chaos - 10)
                    lines.append("  !! INTERN GENIUS: frankenstein-jr did something brilliant (+15 progress, -10 chaos)")
                else:
                    chaos = min(100, chaos + 25)
                    lines.append("  !! INTERN CATASTROPHE: frankenstein-jr touched production (+25 chaos)")
            if progress >= 100 or chaos >= 100:
                break
        lines.append("")

    lines.extend((bar("progress", progress), bar("chaos", chaos)))
    if progress >= 100 and chaos >= 100:
        lines.append(f"\nSHIPPED in {turn} turns, chaos at 100%. It escaped, but it shipped.")
    elif progress >= 100:
        lines.append(f"\nSHIPPED in {turn} turns. The Frankenstein lives. Board approves.")
    else:
        lines.append(f"\nCHAOS WINS in {turn} turns. The Frankenstein escaped. Blame the intern.")
    return lines, progress, chaos, turn


def parse_config(path: str) -> tuple[str | None, bool]:
    try:
        with Path(path).open("r", encoding="utf-8") as handle:
            config = json.load(handle)
    except OSError as exc:
        raise ValueError(f"Nie można odczytać pliku konfiguracji '{path}': {exc.strerror or exc}") from None
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Nieprawidłowy JSON w pliku '{path}': {exc}") from None
    if not isinstance(config, dict):
        raise ValueError("Konfiguracja JSON musi być obiektem.")
    unknown = set(config) - {"seed", "auto"}
    unknown = set(config) - {"seed", "auto", "plan"}
    if unknown:
        raise ValueError(f"Nieznane pola konfiguracji: {', '.join(sorted(unknown))}.")
    seed = config.get("seed")
    if seed is not None and (not isinstance(seed, str) or not seed.strip()):
        raise ValueError("Pole 'seed' musi być niepustym tekstem.")
    auto = config.get("auto", False)
    if not isinstance(auto, bool):
        raise ValueError("Pole 'auto' musi mieć wartość true albo false.")
    if "plan" in config:
        _, errors = validate_plan(config["plan"])
        if errors:
            raise ValueError("Plan zawiera błędy:\n- " + "\n- ".join(errors))
    return seed, auto


def main(argv: list[str] | None = None) -> int:
    parser = PolishParser(description="Uruchamia symulację Swarm Manager.")
    parser.add_argument("seed", nargs="?", help="tekstowy seed symulacji")
    parser.add_argument("--auto", action="store_true", help="wybiera zadania automatycznie")
    parser.add_argument("--plan", action="store_true", help="pokazuje deterministyczny przebieg automatyczny")
    parser.add_argument("--config", metavar="PLIK", help="opcjonalny plik konfiguracji JSON")
    parser.add_argument("--validate-plan", metavar="PLIK", help="waliduje plan zadań JSON i drukuje dry-run")
    parser.add_argument("--dependencies", metavar="PLIK", help="raportuje zależności, cykle i kolejność topologiczną")
    parser.add_argument("--critical-path", metavar="PLIK", help="raportuje ścieżkę krytyczną i zapas zadań")
    parser.add_argument("--compare-schedules", nargs=2, metavar=("STARY", "NOWY"), help="porównuje dwie wersje planu i harmonogramu")
    parser.add_argument("--schedule", metavar="PLIK", help="układa zadania w czasie z wyłącznością agentów i zasobów")
    parser.add_argument("--workload", metavar="PLIK", help="pokazuje obciążenie agentów i zasobów")
    parser.add_argument("--snapshot", nargs=2, metavar=("PLIK", "CHWILA"), help="pokazuje stan harmonogramu w podanej chwili")
    parser.add_argument("--availability", metavar="PLIK", help="pokazuje wolne przedziały agentów i zasobów")
    parser.add_argument("--export-schedule", nargs=2, metavar=("WEJŚCIE", "WYJŚCIE"), help="zapisuje harmonogram zasobów jako JSON")
    parser.add_argument("--delay", nargs=3, metavar=("PLIK", "ZADANIE", "DNI"), help="symuluje opóźnienie zadania")
    parser.add_argument("--schedule-delay", nargs=3, metavar=("PLIK", "ZADANIE", "DNI"), help="symuluje wydłużenie zadania w harmonogramie zasobów")
    parser.add_argument("--export-plan", nargs=2, metavar=("WEJŚCIE", "WYJŚCIE"), help="waliduje i zapisuje plan jako sformatowany JSON")
    options = parser.parse_args(argv)
    if options.export_plan:
        source, destination = options.export_plan
        try:
            plan = read_plan(source)
            Path(destination).write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except (ValueError, OSError) as exc:
            print(f"Błąd planu: {exc}", file=sys.stderr)
            return 2
        print(f"Zapisano poprawny plan ({len(plan['tasks'])} zadań) do: {destination}")
        return 0
    if options.validate_plan:
        try:
            plan = read_plan(options.validate_plan)
            report, errors = validate_plan(plan)
        except ValueError as exc:
            print(f"Błąd planu: {exc}", file=sys.stderr)
            return 2
        for line in report:
            print(line)
        for error in errors:
            print(f"BŁĄD: {error}", file=sys.stderr)
        return 2 if errors else 0
    if options.dependencies:
        try:
            plan = read_plan(options.dependencies)
            report, errors = dependency_report(plan)
        except ValueError as exc:
            print(f"Błąd planu: {exc}", file=sys.stderr)
            return 2
        for line in report:
            print(line)
        for error in errors:
            print(f"BŁĄD: {error}", file=sys.stderr)
        return 2 if errors else 0
    if options.critical_path:
        try:
            plan = read_plan(options.critical_path)
            report, errors = critical_path_report(plan)
        except ValueError as exc:
            print(f"Błąd planu: {exc}", file=sys.stderr)
            return 2
        for line in report:
            print(line)
        for error in errors:
            print(f"BŁĄD: {error}", file=sys.stderr)
        return 2 if errors else 0
    if options.compare_schedules:
        try:
            old_plan = read_plan(options.compare_schedules[0], allow_resource_conflicts=True)
            new_plan = read_plan(options.compare_schedules[1], allow_resource_conflicts=True)
            report, errors = compare_schedules(old_plan, new_plan)
        except ValueError as exc:
            print(f"Błąd planu: {exc}", file=sys.stderr)
            return 2
        for line in report:
            print(line)
        for error in errors:
            print(f"BŁĄD: {error}", file=sys.stderr)
        return 2 if errors else 0
    if options.export_schedule:
        source, destination = options.export_schedule
        try:
            plan = read_plan(source, allow_resource_conflicts=True)
            schedule, errors = resource_schedule(plan)
            if errors:
                raise ValueError("Plan zawiera błędy:\n- " + "\n- ".join(errors))
            Path(destination).write_text(json.dumps(schedule, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except (ValueError, OSError) as exc:
            print(f"Błąd planu: {exc}", file=sys.stderr)
            return 2
        print(f"Zapisano harmonogram do: {destination}")
        return 0
    if options.snapshot:
        source, raw_moment = options.snapshot
        try:
            plan = read_plan(source, allow_resource_conflicts=True)
            try:
                moment = float(raw_moment)
            except ValueError:
                moment = None
            report, errors = schedule_snapshot_report(plan, moment)
        except ValueError as exc:
            print(f"Błąd planu: {exc}", file=sys.stderr)
            return 2
        for line in report:
            print(line)
        for error in errors:
            print(f"BŁĄD: {error}", file=sys.stderr)
        return 2 if errors else 0
    if options.availability:
        try:
            plan = read_plan(options.availability, allow_resource_conflicts=True)
            report, errors = availability_report(plan)
        except ValueError as exc:
            print(f"Błąd planu: {exc}", file=sys.stderr)
            return 2
        for line in report:
            print(line)
        for error in errors:
            print(f"BŁĄD: {error}", file=sys.stderr)
        return 2 if errors else 0
    if options.workload:
        try:
            plan = read_plan(options.workload, allow_resource_conflicts=True)
            report, errors = workload_report(plan)
        except ValueError as exc:
            print(f"Błąd planu: {exc}", file=sys.stderr)
            return 2
        for line in report:
            print(line)
        for error in errors:
            print(f"BŁĄD: {error}", file=sys.stderr)
        return 2 if errors else 0
    if options.schedule:
        try:
            plan = read_plan(options.schedule, allow_resource_conflicts=True)
            report, errors = resource_schedule_report(plan)
        except ValueError as exc:
            print(f"Błąd planu: {exc}", file=sys.stderr)
            return 2
        for line in report:
            print(line)
        for error in errors:
            print(f"BŁĄD: {error}", file=sys.stderr)
        return 2 if errors else 0
    if options.schedule_delay:
        source, task_id, raw_delay = options.schedule_delay
        try:
            plan = read_plan(source, allow_resource_conflicts=True)
            try:
                delay = float(raw_delay)
            except ValueError:
                delay = None
            report, errors = schedule_delay_report(plan, task_id, delay)
        except ValueError as exc:
            print(f"Błąd planu: {exc}", file=sys.stderr)
            return 2
        for line in report:
            print(line)
        for error in errors:
            print(f"BŁĄD: {error}", file=sys.stderr)
        return 2 if errors else 0
    if options.delay:
        source, task_id, raw_days = options.delay
        try:
            plan = read_plan(source)
            try:
                days = float(raw_days)
            except ValueError:
                days = None
            report, errors = delay_report(plan, task_id, days)
        except ValueError as exc:
            print(f"Błąd planu: {exc}", file=sys.stderr)
            return 2
        for line in report:
            print(line)
        for error in errors:
            print(f"BŁĄD: {error}", file=sys.stderr)
        return 2 if errors else 0
    seed = options.seed or "2026-12-25"
    auto = options.auto or options.plan
    if options.config:
        if options.seed is not None or options.auto or options.plan:
            parser.error("--config nie może być łączone z seedem ani trybem automatycznym.")
        try:
            configured_seed, auto = parse_config(options.config)
        except ValueError as exc:
            print(f"Błąd konfiguracji: {exc}", file=sys.stderr)
            return 2
        seed = configured_seed or seed
    print("=== SWARM MANAGER v0.2 (Antler & Paw Labs) ===")
    if options.plan:
        print("PLAN ONLY: deterministic automatic run; no state is saved.\n")
    print("Ship the Frankenstein (progress 100%) before chaos hits 100%.\n")
    lines, progress, chaos, turn = simulate(seed, auto=auto)
    for line in lines:
        print(line)
    return 0 if progress >= 100 else (0 if "Board adjourned" in lines[-1] else 1)


if __name__ == "__main__":
    sys.exit(main())
