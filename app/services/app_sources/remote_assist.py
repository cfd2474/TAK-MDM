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

"""The EUD Remote Assist server as the source of its own app (W555).

Operator: *"it can import the APK directly across when a policy is added,
since it requires a client app. The eud remote server is also where app
updates are hosted."*

The Remote Assist portal hosts the one build of its app it wants devices to
run, unauthenticated (its ``routes/appDownload.ts``):

- ``GET /api/v1/app/latest`` → ``{versionCode, versionName, url, sha256,
  size}``, or 404 when it has no build.
- ``GET /api/v1/app/apk`` → the file, with ``X-Content-SHA256``.

⚠️ **Where it is reachable.** InfraTAK's Caddy answers ``/api/v1/*`` with 404
on the portal's admin site (443) and passes it only on the device port
(``:8448``). So the device address is tried first and the admin address second
(a portal with no Caddy in front, as in a local stack, serves both).

⚠️ **The download comes from the address that answered, never from the
``url`` in the answer.** Both addresses are the operator's configuration; an
answer naming a third host is not followed anywhere.

⚠️ **The file must be what the answer promised**: its SHA-256, its size, the
Remote Assist package, and the versionCode offered. Anything else is refused
before the library sees it.

⚠️ **And it must be signed by the Remote Assist release certificate**
(`RELEASE_SIGNER`), the first import included. Without the pin the first
build was trusted on first use: whoever answered at the configured address
chose the signer every later build had to match. The owner gave the public
certificate digest (2026-12-10, via the EUD Remote Assist session); it was
checked here with apksigner on the released 3.5.1. Android requires one key
for in-place updates, so it does not change between releases.
"""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import httpx

from app.config import Settings
from app.services.app_sources.base import (
    Downloaded,
    Progress,
    SourceApp,
    SourceError,
    SourceVersion,
)

logger = logging.getLogger(__name__)

#: The Remote Assist app. Kept equal to `remote_assist.APP_PACKAGE` by a test.
APP_PACKAGE = "com.cfd2474.eudremoteassist"
#: SHA-256 of the Remote Assist release signing certificate (public; RSA 2048,
#: one signer, v2). Public key SHA-256, for reference:
#: 9290389ea81df1c0a50771853915f89c22a4945b830d1ae5fb6354f328c9bfae.
RELEASE_SIGNER = "2094bccc054c681f46d8c812378c07657cf339dd7d4e80b546026b77aff2c644"
LATEST_PATH = "/api/v1/app/latest"
APK_PATH = "/api/v1/app/apk"
#: A bound on what is read when the answer states no size. The app is ~20 MB.
MAX_BYTES = 200 * 1024 * 1024
_TIMEOUT = httpx.Timeout(120.0, connect=10.0)
_SHA256 = re.compile(r"[0-9a-f]{64}")


def bases_for(settings: Settings) -> tuple[str, ...]:
    """Where to ask, in order: the device address, then the admin address.

    Empty when Remote Assist is not set on this ATLAS.
    """
    # Imported here: `remote_assist` is the s2s client module, which does not
    # need to know about app sources.
    from app.services.remote_assist import device_url_for

    out: list[str] = []
    for candidate in (device_url_for(settings), settings.remote_assist_url):
        base = (candidate or "").strip().rstrip("/")
        parts = urlsplit(base)
        if parts.scheme in ("http", "https") and parts.hostname and base not in out:
            out.append(base)
    return tuple(out)


