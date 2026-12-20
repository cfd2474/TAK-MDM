# Copyright 2026 TAK-Solutions LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Bulk device actions (W545, issues #24 and #25)

Revision ID: t9b1d3f5h7j9
Revises: s7z9f1h3j5l7
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "t9b1d3f5h7j9"
down_revision = "s7z9f1h3j5l7"
branch_labels = None
depends_on = None

_JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "bulk_action",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("params", _JSON, nullable=False),
        sa.Column("group_id", sa.Uuid(), sa.ForeignKey("device_group.id", ondelete="SET NULL"), nullable=True),
        sa.Column("group_name", sa.String(255), nullable=True),
        sa.Column("retry_of", sa.Uuid(), sa.ForeignKey("bulk_action.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index("ix_bulk_action_created_at", "bulk_action", ["created_at"])
    op.create_table(
        "bulk_action_item",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("bulk_action_id", sa.Uuid(), sa.ForeignKey("bulk_action.id", ondelete="CASCADE"), nullable=False),
        sa.Column("device_id", sa.Uuid(), sa.ForeignKey("device.id", ondelete="CASCADE"), nullable=False),
        sa.Column("command_id", sa.Uuid(), sa.ForeignKey("device_command.id", ondelete="SET NULL"), nullable=True),
        sa.Column("note", sa.String(255), nullable=True),
        sa.Column("skipped", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_bulk_action_item_bulk_action_id", "bulk_action_item", ["bulk_action_id"])
    op.create_index("ix_bulk_action_item_device_id", "bulk_action_item", ["device_id"])


def downgrade() -> None:
    op.drop_table("bulk_action_item")
    op.drop_table("bulk_action")
