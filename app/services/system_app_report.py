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

"""Which system apps are behind what Google Play offers (W524, issue #16).

#16 asked for a report of outdated system apps. Two facts make it:

- **What a device has**: its latest package list (W335 `PACKAGE_REPORT`), each
  package's versionCode and whether it is a system app. A list is only as fresh
  as its last request, so the report says each list's age and offers to refresh
  them all.
- **What Google Play offers its model**: asked once per model, as that model
  (W312), for the system packages that model's devices have, in a background run.

**Behind** means the device's versionCode is below Play's offer for its model.
An app Play offers the model nothing for (most of Samsung's own apps, framework
packages) is "not on Google Play": it is not behind, and it is not hidden either.

⚠️ **Read-only.** Nothing is updated from this report.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Device, DevicePackageReport, EnrollmentState, PlayDeviceProfile, SystemAppOffer
from app.services.play_runs import RunStopped
from app.services import clock, model_builds, play_profiles

#: Packages per Play lookup (`play_versions.MAX_PACKAGES`).
BATCH = 50

BEHIND, CURRENT, AHEAD, NOT_ON_PLAY, UNCHECKED = "behind", "current", "ahead", "not_on_play", "unchecked"


@dataclass(frozen=True)
class Row:
    """One system app on one device."""

    device: Device
    package_name: str
    label: str
    installed_code: int | None
    installed_name: str | None
    play_code: int | None
    play_name: str | None
    state: str
    installer: str | None
    last_updated: object
    list_collected_at: datetime | None


@dataclass
class AppSummary:
    """One system app across the fleet."""

    package_name: str
    label: str
    play_codes: set[int] = field(default_factory=set)
    behind: list[Row] = field(default_factory=list)
    current: list[Row] = field(default_factory=list)
    ahead: list[Row] = field(default_factory=list)


def _latest_reports(session: Session) -> list[tuple[Device, DevicePackageReport]]:
    rows = session.execute(
        select(Device, DevicePackageReport)
        .join(DevicePackageReport, DevicePackageReport.device_id == Device.id)
        .where(Device.enrollment_state == EnrollmentState.ENROLLED)
    ).all()
    return [(device, report) for device, report in rows]


def _system(report: DevicePackageReport) -> list[dict]:
    return [p for p in (report.packages or []) if p.get("system") and p.get("package_name")]


def system_packages_by_model(session: Session) -> dict[str, set[str]]:
    """`{model_key: {system package}}` from the latest lists, profiled models only."""
    profiled = set(session.scalars(select(PlayDeviceProfile.model_key)))
    out: dict[str, set[str]] = {}
    for device, report in _latest_reports(session):
        key = play_profiles.model_key(device.model or "")
        if key in profiled:
            out.setdefault(key, set()).update(p["package_name"] for p in _system(report))
    return out


def record(session: Session, model_key: str, offers: dict[str, tuple[int, str | None]],
           asked: Iterable[str], now: datetime) -> None:
    """Keep what Play offers `model_key`; a package asked about and not offered is cleared."""
    asked = set(asked)
    existing = {o.package_name: o for o in session.scalars(
        select(SystemAppOffer).where(SystemAppOffer.model_key == model_key))}
    for name in asked:
        row = existing.get(name)
        if name in offers:
            code, version_name = offers[name]
            if row is None:
                row = SystemAppOffer(model_key=model_key, package_name=name)
                session.add(row)
            row.version_code, row.version_name, row.checked_at = code, version_name, now
        elif row is not None:
            row.version_code, row.version_name, row.checked_at = None, None, now
        else:
            session.add(SystemAppOffer(model_key=model_key, package_name=name, version_code=None,
                                       version_name=None, checked_at=now))
    session.flush()


#: `(session, model_key, names)` → `{package: (versionCode, versionName)}`.
Lookup = Callable[[Session, str, list[str]], dict[str, tuple[int, str | None]]]


def check(session: Session, lookup: Lookup, *, now: datetime | None = None,
          recorder=None) -> list[tuple[str, int, str | None]]:
    """Ask Play, as each model, about its system packages. `(model, count, error)` each."""
    now = now or datetime.now(timezone.utc)
    results = []
    for key, names in sorted(system_packages_by_model(session).items()):
        names = sorted(names)
        if recorder is not None:
            recorder.check()  # W529
            recorder.set("*", key, "asking", detail=f"{len(names)} system apps")
        try:
            offers: dict[str, tuple[int, str | None]] = {}
            for start in range(0, len(names), BATCH):
                offers.update(lookup(session, key, names[start:start + BATCH]))
            record(session, key, offers, names, now)
            session.commit()
            results.append((key, len(names), None))
            if recorder is not None:
                recorder.set("*", key, "done",
                             detail=f"{len(names)} system apps checked; Google Play offers {len(offers)}")
        except RunStopped:
            raise
        except Exception as exc:  # noqa: BLE001 - one model's failure is that model's
            session.rollback()
            message = f"Google Play could not be asked: {str(exc)[:300]}"
            results.append((key, len(names), message))
            if recorder is not None:
                recorder.set("*", key, "failed", detail=message)
    return results


def _state(installed: int | None, offered: SystemAppOffer | None) -> str:
    if offered is None:
        return UNCHECKED
    if offered.version_code is None:
        return NOT_ON_PLAY
    if installed is None or installed < offered.version_code:
        return BEHIND
    return AHEAD if installed > offered.version_code else CURRENT


def rows(session: Session) -> list[Row]:
    """Every system app on every device with a list, and how it stands."""
    offers = {(o.model_key, o.package_name): o for o in session.scalars(select(SystemAppOffer))}
    out = []
    for device, report in _latest_reports(session):
        key = play_profiles.model_key(device.model or "")
        for p in _system(report):
            offered = offers.get((key, p["package_name"]))
            try:
                installed = int(p.get("version_code")) if p.get("version_code") is not None else None
            except (TypeError, ValueError):
                installed = None
            out.append(Row(
                device=device, package_name=p["package_name"], label=p.get("label") or p["package_name"],
                installed_code=installed, installed_name=p.get("version_name"),
                play_code=offered.version_code if offered else None,
                play_name=offered.version_name if offered else None,
                state=_state(installed, offered), installer=p.get("installer"),
                last_updated=p.get("last_updated"), list_collected_at=report.collected_at,
            ))
    return out


def summary(all_rows: list[Row]) -> list[AppSummary]:
    """Apps with at least one device checked against Play, behind first."""
    apps: dict[str, AppSummary] = {}
    for row in all_rows:
        if row.state in (NOT_ON_PLAY, UNCHECKED):
            continue
        app = apps.setdefault(row.package_name, AppSummary(row.package_name, row.label))
        if row.play_code:
            app.play_codes.add(row.play_code)
        {BEHIND: app.behind, CURRENT: app.current, AHEAD: app.ahead}[row.state].append(row)
    return sorted(apps.values(), key=lambda a: (-len(a.behind), a.label.casefold()))


def model_label(row: Row) -> str:
    return model_builds.model_label(row.device.model)


def device_lists(session: Session) -> list[dict]:
    """Each enrolled device's list: its age and system app count (or none yet)."""
    reports = {d.id: r for d, r in _latest_reports(session)}
    profiled = set(session.scalars(select(PlayDeviceProfile.model_key)))
    out = []
    for device in session.scalars(select(Device).where(Device.enrollment_state == EnrollmentState.ENROLLED)
                                  .order_by(Device.serial_number)):
        report = reports.get(device.id)
        out.append({
            "device": device,
            "model": model_builds.model_label(device.model),
            "collected_at": report.collected_at if report else None,
            "system_apps": len(_system(report)) if report else None,
            "profiled": play_profiles.model_key(device.model or "") in profiled,
        })
    return out


