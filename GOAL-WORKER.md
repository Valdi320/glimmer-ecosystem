# Durable one-step text goal worker (RC12)

This optional command turns the existing manual goal store into a **bounded one-step text worker**. It does not start automatically, schedule work, run tools, shell, QA, project actions, write files in a project, or access external network services. The only model interaction is one request to the operator's configured validated loopback text API. Goals remain user-controlled; the model cannot mark them complete or start the queue.

Initialize/create/resume a goal as in [GOALS.md](GOALS.md). Choose its exact current ID and revision, a unique 32-character lowercase hex operation ID, and a time reservation of 1–120 seconds. Choose a trusted running local compatible API. For example, after the manual goal in GOALS.md has been created and resumed (revision 2):

```sh
python3 -m glimmer_core.goal_worker --store "$HOME/glimmer-goals-demo" step \
 --goal 11111111111111111111111111111111 \
 --operation 44444444444444444444444444444444 --revision 2 \
 --seconds 30 --endpoint http://127.0.0.1:8080 --model local \
 --confirm-local-disclosure
```

The operator explicitly confirms that the goal objective and up to two prior finalized text results for that goal may be sent to this chosen local API. The endpoint must be trusted; loopback alone does not establish its retention or external forwarding policy. Known secret patterns are filtered, but not every sensitive fact can be recognized. The returned model text remains untrusted.

## Exactly one authorized step

1. Under the existing state lock, validate the running goal and current revision and atomically reserve the operation. Deduct **all requested seconds before the model request**, create a charged checkpoint and mark the attempt `reserved` in the same canonical JSON file. There is no refund, even if a process crashes before making its request, a pause arrives first, a timeout occurs, the model fails or the result is rejected.
2. Only the worker receiving the original successful reservation publication may request one model output. A repeated operation ID acknowledges the durable reservation but never calls the model again. A separate OS lifetime lock prevents simultaneous workers or recovery while a worker is alive. This lock contains no state; the OS releases the lock on process death; the JSON file is the only durable authority.
3. Save a bounded valid text result and SHA-256 as `recorded` before finalizing. Finalization marks the receipt `finalized` without any model request. The goal status remains under manual control (running, paused, cancelled or elapsed). A final text receipt is not a proof of correctness or external work.
4. If the process crashes, loses an acknowledgment or times out, do not automatically retry the model. Inspect status and explicitly recover; a known persisted result can finalize without another call, while an uncertain reservation is abandoned without refund.

```sh
python3 -m glimmer_core.goal_cli --store "$HOME/glimmer-goals-demo" status
python3 -m glimmer_core.goal_worker --store "$HOME/glimmer-goals-demo" recover \
 --attempt ATTEMPT_ID --operation NEW_UNIQUE_OPERATION_ID --revision CURRENT_REVISION
```

Recovery operates only when no worker holds its lifetime lock. It marks `reserved` as `abandoned`, or `recorded` as `finalized`, preserving existing results and budget. Repeating the same successful recovery operation is idempotent. No model is started. A new attempt requires a new explicit operator command and a running goal; no automatic recovery, queue transfer or scheduling.

Concurrent pause/cancel is accepted under the regular state lock while the worker is in inference. Already authorized in-flight text can be retained; the worker does not start another call. If pause/cancel is visible before dispatch, the reserved attempt stays pending for recovery without calling the model. A pause racing just after the final dispatch check cannot revoke a request already entering the local API. Pending attempts block replacing the goal, advancing to the next goal, declaring completion, and manual checkpoints until explicitly resolved. The last reservation may debit all remaining seconds and mark the goal elapsed before its authorized request; it cannot start another attempt. The model never changes goal status. A phase timeout or late result leaves an uncertain reservation, not a successful retry.

## Format and durability

RC9 format 1 remains readable and unmodified by regular manual commands. The first successful explicit reservation upgrades that same state file to format 2, preserving the existing goals, queue, archive, checkpoints, remaining budget and operation ledger. The new attempts ledger links every attempt to its original charged checkpoint and operation fingerprint, plus its result and closure operations. Result integrity and operation order are validated on load. Earlier RC9 readers cannot read format 2; retain an appropriate protected backup before upgrading and do not roll back an old ledger then replay operations. Corrupt state is refused, never reconstructed automatically.

The existing atomic state replacement and state lock are reused. Capacity is reserved for closure operations, a bounded text result and a user pause/cancel while a running attempt is pending. No new journal, separate result file, scheduler, timer service or persistent worker is added. A crash before publication preserves old state; an uncertain reservation publication never causes another call; a crash after a recorded result allows explicit finalization only. Tests exercise actual process exits and separate concurrent processes with scripted model outputs. In addition, one compatible real local CUDA DFlash2 session reserved 45 of 180 seconds, recorded exact fictional text, returned duplicate_no_call without altering state on replay, and paused with 135 seconds remaining. No automatic queue or further model call ran.

Limits: 1–120 seconds reserved per request; one model call only; 3,000 result characters; up to two earlier finalized results in context; 64 attempts per store / 16 per goal; at most one unresolved attempt globally. Existing file, checkpoint, operation and goal limits remain. Budget is reserved, not measured actual usage; unused time is deliberately not refunded. Monotonic deadline checks before and after the call and the local adapter's socket timeout constrain ordinary execution but do not hard-preempt a hostile endpoint. Use trusted local APIs and external process supervision when requiring a hard wall-clock limit.

The state holds user objectives/results in plaintext under private local permissions. Explicit status can display stored text; do not place a goal store in public logs or commit its data. A receipt hash is evidence of recorded bytes, not a digital signature or external proof. No user's goals, histories or profiles are shipped.

## Español
Un único paso de trabajo de texto, pedido expresamente por el usuario. Antes de llamar al modelo se guarda el intento y se descuenta todo el tiempo reservado, en el mismo archivo de metas. Si falla o se cae el proceso, no se reintenta automáticamente ni se devuelve el tiempo. Se puede recuperar una respuesta ya registrada sin llamar de nuevo, o abandonar expresamente el intento incierto. Dos trabajadores no pueden ejecutar el mismo intento. Pausar o cancelar no borra el resultado de una llamada ya autorizada. El modelo no puede ejecutar herramientas, comandos o modificar archivos, ni decidir que la meta ha terminado. La cola sigue siendo manual. El formato anterior se conserva hasta que se reserva el primer paso y los cambios se publican atómicamente.
