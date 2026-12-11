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

"""The Knox licence key: where it is kept, and how little of it travels.

The operator pastes a KPE/KLM key from Samsung's Knox Admin Portal into Admin →
Samsung Knox. Devices running the `knox` build of the agent activate against it
and report what Samsung said; every other device reports `NOT_APPLICABLE` and is
unaffected.

⚠️ **The key is sealed at rest and must stay out of the cached effective
policy.** `AppSetting` holds it through `TokenVault`, so a database dump carries
ciphertext (SEC_AUDIT.md M-5). The effective-policy cache is plain JSON, one row
per device, in that same database — writing the key there would put N plaintext
copies of it beside the one sealed copy and make the sealing decorative. It is
also what the console renders on the Effective policy page.

So this module gives out two different things:

- [`marker`] — what goes in the **cached** payload: that a key is configured, and
  a fingerprint of it. No key.
- [`configured_key`] — the key itself, for the **outgoing signed bundle** only,
  assembled per response and never stored.

⚠️ **The fingerprint is load-bearing, not decoration.** `effective_policy.refresh`
decides whether to bump `state_version` by comparing the payload it just computed
against the cached one. With nothing in that payload that moves when the key
moves, changing the key would reach only devices whose state happened to change
for some other reason — Knox licensed on some tablets and not others, with
nothing on any page to say why.

It is truncated to 12 hex characters deliberately. It exists to answer "is this
the same key as last time?", and 48 bits answers that while identifying no
particular key: a full digest of a secret is a thing worth attacking, and a
change-detector need not be one.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

#: The settings key, defined once. The form field, the reader and the
#: invalidation hook all name this rather than the string.
LICENSE_KEY_SETTING = "knox.license_key"

#: The settings group, so the save route can recognise it without a literal.
SETTINGS_GROUP = "knox"

#: W480: the operator's on/off switch for Knox, in Admin › Samsung Knox. It
#: replaced the W278 code constant `AVAILABLE`. Off means **hide and stop**
#: (operator's choice): the console hides Knox, and devices are sent neither
#: the key nor any Samsung-only setting, so their agents release what they set.
ENABLED_SETTING = "knox.enabled"

#: W482: the key that was replaced (sealed), retired on each device once the
#: new key is in force there.
PREVIOUS_KEY_SETTING = "knox.previous_key"
#: W482: when Deactivate was pressed (ISO time); empty when not deactivating.
DEACTIVATING_SETTING = "knox.deactivating_since"
#: W482 (operator-approved): Knox switches off after this long even if some
#: device has not reported its deactivation (it deactivates when it checks in).
DEACTIVATION_GRACE = timedelta(hours=24)


def masked(key: str) -> str:
    """Samsung's own masking shape: the first two and last two groups shown."""
    groups = key.split("-")
    if len(groups) != 6:
        return ("…" + key[-5:]) if key else ""
    return "-".join("*" * len(g) if i in (2, 3) else g for i, g in enumerate(groups))


def previous_key(session: Session) -> str:
    from app.services import settings_store

    return settings_store.get_secret(session, PREVIOUS_KEY_SETTING).strip()


def set_previous_key(session: Session, key: str, *, updated_by: str | None = None) -> None:
    from app.services import settings_store

    settings_store.put_secret(session, PREVIOUS_KEY_SETTING, key.strip(), updated_by=updated_by)


def deactivating_since(session: Session) -> datetime | None:
    from app.services import settings_store

    raw = settings_store.get(session, DEACTIVATING_SETTING).strip()
    try:
        return datetime.fromisoformat(raw) if raw else None
    except ValueError:
        return None


def start_deactivation(session: Session, now: datetime, *, updated_by: str | None = None) -> None:
    from app.services import settings_store

    settings_store.put(session, DEACTIVATING_SETTING, now.isoformat(), updated_by=updated_by)


def devices_still_on_key(session: Session) -> int:
    """Devices that still report this instance's key as active."""
    from sqlalchemy import func, select

    from app.db.models import Device

    key = configured_key(session)
    if not key:
        return 0
    return session.scalar(select(func.count()).select_from(Device).where(
        Device.oem_license_status.in_(("ACTIVE", "OTHER_KEY")),
        func.upper(Device.oem_license_masked_key).like(f"%{key[-5:].upper()}"),
    )) or 0


