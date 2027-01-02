# Glimmer Core

**Ecosistema de herramientas para asistentes de IA local, con licencia MIT.** Aprende a usar tus modelos locales con planificación, memoria, comprobaciones de código y herramientas bajo permisos explícitos. Esta es una edición pública portátil en desarrollo: no incluye pesos de modelos, motores ajenos, credenciales, proyectos personales ni la instalación privada completa.

[English](README.md) · [Instalación](INSTALL.md) · [Primer uso](QUICKSTART.md) · [Inventario y límites](ECOSYSTEM-PORTABILITY.md) · [Seguridad](SECURITY.md) · [Versiones](RELEASE.md) · [RC95 comprobada en Debian](https://github.com/Valdi320/glimmer-ecosystem/releases/tag/v0.1.0-rc.95)


**Empieza aquí: [prueba Glimmer en cinco minutos](FIRST-FIVE-MINUTES.md)** — sin modelo de IA, gráfica, compilador Rust ni user-systemd. Revisa una edición, comprueba que rechaza otra distinta y aplica únicamente la que aprobaste.

**[Demostración ProofGate en 75 segundos (vídeo MP4)](https://github.com/Valdi320/glimmer-ecosystem/releases/download/v0.1.0-rc.97/glimmer-proofgate-demo.mp4)** · [Fuente del vídeo y resultados observados](https://github.com/Valdi320/glimmer-ecosystem/releases/download/v0.1.0-rc.97/glimmer-proofgate-demo-source.zip) · [Prueba avanzada en Linux compatible](examples/proofgate/README.md).

El vídeo muestra resultados reales RC95 en Bazzite y ejecuciones directas de los ejemplos en Debian; no es una demostración de un modelo en vivo ni prueba de inteligencia general. RC95 superó 834 pruebas aplicables en Debian limpio (166 opcionales omitidas); RC97, 1.034 en el PC de desarrollo configurado. RC99 también se instaló en Debian limpio (886 pruebas aplicables correctas y 178 opcionales omitidas). RC110 también se instaló en Debian 13 limpio (1.044 pruebas aplicables correctas y 195 opcionales omitidas). [Cómo contribuir](CONTRIBUTING.md).

## Empieza en tres pasos

1. **Instala.** Linux y Python 3.11 o superior, sin dependencias Python externas para el núcleo. Descarga una [versión previa RC111](https://github.com/Valdi320/glimmer-ecosystem/releases/tag/v0.1.0-rc.111) (instalación limpia en Linux comprobada; RC110 comprobada independientemente en Debian 13; no estable) u otra [versión previa numerada](https://github.com/Valdi320/glimmer-ecosystem/releases), comprueba su manifiesto según [INSTALL.md](INSTALL.md) y ejecuta el lanzador de esa versión. No necesita sudo ni sobrescribe otra instalación.
2. **Crea un espacio privado.** Desde el directorio instalado, sustituye la ruta por una carpeta nueva de tu propiedad:

   ```sh
   ./glimmer quickstart init --workspace /path/owned/glimmer --enable-guide python --enable-guide rust
   ./glimmer quickstart inspect --workspace /path/owned/glimmer
   ```

3. **Habla con tu modelo local.** Arranca tú un servidor compatible o usa el [adaptador opcional llama-server](RUNTIME.md) con tus propios archivos legítimos. Confirma la comunicación local:

   ```sh
   ./glimmer quickstart chat --workspace /path/owned/glimmer \
     --endpoint http://127.0.0.1:18127 --model local --confirm-local-disclosure
   ```

No se descargan modelos, crean permisos ni contactan servicios automáticamente. Si tu servidor exige una clave, indica su variable de entorno con `--auth-env`; no la escribas en el comando, repositorio o conversación.

## Qué puedes hacer

| Función | Comandos y guía |
|---|---|
| Conversación y planificación | `assistant`, `chat`, `route`, `plan` — [plan inteligente](SMART-PLAN.md), [chat](CHAT.md), [terminal](TERMINAL.md) |
| Plan con fuentes públicas | `evidence-plan`, `research-evidence`, `research-pdf`, `web-evidence`, `artifact-fetch`, `archive-stage`, `local-search` — [investigación](RESEARCH.md), [plan con fuentes](EVIDENCE-PLAN.md), [búsqueda opcional](LOCAL-SEARCH.md), [evidencia web](WEB-EVIDENCE.md) |
| Historial y memoria | `sessions`, `semantic-memory`, `semantic-index`, `semantic-multi`, `memory-chat`, `notes`, `session-transfer` — [sesiones](SESSIONS.md), [memoria](MEMORY.md), [contexto](CONTEXT-MEMORY.md), [notas explícitas](OWNER-NOTES.md), [transferencia privada](SESSION-TRANSFER.md), [búsqueda híbrida entre sesiones](SEMANTIC-MULTI.md) |
| Metas recuperables | `goals`, `goal-step`, `goal-run`, `goal-inspect`, `goal-notices` — [metas](GOALS.md), [paso](GOAL-WORKER.md), [ejecución](GOAL-RUN.md), [recuperación](GOAL-INSPECT.md) |
| Herramientas de proyecto | `permissions`, `tool-chat`, `project-map`, `project-git`, `project-git-diff`, `file-ops`, `structural-search`, `project-propose` — [permisos](CAPABILITIES.md), [herramientas del modelo](TOOL-CHAT.md), [mapa de fuentes](PROJECT-MAP.md), [revisión de cambios Git](PROJECT-GIT-DIFF.md), [propuesta de cambios](PROJECT-PROPOSE.md) |
| Escrituras aprobadas | `patch`, `bundle-patch`, `save-code` — [archivo individual](PROJECT-PATCH.md), [lote](BUNDLE-PATCH.md), [guardar código](GUIDED-SAVE.md) |
| Lenguajes y comprobaciones | `languages`, `skills`, `skill-recipes`, `skill-guided`, `code`, `qa`, `cargo-qa`, `project-cargo-qa`, `project-python-qa`, `vendored-cargo-qa`, `proof-qa`, `code-benchmark`, `script-qa`, `sql-qa`, `roc-qa`, `experimental-qa`, `koka-qa`, `flix-qa`, `proptest-qa`, `idris2-qa`, `criterion-qa`, `lean4-qa`, `verus-qa`, `kani-qa`, `quality-verify`, `quality-guided`, `gleam-qa`, `odin-qa`, `zig-qa`, `go-qa`, `check` — [28 guías](LANGUAGES.md), [programación guiada](GUIDED-CODE.md), [QA](QA.md), [C/C++ y Rust](COMPILED-LANGUAGES.md), [Cargo](CARGO-QA.md), [Project Cargo QA](PROJECT-CARGO-QA.md), [Project Python QA](PROJECT-PYTHON-QA.md), [Vendored Cargo QA](VENDORED-CARGO-QA.md), [JS/TS](SCRIPT-QA.md), [Pruebas SQLite](SQL-QA.md), [Go](GO-QA.md), [Roc](ROC-QA.md), [Bend2/Lobster](EXPERIMENTAL-QA.md), [Koka](KOKA-QA.md), [Flix](FLIX-QA.md), [Proptest](PROPTEST-QA.md), [Idris 2](IDRIS2-QA.md), [Criterion](CRITERION-QA.md), [Lean 4](LEAN4-QA.md), [Verus](VERUS-QA.md), [Kani](KANI-QA.md), [Quality verify](QUALITY-VERIFY.md), [Guided quality](QUALITY-GUIDED.md), [Gleam](GLEAM-QA.md), [recetas revisables de herramientas](SKILL-RECIPES.md), [Odin](ODIN-QA.md), [Zig](ZIG-QA.md), [pruebas de juego sin GPU](SKILLS.md#fixed-headless-run-script-rc68) |
| Navegar código y grafos | `lsp-qa`, `rust-lsp`, `project-rust-lsp`, `graphify-query`, `graphify-build` — [C/C++](LSP-QA.md), [Rust](RUST-LSP.md), [Graphify](GRAPHIFY.md) |
| Estructura de assets | `bob-inspect`, `bob-build`, `bob-export`, `bob-guided`, `sculta-qa`, `muslin-qa`, `ferracotta-qa`, `asset-guided` — [assets Bob](BOB-ASSET.md), [contactos Sculta](SCULTA-QA.md) |
| Instalación y diagnóstico | `quickstart`, `documents`, `install`, `doctor`, `runtime` — [primer uso](QUICKSTART.md), [instalar](INSTALL.md), [diagnóstico](DOCTOR.md), [motor local](RUNTIME.md) |

Ejecuta `./glimmer COMMAND --help` para conocer las opciones exactas. Los compiladores, Graphify, Rust Analyzer, SearXNG y el motor de inferencia son opcionales, se configuran expresamente y no se incluyen en este repositorio.

## Qué significa que una prueba pase

Las pruebas normales utilizan datos sintéticos, paquetes de modelo simulados y archivos temporales. Las comprobaciones reales opcionales necesitan herramientas compatibles y aislamiento Linux con namespaces y cgroups. No se desactiva el aislamiento para forzar una prueba.

```sh
python3 -B -m unittest discover -s tests -v
rustc --edition=2024 -F unsafe-code --test rust/main.rs -o constraints-tests
./constraints-tests
```

Un plan revisado no es una implementación terminada; una fuente citada no garantiza su verdad; un grafo no prueba llamadas reales. Graphify y Rust Analyzer pueden complementarse cuando el modelo detecta datos incompletos. No se garantiza acierto universal, investigación exhaustiva, construcción de proyectos arbitrarios ni autonomía sin supervisión. Consulta el [inventario verificable](ECOSYSTEM-PORTABILITY.md).

## Licencia y aportaciones

MIT cubre nuestro código y las guías originales adaptadas. Los programas y modelos externos conservan sus licencias. No publiques credenciales, fuentes privadas, grafos reales o historias de conversación. Las incidencias reproducibles en [Issues](https://github.com/Valdi320/glimmer-ecosystem/issues) son bienvenidas.

[Muslin garment candidates / prendas](MUSLIN-QA.md).

[Ferracotta creature candidates / criaturas](FERRACOTTA-QA.md).

[Guided assets / assets guiados](ASSET-GUIDED.md).

[ProofGate regression evidence / evidencia de regresión](PROOF-QA.md).

[Documents / documentos](DOCUMENTS.md).

[Semantic memory / memoria semántica](SEMANTIC-MEMORY.md).

[Custom skills / habilidades propias](SKILLS.md).

[Búsqueda estructural de código](STRUCTURAL-SEARCH.md): analizador ast-grep opcional.

[Comparación de rendimiento con salida comprobada](CODE-BENCHMARK.md) mediante Hyperfine opcional.

[Plan de imagen local y comprobación estructural de PNG](IMAGE-PLAN.md): `image-plan`, `image-latest` (requiere motor de imagen local externo).

`image-engine`: ejecución local opcional de una a cuatro imágenes con SD CLI, plan aprobado, motor y pesos verificados y reserva GPU cooperativa ([guía](IMAGE-PLAN.md)).

`image-guided`: interpretación de encargos de imagen en lenguaje natural por el modelo local; revisión antes de generar ([guía](IMAGE-PLAN.md)).

[Project Git status / Estado Git de proyecto](PROJECT-GIT.md) — explicit read-only offline inspection.

[Verified artifact acquisition / Descarga verificada](ARTIFACT-FETCH.md) — explicit exact SHA-256 and size; no automatic execution.

[Inert archive staging / Extracción aislada](ARCHIVE-STAGE.md) — reviewed ZIP/tar.gz, no execution.

`local-docs`: [Local documentation search / búsqueda documental local](LOCAL-DOCS.md).

`file-ops`: [Reviewed local file operations / Operaciones locales revisadas](FILE-OPS.md).

`goal-notices`: [Local goal receipts / Avisos locales](GOAL-NOTICES.md).

`image-latest`: [Recent local images / Imágenes recientes](IMAGE-LATEST.md).

- `quality-jobs`: [Trabajos de calidad duraderos](QUALITY-JOBS.md): comprobaciones aprobadas con recibos, sin reintento automático ni comandos libres.

`project-git-commit`: [Commits locales revisados, solo cambios preparados](PROJECT-GIT-COMMIT.md).

`image-label`: [Rotulación literal PNG por CPU](IMAGE-LABEL.md), conserva los píxeles descodificados fuera del rectángulo.

[Guías de referencia opcionales](TOOL-GUIDES.md): Patina, Game Assets, Outprinted, Remaster y llama.cpp; registro manual, sin permisos de ejecución.
