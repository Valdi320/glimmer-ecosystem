# Laboratorio Cargo de varios archivos
Comprueba una biblioteca pequeña de Rust con archivos de código proporcionados explícitamente. No copia un proyecto existente, no lee archivos del usuario y no admite dependencias externas, build.rs, macros procedurales externas, configuración Cargo personalizada ni descargas.

Entrada JSON por stdin, ejemplo:
```json
{"mode":"test","files":{"src/lib.rs":"mod util; pub fn double(x:u32)->u32{util::double(x)} #[cfg(test)] mod tests{use super::*; #[test] fn positive(){assert_eq!(double(3),6)} #[test] fn zero(){assert_eq!(double(0),0)}}","src/util.rs":"pub fn double(x:u32)->u32{x*2}"}}
```

```sh
glimmer cargo-qa validate < request.json
glimmer cargo-qa run --rust-toolchain /path/to/explicit/rust-toolchain --compile-seconds 20 < request.json
```
Si no hay un enlazador C del sistema, indica explícitamente una instalación Zig confiable mediante --zig-toolchain con mode:test. La toolchain Rust debe incluir cargo. No se busca ni instala nada automáticamente. El laboratorio genera un Cargo.toml y Cargo.lock mínimos fijos, sin dependencias.

- Entradas: src/lib.rs y hasta 11 módulos Rust adicionales, nombres ASCII limitados, máximo 80 kB UTF-8 por archivo y 160 kB en total.
- Cargo check y compilación de pruebas: --offline --locked --lib, un trabajo por vez, límite 10 segundos (hasta 20 explícitamente).
- Ejecución: se selecciona un único binario de prueba declarado por Cargo, limitado al directorio target temporal, sin enlaces simbólicos, luego ejecución de solo lectura y diez segundos. No se ejecutan pruebas en el anfitrión.
- Se reutiliza el aislamiento existente: 768 MiB RAM, cero swap, 32 tareas, 100% de una CPU, red y HOME aislados, sin dispositivos GPU. Un fallo de aislamiento no da paso a una ejecución sin aislamiento.
- check_pass solo significa que Cargo check acabó bien. tests_reported_pass exige retorno cero, salida completa y un resumen único de pruebas no vacías sin fallos; excluye las ignoradas. El código sometido a prueba puede manipular su propia salida, por lo que no es atestación independiente ni garantía general. Verifica los casos y el código por separado.
- Las pruebas reales de regresión incluyen biblioteca de dos archivos y dos pruebas, mutante incorrecto, biblioteca sin pruebas, error de tipo y comprobación correcta. El código permanente de proyectos reales no se toca.

English summary: explicit dependency-free Rust library source bundle, fixed manifest and lock, bounded offline Cargo check, no-run build, then read-only isolated test executable. No arbitrary project, no host execution, no independent attestation of self-reported test results.
