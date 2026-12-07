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

"""Whether this instance's Knox key is current, as the fleet reports it (W480).

⚠️ **The devices are the only authority.** Samsung offers an MDM no public call
to check a key; what ATLAS knows is what each Samsung device said when it
activated. So "valid" here means "at least one device is active on this key",
and the expiry is an estimate: a KPE Premium key 📖 *"expires 2 years from the
date of activation"*, counted from the earliest activation ATLAS has seen.

Matching a device to the key uses Samsung's masked key, whose last group is
shown (`…-1N1TI-HEK69`): the last five characters of the configured key.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Device
from app.services import knox_license

#: 📖 KPE Premium: "It expires 2 years from the date of activation."
KEY_TERM = timedelta(days=730)

OK, WARN, BAD, OFF = "ok", "warn", "bad", "off"

#: W483: shown on the dashboard tile, Admin and the policy editor.
NO_KEY_DETAIL = (
    "Samsung Knox is on but no license key is set; Samsung devices skip every "
    "Knox setting until one is"
)
#: W483: where an operator gets a key (KPE Premium is free).
LICENSE_HELP_URL = "https://docs.samsungknox.com/admin/knox-platform-for-enterprise/before-you-begin/knox-platform-for-enterprise-licenses/"


@dataclass(frozen=True)
class KeyStatus:
    level: str
    headline: str
    detail: str
    on_key: int = 0
    other_key: int = 0
    failed: int = 0
    failure_codes: dict[int, int] = field(default_factory=dict)
    first_activation: datetime | None = None
    #: The expiry: exact for the key that ships with ATLAS, else an estimate
    #: (first activation on this instance + 2 years). See `expires_exact`.
    expires_about: datetime | None = None
    #: W537: the date is the real one (from the Knox portal), not an estimate.
    expires_exact: bool = False
    days_left: int | None = None
    #: W537: the key in force is the one that ships with ATLAS.
    shipped: bool = False

    @property
    def expires_on(self) -> str:
        """The expiry as a calendar date (ISO), or "".

        ⚠️ A date, not an instant: an exact expiry is the day the Knox portal
        names. Passing it through the page's local-time filter would show the
        day before, west of UTC.
        """
        return self.expires_about.date().isoformat() if self.expires_about else ""


def _shipped_expiry(level: str, headline: str, detail: str, today: date) -> tuple[str, str, str, date | None]:
    """W536: what the shipped key's expiry adds to the status.

    A renewed key reaches this instance only in a newer ATLAS release, so the
    remedy named is always "update ATLAS".
    """
    from app.services import knox_shipped_key

    expires = knox_shipped_key.expires()
    if expires is None:
        return level, headline, detail, None
    left = (expires - today).days
    if left < 0:
        return (BAD, "Expired",
                f"The Knox key that ships with this ATLAS release expired on {expires:%Y-%m-%d}. "
                "Update ATLAS: a newer release has a renewed key. Until then, Samsung "
                "devices cannot apply Knox settings", expires)
    if left <= knox_shipped_key.WARN_DAYS:
        when = "today" if left == 0 else f"in {left} day{'s' if left != 1 else ''}"
        return (BAD if level == BAD else WARN, "Expires soon" if level != BAD else headline,
                f"{detail}. The Knox key that ships with this ATLAS release expires {when} "
                f"({expires:%Y-%m-%d}). Update ATLAS before then: a newer release has a renewed key",
                expires)
    return level, headline, f"{detail}; expires {expires:%Y-%m-%d}", expires


def status(session: Session, today: date | None = None) -> KeyStatus:
    if not knox_license.enabled(session):
        return KeyStatus(OFF, "Knox is off", "Turn Samsung Knox on in Admin to use a key.")
    key = knox_license.configured_key(session)
    if not key:
        # W483 (operator): red. Samsung devices skip every Knox setting until
        # a key is set, so Knox on without one is a fault, not "not set up".
        return KeyStatus(BAD, "No key", NO_KEY_DETAIL)
    tail = key[-5:].upper()
    rows = session.execute(select(
        Device.oem_license_status, Device.oem_license_masked_key,
        Device.oem_license_activated_at, Device.oem_license_error_code,
    ).where(Device.oem_license_status.is_not(None))).all()

    on_key, other_key, failed = 0, 0, 0
    codes: Counter[int] = Counter()
    first: datetime | None = None
    for st, masked, activated, code in rows:
        if st == "ACTIVE" and masked and masked.upper().endswith(tail):
            on_key += 1
            if activated and (first is None or activated < first):
                first = activated
        elif st in ("ACTIVE", "OTHER_KEY"):
            other_key += 1
        elif st == "FAILED":
            failed += 1
            if code is not None:
                codes[int(code)] += 1

    # W536: the key that ships with ATLAS was first activated somewhere else,
    # so this box's first activation does not date its expiry.
    shipped = knox_license.key_is_shipped(session)
    expires = first + KEY_TERM if first and not shipped else None
    if on_key:
        level, headline = OK, "Valid"
        detail = f"Active on {on_key} device{'s' if on_key != 1 else ''} with this key (…{tail})"
        if expires:
            detail += f"; expires about {expires:%Y-%m-%d}"
    elif failed:
        level, headline = BAD, "Refused"
        common = ", ".join(f"{c}" for c, _ in codes.most_common(3)) or "no code"
        detail = f"Samsung refused this key on {failed} device{'s' if failed != 1 else ''} (code {common})"
    else:
        level, headline = WARN, "Not confirmed"
        detail = f"No device has activated this key (…{tail}) yet"
    if other_key and on_key:
        level = WARN
        detail += f"; {other_key} device{'s' if other_key != 1 else ''} still on another key"
    today = today or datetime.now(timezone.utc).date()
    exact = False
    if shipped:
        level, headline, detail, shipped_expiry = _shipped_expiry(level, headline, detail, today)
        if shipped_expiry is not None:
            expires = datetime(shipped_expiry.year, shipped_expiry.month, shipped_expiry.day, tzinfo=timezone.utc)
            exact = True
    days_left = (expires.date() - today).days if expires else None
    return KeyStatus(level, headline, detail, on_key, other_key, failed, dict(codes), first, expires,
                     exact, days_left, shipped)
