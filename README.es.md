# Glimmer Core — edición portable inicial

Herramientas de diseño y verificación para asistentes locales. Esta primera versión contiene código reutilizable del ecosistema Glimmer, sin importar la instalación privada. No es un modelo de IA ni incluye la totalidad del asistente.

## Qué aporta

- route: clasifica el esfuerzo de razonamiento, el contexto y restricciones expresas como no utilizar Internet ni herramientas.
- plan: prepara un plan y lo refuta mediante consultas separadas al mismo modelo local. Valida el formato, detecta revisiones repetidas y conserva el último borrador válido. Dos revisiones sin objeciones materiales generan un diseño estable, pero no garantizan la corrección. Nunca ejecuta el plan.
- check: verifica una formalización finita explícita con el solver Rust y comprueba sus testigos en Python. El resultado depende de la formalización utilizada.
- Como biblioteca: operaciones de archivo ancladas a descriptores, validadores de perfiles y argumentos JSON, normalización textual y selección de nombres de herramientas. No proporciona el sistema de autorización completo ni ejecuta herramientas arbitrarias.

## Cómo usarlo

Linux, Python 3.11 o superior, sin dependencias Python externas. Para check también necesitas Rust estable con edición 2024 y un enlazador.

Desde la carpeta del repositorio:

    python3 -m glimmer_core.cli --help
    python3 -m glimmer_core.cli route 'Analiza la concurrencia a fondo, sin internet' --tokens 800

Para plan debes arrancar tú un servidor de inferencia compatible con OpenAI en loopback, con un modelo que tengas derecho a utilizar:

    python3 -m glimmer_core.cli plan --endpoint http://127.0.0.1:8080 --model MI_MODELO 'Diseña un inventario verificable para una aplicación pequeña'

El cliente no sale a Internet ni descarga modelos. Puedes guardar un resultado en un archivo nuevo con --output PLAN.json; no lo sobrescribe. Consulta plan --help para límites y, si tu servidor requiere autenticación, --auth-env con el nombre explícito de una variable de entorno. Nunca subas claves al repositorio.

Ejemplo de verificación matemática:

    rustc --edition=2024 -F unsafe-code -O rust/main.rs -o constraints-solver
    python3 -m glimmer_core.cli check --solver ./constraints-solver --problem 'Dos cantidades suman 10. Una vale 4. ¿Cuánto vale la otra?' < examples/constraints.json

Resultado esperado: 6 condicionado a la formalización y a sus dominios. Usa únicamente ejecutables del solver de confianza.

Pruebas:

    python3 -m unittest discover -s tests -v
    rustc --edition=2024 -F unsafe-code --test rust/main.rs -o constraints-tests
    ./constraints-tests

Consulta README.md para los detalles técnicos y SECURITY.md para límites de seguridad.

## Qué no trae

No contiene modelos, DFlash ni motores de inferencia, datos personales, memoria real, sesiones guardadas, Graphify, proyectos privados ni supervisión de recursos GPU. No integra Goose o Loop. Las ampliaciones futuras deben portarse y verificarse antes de publicarse; no se copiará una instalación activa.

Licencia MIT para el código propio. SOURCE-PROVENANCE.json documenta los componentes y adaptaciones.

## Candidatura de sesiones locales
Consulta [SESSIONS.md](SESSIONS.md) y el [inventario de portabilidad](ECOSYSTEM-PORTABILITY.md). Añade almacenamiento privado de texto y recuperación explícita, no memoria semántica.

## Candidatura de memoria léxica
Consulta [MEMORY.md](MEMORY.md) para búsqueda local, recuperación verificable de citas y temas. No inicia ningún modelo ni índice.

## Candidatura de metas
Consulta [GOALS.md](GOALS.md): cola duradera y transiciones explícitas, sin ejecución automática.

## Arranque del modelo y conversación normal
[RUNTIME.md](RUNTIME.md) explica cómo arrancar un motor local compatible con límites de recursos, y [CHAT.md](CHAT.md) cómo conversar y continuar tu propia sesión. No incluye modelos ni motores, sigue siendo una edición portable en desarrollo.

## Permisos de proyectos
Consulta [CAPABILITIES.md](CAPABILITIES.md). RC6 incorpora permisos explícitos para listar, leer y buscar texto dentro de una carpeta elegida. Sin concesiones automáticas, ejecución de órdenes del modelo ni cambios en el proyecto.

## Laboratorio de calidad de código
Consulta [QA.md](QA.md). RC7 comprueba archivos de código explícitos en un entorno aislado con límites de recursos. Python y compilación de metadatos de Rust probados. C/C++ pendientes de verificación; no modifica proyectos.

## Conversación local con herramientas de lectura
Consulta [TOOL-CHAT.md](TOOL-CHAT.md). El usuario autoriza el proyecto y operaciones, y el modelo puede consultar texto con límites y recibos verificables. No obtiene permisos de escritura ni de administración.

## Guías de lenguajes y herramientas
Consulta [LANGUAGES.md](LANGUAGES.md). 27 guías propias adaptadas, con referencias, ejercicios sintéticos y registro explícito. No instala compiladores ni supone que el modelo domine el lenguaje.

## Programación guiada y comprobada
Consulta [GUIDED-CODE.md](GUIDED-CODE.md). Una guía habilitada orienta al modelo; la ejecución aislada requiere aprobación y las pruebas las aporta el usuario. Correcciones acotadas sin modificar proyectos.

## Instalación offline y acceso único
Consulta [INSTALL.md](INSTALL.md). Comprueba la huella y copia la versión nueva a una carpeta elegida, sin sobrescribir las anteriores. Ejecuta los comandos desde cualquier directorio mediante su acceso directo.

## Paso duradero de una meta
Consulta [GOAL-WORKER.md](GOAL-WORKER.md). Reserva antes de llamar al modelo, conserva recibos y recupera interrupciones sin repetir una llamada incierta. No ejecuta herramientas ni inicia metas automáticamente.

## Metas de varios pasos
Consulta [GOAL-RUN.md](GOAL-RUN.md). Encadena 1–8 pasos de texto expresamente autorizados. Cada paso deja recibo y descuenta tiempo; cualquier pausa, error o revisión nueva detiene la secuencia.

## Verificación de lenguajes compilados
Consulta [COMPILED-LANGUAGES.md](COMPILED-LANGUAGES.md). C ejecutado, C++ compilado y Rust enlazado verificados con toolchains explícitas. C++ enlazado con Zig rechazado por tiempo; no se instala nada ni se retiran límites.
