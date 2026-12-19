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
"""Device: when "Return to kiosk" was last tapped on the device (W554, GitHub #28)

Revision ID: a1k3m5o7q9s1
Revises: y9t5f3o7w1q4
"""

from alembic import op
import sqlalchemy as sa

revision = "a1k3m5o7q9s1"
down_revision = "y9t5f3o7w1q4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("device", sa.Column("kiosk_returned_on_device_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("device", "kiosk_returned_on_device_at")
