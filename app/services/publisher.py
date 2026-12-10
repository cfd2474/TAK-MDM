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

"""Is a build signed by this app's publisher? (W520)

The library refuses a build of an app signed by another key: Android would
refuse it as an update, and a changed signer is how a substituted binary looks.
Before W520 "another key" meant "not the one key stored for the app".

Now two keys are one publisher when a **verified** key-rotation lineage proves
it (`app.artifacts.signing_lineage`): the new build's signer is a key the app's
verified lineage already contains, or the new build's verified lineage contains
the app's stored signer. Google Play services is the case that asked for it: the
BLU View 3 is served `7ce83c1b…`, the library holds `5f239127…`, and Google's
own signature proves `f0fd6c5b… → 7ce83c1b… → 5f239127…`.

⚠️ **Never wider than proven.** A key outside every verified lineage is refused
exactly as before, with the same message. A lineage that failed verification
never reaches here (it reads as no lineage).
"""

from __future__ import annotations

import json
import logging

from app.db.models import AppPackage

logger = logging.getLogger(__name__)


def recorded(package: AppPackage) -> list[str]:
    """The verified lineage digests remembered for the app, oldest first."""
    try:
        value = json.loads(package.signer_lineage) if package.signer_lineage else []
    except ValueError:
        return []
    return [str(d) for d in value] if isinstance(value, list) else []


def known(package: AppPackage) -> set[str]:
    """Every key proven to be this app's publisher's."""
    keys = set(recorded(package))
    if package.signature_sha256:
        keys.add(package.signature_sha256)
    return keys


def same_publisher(package: AppPackage, signer: str | None, lineage: tuple[str, ...] = ()) -> bool:
    """True when a build signed by `signer` (with this verified `lineage`) is the app's publisher's."""
    if not package.signature_sha256 or not signer:
        return True  # nothing stored, or nothing to compare: the caller decides
    if signer in known(package):
        return True
    return package.signature_sha256 in lineage


def remember(package: AppPackage, lineage: tuple[str, ...]) -> None:
    """Add a verified lineage to the app's known keys."""
    if not lineage:
        return
    merged = recorded(package)
    for digest in lineage:
        if digest not in merged:
            merged.append(digest)
    package.signer_lineage = json.dumps(merged)


def backfill(package: AppPackage, storage) -> None:
    """Read the lineage of an app stored before W520, once, from its newest build.

    Best effort: a missing or unreadable file leaves the app with its one stored
    key, as before, and records that it was looked at (`[]`), so a large base
    APK is read only once.
    """
    if package.signer_lineage is not None or storage is None or not package.versions:
        return
    from app.artifacts.apk import _extract_signing_block
    from app.artifacts.signing_lineage import accepted_signers

    newest = max(package.versions, key=lambda v: v.version_code)
    base = next((f for f in newest.files if f.role.value == "base"), None)
    lineage: tuple[str, ...] = ()
    if base is not None:
        try:
            data = b"".join(storage.read_all(base.artifact_sha256))
            lineage = accepted_signers(_extract_signing_block(data))
        except Exception:  # noqa: BLE001 - best effort, see above
            logger.warning("signer lineage of %s could not be read", package.package_name, exc_info=True)
    package.signer_lineage = json.dumps(list(lineage))
