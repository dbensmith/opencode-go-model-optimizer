"""Optional metadata enrichment from models.dev."""

from typing import Any

import httpx

from opencode_go_model_optimizer.constants import PROVIDER_ID
from opencode_go_model_optimizer.ingest.docs import norm_name
from opencode_go_model_optimizer.ingest.http import get_json
from opencode_go_model_optimizer.numbers import positive_int

MODELS_DEV_URL = "https://models.dev/api.json"
MODELS_DEV_PROVIDER = PROVIDER_ID


def _extract_metadata(entry: dict[str, Any]) -> dict[str, Any]:
    """Extract the metadata fields this optimizer can backfill from a models.dev entry."""
    metadata: dict[str, Any] = {}
    release_date = entry.get("release_date")
    if release_date:
        metadata["release_date"] = str(release_date)

    limit = entry.get("limit")
    if isinstance(limit, dict):
        context = limit.get("context")
        output = limit.get("output")
        parsed_context = positive_int(context) if isinstance(context, (int, float)) else 0
        if parsed_context > 0:
            metadata["context"] = parsed_context
        parsed_output = positive_int(output) if isinstance(output, (int, float)) else 0
        if parsed_output > 0:
            metadata["output"] = parsed_output
    return metadata


def _register(result: dict[str, dict[str, Any]], key: str, metadata: dict[str, Any]) -> None:
    """Register metadata under its normalized key without overwriting earlier entries."""
    normalized = norm_name(key)
    if normalized and normalized not in result:
        result[normalized] = metadata


def parse_models_dev(data: Any) -> dict[str, dict[str, Any]]:
    """Flatten the `opencode-go` provider of a models.dev payload into normalized-key lookups.

    Other providers are ignored so same-named models cannot shadow opencode-go entries.
    """
    result: dict[str, dict[str, Any]] = {}
    if not isinstance(data, dict):
        return result

    provider = data.get(MODELS_DEV_PROVIDER)
    entries = provider.get("models") if isinstance(provider, dict) else None
    if not isinstance(entries, dict):
        return result
    for model_id, entry in entries.items():
        if not isinstance(entry, dict):
            continue
        metadata = _extract_metadata(entry)
        if not metadata:
            continue
        _register(result, str(model_id), metadata)
        name = entry.get("name")
        if name:
            _register(result, str(name), metadata)

    return result


def fetch_models_dev(
    client: httpx.Client | None = None,
    url: str = MODELS_DEV_URL,
) -> dict[str, dict[str, Any]]:
    """Fetch models.dev metadata, returning {} on any network or payload error."""
    try:
        return parse_models_dev(get_json(client, url))
    except httpx.HTTPError, ValueError:
        return {}
