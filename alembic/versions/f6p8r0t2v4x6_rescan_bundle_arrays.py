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

"""Read again the builds that declare a list of bundles (W571)

`declared_bundles` was filled at upload without the lists, and NULL is what
makes `packages.declared_bundles` read the build again. Restriction type 8 is
a bundle array; `declared_config` is `{"key": type}` as json.dumps writes it.

Revision ID: f6p8r0t2v4x6
Revises: e5o7q9s1u3w5
"""

from alembic import op

revision = "f6p8r0t2v4x6"
down_revision = "e5o7q9s1u3w5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE app_package_version SET declared_bundles = NULL WHERE declared_config LIKE '%: 8%'")


def downgrade() -> None:
    # The next read fills it again, for either version of the code.
    pass