@dataclass
class RemoteAssistAppSource:
    """`AppSource` for the Remote Assist app, from the Remote Assist server."""

    bases: tuple[str, ...]
    #: Tests pass an `httpx.MockTransport`; production uses the network.
    transport: httpx.BaseTransport | None = field(default=None)
    #: The only signing certificate accepted. Tests pass their own.
    signer_sha256: str = RELEASE_SIGNER

    name: str = "remote-assist"
    label: str = "EUD Remote Assist"

    @classmethod
    def from_settings(cls, settings: Settings, **kwargs) -> "RemoteAssistAppSource":
        return cls(bases=bases_for(settings), **kwargs)

    @property
    def configured(self) -> bool:
        return bool(self.bases)

    # -- AppSource ---------------------------------------------------------

    def search(self, query: str, *, limit: int = 25) -> list[SourceApp]:
        needle = (query or "").strip().lower()
        if limit < 1 or (needle and needle not in f"{APP_PACKAGE} eud remote assist"):
            return []
        return [SourceApp(package_name=APP_PACKAGE, name="EUD Remote Assist",
                          source=self.name)]

    def versions(self, package_name: str, *, limit: int = 25) -> list[SourceVersion]:
        if package_name != APP_PACKAGE or limit < 1:
            return []
        latest = self.latest()
        return [latest] if latest is not None else []

    def latest(self) -> SourceVersion | None:
        """The build the server offers, or None when it has none.

        Raises `SourceError` when it cannot be asked at all.
        """
        if not self.bases:
            raise SourceError("Remote Assist is not set on this ATLAS "
                              "(TAKMDM_REMOTE_ASSIST_URL is blank).")
        failures: list[str] = []
        none_found = False
        for base in self.bases:
            try:
                with self._client() as client:
                    response = client.get(f"{base}{LATEST_PATH}",
                                          headers={"Accept": "application/json"})
            except httpx.HTTPError as exc:
                failures.append(f"{urlsplit(base).netloc}: {type(exc).__name__}")
                continue
            if response.status_code == 404 and _says_no_build(response):
                none_found = True
                continue
            if response.status_code != 200:
                failures.append(f"{urlsplit(base).netloc}: {response.status_code}")
                continue
            return self._offer(base, response)
        if none_found:
            return None
        raise SourceError("The Remote Assist server could not be asked for its app "
                          f"({'; '.join(failures)}).")

    def download(self, version: SourceVersion, progress: Progress | None = None) -> Downloaded:
        if version.package_name != APP_PACKAGE or version.source != self.name:
            raise SourceError("Only the Remote Assist app comes from this source.")
        if not version.sha256 or version.download_url not in {f"{b}{APK_PATH}" for b in self.bases}:
            # Only offers this source made itself get here: one it did not make
            # could name any address.
            raise SourceError("This build was not offered by the configured Remote Assist "
                              "server. Nothing was imported.")
        limit = version.size or MAX_BYTES
        hasher = hashlib.sha256()
        chunks: list[bytes] = []
        written = 0
        try:
            with self._client() as client, client.stream("GET", version.download_url) as response:
                if response.status_code != 200:
                    raise SourceError(f"The Remote Assist server answered {response.status_code} "
                                      "for its app. Nothing was imported.")
                announced = (response.headers.get("x-content-sha256") or "").lower()
                if announced and announced != version.sha256:
                    raise SourceError("The Remote Assist server changed its app while it was being "
                                      "fetched. Nothing was imported; it is tried again later.")
                total = int(response.headers.get("content-length") or 0) or limit
                for chunk in response.iter_bytes():
                    written += len(chunk)
                    if written > limit:
                        raise SourceError(f"The Remote Assist server sent more than the {limit} "
                                          "bytes it stated. Nothing was imported.")
                    hasher.update(chunk)
                    chunks.append(chunk)
                    if progress is not None:
                        progress(written, total)
        except httpx.HTTPError as exc:
            raise SourceError("The Remote Assist app could not be downloaded "
                              f"({type(exc).__name__}). Nothing was imported.") from None

        digest = hasher.hexdigest()
        if digest != version.sha256:
            raise SourceError(
                f"The Remote Assist app does not match the SHA-256 its server published "
                f"(expected {version.sha256[:16]}…, got {digest[:16]}…). Nothing was imported.")
        data = b"".join(chunks)
        _check_identity(data, version, self.signer_sha256)
        return Downloaded(data=data, sha256=digest, verified=True, source_url=version.download_url)

    # -- plumbing ----------------------------------------------------------

    def _client(self) -> httpx.Client:
        # ⚠️ No redirects: the answer must come from the configured address.
        return httpx.Client(transport=self.transport, timeout=_TIMEOUT, follow_redirects=False)

    def _offer(self, base: str, response: httpx.Response) -> SourceVersion:
        try:
            body = response.json()
        except ValueError:
            body = None
        if not isinstance(body, dict):
            raise SourceError("The Remote Assist server's answer about its app was not JSON.")
        code, name = body.get("versionCode"), body.get("versionName")
        sha, size = str(body.get("sha256") or "").lower(), body.get("size")
        if not isinstance(code, int) or isinstance(code, bool) or code < 1 or not _SHA256.fullmatch(sha):
            raise SourceError("The Remote Assist server's answer about its app has no usable "
                              "versionCode or SHA-256.")
        if not (isinstance(size, int) and not isinstance(size, bool) and 0 < size <= MAX_BYTES):
            size = None
        return SourceVersion(
            package_name=APP_PACKAGE,
            version_code=code,
            version_name=name[:64] if isinstance(name, str) and name else None,
            download_url=f"{base}{APK_PATH}",
            size=size,
            sha256=sha,
            source=self.name,
        )


def _says_no_build(response: httpx.Response) -> bool:
    """The portal's own "no build" 404 is JSON; Caddy's path refusal is not."""
    try:
        body = response.json()
    except ValueError:
        return False
    return isinstance(body, dict) and isinstance(body.get("error"), str)


def _check_identity(data: bytes, version: SourceVersion, signer_sha256: str) -> None:
    """The file is the package and versionCode the server offered, signed by
    the Remote Assist release certificate."""
    from app.artifacts.bundles import inspect
    from app.artifacts.apk import ApkError

    try:
        bundle = inspect(data)
    except ApkError as exc:
        raise SourceError(f"The Remote Assist server's file is not a readable APK ({exc}). "
                          "Nothing was imported.") from None
    if bundle.package_name != APP_PACKAGE:
        raise SourceError(f"The Remote Assist server's file is {bundle.package_name}, not "
                          f"{APP_PACKAGE}. Nothing was imported.")
    if bundle.version_code != version.version_code:
        raise SourceError(f"The Remote Assist server offered versionCode {version.version_code} "
                          f"but sent {bundle.version_code}. Nothing was imported.")
    signer = (bundle.signature_sha256 or "").lower()
    if signer != signer_sha256:
        raise SourceError(
            "The Remote Assist server's app is not signed by the EUD Remote Assist release "
            f"certificate (expected {signer_sha256[:16]}…, got {signer[:16] or 'no signature'}…). "
            "Nothing was imported.")
