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

"""ORM models for devices, grouping, policies, and assignments.

Two invariants drive the shape of this schema:

* Published policy versions are **immutable** (D2). Editing a policy creates a new
  ``PolicyVersion``; nothing ever mutates ``PolicyVersion.spec``. This is what lets
  us answer "what was actually on that device in March".
* An ``Assignment`` targets exactly one of device / group, enforced by a CHECK
  constraint rather than convention, so the database itself rejects a malformed row.
"""

from __future__ import annotations

import enum
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    false as sa_false,
    true as sa_true,
)
from sqlalchemy import text as sa_text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, JsonDict, UtcDateTime


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


class EnrollmentState(str, enum.Enum):
    PENDING = "pending"
    ENROLLED = "enrolled"
    RETIRED = "retired"


class AssignmentScope(str, enum.Enum):
    """Target kind of an assignment. Also the specificity tiebreak in the resolver."""

    DEVICE = "device"
    GROUP = "group"


class ComplianceStatus(str, enum.Enum):
    """Whether a device has actually converged on its desired state."""

    UNKNOWN = "unknown"  # never reported
    COMPLIANT = "compliant"  # applied the current state_version cleanly
    DEGRADED = "degraded"  # applied, but some items failed
    FAILED = "failed"  # could not apply


class CommandType(str, enum.Enum):
    """Transient one-shots.

    Deliberately excludes anything expressible as policy. Installing an app is
    desired state, not a command — a device offline for three weeks must converge on
    the current intent, not replay a backlog. Only genuinely momentary actions belong
    here (D6).
    """

    REBOOT = "reboot"
    LOCK = "lock"
    #: Make the device announce itself so a person can find it — the "find my
    #: device" call. A command and not a policy for the reason the rest of this
    #: enum exists: it is momentary, and a device offline for a week must not
    #: start ringing when it comes back to answer a question somebody asked and
    #: has long since resolved. See the TTL table in `services/commands.py`.
    PING = "ping"
    WIPE = "wipe"
    LOCATE = "locate"
    SCREENSHOT = "screenshot"
    CLEAR_APP_DATA = "clear_app_data"
    # Ask the device to upload its own diagnostic log. A command rather than a
    # policy because it is a momentary request for a snapshot, not state to
    # converge on — and because an operator wants it *now*, on a device that is
    # already misbehaving.
    COLLECT_LOGS = "collect_logs"
    # Ask the device for every installed package, for the Device Package List
    # Report (W335). A snapshot asked for now, like logs, not state to converge on.
    PACKAGE_REPORT = "package_report"
    # W433: ATAK writes a .pref of its configuration through the ATLAS plugin.
    EXTRACT_ATAK_PREFS = "extract_atak_prefs"
    # W478: Samsung Knox only. A Device Owner can reboot without Knox, never
    # power off or force-stop an app.
    POWER_OFF = "power_off"
    RESTART_APP = "restart_app"
    # W479: the only way back from Knox's wrong-password disable.
    REENABLE_DEVICE = "reenable_device"
    # W513 (issue #17): ask the agent to try the OEM license again now, instead
    # of waiting out its 20-minute window. Momentary, so a command.
    RETRY_OEM_LICENSE = "retry_oem_license"
    # W544 (issue #21): leave the kiosk on one device for a set time, and come
    # back early. Momentary: a maintenance window asked for now, not policy.
    SUSPEND_KIOSK = "suspend_kiosk"
    RESUME_KIOSK = "resume_kiosk"
    # W557 (issue #26): install this device's waiting app updates now, outside
    # its update window and its staged-release wait. Momentary, so a command:
    # what to install stays the policy's; only the "when" is asked for now.
    UPDATE_NOW = "update_now"
    # W562 (issue #26): hold the OS update schedule at "automatic", which
    # installs an OS update already downloaded and waiting. Momentary: the
    # policy's schedule returns when it has installed, or after 24 hours.
    INSTALL_OS_UPDATE = "install_os_update"


class CommandStatus(str, enum.Enum):
    PENDING = "pending"
    DISPATCHED = "dispatched"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    EXPIRED = "expired"


# --------------------------------------------------------------------------- #
# Devices and grouping
# --------------------------------------------------------------------------- #

device_group_member = Table(
    "device_group_member",
    Base.metadata,
    Column("device_id", Uuid, ForeignKey("device.id", ondelete="CASCADE"), primary_key=True),
    Column("group_id", Uuid, ForeignKey("device_group.id", ondelete="CASCADE"), primary_key=True),
)


class Device(Base):
    __tablename__ = "device"

    id: Mapped[uuid.UUID] = _uuid_pk()
    serial_number: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    # Failed guesses at the provisioning bypass PIN, once this device has an
    # identity of its own (W117). The enrollment token's counter covers the
    # pre-enrolment case; the token is destroyed at enrolment, so the counter has
    # to follow whichever credential the check actually used.
    bypass_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # An operator-assigned friendly name. Optional: a freshly enrolled device has
    # only the identity it reported. The console falls back to the serial for
    # display when this is unset.
    name: Mapped[str | None] = mapped_column(String(128), default=None)
    model: Mapped[str | None] = mapped_column(String(64), default=None)
    imei: Mapped[str | None] = mapped_column(String(32), default=None)
    #: The second SIM slot's IMEI on a dual-SIM device (W108). NULL on a device
    #: with one slot, and on every device that has no cellular radio at all.
    imei2: Mapped[str | None] = mapped_column(String(32), default=None)
    #: The line number, when the carrier provisioned one onto the SIM.
    #:
    #: ⚠️ **Very often NULL even on a perfectly working cellular device.** The
    #: number is stored on the SIM only if the carrier put it there, and many do
    #: not. Absence here is normal and is not a fault to chase.
    phone_number: Mapped[str | None] = mapped_column(String(32), default=None)
    #: Whether this device has a cellular radio at all.
    #:
    #: ⚠️ **This is what makes an absent IMEI readable.** Without it, "this tablet
    #: has no modem" and "the IMEI could not be read" are the same blank on the
    #: page, and an operator would go hunting for a permission bug on a Wi-Fi-only
    #: device. NULL means an agent too old to say — a third state again.
    has_telephony: Mapped[bool | None] = mapped_column(Boolean, default=None)
    #: The first SIM's carrier, as Android names it, e.g. "Verizon" (W320). NULL
    #: when there is no active SIM, or the agent predates the field.
    carrier: Mapped[str | None] = mapped_column(String(64), default=None)
    #: The network the first SIM is registered on right now, and whether that is
    #: roaming. NULL when it is not registered anywhere.
    network_operator: Mapped[str | None] = mapped_column(String(64), default=None)
    network_roaming: Mapped[bool | None] = mapped_column(Boolean, default=None)
    #: Every active SIM as last reported: [{slot, carrier, network, roaming,
    #: phone_number}], each key present only when read. NULL = never reported;
    #: [] = no active SIM.
    sims: Mapped[list | None] = mapped_column(JsonDict, default=None)
    #: The security posture the device last reported (W323): security_patch,
    #: usb_debugging, developer_options, unknown_sources_blocked,
    #: password_sufficient, encrypted, each present only when read. NULL until
    #: an agent new enough reports it.
    posture: Mapped[dict | None] = mapped_column(JsonDict, default=None)
    #: The COMPLIANCE rules verdict (W323): none, compliant, non_compliant or
    #: unknown. ⚠️ Not `compliance_status`, which means "applied its policy" and
    #: gates agent updates; a rule failure must never do that (D-a).
    rules_status: Mapped[str | None] = mapped_column(String(16), default=None)
    #: One entry per rule: key, label, outcome (pass, fail, unreported), detail.
    rules_results: Mapped[list | None] = mapped_column(JsonDict, default=None)
    rules_checked_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    #: When the device last started failing. Chunk 2's grace periods count from here.
    rules_failing_since: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    #: W323 chunk 3, hardware key attestation. The challenge outstanding (hex),
    #: when it was issued, the last verdict ({ok, problems, revocation_checked,
    #: facts}) and when it was given. See `services/device_attestation.py`.
    attestation_challenge: Mapped[str | None] = mapped_column(String(64), default=None)
    attestation_challenge_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    attestation: Mapped[dict | None] = mapped_column(JsonDict, default=None)
    attested_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    #: Battery charge 0-100, as of `last_checkin_at`.
    #:
    #: ⚠️ Shown against that timestamp rather than as a bare number: 4% reported a
    #: minute ago and 4% reported yesterday are different situations, and the bare
    #: figure reads as current.
    battery_level: Mapped[int | None] = mapped_column(Integer, default=None)
    battery_charging: Mapped[bool | None] = mapped_column(Boolean, default=None)
    os_version: Mapped[str | None] = mapped_column(String(32), default=None)
    agent_version: Mapped[str | None] = mapped_column(String(32), default=None)
    # The agent's versionCode, distinct from the display versionName above: the
    # self-update gate has to compare numerically, and Android's own upgrade rule
    # is on the code. NULL until an agent new enough to report it checks in.
    agent_version_code: Mapped[int | None] = mapped_column(Integer, default=None)
    # Which ATAK the device actually has, reported at check-in. ATAK refuses a
    # plugin built for a newer ATAK, and that is silent on the device (the plugin
    # installs and never appears), so this is what lets the console say so (W32).
    # An older plugin loads; it gets a note, not a warning (W305). NULL until an agent new enough to report it checks in,
    # or when no ATAK is installed.
    atak_package: Mapped[str | None] = mapped_column(String(128), default=None)
    atak_version: Mapped[str | None] = mapped_column(String(64), default=None)
    #: What this device can actually run, most-preferred first, comma-separated
    #: (W96). NULL means an agent too old to report it — never "runs nothing".
    supported_abis: Mapped[str | None] = mapped_column(String(128), default=None)
    #: `Build.VERSION.SDK_INT`. The API level, which `os_version` ("14") is not:
    #: comparing a build's `min_sdk` needs the number, not the marketing name.
    sdk_int: Mapped[int | None] = mapped_column(Integer, default=None)
    #: W517: the Google Play services versionCode the device has, from its Play
    #: profile (`GSF.version`). NULL until a profile arrives. ⚠️ The agent reads
    #: its profile once per process, so this can lag a Play Store update.
    gms_version_code: Mapped[int | None] = mapped_column(BigInteger, default=None)
    #: W512: when the agent last restarted the device on its policy's schedule.
    last_scheduled_restart_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    enrollment_state: Mapped[EnrollmentState] = mapped_column(
        Enum(EnrollmentState, native_enum=False, length=16), default=EnrollmentState.PENDING
    )
    # Monotonic counter bumped whenever the device's desired state changes. The
    # check-in protocol keys off this to decide whether to send a bundle.
    state_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # What the device confirmed it actually applied. The gap between this and
    # state_version is the fleet's convergence lag — "the server has v7" and "the
    # device is running v7" are different claims and a dashboard needs both.
    acked_state_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # W549: the check-in protocol the agent last spoke (1 = unsigned commands,
    # 2 = signed envelope). Null until a protocol-2 agent checks in.
    protocol_version: Mapped[int | None] = mapped_column(Integer, default=None)
    # W549: SHA-256 (hex) of the canonical desired-state bytes last issued to this
    # device. A device on the same version reporting another fingerprint holds a
    # stale or damaged copy, and is sent the bundle again.
    issued_state_sha256: Mapped[str | None] = mapped_column(String(64), default=None)
    # W550: ATLAS reached by the device but unable to answer it (an error while
    # building or signing its response). Set by the failed check-in, cleared by
    # the next good one. Only the error's type: its message can carry data.
    delivery_fault_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    delivery_fault: Mapped[str | None] = mapped_column(String(200), default=None)
    compliance_status: Mapped[ComplianceStatus] = mapped_column(
        Enum(ComplianceStatus, native_enum=False, length=16), default=ComplianceStatus.UNKNOWN
    )
    compliance_detail: Mapped[str | None] = mapped_column(Text, default=None)
    # Things worth telling the operator about a device that *has* converged (W50).
    #
    # Deliberately not folded into compliance_detail, and deliberately unable to
    # move compliance_status: a policy naming an older build than the device
    # already carries is a mismatch to report, not a failure to converge. Filing it
    # as an error marked healthy devices DEGRADED — which, while the agent-update
    # gate still refused a DEGRADED device (until W445), also cut them off from
    # agent updates entirely.
    compliance_warnings: Mapped[str | None] = mapped_column(Text, default=None)
    last_checkin_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)

    # The OEM licence this device reported at its last check-in (W227). Knox
    # today; the agent-side contract is `OemLicenseState`, which both flavours
    # produce, so there is one set of columns and no per-build branch here.
    #
    # ⚠️ NULL throughout means **an agent too old to report it** — a third state
    # again, and the one that matters most here. "This tablet has no Knox
    # licence" is `NOT_LICENSED`, and "this build cannot have one" is
    # `NOT_APPLICABLE`; both are things the device said. Reading silence as
    # either would send an operator hunting for a key on a device that either
    # does not need one or already has one.
    #
    # ⚠️ **A free string, not an Enum column.** A newer agent reporting a status
    # this server has not heard of must not fail its whole check-in over one
    # word — see `OemLicenseReport` in `app/api/schemas.py`.
    oem_license_status: Mapped[str | None] = mapped_column(String(32), default=None)
    #: What the device still has to download (W355). A sync is time-boxed, so
    #: a device on a slow link delivers its apps and files over several syncs
    #: and checks in between them. NULL = an agent too old to report it; 0 =
    #: nothing left.
    pending_apps: Mapped[int | None] = mapped_column(Integer, default=None)
    pending_files: Mapped[int | None] = mapped_column(Integer, default=None)
    #: Whether the wallpaper turns with the screen (W361): `not_applicable`,
    #: `ready`, or `pending` (a One UI phone waiting for its one-time Samsung
    #: step). NULL = an agent too old to say, or no wallpaper policy.
    wallpaper_rotation: Mapped[str | None] = mapped_column(String(16), default=None)
    #: The vendor's own masking of the key. ⚠️ Never the key itself — the secret
    #: makes a one-way trip, and this is what lets the console say *which*
    #: licence is active without holding it.
    oem_license_masked_key: Mapped[str | None] = mapped_column(String(64), default=None)
    oem_license_activated_at: Mapped[datetime | None] = mapped_column(
        UtcDateTime, default=None
    )
    #: The vendor's numeric code, verbatim, for a support conversation.
    oem_license_error_code: Mapped[int | None] = mapped_column(Integer, default=None)
    oem_license_detail: Mapped[str | None] = mapped_column(Text, default=None)

    #: The ATLAS ATAK plugin's last status, as the agent forwarded it (W303).
    #: NULL means the agent has never reported one: older than the feature,
    #: which is not the same as "no plugin" (`{"present": false}`). Read
    #: through `app.services.plugin_status`, never directly.
    atlas_plugin_report: Mapped[dict | None] = mapped_column(JsonDict, default=None)
    #: When the server received it. The plugin's own times are the device's.
    atlas_plugin_reported_at: Mapped[datetime | None] = mapped_column(
        UtcDateTime, default=None
    )
    #: W369 F3: the ATLAS filter app's last status, as the agent forwarded it.
    #: NULL means never reported (an older agent, or no Web Filtering).
    web_filter_report: Mapped[dict | None] = mapped_column(JsonDict, default=None)
    web_filter_reported_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    #: W465: the data blocks the device's policy asks for, and whether the Knox
    #: firewall carries them out. NULL: never reported (an older agent).
    data_block_report: Mapped[dict | None] = mapped_column(JsonDict, default=None)
    data_block_reported_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    #: W465 K2b: pending OS update, fonts, Samsung's update switches, and the
    #: boot animation probe. NULL: never reported (an older agent).
    system_report: Mapped[dict | None] = mapped_column(JsonDict, default=None)
    system_reported_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    #: W532 (issue #9): the latest health report, whole (`HealthReport`).
    health: Mapped[dict | None] = mapped_column(JsonDict, default=None)
    health_reported_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    #: When the last `DeviceHealthSample` was kept (at most one per 15 minutes).
    health_sampled_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    #: W534: facts worked out from the event, sample and web tables at check-in
    #: (`fleet_health.refresh`): restarts in 24 h, charger share, blocked lookups.
    fleet_health: Mapped[dict | None] = mapped_column(JsonDict, default=None)
    #: The agent's last sync crashed applying the policy: an agent bug, not a
    #: policy the device could not apply. ⚠️ Deliberately not compliance: a
    #: DEGRADED device was then refused the agent update, the likely cure
    #: (2026-10-11; W445 later removed that gate). NULL: no crash, or an agent
    #: too old to say.
    agent_fault: Mapped[str | None] = mapped_column(Text, default=None)
    #: W374: built-in kiosk tiles (the device's own apps) this device does not
    #: have, as packages. NULL = an agent too old to say; [] = it has them all.
    kiosk_missing: Mapped[list | None] = mapped_column(JsonDict, default=None)
    #: W398: apps the user installed from the ATLAS store, as packages.
    #: NULL = an agent too old to say; [] = none.
    store_apps: Mapped[list | None] = mapped_column(JsonDict, default=None)
    #: W544: the device is out of its kiosk for maintenance until this time, as
    #: it said at its last check-in. NULL: not in maintenance, or an agent too
    #: old to say.
    kiosk_maintenance_until: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    #: W554 (#28): when someone last tapped "Return to kiosk" on the device, as
    #: it said at check-in. NULL: never, or an agent too old to say.
    kiosk_returned_on_device_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    #: W556 (#29): what "Start after restart" last did per app, as
    #: `autostart_report.clean` keeps it. NULL: an agent too old to say.
    autostart_report: Mapped[list | None] = mapped_column(JsonDict, default=None)
    #: W557 (#26): "Update now" was asked for this device and holds until this
    #: time (`services.update_now`). NULL: not asked, or long over.
    update_now_until: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    #: W557: the device's last "Update now" and its per-app progress, as
    #: `update_now.clean` keeps it. NULL: none reported, or an older agent.
    update_now_report: Mapped[dict | None] = mapped_column(JsonDict, default=None)
    #: W547 (issue #22): each audio stream's level as the device last said, and
    #: for a managed one its target, mode and whether it is met. NULL: an agent
    #: too old to say (`services.volume_report`).
    volume_report: Mapped[dict | None] = mapped_column(JsonDict, default=None)
    volume_reported_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    #: W548 (issue #22): the sound mode ("normal", "vibrate", "silent") and the
    #: Do Not Disturb state ("off", "priority", "alarms", "total") as the device
    #: last said (`services.volume_report`). NULL: an agent too old to say.
    sound_mode: Mapped[str | None] = mapped_column(String(16), default=None)
    dnd_state: Mapped[str | None] = mapped_column(String(16), default=None)
    #: W365: TAK Server enrollments that failed on this device, as connection id
    #: (address) -> the fingerprint of the login that failed. While the policy's
    #: login still has that fingerprint, its password is not sent again: the
    #: plugin retries after every ATAK restart otherwise, and a wrong password
    #: tried over and over locks the account on the server. A changed login is a
    #: new fingerprint, so it goes out once more.
    tak_enroll_failures: Mapped[dict | None] = mapped_column(JsonDict, default=None)
    #: W458: renewals of TAK client certificates no policy manages, as
    #: connection address -> where that renewal is (`app.services.tak_renewal`).
    #: A password in a record is sealed with the token vault.
    tak_renewal: Mapped[dict | None] = mapped_column(JsonDict, default=None)

    # Breach mode (W193). Set means every ordinary policy stops reaching this
    # device and the breach profile takes their place — see `app.services.breach`,
    # which is the only thing that reads these together.
    #
    # ⚠️ **Engaged and confirmed are different facts and both are kept.** Engaged
    # is what an operator did; confirmed is what the device did about it. A tablet
    # that was switched off, or is already in someone else's hands and off the
    # network, will have the first and never the second — and those two situations
    # must not look the same on a page someone is reading during an incident.
    breach_engaged_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    breach_engaged_by: Mapped[str | None] = mapped_column(String(128), default=None)
    breach_confirmed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)

    groups: Mapped[list[DeviceGroup]] = relationship(
        secondary=device_group_member, back_populates="devices", lazy="selectin"
    )


