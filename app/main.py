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

import asyncio
import logging
import re
import sys
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.version import build_info
from app.security import admin_auth
from app.security import audit_trail
from app.security import headers as security_headers
from app.security import keyfiles
from app.security import sign_in_refusal
from app.security import authorization
from app.services import commands as command_service
from app.services import notifications
# W546: imported for its before_flush hook (new devices join automatic groups).
from app.services import auto_groups
from app.web import routes as web_routes

from app.api.routers import (
    admin_settings,
    app_groups,
    artifacts,
    atak_logs,
    assignments,
    checkin,
    commands,
    device_logs,
    web_activity as web_activity_router,
    atak_prefs,
    package_reports,
    effective,
    enrollment,
    files,
    inventory,
    packages,
    policies,
    policy_types,
    profiles,
    wait,
)

log = logging.getLogger(__name__)


def _make_our_logs_visible() -> None:
    """Let this application's own INFO lines reach the container log.

    ⚠️ **Without this they are discarded.** Uvicorn configures the root logger at
    WARNING, so every `log.info` written anywhere under `app.` has been going
    nowhere since the beginning — the index warm-up's "index ready", the catalog
    backfill's progress, and (the reason this was noticed) the retention sweep's
    daily line. `docker compose logs` showed the server starting and nothing else,
    which reads as a quiet, healthy server rather than as a muted one.

    ⚠️ **Raising the level is not enough, and that is the whole trap.** Uvicorn
    configures handlers on its own `uvicorn.*` loggers and leaves the **root
    logger with none**. Records from `app.` therefore propagate to a root that
    cannot print them and fall through to Python's `logging.lastResort` handler —
    which is hard-wired to WARNING. That is why this server's warnings have always
    appeared while its INFO lines never have, and why a first attempt that only
    called `setLevel` changed nothing at all.

    So the `app` tree gets a handler of its own. Uvicorn's access log is left
    alone: a line per request would bury exactly the operational lines this exists
    to surface.
    """
    logger = logging.getLogger("app")
    logger.setLevel(logging.INFO)
    # Guarded, because lifespan can run more than once in a process (a reload, or
    # a test that builds the app repeatedly) and each pass would add another
    # handler, printing every line twice, then three times.
    if not any(isinstance(h, logging.StreamHandler) for h in logger.handlers):
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("%(levelname)s [%(name)s] %(message)s"))
        logger.addHandler(handler)

#: How often the retention sweeper wakes. Daily, because retention is measured in
#: days — sweeping more often would delete the same rows a few hours earlier and
#: cost a query every time for nothing.
_RETENTION_INTERVAL_SECONDS = 24 * 60 * 60

#: How often the update-check scheduler looks for a rule whose time has come
#: (W436). A minute, because a schedule is set to the minute.
_SCHEDULE_TICK_SECONDS = 60

