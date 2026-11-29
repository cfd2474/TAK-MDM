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

"""A new Play build goes to a test group first (W523 C2)

`app_package_version.staged_at` / `released_at` / `held`, and the test group and
its days on `play_update_schedule`.

Revision ID: n2u4a6c8e0g2
Revises: m1t3z5b7d9f1
"""

from alembic import op
import sqlalchemy as sa

revision = "n2u4a6c8e0g2"
down_revision = "m1t3z5b7d9f1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("app_package_version", sa.Column("staged_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("app_package_version", sa.Column("released_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("app_package_version",
                  sa.Column("held", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("play_update_schedule", sa.Column("test_group_id", sa.Uuid(), nullable=True))
    op.add_column("play_update_schedule", sa.Column("release_after_days", sa.Integer(), nullable=True))
    op.create_foreign_key("fk_play_update_schedule_test_group", "play_update_schedule", "device_group",
                          ["test_group_id"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    op.drop_constraint("fk_play_update_schedule_test_group", "play_update_schedule", type_="foreignkey")
    op.drop_column("play_update_schedule", "release_after_days")
    op.drop_column("play_update_schedule", "test_group_id")
    op.drop_column("app_package_version", "held")
    op.drop_column("app_package_version", "released_at")
    op.drop_column("app_package_version", "staged_at")
