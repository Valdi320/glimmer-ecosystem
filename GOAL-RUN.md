# Explicit bounded multi-step text goals

The RC12 one-step goal worker can be chained for an explicitly authorized number of text steps. No extra durable ledger is created. This command does not launch a scheduler, start the queue, execute tools/shell/QA, write projects, apply a model-proposed change, or declare completion.

Choose the current running goal, its exact revision, a unique run ID (32 lowercase hex characters) that has never been used in this store, number of steps 1–8 and conservative seconds reserved per step 1–120. Select the trusted local API and explicitly confirm disclosure. For example:
```sh
glimmer goal-run --store /path/to/private-goals --goal GOAL_ID --revision 2 \
  --run-id 1234567890abcdef1234567890abcdef --steps 3 --seconds 30 \
  --endpoint http://127.0.0.1:8080 --model local --confirm-local-disclosure
```
A new explicit run starts only from the specified running goal, with no pending attempt. Each step uses the existing worker with deterministic distinct operation IDs, reserves time before calling and records/finalizes the result. It checks the exact expected state revision between steps, and stops on pause/cancel/revision change, elapsed or insufficient budget, failed or uncertain result, or the step limit. No implicit retries. A run ID with an existing attempted operation refuses an entire replay without calling the model. Recover an uncertain individual attempt separately using GOAL-WORKER.md; start a new run ID and current revision only after the user deliberately chooses to continue.

A competing worker cannot make simultaneous calls through the same store because the existing worker lock and revision checks serialize reservation. A concurrent manual update stops a chain rather than silently adopting new instructions. Previously finalized results are retained. The API endpoint must be trusted and compatible; a successful text receipt records model output, not proof of external actions. Time is charged conservatively, not measured execution.

## Español
Encadena de uno a ocho pasos de texto con autorización concreta. Usa la misma máquina de metas y los mismos recibos, descuenta el tiempo antes de cada llamada y se detiene si cambia el objetivo, hay una pausa, falta tiempo o el resultado queda incierto. Repetir un ID de ejecución ya utilizado no vuelve a llamar. No inicia otras metas ni ejecuta herramientas.
