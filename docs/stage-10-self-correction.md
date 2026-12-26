# Stage 10 — Autonomous Self-Correction and Engineering Loops

Stage 10 closes the loop between pytest diagnostics, source inspection, a
reviewable correction proposal, human approval, transactional application, and
verified test reruns.

## Workflow

1. ForgeCode parses the pytest summary and detailed failure block.
2. Failure analysis classifies each finding and extracts Python stack-frame
   paths only when they are inside Docker's fixed `/workspace` mount.
3. Failure-context reconstruction includes the failing test file, safe
   traceback source files, and local modules discovered by static inspection
   of the test's import statements. No repository code is executed during this
   inspection.
4. The correction generator receives only the bounded source allowlist. It
   must return complete replacement content for files in that allowlist.
5. The proposal is checked against the current workspace and previewed. The
   workspace remains unchanged until a human approves the correction.
6. Approved changes are applied through the existing transactional
   multi-file editor. Test discovery then prepares a fresh pytest request.
7. A separate human approval is required before each verification run.
8. Failed verification can start another correction attempt while the
   configured iteration limit has not been reached. Passing verification
   completes the correction controller. Rejected proposals, incomplete
   diagnostics, stale source, invalid model output, and exhausted attempts
   stop the loop rather than being reported as success.

## Source-selection boundaries

- Traceback paths are accepted only under `/workspace/` and normalized to
  repository-relative `.py` paths.
- Test imports are parsed with Python's AST; imported code is not executed.
- Candidate paths must resolve to existing files inside the workspace.
- Import discovery skips excluded build, cache, dependency, and VCS folders.
- Failure context remains bounded by the existing source-reader limits and
  the builder's maximum source-file, import-candidate, and history limits.
- Dynamic imports, reflection, generated modules, and imports resolved only
  at runtime are not guaranteed to be discovered. These cases need explicit
  source paths or a richer repository index in a later stage.

## Approval and execution controls

Correction approval and test-execution approval are separate gates. Model
output is treated as untrusted input; the correction generator restricts
edits to supplied source files, rejects duplicate/unsafe paths, checks that
source has not changed since context reconstruction, and previews changes
before application. The existing Docker test runner retains its timeout,
CPU, memory, output, network, user, and read-only workspace restrictions.

The `tests_to_run` field in a generated correction is advisory review context.
The workflow uses fresh repository test discovery and its own approval gate
for the actual rerun; it does not execute arbitrary model-provided commands.

## Verification

The added regression coverage checks:

- extraction of detailed pytest failure blocks;
- source-path filtering to the workspace mount;
- local implementation-file discovery from test imports;
- bounded import discovery;
- the full approval-gated two-attempt workflow, including a failed first
  verification, a second correction, and a passing final verification.

Run the project checks from the repository root:

```powershell
python -m pytest -q
python -m ruff check forgecode/ tests/
python -m basedpyright
```

A green result from the repository's GitHub Actions workflow is the final
merge gate. The end-to-end tests use fake model and Docker adapters; they do
not claim to validate a user's local Docker image or live model provider.
