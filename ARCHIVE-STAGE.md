# Inert archive staging (RC97)

Separately review and extract an already local, checksum-pinned ZIP or
tar.gz archive. No network request, package installation or execution of the
archive contents. Obtain the expected SHA-256 independently.

Example request JSON:

```json
{"archive":"/absolute/path/tool.zip","sha256":"0000000000000000000000000000000000000000000000000000000000000000","bytes":1234,"format":"zip","name":"tool-files"}
```

```sh
glimmer archive-stage preview --destination /path/to/owned/staging < request.json
glimmer archive-stage extract --destination /path/to/owned/staging --approve APPROVAL --confirm-extraction < request.json
```

Preview checks the pinned local bytes and new destination; it doesn't extract.
The extraction worker runs inside the existing offline CPU sandbox. The
first edition accepts normalized ASCII relative paths, bounded directory
depth, up to 512 members, 8 MiB per file and 32 MiB total extracted bytes.
It refuses traversal, links, duplicate paths, special/sparse members,
encrypted ZIPs and unsupported compression. ZIP stored/deflated and gzip TAR
are supported; other archive formats and larger payloads are not.

The resulting files are inert, private mode 0600, even if the original
archive declares execution permission. The archive and worker are rechecked
after extraction; the resulting file tree is hashed and copied into a new
directory atomically without replacing anything. A SHA-256 match is an
integrity check, not certification of publisher trust or code safety.
A separate reviewed skill-adoption workflow is needed to run tools.
