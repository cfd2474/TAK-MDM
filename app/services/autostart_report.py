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

"""What "Start after restart" last did on a device, per app (W556, issue #29).

Reporter: *"display the last autostart attempt, its result and the reason why
an application was skipped on the device page."* The agent sends one entry per
listed app (`AutostartReport.kt`); this keeps the well-formed ones and says
them in words.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

MAX_APPS = 20
_PACKAGE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+$")

RESULTS = {
    "opened": "Opened",
    "left": "Left alone",
    "not_installed": "Not installed",
    "failed": "Could not open",
}
REASONS = {
    "stopped": "it was never opened or was force stopped, so it could not start by itself",
    "no_boot_receiver": "it does not start by itself after a restart",
    "always": "it is set to open after every restart",
    "starts_itself": "Android starts it by itself after a restart. "
                     "If it does not work until it is opened, set Open to Always after a restart",
    "not_installed": "it is not on the device yet",
    "no_screen": "it has no screen ATLAS can open",
}


def clean(entries: list[Any]) -> list[dict]:
    """The entries worth keeping, in the agent's order. Never raises."""
    out: list[dict] = []
    seen: set[str] = set()
    for entry in entries or []:
        if not isinstance(entry, dict):
            continue
        package = entry.get("package_name")
        result = entry.get("result")
        at_ms = entry.get("at_ms")
        if not isinstance(package, str) or not _PACKAGE.match(package) or len(package) > 255 or package in seen:
            continue
        if result not in RESULTS or not isinstance(at_ms, int) or isinstance(at_ms, bool) or at_ms <= 0:
            continue
        reason = entry.get("reason")
        detail = entry.get("detail")
        out.append({
            "package_name": package,
            "at_ms": at_ms,
            "result": result,
            "reason": reason if reason in REASONS else "",
            "detail": detail[:200] if isinstance(detail, str) else "",
        })
        seen.add(package)
        if len(out) >= MAX_APPS:
            break
    return out


@dataclass(frozen=True)
class Row:
    package_name: str
    at: datetime
    result: str
    outcome: str
    why: str
    detail: str

    @property
    def problem(self) -> bool:
        return self.result in ("failed", "not_installed")


def view(report: list[dict] | None) -> list[Row]:
    """The device page's rows; empty for no report."""
    rows = []
    for entry in clean(report or []):
        rows.append(Row(
            package_name=entry["package_name"],
            at=datetime.fromtimestamp(entry["at_ms"] / 1000, tz=timezone.utc),
            result=entry["result"],
            outcome=RESULTS[entry["result"]],
            why=REASONS.get(entry["reason"], ""),
            detail=entry["detail"],
        ))
    return rows