#: How often the dashboard's daily reading is looked for (W442). Ten minutes:
#: it is taken once a local day, and this is only how soon after midnight.
_SNAPSHOT_TICK_SECONDS = 10 * 60


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Give the change bus the serving loop.

    Writes happen in FastAPI's threadpool, but long-poll waiters are asyncio events
    on this loop, so notifications have to hop back onto it.
    """
    _make_our_logs_visible()
    notifications.bus.bind_loop(asyncio.get_running_loop())
    admin_auth.warn_if_unprotected(get_settings())
    _warn_if_device_proxy_unproven(get_settings())
    # ⚠️ Looked at on every start, because the realistic way a private key becomes
    # world-readable is not this code — it is a restore, a `cp -r` that dropped
    # the mode, or a bind mount nobody tightened. None of those announce
    # themselves (SEC_AUDIT.md S-2).
    keyfiles.warn_on_exposed_keys(get_settings().pki_dir)
    _seal_app_config_secrets(app)
    _start_catalog_backfill(app)
    _convert_scrolling_kiosks(app)
    _interrupt_play_runs(app)
    _repair_automatic_groups(app)
    _start_index_warmup(app)
    _start_location_retention(app)
    _start_web_activity_retention(app)
    _start_hardware_health_retention(app)
    _start_device_event_retention(app)
    _start_audit_retention(app)
    _start_plugin_update_check(app)
    _start_gms_updates(app)
    _start_model_fetch(app)
    _start_play_schedule(app)
    _start_dashboard_snapshots(app)
    _start_deployment_sweeper(app)
    _start_alert_sweeper(app)
    _start_release_check(app)
    _start_remote_assist_refresh(app)
    _start_remote_assist_app(app)
    yield


def _warn_if_device_proxy_unproven(settings) -> None:
    """W550: InfraTAK armed the admin proxy secret but not the device one.

    That is an InfraTAK whose module has not caught up yet, so device
    certificates are still taken from any process that can reach this
    container. Silent on a standalone install, which sets neither.
    """
    if (settings.proxy_auth_secret or "").strip() and not (settings.device_proxy_secret or "").strip():
        logging.getLogger("app").warning(
            "TAKMDM_DEVICE_PROXY_SECRET is not set: the device certificate header is "
            "trusted without proof that the device proxy wrote it. Update InfraTAK."
        )


def _start_index_warmup(app: FastAPI) -> threading.Thread | None:
    """Parse the repository indexes before anyone searches (W103).

    ⚠️ **The first search after a restart took 11.4 seconds; the second took
    0.1.** The indexes are large — 59 MB for F-Droid, 111 MB for its archive,
    14 MB for IzzyOnDroid — and parsing them is the cost, which the disk cache
    does nothing for. An operator who searched moments after a deploy saw
    "Searching…" sit there long enough to look broken, which is exactly what
    happened.

    So the cost is paid at boot, on a worker thread, where nobody is waiting for
    it. A search arriving before this finishes is not broken, merely slow — the
    same 11 seconds it used to be — because `index()` is guarded and simply loads
    what is not yet loaded.

    ⚠️ Failures are logged and swallowed. A repository being unreachable at boot
    must not stop the server: the console has four other reasons to exist, and the
    search will report the problem itself when someone actually uses it.
    """

    # ⚠️ Resolved through `dependency_overrides`, for the reason the catalog
    # backfill gives above: a background task that reads the real settings is one
    # that reaches the real network in the middle of a test run. Calling
    # `get_settings()` here did exactly that — every test session spawned a thread
    # fetching 184 MB from F-Droid, swallowed as a warning so nothing failed.
    overrides = app.dependency_overrides
    settings = overrides.get(get_settings, get_settings)()
    if not settings.warm_indexes:
        return None

    def run() -> None:
        from pathlib import Path

        from app.services.app_sources import repos

        cache = Path(str(settings.cache_dir))
        for spec in repos.KNOWN:
            if spec.kind != "fdroid":
                continue
            try:
                source = repos.build(spec.name, cache)
                if source is not None:
                    count = len(source.index().get("packages") or {})
                    log.info("index ready: %s (%d packages)", spec.label, count)
            except Exception:
                log.warning(
                    "could not warm the %s index; search will load it on demand",
                    spec.label,
                    exc_info=True,
                )

    thread = threading.Thread(target=run, name="index-warmup", daemon=True)
    thread.start()
    return thread


def _start_location_retention(app: FastAPI) -> threading.Thread | None:
    """Delete location history past its retention window, once a day (W106 C5).

    ⚠️ **This host has no cron**, which is the whole reason the job lives inside
    the application. A retention policy that depends on someone remembering to
    install a timer is a retention policy that quietly does not run — and the
    failure is invisible, because a table that keeps growing looks exactly like a
    table that is being maintained until the day someone checks.

    Runs once at boot and then every 24 hours. Both matter: a server restarted
    often would never reach a daily tick, and one running for months must not wait
    for a restart.

    ⚠️ Failures are logged and swallowed, and the thread keeps its schedule. A
    purge that fails is a table that grows for another day; a purge that takes the
    process down with it is a fleet that stops being managed.
    """
    # ⚠️ Resolved through `dependency_overrides`, for the same reason the index
    # warm-up is: a background thread that reads the real settings is one that
    # touches the real database in the middle of a test run — and this one issues
    # DELETEs, which makes it considerably worse than a slow index fetch.
    overrides = app.dependency_overrides
    settings = overrides.get(get_settings, get_settings)()
    if not settings.purge_location_history:
        return None

    def run() -> None:
        from app.db.base import SessionLocal
        from app.services import locations as location_service

        while True:
            try:
                with SessionLocal() as session:
                    window = location_service.retention_days(session)
                    removed = location_service.purge(session)
                    session.commit()
                    # ⚠️ Logged every sweep, including the ones that delete
                    # nothing — which is almost all of them. A retention job that
                    # only speaks up when it deletes is indistinguishable from one
                    # that is not running at all, and the whole failure mode here
                    # is silent: a table that keeps growing looks exactly like a
                    # table being maintained, until someone checks. One line a day
                    # is what makes "is retention actually running" answerable.
                    log.info(
                        "location retention: %d point(s) removed, keeping %s",
                        removed,
                        "everything (window is 0)" if window <= 0 else f"{window} days",
                    )
            except Exception:
                log.warning("location retention sweep failed", exc_info=True)
            time.sleep(_RETENTION_INTERVAL_SECONDS)

    thread = threading.Thread(target=run, name="location-retention", daemon=True)
    thread.start()
    return thread


def _start_web_activity_retention(app: FastAPI) -> threading.Thread | None:
    """Delete web activity past its retention window, once a day (W501).

    The pattern `_start_location_retention` established: no cron on this host,
    at boot and every 24 hours, failures logged and swallowed, one line a sweep.
    """
    overrides = app.dependency_overrides
    settings = overrides.get(get_settings, get_settings)()
    if not settings.purge_web_activity:
        return None

    def run() -> None:
        from app.db.base import SessionLocal
        from app.services import web_activity

        while True:
            try:
                with SessionLocal() as session:
                    window = web_activity.retention_days(session)
                    removed = web_activity.purge(session)
                    session.commit()
                    log.info(
                        "web activity retention: %d event(s) removed, keeping %s",
                        removed,
                        "everything (window is 0)" if window <= 0 else f"{window} days",
                    )
            except Exception:
                log.warning("web activity retention sweep failed", exc_info=True)
            time.sleep(_RETENTION_INTERVAL_SECONDS)

    thread = threading.Thread(target=run, name="web-activity-retention", daemon=True)
    thread.start()
    return thread


def _start_hardware_health_retention(app: FastAPI) -> threading.Thread | None:
    """Delete device health samples past their window, once a day (W532).

    The `_start_web_activity_retention` pattern: at boot and every 24 hours,
    failures logged and swallowed, one line a sweep.
    """
    overrides = app.dependency_overrides
    settings = overrides.get(get_settings, get_settings)()
    if not settings.purge_hardware_health:
        return None

    def run() -> None:
        from app.db.base import SessionLocal
        from app.services import hardware_health

        while True:
            try:
                with SessionLocal() as session:
                    window = hardware_health.retention_days(session)
                    removed = hardware_health.purge(session)
                    session.commit()
                    log.info(
                        "device health retention: %d sample(s) removed, keeping %s",
                        removed,
                        "everything (window is 0)" if window <= 0 else f"{window} days",
                    )
            except Exception:
                log.warning("device health retention sweep failed", exc_info=True)
            time.sleep(_RETENTION_INTERVAL_SECONDS)

    thread = threading.Thread(target=run, name="device-health-retention", daemon=True)
    thread.start()
    return thread


def _start_device_event_retention(app: FastAPI) -> threading.Thread | None:
    """Delete device events past their window, once a day (W533).

    The `_start_web_activity_retention` pattern. A device whose policy keeps
    events longer (Restrictions › Device events) keeps them longer.
    """
    overrides = app.dependency_overrides
    settings = overrides.get(get_settings, get_settings)()
    if not settings.purge_device_events:
        return None

    def run() -> None:
        from app.db.base import SessionLocal
        from app.services import device_events

        while True:
            try:
                with SessionLocal() as session:
                    window = device_events.retention_days(session)
                    removed = device_events.purge(session, longer=device_events.policy_windows(session))
                    session.commit()
                    log.info(
                        "device event retention: %d event(s) removed, keeping %s",
                        removed,
                        "everything (window is 0)" if window <= 0 else f"{window} days",
                    )
            except Exception:
                log.warning("device event retention sweep failed", exc_info=True)
            # W567 (#32): the update history's own window, in the same sweep.
            try:
                from app.services import update_history

                with SessionLocal() as session:
                    removed = update_history.purge(session)
                    session.commit()
                    if removed:
                        log.info("update history retention: %d record(s) removed", removed)
            except Exception:
                log.warning("update history retention sweep failed", exc_info=True)
            time.sleep(_RETENTION_INTERVAL_SECONDS)

    thread = threading.Thread(target=run, name="device-event-retention", daemon=True)
    thread.start()
    return thread


def _start_audit_retention(app: FastAPI) -> threading.Thread | None:
    """Prune the audit log past its retention window, once a day (W421).

    The pattern `_start_location_retention` established, for the same reasons:
    no cron on this host, at boot and every 24 hours, and a failure is logged
    and swallowed rather than taking the process down.
    """
    overrides = app.dependency_overrides
    settings = overrides.get(get_settings, get_settings)()
    if not settings.purge_audit_log:
        return None

    def run() -> None:
        from app.db.base import SessionLocal
        from app.services import audit_retention

        while True:
            try:
                with SessionLocal() as session:
                    window = audit_retention.days(session)
                    removed = audit_retention.prune(session)
                    # Every sweep, so "is retention running" is answerable.
                    log.info("audit retention: %d entr%s removed, %s", removed,
                             "y" if removed == 1 else "ies", audit_retention.describe(window))
            except Exception:
                log.warning("audit retention sweep failed", exc_info=True)
            time.sleep(_RETENTION_INTERVAL_SECONDS)

    thread = threading.Thread(target=run, name="audit-retention", daemon=True)
    thread.start()
    return thread


#: How often the main release's version is read (W499).
_RELEASE_CHECK_SECONDS = 6 * 60 * 60


def _start_release_check(app: FastAPI) -> threading.Thread | None:
    """Read the main release's version now, then every 6 hours (W499), for
    the dashboard's "update available" banner. Off when the URL is blank."""
    overrides = app.dependency_overrides
    settings = overrides.get(get_settings, get_settings)()
    url = (settings.release_check_url or "").strip()
    if not url:
        return None
    from app.services import release_check
    from app.version import build_info

    checker = release_check.ReleaseChecker(
        build_info().version, lambda: release_check.fetch_main_version(url))
    release_check.checker = checker

    def run() -> None:
        while True:
            try:
                checker.refresh()
            except Exception:
                log.warning("release check failed", exc_info=True)
            time.sleep(_RELEASE_CHECK_SECONDS)

    thread = threading.Thread(target=run, name="release-check", daemon=True)
    thread.start()
    return thread


