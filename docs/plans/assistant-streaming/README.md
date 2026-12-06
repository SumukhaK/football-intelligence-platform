# Assistant streaming: read me first

This folder plans streaming the assistant's answers to the app, word by word. The work runs as 21 small GitHub issues labelled [`streaming`](https://github.com/SumukhaK/football-intelligence-platform/issues?q=label%3Astreaming), picked one at a time by a worker AI agent and checked by a reviewer agent, using a fixed prompt stack.

| File | What it is |
|---|---|
| [worker-prompts.md](worker-prompts.md) | **The prompt stack**: start a task, review a PR, send changes back, merge, plus the owner checklist |
| [tracker.md](tracker.md) | The 21 issues by lane, their order, dependencies and file ownership (status lives in GitHub) |
| [contract.md](contract.md) | The exact endpoint, events and duties both sides build to |
| [fixtures/](fixtures/) | Sample streams: the contract as files both sides test against |
| [plan.md](plan.md) | Why, what stays the same, the design, effort and risks |
| [steps/](steps/) | Design reference per step; each issue names the one it follows |
| [review.md](review.md) | The 12 invariants and quality checks the reviewer applies |

## How one issue goes

1. Pick the lowest-numbered open `streaming` issue whose *Depends on* issues are all closed.
2. **Worker:** paste prompt 1 from [worker-prompts.md](worker-prompts.md) with the issue number. The issue body carries everything else: goal, files it may touch, acceptance criteria, tests to write first, verification, branch and PR title.
3. **Reviewer:** a different model runs prompt 2 on the PR and ends with `VERDICT: APPROVE` or `VERDICT: CHANGES_REQUESTED` and a worker prompt.
4. **Fixes:** the worker runs prompt 3 with that block; then review again.
5. **Owner:** answer anything under "For the owner" on the PR.
6. **Merge:** prompt 4 merges into `develop` only if the approval covers the latest commit and every check is green, then closes the issue.

## Disciplines every issue follows

- **Tests first.** Every behaviour starts as a failing test. The PR shows the Red and Green runs.
- **One issue, one branch, one PR**, into `develop`, never `main`.
- **Listed files only.** The tracker's ownership table stops parallel workers clashing; each worker uses its own clone.
- **The contract is fixed.** No task changes [contract.md](contract.md) or the fixtures. A change is its own docs PR first.
- **Guardrails never weaken.** Safety check, budget, router, relevance cut-off, tool rounds and the grounding retry all run before any word is sent ([review.md](review.md), I1–I12).
- **Repo rules.** `.claude/CLAUDE.md` wins: 400-line files, 40-line functions, docstrings, Black/Ruff/mypy, detekt/spotless, strings in resources, previews, Conventional Commits.
- **Green means green.** No test is skipped, deleted or weakened. A red check that is not the PR's own is shown to be red on `develop` too.
- **Reviewer differs from writer**, and any push after a review needs a fresh review.
- **Status lives in GitHub.** Nobody edits the tracker to report progress.

## Release

When E01 is closed, the release follows the usual flow: a PR from `develop` to `main` with CI, the emulator smoke test and release notes, then a tag with the debug APK and AAB. That needs the owner's go-ahead.