class EnrollmentQrRecipe(Base):
    """How to reproduce a permanent enrollment QR (W204, GitHub issue #2).

    An operator prints a permanent QR for a provisioning bench and comes back a
    week later wanting the same picture. Re-typing the group and the Wi-Fi from
    memory produces a *different* QR and nobody can tell by looking.

    ⚠️ **No QR and no enrollment secret is stored here.** A permanent QR
    carries the token's own secret (W137), which already lives sealed on
    `EnrollmentToken.token_ciphertext` — that is what makes re-rendering
    byte-identical rather than minting a second credential. This row holds only
    the *options*: which token, which group, which Wi-Fi. The picture is made
    again on demand.

    ⚠️ **The Wi-Fi password is the one thing that has to be kept**, and
    keeping it was a decision rather than a default. Everything else in the
    payload the server can already reproduce; the password it cannot. It is
    sealed with the same `TokenVault` as the token secret, under a key in `pki/`
    rather than in the database — but it is still a network password recoverable
    from this server, and `SEC_AUDIT.md` records that as a deliberate trade.
    """

    __tablename__ = "enrollment_qr_recipe"

    id: Mapped[uuid.UUID] = _uuid_pk()

    # ⚠️ The recipe dies with the token. "Retire & create new" makes every QR
    # derived from the old token useless, so a recipe that outlived it would be
    # offering a picture that enrols nothing - and looking exactly like one that
    # works.
    token_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("enrollment_token.id", ondelete="CASCADE"), index=True
    )

    # ⚠️ **CASCADE, deliberately not SET NULL.** Null means "every device" in
    # this payload, so a deleted group would silently widen a group-scoped QR
    # into an all-devices one - a security downgrade by accident, on a page
    # whose whole job is to reproduce something faithfully. Losing the row is
    # the honest outcome: the QR it described cannot be made any more.
    group_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("device_group.id", ondelete="CASCADE"), index=True, default=None
    )

    wifi_ssid: Mapped[str | None] = mapped_column(String(64), default=None)
    wifi_security: Mapped[str | None] = mapped_column(String(16), default=None)
    #: Vault ciphertext, never plaintext. Nullable: an open network has none, and
    #: so does a QR that carried no Wi-Fi at all.
    wifi_password_ciphertext: Mapped[str | None] = mapped_column(Text, default=None)

    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)
    #: Last time this recipe was actually rendered, so a shelf of standing
    #: credentials can be read for which ones are still in use.
    last_shown_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    created_by: Mapped[str | None] = mapped_column(String(128), default=None)
    #: W330. A limited QR: its own credential (`r.<id>.<sig>`), ending at
    #: `expires_at`, after `max_uses` enrolments, or whichever comes first.
    #: False is a permanent QR, which carries the token's own secret.
    limited: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_text("false"))
    expires_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    max_uses: Mapped[int | None] = mapped_column(Integer, default=None)
    #: Successful enrolments through this QR, claimed atomically (W330).
    use_count: Mapped[int] = mapped_column(Integer, default=0, server_default=sa_text("0"))


class DeviceGroup(Base):
    __tablename__ = "device_group"

    id: Mapped[uuid.UUID] = _uuid_pk()
    name: Mapped[str] = mapped_column(String(128), unique=True)
    description: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)

    devices: Mapped[list[Device]] = relationship(
        secondary=device_group_member, back_populates="groups"
    )
    #: W546 (issue #23): "manual", or "all_devices" — every device except the
    #: excluded ones. Membership stays in `device_group_member` either way, so
    #: everything that reads it is unchanged (`services.auto_groups`).
    membership: Mapped[str] = mapped_column(
        String(16), nullable=False, default="manual", server_default="manual")


class DeviceGroupExclusion(Base):
    """W546: a device kept out of an automatic group, on purpose."""

    __tablename__ = "device_group_exclusion"

    group_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("device_group.id", ondelete="CASCADE"), primary_key=True)
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("device.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)
    created_by: Mapped[str | None] = mapped_column(String(128), default=None)


# --------------------------------------------------------------------------- #
# Policies
# --------------------------------------------------------------------------- #


class PolicyProfile(Base):
    """A named bundle of single-concern policies, edited as tabs and assigned as a
    unit.

    A profile does not hold policy content itself — each of its tabs is a real
    ``Policy`` row (``Policy.profile_id`` set), so the resolver, the merge registry
    and the stacking view keep working unchanged. The profile is a bulk editor and
    a bulk-assignment target over those children (DW5).
    """

    __tablename__ = "policy_profile"

    id: Mapped[uuid.UUID] = _uuid_pk()
    name: Mapped[str] = mapped_column(String(128), unique=True)
    description: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)
    created_by: Mapped[str | None] = mapped_column(String(128), default=None)
    archived_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    #: A blueprint (W359): never assigned, never deployed, cloned into a real
    #: policy. Its sections carry `Policy.is_template` too, so every filter that
    #: already skips single-type templates skips these as well.
    is_template: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default=sa_false()
    )

    # Pending deployment (W191). Three states, and the third is why this is not
    # one nullable date: **live** when this is false, which is every row that
    # predates the column; **held** when it is true and `effective_at` is NULL,
    # waiting for someone to press Deploy; **scheduled** when it is true and
    # `effective_at` is set, at which point it deploys itself.
    #
    # ⚠️ Never read one of these without the others. `app.services.deployment`
    # is the only place that knows what the combination means, and the resolver
    # asks it rather than comparing columns itself.
    pending_deployment: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default=sa_false()
    )
    # When it should go live, in UTC like everything else. The operator types a
    # local time; the console converts at the edge (see `app.services.clock`).
    effective_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    # When it actually did, which is not the same instant: the sweeper runs on an
    # interval, and a server that was down at the time activates on the way back
    # up. Recorded because "it went live late" is only answerable if both are kept.
    activated_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)

    sections: Mapped[list[Policy]] = relationship(
        back_populates="profile",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class Policy(Base):
    """A named, single-concern policy. Its content lives in immutable versions."""

    __tablename__ = "policy"

    id: Mapped[uuid.UUID] = _uuid_pk()
    name: Mapped[str] = mapped_column(String(128), unique=True)
    # Validated against the policy type registry, not a DB enum, so adding a type
    # never requires a migration (Open/Closed).
    policy_type: Mapped[str] = mapped_column(String(64), index=True)
    description: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)
    archived_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    # A template is a reusable blueprint: it is never assigned and never reaches a
    # device (the resolver skips it), it only gets cloned into a real policy.
    is_template: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default=sa_false()
    )
    # Set when this policy is a section of a profile: it is then managed only
    # through that profile and hidden from the standalone policy list. NULL is an
    # ordinary standalone policy.
    profile_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("policy_profile.id", ondelete="CASCADE"), default=None, index=True
    )
    # Which creator-catalog category this section fills (e.g. "password"). NULL for
    # standalone policies.
    profile_section: Mapped[str | None] = mapped_column(String(64), default=None)

    # Pending deployment (W191). Three states, and the third is why this is not
    # one nullable date: **live** when this is false, which is every row that
    # predates the column; **held** when it is true and `effective_at` is NULL,
    # waiting for someone to press Deploy; **scheduled** when it is true and
    # `effective_at` is set, at which point it deploys itself.
    #
    # ⚠️ Never read one of these without the others. `app.services.deployment`
    # is the only place that knows what the combination means, and the resolver
    # asks it rather than comparing columns itself.
    pending_deployment: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default=sa_false()
    )
    # When it should go live, in UTC like everything else. The operator types a
    # local time; the console converts at the edge (see `app.services.clock`).
    effective_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    # When it actually did, which is not the same instant: the sweeper runs on an
    # interval, and a server that was down at the time activates on the way back
    # up. Recorded because "it went live late" is only answerable if both are kept.
    activated_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)

    versions: Mapped[list[PolicyVersion]] = relationship(
        back_populates="policy",
        cascade="all, delete-orphan",
        order_by="PolicyVersion.version",
        lazy="selectin",
    )
    profile: Mapped[PolicyProfile | None] = relationship(back_populates="sections")

    @property
    def latest_version(self) -> PolicyVersion | None:
        return self.versions[-1] if self.versions else None


