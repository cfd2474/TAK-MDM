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
"""Signed check-in envelope: protocol version and issued-state fingerprint (W549)

Revision ID: x8s4e2n6v0p3
Revises: w2e4g6i8k0m2
"""

from alembic import op
import sqlalchemy as sa

revision = "x8s4e2n6v0p3"
down_revision = "w2e4g6i8k0m2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("device", sa.Column("protocol_version", sa.Integer(), nullable=True))
    op.add_column("device", sa.Column("issued_state_sha256", sa.String(64), nullable=True))


def downgrade() -> None:
    op.drop_column("device", "issued_state_sha256")
    op.drop_column("device", "protocol_version")
