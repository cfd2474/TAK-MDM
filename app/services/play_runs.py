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

"""Play update runs in the background, with a live list (W519 C6).

Operator: "a modal pops up, but because of the nature of the status bar with
google play, we dont see progress ... can we establish a process to update apps
in the background, or update the modal to establish a list of apps that need
updates and the status of each step?"

Both. A run (Update All Play Apps, or one app for All my models) runs in a thread
and writes one row per app and device model as it goes: waiting, asking Google
Play, queued, downloading (bytes so far: Play states no size), adding to the
library, then done, up to date, not offered or failed. The Apps page reads the
rows, so it shows the run live, after the page is closed and opened again, and
whichever worker answers.

⚠️ **The rows are written in their own sessions.** The run's work commits per
model and rolls back a model's failure; status written in that session would be
rolled back with it, and the page would never see "failed".

⚠️ **One run at a time.** Two would download the same apps twice and compete for
one link. Starting while one runs answers with the running one.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from collections.abc import Iterable
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db.models import PlayUpdateItem, PlayUpdateRun

logger = logging.getLogger(__name__)

#: How each status reads on the page.
LABELS = {
    "waiting": "Waiting",
    "asking": "Asking Google Play",
    "queued": "Queued",
    "downloading": "Downloading",
    "storing": "Adding to the library",
    "done": "Done",
    "up_to_date": "Up to date",
    "older_offer": "Play serves older",
    "not_offered": "Not offered",
    "failed": "Failed",
    "stopped": "Stopped",
}
#: Statuses that are finished.
FINAL = {"done", "up_to_date", "older_offer", "not_offered", "failed", "stopped"}
#: W529: how often a run looks at whether it was stopped, at most.
STOP_CHECK_EVERY = 1.0
#: At most one byte-count write per item per this many seconds.
BYTES_EVERY = 1.0


class AlreadyRunning(Exception):
    """A run is going already; it is the one to watch."""

    def __init__(self, run: PlayUpdateRun):
        super().__init__("a Play update is running already")
        self.run = run


class RunStopped(Exception):
    """W529: an operator stopped the run; the work ends at its next step."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def running(session: Session) -> PlayUpdateRun | None:
    return session.scalar(select(PlayUpdateRun).where(PlayUpdateRun.state == "running")
                          .order_by(PlayUpdateRun.started_at.desc()).limit(1))


def latest(session: Session) -> PlayUpdateRun | None:
    return session.scalar(select(PlayUpdateRun).order_by(PlayUpdateRun.started_at.desc()).limit(1))


def start(session: Session, kind: str, *, package_name: str | None = None,
          started_by: str | None = None) -> PlayUpdateRun:
    """Record a new run, or raise `AlreadyRunning` with the one going."""
    current = running(session)
    if current is not None:
        raise AlreadyRunning(current)
    run = PlayUpdateRun(kind=kind, package_name=package_name, state="running",
                        started_at=_now(), started_by=started_by)
    session.add(run)
    session.commit()
    return run


def stop(session: Session, run_id: uuid.UUID, *, stopped_by: str | None) -> PlayUpdateRun | None:
    """W529 "Stop updates": end a running run now. None when it is not running.

    The page and a new run see "stopped" at once. The work thread notices at its
    next step (`Recorder.check`). ⚠️ A Google Play download already under way is
    a separate program (apkeep) that cannot be interrupted; it finishes or times
    out in the background, and its file is then thrown away, not stored.
    """
    run = session.get(PlayUpdateRun, run_id)
    if run is None or run.state != "running":
        return None
    run.state, run.finished_at = "stopped", _now()
    run.error = f"Stopped by {stopped_by}." if stopped_by else "Stopped."
    session.execute(
        update(PlayUpdateItem)
        .where(PlayUpdateItem.run_id == run_id, PlayUpdateItem.status.not_in(FINAL))
        .values(status="stopped", detail="Stopped before this step finished", updated_at=_now())
    )
    session.commit()
    return run


def interrupt_stale(session: Session) -> int:
    """At startup: a run still "running" died with the last process."""
    result = session.execute(
        update(PlayUpdateRun).where(PlayUpdateRun.state == "running")
        .values(state="interrupted", finished_at=_now(),
                error="The server restarted during the run. Press the button again.")
    )
    return result.rowcount or 0