class PolicyVersion(Base):
    """An immutable published snapshot of a policy's spec."""

    __tablename__ = "policy_version"
    __table_args__ = (UniqueConstraint("policy_id", "version", name="uq_policy_version"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    policy_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("policy.id", ondelete="CASCADE"), index=True
    )
    version: Mapped[int] = mapped_column(Integer)
    # Stored with exclude_unset=True: only explicitly-set fields are persisted, so
    # "absent" and "set to the default" stay distinguishable. The resolver depends
    # on this — an unset field must not contribute to a merge.
    spec: Mapped[dict] = mapped_column(JsonDict)
    notes: Mapped[str | None] = mapped_column(Text, default=None)
    published_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)
    # Who published it. Nullable because versions created before authentication
    # existed genuinely have no author, and inventing one would be a lie in an
    # audit trail.
    published_by: Mapped[str | None] = mapped_column(String(128), default=None)

    policy: Mapped[Policy] = relationship(back_populates="versions")


class Assignment(Base):
    """Binds a policy to a device or a group at a given rank."""

    __tablename__ = "assignment"
    __table_args__ = (
        CheckConstraint(
            "(CASE WHEN device_id IS NOT NULL THEN 1 ELSE 0 END) "
            "+ (CASE WHEN group_id IS NOT NULL THEN 1 ELSE 0 END) = 1",
            name="ck_assignment_single_target",
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    policy_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("policy.id", ondelete="CASCADE"), index=True
    )
    # NULL means "track latest published version"; set means pinned.
    pinned_version_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("policy_version.id", ondelete="RESTRICT"), default=None
    )

    scope: Mapped[AssignmentScope] = mapped_column(
        Enum(AssignmentScope, native_enum=False, length=16)
    )
    device_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("device.id", ondelete="CASCADE"), default=None, index=True
    )
    group_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("device_group.id", ondelete="CASCADE"), default=None, index=True
    )

    # Higher rank wins. Authoritative over scope specificity, which only breaks ties.
    rank: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)

    policy: Mapped[Policy] = relationship(lazy="selectin")
    pinned_version: Mapped[PolicyVersion | None] = relationship(lazy="selectin")


class ProfileAssignment(Base):
    """Binds a whole profile to a device or a group at a given rank.

    The resolver expands one of these into an assignment of every section the
    profile owns, so a profile stacks against standalone policies exactly as its
    sections would individually — at this one rank.
    """

    __tablename__ = "profile_assignment"
    __table_args__ = (
        CheckConstraint(
            "(CASE WHEN device_id IS NOT NULL THEN 1 ELSE 0 END) "
            "+ (CASE WHEN group_id IS NOT NULL THEN 1 ELSE 0 END) = 1",
            name="ck_profile_assignment_single_target",
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    profile_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("policy_profile.id", ondelete="CASCADE"), index=True
    )
    scope: Mapped[AssignmentScope] = mapped_column(
        Enum(AssignmentScope, native_enum=False, length=16)
    )
    device_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("device.id", ondelete="CASCADE"), default=None, index=True
    )
    group_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("device_group.id", ondelete="CASCADE"), default=None, index=True
    )
    rank: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)

    profile: Mapped[PolicyProfile] = relationship(lazy="selectin")


# --------------------------------------------------------------------------- #
# Enrollment and device identity
# --------------------------------------------------------------------------- #

enrollment_token_group = Table(
    "enrollment_token_group",
    Base.metadata,
    Column(
        "token_id", Uuid, ForeignKey("enrollment_token.id", ondelete="CASCADE"), primary_key=True
    ),
    Column("group_id", Uuid, ForeignKey("device_group.id", ondelete="CASCADE"), primary_key=True),
)


class EnrollmentToken(Base):
    """A short-lived credential that authorizes one or more devices to enroll.

    Only a hash of the secret is stored, so a database dump does not yield usable
    enrollment credentials. The plaintext is returned exactly once, at creation.

    Group scoping is what makes enrollment a single step: a device that
    enrolls with the "Field Tablets" token lands in that group and immediately
    inherits its policy stack, with no second manual assignment.
    """

    __tablename__ = "enrollment_token"
    __table_args__ = (
        # "At most one live primary" as a database guarantee rather than an
        # application-level hope — the same reasoning as D24's unique device
        # serial or R13's unique identifier value. Partial: a *revoked* primary
        # does not block a new one, which is exactly the retire-and-replace flow.
        # The index only ever contains rows matching the WHERE clause, so
        # uniqueness on a single always-true column there means "at most one".
        Index(
            "uq_enrollment_token_one_live_primary",
            "is_primary",
            unique=True,
            postgresql_where=sa_text("is_primary AND revoked_at IS NULL"),
            sqlite_where=sa_text("is_primary AND revoked_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    name: Mapped[str] = mapped_column(String(128))
    # Authentication looks only at this. Enrollment matches an indexed hash and
    # never decrypts anything.
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    # The same secret, encrypted under a key held in pki/ rather than the database.
    # Exists solely so an operator can re-display a token's QR; see
    # app/security/token_vault.py for why this is a deliberate, bounded weakening.
    # Nullable: tokens created before this existed cannot be recovered.
    token_ciphertext: Mapped[str | None] = mapped_column(Text, default=None)
    # Leading characters of the secret, for identifying a token in the UI.
    prefix: Mapped[str] = mapped_column(String(12))

    expires_at: Mapped[datetime] = mapped_column(UtcDateTime)
    # A KME profile can enroll a whole shipment, so one token legitimately serves
    # many devices. NULL means unlimited until expiry.
    max_uses: Mapped[int | None] = mapped_column(Integer, default=None)
    use_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)
    # A token authorizes devices onto the fleet, so who minted it is worth keeping.
    created_by: Mapped[str | None] = mapped_column(String(128), default=None)

    # Marks the one standing enrollment credential an operator manages day to day
    # (Chunk 14). Its raw secret is never displayed; only a signed, 15-minute
    # derivative of it is ever shown, as a QR. Everything else about this row —
    # hash, vault seal, scoping, revocation — is the ordinary EnrollmentToken
    # machinery, unchanged; a primary is just a token nobody types in by hand.
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Failed guesses at the provisioning bypass PIN (W117). Per token rather than
    # global: one global counter would let anyone holding a token lock every
    # other operator out of provisioning.
    bypass_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    groups: Mapped[list[DeviceGroup]] = relationship(
        secondary=enrollment_token_group, lazy="selectin"
    )

    def is_usable(self, *, now: datetime) -> bool:
        if self.revoked_at is not None or now >= self.expires_at:
            return False
        return self.max_uses is None or self.use_count < self.max_uses

    def unusable_reason(self, *, now: datetime) -> str | None:
        """Why this token cannot enrol a device, for showing an operator.

        Worth being specific about: handing someone a QR that cannot work costs
        them a factory reset before they find out.
        """
        if self.revoked_at is not None:
            return "this token has been revoked"
        if now >= self.expires_at:
            return "this token expired"
        if self.max_uses is not None and self.use_count >= self.max_uses:
            return f"this token has been used all {self.max_uses} time(s)"
        return None


class DeviceCertificate(Base):
    """A client certificate issued to a device.

    Revocation is a row update rather than a CRL or OCSP responder (D25): at this
    fleet size a database check during authentication is simpler to operate and
    strictly more current than a periodically published list.
    """

    __tablename__ = "device_certificate"

    id: Mapped[uuid.UUID] = _uuid_pk()
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("device.id", ondelete="CASCADE"), index=True
    )
    serial_hex: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    not_valid_after: Mapped[datetime] = mapped_column(UtcDateTime)
    issued_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)
    revoked_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    revoked_reason: Mapped[str | None] = mapped_column(String(128), default=None)

    device: Mapped[Device] = relationship(lazy="selectin")


class DeviceCommand(Base):
    """A queued transient action for one device.

    Delivery is at-least-once: a command stays deliverable until acknowledged, so a
    device that goes dark mid-execution gets it again. Every command type is
    therefore required to be idempotent — rebooting an already-rebooted device or
    wiping an already-wiped one is harmless.

    ``expires_at`` is what keeps the queue honest offline. A `LOCATE` issued three
    weeks ago answers a question nobody is still asking; it expires rather than
    surprising a device that just came back on the air.
    """

    __tablename__ = "device_command"

    id: Mapped[uuid.UUID] = _uuid_pk()
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("device.id", ondelete="CASCADE"), index=True
    )
    command_type: Mapped[CommandType] = mapped_column(
        Enum(CommandType, native_enum=False, length=24)
    )
    params: Mapped[dict] = mapped_column(JsonDict, default=dict)
    status: Mapped[CommandStatus] = mapped_column(
        Enum(CommandStatus, native_enum=False, length=16),
        default=CommandStatus.PENDING,
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime)
    dispatched_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    completed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)

    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=5, nullable=False)

    result: Mapped[dict | None] = mapped_column(JsonDict, default=None)
    error: Mapped[str | None] = mapped_column(Text, default=None)

    def is_live(self, *, now: datetime) -> bool:
        """Still worth delivering: not finished, not expired, not out of attempts."""
        if self.status in (CommandStatus.SUCCEEDED, CommandStatus.FAILED, CommandStatus.EXPIRED):
            return False
        return now < self.expires_at and self.attempts < self.max_attempts


class BulkAction(Base):
    """One run of a device action on many devices (W545, issues #24 and #25).

    Kept so the console can show each device's result and retry the ones that
    failed, without asking anyone to select them again.
    """

    __tablename__ = "bulk_action"

    id: Mapped[uuid.UUID] = _uuid_pk()
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow, index=True)
    actor: Mapped[str] = mapped_column(String(128), nullable=False, default="admin")
    #: The action's slug in `services.bulk_actions.ACTIONS`, e.g. "lock".
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    params: Mapped[dict] = mapped_column(JsonDict, default=dict)
    #: Where it was started: the fleet page, or a group (kept if it is deleted).
    group_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("device_group.id", ondelete="SET NULL"), default=None)
    group_name: Mapped[str | None] = mapped_column(String(255), default=None)
    #: The run this one retried, if any.
    retry_of: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("bulk_action.id", ondelete="SET NULL"), default=None)


class BulkActionItem(Base):
    """One device in a bulk run: its command, or why it was skipped."""

    __tablename__ = "bulk_action_item"

    id: Mapped[uuid.UUID] = _uuid_pk()
    bulk_action_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("bulk_action.id", ondelete="CASCADE"), index=True)
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("device.id", ondelete="CASCADE"), index=True)
    command_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("device_command.id", ondelete="SET NULL"), default=None)
    #: Set when nothing was sent ("not enrolled yet", "retired"); a check-in,
    #: which is not a command, records "check-in asked" with no command.
    note: Mapped[str | None] = mapped_column(String(255), default=None)
    skipped: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class IdentifierKind(str, enum.Enum):
    """Where a device identifier came from, strongest first.

    Priority matters: a device reports several at once, and when two of them point
    at different records the match has to resolve the same way every time.
    """

    #: ``Build.getSerial()`` — the hardware serial. Survives a factory reset.
    SERIAL = "serial"
    #: A record's original ``serial_number``, backfilled at migration. Preserves the
    #: pre-existing matching behaviour exactly, whatever that string actually was.
    LEGACY = "legacy"
    #: ``Settings.Secure.ANDROID_ID``. **Changes on factory reset**, so it is a weak
    #: identifier kept only to re-adopt a device that once enrolled under it.
    ANDROID_ID = "android_id"


