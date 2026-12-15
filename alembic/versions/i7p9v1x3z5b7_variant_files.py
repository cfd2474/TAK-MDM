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

"""Each model's own copy of a part of a build (W519 C5)

Google Play gave the Tab S10 FE and the BLU View 3 Facebook 707615136, same
signer, with different base APKs. `app_package_variant_file` keeps the second
model's differing files beside the build's own; `model_build.files` lists the
exact file digests each model gets.

Revision ID: i7p9v1x3z5b7
Revises: h6n8t0v2x4z6
"""

from alembic import op
import sqlalchemy as sa

revision = "i7p9v1x3z5b7"
down_revision = "h6n8t0v2x4z6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "app_package_variant_file",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(length=8), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("split_name", sa.String(length=128), nullable=True),
        sa.Column("artifact_sha256", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["version_id"], ["app_package_version.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["artifact_sha256"], ["artifact.sha256"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_app_package_variant_file_version_id", "app_package_variant_file", ["version_id"])
    op.create_index("ix_app_package_variant_file_artifact_sha256", "app_package_variant_file",
                    ["artifact_sha256"])
    op.add_column("model_build", sa.Column("files", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("model_build", "files")
    op.drop_index("ix_app_package_variant_file_artifact_sha256", table_name="app_package_variant_file")
    op.drop_index("ix_app_package_variant_file_version_id", table_name="app_package_variant_file")
    op.drop_table("app_package_variant_file")
