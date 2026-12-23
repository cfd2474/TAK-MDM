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

"""A device's event log (W533, issue #9).

:func:`ingest` takes the agent's events from a check-in, skipping any
(stream, seq) already stored; :func:`add` records an event the server itself
saw (a new apply error, a kiosk found unlocked, a compliance change).
:func:`allowed` applies the policy's choices (W533 C3) before anything is
stored, and :func:`purge` deletes events past their window.

⚠️ **Not `device_health`.** That name is W81's stalled-enrollment module; the
health history is `hardware_health` (W532).
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import Device, DeviceEvent

logger = logging.getLogger(__name__)

SEVERITIES = ("info", "warning", "error")

RETENTION_KEY = "events.retention_days"
DEFAULT_RETENTION_DAYS = 30
KEEP_FOR_EVER = 0

#: What each kind is called on the page. Unknown kinds show as they are.
LABELS = {
    "boot": "Restarted",
    "shutdown": "Shut down",
    "agent_exit": "ATLAS agent stopped",
    "charger_on": "Charger connected",
    "charger_off": "Charger removed",
    "battery_low": "Battery low",
    "battery_hot": "Battery hot",
    "network_lost": "Network lost",
    "network_back": "Network back",
    "os_startup": "Android started (security log)",
    "os_shutdown": "Android shut down (security log)",
    "security_log": "Security logging",
    "apply_error": "Policy could not be applied",
    "kiosk_unlocked": "Kiosk found unlocked",
    "kiosk_returned": "Returned to kiosk on the device",
    "agent_fault": "Agent fault",
    "delivery_fault": "ATLAS could not answer",
    "compliance_changed": "Compliance changed",
    "events_lost": "Older events lost",
}


def label(kind: str) -> str:
    return LABELS.get(kind, kind.replace("_", " ").capitalize())


def settings_for(session: Session, device: Device) -> dict | None:
    """The device's RESTRICTIONS values (C3: event settings), from its cached policy."""
    from app.db.models import EffectivePolicyCache

    cache = session.get(EffectivePolicyCache, device.id)
    values = ((cache.payload or {}).get("values") or {}) if cache is not None else {}
    return values.get("RESTRICTIONS") or None


def allowed(kind: str, severity: str, settings: dict | None) -> bool:
    """Whether the device's policy keeps this event (W533 C3). No settings: all."""
    settings = settings or {}
    floor = settings.get("event_min_severity") or "info"
    if SEVERITIES.index(severity) < SEVERITIES.index(floor if floor in SEVERITIES else "info"):
        return False
    return kind not in set(settings.get("event_kinds_off") or [])


def ingest(session: Session, device: Device, events: list[dict], settings: dict | None = None) -> int:
    """Store the agent's events that are new and allowed. Returns how many."""
    if not events:
        return 0
    have: set[tuple[int, int]] = set()
    by_stream: dict[int, list[int]] = {}
    for e in events:
        by_stream.setdefault(e["stream"], []).append(e["seq"])
    for stream, seqs in by_stream.items():
        have |= {(stream, s) for s in session.scalars(
            select(DeviceEvent.seq).where(DeviceEvent.device_id == device.id, DeviceEvent.stream == stream,
                                          DeviceEvent.seq.in_(seqs)))}
    stored = 0
    for e in events:
        key = (e["stream"], e["seq"])
        if key in have:
            continue
        have.add(key)
        if not allowed(e["kind"], e["severity"], settings):
            continue
        session.add(DeviceEvent(
            device_id=device.id, stream=e["stream"], seq=e["seq"],
            at=datetime.fromtimestamp(e["at"] / 1000, tz=timezone.utc),
            kind=e["kind"], severity=e["severity"],
            source="security_log" if e["kind"] in ("os_startup", "os_shutdown", "security_log") else "agent",
            detail=e.get("detail") or None,
        ))
        stored += 1
    return stored


