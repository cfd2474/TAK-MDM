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
"""Device delivery fault: when and why ATLAS last failed a check-in (W550)

Revision ID: y9t5f3o7w1q4
Revises: x8s4e2n6v0p3
"""

from alembic import op
import sqlalchemy as sa

revision = "y9t5f3o7w1q4"
down_revision = "x8s4e2n6v0p3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("device", sa.Column("delivery_fault_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("device", sa.Column("delivery_fault", sa.String(200), nullable=True))


def downgrade() -> None:
    op.drop_column("device", "delivery_fault")
    op.drop_column("device", "delivery_fault_at")
