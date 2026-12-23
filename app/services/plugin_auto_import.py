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

"""Import the newer TAKWERX builds an update check found (W568, issue #34).

Operator decision (2026-12-18, "Let's do c2 and c3"): a TAKWERX update-check
rule may opt in to importing what it finds. Off by default; W281's "an alert
informs, never acts" still holds for every rule that does not opt in.

Why: a plugin update started inside ATAK (TAKwerx Market) needs two taps on
Android's installer and is blocked outright in a kiosk (W568 C1, verified on
the XCover6). A build in the library reaches devices on "Always the newest
build" silently, so the only step left for a person was the import.

What it imports, and only that:

- a build the check found **newer** than the library's, of a package the
  library already holds (so never a new app);
- that the catalog publishes a **checksum** for: an unverifiable download is
  never taken without a person;
- that passes `repo_import.preflight` (same signer as the library, not
  already present); `packages.ingest` checks the signer again on the file.

The new build goes to the test group first when one is set (W523), exactly as
a build Update All adds. Held and pinned builds are untouched, because a
policy that names a build keeps naming it.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from sqlalchemy.orm import Session

from app.db.models import AlertRule

log = logging.getLogger(__name__)

#: The rule config key. Stored, so do not rename.
CONFIG_KEY = "auto_import"

IMPORTED = "imported"
SKIPPED = "skipped"
FAILED = "failed"

AUDIT_PATH = "/system/plugin-auto-import"


@dataclass(frozen=True)
class Outcome:
    """What happened to one newer build."""

    package_name: str
    version_code: int | None
    result: str
    reason: str = ""
    staged: bool = False

    @property
    def sentence(self) -> str:
        """Appended to the build's line in the alert email."""
        if self.result == IMPORTED:
            return ("imported automatically; it goes to the test group first"
                    if self.staged else "imported automatically")
        return f"not imported automatically: {self.reason}"


#: (session, rule, newer builds, now) -> one Outcome per build.
Importer = Callable[[Session, AlertRule, list, datetime], list[Outcome]]


def wanted(rule: AlertRule) -> bool:
    """Has this rule opted in? Only a TAKWERX rule can."""
    return rule.config.get("source") == "takwerx" and bool(rule.config.get(CONFIG_KEY))


def importer(storage, *, source_factory=None) -> Importer:
    """The importer the scheduler and Check now use. `source_factory` is for tests."""

    def make_source(atak_version: str):
        if source_factory is not None:
            return source_factory(atak_version)
        from app.services.app_sources.takwerx import TakwerxSource

        return TakwerxSource(atak_version)

    def run(session: Session, rule: AlertRule, newer: list, now: datetime) -> list[Outcome]:
        source = make_source(rule.config["atak_version"])
        return [import_one(session, storage, source, item.build, now) for item in newer]

    return run


def import_one(session: Session, storage, source, build, now: datetime) -> Outcome:
    """Import one newer build, checked; never raises. Update all uses it too (W570).

    `build` needs `package_name`, `version_code` and `label`. Flushes inside a
    savepoint; the caller commits.
    """
    from app.services import repo_import, staged_release
    from app.services.app_sources.base import SourceError

    def skip(reason: str) -> Outcome:
        return Outcome(build.package_name, build.version_code, SKIPPED, reason)

    # ⚠️ Looked up again, never taken from the check's list (the W97 rule, as
    # on the TAKWERX tab): the URL and digest come from the catalog now.
    try:
        versions = source.versions(build.package_name)
    except SourceError as exc:
        return skip(f"the catalog could not be read ({exc})")
    chosen = next((v for v in versions if v.version_code == build.version_code), None)
    if chosen is None:
        return skip("it is no longer in the catalog")
    if not chosen.verifiable:
        return skip("the catalog publishes no checksum for it; import it by hand if you trust it")
    checks = repo_import.preflight(session, chosen)
    if not checks.ok:
        return skip(checks.blocking[0])

    savepoint = session.begin_nested()
    try:
        version = repo_import.import_version(session, storage, source, chosen,
                                             label=build.label or None)
        staged = staged_release.mark(session, version, now)
        from app.services import effective_policy as eff

        eff.invalidate_all(session)   # W394: re-evaluate devices on a new build
        savepoint.commit()
    except Exception as exc:  # noqa: BLE001 - the message is the operator's answer
        savepoint.rollback()
        log.warning("automatic import of %s %s failed: %s", build.package_name, build.version_code, exc)
        return Outcome(build.package_name, build.version_code, FAILED, str(exc) or exc.__class__.__name__)
    return Outcome(build.package_name, build.version_code, IMPORTED, staged=staged)


def audit_imports(session: Session, rule: AlertRule, outcomes: list[Outcome]) -> None:
    """One audit line per imported build, by "system"."""
    from app.services import audit

    for outcome in outcomes:
        if outcome.result != IMPORTED:
            continue
        audit.record(session, actor="system", source_ip=None, method="-", path=AUDIT_PATH,
                     status_code=None,
                     description=audit.Description(
                         "app.auto_imported",
                         f"Imported {outcome.package_name} build {outcome.version_code} "
                         f"automatically, from the alert '{rule.name}'"
                         + (" (test group first)" if outcome.staged else ""),
                         target_type="app", target_id=None))
