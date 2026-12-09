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
"""The device's sound mode and Do Not Disturb state (W548, issue #22)

Revision ID: w2e4g6i8k0m2
Revises: v1d3f5h7j9l1
"""

from alembic import op
import sqlalchemy as sa

revision = "w2e4g6i8k0m2"
down_revision = "v1d3f5h7j9l1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("device", sa.Column("sound_mode", sa.String(16), nullable=True))
    op.add_column("device", sa.Column("dnd_state", sa.String(16), nullable=True))


def downgrade() -> None:
    op.drop_column("device", "dnd_state")
    op.drop_column("device", "sound_mode")