#: Match order. A device supplying several identifiers is resolved by the
#: strongest that is already known, so the outcome does not depend on dict order.
IDENTIFIER_PRIORITY: tuple[IdentifierKind, ...] = (
    IdentifierKind.SERIAL,
    IdentifierKind.LEGACY,
    IdentifierKind.ANDROID_ID,
)


class DeviceIdentifier(Base):
    """One way a device has identified itself.

    A device's reported identity is not a constant — this fleet proved that twice,
    when `Build.getSerial()` was refused and the agent fell back to `ANDROID_ID`,
    which then changed on each factory reset. Matching re-enrolment on a single
    string (D24) forks a new record every time that string moves, orphaning the
    device's history and its group membership.

    Keeping the set means a device that arrives on *any* identity it has used
    before re-adopts its own record, and a new identity source costs a row rather
    than a protocol change.
    """

    __tablename__ = "device_identifier"
    __table_args__ = (
        # Globally unique across kinds: one value must never name two devices, or
        # matching stops being deterministic.
        UniqueConstraint("value", name="uq_device_identifier_value"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("device.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[IdentifierKind] = mapped_column(
        Enum(IdentifierKind, native_enum=False, length=16)
    )
    value: Mapped[str] = mapped_column(String(128), index=True)
    first_seen_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)


class AtakPrefExtract(Base):
    """One request for ATAK's configuration as a .pref, and its result (W433).

    The row exists from the moment an admin asks, so a request waiting for
    someone to open ATAK is visible (``requested``) rather than lost. The
    command is only the doorbell; the file arrives on its own endpoint.

    ⚠️ **Sensitive.** ATAK's export can carry a plaintext certificate password
    (platform reference §10), and the operator chose to keep it exact. Admins
    only; downloads and deletes are audited; ``content`` is never logged.
    """

    __tablename__ = "atak_pref_extract"

    id: Mapped[uuid.UUID] = _uuid_pk()
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("device.id", ondelete="CASCADE"), index=True
    )
    #: The request id the agent and plugin key on (contract: `pref_extract`).
    command_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("device_command.id", ondelete="SET NULL"), default=None, unique=True
    )
    #: requested, ready or failed.
    status: Mapped[str] = mapped_column(String(16), default="requested")
    requested_by: Mapped[str] = mapped_column(String(128))
    requested_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)
    received_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    #: `<DeviceName>.pref_extract.<MMDDYYYY.HH.MM.SS>.pref`, in UTC at receipt.
    file_name: Mapped[str | None] = mapped_column(String(255), default=None)
    content: Mapped[str | None] = mapped_column(Text, default=None)
    size_bytes: Mapped[int | None] = mapped_column(Integer, default=None)
    atak_version: Mapped[str | None] = mapped_column(String(64), default=None)
    #: The plugin's own words when it could not export.
    error: Mapped[str | None] = mapped_column(Text, default=None)


class DeviceLogBundle(Base):
    """One upload of a device's own diagnostic log.

    Stored as text on the row rather than in the content-addressed artifact store.
    That store exists to deduplicate blobs many devices download; a log bundle is
    unique to one device and one moment, so content addressing buys nothing and
    would cost a reference-counted delete on data that should simply age out.

    Capped at upload, so a misbehaving or hostile agent cannot fill the disk one
    check-in at a time.
    """

    __tablename__ = "device_log_bundle"

    id: Mapped[uuid.UUID] = _uuid_pk()
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("device.id", ondelete="CASCADE"), index=True
    )
    # Which request produced it, when there was one. Null for a bundle the agent
    # sent on its own initiative rather than in answer to a command.
    command_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("device_command.id", ondelete="SET NULL"), default=None
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    # What the device said about itself when it uploaded, so a bundle stays
    # interpretable after the device has moved on to another agent build.
    agent_version: Mapped[str | None] = mapped_column(String(32), default=None)
    # True when the agent's own cap trimmed the oldest entries before sending.
    truncated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    collected_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)


class AuditEvent(Base):
    """One change made through the console or the admin API (W421).

    One row per unsafe admin request, written whether it succeeded or not, in a
    session of its own. `summary` and the target are filled in by the handler
    when it has something readable to say; otherwise the method and path speak.

    ⚠️ **A hash chain.** `hash` covers this row and the previous row's hash, so
    a row edited or deleted directly in the database breaks every hash after it,
    and `audit.verify` says where. Never updated after it is written.
    """

    __tablename__ = "audit_event"

    id: Mapped[uuid.UUID] = _uuid_pk()
    #: The chain's order: assigned under the write lock, so it is the order rows
    #: were chained in. A timestamp can tie, and a uuid says nothing about order.
    seq: Mapped[int] = mapped_column(BigInteger, nullable=False, unique=True)
    occurred_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow, index=True)
    actor: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    actor_groups: Mapped[str | None] = mapped_column(String(512), default=None)
    anonymous: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_ip: Mapped[str | None] = mapped_column(String(64), default=None)
    method: Mapped[str] = mapped_column(String(8), nullable=False)
    path: Mapped[str] = mapped_column(String(512), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False, default="request", index=True)
    target_type: Mapped[str | None] = mapped_column(String(32), default=None, index=True)
    target_id: Mapped[str | None] = mapped_column(String(64), default=None, index=True)
    summary: Mapped[str | None] = mapped_column(Text, default=None)
    #: "ok", "refused" (4xx) or "failed" (5xx / an error).
    outcome: Mapped[str] = mapped_column(String(16), nullable=False)
    status_code: Mapped[int | None] = mapped_column(Integer, default=None)
    prev_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)


class AtakSessionLog(Base):
    """One ATAK session's log, collected from a device (W416).

    ATAK writes one `logcatN.txt` per launch in a ring of ten; this is one of
    those sessions. The file itself is in `AtakLogStore`, named by this row's id.

    ⚠️ **One row per session, replaced in place.** The agent sends an early
    copy while a session is still running (the launch that lost a certificate
    usually is), then the whole thing once ATAK has moved on. `session_key`
    (the file name and the session's first timestamp) is what makes the second
    upload the same session rather than a new one, since ATAK reuses the ten
    file names.
    """

    __tablename__ = "atak_session_log"
    __table_args__ = (UniqueConstraint("device_id", "session_key", name="uq_atak_session_log"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("device.id", ondelete="CASCADE"), index=True
    )
    session_key: Mapped[str] = mapped_column(String(160), nullable=False)
    file_name: Mapped[str] = mapped_column(String(32), nullable=False)
    #: When the session began, from its first line. Device time, so it can be
    #: wrong; `uploaded_at` is ours.
    started_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    #: False while the session was still running when this copy was taken.
    complete: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    #: Uncompressed, as checked on arrival.
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    stored_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    atak_version: Mapped[str | None] = mapped_column(String(64), default=None)
    uploaded_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)


class DevicePackageReport(Base):
    """The latest Device Package List Report for one device (W335).

    ⚠️ **One row per device, replaced on each upload.** The operator asked for the
    latest only; a history would be a second feature (what changed since), and a
    table that grows on every button press is not that feature.

    The rows are the device's own account of itself, so everything in them is
    untrusted text: the CSV export neutralises formula prefixes.
    """

    __tablename__ = "device_package_report"

    id: Mapped[uuid.UUID] = _uuid_pk()
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("device.id", ondelete="CASCADE"), unique=True
    )
    command_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("device_command.id", ondelete="SET NULL"), default=None
    )
    packages: Mapped[list] = mapped_column(JsonDict, default=list)
    package_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    agent_version: Mapped[str | None] = mapped_column(String(32), default=None)
    collected_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)


# --------------------------------------------------------------------------- #
# Artifacts and app packages
# --------------------------------------------------------------------------- #


class PartRole(str, enum.Enum):
    BASE = "base"
    SPLIT = "split"
    OBB = "obb"


class Artifact(Base):
    """A content-addressed blob. The digest is the primary key (D8)."""

    __tablename__ = "artifact"

    sha256: Mapped[str] = mapped_column(String(64), primary_key=True)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    media_type: Mapped[str] = mapped_column(String(128), default="application/octet-stream")
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)


class AppPackage(Base):
    """An Android application, tracked across versions.

    ``signature_sha256`` is pinned at first upload. Android refuses an update whose
    signing certificate differs from the installed app, so a mismatch here is a
    guaranteed on-device failure — caught at upload, where the error can say why.
    """

    __tablename__ = "app_package"

    id: Mapped[uuid.UUID] = _uuid_pk()
    package_name: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    label: Mapped[str | None] = mapped_column(String(255), default=None)
    signature_sha256: Mapped[str | None] = mapped_column(String(64), default=None)
    signature_scheme: Mapped[str | None] = mapped_column(String(8), default=None)
    #: W520: JSON list of the signing keys a verified key-rotation lineage proves
    #: are this app's publisher's. NULL = not read yet (`publisher.backfill`).
    signer_lineage: Mapped[str | None] = mapped_column(Text, default=None)
    # The launcher icon, extracted from the APK (W53), stored as the original PNG
    # or WEBP bytes. On the row rather than in the artifact store because these are
    # small, and a column cannot go missing independently of the record that points
    # at it. None for an app whose icon is a vector drawable.
    #
    # ⚠️ **Deferred**, and that is load-bearing. Fourteen places `select(AppPackage)`
    # and one of them — `desired_state` enriching app configs — runs on the **device
    # check-in path**, once per configured app per check-in. Loaded eagerly, every
    # check-in would drag a blob across the wire that nothing on that path reads;
    # our own agent icon is 213 KB. Ask for presence with `icon_media_type`, which
    # is a 32-char column on the main row, not by touching these bytes.
    icon_data: Mapped[bytes | None] = mapped_column(LargeBinary, default=None, deferred=True)
    icon_media_type: Mapped[str | None] = mapped_column(String(32), default=None)
    # The version whose APK was last inspected for a name and an icon.
    #
    # ⚠️ Without this the boot-time backfill never converges. It selects rows with
    # no icon, but an app whose icon is a vector drawable can never *get* one —
    # so it stays selected, and its base APK is re-read in full at every start,
    # forever, to produce nothing. Outlook is 172 MB and costs 1.4 s and 356 MB of
    # heap per attempt. Recording the attempt is what ends that; comparing against
    # the *version* means a newly uploaded build is still re-examined.
    icon_source_version_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, default=None)
    # True when the bytes are an adaptive icon's foreground layer, which is drawn
    # on a 108dp canvas of which only the centre 72dp is meant to be seen. The
    # display has to crop it; a legacy icon must be shown whole.
    icon_adaptive: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default=sa_false()
    )
    # ⚠️ A `store_listed` boolean stood here (W140). It made the store one
    # server-wide shelf every device saw; the shelf is a `Storefront` now, and a
    # policy decides which device gets which one.
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)

    versions: Mapped[list[AppPackageVersion]] = relationship(
        back_populates="package",
        cascade="all, delete-orphan",
        order_by="AppPackageVersion.version_code",
        lazy="selectin",
    )

    @property
    def latest_version(self) -> AppPackageVersion | None:
        return self.versions[-1] if self.versions else None


app_group_member = Table(
    "app_group_member",
    Base.metadata,
    Column("group_id", Uuid, ForeignKey("app_group.id", ondelete="CASCADE"), primary_key=True),
    Column("package_id", Uuid, ForeignKey("app_package.id", ondelete="CASCADE"), primary_key=True),
    Column("position", Integer, nullable=False, default=0),
)


class AppGroup(Base):
    """A named set of app packages, so a policy can reference the group rather than
    listing every package by hand."""

    __tablename__ = "app_group"

    id: Mapped[uuid.UUID] = _uuid_pk()
    name: Mapped[str] = mapped_column(String(128), unique=True)
    description: Mapped[str | None] = mapped_column(Text, default=None)
    #: "apps" or "plugins" (W317), fixed at creation. See `services.app_groups`.
    kind: Mapped[str] = mapped_column(String(16), default="apps", server_default="apps")
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)

    packages: Mapped[list[AppPackage]] = relationship(
        secondary=app_group_member,
        order_by=app_group_member.c.position,
        lazy="selectin",
    )


class WebShortcut(Base):
    """A web link the console builds into a tiny app (W336).

    The built app lives in the Library as an ordinary `AppPackage` with the same
    `package_name`; this row is what it was made from, so it can be made again.
    The icon is kept as the cropped PNG, because a rebuild after an edit to the
    name or address must reuse it.
    """

    __tablename__ = "web_shortcut"

    id: Mapped[uuid.UUID] = _uuid_pk()
    package_name: Mapped[str] = mapped_column(String(64), unique=True)
    label: Mapped[str] = mapped_column(String(64))
    url: Mapped[str] = mapped_column(Text)
    icon_png: Mapped[bytes] = mapped_column(LargeBinary)
    #: Where the icon came from (W337): "site" (the website's own), "letter"
    #: (the site had none: the name's first letter), or "custom" (uploaded).
    #: Decides what an edit offers by default; a site icon is fetched again.
    icon_source: Mapped[str] = mapped_column(String(8), default="custom", server_default="custom")
    #: The newest built version. An edit builds the next one.
    version_code: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)
    created_by: Mapped[str | None] = mapped_column(String(255), default=None)