def finish_deactivation_if_done(session: Session, now: datetime) -> bool:
    """W482: switch Knox off once no device reports the key, or after 24 hours.
    The key stays saved, so switching Knox on again needs no re-entry."""
    since = deactivating_since(session)
    if since is None:
        return False
    if devices_still_on_key(session) and now - since < DEACTIVATION_GRACE:
        return False
    from app.services import effective_policy as eff
    from app.services import settings_store

    settings_store.put(session, ENABLED_SETTING, "", updated_by="deactivation")
    settings_store.put(session, DEACTIVATING_SETTING, "", updated_by="deactivation")
    eff.invalidate_all(session)
    return True


def enabled(session: Session) -> bool:
    from app.services import settings_store

    return (settings_store.get(session, ENABLED_SETTING) or "").strip() == "true"


def without_knox_fields(policy: dict[str, Any]) -> dict[str, Any]:
    """W480: the policy with every Samsung-only SYSTEM_CONFIG field removed, for a
    box where Knox is off. The standard Android OS update schedule stays."""
    section = policy.get("SYSTEM_CONFIG")
    if not isinstance(section, dict):
        return policy
    from app.policies.form_schema import form_fields

    oem_only = {f.name for f in form_fields("SYSTEM_CONFIG") if f.oem}
    kept = {k: v for k, v in section.items() if k not in oem_only}
    return {**policy, "SYSTEM_CONFIG": kept}

# --------------------------------------------------------------------------- #
# W536: the automatic move to the shipped key when Samsung refuses the own key
# --------------------------------------------------------------------------- #

#: Samsung's answers that mean "this key will never activate for this agent":
#: not a valid key (201), bound to another package (204), another signing
#: certificate (206) or another app or device (208). ⚠️ Not the network (501,
#: 502), the rate limit (209) or the clock (205): those pass, and say nothing
#: about the key.
REFUSAL_CODES = frozenset({201, 204, 206, 208})

#: How long the operator's key must have been saved before a refusal counts.
#: ⚠️ A device's first check-in after a key change still reports what Samsung
#: said about the *previous* key; it tries the new one after that check-in.
#: Acting at once would drop a key no device had tried yet.
OWN_KEY_SETTLE = timedelta(hours=1)

#: What the automatic move did, for Admin › Samsung Knox (JSON; "" when never).
FALLBACK_SETTING = "knox.fell_back"


def fall_back_if_refused(session: Session, now: datetime) -> int | None:
    """Move to the shipped key when Samsung refuses the operator's own key.

    Only when all of these hold: Knox is on and not deactivating; a key ships;
    the operator's own key differs from it and was saved at least
    :data:`OWN_KEY_SETTLE` ago; at least one device reports **Failed** with a
    code in :data:`REFUSAL_CODES`; and **no** device is active on the own key.
    A working key is never replaced. Returns Samsung's code when it moved.
    """
    import json

    from sqlalchemy import func, select

    from app.db.models import AppSetting, Device
    from app.services import knox_shipped_key, settings_store

    if not enabled(session) or deactivating_since(session) is not None:
        return None
    shipped, own = knox_shipped_key.key(), own_key(session)
    if not shipped or not own or own == shipped:
        return None
    row = session.get(AppSetting, LICENSE_KEY_SETTING)
    if row is None or row.updated_at is None or now - row.updated_at < OWN_KEY_SETTLE:
        return None
    refused = session.execute(
        select(Device.oem_license_error_code, func.count())
        .where(Device.oem_license_status == "FAILED",
               Device.oem_license_error_code.in_(REFUSAL_CODES))
        .group_by(Device.oem_license_error_code)
        .order_by(func.count().desc())).all()
    if not refused or devices_still_on_key(session):
        return None
    code, devices = int(refused[0][0]), sum(int(n) for _, n in refused)
    if not use_shipped_key(session, updated_by="automatic"):
        return None
    settings_store.put(session, FALLBACK_SETTING, json.dumps(
        {"at": now.isoformat(), "code": code, "devices": devices}), updated_by="automatic")
    from app.services import effective_policy as eff

    eff.invalidate_all(session)
    return code


def fallback_note(session: Session) -> dict[str, Any] | None:
    """What the automatic move did, while the shipped key it chose is in use."""
    import json

    from app.services import settings_store

    if not uses_shipped_key(session):
        return None
    try:
        note = json.loads(settings_store.get(session, FALLBACK_SETTING) or "null")
        return {"at": datetime.fromisoformat(note["at"]), "code": int(note["code"]),
                "devices": int(note["devices"])}
    except (ValueError, KeyError, TypeError):
        return None


