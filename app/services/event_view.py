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

"""A device event in plain words, for its page (W533, issue #9).

Pure: the event's kind and detail in, one line out. An unknown kind or a
detail this does not know is shown as it is, never hidden.
"""

from __future__ import annotations

from app.services.health_view import duration, plug

_SOURCES = {"agent": "Device", "server": "ATLAS", "security_log": "Security log"}
_REASONS = {
    "crash": "it crashed", "crash_native": "it crashed (native code)", "anr": "it stopped responding",
    "low_memory": "Android needed the memory", "signaled": "Android ended it",
    "user_requested": "someone force stopped it", "package_updated": "it was updated",
    "excessive_resource_usage": "it used too many resources", "initialization_failure": "it failed to start",
    "exit_self": "it ended itself", "other": "Android ended it",
}


def source(value: str) -> str:
    return _SOURCES.get(value, value)


def describe(kind: str, detail: dict | None) -> str:
    d = detail or {}
    parts: list[str] = []
    if kind == "boot":
        if d.get("previous_uptime_s") is not None:
            parts.append(f"after {duration(d['previous_uptime_s'])} up")
        if d.get("down_s") is not None:
            parts.append(f"off for {duration(d['down_s'])}")
        if "clean_shutdown" in d:
            parts.append("clean shutdown" if d["clean_shutdown"] else "no clean shutdown (power loss, crash or forced restart)")
        if d.get("boot_count") is not None:
            parts.append(f"restart {d['boot_count']} since setup")
    elif kind == "shutdown":
        if d.get("uptime_s") is not None:
            parts.append(f"after {duration(d['uptime_s'])} up")
    elif kind == "agent_exit":
        parts.append(_REASONS.get(d.get("reason", ""), d.get("reason", "")))
        if d.get("description"):
            parts.append(str(d["description"]))
    elif kind in ("charger_on", "charger_off"):
        if d.get("plug"):
            parts.append(plug(d["plug"]))
        if d.get("battery_level") is not None:
            parts.append(f"battery {d['battery_level']}%")
    elif kind in ("battery_low", "battery_hot"):
        if d.get("battery_level") is not None:
            parts.append(f"battery {d['battery_level']}%")
        if d.get("temperature_c") is not None:
            parts.append(f"{d['temperature_c']:.1f} °C")
    elif kind == "network_back":
        if d.get("gone_s") is not None:
            parts.append(f"no network for {duration(d['gone_s'])}")
    elif kind == "os_startup":
        if d.get("verified_boot"):
            parts.append(f"verified boot: {d['verified_boot']}")
        if d.get("dm_verity"):
            parts.append(f"dm-verity: {d['dm_verity']}")
    elif kind == "security_log":
        parts.append({"turned_on": "turned on", "turned_off": "turned off", "started": "started",
                      "stopped": "stopped", "buffer_nearly_full": "buffer nearly full"}.get(d.get("state", ""),
                                                                                           d.get("state", "")))
    elif kind == "apply_error":
        parts.extend(str(e) for e in (d.get("errors") or [])[:3])
    elif kind == "kiosk_unlocked":
        parts.append(str(d.get("warning", "")))
    elif kind == "agent_fault":
        parts.append(str(d.get("fault", "")))
    elif kind == "delivery_fault":
        parts.append(f"error {d.get('error', '?')} while answering its check-in; see the server log")
    elif kind == "compliance_changed":
        parts.append("now failing: " + str(d.get("failing", "")) if d.get("now") == "non_compliant"
                     else "now meets its rules")
    elif kind == "events_lost":
        parts.append(f"{d.get('count', '?')} older events were dropped on the device before they could be sent")
    else:
        parts.extend(f"{k}: {v}" for k, v in d.items())
    return " · ".join(p for p in parts if p)
