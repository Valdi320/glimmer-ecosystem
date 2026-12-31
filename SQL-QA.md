# SQLite fixture QA / Pruebas SQL
The native SQL laboratory is available for explicitly provided fictitious data.
Use Linux with the same working offline QA sandbox described in [QA](QA.md).
The fixed worker uses system Python 3 and SQLite. No database or host program is
selected, downloaded or opened by this command. No model is necessary.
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
No fallback runs SQL on the host. Existing real database files are not supported
by this release. Support varies with the SQLite version installed on the host.

En castellano: permite comprobar si una consulta real devuelve exactamente las
filas y columnas esperadas, con datos ficticios en memoria. Si falla, no cambia
ninguna base de datos real. Usa ORDER BY para fijar el orden de las filas.