class Storefront(Base):
    """A named version of the ATLAS store — the apps a user may install for
    themselves — which a policy assigns to a device (W140).

    ⚠️ **Not "profile".** :class:`PolicyProfile` is a policy made of sections and
    the word is used that way throughout this codebase; a second "profile"
    meaning a set of apps would collide in every conversation and every grep.

    ⚠️ **Not :class:`AppGroup` either**, which names *packages*. A shelf that
    offered whichever build happened to be newest would reintroduce the
    automatic selection W139 removed, on the one surface where nobody would
    think to look for it. Each item names a build.

    Before this, store membership was a boolean on the package and every
    enrolled device saw the same shelf. That is what a storefront replaces: the
    shelf is now something a policy hands to a device.
    """

    __tablename__ = "storefront"

    id: Mapped[uuid.UUID] = _uuid_pk()
    name: Mapped[str] = mapped_column(String(128), unique=True)
    description: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)

    items: Mapped[list[StorefrontItem]] = relationship(
        back_populates="storefront",
        cascade="all, delete-orphan",
        order_by="StorefrontItem.position",
        lazy="selectin",
    )


class StorefrontItem(Base):
    """One app on a storefront's shelf, at the build an operator chose.

    ⚠️ **One entry per package**, enforced by the database. Android installs one
    build of a package, so two entries are not a choice between builds — they
    are the same slot filled twice, the same contradiction `AppCatalogSpec`
    rejects for required apps.

    ⚠️ **A build deleted from the library takes its shelf entry with it**
    (`ondelete="CASCADE"`). The alternative would be an entry pointing at
    nothing, which either disappears from the shelf silently or, worse, gets
    quietly resolved to some other build of the same app — and a shelf that
    changes what it offers without anyone deciding to is the thing this whole
    design exists to prevent.
    """

    __tablename__ = "storefront_item"
    __table_args__ = (
        UniqueConstraint(
            "storefront_id", "package_id", name="uq_storefront_one_entry_per_package"
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    storefront_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("storefront.id", ondelete="CASCADE"), index=True
    )
    #: Denormalised from the version purely to carry the constraint above. The
    #: service is the only writer and sets it from `version.package_id`.
    package_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app_package.id", ondelete="CASCADE"), index=True
    )
    version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app_package_version.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer, default=0)

    storefront: Mapped[Storefront] = relationship(back_populates="items")
    package: Mapped[AppPackage] = relationship(lazy="selectin")
    version: Mapped[AppPackageVersion] = relationship(lazy="selectin")


class AppPackageVersion(Base):
    __tablename__ = "app_package_version"
    __table_args__ = (
        UniqueConstraint("package_id", "version_code", name="uq_package_version_code"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    package_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app_package.id", ondelete="CASCADE"), index=True
    )
    version_code: Mapped[int] = mapped_column(Integer)
    version_name: Mapped[str | None] = mapped_column(String(128), default=None)
    min_sdk: Mapped[int | None] = mapped_column(Integer, default=None)
    target_sdk: Mapped[int | None] = mapped_column(Integer, default=None)
    #: Where this build came from (W97): a source name like "fdroid", or NULL for
    #: the honest answer about everything uploaded by hand. An APK fetched from a
    #: remote repository and one an operator carried in are different things to
    #: trust, and only the record can say which afterwards.
    source: Mapped[str | None] = mapped_column(String(32), default=None)
    source_url: Mapped[str | None] = mapped_column(String(1024), default=None)
    #: The device Google Play served this build for (W387): the "Download as"
    #: choice, as the operator read it ("Galaxy Tab S10+ 5G (SM-X828U)"). Play
    #: picks splits, architecture and sometimes the build itself per device, so
    #: this says which devices the build was matched to. NULL for any other source.
    downloaded_as: Mapped[str | None] = mapped_column(String(128), default=None)
    #: CPU architectures this build carries native code for, comma-separated
    #: (W96). ⚠️ **NULL and empty mean different things.** NULL is "uploaded
    #: before anything looked"; empty is "looked, and it carries none" — which is
    #: the build that runs on every device. Collapsing the two would let an
    #: unscanned arm64-only APK pass for universal.
    abis: Mapped[str | None] = mapped_column(String(128), default=None)
    # The ATAK build an ATAK plugin was compiled against, e.g.
    # "com.atakmap.app@5.5.0.CIV". A plugin only loads in that build, so this is a
    # **compatibility key, not a version** — two builds of one plugin targeting
    # different ATAK lines are alternatives, and their versionCodes cannot
    # meaningfully be ranked against each other (D45). NULL for anything that is
    # not an ATAK plugin.
    plugin_api: Mapped[str | None] = mapped_column(String(128), default=None)
    # The managed configuration this build declares, as JSON: `{key: restrictionType}`
    # for every top-level key in its `<restrictions>` document (W49).
    #
    # Stored rather than re-read because the desired state is rebuilt on every
    # check-in for every device, and rescanning a 130 MB Chrome APK each time to
    # recover three integers is not a trade worth making. Safe to store precisely
    # because a version row is **immutable** — its bytes never change, so this can
    # never drift from the build it describes. NULL means "not scanned yet", which
    # is different from "declares nothing" (an empty object).
    declared_config: Mapped[str | None] = mapped_column(Text, default=None)
    #: JSON `{bundle key: {child key: restrictionType}}` (W357). NULL = never
    #: scanned (a build ingested before W357), filled on first need.
    declared_bundles: Mapped[str | None] = mapped_column(Text, default=None)
    #: W407: whether this build's embedded apps have been looked for. Set at
    #: ingest for a plugin, and by `plugin_companions.backfill` for builds
    #: uploaded before, so no base APK is re-read at every boot.
    companions_scanned: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=sa_false()
    )
    # ⚠️ There was a `published` flag here and it is gone (W139). It meant
    # "eligible for automatic selection", and automatic selection is gone with
    # it: a policy names the exact build it installs. A build is in the library
    # or it is not.
    uploaded_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)
    #: W523: set when Update All added this as a newer build while a test group
    #: was set; the test group gets it first (`staged_release`).
    staged_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    #: W523: Release now. Every device on "Always the newest build" may get it.
    released_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    #: W523: Hold. Only the test group gets it while held.
    held: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())

    package: Mapped[AppPackage] = relationship(back_populates="versions")
    files: Mapped[list[AppPackageFile]] = relationship(
        back_populates="version", cascade="all, delete-orphan", lazy="selectin"
    )
    #: W519 C5: another model's own copy of a part, when Play gave that model the
    #: same versionCode with different bytes (a different base, or a same-named
    #: split). **Never part of `files`**: everything that reads "the base" or
    #: "the parts" keeps seeing one set. Only `model_builds.files_for` sends one.
    variant_files: Mapped[list["AppPackageVariantFile"]] = relationship(
        back_populates="version", cascade="all, delete-orphan", lazy="selectin"
    )
    #: W519: the models Google Play served this build to, for the pages that
    #: say who a build is for. Read-only: `model_builds` writes the rows.
    served_models: Mapped[list["ModelBuild"]] = relationship(
        "ModelBuild", viewonly=True, order_by="ModelBuild.model_key"
    )

    @property
    def served_label(self) -> str | None:
        """Who this build is for: its models (W519), else the profile it came as."""
        if self.served_models:
            from app.services import model_builds

            return ", ".join(model_builds.model_label(r.model_key) for r in self.served_models)
        return self.downloaded_as

    @property
    def has_obb(self) -> bool:
        """True when this version carries an OBB expansion file.

        A normally-installed Device Owner cannot place another app's OBB on the
        device — scoped storage blocks ``Android/obb/<pkg>/`` even with all-files
        access (verified EACCES on ``SM-X520``). Surfaced so the operator sees it
        before assigning, not as missing assets at runtime.
        """
        return any(f.role == PartRole.OBB for f in self.files)


class AppPackageFile(Base):
    """One installable part: the base APK, a split, or an OBB expansion file."""

    __tablename__ = "app_package_file"

    id: Mapped[uuid.UUID] = _uuid_pk()
    version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app_package_version.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[PartRole] = mapped_column(Enum(PartRole, native_enum=False, length=8))
    file_name: Mapped[str] = mapped_column(String(255))
    split_name: Mapped[str | None] = mapped_column(String(128), default=None)
    artifact_sha256: Mapped[str] = mapped_column(
        String(64), ForeignKey("artifact.sha256", ondelete="RESTRICT"), index=True
    )

    version: Mapped[AppPackageVersion] = relationship(back_populates="files")
    artifact: Mapped[Artifact] = relationship(lazy="selectin")


class AppPackageVariantFile(Base):
    """One model's own copy of a part of a build (W519 C5).

    Google Play can give two models the same versionCode, signed by the same key,
    with a different base APK (Facebook 707615136: 129 MB for the BLU View 3,
    243 MB for the Tab S10 FE) and same-named splits whose bytes differ. The
    library keeps one build per versionCode, so the second model's differing
    files are kept here, and `ModelBuild.files` says which files each model gets.
    Same columns as `AppPackageFile`, so either can be sent to a device.
    """

    __tablename__ = "app_package_variant_file"

    id: Mapped[uuid.UUID] = _uuid_pk()
    version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app_package_version.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[PartRole] = mapped_column(Enum(PartRole, native_enum=False, length=8))
    file_name: Mapped[str] = mapped_column(String(255))
    split_name: Mapped[str | None] = mapped_column(String(128), default=None)
    artifact_sha256: Mapped[str] = mapped_column(
        String(64), ForeignKey("artifact.sha256", ondelete="RESTRICT"), index=True
    )

    version: Mapped[AppPackageVersion] = relationship(back_populates="variant_files")
    artifact: Mapped[Artifact] = relationship(lazy="selectin")


class AppPackageCompanion(Base):
    """A companion app carried inside an ATAK plugin build (W407).

    A plugin such as TAK Beacon ships the app it works with as
    `assets/takbeacon.apk` and installs it from inside ATAK, which needs the
    user to confirm and which a kiosk blocks. The companion is ingested as its
    own library app, and this row says which plugin build carried which
    companion build, so the one delivered beside a plugin is the one that
    shipped in it.

    ⚠️ **Version to version, both sides cascade.** Deleting either build takes
    the link with it and leaves the other app in the library: a plugin's
    companion is an app in its own right, pinnable and requirable alone.
    """

    __tablename__ = "app_package_companion"
    __table_args__ = (
        UniqueConstraint(
            "plugin_version_id", "companion_version_id", name="uq_companion_link"
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    plugin_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app_package_version.id", ondelete="CASCADE"), index=True
    )
    companion_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app_package_version.id", ondelete="CASCADE"), index=True
    )
    #: Where in the plugin it was found, e.g. "assets/takbeacon.apk".
    asset_path: Mapped[str] = mapped_column(String(512))
    #: Whether the companion has a launcher activity, so a kiosk knows whether
    #: it can be a tile. Read once here: launch activities are not stored.
    launchable: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())

    plugin_version: Mapped[AppPackageVersion] = relationship(
        foreign_keys=[plugin_version_id], lazy="selectin"
    )
    companion_version: Mapped[AppPackageVersion] = relationship(
        foreign_keys=[companion_version_id], lazy="selectin"
    )


class ManagedFile(Base):
    """An arbitrary file an admin has published: a zip, a .pref, a cert, a map source.

    Separate from :class:`AppPackage` because APKs are inspected and validated against
    Android-specific structure, while these are opaque payloads whose meaning comes
    entirely from the policy that places them.
    """

    __tablename__ = "managed_file"

    id: Mapped[uuid.UUID] = _uuid_pk()
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text, default=None)
    original_filename: Mapped[str] = mapped_column(String(255))
    media_type: Mapped[str] = mapped_column(String(128), default="application/octet-stream")
    # Detected at upload, so the policy layer can refuse to mark a non-archive for
    # extraction instead of failing on the device.
    is_archive: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # A zip carrying MANIFEST/manifest.xml that satisfies ATAK's own validity
    # rules (W91, Android reference §11). Detected at upload for the same reason
    # `is_archive` is: the policy picker can then offer packages rather than
    # arbitrary zips, and a file ATAK would ignore is refused where the operator
    # is standing rather than on a tablet.
    #
    # ⚠️ Not every archive is a data package and not every data package is only
    # an archive, so this is its own column rather than a refinement of
    # `is_archive`.
    is_data_package: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default=sa_text("false")
    )
    #: The manifest's UID (W344), kept so a duplicate can be recognised without
    #: opening every stored zip. Filled at upload; older rows are filled the first
    #: time a duplicate check needs them.
    package_uid: Mapped[str | None] = mapped_column(String(255), default=None, index=True)
    artifact_sha256: Mapped[str] = mapped_column(
        String(64), ForeignKey("artifact.sha256", ondelete="RESTRICT"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)

    # False for a file uploaded from inside a policy editor — a wallpaper, say.
    # It is an ordinary managed file in every way that matters to the device; it
    # simply is not part of the browsable Content library, because an operator who
    # picked an image for one policy did not mean to publish an asset to the fleet's
    # catalogue. Listings filter on this; nothing in the delivery path reads it.
    in_library: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False, server_default=sa_text("true")
    )

    # Suggested deployment, set on the Content page. These are *defaults* the
    # policy editor pre-fills — the authoritative destination/persist/extract for a
    # given placement still live on the FILES policy entry that places the file.
    default_dest_path: Mapped[str | None] = mapped_column(String(512), default=None)
    default_persist: Mapped[bool | None] = mapped_column(Boolean, default=None)
    default_extract: Mapped[bool | None] = mapped_column(Boolean, default=None)
    default_extract_to: Mapped[str | None] = mapped_column(String(512), default=None)
    default_overwrite: Mapped[str | None] = mapped_column(String(16), default=None)

    artifact: Mapped[Artifact] = relationship(lazy="selectin")


