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

"""Device health: the latest report and a sample history (W532, issue #9)

Revision ID: q5x7d9f1h3j5
Revises: p4w6c8e0g2i4
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "q5x7d9f1h3j5"
down_revision = "p4w6c8e0g2i4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # JSONB on Postgres, as `JsonDict` (app/db/base.py) and system_report.
    op.add_column("device", sa.Column("health", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
                                      nullable=True))
    op.add_column("device", sa.Column("health_reported_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("device", sa.Column("health_sampled_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "device_health_sample",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True,
                  autoincrement=True),
        sa.Column("device_id", sa.Uuid(), sa.ForeignKey("device.id", ondelete="CASCADE"), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("battery_level", sa.Integer(), nullable=True),
        sa.Column("charging", sa.Boolean(), nullable=True),
        sa.Column("plug", sa.String(32), nullable=True),
        sa.Column("battery_health", sa.String(32), nullable=True),
        sa.Column("temperature_c", sa.Float(), nullable=True),
        sa.Column("rssi_dbm", sa.Integer(), nullable=True),
        sa.Column("signal_level", sa.Integer(), nullable=True),
        sa.Column("storage_free_bytes", sa.BigInteger(), nullable=True),
        sa.Column("memory_available_bytes", sa.BigInteger(), nullable=True),
        sa.Column("uptime_s", sa.BigInteger(), nullable=True),
        sa.Column("boot_count", sa.Integer(), nullable=True),
    )
    op.create_index("ix_device_health_sample_device_at", "device_health_sample", ["device_id", "at"])


def downgrade() -> None:
    op.drop_index("ix_device_health_sample_device_at", table_name="device_health_sample")
    op.drop_table("device_health_sample")
    op.drop_column("device", "health_sampled_at")
    op.drop_column("device", "health_reported_at")
    op.drop_column("device", "health")
