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

"""How up to date a device's system software is (W512 parts 3-4, issue #16).

Two facts the agent already reports, read in one place for the fleet filter and
the compliance rules:

- **A pending OS update**: ``system_report["pending_update_since"]``, epoch ms,
  from ``DevicePolicyManager.getPendingSystemUpdate().receivedTime``. A system
  report without it means none is pending. ⚠️ Android knows of an update only
  when the device's own updater calls ``notifyPendingSystemUpdate``; we have
  not yet seen a Samsung device report one, so "none pending" can mean "the
  updater did not say".
- **The Google Play system update date**: ``posture["play_system_update"]``, as
  Settings shows it (yyyy-MM-dd, or yyyy-MM, which counts from the 1st).

Pure: no database, no clock of its own.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone

#: Fleet filter tags, in the order the filter lists them.
OS_PENDING = "os_pending"
OS_PENDING_7 = "os_pending_7"
OS_PENDING_30 = "os_pending_30"
PLAY_OLD_90 = "play_old_90"
PLAY_OLD_180 = "play_old_180"

FILTER_OPTIONS: tuple[tuple[str, str], ...] = (
    (OS_PENDING, "OS update waiting"),
    (OS_PENDING_7, "OS update waiting 7+ days"),
    (OS_PENDING_30, "OS update waiting 30+ days"),
    (PLAY_OLD_90, "Play system update 3+ months old"),
    (PLAY_OLD_180, "Play system update 6+ months old"),
)


@dataclass(frozen=True)
class UpdateStatus:
    #: None with :attr:`os_reported`: no update pending.
    os_pending_since: datetime | None
    #: False: the device sent no system report (an agent too old, or not yet).
    os_reported: bool
    #: None: not reported, or not a date.
    play_date: date | None

    def os_pending_days(self, now: datetime) -> int | None:
        """Whole days the pending update has waited; None when none is pending."""
        if self.os_pending_since is None:
            return None
        return max(0, (now - self.os_pending_since).days)

    def play_age_days(self, now: datetime) -> int | None:
        if self.play_date is None:
            return None
        return max(0, (now.date() - self.play_date).days)

    def filter_tags(self, now: datetime) -> list[str]:
        tags: list[str] = []
        pending = self.os_pending_days(now)
        if pending is not None:
            tags.append(OS_PENDING)
            if pending >= 7:
                tags.append(OS_PENDING_7)
            if pending >= 30:
                tags.append(OS_PENDING_30)
        age = self.play_age_days(now)
        if age is not None:
            if age >= 90:
                tags.append(PLAY_OLD_90)
            if age >= 180:
                tags.append(PLAY_OLD_180)
        return tags


def _pending_since(report: dict) -> datetime | None:
    millis = report.get("pending_update_since")
    if isinstance(millis, bool) or not isinstance(millis, (int, float)) or millis <= 0:
        return None
    try:
        return datetime.fromtimestamp(millis / 1000, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


def play_date(raw: object) -> date | None:
    """Settings' "Google Play system update": 2026-03-01, or 2026-03 (the 1st)."""
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    for candidate in (text, f"{text}-01"):
        try:
            return date.fromisoformat(candidate)
        except ValueError:
            continue
    return None


def of(system_report: dict | None, posture: dict | None) -> UpdateStatus:
    report = system_report or {}
    return UpdateStatus(
        os_pending_since=_pending_since(report),
        os_reported=bool(system_report),
        play_date=play_date((posture or {}).get("play_system_update")),
    )