def _start_plugin_update_check(app: FastAPI) -> threading.Thread | None:
    """Check each update-check alert rule when its schedule says (W422, W436).

    Wakes once a minute and runs only the rules whose time has come
    (`plugin_updates.check_due`), in the console's timezone. It replaced
    "at boot and every 24 hours", whose hour moved with every restart.
    Failures are logged and swallowed. It only raises; the alert sweep sends,
    in its one batched email, within five minutes.
    """
    overrides = app.dependency_overrides
    settings = overrides.get(get_settings, get_settings)()
    if not settings.check_plugin_updates:
        return None
    from app.api.deps import get_storage, get_token_vault
    from app.services import plugin_auto_import

    vault = overrides.get(get_token_vault, lambda: get_token_vault(settings))()
    # W568: a TAKWERX rule that opted in imports what it finds into the library.
    storage = overrides.get(get_storage, lambda: get_storage(settings))()
    importer = plugin_auto_import.importer(storage)

    def run() -> None:
        from app.db.base import SessionLocal
        from app.services import plugin_updates

        while True:
            try:
                with SessionLocal() as session:
                    raised = plugin_updates.check_due(session, plugin_updates.default_fetchers(vault),
                                                     importer=importer)
                    session.commit()
                    if raised:
                        log.info("plugin update check: %d new alert(s)", len(raised))
            except Exception:
                log.warning("plugin update check failed", exc_info=True)
            time.sleep(_SCHEDULE_TICK_SECONDS)

    thread = threading.Thread(target=run, name="plugin-update-check", daemon=True)
    thread.start()
    return thread


