# One reviewed quality-verification interface (RC92)

The local native `quality_verify` family now has portable bounded adapters for all eleven named tools. Use one fixed command instead of remembering eleven different invocations. Each underlying adapter retains its own runtime fingerprint, schema, sandbox and result checker. This is a dispatch interface, not a new verification engine, and does not change or broaden the existing bounded profiles.

```sh
./glimmer quality-verify catalog
```
The catalog contains tool names, intended scope, specification field names and required/optional runtime fields. Available tools: Kani, Verus, Lean 4, Idris 2, Roc, Proptest, Criterion, Flix, Koka, Bend 2 and Lobster. See their individual QA documents for the complete specification and exact runtime preparation.

Create a local JSON review request with three fields. Example for Lean 4:

```json
{
  "tool":"lean4",
  "spec":{"source":"","mode":"prove","cases":[{"statement":"∀ n : Nat, n+0=n","proof":"fun _n => rfl"}]},
  "runtime":{"root":"/absolute/path/to/lean-nat-core","expected_sha":"REPLACE_WITH_EXACT_REVIEWED_SHA"}
}
```

```sh
./glimmer quality-verify preview < review.json
./glimmer quality-verify run --approve REVIEW_APPROVAL_SHA --confirm-execution < review.json
```

The preview validates the adapter's input schema, runtime path/digest field formats and selected tool; it does not execute or inspect runtime files, and explicitly reports that the runtime is not yet verified. It returns an approval hash binding the exact underlying tool, all source/assertion fields and all runtime fields. Review the original JSON before using this hash. A changed input or runtime selection fails approval. The selected adapter then independently checks the actual runtime and sandbox and gives its original result, wrapped with the reviewed request hash. Failed or inconclusive results stay failed or inconclusive; no universal correctness claim is created.

For Koka the fields are `koka,koka_sha,linker,linker_sha`; for Roc `binary,expected_sha`; for Kani/Verus/Proptest/Criterion `root,expected_sha,rust_toolchain`, with optional `zig_toolchain` only for Proptest and Criterion; all others require `root,expected_sha`. The catalog supplies these exactly. No arbitrary executable name, flags, script command, runtime discovery, installation, model disclosure or host fallback. The owner selects the tool and runtime; automated model selection is not part of this interface.
