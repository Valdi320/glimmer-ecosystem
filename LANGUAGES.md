# Portable language learning guides (RC9)

This bundle contains **28 original, adapted learning guides** for languages and related verification/query tools identified in the existing local ecosystem. It is an educational reference, not a package manager, compiler distribution, or claim that a model has mastered a language. No user's project, private catalog, original history, runtime registration, executable, upstream documentation or third-party source is included. Each guide has a generic source filename/hash and section provenance, plus links to the official references used by the original guide.

Available IDs:

- General-purpose: rust, c, cpp, csharp, go, typescript, javascript, python.
- Formal/experimental: lean4, idris2, roc, flix, koka, bend2, blood, rattle, rattle-guard.
- Other language/runtime guides: gleam, zig, odin, lua.
- Query/rule references: sql-sqlite, jq, rhai, exo2, lobster, verse.
- Asset domain-specific language: bob-pipe (Bob 1.4, explicitly tested syntax).

The labels describe the **historical source guide**, not what is installed on a new user's computer:
- `installed-guide`: the private ecosystem had a local integration or guide; this package does not install it or reproduce its runtime.
- `experimental-guide`: a version-specific or experimental language/verification integration was described; the current compiler may differ.
- `reference-only`: the original source catalog identified a reference/watchlist entry without verified local integration; no mastery or runtime is claimed.

The separate RC7 QA entry point actually supports explicit single-file checks for Python and Rust where a trusted local compiler is available (C/C++ interfaces require compiler support); these language guides do not invoke it automatically. All other language/runtime-specific wrappers and integrations remain unported. Rattle Guard is a companion contract auditor, not a programming language or formal prover; jq and SQL are query languages. Exo 2, Rhai, Lobster and Verse remain references. Rusteal is an engine binding rather than its own language guide, so it is not represented as a language. General tool cards, historical copies of replaced guides, user project-specific recipes and private execution receipts are excluded; the latest verified relevant source entries were adapted instead.

## Explicit local registry

The distributable bundle is a set of fixed advice records. The adoption registry starts empty, in a folder you choose outside the repository:

```sh
python3 -m glimmer_core.language_cli catalog
python3 -m glimmer_core.language_cli --registry "$HOME/glimmer-language-guides" init
python3 -m glimmer_core.language_cli --registry "$HOME/glimmer-language-guides" enable rust
python3 -m glimmer_core.language_cli --registry "$HOME/glimmer-language-guides" show rust
python3 -m glimmer_core.language_cli --registry "$HOME/glimmer-language-guides" status
python3 -m glimmer_core.language_cli --registry "$HOME/glimmer-language-guides" disable rust
```

Select exact IDs; no fuzzy adoption or model-proposed authorization. Each enabled entry stores only a guide digest and ID. Changes in guide content require explicit disable/enable again; the registry is private and locked. Lookup does not fetch links, install tools, execute commands or insert text into model memory. The user can read the original advice and choose to give it to a model for a particular task. The exercise ideas are synthetic and are not themselves passing test results.

## Upstream references and licensing

The project's MIT license applies only to original portable registry implementation and original adapted advice. It does **not** license, redistribute or endorse any external compiler, SDK, runtime, operating system, documentation, examples, encoder, prover or project. Each guide provides the official documentation/repository references found in its source entry. Follow those links to obtain version-specific documentation and upstream licensing terms from the publisher (no downloads occur in this package). Historical local guides identified Blood 0.0.28 as MIT, Rattle preview as Apache-2.0 and Rattle Guard as MIT; those descriptions are historical, not a fresh legal verification of a release. Always inspect the license and any third-party notices of the exact artifact you obtain separately. Other source pointers do not assert an upstream license.

The Blood guide now references 0.0.30. Both 0.0.28 and 0.0.30 were checked in isolated local compiler experiments: do not combine the seed-range flag with trial-count or global timeout parameters. Keep the two modes separate. The new guide adds scoped workspace checks and ownership corrections from the 0.0.29/0.0.30 release notes. Existing activations intentionally require explicit disable/enable because the guide digest changed. The reported tests confirm finite synthetic exercises only; no model mastery, comprehensive compatibility, or safety is implied. Other guides carry historical version labels, not current-release claims.

## Español
Aquí se publica el material didáctico propio de las 28 guías identificadas, adaptado sin recetas privadas, ni archivos de terceros. Hay guías de lenguajes usados anteriormente, experimentales y simples referencias de seguimiento, diferenciadas. Puedes ver el catálogo desde el principio, pero el registro de guías activadas comienza vacío. Habilitar una guía sólo permite consultarla: no instala compiladores ni ejecuta órdenes y no concede acceso a ningún proyecto. Cada guía contiene ejercicios nuevos, fuentes oficiales y la huella de su material propio de origen. La licencia MIT se refiere a nuestro material, no al software ni documentación ajenos. El modelo no obtiene maestría por recibir una guía: para afirmarlo harían falta pruebas nuevas comparables con resultados observados.

Bob-Pipe 1.4 is a new domain-specific guide based on the verified table syntax and the parser error control. Use [the guided asset workflow](BOB-ASSET.md) for actual independent geometric criteria; the plain registry only gives advice.
