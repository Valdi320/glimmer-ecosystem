# Offline, version-specific installation

Requires Linux, Python 3.11 or newer, a trusted copy of the release and its independently obtained SHA-256 for MANIFEST.sha256. Do not execute code from a package you do not trust; a manifest validates bytes, not authorship. Choose a freshly extracted source archive, not a live Git checkout or directory containing personal files. No package fetching, sudo, credentials, models or external runtimes are involved.

With the extracted archive and a separate existing directory of your choice for versions, run:
```sh
cd /path/to/extracted-release
sha256sum MANIFEST.sha256
python3 -B -m glimmer_core install verify --source "$PWD" --manifest-sha256 YOUR_VERIFIED_MANIFEST_SHA256
python3 -B -m glimmer_core install copy --source "$PWD" --manifest-sha256 YOUR_VERIFIED_MANIFEST_SHA256 --prefix /path/to/existing-versions
```
The installer refuses missing, changed, extra, linked or unlisted source files, and never overwrites an existing version directory. The explicit destination must exist. It copies only checked bytes to new staging, verifies again, and publishes with Linux atomic no-replace rename. No active-version pointer is changed; choose the specific version explicitly to upgrade or roll back. It does not create, discover, copy or alter a private state store. Use separate explicit stores as documented for each component. An interrupted install may leave an inactive temporary directory; no existing version is automatically removed. The installer does not defend against malicious processes running as your same user or a hostile OS.

From any working directory:
```sh
/path/to/existing-versions/glimmer-core-VERSION/glimmer --version
/path/to/existing-versions/glimmer-core-VERSION/glimmer --help
/path/to/existing-versions/glimmer-core-VERSION/glimmer route "fictional task"
```
Use direct paths to version-specific launchers, not symlinks. No PATH change is required. The wrapper uses the trusted Python in your PATH and disables bytecode output. All previous command modules remain available; the single dispatcher provides fixed names, never arbitrary module execution.

## Español
Instalación local en un directorio de versiones elegido por el usuario. Verifica una copia extraída limpia y la huella del manifiesto obtenida por separado; no descarga ni ejecuta código de terceros. Cada versión se copia a una carpeta nueva y no sobrescribe otra. No exige sudo ni cambia PATH, HOME, GPU o servicios. Los datos privados se configuran aparte. Para volver a una versión anterior, usa su ejecutable directo.

For a read-only host and selected-tool diagnosis, run glimmer doctor; see [DOCTOR.md](DOCTOR.md). Presence is not compatibility.

After installation, follow [QUICKSTART.md](QUICKSTART.md) to create a fresh workspace and start the explicitly configured local model chat.
