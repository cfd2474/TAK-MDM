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

"""A device group that holds every device, with exclusions (W546, issue #23)

Revision ID: u0c2e4g6i8k0
Revises: t9b1d3f5h7j9
"""

from alembic import op
import sqlalchemy as sa

revision = "u0c2e4g6i8k0"
down_revision = "t9b1d3f5h7j9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("device_group", sa.Column("membership", sa.String(16), nullable=False,
                                            server_default="manual"))
    op.create_table(
        "device_group_exclusion",
        sa.Column("group_id", sa.Uuid(), sa.ForeignKey("device_group.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("device_id", sa.Uuid(), sa.ForeignKey("device.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(128), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("device_group_exclusion")
    op.drop_column("device_group", "membership")
