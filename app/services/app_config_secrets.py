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

"""App-configuration secrets, encrypted in the policy (W571).

Operator, 2026-12-22: encrypt the stored app-configuration passwords before real
server logins go in. The pattern is the uploaded file's (W392): the policy holds
`atlas-sealed:<token>` in place of the secret, and the token becomes the secret
**only in the document sent to the device** (`open_policy`, called by
`desired_state.build`). So the policy's versions, the per-device cache, the API
and every page carry the token. The key is `pki/token_vault.key`, on the
filesystem: a copy of the database alone reads nothing.

**What is sealed:** a text setting whose name says it is secret, and a pasted
.p12, at the top level or inside a bundle, a list entry or a JSON text setting.
⚠️ Not a value holding a `${…}` variable: that is a template to fill in per device,
and sealing it would stop it being filled in.

⚠️ **A token is bound to where it was typed.** It opens only for its own app and
setting, and inside a list entry only beside the same address. Otherwise anyone
who can edit a policy could move a password they cannot read into a setting they
can, or change the server's address and have the device send it there. The rule
is W365's, checked at save (`seal_spec`).
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.artifacts.app_restrictions import TYPE_BUNDLE, TYPE_BUNDLE_ARRAY, TYPE_STRING
from app.artifacts.storage import ArtifactStorage
from app.config import get_settings
from app.policies import config_variables
from app.security.token_vault import TokenVault
from app.services import app_config_bundles, device_variables
from app.services import packages as package_service

logger = logging.getLogger(__name__)

PREFIX = "atlas-sealed:"

#: Settings that name where a list entry's credentials go. The editor is given
#: the same list, to ask for a password again before the save refuses.
ADDRESS_NAMES = ("host", "hostname", "address", "server", "server_address", "server_url", "url")


class SecretError(ValueError):
    """A stored secret that cannot be kept, in words the console can show."""


def is_sealed(value: Any) -> bool:
    return isinstance(value, str) and value.startswith(PREFIX)


def _vault() -> TokenVault:
    return TokenVault.load_or_create(Path(get_settings().pki_dir))


# --------------------------------------------------------------------------- #
# One value
# --------------------------------------------------------------------------- #


def _seal(vault: TokenVault, place: list[str], secret: str) -> str:
    return PREFIX + vault.seal(json.dumps([*place, secret], ensure_ascii=False))


def _open(vault: TokenVault, token: str) -> tuple[list[str], str] | None:
    """`([package, setting, address], secret)`, or None when it cannot be opened."""
    opened = vault.open(token[len(PREFIX):])
    if opened is None:
        return None
    try:
        package, setting, address, secret = json.loads(opened)
    except ValueError:
        return None
    return [package, setting, address], secret


def _address(siblings: dict[str, Any]) -> str:
    return json.dumps([siblings[n] for n in ADDRESS_NAMES if siblings.get(n)], ensure_ascii=False)


#: `(setting path, name, value, siblings, declared type) -> new value`
_Change = Callable[[str, str, str, dict[str, Any], "int | None"], str]


def _walk(path: str, node: Any, types: dict[str, int], change: _Change) -> Any:
    """`node` with `change` applied to every text value in it."""
    if isinstance(node, list):
        return [_walk(path, item, types, change) for item in node]
    if not isinstance(node, dict):
        return node
    return {
        name: change(f"{path}/{name}", name, value, node, types.get(name))
        if isinstance(value, str) else _walk(f"{path}/{name}", value, {}, change)
        for name, value in node.items()
    }


def _map_values(
    values: dict[str, Any], types: dict[str, int], nested_types: Callable[[str], dict[str, int]], change: _Change
) -> dict[str, Any]:
    """An app's `values` with `change` applied to each setting, nested ones included."""
    out: dict[str, Any] = {}
    for key, value in values.items():
        kind = types.get(key)
        document = None
        if isinstance(value, str) and value.lstrip().startswith(("{", "[")):
            try:
                document = json.loads(value)
            except ValueError:
                document = None
        # A text setting whose own name is secret is one secret, JSON or not.
        whole = kind not in (TYPE_BUNDLE, TYPE_BUNDLE_ARRAY) and device_variables.is_secret(key)
        if isinstance(document, (dict, list)) and not whole:
            inner = nested_types(key) if kind in (TYPE_BUNDLE, TYPE_BUNDLE_ARRAY) else {}
            changed = _walk(key, document, inner, change)
            # Untouched text stays exactly as typed.
            out[key] = json.dumps(changed, ensure_ascii=False) if changed != document else value
        elif isinstance(value, str):
            out[key] = change(key, key, value, {}, kind)
        else:
            out[key] = value
    return out


