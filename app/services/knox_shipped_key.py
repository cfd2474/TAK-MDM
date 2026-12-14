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

"""The Knox license key that ships with ATLAS (W536, D130).

Samsung activates a key only for the app associated with it (package name and
signing certificate). An operator can make that association only with a Knox
Partner account and Samsung's approval, so most operators cannot use a key of
their own (issue #17, error 208). TAK-Solutions' commercial KPE Premium key is
associated with the ATLAS agent, so it activates on any ATLAS instance:
Samsung's license server knows the key, the app and the device, not the
instance.

⚠️ **This key is public by design.** It is in the released tree. What protects
it is the association: no other app can activate it.

⚠️ **One key for every instance.** If Samsung revokes it, or it expires (2 years
after activation; renewed in the Knox Admin Portal), Knox stops on every
instance that uses it. A renewed key that has new text is changed here, in a
release.

An operator's own key, entered in Admin › Samsung Knox, always wins
(`knox_license.configured_key`).
"""

from __future__ import annotations

from datetime import date

#: The key, or "" for a build that ships none (operators then enter their own).
KEY = "KLM09-COBPR-USHB7-B7V64-DB7OS-HITW2"

#: The day the key expires, from the Knox portal (ISO date), or "" when unknown.
#: ⚠️ Change it with the key: a renewed key and its new date go in one release.
EXPIRES = "2028-11-10"

#: How long before the expiry the console starts to ask for an update. A
#: renewed key reaches an instance only in a release its operator installs, so
#: the warning must leave time for that.
WARN_DAYS = 90


def key() -> str:
    return KEY.strip()


def expires() -> date | None:
    """The expiry of the shipped key, or None when there is no key or no date."""
    if not key() or not EXPIRES.strip():
        return None
    return date.fromisoformat(EXPIRES.strip())
