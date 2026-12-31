# Go: comprobación de programas explícitos
Usa un compilador Go instalado de confianza indicado por el operador. No lo instala ni distribuye. Comprueba un archivo de código con go build, sin go run, módulos externos, CGO, configuración del proyecto ni descargas.

```json
{"source":"package main\nimport \"fmt\"\nfunc main(){var n int; fmt.Scan(&n); fmt.Println(n*2)}","mode":"test","cases":[{"stdin":"3\n","expected_stdout":"6\n"},{"stdin":"0\n","expected_stdout":"0\n"}]}
```
```sh
glimmer go-qa --go /absolute/path/to/go1.27.5 < request.json
```

El directorio debe contener bin/go, pkg y src; se monta de solo lectura durante la compilación. Ajustes fijos: GOTOOLCHAIN local, GOPROXY off, GOSUMDB off, GOENV off, GO111MODULE off, CGO_ENABLED 0, GOMAXPROCS 1, go build con un trabajo, cachés temporales. No copia proyectos ni ofrece caché compartida persistente. El binario final se ejecuta en un directorio de trabajo de solo lectura, sin montar Go, con entradas explícitas y comparación exacta de stdout y stderr combinados.

Los límites generales de memoria, red, dispositivos, tareas, CPU y tiempo se mantienen. La compilación fría de la biblioteca estándar produjo un archivo intermedio de 12.625.628 bytes (el límite previo era 8 MiB); solo durante la fase de compilación Go se permite hasta 16 MiB por archivo temporal. El binario final sigue limitado a 8 MiB, y la ejecución conserva los límites anteriores. La prueba real Go 1.27.5 compiló una biblioteca estándar con fmt, con dos casos exactos, y se detectaron error sintáctico, dependencia externa no instalada, mutante incorrecto y escritura no permitida. Un timeout o fallo de infraestructura no se declara error de código ni éxito.

English summary: explicit one-file offline Go build and read-only tests using operator-selected toolchain. Measured intermediate archive requires a bounded 16 MiB per-file allowance only for Go compile; final 8 MiB binary and other protections unchanged.
