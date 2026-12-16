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

"""Request and response models for the admin API."""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.db.models import (
    CommandStatus,
    CommandType,
    ComplianceStatus,
    EnrollmentState,
    IdentifierKind,
    PartRole,
)
from app.services.locations import MAX_BATCH as MAX_LOCATION_BATCH


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------- #
# Devices, groups, tags
# --------------------------------------------------------------------------- #


class DeviceCreate(BaseModel):
    serial_number: str = Field(min_length=1, max_length=64)
    name: str | None = Field(default=None, max_length=128)
    model: str | None = None
    imei: str | None = None
    os_version: str | None = None


class DeviceUpdate(BaseModel):
    """Operator-editable device fields. Only `name` for now."""

    name: str | None = Field(default=None, max_length=128)


class DeviceRead(ORMModel):
    id: uuid.UUID
    serial_number: str
    name: str | None
    model: str | None
    imei: str | None
    os_version: str | None
    agent_version: str | None
    enrollment_state: EnrollmentState
    state_version: int
    acked_state_version: int
    compliance_status: ComplianceStatus
    compliance_detail: str | None
    compliance_warnings: str | None = None
    last_checkin_at: datetime | None
    created_at: datetime


class NamedCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str | None = None


class GroupRead(ORMModel):
    id: uuid.UUID
    name: str
    description: str | None


class MembershipUpdate(BaseModel):
    device_ids: list[uuid.UUID]


# --------------------------------------------------------------------------- #
# Policies
# --------------------------------------------------------------------------- #


class PolicyVersionRead(ORMModel):
    id: uuid.UUID
    version: int
    spec: dict[str, Any]
    notes: str | None
    published_at: datetime
    published_by: str | None = None


class PolicyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    policy_type: str
    description: str | None = None
    spec: dict[str, Any] = Field(default_factory=dict)
    notes: str | None = None
    is_template: bool = False


class PolicyClone(BaseModel):
    """Copy a policy (or template) into a new one."""

    name: str = Field(min_length=1, max_length=128)
    as_template: bool = False


class PolicyVersionCreate(BaseModel):
    """Publishing an edit. Never mutates an existing version (D2)."""

    spec: dict[str, Any]
    notes: str | None = None


class PolicyRead(ORMModel):
    id: uuid.UUID
    name: str
    policy_type: str
    description: str | None
    created_at: datetime
    archived_at: datetime | None
    is_template: bool
    profile_id: uuid.UUID | None = None
    profile_section: str | None = None
    versions: list[PolicyVersionRead]


# --------------------------------------------------------------------------- #
# Profiles (composite policies)
# --------------------------------------------------------------------------- #


class ProfileCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str | None = None
    #: catalog category key -> raw spec. Empty specs are skipped.
    sections: dict[str, dict[str, Any]] = Field(default_factory=dict)


class ProfileSectionUpsert(BaseModel):
    spec: dict[str, Any] = Field(default_factory=dict)


class ProfileSectionRead(ORMModel):
    id: uuid.UUID
    profile_section: str | None
    policy_type: str
    name: str
    archived_at: datetime | None
    versions: list[PolicyVersionRead]


class ProfileRead(ORMModel):
    id: uuid.UUID
    name: str
    description: str | None
    created_at: datetime
    created_by: str | None
    archived_at: datetime | None
    sections: list[ProfileSectionRead]


# --------------------------------------------------------------------------- #
# Assignments
# --------------------------------------------------------------------------- #


class AssignmentCreate(BaseModel):
    policy_id: uuid.UUID
    scope: Literal["device", "group", "tag"]
    target_id: uuid.UUID
    rank: int = 0
    enabled: bool = True
    # Omit to track the policy's latest published version.
    pinned_version: int | None = None


class AssignmentUpdate(BaseModel):
    rank: int | None = None
    enabled: bool | None = None


class AssignmentRead(BaseModel):
    id: uuid.UUID
    policy_id: uuid.UUID
    policy_name: str
    policy_type: str
    scope: str
    target_id: uuid.UUID
    rank: int
    enabled: bool
    pinned_version: int | None


# --------------------------------------------------------------------------- #
# Preview
# --------------------------------------------------------------------------- #


class DraftAssignment(BaseModel):
    """A hypothetical assignment, never persisted."""

    policy_id: uuid.UUID
    rank: int = 0
    scope: Literal["device", "group", "tag"] = "device"
    pinned_version: int | None = None


class PreviewRequest(BaseModel):
    add: list[DraftAssignment] = Field(default_factory=list)
    remove_assignment_ids: list[uuid.UUID] = Field(default_factory=list)

    @model_validator(mode="after")
    def _require_a_change(self) -> PreviewRequest:
        if not self.add and not self.remove_assignment_ids:
            raise ValueError("preview requires at least one addition or removal")
        return self


# --------------------------------------------------------------------------- #
# Enrollment
# --------------------------------------------------------------------------- #


class WifiConfig(BaseModel):
    ssid: str
    password: str | None = None
    security: Literal["WPA", "WEP", "NONE"] = "WPA"


class EnrollmentTokenCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    ttl_hours: int | None = Field(default=None, ge=1, le=8760)
    # None means unlimited until expiry — the KME case, where one profile enrolls a
    # whole shipment.
    max_uses: int | None = Field(default=None, ge=1, le=10_000)
    group_ids: list[uuid.UUID] = Field(default_factory=list)
    wifi: WifiConfig | None = None


class EnrollmentTokenRead(ORMModel):
    id: uuid.UUID
    name: str
    prefix: str
    expires_at: datetime
    max_uses: int | None
    use_count: int
    revoked_at: datetime | None
    created_at: datetime
    groups: list[GroupRead]


class EnrollmentTokenCreated(BaseModel):
    """The one and only time the secret is returned."""

    token: EnrollmentTokenRead
    secret: str
    provisioning: dict[str, Any]


