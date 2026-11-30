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

"""The keys proven to be an app's publisher's (W520)

`app_package.signer_lineage`: JSON list of signing-certificate digests from the
verified key-rotation lineages of the app's builds. NULL = not read yet (filled
from the newest build the first time a build of the app arrives).

Revision ID: k9r1x3z5b7d9
Revises: j8q0w2y4a6c8
"""

from alembic import op
import sqlalchemy as sa

revision = "k9r1x3z5b7d9"
down_revision = "j8q0w2y4a6c8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("app_package", sa.Column("signer_lineage", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("app_package", "signer_lineage")
