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

"""Keep chosen system apps updated by ATLAS (W526, issue #16).

T525 (SM-X520, Android 16): a Device Owner updates factory system apps silently,
WebView and Samsung's platform-signed My Files included, and Google Play's copies
carry the factory keys. A policy picks the system apps (`system_apps_managed`);
each device gets one only when **all** hold:

- it **has** the app (its latest package list says so): this never installs a
  system app a device does not have;
- a build Play served to its **own model** is in the library (W521), released to
  it (W523 test group), and runs on it;
- that build is **newer** than the device's version;
- it is signed by **the device's signer** for that app, or by a key a verified
  lineage proves is the same publisher's (W520). The signer comes from the
  package list (agent 0.133.0); without it, nothing is sent.

Otherwise nothing is sent, and `choose` says why (the device page shows it).
The app update window still holds the install on the device (W523).
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AppPackage, AppPackageVersion, Device
from app.services.play_runs import RunStopped
from app.services import model_builds, newest_build, package_reports, publisher, staged_release

@dataclass(frozen=True)
class Choice:
    version: AppPackageVersion | None
    #: "updating", "current", or why nothing is sent.
    status: str
    installed: int | None = None

    @property
    def base_sha(self) -> str | None:
        if self.version is None:
            return None
        return next((f.artifact_sha256 for f in self.version.files if f.role.value == "base"), None)


def _entry(session: Session, device: Device, package_name: str) -> tuple[dict | None, bool]:
    """The app's row in the device's latest list, and whether there is a list."""
    report = package_reports.latest(session, device.id)
    if report is None:
        return None, False
    return next((p for p in report.packages or [] if p.get("package_name") == package_name), None), True


def choose(session: Session, device: Device | None, package_name: str) -> Choice:
    """The build of a chosen system app this device should have, or why none."""
    if device is None or not device.model:
        return Choice(None, "the device has not reported its model yet")
    entry, has_list = _entry(session, device, package_name)
    if not has_list:
        return Choice(None, "the device has not sent its package list yet (Apps › System apps › Refresh device lists)")
    if entry is None:
        return Choice(None, "the device does not have it; ATLAS only updates system apps a device has")
    try:
        installed = int(entry.get("version_code")) if entry.get("version_code") is not None else None
    except (TypeError, ValueError):
        installed = None
    package = session.scalar(select(AppPackage).where(AppPackage.package_name == package_name))
    if package is None:
        return Choice(None, "no Google Play build of it in the library yet", installed)
    builds = [v for v in model_builds.builds_for_model(session, device.model, package)
              if newest_build.runs_on(v, device) and staged_release.released_for(session, v, device)]
    if not builds:
        return Choice(None, f"no Google Play build for {model_builds.model_label(device.model)} yet", installed)
    newest = builds[0]
    if installed is not None and newest.version_code <= installed:
        return Choice(None, "current", installed)
    signer = entry.get("signer")
    if not signer:
        return Choice(None, "the device's agent does not report signers yet (needs agent 0.133.0)", installed)
    if signer not in publisher.known(package):
        return Choice(None, "Google Play's build is signed with another key than the device's copy; "
                            "Android would refuse it", installed)
    return Choice(newest, "updating", installed)


def view(session: Session, device: Device, values: dict) -> list[dict]:
    """The chosen system apps on this device, for its page."""
    chosen = (values.get("APP_CATALOG") or {}).get("system_apps_managed") or []
    rows = []
    for name in chosen:
        choice = choose(session, device, name)
        entry, _ = _entry(session, device, name)
        rows.append({
            "package_name": name,
            "label": (entry or {}).get("label") or name,
            "installed": choice.installed,
            "target": choice.version.version_code if choice.version else None,
            "status": choice.status,
        })
    return rows


# --- keeping the library current (C3) -----------------------------------------

#: How often each model's chosen system apps are checked against Google Play.
INTERVAL_HOURS = 24


def scope(session: Session) -> dict[str, tuple[str, set[str]]]:
    """`{model_key: (model, {package})}`: chosen system apps a profiled model's devices have."""
    from app.db.models import EnrollmentState, PlayDeviceProfile
    from app.services import effective_policy as eff
    from app.services import play_profiles

    profiled = {row.model_key: row.model for row in session.scalars(select(PlayDeviceProfile))}
    out: dict[str, tuple[str, set[str]]] = {}
    for device in session.scalars(select(Device).where(Device.enrollment_state == EnrollmentState.ENROLLED)):
        key = play_profiles.model_key(device.model or "")
        if key not in profiled:
            continue
        chosen = (eff.compute(session, device).values.get("APP_CATALOG") or {}).get("system_apps_managed") or []
        if not chosen:
            continue
        has = {name for name in chosen if _entry(session, device, name)[0] is not None}
        if has:
            out.setdefault(key, (profiled[key], set()))[1].update(has)
    return out


