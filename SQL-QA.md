# SQLite fixture QA / Pruebas SQL
The native SQL laboratory is available for explicitly provided fictitious data.
Use Linux with the same working offline QA sandbox described in [QA](QA.md).
The fixed worker uses system Python 3 and SQLite. The default fixture mode selects no existing database. No model is necessary.
Explicit test consent is required.

```sh
glimmer sql-qa --confirm-test <<'JSON'
{"setup":"CREATE TABLE sales(id INTEGER, amount INTEGER); INSERT INTO sales VALUES(1,10),(2,20);","query":"SELECT SUM(amount) AS total FROM sales","expected":{"columns":["total"],"rows":[[30]]}}
JSON
```

The result distinguishes `tests_pass`, `oracle_mismatch`, a refused or failed
query, and an unavailable sandbox. The expected rows and columns are compared
exactly, including order and integer vs real values; use ORDER BY when order
matters. NULL is JSON null. Only strings, finite numbers, and null are supported;
BLOBs or oversized outputs are refused. This is bounded fixture evidence, not
a guarantee about every database or workload.

Setup permits ordinary main-memory tables, indexes and inserts; it does not
permit attaching databases, virtual tables, views, triggers or changing PRAGMAs.
The query must start with SELECT or WITH, is a single SQLite statement, and runs
with query_only enabled and an allowlist of read operations and built-in
functions. Extensions and filesystem functions are unavailable. The worker
caps VM progress, SQLite limits, 500 rows, 64 columns, 24,000 result characters
and 10 seconds; existing offline preflight and resource protection remain.
No fallback runs SQL on the host. Support varies with the SQLite version installed on the host.

En castellano: permite comprobar si una consulta real devuelve exactamente las
filas y columnas esperadas, con datos ficticios en memoria. Si falla, no cambia
ninguna base de datos real. Usa ORDER BY para fijar el orden de las filas.


## Closed existing SQLite snapshots (RC81)

For a database controlled by the caller, first close its application and create
an independent, owner-private **rollback-mode** copy (not a live/WAL database).
The caller explicitly chooses the absolute canonical path and exact SHA-256.
The file must be regular, owned by the caller, at most 64 MiB, and inaccessible
to group/others. Any -wal, -shm or -journal sidecar (even an empty or dangling
symlink), WAL-mode header, invalid header or unsupported schema is refused.

```sh
glimmer sql-qa --confirm-test --confirm-closed-db --confirm-read \
  --database /absolute/path/to/closed-private-copy.sqlite \
  --database-sha256 "$EXPECTED_SHA" <<'JSON'
{"query":"SELECT SUM(amount) AS total FROM sales","expected":{"columns":["total"],"rows":[[30]]}}
JSON
```

Set EXPECTED_SHA to the verified 64-character lowercase digest and replace the example path.
In this mode setup is forbidden. The source bytes are read via the existing
descriptor-anchored file helper, not opened by SQLite on the host. Only
those bytes are copied into a private sandbox; a fixed read-only immutable
URI opens the copy. Main ordinary tables are allowlisted; views, triggers,
virtual/shadow tables and schema introspection are refused. No data or
filename goes to a model or network. Source identity, hash and sidecars are
checked again before returning; a changed source yields snapshot_changed
without result rows. This detects observable changes, not all open handles
or concurrent writers; the caller must use a closed, independent snapshot.
The original file is not modified, though file reads may update access time.

En castellano: permite consultar una copia cerrada y privada de una base
SQLite real sin modificar el original. Si cambia, hay un archivo de escritura
pendiente o no coincide su huella SHA-256, rechaza la consulta. No admite bases
activas ni WAL, ni envía datos a la IA.

### Fictional ledger regression

In the synthetic payout test, each of two snapshots (before and after reopening)
contains three contracts with amounts 4, 7 and 7, starting balance 100. The
correct grouped result is 118 in both snapshots. Deduplicating on amount with
SUM(DISTINCT amount) incorrectly yields 111; replaying contract 3 in the reopened
snapshot incorrectly yields 125. Both are rejected by the exact row oracle.
A separate per-contract count catches the repeated ID even if other totals
happen to offset it. This is purely fictitious fixture evidence, not a game
engine integration, real database or save-file test.
