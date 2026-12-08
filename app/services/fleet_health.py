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

"""Health across the fleet: one device's facts and the flags they raise (W534, issue #9).

Most facts come from the device's latest health report (W532). Three need a
table — restarts in 24 h (W533 events), the share of time on the charger over
7 days (W532 samples) and blocked lookups in 24 h (W501 web activity) — so
:func:`refresh` works them out once per check-in and keeps them on
`Device.fleet_health`, where the fleet list, the dashboard and the alert rules
read them without a query per device.

⚠️ **Absent is not healthy and not unhealthy.** A device that never reported a
temperature is in no temperature filter, either way.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.db.models import Device, DeviceEvent, DeviceHealthSample, DeviceWebEvent

#: The thresholds behind each flag. The Health card (W532) uses the same.
RESTARTS_24H = 3            # more than this many restarts in 24 h
HOT_C = 45.0                # battery temperature at or above
WEAK_WIFI_DBM = -75         # Wi-Fi signal below
LOW_STORAGE = 0.10          # free storage below this share
ON_CHARGER = 0.90           # on the charger in at least this share of samples
MIN_SAMPLES = 24            # ... of at least this many (6 h at one per 15 min)

RESTARTED = "restarted"
HOT = "hot"
BATTERY_BAD = "battery_bad"
ON_CHARGER_TAG = "on_charger"
WEAK_WIFI = "weak_wifi"
LOW_STORAGE_TAG = "low_storage"

#: The flags, in the order the filter and the dashboard list them.
FILTER_OPTIONS: tuple[tuple[str, str], ...] = (
    (RESTARTED, f"Restarted more than {RESTARTS_24H} times in 24 h"),
    (HOT, f"Battery {HOT_C:.0f} °C or hotter"),
    (BATTERY_BAD, "Battery health not good"),
    (ON_CHARGER_TAG, f"On the charger {ON_CHARGER:.0%} of the last 7 days"),
    (WEAK_WIFI, f"Weak Wi-Fi (below {WEAK_WIFI_DBM} dBm)"),
    (LOW_STORAGE_TAG, f"Less than {LOW_STORAGE:.0%} storage free"),
)


@dataclass(frozen=True)
class Facts:
    battery_temperature: float | None = None
    battery_health: str | None = None
    wifi_rssi: int | None = None
    storage_free_percent: float | None = None
    restarts_24h: int | None = None
    charger_share_7d: float | None = None
    charger_samples_7d: int | None = None
    blocked_lookups_24h: int | None = None


def facts(device: Device) -> Facts:
    report = device.health or {}
    battery = report.get("battery") or {}
    storage = report.get("storage") or {}
    kept = device.fleet_health or {}
    free = None
    if storage.get("total_bytes"):
        free = round(100 * storage["free_bytes"] / storage["total_bytes"], 1)
    return Facts(
        battery_temperature=battery.get("temperature_c"),
        battery_health=battery.get("health"),
        wifi_rssi=(report.get("wifi") or {}).get("rssi_dbm"),
        storage_free_percent=free,
        restarts_24h=kept.get("restarts_24h"),
        charger_share_7d=kept.get("charger_share_7d"),
        charger_samples_7d=kept.get("charger_samples_7d"),
        blocked_lookups_24h=kept.get("blocked_lookups_24h"),
    )


def tags(f: Facts) -> list[str]:
    out: list[str] = []
    if f.restarts_24h is not None and f.restarts_24h > RESTARTS_24H:
        out.append(RESTARTED)
    if f.battery_temperature is not None and f.battery_temperature >= HOT_C:
        out.append(HOT)
    if f.battery_health is not None and f.battery_health not in ("good", "unknown"):
        out.append(BATTERY_BAD)
    if (f.charger_share_7d is not None and (f.charger_samples_7d or 0) >= MIN_SAMPLES
            and f.charger_share_7d >= ON_CHARGER):
        out.append(ON_CHARGER_TAG)
    if f.wifi_rssi is not None and f.wifi_rssi < WEAK_WIFI_DBM:
        out.append(WEAK_WIFI)
    if f.storage_free_percent is not None and f.storage_free_percent < LOW_STORAGE * 100:
        out.append(LOW_STORAGE_TAG)
    return out


def refresh(session: Session, device: Device, now: datetime) -> dict:
    """Work out the three table-backed facts and keep them on the device."""
    day = now - timedelta(hours=24)
    restarts = session.scalar(select(func.count()).select_from(DeviceEvent).where(
        DeviceEvent.device_id == device.id, DeviceEvent.kind == "boot", DeviceEvent.at >= day)) or 0
    # ✅ W534 hardware: plugged-in tablets at 100 % report "not charging" (Android's
    # isCharging is false once the battery is full), so a reading is on the
    # charger when it has a power source; the charging flag is used only for a
    # reading without one.
    plugged = or_(and_(DeviceHealthSample.plug.is_not(None), DeviceHealthSample.plug != "none"),
                  and_(DeviceHealthSample.plug.is_(None), DeviceHealthSample.charging.is_(True)))
    charging = session.execute(select(
        func.count(),
        func.count().filter(plugged),
    ).where(DeviceHealthSample.device_id == device.id, DeviceHealthSample.at >= now - timedelta(days=7),
            or_(DeviceHealthSample.plug.is_not(None), DeviceHealthSample.charging.is_not(None)))).one()
    blocked = session.scalar(select(func.coalesce(func.sum(DeviceWebEvent.lookups), 0)).where(
        DeviceWebEvent.device_id == device.id, DeviceWebEvent.blocked.is_(True),
        DeviceWebEvent.looked_up_at >= day)) or 0
    total, on = charging
    kept = {
        "restarts_24h": int(restarts),
        "charger_samples_7d": int(total),
        "charger_share_7d": round(on / total, 3) if total else None,
        "blocked_lookups_24h": int(blocked),
        "at": now.isoformat(),
    }
    device.fleet_health = kept
    return kept