#: W537: Samsung's answers that are about the key itself (the refusals, plus
#: terminated 203, deactivated 700, expired 701, out of seats 702 and 704). The
#: remedy for these depends on whose key it is, which only the server knows.
KEY_FAULT_CODES = REFUSAL_CODES | {203, 700, 701, 702, 704}


def advice(session: Session, code: int | None) -> str:
    """W537: what an operator does about a licence failure, or "" for none.

    The agent states what Samsung said. It cannot say what to do, because it
    does not know if its key is the operator's own or the one ATLAS ships with.
    """
    from app.services import knox_shipped_key

    if code not in KEY_FAULT_CODES:
        return ""
    if key_is_shipped(session):
        return ("This ATLAS uses the Knox key that ships with it. Update ATLAS: a newer "
                "release may have a renewed key. If the newest release fails too, report "
                "it to the ATLAS project.")
    if knox_shipped_key.key():
        return ("This ATLAS uses a Knox key of your own. Check the key with Samsung, or "
                "select Use the ATLAS key in Admin › Samsung Knox.")
    return "Check the key with Samsung, then enter a valid key in Admin › Samsung Knox."


#: Where the marker sits in the effective-policy payload.
#:
#: ⚠️ Deliberately not under `values`. `values` is resolved policy, rendered with
#: provenance on the device page and diffed by `preview`; a fleet-wide admin
#: setting is none of those things, and a row in that table with no policy behind
#: it reads as a resolver bug.
PAYLOAD_KEY = "oem_licensing"

#: Where the key itself sits in the signed bundle the device receives.
#:
#: ⚠️ **Neither name says "knox", and that is enforced rather than tasteful.**
#: The agent reads this in `Reconciler`, which is in `main` and therefore
#: compiled into the AOSP artifact — and `verifyAospHasNoKnox` fails a build
#: whose dex mentions Knox at all. A field called `knox_license_key` would put
#: the word there, for a wire name that was never Samsung-specific to begin
#: with. Same lesson as `OemLicenseState`, which was `KnoxLicenseState` for an
#: hour (W226).
BUNDLE_KEY = "oem"

#: The field inside that block.
LICENSE_KEY_FIELD = "license_key"


def own_key(session: Session) -> str:
    """The key the operator entered in Admin › Samsung Knox, or `""`.

    Read through `settings_store` rather than `AppSetting` directly, because
    the stored value is sealed and `group_values` is what unseals it.
    """
    from app.services import settings_store

    values = settings_store.group_values(session, SETTINGS_GROUP)
    return (values.get(LICENSE_KEY_SETTING) or "").strip()


def configured_key(session: Session) -> str:
    """The licence key in force, in plaintext, or `""` when there is none.

    W536: the operator's own key when they entered one, else the key that
    ships with ATLAS (`knox_shipped_key`).

    ⚠️ **Only ever for the outgoing bundle.** Every other caller wants
    [`marker`].
    """
    from app.services import knox_shipped_key

    return own_key(session) or knox_shipped_key.key()


def uses_shipped_key(session: Session) -> bool:
    """W536: no key of the operator's own, so the shipped key is in force."""
    from app.services import knox_shipped_key

    return bool(knox_shipped_key.key()) and not own_key(session)


def key_is_shipped(session: Session) -> bool:
    """The key in force is the one that ships with ATLAS.

    ⚠️ Not the same as [`uses_shipped_key`]: an operator may have saved that
    same key as their own (an instance set up before a key shipped). It is still
    the shipped key, with the shipped key's known expiry date, so the status and
    its expiry warning must treat it as such.
    """
    from app.services import knox_shipped_key

    shipped = knox_shipped_key.key()
    return bool(shipped) and configured_key(session) == shipped


def use_shipped_key(session: Session, *, updated_by: str | None = None) -> bool:
    """W536: drop the operator's own key, so the shipped key takes over.

    The dropped key becomes the previous key, so each device retires it once
    the shipped key is in force there (W482's path). False when there is no
    shipped key or no own key to drop.
    """
    from app.services import knox_shipped_key, settings_store

    shipped, own = knox_shipped_key.key(), own_key(session)
    if not shipped or not own:
        return False
    settings_store.put(session, LICENSE_KEY_SETTING, "", updated_by=updated_by)
    if own != shipped:
        set_previous_key(session, own, updated_by=updated_by)
    return True


def fingerprint(key: str) -> str:
    """A short, stable token that changes when, and only when, the key changes."""
    if not key:
        return ""
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]


