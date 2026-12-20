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

"""App package ingestion.

The server inspects what it is handed rather than trusting the uploader: package
name, version, SDK levels, and signing certificate all come from the file itself.

Two checks are enforced here specifically because the alternative is an opaque
failure on a tablet in the field:

* **Signature pinning.** Android rejects an update whose signing certificate
  differs from the installed app. Catch it at upload, where the message can say so.
* **`targetSdk` floor.** Android 16 refuses to install anything targeting below
  API 24. On device that surfaces as `INSTALL_FAILED_DEPRECATED_SDK_VERSION`.
"""

from __future__ import annotations

import json

import io
import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.artifacts.apk import ApkError, inspect_apk
from app.artifacts.bundles import InspectedBundle, PartRole, inspect
from app.artifacts.storage import ArtifactStorage
from app.services import publisher
from app.services import atak_compat, atlas_plugin, reserved_packages
from app.db.models import (
    AppPackage,
    AppPackageFile,
    AppPackageVersion,
    Artifact,
    PartRole as DbPartRole,
)

# Android 16 holds the minimum installable targetSdk at API 24, unchanged from
# Android 15. Verified 2026-08-30; revisit when the fleet moves to Android 17.
MINIMUM_TARGET_SDK = 24

_MEDIA_TYPES = {
    PartRole.BASE: "application/vnd.android.package-archive",
    PartRole.SPLIT: "application/vnd.android.package-archive",
    PartRole.OBB: "application/octet-stream",
}


class PackageError(ValueError):
    """Raised when an upload cannot be accepted."""


@dataclass(frozen=True)
class IngestResult:
    package: AppPackage
    version: AppPackageVersion
    created: bool
    signature_sha256: str | None
    provisioning_checksum: str | None
    #: W407: what became of each app this plugin build carried inside it.
    companions: tuple = ()


@dataclass(frozen=True)
class VersionComparison:
    """How an upload relates to what the library already deploys.

    Built *before* the upload is committed so the console can say what will happen
    rather than what has happened — uploading used to deploy to the whole fleet
    with no confirmation anywhere.
    """

    #: "first" | "newer" | "older" | "same"
    relation: str
    package_name: str
    version_code: int
    version_name: str | None
    #: The build currently deployed for this package, if any.
    deployed_version_code: int | None = None
    deployed_version_name: str | None = None
    #: Names of policies whose required_apps mention this package.
    policy_names: tuple[str, ...] = ()
    #: How many enrolled devices those policies reach.
    device_count: int = 0

    @property
    def would_deploy(self) -> bool:
        """Always False: an upload deploys nothing (W139).

        Kept so the console's upload dialog keeps its shape while it is being
        reworked. Devices install what their policy names, and adding a build to
        the library changes no policy.
        """
        return False


def validate(session: Session, bundle: InspectedBundle) -> AppPackage | None:
    """Refuse a bundle the library must not take, or return its package row.

    Raises `PackageError` with the reason. Also refuses a versionCode already
    uploaded, so a caller that checks first is told everything `ingest` would.
    """
    package = _validate(session, bundle)
    if package is not None and _version_row(session, package, bundle.version_code) is not None:
        raise PackageError(
            f"{bundle.package_name} version code {bundle.version_code} is already "
            "uploaded; bump versionCode to publish a new build"
        )
    return package


def _version_row(session: Session, package: AppPackage, version_code: int) -> AppPackageVersion | None:
    return session.scalar(
        select(AppPackageVersion).where(
            AppPackageVersion.package_id == package.id,
            AppPackageVersion.version_code == version_code,
        )
    )


def _validate(session: Session, bundle: InspectedBundle, storage: ArtifactStorage | None = None) -> AppPackage | None:
    if bundle.package_name == atlas_plugin.DEV_PACKAGE:
        # ⚠️ The plugin's development build (W300). It shares the production
        # build's entry class and ATAK caches plugins by class name, so a
        # device holding both runs only one of them.
        raise PackageError(
            f"{bundle.package_name} is the development build of the ATLAS ATAK "
            f"plugin. Deployments run the TPC-signed {atlas_plugin.PACKAGE}, "
            "which ships with ATLAS."
        )

    if bundle.target_sdk is not None and bundle.target_sdk < MINIMUM_TARGET_SDK:
        raise PackageError(
            f"{bundle.package_name} targets SDK {bundle.target_sdk}; Android refuses "
            f"to install anything below API {MINIMUM_TARGET_SDK} "
            f"(INSTALL_FAILED_DEPRECATED_SDK_VERSION)"
        )

    if not bundle.signature_sha256:
        raise PackageError(
            f"{bundle.package_name} has no readable signing certificate (v1, v2, or "
            "v3); an unsigned APK cannot be installed"
        )

    existing = session.scalar(
        select(AppPackage).where(AppPackage.package_name == bundle.package_name)
    )
    if existing is not None:
        # W520: an app stored before key lineages were read learns its own once.
        publisher.backfill(existing, storage)
    if (
        existing
        and existing.signature_sha256
        and not publisher.same_publisher(existing, bundle.signature_sha256, bundle.signer_lineage)
    ):
        raise PackageError(
            f"signing certificate for {bundle.package_name} does not match the "
            f"stored one (have {existing.signature_sha256[:16]}..., got "
            f"{bundle.signature_sha256[:16]}...). Android would reject this update "
            "on device; upload it under a different package or remove the existing "
            "package first."
        )
    return existing


