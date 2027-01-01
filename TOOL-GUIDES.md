# Optional guide-only workflows / Guías opcionales de referencia

Five portable, manually enabled reference guides for separately obtained tools. They describe bounded, reviewed workflows; the core does **not** install tools, execute scripts, or grant access to external files. All manifests set `runtime: null`. The third-party tools retain their own licenses. No third-party code, binaries, assets, model weights, personal configuration, receipts or credentials are bundled.

| Guide | Purpose | Scope of observed tests |
|---|---|---|
| `patina-110` | Procedural PBR material recipes | CPU bake; six maps, no Unreal import |
| `game-assets-mcp` | Asset license checks and staging | Local original CC0 fixture, not provider import |
| `outprinted-cad` | Dimensioned civil CAD | CPU geometry/STEP/STL checks, not full UI or physical print |
| `realistic-remaster` | Interpret mesh quality evidence | Standalone checkers, not full visual remaster |
| `llama-130` | Compare inference engine builds | Bounded real A/B, not proof of universal speed |

Use a new private registry (or your explicitly chosen existing registry), inspect the selected manifest, then preview and explicitly approve its exact digest. Example from the source directory, with a private absolute registry path selected by you:

```sh
./glimmer skills init --registry /absolute/private/new-registry
./glimmer skills preview --registry /absolute/private/new-registry < examples/tool-guides/patina-110.json
./glimmer skills adopt --registry /absolute/private/new-registry --approve REVIEWED_PREVIEW_SHA --confirm < examples/tool-guides/patina-110.json
./glimmer skills list --registry /absolute/private/new-registry
```

The guide-only receipt does not authorize or certify execution. If you have an independently installed version of the tool, review its license, pinned source, exact inputs/outputs and access, then run bounded operations in a separate trusted isolated workflow. This guide must not be used to circumvent execution restrictions. See [SKILLS.md](SKILLS.md).

En español: estas cinco guías son referencias de uso voluntario y se incorporan al registro privado una a una, después de revisar el manifiesto y aprobar su huella exacta. No incluyen los programas, no habilitan ejecución ni instalan dependencias. Las pruebas acotadas ayudan a elegir la herramienta adecuada, pero no garantizan dominios, hardware o resultados distintos. Conserva los originales, revisa licencias, no inventes evidencias y prueba los resultados antes de integrarlos en tus proyectos.
