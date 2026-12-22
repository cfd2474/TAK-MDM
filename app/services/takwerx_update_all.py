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

""""Update all" on the TAKWERX Plugins tab (W570).

Operator: "have a button to update all apps. this button should update all
takwerx apps that are in the library".

What it imports is exactly what the tab marks **update** for the ATAK version
shown: per package the library already holds, the newest catalog build newer
than the library's (`plugin_updates.newer_builds`, the rule the pill and the
update-check email share). So it never adds an app the library does not have.

Each build goes through the checked import an update check uses
(`plugin_auto_import.import_one`): the catalog is read again (W97), a build
with no checksum is skipped, the signer must match the library's, and a test
group gets it first when one is set (W523). Each build is committed on its
own, so one failure does not undo or stop the others.

⚠️ **The run lives in this process only**, as `import_jobs` does (single
worker). One run at a time: a second press answers with the running one.
"""

from __future__ import annotations

import logging
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.services import plugin_auto_import, plugin_updates

log = logging.getLogger(__name__)

AUDIT_PATH = "/apps/takwerx/update-all"
#: A finished run is forgotten this long after it ends.
_RETENTION = timedelta(minutes=30)

WAITING = "waiting"
RUNNING = "importing"


@dataclass
class Item:
    """One build the run imports."""

    package_name: str
    label: str
    version_name: str
    version_code: int | None
    from_version: str
    #: waiting | importing | imported | skipped | failed
    state: str = WAITING
    reason: str = ""
    staged: bool = False

    def as_dict(self) -> dict:
        return {"package_name": self.package_name, "label": self.label,
                "version_name": self.version_name, "version_code": self.version_code,
                "from_version": self.from_version, "state": self.state,
                "reason": self.reason, "staged": self.staged}


@dataclass
class Run:
    id: str
    atak_version: str
    started_by: str | None
    #: running | done | failed (failed = the catalog could not be read)
    state: str = "running"
    error: str | None = None
    items: list[Item] = field(default_factory=list)
    finished_at: datetime | None = None

    def as_dict(self) -> dict:
        count = lambda s: sum(1 for i in self.items if i.state == s)  # noqa: E731
        return {"id": self.id, "atak_version": self.atak_version, "state": self.state,
                "error": self.error, "items": [i.as_dict() for i in self.items],
                "imported": count(plugin_auto_import.IMPORTED),
                "skipped": count(plugin_auto_import.SKIPPED),
                "failed": count(plugin_auto_import.FAILED)}


class AlreadyRunning(Exception):
    """A run is going already; it is the one to watch."""

    def __init__(self, run: Run):
        super().__init__("an Update all is running already")
        self.run = run


_RUNS: dict[str, Run] = {}
_LOCK = threading.Lock()


def pending(session: Session, source, atak_version: str) -> list[plugin_updates.Newer]:
    """The builds Update all would import: the rows the tab marks "update".

    Raises `SourceError` when the catalog cannot be read.
    """
    builds = [plugin_updates.CatalogBuild(e.package_name, e.label, e.display_version or e.version,
                                          e.version_code)
              for e in source.catalog()]
    return plugin_updates.newer_builds(session, builds, atak_version)


def get(run_id: str) -> Run | None:
    with _LOCK:
        return _RUNS.get(run_id)


def start(session_factory, storage, source, *, atak_version: str, started_by: str | None,
          runner=None) -> Run:
    """Begin a run in the background. `runner` lets a test run it in line."""
    with _LOCK:
        _prune_locked()
        running = next((r for r in _RUNS.values() if r.state == "running"), None)
        if running is not None:
            raise AlreadyRunning(running)
        run = Run(id=uuid.uuid4().hex, atak_version=atak_version, started_by=started_by)
        _RUNS[run.id] = run
    (runner or _thread)(lambda: _work(run, session_factory, storage, source))
    return run


def _thread(work) -> None:
    threading.Thread(target=work, daemon=True, name="takwerx-update-all").start()


def _work(run: Run, session_factory, storage, source) -> None:
    from app.services.app_sources.base import SourceError

    session = session_factory()
    try:
        try:
            newer = pending(session, source, run.atak_version)
        except SourceError as exc:
            run.error = f"The TAKWERX catalog could not be read: {exc}"
            run.state = "failed"
            return
        run.items = [Item(n.build.package_name, n.build.label or n.build.package_name,
                          n.build.version_name, n.build.version_code, n.held.version_name)
                     for n in newer]
        for item, entry in zip(run.items, newer):
            item.state = RUNNING
            outcome = plugin_auto_import.import_one(session, storage, source, entry.build,
                                                    datetime.now(timezone.utc))
            item.state, item.reason, item.staged = outcome.result, outcome.reason, outcome.staged
            if outcome.result == plugin_auto_import.IMPORTED:
                _audit(session, run, item)
            session.commit()
        run.state = "done"
    except Exception as exc:  # noqa: BLE001 - the page must not spin forever
        session.rollback()
        log.warning("TAKWERX Update all failed", exc_info=True)
        run.error = str(exc) or exc.__class__.__name__
        run.state = "failed"
    finally:
        run.finished_at = datetime.now(timezone.utc)
        session.close()


def _audit(session: Session, run: Run, item: Item) -> None:
    from app.services import audit

    audit.record(session, actor=run.started_by or "system", source_ip=None, method="POST",
                 path=AUDIT_PATH, status_code=None,
                 description=audit.Description(
                     "app.imported",
                     f"Imported {item.label} {item.version_name} ({item.package_name} build "
                     f"{item.version_code}) with TAKWERX Update all, ATAK {run.atak_version}"
                     + (" (test group first)" if item.staged else ""),
                     target_type="app", target_id=None))


def _prune_locked() -> None:
    cutoff = datetime.now(timezone.utc) - _RETENTION
    for key in [k for k, r in _RUNS.items() if r.finished_at and r.finished_at < cutoff]:
        del _RUNS[key]