class PrimaryEnrollmentTokenCreate(BaseModel):
    """Retire whichever primary token is live and stand up a new one (Chunk 14).

    No ``ttl_hours`` or ``max_uses``: the primary is meant to persist until
    deliberately retired, and its raw secret is never handed to a device directly —
    only 15-minute derivatives of it are, which is what makes an unbounded lifetime
    and unlimited uses safe to fix rather than expose as settings here.
    """

    name: str = Field(min_length=1, max_length=128)
    group_ids: list[uuid.UUID] = Field(default_factory=list)


class PrimaryEnrollmentQrIssued(BaseModel):
    """A fresh 15-minute QR minted from the active primary token."""

    token: EnrollmentTokenRead
    secret: str
    expires_at: datetime
    provisioning: dict[str, Any]


class BypassPinRequest(BaseModel):
    """A device asking whether the operator typed this install's bypass PIN.

    ⚠️ **`secret` is optional because only one of the two paths needs it.**
    Before enrolment the enrollment token is what authorizes the question —
    without it that endpoint would be an unauthenticated oracle for a six-digit
    secret. After enrolment the client certificate identifies the caller and the
    token no longer exists, so the agent sends `{"pin": ...}` alone.

    It was required, and the enrolled agent's body was therefore rejected with a
    422 that surfaced on the tablet as "could not reach the server". The
    server-side test passed throughout because it sent `secret: ""` — a body the
    agent never produces. A test that constructs its own request can only ever
    check the server against the author's idea of the client.
    """

    secret: str = ""
    pin: str


class BypassPinResult(BaseModel):
    accepted: bool
    attempts_remaining: int


class ReinstateRequest(BaseModel):
    """A device whose certificate expired, asking back in with the code (W418)."""

    #: The expired certificate: who the device was.
    certificate_pem: str = Field(max_length=16_384)
    #: Signed by the same key: that it is that phone.
    csr_pem: str = Field(max_length=16_384)
    #: The security code from the Admin page, as typed on the phone.
    pin: str = Field(max_length=32)


class ReinstateResult(BaseModel):
    """`accepted: false` is a wrong code; anything that rules the device out is an HTTP error."""

    accepted: bool
    attempts_remaining: int
    certificate_pem: str | None = None
    ca_pem: str | None = None


class ProvisioningRequest(BaseModel):
    """Re-render provisioning payloads for a secret the operator already holds."""

    secret: str
    wifi: WifiConfig | None = None


class DeviceIdentifierReport(BaseModel):
    """One identity a device claims for itself.

    ``kind`` is a plain string, not the enum: an older server must not reject an
    agent that learns a new identifier source, and an unrecognised kind is still a
    perfectly usable match key. It is normalised server-side.
    """

    kind: str
    value: str = Field(min_length=1, max_length=128)


class DeviceIdentifierRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    kind: IdentifierKind
    value: str
    first_seen_at: datetime
    last_seen_at: datetime


class EnrollRequest(BaseModel):
    """Sent by the agent on first run. Public endpoint — the token is the credential."""

    token: str = Field(min_length=1)
    csr_pem: str = Field(min_length=1)
    serial_number: str = Field(min_length=1, max_length=64)
    model: str | None = None
    imei: str | None = None
    os_version: str | None = None
    agent_version: str | None = None

    # Every identity this device can report, so re-enrolment can match on any it has
    # used before (R13). Optional: an older agent sends only serial_number and
    # enrols exactly as it always did.
    identifiers: list[DeviceIdentifierReport] = Field(default_factory=list)

    #: W448: an ID attestation whose challenge is SHA-256 of the CSR's public
    #: key, or why the device could not make one. Taking over a managed record
    #: needs the first to name it, or the security code.
    id_chain: list[str] | None = Field(default=None, min_length=1, max_length=10)
    id_unsupported: str | None = Field(default=None, max_length=500)
    security_code: str | None = Field(default=None, max_length=16)

    @field_validator("id_chain")
    @classmethod
    def _bounded_chain(cls, chain: list[str] | None) -> list[str] | None:
        if chain and any(len(c) > 32_768 for c in chain):
            raise ValueError("a certificate in the chain is too large")
        return chain


class EnrollResponse(BaseModel):
    device_id: uuid.UUID
    certificate_pem: str
    ca_certificate_pem: str
    not_valid_after: datetime
    state_version: int
    # Pinned by the agent at enrollment to verify every later desired-state bundle.
    # Enrollment is the right moment to establish this trust: it is the one exchange
    # already authenticated by a secret the operator handed over out of band.
    bundle_signing_public_key: str


# --------------------------------------------------------------------------- #
# App packages
# --------------------------------------------------------------------------- #


class PackageFileRead(ORMModel):
    role: PartRole
    file_name: str
    split_name: str | None
    artifact_sha256: str


class PackageVersionRead(ORMModel):
    id: uuid.UUID
    version_code: int
    version_name: str | None
    min_sdk: int | None
    target_sdk: int | None
    uploaded_at: datetime
    files: list[PackageFileRead]


class PackageRead(ORMModel):
    id: uuid.UUID
    package_name: str
    label: str | None
    signature_sha256: str | None
    signature_scheme: str | None
    created_at: datetime
    versions: list[PackageVersionRead]


class PackageUpdate(BaseModel):
    label: str | None = None


class AppGroupCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str | None = None
    #: "apps" or "plugins" (W317), fixed for the group's life.
    kind: Literal["apps", "plugins"] = "apps"
    package_ids: list[uuid.UUID] = Field(default_factory=list)


class AppGroupUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=128)
    description: str | None = None


class AppGroupMembers(BaseModel):
    package_ids: list[uuid.UUID] = Field(default_factory=list)


class AppGroupPackageRead(ORMModel):
    id: uuid.UUID
    package_name: str
    label: str | None


class AppGroupRead(ORMModel):
    id: uuid.UUID
    name: str
    description: str | None
    kind: str
    created_at: datetime
    packages: list[AppGroupPackageRead]


