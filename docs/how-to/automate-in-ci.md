# Automate tier selection in CI

The CLI is designed to run in a scheduled job or a release workflow without a wrapper script.

## Write GitHub Actions outputs

```yaml
- name: Select models
  id: models
  env:
    AA_API_KEY: ${{ secrets.AA_API_KEY }}
  run: |
    opencode-go-model-optimizer select \
      --plan go \
      --format github-output \
      >> "$GITHUB_OUTPUT"
```

The step exposes:

| Output | Meaning |
| --- | --- |
| `heavy`, `balanced`, `light`, `free` | Selected model IDs |
| `heavy_name`, `balanced_name`, `light_name`, `free_name` | Display names |
| `heavy_fallbacks`, `balanced_fallbacks`, `light_fallbacks`, `free_fallbacks` | Comma-separated candidates when `--top-n` is greater than 1 |
| `generated_at` | When the picks were computed |
| `opencode_fetched_at` | When the catalogue and docs were fetched |
| `intelligence_fetched_at` | When the AA data was fetched |

Omit `--plan` to publish every plan instead; the keys become `<plan>_<tier>`,
`<plan>_<tier>_name` and `<plan>_<tier>_fallbacks`, plus a `plans` list.

Use an output in a later step:

```yaml
- name: Show the balanced pick
  run: echo "Balanced: ${{ steps.models.outputs.balanced }} (${{ steps.models.outputs.balanced_name }})"
```

## Load tiers into a shell

```bash
eval "$(opencode-go-model-optimizer select --plan go --format env)"
echo "$OPENCODE_MODEL_HEAVY"
echo "$OPENCODE_MODEL_HEAVY_NAME"
```

`env` also writes `OPENCODE_MODEL_<TIER>_FALLBACKS` when `--top-n` is greater than 1, and the
three provenance timestamps as `OPENCODE_MODEL_GENERATED_AT`,
`OPENCODE_MODEL_OPENCODE_FETCHED_AT` and `OPENCODE_MODEL_INTELLIGENCE_FETCHED_AT`.

## Fail when a tier is empty

```bash
opencode-go-model-optimizer select --strict --format json
```

`--strict` still writes the output, but exits `3` if any tier has no model. Use it when a
missing pick should block a deployment instead of silently shipping an empty slot.

## Fail when the catalogue changes

`diff --fail-on-change` exits `2` when the catalogue, pricing, status, capability, privacy or tier
assignments changed. That is useful for a scheduled "tell me when something moved" job:

```bash
opencode-go-model-optimizer fetch --out before.json
opencode-go-model-optimizer fetch --out after.json
opencode-go-model-optimizer diff --old before.json --new after.json --fail-on-change
```

See [Snapshots & offline](snapshots.md) for the full diff report and JSON fields.

## Treat AA outages as neutral

Exit `4` means Pareto is temporarily unavailable because of a rate limit, local cooldown, AA
5xx, network error or timeout. The reason is printed to stderr. Treat `4` as neutral in CI and
retry later. Exit `1` means a real failure, such as a bad key or no benchmark data at all.

```bash
status=0
opencode-go-model-optimizer select --format json > picks.json || status=$?
if [ "$status" -eq 4 ]; then
  echo "::warning::AA is temporarily unavailable; keeping the last picks"
  exit 0
fi
exit "$status"
```

## Cache AA data between runs

The AA benchmark cache is written to
`$XDG_CACHE_HOME/opencode-go-model-optimizer/aa-benchmarks.json`. On GitHub Actions, cache that
path with a prefix that does not depend on source changes:

```yaml
- uses: actions/cache@v6
  with:
    path: ~/.cache/opencode-go-model-optimizer/aa-benchmarks.json
    key: aa-benchmarks-${{ github.run_id }}
    restore-keys: |
      aa-benchmarks-
```

Scheduled runs often want a live fetch; pull-request runs can accept a cache of any age:

```yaml
env:
  OPENCODE_GO_AA_CACHE_TTL: "inf"
```

## Full example

```yaml
name: Pick models

on:
  schedule:
    - cron: "0 7 * * *"
  workflow_dispatch:

jobs:
  select:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: astral-sh/setup-uv@v10.3.3

      - name: Restore AA cache
        uses: actions/cache@v6
        with:
          path: ~/.cache/opencode-go-model-optimizer/aa-benchmarks.json
          key: aa-benchmarks-${{ github.run_id }}
          restore-keys: |
            aa-benchmarks-

      - name: Select models
        id: models
        env:
          AA_API_KEY: ${{ secrets.AA_API_KEY }}
        run: |
          uvx opencode-go-model-optimizer select \
            --plan go \
            --top-n 3 \
            --format github-output \
            >> "$GITHUB_OUTPUT"

      - name: Use the heavy pick
        run: echo "Heavy model: ${{ steps.models.outputs.heavy }}"
```

## See also

- [Snapshots & offline](snapshots.md)
- [CLI reference](../reference/cli.md)
- [JSON output reference](../reference/outputs.md)
