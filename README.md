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