class PackageUploadResult(BaseModel):
    package: PackageRead
    version: PackageVersionRead
    signature_sha256: str | None
    # base64url of the signing certificate hash — exactly the value
    # PROVISIONING_DEVICE_ADMIN_SIGNATURE_CHECKSUM wants for QR provisioning.
    provisioning_checksum: str | None
    #: W407: what became of each app a plugin carried inside it.
    companions: list[dict] = []


# --------------------------------------------------------------------------- #
# Managed files
# --------------------------------------------------------------------------- #


class ManagedFileRead(ORMModel):
    id: uuid.UUID
    name: str
    description: str | None
    original_filename: str
    media_type: str
    is_archive: bool
    artifact_sha256: str
    created_at: datetime
    default_dest_path: str | None = None
    default_persist: bool | None = None
    default_extract: bool | None = None
    default_extract_to: str | None = None
    default_overwrite: str | None = None


class ManagedFileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    default_dest_path: str | None = Field(default=None, max_length=512)
    default_persist: bool | None = None
    default_extract: bool | None = None
    default_extract_to: str | None = Field(default=None, max_length=512)
    default_overwrite: Literal["always", "if_newer", "if_absent", None] = None


class FileSelectionRead(BaseModel):
    file_id: uuid.UUID
    name: str
    applied_at: datetime


# --------------------------------------------------------------------------- #
# Admin: custom attributes
# --------------------------------------------------------------------------- #


class CustomAttributeCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    attr_type: Literal["string", "number", "boolean", "date"] = "string"
    description: str | None = None


class CustomAttributeRead(ORMModel):
    id: uuid.UUID
    name: str
    attr_type: str
    description: str | None
    created_at: datetime


class DeviceAttributeSet(BaseModel):
    attribute_id: uuid.UUID
    value: str = ""


class DeviceAttributeRead(BaseModel):
    attribute_id: uuid.UUID
    name: str
    attr_type: str
    value: str


# --------------------------------------------------------------------------- #
# Bulk assignment (F2)
# --------------------------------------------------------------------------- #


class PolicyTargets(BaseModel):
    """Assign one policy to many targets in a single call.

    Policy-first, mirroring how an operator actually thinks: open the policy, pick
    the devices it covers.
    """

    device_ids: list[uuid.UUID] = Field(default_factory=list)
    group_ids: list[uuid.UUID] = Field(default_factory=list)
    rank: int = 0
    pinned_version: int | None = None
    # replace: targets not listed have their assignment removed. add: purely additive.
    mode: Literal["replace", "add"] = "replace"


class PolicyTargetsResult(BaseModel):
    policy_id: uuid.UUID
    created: int
    removed: int
    unchanged: int
    devices_affected: int


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #


class CommandCreate(BaseModel):
    command_type: CommandType
    params: dict[str, Any] = Field(default_factory=dict)
    ttl_hours: int | None = Field(default=None, ge=1, le=8760)
    max_attempts: int = Field(default=5, ge=1, le=50)


class CommandRead(ORMModel):
    id: uuid.UUID
    device_id: uuid.UUID
    command_type: CommandType
    params: dict[str, Any]
    status: CommandStatus
    created_at: datetime
    expires_at: datetime
    dispatched_at: datetime | None
    completed_at: datetime | None
    attempts: int
    max_attempts: int
    result: dict[str, Any] | None
    error: str | None


class CommandEnvelope(BaseModel):
    """The trimmed form handed to a device."""

    id: uuid.UUID
    command_type: CommandType
    params: dict[str, Any]
    expires_at: datetime


# --------------------------------------------------------------------------- #
# Check-in
# --------------------------------------------------------------------------- #


class CommandResultReport(BaseModel):
    command_id: uuid.UUID
    succeeded: bool
    result: dict[str, Any] | None = None
    error: str | None = None


class LocationReport(BaseModel):
    """One position the device recorded, delivered on a later check-in (W106).

    ⚠️ **`recorded_at` is the device's clock, not ours.** The agent reports *last
    known* position on purpose — a live fix can take minutes indoors — so a point
    can legitimately be older than the check-in carrying it, sometimes by hours.
    The server stores its own receipt time alongside, and the two together are
    what distinguish a stale fix from a delayed delivery.

    The bounds here are the same ones the table enforces. Being refused twice is
    deliberate: this catches a malformed report with a readable 422, and the CHECK
    constraint catches anything that ever reaches the database another way.
    """

    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    accuracy_m: float | None = Field(default=None, ge=0)
    provider: str | None = Field(default=None, max_length=32)
    recorded_at: datetime


class OemLicenseReport(BaseModel):
    """What a device says about its OEM licence (W227).

    One shape from both agent flavours — the AOSP build reports
    `NOT_APPLICABLE` rather than omitting the field — so the console renders one
    status column and the server never has to guess which build it is talking to.

    ⚠️ **`status` is a free string, not an enum, and that is deliberate.** A
    newer agent reporting a status this server has not heard of must not 422 its
    whole check-in: the device would then fail to report its policy convergence,
    its battery and its location, all over one unrecognised word. It is stored
    verbatim and the console falls back to showing it raw.

    ⚠️ **No field here carries the licence key**, and none ever should.
    `masked_key` is the vendor's own masking, which is what lets an operator see
    *which* licence is active without the secret making a return trip.
    """

    status: str = Field(max_length=32)
    #: Samsung's own masking, e.g. `KLM09-…-A1B2C`. Never the key.
    masked_key: str | None = Field(default=None, max_length=64)
    #: Epoch milliseconds, as the device reported it.
    activated_at: int | None = None
    #: The vendor's numeric code, kept verbatim for a support conversation.
    error_code: int | None = None
    detail: str | None = Field(default=None, max_length=2000)


#: The largest plugin status a check-in may carry, serialised. The agent
#: refuses files over 64 KB, so anything near this is not from our plugin.
ATLAS_PLUGIN_STATUS_MAX_BYTES = 64 * 1024


