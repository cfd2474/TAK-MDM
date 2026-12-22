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

"""W563: extra root certificates ATAK trusts while it enrolls on port 8446.

ATAK's quick-connect enrollment trusts only its own embedded list of public
roots, not Android's (platform reference §10h). A TAK Server whose 8446 chain
ends at a root missing from that list (DigiCert TLS RSA4096 Root G5, a private
CA) cannot be enrolled with. The ATLAS plugin adds these roots for the
enrollment only, then removes them.

Pure: parses and checks the PEM an operator pasted; nothing is stored here.
"""

from __future__ import annotations

from dataclasses import dataclass

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization

#: Enough for a root and a cross-signed bridge or two; more is a mistake.
MAX_ROOTS = 5
#: A 4096-bit root is under 2.5 KB of PEM.
MAX_PEM_CHARS = 5 * 4096


@dataclass(frozen=True)
class Root:
    pem: str
    subject: str
    not_after: str
    sha256: str


def parse(text: str) -> list[Root]:
    """The CA certificates in `text`, in order, each re-encoded as clean PEM.

    :raises ValueError: with an operator-readable reason.
    """
    text = (text or "").strip()
    if not text:
        return []
    if len(text) > MAX_PEM_CHARS:
        raise ValueError(f"The root certificates are too long (more than {MAX_PEM_CHARS} characters).")
    if "PRIVATE KEY" in text:
        raise ValueError("That text holds a private key. Paste only the root certificates (no key).")
    try:
        certs = x509.load_pem_x509_certificates(text.encode())
    except ValueError:
        raise ValueError(
            "The root certificates could not be read. Paste one or more "
            "-----BEGIN CERTIFICATE----- blocks (PEM)."
        ) from None
    if len(certs) > MAX_ROOTS:
        raise ValueError(f"At most {MAX_ROOTS} root certificates.")
    roots = []
    for cert in certs:
        subject = cert.subject.rfc4514_string()
        try:
            is_ca = cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
        except x509.ExtensionNotFound:
            is_ca = False
        if not is_ca:
            raise ValueError(
                f"{subject} is not a CA certificate. Add the root (or DigiCert's cross-signed "
                f"root), not the server's own certificate."
            )
        roots.append(Root(
            pem=cert.public_bytes(serialization.Encoding.PEM).decode(),
            subject=subject,
            not_after=cert.not_valid_after_utc.date().isoformat(),
            sha256=cert.fingerprint(hashes.SHA256()).hex(),
        ))
    # The same certificate twice is one root.
    unique = {r.sha256: r for r in roots}
    return list(unique.values())


def normalized(text: str) -> str | None:
    """The stored form: clean PEM blocks joined, or None for none."""
    roots = parse(text)
    return "".join(r.pem for r in roots) or None


def describe(text: str | None) -> list[str]:
    """One line per root for the editor, e.g. "CN=…, expires 2046-01-14"; [] if unreadable."""
    try:
        return [f"{r.subject}, expires {r.not_after}" for r in parse(text or "")]
    except ValueError:
        return []
