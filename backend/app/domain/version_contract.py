from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from hashlib import sha256
from typing import Any


def canonical_json(value: Any) -> str:
    """Serialize supported JSON values deterministically for digests."""

    return json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def content_digest(value: Any) -> str:
    return sha256(canonical_json(value).encode("utf-8")).hexdigest()


def basis_digest(inputs: Iterable[Mapping[str, object]]) -> str:
    normalized = sorted(
        (dict(item) for item in inputs),
        key=lambda item: (
            str(item.get("source_type", "")),
            str(item.get("source_id", "")),
            str(item.get("source_version_id", "")),
            str(item.get("role", "")),
        ),
    )
    return content_digest(normalized)


def version_contract() -> dict[str, object]:
    """Return the stable wire contract expected by future version tables."""

    return {
        "stable_parent_fields": ["id", "revision", "status", "current_version_id"],
        "version_fields": [
            "stable_parent_id",
            "version_no",
            "content_digest",
            "basis_digest",
            "created_at",
        ],
        "forbidden_version_fields": ["current", "is_current", "status", "review_decision"],
        "current_semantics": "nullable pointer to an immutable version owned by the same parent",
    }