class DataBlock(BaseModel):
    """One data block, as the agent describes it (W465).

    ⚠️ Free strings, like `OemLicenseReport.status`: a newer agent with a new
    word must not 422 its whole check-in. The page shows an unknown word raw.
    """

    #: None for every app; a package name for one app.
    package: str | None = Field(default=None, max_length=255)
    #: wifi | mobile | all
    network: str = Field(max_length=16)
    #: policy | always | limit
    cause: str = Field(max_length=16)
    limit_mb: int | None = None
    #: daily | weekly | monthly, with `limit`.
    period: str | None = Field(default=None, max_length=16)


class IpRuleReport(BaseModel):
    """W486b: one IP rule in force (or not), in the agent's words."""

    action: str = Field(max_length=10)
    address: str = Field(max_length=100)
    port: str = Field(default="*", max_length=11)
    protocol: str = Field(default="all", max_length=5)
    network: str = Field(default="all", max_length=10)


class DataBlockReport(BaseModel):
    """The device's data blocks and whether they are in force (W465).

    `enforced` is true only when the Knox firewall carries out every block.
    `error` says why not: no Knox on this device, or what Samsung answered.
    """

    enforced: bool = False
    blocks: list[DataBlock] = Field(default_factory=list, max_length=200)
    allowed: list[str] = Field(default_factory=list, max_length=200)
    error: str | None = Field(default=None, max_length=2000)
    #: W486b: Knox Configurations' IP rules, as the agent wrote them.
    ip_rules: list[IpRuleReport] = Field(default_factory=list, max_length=200)


class OsUpdateState(BaseModel):
    """W562 (issue #26): the OS update state the device has now (agent 0.148.0).
    Read by `system_report.view`, which also tolerates junk; bounded here."""

    #: `SystemUpdatePolicy` type: 1 automatic, 2 windowed, 3 postpone.
    schedule: int | None = Field(default=None, ge=1, le=3)
    window_start: int | None = Field(default=None, ge=0, lt=1440)
    window_end: int | None = Field(default=None, ge=0, lt=1440)
    pending_since: int | None = Field(default=None, ge=0)
    pending_patch: bool | None = None
    firmware: str | None = Field(default=None, max_length=200)
    security_patch: str | None = Field(default=None, max_length=32)
    samsung_last_checked: int | None = Field(default=None, ge=0)
    install_now_until: int | None = Field(default=None, ge=0)


class BlockedDomain(BaseModel):
    """W486a: one entry of Samsung's domain filter report."""

    domain: str = Field(max_length=255)
    app: str | None = Field(default=None, max_length=255)
    #: Epoch milliseconds, as Samsung reports it.
    at: int | None = None


class EventReport(BaseModel):
    """One device event from the agent (W533, issue #9). `stream` and `seq`
    make it unique per install: a repeated check-in adds nothing twice."""

    stream: int
    seq: int = Field(ge=1)
    #: Device clock, epoch milliseconds.
    at: int = Field(ge=0)
    kind: str = Field(min_length=1, max_length=32, pattern=r"^[a-z_]+$")
    severity: Literal["info", "warning", "error"]
    detail: dict[str, Any] = Field(default_factory=dict)


class HealthBattery(BaseModel):
    """W532 (issue #9): the battery, from `ACTION_BATTERY_CHANGED`."""

    health: Literal["unknown", "good", "overheat", "dead", "over_voltage",
                    "unspecified_failure", "cold"] | None = None
    #: "none", or the power sources joined by "+": "ac", "usb+dock".
    plug: str | None = Field(default=None, max_length=32, pattern=r"^[a-z+]+$")
    temperature_c: float | None = Field(default=None, ge=-40, le=100)
    voltage_mv: int | None = Field(default=None, ge=1, le=10_000)
    cycle_count: int | None = Field(default=None, ge=0, le=100_000)


class HealthWifi(BaseModel):
    ssid: str | None = Field(default=None, max_length=64)
    bssid: str | None = Field(default=None, max_length=17)
    rssi_dbm: int | None = Field(default=None, ge=-126, le=0)
    link_mbps: int | None = Field(default=None, ge=1, le=100_000)
    frequency_mhz: int | None = Field(default=None, ge=1, le=100_000)


class HealthSignal(BaseModel):
    subscription_id: int
    slot: int | None = Field(default=None, ge=0, le=8)
    level: int | None = Field(default=None, ge=0, le=4)
    dbm: int | None = Field(default=None, ge=-150, le=0)


class HealthSpace(BaseModel):
    total_bytes: int = Field(ge=1)
    free_bytes: int = Field(ge=0)


class HealthMemory(BaseModel):
    total_bytes: int = Field(ge=1)
    available_bytes: int = Field(ge=0)


class HealthReport(BaseModel):
    """W532 (issue #9): the device's health at check-in. Every part optional: a
    value the device could not read is left out, never guessed (agent 0.136.0)."""

    battery: HealthBattery | None = None
    wifi: HealthWifi | None = None
    cellular: list[HealthSignal] | None = Field(default=None, max_length=4)
    storage: HealthSpace | None = None
    memory: HealthMemory | None = None
    uptime_s: int | None = Field(default=None, ge=0)
    boot_count: int | None = Field(default=None, ge=0)


