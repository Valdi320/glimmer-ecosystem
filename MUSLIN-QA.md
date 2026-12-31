# Muslin garment candidates / prendas
Optional trusted separate Muslin 2.1.0 and Bob 1.4 installations. No external binaries are bundled. Create only a new GLB candidate with existing CPU-only sandbox, no network or private HOME. A built-in shirt at 35 mm and 40 steps is a coarse 0.33-second simulation, not a finished or wearable garment. The report's strain, stitch gaps, speed and mesh boundary counts are observations, not proof of fit or visual quality. Openings can be intentional. The observed fabric and body size must match the requested presets. The exported triangle count must match the simulation report. No original garment is modified.

```sh
printf '%s' '{"template":"tshirt","steps":40,"spacing_mm":35}' | ./glimmer muslin-qa --muslin /absolute/trusted/muslin --bob /absolute/trusted/bob --candidate /absolute/existing/lab/shirt.glb --confirm-trusted-runtime --confirm-create-candidate
```

En español: crea una candidata de ropa con patrón incorporado, simula de forma acotada y comprueba la malla con Bob. No certifica una prenda terminada, su ajuste en movimiento, ni su estética. No cierra aberturas ni modifica prendas existentes.
