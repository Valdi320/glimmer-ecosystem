# Proponer cambios con lectura autorizada
El modelo recibe solo los archivos de texto explícitos escogidos por el operador dentro de un permiso project_read existente. Devuelve una propuesta de sustitución, no edita ni ejecuta código. En este primer bloque se permiten hasta cuatro archivos y 64 kB de fuente total; las posibles modificaciones son un subconjunto de las rutas observadas. No se crean archivos nuevos ni se borran existentes desde el modelo.

```json
{"objective":"Correct the double function without modifying the other file.","paths":["math.py","context.py"]}
```
```sh
glimmer project-propose --registry /path/to/permissions --grant selected-grant --endpoint http://127.0.0.1:18127 --model local --confirm-local-disclosure < task.json > reviewed-proposal.json
```

El lector devuelve las fuentes y sus huellas al modelo local bajo permiso explícito. El modelo no obtiene tools ni permisos de escritura. El anfitrión valida el JSON y las rutas, impide cambios desconocidos, repetidos o sin cambios, y vuelve a comprobar el permiso y todos los bytes observados antes de preparar la vista previa del lote. Para cada sustitución usa la huella de la lectura real, no una huella propuesta por el modelo.

La respuesta incluye bundle (texto completo propuesto con huellas previas), review (diffs y aprobación), root y explicación. Revísala en privado; puede contener código privado. No se realiza ninguna escritura ni prueba automática. Si decides aplicar la propuesta, extrae el objeto bundle del JSON y usa [BUNDLE-PATCH.md](BUNDLE-PATCH.md) con root y la huella review.approve_sha exactos. La aplicación vuelve a comprobar el estado de cada archivo y no promete una transacción atómica frente a escritores externos. Si cambia un archivo después de la lectura, se requiere una nueva propuesta; si cambia antes de aplicar, se rechaza la edición correspondiente. Los archivos de contexto no se bloquean contra otros procesos después de la lectura.

English summary: read-scoped explicit source snapshot, one local model replacement proposal, checked observed hashes and grant before preview; independent per-file/batch approval and apply remain separate. No write permission, test execution or arbitrary new path granted to the model.
