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

"""Fetch a Google Play build for a model that has none of its own (W521).

A device gets only a build Play served to its own model (`model_builds.for_device`).
When its policy needs a Play app and its model has no build of it (a newly
enrolled model, or one that enrolled after the last fleet download), the app
waits, and this downloads it as that model:

- **which apps**: the device's required apps that resolve to "Waiting for a
  Google Play build", and only for a model with a captured Play profile (the
  only way to download as it);
- **into which fleet download**: the one the policy pins (its fetch id), so the
  pin resolves to the new build as a sibling; a new one for "Always the newest";
- **when**: on the 5-minute background tick, and soon after a check-in that
  reported a Play profile (`wake`);
- **one run at a time**, shown in Apps › Google Play › Play updates as a run of
  kind "model". While another run goes, this waits for the next tick.

⚠️ **One try per app and model per day.** A model Play offers no build of, or a
download that fails, is recorded in that run's rows; asking again every five
minutes would only repeat it. The device page keeps saying why it waits.
"""

from __future__ import annotations

import logging
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    AppPackage,
    AppPackageFile,
    AppPackageVersion,
    Device,
    EnrollmentState,
    PlayDeviceProfile,
    PlayUpdateItem,
    PlayUpdateRun,
)
from app.services import build_compat, model_builds, play_profiles

logger = logging.getLogger(__name__)

#: How long a failed or not-offered app and model is left alone.
RETRY_AFTER = timedelta(days=1)

_wake = threading.Event()


def wake() -> None:
    """Ask the background tick to look now (a check-in reported a Play profile)."""
    _wake.set()


def wait(seconds: float) -> None:
    """The background tick's sleep, cut short by `wake`."""
    _wake.wait(seconds)
    _wake.clear()


@dataclass
class Need:
    """One Play app some models need a build of."""

    package_name: str
    label: str
    #: The pinned build's fleet download, or None for a new one.
    fetch_id: uuid.UUID | None
    models: dict[str, str] = field(default_factory=dict)


def _pinned_fetch(session: Session, package_name: str, values: dict) -> uuid.UUID | None:
    """The fleet download of a build of `package_name` the policy pins, if any."""
    shas = build_compat.pinned_builds(values)
    if not shas:
        return None
    versions = session.scalars(
        select(AppPackageVersion)
        .join(AppPackageFile, AppPackageFile.version_id == AppPackageVersion.id)
        .join(AppPackage, AppPackage.id == AppPackageVersion.package_id)
        .where(AppPackage.package_name == package_name, AppPackageFile.artifact_sha256.in_(shas))
    ).all()
    for version in versions:
        for row in model_builds.served_to(session, version):
            if row.fetch_id is not None:
                return row.fetch_id
    return None


def missing(session: Session, device: Device) -> list[tuple[str, str, uuid.UUID | None]]:
    """`(package, label, fetch id)` for each app this device waits for a Play build of."""
    from app.services import effective_policy as eff

    if not device.model:
        return []
    values = eff.compute(session, device).values
    out = []
    for entry in eff.resolve_required_apps(session, values, device):
        reason = entry.get("reason") or ""
        if entry.get("available") or not reason.startswith("Waiting for a Google Play build"):
            continue
        name = entry["package_name"]
        package = session.scalar(select(AppPackage).where(AppPackage.package_name == name))
        out.append((name, (package.label if package else None) or name, _pinned_fetch(session, name, values)))
    return out


def _tried_recently(session: Session, now: datetime) -> set[tuple[str, str]]:
    """`(package, model_key)` pairs a run tried in the last `RETRY_AFTER`."""
    rows = session.execute(
        select(PlayUpdateItem.package_name, PlayUpdateItem.model_key)
        .join(PlayUpdateRun, PlayUpdateRun.id == PlayUpdateItem.run_id)
        .where(PlayUpdateRun.started_at >= now - RETRY_AFTER,
               PlayUpdateItem.status.in_(("failed", "not_offered")))
    )
    return {(p, m) for p, m in rows}


def due(session: Session, now: datetime | None = None) -> list[Need]:
    """What to fetch now: each waiting app, with the profiled models that need it."""
    now = now or datetime.now(timezone.utc)
    profiled = {row.model_key: row.model for row in session.scalars(select(PlayDeviceProfile))}
    tried = _tried_recently(session, now)
    needs: dict[tuple[str, uuid.UUID | None], Need] = {}
    seen_models: set[tuple[str, str]] = set()
    devices = session.scalars(select(Device).where(Device.enrollment_state == EnrollmentState.ENROLLED))
    for device in devices:
        key = play_profiles.model_key(device.model or "")
        if key not in profiled or key == play_profiles.FLAGSHIP_KEY:
            continue
        for name, label, fetch_id in missing(session, device):
            if (name, key) in tried or (name, key) in seen_models:
                continue
            seen_models.add((name, key))
            need = needs.setdefault((name, fetch_id), Need(name, label, fetch_id))
            need.models[key] = profiled[key]
    return list(needs.values())
