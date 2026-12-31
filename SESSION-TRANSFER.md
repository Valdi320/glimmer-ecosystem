# Exportar e importar una conversación privada
Transfiere únicamente el diálogo de usuario y asistente de una sesión indicada explícitamente, en un archivo JSON privado nuevo. No incluye permisos, guías, credenciales de configuración, proyectos, otras sesiones ni mensajes de sistema. Si has escrito un secreto dentro del propio diálogo, ese texto forma parte del diálogo y no se redacta automáticamente. No publiques estos archivos.

```sh
glimmer session-transfer --store /path/to/source/sessions preview-export --session SESSION_ID --output /path/to/new-dialogue.json
glimmer session-transfer --store /path/to/source/sessions export --session SESSION_ID --output /path/to/new-dialogue.json --approve-sha EXACT_PREVIEW_HASH --confirm-private-export
glimmer session-transfer --store /path/to/destination/sessions import --input /path/to/new-dialogue.json --sha256 EXACT_EXPORTED_SHA256 --confirm-private-import
```

La vista previa indica número de mensajes, huella y destino, no devuelve el diálogo ni escribe el archivo. Antes de exportar se comprueba de nuevo que los bytes, sesión, ruta y directorio de destino coincidan con la vista previa; la publicación es privada (0600), sin sobreescribir, con la operación Linux existente de no sustitución. Si cambia la conversación, el operador revisa una vista previa nueva. El directorio destino debe pertenecer al usuario y no admitir escritura por grupo/otros.

El importador verifica la huella exacta y el formato canónico antes de crear una nueva sesión local con los mismos mensajes y orden. El ID es nuevo y determinista a partir de la huella para evitar duplicados accidentales. Repetir el mismo archivo devuelve la sesión existente únicamente si su texto sigue siendo idéntico; si se modificó, se rechaza sin sobrescribir. No se afirma un historial de procedencia autenticado. No se borran originales ni se hace sincronización automática. El importador no lee ni modifica nada fuera del registro elegido y el archivo privado. El tamaño máximo deriva del límite existente de sesión.

Puedes reabrir el ID nuevo con quickstart chat o assistant. Las pruebas incluyen rechazo de huella incorrecta, destino existente, cambio posterior a vista previa, archivo no privado, metadatos de sistema, importación duplicada y sesión existente alterada.

English summary: explicitly selected user/assistant dialogue, creation of a private reviewed export with digest-bound approval, exact canonical import into a new deterministic ID, no permission/config migration or network. A repeated matching copy is observed, not overwritten.
