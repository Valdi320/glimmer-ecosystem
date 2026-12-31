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
