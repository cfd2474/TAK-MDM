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

"""A device's health report in plain words, for its page (W532, issue #9).

Pure: the stored report in, lines and tones out. `device_sections._health`
lays them out. A part the device did not report is simply not there; nothing
is shown as zero.
"""

from __future__ import annotations

from dataclasses import dataclass, field

#: Above this, a battery is running hot (°C). Most phones throttle charging
#: from about 45 °C.
HOT_C = 45.0
#: Weaker than this, Wi-Fi is poor (dBm).
WEAK_WIFI_DBM = -75
#: Less free than this share of storage is low.
LOW_STORAGE = 0.10

_HEALTH = {
    "good": "Good", "overheat": "Overheating", "dead": "Dead", "over_voltage": "Over voltage",
    "unspecified_failure": "Failed", "cold": "Too cold", "unknown": "Unknown",
}
_PLUG = {"none": "on battery", "ac": "AC charger", "usb": "USB", "wireless": "wireless charger",
         "dock": "dock"}


@dataclass(frozen=True)
class Line:
    label: str
    value: str
    #: "", "good", "warn" or "bad": the pill colours.
    tone: str = ""


@dataclass(frozen=True)
class HealthView:
    lines: list[Line] = field(default_factory=list)

    def get(self, label: str) -> Line | None:
        return next((line for line in self.lines if line.label == label), None)


def size(value: int | None) -> str:
    if value is None:
        return ""
    for unit, scale in (("TB", 1e12), ("GB", 1e9), ("MB", 1e6)):
        if value >= scale:
            return f"{value / scale:.1f} {unit}"
    return f"{value} B"


def duration(seconds: int | None) -> str:
    if seconds is None:
        return ""
    days, rest = divmod(int(seconds), 86_400)
    hours, rest = divmod(rest, 3_600)
    minutes = rest // 60
    # "0 min" only when there is nothing larger to say.
    parts = [f"{days} d" if days else "", f"{hours} h" if hours else "",
             f"{minutes} min" if minutes or not (days or hours) else ""]
    return " ".join(p for p in parts if p)


def plug(value: str | None) -> str:
    if not value:
        return ""
    return " + ".join(_PLUG.get(p, p) for p in value.split("+"))


def battery_health(value: str | None) -> str:
    return _HEALTH.get(value or "", value or "")


def wifi_quality(rssi: int | None) -> str:
    if rssi is None:
        return ""
    return "good" if rssi >= -60 else ("fair" if rssi >= WEAK_WIFI_DBM else "weak")


def view(report: dict | None) -> HealthView | None:
    """None when the device never sent a health report (an agent before 0.136.0)."""
    if not report:
        return None
    lines: list[Line] = []
    battery = report.get("battery") or {}
    if battery.get("health"):
        lines.append(Line("Battery health", battery_health(battery["health"]),
                          "good" if battery["health"] == "good" else "bad"))
    if battery.get("temperature_c") is not None:
        temp = battery["temperature_c"]
        lines.append(Line("Battery temperature", f"{temp:.1f} °C", "warn" if temp >= HOT_C else ""))
    if battery.get("plug"):
        lines.append(Line("Power", plug(battery["plug"])))
    if battery.get("voltage_mv") is not None:
        lines.append(Line("Battery voltage", f"{battery['voltage_mv'] / 1000:.2f} V"))
    # ✅ W532 hardware: three Samsung tablets (Android 16) all report 0, one of
    # them after months of use, so 0 means "not counted", not a new battery.
    if battery.get("cycle_count"):
        lines.append(Line("Charge cycles", str(battery["cycle_count"])))

    wifi = report.get("wifi") or {}
    if wifi:
        parts = [wifi.get("ssid") or "", ]
        rssi = wifi.get("rssi_dbm")
        if rssi is not None:
            parts.append(f"{rssi} dBm ({wifi_quality(rssi)})")
        if wifi.get("link_mbps"):
            parts.append(f"{wifi['link_mbps']} Mbps")
        if wifi.get("frequency_mhz"):
            parts.append(f"{wifi['frequency_mhz'] / 1000:.1f} GHz")
        tone = "warn" if rssi is not None and rssi < WEAK_WIFI_DBM else ""
        lines.append(Line("Wi-Fi", " · ".join(p for p in parts if p), tone))
        if wifi.get("bssid"):
            lines.append(Line("Access point", wifi["bssid"]))

    for sim in report.get("cellular") or []:
        slot = sim.get("slot")
        label = f"Signal, SIM {slot + 1}" if slot is not None else "Signal"
        parts = []
        if sim.get("level") is not None:
            parts.append(f"{sim['level']} of 4 bars")
        if sim.get("dbm") is not None:
            parts.append(f"{sim['dbm']} dBm")
        lines.append(Line(label, " · ".join(parts), "warn" if sim.get("level") is not None and sim["level"] <= 1
                          else ""))

    storage = report.get("storage") or {}
    if storage:
        free, total = storage["free_bytes"], storage["total_bytes"]
        share = free / total if total else 0
        lines.append(Line("Storage", f"{size(free)} free of {size(total)} ({share:.0%})",
                          "warn" if share < LOW_STORAGE else ""))
    memory = report.get("memory") or {}
    if memory:
        lines.append(Line("Memory", f"{size(memory['available_bytes'])} free of {size(memory['total_bytes'])}"))
    if report.get("uptime_s") is not None:
        lines.append(Line("Up for", duration(report["uptime_s"])))
    if report.get("boot_count") is not None:
        lines.append(Line("Restarts since setup", str(report["boot_count"])))
    return HealthView(lines)
