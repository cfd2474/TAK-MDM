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

"""APP_CATALOG policy spec."""

from __future__ import annotations

import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.policies import config_variables

from app.policies.specs.base import PolicySpec
from app.policies.strategies import Merge, MergeStrategy

_PACKAGE_PATTERN = r"^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*)+$"


#: W405: the types a custom key may be sent as.
CustomKeyType = Literal["string", "bool", "integer"]
_CUSTOM_KEY = re.compile(r"^[A-Za-z0-9_.\-]{1,255}$")


class AppConfig(BaseModel):
    """One app's managed configuration — the keys it declares, and their values.

    ``values`` is deliberately an open map rather than a typed model: the schema
    belongs to the app, is read out of its APK at edit time (W49), and differs
    per build. Pinning it here would mean redeploying the server to configure an
    app that added a key.

    Values are carried as strings and coerced on the device, where the app's own
    declared type is authoritative. The console renders the right control from
    that same declaration, so an operator is not typing "true" into a free-text
    box unless the app really did declare a string.
    """

    model_config = ConfigDict(extra="forbid")

    package_name: str = Field(pattern=_PACKAGE_PATTERN)
    values: dict[str, str] = Field(default_factory=dict)
    #: W405: keys the operator typed in rather than picked from the app's
    #: declared configuration, and the type each is sent as. Operator: "can we
    #: force a configuration key for any app?" Android delivers any key a
    #: Device Owner sets; only an app that reads it uses it.
    #:
    #: ⚠️ **The type is the point.** An untyped value reaches the device as a
    #: string, and `getBoolean` / `getInt` on a string return the app's default
    #: with no error anywhere (W49) — so a typed-in "true" would do nothing.
    #: None, not `{}`, when there are none: every policy saved before this stays
    #: byte-identical, and no device's state moves on the deploy.
    custom_types: dict[str, CustomKeyType] | None = None

    @model_validator(mode="after")
    def _custom_keys_are_well_formed(self):
        """Every custom key is set, named sensibly, and holds a value of its type."""
        for key, kind in (self.custom_types or {}).items():
            if not _CUSTOM_KEY.match(key):
                raise ValueError(
                    f"custom key {key!r}: a name of letters, digits and . _ - only, "
                    f"up to 255 characters, as the app's documentation spells it"
                )
            if key not in self.values:
                raise ValueError(f"custom key {key!r} has no value")
            value = self.values[key]
            if kind == "bool" and value not in ("true", "false"):
                raise ValueError(f"custom key {key!r} is True/false, so its value is true or false, not {value!r}")
            if kind == "integer" and not re.fullmatch(r"-?\d{1,10}", value):
                raise ValueError(f"custom key {key!r} is a Number, so its value is a whole number, not {value!r}")
            if kind == "integer" and not -(2**31) <= int(value) < 2**31:
                raise ValueError(f"custom key {key!r}: {value} is outside what Android can hold as a Number")
        return self

    @field_validator("values")
    @classmethod
    def _variables_are_well_formed(cls, values: dict[str, str]) -> dict[str, str]:
        """W370: a malformed or unknown `${…}` is refused at save, on every path.

        Whether a named custom attribute exists is checked where the database
        is (`device_variables.save_problems`); this is the part that needs none.
        """
        for key, value in values.items():
            config_variables.check_setting(key, value)
        return values


class RequiredApp(BaseModel):
    """One app the device must have installed."""

    model_config = ConfigDict(extra="forbid")

    package_name: str = Field(pattern=_PACKAGE_PATTERN)
    min_version_code: int | None = Field(default=None, ge=0)
    # Content address of the APK/XAPK artifact (Chunk 4). Absent means "any build
    # satisfying min_version_code", which is how a policy expresses a floor without
    # pinning a specific upload.
    artifact_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    #: W394: "Always the newest build". Each device gets the newest build in the
    #: library that it can run (its Android, its CPU; for an ATAK plugin, the
    #: ATAK line), re-evaluated whenever the library changes. An explicit opt-in
    #: per app, set in the policy editor: an entry with neither this nor a pin
    #: still installs nothing (W139). With it, `artifact_sha256` is ignored.
    newest: bool = False
    auto_update: bool = True
    #: Uninstall this app once no policy requires it any more (W192).
    #:
    #: ⚠️ **Opt-in, and the default is what happens today.** `wifiByPolicy` on
    #: the agent already removes a network profile the policy stops listing, and
    #: does it unconditionally — which is right, because a network profile has
    #: nothing in it. An app does: uninstalling destroys its data, and doing that
    #: to every fielded device the day this shipped is not a default anyone
    #: chose. So an operator turns it on per app, where they can see which app
    #: they are saying it about.
    #:
    #: ⚠️ **The device records this at install time, not at removal time**, and
    #: it cannot be otherwise: when the policy is withdrawn the policy is *gone*,
    #: and with it this field. Membership of the agent's `installedByPolicy` set
    #: is what survives to answer the question later.
    remove_when_no_longer_required: bool = False


