# Guided quality (RC93)

Optional source drafting for three fixed Rust verification workflows: Kani,
Proptest and Criterion. It does not execute the generated code or alter the
caller's independent tests. Use an already running approved local API.

Example request JSON for Kani (store it as request.json):

```json
{"tool":"kani","objective":"Implement fn twice(x:u8)->u16 to return twice x.","oracle":{"proofs":[{"parameters":[{"name":"x","type":"u8"}],"statement":"twice(x)==(x as u16)+(x as u16)"}]}}
```

Preview without model or runtime access:

```sh
glimmer quality-guided preview < request.json
```

Copy the preview approval and explicitly approve disclosure of the objective
to your local model:

```sh
glimmer quality-guided propose --endpoint http://127.0.0.1:8080 --model local --approve APPROVAL --confirm-local-disclosure < request.json
```

The model sees only the objective and a fixed source contract. The independent
oracle, any Criterion baseline, runtime configuration and paths are not
included in that payload. Do not put private information in the objective.
The response's spec contains the validated proposal and the unchanged oracle.
It is marked draft_only, not evidence of correctness.

To verify, review the complete spec, add the separately supplied pinned
runtime to a quality-verify request, and use its own preview and execution
approval (see QUALITY-VERIFY.md). The drafting digest cannot authorize
execution. The native adapter remains responsible for actual verification.

Proptest oracle fields: expected, minimum, maximum, seed. Criterion oracle
fields: baseline, cases, benchmark_input. Kani: proofs. The drafted field is
source or candidate (Criterion) only. No arbitrary arguments, new runtimes,
model-authored oracles, automatic execution or implicit retries.
