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

"""Device-facing check-in, authenticated by mTLS.

The protocol is **desired state, not a command stream**. The device says which
version it holds; the server replies with the current declarative state only if that
differs, and the agent diffs and converges locally. A device dark for three weeks
receives one document and catches up — it never replays an ordered backlog whose
intermediate steps have been overtaken (D5).

A small imperative queue survives alongside it, for the genuinely momentary actions
that cannot be expressed as state: reboot, lock, wipe, locate.
"""

from __future__ import annotations

import logging
import random
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, object_session

from app.api.deps import (
    authenticated_device,
    get_bundle_signer,
    get_ca,
    get_db,
    get_storage,
    presented_certificate,
)
from app.api.schemas import (
    CertificatePolicy,
    CertificateRenewalRequest,
    CertificateRenewalResponse,
    CheckinRequest,
    CheckinResponse,
    CommandEnvelope,
    OemLicenseReport,
)
from cryptography import x509

from app.artifacts.storage import ArtifactStorage
from app.config import Settings, get_settings
from app.db.models import ComplianceStatus, Device
from app.security.bundle import BundleSigner
from app.security.envelope import desired_state_sha256, seal
from app.security.ca import CertificateAuthority
from app.services import device_events, fleet_health
from app.services import hardware_health
from app.services import update_history
from app.services import kiosk_maintenance
from app.services import volume_report
from app.services import web_activity
from app.services import tak_enrollment, tak_renewal
from app.services import plugin_status
from app.services import alerts, app_config_bundles
from app.services import breach
from app.services import commands as command_service
from app.services import compliance_rules
from app.services import device_attestation
from app.services import disenroll, eula
from app.services import desired_state as desired_state_service
from app.services import effective_policy as eff
from app.services import agent_update as agent_update_service
from app.services import files as file_service
from app.services import fleet as fleet_service
from app.services import locations as location_service
from app.services import certificate_renewal, cert_policy

router = APIRouter(prefix="/api/v1/device", tags=["device"])
logger = logging.getLogger(__name__)


def _next_checkin_seconds(settings: Settings) -> int:
    """Jittered interval, so a fleet restored together does not return in lockstep."""
    base = settings.checkin_interval_seconds
    spread = base * settings.checkin_jitter_ratio
    return max(60, int(random.uniform(base - spread, base + spread)))


def _record_events(session: Session, device: Device, payload: CheckinRequest, before: dict) -> None:
    """W533: store the agent's events and the server's own for this check-in.

    `before` is what the device record said before this check-in changed it.
    The device's policy decides which events are kept (C3).
    """
    settings = device_events.settings_for(session, device)
    device_events.ingest(session, device, [e.model_dump() for e in payload.events], settings)
    device_events.from_check_in(
        session, device,
        before_errors=before["errors"], before_warnings=before["warnings"], before_fault=before["fault"],
        errors=payload.apply_errors, warnings=payload.apply_warnings,
        fault=device.agent_fault if payload.agent_fault is not None else None,
        dropped=payload.events_dropped, now=device.last_checkin_at, settings=settings,
    )


def _record_convergence(
    device: Device, payload: CheckinRequest, session: Session | None = None
) -> None:
    """Update what the device has actually applied, and how well.

    Kept separate from ``state_version``: the server's intent and the device's
    reality are different facts, and conflating them is how a fleet dashboard ends
    up reporting compliance it never verified (D28).
    """
    if (
        payload.applied_state_version is None
        and not payload.apply_errors
        and not payload.apply_warnings
    ):
        return  # nothing reported; leave the previous verdict standing

    if payload.applied_state_version is not None:
        # Monotonic: a stale duplicate check-in must not walk the value backwards.
        # W549: and never above what the server itself has issued — a device
        # cannot have applied a version that does not exist, and `max` would
        # keep such a value for ever.
        device.acked_state_version = max(
            device.acked_state_version,
            min(payload.applied_state_version, device.state_version),
        )

    # Warnings are recorded on every report, including a clean one, so a mismatch
    # that has been resolved stops being shown (W50).
    device.compliance_warnings = (
        "; ".join(payload.apply_warnings)[:2000] if payload.apply_warnings else None
    )

    # ⚠️ Captured **before** the new verdict is written, because the alert
    # fires on the *transition* into a bad state and not on being in one
    # (W195). A device that has been failing for a week sets FAILED on every
    # single check-in; alerting on the value rather than the change would email
    # the operator every few minutes about a fault they already know about —
    # which is the fastest possible way to make them stop reading.
    was = device.compliance_status

    if payload.apply_errors:
        device.compliance_status = (
            ComplianceStatus.FAILED
            if payload.applied_state_version is None
            else ComplianceStatus.DEGRADED
        )
        device.compliance_detail = "; ".join(payload.apply_errors)[:2000]
    else:
        # ⚠️ Warnings deliberately do not appear here. A device carrying a newer
        # build than its policy names *has* converged — the operator's own rule is
        # that the newer build satisfies the requirement — so calling it DEGRADED
        # would misreport it. (The agent update no longer looks at compliance,
        # W445, so this is about the report, not about a blocked update.)
        device.compliance_status = ComplianceStatus.COMPLIANT
        device.compliance_detail = None

    if session is not None:
        _alert_on_compliance_change(session, device, was)