class Recorder:
    """Writes a run's rows as the work goes, each write in its own session."""

    def __init__(self, session_factory, run_id: uuid.UUID):
        self._factory = session_factory
        self.run_id = run_id
        self._last_bytes: dict[tuple[str, str], float] = {}
        self._stopped = False
        self._stop_checked = 0.0

    def stopped(self) -> bool:
        """W529: whether the run was stopped; read at most once a second, then kept."""
        if self._stopped:
            return True
        now = time.monotonic()
        if now - self._stop_checked < STOP_CHECK_EVERY:
            return False
        self._stop_checked = now
        try:
            with self._factory() as session:
                state = session.scalar(select(PlayUpdateRun.state).where(PlayUpdateRun.id == self.run_id))
        except Exception:  # noqa: BLE001 - a failed read is not a stop
            logger.warning("play run %s: stop check failed", self.run_id, exc_info=True)
            return False
        self._stopped = state == "stopped"
        return self._stopped

    def check(self) -> None:
        """Raise `RunStopped` when the run was stopped. Call it between steps."""
        if self.stopped():
            raise RunStopped()

    def plan(self, rows: Iterable[tuple[str, str, str, str]], status: str = "waiting") -> None:
        """Add one row per `(package, label, model_key, model_label)`."""
        if self._stopped:
            return
        with self._factory() as session:
            for package, label, key, model_label in rows:
                session.add(PlayUpdateItem(run_id=self.run_id, package_name=package, label=label[:255],
                                           model_key=key, model_label=model_label[:255],
                                           status=status, updated_at=_now()))
            session.commit()

    def set(self, package: str | None, model_key: str | None, status: str, *,
            version_code: int | None = None, version_name: str | None = None,
            detail: str | None = None, nbytes: int | None = None, only_open: bool = False) -> None:
        """Move the matching rows on. `None` matches every package (or model).

        Nothing is written once the run was stopped: its rows say "Stopped".
        """
        if self.stopped():
            return
        values: dict = {"status": status, "updated_at": _now()}
        if version_code is not None:
            values["version_code"] = version_code
        if version_name is not None:
            values["version_name"] = version_name[:128]
        if detail is not None:
            values["detail"] = detail
        if nbytes is not None:
            values["bytes"] = nbytes
        query = update(PlayUpdateItem).where(PlayUpdateItem.run_id == self.run_id)
        if package is not None:
            query = query.where(PlayUpdateItem.package_name == package)
        if model_key is not None:
            query = query.where(PlayUpdateItem.model_key == model_key)
        if only_open:
            query = query.where(PlayUpdateItem.status.not_in(FINAL))
        try:
            with self._factory() as session:
                session.execute(query.values(**values))
                session.commit()
        except Exception:  # noqa: BLE001 - a status write never stops the run
            logger.warning("play run %s: status write failed", self.run_id, exc_info=True)

    def downloaded(self, package: str, model_key: str, nbytes: int) -> None:
        """Bytes so far, written at most once a second per row."""
        now = time.monotonic()
        key = (package, model_key)
        if now - self._last_bytes.get(key, 0.0) < BYTES_EVERY:
            return
        self._last_bytes[key] = now
        self.set(package, model_key, "downloading", nbytes=nbytes)

    def finish(self, state: str, error: str | None = None) -> None:
        with self._factory() as session:
            run = session.get(PlayUpdateRun, self.run_id)
            # W529: a stopped run keeps its "stopped", whoever stopped it.
            if run is not None and run.state == "running":
                run.state, run.finished_at, run.error = state, _now(), error
            session.commit()


# --- starting a run ----------------------------------------------------------

def _thread(work) -> None:
    threading.Thread(target=work, daemon=True, name="play-update").start()


def start_update_all(session, session_factory, storage, play, *, started_by: str | None = None,
                     runner=None) -> PlayUpdateRun:
    """Update All Play Apps, in the background."""
    from app.services import fleet_download

    run = start(session, "all", started_by=started_by)
    recorder = Recorder(session_factory, run.id)

    def work(work_session):
        return fleet_download.update_all(work_session, storage, play, recorder=recorder)

    (runner or _thread)(lambda: _run(session_factory, recorder, work))
    return run


def start_app(session, session_factory, storage, play, *, package_name: str, label: str,
              started_by: str | None = None, runner=None) -> PlayUpdateRun:
    """One app for All my models, in the background."""
    from app.services import fleet_download, model_builds

    run = start(session, "app", package_name=package_name, started_by=started_by)
    recorder = Recorder(session_factory, run.id)
    models = fleet_download.download_targets(session)
    recorder.plan((package_name, label, key, model_builds.model_label(model)) for key, model in models.items())

    def work(work_session):
        return fleet_download.fetch_app(work_session, storage, package_name, play, models=models,
                                        recorder=recorder)

    (runner or _thread)(lambda: _run(session_factory, recorder, work))
    return run


