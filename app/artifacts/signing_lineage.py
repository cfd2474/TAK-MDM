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

"""The key-rotation lineage in an APK's v3 / v3.1 signature, verified (W520).

A publisher can move to a new signing key. APK Signature Scheme v3 carries the
history as a *proof-of-rotation* attribute in the signer's signed data: a list
of certificates, oldest first, each one signed by the key before it. Android
accepts an update signed by a newer key whose lineage includes the installed
one (📖 https://source.android.com/docs/security/features/apksigning/v3).

Seen 2026-11-28: Google Play services as served to a Tab S10 FE is signed by
`5f239127…` with the lineage `f0fd6c5b… → 7ce83c1b… → 5f239127…`; as served to a
BLU View 3 it is signed by `7ce83c1b…`. Same publisher, provably.

**What "verified" means here** (the checks apksig makes, `V3SigningCertificate
Lineage.readSigningCertificateLineage` and the v3 verifier):

- every node after the first is signed by the previous node's key, with the
  algorithm the previous node names, and names that same algorithm in its own
  signed data;
- no certificate appears twice;
- the last node is the signer's own certificate;
- the signer's signed data, which carries the lineage, verifies with the
  signer's own public key.

⚠️ **APK content is not checked here**, as it never was in ATLAS: the content
digests are the device's to verify at install. This only says which signing
keys belong to one publisher. A lineage that fails any check is treated as no
lineage at all, so it can never widen what is accepted.
"""

from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass, field

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import dsa, ec, padding, rsa

#: Signing block ids (APK Signature Scheme v3 and v3.1).
V3_BLOCK_ID = 0xF05368C0
V31_BLOCK_ID = 0x1B93AD61
#: The proof-of-rotation attribute in a v3 signer's signed data.
PROOF_OF_ROTATION_ID = 0x3BA06F8C

#: APK signature algorithm ids → (kind, hash).
_ALGORITHMS = {
    0x0101: ("rsa-pss", hashes.SHA256),
    0x0102: ("rsa-pss", hashes.SHA512),
    0x0103: ("rsa-pkcs1", hashes.SHA256),
    0x0104: ("rsa-pkcs1", hashes.SHA512),
    0x0201: ("ecdsa", hashes.SHA256),
    0x0202: ("ecdsa", hashes.SHA512),
    0x0301: ("dsa", hashes.SHA256),
    0x0421: ("rsa-pkcs1", hashes.SHA256),  # verity variants sign the signed data the same way
    0x0423: ("ecdsa", hashes.SHA256),
    0x0425: ("dsa", hashes.SHA256),
}


class LineageError(ValueError):
    """The block cannot be read, or a lineage check failed."""


@dataclass(frozen=True)
class Signer:
    """One v3 / v3.1 signer: its certificate and the keys proven to be its publisher's."""

    #: SHA-256 of the signer's certificate, hex.
    certificate: str
    scheme: str
    min_sdk: int
    max_sdk: int
    #: Certificate digests of the lineage, oldest first, ending with `certificate`.
    #: Just `(certificate,)` when there is no lineage or it did not verify.
    lineage: tuple[str, ...] = field(default_factory=tuple)
    #: True when a lineage was present and every check passed.
    verified: bool = False
    #: Why a present lineage was not accepted ("" when it was, or when absent).
    problem: str = ""


# --- reading -----------------------------------------------------------------

def _u32(data: bytes, offset: int) -> int:
    if offset + 4 > len(data):
        raise LineageError("truncated block")
    return struct.unpack_from("<I", data, offset)[0]


def _prefixed(data: bytes, offset: int) -> tuple[bytes, int]:
    length = _u32(data, offset)
    start = offset + 4
    if start + length > len(data):
        raise LineageError("length out of range")
    return data[start:start + length], start + length


def _sequence(data: bytes) -> list[bytes]:
    items, offset = [], 0
    while offset < len(data):
        item, offset = _prefixed(data, offset)
        items.append(item)
    return items


def _digest(certificate: bytes) -> str:
    return hashlib.sha256(certificate).hexdigest()


# --- verifying ---------------------------------------------------------------

def _verify(algorithm: int, public_key, data: bytes, signature: bytes) -> None:
    """Raise `LineageError` unless `signature` over `data` verifies."""
    if algorithm not in _ALGORITHMS:
        raise LineageError(f"unknown signature algorithm {algorithm:#06x}")
    kind, digest = _ALGORITHMS[algorithm]
    try:
        if kind == "rsa-pss" and isinstance(public_key, rsa.RSAPublicKey):
            public_key.verify(signature, data,
                              padding.PSS(mgf=padding.MGF1(digest()), salt_length=digest.digest_size),
                              digest())
        elif kind == "rsa-pkcs1" and isinstance(public_key, rsa.RSAPublicKey):
            public_key.verify(signature, data, padding.PKCS1v15(), digest())
        elif kind == "ecdsa" and isinstance(public_key, ec.EllipticCurvePublicKey):
            public_key.verify(signature, data, ec.ECDSA(digest()))
        elif kind == "dsa" and isinstance(public_key, dsa.DSAPublicKey):
            public_key.verify(signature, data, digest())
        else:
            raise LineageError(f"key type does not match algorithm {algorithm:#06x}")
    except InvalidSignature as exc:
        raise LineageError("a signature does not verify") from exc


