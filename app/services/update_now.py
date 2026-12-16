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

""""Update now" on one device (W557, GitHub #26).

What to install stays the policy's: no policy is edited and a pinned build
stays pinned. Only the "when" changes, for this device and for a short time:

- the agent ignores its app update window (agent side, the UPDATE_NOW command);
- the server stops making this device wait out a staged release
  (`staged_release.released_for`), except for a build the operator **held**:
  a hold is a rollout stopped on purpose (decision D-W557-1);
- a fresh package report is asked for first, so system app updates are
  decided on what the device has now.

The window ends by itself: the device's cached desired state expires at
`update_now_until` (`effective_policy.refresh`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.db.models import CommandStatus, CommandType, Device, DeviceCommand
from app.services import commands as command_service

#: The first agent that takes UPDATE_NOW (W557 C2). The page says so for an
#: older one before the button is pressed.
MIN_AGENT = (0, 145, 0)

#: As long as the command lives: asked for while someone waits for the device.
WINDOW = timedelta(hours=command_service.DEFAULT_TTL_HOURS[CommandType.UPDATE_NOW])


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def agent_supports(agent_version: str | None) -> bool | None:
    """True or False, or None when the agent has not said which version it is."""
    from app.services import agent_versions

    return agent_versions.at_least(agent_version, MIN_AGENT)


def active(device: Device | None, now: datetime | None = None) -> bool:
    """True while "Update now" holds for this device."""
    if device is None or device.update_now_until is None:
        return False
    return (now or _utcnow()) < _aware(device.update_now_until)


def _open(session: Session, device: Device, command_type: CommandType,
          statuses: tuple[CommandStatus, ...]) -> list[DeviceCommand]:
    return [c for c in command_service.list_for_device(session, device.id, include_finished=False)
            if c.command_type is command_type and c.status in statuses]


def start(session: Session, device: Device, *, restart: bool = False,
          now: datetime | None = None) -> DeviceCommand:
    """Queue "Update now" for this device. Raises `commands.CommandError`.

    A second press replaces a request the device has not picked up yet, so the
    newest "Restart when done" choice is the one that runs.
    """
    now = now or _utcnow()
    for waiting in _open(session, device, CommandType.UPDATE_NOW, (CommandStatus.PENDING,)):
        command_service.cancel(session, waiting)
    if not _open(session, device, CommandType.PACKAGE_REPORT,
                 (CommandStatus.PENDING, CommandStatus.DISPATCHED)):
        command_service.enqueue(session, device, command_type=CommandType.PACKAGE_REPORT)
    command = command_service.enqueue(session, device, command_type=CommandType.UPDATE_NOW,
                                      params={"restart": bool(restart)})
    device.update_now_until = now + WINDOW
    # Imported here: effective_policy reaches staged_release, which reads
    # `active` from this module.
    from app.services import effective_policy
    # The staged-release answer for this device changes now; and again by
    # itself when the window ends (the cache expires at update_now_until).
    effective_policy.invalidate(session, [device.id])
    return command


# --------------------------------------------------------------------------- #
# What the device reports (C3)
# --------------------------------------------------------------------------- #

#: The agent's per-app states, in words for the device page.
STATES = {
    "waiting": "Waiting",
    "installed": "Installed",
    "failed": "Failed",
    "up_to_date": "Up to date",
    "pinned": "Pinned, not updated",
}
MAX_ITEMS = 60
MAX_DETAIL = 200
_PACKAGE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+$")


def _positive_int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def clean(raw: Any) -> dict | None:
    """What is worth keeping of the check-in's `update_now`; None for junk. Never raises."""
    if not isinstance(raw, dict):
        return None
    command_id, started = raw.get("command_id"), _positive_int(raw.get("started_ms"))
    if not isinstance(command_id, str) or not 0 < len(command_id) <= 64 or started is None:
        return None
    items, seen = [], set()
    for item in raw.get("items") if isinstance(raw.get("items"), list) else []:
        if not isinstance(item, dict):
            continue
        package, state = item.get("package_name"), item.get("state")
        if (not isinstance(package, str) or len(package) > 255 or not _PACKAGE.match(package)
                or package in seen or state not in STATES):
            continue
        detail = item.get("detail")
        items.append({"package_name": package, "state": state,
                      "detail": detail[:MAX_DETAIL] if isinstance(detail, str) else ""})
        seen.add(package)
        if len(items) >= MAX_ITEMS:
            break
    out = {
        "command_id": command_id,
        "started_ms": started,
        "restart": raw.get("restart") is True,
        "finished": raw.get("finished") is True,
        "timed_out": raw.get("timed_out") is True,
        "items": items,
    }
    for key in ("finished_ms", "restarted_ms"):
        if (value := _positive_int(raw.get(key))) is not None:
            out[key] = value
    return out


@dataclass(frozen=True)
class Row:
    package_name: str
    state: str
    words: str
    detail: str

    @property
    def problem(self) -> bool:
        return self.state == "failed"


@dataclass(frozen=True)
class View:
    sent_at: datetime | None
    restart: bool
    status: str
    #: "good", "warn" or "" for the status pill.
    tone: str
    finished_at: datetime | None
    restarted_at: datetime | None
    rows: list[Row]


def _when(ms: int | None) -> datetime | None:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc) if ms else None


def view(session: Session, device: Device) -> View | None:
    """The device page's "Update now" card; None when it was never asked for."""
    commands = [c for c in command_service.list_for_device(session, device.id)
                if c.command_type is CommandType.UPDATE_NOW]
    command = commands[0] if commands else None  # newest first
    report = device.update_now_report
    if command is not None and (report is None or report.get("command_id") != str(command.id)):
        # The device has not reported this request yet.
        status, tone = {
            CommandStatus.PENDING: ("Waiting for the device", ""),
            CommandStatus.DISPATCHED: ("Sent to the device", ""),
            CommandStatus.SUCCEEDED: ("Started on the device", ""),
            CommandStatus.EXPIRED: ("Expired before the device took it", "warn"),
            CommandStatus.FAILED: (f"Failed: {command.error or 'no reason given'}", "warn"),
        }[command.status]
        return View(command.created_at, bool((command.params or {}).get("restart")),
                    status, tone, None, None, [])
    if report is None:
        return None
    if report.get("restarted_ms"):
        status, tone = "Finished; the device restarted", "good"
    elif report.get("timed_out"):
        status, tone = "Time ran out with updates still waiting", "warn"
    elif report.get("finished"):
        status, tone = "Finished", "good"
    else:
        status, tone = "Installing updates", ""
    rows = [Row(i["package_name"], i["state"], STATES[i["state"]], i["detail"])
            for i in report.get("items", [])]
    return View(command.created_at if command else _when(report["started_ms"]),
                bool(report.get("restart")), status, tone,
                _when(report.get("finished_ms")), _when(report.get("restarted_ms")), rows)