def ingest(
    session: Session,
    storage: ArtifactStorage,
    data: bytes,
    *,
    label: str | None = None,
) -> IngestResult:
    """Inspect an APK or XAPK/APKS upload, store its parts, and record the version.

    W407: an ATAK plugin's embedded apps are ingested and linked too
    (`plugin_companions`). Only a plugin is scanned, and a plugin found inside
    one is skipped, so a companion's own assets are never read.

    ⚠️ **An upload deploys nothing** (W139). It adds a build to the library, and
    a policy names the build it wants. There used to be a `publish` argument
    deciding whether this build could be picked automatically, with a rule about
    not moving a fleet backwards; nothing is picked automatically now, so there
    is nothing for it to decide and no way for an upload to move a fleet at all.
    """
    try:
        bundle = inspect(data)
    except ApkError as exc:
        raise PackageError(str(exc)) from exc

    package = _validate(session, bundle, storage)

    if package is None:
        package = AppPackage(
            package_name=bundle.package_name,
            label=label or bundle.label,
            signature_sha256=bundle.signature_sha256,
            signature_scheme=bundle.signature_scheme,
        )
        _apply_icon(package, bundle)
        session.add(package)
        session.flush()
    else:
        # First upload may predate signature extraction; adopt it once known.
        package.signature_sha256 = package.signature_sha256 or bundle.signature_sha256
        package.signature_scheme = package.signature_scheme or bundle.signature_scheme
        # An explicit label always wins; otherwise adopt the app's own name if
        # this package never got one (W51) — a build uploaded before the name
        # could be read should not stay called by its package id forever.
        package.label = label or package.label or bundle.label
        # A newer build may ship a redesigned icon, and the app list should show
        # what the device will actually draw — so this one does replace.
        _apply_icon(package, bundle)
    # W520: the keys this build's verified lineage proves are the publisher's.
    publisher.remember(package, bundle.signer_lineage)

    existing_version = _version_row(session, package, bundle.version_code)
    if existing_version is not None:
        raise PackageError(
            f"{bundle.package_name} version code {bundle.version_code} is already "
            "uploaded; bump versionCode to publish a new build"
        )

    version = AppPackageVersion(
        package_id=package.id,
        version_code=bundle.version_code,
        version_name=bundle.version_name,
        min_sdk=bundle.min_sdk,
        target_sdk=bundle.target_sdk,
        plugin_api=bundle.plugin_api,
        # "" is a real answer — no native code, so it runs anywhere. See the
        # column's note on why that is not the same as NULL.
        abis=",".join(bundle.abis),
        # Scanned once, here, from the base part (W49). The device needs each key's
        # declared type to build a Bundle the app can actually read.
        # Read during inspection, while the resource table was already in hand
        # (W54). Falls back to a scan only for a bundle that predates that.
        declared_config=json.dumps(
            bundle.base.info.declared_config
            if bundle.base.info is not None and bundle.base.info.declared_config
            else _declared_config_of(bundle.base.data)
        ),
        # W357: each bundle's own settings, from the same pass where possible.
        declared_bundles=json.dumps(
            bundle.base.info.declared_bundles
            if bundle.base.info is not None and bundle.base.info.declared_config
            else _declared_bundles_of(bundle.base.data)
        ),
    )
    session.add(version)
    session.flush()

    for part in bundle.parts:
        _store_part(session, storage, version, part)

    session.flush()
    # The versions collection was loaded before this one existed, and the new row was
    # added by foreign key rather than through the relationship. Reload so callers
    # see the full, correctly ordered set.
    session.refresh(package)

    companions: tuple = ()
    # W569: ATAK declares `plugin-api` too, and is never a plugin
    # (`atak_compat.plugin_packages`). The apps inside ATAK are ATAK's own
    # tools, not companions: read as companions they were installed on every
    # device and given kiosk tiles nobody placed (issue #35).
    if bundle.plugin_api and not atak_compat.is_atak(bundle.package_name):
        from app.services import plugin_companions

        version.companions_scanned = True
        companions = plugin_companions.attach(
            session,
            version,
            bundle.package_name,
            bundle.base.data,
            admit=validate,
            ingest=lambda data: ingest(session, storage, data).version,
        )

    return IngestResult(
        package=package,
        version=version,
        created=True,
        signature_sha256=bundle.signature_sha256,
        provisioning_checksum=bundle.base.info.provisioning_checksum if bundle.base.info else None,
        companions=companions,
    )