def due(session: Session, now) -> dict[str, tuple[str, set[str]]]:
    """The models in scope with a chosen app to check now.

    A chosen app is due when its offer was not checked in the last day, or when
    Google Play's recorded offer is newer than every build the library holds for
    the model (a newly chosen app; the System apps report may have recorded the
    offer, W526 hardware 2026-11-29) and no run tried it in the last day.
    """
    from datetime import timedelta

    from app.db.models import PlayUpdateItem, PlayUpdateRun, SystemAppOffer

    day = timedelta(hours=INTERVAL_HOURS)
    tried = {(p, m) for p, m in session.execute(
        select(PlayUpdateItem.package_name, PlayUpdateItem.model_key)
        .join(PlayUpdateRun, PlayUpdateRun.id == PlayUpdateItem.run_id)
        .where(PlayUpdateRun.kind == "sysupd", PlayUpdateRun.started_at >= now - day))}
    out = {}
    for key, (model, names) in scope(session).items():
        offers = {o.package_name: o for o in session.scalars(
            select(SystemAppOffer).where(SystemAppOffer.model_key == key, SystemAppOffer.package_name.in_(names)))}
        for name in names:
            offer = offers.get(name)
            if offer is None or now - _aware(offer.checked_at) >= day:
                out[key] = (model, names)
                break
            if offer.version_code and (name, key) not in tried:
                package = session.scalar(select(AppPackage).where(AppPackage.package_name == name))
                held = model_builds.builds_for_model(session, model, package) if package else []
                if not held or held[0].version_code < offer.version_code:
                    out[key] = (model, names)
                    break
    return out


def _aware(moment):
    from datetime import timezone

    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def update(session: Session, storage, lookup, play, todo: dict[str, tuple[str, set[str]]], *, now,
           recorder=None, pause: float | None = None) -> list:
    """Ask Play about each model's chosen apps; download a newer build as that model.

    A new build goes to the test group first (W523), as Update All's do.
    """
    from app.services import fleet_download, system_app_report

    results = []
    for key, (model, names) in sorted(todo.items()):
        if recorder is not None:
            recorder.check()  # W529
        names = sorted(names)
        for name in names:
            if recorder is not None:
                recorder.set(name, key, "asking")
        try:
            offers = lookup(session, key, names)
            system_app_report.record(session, key, offers, names, now)
            session.commit()
        except RunStopped:
            raise
        except Exception as exc:  # noqa: BLE001 - a model's failure is that model's
            session.rollback()
            if recorder is not None:
                recorder.set(None, key, "failed", detail=f"Google Play could not be asked: {str(exc)[:300]}",
                             only_open=True)
            continue
        for name in names:
            offered = offers.get(name)
            package = session.scalar(select(AppPackage).where(AppPackage.package_name == name))
            held = model_builds.builds_for_model(session, model, package) if package else []
            if offered is None:
                if recorder is not None:
                    recorder.set(name, key, "not_offered", detail="Google Play offers this model no build of it")
                continue
            if held and held[0].version_code >= offered[0]:
                if recorder is not None:
                    recorder.set(name, key, "up_to_date", version_code=held[0].version_code,
                                 detail="The library has it for this model")
                continue
            if recorder is not None:
                recorder.set(name, key, "queued", version_code=offered[0])
            results += fleet_download.fetch_app(session, storage, name, play, models={key: model}, now=now,
                                                pause=pause, recorder=recorder, stage=True)
    return results