def add(session: Session, device: Device, kind: str, severity: str, detail: dict | None, at: datetime,
        settings: dict | None = None) -> DeviceEvent | None:
    """An event the server saw itself. None when the policy does not keep it."""
    if not allowed(kind, severity, settings):
        return None
    event = DeviceEvent(device_id=device.id, at=at, kind=kind, severity=severity, source="server",
                        detail=detail or None)
    session.add(event)
    return event


def from_check_in(session: Session, device: Device, *, before_errors: str | None, before_warnings: str | None,
                  before_fault: str | None, errors: list[str], warnings: list[str], fault: str | None,
                  dropped: int | None, now: datetime, settings: dict | None = None) -> None:
    """The events a check-in shows by changing what the device reports.

    On the change only, never on every check-in: a device failing for a week
    would otherwise log the same error every few minutes.
    """
    joined = "; ".join(errors)[:2000] if errors else None
    if errors and joined != before_errors:
        add(session, device, "apply_error", "error", {"errors": errors[:5]}, now, settings)
    unlocked = [w for w in warnings if "not in lock task" in w]
    if unlocked and "not in lock task" not in (before_warnings or ""):
        add(session, device, "kiosk_unlocked", "warning", {"warning": unlocked[0][:300]}, now, settings)
    if fault and fault != before_fault:
        add(session, device, "agent_fault", "error", {"fault": fault[:500]}, now, settings)
    if dropped:
        add(session, device, "events_lost", "warning", {"count": dropped}, now, settings)


def recent(session: Session, device_id, limit: int = 500) -> list[DeviceEvent]:
    return list(session.scalars(select(DeviceEvent).where(DeviceEvent.device_id == device_id)
                                .order_by(DeviceEvent.at.desc(), DeviceEvent.id.desc()).limit(limit)))


def retention_days(session: Session) -> int:
    """The global window; blank, unparseable or negative is the default."""
    from app.services import settings_store

    raw = settings_store.get(session, RETENTION_KEY, "").strip()
    try:
        value = int(raw) if raw else DEFAULT_RETENTION_DAYS
    except ValueError:
        return DEFAULT_RETENTION_DAYS
    return value if value >= 0 else DEFAULT_RETENTION_DAYS


def policy_windows(session: Session) -> dict:
    """{device id: days} for devices whose policy sets `event_retention_days` (C3)."""
    from app.db.models import EffectivePolicyCache

    out = {}
    for cache in session.scalars(select(EffectivePolicyCache)):
        days = (((cache.payload or {}).get("values") or {}).get("RESTRICTIONS") or {}).get("event_retention_days")
        if isinstance(days, int):
            out[cache.device_id] = days
    return out


def purge(session: Session, days: int | None = None, now: datetime | None = None,
          longer: dict | None = None) -> int:
    """Delete events past the window. `longer` maps a device id to the days its
    policy keeps instead (C3; longest wins, 0 = for ever). A global 0 keeps all."""
    window = retention_days(session) if days is None else days
    if window <= KEEP_FOR_EVER:
        return 0
    now = now or datetime.now(timezone.utc)
    longer = {k: v for k, v in (longer or {}).items() if v is not None}
    keep_all = [d for d, v in longer.items() if v <= KEEP_FOR_EVER]
    extended = {d: v for d, v in longer.items() if v > window}
    query = delete(DeviceEvent).where(DeviceEvent.at < now - timedelta(days=window))
    special = keep_all + list(extended)
    if special:
        query = query.where(DeviceEvent.device_id.not_in(special))
    removed = session.execute(query).rowcount or 0
    for device_id, d in extended.items():
        removed += session.execute(delete(DeviceEvent).where(
            DeviceEvent.device_id == device_id, DeviceEvent.at < now - timedelta(days=d))).rowcount or 0
    if removed:
        logger.info("device events retention: removed %d event(s) (%d day window)", removed, window)
    return removed
