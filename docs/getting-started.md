# Getting started

This tutorial takes you from nothing to a tier table in a few minutes. You will install the CLI,
run one selection, and read the result.

## Before you start

- Python 3.15 or newer.
- A free [Artificial Analysis](https://artificialanalysis.ai/) API key. Paid tier ranking needs
  its benchmarks; the key stays on your machine.

## 1. Install

Run it once with `uvx`:

```bash
uvx opencode-go-model-optimizer select --help
```

Or install it:

```bash
pipx install opencode-go-model-optimizer
```

## 2. Run your first selection

```bash
export AA_API_KEY="your-free-artificial-analysis-key"
opencode-go-model-optimizer select --format table
```

Without `--plan`, `select` covers every OpenCode plan: `go`, `go-plus` and `go-teams`. You should
see one table with a Plan column and a row per tier.

## 3. Read the result

| Tier | What it means |
| --- | --- |
| `heavy` | The value winner among frontier models at 90% or more of the best quality |
| `balanced` | The value winner among frontier models at 60% or more of the best quality |
| `light` | The lowest-burn model on the frontier |
| `free` | The newest eligible zero-cost model |

Tiers can share a model. The pick is Pareto-efficient: it gives the most quality for the quota it
burns, so a model that is both weaker and more expensive never wins.

## 4. Ask why

Add `--explain` for the metrics behind each pick, and `--top-n 3` for ordered alternatives:

```bash
opencode-go-model-optimizer select --plan go --top-n 3 --explain --format table
```

The default format is `json`, which includes the same explanations plus the `excluded` list of
dropped models and their reasons.

## 5. Go further

- [Tune picks for a workload](how-to/choose-models-for-a-workload.md) changes the profile, token
  mix and price basis.
- [Enforce privacy](how-to/enforce-privacy.md) covers training, retention and region filters.
- [Snapshots & offline](how-to/snapshots.md) makes runs reproducible and network-free.
- [CLI reference](reference/cli.md) lists every command and option.