def _start_gms_updates(app: FastAPI) -> threading.Thread | None:
    """Keep Google Play services updated for policies that ask for it (W517).

    Wakes every few minutes; `gms_fetcher.check_due` asks Google Play only for a
    model whose last check is a day old, so a restart does not re-download.
    Failures are recorded on the model's status row, or logged and swallowed.
    """
    overrides = app.dependency_overrides
    settings = overrides.get(get_settings, get_settings)()
    if not settings.gms_updates:
        return None
    from app.api.deps import get_storage, get_token_vault

    vault = overrides.get(get_token_vault, lambda: get_token_vault(settings))()
    storage = overrides.get(get_storage, lambda: get_storage(settings))()

    def run() -> None:
        from app.db.base import SessionLocal
        from app.services import gms_fetcher

        fetchers = gms_fetcher.default_fetchers(vault, storage)
        while True:
            try:
                with SessionLocal() as session:
                    imported = gms_fetcher.check_due(session, storage, fetchers)
                    session.commit()
                    if imported:
                        log.info("Google Play services: new build for %s", ", ".join(imported))
            except Exception:
                log.warning("Google Play services check failed", exc_info=True)
            time.sleep(_GMS_TICK_SECONDS)

    thread = threading.Thread(target=run, name="gms-updates", daemon=True)
    thread.start()
    return thread


#: W517: how often the Play services job looks for a model whose day is up.
_GMS_TICK_SECONDS = 300


def _start_play_schedule(app: FastAPI) -> threading.Thread | None:
    """W523: run Update All Play Apps when its schedule comes round (issue #16).

    Looks every minute. A slot that comes round while another Play run goes waits
    for it (the slot is still due). Off in tests with the other Play jobs.
    """
    overrides = app.dependency_overrides
    settings = overrides.get(get_settings, get_settings)()
    if not settings.fetch_new_models:
        return None
    from app.api.deps import get_session_factory, get_storage, get_token_vault

    vault = overrides.get(get_token_vault, lambda: get_token_vault(settings))()
    storage = overrides.get(get_storage, lambda: get_storage(settings))()
    session_factory = overrides.get(get_session_factory, get_session_factory)()

    def run() -> None:
        from datetime import datetime, timezone

        from app.services import clock, fleet_download, google_play_link, play_runs, play_schedule

        while True:
            try:
                with session_factory() as session:
                    # W523 C2: builds whose test days are up reach everyone now.
                    from app.services import effective_policy as eff
                    from app.services import staged_release

                    if staged_release.release_due(session, datetime.now(timezone.utc)):
                        eff.invalidate_all(session)
                        session.commit()
                    linked = google_play_link.credentials(session, vault) is not None
                    if linked and play_runs.running(session) is None and fleet_download.play_packages(session):
                        now = datetime.now(timezone.utc)
                        if play_schedule.take_due(session, now, clock.configured(session)):
                            session.commit()
                            log.info("Update All Play Apps: scheduled run")
                            play_runs.start_update_all(session, session_factory, storage,
                                                       fleet_download.default_play(vault),
                                                       started_by=play_schedule.STARTED_BY)
                        else:
                            session.commit()
            except Exception:
                log.warning("scheduled Update All Play Apps failed", exc_info=True)
            time.sleep(_PLAY_SCHEDULE_TICK_SECONDS)

    thread = threading.Thread(target=run, name="play-schedule", daemon=True)
    thread.start()
    return thread


#: W523: how often the Play update schedule is looked at.
_PLAY_SCHEDULE_TICK_SECONDS = 60


#: W551: how often ATLAS refreshes its copy of the Remote Assist values.
_REMOTE_ASSIST_TICK_SECONDS = 15 * 60


def _start_remote_assist_refresh(app: FastAPI) -> threading.Thread | None:
    """W551 (#10): keep `${remote_assist.*}` current for policies.

    Check-ins read only ATLAS's copy, so Remote Assist being slow or down never
    slows them; this thread refreshes the copy at start and every 15 minutes.
    Not connected: the copy is cleared once (a policy using it then leaves those
    settings out) and no thread runs.
    """
    overrides = app.dependency_overrides
    settings = overrides.get(get_settings, get_settings)()
    from app.api.deps import get_session_factory
    from app.services import remote_assist

    session_factory = overrides.get(get_session_factory, get_session_factory)()
    client = remote_assist.remote_assist_for(settings)

    def once() -> None:
        with session_factory() as session:
            remote_assist.refresh(session, client, settings)
            session.commit()

    if not client.configured:
        try:
            once()
        except Exception:
            log.warning("Remote Assist values could not be cleared", exc_info=True)
        return None

    def run() -> None:
        while True:
            try:
                once()
            except Exception:
                log.warning("Remote Assist refresh failed", exc_info=True)
            time.sleep(_REMOTE_ASSIST_TICK_SECONDS)

    thread = threading.Thread(target=run, name="remote-assist-refresh", daemon=True)
    thread.start()
    return thread