# --------------------------------------------------------------------------- #
# At save
# --------------------------------------------------------------------------- #


def seal_spec(
    session: Session, policy_type: str, spec: dict[str, Any], storage: ArtifactStorage | None
) -> dict[str, Any]:
    """`spec` with every app-configuration secret sealed; the input is unchanged.

    A token already in it (the editor's "leave blank to keep") is kept when it
    belongs where it is, and refused with [SecretError] when it does not.
    """
    configs = (spec or {}).get("app_configs")
    if policy_type != "APP_CATALOG" or not configs:
        return spec
    seal = _Sealer(session, storage)
    return {**spec, "app_configs": [seal.config(entry, checked=True) for entry in configs]}


class _Sealer:
    """Seals app configurations. The same secret in the same place gets the same
    token from one instance, so the backfill of a policy and of the devices'
    caches agree and no device is sent a policy that did not change."""

    def __init__(self, session: Session, storage: ArtifactStorage | None) -> None:
        self._session = session
        self._storage = storage
        self._vault: TokenVault | None = None
        self._tokens: dict[tuple[str, ...], str] = {}

    def config(self, entry: dict[str, Any], *, checked: bool = False, issue: bool = True) -> dict[str, Any]:
        """One `{package_name, values}` sealed. `checked` refuses a token that was
        moved; without `issue` only secrets this instance already sealed change."""
        values = entry.get("values") or {}
        if not any(self._may_hold_secret(k, v) for k, v in values.items()):
            return entry
        package = entry.get("package_name") or ""
        version = app_config_bundles.newest_version(self._session, package)
        types: dict[str, int] = {}
        if version is not None and self._storage is not None:
            types = package_service.declared_config(self._session, version, self._storage)
        # A key typed in by hand as text has no declaration and needs none; one
        # typed as a number or a yes/no is not text.
        other = {k for k, t in (entry.get("custom_types") or {}).items() if t != "string"}
        types = {**{k: -1 for k in other}, **types}

        def nested_types(key: str) -> dict[str, int]:
            if version is None or self._storage is None:
                return {}
            return package_service.declared_bundles(self._session, version, self._storage).get(key, {})

        def change(path: str, name: str, value: str, siblings: dict[str, Any], kind: int | None) -> str:
            place = [package, path, _address(siblings)]
            if is_sealed(value):
                if checked:
                    self._refuse_moved(place, name, value)
                return value
            if (
                not value or kind not in (None, TYPE_STRING)
                or config_variables.has_variables(value) or not device_variables.hides(name, value)
            ):
                return value
            if not issue:
                return self._tokens.get((*place, value), value)
            return self._token(place, value)

        return {**entry, "values": _map_values(values, types, nested_types, change)}

    @staticmethod
    def _may_hold_secret(key: str, value: Any) -> bool:
        """Cheap, so a configuration with nothing secret never reads its build."""
        return isinstance(value, str) and (
            value.lstrip().startswith(("{", "[")) or is_sealed(value) or device_variables.hides(key, value)
        )

    def _token(self, place: list[str], secret: str) -> str:
        known = (*place, secret)
        if known not in self._tokens:
            self._tokens[known] = _seal(self._open_vault(), place, secret)
        return self._tokens[known]

    def _refuse_moved(self, place: list[str], name: str, token: str) -> None:
        opened = _open(self._open_vault(), token)
        if opened is None:
            raise SecretError(f"{place[0]}: the stored {name} can no longer be read, so type it again")
        if opened[0][:2] != place[:2]:
            raise SecretError(f"{place[0]}: the stored {name} belongs to another setting, so type it again")
        if opened[0][2] != place[2]:
            raise SecretError(f"{place[0]}: the address changed, so type its {name} again")

    def _open_vault(self) -> TokenVault:
        if self._vault is None:
            self._vault = _vault()
        return self._vault


