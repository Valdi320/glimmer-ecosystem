# Diagnóstico local de Glimmer
Un informe sencillo para saber qué hay instalado y qué queda por comprobar, sin empezar a trabajar con el modelo. Funciona en Linux con el entorno Python requerido por Glimmer.

```sh
python3 -B -m glimmer_core.doctor
python3 -B -m glimmer_core.doctor --json
```

Por defecto solo comprueba Python, Linux, la presencia en las ubicaciones fijas del sistema de las dependencias del laboratorio (systemd-run, systemctl, bwrap, prlimit y Python), el indicador de cgroup v2 y algunos ejecutables opcionales. No ejecuta esos programas, ni abre una sesión de systemd, ni prueba el aislamiento. No recorre el directorio personal, no busca modelos o compiladores en instalaciones privadas y no usa PATH para descubrir ejecutables. El estado de aislamiento verdadero siempre queda sin verificar; úsalo solo tras autorizar el laboratorio correspondiente.

Los estados significan:
- **Disponible:** se ha comprobado presencia o una lectura puntual, no que sea plenamente compatible.
- **Ausente:** no se encuentra el elemento requerido en la ubicación comprobada, o se rechazó una conexión TCP explícita.
- **No verificado:** no se ha pedido esa comprobación, no cumple una condición básica o no se ha podido confirmar.

Cada fila tiene una indicación de lo que puedes hacer después. El código de salida 0 significa que se ha generado el informe, no que el ordenador esté preparado para cualquier modelo. No se modifican archivos, permisos, servicios, configuración ni instalación; no hay descargas, sudo, inferencia ni compilación.

## Indicar herramientas explícitas
Si ya tienes instalada una herramienta de confianza, indica su ruta absoluta. El informe no imprime esas rutas ni mensajes de error que puedan contenerlas. Las rutas que escribas en la terminal sí pueden aparecer en el historial o argumentos del proceso.

```sh
python3 -B -m glimmer_core.doctor --json \
 --engine /ruta/absoluta/llama-server \
 --model /ruta/absoluta/modelo.gguf \
 --draft /ruta/absoluta/borrador.gguf \
 --rust-toolchain /ruta/absoluta/toolchain-rust \
 --zig-toolchain /ruta/absoluta/release-zig \
 --solver /ruta/absoluta/solver
```

Todos son opcionales. Solo se comprueban tipo, nombre/extensión, presencia, tamaño no vacío y permiso de ejecución cuando corresponde, o la estructura de toolchain ya reconocida por el laboratorio. No se lee el contenido de pesos ni de claves, ni se abren los modelos, ni se ejecutan --version/--help en binarios suministrados. Tampoco se verifican firmas, procedencia, versión interna, controladores, capacidad DFlash, compatibilidad del modelo ni el resultado de una compilación. No instales una herramienta por aparecer como disponible: usa una fuente de confianza y la prueba real apropiada.

## Recursos y conexión: solo si se solicitan
```sh
python3 -B -m glimmer_core.doctor --resources cpu
python3 -B -m glimmer_core.doctor --resources cuda --index 0
python3 -B -m glimmer_core.doctor --loopback-port 8080
```

La primera opción obtiene una sola lectura de RAM disponible y swap usada mediante el comando local runtime inspect. La segunda incluye VRAM libre y uso de la GPU seleccionada a través del monitor NVIDIA fijo del sistema, con tiempo acotado y entorno sin credenciales heredadas. No inicia inferencia ni reserva recursos de modelo. No equivale al preflight completo y estable que realiza el lanzador real.

La tercera opción intenta una sola conexión TCP de hasta un segundo al puerto solicitado, en 127.0.0.1 por defecto (o ::1 con --loopback-host ::1). No hace DNS, no envía solicitud HTTP, mensaje, clave ni datos. Solo confirma que algún servicio acepta conexiones, no que sea Glimmer ni que funcione su API o autenticación. No permite otras direcciones. Si no solicitas recursos o conexión, el diagnóstico no los consulta.

## English summary
This read-only doctor reports fixed host dependency presence, explicitly supplied runtime/model/draft/toolchain/solver path metadata, and optional resource snapshots or one numeric loopback TCP connect. It never invokes supplied binaries, loads model weights, performs QA, downloads software, searches private installations, prints private paths, or sends a prompt/credential. Available means presence or a point-in-time measurement, not compatibility. JSON and plain Spanish output are supported. The actual isolation/runtime tests remain separate and explicit.

## Tests
`PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p test_doctor.py -v`

The tests use synthetic files, mocked process/socket boundaries and privacy checks. They do not execute supplied binaries, probe real endpoints, invoke compilers or initialize a GPU. The ordinary default report and explicit CPU-only resources report were also run successfully on the development Linux host. CUDA monitor capability and real local server connectivity have not been independently certified by these tests.
