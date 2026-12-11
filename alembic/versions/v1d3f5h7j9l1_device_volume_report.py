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

"""Each audio stream's level, as the device reports it (W547, issue #22)

Revision ID: v1d3f5h7j9l1
Revises: t8a0c2e4g6i8
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "v1d3f5h7j9l1"
down_revision = "t8a0c2e4g6i8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("device", sa.Column("volume_report", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
                                      nullable=True))
    op.add_column("device", sa.Column("volume_reported_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("device", "volume_reported_at")
    op.drop_column("device", "volume_report")
