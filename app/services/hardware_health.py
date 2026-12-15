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

"""A device's health: the latest report, and a sampled history (W532, issue #9).

The check-in hands over the agent's `health` report; :func:`record` keeps it
whole on the device and, at most once per :data:`SAMPLE_EVERY`, a small row in
`device_health_sample` for the charts and fleet filters (W534). :func:`purge`
deletes samples past ``health.retention_days`` (the web activity pattern).

⚠️ **Absent is not zero.** The agent leaves out what it could not read, and so
does every column here: a sample without a temperature is "not reported", never
0 °C.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.db.models import Device, DeviceHealthSample

logger = logging.getLogger(__name__)

#: At most one sample per device this often. A check-in every few minutes would
#: otherwise write hundreds of rows a day per device for charts that need fewer.
SAMPLE_EVERY = timedelta(minutes=15)

RETENTION_KEY = "health.retention_days"
DEFAULT_RETENTION_DAYS = 30
KEEP_FOR_EVER = 0


def record(session: Session, device: Device, report: dict, now: datetime) -> DeviceHealthSample | None:
    """Keep `report` (the check-in's `health`, without empty parts) on the device,
    and a sample when the last one is :data:`SAMPLE_EVERY` old. Returns the sample."""
    device.health = report
    device.health_reported_at = now
    last = device.health_sampled_at
    if last is not None and now - last < SAMPLE_EVERY:
        return None
    sample = _sample(device, report, now)
    session.add(sample)
    device.health_sampled_at = now
    return sample


def _sample(device: Device, report: dict, now: datetime) -> DeviceHealthSample:
    battery = report.get("battery") or {}
    wifi = report.get("wifi") or {}
    levels = [s.get("level") for s in report.get("cellular") or [] if s.get("level") is not None]
    return DeviceHealthSample(
        device_id=device.id,
        at=now,
        # The level and charging state come with every check-in already (W108).
        battery_level=device.battery_level,
        charging=device.battery_charging,
        plug=battery.get("plug"),
        battery_health=battery.get("health"),
        temperature_c=battery.get("temperature_c"),
        rssi_dbm=wifi.get("rssi_dbm"),
        signal_level=max(levels) if levels else None,
        storage_free_bytes=(report.get("storage") or {}).get("free_bytes"),
        memory_available_bytes=(report.get("memory") or {}).get("available_bytes"),
        uptime_s=report.get("uptime_s"),
        boot_count=report.get("boot_count"),
    )


def retention_days(session: Session) -> int:
    """The configured window; blank, unparseable or negative is the default,
    never "keep nothing" (the reasoning in `locations.retention_days`)."""
    from app.services import settings_store

    raw = settings_store.get(session, RETENTION_KEY, "").strip()
    try:
        value = int(raw) if raw else DEFAULT_RETENTION_DAYS
    except ValueError:
        return DEFAULT_RETENTION_DAYS
    return value if value >= 0 else DEFAULT_RETENTION_DAYS


def purge(session: Session, days: int | None = None, now: datetime | None = None) -> int:
    """Delete samples older than the window. A window of 0 keeps everything."""
    window = retention_days(session) if days is None else days
    if window <= KEEP_FOR_EVER:
        return 0
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=window)
    removed = session.execute(
        delete(DeviceHealthSample).where(DeviceHealthSample.at < cutoff)
    ).rowcount or 0
    if removed:
        logger.info("device health retention: removed %d sample(s) before %s (%d day window)",
                    removed, cutoff.isoformat(), window)
    return removed
