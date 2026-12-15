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

"""Update All Play Apps on a schedule (W523, issue #16).

#16 asked for automatic app updates. **Update All Play Apps** (W519) does the
work when pressed; this presses it for you: off, or every X days at HH:MM from a
start date, in the console's time zone (`alert_schedule`, the same shape and
rules as the update-check alerts).

⚠️ **A slot is marked as run whatever came of it**, as the alerts do: a run that
could not start (no linked account) is not retried every minute. A slot that
comes round while another Play run is going waits for that run to end, then
runs (it is still due).
"""

from __future__ import annotations

from datetime import date, datetime, tzinfo

from sqlalchemy.orm import Session

from app.db.models import PlayUpdateSchedule
from app.services import alert_schedule

#: Who a scheduled run says started it, in the Play updates list.
STARTED_BY = "ATLAS (schedule)"


def get(session: Session) -> PlayUpdateSchedule:
    """The one schedule row, made the first time it is asked for (off)."""
    row = session.get(PlayUpdateSchedule, 1)
    if row is None:
        row = PlayUpdateSchedule(id=1, enabled=False, schedule=None)
        session.add(row)
        session.flush()
    return row


def save(session: Session, *, enabled: bool, raw: dict, today: date) -> PlayUpdateSchedule:
    """Store the form's schedule; raises `alert_schedule.ScheduleError` with the reason."""
    row = get(session)
    schedule = alert_schedule.validate(raw, today=today)
    if schedule != alert_schedule.of(row.schedule) or enabled != row.enabled:
        # A new schedule starts from now: a slot already past is not owed a run.
        row.last_scheduled_run_at = None
    row.schedule, row.enabled = schedule, enabled
    session.flush()
    return row


def take_due(session: Session, now: datetime, tz: tzinfo) -> bool:
    """True when a slot has come round; marks it as run. False when off or not due."""
    row = get(session)
    if not row.enabled:
        return False
    if row.last_scheduled_run_at is None:
        # Just switched on: the first run is the next slot, not one in the past.
        row.last_scheduled_run_at = alert_schedule.previous_slot(row.schedule, now, tz)
        session.flush()
        return False
    if not alert_schedule.is_due(row.schedule, row.last_scheduled_run_at, now, tz):
        return False
    row.last_scheduled_run_at = alert_schedule.previous_slot(row.schedule, now, tz)
    session.flush()
    return True


def view(session: Session, now: datetime, tz: tzinfo) -> dict:
    """What the Admin and Apps pages show."""
    row = get(session)
    schedule = alert_schedule.of(row.schedule)
    return {
        "enabled": row.enabled,
        "schedule": schedule,
        "describe": alert_schedule.describe(schedule),
        "next_run": alert_schedule.next_slot(schedule, now, tz) if row.enabled else None,
        "last_run": row.last_scheduled_run_at if row.enabled else None,
    }
