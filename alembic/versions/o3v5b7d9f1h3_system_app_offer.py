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

"""What Google Play offers each model for its system apps (W524)

Revision ID: o3v5b7d9f1h3
Revises: n2u4a6c8e0g2
"""

from alembic import op
import sqlalchemy as sa

revision = "o3v5b7d9f1h3"
down_revision = "n2u4a6c8e0g2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "system_app_offer",
        sa.Column("model_key", sa.String(length=64), nullable=False),
        sa.Column("package_name", sa.String(length=255), nullable=False),
        sa.Column("version_code", sa.BigInteger(), nullable=True),
        sa.Column("version_name", sa.String(length=128), nullable=True),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("model_key", "package_name"),
    )


def downgrade() -> None:
    op.drop_table("system_app_offer")