def delete_version(
    session: Session, storage: ArtifactStorage, version: AppPackageVersion
) -> int:
    """Delete a version, removing blobs no other version still references.

    ⚠️ **Not the newest build of ATLAS's own apps (W286).** That build is
    what `/provisioning/agent.apk` serves and what the provisioning QR's
    checksum is taken from, and the launcher's is what a multi-app kiosk runs
    (`newest_base_sha`). Older builds -- one pair arrives with every release --
    stay prunable.
    """
    package = version.package
    if (
        package is not None
        and reserved_packages.is_reserved(package.package_name)
        and package.latest_version is version
    ):
        raise PackageError(
            f"{reserved_packages.why_kept(package.package_name)} Its newest build "
            f"({version.version_code}) is the one in use; older builds can be removed."
        )
    # ⚠️ The plugin keeps one build per ATAK line (W300), and a device on 5.6
    # runs the 5.6 build however new the 5.8 one is. "Newest overall" would
    # leave every line but the top one deletable.
    if (
        package is not None
        and package.package_name == atlas_plugin.PACKAGE
        and atlas_plugin.is_line_newest(session, version)
    ):
        raise PackageError(
            f"{reserved_packages.why_kept(package.package_name)} Build "
            f"{version.version_code} is the newest for its ATAK version and is "
            "the one devices on that version run; older builds can be removed."
        )
    digests = [file.artifact_sha256 for file in version.files]
    digests += [file.artifact_sha256 for file in version.variant_files]  # W519 C5
    session.delete(version)
    session.flush()

    removed = 0
    for digest in set(digests):
        from app.db.models import AppPackageVariantFile

        still_used = session.scalar(
            select(AppPackageFile).where(AppPackageFile.artifact_sha256 == digest).limit(1)
        ) or session.scalar(
            select(AppPackageVariantFile).where(AppPackageVariantFile.artifact_sha256 == digest).limit(1)
        )
        if still_used is not None:
            continue  # shared with another version — content addressing at work
        artifact = session.get(Artifact, digest)
        if artifact is not None:
            session.delete(artifact)
        if storage.delete(digest):
            removed += 1

    session.flush()
    return removed


def delete_package(
    session: Session, storage: ArtifactStorage, package: AppPackage
) -> int:
    """Delete a package and every version, freeing blobs nothing else references.

    ⚠️ Refused for ATLAS's own agent and launcher (W286): the console hides
    the button, and this is the rule behind it, for the API as much as the page.
    """
    if reserved_packages.is_reserved(package.package_name):
        raise PackageError(reserved_packages.why_kept(package.package_name))
    digests = {
        file.artifact_sha256
        for version in package.versions
        for file in (*version.files, *version.variant_files)  # W519 C5
    }

    # One cascade removes every version and file; looping delete_version() here
    # would delete the same rows twice (the ORM cascade also fires) and warn.
    session.delete(package)
    session.flush()

    from app.db.models import AppPackageVariantFile

    removed = 0
    for digest in digests:
        still_used = session.scalar(
            select(AppPackageFile).where(AppPackageFile.artifact_sha256 == digest).limit(1)
        ) or session.scalar(
            select(AppPackageVariantFile).where(AppPackageVariantFile.artifact_sha256 == digest).limit(1)
        )
        if still_used is not None:
            continue
        artifact = session.get(Artifact, digest)
        if artifact is not None:
            session.delete(artifact)
        if storage.delete(digest):
            removed += 1

    session.flush()
    return removed


def by_app_name(packages):
    """Library packages in the order an operator reads them: by the name shown
    (`label`, else the package name), case ignored, the package name breaking
    a tie (W401 the Apps library, W403 the policy editor's pickers). One
    definition, so the two pages cannot drift apart."""
    return sorted(packages, key=lambda p: ((p.label or p.package_name).casefold(), p.package_name))


def resolve_for_policy(
    session: Session, package_name: str, *, min_version_code: int | None = None
) -> AppPackageVersion | None:
    """Always None. A policy entry that names no build deploys nothing (W139).

    ⚠️ **This used to be the automatic-selection path** — "newest published
    build at or above the floor" — and it is deliberately empty rather than
    deleted, so that an entry carrying only a `min_version_code` resolves the
    same way as one carrying nothing: to a reason, not to a build.

    ⚠️ **"Newest" would have been the obvious replacement and is the dangerous
    one.** The console's own library had two packages whose every build was
    held, one of them named by an unpinned policy entry. Under "newest" the
    deletion of a column would have installed Chrome across the fleet at the
    next check-in. Nothing is chosen on an operator's behalf any more; an entry
    with no build named is incomplete, and says so.

    `min_version_code` is accepted so stored specs still validate.
    """
    return None


