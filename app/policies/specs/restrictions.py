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

"""RESTRICTIONS policy spec.

Every boolean here is phrased as an *allow* so that MOST_RESTRICTIVE is a plain
logical AND. Naming a field ``disallow_x`` would invert the meaning of the strategy
and is the kind of subtle trap that produces a permissive fleet by accident.

Field ``title`` / ``description`` / ``json_schema_extra`` drive the form-driven
editor (W10). ``ui_group`` buckets fields into sections; ``ui_true`` / ``ui_false``
are the words shown for an allow-boolean's two managed states.
"""

from __future__ import annotations

import enum
from typing import Annotated, Any

from pydantic import Field, model_validator

from app.policies.specs.base import PolicySpec
from app.policies.strategies import Merge, MergeStrategy

_DENY_WINS = Merge(MergeStrategy.MOST_RESTRICTIVE)


def _allow(title: str, group: str, description: str = ""):
    """An allow-boolean field with its form metadata. ⚠️ No Knox field lives here
    (W468): Samsung-only controls are in Knox Configurations (`knox_controls`)."""
    extra = {"ui_group": group, "ui_true": "Allowed", "ui_false": "Blocked"}
    return Field(default=None, title=title, description=description, json_schema_extra=extra)


class RadioMode(str, enum.Enum):
    """What a policy wants from Wi-Fi or Bluetooth (W364)."""

    ALLOW = "allow"
    BLOCK = "block"
    KEEP_ON = "keep_on"


class VolumeMode(str, enum.Enum):
    """W547 (issue #22): how a stream's level is kept. None with a level: Hold."""

    SET = "set"
    AT_LEAST = "at_least"
    HOLD = "hold"


_VOLUME_MODE_LABELS = {
    "SET": "Set (the user may change it after)",
    "AT_LEAST": "At least (put back only when lower)",
    "HOLD": "Hold (put back on any change)",
}


def _volume_mode(stream: str):
    return Field(
        default=None,
        title=f"{stream}: how it is kept",
        description=(
            "Set: the level is set when the policy arrives; the user may change it "
            "after. At least: the user may raise it; a lower level is put back. "
            "Hold: any change is put back within seconds. Empty: Hold."
        ),
        json_schema_extra={"ui_group": _VOLUME, "ui_choice_labels": _VOLUME_MODE_LABELS},
    )


#: W547: every stream a policy can keep, as (level field, mode field, name).
VOLUME_STREAMS = (
    ("ringer_volume_percent", "ringer_volume_mode", "Ringer"),
    ("notification_volume_percent", "notification_volume_mode", "Notifications"),
    ("alarm_volume_percent", "alarm_volume_mode", "Alarms"),
    ("system_volume_percent", "system_volume_mode", "System sounds"),
    ("media_volume_percent", "media_volume_mode", "Media"),
    ("voice_call_volume_percent", "voice_call_volume_mode", "Voice calls"),
    ("dtmf_volume_percent", "dtmf_volume_mode", "Dial pad tones"),
)


#: W547: streams Android often moves together (one level for all of them).
_LINKED_VOLUMES = frozenset({"ringer_volume_percent", "notification_volume_percent", "system_volume_percent"})


class NfcMode(str, enum.Enum):
    """NFC has no "keep on" here: a Device Owner cannot turn NFC on without Knox
    (`NfcAdapter.enable` needs WRITE_SECURE_SETTINGS). W472: Keep on (and Off and
    locked on older Samsung devices) is Knox Configurations › Radios › NFC (Samsung)."""

    ALLOW = "allow"
    BLOCK = "block"


class Weekday(str, enum.Enum):
    """W512: the days a scheduled restart runs."""

    MONDAY = "MONDAY"
    TUESDAY = "TUESDAY"
    WEDNESDAY = "WEDNESDAY"
    THURSDAY = "THURSDAY"
    FRIDAY = "FRIDAY"
    SATURDAY = "SATURDAY"
    SUNDAY = "SUNDAY"


