# Ferracotta creature candidates / criaturas

Optional Ferracotta 0.2.0 and Bob 1.4, installed separately. A built-in creature can be exported to a new GLB with optional bounded iris RGB edit; dry-run and export family digests and observed iris RGB must match. Bob reports mesh measurements including boundary and non-manifold edges. The GLB skin/animation counts are declared metadata, not visual or motion QA. No original creature is modified, and no existing destination is overwritten. No user-supplied executable commands, imports, or third-party assets are bundled.

```sh
printf '%s' '{"starter":"pip","form":"adult_male","iris_rgb":[40,135,210]}' | ./glimmer ferracotta-qa --ferracotta /absolute/trusted/ferracotta --bob /absolute/trusted/bob --candidate /absolute/existing/lab/creature.glb --confirm-trusted-runtime --confirm-create-candidate
```

En español: crea un candidato desde una criatura incluida en Ferracotta, permite elegir su forma y color de iris y comprueba que la exportación coincide con la previsualización. Bob mide la geometría, sin afirmar que todo defecto esté corregido. No certifica que las animaciones funcionen en el juego.