def _start_remote_assist_app(app: FastAPI) -> threading.Thread | None:
    """W555: keep the Remote Assist app in the library from its own server.

    At start, every 15 minutes, and soon after a policy naming the app is
    saved (`remote_assist_app.wake`). No thread while Remote Assist is not set.
    """
    overrides = app.dependency_overrides
    settings = overrides.get(get_settings, get_settings)()
    from app.api.deps import get_session_factory, get_storage
    from app.services import remote_assist_alerts, remote_assist_app
    from app.services.app_sources.remote_assist import RemoteAssistAppSource

    source = RemoteAssistAppSource.from_settings(settings)
    if not settings.remote_assist_app_sync or not source.configured:
        return None
    storage = overrides.get(get_storage, lambda: get_storage(settings))()
    session_factory = overrides.get(get_session_factory, get_session_factory)()
    worker = remote_assist_app.Worker(session_factory, storage, source,
                                      on_outcome=remote_assist_alerts.record)
    remote_assist_app.install(worker)
    thread = threading.Thread(target=worker.loop, name="remote-assist-app", daemon=True)
    thread.start()
    return thread


def _start_model_fetch(app: FastAPI) -> threading.Thread | None:
    """W521: fetch Google Play builds for device models that have none of their own.

    Every 5 minutes, or sooner when a check-in reports a Play profile
    (`model_fetch.wake`). One run at a time: while another Play run goes, it
    waits for the next tick. Failures are logged and swallowed.
    """
    overrides = app.dependency_overrides
    settings = overrides.get(get_settings, get_settings)()
    if not settings.fetch_new_models:
        return None
    from app.api.deps import get_session_factory, get_storage, get_token_vault

    vault = overrides.get(get_token_vault, lambda: get_token_vault(settings))()
    storage = overrides.get(get_storage, lambda: get_storage(settings))()
    session_factory = overrides.get(get_session_factory, get_session_factory)()

    def run() -> None:
        from app.services import fleet_download, google_play_link, model_fetch, play_runs

        while True:
            try:
                with session_factory() as session:
                    if (google_play_link.credentials(session, vault) is not None
                            and play_runs.running(session) is None):
                        needs = model_fetch.due(session)
                        session.rollback()
                        if not needs:
                            # W526: chosen system apps, once a day per model.
                            from datetime import datetime, timezone

                            from app.services import system_app_updates

                            todo = system_app_updates.due(session, datetime.now(timezone.utc))
                            session.rollback()
                            if todo:
                                log.info("system apps: checking %s", ", ".join(sorted(todo)))
                                play_runs.start_system_updates(
                                    session, session_factory, storage,
                                    lambda s, key, names: fleet_download.play_lookup_named(s, vault, key, names),
                                    fleet_download.default_play(vault), todo)
                        if needs:
                            log.info("new device models: fetching %s",
                                     ", ".join(f"{n.package_name} for {'/'.join(n.models)}" for n in needs))
                            play_runs.start_models(session, session_factory, storage,
                                                   fleet_download.default_play(vault), needs)
            except play_runs.AlreadyRunning:
                pass
            except Exception:
                log.warning("new device model fetch failed", exc_info=True)
            model_fetch.wait(_GMS_TICK_SECONDS)

    thread = threading.Thread(target=run, name="model-fetch", daemon=True)
    thread.start()
    return thread


def _start_dashboard_snapshots(app: FastAPI) -> threading.Thread | None:
    """Take the dashboard's trend reading once a local day (W442).

    Looks every ten minutes, and at start, so a server restarted mid-day
    still gets that day's reading. Failures are logged and swallowed.
    """
    overrides = app.dependency_overrides
    settings = overrides.get(get_settings, get_settings)()
    if not settings.take_dashboard_snapshots:
        return None

    def run() -> None:
        from app.db.base import SessionLocal
        from app.services import dashboard_trends, host_resources, storage_usage

        def disk(session):
            usage = storage_usage.survey(session, settings.artifact_dir)
            return usage.percent_used if usage.total > 0 else None

        def memory():
            reading = host_resources.memory()
            return reading.percent_used if reading else None

        while True:
            try:
                with SessionLocal() as session:
                    taken = dashboard_trends.take_if_due(
                        session, disk_percent=lambda: disk(session), memory_percent=memory
                    )
                    if taken is not None:
                        log.info("dashboard: took the reading for %s", taken.day)
            except Exception:
                log.warning("dashboard reading failed", exc_info=True)
            time.sleep(_SNAPSHOT_TICK_SECONDS)

    thread = threading.Thread(target=run, name="dashboard-snapshots", daemon=True)
    thread.start()
    return thread