def panel(session: Session) -> dict:
    """What the Apps › System apps tab shows."""
    all_rows = rows(session)
    apps = summary(all_rows)
    checked = [o.checked_at for o in session.scalars(select(SystemAppOffer))]
    return {
        "apps": apps,
        "behind_apps": sum(1 for a in apps if a.behind),
        "behind_devices": len({r.device.id for a in apps for r in a.behind}),
        "not_on_play": len({r.package_name for r in all_rows if r.state == NOT_ON_PLAY}),
        "unchecked": len({r.package_name for r in all_rows if r.state == UNCHECKED}),
        "lists": device_lists(session),
        "checked_at": max(checked) if checked else None,
    }


#: CSV columns.
CSV_COLUMNS = ("Device", "Model", "App", "Package", "Installed version", "Installed code",
               "Google Play version", "Google Play code", "State", "Installed by", "List collected (UTC)")

_STATE_TEXT = {BEHIND: "behind", CURRENT: "current", AHEAD: "ahead", NOT_ON_PLAY: "not on Google Play",
               UNCHECKED: "not checked yet"}


def to_csv(all_rows: list[Row]) -> str:
    """Every system app on every device, as CSV (UTC times)."""
    import csv
    import io

    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(CSV_COLUMNS)
    for r in sorted(all_rows, key=lambda r: (r.device.serial_number or "", r.label.casefold())):
        writer.writerow([
            _safe(r.device.name or r.device.serial_number), _safe(model_label(r)), _safe(r.label),
            r.package_name, _safe(r.installed_name or ""), r.installed_code or "", _safe(r.play_name or ""),
            r.play_code or "", _STATE_TEXT.get(r.state, r.state), r.installer or "",
            clock.format(r.list_collected_at, clock.UTC, "%Y-%m-%d %H:%M"),
        ])
    return out.getvalue()


def _safe(text: str | None) -> str:
    """No spreadsheet formula from a device-reported name (CSV injection)."""
    text = text or ""
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text

