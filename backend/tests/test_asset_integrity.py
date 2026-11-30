import os
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.infrastructure.asset_models import (
    AssetMediaBinding,
    AssetVariant,
    AssetVariantVersion,
    AssetVersion,
    CharacterAssetVersionDetail,
    CharacterOutfit,
    CharacterOutfitVersion,
    CharacterState,
    CharacterStateOutfitLink,
    CharacterStateVersion,
)
from app.infrastructure.database import Database
from app.infrastructure.database_models import DEFAULT_ORGANIZATION_ID, Asset, MediaAsset, Project

pytestmark = pytest.mark.integration


def settings_for(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        database_url=os.environ["TEST_DATABASE_URL"],
        database_pool_size=4,
        media_root=str(tmp_path / "media"),
    )


async def expect_integrity_error(
    session_factory: async_sessionmaker[AsyncSession], row: object
) -> None:
    async with session_factory() as session:
        session.add(row)
        with pytest.raises(IntegrityError):
            await session.commit()


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="TEST_DATABASE_URL is not configured",
)
async def test_asset_version_scope_binding_and_continuity_constraints(
    tmp_path: Path,
) -> None:
    database = Database(settings_for(tmp_path))
    try:
        async with database.session_factory() as session:
            project_one = Project(
                organization_id=DEFAULT_ORGANIZATION_ID,
                name="资产完整性一",
            )
            project_two = Project(
                organization_id=DEFAULT_ORGANIZATION_ID,
                name="资产完整性二",
            )
            session.add_all([project_one, project_two])
            await session.flush()
            asset_one = Asset(
                organization_id=project_one.organization_id,
                project_id=project_one.id,
                asset_type="character",
                name="角色一",
                revision=1,
            )
            asset_two = Asset(
                organization_id=project_two.organization_id,
                project_id=project_two.id,
                asset_type="character",
                name="角色二",
                revision=1,
            )
            media_one = MediaAsset(
                organization_id=project_one.organization_id,
                project_id=project_one.id,
                storage_key=f"asset-integrity/{uuid4()}.png",
                original_filename="ref.png",
                display_name="参考图",
                media_kind="image",
                mime_type="image/png",
                size_bytes=4,
                sha256="f" * 64,
                description="",
                status="active",
            )
            session.add_all([asset_one, asset_two, media_one])
            await session.flush()
            version_one = AssetVersion(
                organization_id=project_one.organization_id,
                project_id=project_one.id,
                asset_id=asset_one.id,
                version_no=1,
                display_name="角色一",
                summary="",
                description="",
                alias_summary="",
                status="active",
                content_digest="1" * 64,
                basis_digest="2" * 64,
                created_by="integrity",
            )
            version_two = AssetVersion(
                organization_id=project_two.organization_id,
                project_id=project_two.id,
                asset_id=asset_two.id,
                version_no=1,
                display_name="角色二",
                summary="",
                description="",
                alias_summary="",
                status="active",
                content_digest="3" * 64,
                basis_digest="4" * 64,
                created_by="integrity",
            )
            session.add_all([version_one, version_two])
            await session.flush()
            asset_one.current_version_id = version_one.id
            session.add(
                CharacterAssetVersionDetail(
                    organization_id=project_one.organization_id,
                    project_id=project_one.id,
                    asset_version_id=version_one.id,
                    gender="",
                    age_description="",
                    personality="",
                    appearance="",
                    background="",
                    role="",
                )
            )
            variant = AssetVariant(
                organization_id=project_one.organization_id,
                project_id=project_one.id,
                asset_id=asset_one.id,
                variant_type="COSTUME",
                name="造型",
                status="DRAFT",
                revision=1,
            )
            session.add(variant)
            await session.flush()
            variant_version = AssetVariantVersion(
                organization_id=project_one.organization_id,
                project_id=project_one.id,
                variant_id=variant.id,
                asset_id=asset_one.id,
                version_no=1,
                display_name="造型",
                description="",
                attributes={},
                attributes_schema_version=1,
                source_asset_version_id=version_one.id,
                content_digest="5" * 64,
                basis_digest="6" * 64,
                created_by="integrity",
            )
            state_one = CharacterState(
                organization_id=project_one.organization_id,
                project_id=project_one.id,
                character_asset_id=asset_one.id,
                name="状态一",
                status="DRAFT",
                revision=1,
            )
            state_two = CharacterState(
                organization_id=project_two.organization_id,
                project_id=project_two.id,
                character_asset_id=asset_two.id,
                name="状态二",
                status="DRAFT",
                revision=1,
            )
            outfit_one = CharacterOutfit(
                organization_id=project_one.organization_id,
                project_id=project_one.id,
                character_asset_id=asset_one.id,
                name="服装一",
                status="DRAFT",
                revision=1,
            )
            outfit_two = CharacterOutfit(
                organization_id=project_two.organization_id,
                project_id=project_two.id,
                character_asset_id=asset_two.id,
                name="服装二",
                status="DRAFT",
                revision=1,
            )
            session.add_all([variant_version, state_one, state_two, outfit_one, outfit_two])
            await session.flush()
            state_version_one = CharacterStateVersion(
                organization_id=project_one.organization_id,
                project_id=project_one.id,
                state_id=state_one.id,
                character_asset_id=asset_one.id,
                version_no=1,
                age_description="",
                injury_state="",
                emotion_state="",
                knowledge_state="",
                physical_state="",
                reason="",
                content_digest="7" * 64,
                basis_digest="7" * 64,
                created_by="integrity",
            )
            state_version_two = CharacterStateVersion(
                organization_id=project_two.organization_id,
                project_id=project_two.id,
                state_id=state_two.id,
                character_asset_id=asset_two.id,
                version_no=1,
                age_description="",
                injury_state="",
                emotion_state="",
                knowledge_state="",
                physical_state="",
                reason="",
                content_digest="8" * 64,
                basis_digest="8" * 64,
                created_by="integrity",
            )
            outfit_version_one = CharacterOutfitVersion(
                organization_id=project_one.organization_id,
                project_id=project_one.id,
                outfit_id=outfit_one.id,
                character_asset_id=asset_one.id,
                version_no=1,
                display_name="服装一",
                description="",
                asset_variant_version_id=variant_version.id,
                content_digest="9" * 64,
                basis_digest="9" * 64,
                created_by="integrity",
            )
            outfit_version_two = CharacterOutfitVersion(
                organization_id=project_two.organization_id,
                project_id=project_two.id,
                outfit_id=outfit_two.id,
                character_asset_id=asset_two.id,
                version_no=1,
                display_name="服装二",
                description="",
                content_digest="a" * 64,
                basis_digest="a" * 64,
                created_by="integrity",
            )
            session.add_all(
                [
                    state_version_one,
                    state_version_two,
                    outfit_version_one,
                    outfit_version_two,
                ]
            )
            await session.commit()

            asset_one_id = asset_one.id
            project_one_id = project_one.id
            version_one_id = version_one.id
            version_two_id = version_two.id
            media_one_id = media_one.id
            state_version_one_id = state_version_one.id
            outfit_version_two_id = outfit_version_two.id

        await expect_integrity_error(
            database.session_factory,
            AssetMediaBinding(
                organization_id=DEFAULT_ORGANIZATION_ID,
                project_id=project_one_id,
                asset_version_id=version_one_id,
                asset_variant_version_id=variant_version.id,
                media_id=media_one_id,
                role="REFERENCE",
                ordinal=0,
            ),
        )
        await expect_integrity_error(
            database.session_factory,
            AssetMediaBinding(
                organization_id=DEFAULT_ORGANIZATION_ID,
                project_id=project_one_id,
                media_id=media_one_id,
                role="REFERENCE",
                ordinal=0,
            ),
        )
        await expect_integrity_error(
            database.session_factory,
            CharacterStateOutfitLink(
                organization_id=DEFAULT_ORGANIZATION_ID,
                project_id=project_one_id,
                character_asset_id=asset_one_id,
                character_state_version_id=state_version_one_id,
                character_outfit_version_id=outfit_version_two_id,
                role="PRIMARY",
                ordinal=0,
            ),
        )
        await expect_integrity_error(
            database.session_factory,
            AssetVariantVersion(
                organization_id=DEFAULT_ORGANIZATION_ID,
                project_id=project_one_id,
                variant_id=variant.id,
                asset_id=asset_one_id,
                version_no=2,
                display_name="错误来源",
                description="",
                attributes={},
                attributes_schema_version=1,
                source_asset_version_id=version_two_id,
                content_digest="b" * 64,
                basis_digest="c" * 64,
                created_by="integrity",
            ),
        )

        async with database.session_factory() as session:
            asset_one = await session.get(Asset, asset_one_id)
            assert asset_one is not None
            asset_one.current_version_id = version_two_id
            session.add(asset_one)
            with pytest.raises(IntegrityError):
                await session.commit()

        async with database.session_factory() as session:
            with pytest.raises(IntegrityError):
                await session.execute(delete(AssetVersion).where(AssetVersion.id == version_one_id))
                await session.commit()

        for model in (
            AssetVersion,
            AssetVariantVersion,
            CharacterStateVersion,
            CharacterOutfitVersion,
        ):
            assert "current" not in model.__table__.columns
            assert "is_current" not in model.__table__.columns
    finally:
        await database.dispose()
