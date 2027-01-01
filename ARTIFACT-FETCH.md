# Verified artifact acquisition (RC96)

Acquire one explicitly selected public software artifact without executing it.
Use a trusted publisher's independently obtained exact size and SHA-256.
A checksum verifies the bytes against that expected digest, not the publisher's
identity, safety or license.

Example request JSON (replace the illustrative URL, digest, size and name):

```json
{"url":"https://software.example.org/releases/file.bin","sha256":"0000000000000000000000000000000000000000000000000000000000000000","bytes":1234,"name":"file.bin"}
```

Preview with an existing dedicated directory you own:

```sh
glimmer artifact-fetch preview --destination /path/to/owned/downloads < request.json
```

Preview checks the explicit request and destination, but performs no DNS or
network request. After review, copy its approval:

```sh
glimmer artifact-fetch acquire --destination /path/to/owned/downloads --approve APPROVAL --confirm-public-fetch < request.json
```

The exact URL, size (1 byte to 64 MiB), digest, filename and destination
identity are bound to approval. HTTPS, public DNS only, pinned resolved address,
TLS verification, no proxy, redirect, credentials, query, cookies or compressed
transport. System curl and prlimit are required. No arbitrary URL discovery.

The downloaded bytes must match exactly. Only then is a mode-0600
non-executable file atomically published under the explicit destination name,
without replacing an existing file. If the destination changed or the transfer
was incomplete, no successful acquisition is reported. The command does not
extract archives, install, execute or automatically adopt anything. Use the
separate reviewed skill registry and runtime workflows when appropriate.

For a separately reviewed bounded offline ZIP/tar.gz extraction, see [Archive staging](ARCHIVE-STAGE.md).
