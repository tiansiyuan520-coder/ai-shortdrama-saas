import pytest

from app.domain.version_contract import (
    basis_digest,
    canonical_json,
    content_digest,
    version_contract,
)


def test_canonical_digest_is_independent_of_mapping_order() -> None:
    left = {"z": [3, 2, 1], "a": {"beta": True, "alpha": None}}
    right = {"a": {"alpha": None, "beta": True}, "z": [3, 2, 1]}

    assert canonical_json(left) == canonical_json(right)
    assert content_digest(left) == content_digest(right)


def test_canonical_digest_changes_with_content_and_handles_unicode() -> None:
    assert content_digest({"text": "雨夜"}) != content_digest({"text": "雨夜 "})
    assert len(content_digest({"text": "雨夜"})) == 64


def test_canonical_digest_rejects_nan() -> None:
    with pytest.raises(ValueError):
        canonical_json({"value": float("nan")})


def test_basis_digest_is_order_independent_and_role_sensitive() -> None:
    inputs = [
        {"source_type": "SCRIPT", "source_id": "b", "source_version_id": "2", "role": "script"},
        {"source_type": "ASSET", "source_id": "a", "source_version_id": "1", "role": "character"},
    ]
    assert basis_digest(inputs) == basis_digest(reversed(inputs))
    changed = [dict(item) for item in inputs]
    changed[0]["role"] = "outline"
    assert basis_digest(inputs) != basis_digest(changed)


def test_version_contract_forbids_current_boolean_on_versions() -> None:
    contract = version_contract()
    assert "current_version_id" in contract["stable_parent_fields"]
    assert "current" in contract["forbidden_version_fields"]
    assert "is_current" in contract["forbidden_version_fields"]
