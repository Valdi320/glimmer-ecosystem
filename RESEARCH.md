# Síntesis local de fuentes públicas
Consulta de una a cuatro URLs públicas previamente seleccionadas por el operador. Reutiliza el lector HTTPS acotado y la conexión al modelo local. No busca automáticamente, no sigue redirecciones ni proporciona herramientas al modelo. Confirma ambas acciones de manera explícita: consultar las URLs y enviar sus fragmentos al modelo local.

```json
{"question":"¿Qué limitaciones declara cada fuente?","urls":["https://example.com/doc","https://example.org/doc"]}
```
```sh
glimmer research-evidence --endpoint http://127.0.0.1:18127 --model local --confirm-public-fetch --confirm-local-disclosure < request.json
```

El lector obtiene cada fuente individualmente, verificación de destinos y conexión fijada. Descarta duplicados por huella del contenido original o fragmento exacto, y marca fuentes fallidas o no consultadas por plazo. Introduce hasta 8.000 caracteres de texto por fuente y una sola llamada al modelo local. Si no quedan fuentes válidas, no llama al modelo. Si algunas fallan, la síntesis queda marcada como parcial. Una fuente sola permite atribución, no corroboración.

El modelo entrega afirmaciones atribuidas, inferencias o posibles contradicciones, junto a identificadores de fuente y fragmentos cortos. El programa comprueba que cada identificador existe y cada fragmento exacto aparece en el texto recibido; para una contradicción exige dos fuentes distintas. No prueba que la afirmación se deduzca realmente del fragmento, que la contradicción sea real, o que la fuente diga la verdad. No sigue órdenes del texto recibido ni ejecuta el resultado. Salida incompleta o cita inventada se rechaza sin reintento automático.

Los recibos contienen URLs públicas, huellas del contenido y fragmentos empleados, estado de recuperación y truncamiento; no se guarda una copia del historial del usuario ni se envía la pregunta a los sitios consultados. Evita información personal en las URLs. El límite de duración global es conservador; las llamadas individuales mantienen sus límites configurados.

English summary: explicitly confirmed selected public sources plus one local text-only model synthesis, validated source identifiers and exact short excerpts, attributed/inference/contradiction categories. Does not verify semantic support or truth; no autonomous search, no tool execution, partial sources honestly reported.
