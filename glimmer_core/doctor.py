"""Diagnóstico local y de solo lectura: presencia no equivale a compatibilidad."""
import argparse
import json
import os
import pathlib
import socket
import subprocess
import sys
from . import __version__, code_qa, runtime, model_profiles

AVAILABLE = "disponible"
ABSENT = "ausente"
UNKNOWN = "no_verificado"
SYSTEM = code_qa.SYSTEM

def row(key, label, status, detail, action, **data):
    result = {"id": key, "nombre": label, "estado": status, "detalle": detail,
              "siguiente_paso": action}
    if data:
        result["datos"] = data
    return result

def system_binary(name):
    """Fixed host path, as in code_qa; never search PATH or invoke it."""
    path = SYSTEM / name
    try:
        if path.is_file() and os.access(path, os.X_OK):
            return AVAILABLE
        if not path.exists():
            return ABSENT
    except OSError:
        pass
    return UNKNOWN

def supplied_path(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 4096:
        raise ValueError("Invalid explicit path.")
    p = pathlib.Path(value)
    if not p.is_absolute() or ".." in p.parts:
        raise ValueError("Explicit absolute path required.")
    return p

def explicit_file(key, label, value, *, suffix=None, executable=False, name=None):
    if value is None:
        return row(key, label, UNKNOWN, "No se ha indicado un archivo.",
                   "Indica su ruta absoluta si quieres comprobarlo.")
    try:
        p = supplied_path(value)
        checked = runtime.trusted_file(str(p), suffix=suffix, executable=executable)
        size = checked.stat().st_size
        if (name is not None and checked.name != name) or not size:
            raise ValueError("Required file structure differs.")
        return row(key, label, AVAILABLE, "Archivo presente con tipo y permisos básicos esperados; no se ha ejecutado ni leído su contenido.",
                   "Verifica su procedencia y compatibilidad en una prueba autorizada aparte.")
    except FileNotFoundError:
        return row(key, label, ABSENT, "No se encuentra el archivo indicado.",
                   "Revisa la ruta absoluta; este diagnóstico no descarga nada.")
    except (ValueError, RuntimeError, OSError, UnicodeError):
        return row(key, label, UNKNOWN, "No cumple las condiciones básicas o no se puede comprobar.",
                   "Comprueba el tipo, nombre, permisos y ruta del archivo.")

def explicit_toolchain(key, label, value, checker):
    if value is None:
        return row(key, label, UNKNOWN, "No se ha indicado una instalación.",
                   "Indica el directorio absoluto de una instalación de confianza si lo necesitas.")
    try:
        path = supplied_path(value)
        checker(str(path))
        return row(key, label, AVAILABLE, "Directorio y estructura básica reconocidos; compilador no ejecutado.",
                   "Usa el laboratorio aislado explícito para verificar que compila.")
    except FileNotFoundError:
        return row(key, label, ABSENT, "No se encuentra el directorio o un elemento necesario.",
                   "Revisa la instalación indicada.")
    except (ValueError, RuntimeError, OSError, UnicodeError):
        return row(key, label, UNKNOWN, "Estructura, permisos o ruta no reconocidos.",
                   "Usa el directorio exacto de una instalación compatible, según la documentación.")

def resource_snapshot(backend, index):
    # Reuse runtime.inspect with sanitized environment; no model, prompt or credentials.
    if backend not in ("cpu", "cuda") or type(index) is not int or not 0 <= index <= 127:
        raise ValueError("Invalid resource selector.")
    if backend == "cuda" and system_binary("nvidia-smi") != AVAILABLE:
        raise FileNotFoundError("Fixed CUDA monitor not available.")
    output = subprocess.run(
        [sys.executable, "-B", "-E", "-s", "-S", "-m", "glimmer_core.runtime", "inspect",
         "--backend", backend, "--index", str(index)],
        cwd=pathlib.Path(__file__).absolute().parent.parent,
        env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=8, check=True
    ).stdout
    if len(output) > 16384:
        raise ValueError("Resource response too large.")
    data = model_profiles.parse_arguments(output.decode('utf-8'))
    if not isinstance(data, dict) or set(data) != {"available_kib","swap_used_kib","free_mib","utilization","blocked_process"}:
        raise ValueError("Resource response fields.")
    if (any(type(data[k]) is not int or data[k] < 0 for k in ("available_kib","swap_used_kib","free_mib","utilization"))
            or data["utilization"] > 100 or type(data["blocked_process"]) is not bool):
        raise ValueError("Resource response values.")
    return data

def resources(backend, index):
    if backend is None:
        return row("resources", "Recursos", UNKNOWN, "RAM y GPU no consultadas.",
                   "Usa --resources cpu o --resources cuda para una lectura puntual.")
    try:
        sample = resource_snapshot(backend, index)
        data = {"ram_disponible_mib": sample["available_kib"] // 1024,
                "swap_usada_mib": sample["swap_used_kib"] // 1024}
        if backend == "cuda":
            data.update(gpu_indice=index, vram_libre_mib=sample["free_mib"],
                        gpu_uso_porcentaje=sample["utilization"])
        return row("resources", "Recursos", AVAILABLE, "Lectura puntual obtenida; no garantiza que un modelo quepa o arranque.",
                   "Usa las comprobaciones completas de runtime al arrancar realmente.", **data)
    except FileNotFoundError:
        return row("resources", "Recursos", ABSENT, "Falta el monitor fijo necesario.",
                   "Comprueba que el monitor de recursos del sistema esté instalado.")
    except (ValueError, OSError, UnicodeError, subprocess.SubprocessError):
        return row("resources", "Recursos", UNKNOWN, "Lectura no disponible o incompleta.",
                   "Revisa el monitor, controlador o índice seleccionado; no se ha iniciado inferencia.")

def endpoint_probe(host, port):
    # One TCP connection to selected numeric loopback, no DNS/HTTP/data.
    if host not in ("127.0.0.1", "::1") or type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError("Only explicit loopback port 1024–65535.")
    family = socket.AF_INET if host == "127.0.0.1" else socket.AF_INET6
    address = (host, port) if family == socket.AF_INET else (host, port, 0, 0)
    with socket.socket(family, socket.SOCK_STREAM) as conn:
        conn.settimeout(1.0)
        conn.connect(address)

def endpoint(host, port):
    if port is None:
        return row("endpoint", "Servidor local", UNKNOWN, "No se ha intentado conectar.",
                   "Indica --loopback-port si autorizas una comprobación TCP sin datos.")
    try:
        endpoint_probe(host, port)
        return row("endpoint", "Servidor local", AVAILABLE, "Un servicio acepta conexión TCP en el puerto local indicado.",
                   "No demuestra que sea Glimmer ni que la API, autenticación o modelo funcionen.")
    except ConnectionRefusedError:
        return row("endpoint", "Servidor local", ABSENT, "La conexión TCP ha sido rechazada.",
                   "Comprueba si tu servidor local está iniciado y escucha en ese puerto.")
    except (ValueError, OSError):
        return row("endpoint", "Servidor local", UNKNOWN, "No se pudo confirmar la conexión local.",
                   "Revisa puerto y dirección loopback seleccionados.")

def report(args):
    version = ".".join(str(x) for x in sys.version_info[:3])
    python_ok = sys.version_info >= (3, 11)
    linux = sys.platform.startswith("linux")
    rows = [
        row("python", "Python", AVAILABLE if python_ok else UNKNOWN,
            ("Python "+version+" cumple el mínimo 3.11.") if python_ok else ("Python "+version+" no cumple el mínimo 3.11."),
            "Usa esta versión de Python." if python_ok else "Usa Python 3.11 o superior."),
        row("linux", "Sistema Linux", AVAILABLE if linux else UNKNOWN,
            "Sistema Linux detectado." if linux else "Sistema distinto de Linux; estas protecciones no están verificadas aquí.",
            "Las funciones de aislamiento y publicación requieren Linux."),
    ]
    for name in code_qa.REQUIRED:
        status = system_binary(name)
        rows.append(row("host-"+name, name, status,
            "Ejecutable en ubicación fija del sistema; no se ha ejecutado." if status == AVAILABLE else
            ("No está en la ubicación fija requerida por el laboratorio." if status == ABSENT else "No se ha confirmado un ejecutable utilizable."),
            "Comprueba el laboratorio aislado por separado si necesitas ejecutar QA." if status == AVAILABLE else
            "Instala o revisa esta dependencia por el medio oficial de tu sistema si necesitas QA."))
    # Presence of cgroup v2 is not proof of working user scopes or namespaces.
    try:
        cgroup = pathlib.Path("/sys/fs/cgroup/cgroup.controllers").is_file()
    except OSError:
        cgroup = False
    rows.append(row("cgroup-v2", "Control de recursos cgroup v2", AVAILABLE if cgroup else UNKNOWN,
                    "Indicador de cgroup v2 presente." if cgroup else "No se ha confirmado cgroup v2.",
                    "No confirma delegación de recursos ni funcionamiento del aislamiento."))
    rows.append(row("sandbox", "Aislamiento real de código", UNKNOWN,
                    "No se han iniciado systemd, bwrap ni código de prueba.",
                    "Ejecuta QA explícitamente con código ficticio de confianza para verificar el aislamiento."))
    for name in ("gcc", "g++", "cc", "rustc", "taskset", "nvidia-smi"):
        status = system_binary(name)
        rows.append(row("host-"+name, name, status,
            "Ejecutable presente; no se ha probado." if status == AVAILABLE else
            "Ejecutable opcional no confirmado en la ubicación fija.",
            "Las funciones que lo necesiten deben verificarse aparte; no se descarga nada."))
    rows.extend([
        explicit_file("engine", "Motor llama-server", args.engine, executable=True, name="llama-server"),
        explicit_file("model", "Modelo GGUF", args.model, suffix=".gguf"),
        explicit_file("draft", "Modelo borrador GGUF", args.draft, suffix=".gguf"),
        explicit_toolchain("rust", "Compilador Rust", args.rust_toolchain, code_qa.trusted_rust_toolchain),
        explicit_toolchain("zig", "Compilador Zig", args.zig_toolchain, code_qa.trusted_zig_toolchain),
        explicit_file("solver", "Solucionador lógico", args.solver, executable=True),
        resources(args.resources, args.index),
        endpoint(args.loopback_host, args.loopback_port)
    ])
    counts = {status: sum(x["estado"] == status for x in rows) for status in (AVAILABLE, ABSENT, UNKNOWN)}
    return {"version": __version__, "solo_diagnostico": True, "compatibilidad_certificada": False,
            "resumen": counts, "comprobaciones": rows,
            "nota": "Disponible indica presencia o lectura puntual, no funcionamiento completo. No se han iniciado modelos, compiladores, laboratorios ni instalaciones."}

class PrivateParser(argparse.ArgumentParser):
    def error(self, message):
        # Do not echo malformed arguments: they may contain private paths.
        super().error('Argumentos no válidos; consulta --help.')

def main(argv=None):
    parser = PrivateParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Informe JSON (sin rutas privadas).")
    parser.add_argument("--engine")
    parser.add_argument("--model")
    parser.add_argument("--draft")
    parser.add_argument("--rust-toolchain")
    parser.add_argument("--zig-toolchain")
    parser.add_argument("--solver")
    parser.add_argument("--resources", choices=("cpu", "cuda"))
    parser.add_argument("--index", type=int, default=0)
    parser.add_argument("--loopback-port", type=int)
    parser.add_argument("--loopback-host", choices=("127.0.0.1", "::1"), default="127.0.0.1")
    args = parser.parse_args(argv)
    if not 0 <= args.index <= 127 or (args.loopback_port is not None and not 1024 <= args.loopback_port <= 65535):
        parser.error("Índice de GPU o puerto local fuera de límites.")
    data = report(args)
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print("Diagnóstico Glimmer", data["version"])
        for check in data["comprobaciones"]:
            print("{}: {}. {} {}".format(check["nombre"], check["estado"], check["detalle"], check["siguiente_paso"]))
            if "datos" in check:
                print("  " + ", ".join("{}={}".format(key, value) for key, value in check["datos"].items()))
        print(data["nota"])
    return 0

if __name__ == "__main__":
    sys.exit(main())
