# Gleam JavaScript QA

The portable command ports the existing Glimmer Gleam JS recipe without a general post-script runner. It requires separately installed Gleam and Node executables, explicit SHA-256 fingerprints, and the same Linux sandbox prerequisites as [QA](QA.md). [Gleam 1.19.2](https://github.com/gleam-lang/gleam/releases/tag/v1.19.2) was tested with Node 20.20.2. Neither binary is bundled.

Create a dependency-free single module with a public main function. Supply the complete expected output, including its newline:

```sh
gleam_path=/absolute/path/to/gleam
node_path=/absolute/path/to/node
printf '%s\n' '{"source":"pub fn main() { 40 + 2 }","expected_stdout":"GLEAM_RESULT 42\n"}' |
  ./glimmer gleam-qa --compiler "$gleam_path" --compiler-sha "$(sha256sum "$gleam_path" | cut -d' ' -f1)" \
  --node "$node_path" --node-sha "$(sha256sum "$node_path" | cut -d' ' -f1)"
```

Choose and verify the official binaries first, then retain their reviewed digests for repeated executions. The compiler runs offline in a private writable temporary project. Only bounded regular generated JavaScript modules enter a separate read-only sandbox with a fixed Node harness, no source tree or compiler mount. An exact output mismatch or compilation failure is not a pass. Exit 0 means the supplied oracle matched; 3 means the check failed; 2 means refusal or infrastructure failure. This does not prove general program correctness or provide a package manager, BEAM support, or arbitrary postprocessor.
