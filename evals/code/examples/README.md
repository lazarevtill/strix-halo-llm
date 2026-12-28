# Public scoring fixture

When `evals/code/tasks.json` is absent, the [coding runner](../run-code-eval.py) uses [this task](tasks.json). Use the example to check extraction, turn boundaries, sandbox execution and scoring. Exclude its results from quality comparisons.

## Expected behavior

| Turn | Additional requirement | Cumulative pytest cases |
| --- | --- | ---: |
| 1 | Support push, pop, peek and length. Raise `IndexError` for empty pop and peek. | 5 |
| 2 | Read the minimum in constant time | 8 |
| 3 | Preserve duplicate minima and enforce capacity with `OverflowError` | 13 |

The [tests](tests/test_example_stack.py) define four test functions for turn one. Parameterization gives five cases. Count collected cases against the [reference](reference/example_stack.py) at each turn. The runner replaces `solution.py` on every turn, so a complete file must preserve all earlier behavior.

Run the [harness checks](../../README.md#verify-the-harness-offline) from the repository root. They require no inference endpoint.

## Add a private task

Keep these files under `evals/code/` outside this public examples folder.

| File | Required contents |
| --- | --- |
| `tasks.json` | A `tasks` array. Each task has `id`, `entry`, `tier` and three ordered prompts under `turns`. |
| `tests/test_<id>.py` | Cumulative pytest checks with `# ---- turn N additions ----` separators |
| `reference/<id>.py` | A complete solution that satisfies every turn |

Run the smoke check again. Confirm that the private suite loaded and that each prompt agrees with its tests. Keep private cases and answers out of Git. See [publication rules](../../../docs/PUBLISHING.md).