# --------------------------------------------------------------------------- #
# On the way to a device, and at an upload
# --------------------------------------------------------------------------- #


class _Lost(Exception):
    """A token this server cannot open."""


def open_policy(policy: dict[str, Any]) -> dict[str, Any]:
    """The policy as sent to a device: each token becomes its secret.

    ⚠️ A setting whose secret cannot be opened (the key file was replaced) is
    **left out**, never sent as the token, and a bundle or a list is left out
    whole: an app handed a server with no password would replace one that works.
    """
    catalog = (policy or {}).get("APP_CATALOG") or {}
    configs = catalog.get("app_configs") or []
    if not any(PREFIX in v for c in configs for v in (c.get("values") or {}).values() if isinstance(v, str)):
        return policy
    vault = _vault()

    def change(path: str, name: str, value: str, siblings: dict[str, Any], kind: int | None) -> str:
        if not is_sealed(value):
            return value
        opened = _open(vault, value)
        if opened is None:
            raise _Lost(path)
        return opened[1]

    out = []
    for entry in configs:
        values: dict[str, Any] = {}
        for key, value in (entry.get("values") or {}).items():
            try:
                values |= _map_values({key: value}, {}, lambda _: {}, change)
            except _Lost as lost:
                logger.error("app config %s: the stored secret in %s cannot be opened; %s left out",
                             entry.get("package_name"), lost, key)
        out.append({**entry, "values": values})
    return {**policy, "APP_CATALOG": {**catalog, "app_configs": out}}


def secret_of(value: str) -> str:
    """`value`, opened when it is a token: for checking an uploaded .p12 with
    its stored password. Never returned to a page."""
    if not is_sealed(value):
        return value
    opened = _open(_vault(), value)
    return opened[1] if opened else ""


# --------------------------------------------------------------------------- #
# What was stored before this (at boot)
# --------------------------------------------------------------------------- #


def backfill(session: Session, storage: ArtifactStorage) -> int:
    """Seal the secrets in every stored policy version and per-device cache;
    returns how many rows changed. Running it again changes nothing.

    ⚠️ `PolicyVersion.spec` is otherwise never changed. This changes how a value
    is written, not what it is: every device is sent the same document.
    """
    from app.db.models import EffectivePolicyCache, Policy, PolicyVersion

    seal = _Sealer(session, storage)
    changed = 0
    versions = session.scalars(
        select(PolicyVersion).join(Policy, Policy.id == PolicyVersion.policy_id)
        .where(Policy.policy_type == "APP_CATALOG")
    )
    for version in versions:
        sealed = _seal_configs(version.spec, seal, issue=True)
        if sealed != version.spec:
            version.spec = sealed
            changed += 1
    # ⚠️ Only secrets a policy holds. A device variable's value is in the cache
    # and in no policy: sealed here, the next refresh would write it back, and
    # the device would be sent an unchanged policy after every restart.
    for cache in session.scalars(select(EffectivePolicyCache)) if changed else ():
        sealed = _seal_configs(cache.payload, seal, issue=False)
        if sealed != cache.payload:
            cache.payload = sealed
            changed += 1
    session.flush()
    return changed


def _seal_configs(node: Any, seal: _Sealer, *, issue: bool) -> Any:
    """`node` with every app configuration in it sealed, wherever it is: a
    cache also holds the values a higher-ranked policy overrode."""
    if isinstance(node, list):
        return [_seal_configs(item, seal, issue=issue) for item in node]
    if not isinstance(node, dict):
        return node
    if isinstance(node.get("package_name"), str) and isinstance(node.get("values"), dict):
        return seal.config(node, issue=issue)
    return {k: _seal_configs(v, seal, issue=issue) for k, v in node.items()}
