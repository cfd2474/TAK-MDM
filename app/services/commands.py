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

"""Transient command queue.

Delivery is at-least-once, so every command type must be idempotent: a device that
receives `REBOOT`, reboots, and dies before acknowledging will get it again. That is
the right trade for an intermittent fleet — the alternative, at-most-once, silently
drops actions whenever a device drops off mid-execution.

Staleness is enforced on read, not by a background sweeper. A command that outlived
its TTL is expired the moment anyone looks at it, so there is no window where a
device could collect a command the console already considers dead.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import CommandStatus, CommandType, Device, DeviceCommand, EnrollmentState
from app.services import notifications

# Per-type defaults. A LOCATE answers a question that goes stale in hours; a WIPE
# on a lost device stays worth executing for as long as the device might reappear.
DEFAULT_TTL_HOURS: dict[CommandType, int] = {
    CommandType.LOCATE: 6,
    # ⚠️ **The shortest TTL here, and deliberately shorter than a check-in cycle
    # is long.** A ping answers "where is this thing, right now, while I am
    # standing in the room". Delivered an hour later it is a tablet shrieking in
    # a bag with nobody nearby who knows why — and the operator who asked has
    # already found it, or given up and gone home.
    CommandType.PING: 1,
    CommandType.SCREENSHOT: 6,
    CommandType.LOCK: 72,
    CommandType.REBOOT: 24,
    # W478: a power off still matters for a lost device that reappears within a
    # day; a restart answers "ATAK is stuck right now", stale within two hours
    # (Play sound stays the shortest, on purpose).
    CommandType.POWER_OFF: 24,
    CommandType.RESTART_APP: 2,
    # W479: a disabled device may be in a drawer for days before anyone asks.
    CommandType.REENABLE_DEVICE: 168,
    # W513: a retry answers "why is this license still activating" now; an hour
    # later the agent has retried on its own.
    CommandType.RETRY_OEM_LICENSE: 2,
    # W544: a maintenance window is asked for while someone is at the device;
    # started hours later it would surprise whoever holds it by then. Two
    # hours, like a restart: Play sound stays the shortest, on purpose.
    CommandType.SUSPEND_KIOSK: 2,
    CommandType.RESUME_KIOSK: 2,
    # W557: asked for while someone waits for the device, like a restart.
    CommandType.UPDATE_NOW: 2,
    # W562: a firmware update can wait days for a download; a day covers a
    # device that is off overnight, and the agent's own hold is a day too.
    CommandType.INSTALL_OS_UPDATE: 24,
    CommandType.CLEAR_APP_DATA: 168,
    # W433: only the doorbell. The agent acknowledges it once it has written the
    # request for the plugin; the wait for ATAK is the extract row's, not this.
    CommandType.EXTRACT_ATAK_PREFS: 168,
    CommandType.WIPE: 720,
    # Short on purpose. Logs are collected to answer a question being asked right
    # now; a bundle that arrives four days later describes a device that has since
    # rebooted, re-synced and moved on, and answers nothing.
    CommandType.COLLECT_LOGS: 12,
    # Same reasoning as logs: asked for now, about now (W335).
    CommandType.PACKAGE_REPORT: 12,
}
_FALLBACK_TTL_HOURS = 24


class CommandError(ValueError):
    """Raised for an unusable command request."""


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def enqueue(
    session: Session,
    device: Device,
    *,
    command_type: CommandType,
    params: dict[str, Any] | None = None,
    ttl_hours: int | None = None,
    max_attempts: int = 5,
) -> DeviceCommand:
    params = params or {}

    if device.enrollment_state is EnrollmentState.PENDING:
        # W502: a staged record has no device behind it yet. A command would
        # wait for weeks, then run on whatever enrolls with that serial.
        raise CommandError("this device has not enrolled yet")
    if command_type is CommandType.CLEAR_APP_DATA and not params.get("package_name"):
        raise CommandError("clear_app_data requires a package_name parameter")
    if command_type is CommandType.RESTART_APP and not params.get("package_name"):
        raise CommandError("restart_app requires a package_name parameter")
    if command_type is CommandType.SUSPEND_KIOSK:
        from app.services.kiosk_maintenance import DURATIONS
        if params.get("minutes") not in DURATIONS:
            raise CommandError("suspend_kiosk needs minutes: one of 5, 15, 30 or 60")
    if command_type is CommandType.UPDATE_NOW and not isinstance(params.get("restart", False), bool):
        raise CommandError("update_now takes restart: true or false")

    ttl = ttl_hours or DEFAULT_TTL_HOURS.get(command_type, _FALLBACK_TTL_HOURS)
    command = DeviceCommand(
        device_id=device.id,
        command_type=command_type,
        params=params,
        expires_at=_utcnow() + timedelta(hours=ttl),
        max_attempts=max_attempts,
    )
    session.add(command)
    session.flush()
    # A lock or wipe on a lost device should not wait for the next poll.
    notifications.schedule_wake(session, {device.id})
    return command


def expire_stale(session: Session, device: Device) -> int:
    """Mark timed-out or exhausted commands expired. Returns how many."""
    now = _utcnow()
    open_commands = session.scalars(
        select(DeviceCommand).where(
            DeviceCommand.device_id == device.id,
            DeviceCommand.status.in_([CommandStatus.PENDING, CommandStatus.DISPATCHED]),
        )
    ).all()

    expired = 0
    for command in open_commands:
        if not command.is_live(now=now):
            command.status = CommandStatus.EXPIRED
            command.completed_at = now
            command.error = (
                "exceeded max attempts"
                if command.attempts >= command.max_attempts
                else "expired before delivery"
            )
            expired += 1

    if expired:
        session.flush()
    return expired


def claim_for_delivery(session: Session, device: Device) -> list[DeviceCommand]:
    """Commands to hand this device now, counting an attempt against each."""
    expire_stale(session, device)
    now = _utcnow()

    pending = session.scalars(
        select(DeviceCommand)
        .where(
            DeviceCommand.device_id == device.id,
            DeviceCommand.status.in_([CommandStatus.PENDING, CommandStatus.DISPATCHED]),
        )
        .order_by(DeviceCommand.created_at)
    ).all()

    claimed = [c for c in pending if c.is_live(now=now)]
    for command in claimed:
        command.status = CommandStatus.DISPATCHED
        command.dispatched_at = now
        command.attempts += 1

    if claimed:
        session.flush()
    return claimed


def record_results(
    session: Session, device: Device, results: Sequence[Any]
) -> tuple[int, list[str]]:
    """Apply device-reported command outcomes.

    Acknowledging an already-finished command is a no-op rather than an error: a
    device that retries a check-in whose response was lost must not be punished for
    reporting the same result twice.

    Returns the number applied and any ids that were not recognised.
    """
    if not results:
        return 0, []

    by_id = {
        command.id: command
        for command in session.scalars(
            select(DeviceCommand).where(
                DeviceCommand.device_id == device.id,
                DeviceCommand.id.in_([r.command_id for r in results]),
            )
        )
    }

    applied = 0
    unknown: list[str] = []
    now = _utcnow()

    for report in results:
        command = by_id.get(report.command_id)
        if command is None:
            # Belongs to another device, or was purged. Never trust the id to
            # select the row on its own.
            unknown.append(str(report.command_id))
            continue
        if command.status in (
            CommandStatus.SUCCEEDED,
            CommandStatus.FAILED,
            CommandStatus.EXPIRED,
        ):
            continue

        command.status = (
            CommandStatus.SUCCEEDED if report.succeeded else CommandStatus.FAILED
        )
        command.completed_at = now
        command.result = report.result
        command.error = report.error
        applied += 1

    session.flush()
    return applied, unknown


def list_for_device(
    session: Session, device_id: uuid.UUID, *, include_finished: bool = True
) -> list[DeviceCommand]:
    stmt = select(DeviceCommand).where(DeviceCommand.device_id == device_id)
    if not include_finished:
        stmt = stmt.where(
            DeviceCommand.status.in_([CommandStatus.PENDING, CommandStatus.DISPATCHED])
        )
    return list(session.scalars(stmt.order_by(DeviceCommand.created_at.desc())))


def cancel(session: Session, command: DeviceCommand) -> None:
    if command.status in (CommandStatus.PENDING, CommandStatus.DISPATCHED):
        command.status = CommandStatus.EXPIRED
        command.completed_at = _utcnow()
        command.error = "canceled by operator"
        session.flush()