def newest_base_sha(session: Session, package_name: str) -> str | None:
    """The base APK of this package's newest build, or None if there is none.

    ⚠️ **This is the automatic selection W139 removed, and it exists for
    ATLAS's own shipped apps only: the ATLAS launcher** (W196) **and the ATLAS
    filter** (W369), both from `dist/` by the same argument below. Read
    `resolve_for_policy` above for why nothing is chosen on an operator's
    behalf any more — a policy naming an app whose newest library build was
    something nobody intended nearly installed Chrome across a fleet.

    The launcher is not that. `dist/atlas-launcher.apk` is shipped by ATLAS and
    loaded by `seed-packages`, so there is no "which build did they mean"
    question to get wrong, and the alternative — asking an operator to pick a
    build for ATLAS's own launcher — is a step they cannot reason about and will
    forget. Forgetting it means a multi-app kiosk that silently does not
    engage, which is the bug this function was written to fix.

    ⚠️ Do not reach for this for an operator's app. If a second caller ever
    seems to want it, the thing being asked for is W139 back again.

    ⚠️ The `BASE` filter is an **equivalent mutant today** and is kept
    anyway: `ingest` happens to write the base part first, so "the first file"
    and "the base" are the same answer and a sweep cannot tell them apart.
    Nothing declares that ordering. A split is not something `PackageInstaller`
    can start from, so if the order ever changes the kiosk fails again one layer
    down, with a less legible error than the one this function was written to
    fix.
    """
    package = session.scalar(
        select(AppPackage).where(AppPackage.package_name == package_name)
    )
    version = package.latest_version if package is not None else None
    if version is None:
        return None
    return next(
        (f.artifact_sha256 for f in version.files),
        None,
    )


def has_builds(session: Session, package_name: str) -> bool:
    """Whether the library holds any build of this package at all.

    Separates "you have not uploaded this app" from "you have it but no policy
    entry names a build" — two failures with the same symptom and different
    fixes.
    """
    package = session.scalar(
        select(AppPackage).where(AppPackage.package_name == package_name)
    )
    return bool(package and package.versions)


def newest(session: Session, package: AppPackage) -> AppPackageVersion | None:
    """The most recent build in the library, or None if there are none.

    ⚠️ **For reading metadata, never for deciding what to deploy.** Callers want
    a representative build to pull an icon, a label, an activity list or a
    declared-config schema out of, and the newest is the best guess at what the
    app currently looks like. What a *device* installs is whatever its policy
    names, which is a different question with a different answer.
    """
    return max(package.versions, key=lambda v: v.version_code, default=None)


def compare_upload(session: Session, data: bytes, storage: ArtifactStorage | None = None) -> VersionComparison:
    """What this upload would do, without committing anything.

    Inspects the bytes and reads the library, so the console can present the
    decision *before* it is taken. Raises the same `PackageError`s `ingest` would,
    so an upload that cannot be accepted is rejected here rather than after the
    operator has answered a question about it.
    """
    try:
        bundle = inspect(data)
    except ApkError as exc:
        raise PackageError(str(exc)) from exc

    package = _validate(session, bundle, storage)
    if package is None:
        return VersionComparison(
            relation="first",
            package_name=bundle.package_name,
            version_code=bundle.version_code,
            version_name=bundle.version_name,
        )

    duplicate = any(v.version_code == bundle.version_code for v in package.versions)
    # The newest build in the library, purely so the console can say "this is
    # older than what you already have". It is not what anything deploys.
    deployed = newest(session, package)
    if duplicate:
        relation = "same"
    elif deployed is None or bundle.version_code > deployed.version_code:
        relation = "newer"
    else:
        relation = "older"

    policy_names, device_count = _reach_of(session, bundle.package_name)
    return VersionComparison(
        relation=relation,
        package_name=bundle.package_name,
        version_code=bundle.version_code,
        version_name=bundle.version_name,
        deployed_version_code=deployed.version_code if deployed else None,
        deployed_version_name=deployed.version_name if deployed else None,
        policy_names=policy_names,
        device_count=device_count,
    )


def _reach_of(session: Session, package_name: str) -> tuple[tuple[str, ...], int]:
    """Policies naming this package, and how many devices they reach.

    Read from each policy's **current** version only. Older PolicyVersions are kept
    for the audit trail (D2) but are not what any device is running, so counting
    them would inflate the number an operator is asked to act on.
    """
    from app.db.models import Assignment, Policy
    from app.services import effective_policy as eff

    names: list[str] = []
    device_ids: set[uuid.UUID] = set()

    for policy in session.scalars(
        select(Policy).where(Policy.archived_at.is_(None), Policy.is_template.is_(False))
    ):
        latest = policy.latest_version
        required = ((latest.spec if latest else None) or {}).get("required_apps") or []
        if not any(entry.get("package_name") == package_name for entry in required):
            continue

        # A profile section is reached through its profile, never assigned directly
        # (W21). Naming the profile is what an operator recognises.
        names.append(policy.profile.name if policy.profile else policy.name)

        if policy.profile_id is not None:
            device_ids |= eff.devices_affected_by_profile(session, policy.profile_id)
        else:
            for assignment in session.scalars(
                select(Assignment).where(Assignment.policy_id == policy.id)
            ):
                device_ids |= eff.devices_targeted_by(session, assignment)

    return tuple(sorted(set(names))), len(device_ids)


def _declared_config_of(base_apk: bytes) -> dict[str, int]:
    """`{key: restrictionType}` for a base APK's top-level managed configuration.

    Types only — titles and defaults are for the editor, but the device needs the
    type and nothing else: it is what turns the operator's "300" into an int the
    app can read rather than a string it silently ignores.
    """
    from app.artifacts.app_restrictions import discover

    found = discover(base_apk, "")
    return {key.key: key.restriction_type for key in found.keys}


