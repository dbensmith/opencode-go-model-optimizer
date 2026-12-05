# Diff two snapshots

Use `diff` to see what changed in the catalogue, prices, benchmarks, privacy rules or tier
assignments between two runs.

## Capture before and after

```bash
opencode-go-model-optimizer fetch --out before.json
# Wait for a catalogue or price change, or run again later
opencode-go-model-optimizer fetch --out after.json
```

## Run the diff

```bash
opencode-go-model-optimizer diff --old before.json --new after.json
```

`--old` is required. `--new` defaults to a live fetch, then your local cache. Use
`--format json` for a machine-readable report.

## Read the table

The table has a provenance header and then one section per kind of change:

| Section | What it shows |
| --- | --- |
| Added models | IDs present only in the new snapshot |
| Removed models | IDs present only in the old snapshot |
| Status changes | Active or deprecated transitions |
| Pricing / allowance changes | Prices, allowances, multipliers and request estimates |
| Capability / benchmark changes | Context, max output, AA IQ, AA coding and speed |
| Privacy / region changes | Training, retention, ZDR, Global-region and limited-region flags |
| Tier changes | Old and new pick for each tier |

If nothing changed, the output says `No catalog or tier changes detected.`

## Use JSON

```bash
opencode-go-model-optimizer diff --old before.json --new after.json --format json
```

The JSON object contains:

| Field | Meaning |
| --- | --- |
| `generated_at` | When the diff was computed |
| `old_opencode_fetched_at`, `old_intelligence_fetched_at` | Old snapshot provenance |
| `new_opencode_fetched_at`, `new_intelligence_fetched_at` | New snapshot provenance |
| `plan` | Plan used for the comparison |
| `added`, `removed` | Model IDs |
| `status_changes` | Per-model old and new status |
| `pricing_changes` | Per-model changed pricing and allowance fields |
| `capability_changes` | Per-model changed context and benchmark fields |
| `privacy_changes` | Per-model changed privacy fields |
| `tier_changes` | Old and new model per tier |
| `changes` | A compact per-model list combining the changes |

## Fail the job on changes

```bash
opencode-go-model-optimizer diff --old before.json --new after.json --fail-on-change
```

The command exits `2` when anything changed. It exits `0` when the snapshots match. This is
useful for a scheduled job that should open an issue or notify a maintainer when a price,
benchmark or pick moves.

## Choose the plan and profile

```bash
opencode-go-model-optimizer diff \
  --old before.json \
  --new after.json \
  --plan go-plus \
  --profile coding
```

`--plan` selects the allowance set used for the comparison. `--profile` changes the quality
weighting used when tier assignments are recomputed. The same plan and profile are applied to
both snapshots.

## What is compared

`diff` compares:

- catalogue membership and model status
- monthly allowance and token prices, including conditional multipliers
- request estimates per 5 hours, week and month
- context window and maximum output
- AA Intelligence, AA Engineering and output speed
- privacy flags and retention metadata
- the resulting `heavy`, `balanced`, `light` and `free` picks

## See also

- [Run offline or from a saved snapshot](run-offline.md)
- [Automate tier selection in CI](automate-in-ci.md)
- [Output formats and JSON contract](../reference/outputs.md)
