# Reviewed literal PNG lettering (RC107 preview)

This CPU-only tool replaces the contents of a selected rectangular area with a solid background and a centered literal text label. It does not interpret images, use an AI image model, or send content anywhere. It refuses to overwrite a file. Rendering uses a fixed local ImageMagick 7 command in the existing offline Linux namespace and resource scope; the selected original image never enters that renderer. Only a text tile is rendered. The original pixel buffer is edited directly, with an independent complete output decode and exact outside-rectangle comparison (including RGB values under fully transparent pixels).

Requirements: Python 3, optional installed Pillow, systemd user scopes, bubblewrap, a trusted system ImageMagick 7 at /usr/bin/magick and one explicit root-owned TTF/OTF under /usr/share/fonts. Obtain hashes locally using sha256sum. No dependencies are fetched or installed. An unavailable sandbox means refusal, never host fallback.

```json
{"root":"/absolute/project/folder","source":"input.png","destination":"labelled.png","rectangle":[30,25,260,90],"text":"Café, acción, ñ","pointsize":22,"foreground":"#112233","background":"#FADDA1","engine_sha256":"INSERT_LOCAL_SHA256","font":"/usr/share/fonts/example/NotoSans-Regular.ttf","font_sha256":"INSERT_LOCAL_SHA256"}
```

```sh
glimmer image-label preview < request.json
glimmer image-label apply --approve EXACT_REVIEW_DIGEST --confirm-write < request.json
```

Preview reads and renders in private scratch only; the destination remains absent. It binds the source hash/identity, requested literal text/rectangle/colors/font/size, engine and font SHA-256, output and tile hashes and destination scope. Apply recomputes the reviewed output and refuses changes. The output is a new mode-0600 file published atomically from a verified anonymous inode; never an overwrite. This review binds the system executable and font, not every shared system library; a changed output requires a new review. Uncertain outcomes need inspection, not blind retry.

Supported scope: non-interlaced RGB/RGBA eight-bit PNG up to 4,194,304 pixels, 4096 per side, 24 MiB. Only the whitelisted color/physical metadata chunks sRGB, gAMA, cHRM and pHYs are preserved; other chunks (including profiles, text metadata, palette, animation or transparency metadata) are refused rather than silently removed. Exact decoded pixel samples and accepted metadata are preserved outside the rectangle, not original PNG encoding/compression. The background and glyph colors are interpreted within the existing color metadata. Printable Latin-1 text with up to 500 characters and eight newlines is accepted, excluding special renderer syntax and control characters. Font coverage and aesthetic quality are not certified; choose a font that supports your lettering and inspect the output.

## Español

Escribe un rótulo literal en un rectángulo de un PNG y crea un archivo nuevo sin sobrescribir. Funciona solo por CPU y sin enviar datos fuera. Comprueba todos los píxeles de fuera, incluso los valores de color invisibles bajo transparencia. Si el entorno de aislamiento, la fuente, la imagen o el texto no cumplen los límites, se niega. Requiere una revisión exacta antes de guardar. No es OCR ni reconocimiento visual, ni certifica que la tipografía sea bonita.