class DeviceFileSelection(Base):
    """An optional file a device's user chose to install (F4).

    The server offers; the device reports back what was taken. Recording it here is
    what lets an admin see which optional items are actually out in the fleet,
    rather than only what was made available.
    """

    __tablename__ = "device_file_selection"
    __table_args__ = (
        UniqueConstraint("device_id", "file_id", name="uq_device_file_selection"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("device.id", ondelete="CASCADE"), index=True
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("managed_file.id", ondelete="CASCADE"), index=True
    )
    applied_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)

    file: Mapped[ManagedFile] = relationship(lazy="selectin")


class EffectivePolicyCache(Base):
    """Memoized resolver output for one device, invalidated on any input change.

    Invalidation flips ``stale`` rather than deleting the row. The retained payload
    is the baseline the refresh compares against to decide whether
    ``Device.state_version`` should move — deleting it would make every invalidation
    look like a change and wake the fleet over cosmetic edits.
    """

    __tablename__ = "effective_policy_cache"

    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("device.id", ondelete="CASCADE"), primary_key=True
    )
    state_version: Mapped[int] = mapped_column(Integer, nullable=False)
    payload: Mapped[dict] = mapped_column(JsonDict)
    stale: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    computed_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)
    # The soonest moment a scheduled policy goes live, or NULL when none is
    # pending anywhere (W191).
    #
    # ⚠️ **Without this, a scheduled deployment silently never lands.** Nothing
    # marks this row stale when a clock passes a date — a payload computed at
    # 07:00 is perfectly fresh at 08:00 — so the resolver, which does read the
    # clock, would never be asked again. Storing the horizon is what makes the
    # next read recompute; it is not an optimisation, it is the expiry.
    next_transition_at: Mapped[datetime | None] = mapped_column(
        UtcDateTime, default=None
    )


# --------------------------------------------------------------------------- #
# Admin: settings store and custom attributes
# --------------------------------------------------------------------------- #


class AppSetting(Base):
    """A key/value the operator edits through the Admin console — EULA text, SMTP,
    directory and SMS credentials, geofencing defaults. Environment-backed settings
    are not stored here; they are shown read-only with their variable name."""

    __tablename__ = "app_setting"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow, onupdate=_utcnow)
    updated_by: Mapped[str | None] = mapped_column(String(128), default=None)


class AlertRecipient(Base):
    """Somebody who is told when the fleet needs attention (W195).

    ⚠️ **Disabling is not deleting, and both exist on purpose.** Somebody
    goes on leave, or an address starts bouncing and is drowning the relay; the
    operator wants them off the list *today* without losing the record of who
    was on it. Deleting a row to silence it for a fortnight is how a recipient
    list quietly loses the person who should have been told.
    """

    __tablename__ = "alert_recipient"

    id: Mapped[uuid.UUID] = _uuid_pk()
    #: Lower-cased on the way in, and unique. Two rows differing only in case
    #: are one person receiving everything twice.
    address: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    #: What to call them in the console. Blank is fine — the address is the
    #: identity, and demanding a label would be a field people type "ops" into.
    label: Mapped[str | None] = mapped_column(String(128), default=None)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)
    created_by: Mapped[str | None] = mapped_column(String(128), default=None)


class AlertRule(Base):
    """One thing worth being told about (W195).

    Three kinds, and the split is not cosmetic — it is *when* the rule can
    possibly fire:

    * ``event`` — at the moment code does the thing. A device finished
      enrolling; it fires once because the moment happens once.
    * ``stale`` — no check-in for a stated span. Found by looking.
    * ``custom`` — operator-defined conditions over device fields. Also found by
      looking.

    ⚠️ **The last two are still true on the next sweep**, which is why
    raising an alert is recorded rather than merely sent. See chunk 3.

    ``config`` is per-kind and validated by `app.services.alert_rules`, the same
    shape as the policy type registry: a fourth kind needs a validator and
    nothing else.
    """

    __tablename__ = "alert_rule"

    id: Mapped[uuid.UUID] = _uuid_pk()
    kind: Mapped[str] = mapped_column(String(16), index=True)
    #: What the console calls it. Derived for event rules, typed by the operator
    #: for the others — a list of custom rules called "custom rule" is a list
    #: nobody can act on.
    name: Mapped[str] = mapped_column(String(128))
    enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False, server_default=sa_true()
    )
    config: Mapped[dict] = mapped_column(JsonDict, default=dict)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)
    created_by: Mapped[str | None] = mapped_column(String(128), default=None)
    #: W422: when a rule that checks something outside ATLAS (a plugin
    #: catalog) last ran, and what came of it, for the rule's row. NULL for
    #: the device kinds, which are checked every sweep.
    last_checked_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    last_result: Mapped[str | None] = mapped_column(Text, default=None)
    #: W436: when an update-check rule runs, `{"time": "HH:MM", "days": [0..6]}`
    #: in the console's timezone (Monday is 0). NULL is the default, every day
    #: at 06:00 (`alert_schedule.DEFAULT`). Not part of `config`, because
    #: `config` decides "the same rule twice".
    schedule: Mapped[dict | None] = mapped_column(JsonDict, default=None)
    #: The scheduled slot this rule last ran for. "Check now" leaves it alone,
    #: so a manual check never moves or eats the schedule.
    last_scheduled_run_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)


class AlertOccurrence(Base):
    """One time one rule had something to say about one device (W195).

    ⚠️ **A moment or an interval, and which one decides everything.**

    * An **event** rule records a moment: a device finished enrolling. It is
      written already closed, because the thing it describes is over. Two
      enrolments are two occurrences, and neither suppresses the other — a
      device that is disenrolled and re-enrolled has genuinely enrolled twice.
    * A **stale** or **custom** rule records an interval: this device has been
      quiet since Tuesday. It is written open and closed when the condition
      stops holding.

    That is what makes suppression possible at all. A device with no check-in
    for 72 hours also has none for 73, 74 and 75; while an occurrence is open,
    the same rule raises nothing further about the same device. Without it, that
    is an email every sweep for every quiet device for ever — which is how a
    team learns to file alerts somewhere they are not read.
    """

    __tablename__ = "alert_occurrence"
    __table_args__ = (
        # ⚠️ The index the suppression check runs on, every sweep, for every
        # rule and device. Without it the cost of "is one already open" grows
        # with the whole history of the table.
        Index("ix_alert_occurrence_open", "rule_id", "device_id", "cleared_at"),
        # W422: "was this build already reported", every daily check.
        Index("ix_alert_occurrence_subject", "rule_id", "subject"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    rule_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("alert_rule.id", ondelete="CASCADE"), index=True
    )
    #: ⚠️ **SET NULL, not CASCADE, and disenrolment is exactly why.**
    #: `disenroll.complete` deletes the device row — that is what disenrolment
    #: *is* — so a cascade would delete the "device disenrolled" alert in the
    #: same breath as recording it, and the one event most worth telling somebody
    #: about would be the one that could never be sent.
    #:
    #: The row survives with no device, which is why `detail` carries the serial:
    #: an alert whose subject has been deleted still has to say who it was about.
    device_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("device.id", ondelete="SET NULL"), index=True, default=None
    )
    raised_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)
    #: NULL while the condition still holds. Equal to `raised_at` for an event,
    #: which was over before it was written.
    cleared_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    #: What was true at the time, for the message. Kept rather than recomputed:
    #: by the time anyone reads it the battery has charged and the device has
    #: checked in, and "why did this fire" would have no answer.
    #:
    #: ⚠️ It also carries the serial, because `device_id` can become NULL —
    #: see above. This is the only thing that still identifies a disenrolled
    #: device once its record is gone.
    detail: Mapped[str | None] = mapped_column(Text, default=None)
    #: W422: what a rule that is not about a device said this about, such as
    #: `com.example.plugin@123` (a package at one catalog build). Its
    #: suppression key: one occurrence per rule and subject, ever, so a build is
    #: reported once and only a newer one is reported again.
    subject: Mapped[str | None] = mapped_column(String(255), default=None)
    #: When this was included in a message. NULL means nobody has been told yet.
    #:
    #: ⚠️ **Set only after a send succeeds**, so a mail server that is down
    #: means the alert waits rather than vanishing. An alert nobody received and
    #: nobody knows about is worse than no alerting at all: the operator
    #: believes they are being watched over.
    notified_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)


class AppUpdateFinding(Base):
    """A newer build an update-check rule last found for a library package (W454).

    An `AlertOccurrence` is news: the build was reported, once, and that row
    never says whether the build is still waiting. This is state: each check
    that runs replaces its rule's rows with what it found, so the library badge
    and the dashboard card grow and shrink with the checks.

    ⚠️ **A row is not proof the update is still waiting.** Importing the build
    clears it at once because every read compares it with the library again
    (`app_update_findings.outstanding`); the row itself goes at the next check.
    """

    __tablename__ = "app_update_finding"
    __table_args__ = (UniqueConstraint("rule_id", "package_name"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    rule_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("alert_rule.id", ondelete="CASCADE"), nullable=False, index=True
    )
    package_name: Mapped[str] = mapped_column(String(255), nullable=False)
    version_code: Mapped[int] = mapped_column(Integer, nullable=False)
    version_name: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    #: The catalog's name for the app, as the email names it.
    label: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    #: The email's line for it (`plugin_updates.Newer.detail`), kept as found.
    detail: Mapped[str] = mapped_column(Text, nullable=False)
    #: When this rule first found this build. A newer build resets it.
    found_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow, nullable=False)


class TakCaRetirement(Base):
    """A TAK Server intermediate CA the operator is moving devices off (W453).

    While a row exists, every `enroll` connection on a device whose ATLAS
    plugin reports a client certificate from this issuer is sent the login
    again, with the issuer listed in `reenroll_issuers`, so the plugin
    re-enrolls it (contract: "Moving to a new intermediate"). A device that
    has moved stops getting the login. Deleting the row stops the move.

    ⚠️ ATLAS never reads or changes TAK Server. The date is the operator's
    plan for removing the CA from TAK Server's truststore; nothing happens
    by itself when it passes.
    """

    __tablename__ = "tak_ca_retirement"

    id: Mapped[uuid.UUID] = _uuid_pk()
    #: The issuer DN exactly as devices report it (`cert_issuer`, RFC 2253).
    issuer: Mapped[str] = mapped_column(String(1024), nullable=False, unique=True)
    retire_by: Mapped[date | None] = mapped_column(Date, default=None)
    started_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow, nullable=False)
    started_by: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    #: W459: whether ATAK applies the TAK Server's config pref and its channels
    #: pref (`enable-channels.pref`) during this rotation's re-enrollments, with
    #: no prompt. None on a retirement started before W459: ATAK behaves as set.
    accept_config: Mapped[bool | None] = mapped_column(Boolean, default=None)
    accept_channels: Mapped[bool | None] = mapped_column(Boolean, default=None)


class CustomAttribute(Base):
    """An operator-defined field attached to devices — asset tag, owning unit,
    deployment date. Not interpreted by the MDM; it is for the operator's own
    inventory."""

    __tablename__ = "custom_attribute"

    id: Mapped[uuid.UUID] = _uuid_pk()
    name: Mapped[str] = mapped_column(String(64), unique=True)
    # string | number | boolean | date — validated in the schema, not a DB enum.
    attr_type: Mapped[str] = mapped_column(String(16), default="string")
    description: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)


class DistrustedCa(Base):
    """A CA an operator added to the distrusted list (W432).

    ATLAS's own vetted entries are code (`services/distrusted_cas.BUILTIN`), not
    rows, so a release can correct them and no operator can delete one."""

    __tablename__ = "distrusted_ca"

    id: Mapped[uuid.UUID] = _uuid_pk()
    #: Upper-case hex of the certificate's SHA-256, the only thing matched on.
    sha256: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    reason: Mapped[str | None] = mapped_column(Text, default=None)
    added_by: Mapped[str] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)


class DeviceAttributeValue(Base):
    __tablename__ = "device_attribute_value"

    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("device.id", ondelete="CASCADE"), primary_key=True
    )
    attribute_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("custom_attribute.id", ondelete="CASCADE"), primary_key=True
    )
    value: Mapped[str] = mapped_column(Text, default="")

    attribute: Mapped[CustomAttribute] = relationship(lazy="selectin")


class GooglePlayLinkStatus(str, enum.Enum):
    UNLINKED = "unlinked"
    LINKED = "linked"
    #: The stored token stopped working. Google can revoke an AAS token, and an
    #: account can be locked — both need a human to mint a new one.
    BROKEN = "broken"