def _record_oem_license(device: Device, report: OemLicenseReport | None) -> None:
    """Store what the device said about its OEM licence (W227).

    ⚠️ **Silence leaves the record alone.** An agent too old to report this
    sends nothing, and blanking the columns for it would make a tablet that has
    a perfectly good Knox licence read as having none — sending an operator to
    buy a key they already own. Same rule as the IMEI and the ATAK version.

    ⚠️ **A report, once present, replaces all five columns including with
    nulls.** Unlike the guard above, the fields *within* a report are not
    None-means-unsaid: the device computed one coherent state, and carrying the
    error code of a failure forward onto a licence that has since gone active
    would show an operator a code alongside a working licence.
    """
    if report is None:
        return

    device.oem_license_status = report.status
    device.oem_license_masked_key = report.masked_key
    device.oem_license_error_code = report.error_code
    # `or None` so an agent sending "" stores NULL rather than an empty string —
    # the page renders "no detail" for one and an empty paragraph for the other.
    device.oem_license_detail = report.detail or None
    device.oem_license_activated_at = _from_epoch_millis(report.activated_at)
    # W482: a deactivation ends when no device reports the key any more.
    from app.services import knox_license

    session = object_session(device)
    if session is not None:
        session.flush()
        knox_license.finish_deactivation_if_done(session, datetime.now(timezone.utc))
        # W536: Samsung refused the operator's own key and no device is active
        # on it, so the key that ships with ATLAS takes over.
        knox_license.fall_back_if_refused(session, datetime.now(timezone.utc))


