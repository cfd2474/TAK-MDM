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

"""What the Remote Assist app check last found, for people to see (W555).

The worker runs every 15 minutes; a failure that repeats must not write the
same audit entry 96 times a day. W422's rule, applied here: **each distinct
failure is recorded once**, and a pass that succeeds clears it, so the next
failure is news again. The last outcome is kept as a setting so the library
and the policy editor can show it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.services import settings_store
from app.services.remote_assist_app import (
    ACTION_FAILED,
    FAILED,
    IMPORTED,
    NO_BUILD,
    UP_TO_DATE,
    Outcome,
    record_audit,
)

#: The last outcome, as JSON: {status, message, version_code, at}.
LAST_SETTING = "remote_assist_app_last"
#: The failure already recorded, so it is not recorded again.
REPORTED_SETTING = "remote_assist_app_reported"


@dataclass(frozen=True)
class Status:
    status: str
    message: str
    version_code: int | None
    at: datetime | None

    @property
    def failed(self) -> bool:
        return self.status in (FAILED, NO_BUILD)


def record(session: Session, outcome: Outcome) -> None:
    """The worker's hook. Commits."""
    if outcome.status not in (IMPORTED, UP_TO_DATE, FAILED, NO_BUILD):
        return  # off: nothing to tell anyone
    settings_store.put(session, LAST_SETTING, json.dumps({
        "status": outcome.status, "message": outcome.message[:500],
        "version_code": outcome.version_code,
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }))
    key = f"{outcome.status}:{outcome.version_code}:{outcome.message[:200]}"
    if outcome.status in (FAILED, NO_BUILD):
        if settings_store.get(session, REPORTED_SETTING) != key:
            settings_store.put(session, REPORTED_SETTING, key)
            session.commit()
            record_audit(session, ACTION_FAILED,
                   f"EUD Remote Assist app not imported: {outcome.message}"[:500],
                   str(outcome.version_code or ""))
            return
    else:
        settings_store.put(session, REPORTED_SETTING, "")
    session.commit()


def last(session: Session) -> Status | None:
    raw = settings_store.get(session, LAST_SETTING)
    if not raw:
        return None
    try:
        data = json.loads(raw)
        at = datetime.fromisoformat(data["at"]) if data.get("at") else None
        return Status(str(data.get("status", "")), str(data.get("message", "")),
                      data.get("version_code"), at)
    except (ValueError, KeyError, TypeError):
        return None
