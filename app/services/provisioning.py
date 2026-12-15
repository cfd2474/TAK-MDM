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

"""Provisioning payload generation.

Two ways onto a device, both carrying the same thing — a server URL and an
enrollment token — into the agent's admin extras bundle:

* **QR provisioning**, scanned from the setup wizard after tapping the welcome
  screen six times. Works on any device, needs no Samsung account.
* **Knox Mobile Enrollment**, which auto-enrolls on first boot and survives a
  factory reset. Gated on the pending Knox partner account (R3).

Both are pure functions of settings plus a token secret, so they are trivially
testable and carry no database dependency.
"""

from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.artifacts.apk import component_class
from app.config import Settings

# Android's documented provisioning extras. Names are load-bearing — the setup
# wizard silently ignores keys it does not recognise.
_COMPONENT = "android.app.extra.PROVISIONING_DEVICE_ADMIN_COMPONENT_NAME"
_CHECKSUM = "android.app.extra.PROVISIONING_DEVICE_ADMIN_SIGNATURE_CHECKSUM"
_DOWNLOAD = "android.app.extra.PROVISIONING_DEVICE_ADMIN_PACKAGE_DOWNLOAD_LOCATION"
_EXTRAS = "android.app.extra.PROVISIONING_ADMIN_EXTRAS_BUNDLE"
_SKIP_ENCRYPTION = "android.app.extra.PROVISIONING_SKIP_ENCRYPTION"
_LEAVE_SYSTEM_APPS = "android.app.extra.PROVISIONING_LEAVE_ALL_SYSTEM_APPS_ENABLED"
_WIFI_SSID = "android.app.extra.PROVISIONING_WIFI_SSID"
_WIFI_PASSWORD = "android.app.extra.PROVISIONING_WIFI_PASSWORD"
_WIFI_SECURITY = "android.app.extra.PROVISIONING_WIFI_SECURITY_TYPE"


class ProvisioningError(ValueError):
    """Raised when settings cannot produce a usable provisioning payload."""


#: W432: the key every desired-state bundle is signed with, so the agent can
#: refuse an enrollment answer carrying any other.
EXTRA_BUNDLE_KEY = "bundle_signing_public_key"


def admin_extras(settings: Settings, secret: str, *, bundle_key: str) -> dict[str, str]:
    """What the agent receives on first run to find and authenticate to the server.

    ⚠️ **`bundle_key` is required, and that is the point (W432).** Behind a
    public certificate the agent trusts the phone's system store, so the
    enrollment answer, which is where the agent learns the bundle key, could
    come from anyone holding a certificate from a CA the phone still trusts.
    The QR and the KME profile are the operator's own channel. Carried here,
    the key lets the agent refuse an answer naming a different one. A caller
    that could forget it would ship QRs that pin nothing, silently.
    """
    extras = {
        "server_url": settings.server_url,
        "enrollment_token": secret,
        EXTRA_BUNDLE_KEY: bundle_key,
    }

    # With a self-signed development server the agent has no way to trust the TLS
    # certificate, and provisioning happens long before it could be told separately.
    # A publicly-issued certificate needs none of this.
    #
    # ⚠️ **An explicit `False` wins over the file being there** (W143). Behind a
    # proxy holding a publicly-issued certificate — an InfraTAK module behind
    # Caddy — pinning this deployment's own CA makes every device fail the
    # handshake during provisioning, with nothing on the tablet to explain why.
    # `pki/server.crt` may still exist from the init step, so its presence cannot
    # be the whole answer.
    if settings.include_server_ca is False:
        return extras

    tls_cert = Path(settings.pki_dir) / "server.crt"
    if tls_cert.exists():
        extras["server_ca_pem"] = tls_cert.read_text()
    elif settings.include_server_ca is True:
        raise ProvisioningError(
            "include_server_ca is set, but no server certificate exists at "
            f"{tls_cert}. Devices would be provisioned with nothing to trust."
        )

    return extras


