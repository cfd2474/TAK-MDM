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

"""Turn a submitted policy form back into a raw spec dict (W10).

Produces only the fields the operator *managed* — leaving a control at "Not
managed" omits it, so a narrow policy still stacks (D3/D18). The result is handed
straight to ``registry.validate_spec``: this module does no validation of its own,
so a bad value fails once, in the place that already reports it well.
"""

from __future__ import annotations

import json

from typing import Any, Protocol

from app.policies.form_schema import form_fields
from app.policies.specs.kiosk import ATLAS_CONSOLE_PACKAGE, MAX_DOCK, tile_identity



#: W394: the build picker's "Always the newest build" option.
NEWEST_CHOICE = "newest"

class _MultiDict(Protocol):
    def get(self, key: str, default: Any = None) -> Any: ...
    def getlist(self, key: str) -> list[str]: ...


def _looks_numeric(raw: str) -> bool:
    return raw.lstrip("-").isdigit()


def _int_or_none(raw: str | None) -> int | None:
    raw = (raw or "").strip()
    if raw == "":
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def parse_form(policy_type: str, form: _MultiDict) -> dict[str, Any]:
    spec: dict[str, Any] = {}

    for field in form_fields(policy_type):
        name = field.name

        if field.control == "bool":
            raw = (form.get(name) or "").strip()
            if raw == "true":
                spec[name] = True
            elif raw == "false":
                spec[name] = False
            # "" -> not managed

        elif field.control in ("int", "enum"):
            raw = (form.get(name) or "").strip()
            # ⚠️ An enum's values are not always numbers. Every enum reaching this
            # form today is an IntEnum, so coercing to int was harmless — until
            # W68 added string-valued ones, where `_int_or_none` would have
            # returned None and dropped the operator's choice in silence.
            # W493: and a text enum stays text even when its value looks like a
            # number (Knox time format "24" became 24 and the save was refused).
            if field.control == "enum" and raw and (field.text_choices or not _looks_numeric(raw)):
                spec[name] = raw
            else:
                value = _int_or_none(raw)
                if value is not None:
                    spec[name] = value

        elif field.control == "percent_slider":
            # W364: the tick box decides "managed". An unticked slider still
            # submits its position, which must not become a setting.
            if (form.get(f"{name}__on") or "").strip() == "on":
                value = _int_or_none(form.get(name))
                if value is not None:
                    spec[name] = value

        elif field.control in ("image_file", "animation_file", "animation_pick"):
            # A single managed-file id, or "" for "no image in this slot". Empty is
            # left unset rather than written as null, so the field stays absent and
            # does not contribute to a merge (to_stored uses exclude_unset).
            raw = (form.get(name) or "").strip()
            if raw:
                spec[name] = raw

        elif field.control in ("str", "password", "text", "kiosk_app", "activity_choice", "font_name",
                               "package_pick"):
            # The strip matters for `text`: a box holding only whitespace means the
            # operator cleared it, so the field goes absent ("stop managing this")
            # rather than being pushed as a blank string — which for the lock screen
            # message is a materially different instruction to the device, holding
            # it blank and keeping the user locked out of it (Android reference W42).
            raw = (form.get(name) or "").strip()
            if raw:
                spec[name] = raw

        elif field.control == "kiosk_apps":
            # ⚠️ Favourites are matched **by package, not by index**. An unchecked
            # checkbox does not submit at all, so a positional pairing would shift
            # every favourite after the first unchecked row onto the wrong app —
            # and the wrong app would look deliberate.
            packages = form.getlist(f"{name}__package_name")
            activities = form.getlist(f"{name}__activity")
            # ⚠️ Paired by index, which is safe for the same reason the activity
            # is: a select always submits something (W196).
            choices = form.getlist(f"{name}__version_choice")
            favorites = {v.strip() for v in form.getlist(f"{name}__favorite") if v}
            designed = (form.get("launcher_device_type") or "").strip()

            def at(key: str, index: int) -> str:
                values = form.getlist(key)
                return values[index] if index < len(values) else ""
            rows: list[dict[str, Any]] = []
            # W380: by tile identity, not package: the console and the agent's
            # Device Settings and Power tiles share a package.
            seen_tiles: set[str] = set()
            for i, package in enumerate(packages):
                package = (package or "").strip()
                if package == "__other__":
                    # W374: "Other built-in app", typed beside the picker.
                    package = at(f"{name}__other_package", i).strip()
                if not package:
                    continue
                row: dict[str, Any] = {"package_name": package}
                activity = (activities[i] if i < len(activities) else "").strip()
                if activity:
                    row["activity"] = activity
                if tile_identity(row) in seen_tiles:
                    continue
                seen_tiles.add(tile_identity(row))
                choice = (choices[i] if i < len(choices) else "") or ""
                if choice == "builtin":
                    row["builtin"] = True
                elif choice.startswith("pin:"):
                    sha = choice[4:].strip().lower()
                    if len(sha) == 64:
                        row["artifact_sha256"] = sha
                # W380: by tile identity, so the agent's Device Settings and Power
                # tiles dock apart from the console (one package, three tiles).
                if tile_identity(row) in favorites:
                    row["favorite"] = True
                # W371: where the designer put the tile. Hidden inputs, so
                # always submitted and safe to pair by index; "" = unplaced.
                if designed:
                    place = [_int_or_none(at(f"{name}__{k}", i)) for k in ("page", "row", "column")]
                    if all(v is not None for v in place) and not row.get("favorite"):
                        row["page"], row["row"], row["column"] = place
                # W496: the dock slot the designer put it in. Hidden, so paired
                # by index like the place; kept only on a docked row.
                slot = _int_or_none(at(f"{name}__dock_slot", i))
                if row.get("favorite") and slot is not None and 0 <= slot < MAX_DOCK:
                    row["dock_slot"] = slot
                rows.append(row)
            if rows:
                spec[name] = rows
            # W371: the grid the designer drew, which it owns (`ui_owned_by`).
            # ⚠️ W377: only with an app besides the console. The designer always
            # submits a layout now, and grid settings on a kiosk with no apps are
            # refused (`_launcher_settings_need_apps`): an untouched Kiosk
            # section would otherwise fail to save.
            if any(row["package_name"] != ATLAS_CONSOLE_PACKAGE for row in rows):
                columns = _int_or_none(form.get("launcher_columns"))
                if columns is not None:
                    spec["launcher_columns"] = columns
                if designed:
                    spec["launcher_device_type"] = designed
                    for key in ("launcher_rows", "launcher_pages"):
                        value = _int_or_none(form.get(key))
                        if value is not None:
                            spec[key] = value

        elif field.control == "kiosk_app_version":
            # ⚠️ One field, one build. The select carries `pin:<sha>` like every
            # other build select; anything else — the empty first option, or a
            # value from before this field existed — leaves the key out, so the
            # policy reads as "no build chosen" rather than as a bad one.
            chosen = (form.get(name) or "").strip()
            if chosen.startswith("pin:"):
                sha = chosen[4:].strip().lower()
                if len(sha) == 64:
                    spec[name] = sha

        elif field.control == "geofences":
            # ⚠️ Paired **by position**, which is safe here because every control
            # in this row is an input or a select and both submit on every row.
            # The screen lock is a select rather than a checkbox for exactly that
            # reason: an unchecked checkbox submits nothing at all, so one would
            # shift every later row's setting onto the wrong fence — the same
            # shape of bug the kiosk favourites note above records.
            names = form.getlist(f"{name}__name")
            latitudes = form.getlist(f"{name}__latitude")
            longitudes = form.getlist(f"{name}__longitude")
            radii = form.getlist(f"{name}__radius_m")
            triggers = form.getlist(f"{name}__trigger")
            wifis = form.getlist(f"{name}__wifi")
            bluetooths = form.getlist(f"{name}__bluetooth")
            overrides = form.getlist(f"{name}__reporting_interval_override_minutes")
            passwords = form.getlist(f"{name}__password")

            def _at(values: list[str], index: int, default: str = "") -> str:
                return values[index].strip() if index < len(values) else default

            fences: list[dict[str, Any]] = []
            used: set[str] = set()
            for i in range(len(latitudes)):
                latitude = _at(latitudes, i)
                longitude = _at(longitudes, i)
                if not latitude or not longitude:
                    # A blank row is the one the operator added and did not fill
                    # in. Dropped rather than refused: a half-typed fence should
                    # not cost them the rest of the form.
                    continue

                lock = _at(passwords, i, "none") or "none"

                label = _at(names, i) or f"fence {i + 1}"
                # Names are the merge key across stacked policies, so two fences
                # sharing one would silently collapse into a single fence.
                if label in used:
                    label = f"{label} ({i + 1})"
                used.add(label)

                fence: dict[str, Any] = {
                    "name": label,
                    "latitude": latitude,
                    "longitude": longitude,
                    "radius_m": _at(radii, i, "200") or "200",
                    "trigger": _at(triggers, i, "entry") or "entry",
                    "wifi": _at(wifis, i, "unmanaged") or "unmanaged",
                    "bluetooth": _at(bluetooths, i, "unmanaged") or "unmanaged",
                    "password": lock,
                }
                override = _at(overrides, i, "0") or "0"
                fence["reporting_interval_override_minutes"] = override
                fences.append(fence)

            if fences:
                spec[name] = fences

        elif field.control == "storefront":
            # A uuid or nothing. Left out of the spec entirely when blank, so a
            # policy that sets no store is a policy with no opinion about the
            # store rather than one asserting an empty shelf.
            chosen = (form.get(name) or "").strip()
            if chosen:
                spec[name] = chosen

        elif field.control == "enum_set":
            # W466d: ticked boxes, in the order the form lists them. None ticked
            # is "not managed", not "allow nothing".
            ticked = set(form.getlist(name))
            chosen = [c.value for c in field.choices if c.value in ticked]
            if chosen:
                spec[name] = chosen

        elif field.control in ("package_list", "path_list"):
            items = [v.strip() for v in form.getlist(name) if v and v.strip()]
            # De-dupe, keep order.
            seen: set[str] = set()
            ordered = [x for x in items if not (x in seen or seen.add(x))]
            if ordered:
                spec[name] = ordered

        elif field.control == "domain_list":
            # W369: one text box, one pattern per line, so a long list can be
            # pasted in. Blank lines and # notes are dropped here; normalising,
            # de-duplicating and refusing bad patterns is the spec's job.
            lines = [line.strip() for line in (form.get(name) or "").splitlines()]
            patterns = [line for line in lines if line and not line.startswith("#")]
            if patterns:
                spec[name] = patterns

        elif field.control == "atak_core":
            # One entry, not a list — a device has one ATAK. Left out of the
            # spec entirely when no package is picked, so "no ATAK on this
            # policy" is an absence rather than an empty object that would beat
            # a lower-ranked policy naming one.
            package = (form.get(f"{name}__package_name") or "").strip()
            if package:
                row: dict[str, Any] = {"package_name": package}
                choice = (form.get(f"{name}__version_choice") or "").strip()
                if choice == NEWEST_CHOICE:
                    row["newest"] = True  # W394
                elif choice.startswith("pin:"):
                    sha = choice[4:].strip().lower()
                    if len(sha) == 64:
                        row["artifact_sha256"] = sha
                # W425: the ATAK version the build was chosen within. Kept
                # with a pin too, so the editor reopens on it.
                line = (form.get(f"{name}__atak_line") or "").strip()
                if line:
                    row["atak_line"] = line
                # W424: the box carries the package it was ticked for, so a
                # tick left over from another ATAK choice cannot apply here.
                if form.get(f"{name}__remove_when_no_longer_required") == package:
                    row["remove_when_no_longer_required"] = True
                spec[name] = row

        elif field.control == "atak_error_logging":
            # W416: a tick box, saved only alongside an ATAK Core choice. A
            # policy with no ATAK says nothing about ATAK's logging; one with
            # ATAK always says on or off, because an unticked box sends nothing.
            if (form.get("atak_core__package_name") or "").strip():
                spec[name] = form.get(name) == "on"

        elif field.control in ("app_list", "atak_plugins"):
            packages = form.getlist(f"{name}__package_name")
            # Shared with `atak_plugins`, which is the same control drawn from a
            # different half of the library (W141) — the rows parse identically
            # because a plugin is a required app that happens to declare which
            # ATAK it needs.
            #
            # ⚠️ One intent left (W139): `pin:<sha>` names the build to install.
            # The select also carried "" for latest-published and `min:<code>`
            # for a floor, and both were automatic-selection modes the server
            # has stopped honouring. `min:` is not parsed any more — writing a
            # floor a resolver ignores would produce a policy that silently
            # installs nothing.
            choices = form.getlist(f"{name}__version_choice")
            # ⚠️ **A set of package names, not a list paired by position**
            # (W192). An unchecked checkbox does not submit at all, so index
            # pairing would shift every tick after the first unticked row onto
            # the wrong app — the trap `_kiosk_apps` records, and the cost here
            # is uninstalling an app nobody marked. The control carries its own
            # package name, so there is nothing to line up.
            # The blank filter is tidiness, not a control, and a mutation
            # sweep says so: an unfilled row submits "", which matches no
            # package name because a blank package is skipped above. Kept for
            # the set it produces being the set it claims to be.
            removable = {
                value.strip()
                for value in form.getlist(f"{name}__remove_when_no_longer_required")
                if value and value.strip()
            }
            rows: list[dict[str, Any]] = []
            for i, package in enumerate(packages):
                package = (package or "").strip()
                if not package:
                    continue
                row: dict[str, Any] = {"package_name": package}
                choice = (choices[i] if i < len(choices) else "") or ""
                if choice == NEWEST_CHOICE:
                    # W394: "Always the newest build", an explicit choice.
                    row["newest"] = True
                elif choice.startswith("pin:"):
                    sha = choice[4:].strip().lower()
                    if len(sha) == 64:
                        row["artifact_sha256"] = sha
                # Written only when true, so a policy nobody has ticked stays
                # byte-identical to one saved before this field existed.
                if package in removable:
                    row["remove_when_no_longer_required"] = True
                rows.append(row)
            if rows:
                spec[name] = rows

        elif field.control == "ca_list":
            # A plain list of file ids — no destination, no extraction. Blank rows
            # are the ones an operator added and did not fill in, and duplicates
            # would install the same anchor twice.
            seen_ids: set[str] = set()
            ids = []
            for raw in form.getlist(name):
                value = (raw or "").strip()
                if not value or value in seen_ids:
                    continue
                seen_ids.add(value)
                ids.append(value)
            if ids:
                spec[name] = ids

        elif field.control == "file_list":
            file_ids = form.getlist(f"{name}__file_id")
            dests = form.getlist(f"{name}__dest_path")
            avails = form.getlist(f"{name}__availability")
            persists = form.getlist(f"{name}__persist")
            extracts = form.getlist(f"{name}__extract")
            extract_tos = form.getlist(f"{name}__extract_to")
            overwrites = form.getlist(f"{name}__overwrite")
            rows = []
            for i, file_id in enumerate(file_ids):
                file_id = (file_id or "").strip()
                dest = (dests[i] if i < len(dests) else "").strip()
                # ⚠️ GitHub #8: only a row with no file is the editor's blank row.
                # A file with no destination goes on to the spec, which refuses
                # it with a message. Dropping it here saved the policy without
                # the file and without a word -- and, when it was the section's
                # only row, removed the whole File Management section.
                if not file_id:
                    continue
                row = {"file_id": file_id, "dest_path": dest}
                if i < len(avails) and avails[i]:
                    row["availability"] = avails[i]
                persist = persists[i] if i < len(persists) else "inherit"
                if persist in ("yes", "no"):
                    row["persist"] = persist == "yes"
                # A per-row select, so every row sends a value and position
                # pairs safely. It was a checkbox, which sends nothing when
                # unticked: with two rows, a tick on the second applied to the
                # first (GitHub #8). "on" is still read, from a page loaded
                # before the change, where it is right for a single row.
                if i < len(extracts) and extracts[i] in ("yes", "on"):
                    row["extract"] = True
                    et = (extract_tos[i] if i < len(extract_tos) else "").strip()
                    if et:
                        row["extract_to"] = et
                if i < len(overwrites) and overwrites[i]:
                    row["overwrite"] = overwrites[i]
                rows.append(row)
            if rows:
                spec[name] = rows

        elif field.control == "app_configs":
            # values arrives as JSON because the keys belong to the app, not to
            # this form (W49). Parsed here rather than trusted: it reaches us
            # through a hidden input, so it is operator-supplied like anything else.
            packages = form.getlist(f"{name}__package_name")
            raw_values = form.getlist(f"{name}__values")
            # W405: keys typed in by hand, and their types. A hidden input on
            # every row, so pairing by position is safe (unlike a checkbox).
            raw_custom = form.getlist(f"{name}__custom_types")
            rows = []
            for i, package in enumerate(packages):
                package = (package or "").strip()
                if not package:
                    continue
                try:
                    values = json.loads(raw_values[i] if i < len(raw_values) else "{}")
                except (ValueError, IndexError):
                    continue
                if not isinstance(values, dict):
                    continue
                # A configuration with nothing in it would push an empty Bundle,
                # which is a real instruction to an app — "forget your settings" —
                # and never what an operator meant by leaving the form blank.
                if not values:
                    continue
                row = {
                    "package_name": package,
                    "values": {str(k): str(v) for k, v in values.items()},
                }
                try:
                    custom = json.loads(raw_custom[i] if i < len(raw_custom) else "{}")
                except ValueError:
                    custom = {}
                # Only keys this row actually sets; written only when there are
                # any, so a policy without them is byte-identical to before.
                if isinstance(custom, dict):
                    custom = {str(k): str(t) for k, t in custom.items() if str(k) in row["values"]}
                    if custom:
                        row["custom_types"] = custom
                rows.append(row)
            if rows:
                spec[name] = rows

        elif field.control in ("data_package_list", "dted_list"):
            # ⚠️ No destination, no persist, no overwrite — a data package has
            # none of those by design (see DataPackageEntry). The row carries the
            # managed file and a title, and nothing that could express "put it
            # back", which is the one instruction that must never reach a device.
            file_ids = form.getlist(f"{name}__file_id")
            titles = form.getlist(f"{name}__title")
            rows: list[dict[str, Any]] = []
            seen_ids: set[str] = set()
            for i, file_id in enumerate(file_ids):
                file_id = (file_id or "").strip()
                if not file_id or file_id in seen_ids:
                    continue
                seen_ids.add(file_id)
                row: dict[str, Any] = {"file_id": file_id}
                title = (titles[i] if i < len(titles) else "").strip()
                if title:
                    row["title"] = title
                rows.append(row)
            if rows:
                spec[name] = rows

        elif field.control in ("auto_load_plugins", "suspend_apps"):
            # One checkbox per app (W304, W323); only ticked ones are submitted. Sorted
            # and de-duplicated so an unchanged policy stores identical values.
            ticked = sorted({(p or "").strip() for p in form.getlist(name)} - {""})
            if ticked:
                spec[name] = ticked

        elif field.control == "atak_core_prefs":
            # ⚠️ An empty box means "not managed", exactly as it does for every
            # other text control here — never "set this setting to the empty
            # string". ATAK stores what it is given, so a blank submitted as a
            # value would wipe a callsign or a server address rather than leave
            # it alone, and the console would show it as configured.
            keys = form.getlist(f"{name}__key")
            values = form.getlist(f"{name}__value")
            rows: list[dict[str, Any]] = []
            seen_keys: set[str] = set()
            for i, key in enumerate(keys):
                key = (key or "").strip()
                value = (values[i] if i < len(values) else "").strip()
                # ⚠️ The de-dupe is a real safety net, not tidiness. If the
                # table's script fails part way through building, the hidden
                # fallback inputs the server rendered are still in the form
                # alongside the rows it did manage — the same key twice. First
                # one wins, which is the server-rendered value, which is what the
                # policy already held.
                if not key or not value or key in seen_keys:
                    continue
                seen_keys.add(key)
                rows.append({"key": key, "value": value})
            if rows:
                spec[name] = rows

        elif field.control == "atak_toolbars":
            # W430: one row per toolbar kept; a removed one posts nothing. Its
            # members travel as a JSON list: they are ATAK's own strings and
            # hold commas, so no separator would be safe.
            uids = form.getlist(f"{name}__uid")
            titles = form.getlist(f"{name}__title")
            raw_members = form.getlist(f"{name}__members")
            toolbars = []
            for i, uid in enumerate(uids):
                uid = (uid or "").strip()
                title = (titles[i] if i < len(titles) else "").strip()
                try:
                    members = json.loads(raw_members[i] if i < len(raw_members) else "[]")
                except ValueError:
                    members = []
                if uid and title and isinstance(members, list):
                    toolbars.append({"uid": uid, "title": title, "members": [str(m) for m in members]})
            if toolbars:
                spec[name] = toolbars

        elif field.control == "atak_active_toolbar":
            # W430: None is "leave each device on the toolbar it is using".
            chosen = (form.get(name) or "").strip()
            if chosen:
                spec[name] = chosen

        elif field.control == "atak_toolbar_layout":
            # W431: "" is not managed; only ATAK's two values are kept.
            chosen = (form.get(name) or "").strip()
            if chosen in ("grid", "list"):
                spec[name] = chosen

        elif field.control == "plugin_prefs":
            # Same shape as `app_configs`, and for the same reason: the keys
            # belong to the plugin, so they travel as JSON in a hidden input
            # rather than as form field names this server would have to know.
            packages = form.getlist(f"{name}__package_name")
            raw_values = form.getlist(f"{name}__values")
            rows = []
            for i, package in enumerate(packages):
                package = (package or "").strip()
                if not package:
                    continue
                try:
                    values = json.loads(raw_values[i] if i < len(raw_values) else "{}")
                except (ValueError, IndexError):
                    continue
                if not isinstance(values, dict) or not values:
                    # A plugin with nothing selected is dropped rather than sent:
                    # an empty entry still occupies the merge slot for that
                    # package, so it would suppress a lower-ranked policy's real
                    # configuration with nothing on screen to explain it.
                    continue
                rows.append(
                    {
                        "package_name": package,
                        "values": {str(k): str(v) for k, v in values.items()},
                    }
                )
            if rows:
                spec[name] = rows

        elif field.control == "app_blocks":
            # W465: one row per app; a row naming no app blocks nothing.
            packages = form.getlist(f"{name}__package_name")
            networks = form.getlist(f"{name}__network")
            rows = []
            for i, raw_package in enumerate(packages):
                package = (raw_package or "").strip()
                if not package:
                    continue
                row: dict[str, Any] = {"package_name": package}
                network = _int_or_none(networks[i] if i < len(networks) else None)
                if network is not None:
                    row["network"] = network
                rows.append(row)
            if rows:
                spec[name] = rows

        elif field.control == "ip_rules":
            # W486b: one row per rule; a row with no address says nothing.
            cols = {c: form.getlist(f"{name}__{c}") for c in ("action", "address", "port", "protocol", "network")}

            def cell(col: str, i: int) -> str:
                values = cols[col]
                return (values[i] if i < len(values) else "").strip()

            rows = []
            for i in range(len(cols["address"])):
                if not cell("address", i):
                    continue
                row: dict[str, Any] = {
                    "action": cell("action", i) or "block",
                    "address": cell("address", i),
                    "port": cell("port", i) or "*",
                    "protocol": cell("protocol", i) or "all",
                }
                network = _int_or_none(cell("network", i))
                if network is not None:
                    row["network"] = network
                rows.append(row)
            if rows:
                spec[name] = rows

        elif field.control == "autostart_timing":
            # W511: one row per app; a row naming no app times nothing.
            cols = {c: form.getlist(f"{name}__{c}") for c in
                    ("package_name", "wait_seconds", "front_seconds", "return_home", "start_mode")}

            def cell(col: str, i: int) -> str:
                values = cols[col]
                return (values[i] if i < len(values) else "").strip()

            rows = []
            for i in range(len(cols["package_name"])):
                package = cell("package_name", i)
                if not package:
                    continue
                row = {"package_name": package, "return_home": cell("return_home", i) != "no"}
                # W556: "always" opens it after every restart. Written only when
                # chosen, so a row saved before W556 reads back unchanged.
                if cell("start_mode", i) == "always":
                    row["always_open"] = True
                for col in ("wait_seconds", "front_seconds"):
                    number = _int_or_none(cell(col, i))
                    if number is not None:
                        row[col] = number
                rows.append(row)
            if rows:
                spec[name] = rows

        elif field.control == "usb_access":
            # W476: one row per app and USB device; a row naming no app grants nothing.
            packages = form.getlist(f"{name}__package_name")
            vendors = form.getlist(f"{name}__vendor_id")
            products = form.getlist(f"{name}__product_id")
            rows = []
            for i, raw in enumerate(packages):
                package = (raw or "").strip()
                if not package:
                    continue
                rows.append({
                    "package_name": package,
                    "vendor_id": (vendors[i] if i < len(vendors) else "").strip(),
                    "product_id": (products[i] if i < len(products) else "").strip(),
                })
            if rows:
                spec[name] = rows

        elif field.control == "key_mappings":
            # W469: one row per key and press; a row naming no app maps nothing.
            cols = {c: form.getlist(f"{name}__{c}") for c in
                    ("key", "press", "action", "package_name", "intent_action", "release_action")}

            def cell(col: str, i: int) -> str:
                values = cols[col]
                return (values[i] if i < len(values) else "").strip()

            rows = []
            for i in range(len(cols["package_name"])):
                package = cell("package_name", i)
                if not package:
                    continue
                row: dict[str, Any] = {"package_name": package}
                for col in ("key", "press"):
                    number = _int_or_none(cell(col, i))
                    if number is not None:
                        row[col] = number
                if cell("action", i):
                    row["action"] = cell("action", i)
                # W470: the name boxes are hidden, not removed, for Open app.
                if row.get("action") == "send_to_app":
                    for col in ("intent_action", "release_action"):
                        if cell(col, i):
                            row[col] = cell(col, i)
                rows.append(row)
            if rows:
                spec[name] = rows

        elif field.control in ("usage_rules", "app_usage_rules"):
            periods = form.getlist(f"{name}__period")
            metrics = form.getlist(f"{name}__metric")
            thresholds = form.getlist(f"{name}__threshold_mb")
            packages = form.getlist(f"{name}__package_name")
            rows = []
            for i, raw_threshold in enumerate(thresholds):
                threshold = _int_or_none(raw_threshold)
                # The threshold is the row: an empty one is a blank template row
                # the operator added and never filled in, not a rule to enforce.
                if threshold is None:
                    continue
                row: dict[str, Any] = {"threshold_mb": threshold}
                period = _int_or_none(periods[i] if i < len(periods) else None)
                if period is not None:
                    row["period"] = period
                metric = _int_or_none(metrics[i] if i < len(metrics) else None)
                if metric is not None:
                    row["metric"] = metric
                if field.control == "app_usage_rules":
                    package = (packages[i] if i < len(packages) else "").strip()
                    if not package:
                        continue  # a per-app rule naming no app restricts nothing
                    row["package_name"] = package
                rows.append(row)
            if rows:
                spec[name] = rows

        elif field.control == "tak_servers":
            # W365. A blank password is left out on purpose: the save fills it
            # from the stored connection (app/policies/secrets.py), because the
            # editor never renders a stored password back.
            columns = {
                key: form.getlist(f"{name}__{key}")
                for key in (
                    "name", "host", "port", "protocol", "auth", "username", "password",
                    "truststore_sha256", "truststore_password", "truststore_description",
                    "client_cert_sha256", "client_cert_password", "client_cert_description",
                    "enrollment_roots_pem", "remove",
                )
            }
            rows = []
            for i, host in enumerate(columns["host"]):
                host = (host or "").strip()
                if not host:
                    continue  # a blank template row the operator never filled in
                row: dict[str, Any] = {"host": host}
                for key in (
                    "name", "protocol", "auth", "username",
                    "truststore_sha256", "truststore_description",
                    "client_cert_sha256", "client_cert_description", "enrollment_roots_pem",
                ):
                    value = (columns[key][i] if i < len(columns[key]) else "").strip()
                    if value:
                        row[key] = value
                # Passwords are taken verbatim: a space can be part of one.
                for key in ("password", "truststore_password", "client_cert_password"):
                    value = columns[key][i] if i < len(columns[key]) else ""
                    if value:
                        row[key] = value
                port = _int_or_none(columns["port"][i] if i < len(columns["port"]) else None)
                if port is not None:
                    row["port"] = port
                row["remove_when_no_longer_required"] = _yes(columns["remove"], i, default=False)
                rows.append(row)
            if rows:
                spec[name] = rows

        elif field.control == "wifi_list":
            ssids = form.getlist(f"{name}__ssid")
            security = form.getlist(f"{name}__security")
            passwords = form.getlist(f"{name}__password")
            hidden = form.getlist(f"{name}__hidden")
            rows = []
            for i, ssid in enumerate(ssids):
                ssid = (ssid or "").strip()
                if not ssid:
                    continue
                row = {"ssid": ssid}
                _put(row, "security", security, i)
                row["hidden"] = _yes(hidden, i, default=False)
                pw = (passwords[i] if i < len(passwords) else "").strip()
                if pw:
                    row["password"] = pw
                rows.append(row)
            if rows:
                spec[name] = rows

    return spec


def _put(row: dict, key: str, values: list[str], i: int) -> None:
    if i < len(values) and values[i]:
        row[key] = values[i]


def _yes(values: list[str], i: int, *, default: bool) -> bool:
    if i < len(values) and values[i] in ("yes", "no"):
        return values[i] == "yes"
    return default
