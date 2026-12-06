# Enforce privacy constraints

OpenCode Go privacy defaults are conservative. The optimizer applies them to every tier,
including `free`, and to pinned models. Examples that omit `--plan` select every plan.

## Know the defaults

| Control | Default | Flag to allow |
| --- | --- | --- |
| Models that require the **Global** workspace region | Blocked | `--allow-global-region` |
| Paid endpoints that **train on request data** | Blocked | `--allow-paid-training` |
| Free endpoints that **train on request data** | Blocked | `--allow-free-training` |
| Zero data retention | Not required | `--require-zdr` |
| Retention limit | Not limited | `--max-retention-days N` |

Training is the privacy control. A model's pricing class comes from published prices and
allowances, never from an ID or name suffix such as `-contributor`.

## Allow a specific exception

```bash
# Allow paid endpoints that train, but keep free training and Global region blocked
opencode-go-model-optimizer select --allow-paid-training

# Allow Global-region models
opencode-go-model-optimizer select --allow-global-region

# Allow free endpoints that train
opencode-go-model-optimizer select --allow-free-training
```

The flags are independent. Turning on one does not turn on the others.

## Require zero data retention or a retention limit

```bash
# Only models with verified zero-day retention
opencode-go-model-optimizer select --require-zdr

# Only models that retain data for 30 days or less
opencode-go-model-optimizer select --max-retention-days 30
```

These filters fail closed:

- `--require-zdr` excludes models with no privacy data, or with retention that is not verified
  as zero days.
- `--max-retention-days` excludes models with unknown retention, not just models above the
  limit.

Models without privacy data pass by default. Once you ask for ZDR or a retention limit, unknown
data is no longer acceptable.

## Audit the privacy data

Inspect the selected models:

```bash
opencode-go-model-optimizer select --plan go --explain --format json \
  | jq '.explanations | to_entries[] | {tier: .key, privacy: .value.privacy}'

# Or audit every plan in one call
opencode-go-model-optimizer select --explain --format json \
  | jq '.plans | to_entries[] | {plan: .key, tiers: (.value.explanations | keys)}'
```

Inspect every ranked model:

```bash
opencode-go-model-optimizer rank --format json \
  | jq '.models[] | {id, privacy}'
```

Inspect exclusions:

```bash
opencode-go-model-optimizer select --explain --format json \
  | jq '.plans | to_entries[] | {plan: .key, excluded: .value.excluded}'
```

The privacy record contains:

| Field | Meaning |
| --- | --- |
| `trains_on_data` | Whether the endpoint trains on request data |
| `retention_days` | Retention in days; `null` means `Not ZDR` or unknown |
| `zdr` | `true` only when retention is verified as zero days |
| `requires_global_region` | Whether the docs require the workspace Global region |
| `limited_regions` | Advisory regional availability from the Go API |
| `note` | The raw docs note |
| `agreement_valid_until` | ISO date from an agreement note, when published |

`limited_regions` is not the same as `requires_global_region`. A model can be unavailable in
some countries without requiring the Global workspace setting. The optimizer reports
`limited_regions` but does not block on it.

## Pin a model without weakening filters

```bash
opencode-go-model-optimizer select --prefer heavy=model-a --require-zdr
```

A pinned model still passes through the privacy filters. If it fails, the optimizer ignores the
pin and prints:

```text
preferred model 'model-a' for tier 'heavy' excluded by privacy filters; ignoring
```

The tier is then filled by the normal ranking.

## Watch for stale privacy agreements

When a privacy note has an `agreement_valid_until` date in the past, the snapshot records a
warning and the CLI prints it to stderr. Treat that as a prompt to re-check the upstream docs;
the optimizer does not invent a new retention value.

## See also

- [How tiers are chosen](../explanation/tier-selection.md)
- [Data sources, caching and stale data](../explanation/data-sources.md)
- [Output formats and JSON contract](../reference/outputs.md)