def resolve_signature_checksum(
    settings: Settings, uploaded_checksum: str | None
) -> str:
    """The base64url SHA-256 Android checks the downloaded agent APK against.

    ⚠️ **The uploaded build wins.** Android verifies the APK it downloads from
    this server, so the signing certificate of *that file* is the only answer
    that can be right; a configured value is a claim about it. Deriving it also
    closes a trap the platform reference calls out by name — the debug and
    release keystores have different checksums, and pasting the wrong one
    produces a QR that fails on-device with nothing to explain it.

    A configured value that *disagrees* with the uploaded build is refused
    rather than silently overridden. One of the two is wrong, and guessing which
    would either break provisioning or quietly ignore what an operator set on
    purpose.
    """
    configured = settings.agent_signature_checksum

    if uploaded_checksum and configured and uploaded_checksum != configured:
        raise ProvisioningError(
            f"the uploaded agent build is signed with a different key than "
            f"agent_signature_checksum names: the APK this server serves has "
            f"{uploaded_checksum!r}, the setting says {configured!r}. Android would "
            f"reject the install. Upload the build that matches the setting, or "
            f"clear TAKMDM_AGENT_SIGNATURE_CHECKSUM and let the uploaded build "
            f"speak for itself."
        )

    checksum = uploaded_checksum or configured
    if not checksum:
        # Android refuses to provision without this, and the failure on-device is
        # opaque. Better to fail here, where the cause is obvious.
        raise ProvisioningError(
            "no agent signature checksum available; Android will reject provisioning "
            "without the base64url SHA-256 of the agent signing certificate. Upload a "
            "build of the agent app and this is taken from it automatically, or set "
            "TAKMDM_AGENT_SIGNATURE_CHECKSUM."
        )
    return checksum


def describe_signature_checksum(settings: Settings, uploaded_checksum: str | None) -> str:
    """The checksum QR codes use, as the Admin › Environment tab shows it.

    ⚠️ **Not the raw variable** (operator, 2026-10-15: "(unset)" "looks like
    something missing"). Unset is the normal state: the uploaded agent build
    supplies it (`resolve_signature_checksum`). Only the cases where a QR
    cannot be made read as a problem.
    """
    configured = settings.agent_signature_checksum
    if configured and uploaded_checksum and configured != uploaded_checksum:
        return (f"{configured} (set, but the agent build is signed with "
                f"{uploaded_checksum}: QR codes are refused until they match)")
    if configured:
        return f"{configured} (set)"
    if uploaded_checksum:
        return f"{uploaded_checksum} (from the agent build; not set, as normal)"
    return "not available: upload the agent build, or QR codes cannot be made"


def qr_payload(
    settings: Settings,
    secret: str,
    *,
    wifi_ssid: str | None = None,
    wifi_password: str | None = None,
    wifi_security: str = "WPA",
    leave_system_apps_enabled: bool = True,
    declared_receivers: tuple[str, ...] | None = None,
    uploaded_checksum: str | None = None,
    bundle_key: str,
) -> dict[str, Any]:
    """The JSON encoded into a Device Owner provisioning QR code.

    ``declared_receivers`` are the receivers the uploaded agent APK actually
    contains. When supplied, the configured admin component is checked against
    them: naming a class the APK does not have produces only "something went
    wrong" on the tablet, after a download, an install, and a factory reset.
    """
    if declared_receivers:
        wanted = component_class(settings.agent_admin_receiver)
        if wanted not in declared_receivers:
            raise ProvisioningError(
                f"the agent APK declares no receiver named {wanted!r} "
                f"(configured as {settings.agent_admin_receiver!r}). Remember that a "
                f"leading dot expands against the package root. Declared receivers: "
                f"{', '.join(r for r in declared_receivers if r.startswith(settings.agent_package_name))}"
            )

    checksum = resolve_signature_checksum(settings, uploaded_checksum)

    payload: dict[str, Any] = {
        _COMPONENT: settings.agent_admin_receiver,
        _CHECKSUM: checksum,
        _DOWNLOAD: settings.agent_apk_url,
        _EXTRAS: admin_extras(settings, secret, bundle_key=bundle_key),
        _SKIP_ENCRYPTION: False,
        _LEAVE_SYSTEM_APPS: leave_system_apps_enabled,
    }

    if wifi_ssid:
        payload[_WIFI_SSID] = wifi_ssid
        payload[_WIFI_SECURITY] = wifi_security
        if wifi_password:
            payload[_WIFI_PASSWORD] = wifi_password

    return payload