class AtakCore(RequiredApp):
    """ATAK Core: a required app, plus the ATAK version it is held to (W425).

    Operator: an ATAK version dropdown before the build, and "Always the newest
    build" staying **within** that version. So a 5.7 fleet stays on 5.7 (and its
    5.7 plugins keep loading) when a 5.8 build is uploaded, until the policy
    names 5.8.

    ⚠️ Optional, and absent on every policy saved before W425: those keep the
    old meaning, the newest build of any version.
    """

    #: As `atak_compat.atak_line` writes it: "5.7.0", or "5.7" for a build
    #: whose versionName has only two parts.
    atak_line: str | None = Field(default=None, pattern=r"^\d+\.\d+(\.\d+)?$")


class AutostartTiming(BaseModel):
    """How ATLAS starts one app after a restart (W511, GitHub issue #15).

    A row also puts the app on the start list (`autostart.with_timed_apps`).
    Empty values keep the W506 behaviour: the policy's wait, half a second in
    front, then the home screen.
    """

    model_config = ConfigDict(extra="forbid")

    package_name: str = Field(pattern=_PACKAGE_PATTERN)
    #: From the unlock; empty = the policy's "Wait before starting them".
    wait_seconds: int | None = Field(default=None, ge=0, le=600)
    #: How long the app stays in front; empty = half a second.
    front_seconds: int | None = Field(default=None, ge=1, le=300)
    #: False: the app stays in front, and opens after the apps that return.
    return_home: bool = True
    #: W556 (issue #29): open the app after every restart, even one Android
    #: would start by itself (its boot receiver may not get it working).
    #: Agent 0.145.0+; an older agent opens it only if needed.
    always_open: bool = False