def _declared_bundles_of(base_apk: bytes) -> dict[str, dict[str, int]]:
    """`{bundle: {child: restrictionType}}` for a base APK (W357)."""
    from app.artifacts.app_restrictions import bundle_types, discover

    return bundle_types(discover(base_apk, "").keys)


def declared_bundles(
    session: Session, version: AppPackageVersion, storage: ArtifactStorage
) -> dict[str, dict[str, int]]:
    """Each bundle's declared settings (W357), scanning once if it predates W357.

    Like `declared_config`, NULL means never scanned. ⚠️ Only call this when a
    configured key really is a bundle: a backfill reads the whole base APK, and
    Gboard's is 88 MB.
    """
    if version.declared_bundles is not None:
        try:
            return json.loads(version.declared_bundles)
        except ValueError:
            return {}

    base = next((f for f in version.files if f.role is PartRole.BASE), None)
    if base is None:
        return {}
    try:
        with storage.open(base.artifact_sha256) as handle:
            found = _declared_bundles_of(handle.read())
    except Exception:  # noqa: BLE001 — a missing blob must not fail a check-in
        return {}

    version.declared_bundles = json.dumps(found)
    session.flush()
    return found


def declared_config(
    session: Session, version: AppPackageVersion, storage: ArtifactStorage
) -> dict[str, int]:
    """The version's declared configuration, scanning once if it predates W49.

    NULL means never scanned, which is not the same as "declares nothing" — an app
    that genuinely declares nothing stores an empty object. Without that
    distinction every un-scanned build would look like an app with no
    configuration, and the difference is invisible from the outside.
    """
    if version.declared_config is not None:
        try:
            return json.loads(version.declared_config)
        except ValueError:
            return {}

    base = next((f for f in version.files if f.role is PartRole.BASE), None)
    if base is None:
        return {}
    try:
        with storage.open(base.artifact_sha256) as handle:
            declared = _declared_config_of(handle.read())
    except Exception:  # noqa: BLE001 — a missing blob must not fail a check-in
        return {}

    version.declared_config = json.dumps(declared)
    session.flush()
    return declared


def _apply_icon(package: AppPackage, bundle: InspectedBundle) -> None:
    """Record an extracted launcher icon on the package.

    ⚠️ Only when one was found. An APK whose icon is a vector drawable yields
    None, and that must leave an existing icon alone rather than blanking it —
    otherwise re-uploading a build with an unreadable icon would erase a good one.
    """
    if bundle.icon is None:
        return
    package.icon_data = bundle.icon.data
    package.icon_media_type = bundle.icon.media_type
    package.icon_adaptive = bundle.icon.adaptive


def backfill_labels(session: Session, storage: ArtifactStorage) -> int:
    """Give a display name and icon to packages uploaded before either was read.

    Chrome went in as `com.android.chrome` because the name was never looked for
    (W51), and nothing had an icon until W53. Re-reading the base APK fixes both
    without asking the operator to upload 130 MB again — and reads it **once**,
    because the name and the icon are two questions about the same file.

    ⚠️ Only fills a **missing** label. An operator who typed their own name meant
    it, and a convenience pass must not overwrite a deliberate choice. The icon
    has no such rule: it is never operator-supplied, so a package missing one
    simply gets it.

    A version whose blob has gone is skipped rather than failing the run — this is
    a convenience pass, not a migration.
    """
    from app.artifacts.bundles import inspect_single_apk
    from app.artifacts.storage import ArtifactNotFound

    filled = 0
    needs_label = (AppPackage.label.is_(None)) | (AppPackage.label == AppPackage.package_name)
    # Filtering on `icon_media_type` rather than `icon_data`: both are equivalent
    # as SQL, but the small column is also what the loop below tests, and that one
    # would otherwise load a deferred blob per package just to see if it is there.
    candidates = session.scalars(
        select(AppPackage).where(needs_label | AppPackage.icon_media_type.is_(None))
    ).all()
    for package in candidates:
        version = newest(session, package)
        if version is None:
            continue
        # ⚠️ Before the read, not after. This APK has already given up everything
        # it has; an app whose icon is a vector drawable can never satisfy the
        # `icon_media_type IS NULL` clause above, so without this check its base
        # APK is re-read in full at every boot, forever, to produce nothing.
        # Outlook is 172 MB and costs 1.4 s and 356 MB of heap per attempt.
        if package.icon_source_version_id == version.id:
            continue
        base = next((f for f in version.files if f.role is PartRole.BASE), None)
        if base is None:
            continue
        try:
            with storage.open(base.artifact_sha256) as handle:
                found = inspect_single_apk(handle.read())
        except (ArtifactNotFound, ApkError, OSError):
            continue

        # Recorded whatever the outcome — the point is that it was attempted.
        package.icon_source_version_id = version.id

        changed = False
        # ⚠️ The base APK alone. A *referenced* label now resolves through the
        # resource table, but an XAPK whose name lived only in the container's
        # manifest.json still cannot be recovered — that file is not kept after
        # ingest — so such a package keeps its package name until re-uploaded.
        if found.label and (not package.label or package.label == package.package_name):
            package.label = found.label
            changed = True
        if package.icon_media_type is None and found.icon is not None:
            _apply_icon(package, found)
            changed = True
        if changed:
            filled += 1

    session.flush()
    return filled