def unset_marker() -> dict[str, Any]:
    """What [`marker`] returns when no key is set.

    Named, because `refresh` needs it as the baseline for a cache row written
    before this feature existed. ⚠️ Defaulting that lookup to `{}` instead
    would make every such row differ from the marker computed for a fleet with
    no Knox key at all — bumping `state_version` for every enrolled device on
    the release that added this, and resending a bundle to all of them to say
    nothing.

    A fresh dict each call rather than a module constant: a shared mutable
    default is the oldest trap in the language, and this one would be handed to
    a comparison that a caller could poison.
    """
    return {"knox": {"configured": False, "fingerprint": ""}}


def marker(session: Session) -> dict[str, Any]:
    """What the cached payload records about the licence. Never the key.

    Always returns a block, including when no key is set: `configured: False` is
    a fact the device page can render and, more importantly, one the cache
    comparison can notice changing. Omitting the block when unset would make
    "cleared the key" indistinguishable from "an older payload that predates this
    feature", and a cleared key would not reach the fleet.
    """
    # W480: off is its own marker, so switching Knox off or on reaches every
    # device (their policy changes: no key, no Samsung-only settings).
    if not enabled(session):
        return {"knox": {"configured": False, "fingerprint": "", "enabled": False}}
    key = configured_key(session)
    if not key:
        return unset_marker()
    block: dict[str, Any] = {"configured": True, "fingerprint": fingerprint(key)}
    # W482: extra keys only when in use, so a box not using them keeps its
    # markers unchanged (no fleet-wide resend on this release).
    if deactivating_since(session) is not None:
        block["deactivating"] = True
    previous = previous_key(session)
    if previous:
        block["retire"] = fingerprint(previous)
    return {"knox": block}


def bundle_block(session: Session) -> dict[str, Any] | None:
    """The key as the device receives it, or None when there is nothing to send.

    ⚠️ **Plaintext, and there is no alternative shape.** Samsung's
    `activateLicense(String, LicenseResultCallback)` takes the key itself. What
    protects it in flight is what protects every other policy value: mTLS, and an
    Ed25519 signature over the document. That is the same protection the
    enrolment secret and the Wi-Fi password in a QR already rely on.

    ⚠️ **Nothing is sent when no key is set**, rather than an empty string. The
    agent treats absent as "no licence configured" and reports `NOT_LICENSED`,
    which is a state; an empty key sent to Knox would spend an attempt from the
    rate limit error 209 enforces to be told what we already knew.
    """
    if not enabled(session):
        return None
    key = configured_key(session)
    if not key:
        return None
    previous = previous_key(session)
    # W482: Deactivate — every remembered key is deactivated, none activated.
    if deactivating_since(session) is not None:
        return {"deactivate_keys": [k for k in (key, previous) if k]}
    block: dict[str, Any] = {LICENSE_KEY_FIELD: key}
    # W482: renewal — the replaced key is retired once the new one is in force.
    if previous and previous != key:
        block["retire_keys"] = [previous]
    return block


# --------------------------------------------------------------------------- #
# What the console shows
# --------------------------------------------------------------------------- #

#: A short label per status the agent can report.
#:
#: ⚠️ Keyed on `OemLicenseState.Status` in the agent, and the two have to
#: agree. `tests/test_knox_license.py` reads the Kotlin enum and asserts that
#: every member is here — a status added on the device and forgotten here would
#: otherwise reach an operator as a raw `NOT_LICENSED`-shaped word.
STATUS_LABELS: dict[str, str] = {
    "NOT_APPLICABLE": "Not applicable",
    "NOT_LICENSED": "Not licensed",
    "ACTIVATING": "Activating…",
    "ACTIVE": "Active",
    "FAILED": "Failed",
    "LAPSED": "Lapsed",
    #: W475: licensed, but not on this instance's key; the agent is moving it.
    "OTHER_KEY": "Active on another key",
}

#: Statuses that should read as a problem an operator can act on.
#:
#: ⚠️ `NOT_LICENSED` is **not** one of them. On a fleet with no Knox key
#: configured that is every Samsung tablet, and colouring all of them red would
#: train an operator to ignore the column before it ever says anything true.
PROBLEM_STATUSES = frozenset({"FAILED", "LAPSED", "OTHER_KEY"})


def status_label(status: str | None) -> str:
    """A human label, falling back to whatever the device actually said.

    ⚠️ **An unrecognised status is shown verbatim, not as "Unknown".** This
    is what a newer agent reporting a status this server has not learned looks
    like, and the raw word is the one thing that lets an operator search for it.
    """
    if not status:
        return "Not reported"
    return STATUS_LABELS.get(status, status)


def is_problem(status: str | None) -> bool:
    return status in PROBLEM_STATUSES
