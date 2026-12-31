# JavaScript y TypeScript: laboratorio aislado
Comprueba código explícito de un archivo con Node y, para TypeScript, un compilador nativo tsc compatible con sus declaraciones estándar en lib/. No se descubre ni se instala ninguna dependencia ni se ejecuta npm. No se copia ni se distribuye Node o TypeScript.

```json
{"language":"javascript","mode":"test","source":"const fs=require('node:fs'); const n=Number(fs.readFileSync(0,'utf8')); console.log(n*2);","cases":[{"stdin":"3\n","expected_stdout":"6\n"},{"stdin":"0\n","expected_stdout":"0\n"}]}
```
```sh
glimmer script-qa --node /absolute/path/to/node < request.json
glimmer script-qa --node /absolute/path/to/node --typescript /absolute/path/to/typescript-linux-x64 < typed-request.json
```

Para TypeScript, utiliza language:typescript y código TypeScript explícito. Se ha comprobado el compilador nativo con lib/tsc (no se certifica aquí la distribución clásica Node). Los tipos de las API específicas de Node deben declararse en la fuente si se usan. No se aceptan configuraciones de proyectos ni se suministran paquetes externos. El entorno no tiene red ni HOME del usuario; únicamente /usr del sistema y la instalación indicada están montados de solo lectura dentro del laboratorio. El código aislado puede leer los archivos de sistema montados en solo lectura; no se le entrega el HOME del usuario.

- JavaScript comprueba sintaxis con Node; TypeScript usa opciones fijas strict, noEmitOnError, ES2022, commonjs, noResolve y directorio de tipos vacío/no instalado.
- Las pruebas funcionales se ejecutan después de compilar en un montaje de solo lectura, con Node sin complementos nativos, y comparan la entrada y la salida combinada de stdout y stderr, exactamente, de hasta ocho casos explícitos. El compilador TypeScript no se monta al ejecutar las pruebas.
- Mismos límites de laboratorio: 768 MiB RAM, cero swap, 32 tareas, 100% CPU, máximo 80 kB de código, 8 MiB por artefacto, 10–20 segundos de compilación y hasta 10 por caso. Sin alternativa automática fuera del aislamiento.
- Sintaxis/compilación correcta no prueba el comportamiento. Solo los casos aportados que pasan se declaran superados. No se certifica ausencia de todos los errores ni de dependencias del sistema.
- Pruebas reales: JS y TS con dos entradas y salidas exactas; sintaxis JS inválida, null no permitido en TS estricto, importación de paquete ausente, mutantes incorrectos, escritura rechazada en el directorio de trabajo de solo lectura y timeout.

English summary: explicit one-file Node syntax check or native TypeScript strict compile and exact stdout cases under the existing offline sandbox. Only explicitly selected trusted installations, no package manager or project config, read-only test phase. Compilation is not behavioral certification.

## Receta comprobada
En Linux x86_64 (Bazzite) se verificó Node v20.20.2 y el compilador nativo TypeScript 7.1.2, paquete oficial [@typescript/typescript-linux-x64 7.1.2](https://registry.npmjs.org/@typescript%2ftypescript-linux-x64/7.1.2). Node v20 es una versión histórica ya fuera de mantenimiento: consulta [Node.js](https://nodejs.org/en/download/archive/v20.20.2) y prefiere una versión mantenida; las nuevas versiones no se certifican con este resultado. Para la herramienta indica el ejecutable real node y el directorio extraído del paquete nativo cuyo lib/tsc y lib/lib.es2022.d.ts existen, no el shim de npm. No se incluye ni instala automáticamente. Consulta [Microsoft TypeScript 7](https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/).

```json
{"language":"typescript","mode":"test","source":"function double(n: number): number { return n * 2; } console.log(double(3));","cases":[{"stdin":"","expected_stdout":"6\n"}]}
```

El ejemplo exacto pasó. Cambiar double(3) a double("3") fue rechazado durante la compilación con TS2345, sin ejecutar el programa. La instalación independiente de la versión RC21 en Debian 13 verificó el programa y sus pruebas portables, no el compilador real: en ese entorno la sesión systemd de usuario estaba inactiva y no era posible probar el aislamiento requerido. No hay alternativa sin aislamiento.
