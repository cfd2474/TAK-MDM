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

"""ATLAS's client for EUD Remote Assist on the same InfraTAK box (W551, #10).

Remote Assist has no access list of its own: any portal admin reaches every
device. Only ATLAS knows an administrator's scope, so ATLAS is the gate. It
checks the scope, then asks Remote Assist for a short-lived pass for **one**
device; the browser opens Remote Assist's viewer with it.

This module is only the conversation with Remote Assist. Who may ask, and for
which device, is decided by the caller before anything here runs.

The interface was agreed with the Remote Assist session (its T1, 2026-12-10):

- ``Authorization: Bearer <tenant secret>``. The secret names this ATLAS
  deployment as a tenant; Remote Assist answers only about devices enrolled
  with that tenant's token, and another tenant's device looks exactly like a
  missing one.
- ``POST /api/s2s/v1/enrollment-token`` → this tenant's MDM enrollment token.
- ``GET  /api/s2s/v1/devices/{atlas_device_id}`` → status, or 404.
- ``POST /api/s2s/v1/sessions`` → ``viewer_url`` with a single-use pass in its
  fragment, or 404 / 409 ``device_offline``.

⚠️ **Redirects are refused, not followed**: the request carries the secret,
and a redirect could carry it to another host.

⚠️ **The secret is never logged and never put into an error.** Errors carry
the status and Remote Assist's error code only.

⚠️ **The viewer URL must be on the configured host.** ATLAS sends the
administrator's browser there, so a misconfigured or compromised answer must
not be able to send them anywhere else.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol
from urllib.parse import quote, urlsplit

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)

TIMEOUT = 10.0
#: Remote Assist's own limit on the administrator fields (its T1/T2 interface).
ADMIN_FIELD_MAX = 200
#: Its limit on `atlas_device_id`.
DEVICE_ID_MAX = 200
#: What an error code from Remote Assist may look like.
_CODE = re.compile(r"[a-z_]{1,40}")


class RemoteAssistError(Exception):
    """Remote Assist could not do what was asked, in words for the operator.

    ``code`` is a short stable reason for callers and tests: ``off``,
    ``unreachable``, ``refused``, ``link_off``, ``not_enrolled``, ``offline``,
    ``busy``, ``bad_answer`` or ``failed``.
    """

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class DeviceStatus:
    """What Remote Assist knows about one of this tenant's devices."""

    online: bool
    app_version: str | None
    last_seen_at: datetime | None
    session_active: bool


@dataclass(frozen=True)
class AssistSession:
    """A pass for one device. ``viewer_url`` opens Remote Assist's viewer."""

    viewer_url: str
    expires_at: datetime | None
    session_id: str


class RemoteAssist(Protocol):
    """What the rest of ATLAS may ask of Remote Assist."""

    @property
    def configured(self) -> bool: ...

    @property
    def viewer_origin(self) -> str | None:
        """Where the viewer opens (scheme://host[:port]), or None when off."""
        ...

    def enrollment_token(self) -> str: ...

    def device_status(self, atlas_device_id: str) -> DeviceStatus | None: ...

    def start_session(
        self, atlas_device_id: str, *, admin_id: str, admin_name: str
    ) -> AssistSession: ...