class SystemReport(BaseModel):
    """OS updates and fonts, as the device reports them (W465 K2b).

    Every field optional: the AOSP build has no fonts or Samsung switches to
    report, and a field a device cannot read is left out, not guessed.
    """

    #: Epoch millis when Android first saw the pending OS update; None: none.
    pending_update_since: int | None = None
    fonts: list[str] = Field(default_factory=list, max_length=500)
    font_sizes: list[float] = Field(default_factory=list, max_length=50)
    active_font: str | None = Field(default=None, max_length=128)
    active_font_size: float | None = None
    ota_allowed: bool | None = None
    firmware_auto_update: bool | None = None
    #: Samsung's answer to the one-time `clearAnimation` probe, verbatim.
    boot_animation_probe: str | None = Field(default=None, max_length=200)
    #: K2b-4: the last result of setting each animation, e.g. "set" or Samsung's error.
    boot_animation: str | None = Field(default=None, max_length=300)
    shutdown_animation: str | None = Field(default=None, max_length=300)
    #: W466a: power and USB, read back from the device.
    auto_startup: bool | None = None
    auto_shutdown_on_usb_removal: bool | None = None
    usb_connection_type: int | None = None
    battery_exceptions: list[str] = Field(default_factory=list, max_length=500)
    #: W466b: the Knox on/off switches, by RESTRICTIONS field name, read back
    #: from the device (true = allowed).
    switches: dict[str, bool] = Field(default_factory=dict, max_length=100)
    #: W466d: the USB classes Knox lets through, by `UsbClass` name; absent: no list set.
    usb_allowed_classes: list[str] | None = Field(default=None, max_length=20)
    #: W466e: the clock format Knox reads back, "12" or "24".
    time_format: str | None = Field(default=None, max_length=4)
    #: W466f: read back from Knox. Absent when the device cannot say.
    lock_screen_hidden_items: list[str] | None = Field(default=None, max_length=20)
    vibration_call_level: int | None = None
    vibration_notification_level: int | None = None
    vibration_system_level: int | None = None
    keyboard_mode: int | None = None
    notification_block_mode: int | None = None
    notification_blocked_apps: list[str] | None = Field(default=None, max_length=500)
    #: W548: Knox's quick panel tile ids as read back (empty: the device default),
    #: and its edit-mode value. Raw, so hardware shows what the device holds.
    quick_panel_items: list[int] | None = Field(default=None, max_length=64)
    quick_panel_edit_mode: int | None = None
    #: W469: how many hardware key registrations the agent holds.
    hardware_keys_mapped: int | None = None
    #: W466a: Samsung's answer to the one-time 24-hour format probe, verbatim.
    time_format_probe: str | None = Field(default=None, max_length=200)
    #: W472: Samsung's answer to the one-time NFC probe, verbatim.
    nfc_probe: str | None = Field(default=None, max_length=200)
    #: W472: NFC as Knox reads it back, e.g. "on, locked".
    nfc_samsung: str | None = Field(default=None, max_length=40)
    #: W483: why OEM settings were skipped (no active licence); absent when not.
    oem_skipped: str | None = Field(default=None, max_length=600)
    #: W486a: the Knox domain filter as the agent left it, e.g. "blocking 12
    #: domains", or Samsung's refusal.
    domain_filter: str | None = Field(default=None, max_length=300)
    #: W486a: the latest blocked lookups, newest first, while the report is on.
    blocked_domains: list[BlockedDomain] | None = Field(default=None, max_length=20)
    #: W562: the device's OS update state; absent from agents before 0.148.0.
    os_update: OsUpdateState | None = None


class WebFilterReport(BaseModel):
    """What the agent knows about the ATLAS filter app (W369 F3).

    `enforced`: the agent has made the filter always-on. `status`: the filter's
    own key/value status (running, config_version, counts, last_error), passed
    through unchanged and bounded like the plugin's. `error`: why the agent
    could not enforce or read it.
    """

    enforced: bool = False
    installed: bool = False
    status: dict[str, str] | None = None
    error: str | None = Field(default=None, max_length=2000)
    #: W501: when the agent last delivered web activity (ISO text, the agent's
    #: clock), and how many lookups wait on the device. Absent when not logging.
    activity_uploaded_at: str | None = Field(default=None, max_length=40)
    activity_queued: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _bounded(self) -> "WebFilterReport":
        if self.status is not None and len(json.dumps(self.status)) > 8192:
            self.status = None
            self.error = "the filter's status was too large to keep"
        return self


class AppUsageReport(BaseModel):
    """Today's time in front per app, from the agent (W501).

    `day` is the device's calendar day (YYYY-MM-DD); `apps` maps a package to
    milliseconds in front so far that day. At most 50 apps, the busiest.
    """

    day: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    apps: dict[str, int] = Field(default_factory=dict)

    @field_validator("apps")
    @classmethod
    def _bounded(cls, value: dict[str, int]) -> dict[str, int]:
        if len(value) > 50:
            raise ValueError("at most 50 apps")
        for name, ms in value.items():
            if not name or len(name) > 255 or ms < 0 or ms > 86_400_000 * 2:
                raise ValueError(f"bad usage entry for {name[:40]!r}")
        return value


class AtlasPluginReport(BaseModel):
    """What the agent found in the ATLAS ATAK plugin's status file (W303).

    `status` is the plugin's own JSON, forwarded unchanged so that a new field
    reaches the console without a new agent build. It is interpreted by
    `app/services/plugin_status.py`, never here.

    ⚠️ **Bounded, but never by refusing the whole check-in for a bad status.**
    An oversized status is dropped and noted in `error`, so the device still
    reports its convergence, battery and location.
    """

    present: bool
    #: Device clock now, minus the plugin's `written_at` (the file's mtime only
    #: as a fallback: it read stale on hardware). Measured on the device, so no
    #: two clocks are ever compared.
    age_seconds: int | None = Field(default=None, ge=0)
    error: str | None = Field(default=None, max_length=2000)
    status: dict[str, Any] | None = None

    @model_validator(mode="after")
    def _bounded(self) -> "AtlasPluginReport":
        if self.status is not None:
            size = len(json.dumps(self.status, default=str))
            if size > ATLAS_PLUGIN_STATUS_MAX_BYTES:
                self.status = None
                self.error = f"status was {size} bytes, over the limit; not stored"
        return self


class TrustedDistrustedCa(BaseModel):
    """A certificate on the distrusted list that the device trusts (W432)."""

    sha256: str = Field(pattern=r"^[0-9A-F]{64}$")
    #: `system:` or `user:` in `AndroidCAStore` (platform reference §6e).
    store: Literal["system", "user"]


