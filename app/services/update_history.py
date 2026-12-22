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

"""A device's update history, kept on the server (W567, GitHub #32).

Nothing here asks a device to do anything. The history is made from what the
server already sees change (decision D-W567-1):

- :func:`from_check_in`: firmware, security patch, Google Play system update,
  the agent and ATAK, compared before and after a check-in;
- :func:`from_package_reports`: two package reports compared, each change at
  the package's own install time;
- :func:`from_update_now`: the apps an "Update now" could not install;
- :func:`from_os_install`: an "Install waiting OS update now" that failed.

The same update seen twice (a check-in and then a package report, or a
repeated report) is recorded once: :func:`record` skips a row that already
names the same device, component, version and result.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.db.models import (
    AppPackage, CommandStatus, CommandType, Device, DeviceCommand, DeviceUpdateRecord,
)

logger = logging.getLogger(__name__)

# --------------------------------------------------------------------------- #
# Words
# --------------------------------------------------------------------------- #

OS, PLAY_SYSTEM, SYSTEM_APP, MANAGED_APP, ATLAS = "os", "play_system", "system_app", "managed_app", "atlas"

#: The page's names for each category, in the page's order.
CATEGORIES = {
    OS: "Android OS and security patch",
    PLAY_SYSTEM: "Google Play system update",
    SYSTEM_APP: "System apps",
    MANAGED_APP: "Managed apps",
    ATLAS: "ATLAS apps",
}

INSTALLED, FAILED = "installed", "failed"
RESULTS = {INSTALLED: "Installed", FAILED: "Failed"}

MANUAL, SCHEDULED, AUTOMATIC = "manual", "scheduled", "automatic"
TRIGGERS = {MANUAL: "Manual", SCHEDULED: "Scheduled", AUTOMATIC: "Automatic"}

FIRMWARE, SECURITY_PATCH, PLAY_SYSTEM_UPDATE = "firmware", "security_patch", "play_system_update"
_FACT_LABELS = {
    FIRMWARE: "Firmware",
    SECURITY_PATCH: "Security patch",
    PLAY_SYSTEM_UPDATE: "Google Play system update",
}

#: The ATLAS agent's package; ATLAS's own apps all start with the prefix.
AGENT_PACKAGE = "com.taksolutions.atlasmdm"
ATLAS_PREFIX = "com.taksolutions."

#: How long after an "Install waiting OS update now" an OS change counts as
#: asked for by hand (the command lives 24 hours).
OS_MANUAL_WINDOW = timedelta(hours=24)

# Settings (Admin › Update history).
RETENTION_KEY = "update_history.retention_days"
DEFAULT_RETENTION_DAYS = 365
REPORT_HOURS_KEY = "update_history.package_report_hours"
DEFAULT_REPORT_HOURS = 24

_MAX_DETAIL = 300
_MAX_VERSION = 200


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _from_ms(value: Any) -> datetime | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        return None
    try:
        return datetime.fromtimestamp(value / 1000, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


def _text(value: Any, limit: int) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text[:limit] if text else None


# --------------------------------------------------------------------------- #
# Category and trigger
# --------------------------------------------------------------------------- #


def library_packages(session: Session) -> set[str]:
    return set(session.scalars(select(AppPackage.package_name)))


def app_category(package: str, *, system: bool, library: set[str]) -> str | None:
    """Which history an app's update belongs to; None for one not worth keeping.

    ATLAS's own apps first, then the library (what ATLAS manages), then the
    device's system apps (Google Play services among them). An app the user
    put there some other way is not ATLAS's to report.
    """
    if package.startswith(ATLAS_PREFIX):
        return ATLAS
    if package in library:
        return MANAGED_APP
    if system:
        return SYSTEM_APP
    return None


def _policy_value(session: Session, device: Device, key: str) -> Any:
    from app.db.models import EffectivePolicyCache

    cache = session.scalar(select(EffectivePolicyCache).where(EffectivePolicyCache.device_id == device.id))
    values = ((cache.payload or {}).get("values") or {}) if cache is not None else {}
    for category in values.values():
        if isinstance(category, dict) and category.get(key):
            return category[key]
    return None


def _in_update_now(device: Device, at: datetime) -> bool:
    from app.services import update_now

    if device.update_now_until is None:
        return False
    until = _aware(device.update_now_until)
    return until - update_now.WINDOW <= at <= until


def _os_install_asked(session: Session, device: Device, at: datetime) -> bool:
    since = at - OS_MANUAL_WINDOW
    return session.scalar(select(DeviceCommand.id).where(
        DeviceCommand.device_id == device.id,
        DeviceCommand.command_type == CommandType.INSTALL_OS_UPDATE,
        DeviceCommand.created_at >= since,
        DeviceCommand.created_at <= at,
    ).limit(1)) is not None


def _os_schedule(device: Device) -> int | None:
    raw = ((device.system_report or {}).get("os_update") or {})
    code = raw.get("schedule") if isinstance(raw, dict) else None
    return code if isinstance(code, int) and not isinstance(code, bool) else None


def trigger_for(session: Session, device: Device, category: str, at: datetime) -> str:
    """Manual, scheduled or automatic (decision D-W567-3)."""
    if category in (OS, PLAY_SYSTEM):
        if category == OS and _os_install_asked(session, device, at):
            return MANUAL
        return SCHEDULED if category == OS and _os_schedule(device) == 2 else AUTOMATIC
    if _in_update_now(device, at):
        return MANUAL
    return SCHEDULED if _policy_value(session, device, "app_update_window_start") else AUTOMATIC


# --------------------------------------------------------------------------- #
# Recording
# --------------------------------------------------------------------------- #


def record(
    session: Session,
    device: Device,
    *,
    at: datetime,
    category: str,
    component: str,
    to_version: Any,
    result: str = INSTALLED,
    from_version: Any = None,
    label: str | None = None,
    detail: str | None = None,
    source: str,
    restart_required: bool = False,
    trigger: str | None = None,
) -> DeviceUpdateRecord | None:
    """Add one row, unless the same update is already recorded. Never raises on junk."""
    to_text = _text(to_version, _MAX_VERSION)
    if result == INSTALLED and to_text is None:
        return None
    session.flush()
    # An install is the same update when it names the same version; a failure
    # is the same one when it happened at the same moment (a run reported
    # again), so a later run that fails the same app is kept.
    same = (DeviceUpdateRecord.at == _aware(at)) if result == FAILED else (DeviceUpdateRecord.to_version == to_text)
    already = session.scalar(select(DeviceUpdateRecord.id).where(
        DeviceUpdateRecord.device_id == device.id,
        DeviceUpdateRecord.component == component,
        DeviceUpdateRecord.result == result,
        same,
    ).limit(1))
    if already is not None:
        return None
    row = DeviceUpdateRecord(
        device_id=device.id,
        at=_aware(at),
        category=category,
        component=component[:255],
        label=_text(label, 255),
        from_version=_text(from_version, _MAX_VERSION),
        to_version=to_text,
        result=result,
        detail=_text(detail, _MAX_DETAIL),
        trigger=trigger or trigger_for(session, device, category, _aware(at)),
        restart_required=restart_required,
        source=source,
    )
    session.add(row)
    return row


# --------------------------------------------------------------------------- #
# Sources
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Facts:
    """What a check-in can change that is an update."""

    firmware: str | None
    security_patch: str | None
    play_system_update: str | None
    agent_version: str | None
    atak_package: str | None
    atak_version: str | None


def facts(device: Device) -> Facts:
    os_update = (device.system_report or {}).get("os_update")
    os_update = os_update if isinstance(os_update, dict) else {}
    posture = device.posture if isinstance(device.posture, dict) else {}
    return Facts(
        firmware=_text(os_update.get("firmware"), _MAX_VERSION),
        security_patch=_text(os_update.get("security_patch") or posture.get("security_patch"), 32),
        play_system_update=_text(posture.get("play_system_update"), 32),
        agent_version=_text(device.agent_version, 32),
        atak_package=_text(device.atak_package, 128),
        atak_version=_text(device.atak_version, 64),
    )


def from_check_in(session: Session, device: Device, before: Facts, after: Facts,
                  at: datetime | None = None) -> list[DeviceUpdateRecord]:
    """Record what changed between two check-ins. A first value is a baseline, not an update."""
    at = at or _utcnow()
    made: list[DeviceUpdateRecord | None] = []

    def changed(old: str | None, new: str | None) -> bool:
        return old is not None and new is not None and old != new

    for component, old, new, category in (
        (FIRMWARE, before.firmware, after.firmware, OS),
        (SECURITY_PATCH, before.security_patch, after.security_patch, OS),
        (PLAY_SYSTEM_UPDATE, before.play_system_update, after.play_system_update, PLAY_SYSTEM),
    ):
        if changed(old, new):
            made.append(record(session, device, at=at, category=category, component=component,
                               label=_FACT_LABELS[component], from_version=old, to_version=new,
                               source="checkin", restart_required=True))
    if changed(before.agent_version, after.agent_version):
        made.append(record(session, device, at=at, category=ATLAS, component=AGENT_PACKAGE,
                           label="ATLAS agent", from_version=before.agent_version,
                           to_version=after.agent_version, source="checkin"))
    if (after.atak_package and before.atak_package == after.atak_package
            and changed(before.atak_version, after.atak_version)):
        made.append(record(session, device, at=at,
                           category=app_category(after.atak_package, system=False,
                                                 library=library_packages(session)) or MANAGED_APP,
                           component=after.atak_package, label="ATAK",
                           from_version=before.atak_version, to_version=after.atak_version,
                           source="checkin"))
    return [row for row in made if row is not None]


def _by_package(packages: Iterable[Any]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for entry in packages or []:
        if isinstance(entry, dict) and isinstance(entry.get("package_name"), str):
            out[entry["package_name"]] = entry
    return out


def _version(entry: dict) -> str | None:
    name, code = entry.get("version_name"), entry.get("version_code")
    if isinstance(name, str) and name.strip():
        return name.strip()
    return str(code) if isinstance(code, int) and not isinstance(code, bool) else None


def from_package_reports(session: Session, device: Device, old: Iterable[Any] | None,
                         new: Iterable[Any], received_at: datetime | None = None) -> list[DeviceUpdateRecord]:
    """Record each package whose version moved, or that ATLAS put on, since the last report.

    No earlier report: this one is the baseline, and nothing is recorded.
    """
    if old is None:
        return []
    before, after = _by_package(old), _by_package(new)
    library = library_packages(session)
    now = received_at or _utcnow()
    made: list[DeviceUpdateRecord | None] = []
    for package, entry in after.items():
        system = bool(entry.get("system") or entry.get("updated_system"))
        category = app_category(package, system=system, library=library)
        if category is None:
            continue
        previous = before.get(package)
        if previous is not None and previous.get("version_code") == entry.get("version_code"):
            continue
        if previous is None and category == SYSTEM_APP:
            continue  # a system app that appeared is not an update
        at = _from_ms(entry.get("last_updated")) or now
        made.append(record(
            session, device, at=at, category=category, component=package,
            label=entry.get("label") if isinstance(entry.get("label"), str) else None,
            from_version=_version(previous) if previous else None, to_version=_version(entry),
            source="package_report",
        ))
    return [row for row in made if row is not None]


def from_update_now(session: Session, device: Device, report: dict | None,
                    at: datetime | None = None) -> list[DeviceUpdateRecord]:
    """Record each app an Update now could not install (its report, cleaned)."""
    if not isinstance(report, dict):
        return []
    library = library_packages(session)
    when = _from_ms(report.get("finished_ms")) or at or _utcnow()
    made = []
    for item in report.get("items") or []:
        if item.get("state") != "failed":
            continue
        package = item["package_name"]
        made.append(record(
            session, device, at=when,
            category=app_category(package, system=False, library=library) or SYSTEM_APP,
            component=package, to_version=None, result=FAILED,
            detail=item.get("detail") or "the device could not install it",
            source="update_now", trigger=MANUAL,
            restart_required=False,
        ))
    return [row for row in made if row is not None]


def from_os_install(session: Session, device: Device, command: DeviceCommand) -> DeviceUpdateRecord | None:
    """An Install waiting OS update now that failed; a success shows as a firmware change."""
    if command.command_type is not CommandType.INSTALL_OS_UPDATE or command.status is not CommandStatus.FAILED:
        return None
    return record(
        session, device, at=_aware(command.completed_at or _utcnow()),
        category=OS, component=FIRMWARE, label=_FACT_LABELS[FIRMWARE], to_version=None,
        result=FAILED, detail=command.error or "the device could not install it",
        source="command", trigger=MANUAL, restart_required=True,
    )


def after_check_in(session: Session, device: Device, before: Facts, *, result_ids: Iterable[uuid.UUID],
                   update_now_report: dict | None, at: datetime | None = None) -> None:
    """Everything a check-in adds to the history, and the daily package list."""
    from app.services import commands as command_service

    at = at or _utcnow()
    from_check_in(session, device, before, facts(device), at=at)
    if update_now_report is not None:
        from_update_now(session, device, update_now_report, at=at)
    ids = list(result_ids)
    if ids:
        for command in session.scalars(select(DeviceCommand).where(
                DeviceCommand.device_id == device.id, DeviceCommand.id.in_(ids),
                DeviceCommand.command_type == CommandType.INSTALL_OS_UPDATE)):
            from_os_install(session, device, command)
    if package_report_due(session, device, now=at):
        command_service.enqueue(session, device, command_type=CommandType.PACKAGE_REPORT)


def safely(session: Session, what: str, step: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
    """Run one history step in a savepoint. ⚠️ The history must never cost the
    device its check-in or its package list: a failure is logged and undone."""
    try:
        with session.begin_nested():
            step(*args, **kwargs)
    except Exception:
        logger.warning("update history: %s step failed; nothing recorded", what, exc_info=True)


# --------------------------------------------------------------------------- #
# Settings, purge and the daily package list
# --------------------------------------------------------------------------- #


def _int_setting(session: Session, key: str, default: int) -> int:
    from app.services import settings_store

    raw = (settings_store.get(session, key, "") or "").strip()
    try:
        value = int(raw) if raw else default
    except ValueError:
        return default
    return value if value >= 0 else default


def retention_days(session: Session) -> int:
    """Days of history kept; 0 keeps everything."""
    return _int_setting(session, RETENTION_KEY, DEFAULT_RETENTION_DAYS)


def report_hours(session: Session) -> int:
    """Hours between automatic package lists; 0 asks for none."""
    return _int_setting(session, REPORT_HOURS_KEY, DEFAULT_REPORT_HOURS)


def purge(session: Session, days: int | None = None, now: datetime | None = None) -> int:
    window = retention_days(session) if days is None else days
    if window <= 0:
        return 0
    cutoff = (now or _utcnow()) - timedelta(days=window)
    result = session.execute(delete(DeviceUpdateRecord).where(DeviceUpdateRecord.at < cutoff))
    return result.rowcount or 0


def package_report_due(session: Session, device: Device, now: datetime | None = None) -> bool:
    """True when this device should be asked for its package list now (D-W567-2)."""
    from app.services import commands as command_service
    from app.services import package_reports

    hours = report_hours(session)
    if hours <= 0 or package_reports.agent_supports(device.agent_version) is not True:
        return False
    latest = package_reports.latest(session, device.id)
    now = now or _utcnow()
    if latest is not None and now - _aware(latest.collected_at) < timedelta(hours=hours):
        return False
    return not any(c.command_type is CommandType.PACKAGE_REPORT
                   and c.status in (CommandStatus.PENDING, CommandStatus.DISPATCHED)
                   for c in command_service.list_for_device(session, device.id, include_finished=False))


# --------------------------------------------------------------------------- #
# Reading
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Filters:
    q: str = ""
    category: str = ""
    result: str = ""
    since: datetime | None = None
    until: datetime | None = None


def history(session: Session, device_id: uuid.UUID, filters: Filters | None = None,
            limit: int = 200) -> list[DeviceUpdateRecord]:
    """Newest first, filtered."""
    f = filters or Filters()
    query = select(DeviceUpdateRecord).where(DeviceUpdateRecord.device_id == device_id)
    if f.category in CATEGORIES:
        query = query.where(DeviceUpdateRecord.category == f.category)
    if f.result in RESULTS:
        query = query.where(DeviceUpdateRecord.result == f.result)
    if f.since is not None:
        query = query.where(DeviceUpdateRecord.at >= f.since)
    if f.until is not None:
        query = query.where(DeviceUpdateRecord.at < f.until)
    if f.q.strip():
        needle = f"%{f.q.strip().lower()}%"
        query = query.where(or_(func.lower(DeviceUpdateRecord.component).like(needle),
                                func.lower(func.coalesce(DeviceUpdateRecord.label, "")).like(needle)))
    return list(session.scalars(query.order_by(DeviceUpdateRecord.at.desc()).limit(limit)))
