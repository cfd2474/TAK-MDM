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

"""Small line charts of a device's health history, drawn as SVG (W534, issue #9).

Pure: readings in, an SVG string out, with no script and no library (the
dashboard's trend charts, W442, draw their own the same way).

⚠️ **A gap is a gap.** A reading that is missing, or two readings further apart
than :data:`GAP`, break the line: a device that was off for a night did not have
a flat night. Only numbers and fixed text go into the SVG, so nothing a device
reported can inject markup.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from html import escape

#: Readings further apart than this are not joined (samples are 15 min apart).
GAP = timedelta(minutes=45)
WIDTH, HEIGHT, PAD = 600, 120, 4


@dataclass(frozen=True)
class Chart:
    key: str
    title: str
    unit: str
    svg: str
    latest: str


def _lines(points: list[tuple[datetime, float | None]]) -> list[list[tuple[datetime, float]]]:
    runs: list[list[tuple[datetime, float]]] = []
    current: list[tuple[datetime, float]] = []
    last: datetime | None = None
    for at, value in points:
        if value is None or (last is not None and at - last > GAP):
            if current:
                runs.append(current)
            current = []
        if value is not None:
            current.append((at, value))
        last = at
    if current:
        runs.append(current)
    return runs


def svg(points: list[tuple[datetime, float | None]], *, low: float | None = None, high: float | None = None,
        label: str = "") -> str:
    """One chart. `points` oldest first; `low`/`high` fix the scale (e.g. 0-100 %)."""
    values = [v for _, v in points if v is not None]
    if not values:
        return ""
    lo = min(values) if low is None else low
    hi = max(values) if high is None else high
    if hi <= lo:
        hi = lo + 1
    start, end = points[0][0], points[-1][0]
    span = max((end - start).total_seconds(), 1.0)

    def x(at: datetime) -> float:
        return PAD + (WIDTH - 2 * PAD) * (at - start).total_seconds() / span

    def y(v: float) -> float:
        return HEIGHT - PAD - (HEIGHT - 2 * PAD) * (min(max(v, lo), hi) - lo) / (hi - lo)

    shapes = []
    for run in _lines(points):
        if len(run) == 1:
            at, v = run[0]
            shapes.append(f'<circle cx="{x(at):.1f}" cy="{y(v):.1f}" r="2" fill="currentColor"/>')
        else:
            path = " ".join(f"{x(at):.1f},{y(v):.1f}" for at, v in run)
            shapes.append(f'<polyline points="{path}" fill="none" stroke="currentColor" stroke-width="1.5"/>')
    return (f'<svg viewBox="0 0 {WIDTH} {HEIGHT}" width="100%" height="{HEIGHT}" role="img" '
            f'aria-label="{escape(label)}" preserveAspectRatio="none" class="health-chart">'
            f'<rect x="0" y="0" width="{WIDTH}" height="{HEIGHT}" fill="none" stroke="currentColor" '
            f'stroke-opacity="0.15"/>{"".join(shapes)}</svg>')


def charts(samples: list) -> list[Chart]:
    """Battery, temperature and Wi-Fi from `DeviceHealthSample` rows (newest first)."""
    rows = list(reversed(samples))
    out = []
    for key, title, unit, attr, low, high in (
        ("battery", "Battery", "%", "battery_level", 0, 100),
        ("temperature", "Battery temperature", "°C", "temperature_c", None, None),
        ("wifi", "Wi-Fi signal", "dBm", "rssi_dbm", -100, -20),
    ):
        points = [(s.at, getattr(s, attr)) for s in rows]
        drawn = svg(points, low=low, high=high, label=f"{title} over time")
        if not drawn:
            continue
        latest = next((getattr(s, attr) for s in samples if getattr(s, attr) is not None), None)
        shown = "" if latest is None else (f"{latest:.1f}" if isinstance(latest, float) else str(latest))
        out.append(Chart(key, title, unit, drawn, f"{shown} {unit}".strip()))
    return out