def start_models(session, session_factory, storage, play, needs, *, runner=None) -> PlayUpdateRun:
    """W521: download apps for models that have no build of their own, in the background.

    `needs` are `model_fetch.Need`s; each joins the fleet download its policy pins.
    """
    from app.services import fleet_download, model_builds

    run = start(session, "model", started_by="ATLAS (new device model)")
    recorder = Recorder(session_factory, run.id)
    recorder.plan((n.package_name, n.label, key, model_builds.model_label(model))
                  for n in needs for key, model in n.models.items())

    def work(work_session):
        results = []
        for need in needs:
            results += fleet_download.fetch_app(work_session, storage, need.package_name, play,
                                                models=need.models, fetch_id=need.fetch_id,
                                                recorder=recorder)
        return results

    (runner or _thread)(lambda: _run(session_factory, recorder, work))
    return run


def start_system_check(session, session_factory, lookup, *, started_by: str | None = None,
                       runner=None) -> PlayUpdateRun:
    """W524: ask Google Play what it offers each model for its system apps, in the background."""
    from app.services import model_builds, system_app_report

    run = start(session, "system", started_by=started_by)
    recorder = Recorder(session_factory, run.id)
    models = sorted(system_app_report.system_packages_by_model(session))
    recorder.plan(("*", "System apps", key, model_builds.model_label(key)) for key in models)

    def work(work_session):
        system_app_report.check(work_session, lookup, recorder=recorder)
        return []

    (runner or _thread)(lambda: _run(session_factory, recorder, work))
    return run


def start_system_updates(session, session_factory, storage, lookup, play, todo, *, runner=None) -> PlayUpdateRun:
    """W526: keep chosen system apps' builds current for each model, in the background."""
    from datetime import datetime, timezone

    from app.services import model_builds, system_app_updates

    run = start(session, "sysupd", started_by="ATLAS (system apps)")
    recorder = Recorder(session_factory, run.id)
    recorder.plan((name, name, key, model_builds.model_label(model))
                  for key, (model, names) in sorted(todo.items()) for name in sorted(names))

    def work(work_session):
        return system_app_updates.update(work_session, storage, lookup, play, todo,
                                         now=datetime.now(timezone.utc), recorder=recorder)

    (runner or _thread)(lambda: _run(session_factory, recorder, work))
    return run


def _run(session_factory, recorder: Recorder, work) -> None:
    """Run the work; a model's failure is its row, the run's own is the run's."""
    from app.services import effective_policy as eff

    session = session_factory()
    try:
        results = work(session)
        models = [m for r in results for m in getattr(r, "models", [r])]
        if any(m.ok and (m.new_build or m.added) for m in models):
            # W394: devices on "Always the newest build" follow the library.
            eff.invalidate_all(session)
            session.commit()
        failed = [m for m in models if not m.ok]
        if models and len(failed) == len(models):
            recorder.finish("failed", failed[0].error)
        else:
            recorder.finish("done")
    except RunStopped:
        # W529: the stop has already written the run and its rows.
        session.rollback()
        logger.info("play run %s stopped", recorder.run_id)
    except Exception as exc:  # noqa: BLE001 - the message is the whole point
        session.rollback()
        logger.warning("play run %s failed", recorder.run_id, exc_info=True)
        recorder.set(None, None, "failed", detail="The run stopped: " + (str(exc) or exc.__class__.__name__)[:300],
                     only_open=True)
        recorder.finish("failed", str(exc) or exc.__class__.__name__)
    finally:
        session.close()


# --- the page ----------------------------------------------------------------

def as_json(run: PlayUpdateRun | None) -> dict:
    """The run and its rows, as the Apps page polls them."""
    if run is None:
        return {"run": None, "items": []}
    items = sorted(run.items, key=lambda i: (i.label.lower(), i.model_label.lower()))
    counts: dict[str, int] = {}
    for item in items:
        counts[item.status] = counts.get(item.status, 0) + 1
    return {
        "run": {
            "id": str(run.id),
            "kind": run.kind,
            "package_name": run.package_name,
            "state": run.state,
            "started_at": run.started_at.isoformat() if run.started_at else None,
            "finished_at": run.finished_at.isoformat() if run.finished_at else None,
            "started_by": run.started_by,
            "error": run.error,
            "counts": counts,
            "total": len(items),
            "finished": sum(counts.get(s, 0) for s in FINAL),
        },
        "items": [
            {
                "package_name": i.package_name,
                "label": i.label,
                "model": i.model_label,
                "status": i.status,
                "status_label": LABELS.get(i.status, i.status),
                "version": (f"{i.version_name} ({i.version_code})" if i.version_name and i.version_code
                            else (str(i.version_code) if i.version_code else None)),
                "detail": i.detail,
                "bytes": i.bytes,
            }
            for i in items
        ],
    }
