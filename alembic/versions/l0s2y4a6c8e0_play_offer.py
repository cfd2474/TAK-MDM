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

"""What Google Play offered each model, check after check (W522)

Revision ID: l0s2y4a6c8e0
Revises: k9r1x3z5b7d9
"""

from alembic import op
import sqlalchemy as sa

revision = "l0s2y4a6c8e0"
down_revision = "k9r1x3z5b7d9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "play_offer",
        sa.Column("package_name", sa.String(length=255), nullable=False),
        sa.Column("model_key", sa.String(length=64), nullable=False),
        sa.Column("version_code", sa.BigInteger(), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("times", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("package_name", "model_key"),
    )


def downgrade() -> None:
    op.drop_table("play_offer")
