# Análisis semántico C y C++ con Clangd
Usa un servidor de lenguaje Clangd instalado por el operador. No lo descarga ni distribuye. El programa copia únicamente los archivos fuente explícitos en un laboratorio aislado de solo lectura y comunica por stdio usando mensajes acotados del protocolo LSP.

```json
{"files":{"main.c":"#include \"math.h\"\nint main(){return square(3);}\n","math.h":"static inline int square(int x){return x*x;}\n"},"file":"main.c","line":1,"character":19,"operation":"definition"}
```

```sh
glimmer lsp-qa --clangd /path/to/clangd < request.json
```

La ruta debe ser el directorio absoluto de una instalación confiable de Clangd con bin/clangd y lib. Admite hasta ocho archivos C/C++ y cabeceras explícitas, 80 kB UTF-8 totales. Usa posiciones LSP de línea y carácter UTF-16 desde cero. Solo operaciones hover (texto sin ejecutar) y definition. No admite compilación, configuración del proyecto ni acciones de escritura. Las peticiones del servidor hacia el cliente se rechazan.

- Devuelve solo ubicaciones de archivos explícitos y rangos válidos; una ubicación que contiene el punto consultado no certifica una declaración independiente y se descarta.
- Un resultado vacío o no confirmado no significa que el programa sea correcto. El resultado de Clangd es informativo, no una prueba independiente ni una certificación de diagnósticos.
- Utiliza la misma separación de red, HOME y dispositivos, 768 MiB RAM, cero swap, 32 tareas, 100% CPU, montaje de Clangd de solo lectura, límite exterior 20 segundos y protocolo interior 12 segundos como máximo. No existe alternativa automática fuera de la separación.
- Pruebas reales: definición hacia una cabecera C, hover de función tipada, definición hacia cabecera C++, símbolo inexistente sin definición confirmada y ausencia de certificación diagnóstica.

English summary: explicit-source read-only C/C++ semantic hover and definition over a trusted operator-provided clangd release. Bounded LSP messages, no networking, no workspace edits, scoped validated locations, no diagnostic or semantic correctness certification.