def _start_deployment_sweeper(app: FastAPI) -> threading.Thread | None:
    """Put scheduled policies into force at the moment they are due (W191).

    ⚠️ **This thread is a promptness dial, not the mechanism.** It is the third
    of three layers and the only one that can fail without making anything
    wrong:

    1. The resolver reads the clock, so any recompute after the moment is
       correct whether or not this ever ran.
    2. The cache carries the moment as an expiry, so a device's next read
       recomputes — and a parked long poll releases within one slice.
    3. This wakes them instead, so the deployment lands *at* the stated minute.

    That ordering is deliberate and it is the reason the feature does not rest
    on a thread. A background job that flips a flag is the obvious design, and
    it puts one daemon between an operator and a deployment that silently never
    happened — a fleet that did not change looks exactly like a fleet that did
    not need to.

    ⚠️ **This host has no cron**, the same constraint the retention sweep
    documents above, which is why the job lives in the application at all.

    Runs once at boot before the first sleep: a server that was down at 08:00
    activates on the way back up rather than waiting a whole interval, and
    `due` is written so a week of missed schedules lands in one pass.

    ⚠️ Failures are logged and swallowed, and the thread keeps its schedule. A
    sweep that fails is a deployment that waits for a device to ask; a sweep
    that takes the process down is a fleet that stops being managed.
    """
    # ⚠️ Through `dependency_overrides`, for the reason `get_session_factory`
    # gives: a background thread resolving the real factory writes to the real
    # database in the middle of a test run — and this one commits.
    from app.api.deps import get_session_factory

    overrides = app.dependency_overrides
    settings = overrides.get(get_settings, get_settings)()
    interval = settings.deployment_sweep_seconds
    if interval <= 0:
        return None
    session_factory = overrides.get(get_session_factory, get_session_factory)()

    def run() -> None:
        while True:
            sweep_due_deployments(session_factory)
            time.sleep(interval)

    thread = threading.Thread(target=run, name="deployment-sweep", daemon=True)
    thread.start()
    return thread


def _start_alert_sweeper(app: FastAPI) -> threading.Thread | None:
    """Look for the alert conditions that have become true (W195).

    The third thread on the pattern `_start_location_retention` established, and
    for the same reason it gives: **this host has no cron**.

    ⚠️ Five minutes, not one. The shortest threshold an operator may set is
    fifteen minutes, so nothing here is time-critical — and unlike the
    deployment sweep, this pass reads every device against every rule.

    ⚠️ Failures are logged and swallowed, and the thread keeps its schedule.
    A sweep that fails is an alert that waits five minutes; a sweep that raises
    out of the thread is a fleet that stops being watched, silently, which is
    the failure this whole feature exists to prevent.
    """
    from app.api.deps import get_session_factory

    overrides = app.dependency_overrides
    settings = overrides.get(get_settings, get_settings)()
    interval = settings.alert_sweep_seconds
    if interval <= 0:
        return None
    session_factory = overrides.get(get_session_factory, get_session_factory)()

    def run() -> None:
        while True:
            sweep_alert_conditions(session_factory)
            time.sleep(interval)

    thread = threading.Thread(target=run, name="alert-sweep", daemon=True)
    thread.start()
    return thread


def sweep_alert_conditions(session_factory) -> int:
    """One pass: raise what has become true, clear what has stopped. Returns how
    many are newly raised.

    ⚠️ Separate from the thread that schedules it, so what a sweep *does* can
    be tested without waiting on a clock.

    ⚠️ Raising and sending stay separate functions even though one pass does
    both: it is what lets the suppression be tested with no mail server
    anywhere near it, and what lets a failed send be retried without
    re-evaluating the whole fleet.
    """
    from app.services import alerts

    from app.services import compliance_rules

    try:
        with session_factory() as session:
            # W323: "checked in within N hours" can only start failing while a
            # device is silent, so the sweep re-checks rules from cached policy.
            if compliance_rules.sweep(session):
                session.commit()
            raised = alerts.evaluate(session)
            if raised:
                session.commit()
                log.info("alert sweep: %d newly raised", len(raised))
            # ⚠️ **Sending is a separate step, and runs even when nothing new
            # was raised.** The event hooks record during a *request* — a device
            # enrolling, a breach engaged from the console — so a sweep that only
            # sent what it had just found itself would leave every one of those
            # waiting for an unrelated condition to change. It also means a send
            # that failed last time is retried here.
            sent = alerts.notify(session, get_settings())
            if sent:
                session.commit()
            return len(raised)
    except Exception:
        log.warning("alert sweep failed", exc_info=True)
        return 0


def sweep_due_deployments(session_factory) -> int:
    """One pass: activate everything due, and tell the devices. Returns how many.

    Separate from the thread that calls it so that "what a sweep does" can be
    exercised without waiting on a clock — and so the loop above is small enough
    to read in one go.

    ⚠️ Failures are logged and swallowed. A sweep that fails is a deployment
    that waits for a device to ask (layers one and two still hold); a sweep that
    raises out of the thread is a fleet that stops being managed.
    """
    from app.services import deployment

    try:
        with session_factory() as session:
            activated = deployment.sweep(session)
            if activated:
                # ⚠️ The commit is what rings the doorbell. The wake is queued
                # on the session and fires `after_commit`, so a sweep that
                # resolved and did not commit would change nothing and tell
                # nobody — and would do it again a minute later.
                session.commit()
                log.info("deployment sweep: %d scheduled item(s) now live", activated)
            return activated
    except Exception:
        log.warning("deployment sweep failed", exc_info=True)
        return 0


