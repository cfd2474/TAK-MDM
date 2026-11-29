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

"""What Google Play offered each model, check after check (W522).

Operator, on Chrome for the BLU View 3 (library .92, Play .44): "Play is
essentially saying that the BLU should get the older build. Do we account for
that?" Seen 2026-11-28: one model's answer changed within hours (.92 at 18:13,
.44 at 21:50), and Instagram's changed from one lookup to the next. One answer is
a sample, not an instruction (a staged rollout, or a stopped release; which is
not known).

So ATLAS keeps the newest build, and remembers each answer: the **same older
offer on two checks in a row** is shown as a warning ("Play serves older"), and a
one-off is not. Nothing on a device changes by itself; the operator decides.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.db.models import PlayOffer

#: How many checks in a row the same older offer takes to be a warning.
REPEATS = 2


def record(session: Session, package_name: str, model_key: str, version_code: int, now: datetime) -> int:
    """Remember Play's offer; return how many checks in a row it has been this version."""
    row = session.get(PlayOffer, (package_name, model_key))
    if row is None:
        row = PlayOffer(package_name=package_name, model_key=model_key, version_code=version_code,
                        first_seen_at=now, last_seen_at=now, times=1)
        session.add(row)
    elif row.version_code == version_code:
        row.times += 1
        row.last_seen_at = now
    else:
        row.version_code, row.first_seen_at, row.last_seen_at, row.times = version_code, now, now, 1
    session.flush()
    return row.times
