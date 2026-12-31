# Durable goals and queue

This module records explicit goal transitions, not real autonomous work. No model, command, tool, timer, scheduler, external service, or project is launched. The original ecosystem's status, budget, checkpoint, explicit replacement and queue invariants have been adapted to a single bounded atomic state file using the already published secure local file primitives. Goals are not connected to the RC3 planner/model automatically.

Choose a new private directory outside the repository:

```sh
python3 -m glimmer_core.goal_cli --store "$HOME/glimmer-goals-demo" init
python3 -m glimmer_core.goal_cli --store "$HOME/glimmer-goals-demo" status
printf '%s\n' '{"objective":"Fictional objective","seconds":120}' |
 python3 -m glimmer_core.goal_cli --store "$HOME/glimmer-goals-demo" create --revision 0 --operation 11111111111111111111111111111111
printf '%s\n' '{"goal":"11111111111111111111111111111111"}' |
 python3 -m glimmer_core.goal_cli --store "$HOME/glimmer-goals-demo" resume --revision 1 --operation 22222222222222222222222222222222
printf '%s\n' '{"goal":"11111111111111111111111111111111","elapsed":30,"note":"Fictional progress"}' |
 python3 -m glimmer_core.goal_cli --store "$HOME/glimmer-goals-demo" checkpoint --revision 2 --operation 33333333333333333333333333333333
python3 -m glimmer_core.goal_cli --store "$HOME/glimmer-goals-demo" status
```

All modifying commands require the exact current revision and a unique caller-chosen 32-character lowercase hexadecimal operation ID. A new goal uses its creation operation ID as its ID. Repeating an operation with identical revision/action/payload returns the original applied revision and goal without running the transition twice. Reusing an operation ID with altered data or submitting a stale revision is refused. After an interrupted response, inspect status and retry the exact original operation if needed. No operation IDs are silently evicted.

| Command | JSON input | Effect |
|---|---|---|
| create | objective, seconds | Creates first goal, paused; refuses an existing active slot |
| enqueue | objective, seconds | Adds to FIFO queue |
| next | {} | Explicitly archives terminal active goal (if any), moves first queued goal to paused active slot |
| resume | goal | Only paused → running |
| pause | goal | Only running → paused |
| checkpoint | goal, elapsed, note | Records declared progress while running, subtracts elapsed seconds; 0 remaining → elapsed |
| complete | goal | Explicit user declaration, not verified success |
| cancel | goal | Ends running/paused goal without deleting results |
| replace | goal, objective, seconds | Archives the exact selected active goal with results; new goal is paused |
| drop-queued | goal | Archives the selected queued goal as cancelled |

Budget is 60–43,200 seconds, matching the original goal maximum. Time is deducted only from explicitly recorded checkpoint acknowledgments; there is no wall-clock countdown. This makes the simulation reproducible and does not imply actual work occurred. A pause preserves remaining budget. Old results and queued items survive replacement. Queued goals never start automatically. No model-provided actions are accepted or executed.

The single local JSON file contains canonical state, FIFO queue, archives, checkpoints and idempotency ledger. A lock serializes cooperating writers. The existing bounded atomic replacement verifies bytes and syncs files/directories. If a failure occurs before publication the old state remains; if the acknowledgment is lost after publication the same operation ID prevents double consumption or duplicate insertion. Tests include abrupt process exit on either side of the publication boundary, not a physical power-loss guarantee. Invalid, missing, corrupt or unsafe canonical state refuses all transitions without silently recreating or rolling back (which could reapply old operations). Preserve backups externally, and do not restore an outdated ledger and replay operations blindly.

Privacy: user-selected objectives and notes are stored in plaintext with a private directory and file mode. Do not put sensitive data in Git or public logs. This release ships no real goals, history, projects, credentials, profiles, or tools. The status command is explicit local inspection. This is not a same-user adversary sandbox or encryption. It is not a migration utility for the private installation.

Limits: 250,000 encoded bytes total, 64 goals including archives, 16 queued goals, 64 checkpoints per goal, 512 committed operations. Limits refuse changes while retaining state; export/rollover beyond them is not implemented. Choose a new independent store for another bounded experiment. The RC3 session store and lexical memory remain separate and compatible.

## Español
Este bloque guarda encargos y una cola duradera en una carpeta nueva. Puedes crear una meta, encolarla, pausarla, continuarla, registrar avance, cancelarla, sustituirla y recuperar el estado tras cerrar el programa. Cada cambio exige el identificador de operación y revisión actual; repetir exactamente la misma operación no vuelve a ejecutarla ni gasta dos veces el presupuesto. Una meta sustituida conserva sus resultados en el archivo. Las metas nuevas o de la cola sólo empiezan si lo pides. Si hay corrupción se informa y se impide escribir encima; no se inventa el estado. Es una máquina de estados manual/simulada, no un trabajador autónomo, y no conecta modelos ni ejecuta comandos. No contiene metas ni datos reales.

## Explicit durable text worker
See [GOAL-WORKER.md](GOAL-WORKER.md). Format 1 remains readable until a first explicit reservation upgrades the same file to format 2. A previous release cannot load the upgraded store; do not restore an outdated ledger and replay operations.
