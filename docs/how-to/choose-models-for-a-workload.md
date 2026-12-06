# Choose models for a workload

The default selection assumes a general agentic mix. Use a profile or explicit overrides when
your workload looks different. Examples that omit `--plan` select every OpenCode plan; add
`--plan go` (or another plan) to narrow the output.

## Start with a profile

| Profile | Intelligence / Engineering weights | Standard turn mix (in / cache / out) | Use when |
| --- | --- | --- | --- |
| `general` | 70% / 30% | 750 / 60,000 / 250 | Mixed chat and tool work |
| `coding` | 40% / 60% | 1,500 / 100,000 / 800 | Repository editing and code generation |
| `reasoning` | 85% / 15% | 1,000 / 40,000 / 2,000 | Long analysis and multi-step reasoning |
| `fast` | 70% / 30% | 500 / 20,000 / 150 | Latency-sensitive, high-throughput work |

`fast` also multiplies quality by
`0.85 + 0.15 * min(2.0, output_tokens_per_second / 100)`.

```bash
opencode-go-model-optimizer select --profile coding --format table
```

The profile changes both the benchmark weighting and the token mix used to synthesize quota
burn. The default `--burn-basis auto` uses the console request estimate for `general`. A
non-`general` profile switches to the synthetic `tokens` basis because you have declared a
different workload.

## Override the weights or token mix

Use weights that sum to 1 so quality stays comparable; the CLI parses the two values but does
not enforce the sum.

```bash
opencode-go-model-optimizer select --weights 0.5,0.5
```

The token mix is `IN,CACHE,OUT` tokens per turn:

```bash
opencode-go-model-optimizer select --tokens 2000,120000,1000 --burn-basis tokens
```

When you pass `--tokens`, `auto` already resolves to `tokens`. Setting the basis explicitly
makes the intent clear in scripts.

## Pick a burn basis

Quota burn is the percentage of the plan's monthly allowance consumed per 1,000 standardized
turns. Lower is better.

| Basis | What it uses | Best for |
| --- | --- | --- |
| `estimate` | The console's per-model request estimate, scaled by the effective price multiplier | Matching the Go console's `Est. requests / 5 hr` view |
| `tokens` | Your token mix times the model's token prices, divided by the allowance | Custom workloads and reproducible comparisons |
| `auto` | `estimate` for `general`; `tokens` when `--tokens` or a non-`general` profile is set | The default |

A model with no published request estimate falls back to `tokens` even when you ask for
`estimate`. `select --explain` reports `burn_basis_used` so you can see which path ran.

## Account for price changes

Catalogue prices can carry peak-hour surcharges or expiring promotions. `--price-basis`
controls how those multipliers are applied:

| Basis | Meaning |
| --- | --- |
| `blended` | Time-weighted average over the next 7 days. This is the default because a pick usually lasts for days |
| `now` | The multiplier in effect at `--at` |
| `worst` | The highest multiplier in the next 7 days |
| `list` | The catalogue's base prices, ignoring multipliers |

```bash
opencode-go-model-optimizer select --price-basis worst --at 2026-12-05T09:00:00Z
```

Models without multipliers are unaffected by any basis. A multiplier with unrecognised
conditions is ignored and reported as a warning when the snapshot is built.

## Set limits

| Goal | Option |
| --- | --- |
| Cap quota burn | `--max-burn 2.5` |
| Cap output price | `--max-output-cost 15.0` |
| Require a context window | `--min-context 100000` |
| Require a maximum output size | `--min-output 32000` |
| Exclude specific models | `--skip model-id` |

`--max-burn` is a percentage of the monthly allowance per 1,000 turns. `--max-output-cost` is
USD per 1M output tokens; zero-cost models are exempt from that cap.

## Ask for alternatives and reasoning

```bash
opencode-go-model-optimizer select \
  --profile coding \
  --max-burn 2.5 \
  --min-context 100000 \
  --top-n 3 \
  --explain \
  --format table
```

`--top-n 3` adds ordered `fallbacks` per tier. `--explain` adds `turn_cost_usd`,
`quota_burn_pct`, `bpe`, `aa_iq`, `aa_coding`, `speed_tps`, `requests_per_month`,
`burn_basis_used` and privacy details to each pick. In JSON, it also adds the top-level
`excluded` list with a reason for every dropped model.

Pin a model when you need a specific one:

```bash
opencode-go-model-optimizer select --prefer heavy=model-a --format table
```

Pins still pass through catalogue, privacy and user filters. A pin that fails them is ignored
with a warning.

## Example: coding assistant

```bash
opencode-go-model-optimizer select \
  --profile coding \
  --max-burn 2.5 \
  --min-context 100000 \
  --top-n 3 \
  --explain \
  --format json
```

Read each plan's `explanations` block (`plans.<plan>.explanations`; the top-level copy is the
primary plan) for each tier. A pick with low burn but much lower quality may be `light`; a pick
with the best value above the 90% quality band is `heavy`. Tiers can share a model, so do not
assume four distinct IDs.

## See also

- [How tiers are chosen](../explanation/tier-selection.md)
- [Enforce privacy constraints](enforce-privacy.md)
- [Output formats and JSON contract](../reference/outputs.md)
