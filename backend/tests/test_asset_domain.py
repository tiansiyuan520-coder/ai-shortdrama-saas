from uuid import UUID

from app.application.asset_versions import (
    MediaSnapshotItem,
    _asset_content_digest,
    normalize_alias,
    normalize_locale,
)


def test_alias_normalization_is_nfc_trim_casefold_and_locale_stable() -> None:
    assert normalize_alias("  ALICE  ") == "alice"
    assert normalize_alias("Cafe\u0301") == "café"
    assert normalize_locale(" ZH-CN ") == "zh-cn"


def test_asset_digest_covers_media_identity_order_role_and_sha256() -> None:
    common = {
        "display_name": "角色",
        "summary": "",
        "description": "",
        "alias_summary": "",
        "status": "active",
    }
    detail = {
        "gender": "",
        "age_description": "",
        "personality": "",
        "appearance": "",
        "background": "",
        "role": "",
    }
    media_a = MediaSnapshotItem(
        media_id=UUID(int=1),
        role="REFERENCE",
        ordinal=0,
        sha256="a" * 64,
    )
    media_b = MediaSnapshotItem(
        media_id=UUID(int=2),
        role="MODEL_SHEET",
        ordinal=1,
        sha256="b" * 64,
    )
    none = _asset_content_digest(
        common=common,
        asset_type="character",
        detail=detail,
        media=[],
    )
    one = _asset_content_digest(
        common=common,
        asset_type="character",
        detail=detail,
        media=[media_a],
    )
    two = _asset_content_digest(
        common=common,
        asset_type="character",
        detail=detail,
        media=[media_a, media_b],
    )
    changed_order = _asset_content_digest(
        common=common,
        asset_type="character",
        detail=detail,
        media=[
            MediaSnapshotItem(
                media_id=media_a.media_id,
                role=media_a.role,
                ordinal=1,
                sha256=media_a.sha256,
            ),
            MediaSnapshotItem(
                media_id=media_b.media_id,
                role=media_b.role,
                ordinal=0,
                sha256=media_b.sha256,
            ),
        ],
    )
    assert len({none, one, two, changed_order}) == 4
