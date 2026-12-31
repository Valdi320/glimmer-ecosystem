# Glimmer Core

**Herramientas de IA local bajo licencia MIT.** Edición pública instalable de parte del ecosistema Glimmer. No incluye modelos, motores de inferencia, compiladores, datos personales ni la instalación privada completa. No incluye Goose ni Loop.

[English](README.md) · [Instalación](INSTALL.md) · [Versiones](RELEASE.md) · [Inventario](ECOSYSTEM-PORTABILITY.md) · [Seguridad](SECURITY.md)

## Empezar

Linux y Python 3.11 o superior, sin dependencias Python externas. Descarga una versión de confianza y verifica su manifiesto. Sigue [INSTALL.md](INSTALL.md) para una instalación offline en directorios versionados. No necesita sudo ni descarga automáticamente modelos o compiladores. Guarda tus datos en carpetas privadas elegidas por ti.

Desde el código extraído y verificado:
```sh
python3 -B -m glimmer_core --help
python3 -B -m glimmer_core route 'Analiza la concurrencia a fondo, sin internet' --tokens 800
```
Para usar un modelo, indica un servidor local compatible en loopback. Puede ser tu servidor o el [adaptador opcional llama-server](RUNTIME.md) con tus propios archivos legítimos. Incluye límites de recursos y un perfil CUDA DFlash2 probado, pero no instala modelos, motores ni controladores. Si requiere clave, proporciona el nombre de una variable de entorno mediante `--auth-env`; no subas la clave al repositorio.

## Qué permite

| Comando | Función |
|---|---|
| `assistant` | [Conversación con plan inteligente](SMART-PLAN.md), individual o constante, y salidas explícitas. |
| `chat`, `sessions` | [Conversación local](CHAT.md), [sesiones recuperables](SESSIONS.md) y [memoria lexical](MEMORY.md) y [recuerdos contextualizados](CONTEXT-MEMORY.md) con fuentes comprobables. |
| `plan`, `route`, `check` | Planificación refutada, clasificación de esfuerzo y comprobación de restricciones finitas mediante solver Rust opcional. |
| `permissions`, `tool-chat` | [Lectura de proyecto con permisos explícitos](CAPABILITIES.md) y [consulta del modelo mediante herramientas autorizadas](TOOL-CHAT.md). |
| `languages`, `code` | [27 guías de lenguajes y herramientas](LANGUAGES.md) y [programación guiada](GUIDED-CODE.md) con comprobaciones autorizadas. |
| `qa` | [Laboratorio aislado](QA.md) y [C, Rust enlazado y C++ compilado](COMPILED-LANGUAGES.md) con herramientas propias instaladas. |
| `goals`, `goal-step`, `goal-run` | [Metas persistentes](GOALS.md), [paso recuperable](GOAL-WORKER.md) y [varios pasos de texto acotados](GOAL-RUN.md). |
| `runtime`, `install` | [Motor local compatible](RUNTIME.md) e [instalación offline](INSTALL.md). |
| `quickstart`, `doctor` | [Primer uso](QUICKSTART.md) y [diagnóstico](DOCTOR.md). |
| `patch`, `bundle-patch`, `save-code` | [Cambios aprobados por lotes](BUNDLE-PATCH.md) y [guardado revisado](GUIDED-CODE.md). |
| `cargo-qa`, `lsp-qa`, `script-qa`, `go-qa` | [Cargo](CARGO-QA.md), [Clangd](LSP-QA.md), [Node/TS](SCRIPT-QA.md), [Go](GO-QA.md). |
| `goal-inspect`, `project-map` | [Recuperación](GOAL-INSPECT.md) y [mapa de fuentes](PROJECT-MAP.md). |
| `web-evidence`, `research-evidence`, `local-search` | [Consulta web](WEB-EVIDENCE.md), [síntesis](RESEARCH.md) y [búsqueda opcional](LOCAL-SEARCH.md). |

Cada comando tiene `--help`. Un plan estable significa que dos revisiones del mismo modelo no encontraron objeciones materiales; no significa que se haya ejecutado. Las pruebas sólo certifican los casos comprobados. Los recibos de metas acreditan resultados de texto y presupuesto reservado, no trabajo externo.

### Conversar

```sh
python3 -B -m glimmer_core sessions --store /ruta/privada/sesiones init
python3 -B -m glimmer_core assistant --interactive \
  --store /ruta/privada/sesiones \
  --endpoint http://127.0.0.1:8080 --model TU_MODELO_LOCAL
```

No ejecuta planes automáticamente ni busca en Internet. El acceso a proyectos y las pruebas requieren autorización explícita. C++ enlazado con Zig sigue sin superar los límites; el enlace mediante g++ del sistema no se ha verificado aquí.

### Comprobación formal finita opcional

