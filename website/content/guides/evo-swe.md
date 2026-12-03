---
title: SWE-bench skill experiments
description: Compare a frozen Tau solver with failure-driven skills using official grading.
---

This opt-in pipeline implements the Evo-Harness sequence: select, inject,
execute, reflect, compile, update. The solver model and implementation stay
fixed. Only the external skill library evolves between batches. This is a
method adaptation using Tau and DeepSeek, not a reproduction of the paper's
original model, tool stack, or reported scores.

## Prepare a frozen sample

Start Docker with Linux containers, then run from the repository root:

```bash
uv sync --dev --extra benchmark --locked
docker build -t tau-evo-grader:5.0.2 -f src/tau_coding/evo/grader.Dockerfile src/tau_coding/evo
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-lite-10 prepare --repo sympy/sympy --limit 10 --batch-size 2 --model deepseek-flash
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-lite-10 preflight
```

To select a later, nonoverlapping slice from the same repository, add
`--offset <count>` to `prepare`. Selection sorts instance IDs first and records
the offset and limit in `experiment.json`. Freeze the exact dataset revision,
task list, budgets and analysis rules before running either arm.
For a topic-focused pipeline check, `--issue-keyword <literal>` filters issue
statements by a whole-word phrase before applying the offset. Record this
sampling rule before observing model outcomes; a topic-focused sample does not
represent the full benchmark.

`prepare` downloads `SWE-bench/SWE-bench_Lite` at a recorded Hugging Face
revision. It selects the first ten lexicographically sorted IDs in one repository,
before outcomes are observed. The manifest freezes the task data checksum, order,
model, batch size, and execution limits. A single-repository sample makes local
pipeline checks practical; it is not representative of SWE-bench Lite overall.
Pass `prepare --revision <dataset-commit-sha>` to recreate a recorded dataset revision.
For unreliable provider connections, `prepare --provider-retries 2` records a
common retry limit in the manifest. Retries apply only to transient failures
before response content; a failed partial response still invalidates the task.
The default remains zero, and retries add model requests outside the solver
turn limit. Report the limit when comparing runs; the current session record
does not retain successful retry counts.
`prepare --continue-invalid-executions` records a separate opt-in policy for
intermittent solver failures. It retains and scores each invalid run, then moves
to the next task without replaying the failed solver. Invalid runs cannot create
lessons and are excluded from valid paired comparisons. Scoring infrastructure
errors still stop the stream. The default remains to stop on an invalid run.

The first `preflight` or `run` also pins the solver, batch controller, and manifest
hashes plus the Linux grader image ID. Subsequent calls refuse changes. Use a new
experiment directory after changing the solver or budgets. The other arm reuses
each task's recorded registry image digest, avoiding mutable-tag drift.

`preflight` evaluates the first task's reference patch with the official scorer.
It consumes no model tokens and is never counted as a solver result. The reference
patch and test patch remain in the host-side grading data; the solver and reflector
receive neither. Images can take several minutes to download and require several
GB each. Tasks run sequentially; newly pulled task images are removed after use.
Existing images and unrelated containers are retained.

## Run both arms

```bash
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-lite-10 run --arm frozen --api-key-file API_KEY.txt
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-lite-10 run --arm evolving --api-key-file API_KEY.txt
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-lite-10 summary
```

Alternatively set `DEEPSEEK_API_KEY`. The key is read into the host process and
never mounted in either task or grading containers. Both arms use the same
problem statements, model, task order, tool, and per-task solver limits:

| Limit | Default |
| --- | --- |
| Model turns | 20 |
| Solver wall time | 300 seconds |
| Output tokens per model call | 4,096 |
| One shell command | 60 seconds |
| Official evaluation | 1,800 seconds |
| Selected skills | At most 3, within 8,000 rendered UTF-8 bytes |
| Compiled library | At most 6 skills, within 16,000 body bytes |

Sampling uses the provider defaults in both arms. Model aliases and stochastic
sampling prevent a claim of bit-for-bit model reproducibility. Token usage includes
provider-reported cached tokens; reported cost zero can mean pricing is unavailable.
The limits above are equal **solver budgets**. Reflect and Compile make extra model
calls, measured separately; this is not a total-compute-matched comparison.
Use the reported learning overhead when planning a later cost-matched experiment.