class PostureReport(BaseModel):
    """The device's security posture (W323). Every value optional: absent means
    the device couldn't read it, which the rules show as "not reported"."""

    security_patch: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    usb_debugging: bool | None = None
    developer_options: bool | None = None
    unknown_sources_blocked: bool | None = None
    password_sufficient: bool | None = None
    encrypted: bool | None = None
    # W432: the device's trusted certificates checked against the bundle's
    # distrusted list. `distrusted_cas_checked` is how many fingerprints that list
    # held; with 0 nothing was checked, which the rule shows as not reported.
    trusted_distrusted_cas: list[TrustedDistrustedCa] | None = Field(default=None, max_length=200)
    distrusted_cas_checked: int | None = Field(default=None, ge=0, le=10_000)
    #: The Conscrypt module's version code, which carries the updatable root store.
    conscrypt_version: str | None = Field(default=None, max_length=64)
    #: "Google Play system update" as Settings shows it: yyyy-MM-dd or yyyy-MM.
    play_system_update: str | None = Field(default=None, max_length=32)


class AttestationReport(BaseModel):
    """A key attested against the server's challenge (W323 chunk 3)."""

    challenge: str = Field(pattern=r"^[0-9a-f]{64}$")
    #: The certificate chain, leaf first, each base64 DER.
    chain: list[str] = Field(min_length=1, max_length=10)
    #: W448: a second key the Device Owner had ID-attested (serial, IMEI)
    #: against the same challenge, or why the device could not.
    id_chain: list[str] | None = Field(default=None, min_length=1, max_length=10)
    id_unsupported: str | None = Field(default=None, max_length=500)

    @field_validator("chain", "id_chain")
    @classmethod
    def _bounded(cls, chain: list[str] | None) -> list[str] | None:
        if chain and any(len(c) > 32_768 for c in chain):
            raise ValueError("a certificate in the chain is too large")
        return chain


class DeliveryReport(BaseModel):
    """What a time-boxed sync left for the next one (W355)."""

    pending_apps: int = Field(default=0, ge=0, le=100_000)
    pending_files: int = Field(default=0, ge=0, le=100_000)


#: W549: the largest state version the `Integer` columns hold.
STATE_VERSION_MAX = 2**31 - 1


class SimReport(BaseModel):
    """One active SIM, as the agent read it (W320). Every value optional."""

    slot: int = Field(ge=-1, le=8)
    carrier: str | None = Field(default=None, max_length=64)
    network: str | None = Field(default=None, max_length=64)
    roaming: bool | None = None
    phone_number: str | None = Field(default=None, max_length=32)


