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

"""A device group that holds every device, except those excluded (W546, #23).

Membership stays *materialised* in `device_group_member`: the resolver, the
admin scope, assignments and the API all read that table and need no change.
This module is the one place that keeps it true for an automatic group:

- a new device joins every automatic group (`before_flush`, whatever created it:
  enrolment, CSV staging, anything later);
- making a group automatic adds every device not excluded;
- the membership form, or the API, on an automatic group sets exclusions;
- `repair` at start-up puts back anything that drifted.

Every change invalidates the effective policy of the devices it moved.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from sqlalchemy import delete, event, select
from sqlalchemy.orm import Session

from app.db.models import Device, DeviceGroup, DeviceGroupExclusion

MANUAL = "manual"
AUTOMATIC = "all_devices"
KINDS = (MANUAL, AUTOMATIC)


def is_automatic(group: DeviceGroup) -> bool:
    return group.membership == AUTOMATIC


def excluded_ids(session: Session, group: DeviceGroup) -> set[uuid.UUID]:
    return set(session.scalars(
        select(DeviceGroupExclusion.device_id).where(DeviceGroupExclusion.group_id == group.id)))


def exclusions_by_group(session: Session, device_id: uuid.UUID) -> list[DeviceGroup]:
    """The automatic groups a device is kept out of (for its page)."""
    return list(session.scalars(
        select(DeviceGroup).join(DeviceGroupExclusion, DeviceGroupExclusion.group_id == DeviceGroup.id)
        .where(DeviceGroupExclusion.device_id == device_id).order_by(DeviceGroup.name)))


def _set_members(session: Session, group: DeviceGroup, wanted: set[uuid.UUID]) -> set[uuid.UUID]:
    """Make the group hold exactly `wanted`; returns the devices that moved."""
    from app.services import effective_policy as eff

    current = {d.id for d in group.devices}
    if current == wanted:
        return set()
    group.devices = list(session.scalars(select(Device).where(Device.id.in_(wanted)))) if wanted else []
    session.flush()
    moved = current ^ wanted
    eff.invalidate(session, moved)
    return moved


def sync(session: Session, group: DeviceGroup) -> set[uuid.UUID]:
    """An automatic group holds every device not excluded."""
    if not is_automatic(group):
        return set()
    every = set(session.scalars(select(Device.id)))
    return _set_members(session, group, every - excluded_ids(session, group))


def set_kind(session: Session, group: DeviceGroup, kind: str) -> set[uuid.UUID]:
    """Switch a group's membership type.

    To automatic: every device not excluded joins. Back to manual: the members
    it has now stay, as ordinary members, and its exclusions are forgotten.
    """
    if kind not in KINDS:
        raise ValueError("unknown membership type")
    if kind == group.membership:
        return set()
    group.membership = kind
    if kind == MANUAL:
        session.execute(delete(DeviceGroupExclusion).where(DeviceGroupExclusion.group_id == group.id))
        session.flush()
        return set()
    session.flush()
    return sync(session, group)


def set_included(
    session: Session, group: DeviceGroup, included: Iterable[uuid.UUID], *,
    managed: set[uuid.UUID] | None, by: str | None,
) -> set[uuid.UUID]:
    """The membership form on an automatic group: an unticked device is excluded.

    `managed` is what the admin could see and tick (None: every device). An
    exclusion of a device outside it is left as it is: they could not have
    meant to change it.
    """
    included = set(included)
    every = set(session.scalars(select(Device.id)))
    reach = every if managed is None else every & managed
    current = excluded_ids(session, group)
    wanted = (current - reach) | (reach - included)
    for device_id in wanted - current:
        session.add(DeviceGroupExclusion(group_id=group.id, device_id=device_id, created_by=by))
    if current - wanted:
        session.execute(delete(DeviceGroupExclusion).where(
            DeviceGroupExclusion.group_id == group.id,
            DeviceGroupExclusion.device_id.in_(current - wanted)))
    session.flush()
    return sync(session, group)


def include(session: Session, group: DeviceGroup, device_id: uuid.UUID) -> set[uuid.UUID]:
    """Take one device off the exclusions; it joins again."""
    session.execute(delete(DeviceGroupExclusion).where(
        DeviceGroupExclusion.group_id == group.id, DeviceGroupExclusion.device_id == device_id))
    session.flush()
    return sync(session, group)


def repair(session: Session) -> int:
    """Start-up: every automatic group made true again. Returns devices moved."""
    moved = 0
    for group in session.scalars(select(DeviceGroup).where(DeviceGroup.membership == AUTOMATIC)):
        moved += len(sync(session, group))
    return moved


@event.listens_for(Session, "before_flush")
def _new_devices_join_automatic_groups(session: Session, flush_context, instances) -> None:
    """Whatever creates a device, it joins every automatic group at once.

    ⚠️ Without autoflush: the query runs inside a flush, and an autoflush here
    would flush again from inside this one.
    """
    new = [obj for obj in session.new if isinstance(obj, Device)]
    if not new:
        return
    with session.no_autoflush:
        groups = list(session.scalars(select(DeviceGroup).where(DeviceGroup.membership == AUTOMATIC)))
        for device in new:
            for group in groups:
                if group not in device.groups:
                    device.groups.append(group)
