# Planning with selected public sources

Use the existing planner and critical review with a small, explicit selection of relevant public documents. The operator chooses the planning objective, a separate factual research question, the URLs (one to four), the local model, and the depth. The public web fetch and disclosure of source excerpts to the explicitly configured local model require separate confirmations.

Example, with a local server you have already started:

```sh
printf '%s\n' '{"objective":"Design a short plan to verify the web evidence limitations and the tested TypeScript version.","question":"Which limitations and tested TypeScript version do these documents state?","urls":["https://raw.githubusercontent.com/Valdi320/glimmer-ecosystem/main/WEB-EVIDENCE.md","https://raw.githubusercontent.com/Valdi320/glimmer-ecosystem/main/SCRIPT-QA.md"]}' |
  glimmer evidence-plan --endpoint http://127.0.0.1:8080 --model YOUR_LOCAL_MODEL \
    --confirm-public-fetch --confirm-local-disclosure --depth breve --rounds 3
```

Add the explicitly configured `--auth-env` if required by your server. Review the report before treating it as advice. The three depths are `breve`, `focalizado`, and `profundo`. The round budget is independent (2–12); one shared call/time budget covers synthesis, design, reviews and step audit, with a call held for the final audit. A no-web objective is refused.

* The same guarded research routine checks that each short excerpt occurs in its source. Its reported source statuses remain visible; failures are not concealed.
* The existing planner critiques its own candidate. Only two stable reviews can mark the design stable; this is a model assessment, not guaranteed correctness.
* A final local model audit identifies each step by number and labels its basis as attributed, inference or hypothesis. Every claim reference must point to an existing checked research claim; the host checks IDs and complete step coverage, not meaning. Steps without evidence must not be presented as attribution.
* `reviewed_selected_source_design` means the selected sources were fetched, the plan received two stable reviews and the audit was structurally valid with at least one referenced claim. It does **not** mean all relevant sources were found, all claims are true, or all steps have independent evidence.
* A partial source set, budget exhaustion, missing evidence or unconfirmed audit returns nonzero. Any candidate that exists remains visible as incomplete. There is no automatic search, execution, installation, file edit or publication.

Read [WEB-EVIDENCE.md](WEB-EVIDENCE.md), [RESEARCH.md](RESEARCH.md), and [SMART-PLAN.md](SMART-PLAN.md) for the underlying constraints. Never pass confidential material as a public-source URL.
