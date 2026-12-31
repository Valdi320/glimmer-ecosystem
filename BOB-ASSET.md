# Optional Bob GLB inspection

This adapter uses a separately installed, explicitly trusted Bob 1.4 binary ([upstream Bob](https://github.com/Bndrwe/bob)). No Bob source, binaries or generated private assets are included.

Select one self-contained GLB 2.0 asset (up to 8 MiB) and the resolved Bob binary. It must be an ordinary file, not a symlink or hard link. The adapter checks the GLB header, chunk bounds and metadata and refuses URI-based external references. A private asset is not sent to a model or network service.

```sh
glimmer bob-inspect --asset /absolute/path/asset.glb --bob /absolute/path/bob --confirm-trusted-runtime
```

Bob is mounted read-only and its version verified in the existing offline CPU sandbox. Only a disposable copy of the selected asset is provided. The source hash is checked again after inspection. Results contain per-part vertex/triangle/face counts, components, genus, open and non-manifold edge counts, watertight observation, bounding boxes, surface area and volume when supported. Coordinates are Bob's reported convention, not a raw glTF coordinate guarantee.

These observations are structural, not a judgement of visual quality, animation, fabric fit or physical behavior. Deliberate openings (for example clothing) are not automatically defects. Unsupported, malformed or incomplete results are refused rather than marked good. No rendering, repair, production changes or model actions occur.

## Verification

The local Bob 1.4 test generated a 1×2×3 cuboid with 8 vertices, 12 triangles, volume 6, surface area 22, no open edges, and a synthetic single-triangle GLB that was correctly reported as open with three boundary edges. It also refused a malformed and an external-reference GLB. The source bytes remained unchanged.

With your own resolved Bob binary:

```sh
GLIMMER_BOB_REAL=1 GLIMMER_BOB_BINARY=/absolute/path/bob \
  python3 -m unittest discover -s tests -p test_bob_asset_real.py
```

## Build and separately export a candidate (RC45)

An explicitly supplied Bob-Pipe script can be evaluated inside the existing offline CPU sandbox. The command creates only a **new private candidate** in the explicitly selected user-owned directory (never overwrites). Use a valid Bob script such as:

```sh
printf '%s\n' 'example = box(1, 2, 3, at=(0,0,1.5)) | mat("wood")' |
  glimmer bob-build --bob /absolute/path/bob --candidate /absolute/path/candidate.glb \
    --confirm-trusted-runtime --confirm-create-candidate
```

The input is bounded to 32,000 bytes. Bob runs with strict mode and scene export only, without GPU, network or production project files. The generated self-contained GLB is independently inspected as in the read-only adapter, and its exact digest is returned. An invalid script creates no candidate and yields a bounded untrusted diagnostic for correction. The script is not executed outside the sandbox.

For a separate final export, review an exact new-file preview, then explicitly approve its digest:

```sh
glimmer bob-export preview --candidate /absolute/path/candidate.glb \
  --output /absolute/path/final.glb --expect-sha EXACT_CANDIDATE_SHA
glimmer bob-export apply --candidate /absolute/path/candidate.glb \
  --output /absolute/path/final.glb --expect-sha EXACT_CANDIDATE_SHA \
  --approve-sha EXACT_PREVIEW_SHA --confirm-create
```

Both target parents must already exist and be user-owned, not group/world writable. The candidate must be unchanged and the output absent. No automatic overwrite, production asset substitution or visual quality approval. The export only copies the exact checked GLB bytes.

### Real Glimmer test

Glimmer's first table script used unsupported `piece name { ... }` syntax and Bob refused it without creating an asset. After one independently verified syntax example, Glimmer returned five valid Bob-Pipe lines. The second exact script built a five-part table, all parts closed, with measured dimensions 1.20 × 0.60 × 0.75 m (within 0.00001 m), four legs resting at z=0 with their tops in contact with the underside of the tabletop. The independently approved export was byte-identical. This verifies geometry for this test, not general Bob mastery, material appearance or visual quality.

## Local-model generation with independent criteria (RC46)

Enable the `bob-pipe` guide in your private guide registry and review its exact digest. This guide contains the actually verified assignment syntax and the known parser trap, not a claim that the model has been trained.

```sh
glimmer languages --registry YOUR_GUIDE_REGISTRY enable bob-pipe
glimmer languages --registry YOUR_GUIDE_REGISTRY show bob-pipe
```

Ask the local model for a candidate and supply any independent structural checks you want enforced. The objective stays as human requirements; the model cannot change the oracle.

```sh
printf '%s\n' '{"objective":"Create a square stool with four legs and one seat, 0.4 × 0.4 × 0.5 m, standing on z=0.","oracle":{"parts":5,"dimensions":[0.4,0.4,0.5],"min_z":0,"require_watertight":true,"tolerance":0.00001}}' |
  glimmer bob-guided --registry YOUR_GUIDE_REGISTRY --guide-sha EXACT_GUIDE_SHA \
    --bob /absolute/path/bob --candidate /absolute/path/stool.glb \
    --endpoint http://127.0.0.1:18127 --model local \
    --confirm-local-disclosure --confirm-trusted-runtime --confirm-create-candidate
```

At most three model proposals are allowed within a shared time limit. Bob runs only in the existing isolated CPU sandbox. Invalid syntax receives a bounded diagnostic; a candidate that fails the structural oracle receives measured feedback. Intermediate attempts are disposable. The explicitly selected output is created once, only after the inspection and all requested structural criteria pass. A guide disabled during the workflow prevents final publication. No model write authority, external downloads or overwrite. An empty oracle means only structural inspection, not independent objective verification. Bounds and watertightness do not certify every shape detail, materials, aesthetics, rigging, collision or simulation behavior.

Actual Bob-Pipe transfer test: after the independent table example, the real DFlash model generated a different five-part stool on its first guided attempt, 0.40 × 0.40 × 0.50 m with base at zero and all parts closed. An independent host-side check also confirmed four 4 cm square legs reaching 0.46 m and an upper seat covering the remaining 4 cm. No manual script correction. This is a validated example, not general asset or visual mastery.
