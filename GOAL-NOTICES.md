# Local goal and attempt receipts (RC103)

Read pending receipts from an explicitly selected existing goal store and acknowledge one exact ID. No notification is sent to any external service; no background process, model call, scheduled execution or arbitrary command is added. A goal marked completed is a caller-declared status, not proof the requested job succeeded. Attempts marked finalized have a persisted text receipt; abandoned attempts do not have one.

```sh
glimmer goal-notices --store /path/to/private/goals pending
glimmer goal-notices --store /path/to/private/goals ack --id EXACT_NOTICE_SHA256 --confirm
```

Notices are derived deterministically from the existing validated state. A terminal goal with a still-reserved or recorded attempt is withheld until the attempt is finalized or abandoned. Notices survive advancing the queue because archived goals are retained. The pending list includes state, goal ID, attempt ID (where relevant), budget/time fields, and receipt SHA where available; no objective or model answer is copied. Use existing `goals status` / `goal-inspect` for details you expressly choose to inspect. Acknowledgment only changes a private, mode-0600 ledger inside the existing goal store, under its cooperating lock. It does not mark a goal complete, alter budgets or execute a task. Retry of the same acknowledgment is idempotent. A malformed, linked, or inconsistent receipt ledger is refused, not repaired silently.

## Español

Consulta qué metas o intentos han terminado en el almacén que tú eliges. Confirma un aviso concreto cuando ya se haya leído. No se envía ningún mensaje externo y no se modifica la meta. El estado registra lo que ocurrió según el sistema; no garantiza que el resultado de la tarea sea correcto.
