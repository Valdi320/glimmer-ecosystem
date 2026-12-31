# Local image planning / Plan de imagen local

The portable `image-plan` command ports the request/composer and structural
PNG receipt steps of the existing FLUX.2 Klein / Z-Image Turbo pipeline.
It does **not** start a GPU engine, download weights, generate an image or
modify an existing image. Use an independently installed and trusted local
backend with the returned prompt and parameters, or the optional direct
engine adapter documented below. Weights and private images are never bundled.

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

## Optional direct local engine (RC61/RC62)

`image-engine` creates a new PNG candidate or an atomic new batch directory from a reviewed plan. It uses
a separately installed trusted `sd-cli` engine directory, three local pinned
weight files (diffusion GGUF, text encoder GGUF, VAE safetensors), and a
single-NVIDIA-GPU Linux host with one DRM card/render node. No weights or
engine binaries are redistributed. Download legitimate compatible engine and
weights from their upstream publishers; verify identities before use. Native
FLUX.2 Klein and Z-Image Turbo parameters are used; edits require FLUX and the
selected reference. New generation supports one to four outputs; editing remains one image at a time.

Create a private runtime configuration JSON and private state directory
(mode 0700). The configuration must be mode 0600. The engine digest is the
SHA-256 of the concatenation of sorted relative file names encoded in UTF-8,
a NUL byte and each file's binary SHA-256 digest; the entire engine tree
must be regular files/directories, with no symlinks. Each weight digest is the
ordinary SHA-256 of that file. Pin the legitimate engine tree and every model
from a verified source before executing; never trust an unknown executable
simply because its hash is consistent.

```json
{"engine":"/absolute/local/sd-engine","engine_sha256":"REVIEWED_TREE_SHA256","weights":[{"path":"/absolute/diffusion.gguf","sha256":"SHA256"},{"path":"/absolute/encoder.gguf","sha256":"SHA256"},{"path":"/absolute/vae.safetensors","sha256":"SHA256"}]}
```

With a reviewed plan (see above):

```sh
python3 -m glimmer_core image-engine --approve PLAN_SHA256 \
  --runtime-config /private/config.json --state-dir /private/gpu-state \
  --candidate /owned/new-picture.png --confirm < request.json
```

The operator must use the same private state directory with other cooperating
Glimmer GPU workloads, and an external machine scheduler when one already
exists. The adapter does not claim to arbitrate unrelated GPU users. It requires
six stable resource readings and at least 8 GiB available RAM plus 11 GiB
free VRAM for FLUX or 10 GiB for Z-Image; it stops its own process on resource
pressure or timeout. Exact selected NVIDIA/DRM character devices and
read-only system/engine/weight mounts are separate from the CPU-only code
sandbox, with isolated network namespace, private temporary home, fixed argv,
no shell, and no existing production assets exposed. The destination must be
new; the output is completely decoded and digest-checked before exclusive
creation. For a batch, supply an absent directory path as `--candidate`, not
a PNG filename. Every image must be distinct and valid; the entire private
staging directory is atomically renamed without replacing any destination.
The names are `image-01.png`, `image-02.png`, etc.; no partial batch is reported
as successful. Tested actual 512-pixel FLUX generation, Z-Image generation and FLUX edit
with an explicit synthetic reference; each decoded fully and the reference
stayed exact. Generation success and PNG validity do not certify visual quality,
typography accuracy or identity preservation.

## Natural-language interpretation (RC63)

Use the existing local chat model to translate a visual instruction into a
review-only structured request. Supply the objective, an explicit seed, an
optional selected reference SHA-256, and any independently locked fields
(`mode`, `style`, `size`, `count`, `visible_text`). No reference bytes or
local paths are passed to the model.

```json
{"objective":"Haz dos ilustraciones de 512 píxeles de una taza roja sin texto","seed":123,"reference_sha256":null,"locked":{}}
```

```sh
python3 -m glimmer_core image-guided --endpoint http://127.0.0.1:8080 \
  --model local --confirm-local-disclosure < objective.json
```

The model can suggest a valid image request, ask one clarification (for
example when the edit reference is missing), or return incomplete. It cannot
execute tools, adapt the seed, add any path, change locked fields or invent
visible lettering not present in the objective unless supplied explicitly in
the locked fields. The host checks the schema and literal text. Review
`plan.request` and the exact `plan.plan_sha256` before using the separate
`image-engine --confirm` command. The semantic interpretation is a proposal,
not a guarantee; human review is especially important when choices were not
explicitly locked. Actual DFlash examples covered Spanish photo, exact accent
and lettering, an unavailable edit reference and a valid bilingual edit
description. No image is generated by interpretation alone.
