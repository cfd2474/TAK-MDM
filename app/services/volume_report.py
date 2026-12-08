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

"""Each audio stream's level, as the device reports it (W547, issue #22).

The agent sends `volumes` at check-in: every stream's level, and for the ones a
policy manages its target, mode and whether it is met. This keeps only what is
well formed and names the streams for the device page.
"""

from __future__ import annotations

from typing import Any

#: The streams, in the order the policy lists them, with their names.
STREAMS: tuple[tuple[str, str], ...] = (
    ("ring", "Ringer"),
    ("notification", "Notifications"),
    ("alarm", "Alarms"),
    ("system", "System sounds"),
    ("media", "Media"),
    ("voice_call", "Voice calls"),
    ("dtmf", "Dial pad tones"),
)
MODES = {"set": "Set", "at_least": "At least", "hold": "Hold"}


def _percent(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = int(value)
    return value if 0 <= value <= 100 else None


def clean(raw: Any) -> dict[str, dict]:
    """Known streams only, with sane values; anything else is dropped."""
    out: dict[str, dict] = {}
    if not isinstance(raw, dict):
        return out
    for wire, _ in STREAMS:
        entry = raw.get(wire)
        if not isinstance(entry, dict):
            continue
        percent = _percent(entry.get("percent"))
        if percent is None:
            continue
        row: dict[str, Any] = {"percent": percent}
        target = _percent(entry.get("target"))
        if target is not None and entry.get("mode") in MODES and isinstance(entry.get("met"), bool):
            row.update(target=target, mode=entry["mode"], met=entry["met"])
        out[wire] = row
    return out


def rows(report: dict | None) -> list[dict]:
    """The device page's table: one row per stream the device reported."""
    if not report:
        return []
    table = []
    for wire, name in STREAMS:
        entry = report.get(wire)
        if not entry:
            continue
        table.append({
            "name": name,
            "percent": entry.get("percent"),
            "target": entry.get("target"),
            "mode": MODES.get(entry.get("mode", ""), None),
            "met": entry.get("met"),
        })
    return table