def _parse_time(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _error_code(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return ""
    code = body.get("error") if isinstance(body, dict) else None
    # Only a short code word is kept: it goes into errors and the log, so free
    # text from the answer must not.
    return code if isinstance(code, str) and _CODE.fullmatch(code) else ""


@dataclass
class RemoteAssistClient:
    """`RemoteAssist` over Remote Assist's server-to-server API."""

    settings: Settings
    #: Tests pass an `httpx.MockTransport`; production uses the network.
    transport: httpx.BaseTransport | None = field(default=None)

    @property
    def base_url(self) -> str:
        return (self.settings.remote_assist_url or "").strip().rstrip("/")

    @property
    def configured(self) -> bool:
        return bool(self.base_url and (self.settings.remote_assist_secret or "").strip())

    @property
    def viewer_origin(self) -> str | None:
        """The viewer is on our host (`_on_our_host`), so its origin is ours."""
        if not self.configured:
            return None
        parts = urlsplit(self.base_url)
        if not parts.hostname:
            return None
        port = f":{parts.port}" if parts.port else ""
        return f"{parts.scheme}://{parts.hostname}{port}"

    # -- the three calls ---------------------------------------------------

    def enrollment_token(self) -> str:
        body = self._json(self._send("POST", "/api/s2s/v1/enrollment-token"))
        token = body.get("token")
        if not isinstance(token, str) or not token:
            raise RemoteAssistError("bad_answer", "Remote Assist sent no enrollment token.")
        return token

    def device_status(self, atlas_device_id: str) -> DeviceStatus | None:
        response = self._send("GET", f"/api/s2s/v1/devices/{self._device_path(atlas_device_id)}",
                              allow={404: "device_not_found"})
        if response.status_code == 404:
            return None
        body = self._json(response)
        return DeviceStatus(
            online=bool(body.get("online")),
            app_version=body.get("app_version") if isinstance(body.get("app_version"), str) else None,
            last_seen_at=_parse_time(body.get("last_seen_at")),
            session_active=bool(body.get("remote_session_active")),
        )

    def start_session(
        self, atlas_device_id: str, *, admin_id: str, admin_name: str
    ) -> AssistSession:
        admin_id = (admin_id or "").strip()[:ADMIN_FIELD_MAX]
        admin_name = (admin_name or "").strip()[:ADMIN_FIELD_MAX] or admin_id
        if not admin_id:
            raise RemoteAssistError("failed", "A remote assist session needs a named administrator.")
        self._device_path(atlas_device_id)  # same validation as the other calls
        response = self._send(
            "POST", "/api/s2s/v1/sessions",
            json={"atlas_device_id": atlas_device_id,
                  "admin": {"id": admin_id, "name": admin_name}},
            allow={404: "device_not_found"},
        )
        if response.status_code == 404:
            raise RemoteAssistError(
                "not_enrolled",
                "This device is not enrolled in Remote Assist for this ATLAS. "
                "Add the Remote Assist app to its policy and let it register.")
        body = self._json(response)
        viewer_url = body.get("viewer_url")
        if not isinstance(viewer_url, str) or not self._on_our_host(viewer_url):
            logger.warning("Remote Assist answered a viewer URL that is not on %s; not used",
                           urlsplit(self.base_url).hostname)
            raise RemoteAssistError(
                "bad_answer",
                "Remote Assist answered with a viewer address on another host, "
                "so ATLAS did not open it. Check TAKMDM_REMOTE_ASSIST_URL.")
        return AssistSession(
            viewer_url=viewer_url,
            expires_at=_parse_time(body.get("expires_at")),
            session_id=str(body.get("session_id") or ""),
        )

    # -- plumbing ----------------------------------------------------------

    @staticmethod
    def _device_path(atlas_device_id: str) -> str:
        value = (atlas_device_id or "").strip()
        if not value or len(value) > DEVICE_ID_MAX:
            raise RemoteAssistError("failed", "The device has no usable ATLAS identifier.")
        return quote(value, safe="")

    def _on_our_host(self, url: str) -> bool:
        ours, theirs = urlsplit(self.base_url), urlsplit(url)
        return (
            theirs.scheme == ours.scheme
            and (theirs.hostname or "").lower() == (ours.hostname or "").lower()
            and theirs.port == ours.port
        )

    def _send(self, method: str, path: str, *, json: dict | None = None,
              allow: dict[int, str] | None = None) -> httpx.Response:
        if not self.configured:
            raise RemoteAssistError(
                "off", "Remote Assist is not connected to this ATLAS "
                       "(TAKMDM_REMOTE_ASSIST_URL or TAKMDM_REMOTE_ASSIST_SECRET is blank).")
        secret = self.settings.remote_assist_secret.strip()
        try:
            with httpx.Client(
                transport=self.transport, timeout=TIMEOUT, follow_redirects=False
            ) as client:
                response = client.request(
                    method, f"{self.base_url}{path}", json=json,
                    headers={"Authorization": f"Bearer {secret}",
                             "Accept": "application/json"},
                )
        except httpx.HTTPError as exc:
            # ⚠️ The exception's type, never the request: the request has the secret.
            logger.warning("Remote Assist unreachable at %s: %s",
                           urlsplit(self.base_url).hostname, type(exc).__name__)
            raise RemoteAssistError(
                "unreachable", f"Remote Assist could not be reached ({type(exc).__name__}).") from None

        status = response.status_code
        if 200 <= status < 300:
            return response
        code = _error_code(response)
        if allow and allow.get(status) == code:
            return response
        # The endpoint name only: a device path carries the device's identifier.
        logger.warning("Remote Assist answered %s %s to %s %s", status, code or "-", method,
                       path.split("/")[4])
        raise self._error_for(response, status, code)

    @staticmethod
    def _error_for(response: httpx.Response, status: int, code: str) -> RemoteAssistError:
        if response.is_redirect:
            return RemoteAssistError(
                "bad_answer", "Remote Assist answered with a redirect, which is not followed "
                              "because the request carries a secret. Check TAKMDM_REMOTE_ASSIST_URL.")
        if status == 401:
            return RemoteAssistError(
                "refused", "Remote Assist refused this ATLAS's secret. "
                           "InfraTAK must give both the same tenant secret.")
        if status == 404 and code == "not_found":
            return RemoteAssistError(
                "link_off", "Remote Assist has the ATLAS link turned off (no ATLAS tenants are set there).")
        if status == 409 and code == "device_offline":
            return RemoteAssistError(
                "offline", "The device is not connected to Remote Assist right now. "
                           "Try again when it is online.")
        if status == 429:
            return RemoteAssistError("busy", "Remote Assist is limiting requests. Try again in a minute.")
        return RemoteAssistError("failed", f"Remote Assist answered {status}{' ' + code if code else ''}.")

    @staticmethod
    def _json(response: httpx.Response) -> dict:
        try:
            body = response.json()
        except ValueError:
            body = None
        if not isinstance(body, dict):
            raise RemoteAssistError("bad_answer", "Remote Assist's answer was not the expected JSON.")
        return body


# -- what policies get: ${remote_assist.*} (W551 C3) ------------------------

#: The Remote Assist app's package, for the editor's ready-made settings.
APP_PACKAGE = "com.cfd2474.eudremoteassist"
#: InfraTAK's device port for Remote Assist (its Caddy `:8448` site).
DEVICE_PORT = 8448
#: Where the copies live (`AppSetting`). The token is sealed by the vault.
TOKEN_SETTING = "remote_assist_enrollment_token"
DEVICE_URL_SETTING = "remote_assist_device_url"


def device_url_for(settings: Settings) -> str | None:
    """Where the Remote Assist app connects: the override, else the portal's
    host on InfraTAK's device port. None while Remote Assist is not set."""
    override = (settings.remote_assist_device_url or "").strip().rstrip("/")
    if override:
        return override
    base = urlsplit((settings.remote_assist_url or "").strip())
    if not base.hostname:
        return None
    return f"https://{base.hostname}:{DEVICE_PORT}"


def variable_values(session) -> dict[str, str | None]:
    """`${remote_assist.*}` for every device, from the database only.

    ⚠️ Never asks Remote Assist: this runs while a device checks in, and a
    slow Remote Assist must not slow every check-in. [refresh] keeps the copy.
    """
    from app.services import settings_store

    return {
        "remote_assist.enrollment_token": settings_store.get_secret(session, TOKEN_SETTING) or None,
        "remote_assist.device_url": settings_store.get(session, DEVICE_URL_SETTING) or None,
    }


def refresh(session, client: RemoteAssist, settings: Settings) -> bool:
    """Bring the copies up to date. True when they changed.

    Off (not configured): both are cleared, so a policy that uses them leaves
    those settings out. Remote Assist unreachable: the copies are kept, so a
    short outage changes nothing on the devices.

    On a change, every device's policy is recomputed; only devices whose
    result really moved get a new version (`effective_policy.invalidate_all`).
    """
    from app.services import effective_policy, settings_store

    if client.configured:
        try:
            token = client.enrollment_token()
        except RemoteAssistError as error:
            logger.warning("Remote Assist enrollment token not refreshed: %s", error.code)
            return False
        url = device_url_for(settings) or ""
    else:
        token, url = "", ""

    if ((settings_store.get_secret(session, TOKEN_SETTING) or "") == token
            and (settings_store.get(session, DEVICE_URL_SETTING) or "") == url):
        return False
    settings_store.put_secret(session, TOKEN_SETTING, token, updated_by="remote-assist")
    settings_store.put(session, DEVICE_URL_SETTING, url, updated_by="remote-assist")
    effective_policy.invalidate_all(session)
    logger.info("Remote Assist values for policies %s", "updated" if token else "cleared")
    return True


def suggested_config(package_name: str, declared_keys: set[str]) -> dict[str, str]:
    """Ready-made settings for the Remote Assist app, for the keys its build declares."""
    if package_name != APP_PACKAGE:
        return {}
    wanted = {
        "tracking_server_url": "${remote_assist.device_url}",
        "enrollment_token": "${remote_assist.enrollment_token}",
        "atlas_device_id": "${device.id}",
    }
    return {key: value for key, value in wanted.items() if key in declared_keys}


def remote_assist_for(settings: Settings) -> RemoteAssist:
    """The Remote Assist this deployment talks to (off when not configured)."""
    return RemoteAssistClient(settings)
