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

"""Keep the Remote Assist app in the library from its own server (W555).

Operator, 2026-12-10: *"import the APK directly across when a policy is
added, since it requires a client app"*, and on newer builds: *"import
automatically. If the server has it, it expects it."*

So: while Remote Assist is set on this ATLAS, the library holds the build the
Remote Assist server offers. A newer build there is imported here; nothing is
ever removed, and a server offering an *older* build than the library holds
changes nothing.

⚠️ **Not only once a policy names the app.** The policy editor offers only
apps already in the library, so waiting for a policy would be circular: the
operator could never add the app. A saved policy that names the app (it
installs it, configures it, or uses ``${remote_assist.*}``) wakes the check
at once instead of at the next tick.

⚠️ **An import still deploys nothing by itself** (W139). A policy entry set
to "Always the newest build" (W394) follows it; a pinned entry stays pinned,
because that pin is the operator's explicit choice.

⚠️ **The app also updates itself from the same server** (operator: keep
both, *"they can increase the chances it gets updated properly"*), so a device
can run a newer build than the library holds for up to one check.
"""

from __future__ import annotations

import json
import logging
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.db.models import AppPackage, PolicyVersion
from app.services import audit
from app.services.app_sources.base import SourceError
from app.services.app_sources.remote_assist import APP_PACKAGE, RemoteAssistAppSource

logger = logging.getLogger(__name__)

#: How often the worker looks, besides being woken by a policy save.
TICK_SECONDS = 15 * 60
ACTION_IMPORTED = "app.imported_from_remote_assist"
ACTION_FAILED = "app.remote_assist_import_failed"
#: The audit path these system entries are filed under.
AUDIT_PATH = "/apps/remote-assist"

IMPORTED, UP_TO_DATE, NO_BUILD, OFF, FAILED = (
    "imported", "up_to_date", "no_build", "off", "failed")


@dataclass(frozen=True)
class Outcome:
    status: str
    message: str = ""
    version_code: int | None = None


# -- what is needed --------------------------------------------------------

def mentions_app(spec: object) -> bool:
    """A policy version names the Remote Assist app or its variables."""
    text = json.dumps(spec, default=str) if spec is not None else ""
    return APP_PACKAGE in text or "${remote_assist." in text


def newest_in_library(session: Session) -> int | None:
    package = session.scalar(select(AppPackage).where(AppPackage.package_name == APP_PACKAGE))
    if package is None:
        return None
    codes = [v.version_code for v in package.versions]
    return max(codes) if codes else None


# -- one pass --------------------------------------------------------------

def ensure_latest(session: Session, storage, source: RemoteAssistAppSource, *,
                  audit_import: bool = True) -> Outcome:
    """Bring the library up to the build the Remote Assist server offers.

    The operator's own "Get from Remote Assist" is audited as their request,
    so it passes ``audit_import=False``. Commits on an import; never raises.
    """
    from app.services import effective_policy, repo_import

    if not source.configured:
        return Outcome(OFF, "Remote Assist is not set on this ATLAS.")
    try:
        offer = source.latest()
    except SourceError as exc:
        return Outcome(FAILED, str(exc))
    if offer is None:
        return Outcome(NO_BUILD, "The Remote Assist server has no app build to give.")
    held = newest_in_library(session)
    if held is not None and held >= (offer.version_code or 0):
        return Outcome(UP_TO_DATE, version_code=held)

    check = repo_import.preflight(session, offer)
    if not check.ok:
        return _failed(session, offer.version_code, " ".join(check.blocking))
    try:
        version = repo_import.import_version(session, storage, source, offer, label="EUD Remote Assist")
        effective_policy.invalidate_all(session)  # W394: "newest" entries follow it
        session.commit()
    except Exception as exc:  # noqa: BLE001 - the message names the problem
        session.rollback()
        return _failed(session, offer.version_code, str(exc) or type(exc).__name__)
    shown = f"{version.version_name} ({version.version_code})" if version.version_name else str(version.version_code)
    if audit_import:
        record_audit(session, ACTION_IMPORTED,
                     f"Imported EUD Remote Assist {shown} from the Remote Assist server", str(version.id))
    logger.info("Remote Assist app %s imported from the Remote Assist server", version.version_code)
    return Outcome(IMPORTED, f"Imported EUD Remote Assist {shown}.", version.version_code)


def _failed(session: Session, version_code: int | None, message: str) -> Outcome:
    logger.warning("Remote Assist app %s not imported: %s", version_code, message)
    return Outcome(FAILED, message, version_code)


def record_audit(session: Session, action: str, summary: str, target_id: str) -> None:
    try:
        audit.record(session, actor="system", source_ip=None, method="-", path=AUDIT_PATH,
                     status_code=None,
                     description=audit.Description(action, summary, target_type="app",
                                                   target_id=target_id))
        session.commit()
    except Exception:  # noqa: BLE001 - the import stands without its log line
        session.rollback()
        logger.warning("could not audit the Remote Assist app import", exc_info=True)


# -- the worker ------------------------------------------------------------

class Worker:
    """Runs `ensure_latest` every tick, and soon after a policy save."""

    def __init__(self, session_factory: Callable[[], Session], storage,
                 source: RemoteAssistAppSource, *, tick: float = TICK_SECONDS,
                 on_outcome: Callable[[Session, Outcome], None] | None = None) -> None:
        self._session_factory = session_factory
        self._storage = storage
        self._source = source
        self._tick = tick
        self._on_outcome = on_outcome
        self._wake = threading.Event()
        self._lock = threading.Lock()
        self.last: Outcome | None = None
        self.last_at: datetime | None = None

    def wake(self) -> None:
        self._wake.set()

    def run_once(self, *, audit_import: bool = True) -> Outcome:
        # One pass at a time: the button and the thread must not import twice.
        with self._lock, self._session_factory() as session:
            outcome = ensure_latest(session, self._storage, self._source,
                                    audit_import=audit_import)
            self.last, self.last_at = outcome, datetime.now(timezone.utc)
            if self._on_outcome is not None:
                try:
                    self._on_outcome(session, outcome)
                except Exception:  # noqa: BLE001
                    session.rollback()
                    logger.warning("Remote Assist app outcome hook failed", exc_info=True)
            return outcome

    def loop(self) -> None:
        while True:
            try:
                self.run_once()
            except Exception:  # noqa: BLE001 - the thread must survive
                logger.warning("Remote Assist app check failed", exc_info=True)
            self._wake.wait(self._tick)
            self._wake.clear()


_WORKER: Worker | None = None


def worker() -> Worker | None:
    return _WORKER


def install(new: Worker | None) -> None:
    """Make `new` the process's worker (None in tests to remove it)."""
    global _WORKER
    _WORKER = new


def wake() -> None:
    if _WORKER is not None:
        _WORKER.wake()


# -- woken by a policy save ------------------------------------------------
# ⚠️ An event rather than a call at each save: policies are written by the
# editor, the API, profiles, clones and imports, and a call missed in one of
# them would be a policy whose app never arrives.

_FLAG = "remote_assist_app_wanted"


@event.listens_for(PolicyVersion, "after_insert")
def _noticed(mapper, connection, target: PolicyVersion) -> None:  # noqa: ARG001
    if _WORKER is not None and mentions_app(target.spec):
        session = Session.object_session(target)
        if session is not None:
            session.info[_FLAG] = True


@event.listens_for(Session, "after_commit")
def _committed(session: Session) -> None:
    if session.info.pop(_FLAG, False):
        wake()


@event.listens_for(Session, "after_rollback")
def _rolled_back(session: Session) -> None:
    session.info.pop(_FLAG, None)
