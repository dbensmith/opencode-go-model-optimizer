# Tune picks for a workload

The default selection assumes a general agentic mix. Use a profile or explicit overrides when your
workload looks different. Examples that omit `--plan` select every OpenCode plan; add
`--plan go` (or another plan) to narrow the output.

## Start with a profile

| Profile | Use when |
| --- | --- |
| `general` | Mixed chat and tool work (the default) |
| `engineering` | Repository editing and code generation (AA Engineering Index) |
| `fast` | Latency-sensitive, high-throughput work (Intelligence Index scaled by speed) |

```bash
opencode-go-model-optimizer select --profile engineering --format table
```

A profile changes which AA category rating drives quality. Quota burn always uses the
console request estimate under `--burn-basis auto` (unless you pass `--tokens`), so burn
stays comparable across profiles; each profile's token mix only matters as a fallback
when an estimate is missing.

The exact weights and formulas are in [How picks are made](../explanation/tier-selection.md).

## Override the weights or token mix

Use weights that sum to 1 so quality stays comparable; the CLI parses the two values but does not
enforce the sum.

```bash
opencode-go-model-optimizer select --weights 0.5,0.5
```

The token mix is `IN,CACHE,OUT` tokens per turn:

```bash
opencode-go-model-optimizer select --tokens 2000,120000,1000 --burn-basis tokens
```

When you pass `--tokens`, `auto` already resolves to `tokens`. Setting the basis explicitly makes
the intent clear in scripts. A model with no published request estimate falls back to `tokens`
even when you ask for `estimate`; `select --explain` reports `burn_basis_used`.

## Account for price changes

Catalogue prices can carry peak-hour surcharges or expiring promotions. `--price-basis` controls
how those multipliers are applied:

| Basis | Meaning |
| --- | --- |
| `blended` | Time-weighted average over the next 7 days (default) |
| `now` | The multiplier in effect at `--at` |
| `worst` | The highest multiplier in the next 7 days |
| `list` | The catalogue's base prices, ignoring multipliers |

```bash
opencode-go-model-optimizer select --price-basis worst --at 2026-12-05T09:00:00Z
```

Models without multipliers are unaffected by any basis. A multiplier with unrecognised conditions
is ignored and reported as a warning when the snapshot is built.

## Set limits

| Goal | Option |
| --- | --- |
| Cap quota burn | `--max-burn 2.5` |
| Cap output price | `--max-output-cost 15.0` |
| Require a context window | `--min-context 100000` |
| Require a maximum output size | `--min-output 32000` |
| Exclude specific models | `--skip model-id` |

`--max-burn` is a percentage of the monthly allowance per 1,000 turns. `--max-output-cost` is USD
per 1M output tokens; zero-cost models are exempt from that cap.

## Ask for alternatives and reasoning

```bash
opencode-go-model-optimizer select \
  --profile engineering \
  --max-burn 2.5 \
  --min-context 100000 \
  --top-n 3 \
  --explain \
  --format table
```

`--top-n 3` adds ordered `fallbacks` per tier. `--explain` adds `turn_cost_usd`, `quota_burn_pct`,
`bpe`, `aa_iq`, `aa_coding`, `speed_tps`, `requests_per_month`, `burn_basis_used` and privacy
details to each pick. In JSON, it also adds the top-level `excluded` list with a reason for every
dropped model.

Pin a model when you need a specific one:

```bash
opencode-go-model-optimizer select --prefer heavy=model-a --format table
```

Pins still pass through catalogue, privacy and user filters. A pin that fails them is ignored with
a warning.

## Read the result

Read each plan's `explanations` block (`plans.<plan>.explanations`; the top-level copy is the
primary plan) for each tier. A pick with low burn but much lower quality may be `light`; a pick
with the best value above the 90% quality band is `heavy`. Tiers can share a model, so do not
assume four distinct IDs.

## See also

- [How picks are made](../explanation/tier-selection.md)
- [Enforce privacy](enforce-privacy.md)
- [CLI reference](../reference/cli.md)
- [JSON output reference](../reference/outputs.md)