```sh
rustc --edition=2024 -F unsafe-code -O rust/main.rs -o constraints-solver
python3 -B -m glimmer_core check --solver ./constraints-solver --problem 'Dos cantidades suman 10. Una vale 4. ¿Cuánto vale la otra?' < examples/constraints.json
```
Resultado esperado: 6. El solver puede responder desconocido. Usa sólo ejecutables de confianza.

## Pruebas y límites

```sh
python3 -B -m unittest discover -s tests -v
rustc --edition=2024 -F unsafe-code --test rust/main.rs -o constraints-tests
./constraints-tests
```
La batería normal utiliza datos ficticios y respuestas simuladas; QA real requiere el aislamiento Linux y compiladores indicados en [QA.md](QA.md). Los ensayos reales DFlash2 y la instalación independiente en Debian están documentados en [RELEASE.md](RELEASE.md). No se garantiza el mismo resultado con cualquier modelo o equipo.

Aún no incluye el índice semántico/grafo completo, escritura y compilación general de proyectos, servicios web o de assets externos, interfaz gráfica completa, arbitraje de recursos entre aplicaciones ni toda la automatización multi-herramienta. Excluye expresamente información y configuración privada, modelos y binarios de terceros.

Licencia MIT para el código y material original adaptado ([LICENSE](LICENSE)). Herramientas y documentación externas conservan sus licencias propias. [SOURCE-PROVENANCE.json](SOURCE-PROVENANCE.json) recoge procedencia y huellas.

## Cambios de archivo controlados
Consulta [PROJECT-PATCH.md](PROJECT-PATCH.md). Puedes revisar y aprobar la creación o modificación exacta de un archivo de texto. El modelo no obtiene permisos de escritura automática; la creación nunca sobrescribe.

## Guardar código generado y revisado
Consulta [GUIDED-SAVE.md](GUIDED-SAVE.md). Revisa el archivo exacto generado y aprueba su destino. Los borradores se distinguen de los resultados que declaran pruebas superadas; el guardado no vuelve a certificar QA.

**Diagnóstico local:** ejecuta `glimmer doctor` (opcional `--json`). Consulta [DOCTOR.md](DOCTOR.md); no inicia modelos, compiladores ni instalaciones.

**Rust de varios archivos:** glimmer cargo-qa comprueba una biblioteca pequeña sin dependencias y sin red. Consulta [CARGO-QA.md](CARGO-QA.md).

**Cambios de varios archivos:** glimmer bundle-patch permite revisar y aprobar hasta ocho cambios ordenados. Consulta [BUNDLE-PATCH.md](BUNDLE-PATCH.md).

**Recuperar una meta de texto:** glimmer goal-inspect explica los intentos observados sin modificar el estado. [GOAL-INSPECT.md](GOAL-INSPECT.md).

**Análisis semántico C/C++:** glimmer lsp-qa localiza definiciones y consulta tipos con Clangd explícito. Consulta [LSP-QA.md](LSP-QA.md).

**JavaScript y TypeScript:** glimmer script-qa verifica sintaxis, tipos estrictos y casos de prueba de un archivo. [SCRIPT-QA.md](SCRIPT-QA.md).

Las guías de JavaScript y TypeScript nativo ya se conectan al flujo de generación, verificación con casos independientes y guardado aprobado. Consulta [GUIDED-CODE.md](GUIDED-CODE.md).

**Mapa de proyecto:** glimmer project-map recoge huellas y declaraciones Python de archivos autorizados explícitamente. [PROJECT-MAP.md](PROJECT-MAP.md).

**Consulta web pública:** glimmer web-evidence obtiene texto de una URL HTTPS confirmada explícitamente, sin sesiones ni redirecciones. [WEB-EVIDENCE.md](WEB-EVIDENCE.md).

**Investigación local:** glimmer research-evidence sintetiza fuentes públicas explícitas con identificadores y citas literales comprobadas. [RESEARCH.md](RESEARCH.md).

**Buscador opcional:** glimmer local-search consulta un SearXNG local indicado explícitamente por el operador. [LOCAL-SEARCH.md](LOCAL-SEARCH.md).

**Go:** glimmer go-qa compila un archivo explícito y verifica casos exactos sin red. [GO-QA.md](GO-QA.md).

La guía Go se conecta al flujo de generación, verificación independiente y guardado aprobado. Consulta [GUIDED-CODE.md](GUIDED-CODE.md).

**Primer uso:** glimmer quickstart init prepara una carpeta nueva privada y glimmer quickstart chat abre la conversación local explícita. [QUICKSTART.md](QUICKSTART.md).

**Migración privada:** glimmer session-transfer permite exportar una conversación revisada e importarla en otro espacio de trabajo con nuevo ID. [SESSION-TRANSFER.md](SESSION-TRANSFER.md).

**Propuesta de cambios:** glimmer project-propose lee archivos autorizados y propone sustituciones con una vista previa independiente. [PROJECT-PROPOSE.md](PROJECT-PROPOSE.md).