The frozen arm always uses the empty snapshot. The evolving arm begins empty,
reflects on externally failed tasks, and compiles their lessons after each batch.
Tasks within one batch all receive the snapshot captured at the batch start.
Neither successes nor infrastructure errors generate lessons. The last batch
does not learn, since this experiment has no subsequent tasks.

Reflect checks that its trigger is a short literal phrase in the issue. If a
response fails validation, one separately cached correction call may repair it.
Both responses remain in the audit. A second invalid response records a rejection
and yields no lesson; it cannot block later tasks or create an unchecked skill.

Compile supports ADD, MERGE, REVISE, and SKIP. Each change must cite a current failed
candidate. MERGE/REVISE may additionally cite the same target skill's existing
evidence. Unknown evidence, conflicting actions, invalid IDs, or
oversized libraries reject the entire candidate. A candidate is activated only
in that arm's `experimental-skills` store with a compare-and-swap version check.
This is experimental activation, not human review or held-out validation. Normal
`tau-evo publish` retains its explicit reviewed-publication requirement.

If a compiler response fails validation, one separately cached correction call
may repair its format; both responses remain in the batch audit. If the
correction also fails, that batch keeps its prior snapshot and records
`compilation-rejected.json`. Correction tokens count as learning overhead, and
no rejected response is activated.

Automatic ADD/MERGE/REVISE now requires `scope: topic` and 1–8 short literal
triggers (each at most 48 characters and four words). The compiler must SKIP
generic progress reminders; the controller handles those directly. Human-authored
general guidance remains available through the reviewed store. Legacy compiler
skills marked `general` are excluded until rewritten with an appropriate topic
scope. Selection records explain matches, exclusions, and budget limits.

## Execution feedback and reflection

The container shell enables `pipefail`: a failed test piped to `tail` no longer
looks successful. Results carry `exit_code`, `execution_status`, and `timed_out`
in their text/details. Tau's `isError` describes tool invocation errors; use these
command fields to determine process success. Exit 1 from an empty grep search is
still nonzero, and SIGPIPE (141), often caused by `head`, is explicitly labelled;
neither is automatically counted as a passing test. The initial prompt includes
measured Python/pytest/rg availability and whether the repository has `bin/test`.

After each successful model/tool turn the host inspects the worktree and reports
remaining turns/time and whether a persisted change exists. A process-local
monkeypatch leaves the worktree empty. An early final answer with an empty worktree
gets at most one continuation, within the original budget. These rules apply to
both arms and do not generate or persist code on the model's behalf. Worktree
changes are progress evidence, not proof of a correct production patch.

Reflect receives the stop reason, budget, first observed edit turn, a bounded
solver-patch excerpt, and structured tool actions from across the trajectory.
It does not receive model thinking or grading/reference source. Normal tasks keep
up to 80 actions; larger histories retain both ends and sampled middle actions,
with omission counts. The serialized trajectory is bounded to 24,000 characters;
commands and outputs have separate excerpt limits. The exact redacted input is
stored in `reflection.input.json`, and cached learning responses bind to the input
hash. Changed or legacy unbound inputs cannot silently reuse a cached response.

Provider/response/setup errors are excluded from valid paired comparisons.
With the opt-in continuation policy, they are recorded and the next task is
attempted; otherwise they stop the stream before learning. Saved partial
patches can still have official scores, reported separately from execution
validity. By default there are no
automatic paid retries. A prepared nonzero provider retry limit permits only
content-free transient request retries under the same limit for both arms.
Failed partial responses invalidate that task. Declare a fresh paired
experiment to retry a solver task. Budget exhaustion is
recorded separately and can still yield a valid partial-patch score.

These changes require a **new experiment directory**. The protocol now freezes
the learning implementation as well as the solver; old protocol files and raw
results must remain intact. Old snapshots remain readable, but changed selection
rules do not retroactively change their original task results.

## Isolation and official scoring

