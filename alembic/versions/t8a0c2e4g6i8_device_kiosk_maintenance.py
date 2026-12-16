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

"""Kiosk maintenance end, as the device reports it (W544, issue #21)

Revision ID: t8a0c2e4g6i8
Revises: u0c2e4g6i8k0
"""

from alembic import op
import sqlalchemy as sa

revision = "t8a0c2e4g6i8"
down_revision = "u0c2e4g6i8k0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("device", sa.Column("kiosk_maintenance_until", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("device", "kiosk_maintenance_until")
