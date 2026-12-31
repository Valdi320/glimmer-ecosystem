# Mapa de proyecto explícito
Esta primera capa de navegación genera un mapa pequeño de archivos autorizados, sin explorar todo el disco ni ejecutar código. No sustituye a Graphify ni afirma que ha construido un grafo semántico completo.

```json
{"paths":["module.py","helpers.py","src/lib.rs"]}
```

```sh
glimmer project-map --registry /path/to/permissions --grant selected-grant < files.json
glimmer project-map --registry /path/to/permissions --grant selected-grant --expect-snapshot EXACT_SHA256 < files.json
```

El permiso existente project_read debe estar concedido explícitamente para la carpeta exacta. Lee como máximo 16 rutas explícitas, 256 kB de bytes en total, con los mismos controles de nombres, enlaces y datos sensibles de lectura. Mantiene el permiso bloqueado durante la lectura y vuelve a comprobar las huellas antes de devolver resultados. Si detecta un cambio durante la lectura, se rechaza; no promete una instantánea atómica frente a escritores externos.

- Cada archivo tiene ruta relativa, huella y tamaño. Para Python extrae declaraciones directas de módulos/clases y métodos, e importaciones literales mediante AST; no ejecuta el código ni resuelve importaciones dinámicamente.
- Las posibles rutas locales de importación son candidatas sintácticas dentro de la lista explícita, no relaciones verificadas en tiempo de ejecución. Las importaciones sin candidatos se marcan no resueltas.
- Otros lenguajes se registran solo con huella. No se inventan símbolos ni aristas. Clangd sigue disponible por separado para consultas C/C++.
- Una huella identifica permiso, rutas, bytes y versión del mapa; al cambiar contenido o permiso, se requiere una nueva lectura. No se crea un índice persistente ni se envía al modelo automáticamente.

Pruebas: declaraciones Python, importación local y relativa, importación desconocida, archivo no Python, cambio de huella, cambio durante el escaneo, permiso revocado o de solo listado, enlace externo, código no ejecutado y sintaxis inválida.

English summary: explicit bounded project_read scope map using existing secure read path, per-file hashes and Python AST declarations/literal imports; possible local import paths are unverified candidates; non-Python files digest only. No Graphify redistribution, automatic scanning or semantic certification.
