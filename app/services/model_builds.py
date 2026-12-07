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

"""Which build Google Play served to which device model, and what a device gets (W519).

Operator: "when we download an app on play store, it grabs all variants based on
our models, then install the appropriate one based on the device that the policy
is attached to."

Google Play picks a build and its parts per device model: the screen density, the
CPU type, the languages, sometimes a different versionCode. W312 downloads as a
model; W517 proved on two models (SM-X520, SM-G736U) that one versionCode can
carry both models' parts, and that each installs. This module keeps the record
and answers the two questions a device's desired state needs:

- **Which parts of a build does this device get?** Only the ones Play served to
  its model, when that is recorded (`files_for`). Otherwise every part, which is
  what every device got before W519: a manual upload, a single-profile download,
  a model nobody downloaded as.
- **Which build does a pin mean for this device?** A pin names one build. When
  this device's model got a *different* build in the same fleet download, that
  sibling (`sibling`). Otherwise the pinned build, unchanged.

⚠️ **The record only narrows what a device is sent; it never widens it.** A
device is never sent a part Play did not serve to some model of the build, and
a fact that is not recorded falls back to today's behaviour.
"""

from __future__ import annotations

import json
import logging
import re
import uuid
from collections.abc import Iterable
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AppPackage, AppPackageFile, AppPackageVersion, Device, ModelBuild, PlayDeviceProfile
from app.services import device_type, newest_build, play_profiles

logger = logging.getLogger(__name__)

_TRAILING_MODEL = re.compile(r"\(([^()]+)\)\s*$")


# --- the record --------------------------------------------------------------

def model_label(model: str | None) -> str:
    """How a Google Play download as this model is labeled (`downloaded_as`)."""
    if play_profiles.model_key(model or "") == play_profiles.FLAGSHIP_KEY:
        return play_profiles.FLAGSHIP_TITLE
    return device_type.display_name(model) or (model or "")


def downloaded_for(version: AppPackageVersion, model: str | None) -> bool:
    """True when this build was downloaded from Google Play as `model`.

    `downloaded_as` holds the label of the profile it was fetched as: the model's
    display name ("Galaxy Tab S10 FE (SM-X520)"), or the bare model when the
    catalog does not know it. Both forms are matched, by the same model key the
    profiles use. A build from before W519 has no `ModelBuild` row, so this is
    how it is still found.
    """
    label = (version.downloaded_as or "").strip()
    key = play_profiles.model_key(model or "")
    if not label or not key:
        return False
    if key == play_profiles.FLAGSHIP_KEY:
        # W519 C8: a build downloaded as the Flagship before it was a fleet target.
        return label == play_profiles.FLAGSHIP_LABEL
    if label == model_label(model):
        return True
    found = _TRAILING_MODEL.search(label)
    candidate = found.group(1) if found else label
    return play_profiles.model_key(candidate) == key


def link(session: Session, model: str, version: AppPackageVersion, *,
         parts: Iterable[str] | None = None, files: Iterable[str] | None = None,
         fetch_id: uuid.UUID | None = None, now: datetime | None = None) -> ModelBuild:
    """Record that Google Play served `version` to `model`, with these parts.

    `parts` are the split names of that download (empty: the base alone). Given
    again for the same model and build, the newer download's answer replaces the
    older one. None leaves what is recorded.
    """
    key = play_profiles.model_key(model)
    row = session.get(ModelBuild, (key, version.id))
    if row is None:
        row = ModelBuild(model_key=key, version_id=version.id)
        session.add(row)
    if parts is not None:
        row.parts = json.dumps(sorted(set(parts)))
    if files is not None:
        row.files = json.dumps(list(dict.fromkeys(files)))
    if fetch_id is not None:
        row.fetch_id = fetch_id
        row.fetched_at = now or datetime.now(timezone.utc)
    session.flush()
    return row


def parts_of(row: ModelBuild | None) -> set[str] | None:
    """The split names recorded on `row`; None when not known."""
    if row is None or row.parts is None:
        return None
    try:
        names = json.loads(row.parts)
    except ValueError:
        return None
    return {str(n) for n in names} if isinstance(names, list) else None


