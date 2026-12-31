# Roc QA / Pruebas Roc

The native Roc quality-check operation is available for one standalone
headerless type module. It was checked with Roc nightly-2026-12-21-7b8f42a
and uses the existing offline Linux QA sandbox. It is not a full Roc project
runner or formal proof. Install the matching compiler separately from
[the Roc project](https://www.roc-lang.org/); no compiler is bundled.
Supply its absolute path, verified SHA-256, and explicit execution approval.
The dedicated executable cap is 320 MiB; generic tool limits do not change.

Example (set ROC_SHA to your independently verified digest):

```sh
glimmer roc-qa --roc /absolute/path/to/roc --roc-sha256 "$ROC_SHA" --confirm-execution <<'JSON'
{"module":"Probe","source":"Probe := I64\ndouble = |x| x * 2\n","mode":"test","expectations":["double(3) == 6","double(0) == 0","double(-2) == -4"]}
JSON
```

For check-only use mode check and an empty expectations list.
For test mode the caller supplies 1–32 single-line independent boolean
expectations, which are appended separately; source containing embedded
expectations or import/platform/package/app/module keywords is refused.
This deliberately narrow profile is not a general Roc parser, and may
also reject these words in comments or strings. No dependency download,
external platform, user-selected flags, host fallback or native generated
executable is used. Pure interpreter tests run with cache off and one job.
Exact nonzero test count, clean exit, complete output and pinned runtime
identity are required; a warning, zero tests or incorrect result cannot
count as pass. Finite tests cannot establish all possible behaviors.

En castellano: permite comprobar tipos y ejecutar pruebas puras reales
de un módulo Roc autónomo, sin paquetes ni plataformas externas. Las
comprobaciones se aportan aparte del código y no se acepta que se ejecuten
cero pruebas. El compilador lo aporta el usuario.
