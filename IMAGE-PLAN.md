# Local image planning / Plan de imagen local

The portable `image-plan` command ports the request/composer and structural
PNG receipt steps of the existing FLUX.2 Klein / Z-Image Turbo pipeline.
It does **not** start a GPU engine, download weights, generate an image or
modify an existing image. Use an independently installed and trusted local
backend with the returned prompt and parameters; its execution is manual in
this release. Weights and private images are never bundled.

Example request JSON:

```json
{"mode":"generate","subject":"A wooden cabin on a mountain","style":"photorealistic","size":512,"count":1,"seed":123,"visible_text":[],"reference_sha256":null}
```

```sh
python3 -m glimmer_core image-plan plan < request.json
```

The plan selects FLUX.2 Klein for photograph/illustration and edits, Z-Image
Turbo for new pictures with exact visible lettering. The style field is
`photorealistic`, `illustration` or `typography`. Put exact lettering separately
in `visible_text`, at most six distinct short entries; the prompt includes each
once. This preserves prompt lettering, not OCR proof or typography fidelity.
Select 512 or 1024 square pixels, one to four outputs, and an explicit seed.
An edit requires one output and a SHA-256 of the manually selected PNG reference.

After using the local engine, verify the resulting PNG with optional Pillow
installed in the launch Python environment (tested with Pillow 12.3.0):

```sh
python3 -m glimmer_core image-plan verify --approve PLAN_SHA256 \
   --output /absolute/result.png --confirm < request.json
```

Use one `--output` per selected result and provide `--reference /absolute/ref.png`
for edits. It decodes the complete bounded PNG, checks file identity, expected
dimensions, single frame, visible contrast, distinct output hashes and unchanged
reference identity; damaged or practically blank images are refused. This is
structural verification, not proof the selected engine produced the image,
visual quality, correct depiction, preserved identity, or exact lettering.
No output image is changed, and the result contains hashes rather than private
file paths. A valid PNG can still be a bad illustration.