def _repair_automatic_groups(app: FastAPI) -> None:
    """W546: every "all devices" group holds every device not excluded.

    The `before_flush` hook keeps it so as devices are made; this puts back
    anything that drifted (a device made outside the ORM, a restore). Never fatal.
    """
    from app.api.deps import get_session_factory

    session_factory = app.dependency_overrides.get(get_session_factory, get_session_factory)()
    try:
        with session_factory() as session:
            moved = auto_groups.repair(session)
            session.commit()
            if moved:
                log.warning("automatic groups: %d memberships put back", moved)
    except Exception:
        log.exception("automatic groups: could not repair membership")


def _interrupt_play_runs(app: FastAPI) -> None:
    """W519 C6: a Play update run still "running" died with the last process.

    Its rows would otherwise say "Downloading" for ever, and the one-run-at-a-time
    rule would refuse every new run. Never fatal.
    """
    from app.api.deps import get_session_factory
    from app.services import play_runs

    session_factory = app.dependency_overrides.get(get_session_factory, get_session_factory)()
    try:
        with session_factory() as session:
            if play_runs.interrupt_stale(session):
                log.warning("play updates: a run was interrupted by the restart")
            session.commit()
    except Exception:
        log.exception("play updates: could not close interrupted runs")


def _convert_scrolling_kiosks(app: FastAPI) -> None:
    """W377: republish kiosks saved before the scrolling grid was retired.

    Synchronous: a few queries, and done before the first device checks in, so
    no device is sent a scrolling grid after the upgrade. Idempotent, so every
    later start finds nothing to do. Two workers starting together cannot both
    convert one policy: the version number is unique, and the loser rolls back.

    ⚠️ Resolved through `dependency_overrides`, for the reason the catalog
    backfill gives below. ⚠️ Never fatal: a failure is logged and the server
    starts; the kiosks it missed keep their scrolling grid until the next start.
    """
    from app.api.deps import get_session_factory
    from app.services import kiosk_conversion

    session_factory = app.dependency_overrides.get(get_session_factory, get_session_factory)()
    try:
        with session_factory() as session:
            report = kiosk_conversion.convert_all(session)
            session.commit()
        for name in report.converted:
            log.info("kiosk conversion: %s is now a Phone layout", name)
        for name, why in report.skipped:
            log.warning("kiosk conversion: %s left as a scrolling grid: %s", name, why)
    except Exception:
        log.exception("kiosk conversion failed; it is retried at the next start")


def _seal_app_config_secrets(app: FastAPI) -> None:
    """Encrypt app-configuration secrets stored before W571.

    Before anything serves, so no page or device sees a half-converted policy.
    With nothing to do it reads each app policy once. A failure is logged and
    the server starts: a secret still in the clear is delivered as before, and
    the next start tries again.
    """
    from app.api.deps import get_session_factory, get_storage
    from app.services import app_config_secrets

    overrides = app.dependency_overrides
    session_factory = overrides.get(get_session_factory, get_session_factory)()
    storage = overrides.get(get_storage, lambda: get_storage(get_settings()))()
    try:
        with session_factory() as session:
            sealed = app_config_secrets.backfill(session, storage)
            session.commit()
        if sealed:
            log.info("app configurations: encrypted the stored secrets in %d record(s)", sealed)
    except Exception:
        log.exception("app configurations: could not encrypt the stored secrets")


def _start_catalog_backfill(app: FastAPI) -> threading.Thread:
    """Fill in app names and icons that predate the code that reads them.

    ⚠️ This exists because `backfill_labels` had **no caller at all** — not in the
    app, not in a test. It was written for W51, never wired up, and so a library
    uploaded before names could be read stayed named by its package id forever.
    W53 added icons to the same pass and would have inherited the same fate.

    Runs on a worker thread: re-reading a base APK costs about a second for an app
    with a large resource table, and boot must not wait for the whole library.
    It only ever fills values that are **missing**, so running it in every worker
    of a multi-worker deployment duplicates work but cannot corrupt anything.

    ⚠️ Resolved through `dependency_overrides`, not by importing `SessionLocal`.
    `get_session_factory` says why in as many words: a background task that
    imports the factory directly is one that talks to the real database in the
    middle of a test run.
    """
    from app.api.deps import get_session_factory, get_storage

    overrides = app.dependency_overrides
    session_factory = overrides.get(get_session_factory, get_session_factory)()
    storage = overrides.get(get_storage, lambda: get_storage(get_settings()))()

    def run() -> None:
        from app.services import packages as package_service

        try:
            with session_factory() as session:
                filled = package_service.backfill_labels(session, storage)
                session.commit()
            if filled:
                log.info("catalog backfill: filled %d package(s)", filled)
            # W407: companions inside plugins uploaded before they were read.
            from app.services import effective_policy as eff
            from app.services import plugin_companions

            with session_factory() as session:
                # W569: ATAK is not a plugin; drop links an older upload made.
                unlinked = plugin_companions.forget_atak_links(session)
                linked = plugin_companions.backfill(session, storage)
                if linked or unlinked:
                    eff.invalidate_all(session)
                session.commit()
            if unlinked:
                log.info("catalog backfill: %d app(s) inside ATAK are no longer treated as companions", unlinked)
            if linked:
                log.info("catalog backfill: found %d companion app(s) in plugins", linked)
        except Exception:
            # A convenience pass must never take the server down with it.
            log.exception("catalog backfill failed; the console is unaffected")

    # Returned so a test can join it instead of racing it. Nothing in the serving
    # path waits on this thread.
    thread = threading.Thread(target=run, name="catalog-backfill", daemon=True)
    thread.start()
    return thread


