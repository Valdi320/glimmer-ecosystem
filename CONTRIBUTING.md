# Contributing / Contribuir

Glimmer Core is a local-first MIT portable preview, built with AI assistance
and maintainer review. Source, exact release manifests, test cases and limits
are public. We welcome concrete reproduction reports, suggestions and code
fixes, including documentation.

## Start small

- Run [the first five-minute trial](FIRST-FIVE-MINUTES.md) on a disposable directory.
- If something fails, open a [bug report](https://github.com/Valdi320/glimmer-ecosystem/issues/new), sharing the release, Linux distribution, Python version, exact command, expected and actual output. Never include API keys, private files, credentials, personal paths or unredacted logs.
- For general questions or ideas, use [Discussions](https://github.com/Valdi320/glimmer-ecosystem/discussions).
- If you submit a change, explain its expected benefit, test the smallest relevant case and an intentionally wrong case where applicable. Keep tests and limits explicit. Do not silently relax isolation or approvals.
- Use only a specific reviewed release for installation. Optional models, compilers and third-party tools need their own installation and grants. A successful test is evidence for its stated scope, not a universal warranty.

For the dependency-free default suite from an extracted source release:

```sh
python3 -B -m unittest discover -s tests
```

Report skipped optional tests separately. Do not claim that they passed.
The public release's MIT license applies to contributions.

## En español

Empieza por la prueba de cinco minutos. Si falla en tu distribución, abre una
incidencia con la versión, el comando, el resultado esperado y el observado,
sin compartir información privada. Para propuestas y dudas, usa Discussions.
Las mejoras deben preservar las protecciones y demostrar beneficios concretos
con pruebas. Los compiladores, modelos y herramientas externas son opcionales
y se configuran expresamente.