class CheckinRequest(BaseModel):
    # What the device currently holds. Used to decide whether to resend the bundle.
    # W549: bounded to the database column (32-bit `Integer`), so a value out of
    # range is a clear 422 rather than a failed commit. ⚠️ -1 is legal: a fresh
    # agent sends it for "I hold nothing yet" (AgentConfig.stateVersion).
    state_version: int | None = Field(default=None, ge=-1, le=STATE_VERSION_MAX)
    # What it has actually applied — not the same claim (D28).
    applied_state_version: int | None = Field(default=None, ge=0, le=STATE_VERSION_MAX)
    apply_errors: list[str] = Field(default_factory=list)
    #: W361: whether the wallpaper turns with the screen. ⚠️ Sent as `null`
    #: when no wallpaper policy applies, so presence (not the value) decides
    #: whether the stored answer is replaced; see the check-in route.
    wallpaper_rotation: Literal["not_applicable", "ready", "pending"] | None = None
    #: Things worth reporting about a device that nonetheless converged (W50).
    #: Kept apart from apply_errors because they must never move compliance:
    #: a policy asking for an older build than the device carries is a mismatch
    #: to surface, not a failure to apply.
    apply_warnings: list[str] = Field(default_factory=list)
    #: W355. None = unsaid (an older agent), which leaves the record alone.
    delivery: DeliveryReport | None = None

    agent_version: str | None = None
    # The numeric versionCode. The display version above cannot be compared, and
    # the self-update gate has to decide "is the target newer than this" (W27).
    agent_version_code: int | None = None
    os_version: str | None = None
    # The ATAK actually installed, so the console can flag a plugin built for a
    # different one. Absent means "no ATAK", which is not the same as "unknown" —
    # an agent too old to report it also sends nothing, so the server only ever
    # overwrites what it is told (W32).
    atak_package: str | None = None
    atak_version: str | None = None
    #: What this device can run, from `Build.SUPPORTED_ABIS`, most-preferred
    #: first — and the API level it is on. Both optional, because an older agent
    #: reports neither and must not have its record erased for staying quiet.
    supported_abis: list[str] | None = None
    sdk_int: int | None = None

    #: Hardware facts an operator wants on the device page (W108). All optional,
    #: all None-means-unsaid: an older agent reports none of them and must not
    #: have its record blanked for staying quiet.
    #:
    #: ⚠️ `has_telephony` is what makes an absent IMEI interpretable. `False` says
    #: "this device has no cellular radio" — definitive. `None` says "the agent did
    #: not say". Collapsing the two would send an operator looking for a permission
    #: bug on a Wi-Fi-only tablet.
    has_telephony: bool | None = None
    imei: str | None = Field(default=None, max_length=32)
    imei2: str | None = Field(default=None, max_length=32)
    phone_number: str | None = Field(default=None, max_length=32)
    #: Each active SIM (W320). None = unsaid (an older agent, or the list could
    #: not be read); [] = no active SIM, which clears the carrier fields.
    sims: list[SimReport] | None = Field(default=None, max_length=4)
    #: W323. None = unsaid (an older agent). A report replaces the last whole:
    #: each one is a fresh reading of the device.
    posture: PostureReport | None = None
    #: W323 chunk 3: the answer to an earlier `attestation_challenge`.
    attestation: AttestationReport | None = None
    battery_level: int | None = Field(default=None, ge=0, le=100)
    battery_charging: bool | None = None

    #: The device's OEM licence, as of its last apply (W227). None-means-unsaid
    #: like every other optional fact here: an agent too old to report it must
    #: not have its record blanked for staying quiet, and an operator reading
    #: "not licensed" on a tablet whose agent simply predates the feature would
    #: go looking for a key that was never missing.
    oem_license: OemLicenseReport | None = None

    #: The ATLAS ATAK plugin's status file, as the agent found it (W303).
    #: None-means-unsaid: an older agent sends nothing and keeps the record.
    atlas_plugin: AtlasPluginReport | None = None
    #: W369 F3. None = unsaid (an older agent), which leaves the record alone.
    web_filter: WebFilterReport | None = None
    #: W501: per-app time in front today, while Log web activity is on.
    app_usage: AppUsageReport | None = None
    #: W465. None = unsaid (an older agent), which leaves the record alone.
    data_blocks: DataBlockReport | None = None
    #: W465 K2b. None = unsaid (an older agent), which leaves the record alone.
    system: SystemReport | None = None
    #: W532 (issue #9). None = unsaid (an agent older than 0.136.0).
    health: HealthReport | None = None
    #: W533 (issue #9): device events since the last accepted check-in.
    events: list[EventReport] = Field(default_factory=list, max_length=500)
    #: Events the agent had to drop (its buffer was full) since it last said.
    events_dropped: int | None = Field(default=None, ge=0)
    #: The last sync crashed applying the policy (agent 0.88.3+). "" = it did
    #: not, which clears the record; None = an older agent, record left alone.
    agent_fault: str | None = Field(default=None, max_length=1000)
    #: W374: built-in kiosk tiles this device does not have (agent 0.90.0+).
    #: [] = it has them all; None = an older agent, record left alone.
    kiosk_missing: list[str] | None = Field(default=None, max_length=64)
    #: W398: apps the user installed from the ATLAS store (agent 0.91.0+).
    #: [] = none; None = an older agent, record left alone.
    store_apps: list[str] | None = Field(default=None, max_length=256)
    #: W544: out of kiosk for maintenance until this time (ISO 8601, agent
    #: 0.138.0+). "" = not in maintenance; None = an older agent, left alone.
    kiosk_maintenance_until: str | None = Field(default=None, max_length=40)
    #: W554 (#28): when "Return to kiosk" was last tapped on the device; "" never.
    kiosk_returned_on_device_at: str | None = Field(default=None, max_length=40)
    #: W556 (#29): what "Start after restart" last did per app (agent 0.145.0+).
    #: Loose here, cleaned by `autostart_report.clean`: a bad entry must not
    #: cost the whole check-in. [] = nothing yet; None = an older agent.
    autostart_report: list[Any] | None = Field(default=None, max_length=50)
    #: W557 (#26): the last "Update now" and its progress (agent 0.145.0+).
    #: Loose here, cleaned by `update_now.clean`. None = none, or an older agent.
    update_now: dict[str, Any] | None = None
    #: W547: each audio stream's level (agent 0.139.0+). Loose here, cleaned by
    #: `volume_report.clean`: a bad entry must not cost the whole check-in.
    volumes: dict[str, Any] | None = None
    #: W548: sound mode and Do Not Disturb state (agent 0.140.0+). Loose here,
    #: checked by `volume_report.sound_mode` / `.dnd`; None = an older agent.
    sound_mode: str | None = Field(default=None, max_length=16)
    dnd: str | None = Field(default=None, max_length=16)
    #: W399: the user declined the EULA; repeated until the device is reset.
    eula_declined: bool | None = None

    @field_validator("kiosk_missing", "store_apps")
    @classmethod
    def _package_names(cls, value: list[str] | None) -> list[str] | None:
        # Kept, not refused: a bad entry must not cost the whole check-in.
        if value is None:
            return None
        return [p.strip() for p in value if isinstance(p, str) and 0 < len(p.strip()) <= 255]

    #: How Google Play sees this device (W312), sent only when it changed. Kept
    #: loose here on purpose: it's cleaned by `play_profiles.clean`, and a bad one
    #: is dropped there, never a 422 that would cost the whole check-in.
    device_profile: dict[str, Any] | None = None

    #: W512: epoch ms of the last restart the agent made on the policy's schedule.
    last_scheduled_restart_at: int | None = Field(default=None, ge=0)

    results: list[CommandResultReport] = Field(default_factory=list)
    # Escape hatch for an agent whose local cache is gone.
    force_full: bool = False

    #: W549: the check-in protocol the agent speaks. Absent or 1: the unsigned
    #: protocol-1 response. 2: everything the device acts on in one signed envelope.
    protocol: int | None = Field(default=None, ge=1, le=2)
    #: W549: random per request (base64 of 16+ bytes); echoed inside the signed
    #: envelope, so a captured response cannot answer a later request.
    request_nonce: str | None = Field(
        default=None, min_length=16, max_length=88, pattern=r"^[A-Za-z0-9+/_-]+={0,2}$"
    )
    #: W549: fingerprint (sha256 hex) the server signed for the state the agent applied.
    applied_state_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _protocol_2_needs_a_nonce(self) -> "CheckinRequest":
        if self.protocol == 2 and not self.request_nonce:
            raise ValueError("protocol 2 needs a request_nonce")
        return self

    # Optional files the device currently has applied, chosen by its user in the
    # marketplace (F4). The device's report is authoritative and replaces the
    # server's record — omit the field entirely to leave it untouched.
    applied_optional_files: list[uuid.UUID] | None = None

    #: Positions buffered since the last successful check-in (W106).
    #:
    #: Unlike `applied_optional_files` above, this is *not* None-versus-empty:
    #: location history is append-only, so "said nothing" and "had nothing to add"
    #: are the same statement and there is no record for an empty list to erase.
    #: An agent too old to know the field simply never sends it.
    #:
    #: ⚠️ Capped, and the cap is enforced here rather than by trimming later. A
    #: device with a long backlog sends it across several check-ins; being told so
    #: by a 422 is a debuggable failure, whereas silently keeping the first 500 of
    #: 2,000 points would leave a gap nobody could account for.
    #:
    #: The limit is imported rather than repeated: the schema's 422 and the
    #: service's "only the first N were read" warning describe the same threshold,
    #: and two literals would eventually disagree about where it is.
    locations: list[LocationReport] = Field(
        default_factory=list, max_length=MAX_LOCATION_BATCH
    )


