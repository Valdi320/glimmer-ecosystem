# Guided assets / assets guiados

Use a locally configured model to translate a natural-language request into bounded Muslin garment or Ferracotta creature parameters. The operator chooses the tool, independently specifies at least one exact parameter criterion, and approves disclosure to the local model and creation of a new GLB. The model cannot select executable paths, commands or destination. Bad proposals do not create a candidate. The selected adapter independently checks actual observed parameters and Bob geometry. A matching candidate is copied only after digest verification; no production asset is replaced.

```sh
printf '%s' '{"objective":"A linen shirt, size L","oracle":{"template":"tshirt","fabric":"linen","body_size":"l"}}' | ./glimmer asset-guided --kind garment --runtime /absolute/trusted/muslin --bob /absolute/trusted/bob --candidate /absolute/existing/lab/shirt.glb --endpoint http://127.0.0.1:8080 --model local --confirm-local-disclosure --confirm-trusted-runtime --confirm-create-candidate
```

For creatures, select `--kind creature`, trusted Ferracotta and an oracle such as `{"starter":"pip","form":"adult_female","iris_rgb":[35,160,145]}`. The resulting checks are parameter and mesh observations, not visual or in-game motion certification.

En español: el modelo interpreta el encargo y propone parámetros; el operador define criterios independientes y conserva el control del destino. Si la propuesta no coincide, se permite corregirla dentro del límite. Ninguna propuesta puede ejecutar comandos ni sustituir un archivo existente.