@dataclass(frozen=True)
class AdbCommands:
    """W552 (#27): enroll a bench device over USB, with what the QR carries."""

    #: Fetch the agent from this server; None when its address cannot go on a
    #: command line unquoted (then the page shows the address as text only).
    download: str | None
    #: SHA-256 of the APK this server serves now. ⚠️ `adb install` checks no
    #: signing certificate, unlike a QR, so this is the only thing that tells
    #: the operator the file is ours before it becomes Device Owner and gets
    #: the secret. None when the server holds no agent build.
    apk_sha256: str | None
    install: str
    set_owner: str
    enroll: str


#: The agent's adb entry point (`admin/AdbEnrollmentProvider`, agent 0.142.0+).
ADB_ENROLL_URI = "content://com.taksolutions.atlasmdm.enroll"


#: An APK address that needs no quoting in cmd, PowerShell, bash or zsh.
_PLAIN_URL = re.compile(r"https?://[A-Za-z0-9.-]+(?::[0-9]{1,5})?(?:/[A-Za-z0-9._~/-]*)?")


def adb_commands(payload: dict[str, Any], apk_sha256: str | None = None) -> AdbCommands:
    """The adb lines for a QR payload, carrying the same secret as the QR.

    The admin extras travel as one base64url argument: only `A-Z a-z 0-9 - _`,
    so the line survives Windows, PowerShell and the device shell without any
    quoting, CA certificate and all (a PEM through two shells is how a command
    like this breaks).
    """
    extras = payload[_EXTRAS]
    encoded = base64.urlsafe_b64encode(
        json.dumps(extras, separators=(",", ":")).encode("utf-8")
    ).decode("ascii").rstrip("=")
    component = payload[_COMPONENT]
    if not re.fullmatch(r"[A-Za-z0-9_.]+/[A-Za-z0-9_.]+", component):
        raise ProvisioningError(f"the agent admin component {component!r} cannot go on an adb line")
    url = payload.get(_DOWNLOAD)
    download = (
        f"curl -fLo atlas-agent.apk {url}"
        if isinstance(url, str) and _PLAIN_URL.fullmatch(url)
        else None
    )
    sha = apk_sha256.lower() if apk_sha256 and re.fullmatch(r"[0-9A-Fa-f]{64}", apk_sha256) else None
    return AdbCommands(
        download=download,
        apk_sha256=sha,
        install="adb install -r atlas-agent.apk",
        set_owner=f"adb shell dpm set-device-owner {component}",
        enroll=f"adb shell content call --uri {ADB_ENROLL_URI} --method enroll --arg {encoded}",
    )


def kme_payload(settings: Settings, secret: str, *, bundle_key: str) -> dict[str, Any]:
    """Values for a Knox Mobile Enrollment MDM profile.

    The profile itself is created in Samsung's KME console, not here — this supplies
    the three fields that console asks for, so they are never hand-transcribed.
    """
    return {
        "mdm_package_name": settings.agent_package_name,
        "mdm_apk_url": settings.agent_apk_url,
        # KME passes this through to the agent verbatim as its custom JSON payload.
        "custom_json_data": admin_extras(settings, secret, bundle_key=bundle_key),
    }
