"""One fixed entry point for the portable Glimmer components."""
import importlib
import sys
from . import __version__

COMMANDS = {
    "route": "cli", "plan": "cli", "check": "cli",
    "chat": "chat", "memory-chat": "context_memory", "assistant": "assistant", "sessions": "session_cli", "goals": "goal_cli", "goal-step": "goal_worker", "goal-run": "goal_run", "goal-notices": "goal_notices",
    "permissions": "capability_cli", "patch": "project_patch", "qa": "qa_cli", "tool-chat": "tool_chat",
    "languages": "language_cli", "code": "guided_code", "save-code": "guided_save", "runtime": "runtime",
    "install": "installer", "doctor": "doctor", "cargo-qa": "cargo_qa", "project-cargo-qa": "project_cargo", "project-python-qa": "project_python", "vendored-cargo-qa": "vendored_cargo", "bundle-patch": "project_bundle", "goal-inspect": "goal_inspect", "lsp-qa": "lsp_qa", "script-qa": "script_qa", "sql-qa": "sql_qa", "roc-qa": "roc_qa", "experimental-qa": "experimental_qa", "koka-qa": "koka_qa", "quality-jobs": "quality_jobs", "quality-verify": "quality_dispatch", "quality-guided": "quality_guided", "kani-qa": "kani_qa", "verus-qa": "verus_qa", "lean4-qa": "lean4_qa", "criterion-qa": "criterion_qa", "idris2-qa": "idris2_qa", "proptest-qa": "proptest_qa", "flix-qa": "flix_qa", "gleam-qa": "gleam_qa", "odin-qa": "odin_qa", "zig-qa": "zig_qa", "project-map": "project_map", "project-git": "project_git", "project-git-diff": "project_git_diff", "project-git-commit": "project_git_commit", "notes": "owner_notes", "local-docs": "local_docs", "file-ops": "file_ops", "web-evidence": "web_evidence", "artifact-fetch": "artifact_fetch", "archive-stage": "archive_stage", "research-evidence": "research_evidence", "research-pdf": "research_pdf", "local-search": "local_search", "go-qa": "go_qa", "quickstart": "quickstart", "session-transfer": "session_transfer", "project-propose": "project_propose", "evidence-plan": "evidence_plan", "graphify-query": "graphify_query", "graphify-build": "graphify_build", "rust-lsp": "rust_lsp", "project-rust-lsp": "project_rust_lsp", "bob-inspect": "bob_asset", "bob-build": "bob_build", "bob-export": "bob_export", "bob-guided": "guided_bob", "sculta-qa": "sculta_qa", "muslin-qa": "muslin_qa", "ferracotta-qa": "ferracotta_qa", "asset-guided": "guided_assets", "proof-qa": "proof_qa", "documents": "documents_qa", "semantic-memory": "semantic_memory", "semantic-index": "semantic_index", "semantic-multi": "semantic_multi", "skills": "adopted_skills", "skill-recipes": "skill_recipes", "skill-guided": "guided_skills", "structural-search": "structural_search", "code-benchmark": "code_benchmark", "image-plan": "image_plan", "image-latest": "image_latest", "image-label": "image_label", "image-engine": "image_engine", "image-guided": "guided_image",
}

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv == ["--version"]:
        print("Glimmer Core " + __version__)
        return 0
    if not argv or argv == ["--help"] or argv == ["-h"]:
        print("Glimmer Core " + __version__)
        print("Commands: " + ", ".join(COMMANDS))
        print("Use COMMAND --help. Components require explicit stores, model endpoints and permissions.")
        return 0
    command = argv.pop(0)
    if command not in COMMANDS:
        print("Unknown command. Use --help.", file=sys.stderr)
        return 2
    module = importlib.import_module("." + COMMANDS[command], __package__)
    if COMMANDS[command] == "cli":
        return module.main([command, *argv])
    original = sys.argv
    try:
        sys.argv = ["glimmer " + command, *argv]
        return module.main()
    finally:
        sys.argv = original

if __name__ == "__main__":
    sys.exit(main())
