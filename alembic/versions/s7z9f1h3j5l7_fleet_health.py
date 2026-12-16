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

"""Fleet health facts on the device (W534, issue #9)

Revision ID: s7z9f1h3j5l7
Revises: r6y8e0g2i4k6
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "s7z9f1h3j5l7"
down_revision = "r6y8e0g2i4k6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("device", sa.Column("fleet_health", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
                                      nullable=True))


def downgrade() -> None:
    op.drop_column("device", "fleet_health")
