# Recent local image selection (RC103)

Select up to five recent candidate PNG, JPEG or WebP files in one explicitly chosen directory (nonrecursive). No filesystem-wide discovery, opening windows, image decoding, labeling, uploading, or model disclosure. The result is a relative filename, signature format, exact byte SHA-256, byte length, and modification time. This is a local selection helper, not visual inspection or proof that an image is decodable.

```sh
glimmer image-latest --root /path/to/chosen/screenshots --limit 3 --confirm-inspection
```

The scan checks at most 256 directory entries, excludes unsafe/sensitive names, links, nonregular, foreign-owned or oversized files (12 MiB limit). Candidates are ordered by modification time with a deterministic filename tie-breaker. At most five newest candidates are checked for matching signatures; an invalid candidate may be skipped. Returned bytes and observed directory entries are rechecked. A directory changing during inspection is refused. When fewer results are returned and `selection_complete` is false, older candidates were not all inspected. This does not claim an atomic snapshot, actual image validity, aesthetic quality, or metadata origin.

## Español

Encuentra imágenes recientes en la carpeta que elijas, sin mandar ninguna imagen a la IA. La lista muestra los archivos candidatos y sus huellas; no garantiza que sean imágenes completas o válidas. Puedes seleccionar el resultado y utilizar las herramientas de imágenes existentes de forma explícita.