def backfill_plugin_api(session: Session, storage: ArtifactStorage) -> int:
    """Fill `plugin_api` on versions uploaded before it was recorded.

    Re-reads each base APK's manifest. A version whose artifact has gone is skipped
    rather than failing the run — this is a convenience pass, not a migration, and
    one missing blob should not stop the rest.
    """
    from app.artifacts.apk import ApkError, inspect_apk
    from app.artifacts.storage import ArtifactNotFound

    filled = 0
    for version in session.scalars(
        select(AppPackageVersion).where(AppPackageVersion.plugin_api.is_(None))
    ):
        base = next((f for f in version.files if f.role is PartRole.BASE), None)
        if base is None:
            continue
        try:
            with storage.open(base.artifact_sha256) as handle:
                info = inspect_apk(handle.read())
        except (ArtifactNotFound, ApkError, OSError):
            # A blob that has been deleted, or an archive that no longer parses.
            # This is a convenience pass, not a migration: one bad row must not
            # stop the rest.
            continue
        if info.plugin_api:
            version.plugin_api = info.plugin_api
            filled += 1
    session.flush()
    return filled


def backfill_abis(session: Session, storage: ArtifactStorage) -> int:
    """Fill `abis` on versions uploaded before anything read `lib/` (W96).

    ⚠️ **Reads every part, not just the base.** A split app often keeps all its
    native code in a split — the operator's Chrome bundle is exactly that — so a
    base-only pass would write "" and claim the whole app runs anywhere, which is
    the failure this column exists to prevent.

    ⚠️ **A version whose blobs are all unreadable is left NULL.** Writing "" there
    would turn "the file is gone" into "it installs on any device". Skipping a
    row costs nothing; the console keeps saying *not scanned*, which is true.
    """
    import io as _io
    import zipfile as _zipfile

    from app.artifacts.apk import native_abis
    from app.artifacts.storage import ArtifactNotFound

    filled = 0
    for version in session.scalars(
        select(AppPackageVersion).where(AppPackageVersion.abis.is_(None))
    ):
        found: set[str] = set()
        read_any = False
        for part in version.files:
            # An OBB is data, not code; it has no manifest and no lib/.
            if part.role is PartRole.OBB:
                continue
            try:
                with storage.open(part.artifact_sha256) as handle:
                    data = handle.read()
                with _zipfile.ZipFile(_io.BytesIO(data)) as archive:
                    found |= set(native_abis(data, archive))
                read_any = True
            except (ArtifactNotFound, _zipfile.BadZipFile, OSError):
                continue

        if read_any:
            version.abis = ",".join(sorted(found))
            filled += 1

    session.flush()
    return filled


def get_by_id(session: Session, package_id: uuid.UUID) -> AppPackage | None:
    return session.get(AppPackage, package_id)


@dataclass(frozen=True)
class AgentBuildFacts:
    """What the agent APK on this server says about itself.

    Both facts come from one inspection of one file: the build that
    `/api/v1/provisioning/agent.apk` actually serves. Reading them separately
    would mean opening the same archive twice for a byte-identical answer.
    """

    receivers: tuple[str, ...]
    signature_checksum: str | None
    #: SHA-256 of the served file itself (the storage key is the content hash).
    sha256: str


def agent_build_facts(
    session: Session, storage: ArtifactStorage, package_name: str
) -> AgentBuildFacts | None:
    """Facts about the latest build of a package, or None if nothing is uploaded.

    Used to check a provisioning payload against the APK the device will really
    download: that it names an admin receiver the APK contains, and that it
    carries that APK's own signing-certificate checksum.

    ⚠️ **This is the same build `download_agent_apk` serves** — `latest_version`'s
    BASE part — which is what makes it the right source for the checksum. Android
    verifies the downloaded APK against the checksum in the QR, so a value derived
    from anywhere else is a guess about a file this server is holding.

    Returns None rather than raising when nothing is uploaded — the caller then
    has nothing to verify against, which is not an error.
    """
    package = session.scalar(
        select(AppPackage).where(AppPackage.package_name == package_name)
    )
    version = package.latest_version if package else None
    if version is None:
        return None

    base = next((f for f in version.files if f.role is DbPartRole.BASE), None)
    if base is None or not storage.exists(base.artifact_sha256):
        return None

    try:
        with storage.open(base.artifact_sha256) as handle:
            info = inspect_apk(handle.read())
    except (ApkError, OSError):
        return None
    return AgentBuildFacts(
        receivers=info.receivers,
        signature_checksum=info.provisioning_checksum,
        sha256=base.artifact_sha256,
    )


