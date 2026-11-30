"""Allow Agent business links for MotionComicSequence.

Revision ID: 20261130_0020
Revises: 20261130_0019
Create Date: 2026-11-30 14:05:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261130_0020"
down_revision: str | None = "20261130_0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OLD_TYPES = (
    "target_type IN ('SCRIPT', 'EPISODE', 'SCENE', 'SHOT', 'STORYBOARD', "
    "'ASSET', 'PROMPT', 'ARTIFACT', 'PRODUCTION_TASK', 'VERSION_LOCK', "
    "'REVIEW_DECISION', 'MOTION_PANEL', 'ANIME_DESIGN', "
    "'ANIME_MODEL_SHEET', 'ANIME_STYLE_BIBLE', 'CANVAS_NODE')"
)
_NEW_TYPES = (
    "target_type IN ('SCRIPT', 'EPISODE', 'SCENE', 'SHOT', 'STORYBOARD', "
    "'ASSET', 'PROMPT', 'ARTIFACT', 'PRODUCTION_TASK', 'VERSION_LOCK', "
    "'REVIEW_DECISION', 'MOTION_PANEL', 'MOTION_SEQUENCE', 'ANIME_DESIGN', "
    "'ANIME_MODEL_SHEET', 'ANIME_STYLE_BIBLE', 'CANVAS_NODE')"
)


def upgrade() -> None:
    op.drop_constraint(
        "ck_agent_invocation_business_links_type",
        "agent_invocation_business_links",
        type_="check",
    )
    op.create_check_constraint(
        "ck_agent_invocation_business_links_type",
        "agent_invocation_business_links",
        _NEW_TYPES,
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_agent_invocation_business_links_type",
        "agent_invocation_business_links",
        type_="check",
    )
    op.create_check_constraint(
        "ck_agent_invocation_business_links_type",
        "agent_invocation_business_links",
        _OLD_TYPES,
    )