class EventSeverity(str, enum.Enum):
    """W533 (issue #9): the lowest severity of device event a policy keeps."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class EventKind(str, enum.Enum):
    """W533: the device events a policy may choose not to keep."""

    BOOT = "boot"
    SHUTDOWN = "shutdown"
    AGENT_EXIT = "agent_exit"
    CHARGER_ON = "charger_on"
    CHARGER_OFF = "charger_off"
    BATTERY_LOW = "battery_low"
    BATTERY_HOT = "battery_hot"
    NETWORK_LOST = "network_lost"
    NETWORK_BACK = "network_back"
    APPLY_ERROR = "apply_error"
    KIOSK_UNLOCKED = "kiosk_unlocked"
    KIOSK_RETURNED = "kiosk_returned"
    AGENT_FAULT = "agent_fault"
    COMPLIANCE_CHANGED = "compliance_changed"
    OS_STARTUP = "os_startup"
    OS_SHUTDOWN = "os_shutdown"


class OsUpdateMode(enum.IntEnum):
    """`SystemUpdatePolicy`'s three kinds. Mirrored by the agent (W465 K2b; in
    Restrictions since W481)."""

    AUTOMATIC = 1
    DAILY_WINDOW = 2
    POSTPONE_30_DAYS = 3


_TIME = r"^([01][0-9]|2[0-3]):[0-5][0-9]$"
_UPDATES = "OS updates"
_EVENTS = "Device events"


#: ⚠️ Higher rank wins for the radios and volumes (operator, W364), not most
#: restrictive: a "keep on" in a higher-ranked policy must beat a "block" below it.
_RANK_WINS = Merge(MergeStrategy.HIGHEST_RANK)

_RADIOS = "Radios"
_DEVICE = "Device controls"
_DATE = "Date and time"
_VOLUME = "Volume"


def _volume(title: str, description: str):
    """A forced volume: off means not managed, on holds the slider's level."""
    return Field(
        default=None,
        ge=0,
        le=100,
        title=title,
        description=description,
        json_schema_extra={"ui_group": _VOLUME, "ui_control": "percent_slider", "ui_unit": "%"},
    )


