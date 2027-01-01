# swarm-manager

[SZ](sz.html) | [SZ.txt](sz.txt) | [SZv3](https://antlerpaw.github.io/pawsnap-hub/cipher.html)

🏠 Antler & Paw Labs home: https://antlerpaw.github.io/

Swarm manager for Antler & Paw Labs agent projects.

Run `python3 swarm_manager.py --auto` for an automatic simulation. Use
`python3 swarm_manager.py my-seed --plan` to print a reproducible automatic
run for that seed without prompting or saving state.

Validate a task plan and print its scheduled waves with
`python3 swarm_manager.py --validate-plan plan.json`. Export a validated plan
as formatted JSON with
`python3 swarm_manager.py --export-plan plan.json plan-export.json`.

Inspect the dependency graph with `python3 swarm_manager.py --dependencies
plan.json`. The report includes missing dependencies and cycles, followed by a
stable topological order and dependency waves. Use `--critical-path plan.json`
to calculate the longest dependency chain, project duration, early/late start
and finish times, and slack per task. Task `duration` is a positive number and
defaults to 1. The `sz.html` page offers both reports locally; selected files
stay in the browser.

Simulate delaying one task with `python3 swarm_manager.py --delay plan.json
TASK_ID DAYS`. The report compares start and finish times, lists moved tasks,
shows the project extension, and includes the critical path for the delayed
schedule. Delays must be nonnegative numbers.
