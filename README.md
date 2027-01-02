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

Planowanie zadań z wyłącznymi agentami i zasobami jest dostępne przez
`python3 swarm_manager.py --schedule plan.json`. Zadania gotowe do wykonania
są rozpatrywane w kolejności identyfikatorów i umieszczane w najwcześniejszym
wolnym terminie; jest to deterministyczna heurystyka, bez gwarancji najkrótszego
harmonogramu. Współdzielone zasoby i agenci powodują oczekiwanie zadań.

`python3 swarm_manager.py --workload plan.json` pokazuje czas pracy,
bezczynność i wykorzystanie każdego agenta oraz zasobu w całym czasie projektu.
`python3 swarm_manager.py --availability plan.json` wypisuje dla każdego
agenta i zasobu wolne przedziały między początkiem a końcem projektu, w tym
przerwy przed pierwszym i po ostatnim zadaniu. Stykające się zadania nie tworzą
przerwy; raport obejmuje tylko agentów i zasoby występujące w planie.
`python3 swarm_manager.py --export-schedule plan.json harmonogram.json` zapisuje
czas projektu i listę zadań z początkiem, końcem, agentem i zasobami. Te trzy
polecenia przyjmują plany ze współdzielonymi zasobami, ale odrzucają błędy
struktury i zależności.

`python3 swarm_manager.py --schedule-delay plan.json TASK_ID DNI` porównuje
harmonogram przed i po wydłużeniu czasu wykonania zadania o podaną nieujemną,
skończoną liczbę jednostek. Uwzględnia zależności, agentów i zasoby oraz
pokazuje zmiany początku i końca zadań. Harmonogram jest wyliczany od nowa tą
samą heurystyką, więc zadania mogą także przesunąć się na wcześniejszy termin;
nie jest to symulacja stanu rozpoczętych już prac.

`python3 swarm_manager.py --snapshot plan.json CHWILA` pokazuje zadania
zakończone, trwające i oczekujące oraz zajętych i wolnych agentów i zasoby
w podanej chwili harmonogramu. Zadanie trwa od początku włącznie do końca
wyłącznie. Chwila musi być nieujemną, skończoną liczbą; można także sprawdzić
stan po zakończeniu projektu. Raport opisuje plan, a nie rzeczywisty postęp.

`python3 swarm_manager.py --compare-schedules stary.json nowy.json` porównuje
dwie wersje planu: czas projektu, dodane i usunięte zadania oraz zmiany ich
terminów, agentów, zasobów i zależności. Oba harmonogramy są liczone osobno
tą samą heurystyką z uwzględnieniem wyłączności agentów i zasobów; przesunięcia
mogą więc dotyczyć także zadań, których definicji nie zmieniono. Kolejność
zasobów i zależności w pliku nie jest traktowana jako zmiana.
