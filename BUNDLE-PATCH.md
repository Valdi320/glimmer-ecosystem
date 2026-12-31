# Cambios de varios archivos con una aprobación
El sistema reúne hasta ocho creaciones y sustituciones de archivos de texto de un proyecto explícito. Reutiliza el control de rutas, permisos, identidades, huellas, vistas previas sin truncar y publicación de un archivo. No modifica nada durante la revisión.

```json
{"changes":[{"operation":"replace","path":"src/lib.rs","text":"pub fn f()->u32{2}\n"},{"operation":"create","path":"src/helper.rs","text":"pub fn helper()->u32{4}\n"}]}
```

```sh
glimmer bundle-patch preview --root /path/to/selected/project < bundle.json
# After independently reviewing every diff, use the exact batch approve_sha:
glimmer bundle-patch apply --root /path/to/selected/project --approve-sha EXACT_HASH < bundle.json
```

Una huella identifica el orden, la identidad de cada archivo y directorio y los bytes exactos. Si cambia un elemento antes de aplicar, la validación completa rechaza el lote. Al escribir, cada archivo se vuelve a verificar independientemente; si falla, se detiene y devuelve los recibos de los intentados y los pendientes. No se promete una transacción atómica frente a escritores externos; tampoco se garantiza que un archivo siga intacto después de su verificación. Un fallo de sistema durante la operación puede dejar cambios parciales, incluso si no llega un recibo. No hay reversión automática ni copia de respaldo. Antes de reintentar, inspecciona el estado actual y revisa un lote nuevo solo con los cambios pendientes. No se acepta la huella antigua en archivos ya aplicados y no se atribuye automáticamente el contenido a Glimmer por coincidencia de huella.

Límites: ocho archivos, máximo 256 KiB de nuevas fuentes y 128 KiB de vista previa JSON completa, límites individuales heredados. Sin borrados, dependencias, modelo, herramientas externas ni permisos amplios. Las pruebas incluyen mezcla crear/sustituir, reintento rechazado, alteración de contenido y orden, conflicto previo y conflicto externo durante aplicación (primer archivo verificado, segundo no verificado, tercero no intentado).

English summary: explicit ordered batch preview and one independent approval, prevalidate all files, revalidate and apply per file, stop on conflict with honest partial receipts. No multi-file atomicity, automatic rollback or crash-durable receipt. Fresh review required for pending files.
