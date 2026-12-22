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

"""Device actions on many devices at once (W545, GitHub issues #24 and #25).

The same actions as the device page, run on a selection from the fleet page or
a group page. Each run is stored (`BulkAction` and one `BulkActionItem` per
device) so the console can show what happened on every device and retry only
the ones that failed.

⚠️ Scope is the caller's job: `run` trusts the ids it is given. The route
checks every one of them against the admin's scope first, because the scope
guard only reads ids in the URL.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    BulkAction, BulkActionItem, CommandStatus, CommandType, Device, DeviceCommand, EnrollmentState,
)
from app.services import agent_versions, commands as command_service
from app.services import system_report, update_now

#: The most devices one run may name.
MAX_DEVICES = 1000


@dataclass(frozen=True)
class Action:
    slug: str
    label: str
    #: None for Check in now, which is not a command.
    command: CommandType | None
    knox: bool = False
    #: Asks before it runs, naming how many devices.
    confirm: bool = False
    needs_package: bool = False
    #: W566: the oldest agent that takes the command. An older agent is
    #: skipped and says so; an agent that has not said its version is sent to,
    #: as the device page does.
    min_agent: tuple[int, ...] | None = None
    #: W566: how one device is started, when it is more than queueing the
    #: command. Takes (session, device, params) and returns the command.
    start: Callable[[Session, Device, dict], DeviceCommand] | None = None


def _update_apps(restart: bool) -> Callable[[Session, Device, dict], DeviceCommand]:
    """Update apps now, the same path as the device page (W557): the staged
    release wait and a fresh package report come with it."""
    return lambda session, device, _params: update_now.start(session, device, restart=restart)


#: The actions a selection can run, in the device page's order (D143).
ACTIONS: dict[str, Action] = {a.slug: a for a in (
    Action("checkin", "Check in now", None),
    Action("ping", "Play sound", CommandType.PING),
    Action("lock", "Lock screen", CommandType.LOCK, confirm=True),
    Action("locate", "Locate", CommandType.LOCATE),
    Action("reboot", "Restart", CommandType.REBOOT, confirm=True),
    Action("restart-app", "Restart app", CommandType.RESTART_APP, knox=True, needs_package=True),
    Action("reenable", "Re-enable after wrong passwords", CommandType.REENABLE_DEVICE, knox=True),
    Action("power-off", "Power off", CommandType.POWER_OFF, knox=True, confirm=True),
    # W566 (issue #26): the device page's update actions, for many devices.
    Action("update-apps", "Update apps now", CommandType.UPDATE_NOW,
           min_agent=update_now.MIN_AGENT, start=_update_apps(restart=False)),
    Action("update-apps-restart", "Update apps now, then restart", CommandType.UPDATE_NOW,
           confirm=True, min_agent=update_now.MIN_AGENT, start=_update_apps(restart=True)),
    Action("install-os-update", "Install waiting OS update now", CommandType.INSTALL_OS_UPDATE,
           confirm=True, min_agent=system_report.OS_INSTALL_MIN_AGENT),
)}

#: W566: where on the device page a started update shows its result; the run
#: page links a done row there.
RESULT_ANCHORS = {"update-apps": "update-now", "update-apps-restart": "update-now",
                  "install-os-update": "os-update"}

#: How a run's device reads on the run page.
WAITING, DONE, FAILED, EXPIRED, SKIPPED, CHECKED_IN = (
    "waiting", "done", "failed", "expired", "skipped", "checked-in")

#: W558 (issue #24): how long a Check in now waits for the device before it
#: reads as expired and can be retried. The same hour as Play sound.
CHECKIN_WINDOW = timedelta(hours=1)
#: The note a Check in now item carries; it has no command to read.
CHECKIN_NOTE = "check-in asked"
_FROM_STATUS = {
    CommandStatus.PENDING: WAITING,
    CommandStatus.DISPATCHED: WAITING,
    CommandStatus.SUCCEEDED: DONE,
    CommandStatus.FAILED: FAILED,
    CommandStatus.EXPIRED: EXPIRED,
}


class BulkError(ValueError):
    """A run that cannot start (unknown action, no devices, too many)."""


def _skip_reason(device: Device, action: Action) -> str | None:
    if device.enrollment_state is EnrollmentState.PENDING:
        return "not enrolled yet"
    if device.enrollment_state is EnrollmentState.RETIRED:
        return "retired"
    if action.min_agent and agent_versions.at_least(device.agent_version, action.min_agent) is False:
        return "needs agent " + ".".join(map(str, action.min_agent)) + " or later"
    return None


def run(
    session: Session,
    *,
    action: str,
    device_ids: Iterable[uuid.UUID],
    actor: str,
    params: dict | None = None,
    group_id: uuid.UUID | None = None,
    group_name: str | None = None,
    retry_of: uuid.UUID | None = None,
) -> BulkAction:
    """Send `action` to every device; skip the ones that cannot take it."""
    chosen = ACTIONS.get(action)
    if chosen is None:
        raise BulkError("unknown action")
    ids = list(dict.fromkeys(device_ids))
    if not ids:
        raise BulkError("select at least one device")
    if len(ids) > MAX_DEVICES:
        raise BulkError(f"select at most {MAX_DEVICES} devices")
    params = dict(params or {})
    if chosen.needs_package and not params.get("package_name"):
        raise BulkError("choose an app")

    batch = BulkAction(actor=actor or "admin", action=action, params=params,
                       group_id=group_id, group_name=group_name, retry_of=retry_of)
    session.add(batch)
    session.flush()

    devices = {d.id: d for d in session.scalars(select(Device).where(Device.id.in_(ids)))}
    reachable: set[uuid.UUID] = set()
    for device_id in ids:
        device = devices.get(device_id)
        if device is None:
            continue
        reason = _skip_reason(device, chosen)
        if reason is not None:
            session.add(BulkActionItem(bulk_action_id=batch.id, device_id=device_id,
                                       skipped=True, note=reason))
            continue
        if chosen.command is None:
            reachable.add(device_id)
            session.add(BulkActionItem(bulk_action_id=batch.id, device_id=device_id, note=CHECKIN_NOTE))
            continue
        try:
            if chosen.start is not None:
                command = chosen.start(session, device, params)
            else:
                command = command_service.enqueue(session, device, command_type=chosen.command, params=params)
        except command_service.CommandError as exc:
            session.add(BulkActionItem(bulk_action_id=batch.id, device_id=device_id,
                                       skipped=True, note=str(exc)[:255]))
            continue
        session.add(BulkActionItem(bulk_action_id=batch.id, device_id=device_id, command_id=command.id))
    if reachable:
        from app.services import effective_policy as eff
        eff.request_checkin(session, reachable)
    session.flush()
    return batch


@dataclass(frozen=True)
class Row:
    device: Device
    state: str
    detail: str | None
    command: DeviceCommand | None
    #: When the device checked in after a Check in now; None otherwise.
    checked_in_at: datetime | None = None


def _checkin_state(device: Device, asked_at: datetime, now: datetime) -> tuple[str, datetime | None]:
    """A Check in now has no command: the device's own last check-in answers it.

    Checked in once it checked in at or after the request, whenever that was;
    waiting inside `CHECKIN_WINDOW`; expired after it.
    """
    last = device.last_checkin_at
    if last is not None and last >= asked_at:
        return CHECKED_IN, last
    return (WAITING if now - asked_at < CHECKIN_WINDOW else EXPIRED), None


def rows(session: Session, batch: BulkAction, *, now: datetime | None = None) -> list[Row]:
    """Each device of a run and where it stands now, by serial."""
    items = list(session.scalars(select(BulkActionItem).where(BulkActionItem.bulk_action_id == batch.id)))
    devices = {d.id: d for d in session.scalars(
        select(Device).where(Device.id.in_([i.device_id for i in items])))}
    commands = {c.id: c for c in session.scalars(select(DeviceCommand).where(
        DeviceCommand.id.in_([i.command_id for i in items if i.command_id])))}
    now = now or datetime.now(timezone.utc)
    out = []
    for item in items:
        device = devices.get(item.device_id)
        if device is None:
            continue
        command = commands.get(item.command_id) if item.command_id else None
        if item.skipped:
            state, detail = SKIPPED, item.note
        elif command is not None:
            # Expiry is enforced on read elsewhere; mirror it so the page is true.
            state = _FROM_STATUS.get(command.status, WAITING)
            if state == WAITING and not command.is_live(now=now):
                state = EXPIRED
            detail = command.error
        elif item.command_id is None and item.note == CHECKIN_NOTE:
            state, at = _checkin_state(device, batch.created_at, now)
            out.append(Row(device=device, state=state, detail=None, command=None, checked_in_at=at))
            continue
        else:
            state, detail = EXPIRED, "the command is gone"
        out.append(Row(device=device, state=state, detail=detail, command=command))
    return sorted(out, key=lambda r: r.device.serial_number or "")


def counts(table: list[Row]) -> dict[str, int]:
    tally: dict[str, int] = {}
    for row in table:
        tally[row.state] = tally.get(row.state, 0) + 1
    return tally


def retryable(table: list[Row]) -> list[uuid.UUID]:
    """The devices a retry sends to: failed or expired, never done or skipped."""
    return [r.device.id for r in table if r.state in (FAILED, EXPIRED)]
