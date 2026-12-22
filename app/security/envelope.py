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

"""The signed check-in envelope (W549, check-in protocol 2).

Protocol 1 signs only the desired state. Commands (wipe included), the check-in
interval, the certificate window and the agent-update offer travel beside it,
protected by TLS alone, and nothing ties a response to the request it answers.

Protocol 2 puts **everything the device acts on** into one envelope:

- serialized once, as canonical JSON, and sent as base64 of those exact bytes;
- signed over those bytes with the bundle key the agent pinned at enrollment,
  so the agent verifies what it received rather than re-serializing JSON;
- bound to the device (`device_id`), to the request (`nonce`, echoed) and to
  the server's clock (`issued_at`, the time command expiry is judged by).

Display-only fields (the device's name, its policy names) stay outside: they
change nothing on the device.
"""

from __future__ import annotations

import base64
import hashlib
from dataclasses import dataclass
from typing import Any

from app.security.bundle import BundleSigner, canonical_json

#: The envelope format version, inside the signed bytes.
ENVELOPE_VERSION = 2


def desired_state_sha256(document: dict[str, Any]) -> str:
    """Fingerprint of a desired-state document: SHA-256 (hex) of its canonical bytes."""
    return hashlib.sha256(canonical_json(document)).hexdigest()


@dataclass(frozen=True)
class SignedEnvelope:
    """What the response carries: the envelope bytes (base64) and their signature."""

    envelope: str
    signature: str


def seal(fields: dict[str, Any], signer: BundleSigner) -> SignedEnvelope:
    """Serialize `fields` (JSON-ready values only) with the version, and sign the bytes.

    ⚠️ `fields` must already be JSON-ready (strings, numbers, lists, dicts):
    pass pydantic models through `model_dump(mode="json")` first, so a datetime
    is the same ISO string the protocol-1 response would have carried.
    """
    if "v" in fields:
        raise ValueError("the envelope version is set here, not by the caller")
    body = canonical_json({"v": ENVELOPE_VERSION, **fields})
    return SignedEnvelope(
        envelope=base64.b64encode(body).decode(),
        signature=signer.sign_bytes(body),
    )