def declared_activities(
    session: Session, storage: ArtifactStorage, package_name: str
) -> list[dict[str, object]]:
    """Every activity a package's newest build declares, launchers first (W62).

    ⚠️ **Scans every part, not just the base.** Chrome's base APK declares three
    activities and none of them is its launcher — the rest live in its splits. A
    base-only scan would offer an operator a dropdown that silently omits the very
    screen they were looking for, which is worse than the text box it replaces.

    Returns `[{"name": ..., "launcher": bool}]`. Launchable activities sort first
    because a kiosk almost always wants the screen a user would normally arrive
    at; the rest follow, since some kiosk screens are deliberately not launchers.
    """
    from app.artifacts.apk import inspect_apk
    from app.artifacts.storage import ArtifactNotFound

    package = session.scalar(
        select(AppPackage).where(AppPackage.package_name == package_name)
    )
    version = newest(session, package) if package else None
    if version is None:
        return []

    names: dict[str, bool] = {}
    for part in version.files:
        if part.role is DbPartRole.OBB:
            continue  # not an APK; it has no manifest
        try:
            with storage.open(part.artifact_sha256) as handle:
                info = inspect_apk(handle.read())
        except (ArtifactNotFound, ApkError, OSError):
            continue
        for name in info.activities:
            names.setdefault(name, False)
        for name in info.launcher_activities:
            names[name] = True

    return sorted(
        ({"name": n, "launcher": is_launcher} for n, is_launcher in names.items()),
        key=lambda a: (not a["launcher"], a["name"]),
    )


# --------------------------------------------------------------------------- #
# What the shipped APKs would do if they were loaded now (W188)
#
# ⚠️ The seeder refuses an APK whose signing certificate differs from the stored
# one, which is correct — Android would reject it as an update. But the refusal
# was a line in `docker logs` and nowhere else, so an operator who changed the
# signing key saw a console reporting the *old* agent as current, no error
# anywhere, and no reason to look. Every device would go on being offered a
# build the release no longer ships.
#
# Re-derived on each render rather than recorded when the seeder ran. A stored
# warning would outlive its cause: fix the problem and the message stays until
# something clears it, which is its own kind of lie.
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class ShippedButRefused:
    """An APK in the release that the library will not accept."""

    filename: str
    package_name: str
    version_name: str
    version_code: int
    reason: str


def shipped_but_refused(session: Session, seed_dir: Path) -> list[ShippedButRefused]:
    """APKs shipped with this release that the library has not loaded, and why.

    Returns an empty list for the normal case — everything shipped is present,
    or the seed directory does not exist.

    ⚠️ Never raises. This is called while rendering a page; a malformed APK in
    `dist/` must not be able to take the admin console down, which would turn a
    warning about a stale agent into an outage.
    """
    # ⚠️ `not seed_dir` is the half that does something. A missing directory
    # needs no guard — `glob` on one yields nothing — but `Path("")` is `.`, so an
    # empty setting would quietly scan the working directory instead. A mutation
    # sweep showed the `is_dir()` half changing no outcome; it is kept only
    # because it says what the argument is meant to be.
    if not seed_dir:
        return []
    if not Path(seed_dir).is_dir():
        return []

    refused: list[ShippedButRefused] = []
    for path in sorted(Path(seed_dir).glob("*.apk")):
        try:
            bundle = inspect_apk(path.read_bytes())
        except Exception:
            # Unreadable here is not necessarily unreadable to the seeder, and
            # guessing produces a warning nobody can act on.
            continue

        stored = session.scalar(
            select(AppPackage).where(AppPackage.package_name == bundle.package_name)
        )
        if stored is None:
            # Nothing stored means nothing refused: the next seed loads it.
            continue

        have = session.scalar(
            select(AppPackageVersion).where(
                AppPackageVersion.package_id == stored.id,
                AppPackageVersion.version_code == bundle.version_code,
            )
        )
        if have is not None:
            continue

        if (
            stored.signature_sha256
            and bundle.signature_sha256
            and not publisher.same_publisher(stored, bundle.signature_sha256, bundle.signer_lineage)
        ):
            reason = (
                f"its signing certificate differs from the one already stored "
                f"({stored.signature_sha256[:16]}\u2026 vs "
                f"{bundle.signature_sha256[:16]}\u2026). Android refuses an update "
                f"signed by a different key, so the library will not take it. "
                f"With no device enrolled you can delete this package and let it "
                f"re-seed; with a fleet in the field you need a signing lineage "
                f"\u2014 see docs/AGENT-SIGNING-KEY.md."
            )
        else:
            reason = (
                "it has not been loaded into the library. Restarting the "
                "application re-runs the seeder and reports why."
            )

        refused.append(
            ShippedButRefused(
                filename=path.name,
                package_name=bundle.package_name,
                version_name=bundle.version_name or "?",
                version_code=bundle.version_code or 0,
                reason=reason,
            )
        )
    return refused


