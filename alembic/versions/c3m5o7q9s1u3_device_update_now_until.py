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

"""Device: "Update now" holds until this time (W557, GitHub #26)

Revision ID: c3m5o7q9s1u3
Revises: b2l4n6p8r0t2
"""

from alembic import op
import sqlalchemy as sa

revision = "c3m5o7q9s1u3"
down_revision = "b2l4n6p8r0t2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("device", sa.Column("update_now_until", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("device", "update_now_until")
