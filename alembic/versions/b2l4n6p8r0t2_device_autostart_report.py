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
"""Device: what "Start after restart" last did per app (W556, GitHub #29)

Revision ID: b2l4n6p8r0t2
Revises: a1k3m5o7q9s1
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "b2l4n6p8r0t2"
down_revision = "a1k3m5o7q9s1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("device", sa.Column("autostart_report", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=True))


def downgrade() -> None:
    op.drop_column("device", "autostart_report")