def files_of(row: ModelBuild | None) -> list[str] | None:
    """The file digests recorded on `row` (W519 C5); None when not recorded."""
    if row is None or row.files is None:
        return None
    try:
        digests = json.loads(row.files)
    except ValueError:
        return None
    return [str(d) for d in digests] if isinstance(digests, list) and digests else None


def served(session: Session, version: AppPackageVersion, model: str | None) -> ModelBuild | None:
    """The record that Play served `version` to `model`, if there is one."""
    if not model:
        return None
    return session.get(ModelBuild, (play_profiles.model_key(model), version.id))


def builds_for_model(session: Session, model: str | None,
                     package: AppPackage | None) -> list[AppPackageVersion]:
    """The package's builds Google Play served to `model`, newest first."""
    if package is None or not model:
        return []
    linked = set(session.scalars(
        select(ModelBuild.version_id).where(ModelBuild.model_key == play_profiles.model_key(model))
    ))
    return sorted(
        (v for v in package.versions if v.id in linked or downloaded_for(v, model)),
        key=lambda v: v.version_code,
        reverse=True,
    )


def served_to(session: Session, version: AppPackageVersion) -> list[ModelBuild]:
    """Every model this build was recorded as served to, by model."""
    return list(session.scalars(
        select(ModelBuild).where(ModelBuild.version_id == version.id).order_by(ModelBuild.model_key)
    ))


# --- what a device gets ------------------------------------------------------

def files_for(session: Session, version: AppPackageVersion,
              device: Device | None) -> list:
    """The parts of `version` this device is sent.

    Exactly the files recorded for the device's model (W519 C5: the build's own
    files and the model's own copies). Else the base, any OBB and the splits
    recorded by name. Else every one of the build's own files (see the module
    docstring). Never a model's own copy unless it is that model's.
    """
    files = list(version.files)
    # W521: no Flagship default. A device reaches here only with a build served
    # to its model (`for_device`), or one with no model records at all.
    row = served(session, version, device.model if device else None)
    digests = files_of(row)
    if digests is not None:
        by_digest = {f.artifact_sha256: f for f in files}
        for variant in version.variant_files:
            by_digest.setdefault(variant.artifact_sha256, variant)
        chosen = [by_digest[d] for d in digests if d in by_digest]
        # ⚠️ A record naming a file that is gone sends the build's own set
        # rather than an incomplete one.
        if len(chosen) == len(digests) and sum(f.role.value == "base" for f in chosen) == 1:
            return chosen
        return files
    wanted = parts_of(row)
    if wanted is None:
        return files
    return [f for f in files if f.role.value != "split" or (f.split_name or "") in wanted]


def is_fleet_build(session: Session, version: AppPackageVersion) -> bool:
    """True when the build came from a Play download recorded per model (W519).

    An upload, a build taken from a device, or a single-profile download from
    before W519 has no record and is sent as it always was.
    """
    return bool(served_to(session, version))


def served_to_model(session: Session, version: AppPackageVersion, model: str | None) -> bool:
    """True when Play served `version` to `model` (recorded, or downloaded as it before W519)."""
    if not model:
        return False
    return served(session, version, model) is not None or downloaded_for(version, model)


def waiting_reason(model: str | None) -> str:
    """What the device page says while a device waits for its own model's build (W521)."""
    if not model:
        return "the device has not reported its model yet"
    return f"Waiting for a Google Play build for {model_label(model)}"


def sibling(session: Session, version: AppPackageVersion, device: Device | None) -> AppPackageVersion | None:
    """The build Play gave this device's model in the same fleet download as `version`.

    `version` itself when it was served to the model; None when that download
    has no build for the model (W521: never another model's build).
    """
    model = device.model if device else None
    if served_to_model(session, version, model):
        return version
    fetches = [r.fetch_id for r in served_to(session, version) if r.fetch_id is not None]
    if not fetches or not model:
        return None
    key = play_profiles.model_key(model)
    candidates = session.scalars(
        select(AppPackageVersion)
        .join(ModelBuild, ModelBuild.version_id == AppPackageVersion.id)
        .where(ModelBuild.fetch_id.in_(fetches), ModelBuild.model_key == key,
               AppPackageVersion.package_id == version.package_id)
    ).all()
    runnable = sorted((v for v in candidates if newest_build.runs_on(v, device)),
                      key=lambda v: v.version_code, reverse=True)
    return runnable[0] if runnable else None