def _store_part(session: Session, storage: ArtifactStorage, version: AppPackageVersion, part) -> str:
    """Store one part's bytes and attach it to `version`. Returns its digest."""
    digest, size = storage.put(io.BytesIO(part.data))
    if session.get(Artifact, digest) is None:
        session.add(Artifact(sha256=digest, size_bytes=size, media_type=_MEDIA_TYPES[part.role]))
        session.flush()
    session.add(
        AppPackageFile(
            version_id=version.id,
            role=DbPartRole(part.role.value),
            file_name=part.file_name,
            split_name=part.info.split_name if part.info else None,
            artifact_sha256=digest,
        )
    )
    return digest


@dataclass(frozen=True)
class ModelFiles:
    """What `add_model_files` did for one model's download (W519 C5)."""

    #: Split names added to the build's own files (another model may use them too).
    added: list[str]
    #: Names of the parts kept as this model's own copy ("base", "config.xhdpi").
    variants: list[str]
    #: Every file digest this model gets, in the download's order.
    digests: list[str]


def add_model_files(
    session: Session, storage: ArtifactStorage, version: AppPackageVersion, data: bytes
) -> ModelFiles:
    """Add one model's download of `version` to it (W517, W519 C5).

    Google Play can serve two device models the same versionCode:

    - with the **same base** and different config splits (a screen density each):
      the new splits join the build's own files, and a same-named split with the
      same bytes is shared;
    - with a **different base**, or a same-named split with **different bytes**
      (seen 2026-11-28: Facebook 707615136, Maps 1068892333, Tailscale 299086440
      for the BLU View 3 against the Tab S10 FE and XCover6 Pro): those files are
      kept as this model's own copies (`AppPackageVariantFile`). With a different
      base, every one of this download's parts that the build does not already
      hold byte for byte is this model's own: they were made to go with its base.

    Returns the digests of exactly the files this model gets, so a device of it is
    sent those and nothing else (`model_builds.files_for`).

    ⚠️ **Same package, same versionCode, same signer, or nothing.** A different
    signer is a different publisher (or a substituted file); Android would refuse
    it as an update.
    """
    try:
        bundle = inspect(data)
    except ApkError as exc:
        raise PackageError(str(exc)) from exc
    if bundle.package_name != version.package.package_name or bundle.version_code != version.version_code:
        raise PackageError("the download is not this build")
    held_signer = version.package.signature_sha256 if version.package else None
    if version.package is not None:
        publisher.backfill(version.package, storage)
    if held_signer and bundle.signature_sha256 and not publisher.same_publisher(
            version.package, bundle.signature_sha256, bundle.signer_lineage):
        raise PackageError(
            f"signing certificate for {bundle.package_name} does not match the stored one "
            f"(have {held_signer[:16]}..., got {bundle.signature_sha256[:16]}...). Android would "
            "reject this update on device."
        )
    new_base = next((p for p in bundle.parts if p.role.value == "base"), None)
    held_base = next((f.artifact_sha256 for f in version.files if f.role.value == "base"), None)
    if new_base is None or held_base is None:
        raise PackageError("the download or the build has no base APK")
    same_base = _digest(new_base.data) == held_base
    own = {f.artifact_sha256 for f in version.files}
    own_names = {f.split_name for f in version.files if f.split_name}
    variants = {f.artifact_sha256 for f in version.variant_files}
    added: list[str] = []
    kept: list[str] = []
    digests: list[str] = []
    for part in bundle.parts:
        digest = _digest(part.data)
        digests.append(digest)
        if digest in own or digest in variants:
            continue  # held byte for byte already
        name = part.info.split_name if part.info else None
        if same_base and part.role.value == "split" and name and name not in own_names:
            _store_part(session, storage, version, part)
            own.add(digest)
            own_names.add(name)
            added.append(name)
            continue
        _store_variant(session, storage, version, part, digest)
        variants.add(digest)
        kept.append(name or part.role.value)
    publisher.remember(version.package, bundle.signer_lineage)  # W520
    session.flush()
    # The parts were added by id; reload the lists so callers see them.
    session.expire(version, ["files", "variant_files"])
    return ModelFiles(added=added, variants=kept, digests=digests)


def _store_variant(session: Session, storage: ArtifactStorage, version: AppPackageVersion,
                   part, digest: str) -> None:
    """Store one model's own copy of a part (W519 C5)."""
    from app.db.models import AppPackageVariantFile

    stored, size = storage.put(io.BytesIO(part.data))
    if session.get(Artifact, stored) is None:
        session.add(Artifact(sha256=stored, size_bytes=size, media_type=_MEDIA_TYPES[part.role]))
        session.flush()
    stem, dot, ext = part.file_name.rpartition(".")
    name = f"{stem}-{digest[:8]}.{ext}" if dot else f"{part.file_name}-{digest[:8]}"
    session.add(AppPackageVariantFile(
        version_id=version.id,
        role=DbPartRole(part.role.value),
        file_name=name,
        split_name=part.info.split_name if part.info else None,
        artifact_sha256=stored,
    ))


def _digest(data: bytes) -> str:
    import hashlib

    return hashlib.sha256(data).hexdigest()