class AtakPrefUploadRequest(BaseModel):
    """What came back for one pref-extract request (W433, contract `pref_extract`).

    ⚠️ ``content`` can hold a credential; it is never logged.
    """

    #: The `extract_atak_prefs` command this answers: the contract's `<id>`.
    command_id: uuid.UUID
    ok: bool
    content: str | None = None
    error: str | None = Field(default=None, max_length=2000)
    atak_version: str | None = Field(default=None, max_length=64)


class AtakPrefUploadResponse(BaseModel):
    id: uuid.UUID
    status: str
    file_name: str | None


class DeviceLogUploadRequest(BaseModel):
    """One diagnostic bundle from an enrolled device.

    The agent's own log, not `logcat`: `READ_LOGS` is unavailable to a normally
    installed app, and Android's guidance is to keep your own logs rather than use
    the system buffer (D87).
    """

    content: str
    # Which COLLECT_LOGS command this answers, when it answers one.
    command_id: uuid.UUID | None = None
    agent_version: str | None = None
    # Set when the agent's ring buffer dropped older entries before sending, so a
    # reader knows the record starts mid-story rather than at the beginning.
    truncated: bool = False


class PackageReportEntry(BaseModel):
    """One installed package, as the device describes it (W335)."""

    package_name: str = Field(max_length=255)
    label: str | None = Field(default=None, max_length=255)
    version_name: str | None = Field(default=None, max_length=128)
    version_code: int | None = None
    system: bool = False
    updated_system: bool = False
    enabled: bool = True
    hidden: bool = False
    installer: str | None = Field(default=None, max_length=255)
    #: Milliseconds since the epoch, as PackageInfo gives them.
    first_installed: int | None = None
    last_updated: int | None = None
    #: W526: SHA-256 (hex) of the current signing certificate (agent 0.133.0+).
    signer: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


class PackageReportUpload(BaseModel):
    packages: list[PackageReportEntry]
    command_id: uuid.UUID | None = None
    agent_version: str | None = Field(default=None, max_length=32)


class PackageReportUploadResponse(BaseModel):
    package_count: int
    collected_at: datetime


class DeviceLogUploadResponse(BaseModel):
    id: uuid.UUID
    size_bytes: int
    collected_at: datetime


class WebEventIn(BaseModel):
    """One (site, app) the ATLAS filter saw, as the agent uploads it (W501)."""

    stream: int = Field(ge=0, le=2**63 - 1)
    seq: int = Field(ge=0, le=2**63 - 1)
    host: str = Field(min_length=1, max_length=253)
    #: The app, or None when Android could not say.
    package: str | None = Field(default=None, max_length=255)
    #: The device's clock, when the first lookup in the group happened.
    at: datetime
    lookups: int = Field(default=1, ge=1, le=1_000_000)
    blocked: bool = False

    @field_validator("at")
    @classmethod
    def _aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("at must carry a timezone (the agent sends UTC)")
        return value


class WebEventUploadRequest(BaseModel):
    events: list[WebEventIn] = Field(max_length=1000)


class WebEventUploadResponse(BaseModel):
    accepted: int
    duplicates: int
    dropped: int


class DeviceLogBundleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    device_id: uuid.UUID
    command_id: uuid.UUID | None
    size_bytes: int
    agent_version: str | None
    truncated: bool
    collected_at: datetime


class DeviceLogBundleDetail(DeviceLogBundleRead):
    """A capture with its text. Separate from the listing, which omits it."""

    content: str


class CheckinResponse(BaseModel):
    device_id: uuid.UUID
    state_version: int
    generated_at: datetime
    policy_changed: bool
    # Echoed so the on-device console can show the operator-assigned name.
    # Null when the device has not been named.
    name: str | None = None
    # The names of the policies currently reaching this device, so the on-device
    # console can list them without the server sending policy content.
    policy_names: list[str] = Field(default_factory=list)
    # An agent build this device should install now, or null. Decided server-side
    # per device (W27) — candidate builds reach canaries only.
    agent_update: dict[str, Any] | None = None
    #: ⚠️ Optional so an older agent, which does not read it, is unaffected — and
    #: so a device that has never seen it keeps its existing behaviour rather than
    #: failing to parse the response it depends on to be managed at all.
    certificate: CertificatePolicy | None = None
    # Omitted when the device already holds the current version — the bandwidth
    # saving that makes frequent check-in viable on a metered link.
    desired_state: dict[str, Any] | None = None
    signature: str | None = None
    commands: list[CommandEnvelope] = Field(default_factory=list)
    next_checkin_seconds: int
    unknown_command_ids: list[str] = Field(default_factory=list)
    #: W323 chunk 3: a fresh challenge to attest a key against, when one is due.
    attestation_challenge: str | None = None
    #: W549 protocol 2: base64 of the canonical JSON envelope holding everything
    #: the device acts on (see app/security/envelope.py), and the Ed25519
    #: signature over exactly those bytes. When present, the unsigned
    #: desired_state, commands, certificate, agent_update, attestation_challenge
    #: and unknown_command_ids above stay empty; the required state_version and
    #: next_checkin_seconds still carry their values, and a protocol-2 agent
    #: reads neither.
    envelope: str | None = None
    envelope_signature: str | None = None


class CertificatePolicy(BaseModel):
    """What the server wants devices to do about their certificates (W174)."""

    #: Renew once this many days of validity remain.
    renew_within_days: int
    #: How long a renewed certificate lasts, so a device can sanity-check what it
    #: was given rather than assume.
    validity_days: int


class CertificateRenewalRequest(BaseModel):
    """A device asking for a new certificate over its existing connection (W174)."""

    csr_pem: str = Field(min_length=1, max_length=8192)


class CertificateRenewalResponse(BaseModel):
    certificate_pem: str
    #: The whole trust bundle, not just the issuer — a device that stored only its
    #: own issuer could not build a chain once that intermediate retired.
    ca_pem: str
    serial_hex: str
    not_valid_after: datetime