def _from_epoch_millis(millis: int | None) -> datetime | None:
    """The device reports an instant in epoch milliseconds; we store a datetime.

    ⚠️ **Tolerant of a nonsense value**, because a device's clock is one of
    the things a Knox activation failure is *about* (Samsung's error 205 is
    exactly that). A year-900000 timestamp from a tablet whose clock is wrong
    would otherwise raise out of the check-in handler, and the device would stop
    reporting anything at all — including the licence error that explains it.
    """
    if millis is None:
        return None
    try:
        return datetime.fromtimestamp(millis / 1000, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


#: The verdicts that mean a device is not doing what it was told.
_BAD_COMPLIANCE = (ComplianceStatus.DEGRADED, ComplianceStatus.FAILED)


def _alert_on_compliance_change(
    session: Session, device: Device, was: ComplianceStatus
) -> None:
    """Tell the operator when a device *becomes* non-compliant, and when it stops.

    ⚠️ DEGRADED to FAILED is not a new alert. Both mean "not applying its
    policy", the operator has already been told, and a second message about the
    same broken device saying something slightly different is noise wearing the
    clothes of information.
    """
    now_bad = device.compliance_status in _BAD_COMPLIANCE
    was_bad = was in _BAD_COMPLIANCE
    if now_bad and not was_bad:
        alerts.note_event(
            session, "device_out_of_compliance", device, device.compliance_detail
        )


@router.post("/checkin", response_model=CheckinResponse)
def checkin(
    payload: CheckinRequest,
    device: Device = Depends(authenticated_device),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    signer: BundleSigner = Depends(get_bundle_signer),
    # Only for the one-off scan of a build uploaded before its declared
    # configuration was recorded (W49); the common path is a DB read.
    storage: ArtifactStorage = Depends(get_storage),
) -> CheckinResponse:
    """A check-in. ⚠️ W549: a server fault must not make the device look offline.

    The whole check-in is one transaction, so an unexpected error anywhere in it
    (building or signing the bundle, say) used to roll back `last_checkin_at` too,
    and the console showed a reachable device as silent. The device *did* reach
    us, so the time is recorded on its own and the error still answers 500.
    An `HTTPException` is a deliberate answer, not a fault, and passes untouched.
    """
    try:
        return _checkin(payload, device, session, settings, signer, storage)
    except HTTPException:
        raise
    except Exception as error:
        _record_reached_us(session, device.id, error)
        raise


DELIVERY_FAULT_EVENT = "device_cannot_receive_policy"


def _record_reached_us(session: Session, device_id: uuid.UUID, error: Exception) -> None:
    """After a failed check-in: keep the fact that the device reached us, and that
    ATLAS could not answer it (W550).

    The alert and the timeline entry fire on the transition only — the first
    failure after a good check-in — so a device failing every 15 minutes is one
    alert, not one an hour for days. Only the error's type is kept: its message
    can carry query parameters or policy content.
    """
    try:
        session.rollback()
        reached = session.get(Device, device_id)
        if reached is not None:
            now = datetime.now(timezone.utc)
            first = reached.delivery_fault_at is None
            reached.last_checkin_at = now
            reached.delivery_fault_at = now
            reached.delivery_fault = type(error).__name__[:200]
            if first:
                alerts.note_event(session, DELIVERY_FAULT_EVENT, reached,
                                  f"ATLAS failed to answer the check-in ({reached.delivery_fault})")
                device_events.add(session, reached, "delivery_fault", "error",
                                  {"error": reached.delivery_fault}, now)
            session.commit()
        logger.exception("check-in for device %s failed; recorded its check-in time only", device_id)
    except Exception:  # never hide the original error behind this one
        logger.exception("could not record the check-in time of device %s", device_id)


def _checkin(
    payload: CheckinRequest,
    device: Device,
    session: Session,
    settings: Settings,
    signer: BundleSigner,
    storage: ArtifactStorage,
) -> CheckinResponse:
    # W533: what the record said before this check-in, for the events it shows.
    before = {"errors": device.compliance_detail, "warnings": device.compliance_warnings,
              "fault": device.agent_fault}
    # W567 (#32): the facts an update changes, to record what this check-in moved.
    update_facts = update_history.facts(device)
    device.last_checkin_at = datetime.now(timezone.utc)
    # W550: this check-in commits only if it is answered, so clearing here
    # means "the last check-in was answered". A failure rolls this back.
    device.delivery_fault_at = None
    device.delivery_fault = None
    agent_before = device.agent_version
    device.agent_version = payload.agent_version or device.agent_version
    if payload.delivery is not None:
        device.pending_apps = payload.delivery.pending_apps
        device.pending_files = payload.delivery.pending_files
    # W361. ⚠️ Presence, not truthiness: an agent with no wallpaper policy sends
    # null, which clears the answer; an agent too old to know the field sends
    # nothing, which must leave it alone.
    if "wallpaper_rotation" in payload.model_fields_set:
        device.wallpaper_rotation = payload.wallpaper_rotation
    device.os_version = payload.os_version or device.os_version
    # Only overwritten when reported. An agent too old to send these would
    # otherwise erase a perfectly good record on every check-in.
    if payload.atak_version:
        device.atak_package = payload.atak_package
        device.atak_version = payload.atak_version
    # Same rule, same reason: only overwrite what was actually reported. An empty
    # list is still a report ("this device claims no ABIs") and is kept distinct
    # from the older agent that says nothing at all.
    if payload.supported_abis is not None:
        device.supported_abis = ",".join(payload.supported_abis)
    if payload.sdk_int is not None:
        device.sdk_int = payload.sdk_int

    # ⚠️ Each guarded separately, and each meaning "only overwrite what we were
    # actually told" (W32). A device that stops reporting a field keeps the last
    # value we had rather than losing it — which for an IMEI is the difference
    # between a record an operator can act on and a blank one.
    if payload.has_telephony is not None:
        device.has_telephony = payload.has_telephony
    if payload.imei is not None:
        device.imei = payload.imei
    if payload.imei2 is not None:
        device.imei2 = payload.imei2
    if payload.phone_number is not None:
        device.phone_number = payload.phone_number
    # ⚠️ The SIM list is the exception to "keep what we had" (W320): it is
    # reported whole, so an empty list is a fact (the SIM came out) and clears
    # the carrier, where a stale "Verizon" would describe a SIM that is gone.
    if payload.sims is not None:
        sims = sorted(payload.sims, key=lambda s: s.slot)
        device.sims = [s.model_dump(exclude_none=True) for s in sims]
        first = sims[0] if sims else None
        device.carrier = first.carrier if first else None
        device.network_operator = first.network if first else None
        device.network_roaming = first.roaming if first and first.network else None
    # ⚠️ Battery is the exception that proves the rule: it is *volatile*, so the
    # newest report always wins, and 0 is a real reading rather than "unsaid" —
    # `is not None` matters here in a way `if payload.battery_level` would get
    # exactly backwards on a flat device, which is the one worth seeing.
    if payload.battery_level is not None:
        device.battery_level = payload.battery_level
    if payload.battery_charging is not None:
        device.battery_charging = payload.battery_charging

    # "Settled" means this device has already checked in at least once on the
    # agent build it is running. Computed *before* the column is overwritten, so
    # the first check-in after an update never counts — which is what stops a
    # crash-looping build being handed another update on every relaunch (W27).
    reported_code = payload.agent_version_code
    agent_settled = reported_code is not None and device.agent_version_code == reported_code
    if reported_code is not None:
        device.agent_version_code = reported_code

    # Results first: a command finished this cycle should not be handed back below.
    _, unknown_command_ids = command_service.record_results(session, device, payload.results)

    # ⚠️ Before anything else reads the device, because this deletes it (W104).
    #
    # The acknowledgement means "received, resetting now" — it arrives from a
    # device that still exists, and no later message ever will. So the record goes
    # here, and the response is deliberately empty: there is nothing to ask of a
    # tablet that is erasing itself, and every field below would be computed from
    # a row that no longer exists.
    if disenroll.acknowledged(session, device):
        device_id = device.id
        state_version = device.state_version
        disenroll.complete(session, device)
        session.commit()
        return CheckinResponse(
            device_id=device_id,
            state_version=state_version,
            generated_at=datetime.now(timezone.utc),
            policy_changed=False,
            next_checkin_seconds=settings.checkin_interval_seconds,
            unknown_command_ids=unknown_command_ids,
        )

    # ⚠️ After the disenroll return, not before it. A device being wiped is about
    # to have its record deleted and its points cascade with it, so storing them
    # here would be work whose only result is a larger transaction.
    #
    # Both sources land in the same place: the batch the device buffered, and any
    # `locate` an operator asked for and the device answered this cycle. The
    # second means history starts filling for devices with no tracking policy at
    # all, which is also what gives C3's map something to draw before C2 ships.
    location_service.record(session, device, payload.locations)
    location_service.record_locate_results(session, device, payload.results)

    _record_convergence(device, payload, session)
    _record_oem_license(device, payload.oem_license)
    # Only when reported, like every other optional fact (W303).
    if payload.web_filter is not None:
        device.web_filter_report = payload.web_filter.model_dump(exclude_none=True)
        device.web_filter_reported_at = device.last_checkin_at
    if payload.app_usage is not None:
        web_activity.store_usage(session, device, payload.app_usage.day, payload.app_usage.apps)
    if payload.data_blocks is not None:
        device.data_block_report = payload.data_blocks.model_dump(exclude_none=True)
        device.data_block_reported_at = device.last_checkin_at
    if payload.system is not None:
        device.system_report = payload.system.model_dump(exclude_none=True)
        device.system_reported_at = device.last_checkin_at
    # W532 (issue #9): after the battery level above, which the sample keeps too.
    if payload.health is not None:
        hardware_health.record(session, device, payload.health.model_dump(exclude_none=True),
                             device.last_checkin_at)
    if payload.agent_fault is not None:
        device.agent_fault = payload.agent_fault.strip() or None
    # W533 (issue #9): the agent's events, and those this check-in shows.
    _record_events(session, device, payload, before)
    # W567 (#32): the update history; before commands are claimed, so a package
    # list asked for here rides this same response.
    update_history.safely(session, "check-in", update_history.after_check_in,
                          session, device, update_facts,
                          result_ids=[r.command_id for r in payload.results],
                          update_now_report=device.update_now_report if payload.update_now is not None else None,
                          at=device.last_checkin_at)
    # W534: the fleet's health facts, once the health and the events are in.
    session.flush()
    fleet_health.refresh(session, device, device.last_checkin_at)
    if payload.kiosk_missing is not None:
        device.kiosk_missing = payload.kiosk_missing
    if payload.store_apps is not None:
        device.store_apps = payload.store_apps
    if payload.volumes is not None:
        device.volume_report = volume_report.clean(payload.volumes)
        device.volume_reported_at = device.last_checkin_at
    if payload.sound_mode is not None:
        device.sound_mode = volume_report.sound_mode(payload.sound_mode)
    if payload.dnd is not None:
        device.dnd_state = volume_report.dnd(payload.dnd)
    if payload.kiosk_maintenance_until is not None:
        device.kiosk_maintenance_until = kiosk_maintenance.parse_reported(payload.kiosk_maintenance_until)
    if payload.autostart_report is not None:
        from app.services import autostart_report

        device.autostart_report = autostart_report.clean(payload.autostart_report)
    if payload.update_now is not None:
        from app.services import update_now

        cleaned = update_now.clean(payload.update_now)
        if cleaned is not None:
            device.update_now_report = cleaned
    if payload.kiosk_returned_on_device_at is not None:
        kiosk_maintenance.record_return(session, device, payload.kiosk_returned_on_device_at)
    # W399: queued here, so the reset rides this same response's commands.
    if payload.eula_declined:
        eula.declined(session, device)
    if payload.atlas_plugin is not None:
        device.atlas_plugin_report = payload.atlas_plugin.model_dump(exclude_none=True)
        device.atlas_plugin_reported_at = device.last_checkin_at
    if payload.posture is not None:
        device.posture = payload.posture.model_dump(exclude_none=True)
    # W323 chunk 3: before the rules are checked, so the verdict counts now.
    if payload.attestation is not None:
        device_attestation.accept(session, device, payload.attestation.challenge,
                                  payload.attestation.chain, device.last_checkin_at,
                                  id_chain_b64=payload.attestation.id_chain,
                                  id_unsupported=payload.attestation.id_unsupported)
    # W312: this model becomes a device Google Play downloads can be made as.
    if payload.device_profile is not None:
        from app.services import play_profiles

        if play_profiles.record(session, device, payload.device_profile) is not None:
            # W521: a model that has no Play build of its own gets one fetched soon.
            from app.services import model_fetch

            model_fetch.wake()
        # W517: the profile also says which Google Play services build it has.
        from app.services import gms_updates

        if gms_updates.record_installed(device, play_profiles.clean(payload.device_profile)):
            # Which build it should have depends on what it has (never older).
            eff.invalidate(session, [device.id])

    # W512: the agent says when it last restarted on the policy's schedule.
    if payload.last_scheduled_restart_at:
        from datetime import datetime as _dt, timezone as _tz

        device.last_scheduled_restart_at = _dt.fromtimestamp(payload.last_scheduled_restart_at / 1000, tz=_tz.utc)

    # The device's report of which optional items its user has applied is
    # authoritative; omitting the field leaves the record untouched (F4).
    if payload.applied_optional_files is not None:
        file_service.record_selections(session, device, payload.applied_optional_files)

    # Settle any pending recompute so state_version is current before comparison.
    effective = eff.get_effective(session, device)
    # W323: checked against the policy just resolved and the facts just stored.
    # ⚠️ Before commands are claimed below, so a compliance wipe is cancelled
    # for a device that comes back compliant rather than delivered to it.
    if compliance_rules.check(session, device, effective):
        # Started or stopped failing: the suspend/lock due has moved.
        eff.refresh(session, device)
    # W365: the plugin's enrollment results decide which TAK Server passwords
    # this device is still due; a change has to move state_version now, not at
    # the next unrelated recompute.
    tak_moved = tak_enrollment.observe(session, device, effective, datetime.now(timezone.utc))
    # W458: a renewal of a connection no policy manages advances one step per
    # check-in (challenge, proof, password, result); each step it sends moves
    # state_version the same way.
    renew_moved = tak_renewal.observe(session, device, effective, datetime.now(timezone.utc))
    # S3f: a plugin newly reported (or gone) changes whether ATAK must keep
    # receiving the plugin's list after its policy was withdrawn.
    host_moved = plugin_status.enrolling_host(device.atlas_plugin_report) != effective.get(
        eff.PLUGIN_HOST_KEY
    )
    if tak_moved or renew_moved or host_moved:
        eff.refresh(session, device)
    # W571: an updated agent may now be sent a setting that was held back for the
    # old one. The cached policy did not change, so nothing else would tell it.
    configs = ((effective.get("values") or {}).get("APP_CATALOG") or {}).get("app_configs") or []
    if app_config_bundles.gate_moved(session, storage, device, agent_before, configs):
        device.state_version += 1

    # ⚠️ **Confirmed means "the device acted on it", not "it all worked"**
    # (W193). Apply errors are recorded separately, just above, and shown on the
    # device page; a breach that half-succeeded is still a breach that reached
    # the device, and conflating the two would leave a tablet that obeyed
    # looking identical to one that never heard.
    #
    # Converged while in breach is the signal: the device has applied the state
    # the server is holding, and while breached that state *is* the breach
    # policy. Read after `get_effective` so `state_version` is the current one
    # rather than the value from before this check-in's recompute.
    if (
        breach.is_engaged(device)
        and device.acked_state_version == device.state_version
        and breach.confirm(session, device)
    ):
        session.flush()

    policy_changed = payload.state_version != device.state_version
    if payload.protocol is not None:
        device.protocol_version = payload.protocol
    send_bundle = policy_changed or payload.force_full or _holds_other_state(device, payload)

    document = desired_state_service.build(session, device, storage) if send_bundle else None
    if document is not None:
        device.issued_state_sha256 = desired_state_sha256(document)
    live_commands = command_service.claim_for_delivery(session, device)
    policy_names = fleet_service.policy_names_for_device(session, device)
    # After _record_convergence, so the eligibility gate sees the compliance this
    # very check-in reported rather than the previous one's.
    agent_offer = agent_update_service.offer_for(
        session, device, package_name=settings.agent_package_name, settled=agent_settled
    )
    # ⚠️ Before the commit: a challenge assigned after it would be sent and never
    # stored, and every answer to it would be ignored.
    challenge = device_attestation.challenge_for(device, device.last_checkin_at)
    cert_rules = cert_policy.current(session, settings)

    # What the device acts on. Protocol 1 sends it beside a signed desired state;
    # protocol 2 seals all of it, so a proxy can change none of it (W549).
    acted_on = _ActedOn(
        state_version=device.state_version,
        next_checkin_seconds=_next_checkin_seconds(settings),
        agent_update=agent_offer,
        # Stated on every check-in rather than at enrolment: a device enrolled a
        # year ago must learn a changed window without being re-provisioned, which
        # is the whole point of the exercise.
        # W419: the Admin page's numbers, or the environment's.
        certificate=CertificatePolicy(
            renew_within_days=cert_rules.renew_within_days,
            validity_days=cert_rules.validity_days,
        ),
        desired_state=document,
        commands=[
            CommandEnvelope(
                id=command.id,
                command_type=command.command_type,
                params=command.params or {},
                expires_at=command.expires_at,
            )
            for command in live_commands
        ],
        unknown_command_ids=unknown_command_ids,
        attestation_challenge=challenge,
    )
    shown = {
        "device_id": device.id,
        "generated_at": datetime.now(timezone.utc),
        "policy_changed": policy_changed,
        "name": device.name,
        "policy_names": policy_names,
    }
    # ⚠️ Signed before the commit (Tern item 7): a signing failure must roll back
    # the delivery attempts just claimed, not leave commands a try short.
    if payload.protocol == 2:
        response = _protocol_2_response(acted_on, shown, payload.request_nonce, signer)
    else:
        response = _protocol_1_response(acted_on, shown, signer)
    session.commit()
    return response


def _holds_other_state(device: Device, payload: CheckinRequest) -> bool:
    """W549: the device is on the current version but holds other content.

    Its fingerprint is the one the server signed for what it applied, so a
    mismatch means a stale or damaged copy, and the cure is the bundle again.
    Silent when either side has no fingerprint yet (an older agent, or a state
    issued before this release).
    """
    return (
        payload.applied_state_sha256 is not None
        and device.issued_state_sha256 is not None
        and payload.state_version == device.state_version
        and payload.applied_state_sha256 != device.issued_state_sha256
    )


@dataclass(frozen=True)
class _ActedOn:
    """Everything in a check-in response that changes what the device does."""

    state_version: int
    next_checkin_seconds: int
    agent_update: dict | None
    certificate: CertificatePolicy
    desired_state: dict | None
    commands: list[CommandEnvelope]
    unknown_command_ids: list[str]
    attestation_challenge: str | None


def _protocol_1_response(acted_on: _ActedOn, shown: dict, signer: BundleSigner) -> CheckinResponse:
    """The original response: only the desired state is signed."""
    document = acted_on.desired_state
    return CheckinResponse(
        **shown,
        state_version=acted_on.state_version,
        next_checkin_seconds=acted_on.next_checkin_seconds,
        agent_update=acted_on.agent_update,
        certificate=acted_on.certificate,
        desired_state=document,
        signature=signer.sign(document) if document is not None else None,
        commands=acted_on.commands,
        unknown_command_ids=acted_on.unknown_command_ids,
        attestation_challenge=acted_on.attestation_challenge,
    )


def _protocol_2_response(
    acted_on: _ActedOn, shown: dict, nonce: str | None, signer: BundleSigner
) -> CheckinResponse:
    """W549: everything the device acts on, in one envelope signed over its bytes."""
    document = acted_on.desired_state
    sealed = seal(
        {
            "device_id": str(shown["device_id"]),
            "nonce": nonce,
            "issued_at": shown["generated_at"].isoformat(),
            "state_version": acted_on.state_version,
            "desired_state": document,
            "desired_state_sha256": desired_state_sha256(document) if document is not None else None,
            "commands": [c.model_dump(mode="json") for c in acted_on.commands],
            "next_checkin_seconds": acted_on.next_checkin_seconds,
            "certificate": acted_on.certificate.model_dump(mode="json"),
            "agent_update": acted_on.agent_update,
            "attestation_challenge": acted_on.attestation_challenge,
            "unknown_command_ids": [str(i) for i in acted_on.unknown_command_ids],
        },
        signer,
    )
    return CheckinResponse(
        **shown,
        state_version=acted_on.state_version,
        next_checkin_seconds=acted_on.next_checkin_seconds,
        envelope=sealed.envelope,
        envelope_signature=sealed.signature,
    )


@router.post("/certificate", response_model=CertificateRenewalResponse)
def renew_certificate(
    payload: CertificateRenewalRequest,
    device: Device = Depends(authenticated_device),
    presented: x509.Certificate = Depends(presented_certificate),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    ca: CertificateAuthority = Depends(get_ca),
) -> CertificateRenewalResponse:
    """Issue this device a fresh certificate over the connection it already has.

    ⚠️ **Authenticated by the certificate being replaced.** That is what makes it
    safe to leave unauthenticated enrolment alone: only a device already holding a
    valid identity can extend it, so this adds no way in.

    ⚠️ **The previous certificate stays valid.** Revoking it here would cut the
    connection carrying this reply, and a device that never received the answer
    would have destroyed the credential it had. It expires on its own.
    """
    try:
        renewal = certificate_renewal.renew(
            session,
            device,
            presented,
            payload.csr_pem,
            ca=ca,
            validity_days=cert_policy.current(session, settings).validity_days,
        )
    except certificate_renewal.RenewalRefused as exc:
        # 400, not 500: the device asked for something it may not have, and it
        # keeps working with what it holds. Logged by the service.
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    session.commit()
    return CertificateRenewalResponse(
        certificate_pem=renewal.certificate_pem,
        ca_pem=renewal.ca_pem,
        serial_hex=renewal.serial_hex,
        not_valid_after=renewal.not_valid_after,
    )
