# irongolem development workflow

The main Codex session is the orchestrator. It owns the specification, task
assignments, integration, and completion decision. Subagents take defined
assignments with an agreed executor configuration. The repository records enough
context to resume the work from a new session.

## Spec Kit

This checkout uses Specify CLI 1.4.0 with the Codex skills integration. The
[constitution](../.specify/memory/constitution.md) governs feature work.
The [Codex integration guide][codex] describes how the chat skills are loaded.

| Phase | Orchestrator output |
| --- | --- |
| `$speckit-specify`, `$speckit-clarify` | `spec.md` names the observable requirements, the pinned Python reference and the decisions that affect users or consumers. Confirm those decisions with the maintainer. |
| `$speckit-plan` | `plan.md` records the design, tradeoffs, fixtures, baseline commands and performance protocol. Identify the Rust code to keep or replace from source and tests. |
| `$speckit-tasks`, `$speckit-analyze` | `tasks.md` maps each task to requirement IDs, dependencies, owned paths and acceptance commands. Resolve conflicts between the spec, plan and tasks before assigning implementation. |
| `$speckit-implement` | The orchestrator dispatches ready tasks, reviews their diffs and integrates them in dependency order. A task is complete after the integrated revision passes the acceptance check. |
| `$speckit-converge` | Compare the integrated result with the specification, run the focused and required repository checks, and record remaining gaps as tasks. |

Use the [first feature](../specs/001-core-graph-search/spec.md) and its
[progress record](../specs/001-core-graph-search/progress.md) for the current
phase. On a new checkout the feature can be selected explicitly.

```sh
SPECIFY_FEATURE_DIRECTORY=specs/001-core-graph-search \
  .specify/scripts/bash/check-prerequisites.sh --json --paths-only
```

The bundled SDD workflow is installed. This project uses the main session to
drive these steps, so the assigned executor, evidence and integration review
can be recorded for each task.

## Assign and integrate work

1. Read the [GOLEM glossary](GOLEM-GLOSSARY.md), then load the active spec, plan,
   tasks and progress record. Verify the current Git state, Python revision and
   baseline test results. Resolve questions from the source or a minimal fixture
   before proposing a change to the spec.
2. Prepare a task packet with the task and requirement IDs, expected outcome,
   glossary link, reference files or fixtures, base revision, allowed paths,
   and exact acceptance check. Give read-only agents a claim to verify and the
   evidence they should return. Use separate worktrees for agents writing in
   parallel where their changes would otherwise share a checkout.
3. Run independent assignments in parallel. Keep dependent work in order.
   The assignee returns the changed paths or revision, commands and results,
   contract differences, and unresolved questions. Record claims without
   source or test evidence as unverified.
4. Review the diff against the task and applicable project instructions.
   Re-run the acceptance check on the combined code. Investigate failures
   on the same baseline before attributing them to the new work.
5. Update `tasks.md` and `progress.md` before moving to the next batch or
   handing off. Record the last integrated revision, evidence locations,
   active assignments and the next dependency or decision. Keep the spec
   and reproduction guide in `specs/<feature>/`. Commit implementation changes
   directly in the source files and record the revision used for measurements.
   Keep benchmark code, fixtures and saved evidence in `benchmarks/<feature>/`.
   Write local runs to `benchmarks/results/`.

On resume, use the progress record to find the last verified revision and
compare it with the current checkout. Recover an assignment from its packet,
diff and tests. If an agent left partial work, inspect that work before
reassigning the task.

[codex]: https://github.github.com/spec-kit/integrations/codex.html