The solver has one shell tool inside a fresh task container. It has no host
mounts, no Docker socket, and no network. It runs with two CPUs, a 3 GB memory
limit, and a process limit. The host extracts a patch, then a separate trusted
Linux grader invokes the unchanged `swebench==5.0.2` evaluation CLI. This avoids
Windows CRLF corruption of the official Linux evaluation scripts.

The grader needs the Docker socket to create official evaluation containers;
it is trusted infrastructure, not a tool available to the model. It mounts only
its grading directory. Reference patches, grading scripts and test patches are
kept out of the solver container. Solver instructions prohibit searching for
upstream solutions, hidden tests, or benchmark artifacts. Container isolation
does not address possible benchmark contamination in model training data.

Official JSON reports decide pass/fail. Empty patches are recorded as failures.
Solver timeout or turn-limit exhaustion can still leave a partial patch, which
is evaluated normally. Missing reports, scorer process errors and classified
infrastructure failures stop the stream with an unknown verdict, without learning.

## Inspect and resume

The experiment directory contains:

- `experiment.json`, `tasks.json`, `protocol.json`: frozen inputs and implementation identity.
- `<arm>/tasks/<id>/`: image digest, model patch, official reports, final run and any lesson.
- `<arm>/experimental-skills/runs/`: complete Tau sessions and selected skill contents.
- `<arm>/batches/<n>/`: input snapshot, compiler audit, candidate and completion marker.
- `summary.json`: paired results, selected skill IDs, solver time/tokens and learning tokens.

Repeating `run` skips completed batches and task results. An interrupted task
without a result is not silently replayed. Inspect its artifacts and process
state first. A stale `stream.lock` likewise requires inspection before removal.
The lock serializes both arms. Malformed learning responses are audited; Compile
gets at most one separately cached correction call before keeping the prior
snapshot. There are no hidden model retries or free repair calls.

Changing the learning implementation after a run starts requires a new protocol.
For an exploratory fork that reuses completed solver records, pin a
`lineage.json` hash in the new manifest and retain per-file hashes of inherited
artifacts. The report exporter checks those hashes. Such a fork is an amended
experiment and cannot be presented as an independent preregistered comparison.

When only grading failed, preserve the original solver patch and retry scoring:

```bash
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-lite-10 rescore --arm frozen --task-id <instance-id>
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-lite-10 run --arm frozen --api-key-file API_KEY.txt
```

`rescore` accepts only unknown verdicts, uses the pinned image and saved patch,
and consumes no model tokens. It keeps prior grading logs in place.
For an official *ambiguous test timeout*, add `--diagnose-timeout` to run the
reference patch as a diagnostic control, using the same image and evaluation
time limit. Only a passing control yields a `candidate_tests_timeout` failure;
otherwise the verdict stays unknown and learning remains blocked. This diagnosed
timeout is reported separately from ordinary assertion failures. Both official
reports are retained; no reference code is exposed to the solver or learner.

If even the reference patch exceeds the initial limit, calibrate grading before
any learned batch has been activated:

```bash
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-lite-10 regrade --eval-timeout 1800
```

This uniformly rescores **every saved patch in both arms**, without new solver
calls. It writes a separate frozen `grading-policy.json`, preserves the original
manifest and prior reports, and applies the new limit to future tasks in both
arms. A completion gate blocks solver resumption until all saved patches have
been rescored. Once learning has advanced, use a new experiment to recalibrate.
The default is now the official harness's 1,800-second evaluation limit.

If the grader driver stalls after writing a complete official report, the report
is retained as the source of the verdict; `driver.json` records the process error.
Full local artifacts may contain private task text, model reasoning, or logs;
review summaries before publication. The `.tau-evo` directory is ignored by Git.

After both arms finish, verify paired invariants and export a summary for review:

```bash
uv run python scripts/report_evo_experiment.py --experiment .tau-evo/swe-lite-10 --output .tau-evo/swe-lite-10/review-summary.json
```

## Interpret a small experiment

A failure producing a cited skill that is injected into the next batch proves
the data path works. A pass-rate difference across ten tasks does not establish
RSI effectiveness. Inspect paired improvements and regressions, skill use and
learning overhead. Before expansion, add multiple repositories, repeated seeds
or runs, an independent held-out gate, and an explicitly cost-matched control.
