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

"""What devices say about their OS updates and fonts (W465 K2b).

The agent reports, at every check-in: a pending OS update (standard Android),
the fonts and font sizes the device has and which are active (Knox), Samsung's
two OS update switches (Knox), and the answer to the boot animation probe.

Two readers: the device page (`view`), and the SYSTEM_CONFIG policy editor's font picker
(`reported_fonts`), which can only offer fonts some device has said it has.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Device


#: W466a: Samsung's USB connection type codes, as the device page says them.
_USB = {0: "device default", 1: "MTP (file transfer)", 2: "PTP (photo transfer)", 3: "MIDI",
        4: "charging only", 5: "tethering"}


#: W466b: how the device page names a Knox switch.
SWITCH_LABELS = {
    "allow_cellular_data": "cellular data", "allow_bluetooth_discoverable": "Bluetooth discoverable",
    "allow_tethering": "hotspot and tethering", "allow_usb_tethering": "USB tethering",
    "allow_data_roaming": "data while roaming", "allow_roaming_push": "WAP push while roaming",
    "allow_roaming_sync": "data sync while roaming", "allow_roaming_voice_calls": "voice calls while roaming",
    # W466c
    "allow_power_off": "power off", "allow_microphone": "microphone",
    "allow_settings_changes": "Settings changes", "allow_clipboard": "clipboard",
    "allow_share_list": "Share menu", "allow_smart_clip": "Smart select",
    # W466d
    "allow_usb_host_storage": "USB host (OTG)", "allow_sd_card_write": "SD card write",
    # W466f
    "allow_firmware_recovery": "firmware recovery",
    # W473
    "allow_power_saving_mode": "power saving mode", "allow_data_saver": "Data Saver",
    "allow_dont_keep_activities": "Don't keep activities", "allow_background_process_limit": "background process limit",
    # W477
    "allow_bluetooth_pairing": "Bluetooth pairing", "allow_ble": "Bluetooth Low Energy",
    "allow_wifi_scanning": "Wi-Fi scanning", "allow_device_speaker": "built-in speaker",
}


@dataclass(frozen=True)
class BlockedLookup:
    """W486a: a domain the Knox filter blocked, for the device page."""

    domain: str
    app: str | None
    at: datetime | None


#: W562: `SystemUpdatePolicy` type codes, as the device page says them.
#: W562: the first agent that knows `install_os_update` (Install waiting OS
#: update now). The device page and bulk actions both read it (W566).
OS_INSTALL_MIN_AGENT = (0, 148, 0)

_SCHEDULE = {1: "automatic", 2: "daily window", 3: "postponed 30 days"}


@dataclass(frozen=True)
class OsUpdate:
    """W562 (issue #26): the OS update state the device has now, not the policy's."""

    #: e.g. "daily window 02:00–03:00 (device time)"; None: no schedule set.
    schedule: str | None
    firmware: str | None
    security_patch: str | None
    #: True when the waiting update is a security patch; None: unknown.
    pending_patch: bool | None
    #: When Samsung's own updater last checked for firmware; None off Samsung.
    samsung_last_checked: datetime | None
    #: "Install waiting OS update now" holds the schedule at automatic until then.
    install_now_until: datetime | None
    #: The schedule is automatic or a window, but Knox firmware auto-update is
    #: off and nothing is waiting: Samsung will not download by itself (W562).
    download_hint: bool


@dataclass(frozen=True)
class View:
    pending_update_since: datetime | None
    active_font: str | None
    active_font_size: float | None
    ota_allowed: bool | None
    firmware_auto_update: bool | None
    boot_animation_probe: str | None
    boot_animation: str | None
    shutdown_animation: str | None
    auto_startup: bool | None
    auto_shutdown_on_usb_removal: bool | None
    usb_connection_type: str | None
    battery_exceptions: tuple[str, ...]
    time_format_probe: str | None
    #: W472: the NFC probe's answer, verbatim (not shown on the page, W474).
    nfc_probe: str | None
    #: W474: NFC as Knox reads it back, e.g. "on, locked".
    nfc_samsung: str | None
    #: W466b: the Knox switches that are blocked on the device, by label.
    blocked_switches: tuple[str, ...]
    #: W466d: the only USB device classes Knox lets through; None: no list.
    usb_allowed_classes: str | None
    reported_at: datetime | None
    #: W483: why OEM settings were skipped; None when they were applied.
    oem_skipped: str | None = None
    #: W486a: the domain filter's state, and the latest blocked lookups.
    domain_filter: str | None = None
    blocked_domains: tuple[BlockedLookup, ...] = ()
    #: W562: None from an agent older than 0.148.
    os_update: OsUpdate | None = None


def view(report: dict | None, reported_at: datetime | None) -> View | None:
    """None when the device never reported (an older agent)."""
    if not report:
        return None
    pending = _instant(report.get("pending_update_since"))
    return View(
        pending_update_since=pending,
        active_font=report.get("active_font") or None,
        active_font_size=report.get("active_font_size"),
        ota_allowed=report.get("ota_allowed"),
        firmware_auto_update=report.get("firmware_auto_update"),
        boot_animation_probe=report.get("boot_animation_probe") or None,
        boot_animation=report.get("boot_animation") or None,
        shutdown_animation=report.get("shutdown_animation") or None,
        auto_startup=report.get("auto_startup"),
        auto_shutdown_on_usb_removal=report.get("auto_shutdown_on_usb_removal"),
        usb_connection_type=_USB.get(report.get("usb_connection_type")),
        battery_exceptions=tuple(report.get("battery_exceptions") or ()),
        time_format_probe=report.get("time_format_probe") or None,
        nfc_probe=report.get("nfc_probe") or None,
        nfc_samsung=report.get("nfc_samsung") or None,
        blocked_switches=tuple(
            SWITCH_LABELS.get(key, key) for key, allowed in sorted((report.get("switches") or {}).items())
            if allowed is False),
        usb_allowed_classes=_usb_classes(report.get("usb_allowed_classes")),
        reported_at=reported_at,
        oem_skipped=report.get("oem_skipped") or None,
        domain_filter=report.get("domain_filter") or None,
        blocked_domains=_blocked(report.get("blocked_domains")),
        os_update=_os_update(report.get("os_update"), report.get("firmware_auto_update"), pending),
    )


def _instant(millis: object) -> datetime | None:
    """Epoch milliseconds → UTC, or None for anything else."""
    if isinstance(millis, bool) or not isinstance(millis, (int, float)) or millis <= 0:
        return None
    try:
        return datetime.fromtimestamp(millis / 1000, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


def _hhmm(minutes: object) -> str | None:
    if isinstance(minutes, bool) or not isinstance(minutes, int) or not 0 <= minutes < 24 * 60:
        return None
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _os_update(raw: object, auto_download: object, pending: datetime | None) -> OsUpdate | None:
    if not isinstance(raw, dict):
        return None
    code = raw.get("schedule")
    schedule = _SCHEDULE.get(code) if isinstance(code, int) and not isinstance(code, bool) else None
    if code == 2:
        start, end = _hhmm(raw.get("window_start")), _hhmm(raw.get("window_end"))
        if start and end:
            schedule = f"daily window {start}–{end} (device time)"

    def text(key: str) -> str | None:
        value = raw.get(key)
        return value if isinstance(value, str) and value.strip() else None

    patch = raw.get("pending_patch")
    return OsUpdate(
        schedule=schedule,
        firmware=text("firmware"),
        security_patch=text("security_patch"),
        pending_patch=patch if isinstance(patch, bool) else None,
        samsung_last_checked=_instant(raw.get("samsung_last_checked")),
        install_now_until=_instant(raw.get("install_now_until")),
        download_hint=code in (1, 2) and auto_download is False and pending is None,
    )


def _blocked(entries: object) -> tuple[BlockedLookup, ...]:
    """W486a: the report's entries, newest first, with Samsung's milliseconds."""
    if not isinstance(entries, list):
        return ()
    out = []
    for e in entries:
        if not isinstance(e, dict) or not e.get("domain"):
            continue
        at = None
        if isinstance(e.get("at"), (int, float)) and e["at"] > 0:
            try:
                at = datetime.fromtimestamp(e["at"] / 1000, tz=timezone.utc)
            except (OverflowError, OSError, ValueError):
                at = None
        out.append(BlockedLookup(str(e["domain"]), e.get("app") or None, at))
    return tuple(out)


def _usb_classes(names: object) -> str | None:
    """W466d: "Audio, Storage" for the device page; None when no list is set."""
    if not isinstance(names, list):
        return None
    from app.policies.specs.knox_controls import UsbClass

    labels = {"AUD": "audio", "CDC": "network and modem", "COM": "communications", "HID": "HID",
              "MAS": "storage", "MIS": "miscellaneous", "STI": "camera", "VEN": "vendor-specific",
              "WIR": "wireless adapter"}
    known = [labels[n] for n in names if n in UsbClass.__members__]
    return ", ".join(known) if known else "hubs only"


def device_label(device: Device) -> str:
    """How the console names a device: its name with the serial, or the serial."""
    return f"{device.name} ({device.serial_number})" if device.name else device.serial_number


def reported_fonts(session: Session) -> list[dict]:
    """Every font any device reported, each once, with the devices that have it.

    Sorted by font name, and each font's devices by label. Operator,
    2026-11-10: "show next to each font name, the device(s) that reported it".
    """
    fonts: dict[str, set[str]] = {}
    for device in session.scalars(select(Device).where(Device.system_report.is_not(None))):
        for name in (device.system_report or {}).get("fonts") or []:
            if isinstance(name, str) and name.strip():
                fonts.setdefault(name.strip(), set()).add(device_label(device))
    return [
        {"name": name, "devices": sorted(devices, key=str.lower)}
        for name, devices in sorted(fonts.items(), key=lambda item: item[0].lower())
    ]