def _certificate_key(certificate: bytes):
    try:
        return x509.load_der_x509_certificate(certificate).public_key()
    except ValueError as exc:
        raise LineageError("a certificate cannot be read") from exc


def verify_lineage(value: bytes) -> list[str]:
    """The certificate digests of a proof-of-rotation value, oldest first.

    Raises `LineageError` when any link fails (see the module docstring).
    """
    if len(value) < 4:
        raise LineageError("empty lineage")
    nodes = _sequence(value[4:])  # skip the version
    if not nodes:
        raise LineageError("empty lineage")
    digests: list[str] = []
    last_key = None
    last_algorithm = 0
    for node in nodes:
        signed, offset = _prefixed(node, 0)
        _flags = _u32(node, offset)
        algorithm = _u32(node, offset + 4)
        signature, _ = _prefixed(node, offset + 8)
        certificate, inner = _prefixed(signed, 0)
        signed_algorithm = _u32(signed, inner)
        if last_key is not None:
            if signed_algorithm != last_algorithm:
                raise LineageError("signing algorithm mismatch in the lineage")
            _verify(last_algorithm, last_key, signed, signature)
        digest = _digest(certificate)
        if digest in digests:
            raise LineageError("a certificate appears twice in the lineage")
        digests.append(digest)
        last_key = _certificate_key(certificate)
        last_algorithm = algorithm
    return digests


def _signer(raw: bytes, scheme: str) -> Signer:
    signed, offset = _prefixed(raw, 0)
    min_sdk, max_sdk = _u32(raw, offset), _u32(raw, offset + 4)
    signatures, offset = _prefixed(raw, offset + 8)
    public_key_der, _ = _prefixed(raw, offset)

    _digests, inner = _prefixed(signed, 0)
    certificates_raw, inner = _prefixed(signed, inner)
    certificates = _sequence(certificates_raw)
    if not certificates:
        raise LineageError("a signer has no certificate")
    own = _digest(certificates[0])
    attributes_raw, _ = _prefixed(signed, inner + 8)
    lineage_value = None
    for attribute in _sequence(attributes_raw):
        if _u32(attribute, 0) == PROOF_OF_ROTATION_ID:
            lineage_value = attribute[4:]
    if lineage_value is None:
        return Signer(own, scheme, min_sdk, max_sdk, (own,), False)
    try:
        key = serialization.load_der_public_key(public_key_der)
        checked = 0
        for entry in _sequence(signatures):
            algorithm = _u32(entry, 0)
            if algorithm not in _ALGORITHMS:
                continue
            signature, _ = _prefixed(entry, 4)
            _verify(algorithm, key, signed, signature)
            checked += 1
        if not checked:
            raise LineageError("no signature in a known algorithm")
        if _digest(key.public_bytes(serialization.Encoding.DER,
                                    serialization.PublicFormat.SubjectPublicKeyInfo)) != _digest(
                _certificate_key(certificates[0]).public_bytes(
                    serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)):
            raise LineageError("the signer's key is not its certificate's")
        digests = verify_lineage(lineage_value)
        if digests[-1] != own:
            raise LineageError("the lineage does not end with the signer's certificate")
    except (LineageError, ValueError) as exc:
        return Signer(own, scheme, min_sdk, max_sdk, (own,), False, str(exc))
    return Signer(own, scheme, min_sdk, max_sdk, tuple(digests), True)


def signers(blocks: dict[int, bytes]) -> list[Signer]:
    """Every v3.1 and v3 signer in an APK's signing block pairs."""
    out: list[Signer] = []
    for block_id, scheme in ((V31_BLOCK_ID, "v3.1"), (V3_BLOCK_ID, "v3")):
        value = blocks.get(block_id)
        if not value:
            continue
        try:
            outer, _ = _prefixed(value, 0)
            for raw in _sequence(outer):
                out.append(_signer(raw, scheme))
        except LineageError:
            continue  # an unreadable block proves nothing
    return out


def accepted_signers(blocks: dict[int, bytes]) -> tuple[str, ...]:
    """Every certificate digest a verified lineage in these blocks proves is the
    same publisher's, oldest first; empty when there is no verified lineage."""
    seen: list[str] = []
    for signer in signers(blocks):
        if signer.verified:
            for digest in signer.lineage:
                if digest not in seen:
                    seen.append(digest)
    return tuple(seen)