app = FastAPI(
    title="ATLAS",
    summary="ATAK Tactical Lifecycle & Administration System",
    description="Self-hosted Android MDM with stackable, composable policies.",
    # ⚠️ The running revision, not a number somebody must remember to bump —
    # "0.1.0" sat here through a hundred work items telling nobody anything (W102).
    version=build_info().revision,
    contact={"name": "TAK-Solutions LLC"},
    license_info={"name": "Apache 2.0", "identifier": "Apache-2.0"},
    lifespan=lifespan,
)

# Browser-facing constraints on every response, including the static mount and
# the error pages a router never sees (SEC_AUDIT M-6).
security_headers.install(app)
# W421: writes the audit row once a change's real outcome is known.
audit_trail.install(app)

# --------------------------------------------------------------------------- #
# Device-facing. Never behind admin authentication: a tablet cannot perform an
# interactive login. These authenticate by mTLS client certificate, or by the
# enrollment token during provisioning.
# --------------------------------------------------------------------------- #
# W505: a refused sign-in token offers the way out (sign out of the outpost).
app.add_exception_handler(sign_in_refusal.SignInRefused, sign_in_refusal.respond)


_CONSOLE_DEVICE_POST = re.compile(r"^/devices/([0-9a-fA-F-]{36})/")


@app.exception_handler(command_service.CommandError)
async def _command_refused(request, exc: command_service.CommandError):
    """A command the server will not queue (W502: a device that has not
    enrolled yet) is a refusal, not a server error.

    B3 (W545): a button on the device page gets the page back with a banner,
    not a bare JSON body. ⚠️ A fixed code in the URL, never the message: the
    page words it, so nothing a request carries is echoed back.
    """
    match = _CONSOLE_DEVICE_POST.match(request.url.path)
    if match and request.method == "POST":
        code = "refused-staged" if "not enrolled" in str(exc) else "refused"
        return RedirectResponse(f"/devices/{match.group(1)}?action={code}#actions", status_code=303)
    return JSONResponse(status_code=409, content={"detail": str(exc)})


app.include_router(checkin.router)
app.include_router(artifacts.router)
app.include_router(artifacts.icons_router)
app.include_router(wait.router)
app.include_router(enrollment.device_router)
app.include_router(device_logs.router)
app.include_router(web_activity_router.router)
app.include_router(atak_prefs.router)
app.include_router(atak_logs.router)
app.include_router(package_reports.router)

# --------------------------------------------------------------------------- #
# Administrative. Guarded here rather than per endpoint, so a new route is
# protected by default and forgetting the dependency cannot quietly expose one.
# --------------------------------------------------------------------------- #
# csrf_protected depends on admin_required, so this both authenticates and
# CSRF-checks. Applied at registration for the same reason authentication is: a new
# admin route is covered by default, and forgetting a decorator cannot quietly
# expose one (D70).
# W421: the audit trail first, so a request the CSRF check refuses is still
# recorded (as refused), and every admin route is recorded by construction.
# W495: `authorize` last, so a standard admin's refused request is audited and
# CSRF-checked like any other, and a super admin's passes it untouched.
_admin = [
    Depends(audit_trail.audit_trail),
    Depends(admin_auth.csrf_protected),
    Depends(authorization.authorize),
]

for admin_router in (
    policy_types.router,
    policies.router,
    profiles.router,
    inventory.router,
    assignments.router,
    assignments.targets_router,
    effective.router,
    enrollment.router,
    commands.router,
    device_logs.admin_router,
    atak_logs.admin_router,
    packages.router,
    app_groups.router,
    admin_settings.router,
    admin_settings.device_router,
    files.router,
    files.selections_router,
    web_routes.router,
):
    app.include_router(admin_router, dependencies=_admin)


# Console CSS/JS. A mount, so it sits outside the admin guard (these assets are
# not sensitive) and outside the OpenAPI schema. Not exposed on the device port —
# nginx default-denies everything there that is not an explicit device endpoint.
app.mount(
    "/static",
    StaticFiles(directory=str(Path(__file__).parent / "web" / "static")),
    name="static",
)


#: What this service calls itself when something asks. Stable: an orchestrator
#: matches on it to be sure it is talking to ATLAS and not to whatever else
#: happens to answer on that port.
SERVICE_NAME = "atlas-mdm"


@app.get("/healthz", tags=["ops"])
def healthz():
    """Liveness, plus the version actually running.

    ⚠️ The version here comes from the *running process*, which is the whole
    point. A deployment's checkout can say 1.2.2 while the container still
    serves 1.0.0 — `docker compose up -d` without `--build` keeps the old image,
    and that has bitten this project before. Reading the repo cannot tell the
    difference; reading this can.
    """
    return {"status": "ok", "service": SERVICE_NAME, "version": build_info().version or ""}


@app.get("/version", tags=["ops"])
def version():
    """The running version, for an orchestrator to verify a deploy against.

    Unauthenticated, like `/healthz`, because the thing that needs it runs
    beside the container rather than through the console's login. It discloses
    a version string and nothing else — the same string already printed in the
    footer of every page to anyone who can see the console at all.

    `revision` is included because a tag can move and a commit cannot; an
    orchestrator comparing releases wants `version`, a human chasing a specific
    build wants `revision`.
    """
    info = build_info()
    return {
        "service": SERVICE_NAME,
        "version": info.version or "",
        "revision": info.revision,
    }
