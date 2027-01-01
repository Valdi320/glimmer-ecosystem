# Selected project Cargo QA (RC95)

Check or test a small dependency-free Rust library directly from selected
existing project files, using an explicit project_read grant.

Request JSON:

```json
{"paths":["src/lib.rs","src/util.rs"],"mode":"test"}
```

With a preexisting project grant and your explicitly selected Rust toolchain:

```sh
glimmer project-cargo-qa preview --registry /path/to/registry --grant rust-read --rust-toolchain /path/to/toolchain --zig-toolchain /path/to/zig --compile-seconds 20 < request.json
glimmer project-cargo-qa run --registry /path/to/registry --grant rust-read --rust-toolchain /path/to/toolchain --zig-toolchain /path/to/zig --compile-seconds 20 --approve APPROVAL --confirm-execution < request.json
```

Use the approval returned by preview, with the same request and runtime paths.
A changed source, selected runtime path, mode or grant invalidates approval.
Preview does not execute Cargo or verify the runtime. In check mode omit Zig;
test mode may require a trusted linker. Configure or grant access explicitly
as documented in the project capability guide.

Only up to 12 explicit library source files under src/ are read, including
src/lib.rs, up to 160 KB total. The existing grant reader rejects sensitive or
out-of-scope paths, symlinks, hardlinks and changed or normalized bytes.
The fixed offline Cargo laboratory generates its own minimal manifest/lock;
the original project's Cargo.toml, Cargo.lock, build.rs, configuration,
dependencies and target directory are not used or modified. After checking,
the selected grant and source hashes are read again; an observed change invalidates
the result. This is not an atomic filesystem snapshot.

A check_pass is a successful compile check. tests_reported_pass means the
isolated test program reported a nonzero passing test count; the program can
manipulate its own output. No independent proof or universal correctness is
claimed. No host fallback, package download, external project execution or
model disclosure is performed by this command.
