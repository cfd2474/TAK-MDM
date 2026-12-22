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

"""Checking a device against its COMPLIANCE rules (W323).

Two halves. :func:`evaluate` is pure: rules, the device's facts and a clock in;
one result per rule out. :func:`record` stores the outcome on the device and
raises the alert when the verdict changes. The check-in calls both; so does the
periodic sweep, because "checked in within N hours" can only fail while the
device is *not* checking in.

⚠️ **Separate from `Device.compliance_status` (W323 D-a).** That one means "applied
its policy", and the agent-update gate refuses a device that hasn't. A device
failing a rule must still get the agent update that may be what fixes it.

⚠️ **Unreported is not failing (W323 D-c).** A fact an older agent doesn't send,
or one the device couldn't read, gives "not reported", which never makes a
device non-compliant by itself.
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Device, EffectivePolicyCache, EnrollmentState
from app.services import atak_compat, plugin_status, update_status

log = logging.getLogger(__name__)

PASS = "pass"
FAIL = "fail"
UNREPORTED = "unreported"

#: Device verdicts.
NONE = "none"                    # no rules apply
COMPLIANT = "compliant"          # nothing fails, at least one rule checked
NON_COMPLIANT = "non_compliant"  # at least one rule fails
UNKNOWN = "unknown"              # nothing could be checked yet

POLICY_TYPE = "COMPLIANCE"


@dataclass(frozen=True)
class RuleResult:
    key: str
    label: str
    outcome: str
    detail: str
    #: W432: False for an alert-only rule. Its failure still makes the device
    #: non-compliant (flagged, alerted), but never starts the clock the
    #: suspend / lock / wipe grace periods count from.
    enforced: bool = True


def _version_tuple(value: str | None) -> tuple[int, ...] | None:
    if not value:
        return None
    try:
        return tuple(int(part) for part in value.split("."))
    except ValueError:
        return None


def _android_major(os_version: str | None) -> int | None:
    head = (os_version or "").strip().split(".")[0]
    return int(head) if head.isdigit() else None


def _patch_date(posture: dict) -> date | None:
    try:
        return date.fromisoformat(posture.get("security_patch") or "")
    except ValueError:
        return None


def _flag(posture: dict, key: str) -> bool | None:
    value = posture.get(key)
    return value if isinstance(value, bool) else None


def evaluate(rules: dict[str, Any] | None, device: Device, now: datetime,
             ca_names: dict[str, str] | None = None) -> list[RuleResult]:
    """One result per rule that is set, in a fixed order.

    `ca_names`: the distrusted-CA list now, fingerprint to name (W432). A
    certificate the device reports that has since left the list is not held
    against it. None: every reported one counts, named by fingerprint.
    """
    rules = rules or {}
    posture = device.posture or {}
    out: list[RuleResult] = []

    def add(key: str, label: str, outcome: str, detail: str, enforced: bool = True) -> None:
        out.append(RuleResult(key, label, outcome, detail, enforced))

    if (minimum := rules.get("min_android_version")) is not None:
        major = _android_major(device.os_version)
        label = f"Android {minimum} or later"
        if major is None:
            add("min_android_version", label, UNREPORTED, "Android version not reported")
        else:
            add("min_android_version", label, PASS if major >= minimum else FAIL,
                f"Android {device.os_version}")

    if (days := rules.get("max_patch_age_days")) is not None:
        patch = _patch_date(posture)
        label = f"Security patch at most {days} days old"
        if patch is None:
            add("max_patch_age_days", label, UNREPORTED, "Security patch not reported")
        else:
            age = (now.date() - patch).days
            add("max_patch_age_days", label, PASS if age <= days else FAIL,
                f"Patch {patch.isoformat()}, {age} days old")

    _system_updates(rules, device, now, add)

    for key, label, fact, wanted, yes, no in (
        ("require_encryption", "Storage encrypted", "encrypted", True,
         "Encrypted", "Not encrypted"),
        ("require_password_sufficient", "Passcode meets the Password policy",
         "password_sufficient", True, "Meets the policy", "Does not meet the policy"),
        ("require_usb_debugging_off", "USB debugging off", "usb_debugging", False,
         "USB debugging is on", "USB debugging is off"),
        ("require_developer_options_off", "Developer options off", "developer_options", False,
         "Developer options are on", "Developer options are off"),
        ("require_unknown_sources_blocked", "Unknown-source installs blocked",
         "unknown_sources_blocked", True, "Blocked", "Allowed"),
    ):
        if not rules.get(key):
            continue
        value = _flag(posture, fact)
        if value is None:
            add(key, label, UNREPORTED, "Not reported")
        else:
            # `yes`/`no` describe the fact's True/False, whichever one passes.
            add(key, label, PASS if value is wanted else FAIL, yes if value else no)

    if rules.get("require_device_integrity"):
        _integrity(device, now, add)

    if rules.get("forbid_distrusted_cas"):
        _distrusted_cas(posture, ca_names, bool(rules.get("distrusted_cas_enforce")), add)

    if (minimum := rules.get("min_atak_version")) is not None:
        label = f"ATAK {minimum} or later"
        line = atak_compat.atak_line(device.atak_version) if device.atak_version else None
        have, want = _version_tuple(line), _version_tuple(minimum)
        if have is None or want is None:
            add("min_atak_version", label, UNREPORTED, "ATAK version not reported")
        else:
            # `atak_line` always gives three parts, and tuples compare part by
            # part, so "5.9" as a minimum still reads 5.9.x correctly.
            add("min_atak_version", label, PASS if have >= want else FAIL,
                f"ATAK {device.atak_version}")

    if rules.get("require_atlas_plugin_running"):
        label = "ATLAS plugin running"
        view = plugin_status.read(device.atlas_plugin_report, device.atlas_plugin_reported_at)
        if view is None:
            add("require_atlas_plugin_running", label, UNREPORTED, "Plugin status not reported")
        else:
            add("require_atlas_plugin_running", label, PASS if view.running else FAIL,
                view.summary)

    if (hours := rules.get("max_checkin_age_hours")) is not None:
        label = f"Checked in within {hours} hours"
        if device.last_checkin_at is None:
            add("max_checkin_age_hours", label, UNREPORTED, "Never checked in")
        else:
            age = (now - device.last_checkin_at).total_seconds() / 3600
            add("max_checkin_age_hours", label, PASS if age <= hours else FAIL,
                f"Last check-in {age:.1f} hours ago")

    return out


def _system_updates(rules: dict[str, Any], device: Device, now: datetime, add) -> None:
    """W512 (issue #16): a pending OS update, and the Google Play system update date."""
    status = update_status.of(device.system_report, device.posture)

    if (days := rules.get("max_os_update_pending_days")) is not None:
        key, label = "max_os_update_pending_days", f"OS update installed within {days} days"
        waited = status.os_pending_days(now)
        if not status.os_reported:
            add(key, label, UNREPORTED, "Not reported")
        elif waited is None:
            add(key, label, PASS, "No OS update waiting")
        else:
            since = status.os_pending_since.date().isoformat()
            add(key, label, PASS if waited <= days else FAIL,
                f"An OS update has waited {waited} days (since {since})")

    if (days := rules.get("max_play_system_update_age_days")) is not None:
        key = "max_play_system_update_age_days"
        label = f"Google Play system update at most {days} days old"
        age = status.play_age_days(now)
        if age is None:
            add(key, label, UNREPORTED, "Not reported")
        else:
            add(key, label, PASS if age <= days else FAIL,
                f"Google Play system update {status.play_date.isoformat()}, {age} days old")


#: An attestation older than this proves nothing about now (W323 D-j).
ATTESTATION_FRESH_FOR = timedelta(days=7)


def _integrity(device: Device, now: datetime, add) -> None:
    from app.services import device_attestation

    key, label = "require_device_integrity", "Device integrity verified"
    record = device.attestation
    if not record or device.attested_at is None:
        add(key, label, UNREPORTED, "Not attested yet")
    elif now - device.attested_at > ATTESTATION_FRESH_FOR:
        days = (now - device.attested_at).days
        add(key, label, UNREPORTED, f"Last attested {days} days ago")
    elif (brand := device_attestation.exempt_brand(device)) is not None:
        # ⚠️ Unreported, not pass: nothing was verified, and the page says so.
        # Unreported never makes a device non-compliant on its own (D-c).
        add(key, label, UNREPORTED,
            f"Not checked: {brand} hardware does not attest through Google (exempt)")
    elif record.get("problems"):
        add(key, label, FAIL, "; ".join(record["problems"]))
    elif record.get("ok"):
        add(key, label, PASS, device_attestation.summary(record))
    else:
        # Nothing wrong found, but the revocation list couldn't be checked (D-i).
        add(key, label, UNREPORTED, "Google's revocation list was unavailable")


#: What the user can do about each store (platform reference §6e).
_CA_FIX = {
    "system": "update the OS and Google Play system update",
    "user": "remove it under Settings › Security › Trusted credentials › User",
}


def _distrusted_cas(posture: dict, ca_names: dict[str, str] | None, enforced: bool, add) -> None:
    key, label = "forbid_distrusted_cas", "No distrusted CAs trusted"
    found = posture.get("trusted_distrusted_cas")
    checked = posture.get("distrusted_cas_checked")
    if not isinstance(found, list) or not checked:
        # An agent from before W432, or one that has not had the list yet.
        add(key, label, UNREPORTED, "Not reported", enforced)
        return
    if ca_names is not None:
        found = [f for f in found if f.get("sha256") in ca_names]
    if not found:
        add(key, label, PASS, f"None of the {checked} listed CAs is trusted", enforced)
        return
    names = ca_names or {}
    trusted = "; ".join(
        f"{names.get(f['sha256'], f['sha256'][:16] + '…')} ({f.get('store', '?')} store)"
        for f in found
    )
    fixes = "; ".join(dict.fromkeys(_CA_FIX[f["store"]] for f in found if f.get("store") in _CA_FIX))
    add(key, label, FAIL, f"Trusts {trusted}. To fix: {fixes}." if fixes else f"Trusts {trusted}.",
        enforced)


def enforcing(results: list[RuleResult]) -> bool:
    """Whether a failure counts toward suspend / lock / wipe (W432)."""
    return any(r.outcome == FAIL and r.enforced for r in results)


def verdict(results: list[RuleResult]) -> str:
    if not results:
        return NONE
    if any(r.outcome == FAIL for r in results):
        return NON_COMPLIANT
    if any(r.outcome == PASS for r in results):
        return COMPLIANT
    return UNKNOWN


def rules_for(payload: dict[str, Any] | None) -> dict[str, Any]:
    """The COMPLIANCE section of a device's effective policy payload."""
    values = (payload or {}).get("values") or {}
    return values.get(POLICY_TYPE) or {}


def record(session: Session, device: Device, results: list[RuleResult], now: datetime) -> bool:
    """Store the outcome, and alert when the device starts or stops failing.

    Returns True when the device started or stopped failing, which moves the
    actions due (chunk 2), so its desired state needs resolving again.
    """
    was = device.rules_status
    now_status = verdict(results)
    device.rules_status = now_status
    device.rules_results = [asdict(r) for r in results]
    device.rules_checked_at = now

    # ⚠️ W432: the clock the actions count from runs only while an *enforced*
    # rule fails. An alert-only failure flags and alerts below, and nothing more.
    was_enforcing = device.rules_failing_since is not None
    if enforcing(results):
        if not was_enforcing:
            device.rules_failing_since = now
    else:
        device.rules_failing_since = None
    moved = was_enforcing != (device.rules_failing_since is not None)

    if now_status == NON_COMPLIANT and was != NON_COMPLIANT:
        failing = ", ".join(r.label for r in results if r.outcome == FAIL)
        _note(session, "device_fails_compliance_rules", device, failing)
        _event(session, device, "warning", {"now": "non_compliant", "failing": failing[:500]}, now)
        return True
    if now_status != NON_COMPLIANT and was == NON_COMPLIANT:
        _note(session, "device_meets_compliance_rules", device, None)
        _event(session, device, "info", {"now": now_status}, now)
        return True
    return moved


def _event(session: Session, device: Device, severity: str, detail: dict, now: datetime) -> None:
    """W533: the change also goes on the device's event log."""
    from app.services import device_events

    device_events.add(session, device, "compliance_changed", severity, detail, now,
                      device_events.settings_for(session, device))


def _note(session: Session, event: str, device: Device, detail: str | None) -> None:
    from app.services import alerts

    alerts.note_event(session, event, device, detail)


def check(session: Session, device: Device, payload: dict[str, Any] | None,
          now: datetime | None = None) -> bool:
    """Evaluate, record, and queue or cancel the compliance wipe.

    Returns True when the verdict flipped (see :func:`record`). Never raises: a
    broken rule must not break a check-in.
    """
    from app.services import compliance_actions

    now = now or datetime.now(timezone.utc)
    try:
        from app.services import distrusted_cas

        names = {e.sha256: e.name for e in distrusted_cas.entries(session)}
        changed = record(session, device, evaluate(rules_for(payload), device, now, names), now)
        values = (payload or {}).get("values") or {}
        compliance_actions.sync_wipe(
            session, device, compliance_actions.for_device(session, device, values, now)
        )
        return changed
    except Exception:
        log.warning("could not check compliance rules for %s", device.id, exc_info=True)
        return False


def sweep(session: Session, now: datetime | None = None) -> int:
    """Re-check every enrolled device from its cached policy. Returns how many changed.

    ⚠️ **Cached policy only, never a recompute.** The sweep runs on a timer for
    the whole fleet; a device without a cache has never been served a policy, so
    there is nothing to check it against yet.
    """
    now = now or datetime.now(timezone.utc)
    changed = 0
    rows = session.execute(
        select(Device, EffectivePolicyCache)
        .join(EffectivePolicyCache, EffectivePolicyCache.device_id == Device.id)
        .where(Device.enrollment_state == EnrollmentState.ENROLLED)
    )
    from app.services import effective_policy

    for device, cache in rows:
        before = device.rules_status
        if check(session, device, cache.payload, now):
            # The actions due moved: marks the cache stale and wakes the device
            # to fetch the new state.
            effective_policy.request_checkin(session, {device.id})
        changed += device.rules_status != before
    return changed
