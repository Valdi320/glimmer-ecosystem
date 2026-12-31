# Inspeccionar una meta tras un corte
Este comando lee el registro validado de una meta y un identificador de ejecución que tú indiques. No llama al modelo, no reserva tiempo, no escribe la meta y no muestra el texto del resultado. Ofrece huellas, estado, segundos reservados y la revisión actual.

```sh
glimmer goal-inspect --store /path/to/goal-store --goal EXACT_GOAL_ID --run-id EXACT_RUN_ID
```

- Si existe un intento registrado pero sin finalizar, revisa su huella y utiliza el comando existente goal-step recover con identificador de intento, nueva operación y revisión explícitos. Finaliza sin llamar otra vez.
- Si existe un intento reservado sin resultado confirmable, el mismo comando recupera abandonando el intento. No devuelve el tiempo reservado ni vuelve a llamar.
- Si hay un intento pendiente de otra ejecución, resuélvelo antes de continuar.
- Para continuar una meta activa, elige un identificador nuevo, número de pasos (1–8) y tiempo por paso de forma explícita con goal-run. No reusa el identificador anterior ni calcula los pasos restantes: el total original no se almacena en el registro actual.
- Una inspección correcta no prueba que la meta ni el lote de pasos haya terminado. Cualquier cambio de revisión exige volver a inspeccionar antes de actuar.

English summary: read-only recovery inspection of explicit goal and run ID. Reports observed attempts, hashes, charged time, pending status and recommendation. Existing recovery remains separate and requires explicit approval/operation; no original planned-step count or completion is inferred.