class GooglePlayLink(Base):
    """The single Google account this ATLAS instance downloads Play apps as (W99).

    One row, id 1, for the same reason `TakGovLink` is a singleton: ATLAS is one
    instance per operator.

    ⚠️ **The AAS token is a durable bearer credential to a real Google account.**
    Anyone holding it can act as that account against Play. It is sealed with the
    same `TokenVault` as every other stored secret, is never rendered back to the
    console once saved, and `unlink` destroys it.

    ⚠️ **`device_profile` is part of the credential's meaning, not decoration.**
    Play serves *device-matched* builds, so the profile decides which
    architecture arrives. It is stored rather than defaulted at call time, so what
    a device was handed can be explained afterwards — the lesson R19 cost a week
    to learn.

    ⚠️ **Using this violates Play's Terms of Service §3.3** and the account may be
    locked. That is the operator's decision, made knowingly; the console says so
    where the token is entered rather than burying it.
    """

    __tablename__ = "google_play_link"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    status: Mapped[GooglePlayLinkStatus] = mapped_column(
        Enum(GooglePlayLinkStatus, native_enum=False, length=16),
        default=GooglePlayLinkStatus.UNLINKED,
    )

    #: The account downloads are made as. Shown in the console; not a secret.
    email: Mapped[str | None] = mapped_column(String(256), default=None)
    #: Fernet-sealed AAS token. Never leaves the server unsealed.
    aas_token_sealed: Mapped[str | None] = mapped_column(Text, default=None)
    #: apkeep's device profile, e.g. "px_9a". See the class note.
    device_profile: Mapped[str] = mapped_column(String(64), default="px_9a")

    linked_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    linked_by: Mapped[str | None] = mapped_column(String(128), default=None)
    #: Why the last attempt failed, shown verbatim — these name the actual
    #: problem, and paraphrasing them into "link failed" throws that away.
    last_error: Mapped[str | None] = mapped_column(Text, default=None)


class PlayDeviceProfile(Base):
    """How Google Play sees one device model, captured from a fleet device (W312).

    One row per `Build.MODEL`; the newest capture replaces the last. Google Play
    downloads can be made "as" this model, so Play serves the build that model
    would get. `properties` is apkeep's device-properties map, cleaned on the way in
    (`app.services.play_profiles.clean`).

    ⚠️ Carries no region: the agent fixes carrier codes and the time zone to the
    Flagship profile's values, so a device's SIM can't change what Play serves.
    """

    __tablename__ = "play_device_profile"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    #: `Build.MODEL`, whitespace-collapsed and upper-cased: the lookup key.
    model_key: Mapped[str] = mapped_column(String(64), unique=True)
    #: `Build.MODEL` as the device reported it.
    model: Mapped[str] = mapped_column(String(64))
    manufacturer: Mapped[str] = mapped_column(String(64), default="")
    properties: Mapped[dict] = mapped_column(JsonDict)
    #: Serial of the device it came from. A string, not a foreign key: the profile
    #: outlives the device that taught it.
    captured_from: Mapped[str | None] = mapped_column(String(64), default=None)
    captured_at: Mapped[datetime] = mapped_column(UtcDateTime)


class TakGovLinkStatus(str, enum.Enum):
    UNLINKED = "unlinked"
    #: A device-authorization code has been issued and the operator has not yet
    #: entered it at tak.gov, or has and we have not yet noticed.
    PENDING = "pending"
    LINKED = "linked"
    #: The link was live and stopped working — most often a rotated refresh token
    #: that was lost, which needs a human to re-enter a code.
    BROKEN = "broken"


class TakGovLink(Base):
    """The single TAK.gov account this ATLAS instance pulls plugins as.

    One row, id 1. ATLAS is one instance per operator, so the per-tenant model in
    `tpc.md` collapses to a singleton — but it stays a table rather than settings
    because it carries a state machine, timestamps, and a credential that must not
    sit in `app_setting`, which is plaintext.

    ⚠️ The refresh token is a **durable bearer credential to a named person's
    TAK.gov account**, it inherits exactly that person's entitlements, and it does
    not idle out. It is sealed with the same `TokenVault` as enrollment tokens.

    ⚠️ Keycloak **rotates the refresh token on every refresh** and invalidates the
    old one. `previous_refresh_token` exists solely so that losing the race —
    crashing between "received" and "committed" — costs a retry rather than a trip
    to tak.gov for a human to type a code.
    """

    __tablename__ = "tak_gov_link"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    status: Mapped[TakGovLinkStatus] = mapped_column(
        Enum(TakGovLinkStatus, native_enum=False, length=16),
        default=TakGovLinkStatus.UNLINKED,
    )

    # --- device-authorization flow, only meaningful while PENDING ---
    device_code: Mapped[str | None] = mapped_column(Text, default=None)
    user_code: Mapped[str | None] = mapped_column(String(64), default=None)
    verification_uri: Mapped[str | None] = mapped_column(Text, default=None)
    verification_uri_complete: Mapped[str | None] = mapped_column(Text, default=None)
    #: Seconds between polls, raised when the server answers `slow_down`.
    poll_interval_seconds: Mapped[int] = mapped_column(Integer, default=5)
    code_expires_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)

    # --- credentials ---
    refresh_token_sealed: Mapped[str | None] = mapped_column(Text, default=None)
    previous_refresh_token_sealed: Mapped[str | None] = mapped_column(Text, default=None)
    access_token_sealed: Mapped[str | None] = mapped_column(Text, default=None)
    access_expires_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)

    # --- who linked, for the console ---
    account_label: Mapped[str | None] = mapped_column(String(256), default=None)
    linked_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    linked_by: Mapped[str | None] = mapped_column(String(128), default=None)

    #: Why the last operation failed, shown verbatim. An undocumented API fails in
    #: undocumented ways, and paraphrasing them loses the only clue there is.
    last_error: Mapped[str | None] = mapped_column(Text, default=None)
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, default=_utcnow, onupdate=_utcnow
    )


# --------------------------------------------------------------------------- #
# Where devices have been (W106)
# --------------------------------------------------------------------------- #


class LocationSource(str, enum.Enum):
    """Why this point exists. Kept because the three are not equally trustworthy
    and an operator reading a track deserves to know which is which."""

    #: The device reported it on its own schedule, per the tracking policy.
    PERIODIC = "periodic"
    #: An operator asked, via the `locate` command.
    COMMAND = "command"
    #: Recorded because a geofence condition changed (W106 C4).
    GEOFENCE = "geofence"


class DeviceLocation(Base):
    """One position report from one device.

    ⚠️ **This is the only table in the schema expected to reach millions of rows**,
    and the two decisions below follow from that rather than from house style.

    **A `bigint` identity key, not a `uuid4`.** Everything else here uses
    :func:`_uuid_pk`, and for tables of thousands of rows that is right. Random
    keys on an append-only table scatter every insert across the index instead of
    filling the rightmost page, which costs write throughput and bloats the index
    precisely as the table gets big. Nothing links to a point by id, so the key
    carries no meaning worth randomising.

    **Two timestamps, and they mean different things.**

    * ``recorded_at`` is the device's own fix time. It can be stale by hours —
      `LocateCommandHandler` returns *last known* position deliberately, since a
      live fix can take minutes indoors — and it can be wrong outright if the
      device's clock is.
    * ``received_at`` is when this server was told, which is the only timestamp we
      can vouch for.

    A track drawn on ``recorded_at`` is the honest one; ``received_at`` is what
    explains a device that went quiet and then delivered six hours at once.
    Recording only one of them would make those two situations indistinguishable.
    """

    __tablename__ = "device_location"

    #: ⚠️ `bigint` on Postgres, `INTEGER` on SQLite — and the variant is load-bearing,
    #: not tidiness. SQLite auto-assigns a rowid only for a column declared exactly
    #: `INTEGER PRIMARY KEY`; a `BIGINT` one is an ordinary column that stays NULL,
    #: so every insert fails a NOT NULL check under the test suite while working
    #: perfectly in production.
    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("device.id", ondelete="CASCADE"), index=True
    )

    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)

    #: Reported accuracy radius in metres. NULL means the device did not say —
    #: never "perfectly accurate". The console shows those two differently.
    accuracy_m: Mapped[float | None] = mapped_column(Float, default=None)
    #: `gps`, `network`, or whatever the platform called it. Free text on purpose:
    #: it is the device's word, and an OEM may use one we have never seen.
    provider: Mapped[str | None] = mapped_column(String(32), default=None)

    recorded_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    received_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)

    source: Mapped[LocationSource] = mapped_column(
        Enum(LocationSource, native_enum=False, length=16),
        default=LocationSource.PERIODIC,
    )

    device: Mapped[Device] = relationship(lazy="selectin")

    __table_args__ = (
        # Every read is "this device, newest first" — the detail page's latest
        # point, the history range, and the retention purge alike.
        Index("ix_device_location_device_recorded", "device_id", "recorded_at"),
        # ⚠️ Refused at the database, not only in the schema. A latitude of 91 is
        # not a coordinate, and a NaN silently poisons every bounding box drawn
        # from the table thereafter.
        CheckConstraint(
            "latitude >= -90 AND latitude <= 90", name="ck_device_location_latitude"
        ),
        CheckConstraint(
            "longitude >= -180 AND longitude <= 180",
            name="ck_device_location_longitude",
        ),
        CheckConstraint(
            "accuracy_m IS NULL OR accuracy_m >= 0", name="ck_device_location_accuracy"
        ),
    )


class DeviceUpdateRecord(Base):
    """One update a device installed, or failed to install (W567, issue #32).

    Server-side, so it outlives the device's own logs. Made by
    `services.update_history` from what the server sees change: check-in facts
    (firmware, security patch, Google Play system update, agent, ATAK) and the
    difference between two package reports. `at` is when it happened: the
    package's own install time when the device gave one, else the check-in
    that first showed it.
    """

    __tablename__ = "device_update_record"

    id: Mapped[uuid.UUID] = _uuid_pk()
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("device.id", ondelete="CASCADE"), nullable=False)
    at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    #: "os", "play_system", "system_app", "managed_app" or "atlas".
    category: Mapped[str] = mapped_column(String(16), nullable=False)
    #: A package name, or "firmware", "security_patch", "play_system_update".
    component: Mapped[str] = mapped_column(String(255), nullable=False)
    label: Mapped[str | None] = mapped_column(String(255), default=None)
    from_version: Mapped[str | None] = mapped_column(String(200), default=None)
    to_version: Mapped[str | None] = mapped_column(String(200), default=None)
    #: "installed" or "failed".
    result: Mapped[str] = mapped_column(String(16), nullable=False)
    detail: Mapped[str | None] = mapped_column(String(300), default=None)
    #: "manual", "scheduled" or "automatic".
    trigger: Mapped[str] = mapped_column(String(16), nullable=False)
    restart_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    #: Where the server saw it: "checkin", "package_report", "update_now", "command".
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)

    __table_args__ = (
        Index("ix_device_update_record_device_at", "device_id", "at"),
    )


class DeviceEvent(Base):
    """Something that happened on or about a device (W533, issue #9).

    From the agent (`source` "agent", with its `stream` and `seq`), from security
    logging ("security_log", also with stream and seq) or made by the server
    ("server": no stream, no seq). The unique index on (device, stream, seq)
    makes a repeated check-in add nothing; NULLs never clash, so server events
    need no numbers. `at` is the device's clock for device events.
    """

    __tablename__ = "device_event"

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("device.id", ondelete="CASCADE"), nullable=False
    )
    stream: Mapped[int | None] = mapped_column(BigInteger, default=None)
    seq: Mapped[int | None] = mapped_column(BigInteger, default=None)
    at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    #: "info", "warning" or "error".
    severity: Mapped[str] = mapped_column(String(8), nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    detail: Mapped[dict | None] = mapped_column(JsonDict, default=None)
    received_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)

    __table_args__ = (
        Index("ix_device_event_device_at", "device_id", "at"),
        Index("ux_device_event_stream_seq", "device_id", "stream", "seq", unique=True),
    )


class DeviceHealthSample(Base):
    """One reading of a device's health, for its charts (W532, issue #9).

    At most one per device per 15 minutes (`hardware_health.SAMPLE_EVERY`), kept
    for `health.retention_days`. The few values a chart or a fleet filter
    needs, as columns; the whole latest report stays on `Device.health`.
    A `bigint` identity like `DeviceWebEvent`: this table grows with the fleet.
    """

    __tablename__ = "device_health_sample"

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("device.id", ondelete="CASCADE"), nullable=False
    )
    at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    battery_level: Mapped[int | None] = mapped_column(Integer, default=None)
    charging: Mapped[bool | None] = mapped_column(Boolean, default=None)
    plug: Mapped[str | None] = mapped_column(String(32), default=None)
    battery_health: Mapped[str | None] = mapped_column(String(32), default=None)
    temperature_c: Mapped[float | None] = mapped_column(Float, default=None)
    rssi_dbm: Mapped[int | None] = mapped_column(Integer, default=None)
    #: The best SIM's level, 0-4.
    signal_level: Mapped[int | None] = mapped_column(Integer, default=None)
    storage_free_bytes: Mapped[int | None] = mapped_column(BigInteger, default=None)
    memory_available_bytes: Mapped[int | None] = mapped_column(BigInteger, default=None)
    uptime_s: Mapped[int | None] = mapped_column(BigInteger, default=None)
    boot_count: Mapped[int | None] = mapped_column(Integer, default=None)

    __table_args__ = (
        Index("ix_device_health_sample_device_at", "device_id", "at"),
    )


