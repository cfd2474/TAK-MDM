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

"""Bundles and lists of bundles in App configurations, on their way to a device
(W357, W571).

A bundle's value travels as a JSON object string under the bundle's key - Gboard's
`preferences` holding `{"enable_number_row": "true"}` - and the device is told each
setting's declared type in `bundle_types`, so it can build the nested Bundle the
app reads with `getBundle`. A **list** of bundles (ATAKPilot2's `tak_servers`)
travels the same way as a JSON array of those objects, `bundle_types` holding the
types of one entry; the key's own type says which of the two it is.

⚠️ **An older agent cannot build them.** It rejects the key as an error, which
marks the device DEGRADED - and a DEGRADED device is refused agent updates, so it
could never receive the agent that fixes it. The key is therefore left out of that
device's desired state, and the device page says what is waiting (`withheld`).

⚠️ **An empty list is an instruction, not an absence.** `[]` tells the app to clear
the list it was given; the key left out tells it nothing is managed. Both are
legitimate, so neither may be turned into the other here.
"""

from __future__ import annotations

import json
import re
from typing import Any, NamedTuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.artifacts.app_restrictions import TYPE_BOOLEAN, TYPE_BUNDLE, TYPE_BUNDLE_ARRAY, TYPE_INTEGER
from app.artifacts.storage import ArtifactStorage
from app.db.models import AppPackage, AppPackageVersion, Device
from app.policies import config_variables
from app.services import agent_versions
from app.services import packages as package_service

#: The first agent that builds each kind from `bundle_types`.
_MIN_AGENT: dict[int, tuple[int, int, int]] = {
    TYPE_BUNDLE: (0, 82, 5),
    TYPE_BUNDLE_ARRAY: (0, 149, 0),
}


class Held(NamedTuple):
    """One configured key not sent to a device, and the agent that can take it."""

    package: str
    key: str
    agent: str


def supported(agent_version: str | None, restriction_type: int = TYPE_BUNDLE) -> bool:
    """Only a known, new-enough agent is sent a bundle, or a list of them."""
    return agent_versions.at_least(agent_version, _MIN_AGENT[restriction_type]) is True


def bundle_keys(values: dict[str, Any], declared: dict[str, int]) -> list[str]:
    """The configured keys that are bundles, or lists of them, in the deployed build."""
    return sorted(key for key in values if declared.get(key) in _MIN_AGENT)


def deliverable(value: str, types: dict[str, int]) -> str:
    """A list's value without settings this build does not declare (W571).

    A policy keeps them (an older build may have declared them), and the app does
    not read them; but the agent refuses a list holding one it has no type for.
    """
    try:
        entries = json.loads(value)
    except ValueError:
        return value
    if not types or not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        return value
    known = [{k: v for k, v in e.items() if k in types} for e in entries]
    return value if known == entries else json.dumps(known, ensure_ascii=False)


def newest_version(session: Session, package_name: str) -> AppPackageVersion | None:
    package = session.scalar(select(AppPackage).where(AppPackage.package_name == package_name))
    return package_service.newest(session, package) if package is not None else None


def withheld(
    session: Session, storage: ArtifactStorage, device: Device, configs: list[dict[str, Any]]
) -> list[Held]:
    """What is configured for this device but held back for its agent."""
    return _held_back(session, storage, device.agent_version, configs)


def gate_moved(
    session: Session, storage: ArtifactStorage, device: Device, before: str | None,
    configs: list[dict[str, Any]],
) -> bool:
    """Did leaving agent `before` change which settings this device is sent?

    ⚠️ The gate is applied while the document is built, after the comparison that
    moves `state_version`. Without this an updated agent is never told that the
    setting it was waiting for is now in its state, and the device page says
    nothing is waiting: it would arrive only with the next policy change.
    """
    if all(supported(before, kind) == supported(device.agent_version, kind) for kind in _MIN_AGENT):
        return False
    return withheld(session, storage, device, configs) != _held_back(session, storage, before, configs)


def _held_back(
    session: Session, storage: ArtifactStorage, agent_version: str | None, configs: list[dict[str, Any]]
) -> list[Held]:
    if all(supported(agent_version, kind) for kind in _MIN_AGENT):
        return []
    held: list[Held] = []
    for entry in configs:
        package_name = entry.get("package_name") or ""
        version = newest_version(session, package_name)
        if version is None:
            continue
        declared = package_service.declared_config(session, version, storage)
        held += [
            Held(package_name, key, ".".join(map(str, _MIN_AGENT[declared[key]])))
            for key in bundle_keys(entry.get("values") or {}, declared)
            if not supported(agent_version, declared[key])
        ]
    # The one that needs the newest agent last: the page names that version.
    return sorted(held, key=lambda h: tuple(map(int, h.agent.split("."))))


# --------------------------------------------------------------------------- #
# At save (W571)
# --------------------------------------------------------------------------- #


def list_refusal(
    session: Session, policy_type: str, spec: dict[str, Any] | None, storage: ArtifactStorage | None
) -> str | None:
    """Why a policy's lists of bundles cannot be saved, or None.

    ⚠️ Checked here, not only in the editor: a list the agent cannot build stops
    the app's **whole** configuration on every device, and an app may read a value
    of the wrong type as an empty list and delete what it was managing.
    """
    if policy_type != "APP_CATALOG" or storage is None:
        return None
    found: list[str] = []
    for config in (spec or {}).get("app_configs") or []:
        values = config.get("values") or {}
        # Nothing that could be a list or be mistaken for one: no build to read.
        version = newest_version(session, config.get("package_name") or "") if values else None
        if version is None:
            continue
        declared = package_service.declared_config(session, version, storage)
        for key in values:
            if declared.get(key) != TYPE_BUNDLE_ARRAY:
                continue
            types = package_service.declared_bundles(session, version, storage).get(key, {})
            found += [f"{config['package_name']} › {key}: {p}" for p in _list_problems(values[key], types)]
    return "App configurations: " + "; ".join(found) if found else None


def _list_problems(raw: str, types: dict[str, int]) -> list[str]:
    try:
        entries = json.loads(raw)
    except ValueError:
        entries = None
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        return ["this setting is a list of entries, so its value must be a list"]
    problems: list[str] = []
    for number, entry in enumerate(entries, start=1):
        if not entry:
            problems.append(f"entry {number} is empty")
        for name, value in entry.items():
            if not isinstance(value, str):
                problems.append(f"entry {number}, {name}: must be text")
            elif not config_variables.has_variables(value) and not _fits(value, types.get(name)):
                kind = "a whole number" if types[name] == TYPE_INTEGER else "true or false"
                problems.append(f"entry {number}, {name}: must be {kind}")
    return problems


def _fits(value: str, declared: int | None) -> bool:
    if declared == TYPE_INTEGER:
        return re.fullmatch(r"-?\d{1,10}", value) is not None and -(2**31) <= int(value) < 2**31
    if declared == TYPE_BOOLEAN:
        return value in ("true", "false")
    return True
