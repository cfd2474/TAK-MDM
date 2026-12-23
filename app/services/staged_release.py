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

"""A new Play build goes to a test group first (W523, issue #16).

Operator decision: "Group first, then auto release": one test group, chosen in
Admin › Google Play. Its devices get a new build at once; everyone else after N
days (default 3). **Release now** and **Hold** act on one build.

What is staged, and only that:

- a build **Update All** adds (pressed or on its schedule), or a TAKWERX
  update check imports automatically (W568), as a **newer** build of an app
  the library already had, while a test group is set;
- for devices on **"Always the newest build"**. A pin names its build; an upload,
  a single download and a new model's own build (W521) were chosen or needed.

A device outside the test group keeps the newest build that is released to it,
which is the build it had. With no test group set, nothing is staged.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AppPackageVersion, Device, DeviceGroup, device_group_member
from app.services import update_now

#: The days a staged build waits, when none is set.
DEFAULT_DAYS = 3


def settings(session: Session) -> tuple[DeviceGroup | None, int]:
    """The test group (None: staging off) and the days a build waits."""
    from app.services import play_schedule

    row = play_schedule.get(session)
    group = session.get(DeviceGroup, row.test_group_id) if row.test_group_id else None
    return group, row.release_after_days or DEFAULT_DAYS


def mark(session: Session, version: AppPackageVersion, now: datetime) -> bool:
    """Stage a build Update All just added, when a test group is set. True if staged."""
    group, _days = settings(session)
    if group is None or version.staged_at is not None:
        return False
    others = [v for v in version.package.versions if v.id != version.id] if version.package else []
    if not others:
        return False  # the first build of an app: nothing else to keep devices on
    version.staged_at = now
    session.flush()
    return True


def _in_group(session: Session, device: Device | None, group: DeviceGroup | None) -> bool:
    if device is None or group is None:
        return False
    return session.scalar(
        select(device_group_member.c.device_id).where(
            device_group_member.c.device_id == device.id, device_group_member.c.group_id == group.id)
    ) is not None


def released_for(session: Session, version: AppPackageVersion, device: Device | None,
                 now: datetime | None = None) -> bool:
    """True when this device may get `version` by "Always the newest build"."""
    if version.staged_at is None or version.released_at is not None:
        return True
    group, days = settings(session)
    if _in_group(session, device, group):
        return True
    if version.held:
        return False
    now = now or datetime.now(timezone.utc)
    # W557: "Update now" skips the waiting days for this one device; never a
    # hold, which is the operator stopping the rollout on purpose.
    if update_now.active(device, now):
        return True
    return now >= _aware(version.staged_at) + timedelta(days=days)


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def release(version: AppPackageVersion, now: datetime) -> None:
    """Release now: every device on "Always the newest build" may get it."""
    version.released_at, version.held = now, False


def hold(version: AppPackageVersion, held: bool = True) -> None:
    """Hold (or resume): only the test group gets it while held."""
    version.held = held


def release_due(session: Session, now: datetime) -> list[AppPackageVersion]:
    """Release every staged build whose days are up and that is not held.

    ⚠️ **Needed for the release to reach anyone.** A device's desired state is
    cached and rebuilt when something changes; time passing changes nothing. The
    background tick calls this, and re-evaluates every device when it released one.
    """
    _group, days = settings(session)
    due = []
    rows = session.scalars(select(AppPackageVersion).where(
        AppPackageVersion.staged_at.is_not(None), AppPackageVersion.released_at.is_(None),
        AppPackageVersion.held.is_(False)))
    for version in rows:
        until = _aware(version.staged_at) + timedelta(days=days)
        if now >= until:
            version.released_at = until
            due.append(version)
    if due:
        session.flush()
    return due


def status(session: Session, version: AppPackageVersion, now: datetime | None = None) -> dict | None:
    """How the library shows a staged build; None for a build that was never staged."""
    if version.staged_at is None:
        return None
    if version.released_at is not None:
        return {"state": "released", "text": "Released to everyone"}
    _group, days = settings(session)
    until = _aware(version.staged_at) + timedelta(days=days)
    now = now or datetime.now(timezone.utc)
    if version.held:
        return {"state": "held", "text": "Held: test group only", "until": until}
    if now >= until:
        return {"state": "released", "text": "Released to everyone", "until": until}
    return {"state": "testing", "text": "Testing", "until": until}


def statuses(session: Session, now: datetime | None = None) -> dict:
    """`{version_id: status}` for every staged build, for the library page."""
    rows = session.scalars(select(AppPackageVersion).where(AppPackageVersion.staged_at.is_not(None)))
    return {v.id: status(session, v, now) for v in rows}