class DeviceWebEvent(Base):
    """One site an app on a device looked up, as the ATLAS filter saw it (W501).

    The second table expected to reach millions of rows, so it follows
    :class:`DeviceLocation`: a ``bigint`` identity key (inserts fill the right of
    the index) and nothing links to a row by id.

    **One row is one (site, app) seen within a few minutes, not one packet.**
    The filter collapses the A/AAAA/HTTPS triple and quick repeats on the device
    (``lookups`` keeps the count), which is what keeps a news page at tens of
    rows instead of hundreds (platform reference, W501 chunk 2).

    **Idempotent on (device, stream, seq).** The filter numbers its events in a
    stream it names once at first start; a retried upload repeats numbers the
    server already has and they are skipped. A reinstalled filter starts a new
    stream, so restarting at 1 is never taken for a repeat.

    ``looked_up_at`` is the device's clock (what the operator reads);
    ``received_at`` is when this server was told.
    """

    __tablename__ = "device_web_event"

    #: ⚠️ `bigint` on Postgres, `INTEGER` on SQLite, as for DeviceLocation.
    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("device.id", ondelete="CASCADE"), nullable=False
    )
    stream: Mapped[int] = mapped_column(BigInteger, nullable=False)
    seq: Mapped[int] = mapped_column(BigInteger, nullable=False)
    hostname: Mapped[str] = mapped_column(String(253), nullable=False)
    #: The app that looked it up. NULL when Android could not say.
    package_name: Mapped[str | None] = mapped_column(String(255), default=None)
    looked_up_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    lookups: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    #: The filter answered "no such site" (a Web Filtering block).
    blocked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    received_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)

    __table_args__ = (
        # Every read is "this device, a time range", and so is the purge.
        Index("ix_device_web_event_device_time", "device_id", "looked_up_at"),
        # The fleet report: which devices reached this site.
        Index("ix_device_web_event_host_time", "hostname", "looked_up_at"),
        UniqueConstraint("device_id", "stream", "seq", name="uq_device_web_event_seq"),
        CheckConstraint("lookups >= 1", name="ck_device_web_event_lookups"),
    )


class DeviceAppUsage(Base):
    """How long each app was in front on a device, per day (W501).

    From Android's usage statistics, reported by the agent only while Log web
    activity is on and the user granted usage access (an app-op a device owner
    cannot grant itself). ``day`` is the device's own calendar day; the agent
    sends today's running total at every check-in, so a row is replaced, never
    summed.
    """

    __tablename__ = "device_app_usage"

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True,
    )
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("device.id", ondelete="CASCADE"), nullable=False
    )
    day: Mapped[date] = mapped_column(Date, nullable=False)
    package_name: Mapped[str] = mapped_column(String(255), nullable=False)
    foreground_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow, onupdate=_utcnow)

    __table_args__ = (
        UniqueConstraint("device_id", "day", "package_name", name="uq_device_app_usage_day"),
        CheckConstraint("foreground_ms >= 0", name="ck_device_app_usage_ms"),
    )


class DashboardSnapshot(Base):
    """One reading a day of the dashboard's trend figures (W442).

    Operator: one reading per day in the console's timezone, kept a year.

    ⚠️ `day` is the console's **local** date as `YYYY-MM-DD`, not a timestamp:
    "the 30th" is what the chart's axis means, and a UTC instant would put an
    evening reading on the next day for anyone west of Greenwich. Unique, so
    two threads (or two workers) racing to take today's reading leave one row.
    """

    __tablename__ = "dashboard_snapshot"

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    day: Mapped[str] = mapped_column(String(10), unique=True, nullable=False)
    taken_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)
    #: Enrolled devices at the time.
    devices: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    checked_in_1h: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    checked_in_24h: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    #: Checked in once, not in the last 30 days.
    stale_30d: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    low_battery: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    #: NULL when it could not be read, never 0.
    disk_percent: Mapped[float | None] = mapped_column(Float, default=None)
    memory_percent: Mapped[float | None] = mapped_column(Float, default=None)


class EnrollmentHold(Base):
    """A re-enrollment waiting for the security code on the tablet (W448, audit H1).

    A device ATLAS already manages enrolled again, and its secure hardware did
    not prove it is the same tablet. Nothing about the record changes while
    this exists: the old certificate stays valid and its policy goes nowhere.

    ⚠️ **The code is the approval, not this row.** Any request carrying the
    right code for the device completes. The row exists so the alert and the
    audit entry happen once per held re-enrollment rather than on every
    retry, and so the device page can say it is waiting. It lapses after
    `expires_at`; the next attempt opens a new one, and is announced again.
    """

    __tablename__ = "enrollment_hold"

    id: Mapped[uuid.UUID] = _uuid_pk()
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("device.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    #: Why the hardware did not prove it, in the operator's words.
    reason: Mapped[str] = mapped_column(Text, nullable=False)


# --------------------------------------------------------------------------- #
# Standard administrators (W495)
# --------------------------------------------------------------------------- #

standard_admin_scope_group = Table(
    "standard_admin_scope_group",
    Base.metadata,
    Column(
        "scope_id", Uuid,
        ForeignKey("standard_admin_scope.id", ondelete="CASCADE"), primary_key=True,
    ),
    Column(
        "group_id", Uuid,
        ForeignKey("device_group.id", ondelete="CASCADE"), primary_key=True,
    ),
)

standard_admin_scope_device = Table(
    "standard_admin_scope_device",
    Base.metadata,
    Column(
        "scope_id", Uuid,
        ForeignKey("standard_admin_scope.id", ondelete="CASCADE"), primary_key=True,
    ),
    Column(
        "device_id", Uuid,
        ForeignKey("device.id", ondelete="CASCADE"), primary_key=True,
    ),
)


#: Templates a super admin lets this standard admin create policies from (B8).
#: Two tables because templates come in two kinds: whole policies (profiles)
#: and the older single-category policies.
standard_admin_scope_profile_template = Table(
    "standard_admin_scope_profile_template",
    Base.metadata,
    Column(
        "scope_id", Uuid,
        ForeignKey("standard_admin_scope.id", ondelete="CASCADE"), primary_key=True,
    ),
    Column(
        "profile_id", Uuid,
        ForeignKey("policy_profile.id", ondelete="CASCADE"), primary_key=True,
    ),
)

standard_admin_scope_policy_template = Table(
    "standard_admin_scope_policy_template",
    Base.metadata,
    Column(
        "scope_id", Uuid,
        ForeignKey("standard_admin_scope.id", ondelete="CASCADE"), primary_key=True,
    ),
    Column(
        "policy_id", Uuid,
        ForeignKey("policy.id", ondelete="CASCADE"), primary_key=True,
    ),
)


class StandardAdminScope(Base):
    """What one standard administrator may reach (W495).

    Authentik says *who* is a standard admin, through group membership; this
    row says *what* they may do. One row per username, set by a super admin.

    ⚠️ **A row never grants the role.** Someone with a row who is no longer in
    the standard-admin group is refused at sign-in like anyone else, and the
    row waits, unused, in case they are added back.

    ⚠️ **The links cascade on delete**, so deleting a device group or a device
    takes it out of every scope. A scope can shrink by itself; it can never
    widen by itself.
    """

    __tablename__ = "standard_admin_scope"

    id: Mapped[uuid.UUID] = _uuid_pk()
    #: Authentik's username, exactly as the proxy sends it.
    username: Mapped[str] = mapped_column(String(150), unique=True)
    #: Granted permission values (`app.security.permissions.Permission`), a
    #: JSON list. Read through `admin_scopes`, which drops anything that is not
    #: a grantable category.
    categories: Mapped[list] = mapped_column(JsonDict, default=list)
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, default=_utcnow, onupdate=_utcnow
    )
    updated_by: Mapped[str | None] = mapped_column(String(150), default=None)

    groups: Mapped[list[DeviceGroup]] = relationship(
        secondary=standard_admin_scope_group, lazy="selectin"
    )
    devices: Mapped[list[Device]] = relationship(
        secondary=standard_admin_scope_device, lazy="selectin"
    )
    profile_templates: Mapped[list[PolicyProfile]] = relationship(
        secondary=standard_admin_scope_profile_template, lazy="selectin"
    )
    policy_templates: Mapped[list[Policy]] = relationship(
        secondary=standard_admin_scope_policy_template, lazy="selectin"
    )


class SystemAppOffer(Base):
    """What Google Play offers one model for one of its system apps (W524).

    `version_code` NULL: asked, and Play offers that model nothing for it.
    """

    __tablename__ = "system_app_offer"

    model_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    package_name: Mapped[str] = mapped_column(String(255), primary_key=True)
    version_code: Mapped[int | None] = mapped_column(BigInteger, default=None)
    version_name: Mapped[str | None] = mapped_column(String(128), default=None)
    checked_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)


class PlayUpdateSchedule(Base):
    """Update All Play Apps on a schedule (W523, issue #16). One row, id 1."""

    __tablename__ = "play_update_schedule"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())
    #: `{"time": "HH:MM", "every_days": X, "start": "YYYY-MM-DD"}` (`alert_schedule`).
    schedule: Mapped[dict | None] = mapped_column(JsonDict, default=None)
    #: The slot the schedule last ran for.
    last_scheduled_run_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    #: W523 C2: the group that gets a new Play build first. NULL: no staging.
    test_group_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("device_group.id", ondelete="SET NULL"), default=None)
    #: The days a staged build waits before everyone gets it (default 3).
    release_after_days: Mapped[int | None] = mapped_column(Integer, default=None)


class PlayOffer(Base):
    """Google Play's last offer of one app to one model, and how many checks in a row (W522)."""

    __tablename__ = "play_offer"

    package_name: Mapped[str] = mapped_column(String(255), primary_key=True)
    model_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    version_code: Mapped[int] = mapped_column(BigInteger)
    first_seen_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)
    times: Mapped[int] = mapped_column(Integer, default=1)


class PlayUpdateRun(Base):
    """One "Update All Play Apps" or "All my models" download (W519 C6).

    Kept in the database so the Apps page can show it live, after the page was
    closed and opened again, and after the request that started it ended.
    """

    __tablename__ = "play_update_run"

    id: Mapped[uuid.UUID] = _uuid_pk()
    #: "all" (Update All Play Apps) or "app" (one app, All my models).
    kind: Mapped[str] = mapped_column(String(8))
    package_name: Mapped[str | None] = mapped_column(String(255), default=None)
    #: running | done | failed | interrupted (the server restarted mid-run).
    state: Mapped[str] = mapped_column(String(16), default="running")
    started_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    started_by: Mapped[str | None] = mapped_column(String(255), default=None)
    error: Mapped[str | None] = mapped_column(Text, default=None)

    items: Mapped[list["PlayUpdateItem"]] = relationship(
        back_populates="run", cascade="all, delete-orphan",
        order_by="[PlayUpdateItem.package_name, PlayUpdateItem.model_key]",
    )


class PlayUpdateItem(Base):
    """One app for one device model in a run, and where it has got to (W519 C6)."""

    __tablename__ = "play_update_item"

    id: Mapped[uuid.UUID] = _uuid_pk()
    run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("play_update_run.id", ondelete="CASCADE"), index=True
    )
    package_name: Mapped[str] = mapped_column(String(255))
    label: Mapped[str] = mapped_column(String(255))
    model_key: Mapped[str] = mapped_column(String(64))
    model_label: Mapped[str] = mapped_column(String(255))
    #: waiting | asking | queued | downloading | storing | done | up_to_date |
    #: not_offered | failed
    status: Mapped[str] = mapped_column(String(16), default="waiting")
    version_code: Mapped[int | None] = mapped_column(BigInteger, default=None)
    version_name: Mapped[str | None] = mapped_column(String(128), default=None)
    detail: Mapped[str | None] = mapped_column(Text, default=None)
    #: Bytes downloaded so far (Google Play states no total).
    bytes: Mapped[int | None] = mapped_column(BigInteger, default=None)
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utcnow)

    run: Mapped[PlayUpdateRun] = relationship(back_populates="items")


class GmsUpdateStatus(Base):
    """What the last Google Play check for one device model found (W517).

    One row per model (`PlayDeviceProfile.model_key`), written by the job that
    keeps Google Play services updated; read by the console's status table.
    """

    __tablename__ = "gms_update_status"

    model_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    checked_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    play_version_code: Mapped[int | None] = mapped_column(BigInteger, default=None)
    play_version_name: Mapped[str | None] = mapped_column(String(128), default=None)
    imported_version_code: Mapped[int | None] = mapped_column(BigInteger, default=None)
    imported_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
    error: Mapped[str | None] = mapped_column(Text, default=None)


class ModelBuild(Base):
    """A build Google Play served to one device model (W517, general since W519).

    Two models can get the same build (same versionCode and base APK) with
    different splits (screen density, CPU, language); the library keeps one build
    per versionCode, so this records every model it was served to, and which of
    its parts that model got.
    """

    __tablename__ = "model_build"

    model_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("app_package_version.id", ondelete="CASCADE"), primary_key=True
    )
    #: JSON list of the split names Play served to this model (`[]` = the base
    #: alone). NULL = not known (a row from before W519): every part is sent.
    parts: Mapped[str | None] = mapped_column(Text, default=None)
    #: W519 C5: JSON list of the file digests this model gets (the build's own
    #: files and its variant files). NULL = not recorded: `parts` decides, else
    #: the build's own files.
    files: Mapped[str | None] = mapped_column(Text, default=None)
    #: One "download for my fleet" (W519): the builds it got for each model.
    fetch_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, default=None, index=True)
    fetched_at: Mapped[datetime | None] = mapped_column(UtcDateTime, default=None)
