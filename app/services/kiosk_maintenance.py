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

"""Kiosk maintenance on one device (W544, GitHub issue #21).

An operator takes one device out of its kiosk for a set time — to fix
something on it — without touching its policies or groups. Two commands do it:
`suspend_kiosk {minutes}` and `resume_kiosk`. The agent keeps the deadline
itself, so the kiosk comes back on time even with no connection to ATLAS, and
says at each check-in when its maintenance ends.

⚠️ What the page shows is what the device last *said*. Until it checks in
again, a start or an end just sent is a pending command, not a state.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import CommandStatus, CommandType, Device, DeviceCommand

#: The lengths an operator can choose, in minutes (issue #21 asked for these).
DURATIONS: tuple[int, ...] = (5, 15, 30, 60)

#: The first agent that knows the two commands and reports the deadline.
MIN_AGENT = (0, 138, 0)

_COMMANDS = (CommandType.SUSPEND_KIOSK, CommandType.RESUME_KIOSK)


def parse_reported(text: str) -> datetime | None:
    """The agent's `kiosk_maintenance_until`: "" (none) or ISO 8601 → a UTC time.

    A value that does not parse is read as "none" rather than refused: a bad
    field must not cost the whole check-in.
    """
    text = (text or "").strip()
    if not text:
        return None
    try:
        when = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when.astimezone(timezone.utc)


def record_return(session: Session, device: Device, reported: str) -> None:
    """W554 (#28): the device said when "Return to kiosk" was last tapped.

    Kept, and a device event added, only for a time newer than the one stored:
    the agent repeats the same time at every check-in.
    """
    when = parse_reported(reported)
    if when is None:
        return
    before = device.kiosk_returned_on_device_at
    if before is not None and before.tzinfo is None:
        before = before.replace(tzinfo=timezone.utc)
    if before is not None and when <= before:
        return
    device.kiosk_returned_on_device_at = when
    from app.services import device_events

    device_events.add(session, device, "kiosk_returned", "info", None, when,
                      device_events.settings_for(session, device))


def has_kiosk(values: dict[str, Any]) -> bool:
    """Whether a device's effective policy puts it in a kiosk of any kind.

    The same test the agent makes (`BootKioskPlan.hasKiosk`): a website, any
    multi-app tile, or a single app in either place it may be named.
    """
    kiosk = values.get("KIOSK") or {}
    catalog = values.get("APP_CATALOG") or {}
    return bool(
        (kiosk.get("website_kiosk_url") or "").strip()
        or kiosk.get("multi_app_packages")
        or (kiosk.get("kiosk_package") or "").strip()
        or (catalog.get("kiosk_package") or "").strip()
    )


def agent_supports(agent_version: str | None) -> bool | None:
    """True or False, or None when the agent has not said which version it is."""
    from app.services import agent_versions

    return agent_versions.at_least(agent_version, MIN_AGENT)


@dataclass(frozen=True)
class View:
    """The device page's maintenance card."""

    #: The device said it is out of kiosk until this time, and that is still ahead.
    until: datetime | None
    minutes_left: int | None
    #: The last start or end sent, and where it stands.
    last_command: DeviceCommand | None
    #: W554 (#28): when "Return to kiosk" was last tapped on the device.
    returned_on_device_at: datetime | None = None

    @property
    def active(self) -> bool:
        return self.until is not None

    @property
    def pending(self) -> bool:
        return self.last_command is not None and self.last_command.status in (
            CommandStatus.PENDING, CommandStatus.DISPATCHED,
        )


def view(session: Session, device: Device, now: datetime) -> View:
    until = device.kiosk_maintenance_until
    if until is not None and until.tzinfo is None:
        until = until.replace(tzinfo=timezone.utc)
    if until is not None and until <= now:
        until = None
    last = session.scalar(
        select(DeviceCommand)
        .where(DeviceCommand.device_id == device.id, DeviceCommand.command_type.in_(_COMMANDS))
        .order_by(DeviceCommand.created_at.desc())
        .limit(1)
    )
    left = None
    if until is not None:
        # Rounded up: "1 minute left" until the very end, never "0".
        left = max(1, -int(-(until - now).total_seconds() // 60))
    returned = device.kiosk_returned_on_device_at
    if returned is not None and returned.tzinfo is None:
        returned = returned.replace(tzinfo=timezone.utc)
    return View(until=until, minutes_left=left, last_command=last, returned_on_device_at=returned)