def for_device(session: Session, version: AppPackageVersion | None,
               device: Device | None) -> tuple[AppPackageVersion | None, str]:
    """The build a pin on `version` means for this device, or why there is none (W521).

    Operator: avoid "a device that is given a flagship model version when it
    wasnt meant to". A fleet build is sent only to a model Play served it to, or
    as its sibling in the same fleet download. The Flagship is a placeholder an
    operator can choose in a policy; no device is ever a Flagship, so a device
    gets its own model's build of it, or waits for one (`model_fetch`). A build
    with no model record is sent as it always was.
    """
    if version is None:
        return None, ""
    if not is_fleet_build(session, version):
        return version, ""
    chosen = sibling(session, version, device)
    if chosen is None:
        return None, waiting_reason(device.model if device else None)
    return chosen, ""


def newest_for_model(session: Session, package: AppPackage | None,
                     device: Device | None) -> AppPackageVersion | None:
    """The newest build Play served to this device's model that runs on it."""
    if device is None or package is None:
        return None
    from app.services import staged_release

    for version in builds_for_model(session, device.model, package):
        # W523: a build still with the test group reaches only the test group.
        if newest_build.runs_on(version, device) and staged_release.released_for(session, version, device):
            return version
    return None


def prefer_model(session: Session, version: AppPackageVersion | None,
                 device: Device | None) -> tuple[AppPackageVersion | None, str]:
    """For "Always the newest build": `version`, or the device's own model's build.

    A build with no model record (an upload, a single-profile download) is never
    second-guessed. A fleet build Play did not serve to this model gives way to
    the newest build Play did serve it; with none, nothing, and the reason (W521).
    """
    if version is None or not is_fleet_build(session, version):
        return version, ""
    model = device.model if device else None
    if served_to_model(session, version, model):
        return version, ""
    own = newest_for_model(session, version.package, device)
    if own is not None:
        return own, ""
    return None, waiting_reason(model)


# --- adding a download -------------------------------------------------------

def store(session: Session, storage, key: str, data: bytes, *, source: str | None = None,
          source_url: str | None = None, downloaded_as: str | None = None,
          fetch_id: uuid.UUID | None = None,
          now: datetime | None = None) -> tuple[AppPackageVersion, list[str]]:
    """Add a Google Play download as model `key` to the library, and record it.

    A new versionCode becomes a new build. One already in the library (another
    model got the same build) gets this model's missing splits added, but only if
    the base APK is byte-identical, else its own copies (`packages.add_model_files`). Either way the
    model is linked to the build with the parts this download had. Returns the
    build and the split names added to an existing one (empty for a new build).
    """
    from app.artifacts.bundles import inspect
    from app.services import packages as package_service

    bundle = inspect(data)
    parts = [p.info.split_name for p in bundle.parts
             if p.role.value == "split" and p.info is not None and p.info.split_name]
    package = session.scalar(select(AppPackage).where(AppPackage.package_name == bundle.package_name))
    existing = None
    if package is not None:
        existing = next((v for v in package.versions if v.version_code == bundle.version_code), None)
    added: list[str] = []
    if existing is not None:
        result = package_service.add_model_files(session, storage, existing, data)
        added = result.added + [f"{name} (its own copy)" for name in result.variants]
        digests = result.digests
        logger.info("%s %s already held; added splits %s, own copies %s for %s",
                    bundle.package_name, bundle.version_code, result.added, result.variants, key)
        version = existing
    else:
        version = package_service.ingest(session, storage, data).version
        version.source = source
        version.source_url = source_url
        version.downloaded_as = (downloaded_as or "")[:128] or None
        digests = [f.artifact_sha256 for f in version.files]
    model = session.scalar(select(PlayDeviceProfile.model).where(PlayDeviceProfile.model_key == key)) or key
    link(session, model, version, parts=parts, files=digests, fetch_id=fetch_id, now=now)
    session.flush()
    return version, added