class RestrictionsSpec(PolicySpec):
    allow_camera: Annotated[bool | None, _DENY_WINS] = _allow(
        "Camera", "Device functionality"
    )
    allow_screen_capture: Annotated[bool | None, _DENY_WINS] = _allow(
        "Screen capture", "Device functionality"
    )
    allow_safe_mode: Annotated[bool | None, _DENY_WINS] = _allow(
        "Safe mode", "Device functionality",
        "Booting into safe mode disables device-admin apps.",
    )
    allow_factory_reset: Annotated[bool | None, _DENY_WINS] = _allow(
        "Factory reset", "Device functionality"
    )
    allow_developer_options: Annotated[bool | None, _DENY_WINS] = _allow(
        "Developer options", "Device functionality",
        "Also gates USB/wireless debugging.",
    )
    allow_install_unknown_sources: Annotated[bool | None, _DENY_WINS] = _allow(
        "Install from unknown sources", "Device functionality"
    )

    allow_outgoing_calls: Annotated[bool | None, _DENY_WINS] = _allow(
        "Outgoing calls", "Network & communication"
    )
    allow_location_services: Annotated[bool | None, _DENY_WINS] = _allow(
        "Location services", "Network & communication"
    )
    allow_sms: Annotated[bool | None, _DENY_WINS] = _allow(
        "SMS and MMS", "Network & communication",
        "Blocked: the device cannot send or receive text messages. Standard Android "
        "(Knox's own SMS calls are deprecated).",
    )
    allow_usb_file_transfer: Annotated[bool | None, _DENY_WINS] = _allow(
        "USB file transfer", "Network & communication",
        "MTP/PTP access to device storage over USB.",
    )

    allow_credential_configuration: Annotated[bool | None, _DENY_WINS] = _allow(
        "Credential configuration", "Network & communication",
        "Whether the user may manage certificates in Settings. ⚠️ It blocks the "
        "whole credentials screen, so the user cannot add or remove their "
        "own certificates either — not just ones an administrator placed.",
    )

    # ----------------------------------------------------------------------- #
    # Radios (W364)
    # ----------------------------------------------------------------------- #

    wifi_mode: Annotated[RadioMode | None, _RANK_WINS] = Field(
        default=None,
        title="Wi-Fi",
        description=(
            "Allow: the user may turn Wi-Fi on and off. Block: Wi-Fi is turned off "
            "and cannot be turned on. Keep on: Wi-Fi is turned on and cannot be "
            "turned off. Block and Keep on also stop airplane mode changing Wi-Fi. "
            "If policies disagree, the higher-ranked one wins. ⚠️ Block cuts off a "
            "device that has no other connection (a Wi-Fi-only tablet, or a phone "
            "without a SIM): it can no longer reach ATLAS, so it never receives the "
            "policy that lifts the block, and it has to be factory reset."
        ),
        json_schema_extra={"ui_group": _RADIOS},
    )
    bluetooth_mode: Annotated[RadioMode | None, _RANK_WINS] = Field(
        default=None,
        title="Bluetooth",
        description=(
            "Allow: the user may turn Bluetooth on and off. Block: Bluetooth is "
            "turned off and cannot be used. Keep on: Bluetooth is turned on, and "
            "turned straight back on if someone turns it off. If policies disagree, "
            "the higher-ranked one wins."
        ),
        json_schema_extra={"ui_group": _RADIOS},
    )
    nfc_mode: Annotated[NfcMode | None, _RANK_WINS] = Field(
        default=None,
        title="NFC",
        description=(
            "Allow: the user may turn NFC on and off. Block: NFC is turned off and "
            "cannot be turned on. ⚠️ Block needs Android 15 or later; an older "
            "device reports that it could not apply it. A device without NFC "
            "ignores it. When Block is lifted, Samsung devices turn NFC back on by "
            "themselves. To keep NFC on, use Knox Configurations › Radios › NFC (Samsung) "
            "(Samsung Knox only), which takes the place of this setting on Samsung devices."
        ),
        json_schema_extra={"ui_group": _RADIOS},
    )

    # W466b. Knox's `allowAirplaneMode` is deprecated; Android's
    # DISALLOW_AIRPLANE_MODE does it on every device. The Knox radio items moved
    # to Knox Configurations › Radios (W468).
    allow_airplane_mode: Annotated[bool | None, _DENY_WINS] = _allow(
        "Airplane mode", _RADIOS,
        "Blocked: the user cannot turn airplane mode on or off. Standard Android, so "
        "it works on every device.")

    # ----------------------------------------------------------------------- #
    # Device controls (W466c). Standard Android, where Knox's own call is
    # deprecated. The Knox ones are in Knox Configurations › Device controls.
    # ----------------------------------------------------------------------- #

    allow_status_bar: Annotated[bool | None, _DENY_WINS] = _allow(
        "Status bar expansion", _DEVICE,
        "Blocked: the user cannot pull down notifications or quick settings. Standard "
        "Android, so it works on every device.")
    allow_add_users: Annotated[bool | None, _DENY_WINS] = _allow(
        "Add users", _DEVICE,
        "Blocked: no new user or guest can be added. Standard Android.")
    allow_backup: Annotated[bool | None, _DENY_WINS] = _allow(
        "Backup", _DEVICE,
        "Allowed: the device may back up to the user's Google account. A managed "
        "device starts with backup off. Standard Android.")
    allow_apps_control: Annotated[bool | None, _DENY_WINS] = _allow(
        "Force stop and clear data", _DEVICE,
        "Blocked: in App info, Force stop, Clear data and Uninstall are refused for "
        "every app. Standard Android. The web filter also blocks this while it runs.")

    # ----------------------------------------------------------------------- #
    # OS updates (W481). Standard Android `setSystemUpdatePolicy`: every device,
    # Knox on or off. Samsung's own update switches are in Knox Configurations.
    # ----------------------------------------------------------------------- #

    os_update_mode: Annotated[OsUpdateMode | None, _RANK_WINS] = Field(
        default=None,
        title="When to install OS updates",
        description=(
            "Automatic installs an update as soon as it is ready. Daily window installs "
            "it only between the two times below. Postpone holds it for up to 30 days. "
            "Standard Android: works on every device. Samsung's Block OS updates (Knox "
            "Configurations) wins over any schedule. On Samsung the schedule only installs "
            "an update that is already downloaded: to make Samsung download by itself, also "
            "turn on Download OS updates automatically (Knox Configurations)."
        ),
        json_schema_extra={"ui_group": _UPDATES},
    )
    os_update_window_start: Annotated[str | None, _RANK_WINS] = Field(
        default=None, pattern=_TIME, title="Daily window starts",
        description="24-hour device time, e.g. 01:00. Only with Daily window.",
        json_schema_extra={"ui_group": _UPDATES},
    )
    os_update_window_end: Annotated[str | None, _RANK_WINS] = Field(
        default=None, pattern=_TIME, title="Daily window ends",
        description="24-hour device time, e.g. 04:00. May be past midnight.",
        json_schema_extra={"ui_group": _UPDATES},
    )

    #: W512: a restart on chosen days, at a moment inside a window (device time),
    #: so a fleet does not all restart in the same second. The agent schedules
    #: it itself and skips it during a phone call.
    scheduled_restart_days: Annotated[list[Weekday] | None, _RANK_WINS] = Field(
        default=None, title="Scheduled restart days",
        description="The device restarts on these days, once a day. With the time below.",
        json_schema_extra={"ui_group": _UPDATES, "ui_control": "enum_set", "ui_choice_labels": {
            "MONDAY": "Mon", "TUESDAY": "Tue", "WEDNESDAY": "Wed", "THURSDAY": "Thu",
            "FRIDAY": "Fri", "SATURDAY": "Sat", "SUNDAY": "Sun"}},
    )
    scheduled_restart_time: Annotated[str | None, _RANK_WINS] = Field(
        default=None, pattern=_TIME, title="Scheduled restart from",
        description=(
            "24-hour device time, e.g. 03:00. Each device restarts at its own moment "
            "inside the window that starts here. A restart that meets a phone call is "
            "tried again later in the window. Needs agent 0.134.0 or later."
        ),
        json_schema_extra={"ui_group": _UPDATES},
    )
    scheduled_restart_window_minutes: Annotated[int | None, _RANK_WINS] = Field(
        default=None, ge=15, le=240, title="Restart window (minutes)",
        description="How long after the time above a device may restart. Empty means 60.",
        json_schema_extra={"ui_group": _UPDATES, "ui_unit": "minutes"},
    )

    # --- W533 (issue #9): the device event log ------------------------------- #

    #: MAX: the policy that must keep events longest gets it.
    event_retention_days: Annotated[int | None, Merge(MergeStrategy.MAX)] = Field(
        default=None, ge=1, le=3650, title="Keep device events for",
        description=(
            "Days to keep these devices' events (restarts, shutdowns, charger, "
            "battery, network, agent stops, policy errors). Empty uses Admin › Location "
            "› Keep device events for (30 days unless changed). When policies stack, "
            "the longest wins."
        ),
        json_schema_extra={"ui_group": _EVENTS, "ui_unit": "days"},
    )
    #: Higher rank wins: the choice is ordered by meaning, not by name.
    event_min_severity: Annotated[EventSeverity | None, _RANK_WINS] = Field(
        default=None, title="Lowest severity kept",
        description=(
            "Information keeps everything; Warning keeps warnings and errors; Error "
            "keeps only errors. Empty keeps everything."
        ),
        json_schema_extra={"ui_group": _EVENTS, "ui_choice_labels": {
            "info": "Information", "warning": "Warning", "error": "Error"}},
    )
    #: INTERSECT: a kind is dropped only when every policy drops it.
    event_kinds_off: Annotated[list[EventKind] | None, Merge(MergeStrategy.INTERSECT)] = Field(
        default=None, title="Events not kept",
        description="Kinds of event these devices do not keep, for example charger events on docked kiosks.",
        json_schema_extra={"ui_group": _EVENTS, "ui_control": "enum_set", "ui_choice_labels": {
            "boot": "Restarted", "shutdown": "Shut down", "agent_exit": "Agent stopped",
            "charger_on": "Charger connected", "charger_off": "Charger removed",
            "battery_low": "Battery low", "battery_hot": "Battery hot",
            "network_lost": "Network lost", "network_back": "Network back",
            "apply_error": "Policy error", "kiosk_unlocked": "Kiosk unlocked",
            "kiosk_returned": "Returned to kiosk",
            "agent_fault": "Agent fault", "compliance_changed": "Compliance changed",
            "os_startup": "Android started", "os_shutdown": "Android shut down"}},
    )
    #: MAX: on wins. 📖 Security logging (Device Owner, fully managed devices).
    security_logging: Annotated[bool | None, Merge(MergeStrategy.MAX)] = Field(
        default=None, title="Security logging",
        description=(
            "On: Android's own security log records each start and shutdown of "
            "Android, even when the ATLAS agent is not running, and the device page "
            "shows them as events. ATLAS keeps only those entries. Fully managed "
            "devices only; paused while a user or profile ATLAS does not manage is "
            "on the device. Needs agent 0.137.0 or later."
        ),
        json_schema_extra={"ui_group": _EVENTS, "ui_true": "On", "ui_false": "Off"},
    )

    @model_validator(mode="after")
    def _a_volume_mode_needs_its_level(self) -> "RestrictionsSpec":
        """W547: a mode says how a level is kept; with no level it means nothing."""
        for level, mode, name in VOLUME_STREAMS:
            if getattr(self, mode) is not None and getattr(self, level) is None:
                raise ValueError(f"{name}: choose a volume level, or leave how it is kept empty")
        return self

    @model_validator(mode="after")
    def _linked_streams_agree(self) -> "RestrictionsSpec":
        """W547: Ringer, Notifications and System sounds move together on many
        devices (seen on the emulator: setting System moved Notifications); two
        different levels would be put back against each other for ever."""
        levels = {name: getattr(self, level) for level, _, name in VOLUME_STREAMS
                  if level in _LINKED_VOLUMES and getattr(self, level) is not None}
        if len(set(levels.values())) > 1:
            raise ValueError(
                f"{', '.join(levels)} volume must have the same level: many devices "
                "link them, and different levels would keep changing each other"
            )
        return self

    @model_validator(mode="after")
    def _a_scheduled_restart_has_days_and_a_time(self) -> "RestrictionsSpec":
        """W512: days and a time together; a window only with them."""
        days, at = self.scheduled_restart_days, self.scheduled_restart_time
        if bool(days) != bool(at):
            raise ValueError("a scheduled restart needs both its days and its time")
        if self.scheduled_restart_window_minutes is not None and not at:
            raise ValueError("a restart window is only used with a scheduled restart")
        return self

    @model_validator(mode="after")
    def _the_schedule_says_one_thing(self) -> "RestrictionsSpec":
        """A window needs both ends and only goes with Daily window."""
        window = (self.os_update_window_start, self.os_update_window_end)
        if self.os_update_mode is OsUpdateMode.DAILY_WINDOW:
            if None in window:
                raise ValueError("Daily window needs a start and an end time")
            if window[0] == window[1]:
                raise ValueError("the daily window must not start and end at the same time")
        elif any(window):
            raise ValueError("a daily window start or end is only used with Daily window")
        return self

    # ----------------------------------------------------------------------- #
    # Date and time (W466e). Standard Android; Knox's own calls are deprecated.
    # The 24-hour format is Knox only, so it is in Knox Configurations.
    # ----------------------------------------------------------------------- #

    #: ⚠️ MAX: one policy forcing automatic time on is enough.
    auto_time: Annotated[bool | None, Merge(MergeStrategy.MAX)] = Field(
        default=None,
        title="Automatic date and time",
        description=(
            "On: the device takes the date and time from the network. Off: the "
            "device uses the time set on it. To stop the user changing it back, "
            "also block Change date and time. ⚠️ A device with the wrong time can "
            "fail to connect to ATLAS, because certificates have dates."
        ),
        json_schema_extra={"ui_group": _DATE, "ui_true": "On", "ui_false": "Off"},
    )
    allow_date_time_changes: Annotated[bool | None, _DENY_WINS] = _allow(
        "Change date and time", _DATE,
        "Blocked: the user cannot change the date, time, time zone or automatic time.",
    )

    # ----------------------------------------------------------------------- #
    # Volume (W364)
    # ----------------------------------------------------------------------- #

    # W547 (issue #22): seven streams, each with a level and how it is kept.
    ringer_volume_percent: Annotated[int | None, _RANK_WINS] = _volume(
        "Ringer volume",
        "The ringer's level. With Hold, a change on the device is put back within "
        "seconds, including a switch to vibrate or silent.",
    )
    ringer_volume_mode: Annotated[VolumeMode | None, _RANK_WINS] = _volume_mode("Ringer")
    notification_volume_percent: Annotated[int | None, _RANK_WINS] = _volume(
        "Notifications volume",
        "Notification sounds, which some alarm apps use. ⚠️ Many devices link it to "
        "the ringer and system sounds (Samsung: Use Ring volume for notifications): "
        "when more than one of them is managed they must have the same level.",
    )
    notification_volume_mode: Annotated[VolumeMode | None, _RANK_WINS] = _volume_mode("Notifications")
    alarm_volume_percent: Annotated[int | None, _RANK_WINS] = _volume(
        "Alarms volume",
        "Alarms and alerts. With Hold, a change on the device is put back within "
        "seconds.",
    )
    alarm_volume_mode: Annotated[VolumeMode | None, _RANK_WINS] = _volume_mode("Alarms")
    system_volume_percent: Annotated[int | None, _RANK_WINS] = _volume(
        "System sounds volume",
        "Touch sounds, screen lock and charging sounds. ⚠️ Linked to the ringer on "
        "many devices: give them the same level.",
    )
    system_volume_mode: Annotated[VolumeMode | None, _RANK_WINS] = _volume_mode("System sounds")
    media_volume_percent: Annotated[int | None, _RANK_WINS] = _volume(
        "Media volume",
        "Music, video and ATAK audio. With Hold, a change on the device is put back "
        "within seconds.",
    )
    media_volume_mode: Annotated[VolumeMode | None, _RANK_WINS] = _volume_mode("Media")
    voice_call_volume_percent: Annotated[int | None, _RANK_WINS] = _volume(
        "Voice calls volume",
        "The earpiece during a call. Leave it empty to let users change the volume "
        "during calls.",
    )
    voice_call_volume_mode: Annotated[VolumeMode | None, _RANK_WINS] = _volume_mode("Voice calls")
    dtmf_volume_percent: Annotated[int | None, _RANK_WINS] = _volume(
        "Dial pad tones volume", "The tones the dial pad plays.",
    )
    dtmf_volume_mode: Annotated[VolumeMode | None, _RANK_WINS] = _volume_mode("Dial pad tones")

    @model_validator(mode="before")
    @classmethod
    def _bluetooth_was_a_switch(cls, data: Any) -> Any:
        """Read the pre-W364 `allow_bluetooth` switch as `bluetooth_mode`.

        ⚠️ Specs are `extra="forbid"`, so without this any old JSON (an import, a
        template file) carrying the switch would stop validating. Stored versions
        are rewritten by migration `p8r0t2v4x6z8`; this covers anything else.
        """
        if isinstance(data, dict) and "allow_bluetooth" in data:
            data = dict(data)
            legacy = data.pop("allow_bluetooth")
            if data.get("bluetooth_mode") is None and legacy is not None:
                data["bluetooth_mode"] = "allow" if legacy else "block"
        return data

    screen_timeout_seconds: Annotated[int | None, Merge(MergeStrategy.MIN)] = Field(
        default=None,
        ge=15,
        le=3_600,
        title="Screen timeout",
        description="Seconds of inactivity before the screen locks (15–3600).",
        json_schema_extra={"ui_group": "Display", "ui_unit": "seconds"},
    )
