# Primer uso del ecosistema Glimmer
Después de instalar una versión verificada según [INSTALL.md](INSTALL.md), elige una carpeta nueva dedicada en un directorio de tu propiedad. No se toca ninguna carpeta existente.

```sh
glimmer quickstart init --workspace /path/owned/new-workspace --enable-guide python --enable-guide rust
glimmer quickstart inspect --workspace /path/owned/new-workspace
```

El primer comando reutiliza los inicializadores existentes: sesiones, metas, permisos y guías. Crea una zona privada temporal al lado del destino y la publica mediante la operación Linux sin sobrescritura, solo después de comprobar todos los registros. No crea conversaciones ficticias, no concede permisos de proyectos, no instala ni inicia el modelo, no guarda claves. Las guías son opcionales y se habilitan solo si las seleccionas. Si algo falla, se conserva la carpeta temporal para revisión; no se destruye ni se reintenta automáticamente. Si el destino existe, se rechaza; utiliza inspect. Esto no es una transacción contra procesos externos que no cooperan.

## Primera conversación y recuperación
Arranca tu servidor local compatible o usa [RUNTIME.md](RUNTIME.md) con tus archivos propios. Indica el endpoint numérico de loopback y modelo reales. Debes confirmar el envío de tu conversación al modelo local.

```sh
glimmer quickstart chat --workspace /path/owned/new-workspace --endpoint http://127.0.0.1:18127 --model local --confirm-local-disclosure
```

Si tu servidor exige una clave, usa --auth-env NAME_OF_EXISTING_ENVIRONMENT_VARIABLE; no pongas la clave en el comando ni en el repositorio. El asistente existente lee una petición por línea, muestra su respuesta y el identificador de sesión. Escribe /ayuda para sus modalidades y /salir para terminar. Reabre una conversación indicando el mismo --session SESSION_ID con el comando chat. El comando inspect muestra cantidad de sesiones, guías habilitadas y permisos, sin devolver el texto de las conversaciones. Puedes listar IDs con glimmer sessions --store /path/owned/new-workspace/sessions list.

Para diagnosticar el ordenador usa glimmer doctor. Una comprobación de presencia o creación de carpetas no certifica el modelo, los compiladores ni el aislamiento en tu máquina. No se inicia el modelo automáticamente.

English summary: explicit fresh private workspace staged and published no-clobber, reuses sessions/goals/permissions/guides stores, no hidden grants or model installation. An explicit local chat shortcut reuses the actual assistant and permits session reopening. Interrupted setup leaves a separate staging directory for review, never overwrites existing work.

For optional persistent owner-authored preferences or project facts, initialize a separate private note directory and pass it to the interactive assistant with --notes-store. [Explicit owner notes](OWNER-NOTES.md). No notes are created or disclosed by default.