class AppCatalogSpec(PolicySpec):
    required_apps: Annotated[
        list[RequiredApp] | None,
        Merge(MergeStrategy.MERGE_BY_KEY, key="package_name"),
    ] = Field(
        default=None,
        title="Required apps",
        description="Apps the device must have installed. Pick from uploaded packages.",
        json_schema_extra={"ui_group": "Required apps", "ui_control": "app_list"},
    )

    @model_validator(mode="after")
    def _atak_belongs_in_its_own_section(self):
        """ATAK is refused in required apps and the allowlist (W141).

        ⚠️ **By package name, which is why this can live in the model at all.**
        `atak_compat.is_atak` is a prefix test on `com.atakmap.app`, so it needs
        no database and holds on every path into a policy — the console form,
        the API, a restored template. Its sibling rule, "no plugins here
        either", cannot: a plugin is a build that *declares a plugin-api*, which
        is a column, so that one is enforced where a session exists.

        Refused rather than migrated silently. An entry that moved itself would
        leave the operator's policy saying something they did not write, and the
        two sections differ in more than tidiness — the ATAK section is where a
        version mismatch can be reasoned about at all.
        """
        from app.services import atak_compat

        offenders = sorted(
            {
                entry.package_name
                for entry in (self.required_apps or [])
                if atak_compat.is_atak(entry.package_name)
            }
            | {
                name
                for name in (self.allowed_packages or [])
                if atak_compat.is_atak(name)
            }
        )
        if offenders:
            names = ", ".join(offenders)
            raise ValueError(
                f"{names} belongs in ATAK Core and Plugins, not in required apps "
                "or the allowlist. That section picks the ATAK build every plugin "
                "is checked against, which this one cannot do."
            )
        return self

    @model_validator(mode="after")
    def _one_entry_per_package(self):
        """Refuse two entries for the same package in one policy.

        Rejected rather than warned about, unlike a plugin/ATAK mismatch: that has
        a plausible reason behind it, this does not. A package name **is** the
        app's identity on Android, so only one build of it can exist on a device.
        Two entries are not a choice between builds, they are the same slot filled
        twice.

        The trap this closes is a plugin pinned to two ATAK lines at once — say UAS
        Tool for 5.5.0 *and* for 5.8.0. Both are legitimate builds and an operator
        can reasonably think they are covering a mixed fleet, but Android will
        install exactly one. Without this the merge silently kept the first and
        recorded a "conflict", which is language meant for two policies disagreeing
        — here a policy disagrees with itself, and the resolved state never says
        which build won.

        Different ATAK lines mean different policies, assigned to different
        devices.

        ⚠️ **Counted across required apps, ATAK Core and plugins together**
        (W141). A package named twice is the same Android slot filled twice
        however it is spelled, and checking each field on its own would let a
        plugin row and a required entry quietly disagree about one app — the
        exact failure above, wearing the new section as a disguise.
        """
        seen: dict[str, int] = {}
        entries = list(self.required_apps or []) + list(self.atak_plugins or [])
        if self.atak_core is not None:
            entries.append(self.atak_core)
        for entry in entries:
            seen[entry.package_name] = seen.get(entry.package_name, 0) + 1

        duplicates = sorted(name for name, count in seen.items() if count > 1)
        if duplicates:
            names = ", ".join(duplicates)
            raise ValueError(
                f"{names} appears more than once across required apps, ATAK Core "
                "and plugins. Only one build of a package can be installed on a "
                "device, so the second entry cannot take effect — if these are "
                "builds for different ATAK versions, put them in separate "
                "policies and assign each to the devices running that ATAK."
            )
        return self

    # ----------------------------------------------------------------------- #
    # ATAK Core and Plugins (W141)
    #
    # ⚠️ **The same `RequiredApp` shape as required apps, deliberately.** ATAK
    # and its plugins *are* required apps; they are sorted into their own
    # section because that is where a compatibility rule can be stated, not
    # because they install differently. `resolve_required_apps` folds all three
    # fields into one list, so the agent learns nothing new.
    # ----------------------------------------------------------------------- #

    atak_core: Annotated[
        AtakCore | None, Merge(MergeStrategy.HIGHEST_RANK)
    ] = Field(
        default=None,
        title="ATAK Core",
        description=(
            "The ATAK build installed on this device, and the version every "
            "plugin below is checked against. ⚠️ One per device: two policies "
            "naming different ATAK builds is reported as a conflict, and only "
            "the higher-ranked one is installed."
        ),
        json_schema_extra={"ui_group": "ATAK Core and Plugins", "ui_control": "atak_core"},
    )

    # W416. ⚠️ Unset counts as on (`atak_session_logs.enabled`), so this is a
    # tri-state in storage even though the form shows a single tick box: every
    # policy saved before W416 says nothing, and logs. HIGHEST_RANK skips unset
    # policies, so one that unticks the box beats one that never saw it.
    atak_error_logging: Annotated[
        bool | None, Merge(MergeStrategy.HIGHEST_RANK)
    ] = Field(
        default=None,
        title="Enable automatic error logging",
        description=(
            "ATAK writes a log of each session, and ATLAS collects them so they "
            "can be downloaded from the device's page. Turns on ATAK's Enable "
            "Logcat File setting (all messages, not only errors), which ATAK "
            "says has a small performance cost. Unticking turns it off on the "
            "device and stops collection."
        ),
        json_schema_extra={
            "ui_group": "ATAK Core and Plugins",
            "ui_control": "atak_error_logging",
        },
    )

    atak_plugins: Annotated[
        list[RequiredApp] | None,
        Merge(MergeStrategy.MERGE_BY_KEY, key="package_name"),
    ] = Field(
        default=None,
        title="ATAK plugins",
        description=(
            "Plugins installed alongside ATAK Core. ATAK loads a plugin built "
            "for its own version or an older one, and refuses one built for a "
            "newer ATAK. An older plugin gets a note; a newer one gets a warning, "
            "never a refusal."
        ),
        json_schema_extra={"ui_group": "ATAK Core and Plugins", "ui_control": "atak_plugins"},
    )

    storefront_id: Annotated[
        str | None, Merge(MergeStrategy.HIGHEST_RANK)
    ] = Field(
        default=None,
        title="ATLAS store",
        description=(
            "The shelf of apps a user may install for themselves on this device. "
            "One per policy — a device has one store, not several. "
            "⚠️ Two policies on the same device naming different storefronts is "
            "reported as a conflict: the higher-ranked one wins and the other's "
            "apps are simply not offered. Where both list the same app at "
            "different builds, only one can ever be installed, so the losing "
            "build is not a fallback — it is unreachable."
        ),
        json_schema_extra={"ui_group": "ATLAS store", "ui_control": "storefront"},
    )

    # The blacklist: make these packages unusable by whatever means each one allows.
    #
    # An ordinary app is uninstalled. One that ships with the device is **hidden**
    # instead — invisible in the launcher and unlaunchable — because a preinstalled
    # app cannot be removed. Verified on `SM-X520`: "uninstalling" Gmail only strips
    # the update and reverts to the factory build, and `PackageInstaller` reports
    # SUCCESS for it, so an agent trusting that status would report an app gone
    # while the user could still open it.
    #
    # **Reversible.** Taking a package off this list unhides it, and the agent only
    # unhides what it hid. Removal is not reversible; that is the trade for it
    # actually reclaiming the storage.
    blocked_packages: Annotated[list[str] | None, Merge(MergeStrategy.UNION)] = Field(
        default=None,
        title="Blocklist (hide / uninstall)",
        description="Made unusable: an ordinary app is uninstalled, a preinstalled "
        "one is hidden. Reversible.",
        json_schema_extra={
            "ui_group": "Blocklist",
            "ui_control": "package_list",
            # Offers the store shortcuts above this list. Only here: the
            # allowlist is the other package list, and writing a store into it
            # would mean the opposite of what the operator asked for.
            "ui_store_toggles": True,
        },
    )

    # ⚠️ `removed_packages` was here: a second list that uninstalled outright and
    # refused to fall back to hiding. It is gone (W154), on the operator's call.
    #
    # It differed from the blocklist in exactly two ways — it hid nothing when an
    # uninstall failed, and it reported that failure — and for an ordinary
    # sideloaded app the two did the same thing. Two lists that behave identically
    # in the common case, and differ only for preinstalled apps, cost more in
    # confusion than the distinction was worth.
    #
    # ⚠️ What went with it: the ability to *demand* real removal and be told when
    # it did not happen. `blocked_packages` uninstalls what it can and hides what
    # it cannot, so on a preinstalled app the data and storage remain. If that
    # guarantee is ever needed again, it belongs as an option on the blocklist
    # rather than a parallel list.

    # INTERSECT is the correct "most restrictive" reading of an allowlist but it
    # surprises people: stacking two allowlists yields only their overlap, which can
    # be empty. Surfaced in the preview diff before publish (R4).
    allowed_packages: Annotated[
        list[str] | None,
        Merge(
            MergeStrategy.INTERSECT,
            note="Stacking allowlists yields only their overlap, which may be empty.",
        ),
    ] = Field(
        default=None,
        title="Allowlist (only these may run)",
        description="If set, only these packages are permitted.",
        json_schema_extra={"ui_group": "Allowlist", "ui_control": "package_list"},
    )

    app_configs: Annotated[
        list[AppConfig] | None,
        Merge(
            MergeStrategy.MERGE_BY_KEY,
            key="package_name",
            note="One configuration per app: the highest-ranked policy's values win.",
        ),
    ] = Field(
        default=None,
        title="App configurations",
        description=(
            "Managed configuration pushed into an app — the keys the app itself "
            "declares. Only apps whose uploaded build advertises a configuration "
            "can be configured here."
        ),
        json_schema_extra={"ui_group": "App configurations", "ui_control": "app_configs"},
    )

    #: W473. Standard Android (`setUninstallBlocked`).
    uninstall_blocked_apps: Annotated[
        list[Annotated[str, Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*)+$")]] | None,
        Merge(MergeStrategy.UNION),
    ] = Field(
        default=None,
        title="Apps the user cannot uninstall",
        description=(
            "Pick from the library or type a package name. ATLAS can still update "
            "these apps. An app that is not installed yet is protected once it is. "
            "Removing an app from the list lets the user uninstall it again."
        ),
        json_schema_extra={"ui_group": "App protection", "ui_control": "package_list",
                           "ui_library_picker": True},
    )
    #: W473. Standard Android (`setUserControlDisabledPackages`, Android 11).
    user_control_disabled_apps: Annotated[
        list[Annotated[str, Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*)+$")]] | None,
        Merge(MergeStrategy.UNION),
    ] = Field(
        default=None,
        title="Apps the user cannot force stop or clear",
        description=(
            "The user cannot force stop these apps or clear their data in Settings. "
            "Android also stops putting them in App Standby, so ATAK keeps reporting."
        ),
        json_schema_extra={"ui_group": "App protection", "ui_control": "package_list",
                           "ui_library_picker": True},
    )

    #: W506. Standard Android, every device. Read ANDROID_PLATFORM_REFERENCE §7
    #: "Starting another app after boot": an app that was never opened, or was
    #: force stopped, is "stopped" and does not start itself after a reboot.
    autostart_apps: Annotated[
        list[Annotated[str, Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*)+$")]] | None,
        Merge(MergeStrategy.UNION),
    ] = Field(
        default=None,
        title="Apps to start after a restart",
        description=(
            "After the device restarts and is unlocked, ATLAS makes sure these apps "
            "are running, for example a phone or alarm app that must be ready "
            "without anyone opening it. An app that can start itself does so with "
            "nothing on the screen. If ATLAS has to open an app, its screen shows "
            "for about half a second and then the home screen comes back; Timing for "
            "each app below changes that. Add these apps to Apps the user cannot "
            "force stop or clear as well."
        ),
        json_schema_extra={"ui_group": "Start after restart", "ui_control": "package_list",
                           "ui_library_picker": True},
    )
    # MAX: the policy that needs the longest wait gets it.
    autostart_delay_seconds: Annotated[int | None, Merge(MergeStrategy.MAX)] = Field(
        default=None,
        ge=0,
        le=600,
        title="Wait before starting them",
        description=(
            "Seconds after the device is unlocked before ATLAS starts the apps. "
            "Leave empty for 30 seconds."
        ),
        json_schema_extra={"ui_group": "Start after restart", "ui_unit": "s"},
    )
    # MIN: the policy that checks most often wins.
    autostart_recheck_minutes: Annotated[int | None, Merge(MergeStrategy.MIN)] = Field(
        default=None,
        ge=5,
        le=1440,
        title="Check again every",
        description=(
            "Minutes between checks. At each check ATLAS starts any app on the list "
            "that was force stopped or never opened. Android does not let ATLAS see "
            "whether an app crashed, so a crashed app is not started again by this "
            "check. Leave empty to check only after a restart."
        ),
        json_schema_extra={"ui_group": "Start after restart", "ui_unit": "min"},
    )
    #: W511 (issue #15): per-app timing. MERGE_BY_KEY: for one app, the policy
    #: with the higher rank decides all of its timing.
    autostart_app_timing: Annotated[
        list[AutostartTiming] | None,
        Merge(MergeStrategy.MERGE_BY_KEY, key="package_name"),
    ] = Field(
        default=None,
        title="Timing for each app",
        description=(
            "For an app that needs more time to get ready, for example a phone app "
            "that must sign in to its server. A row also adds the app to the list "
            "above. Wait: seconds after the unlock before ATLAS opens it (empty: the "
            "wait above). In front: seconds the app stays on the screen (empty: about "
            "half a second). Return to the home screen: No leaves the app on the "
            "screen; such apps open after the others. The timing is used only when "
            "ATLAS has to open the app: an app that starts itself after a restart "
            "is left alone. Needs agent 0.135.0 or later; an older agent starts "
            "the app with the default timing."
        ),
        json_schema_extra={"ui_group": "Start after restart", "ui_control": "autostart_timing"},
    )

    #: W466e. Standard Android: `addPersistentPreferredActivity` for web links
    #: (Knox's `setDefaultApplication` is gone since Android 10).
    default_browser: Annotated[str | None, Merge(MergeStrategy.HIGHEST_RANK)] = Field(
        default=None,
        pattern=r"^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*)+$",
        title="Default browser",
        description=(
            "The app that opens web links. Pick from the library or type a package "
            "name; the app must be installed and able to open web pages. Removing it "
            "gives the user the choice back. Not applied to the app a kiosk is "
            "locked to."
        ),
        json_schema_extra={"ui_group": "Default apps", "ui_control": "package_pick"},
    )
    #: W526 (issue #16): system apps ATLAS keeps updated with Google Play's build
    #: for each device's model. UNION: a device gets every app any policy chooses.
    system_apps_managed: Annotated[list[str] | None, Merge(MergeStrategy.UNION)] = Field(
        default=None,
        title="Keep these system apps updated by ATLAS",
        description=(
            "System apps (they came with the device) that ATLAS updates with the build "
            "Google Play serves each device's model, when it is newer than the "
            "device's. A device without the app never gets it. Google Play must "
            "offer the app for the model (see Apps › System apps), and the build must "
            "be signed like the device's copy. Needs agent 0.133.0. The app update "
            "window below applies."
        ),
        json_schema_extra={
            "ui_group": "System apps",
            "ui_control": "package_list",
            "ui_presets": [{
                "label": "Google core",
                "help": "WebView, Chrome, Speech Services, Android System Intelligence, Gmail, Maps, YouTube",
                "packages": [
                    "com.google.android.webview", "com.android.chrome", "com.google.android.tts",
                    "com.google.android.as", "com.google.android.gm", "com.google.android.apps.maps",
                    "com.google.android.youtube",
                ],
            }],
        },
    )

    #: W523 (issue #16): the hours a device may update apps it already has. A
    #: first install is never held back. Device time; may pass midnight. The
    #: highest-ranked policy that sets it wins, like the OS update window.
    app_update_window_start: Annotated[str | None, Merge(MergeStrategy.HIGHEST_RANK)] = Field(
        default=None,
        pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$",
        title="App update window starts",
        description=(
            "24-hour device time, e.g. 01:00. Outside the window the device waits to "
            "update apps it already has; installing an app it does not have yet "
            "always goes at once. Set both ends or neither."
        ),
        json_schema_extra={"ui_group": "App updates"},
    )
    app_update_window_end: Annotated[str | None, Merge(MergeStrategy.HIGHEST_RANK)] = Field(
        default=None,
        pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$",
        title="App update window ends",
        description="24-hour device time, e.g. 05:00. May be past midnight.",
        json_schema_extra={"ui_group": "App updates"},
    )

    @model_validator(mode="after")
    def _the_app_update_window_has_two_ends(self):
        """W523: both ends or neither, and not the same time."""
        window = (self.app_update_window_start, self.app_update_window_end)
        if any(window) and None in window:
            raise ValueError("the app update window needs a start and an end time")
        if all(window) and window[0] == window[1]:
            raise ValueError("the app update window must not start and end at the same time")
        return self

    #: W517 (issue #16): ATLAS downloads Google Play services from Google Play as
    #: each device model and installs the right build on each device. MAX: one
    #: policy turning it on for a device is enough (operator decision 4).
    gms_managed: Annotated[bool | None, Merge(MergeStrategy.MAX)] = Field(
        default=None,
        title="Keep Google Play services updated by ATLAS",
        description=(
            "ATLAS checks Google Play once a day for a newer Google Play services "
            "build for each device model in this policy, downloads it as that "
            "model, and installs it on those devices. It works with no Google "
            "account on the device and with the Play Store disabled. It needs a "
            "linked Google Play account (Admin › Google Play), and each model "
            "must have checked in once so ATLAS knows how Google Play sees it. A "
            "build for one model is never sent to another, and a device never "
            "gets an older build than it has. If Google Play services is also a "
            "required app with a build chosen, that choice wins."
        ),
        json_schema_extra={
            "ui_group": "Google Play services",
            "ui_true": "Updated by ATLAS",
            "ui_false": "Not managed",
        },
    )

    @model_validator(mode="after")
    def _a_protected_app_is_not_blocked(self):
        """W473: ATLAS removes blocklisted apps; it could not if they were protected."""
        protected = set(self.uninstall_blocked_apps or []) | set(self.user_control_disabled_apps or [])
        both = sorted(protected & set(self.blocked_packages or []))
        if both:
            raise ValueError(f"{', '.join(both)} cannot be both protected and on the blocklist")
        return self

    @model_validator(mode="after")
    def _a_started_app_is_not_blocked(self):
        """W506: ATLAS cannot both remove an app and keep it running."""
        started = set(self.autostart_apps or []) | {
            row.package_name for row in self.autostart_app_timing or []}
        both = sorted(started & set(self.blocked_packages or []))
        if both:
            raise ValueError(f"{', '.join(both)} cannot be both started after a restart "
                             "and on the blocklist")
        return self

    @model_validator(mode="after")
    def _one_timing_row_per_app(self):
        """W511: two rows for one app in one policy would leave the device to guess."""
        seen: set[str] = set()
        for row in self.autostart_app_timing or []:
            if row.package_name in seen:
                raise ValueError(f"{row.package_name} has more than one timing row")
            seen.add(row.package_name)
        return self

    @model_validator(mode="after")
    def _start_settings_need_apps(self):
        """W506: a wait or a check interval with no apps would do nothing, silently."""
        if not self.autostart_apps and not self.autostart_app_timing:
            orphans = [name for name in ("autostart_delay_seconds", "autostart_recheck_minutes")
                    if getattr(self, name) is not None]
            if orphans:
                raise ValueError("choose the apps to start after a restart, or clear "
                                 "the wait and the check interval")
        return self

