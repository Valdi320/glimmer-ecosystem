# Durable bounded quality jobs (RC105 preview)

Run an explicitly reviewed request through one of the eleven existing quality adapters, with an owner-controlled durable reservation and receipt. This is a foreground, one-shot operation: it does not schedule background processes, run arbitrary shell commands, add tools to the model, or start a model. Each adapter retains its existing sandbox, pinned runtime, deadlines and result checks.

```sh
glimmer quality-jobs --store /path/private/jobs init
glimmer quality-verify preview < request.json
# Use the exact approval reported by preview and a new 32-digit lowercase hexadecimal job ID.
glimmer quality-jobs --store /path/private/jobs start --id JOB_ID --approve APPROVAL --confirm-execution < request.json
glimmer quality-jobs --store /path/private/jobs status --id JOB_ID
glimmer quality-jobs --store /path/private/jobs result --id JOB_ID --confirm-read
```

A successful reservation is persisted before the adapter runs. Reusing the same job ID and exact request never runs again, even if the original process was interrupted. Reuse for a different request is refused. A fresh explicit job is required for another execution. There is one live cooperating worker per private store; status does not block on the adapter. `reserved_or_interrupted` means that no final receipt has been confirmed, not proof a process is running. An adapter failure or an oversized result returns `unconfirmed`; no generic retry or automatic recovery is attempted. A returned adapter status is not a universal proof of the task's correctness.

The 0700 store has a maximum of 32 jobs and mode-0600 records. The reservation contains only tool, ID and approved request digest; the optional receipt contains the bounded adapter result and digest. `status` omits the result, while `result --confirm-read` intentionally reads it and may expose sensitive diagnostics to the operator's terminal. No result or source is sent to a model or outside service. Records are immutably published using Linux anonymous file descriptors and no-overwrite publication; unsupported filesystems fail closed. Cooperative locks do not protect against a malicious process with the same account privileges or deliberate removal of the store; retain the store, do not edit or restore an older copy to replay jobs.

## Español

Puedes ejecutar uno de los comprobadores de calidad ya disponibles como un trabajo con recibo duradero. Si lo interrumpes, el mismo identificador no lo ejecutará otra vez. Puedes consultar el estado desde otra terminal. El resultado solo se muestra si lo solicitas. No hay ejecución de comandos libres ni trabajos lanzados automáticamente.
