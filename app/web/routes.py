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

"""Server-rendered admin portal.

Deliberately plain: Jinja templates and a little vanilla JavaScript inside the
existing application, so there is no Node toolchain, no build step, and no second
container to keep running. The whole console ships with `docker compose up`.

Every route here is guarded by `admin_required`, applied at router registration in
`app.main` so a new page is protected by default. In deployment that means an
Authentik proxy provider in front; `admin_auth_mode=disabled` leaves it open and is
for local development only.

The console is also blocked at the device-facing port: it lives at `/` on the same
application devices reach at :8443, so nginx default-denies there and opts back in
only the device endpoints.
"""

from __future__ import annotations

from contextlib import suppress

import csv
import io
import shutil
import os
import zipfile
import json
import re
from concurrent.futures import ThreadPoolExecutor
import tempfile
from contextvars import ContextVar
import uuid
from collections import OrderedDict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from collections.abc import Iterator
from typing import Any

import qrcode
import qrcode.image.svg
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import (
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
    StreamingResponse,
)
from fastapi.templating import Jinja2Templates
from jinja2 import pass_context
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.routers.assignments import reject_unassignable
from app.api import uploads
from app.api.deps import (
    get_atak_log_store,
    get_bundle_signer,
    get_db,
    get_enrollment_qr_guard,
    get_session_factory,
    get_storage,
    get_token_vault,
)
from app.security import ca as ca_module
from app.security.ca import CertificateAuthority
from app.security import admin_auth, audit_trail, csrf
from app.security import headers as security_headers
from app.security.admin_auth import AdminIdentity, admin_required
from app.security.authorization import Gate, get_device_scope, get_gate
from app.services.admin_scopes import DeviceScope
from app.services import abi_label, admin_scopes, release_check
from app.services import web_activity as web_activity_service
from app.services.authentik_roster import AuthentikRoster, RosterReader
from app.security import permissions
from app.services import enrollment_scope, policy_scope
from app.security.bundle import BundleSigner
from app.security.enrollment_qr import EnrollmentQrGuard
from app.security.token_vault import TokenVault
from app.version import build_info
from app.artifacts import app_restrictions
from app.policies import app_stores
from app.artifacts.storage import ArtifactStorage
from app.config import Settings, get_settings
from app.db.models import (
    BulkAction,
    enrollment_token_group,
    DeviceHealthSample,
    StandardAdminScope,
    AlertRecipient,
    AlertRule,
    AppPackage,
    AppPackageVersion,
    Assignment,
    AssignmentScope,
    CommandStatus,
    CommandType,
    Device,
    DeviceCommand,
    DeviceGroup,
    EnrollmentQrRecipe,
    EnrollmentState,
    EnrollmentToken,
    AppGroup,
    CustomAttribute,
    DeviceCertificate,
    ManagedFile,
    PartRole,
    Policy,
    PolicyProfile,
    PolicyVersion,
    ProfileAssignment,
    Storefront,
    TakGovLinkStatus,
)
from app.policies import creator_catalog
from app.policies import form_parse, form_schema
from app.policies import web_filter_rules
from app.policies.registry import PolicyTypeError, registry
from app.policies.specs import kiosk as kiosk_spec
from app.policies.specs.kiosk import ATLAS_CONSOLE_PACKAGE
from app.services import qr_recipes
from app.services import bulk_actions
from app.services import auto_groups
from app.services import tak_certs
from app.services import kiosk_maintenance
from app.services.remote_assist import RemoteAssist, RemoteAssistError, remote_assist_for
from app.services import remote_assist as remote_assist_service
from app.services import autostart_report as autostart_report_service
from app.services import agent_versions
from app.services import update_now as update_now_service
from app.services import update_history as update_history_service
from app.services import volume_report
from app.services import device_events, fleet_health, health_chart, health_view
from app.services import update_status
from app.services import tak_ca
from app.services import tak_ca_retirement
from app.services import tak_server_cas
from app.services import renewal_readiness
from app.services import library_withdrawal
from app.services import builtin_apps
from app.services import kiosk_atak
from app.services import plugin_companions
from app.services import app_update_findings
from app.services import assignment_rank
from app.services import device_sections
from app.services import policy_config_export
from app.services import policy_config_import
from app.services import policy_export
from app.services import app_config_files, app_config_secrets
from app.services import web_filter_delivery, web_filter_status
from app.services import distrusted_cas
from app.services import atak_pref_extracts
from app.policies import secrets as policy_secrets
from app.services import storage_usage
from app.services import dashboard_fleet, dashboard_map, dashboard_status, dashboard_trends, dashboard_updates, host_resources
from app.services import agent_update as agent_update_service
from app.services import audit, audit_diff, audit_log, audit_retention
from app.services import breach as breach_service
from app.services import clock
from app.services import deployment
from app.services import device_health
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile as StarletteUploadFile

from app.artifacts import dted
from app.artifacts import mission_package
from app.services import atak_compat
from app.services import bypass_pin
from app.services import enrollment_holds
from app.services import atak_config
from app.services import atak_pref_import
from app.services import atak_toolbars
from app.services import data_packages as data_package_service
from app.services import data_package_conflicts as dp_conflicts
from app.services import app_config_bundles
from app.services import import_jobs
from app.services import tak_gov
from app.services import tak_gov_link
from app.services import app_groups as app_group_service
from app.services import storefronts as storefront_service
from app.services.app_sources import repos as app_repos
from app.services.app_sources import takwerx as takwerx_source
from app.services import commands as command_service
from app.services import content_admin
from app.services import custom_attributes as attribute_service
from app.services import build_compat
from app.services import pin_check
from app.services import system_app_updates
from app.services import device_variables
from app.services import device_inventory_csv as inventory_csv
from app.services import files as file_service
from app.services import geocoding
from app.services import alert_rules
from app.services import alerts as alert_service
from app.services import mail
from app.services import atlas_plugin, compliance_actions, device_attestation, device_type, play_profiles, plugin_status, reserved_packages
from app.services import guides as guide_service
from app.services import reports as report_service
from app.services import animation_maker
from app.services import catalog_status
from app.services import data_block_status
from app.services import system_report
from app.services import knox_key_status
from app.services import knox_license
from app.services import knox_shipped_key
from app.services import settings_store
from app.services import device_identity
from app.services import device_logs as log_service
from app.services import atak_log_archive
from app.services import device_cert_status
from app.services import reinstatement
from app.services import cert_policy
from app.services import package_reports
from app.services import web_shortcuts
from app.services import site_icon
from app.artifacts import shortcut_builder
from app.services import locations as location_service
from app.services import effective_policy as eff
from app.services import fleet as fleet_service
from app.services import packages as package_service
from app.services import policy_admin
from app.services import profiles as profile_service
from app.services import provisioning
from app.services.enrollment import (
    EnrollmentError,
    get_primary_token,
    retire_and_create_primary,
    reveal_secret,
    token_for_group,
    revoke_device_certificates,
    revoke_token,
)


def get_remote_assist(settings: Settings = Depends(get_settings)) -> RemoteAssist:
    """W551: the Remote Assist this deployment talks to. Tests replace it."""
    return remote_assist_for(settings)

router = APIRouter(tags=["admin-ui"], include_in_schema=False)

_TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
_TEMPLATES.env.filters["pretty_json"] = lambda value: json.dumps(value, indent=2, sort_keys=True)

# ⚠️ A global, not request context. `_policy_form.html` is pulled in with
# `{% from ... import %}`, and an imported macro cannot see the caller's context
# — a bare name inside one renders *empty* rather than raising, which is how the
# storefront select shipped blank in W140. These groups are a constant, so the
# environment is the honest place for them and the macro hop stops mattering.
_TEMPLATES.env.globals["store_groups"] = app_stores.STORE_GROUPS
# The ATLAS console's package (W197), for the kiosk tile the operator cannot
# remove. A global for exactly the reason above: `_kiosk_apps` is an imported
# macro, so a bare name would render as the empty string and the tile would
# submit no package at all.
_TEMPLATES.env.globals["atlas_console_package"] = ATLAS_CONSOLE_PACKAGE
# W374: the device's own apps a kiosk tile can be, without a library build.
_TEMPLATES.env.globals["builtin_suite"] = builtin_apps.GOOGLE_SUITE
# W555: apps a new policy row follows with "Always the newest build" by default,
# because their own server keeps the library current (Remote Assist).
from app.services.app_sources.remote_assist import APP_PACKAGE as _RA_APP_PACKAGE  # noqa: E402

_TEMPLATES.env.globals["follow_newest_packages"] = frozenset({_RA_APP_PACKAGE})


def _spec_rows(
    spec: Any,
    policy_type: str | None = None,
    names: dict[str, str] | None = None,
) -> list[dict[str, str]]:
    """A policy spec as flat label/value rows for a readable, no-JSON summary.

    Given the policy type, field labels come from the spec's own ``title`` (the
    same text the editor shows); otherwise the raw key is de-underscored.
    """
    # Referenced ids rendered as the thing they name. A wallpaper summary reading
    # "45cc5418-3aae-…" tells an operator nothing about which picture it is.
    names = names or {}
    labels: dict[str, str] = {}
    if policy_type:
        try:
            labels = {f.name: f.label for f in form_schema.form_fields(policy_type)}
        except Exception:
            labels = {}
    rows: list[dict[str, str]] = []

    def render(value: Any) -> str:
        if isinstance(value, bool):
            return "yes" if value else "no"
        if isinstance(value, list):
            if not value:
                return "(none)"
            if all(not isinstance(v, (dict, list)) for v in value):
                return ", ".join(str(v) for v in value)
            return "; ".join(
                ", ".join(f"{k}={render(v2)}" for k, v2 in v.items())
                if isinstance(v, dict) else render(v)
                for v in value
            )
        if isinstance(value, dict):
            return ", ".join(f"{k}={render(v)}" for k, v in value.items())
        return names.get(str(value), str(value))

    if policy_type:
        # W365: a stored password is never rendered back, summaries included.
        spec = policy_secrets.redact(policy_type, spec)
        # W370: nor an app or ATAK setting whose name says it is secret.
        spec = device_variables.mask_spec(policy_type, spec)
        # W392: an uploaded file by its name, never its reference or bytes.
        spec = app_config_files.describe_spec(policy_type, spec)
    for key, value in (spec or {}).items():
        rows.append(
            {"label": labels.get(key, key.replace("_", " ")), "value": render(value)}
        )
    return rows


_TEMPLATES.env.filters["spec_rows"] = _spec_rows
# W392, W571: an app configuration value as a person reads it in a policy's row.
_TEMPLATES.env.globals["app_config_summary"] = device_variables.summary
_TEMPLATES.env.globals["secret_address_names"] = app_config_secrets.ADDRESS_NAMES
_TEMPLATES.env.globals["secret_name_parts"] = device_variables.secret_name_parts
# W371: the kiosk layout designer's limits, straight from the policy.
# W380: the agent's Device Settings and Power tiles, by activity.
_TEMPLATES.env.globals["kiosk_system_tiles"] = kiosk_spec.SYSTEM_TILES
_TEMPLATES.env.globals["kiosk_grid_limits"] = {
    "types": {kind.value: limits for kind, limits in kiosk_spec.GRID_LIMITS.items()},
    "max_pages": kiosk_spec.MAX_PAGES,
    # W376: the dock row's slots.
    "max_dock": kiosk_spec.MAX_DOCK,
}
# A filter, not context: Jinja macros do not inherit the page context, and the
# version picker lives inside one. Parsing stays in Python either way.
_TEMPLATES.env.filters["atak_target"] = atak_compat.plugin_target
#: ATAK's own versionName -> the line a plugin would have to target (W141).
_TEMPLATES.env.filters["atak_line_of"] = atak_compat.atak_line
# W498: a build's CPU type in words ("32-bit", "64-bit").
_TEMPLATES.env.filters["bitness"] = abi_label.bitness
# W425: the ATAK Core row's version dropdown.
_TEMPLATES.env.filters["atak_lines"] = atak_compat.lines_of
_TEMPLATES.env.filters["newest_in_line"] = atak_compat.newest_in_line
# W430: the plugins a saved toolbar's tools belong to.
_TEMPLATES.env.filters["toolbar_plugins"] = atak_toolbars.plugins_used
# W407: `{% if name is atak %}`, the rule `atak_compat.is_atak` applies.
_TEMPLATES.env.tests["atak"] = atak_compat.is_atak
_TEMPLATES.env.filters["category_label"] = lambda key: (
    creator_catalog.get(key).label if creator_catalog.get(key) else key
)


def _declared_plugin_api(package) -> str | None:
    """The `plugin-api` an uploaded app's deployed build declares, if any (W90).

    ⚠️ **It lives on the *version*, not the package.** Reading `package.plugin_api`
    in a template is not an error — Jinja resolves a missing attribute to
    Undefined, which is falsy — so the plugin marker in the settings picker simply
    never appeared, on a library made almost entirely of plugins.

    Best-effort by design: a build uploaded before `plugin_api` was recorded has
    it NULL until `backfill_plugin_api` runs, and the picker must not imply the
    unmarked apps are the non-plugins.
    """
    # ⚠️ Not `package_service.newest`, which takes a session it does not
    # currently use. A filter has none to give, and passing None would work only
    # until that function grows a query — at which point it would fail inside a
    # template render, which is the worst place to find out.
    if not package.versions:
        return None
    return max(package.versions, key=lambda v: v.version_code).plugin_api


_TEMPLATES.env.filters["plugin_api"] = _declared_plugin_api


@pass_context
def _localtime(ctx: Any, moment: Any, fmt: str = "%Y-%m-%d %H:%M") -> str:
    """Jinja's `|localtime`: one instant, in the console's configured zone.

    ⚠️ **Every rendered timestamp goes through here**, and that is the point rather
    than tidiness. Before W163 each template called `.strftime()` on the model
    attribute directly — 22 sites — and a site that was missed would not fail, it
    would quietly keep printing UTC beside times that had become local. A page
    showing two zones with no way to tell them apart is worse than one honestly
    showing UTC everywhere, so `tests/test_timezone.py` scans the templates and
    fails on a direct `.strftime(`.

    The zone comes from the render context rather than a lookup here, because a
    filter runs once per timestamp and a page can carry hundreds.
    """
    return clock.format(moment, ctx.get("tz") or clock.UTC, fmt)


_TEMPLATES.env.filters["localtime"] = _localtime


#: The session of the page being rendered (W444), set by `_render`.
_RENDER_SESSION: ContextVar[Session | None] = ContextVar("render_session", default=None)


def _unused_config_keys(entry: Any) -> list[str]:
    """Jinja's `|unused_config_keys` (W444): a saved app configuration's keys the
    library's build no longer declares, which are therefore not sent. Empty when
    the page has no session to ask (it then says nothing rather than guess).

    ⚠️ Not `pass_context`: it is called inside `_policy_form.html`'s macros,
    which every page imports without context, so `request` is not there."""
    session = _RENDER_SESSION.get()
    if session is None or not isinstance(entry, dict):
        return []
    from app.services import app_config_unused

    return app_config_unused.for_entry(session, entry)


_TEMPLATES.env.filters["unused_config_keys"] = _unused_config_keys

# The OEM licence a device reported (W227). Filters rather than context keys, so
# the device page and the fleet list say the same words without either of them
# passing a label through a route.
_TEMPLATES.env.filters["oem_license_label"] = knox_license.status_label
_TEMPLATES.env.filters["oem_license_problem"] = knox_license.is_problem
# Smartphone or tablet, from the model (W310). A filter for the same reason: the
# list and the device page must say the same word.
_TEMPLATES.env.filters["device_type"] = device_type.label
_TEMPLATES.env.filters["device_name"] = device_type.display_name
# W453: which CA a connection's client certificate is from, on the device page.
_TEMPLATES.env.globals["tak_issued_by"] = tak_ca.issued_by
_TEMPLATES.env.globals["tak_ca_unknown_why"] = tak_ca.UNKNOWN_WHY
_TEMPLATES.env.globals["tak_ca_name"] = tak_ca.short_name
_TEMPLATES.env.filters["attestation_summary"] = device_attestation.summary
_TEMPLATES.env.filters["integrity_exempt_brand"] = device_attestation.exempt_brand
# Read at render time, not copied at import, so flipping the switch is enough (W278).
# W480: the Admin switch, read per page in `_render` from the request's session;
# this default (off) is what a page with no session sees.
_TEMPLATES.env.globals["knox_available"] = lambda: False
# W537: what to do about a Knox licence failure; needs the page's session.
_TEMPLATES.env.globals["oem_license_advice"] = lambda code: ""
# W484: a saved zone outside the short list, told apart from a retired one.
_TEMPLATES.env.globals["zone_known"] = clock.is_known


@pass_context
def _zone_label(ctx: Any, moments: Any = ()) -> str:
    """Jinja's `zone_label(...)`: what to call the zone a column of times is in.

    ⚠️ Pass the moments the column actually contains. Without them the header
    names *today's* abbreviation, which is wrong for any row on the other side of
    a daylight-saving transition — and a header is the only thing saying what zone
    a bare `13:23:19` is in.
    """
    return clock.label(ctx.get("tz") or clock.UTC, moments or ())


_TEMPLATES.env.globals["zone_label"] = _zone_label


@pass_context
def _deploy_status(ctx: Any, item: Any) -> str:
    """Jinja's `deploy_status(...)`: "live", "held" or "scheduled" (W191).

    ⚠️ A global rather than something each route computes and passes. The
    policy list renders four collections of policies and profiles, and a page
    that forgot one would show a held policy indistinguishable from a live one —
    which is the single worst thing this feature could get wrong in a console.
    """
    return deployment.status(item)


_TEMPLATES.env.globals["deploy_status"] = _deploy_status


@pass_context
def _deploy_input(ctx: Any, item: Any) -> str:
    """Jinja's `deploy_input(...)`: a scheduled moment, for a `datetime-local`.

    ⚠️ Local, not UTC. Re-opening the form has to show the operator the time
    they typed; rendering the stored instant would move the schedule by the zone
    offset every time the form was saved again.
    """
    return clock.to_local_input(
        getattr(item, "effective_at", None), ctx.get("tz") or clock.UTC
    )


_TEMPLATES.env.globals["deploy_input"] = _deploy_input


def _knox_admin_panel(session: Session) -> dict[str, Any]:
    """W482: what Admin › Samsung Knox shows about the key."""
    knox_license.finish_deactivation_if_done(session, datetime.now(timezone.utc))
    key = knox_license.configured_key(session)
    previous = knox_license.previous_key(session)
    since = knox_license.deactivating_since(session)
    return {
        "masked": knox_license.masked(key),
        # W536: which key is in force, and whether the shipped one is on offer.
        "uses_shipped": knox_license.key_is_shipped(session),
        "fell_back": knox_license.fallback_note(session),
        "can_use_shipped": bool(knox_shipped_key.key()) and bool(knox_license.own_key(session))
                           and knox_license.own_key(session) != knox_shipped_key.key() and since is None,
        "previous_masked": knox_license.masked(previous) if previous else "",
        "deactivating_since": since,
        "still_on_key": knox_license.devices_still_on_key(session) if since else 0,
        "can_deactivate": knox_license.enabled(session) and bool(key) and since is None,
    }


def _may_for(identity: AdminIdentity | None, session: Session | None):
    """A `may(permission_value) -> bool` for this page's administrator.

    Everything for a super admin or with auth off. For a standard admin, read
    once per page from their stored grants; an unknown value is False.
    """
    if identity is None or not identity.is_standard:
        return lambda value: True
    granted = admin_scopes.categories_for(session, identity.username) if session else frozenset()

    def may(value: str) -> bool:
        try:
            permission = permissions.Permission(value)
        except ValueError:
            return False
        return permissions.allows(identity, permission, granted)

    return may


def _render(
    request: Request, template: str, identity: AdminIdentity | None = None, **context: Any
) -> HTMLResponse:
    """Render a page, and make sure it carries a usable CSRF token.

    Issued here, on every page, rather than by each route that happens to contain a
    form. A page that renders a form without a token would fail on submit with a
    403 — loudly, which is the right failure — but issuing centrally means it does
    not happen at all.
    """
    context["identity"] = identity
    # The running revision, for the footer (W102). Injected here for the same
    # reason the CSRF token is: every page needs it, and a page that forgot would
    # simply show nothing rather than fail, so nobody would notice.
    context["build"] = build_info()
    # The display zone, resolved once per page (W163).
    #
    # ⚠️ From the request's own session, published by `get_db`. Opening a second
    # session here read the *real* Postgres instead of a test's database and took
    # 309 tests down with it — and in production it would have doubled the
    # connections a page holds for one primary-key read. A route that somehow has
    # no session still renders, in UTC, rather than failing.
    if "tz" not in context:
        session = getattr(request.state, "db", None)
        context["tz"] = clock.configured(session) if session is not None else clock.UTC
    # W484: the "Local Timezone Not Set" banner, once per page, same session.
    if "timezone_unset" not in context:
        session = getattr(request.state, "db", None)
        context["timezone_unset"] = (not clock.is_set(session)) if session is not None else False
    # W480: the Samsung Knox switch, once per page, from the same session.
    if "knox_available" not in context:
        session = getattr(request.state, "db", None)
        knox_on = knox_license.enabled(session) if session is not None else False
        context["knox_available"] = lambda: knox_on
    # W537: advice for a licence failure depends on whose key is in use.
    if "oem_license_advice" not in context:
        session = getattr(request.state, "db", None)
        if session is not None:
            context["oem_license_advice"] = lambda code: knox_license.advice(session, code)
    settings = get_settings()
    # Who this deployment serves, for the footer. Injected here for the same
    # reason `build` is: every page shows it, and a page that forgot would
    # render nothing rather than fail, so nobody would notice.
    context["agency_name"] = settings.agency_name.strip()

    token = (
        admin_auth.issue_csrf_token(identity, settings, request.cookies.get(csrf.COOKIE_NAME))
        if identity else ""
    )
    context["csrf_token"] = token

    # W495: `may("devices.wipe")` for templates, so a standard admin is not
    # shown links and buttons the server would refuse. Only presentation: every
    # route still checks for itself (`authorization.authorize`).
    if "may" not in context:
        context["may"] = _may_for(identity, getattr(request.state, "db", None))

    # W444: the request's session for filters called from imported macros,
    # which see no page context (`{% from … import %}` is without context).
    # Starlette renders inside TemplateResponse, so it is set exactly as long
    # as the render runs.
    published = _RENDER_SESSION.set(getattr(request.state, "db", None))
    try:
        response = _TEMPLATES.TemplateResponse(request, template, context)
    finally:
        _RENDER_SESSION.reset(published)
    if token:
        _set_csrf_cookie(response, token, settings)
    return response


def _set_csrf_cookie(response: Response, token: str, settings) -> None:
    """The double-submit cookie beside a page's (or `/csrf-token`'s) token."""
    response.set_cookie(
        csrf.COOKIE_NAME,
        token,
        max_age=csrf.DEFAULT_TTL_SECONDS,
        # Lax, not Strict: the console is reached by following links, and Strict
        # would drop the cookie on arrival from Authentik's redirect, leaving
        # the first form submit mysteriously broken.
        samesite="lax",
        # Only over HTTPS in deployment. Left off when no origin is configured,
        # because local development runs on plain http and a Secure cookie would
        # silently never be set.
        secure=bool(settings.console_origin.startswith("https://")),
        # ⚠️ The token is also in a hidden form field, and `atlas.js` never
        # reads the cookie — so leaving it script-readable handed an XSS payload
        # the token for no functional gain (SEC_AUDIT.md L-2).
        httponly=True,
    )


@router.get("/csrf-token")
def csrf_token(request: Request, identity: AdminIdentity = Depends(admin_required)) -> Response:
    """A current CSRF token, with its cookie, for a page open long enough to lose its own (W541).

    `atlas.js` asks for this only after a save was refused by the CSRF check,
    puts the token in the page's `csrf_token` fields and saves once more, so
    nothing the operator entered is lost. A GET, like every page that carries a
    token; another site can make the browser fetch it but cannot read the
    answer (no CORS headers), so the check loses nothing. `no-store`: a cached
    token is the stale one this exists to replace.
    """
    settings = get_settings()
    token = admin_auth.issue_csrf_token(identity, settings, request.cookies.get(csrf.COOKIE_NAME))
    response = JSONResponse({"csrf_token": token}, headers={"Cache-Control": "no-store"})
    _set_csrf_cookie(response, token, settings)
    return response


# --------------------------------------------------------------------------- #
# Fleet
# --------------------------------------------------------------------------- #


#: W532: the newest health readings on the device page (about two days at one
#: every 15 minutes). The CSV of the History table has the same rows.
HEALTH_SAMPLES_SHOWN = 200
#: W533: the newest device events on the device page (and in its CSV).
EVENTS_SHOWN = 500
#: W567 (#32): the newest update records the Updates card shows (the CSV has them too).
UPDATE_HISTORY_SHOWN = 1000


@router.get("/fleet/inventory.csv")
def inventory_export(
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> Response:
    """W370 C8: every device's name and custom attributes, to fill in and import."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%MZ")  # utc-by-design: a filename
    return Response(
        content=inventory_csv.export(session),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="atlas-devices-{stamp}.csv"'},
    )


@router.get("/fleet/inventory/preview")
def inventory_preview_get() -> RedirectResponse:
    """A reload of the import preview arrives as a GET, without its file (W528b).

    The preview is a POST that renders a page, so its URL stays in the address
    bar; without this a reload answered a raw JSON 405. Back to the device list,
    where the import starts again.
    """
    return _redirect("/fleet")


@router.post("/fleet/inventory/preview", response_class=HTMLResponse)
def inventory_preview(
    request: Request,
    file: UploadFile = File(...),
    add_missing: bool = Form(default=False),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> Response:
    """W370 C8: what importing the file would change. Writes nothing.

    W528b: a plain `def`, so its database reads run in a worker thread, not on
    the event loop.
    """
    try:
        text = inventory_csv.decode(file.file.read(inventory_csv.MAX_BYTES + 1))
        plan = inventory_csv.plan(session, text, add_missing=add_missing)
    except inventory_csv.InventoryError as exc:
        return _redirect(f"/fleet?error={_quote('Import: ' + str(exc))}")
    return _render(request, "inventory_import.html", identity=identity, plan=plan, text=text,
                   add_missing=add_missing)


@router.post("/fleet/inventory/apply")
def inventory_apply(
    request: Request,
    # ⚠️ `""`, not `...` (W363): an empty post reaches "the file is empty",
    # not FastAPI's raw 422.
    text: str = Form(default=""),
    add_missing: bool = Form(default=False),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """W370 C8: import the previewed file. Re-planned here, so what is written
    is what the file says against the fleet as it is now. W502: with
    `add_missing`, serials with no device are staged, waiting to enroll."""
    try:
        applied = inventory_csv.apply(session, text, add_missing=add_missing)
    except (inventory_csv.InventoryError, device_identity.StagingError) as exc:
        session.rollback()
        return _redirect(f"/fleet?error={_quote('Import: ' + str(exc))}")
    session.commit()
    if applied.added:
        audit.describe(request, "device.staged",
                       f"Added {len(applied.added)} device(s) waiting to enroll from a CSV import",
                       target_type="device")
    added = f"&added={len(applied.added)}" if applied.added else ""
    return _redirect(f"/fleet?imported={len(applied.devices)}{added}")


def _dashboard_ca_expiry(request: Request, settings: Settings) -> datetime | None:
    """When the device CA expires, or None if it cannot be read.

    ⚠️ Resolved through `dependency_overrides`, as `main.py` does, so a test's
    throwaway CA is the one read; and never raises, so a deployment mid-CA
    ceremony still gets its dashboard.
    """
    from app.api.deps import get_ca

    try:
        ca = request.app.dependency_overrides.get(get_ca, lambda: get_ca(settings))()
        return ca.certificate.not_valid_after_utc
    except Exception:
        return None


def _ring(key: str, label: str, percent: float | None, detail: str) -> dict:
    return {"key": key, "label": label, "detail": detail,
            "percent": None if percent is None else round(percent, 1)}


def _dashboard_view(request: Request, session: Session, settings: Settings) -> dict:
    """Everything the dashboard shows, as plain data: the page and its 60 s
    refresh (`/dashboard/data`) draw from the same dict (W440)."""
    from jinja2.filters import do_filesizeformat

    resources = host_resources.read(session)
    disk = storage_usage.survey(session, settings.artifact_dir)
    size = do_filesizeformat

    cpu_detail = "Not readable on this host"
    if resources.load is not None:
        load = " / ".join(f"{v:.2f}" for v in resources.load)
        cpu_detail = f"Load {load}" + (f" on {resources.cpus} CPUs" if resources.cpus else "")
    memory = resources.memory
    rings = [
        _ring("cpu", "CPU", resources.cpu_percent, cpu_detail),
        _ring("memory", "Memory", memory.percent_used if memory else None,
              f"{size(memory.used)} of {size(memory.total)}" if memory else "Not readable on this host"),
        _ring("disk", "Disk", disk.percent_used if disk.total > 0 else None,
              f"{size(disk.used)} of {size(disk.total)}" if disk.total > 0 else "Not readable"),
    ]
    tiles = dashboard_status.tiles(
        session,
        database_bytes=resources.database_bytes,
        ca_expires=_dashboard_ca_expiry(request, settings),
        public_url=settings.console_origin or settings.server_url,
        format_bytes=size,
        tz=clock.configured(session),
    )
    footer = []
    if resources.uptime_seconds is not None:
        footer.append(f"Host up {_duration(resources.uptime_seconds)}")
    footer.append(f"Library {size(disk.uploads)}")
    fleet = dashboard_fleet.read(session)
    return {
        "summary": dashboard_fleet.summary_line(fleet),
        # W442: the sample's warning banner, for whatever is red right now.
        "banner": [{"label": t.label, "value": t.value, "detail": t.detail}
                   for t in tiles if t.level == dashboard_status.BAD],
        "rings": rings,
        "tiles": [vars(t) for t in tiles],
        "footer": " · ".join(footer),
        "fleet": fleet.as_json(),
        "fleet_details": dashboard_fleet.details_line(fleet),
        # W534 (issue #9): devices flagged by their health.
        "fleet_health": dashboard_fleet.health_line(fleet),
        "buckets": [{"key": k, "label": label} for k, label in dashboard_fleet.BUCKETS],
        "sorts": [{"key": k, "label": label} for k, label in dashboard_fleet.SORTS],
        # W454: what the update-check alerts found that the library still lacks.
        "updates": dashboard_updates.read(session, clock.configured(session)),
        # W499: behind the main release; None when current, newer (dev) or unknown.
        "release": _release_notice(),
        "as_of": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def _web_filter_view(device: Device, payload: dict):
    """W369 F3: the ATLAS filter, against the lists this device should run;
    W501: and whether it logs web activity."""
    cue = web_filter_delivery.marker(payload.get("values") or {}, get_settings().server_url) or {}
    return web_filter_status.view(
        device.web_filter_report, device.web_filter_reported_at,
        cue.get("config_version"), logging=cue.get("log_activity") == "on",
    )


def _release_notice() -> dict | None:
    notice = release_check.current_notice()
    return {"current": notice.current, "latest": notice.latest} if notice else None


def _duration(seconds: float) -> str:
    """The largest unit that is at least one: "3 days", "5 h", "12 min"."""
    minutes = int(seconds // 60)
    if minutes >= 2 * 24 * 60:
        return f"{minutes // (24 * 60)} days"
    if minutes >= 120:
        return f"{minutes // 60} h"
    return f"{minutes} min"


@router.get("/", response_class=HTMLResponse)
@router.get("/dashboard", response_class=HTMLResponse)
def home_dashboard(
    request: Request,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    identity: AdminIdentity = Depends(admin_required),
) -> HTMLResponse:
    """The landing page: the host's resources and ATLAS's own health (W440).

    ⚠️ The nav and the logo link `/dashboard`, never `/`: on the device
    hostname the proxy sends `/` to enrollment (W105). `/` serves this too so a
    bookmark of the old landing page still opens something.

    W495: a standard admin is sent to the fleet. The dashboard is about the
    server — its host, its certificates, its library — and its fleet figures
    count every device.
    """
    if identity.is_standard:
        return _redirect("/fleet")
    return _render(
        request, "dashboard.html", identity=identity,
        view=_dashboard_view(request, session, settings),
    )


@router.get("/dashboard/data")
def home_dashboard_data(
    request: Request,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """The dashboard's figures for its 60 s refresh."""
    return JSONResponse(_dashboard_view(request, session, settings),
                        headers={"Cache-Control": "no-store"})


@router.get("/dashboard/map")
def home_dashboard_map(
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """Each enrolled device's last known location, for the dashboard map (W442)."""
    return JSONResponse(dashboard_map.read(session), headers={"Cache-Control": "no-store"})


@router.get("/dashboard/trends")
def home_dashboard_trends(
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """The dashboard's daily readings, a year of them at most (W442)."""
    return JSONResponse(dashboard_trends.series(session), headers={"Cache-Control": "no-store"})


@router.get("/fleet", response_class=HTMLResponse)
def dashboard(
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
    scope: DeviceScope = Depends(get_device_scope),
) -> HTMLResponse:
    # W495: a standard admin sees only the devices and groups in their scope.
    rows = scope.devices(fleet_service.fleet_rows(session), key=lambda r: r.device.id)
    # W453: which TAK CA each device's certificates are from, as a line under
    # the name. Empty for a device without TAK Server connections.
    tak_cas = {
        r.device.id: tak_ca.device_label(plugin_status.read(
            r.device.atlas_plugin_report, r.device.atlas_plugin_reported_at))
        for r in rows
    }
    # W512 (issue #16): pending OS updates and old Play system updates, as
    # filter tags on each row.
    now = datetime.now(timezone.utc)
    update_tags = {
        r.device.id: update_status.of(r.device.system_report, r.device.posture).filter_tags(now)
        for r in rows
    }
    # W534 (issue #9): the health flags, as filter tags on each row.
    health_tags = {r.device.id: fleet_health.tags(fleet_health.facts(r.device)) for r in rows}
    return _render(
        request,
        "manage.html",
        identity=identity,
        rows=rows,
        # W545: the selection's actions.
        bulk_action_choices=bulk_actions.ACTIONS,
        restart_apps=_restart_app_names(session),
        tak_cas=tak_cas,
        update_tags=update_tags,
        update_filter=update_status.FILTER_OPTIONS,
        health_tags=health_tags,
        health_filter=fleet_health.FILTER_OPTIONS,
        # The Groups tab (W122; tags removed in W123).
        group_rows=scope.groups(_group_rows(session), key=lambda r: r["container"].id),
        # Computed here rather than in the template: "enrolled but never arrived"
        # is a judgement about how devices fail, not a formatting choice, and it
        # is tested where it lives.
        stalled={
            r.device.id for r in rows if device_health.enrollment_stalled(r.device)
        },
        stalled_reason=device_health.stalled_reason(),
        # W419: the proxy refuses an expired certificate before ATLAS sees it,
        # so say why a device went quiet when the server knows.
        cert_expired=device_cert_status.expired(session),
        reinstate_enabled=reinstatement.enabled(session),
        now=now,
        counts={
            "devices": len(rows),
            # W502: staged records, waiting to enroll.
            "waiting": sum(1 for r in rows if r.device.enrollment_state is EnrollmentState.PENDING),
            # ⚠️ The list's definition, not a row count (W248): a profile is
            # one policy however many sections it stores, and the reserved
            # breach profile is not a policy an operator made.
            "policies": policy_admin.listed_count(session),
            "packages": len(list(session.scalars(select(AppPackage)))),
            "files": len(
                list(session.scalars(select(ManagedFile).where(ManagedFile.in_library)))
            ),
        },
    )


#: How far back the history page looks when nobody has said otherwise. Matches
#: the reference portal, and is the window that answers "where has it been today".
_DEFAULT_HISTORY_HOURS = 48


def _parse_day(value: str | None, tz=None) -> datetime | None:
    """A `type=date` value at midnight in the console's zone, as a UTC instant.

    ⚠️ Malformed reads as absent rather than as an error. The field is a date
    picker; anything else in it came from a hand-edited URL, and falling back to
    the default window is more useful than a 422 on a read-only page.

    ⚠️ **Midnight local, not midnight UTC** (W165). The page now prints times in
    the console's zone, so a window whose edges were UTC midnight would not line up
    with the times displayed inside it: an operator in Los Angeles asking for
    "14 September" would get a window that began at 17:00 on the 13th their time
    and ended before their evening. Reading the typed date in the same zone the
    page is written in is what makes "today" mean today.
    """
    if not value:
        return None
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return None
    return parsed.replace(tzinfo=tz or timezone.utc).astimezone(timezone.utc)


@router.get("/devices/{device_id}/location-history", response_class=HTMLResponse)
def location_history(
    device_id: uuid.UUID,
    request: Request,
    from_mode: str = "now",
    from_date: str | None = None,
    to_date: str | None = None,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> HTMLResponse:
    """Where a device has been, over a window that runs backwards from `From`."""
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")

    tz = clock.configured(session)
    now = datetime.now(timezone.utc)
    newest = now if from_mode != "date" else (_parse_day(from_date, tz) or now)
    oldest = _parse_day(to_date, tz) or (now - timedelta(hours=_DEFAULT_HISTORY_HOURS))

    range_error = None
    if oldest > newest:
        # ⚠️ Refused rather than quietly swapped. Swapping would show a window the
        # operator did not ask for while the form kept displaying what they typed,
        # and they would read the result as the answer to their question.
        range_error = '"To" must be on or before "From".'
        stored: list = []
    else:
        stored = location_service.history(session, device_id, newest=newest, oldest=oldest)

    points = location_service.downsample(stored, now=now)

    return _render(
        request,
        "location_history.html",
        identity=identity,
        tz=tz,
        device=device,
        points=points,
        total=len(stored),
        thinned=len(points) < len(stored),
        from_mode="date" if from_mode == "date" else "now",
        # Echoed back in the same zone they are read in, or the boxes would
        # disagree with the window they produced.
        from_date=clock.format(newest, tz, "%Y-%m-%d"),
        to_date=clock.format(oldest, tz, "%Y-%m-%d"),
        range_error=range_error,
        map_json=json.dumps(
            {
                **location_service.tile_config(session),
                # Somewhere to point when there is nothing to show. The reference
                # portal uses Denver; this uses the last known position when there
                # is one, which is more useful and no more arbitrary.
                "fallbackLat": points[0].latitude if points else 39.7392,
                "fallbackLon": points[0].longitude if points else -104.9903,
                "points": [
                    {
                        "number": p.number,
                        "latitude": p.latitude,
                        "longitude": p.longitude,
                        # ⚠️ The popup is the reason W165 exists. The table beside
                        # it went through `|localtime` while this stayed hard-coded
                        # UTC, so one page showed the same instant in two zones and
                        # labelled neither — exactly the failure the filter was
                        # introduced to prevent, hiding in the half of the page the
                        # template scan could not see.
                        "when": clock.format(
                            p.recorded_at, tz, "%Y-%m-%d %H:%M:%S %Z"
                        ),
                    }
                    for p in points
                ],
            }
        ),
    )


@router.get("/devices/{device_id}/location-history.csv")
def location_history_csv(
    device_id: uuid.UUID,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> StreamingResponse:
    """Every stored point for a device, unthinned.

    ⚠️ **Deliberately ignores the range and the downsampling.** The map thins old
    stretches so a year of track is legible; an export that did the same would
    hand someone a file they believe is complete and is not. The button says "all
    history" and this is what makes that true.
    """
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")

    def rows():
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(
            ["number", "recorded_at_utc", "received_at_utc", "latitude",
             "longitude", "accuracy_m", "provider", "source"]
        )
        yield buffer.getvalue()

        for index, point in enumerate(location_service.history(session, device_id), start=1):
            buffer.seek(0)
            buffer.truncate(0)
            writer.writerow([
                index,
                # utc-by-design: the headers above say `recorded_at_utc` and
                # `received_at_utc` in so many words. An export outlives the
                # setting that produced it, and a spreadsheet of local times with
                # no zone recorded anywhere is not something anyone can check
                # later — or line up against another device's export.
                point.recorded_at.strftime("%Y-%m-%d %H:%M:%S"),
                point.received_at.strftime("%Y-%m-%d %H:%M:%S"),
                f"{point.latitude:.6f}",
                f"{point.longitude:.6f}",
                "" if point.accuracy_m is None else f"{point.accuracy_m:.1f}",
                point.provider or "",
                point.source.value,
            ])
            yield buffer.getvalue()

    # Named in the console's zone: a file downloaded at 12:46 that calls itself
    # 19:46 looks like it came from somewhere else.
    #
    # ⚠️ The rows inside stay UTC, deliberately. Their column headers say
    # `recorded_at_utc` in so many words, an export outlives the setting that
    # produced it, and a spreadsheet carrying local times with no zone recorded is
    # not something anyone can check later.
    stamp = clock.format(datetime.now(timezone.utc), clock.configured(session), "%Y%m%d-%H%M%S")
    name = f"location-history-{device.serial_number}-{stamp}.csv"
    return StreamingResponse(
        rows(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )



# --------------------------------------------------------------------------- #
# Web activity (W501)
# --------------------------------------------------------------------------- #


def _web_activity_day(value: str | None, tz) -> tuple[datetime, datetime, str]:
    """The day asked for (default today), as [start, end) in UTC, in the console's
    zone like location history, and the date echoed back."""
    now_local = datetime.now(timezone.utc).astimezone(tz or timezone.utc)
    start = _parse_day(value, tz) or now_local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    end = (start.astimezone(tz or timezone.utc) + timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    return start, end, clock.format(start, tz, "%Y-%m-%d")


@router.get("/devices/{device_id}/web-activity", response_class=HTMLResponse)
def web_activity(
    device_id: uuid.UUID,
    request: Request,
    day: str | None = None,
    view: str = "browsers",
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> HTMLResponse:
    """The sites a device looked up on one day, grouped by site (W501).

    ⚠️ Every view is written to the audit log: this is the most personal record
    ATLAS keeps, and who looked at whose browsing must be answerable.
    """
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")
    tz = clock.configured(session)
    start, end, day_text = _web_activity_day(day, tz)
    browsers_only = view != "all"
    stored = web_activity_service.events(session, device_id, oldest=start, newest=end)
    sites = web_activity_service.summarize(stored, browsers_only=browsers_only)
    usage = web_activity_service.usage_for(
        session, device_id, start.astimezone(tz or timezone.utc).date(), browsers_only=browsers_only)
    audit_trail.record_read(
        request, "web_activity.viewed",
        f"Viewed web activity of {device.name or device.serial_number} for {day_text}",
        target_type="device", target_id=str(device_id),
    )
    return _render(
        request, "web_activity.html", identity=identity, tz=tz, device=device,
        sites=sites, total=len(stored), day=day_text, view="browsers" if browsers_only else "all",
        usage=usage, duration_text=web_activity_service.duration_text,
        retention_days=web_activity_service.retention_days(session),
        previous_day=clock.format(start - timedelta(hours=12), tz, "%Y-%m-%d"),
        next_day=clock.format(end + timedelta(hours=12), tz, "%Y-%m-%d") if end < datetime.now(timezone.utc) else None,
    )


@router.get("/devices/{device_id}/web-activity.csv")
def web_activity_csv(
    device_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> StreamingResponse:
    """Every stored lookup for a device, all apps, oldest first (W501).

    Like the location export it ignores the page's day and view: the button says
    "all", and a file that silently held one day would be read as complete.
    Times in UTC, said in the headers.
    """
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")
    audit_trail.record_read(
        request, "web_activity.exported",
        f"Exported all web activity of {device.name or device.serial_number}",
        target_type="device", target_id=str(device_id),
    )
    rows = web_activity_service.events(session, device_id)

    def lines():
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["looked_up_at_utc", "site", "hostname", "app", "lookups", "blocked", "received_at_utc"])
        yield buffer.getvalue()
        for e in rows:
            buffer.seek(0)
            buffer.truncate(0)
            writer.writerow([
                # utc-by-design: the header says so; an export outlives the setting.
                e.looked_up_at.strftime("%Y-%m-%d %H:%M:%S"),
                web_activity_service.site_of(e.hostname), e.hostname,
                e.package_name or "", e.lookups, "yes" if e.blocked else "no",
                e.received_at.strftime("%Y-%m-%d %H:%M:%S"),
            ])
            yield buffer.getvalue()

    stamp = clock.format(datetime.now(timezone.utc), clock.configured(session), "%Y%m%d-%H%M%S")
    name = f"web-activity-{device.serial_number}-{stamp}.csv"
    return StreamingResponse(lines(), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/web-activity", response_class=HTMLResponse)
def web_activity_search(
    request: Request,
    site: str = "",
    days: int = 7,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> HTMLResponse:
    """Which devices looked up a site (W501). A standard admin sees only theirs."""
    days = max(1, min(days, 400))
    now = datetime.now(timezone.utc)
    site = site.strip().lower()
    hits: list = []
    devices: dict = {}
    if site:
        scope = None
        if identity.is_standard:
            scope = admin_scopes.device_ids_in_scope(session, identity.username)
        hits = web_activity_service.devices_reaching(
            session, site, oldest=now - timedelta(days=days), newest=now, device_ids=scope)
        if hits:
            ids = [h.device_id for h in hits]
            devices = {d.id: d for d in session.scalars(select(Device).where(Device.id.in_(ids)))}
        audit_trail.record_read(
            request, "web_activity.searched",
            f"Searched web activity for {site} over {days} day(s): {len(hits)} device(s)",
        )
    return _render(request, "web_activity_search.html", identity=identity, tz=clock.configured(session),
                   site=site, days=days, hits=hits, devices=devices)

@router.get("/devices/{device_id}", response_class=HTMLResponse)
def device_detail(
    device_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    remote_assist: RemoteAssist = Depends(get_remote_assist),
    identity: AdminIdentity = Depends(admin_required),
) -> HTMLResponse:
    """The stacking view: what reaches this device, and why each value won.

    W390: every panel is a card built from `device_sections`, over the same
    context the card details, the per-table CSVs and the report ZIP use.
    """
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")
    if device.enrollment_state is EnrollmentState.PENDING:
        # W502: staged, no device behind it yet. Only what can be set before
        # it enrolls: its name, its attributes, and deleting the record.
        return _render(
            request,
            "device_waiting.html",
            identity=identity,
            device=device,
            attributes=attribute_service.values_for_device(session, device.id),
        )
    context = _device_context(session, device, storage)
    response = _render(
        request,
        "device_detail.html",
        identity=identity,
        device_cards=device_sections.build(context, clock.configured(session)),
        update_categories=list(update_history_service.CATEGORIES.values()),
        # W534: the Health card's history as charts.
        health_charts=health_chart.charts(context.get("health_samples") or []),
        # W551 (#10): Remote Assist on this box. No network call here: the
        # page asks for the device's status itself, after it has loaded.
        remote_assist_on=remote_assist.configured,
        **context,
    )
    if remote_assist.configured:
        # The middleware keeps a header a route set (setdefault).
        response.headers["Content-Security-Policy"] = security_headers.csp_allowing_form_target(
            remote_assist.viewer_origin)
    return response


@router.get("/devices/{device_id}/sections/{section_key}/{table_key}.csv")
def device_section_csv(
    device_id: uuid.UUID,
    section_key: str,
    table_key: str,
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> Response:
    """One table from a device card's details, as CSV (W390). Times are UTC."""
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")
    sections = device_sections.build(_device_context(session, device, storage), device_sections.UTC)
    section = device_sections.find(sections, section_key)
    table = section.table(table_key) if section else None
    if table is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such table on this device")
    name = f"{_file_safe(device.name or device.serial_number)}-{device_sections.file_name(section, table)}"
    return Response(
        device_sections.to_csv(table),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


def _device_report_files(
    session: Session, device: Device, storage: ArtifactStorage, identity: AdminIdentity, now: datetime,
) -> tuple[str, list[tuple[str, str]]]:
    """A device report's folder name and its files (W390 D4; W545 bulk export)."""
    sections = device_sections.build(_device_context(session, device, storage), device_sections.UTC)
    label = device.name or device.serial_number
    stem = f"{_file_safe(label)}-device-report-{now:%Y%m%d-%H%M}"
    about = "\n".join([
        "ATLAS device report",
        f"Device: {label} (serial {device.serial_number})",
        f"Generated: {now:%Y-%m-%d %H:%M} UTC by {identity.username or 'admin'}",
        f"ATLAS version: {build_info().version or 'unknown'}",
        "",
        "One CSV per table on the device page. Times are UTC.",
        "Location history is not included; it has its own export on the device page.",
        "",
    ])
    return stem, [("about.txt", about), *device_sections.report_files(sections)]


def _policy_config_csv(session: Session, device: Device, storage: ArtifactStorage) -> str:
    """Every policy setting reaching a device as CSV, with a BOM (W434)."""
    # A BOM, like the fleet inventory: this one is for a spreadsheet, and Excel
    # reads a UTF-8 file without one as cp1252 (a masked •••• comes out garbled).
    return "\ufeff" + device_sections.to_csv(policy_export.table(_device_context(session, device, storage)))


@router.get("/devices/{device_id}/report.zip")
def device_report_zip(
    device_id: uuid.UUID,
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> Response:
    """Everything on the device page as one ZIP of CSV files (W390 D4).

    Operator decision: a ZIP of CSVs rather than a workbook (no new library).
    Built from the page's own masked context, in UTC. Location history is left
    out: it has its own export.
    """
    import zipfile

    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")
    now = datetime.now(timezone.utc)
    stem, files = _device_report_files(session, device, storage, identity, now)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, body in files:
            archive.writestr(f"{stem}/{name}", body)
    return Response(
        buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{stem}.zip"'},
    )


@router.get("/devices/{device_id}/policy-config.csv")
def device_policy_config_csv(
    device_id: uuid.UUID,
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> Response:
    """Every policy setting reaching this device, one row per value (W434).

    From the page's own masked context, like the report ZIP beside it.
    """
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")
    now = datetime.now(timezone.utc)
    name = f"{_file_safe(device.name or device.serial_number)}-policy-config-{now:%Y%m%d-%H%M}.csv"
    return Response(
        _policy_config_csv(session, device, storage),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


def _restart_app_names(session: Session) -> list[str]:
    """The apps Restart app can name, ATAK first (W478)."""
    return sorted(
        (p.package_name for p in session.scalars(select(AppPackage))),
        key=lambda name: (not name.startswith("com.atakmap.app"), name),
    )


# --------------------------------------------------------------------------- #
# W545 (issues #24, #25): device actions on a selection
# --------------------------------------------------------------------------- #

#: The most devices one export may name: each is a full device page's work.
BULK_EXPORT_MAX = 200


def _bulk_ids(raw: list[str]) -> list[uuid.UUID]:
    ids = []
    for value in raw:
        try:
            ids.append(uuid.UUID(str(value)))
        except ValueError:
            continue
    return list(dict.fromkeys(ids))


def _bulk_back(session: Session, group_id: str) -> tuple[str, DeviceGroup | None]:
    """Where a run was started: a group page, or the fleet page."""
    try:
        group = session.get(DeviceGroup, uuid.UUID(group_id)) if group_id else None
    except ValueError:
        group = None
    if group is None:
        return "/fleet", None
    return f"/groups/{group.id}", group


def _bulk_refused(back: str, code: str) -> RedirectResponse:
    joiner = "&" if "?" in back else "?"
    return _redirect(f"{back}{joiner}bulk_error={code}#bulk-actions")


@router.post("/bulk-actions")
def bulk_action_run(
    request: Request,
    action: str = Form(default=""),
    device_ids: list[str] = Form(default=[]),
    package_name: str = Form(default=""),
    group_id: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
    scope: DeviceScope = Depends(get_device_scope),
) -> RedirectResponse:
    """Run one device action on every selected device; show the run.

    ⚠️ The ids come in the form body, which the scope guard does not read, so
    every one is checked here: one outside the admin's scope refuses the run.
    """
    back, group = _bulk_back(session, group_id)
    if group is not None and not scope.has_group(group.id):
        return _bulk_refused("/fleet", "out-of-scope")
    ids = _bulk_ids(device_ids)
    if not policy_scope.requested_within(scope, device_ids=ids):
        return _bulk_refused(back, "out-of-scope")
    chosen = bulk_actions.ACTIONS.get(action)
    if chosen is None:
        return _bulk_refused(back, "unknown")
    if chosen.knox and not knox_license.enabled(session):
        return _bulk_refused(back, "knox-off")
    params = {}
    if chosen.needs_package:
        package = package_name.strip()
        if package not in {p.package_name for p in session.scalars(select(AppPackage))}:
            return _bulk_refused(back, "choose-app")
        params["package_name"] = package
    try:
        batch = bulk_actions.run(
            session, action=action, device_ids=ids, actor=identity.username or "admin",
            params=params, group_id=group.id if group else None, group_name=group.name if group else None,
        )
    except bulk_actions.BulkError:
        return _bulk_refused(back, "none" if not ids else "too-many")
    session.commit()
    where = f" in group {group.name}" if group else ""
    audit.describe(request, f"bulk.{action}", f"Sent {chosen.label} to {len(ids)} devices{where}",
                   target_type="bulk_action", target_id=batch.id)
    return _redirect(f"/bulk-actions/{batch.id}")


@router.get("/bulk-actions/{batch_id}", response_class=HTMLResponse)
def bulk_action_page(
    batch_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> HTMLResponse:
    """One run: every device and where its command stands (scope: guard)."""
    batch = session.get(BulkAction, batch_id)
    if batch is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "bulk action not found")
    table = bulk_actions.rows(session, batch)
    chosen = bulk_actions.ACTIONS.get(batch.action)
    return _render(
        request, "bulk_action.html", identity,
        batch=batch, label=chosen.label if chosen else batch.action, table=table,
        counts=bulk_actions.counts(table), retryable=len(bulk_actions.retryable(table)),
        back=f"/groups/{batch.group_id}" if batch.group_id else "/fleet",
        result_anchor=bulk_actions.RESULT_ANCHORS.get(batch.action),
    )


@router.post("/bulk-actions/{batch_id}/retry")
def bulk_action_retry(
    batch_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Send again to the devices that failed or expired, and no others."""
    batch = session.get(BulkAction, batch_id)
    if batch is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "bulk action not found")
    again = bulk_actions.retryable(bulk_actions.rows(session, batch))
    if not again:
        return _redirect(f"/bulk-actions/{batch.id}?nothing=1")
    chosen = bulk_actions.ACTIONS[batch.action]
    if chosen.knox and not knox_license.enabled(session):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Samsung Knox is off (Admin › Samsung Knox)")
    retry = bulk_actions.run(
        session, action=batch.action, device_ids=again, actor=identity.username or "admin",
        params=batch.params, group_id=batch.group_id, group_name=batch.group_name, retry_of=batch.id,
    )
    session.commit()
    audit.describe(request, f"bulk.{batch.action}",
                   f"Retried {chosen.label} on {len(again)} devices that failed",
                   target_type="bulk_action", target_id=retry.id)
    return _redirect(f"/bulk-actions/{retry.id}")


@router.post("/bulk-actions/export")
def bulk_action_export(
    kind: str = Form(default="reports"),
    device_ids: list[str] = Form(default=[]),
    group_id: str = Form(default=""),
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
    scope: DeviceScope = Depends(get_device_scope),
) -> Response:
    """Device reports or policy configs of the selection, as one ZIP."""
    import zipfile

    back, _group = _bulk_back(session, group_id)
    ids = _bulk_ids(device_ids)
    if not policy_scope.requested_within(scope, device_ids=ids):
        return _bulk_refused(back, "out-of-scope")
    if not ids:
        return _bulk_refused(back, "none")
    if len(ids) > BULK_EXPORT_MAX:
        return _bulk_refused(back, "too-many-export")
    devices = list(session.scalars(select(Device).where(Device.id.in_(ids)).order_by(Device.serial_number)))
    now = datetime.now(timezone.utc)
    what = "policy-config" if kind == "policy" else "device-reports"
    stem = f"atlas-{what}-{len(devices)}-devices-{now:%Y%m%d-%H%M}"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for device in devices:
            if kind == "policy":
                label = _file_safe(device.name or device.serial_number)
                archive.writestr(f"{stem}/{label}-{device.serial_number}-policy-config.csv",
                                 _policy_config_csv(session, device, storage))
            else:
                folder, files = _device_report_files(session, device, storage, identity, now)
                for name, body in files:
                    archive.writestr(f"{stem}/{folder}-{device.serial_number}/{name}", body)
    return Response(
        buffer.getvalue(), media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{stem}.zip"'},
    )


def _gms_row(session: Session, device: Device, values: dict) -> dict | None:
    """W517: Google Play services on this device, for the device page.

    None when there is nothing to say: no version reported and the switch off.
    """
    from app.services import gms_updates

    managed = bool((values.get("APP_CATALOG") or {}).get("gms_managed"))
    if not managed and device.gms_version_code is None:
        return None
    row = {"installed": device.gms_version_code, "managed": managed, "target": None, "reason": None}
    if managed:
        choice = gms_updates.choose(session, device)
        row["target"] = choice.version.version_code if choice.version else None
        row["reason"] = choice.reason
    return row


def _scheduled_restart(values: dict) -> dict | None:
    """W512: the restart schedule a device's policies set, for its page; None when none."""
    rs = values.get("RESTRICTIONS") or {}
    if not rs.get("scheduled_restart_time"):
        return None
    days = [str(d)[:3].title() for d in rs.get("scheduled_restart_days") or []]
    return {"days": ", ".join(days), "time": rs["scheduled_restart_time"],
            "window": rs.get("scheduled_restart_window_minutes") or 60}


def _device_context(session: Session, device: Device, storage: ArtifactStorage) -> dict:
    """Everything the device page shows, secrets already masked (W365, W370).

    ⚠️ The one place that reads it: the page, each table's CSV and the device
    report ZIP all come from here, so an export cannot carry a value the page
    hides.
    """
    device_id = device.id
    payload = eff.get_effective(session, device)
    session.commit()

    # Ordered exactly as the resolver ordered them, so the page shows real
    # precedence rather than a plausible-looking guess at it.
    considered = _collapse_profile_sections(
        session, device,
        _annotate_removability(session, device, payload.get("considered", [])),
    )

    return dict(
        device=device,
        considered=considered,
        # W517: the Play services row (installed, and the build ATLAS sends).
        gms=_gms_row(session, device, payload.get("values", {})),
        # W526: the system apps its policies keep updated, and where each stands.
        system_apps=system_app_updates.view(session, device, payload.get("values", {})),
        # W512: the restart schedule its policies set.
        scheduled_restart=_scheduled_restart(payload.get("values", {})),
        # W547: each audio stream's level, as the device last said.
        volumes=volume_report.rows(device.volume_report, dnd_state=device.dnd_state,
                                   mode=device.sound_mode),
        # W548: sound mode and Do Not Disturb, as the device last said.
        sound_state=volume_report.summary(device.sound_mode, device.dnd_state),
        # W556 (#29): what "Start after restart" last did per app.
        autostart=autostart_report_service.view(device.autostart_report),
        # W544: kiosk maintenance (shown only when its policy has a kiosk).
        kiosk_policy=kiosk_maintenance.has_kiosk(payload.get("values", {})),
        kiosk_maintenance=kiosk_maintenance.view(session, device, datetime.now(timezone.utc)),
        kiosk_maintenance_supported=kiosk_maintenance.agent_supports(device.agent_version),
        # W557 (#26): "Update now" needs the agent that takes it.
        update_now_supported=update_now_service.agent_supports(device.agent_version),
        update_now=update_now_service.view(session, device),
        update_now_min_agent=".".join(map(str, update_now_service.MIN_AGENT)),
        os_install_supported=agent_versions.at_least(device.agent_version, OS_INSTALL_MIN_AGENT),
        os_install_min_agent=".".join(map(str, OS_INSTALL_MIN_AGENT)),
        kiosk_maintenance_durations=kiosk_maintenance.DURATIONS,
        # W546: the automatic groups this device is kept out of.
        excluded_from=auto_groups.exclusions_by_group(session, device.id),
        # W365: secrets shown as •••• here too; never rendered back anywhere.
        # W370: app and ATAK settings that look secret masked as well.
        # W392: an uploaded file shown by its name.
        values=app_config_files.describe_policy(device_variables.mask_policy(policy_secrets.redact_effective(
            payload.get("values", {}), payload.get("provenance", {})
        )[0])),
        provenance=policy_secrets.redact_effective(
            payload.get("values", {}), payload.get("provenance", {})
        )[1],
        conflicts=_name_storefronts_in(session, payload.get("conflicts", [])),
        apps=payload.get("apps", []),
        atak_mismatches={m.package_name: m for m in atak_compat.for_device(session, device)},
        # W323 chunk 2: what a failing device is due, and when.
        compliance_timeline=compliance_actions.timeline(
            (payload.get("values") or {}).get("COMPLIANCE"),
            device.rules_failing_since,
            datetime.now(timezone.utc), compliance_actions.atak_packages(session),
        ),
        compliance_wipe=compliance_actions.pending_wipe(session, device),
        # W432: to name what the agent found in the device's trusted certificates.
        ca_names={e.sha256: e.name for e in distrusted_cas.entries(session)},
        plugin_status=plugin_status.read(device.atlas_plugin_report, device.atlas_plugin_reported_at),
        # W433: ATAK's configuration as .pref files, through the ATLAS plugin.
        pref_extracts=atak_pref_extracts.list_for_device(session, device.id),
        pref_extract_supported=atak_pref_extracts.supported(device),
        plugin_required=any(
            a.get("package_name") == atlas_plugin.PACKAGE for a in payload.get("apps", [])
        ),
        files=payload.get("files", {"required": [], "available": []}),
        # W465: the data blocks its policy asks for, and whether Knox enforces them.
        data_blocks=data_block_status.view(device.data_block_report, device.data_block_reported_at),
        # W465 K2b: pending OS update, fonts, Samsung's update switches, probe.
        system=system_report.view(device.system_report, device.system_reported_at),
        # W532 (issue #9): the latest health report, and its recent history.
        health=health_view.view(device.health),
        health_reported_at=device.health_reported_at,
        # W533 (issue #9): the device's event log, newest first.
        events=device_events.recent(session, device_id, EVENTS_SHOWN),
        # W567 (issue #32): the update history, newest first.
        update_history=update_history_service.history(session, device_id, limit=UPDATE_HISTORY_SHOWN),
        health_samples=list(session.scalars(
            select(DeviceHealthSample).where(DeviceHealthSample.device_id == device_id)
            .order_by(DeviceHealthSample.at.desc()).limit(HEALTH_SAMPLES_SHOWN))),
        # W369 F3: the ATLAS filter, against the lists this device should run.
        web_filter=_web_filter_view(device, payload),
        log_bundles=log_service.list_for_device(session, device_id),
        # W419: why a device went quiet, when its certificate is the reason.
        cert_status=device_cert_status.for_devices(session, [device_id]).get(device_id),
        cert_code_ruled_out=device_cert_status.code_ruled_out(session, device),
        reinstate_enabled=reinstatement.enabled(session),
        now=datetime.now(timezone.utc),
        # W448: a re-enrollment waiting for the code, and the code's attempts.
        enrollment_hold=enrollment_holds.current(session, device, datetime.now(timezone.utc)),
        code_attempts_left=bypass_pin.attempts_remaining(device),
        code_attempts_max=bypass_pin.MAX_ATTEMPTS,
        # W416: ATAK's own session logs, collected by the agent.
        atak_logs=atak_log_archive.list_for_device(session, device_id),
        pending_log_request=_has_open_request(session, device_id, CommandType.COLLECT_LOGS),
        # W478: the apps Restart app can name, ATAK first.
        restart_apps=sorted(
            (p.package_name for p in session.scalars(select(AppPackage))),
            key=lambda name: (not name.startswith("com.atakmap.app"), name),
        ),
        # W335: the Device Package List Report.
        package_report=package_reports.latest(session, device_id),
        pending_package_report=_has_open_request(
            session, device_id, CommandType.PACKAGE_REPORT
        ),
        package_report_supported=package_reports.agent_supports(device.agent_version),
        # W357: bundle settings held back because this agent cannot apply them.
        withheld_bundles=app_config_bundles.withheld(
            session, storage, device,
            ((payload.get("values") or {}).get("APP_CATALOG") or {}).get("app_configs") or [],
        ),
        package_report_failure=_last_failed_package_report(session, device_id),
        # W370: settings left out for want of a device variable's value.
        variable_problems=payload.get(device_variables.PAYLOAD_KEY) or [],
        identifiers=device_identity.for_device(session, device_id),
        attributes=attribute_service.values_for_device(session, device_id),
        disenrolling=_disenroll_pending(session, device),
        **_location_panel(session, device, payload.get("values", {})),
        )


def _disenroll_pending(session: Session, device: Device):
    """The reset already on its way, if any — so the page says so rather than
    offering the button again."""
    from app.services import disenroll

    return disenroll.pending(session, device)


def _describe_age(delta: timedelta) -> str:
    """A fix's age in words. Rounded down, because a position is never fresher
    than it is."""
    seconds = int(delta.total_seconds())
    if seconds < 90:
        return "just now" if seconds < 30 else f"{seconds} seconds ago"
    minutes = seconds // 60
    if minutes < 90:
        return f"{minutes} minutes ago"
    hours = minutes // 60
    if hours < 48:
        return f"{hours} hours ago"
    return f"{hours // 24} days ago"


#: A fix older than this is called out on the page. Chosen against the check-in
#: interval rather than picked: a device reporting normally delivers within a
#: cycle or two, so beyond this something is off — tracking disabled, no GPS
#: indoors, or a device that has stopped talking.
_STALE_AFTER = timedelta(hours=1)


def _location_panel(session: Session, device: Device, values: dict) -> dict:
    """What the device page needs to draw a position, or explain its absence."""
    latest = location_service.latest(session, device.id)
    tracking = (values.get("TRACKING_FENCING") or {}).get("reporting_interval_minutes")

    panel: dict[str, object] = {
        "latest_location": latest,
        "tracking_interval": tracking or 0,
        "location_age": "",
        "location_stale": False,
        "latest_map_json": "{}",
    }
    if latest is None:
        return panel

    age = datetime.now(timezone.utc) - latest.recorded_at.replace(
        tzinfo=latest.recorded_at.tzinfo or timezone.utc
    )
    panel["location_age"] = _describe_age(age)
    panel["location_stale"] = age > _STALE_AFTER
    panel["latest_map_json"] = json.dumps(
        {
            **location_service.tile_config(session),
            "latitude": latest.latitude,
            "longitude": latest.longitude,
            "accuracyM": latest.accuracy_m,
            "label": device.name or device.serial_number,
        }
    )
    return panel


def _has_open_request(
    session: Session, device_id: uuid.UUID, command_type: CommandType
) -> bool:
    """True while a request of this type (logs, a package report) still awaits
    an answer.

    Shown so an operator who clicks twice understands the first request is still
    in flight, rather than assuming nothing happened and queueing another.
    """
    return any(
        command.command_type is command_type
        and command.status in (CommandStatus.PENDING, CommandStatus.DISPATCHED)
        for command in command_service.list_for_device(session, device_id)
    )


#: The one-shot actions the device page offers, and what each is called there.
#:
#: ⚠️ An allowlist, not "any CommandType the caller names". These routes are
#: reached by a form post from a page an admin is already on; letting the path
#: segment select any command in the enum would put `wipe` one crafted URL away
#: from a button that says "Play sound".
_DEVICE_ACTIONS: dict[str, tuple[CommandType, str]] = {
    "ping": (CommandType.PING, "The device will sound an alarm for 30 seconds."),
    "lock": (CommandType.LOCK, "The device will lock its screen."),
    "locate": (CommandType.LOCATE, "The device will report its position."),
    # W512: standard Android (`dpm.reboot`). Refused by Android during a phone
    # call; the command is delivered again until it runs.
    "reboot": (CommandType.REBOOT, "The device will restart. It checks in again once it is back."),
    # W478, Samsung Knox only.
    "power-off": (CommandType.POWER_OFF, "The device will power off. It checks in again only when turned on."),
    # W479, Samsung Knox only.
    "reenable": (CommandType.REENABLE_DEVICE, "The device will accept passwords again."),
    # W513, Samsung Knox only.
    "retry-oem-license": (CommandType.RETRY_OEM_LICENSE, "The device will ask Samsung to activate the license again."),
    # W562 (issue #26): standard Android; Device Owner only, agent 0.148.0 or later.
    "install-os-update": (CommandType.INSTALL_OS_UPDATE,
                          "The device will install an OS update that is already downloaded."),
}

#: W562: the first agent that knows `install_os_update` (W566: one value,
#: shared with bulk actions).
OS_INSTALL_MIN_AGENT = system_report.OS_INSTALL_MIN_AGENT

#: W513: license states the Retry activation button is offered for. An active
#: license needs nothing, and a lapsed one is renewed in the Knox Admin Portal.
OEM_LICENSE_RETRYABLE = frozenset({"ACTIVATING", "FAILED", "OTHER_KEY"})

#: W513: the least time between two retries sent from the console. The agent
#: refuses one within 2 minutes of its last request (Samsung's 602 and 209).
OEM_RETRY_GAP = timedelta(minutes=5)


def _oem_retry_too_soon(session: Session, device: Device) -> bool:
    """A retry is still waiting for the device, or one was sent in the last 5 minutes."""
    since = datetime.now(timezone.utc) - OEM_RETRY_GAP
    return session.scalar(
        select(DeviceCommand.id).where(
            DeviceCommand.device_id == device.id,
            DeviceCommand.command_type == CommandType.RETRY_OEM_LICENSE,
            or_(
                DeviceCommand.status.in_((CommandStatus.PENDING, CommandStatus.DISPATCHED)),
                DeviceCommand.created_at >= since,
            ),
        ).limit(1)
    ) is not None


@router.get("/policies/geocode")
def geocode_lookup(
    q: str = "",
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """Turn a typed address into candidate coordinates, for the fence editor.

    ⚠️ **The browser calls this, not the geocoder.** Proxying it here means the
    operator's own address is never disclosed to a third-party service — only this
    server's. It also keeps the endpoint a deployment setting rather than
    something baked into a script the browser fetched.

    Admin-only, like every other console route: this spends a shared, rate-limited
    third-party service, and an open proxy for it is not something to leave lying
    around.
    """
    try:
        places = geocoding.search(session, q)
    except geocoding.GeocodingError as exc:
        # 200 with an error field, not a 5xx: the editor shows this to the
        # operator beside the box they typed in, and a failed lookup is an
        # ordinary outcome rather than a broken page.
        return JSONResponse({"error": str(exc), "results": []})

    return JSONResponse(
        {
            "results": [
                {"label": p.label, "latitude": p.latitude, "longitude": p.longitude}
                for p in places
            ]
        }
    )


@router.get("/policies/geocode/suggest")
def geocode_suggest(
    q: str = "",
    lat: float | None = None,
    lon: float | None = None,
    bbox: str = "",
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """Address suggestions for a partial string (W110).

    ⚠️ **Never raises, never 500s.** This is called while somebody is typing, so
    a failure has to be silence rather than an error — the Find button is where a
    broken lookup gets reported, once, where it can be read.

    `lat`/`lon` bias results toward what the operator is looking at, which is the
    difference between "Cor" meaning Corona, California and meaning a global list.
    """
    near = (lat, lon) if lat is not None and lon is not None else None

    # A malformed box is dropped rather than refused. This is a convenience
    # endpoint called while somebody types, and an unbounded search is a
    # perfectly good answer to give them.
    bounds = None
    parts = [part for part in bbox.split(",") if part.strip()]
    if len(parts) == 4:
        try:
            bounds = tuple(float(part) for part in parts)
        except ValueError:
            bounds = None

    places = geocoding.suggest(session, q, near=near, bbox=bounds)
    return JSONResponse(
        {
            "results": [
                {"label": p.label, "latitude": p.latitude, "longitude": p.longitude}
                for p in places
            ]
        }
    )


@router.post("/devices/{device_id}/action/{action}")
def device_action_form(
    device_id: uuid.UUID,
    action: str,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Queue one of the device page's one-shot actions (W107).

    The doorbell (F3) wakes a parked device in the same second, so a ping is
    normally sounding within a few seconds rather than at the next poll.
    """
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")

    chosen = _DEVICE_ACTIONS.get(action)
    if chosen is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown action")

    command_type, _ = chosen
    if command_type in (
        CommandType.POWER_OFF, CommandType.REENABLE_DEVICE, CommandType.RETRY_OEM_LICENSE,
    ) and not knox_license.enabled(session):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Samsung Knox is off (Admin › Samsung Knox)")
    if command_type == CommandType.RETRY_OEM_LICENSE:
        if (device.oem_license_status or "") not in OEM_LICENSE_RETRYABLE:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "The license on this device needs no retry")
        if _oem_retry_too_soon(session, device):
            return _redirect(f"/devices/{device_id}?action=retry-oem-license-wait#oem-license")
    command_service.enqueue(session, device, command_type=command_type)
    session.commit()
    audit.describe(request, f"device.{action}", f"Sent {action} to {audit.device_label(device)}",
                   target_type="device", target_id=device.id)
    anchor = "oem-license" if command_type == CommandType.RETRY_OEM_LICENSE else "actions"
    return _redirect(f"/devices/{device_id}?action={action}#{anchor}")


@router.post("/devices/{device_id}/restart-app")
def restart_app_form(
    device_id: uuid.UUID,
    request: Request,
    package_name: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """W478: force-stop one app and start it again (Samsung Knox).

    ⚠️ The package must be one from the library: the form offers only those,
    and a posted name outside it is refused rather than sent to a device.
    W528b: a plain `def`, so its database work runs in a worker thread.
    """
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")
    if not knox_license.enabled(session):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Samsung Knox is off (Admin › Samsung Knox)")
    package = package_name.strip()
    known = {p.package_name for p in session.scalars(select(AppPackage))}
    if package not in known:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "choose an app from the library")
    command_service.enqueue(session, device, command_type=CommandType.RESTART_APP,
                            params={"package_name": package})
    session.commit()
    audit.describe(request, "device.restart-app", f"Sent restart of {package} to {audit.device_label(device)}",
                   target_type="device", target_id=device.id)
    return _redirect(f"/devices/{device_id}?action=restart-app#actions")


@router.post("/devices/{device_id}/kiosk-maintenance")
def kiosk_maintenance_start(
    device_id: uuid.UUID,
    request: Request,
    minutes: int = Form(default=0),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """W544 (issue #21): take this one device out of its kiosk for a set time.

    Its policies and groups are not touched. The device comes back into kiosk
    by itself when the time ends, with or without a connection to ATLAS.
    """
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")
    if minutes not in kiosk_maintenance.DURATIONS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "choose 5, 15, 30 or 60 minutes")
    command_service.enqueue(session, device, command_type=CommandType.SUSPEND_KIOSK,
                            params={"minutes": minutes})
    session.commit()
    audit.describe(request, "device.kiosk-maintenance-start",
                   f"Started {minutes} minutes of kiosk maintenance on {audit.device_label(device)}",
                   target_type="device", target_id=device.id)
    return _redirect(f"/devices/{device_id}?action=kiosk-maintenance-start#kiosk-maintenance")


@router.post("/devices/{device_id}/kiosk-maintenance/end")
def kiosk_maintenance_end(
    device_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """W544: end this device's kiosk maintenance now; it locks again at once."""
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")
    command_service.enqueue(session, device, command_type=CommandType.RESUME_KIOSK)
    session.commit()
    audit.describe(request, "device.kiosk-maintenance-end",
                   f"Ended kiosk maintenance on {audit.device_label(device)}",
                   target_type="device", target_id=device.id)
    return _redirect(f"/devices/{device_id}?action=kiosk-maintenance-end#kiosk-maintenance")


@router.post("/devices/{device_id}/update-now")
def update_now_form(
    device_id: uuid.UUID,
    request: Request,
    restart: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """W557 (issue #26): install this device's waiting app updates now.

    Outside its app update window and its staged-release wait, for this one
    device. No policy is edited, a pinned build stays pinned, a held build
    stays held (`services.update_now`).
    """
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")
    restart_after = restart == "yes"
    if device.enrollment_state is EnrollmentState.PENDING:
        return _redirect(f"/devices/{device_id}?action=refused-staged#actions")
    if update_now_service.agent_supports(device.agent_version) is False:
        return _redirect(f"/devices/{device_id}?action=refused#actions")
    update_now_service.start(session, device, restart=restart_after)
    session.commit()
    audit.describe(request, "device.update-now",
                   f"Sent Update now{' (restart when done)' if restart_after else ''} "
                   f"to {audit.device_label(device)}",
                   target_type="device", target_id=device.id)
    return _redirect(f"/devices/{device_id}?action=update-now#actions")


#: What the device page says for each state of the device in Remote Assist.
_REMOTE_ASSIST_STATUS = {
    "online": "Connected to Remote Assist",
    "offline": "Enrolled in Remote Assist, not connected now",
    "not_enrolled": "Not enrolled in Remote Assist for this ATLAS",
}


@router.get("/devices/{device_id}/remote-assist/status")
def remote_assist_status(
    device_id: uuid.UUID,
    session: Session = Depends(get_db),
    remote_assist: RemoteAssist = Depends(get_remote_assist),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """W551 (#10): the device's state in Remote Assist, for the device page.

    Asked by the page after it loads, so a slow Remote Assist never slows the
    page. Scope is the URL guard's, as for every `/devices/{device_id}` route.
    """
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")
    if not remote_assist.configured:
        return JSONResponse({"state": "off", "text": "Remote Assist is not connected to this ATLAS"},
                            headers={"Cache-Control": "no-store"})
    try:
        found = remote_assist.device_status(str(device.id))
    except RemoteAssistError as error:
        return JSONResponse({"state": "error", "text": error.message},
                            headers={"Cache-Control": "no-store"})
    state = "not_enrolled" if found is None else ("online" if found.online else "offline")
    body = {"state": state, "text": _REMOTE_ASSIST_STATUS[state]}
    if found is not None:
        body["app_version"] = found.app_version
        body["session_active"] = found.session_active
    return JSONResponse(body, headers={"Cache-Control": "no-store"})


@router.post("/devices/{device_id}/remote-assist")
def remote_assist_open(
    device_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    remote_assist: RemoteAssist = Depends(get_remote_assist),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """W551 (#10): open a Remote Assist session on this one device.

    ⚠️ **ATLAS is the gate.** Remote Assist has no access list of its own, so
    this route is where the administrator's right to touch the device is
    decided: `devices.actions` (permissions) and the device in their scope
    (the URL guard, before this runs). Only then is a pass asked for, for this
    device alone, in the administrator's name.

    The pass is single use and short-lived, so it is asked for on the click and
    the browser is sent straight to the viewer. The response must not be cached
    or leak through Referer: the pass is in the URL's fragment.
    """
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")
    back = f"/devices/{device_id}?action=remote-assist-failed&reason={{}}#remote-assist"
    if device.enrollment_state is not EnrollmentState.ENROLLED:
        return _redirect(back.format("not_enrolled_atlas"))
    try:
        opened = remote_assist.start_session(
            str(device.id), admin_id=identity.username, admin_name=identity.label)
    except RemoteAssistError as error:
        return _redirect(back.format(error.code))
    audit.describe(request, "device.remote-assist",
                   f"Opened a Remote Assist session on {audit.device_label(device)}",
                   target_type="device", target_id=device.id)
    return RedirectResponse(opened.viewer_url, status_code=status.HTTP_303_SEE_OTHER,
                            headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


@router.post("/devices/{device_id}/collect-logs")
def request_logs(
    device_id: uuid.UUID,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Ask a device to upload its diagnostic log.

    The doorbell (F3) wakes a parked device in the same second, so this is
    normally answered within a check-in rather than at the next poll.
    """
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")

    command_service.enqueue(session, device, command_type=CommandType.COLLECT_LOGS)
    session.commit()
    return _redirect(f"/devices/{device_id}#logs")


@router.post("/devices/{device_id}/package-report")
def request_package_report(
    device_id: uuid.UUID,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Ask a device for every installed package (W335).

    ⚠️ Not queued twice: a second press while one is in flight would make the
    device do the work twice and answer the same question.
    """
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")

    if not _has_open_request(session, device_id, CommandType.PACKAGE_REPORT):
        command_service.enqueue(session, device, command_type=CommandType.PACKAGE_REPORT)
        session.commit()
    return _redirect(f"/devices/{device_id}#packages")


def _last_failed_package_report(session: Session, device_id: uuid.UUID):
    """The newest request, when it ended without a report: failed or expired.

    Without this, a request an older agent refused ("unsupported by this agent
    build") simply stopped being pending, and the page looked as if the button
    had done nothing.
    """
    latest = next(
        (c for c in command_service.list_for_device(session, device_id)
         if c.command_type is CommandType.PACKAGE_REPORT),
        None,
    )
    if latest is None or latest.status not in (CommandStatus.FAILED, CommandStatus.EXPIRED):
        return None
    return latest


def _package_report_or_404(session: Session, device_id: uuid.UUID):
    device = session.get(Device, device_id)
    report = package_reports.latest(session, device_id) if device is not None else None
    if report is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no package report for this device")
    return device, report


def _file_safe(text: str) -> str:
    """A serial as it may appear in a filename: it comes from the device."""
    return re.sub(r"[^A-Za-z0-9._-]", "_", text)[:64] or "device"


@router.get("/devices/{device_id}/package-report.csv")
def download_package_report(
    device_id: uuid.UUID,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> Response:
    """The latest report as CSV. Times inside are UTC, and the headings say so."""
    device, report = _package_report_or_404(session, device_id)
    stamp = clock.format(report.collected_at, clock.configured(session), "%Y%m%d-%H%M")
    name = f"packages-{_file_safe(device.serial_number)}-{stamp}.csv"
    return Response(
        package_reports.to_csv(report),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get("/devices/{device_id}/package-report", response_class=HTMLResponse)
def view_package_report(
    device_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> HTMLResponse:
    """The latest report as a page that prints cleanly, so the browser's
    Print → Save as PDF gives the PDF (operator's choice: no PDF library)."""
    device, report = _package_report_or_404(session, device_id)
    tz = clock.configured(session)
    rows = package_reports.display_rows(report, tz)
    return _render(
        request,
        "package_report.html",
        identity=identity,
        device=device,
        report=report,
        rows=rows,
        factory_label=package_reports.FACTORY_IMAGE,
        system_count=sum(1 for p in report.packages if p.get("system")),
        tz=tz,
    )


@router.post("/devices/{device_id}/checkin")
def force_checkin_form(
    device_id: uuid.UUID,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Ring this device's long-poll so it checks in now, instead of waiting for
    its next park slice."""
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")

    parked = eff.request_checkin(session, {device_id})
    session.commit()
    return _redirect(
        f"/devices/{device_id}?checkin={'now' if device_id in parked else 'queued'}"
    )


@router.post("/devices/{device_id}/rename")
def rename_device_form(
    device_id: uuid.UUID,
    name: str = Form(default=""),
    next: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Set or clear a device's friendly name.

    The name also travels back to the device on its next check-in, where the
    ATLAS MDM app shows it. Note: a normally-installed Device Owner cannot write
    the OS "About phone > Device name" — that is a platform restriction
    (`setGlobalSetting` has a fixed whitelist that excludes it), deferred to the
    Knox layer (R3).
    """
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")

    device.name = name.strip() or None
    # W370: `${device.name}` in a configuration changes with it.
    eff.invalidate(session, [device.id])
    session.commit()
    dest = next if next.startswith("/") and not next.startswith("//") else f"/devices/{device_id}"
    return _redirect(dest)


@router.post("/devices/{device_id}/reset-code-attempts")
def reset_code_attempts_form(
    device_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Let this device's holder try the security code again (W448).

    ⚠️ Unlocks; approves nothing. Wrong codes, at a held re-enrollment or the
    restore screen, spend one counter, and only a right code reset it. So
    someone who burned it with a leaked QR would have left the real tablet
    unable to re-enroll or be restored.
    """
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")

    spent = device.bypass_attempts
    device.bypass_attempts = 0
    session.commit()
    audit.describe(request, "device.code_attempts_reset",
                   f"Reset the security-code attempts of {audit.device_label(device)} "
                   f"({spent} spent)", target_type="device", target_id=device.id)
    return _redirect(f"/devices/{device_id}")


@router.post("/devices/{device_id}/retire")
def retire_device_form(
    device_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Take a device out of service and revoke its certificates."""
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")

    device.enrollment_state = EnrollmentState.RETIRED
    revoke_device_certificates(session, device, reason="device retired")
    session.commit()
    audit.describe(request, "device.retired",
                   f"Retired {audit.device_label(device)} and revoked its certificates",
                   target_type="device", target_id=device.id)
    return _redirect(f"/devices/{device_id}")


def _annotate_removability(
    session: Session, device: Device, considered: list[dict]
) -> list[dict]:
    """Mark which rows this page may unassign, and say where the rest come from.

    ⚠️ **Only a device-scoped assignment is removable here** (W118). A group or
    tag assignment belongs to the group or the tag, so deleting it would
    unassign the policy from **every device** sharing it — a fleet-wide change
    behind a button that looks like a per-device tidy-up. A profile section is
    not an `Assignment` at all; its id is the synthetic
    `profile:{pa.id}:{section.id}`.

    The other three get an origin string instead, because "where does this come
    from" is what the operator actually needs in order to go and change it.
    """
    ids = []
    for row in considered:
        raw = str(row.get("assignment_id", ""))
        if not raw.startswith("profile:"):
            with suppress(ValueError):
                ids.append(uuid.UUID(raw))

    assignments = {}
    if ids:
        assignments = {
            str(a.id): a
            for a in session.scalars(select(Assignment).where(Assignment.id.in_(ids)))
        }

    out = []
    for row in considered:
        row = dict(row)
        raw = str(row.get("assignment_id", ""))

        if raw.startswith("profile:"):
            row["removable"] = False
            row["origin"] = _profile_origin(session, raw)
            out.append(row)
            continue

        assignment = assignments.get(raw)
        if assignment is None:
            # Resolved from something this lookup cannot see. Never offer to
            # delete a row we could not confirm.
            row["removable"] = False
            row["origin"] = ""
            out.append(row)
            continue

        if assignment.device_id == device.id:
            row["removable"] = True
            row["origin"] = ""
            # W383: re-rankable here for the same reason it is removable.
            row["rank_ref"] = raw
            row["direct_rank"] = assignment.rank
        elif assignment.group_id is not None:
            group = session.get(DeviceGroup, assignment.group_id)
            row["removable"] = False
            row["origin"] = f"via group {group.name}" if group else "via a group"
        else:
            row["removable"] = False
            row["origin"] = ""
        out.append(row)
    return out


def _collapse_profile_sections(
    session: Session, device: Device, considered: list[dict]
) -> list[dict]:
    """One row per profile, not one per section.

    ⚠️ **The resolver works in sections, and the operator thinks in profiles.**
    A profile is a composite of section policies (W21), each named
    `"<profile> · <section>"`, and the resolver ranks them individually -- so
    one profile assigned once showed as several near-identical rows, and the
    same profile reaching a device through two assignments showed twice over.

    The row stands where the profile's *first* section stood, which is its
    highest precedence: the table's order is still the resolver's order. It
    links straight to the profile editor rather than relying on the
    `/policies/{id}` redirect, and says where the profile is assigned -- every
    route by which it reaches this device, without repeats.

    Standalone policies pass through untouched, apart from gaining the same
    `kind` / `name` / `href` keys, so the template has one shape to render.
    """
    out: list[dict] = []
    by_profile: dict[uuid.UUID, dict] = {}

    for row in considered:
        raw = str(row.get("assignment_id", ""))
        parts = raw.split(":")
        pa = None
        if raw.startswith("profile:") and len(parts) == 3:
            with suppress(ValueError):
                pa = session.get(ProfileAssignment, uuid.UUID(parts[1]))

        if pa is None or pa.profile is None:
            row = dict(row)
            row.update(
                kind="policy",
                name=row.get("policy_name", ""),
                href=f"/policies/{row.get('policy_id')}",
            )
            out.append(row)
            continue

        origin = _profile_assignment_origin(session, device, pa)
        existing = by_profile.get(pa.profile_id)
        if existing is None:
            existing = {
                "kind": "profile",
                "name": pa.profile.name,
                "href": f"/profiles/{pa.profile_id}",
                "scope": row.get("scope"),
                "rank": row.get("rank"),
                "section_ids": {row.get("policy_id")},
                "origins": [origin],
                "removable": False,
            }
            by_profile[pa.profile_id] = existing
            out.append(existing)
        else:
            existing["section_ids"].add(row.get("policy_id"))
            if origin not in existing["origins"]:
                existing["origins"].append(origin)
        # W383: a profile assigned directly to this device can be re-ranked
        # here, whichever of its routes put the row where it stands.
        if pa.device_id == device.id:
            existing["rank_ref"] = assignment_rank.profile_ref(pa.id)
            existing["direct_rank"] = pa.rank

    for row in by_profile.values():
        row["section_count"] = len(row.pop("section_ids"))
        row["origin"] = "; ".join(row.pop("origins"))
    return out


def _profile_assignment_origin(
    session: Session, device: Device, pa: ProfileAssignment
) -> str:
    """Where a profile is assigned, as seen from this device."""
    if pa.device_id == device.id:
        return "assigned to this device"
    if pa.group_id is not None:
        group = session.get(DeviceGroup, pa.group_id)
        return f"via group {group.name}" if group else "via a group"
    return "assigned elsewhere"


def _profile_origin(session: Session, assignment_id: str) -> str:
    """"section of profile X" for a `profile:{pa.id}:{section.id}` row."""
    parts = assignment_id.split(":")
    if len(parts) != 3:
        return "from a profile"
    try:
        pa = session.get(ProfileAssignment, uuid.UUID(parts[1]))
    except ValueError:
        return "from a profile"
    if pa is None:
        return "from a profile"
    profile = session.get(PolicyProfile, pa.profile_id)
    return f"section of profile {profile.name}" if profile else "from a profile"


def _group_or_404(session: Session, group_id: uuid.UUID) -> DeviceGroup:
    group = session.get(DeviceGroup, group_id)
    if group is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "group not found")
    return group


def _group_rows(session: Session) -> list[dict[str, Any]]:
    rows = []
    for c in session.scalars(select(DeviceGroup).order_by(DeviceGroup.name)):
        rows.append(
            {
                "container": c,
                "device_count": len(c.devices),
                # ⚠️ Profiles count too. A profile binds to a group through
                # `profile_assignment`, a different table, and counting only
                # `assignment` showed 0 for a group that had just been given a
                # profile — while the profile's own page said it was assigned
                # there. The same fact, two pages, two answers.
                "policy_count": (
                    session.scalar(
                        select(func.count())
                        .select_from(Assignment)
                        .where(Assignment.group_id == c.id)
                    )
                    or 0
                )
                + (
                    session.scalar(
                        select(func.count())
                        .select_from(ProfileAssignment)
                        .where(ProfileAssignment.group_id == c.id)
                    )
                    or 0
                ),
            }
        )
    return rows


def _create_group(
    session: Session, name: str, description: str = ""
) -> RedirectResponse:
    label = name.strip()
    if not label:
        return _redirect("/fleet?error=" + _quote("a group needs a name") + "#tab-groups")

    if session.scalar(select(DeviceGroup).where(DeviceGroup.name == label)) is not None:
        # The column is unique, so this would otherwise be an IntegrityError
        # and a 500 rather than a message.
        return _redirect(
            "/fleet?error="
            + _quote(f"a group called {label} already exists")
            + "#tab-groups"
        )

    group = DeviceGroup(name=label, description=description.strip() or None)
    session.add(group)
    session.commit()
    return _redirect(f"/groups/{group.id}")


def _render_group_detail(
    request: Request,
    session: Session,
    identity: AdminIdentity,
    group_id: uuid.UUID,
    scope: DeviceScope,
) -> HTMLResponse:
    """One group or tag: its devices, and what membership actually buys them.

    ⚠️ **The policy list is the point, not decoration.** W118 tells an operator
    that a policy reaching a device comes *"via group Field Tablets"* and cannot
    be removed from the device page. That is only useful advice if the container
    has somewhere to go, and this is it.
    """
    container = _group_or_404(session, group_id)

    member_ids = {d.id for d in container.devices}
    # W495: the picker offers only devices in the admin's scope. Every member
    # is in it already (a group in scope brings its devices), so saving the
    # picker never drops a member the admin could not see.
    devices = scope.devices(session.scalars(select(Device).order_by(Device.serial_number)))

    assignments = list(
        session.scalars(
            select(Assignment)
            .where(Assignment.group_id == container.id)
            .order_by(Assignment.rank.desc())
        )
    )

    # ⚠️ Counted for the delete panel. A token scoped to a group keeps working
    # after the group is deleted and simply stops placing devices in it — the
    # one cascade whose effect is invisible everywhere else.
    token_count = session.scalar(
        select(func.count())
        .select_from(enrollment_token_group)
        .where(enrollment_token_group.c.group_id == container.id)
    ) or 0

    # ⚠️ Listed separately from policies rather than merged into them. A
    # profile is assigned and unassigned as one thing — showing its sections as
    # loose rows would offer an unassign that the profile would simply reinstate.
    profile_assignments = list(
        session.scalars(
            select(ProfileAssignment)
            .where(ProfileAssignment.group_id == container.id)
            .order_by(ProfileAssignment.rank.desc())
        )
    )

    # ⚠️ Profiles belong in the picker, and this is the whole point of the
    # exclusion above. `/policies/new` is the guided *profile* creator, so what
    # an operator calls "a policy" is usually a profile — and with sections
    # rightly removed from this list, a group with no profile option would have
    # nothing at all to offer for the thing they had just made.
    # W495: only what a standard admin may attach (every target already theirs).
    assignable_profiles = policy_scope.visible_profiles(session, scope,
        session.scalars(
            # ⚠️ Reserved profiles out: the breach profile in this dropdown is
            # one click from stripping every policy from every device in the
            # group (W193).
            profile_service.exclude_reserved(
                select(PolicyProfile)
                .where(PolicyProfile.archived_at.is_(None))
                .order_by(PolicyProfile.name)
            )
        )
    )

    assignable = policy_scope.visible_policies(session, scope,
        session.scalars(
            select(Policy)
            # ⚠️ Profile sections are excluded, not just templates. A section
            # is assigned through its profile, and the assignment endpoint
            # refuses one directly — so offering it here produced a dropdown
            # whose entries error on submit, naming a rule the operator had no
            # way to know from the list.
            .where(
                Policy.archived_at.is_(None),
                Policy.is_template.is_(False),
                Policy.profile_id.is_(None),
            )
            .order_by(Policy.name)
        )
    )

    return _render(
        request,
        "group_detail.html",
        identity=identity,
        container=container,
        label="group",
        description=container.description,
        prefix="/groups",
        tab="groups",
        devices=[{"device": d, "member": d.id in member_ids} for d in devices],
        member_count=len(member_ids),
        # W546 (issue #23): every device, except the excluded ones.
        automatic=auto_groups.is_automatic(container),
        excluded=list(session.scalars(select(Device).where(
            Device.id.in_(auto_groups.excluded_ids(session, container))).order_by(Device.serial_number))),
        # W545 (issue #25): actions on its members, those this admin manages.
        bulk_members=[d for d in devices if d.id in member_ids],
        bulk_action_choices=bulk_actions.ACTIONS,
        restart_apps=_restart_app_names(session),
        token_count=token_count,
        # W381: one list, A-Z. A profile and a standalone policy are the same
        # thing to an operator ("New policy" makes a profile), so the picker no
        # longer splits them; the value still says which, for the endpoint.
        assign_options=sorted(
            [
                {"value": f"profile:{p.id}", "name": p.name,
                 "assigned": p.id in {a.profile_id for a in profile_assignments}}
                for p in assignable_profiles
            ]
            + [{"value": f"policy:{p.id}", "name": p.name, "assigned": False} for p in assignable],
            # ⚠️ Assigned profiles stay in the list, marked. Filtering them out
            # made the only profile on a deployment vanish the moment it was
            # assigned, and with no standalone policies the whole form went
            # with it, under a message saying nothing had been created.
            key=lambda o: o["name"].casefold(),
        ),
        profile_assignments=[
            {"assignment": a, "profile": a.profile} for a in profile_assignments
        ],
        assignments=[
            {
                "assignment": a,
                "policy": a.policy,
                "version": a.pinned_version.version
                if a.pinned_version
                else (
                    a.policy.latest_version.version
                    if a.policy and a.policy.latest_version
                    else None
                ),
            }
            for a in assignments
        ],
    )


def _set_group_devices(
    request: Request, session: Session, group_id: uuid.UUID, scope: DeviceScope,
    by: str | None = None,
) -> RedirectResponse:
    """Replace membership with exactly what was ticked.

    ⚠️ **Replace, not add** — `PUT /groups/{id}/devices` sets the whole list and
    the form mirrors that. An "Add device" button would imply incremental
    semantics the endpoint does not have.

    Delegates to the same `_apply_membership` the API uses, which invalidates
    the effective-policy cache for **both** the devices leaving and the ones
    joining — the mistake W118 made by hand.
    """
    from app.api.routers.inventory import _apply_membership

    container = _group_or_404(session, group_id)

    form = _sync_form(request)
    ids: list[uuid.UUID] = []
    for raw in form.getlist("device_ids"):
        with suppress(ValueError):
            ids.append(uuid.UUID(raw))

    # W495 decision 3: a standard admin may put only their own devices in a
    # group (the group itself is checked by the URL guard).
    if not policy_scope.requested_within(scope, device_ids=ids):
        return _redirect(f"/groups/{group_id}?error=" + _quote(_OUT_OF_SCOPE))

    _apply_membership(session, container, ids, managed=_managed_ids(session, scope),
                      by=by)
    return _redirect(f"/groups/{group_id}?saved=1")


def _managed_ids(session: Session, scope: DeviceScope) -> set[uuid.UUID] | None:
    """The devices an admin can see and tick; None for a super admin (W546)."""
    if scope.unrestricted:
        return None
    return {d.id for d in scope.devices(session.scalars(select(Device)))}


@router.post("/groups/{group_id}/membership")
def set_group_membership_form(
    group_id: uuid.UUID,
    request: Request,
    membership: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """W546 (issue #23): manual membership, or every device except exclusions.

    ⚠️ Super admins only (`ROUTE_PERMISSIONS`): an automatic group reaches
    every device, including devices outside a standard admin's scope.
    """
    container = _group_or_404(session, group_id)
    try:
        moved = auto_groups.set_kind(session, container, membership)
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "choose manual or all devices")
    session.commit()
    word = "every device" if auto_groups.is_automatic(container) else "manual membership"
    audit.describe(request, "group.membership", f"Set group {container.name} to {word} ({len(moved)} devices moved)",
                   target_type="device_group", target_id=container.id)
    return _redirect(f"/groups/{group_id}?saved=1")


def _assign_policy_to_group(
    session: Session, group_id: uuid.UUID, policy_id: uuid.UUID, rank: int,
    scope: DeviceScope,
) -> RedirectResponse:
    """Assign one policy to this group.

    Delegates to the API's `create_assignment` rather than building the row
    here: that validates the policy, refuses a template, resolves a pinned
    version and invalidates every affected device.
    """
    from app.api.routers.assignments import create_assignment
    from app.api.schemas import AssignmentCreate

    _group_or_404(session, group_id)

    try:
        create_assignment(
            AssignmentCreate(
                policy_id=policy_id, scope="group", target_id=group_id, rank=rank
            ),
            session,
            # ⚠️ Passed explicitly: called directly, FastAPI fills nothing in.
            scope,
        )
    except HTTPException as exc:
        return _redirect(f"/groups/{group_id}?error=" + _quote(str(exc.detail)))

    return _redirect(f"/groups/{group_id}?assigned=1")


def _assign_profile_to_group(
    session: Session, group_id: uuid.UUID, profile_id: uuid.UUID, rank: int,
    scope: DeviceScope,
) -> RedirectResponse:
    """Add this group to a profile's targets, leaving its other targets alone.

    ⚠️ `mode="add"`. The profile targets endpoint defaults to *replace*, which
    describes a profile's complete target set — using that here would silently
    unassign every other group and device the profile reached, from a page whose
    only visible action was "add one group".
    """
    from app.api.routers.profiles import set_profile_targets
    from app.api.schemas import PolicyTargets

    _group_or_404(session, group_id)

    try:
        set_profile_targets(
            profile_id,
            PolicyTargets(mode="add", group_ids=[group_id], rank=rank),
            session,
            # ⚠️ Passed explicitly: called directly, FastAPI fills nothing in.
            scope,
        )
    except HTTPException as exc:
        return _redirect(f"/groups/{group_id}?error=" + _quote(str(exc.detail)))

    return _redirect(f"/groups/{group_id}?assigned=1")


def _remove_group_assignment(
    session: Session, group_id: uuid.UUID, assignment_id: uuid.UUID
) -> RedirectResponse:
    """Unassign a policy from this group.

    ⚠️ **Allowed here, and refused on the device page** (W118). The click changes
    every member either way; the difference is whether the page the operator is
    looking at makes that obvious. Here it does, and the button says how many
    devices it reaches.

    Still checks the assignment really belongs to *this* group, so a
    hand-edited URL cannot reach a device-scoped row from here.
    """
    from app.api.routers.assignments import delete_assignment

    assignment = session.get(Assignment, assignment_id)
    if assignment is None:
        return _redirect(
            f"/groups/{group_id}?error=" + _quote("that assignment no longer exists")
        )

    if assignment.group_id != group_id:
        return _redirect(
            f"/groups/{group_id}?error="
            + _quote("that assignment does not belong to this group")
        )

    name = assignment.policy.name if assignment.policy else "the policy"
    delete_assignment(assignment_id, session)
    return _redirect(f"/groups/{group_id}?unassigned=" + _quote(name))


def _delete_group(
    session: Session, group_id: uuid.UUID, confirm: str
) -> RedirectResponse:
    """Delete a group, and everything that hangs off it.

    ⚠️ **The cascades, one of which is silent.** `device_group.id` is referenced
    with `ondelete="CASCADE"` from membership, `Assignment`, `ProfileAssignment`
    and `enrollment_token_group`. The first three are visible on the page. The fourth is not: a token scoped to the group stays
    live and simply stops placing devices in it, so a tablet enrolled afterwards
    lands without the policy stack and nothing says why. The page counts those
    tokens before asking.

    ⚠️ **Members are captured before the delete, not after.** Once the cascade
    runs the membership rows are gone and there is no way to learn whose
    effective policy just changed — the same ordering the API's
    `delete_assignment` uses.

    Typing the name is the confirmation, as with disenroll: this changes policy
    on every member at once. A single unassign stays a plain click, because
    ceremony should track consequence rather than destructiveness in general.
    """
    container = _group_or_404(session, group_id)

    if confirm.strip() != container.name:
        return _redirect(
            f"/groups/{group_id}?error=" + _quote("type the group name exactly to confirm")
        )

    affected = {d.id for d in container.devices}
    name = container.name
    session.delete(container)
    session.flush()
    eff.invalidate(session, affected)
    session.commit()
    return _redirect("/fleet?deleted=" + _quote(name) + "#tab-groups")


# --------------------------------------------------------------------------- #
# Groups
# --------------------------------------------------------------------------- #


@router.get("/groups", response_class=HTMLResponse)
def groups_page() -> RedirectResponse:
    """The list lives on the Manage page's Groups tab now (W122).

    Kept as a redirect rather than removed: Fleet, the group detail page and
    W121's QR page all link here, and the tab bar reads `#tab-<name>` from the
    hash, so a deep link lands on the right tab.
    """
    return _redirect("/fleet#tab-groups")


@router.post("/groups")
def create_group_form(
    name: str = Form(...),
    description: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    return _create_group(session, name, description)


@router.get("/groups/{group_id}", response_class=HTMLResponse)
def group_detail_page(
    group_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
    scope: DeviceScope = Depends(get_device_scope),
) -> HTMLResponse:
    return _render_group_detail(request, session, identity, group_id, scope)


@router.post("/groups/{group_id}/rename")
def rename_group_form(
    group_id: uuid.UUID,
    name: str = Form(default=""),
    description: str | None = Form(default=None),
    description_shown: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Rename a device group (W277), and set its description (W393).

    ⚠️ An emptied box arrives exactly like a missing one (the form parser drops
    an empty field), so the page also sends `description_shown`: with it, an
    empty description clears; without it (an older page, the API-style post),
    the description is left as it was. Capped at the 500 characters the create
    form allows.

    ⚠️ **Safe because nothing holds a group by name.** Resolution, the "via
    group X" origins and the devices themselves all work from the group's id
    and read the name live -- devices are only ever sent ids -- so a rename
    changes a label, not what any device receives.

    The same rules as creating one (`_create_group`): a blank name is refused,
    and so is one another group already has, as a message rather than the
    unique column's IntegrityError and a 500.
    """
    group = _group_or_404(session, group_id)
    label = name.strip()
    back = f"/groups/{group_id}"

    if not label:
        return _redirect(back + "?error=" + _quote("a group needs a name"))
    if description_shown:
        wanted = (description or "").strip()[:500] or None
    else:
        wanted = group.description if description is None else (description.strip()[:500] or None)
    if label == group.name and wanted == group.description:
        return _redirect(back)

    taken = session.scalar(
        select(DeviceGroup).where(DeviceGroup.name == label, DeviceGroup.id != group.id)
    )
    if taken is not None:
        return _redirect(back + "?error=" + _quote(f"a group called {label} already exists"))

    group.name = label
    group.description = wanted
    session.commit()
    return _redirect(back + "?renamed=1")


@router.post("/groups/{group_id}/devices")
def set_group_devices_form(
    group_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
    scope: DeviceScope = Depends(get_device_scope),
) -> RedirectResponse:
    return _set_group_devices(request, session, group_id, scope, by=identity.username)


@router.post("/groups/{group_id}/assignments")
def assign_policy_to_group_form(
    group_id: uuid.UUID,
    policy_id: str = Form(...),
    rank: int = Form(default=0),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
    scope: DeviceScope = Depends(get_device_scope),
) -> RedirectResponse:
    """Attach a policy *or* a profile to this group.

    ⚠️ One control, two kinds. The field carries a `policy:` or `profile:`
    prefix because they live in different tables and an operator should not have
    to know that — they picked a thing and want it attached. A bare UUID is
    still read as a policy, so anything posting the old shape keeps working.
    """
    kind, _, raw = policy_id.partition(":")
    if not raw:
        kind, raw = "policy", policy_id
    try:
        target = uuid.UUID(raw)
    except ValueError:
        return _redirect(f"/groups/{group_id}?error=" + _quote("pick something to assign"))

    # W495 decision 2: a standard admin may attach only a policy or profile
    # whose every target is already theirs. The group is checked by the URL
    # guard, so afterwards it still reaches only their devices.
    within = (policy_scope.profile_within if kind == "profile"
              else policy_scope.policy_within)(session, scope, target)
    if not within:
        return _redirect(f"/groups/{group_id}?error=" + _quote(
            "that policy also reaches devices you do not manage"))

    if kind == "profile":
        return _assign_profile_to_group(session, group_id, target, rank, scope)
    return _assign_policy_to_group(session, group_id, target, rank, scope)


@router.post("/groups/{group_id}/assignments/{assignment_id}/remove")
def remove_group_assignment_form(
    group_id: uuid.UUID,
    assignment_id: uuid.UUID,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    return _remove_group_assignment(session, group_id, assignment_id)


@router.post("/groups/{group_id}/assignments/{assignment_ref}/rank")
def rerank_group_assignment(
    group_id: uuid.UUID,
    assignment_ref: str,
    rank: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Change the rank of a policy or profile assigned to this group (W385).

    Allowed here, unlike a group row on the device page (W383): the change
    reaches every member either way, and this page says so.
    """
    group = _group_or_404(session, group_id)
    try:
        name = assignment_rank.rerank_for_group(session, group, assignment_ref, rank)
    except assignment_rank.RerankRefused as exc:
        session.rollback()
        return _redirect(f"/groups/{group_id}?error=" + _quote(str(exc)))
    return _redirect(f"/groups/{group_id}?reranked=" + _quote(name))


@router.post("/groups/{group_id}/delete")
def delete_group_form(
    group_id: uuid.UUID,
    confirm: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    return _delete_group(session, group_id, confirm)


@router.post("/devices/{device_id}/assignments/{assignment_id}/remove")
def remove_device_assignment(
    device_id: uuid.UUID,
    assignment_id: str,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Unassign one policy from this device (W118).

    ⚠️ **The scope check is here, not only in the template.** A hidden button is
    not a control. This refuses anything that is not a device-scoped assignment
    pointing at *this* device, for the reason `_DEVICE_ACTIONS` is an allowlist:
    otherwise a hand-edited URL could delete a **group** assignment from here and
    silently unassign the policy across every device in that group.

    No confirmation step, deliberately — unlike disenroll two sections down.
    Re-assigning restores it and the device converges on the next check-in, so
    ceremony here would be friction without a payoff.
    """
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")

    try:
        parsed = uuid.UUID(assignment_id)
    except ValueError:
        # A profile section id, or junk. Neither names a row we may delete.
        return _redirect(
            f"/devices/{device_id}?error="
            + _quote("that policy does not come from a direct assignment")
        )

    assignment = session.get(Assignment, parsed)
    if assignment is None:
        return _redirect(
            f"/devices/{device_id}?error=" + _quote("that assignment no longer exists")
        )

    if assignment.device_id != device.id:
        return _redirect(
            f"/devices/{device_id}?error="
            + _quote(
                "that policy is inherited from a group or tag; "
                "change it there rather than on this device"
            )
        )

    name = assignment.policy.name if assignment.policy else "the policy"

    # ⚠️ Resolve the affected devices *before* the row is gone, then invalidate —
    # the same three steps the API's delete takes. A first version deleted the
    # row and committed, and the device went on serving a stale cached effective
    # policy: the row vanished from this table and nothing reached the tablet.
    # Caught by the test that checks the desired state changes rather than
    # checking the row disappeared.
    affected = eff.devices_targeted_by(session, assignment)
    session.delete(assignment)
    session.flush()
    eff.invalidate(session, affected)
    session.commit()
    return _redirect(f"/devices/{device_id}?unassigned=" + _quote(name))


@router.post("/devices/{device_id}/assignments/{assignment_ref}/rank")
def rerank_device_assignment(
    device_id: uuid.UUID,
    assignment_ref: str,
    rank: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Change the rank of a policy or profile assigned directly here (W383)."""
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")
    try:
        name = assignment_rank.rerank_for_device(session, device, assignment_ref, rank)
    except assignment_rank.RerankRefused as exc:
        session.rollback()
        return _redirect(f"/devices/{device_id}?error=" + _quote(str(exc)))
    return _redirect(f"/devices/{device_id}?reranked=" + _quote(name))


@router.post("/devices/{device_id}/breach")
def engage_breach_form(
    device_id: uuid.UUID,
    request: Request,
    confirm: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Put one device into breach mode (W193).

    ⚠️ **Typing the serial is the confirmation**, the same gate disenroll uses
    and for the same reason: this uninstalls the device's apps and empties the
    configured directories, and a dialog anyone can dismiss by reflex is not
    proportionate to that. Naming the device cannot be done by accident on the
    wrong row of a fleet table.

    ⚠️ **Refused when breach mode has never been configured.** A device
    breached against an empty profile loses every policy it had and receives
    nothing — no tracking, no lock note, no passcode — which is strictly worse
    than not breaching at all, and would look like it had worked.
    """
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")

    if confirm.strip() != device.serial_number:
        return _redirect(
            f"/devices/{device_id}?error="
            + _quote("type the serial number exactly to confirm breach mode")
        )

    if breach_service.profile(session) is None:
        return _redirect(
            f"/devices/{device_id}?error="
            + _quote(
                "breach mode has not been set up yet — configure it in "
                "Admin → Breach mode first, so you can see what it will do"
            )
        )

    breach_service.engage(
        session, device, by=None if identity.is_anonymous else identity.username
    )
    session.commit()
    audit.describe(request, "device.breach_engaged", f"Put {audit.device_label(device)} into breach mode",
                   target_type="device", target_id=device.id)
    return _redirect(f"/devices/{device_id}?breach=engaged")


@router.post("/devices/{device_id}/breach/clear")
def clear_breach_form(
    device_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Take a device back out of breach mode.

    ⚠️ **No serial to type, deliberately.** The gate belongs on the action that
    destroys something. This one restores the device's policies exactly as they
    were — nothing was ever unassigned — and making it hard would mean a
    misdirected breach stayed in force while somebody found the right row.

    It does not undo the damage, and the page says so where it is pressed.
    """
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")

    breach_service.clear(session, device)
    session.commit()
    audit.describe(request, "device.breach_cleared", f"Took {audit.device_label(device)} out of breach mode",
                   target_type="device", target_id=device.id)
    return _redirect(f"/devices/{device_id}?breach=cleared")


@router.post("/devices/{device_id}/disenroll")
def disenroll_device_form(
    device_id: uuid.UUID,
    request: Request,
    confirm: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Factory reset the device and forget it (W104).

    ⚠️ **Typing the serial is the confirmation.** This erases a tablet, and a
    dialog anyone can dismiss by reflex is not proportionate to that — the
    operator has to name the specific device they mean, which cannot be done by
    accident on the wrong row.

    The record is *not* removed here. It goes when the device acknowledges the
    reset, which is the only moment the server can know the instruction arrived.
    """
    from app.services import disenroll

    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")

    if confirm.strip() != device.serial_number:
        return _redirect(
            f"/devices/{device_id}?error="
            + _quote("type the serial number exactly to confirm the factory reset")
        )

    disenroll.request(session, device)
    session.commit()
    audit.describe(request, "device.disenrolled",
                   f"Disenrolled {audit.device_label(device)}: factory reset requested",
                   target_type="device", target_id=device.id)
    return _redirect(f"/devices/{device_id}?disenrolling=1")


@router.post("/devices/{device_id}/delete")
def delete_device_form(
    device_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Remove a device record permanently.

    Retirement is the normal answer; this exists for records that should never have
    existed — a failed enrolment that registered before erroring, or a test device.
    Refused unless the device is already retired, so removing a working tablet takes
    two deliberate acts rather than one misplaced click. W502: a record still
    waiting to enroll has no tablet behind it, so it may go at once.
    """
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")

    if device.enrollment_state not in (EnrollmentState.RETIRED, EnrollmentState.PENDING):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "retire the device before deleting it"
        )

    label = audit.device_label(device)
    revoke_device_certificates(session, device, reason="device deleted")
    session.delete(device)
    session.commit()
    audit.describe(request, "device.deleted", f"Deleted the record of {label}",
                   target_type="device", target_id=device_id)
    return _redirect("/fleet")


@router.get("/devices/{device_id}/logs/{bundle_id}", response_class=HTMLResponse)
def view_log(
    device_id: uuid.UUID,
    bundle_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> HTMLResponse:
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")

    bundle = log_service.get(session, bundle_id)
    # Checked against the device too, so a guessed id cannot read another
    # device's logs (the same rule as D34).
    if bundle is None or bundle.device_id != device_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "log bundle not found")

    return _render(
        request, "device_log.html", identity=identity, device=device, bundle=bundle
    )


@router.get("/devices/{device_id}/logs/{bundle_id}/download", response_class=PlainTextResponse)
def download_log(
    device_id: uuid.UUID,
    bundle_id: uuid.UUID,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> PlainTextResponse:
    """One collected log as a text file, exactly as the device sent it.

    Operator, 2026-10-10: "lets also add to the portal the ability to download
    the logs as a txt file." Same device check as `view_log`.
    """
    device = session.get(Device, device_id)
    bundle = log_service.get(session, bundle_id)
    if device is None or bundle is None or bundle.device_id != device_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "log bundle not found")
    return PlainTextResponse(
        bundle.content,
        headers={"Content-Disposition": f'attachment; filename="{_log_filename(device, bundle)}"'},
    )


@router.post("/devices/{device_id}/atak-prefs/extract")
def request_atak_prefs(
    request: Request,
    device_id: uuid.UUID,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """W433: ask the device's ATLAS plugin for ATAK's configuration as a .pref."""
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")
    try:
        extract = atak_pref_extracts.request(
            session, device, requested_by="anonymous" if identity.is_anonymous else identity.username,
        )
    except atak_pref_extracts.ExtractError as exc:
        session.rollback()
        return _redirect(f"/devices/{device_id}?error={_quote(str(exc))}#atlas-plugin")
    session.commit()
    audit.describe(request, "atak_pref.request",
                   f"Asked {audit.device_label(device)} for ATAK's preferences",
                   target_type="device", target_id=device.id)
    return _redirect(f"/devices/{device_id}?pref_extract={extract.id}#atlas-plugin")


@router.get("/devices/{device_id}/atak-prefs/{extract_id}/download")
def download_atak_prefs(
    request: Request,
    device_id: uuid.UUID,
    extract_id: uuid.UUID,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> Response:
    """The extract exactly as ATAK wrote it.

    ⚠️ It can hold a certificate password, so this read is recorded in the
    audit trail, which otherwise records only changes.
    """
    device = session.get(Device, device_id)
    extract = atak_pref_extracts.get(session, device_id, extract_id) if device else None
    if extract is None or extract.status != atak_pref_extracts.READY:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "extract not found")
    audit_trail.record_read(request, "atak_pref.download",
                            f"Downloaded {extract.file_name} from {audit.device_label(device)}",
                            target_type="device", target_id=str(device.id))
    return Response(
        extract.content, media_type="application/xml",
        headers={"Content-Disposition": f'attachment; filename="{extract.file_name}"',
                 "Cache-Control": "no-store"},
    )


@router.post("/devices/{device_id}/atak-prefs/{extract_id}/delete")
def delete_atak_prefs(
    request: Request,
    device_id: uuid.UUID,
    extract_id: uuid.UUID,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    device = session.get(Device, device_id)
    extract = atak_pref_extracts.get(session, device_id, extract_id) if device else None
    if extract is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "extract not found")
    what = extract.file_name or f"the {extract.status} request from {extract.requested_at:%Y-%m-%d %H:%M} UTC"
    atak_pref_extracts.delete(session, extract)
    session.commit()
    audit.describe(request, "atak_pref.delete", f"Deleted {what} from {audit.device_label(device)}",
                   target_type="device", target_id=device.id)
    return _redirect(f"/devices/{device_id}#atlas-plugin")


@router.get("/devices/{device_id}/atak-logs/{log_id}/download")
def download_atak_log(
    device_id: uuid.UUID,
    log_id: uuid.UUID,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
    store=Depends(get_atak_log_store),
) -> StreamingResponse:
    """One ATAK session log as a plain text file (W416).

    Decompressed on the way out, so it opens anywhere and can go straight to
    ATAK's developers. Same device check as the agent's own logs.
    """
    device = session.get(Device, device_id)
    row = atak_log_archive.get(session, device_id, log_id)
    if device is None or row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "ATAK log not found")
    return StreamingResponse(
        atak_log_archive.text_chunks(store, row),
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition":
                 f'attachment; filename="{atak_log_archive.download_name(device, row)}"'},
    )


def _log_filename(device: Device, bundle) -> str:
    """`<serial>-<UTC time>.txt`, with anything unsafe in a filename dropped."""
    import re

    who = re.sub(r"[^A-Za-z0-9._-]", "", device.serial_number or "") or "device"
    # A filename travels between people in different zones, so it says UTC
    # and marks it with the Z rather than following the display zone.
    when = bundle.collected_at.strftime("%Y%m%d-%H%M%SZ")  # utc-by-design: filename, marked Z
    return f"atlas-log-{who}-{when}.txt"


# --------------------------------------------------------------------------- #
# Policies
# --------------------------------------------------------------------------- #


# W492: policy configs to file. ⚠️ Before `/policies/{policy_id}`, which would
# otherwise take "export" as an id and answer 422.
@router.get("/policies/export")
def export_policy_configs(
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> Response:
    """Every live policy's settings, one .json each in a zip (W492)."""
    documents = policy_config_export.every_policy(session, build_info().version)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%MZ")  # utc-by-design: a filename
    # ⚠️ The file holds passwords, so this read is recorded (a GET is not by default).
    audit_trail.record_read(request, "policy.config_exported",
                            f"Exported {len(documents)} policy configs", target_type="policy")
    return Response(
        content=policy_config_export.zip_of(documents),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="atlas-policy-configs-{stamp}.zip"',
                 "Cache-Control": "no-store"},
    )


async def _policy_config_upload(request: Request) -> tuple[str, bytes, Any]:
    """The uploaded policy config file of a W492 import, and the form."""
    form = await request.form()
    upload = form.get("file")
    if upload is None or not hasattr(upload, "read"):
        raise policy_config_import.PolicyImportError("choose a .json or .zip policy config file")
    data = await upload.read(policy_config_import.MAX_FILE_BYTES + 1)
    return getattr(upload, "filename", "") or "", data, form


@router.post("/policies/import/preview")
async def preview_policy_import(
    request: Request,
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """W492: the policies a file holds, for the import modal's checklist. Writes nothing."""
    try:
        filename, data, _form = await _policy_config_upload(request)
        candidates = policy_config_import.read(filename, data)
    except policy_config_import.PolicyImportError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=422)
    return JSONResponse({"ok": True, "policies": [c.describe() for c in candidates]})


@router.post("/policies/import")
async def import_policy_configs(
    request: Request,
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """W492: import the chosen policies from the same file. Each one that fails
    is reported; the others are still created."""
    try:
        filename, data, form = await _policy_config_upload(request)
    except policy_config_import.PolicyImportError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=422)
    chosen = [int(v) for v in form.getlist("index") if str(v).isdigit()]

    def finish() -> JSONResponse:
        # W528b: the database work runs in a worker thread, never on the loop.
        try:
            if not chosen:
                raise policy_config_import.PolicyImportError("choose at least one policy to import")
            results = policy_config_import.import_chosen(
                session, storage, filename, data, chosen, created_by=identity.username)
        except policy_config_import.PolicyImportError as exc:
            session.rollback()
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=422)
        session.commit()
        made = [r for r in results if r.imported_as]
        if made:
            audit.describe(request, "policy.config_imported",
                           f"Imported {len(made)} policy configs: {', '.join(r.imported_as for r in made)}"[:500],
                           target_type="profile", target_id=made[0].profile_id)
        return JSONResponse({"ok": True, "results": [r.describe() for r in results]})

    return await run_in_threadpool(finish)


@router.get("/profiles/{profile_id}/export")
def export_policy_config(
    profile_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> Response:
    """One policy's settings as .json (W492). ⚠️ Passwords are included, so the
    read is recorded and the response is not cached."""
    profile = profile_service.get_profile(session, profile_id)
    if profile is None or profile_service.is_reserved(profile):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "profile not found")
    document = policy_config_export.for_profile(session, profile, build_info().version)
    audit_trail.record_read(request, "policy.config_exported",
                            f"Exported the policy config of {profile.name}",
                            target_type="profile", target_id=str(profile.id))
    return Response(
        content=policy_config_export.to_json(document),
        media_type=policy_config_export.MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{policy_config_export.filename(profile.name)}"',
                 "Cache-Control": "no-store"},
    )


@router.get("/policies", response_class=HTMLResponse)
def list_policies(
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
    scope: DeviceScope = Depends(get_device_scope),
) -> HTMLResponse:
    # W495 decision 2: a standard admin sees only policies and profiles whose
    # every target is theirs. Everything for a super admin.
    def tab(name: str) -> list[Policy]:
        return policy_scope.visible_policies(session, scope, policy_admin.list_tab(session, name))

    all_profiles = policy_scope.visible_profiles(
        session, scope, profile_service.list_profiles(session, include_archived=True))
    live = [p for p in all_profiles if p.archived_at is None]

    # For the archive-confirmation modal: which devices each live policy is on now.
    reaches: dict[str, list[str]] = {}
    for profile in live:
        device_ids = eff.devices_affected_by_profile(session, profile.id)
        devices = (
            session.scalars(select(Device).where(Device.id.in_(device_ids))).all()
            if device_ids
            else []
        )
        reaches[str(profile.id)] = sorted(d.name or d.serial_number for d in devices)

    device_policies = tab("device")
    rows = _policy_list_rows(live, device_policies)
    return _render(
        request,
        "policies.html",
        identity=identity,
        policy_rows=rows,
        # Only the categories some policy contains: a filter offering one that
        # matches nothing is a dead end (W346).
        policy_categories=sorted(
            {key: label for row in rows for key, label in row["categories"]}.items(),
            key=lambda kv: kv[1].casefold(),
        ),
        profiles=live,
        archived_profiles=[p for p in all_profiles if p.archived_at is not None],
        # Templates built in the creator (W359), beside the single-type ones.
        # B8: a standard admin sees the templates shared with them.
        profile_templates=policy_scope.usable_profile_templates(
            scope, profile_service.list_templates(session)),
        reaches=reaches,
        device_policies=device_policies,
        templates=policy_scope.usable_policy_templates(
            scope, policy_admin.list_tab(session, "templates")),
        archived=tab("archived"),
        file_names=_managed_file_names(session),
    )


def _policy_list_rows(profiles, standalone) -> list[dict[str, Any]]:
    """The Device policies list, one row per policy, with its categories (W346).

    Operator: *"on the policy list, i need to have sort and filter abilities for
    name and category"* -- meaning the settings categories each policy contains
    (Password, Kiosk, ATAK Data Packages, …).

    A policy built in the creator contains its sections' categories; an older
    single-type policy is in the category its type belongs to, so both kinds
    filter the same way. Categories are in the creator's own order, the order an
    operator meets them in.
    """
    order = {c.key: i for i, c in enumerate(creator_catalog.CATALOG)}

    def labelled(keys):
        unique = sorted(set(k for k in keys if k), key=lambda k: order.get(k, len(order)))
        return [(k, creator_catalog.get(k).label if creator_catalog.get(k) else k) for k in unique]

    rows: list[dict[str, Any]] = []
    for pr in profiles:
        rows.append({"kind": "profile", "item": pr, "href": f"/profiles/{pr.id}", "name": pr.name,
                     "categories": labelled(s.profile_section for s in pr.sections)})
    for p in standalone:
        category = creator_catalog.for_policy_type(p.policy_type)
        rows.append({"kind": "policy", "item": p, "href": f"/policies/{p.id}", "name": p.name,
                     "categories": [(category.key, category.label)] if category
                     else [(p.policy_type, p.policy_type)]})
    return rows


def _sections_of(profile) -> dict:
    """`{category key: section}` for a profile, or empty for the creator."""
    if profile is None:
        return {}
    return {section.profile_section: section for section in profile.sections}


def _category_warnings(
    session: Session | None,
    storage: ArtifactStorage | None,
    category,
    spec: dict,
    whole_spec: dict,
) -> list[str]:
    """Anything about this category the operator should know *before* publishing.

    ⚠️ **This is where an ATAK Config problem is allowed to be loud.** The same
    checks run again at check-in, inside the device's own request, where they can
    only degrade to "no ATAK configuration" — a device must not fail to check in
    because a policy is wrong. That makes the console the only place the operator
    ever finds out, so the warning has to actually appear here.
    """
    # W483: Knox on with no key: devices skip every setting in this category.
    if category.needs_oem and session is not None and knox_license.enabled(session)             and not knox_license.configured_key(session):
        return [knox_key_status.NO_KEY_DETAIL + ". Set the key in Admin › Samsung Knox."]
    if category.policy_type != "ATAK_CONFIG" or not spec:
        return []
    if session is None or storage is None:
        return []
    return atak_config.render(session, storage, whole_spec).warnings


def _catalog_view(
    profile=None,
    session: Session | None = None,
    storage: ArtifactStorage | None = None,
) -> list[dict[str, Any]]:
    """The creator/editor category rail (W12): each wired category with its
    sub-pages (one per ui_group), a per-sub-page 'has data' flag, and the
    section's current spec."""
    view: list[dict[str, Any]] = []
    # ⚠️ Every section, not just this one. Which ATAK build the settings are for
    # is settled by the policy's *own* required apps, so the ATAK Config category
    # cannot be judged without seeing App Management beside it.
    whole_spec = {
        creator_catalog.get(key).policy_type: section.latest_version.spec
        for key, section in _sections_of(profile).items()
        if creator_catalog.get(key) and section.latest_version
    }
    for category in creator_catalog.CATALOG:
        if category.reserved:
            continue  # breach mode is edited in Admin, never in a profile (W193)
        if category.needs_oem and not knox_license.enabled(session):
            # W489 (operator): Knox off shows the category greyed out, not
            # hidden, so an operator learns it exists and where to turn it on.
            # ⚠️ No pages, so nothing is rendered to post: the save loops still
            # leave it out, and a section saved while Knox was on is kept.
            view.append({"category": category, "locked": True, "warnings": [],
                         "pages": [], "section": None, "spec": {}, "has_data": False})
            continue
        section = (
            profile_service.section_for(profile, category.key) if profile else None
        )
        spec = (
            section.latest_version.spec
            if section and section.latest_version
            else {}
        )
        pages = (
            form_schema.sub_pages(category.policy_type) if category.wired else []
        )
        managed = (
            form_schema.managed_group_slugs(category.policy_type, spec)
            if category.wired
            else set()
        )
        view.append(
            {
                "category": category,
                "warnings": _category_warnings(
                    session, storage, category, spec, whole_spec
                ),
                # Order is the category's own declaration (D94), which is why
                # a stub can name the sub-page it follows: "Plugin behavior" sits
                # at the top of ATAK Config and "Geofencing" sits *below* Device
                # location tracking, both because that is how they were asked for.
                "pages": _ordered_sub_pages(category, pages, managed),
                "section": section,
                "spec": spec,
                "has_data": bool(spec),
            }
        )
    return view


def _duplicate_source(
    session: Session, raw_id: str | None, scope: DeviceScope
) -> PolicyProfile | Response | None:
    """The policy "Duplicate policy" copies (W410), or a redirect saying why not.

    W495: a standard admin may copy only a profile they may see. Copying carries
    the source's write-only secrets into the new one, so this is a read of them.
    Outside scope reads exactly like a missing policy.
    """
    if not raw_id:
        return None
    try:
        source = profile_service.get_profile(session, uuid.UUID(raw_id))
    except ValueError:
        source = None
    if source is None or not policy_scope.profile_within(session, scope, source.id):
        return _redirect(f"/policies/new?error={_quote('that policy no longer exists')}")
    try:
        profile_service.refuse_if_reserved(source)
    except profile_service.ProfileError as exc:
        return _redirect(f"/policies/new?error={_quote(str(exc))}")
    return source


def _with_kiosk_atak(
    catalog: list[dict[str, Any]], catalogs: dict[str, Any], companions: list[dict] | None = None
) -> dict[str, Any]:
    """The profile editor's catalogs, with ATAK and plugins inside the kiosk (W407).

    Only where one form holds both App Management and Kiosk: there the ATAK
    and plugin pickers can move into Kiosk > Multi app and ATAK's tile follows
    ATAK Core. A standalone kiosk policy keeps ATAK as an ordinary tile.

    ⚠️ Render only: the App Management spec is replaced in the view with
    `kiosk_atak.adopt`'s copy, never changed in place (it is the stored row's
    JSON), and is stored by the next save like anything else on the page.
    """
    rows = {row["category"].key: row for row in catalog}
    apps, kiosk = rows.get("app_management"), rows.get("kiosk")
    if apps is None or kiosk is None:
        return catalogs
    adopted = kiosk_atak.adopt(apps["spec"], kiosk["spec"])
    if adopted.catalog_spec != apps["spec"]:
        apps["spec"] = adopted.catalog_spec
        apps["has_data"] = True
    kinds = dict(catalogs["app_kinds"])
    # W540: a companion app stays an Other apps choice. Its own row (below
    # ATAK's) takes over only while its plugin is chosen in this form, and
    # `atlas.js` keeps it in one place or the other, never both. Hiding it
    # here left a companion whose plugin comes from another policy, or from
    # none, with no way onto the kiosk at all.
    kinds["tiles"] = [p for p in kinds["tiles"] if not atak_compat.is_atak(p.package_name)]
    # W409: a plugin's companion app is a tile the designer shows while the
    # plugin is chosen here. `on` is the saved state; `atlas.js` follows the
    # plugin rows from there.
    chosen = {
        entry.get("package_name")
        for entry in adopted.catalog_spec.get("atak_plugins") or []
        if isinstance(entry, dict)
    }
    kinds["kiosk_atak"] = {
        "core": adopted.catalog_spec.get("atak_core"),
        "tile": adopted.tile,
        "notice": adopted.notice,
        "companions": [
            {**c, "on": bool(chosen & set(c["plugins"]))} for c in companions or []
        ],
    }
    return {**catalogs, "app_kinds": kinds}


def _ordered_sub_pages(category, pages, managed: set[str]) -> list[dict]:
    """A category's sub-pages, stubs placed where the category says they go.

    A stub with no ``after`` leads, which is the long-standing behaviour and what
    ATAK Config wants. A stub naming a real sub-page follows it — that is how
    Geofencing sits below Device location tracking rather than above it (W106).

    ⚠️ A stub whose ``after`` names nothing on the page still appears, at the end.
    Silently dropping it would hide a sub-topic an operator was told to expect,
    and a misplaced entry is a far smaller problem than a missing one.
    """
    real = [{"page": p, "has_data": p.slug in managed, "stub": False} for p in pages]

    leading = [s for s in category.stub_pages if s.after is None]
    following: dict[str, list] = {}
    for stub in category.stub_pages:
        if stub.after is not None:
            following.setdefault(stub.after, []).append(stub)

    out = [{"page": s, "has_data": False, "stub": True} for s in leading]
    for entry in real:
        out.append(entry)
        for stub in following.pop(entry["page"].slug, []):
            out.append({"page": stub, "has_data": False, "stub": True})

    # Whatever named a sub-page that is not here, rather than vanishing.
    for orphans in following.values():
        out.extend({"page": s, "has_data": False, "stub": True} for s in orphans)
    return out


def _managed_file_names(session: Session) -> dict[str, str]:
    """id -> display name, so a spec summary shows the picture, not its uuid.

    Deliberately *not* filtered to the library: a wallpaper uploaded inside the
    policy editor (W46) is exactly the case this exists for, and hiding it here
    would put a uuid back on the screen it was written to keep it off.
    """
    return {
        str(managed.id): managed.name
        for managed in session.scalars(select(ManagedFile))
    }


def _form_catalogs(session: Session) -> dict[str, Any]:
    """Uploaded apps and files, for the policy form's list controls."""
    # ⚠️ ATLAS's own apps are never offered (W273): the agent arrives by
    # provisioning and the launcher with any multi-app kiosk. Filtered at the
    # source so every picker built from this -- required apps, kiosk, app
    # configuration, ATAK, plugins, pinned builds -- inherits it.
    # W403: by app name, the text each option shows first (operator: "the
    # dropdown menu should be sorted by app name, not package name"), for
    # required apps and plugins and so for every picker built from this.
    packages = [
        p
        for p in package_service.by_app_name(session.scalars(select(AppPackage)))
        if not reserved_packages.is_reserved(p.package_name)
    ]
    # ⚠️ Partitioned here, not in Jinja (W141). "Is a plugin" is a query — any
    # build declaring a `plugin-api`, or one imported from TAK.gov — and a
    # template that tried to work it out per row would ask the database inside a
    # loop and still get provenance wrong.
    plugin_names = atak_compat.plugin_packages(session)
    return {
        "app_packages": packages,
        # One threaded parameter rather than three: these travel together
        # through `policy_subform` -> `_control` -> `_live_control`, and every
        # extra positional argument is another hop to forget.
        "app_kinds": {
            # Required apps picks from these: ATAK and its plugins have their own
            # section, and offering them here is what the refusals prevent.
            "plain": [
                p for p in packages
                if not atak_compat.is_atak(p.package_name)
                and p.package_name not in plugin_names
            ],
            "atak": [p for p in packages if atak_compat.is_atak(p.package_name)],
            "plugins": [p for p in packages if p.package_name in plugin_names],
            # App configurations picks from these (W348): everything but the
            # plugins, whose settings live in ATAK Core and Plugins' own plugin
            # preferences. Operator: "app configurations - exclude plugins".
            "configurable": [p for p in packages if p.package_name not in plugin_names],
            # W407: what a multi-app kiosk may place as a tile. A plugin runs
            # inside ATAK and has no tile on the device.
            "tiles": [p for p in packages if p.package_name not in plugin_names],
        },
        # The shelves an APP_CATALOG policy may hand out (W140).
        "storefronts": storefront_service.list_all(session),
        # Library only: a policy-editor upload must not show up in the FILES
        # picker as something to deploy to a device (W46).
        "managed_files": list(
            session.scalars(
                select(ManagedFile).where(ManagedFile.in_library).order_by(ManagedFile.name)
            )
        ),
        "file_names": _managed_file_names(session),
        # The geofence picker's map source, resolved the same way every other map
        # on the console resolves it, so one setting governs all of them (W109).
        "geofence_tiles": json.dumps(location_service.tile_config(session)),
    }


def _app_group_hints(session: Session) -> list[dict[str, Any]]:
    """App groups as plain data for the App Management section's "insert" helper.

    ⚠️ Only the members a group may hold (W317). A group made before the split
    can still carry ATAK or the other kind until the operator saves it, and
    inserting those would fill a section with what it refuses.
    """
    library = app_group_service.Library.of(session)
    return [
        {
            "name": g.name,
            "kind": g.kind,
            "packages": [
                p.package_name for p in g.packages
                if not library.why_not(p.package_name, g.kind)
            ],
        }
        for g in app_group_service.list_groups(session)
    ]


@router.get("/policies/new", response_class=HTMLResponse, response_model=None)
def new_policy_page(
    request: Request,
    # W410: "Duplicate policy" opens this page filled from a saved policy.
    from_: str | None = Query(default=None, alias="from"),
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
    scope: DeviceScope = Depends(get_device_scope),
) -> Response:
    """The guided profile creator: pick categories, fill the wired ones (DW5).

    W410: with `?from=<policy id>`, pre-filled from that policy's **saved**
    sections and named "Copy of <name>". Nothing is created until Create
    policy, and nothing of the source's targets or deployment state comes
    along: the copy is a new policy. Write-only secrets are not rendered (as
    on any edit); the form names the source so the create can carry them.
    """
    source = _duplicate_source(session, from_, scope)
    if isinstance(source, Response):
        return source
    return _render(
        request,
        "profile_editor.html",
        identity=identity,
        mode="new",
        profile=None,
        duplicate=source,
        catalog=(catalog := _catalog_view(source, session=session, storage=storage)),
        app_groups=_app_group_hints(session),
        **_with_kiosk_atak(catalog, _form_catalogs(session), plugin_companions.tile_companions(session)),
    )


@router.get("/policies/app-activities")
def app_activities(
    package: str,
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """Activities the app declares, for the kiosk activity picker (W62).

    Read from the APK on demand and memoised by the version, like the
    managed-config scan. The names are facts about the build, so an operator
    picks from what is actually there instead of typing a class from memory.
    """
    key = ("activities", package)
    cached = _APP_CONFIG_SCANS.get(key)
    if cached is None:
        cached = package_service.declared_activities(session, storage, package)
        _APP_CONFIG_SCANS[key] = cached
        if len(_APP_CONFIG_SCANS) > _APP_CONFIG_SCAN_LIMIT:
            _APP_CONFIG_SCANS.popitem(last=False)
    else:
        _APP_CONFIG_SCANS.move_to_end(key)

    return JSONResponse({"package_name": package, "activities": cached})


def _pref_schema_payload(schema, package_name: str, warnings: list[str]) -> dict:
    """One scanned APK's settings, in the shape the editor's table reads."""
    return {
        "package_name": package_name,
        "preference_group": schema.preference_group if schema else None,
        "sections": [
            {
                "title": section.title,
                "fields": [
                    {
                        "key": f.key,
                        "label": f.label,
                        "summary": f.summary,
                        "control": f.control,
                        "default": f.default,
                        # The app's own option list, when it resolved. Empty means
                        # free text — an empty dropdown offers nothing at all.
                        "options": [{"label": o.label, "value": o.value} for o in f.options],
                    }
                    for f in section.fields
                ],
            }
            for screen in (schema.screens if schema else ())
            for section in screen.sections
        ],
        "warnings": warnings,
    }


def _settings_app(session: Session, package: str | None) -> tuple[AppPackage | None, str]:
    """The app whose declared settings are meant: the named one, else the
    library's one ATAK build. Without it, why not, in words for the page."""
    if package is not None:
        found = session.scalar(select(AppPackage).where(AppPackage.package_name == package))
        return (found, "") if found is not None else (None, f"{package} is not an uploaded app")
    candidates = atak_config.atak_packages(session)
    if not candidates:
        return None, ("No ATAK build is in the app library, so there are no settings to show. "
                      "Upload one from the Apps section.")
    if len(candidates) > 1:
        names = ", ".join(p.package_name for p in candidates)
        return None, (f"The library holds more than one ATAK build ({names}). Add the one this "
                      f"policy targets to its required apps, so its settings can be read.")
    return candidates[0], ""


@router.post("/policies/atak-pref/import")
def import_atak_pref(
    request: Request,
    file: UploadFile = File(...),
    package: str = Form(default=""),
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """W428: read a `.pref` for the editor's import table. Changes nothing.

    Every entry comes back judged (`atak_pref_import`): ATAK settings to tick,
    problem entries stripped with the reason, and the rest listed as not
    importable. The editor fills the fields from the ticked ones; the policy
    changes only when it is saved.
    """
    found, problem = _settings_app(session, package.strip() or None)
    if found is None:
        return JSONResponse({"error": problem}, status_code=422)
    schema = atak_config.schema_for(session, storage, found)
    if schema is None or not schema.declares_any:
        return JSONResponse({"error": f"{found.package_name} has no settings to import into."}, status_code=422)
    data = file.file.read(atak_pref_import.MAX_IMPORT_BYTES + 1)
    try:
        entries = atak_pref_import.read(data, schema)
    except atak_pref_import.ImportError_ as exc:
        return JSONResponse({"error": f"{file.filename or 'That file'} can't be imported: {exc}."}, status_code=422)
    counts = atak_pref_import.summary(entries)
    audit.describe(request, "atak_pref.read",
                   f"Read {file.filename or 'a .pref'} for import: {counts['setting']} settings, "
                   f"{counts['stripped']} problem entries stripped")
    return JSONResponse({
        "package": found.package_name,
        "group": schema.preference_group,
        "counts": counts,
        "entries": [e.as_json() for e in entries],
    })


@router.post("/policies/atak-pref/toolbars")
def import_atak_toolbars(
    request: Request,
    file: UploadFile = File(...),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """W430: the custom toolbars in a `.pref`, by name. Changes nothing.

    Each comes back with its members, whether it is ATAK's built-in Default,
    and the plugins its tools belong to (with the library's name for each, so
    the editor can say which one a toolbar needs).
    """
    data = file.file.read(atak_pref_import.MAX_IMPORT_BYTES + 1)
    try:
        found, selected, layout = atak_toolbars.read(data)
    except atak_pref_import.ImportError_ as exc:
        return JSONResponse({"error": f"{file.filename or 'That file'} can't be imported: {exc}."}, status_code=422)
    packages = sorted({p for t in found for p in t.plugins})
    labels = {
        p.package_name: p.label or p.package_name
        for p in session.scalars(select(AppPackage).where(AppPackage.package_name.in_(packages)))
    } if packages else {}
    audit.describe(request, "atak_pref.toolbars_read",
                   f"Read {file.filename or 'a .pref'} for its toolbars: {len(found)} found")
    return JSONResponse({
        "toolbars": [t.as_json() for t in found],
        "selected": selected,
        "layout": layout,
        "plugin_labels": {p: labels.get(p) for p in packages},
    })


@router.get("/policies/pref-schema")
def pref_schema(
    package: str | None = None,
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """The settings an ATAK build — or one of its plugins — declares (W90).

    One endpoint for both tables. With no `package` it answers for the ATAK build
    in the library, which is the core-settings case; with one it answers for that
    plugin. The two differ only in which APK is scanned, and giving them separate
    routes would mean two copies of the same shaping code drifting apart.

    ⚠️ **Warnings are part of the answer, not an error.** "No ATAK build is
    uploaded" and "this plugin declares nothing" are both ordinary states an
    operator needs to read on the page — returning 404 for them would put the
    explanation in a console nobody has open.
    """
    found, problem = _settings_app(session, package)
    if found is None:
        if package is not None:
            return JSONResponse({"error": problem}, status_code=404)
        return JSONResponse(_pref_schema_payload(None, "", [problem]))

    schema = atak_config.schema_for(session, storage, found)
    warnings: list[str] = []
    if schema is None:
        warnings.append(
            f"{found.package_name} has no published build to read settings from."
        )
    elif not schema.declares_any:
        warnings.append(
            f"{found.package_name} declares no settings in its resources. Only "
            f"what an app puts in res/xml can be read — settings it writes from "
            f"code, or keeps in its own store, are invisible here."
        )

    return JSONResponse(_pref_schema_payload(schema, found.package_name, warnings))


@router.get("/policies/app-config-schema")
def app_config_schema(
    package: str,
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """The keys an app declares, for the editor's Add-configuration frame (W49)."""
    found = session.scalar(select(AppPackage).where(AppPackage.package_name == package))
    if found is None:
        return JSONResponse({"error": f"{package} is not an uploaded app"}, status_code=404)

    declared = _declared_app_config(session, storage, found)
    if declared is None or not declared.declares_any:
        return JSONResponse(
            {
                "package_name": package,
                "keys": [],
                # Said plainly: an app with no declared schema is not a failure of
                # this console, and the operator should not go hunting for one.
                "note": "this build declares no managed configuration",
            }
        )

    def describe(k) -> dict:
        return {
            "key": k.key,
            "label": k.label,
            "description": k.description,
            "control": k.control,
            "default": k.default,
            "unsupported_reason": k.unsupported_reason,
            # The app's own option list, when it could be resolved (W54).
            # Empty means "free text" — the editor must not render an
            # empty dropdown, which would offer nothing at all.
            "options": [{"label": o.label, "value": o.value} for o in k.options],
            # A bundle's own settings (W357), shown as a group and saved as
            # one JSON object under the bundle's key.
            # For a list (W571), the settings of one entry and its name.
            "children": [describe(c) for c in k.children],
            "entry_label": k.entry_label,
            # W392: a text setting that takes an uploaded file, and the
            # setting holding that file's password (checked at upload).
            "upload": k.control == "str" and app_config_files.is_file_key(k.key),
            "password_key": app_config_files.password_key(k.key) if app_config_files.is_file_key(k.key) else None,
        }

    body = {"package_name": package, "keys": [describe(k) for k in declared.keys]}
    # W551: ready-made settings for the Remote Assist app (keys its build declares).
    suggested = remote_assist_service.suggested_config(package, {k.key for k in declared.keys})
    if suggested:
        body["suggested"] = suggested
        body["suggested_note"] = (
            "Filled in for Remote Assist: the device registers to this ATLAS's Remote Assist, "
            "and ATLAS keeps the address and token up to date.")
    return JSONResponse(body)


@router.get("/policies/reported-fonts")
def reported_fonts(
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """W465 K2b: the fonts devices reported, for the SYSTEM_CONFIG font picker."""
    return JSONResponse({"fonts": system_report.reported_fonts(session)})


@router.get("/policies/device-variables")
def device_variables_catalogue(
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """W370: the variables the configuration editor's picker offers."""
    return JSONResponse({"variables": device_variables.catalogue(session)})


@router.get("/policies/new/single", response_class=HTMLResponse)
def new_single_policy_page(
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> HTMLResponse:
    """Advanced: a lone single-concern policy, outside any profile."""
    # ⚠️ Reserved categories excluded. A standalone BREACH policy could be
    # assigned to a group like any other, and would empty those directories on
    # every device in it with no breach engaged (W193).
    wired = creator_catalog.wired_categories(include_oem=knox_license.enabled(session))
    return _render(
        request,
        "policy_new.html",
        identity=identity,
        wired_types=[
            {
                "policy_type": c.policy_type,
                "label": c.label,
                "pages": form_schema.sub_pages(c.policy_type),
            }
            for c in wired
        ],
        app_groups=_app_group_hints(session),
        **_form_catalogs(session),
    )


def _section_spec(category: creator_catalog.Category, form) -> dict[str, Any]:
    """A section's submitted spec, or {} when it says nothing once its rules run.

    ⚠️ **Judged after validation, not on the raw form.** The Kiosk section always
    renders the ATLAS console tile, even on a policy nobody pointed at Kiosk, and
    the tile submits its package. `KioskSpec` already discards a console-only
    list as "nothing chosen", but the raw form is non-empty, so every policy
    saved from the editor gained an empty Kiosk category. Operator, 2026-10-05:
    "why is it that when i build a policy for something like atak or password,
    it adds the category of kiosk to it". The same holds for any section whose
    rules can reduce what the form sent to nothing.

    An invalid section is returned as parsed, so the save reports its error
    rather than silently dropping it.
    """
    parsed = form_parse.parse_form(category.policy_type, form)
    if not parsed:
        return {}
    try:
        validated = registry.validate_spec(category.policy_type, parsed)
    except PolicyTypeError:
        return parsed
    return parsed if validated else {}


@router.post("/profiles")
def create_profile_form(
    request: Request,
    # ⚠️ `""`, not `...` (W363): a missing name must reach the same friendly
    # "needs a name" as a blank one, not FastAPI's raw 422.
    name: str = Form(default=""),
    description: str = Form(default=""),
    state: str = Form(default=deployment.LIVE),
    effective_at: str = Form(default=""),
    # W359: "Save as template" submits the same form with this set.
    as_template: bool = Form(default=False),
    # W410: the policy this one duplicates, for its write-only secrets.
    duplicate_of: str = Form(default=""),
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
    scope: DeviceScope = Depends(get_device_scope),
    gate: Gate = Depends(get_gate),
) -> Response:
    if as_template:
        gate.require(permissions.Permission.SUPER)  # W495 B7: templates are the super admin's.
    form = _sync_form(request)
    source = _duplicate_source(session, duplicate_of, scope)
    # A source that has gone or is reserved carries nothing; the copy is
    # still created from what the page posted.
    source_specs = profile_service.section_specs(source) if isinstance(source, PolicyProfile) else {}
    sections: dict[str, dict] = {}
    for category in creator_catalog.wired_categories(include_oem=knox_license.enabled(session)):
        parsed = _section_spec(category, form)
        if parsed and category.key in source_specs:
            # The page never rendered the source's TAK Server passwords, so a
            # duplicate posts them blank; fill them as an edit would (W365).
            parsed = policy_secrets.carry_forward(
                category.policy_type, parsed, source_specs[category.key]
            )
        if parsed:
            sections[category.key] = parsed

    try:
        profile = profile_service.create_profile(
            session,
            name=name,
            description=description or None,
            sections=sections,
            created_by=None if identity.is_anonymous else identity.username,
            is_template=as_template,
            storage=storage,
        )
        session.commit()
    except profile_service.ProfileError as exc:
        session.rollback()
        return _editor_outcome(
            request, redirect=f"/policies/new?error={_quote(str(exc))}", error=str(exc),
        )
    except Exception:
        session.rollback()
        taken = f"a profile named {name.strip()!r} already exists"
        return _editor_outcome(
            request, redirect=f"/policies/new?error={_quote(taken)}", error=taken,
        )

    kind = "template" if as_template else "policy"
    audit.describe(
        request, f"{kind}.created",
        f"Created {kind} '{profile.name}': "
        + audit_diff.sections_summary({}, audit_diff.sections_of(profile), _section_label),
        target_type="policy", target_id=profile.id,
    )
    if as_template:
        # A template is never deployed, so a deployment choice made on the
        # form does not apply to it.
        return _editor_outcome(request, redirect=f"/profiles/{profile.id}?template=saved")

    message = _hold_if_asked(session, profile, state, effective_at)
    if message:
        session.commit()
        return _editor_outcome(
            request, redirect=f"/profiles/{profile.id}?deployment={_quote(message)}",
        )
    return _editor_outcome(request, redirect=f"/profiles/{profile.id}")


@router.get("/profiles/{profile_id}", response_class=HTMLResponse, response_model=None)
def profile_detail(
    profile_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
    scope: DeviceScope = Depends(get_device_scope),
) -> HTMLResponse | RedirectResponse:
    profile = profile_service.get_profile(session, profile_id)
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "profile not found")
    if profile_service.is_reserved(profile):
        # ⚠️ Sent to the one page that can edit it, rather than rendered
        # half-usable here. This editor offers "Assign to devices" and an editor
        # for every section — and for the breach profile the assignment is
        # refused and the app blocklist is generated, so most of what it offered
        # would either error on submit or be silently overwritten (W193).
        return _redirect("/admin#tab-breach")

    pas = list(
        session.scalars(
            select(ProfileAssignment).where(ProfileAssignment.profile_id == profile.id)
        )
    )
    assigned = {
        "device": {a.device_id for a in pas if a.scope is AssignmentScope.DEVICE},
        "group": {a.group_id for a in pas if a.scope is AssignmentScope.GROUP},
    }
    section_specs = [s.latest_version.spec for s in profile.sections if s.latest_version]
    reached = list(session.scalars(
        select(Device).where(Device.id.in_(eff.devices_affected_by_profile(session, profile.id)))
    ))
    return _render(
        request,
        "profile_editor.html",
        identity=identity,
        mode="edit",
        profile=profile,
        # W373: builds its sections pin that some of its devices cannot install.
        build_misfits=build_compat.misfits(session, section_specs, reached),
        # W519: pins that give some of its devices another model's parts.
        pin_findings=pin_check.findings(session, section_specs, reached),
        # W374: built-in kiosk tiles some of its devices reported not having.
        builtin_lacking=builtin_apps.lacking(section_specs, reached),
        catalog=(catalog := _catalog_view(profile, session=session, storage=storage)),
        app_groups=_app_group_hints(session),
        **_with_kiosk_atak(catalog, _form_catalogs(session), plugin_companions.tile_companions(session)),
        # W427: the devices it is assigned to first, then the rest.
        # W495: only the admin's own devices and groups.
        devices=_assigned_first(scope.devices(session.scalars(select(Device).order_by(Device.serial_number))),
                                assigned["device"]),
        groups=scope.groups(session.scalars(select(DeviceGroup).order_by(DeviceGroup.name))),
        assigned=assigned,
        current_rank=pas[0].rank if pas else 0,
        # B8: the standard admins this template is shared with.
        shared_with=admin_scopes.shared_with(session, profile_id=profile.id) if profile.is_template else [],
    )


@router.post("/profiles/{profile_id}/targets")
def set_profile_targets_form(
    profile_id: uuid.UUID,
    request: Request,
    rank: int = Form(default=0),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
    scope: DeviceScope = Depends(get_device_scope),
) -> RedirectResponse:
    """Bulk assignment (F2): one profile, many targets, replace semantics."""
    profile = profile_service.get_profile(session, profile_id)
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "profile not found")
    try:
        profile_service.refuse_assignment(profile)
    except profile_service.ProfileError as exc:
        return _redirect(f"/profiles/{profile_id}?error={_quote(str(exc))}")

    form = _sync_form(request)
    selected = {
        AssignmentScope.DEVICE: _uuids(form.getlist("device_ids")),
        AssignmentScope.GROUP: _uuids(form.getlist("group_ids")),
    }
    # W495 decision 2: a standard admin's profile reaches only their devices.
    if not policy_scope.requested_within(
        scope, selected[AssignmentScope.DEVICE], selected[AssignmentScope.GROUP]
    ):
        return _redirect(f"/profiles/{profile_id}?error={_quote(_OUT_OF_SCOPE)}")
    existing = {
        (a.scope, a.device_id or a.group_id or a.tag_id): a
        for a in session.scalars(
            select(ProfileAssignment).where(ProfileAssignment.profile_id == profile.id)
        )
    }
    requested = {(scope, t) for scope, ids in selected.items() for t in ids}
    affected: set[uuid.UUID] = set()

    for key, assignment in existing.items():
        if key not in requested:
            affected |= eff.devices_targeted_by_profile_assignment(session, assignment)
            session.delete(assignment)

    column = {
        AssignmentScope.DEVICE: "device_id",
        AssignmentScope.GROUP: "group_id",
    }
    for scope, target_id in requested:
        if (scope, target_id) in existing:
            existing[(scope, target_id)].rank = rank
            affected |= eff.devices_targeted_by_profile_assignment(
                session, existing[(scope, target_id)]
            )
            continue
        assignment = ProfileAssignment(
            profile_id=profile.id, scope=scope, rank=rank, **{column[scope]: target_id}
        )
        session.add(assignment)
        session.flush()
        affected |= eff.devices_targeted_by_profile_assignment(session, assignment)

    session.flush()
    eff.invalidate(session, affected)
    session.commit()
    return _redirect(f"/profiles/{profile_id}?assigned={len(requested)}")


@router.post("/profiles/{profile_id}")
def save_profile_form(
    profile_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> Response:
    """One save for the whole composite editor (W21): every wired category is on
    the page, so parse them all — upsert the ones with data, drop the ones the
    operator emptied — in a single transaction."""
    profile = profile_service.get_profile(session, profile_id)
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "profile not found")

    form = _sync_form(request)
    who = None if identity.is_anonymous else identity.username
    before = audit_diff.sections_of(profile)
    try:
        # ⚠️ Every upsert first, then every removal — not category by category.
        # Catalog order puts Password before Tracking and fencing, so a single
        # save that both clears the Password section *and* releases the geofence
        # that needed it would delete the section while the fence still demanded
        # one, and refuse a change whose end state is perfectly legal. Writing
        # what is kept before deleting what is not makes the check see the state
        # the operator is actually asking for.
        parsed_by_category = {
            category: _section_spec(category, form)
            for category in creator_catalog.wired_categories(include_oem=knox_license.enabled(session))
        }
        for category, parsed in parsed_by_category.items():
            if parsed:
                profile_service.upsert_section(
                    session, profile, category.key, parsed, published_by=who, storage=storage
                )
        for category, parsed in parsed_by_category.items():
            if not parsed:
                profile_service.remove_section(session, profile, category.key)
        eff.invalidate_for_profile(session, profile.id)
        session.commit()
    except profile_service.ProfileError as exc:
        session.rollback()
        return _editor_outcome(
            request, redirect=f"/profiles/{profile_id}?error={_quote(str(exc))}", error=str(exc),
        )
    session.expire_all()  # the new versions, not the ones loaded before the save
    audit.describe(
        request, "policy.published",
        f"Saved '{profile.name}': "
        + audit_diff.sections_summary(before, audit_diff.sections_of(profile), _section_label),
        target_type="policy", target_id=profile.id,
    )
    return _editor_outcome(request, redirect=f"/profiles/{profile_id}?saved=policy")


@router.post("/profiles/{profile_id}/sections/{category_key}")
def upsert_section_form(
    profile_id: uuid.UUID,
    category_key: str,
    request: Request,
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    profile = profile_service.get_profile(session, profile_id)
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "profile not found")
    category = creator_catalog.get(category_key)
    if category is None or not category.wired:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown or unwired category")

    parsed = _section_spec(category, _sync_form(request))
    before = audit_diff.sections_of(profile)
    try:
        if parsed:
            profile_service.upsert_section(
                session,
                profile,
                category_key,
                parsed,
                published_by=None if identity.is_anonymous else identity.username,
                storage=storage,
            )
        else:
            # An emptied form means "this policy no longer manages this category".
            profile_service.remove_section(session, profile, category_key)
        session.commit()
    except profile_service.ProfileError as exc:
        return _redirect(f"/profiles/{profile_id}?error={_quote(str(exc))}#cat-{category_key}")
    session.expire_all()  # the new versions, not the ones loaded before the save
    audit.describe(
        request, "policy.published",
        f"Saved '{profile.name}': "
        + audit_diff.sections_summary(before, audit_diff.sections_of(profile), _section_label),
        target_type="policy", target_id=profile.id,
    )
    return _redirect(f"/profiles/{profile_id}?saved={category_key}#cat-{category_key}")


@router.post("/profiles/{profile_id}/sections/{category_key}/remove")
def remove_section_form(
    profile_id: uuid.UUID,
    category_key: str,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    profile = profile_service.get_profile(session, profile_id)
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "profile not found")
    try:
        profile_service.remove_section(session, profile, category_key)
        session.commit()
    except profile_service.ProfileError as exc:
        # ⚠️ This is the button an operator uses to delete the Password tab, and
        # it is the one path that did not report a refusal — it would have 500'd
        # on the very check that exists to protect a geofence lock.
        session.rollback()
        return _redirect(f"/profiles/{profile_id}?error={_quote(str(exc))}#cat-{category_key}")
    audit.describe(request, "policy.section_removed",
                   f"Removed {_section_label(category_key)} from '{profile.name}'",
                   target_type="policy", target_id=profile.id)
    return _redirect(f"/profiles/{profile_id}#cat-{category_key}")


@router.post("/profiles/{profile_id}/rename")
def rename_profile_form(
    profile_id: uuid.UUID,
    name: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Rename a policy profile and its sections (W288)."""
    profile = profile_service.get_profile(session, profile_id)
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "profile not found")
    back = f"/profiles/{profile_id}"
    try:
        changed = profile_service.rename(session, profile, name)
    except profile_service.ProfileError as exc:
        session.rollback()
        return _redirect(f"{back}?error={_quote(str(exc))}")
    if not changed:
        return _redirect(back)
    # The name is copied into each reached device's cached effective policy
    # (its "via ..." labels); stale, so the next read carries the new one.
    eff.invalidate_for_profile(session, profile.id)
    session.commit()
    return _redirect(f"{back}?renamed=1")


@router.post("/policies/{policy_id}/rename")
def rename_policy_form(
    policy_id: uuid.UUID,
    name: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Rename a standalone policy or template (W288)."""
    policy = session.get(Policy, policy_id)
    if policy is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "policy not found")
    back = f"/policies/{policy_id}"
    try:
        changed = policy_admin.rename(session, policy, name)
    except policy_admin.PolicyAdminError as exc:
        session.rollback()
        return _redirect(f"{back}?error={_quote(str(exc))}")
    if not changed:
        return _redirect(back)
    eff.invalidate(session, eff.devices_affected_by_policy(session, policy.id))
    session.commit()
    return _redirect(f"{back}?renamed=1")


@router.post("/profiles/{profile_id}/archive")
def archive_profile_form(
    profile_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    profile = profile_service.get_profile(session, profile_id)
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "profile not found")
    profile_service.archive(session, profile)
    session.commit()
    audit.describe(request, "policy.archived", f"Archived '{profile.name}'",
                   target_type="policy", target_id=profile.id)
    return _redirect("/policies#tab-archived")


@router.post("/profiles/{profile_id}/restore")
def restore_profile_form(
    profile_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    profile = profile_service.get_profile(session, profile_id)
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "profile not found")
    profile_service.restore(session, profile)
    session.commit()
    audit.describe(request, "policy.restored", f"Restored '{profile.name}' from the archive",
                   target_type="policy", target_id=profile.id)
    return _redirect(f"/profiles/{profile_id}")


@router.post("/profiles/{profile_id}/delete")
def delete_profile_form(
    profile_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Destroy an archived policy permanently. Refused unless it is archived."""
    profile = profile_service.get_profile(session, profile_id)
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "profile not found")
    name = profile.name
    try:
        profile_service.delete(session, profile)
    except profile_service.ProfileError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    session.commit()
    audit.describe(request, "policy.deleted", f"Deleted '{name}' permanently",
                   target_type="policy", target_id=profile_id)
    return _redirect("/policies#tab-archived")


@router.post("/policies")
def create_policy(
    request: Request,
    name: str = Form(...),
    policy_type: str = Form(...),
    description: str = Form(default=""),
    is_template: bool = Form(default=False),
    state: str = Form(default=deployment.LIVE),
    effective_at: str = Form(default=""),
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
    gate: Gate = Depends(get_gate),
) -> RedirectResponse:
    if is_template:
        gate.require(permissions.Permission.SUPER)  # W495 B7: templates are the super admin's.
    try:
        parsed = form_parse.parse_form(policy_type, _sync_form(request))
        validated = registry.validate_spec(policy_type, parsed)
    except PolicyTypeError as exc:
        return _redirect(f"/policies/new/single?error={_quote(str(exc))}")

    # Needs the library, so it cannot live on the spec with its ATAK-by-name
    # sibling (W141).
    misplaced = atak_compat.misplaced_plugins(session, validated)
    if misplaced:
        return _redirect(
            f"/policies/new/single?error={_quote(atak_compat.refusal_for(misplaced))}"
        )
    plugin_tiles = atak_compat.plugin_tiles(session, validated)
    if plugin_tiles:
        return _redirect(
            f"/policies/new/single?error={_quote(atak_compat.tile_refusal_for(plugin_tiles))}"
        )
    # W370: a device variable naming a missing attribute, or in a non-text setting.
    bad_variables = device_variables.save_problems(session, policy_type, validated, storage)
    if bad_variables:
        return _redirect(
            f"/policies/new/single?error={_quote(device_variables.refusal(bad_variables))}"
        )
    refused = app_config_bundles.list_refusal(session, policy_type, validated, storage)
    if refused:
        return _redirect(f"/policies/new/single?error={_quote(refused)}")
    try:
        validated = app_config_secrets.seal_spec(session, policy_type, validated, storage)
    except app_config_secrets.SecretError as exc:
        return _redirect(f"/policies/new/single?error={_quote(str(exc))}")

    policy = Policy(
        name=name,
        policy_type=policy_type,
        description=description or None,
        is_template=is_template,
    )
    policy.versions.append(
        PolicyVersion(
            version=1,
            spec=validated,
            published_by=None if identity.is_anonymous else identity.username,
        )
    )
    session.add(policy)
    try:
        session.commit()
    except Exception:
        session.rollback()
        return _redirect(
            f"/policies/new?error={_quote(f'a policy named {name!r} already exists')}"
        )

    # ⚠️ After the commit that creates it, not before: `hold` invalidates and
    # wakes, and a policy that does not exist yet has no assignments to wake
    # anyone over. It has none at this point either — targets are added on the
    # detail page — which is exactly why asking now is free.
    kind = "template" if is_template else "policy"
    audit.describe(request, f"{kind}.created",
                   f"Created {kind} '{policy.name}' ({policy_type}): {audit_diff.summarize(None, validated)}",
                   target_type="policy", target_id=policy.id)
    message = _hold_if_asked(session, policy, state, effective_at)
    if message:
        session.commit()
        return _redirect(f"/policies/{policy.id}?deployment={_quote(message)}")
    return _redirect(f"/policies/{policy.id}")


@router.post("/policies/{policy_id}/archive")
def archive_policy_form(
    policy_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    try:
        policy_admin.archive(session, policy_id)
    except policy_admin.PolicyAdminError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    session.commit()
    _describe_policy(request, session, policy_id, "policy.archived", "Archived '{}'")
    return _redirect("/policies#tab-archived")


@router.post("/policies/{policy_id}/restore")
def restore_policy_form(
    policy_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    try:
        policy_admin.restore(session, policy_id)
    except policy_admin.PolicyAdminError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    session.commit()
    _describe_policy(request, session, policy_id, "policy.restored", "Restored '{}' from the archive")
    return _redirect(f"/policies/{policy_id}")


def _describe_policy(request: Request, session: Session, policy_id: uuid.UUID,
                     action: str, words: str, name: str | None = None) -> None:
    """For the routes that hand a policy service only its id."""
    if name is None:
        policy = session.get(Policy, policy_id)
        name = policy.name if policy else str(policy_id)
    audit.describe(request, action, words.format(name), target_type="policy", target_id=policy_id)


def _hold_if_asked(session: Session, item: Any, state: str, effective_at: str) -> str:
    """Apply a deployment choice made while *creating* something.

    Returns a message to append to the redirect, or "" when the choice was the
    default. ⚠️ A bad date does not lose the policy the operator just built:
    it is created live-by-default and the error is reported, because refusing
    the whole creation over a mistyped date would discard a form that may have
    taken ten minutes to fill in.
    """
    if state == deployment.LIVE:
        return ""
    try:
        return deployment.choose(session, item, state, effective_at)
    except ValueError as exc:
        return f"{item.name} was created live: {exc}"


@router.post("/policies/{policy_id}/deployment")
def set_policy_deployment(
    policy_id: uuid.UUID,
    request: Request,
    state: str = Form(...),
    effective_at: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Live, held, or scheduled — for one standalone policy (W191)."""
    policy = session.get(Policy, policy_id)
    if policy is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "policy not found")
    return _apply_deployment(
        session, policy, state, effective_at, f"/policies/{policy_id}", request
    )


@router.post("/profiles/{profile_id}/deployment")
def set_profile_deployment(
    profile_id: uuid.UUID,
    request: Request,
    state: str = Form(...),
    effective_at: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """The same three choices for a whole profile, which is what most operators
    are actually holding back — `/policies/new` builds profiles."""
    profile = profile_service.get_profile(session, profile_id)
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "profile not found")
    if profile.is_template:
        return _redirect(
            f"/profiles/{profile_id}?error={_quote('a template is never deployed; create a policy from it')}"
        )
    return _apply_deployment(
        session, profile, state, effective_at, f"/profiles/{profile_id}", request
    )


@router.post("/profiles/{profile_id}/clone")
def clone_profile_form(
    profile_id: uuid.UUID,
    name: str = Form(...),
    as_template: bool = Form(default=False),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
    gate: Gate = Depends(get_gate),
) -> RedirectResponse:
    """Save a copy of a policy as a template, or create a policy from a
    template (W359). The source is never changed."""
    if as_template:
        gate.require(permissions.Permission.SUPER)  # W495 B7
    source = profile_service.get_profile(session, profile_id)
    if source is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "profile not found")
    # B8: a standard admin copying a shared template cannot open its page.
    back = (f"/profiles/{profile_id}" if gate.may(permissions.Permission.SUPER)
            else "/policies#tab-templates")
    try:
        profile_service.refuse_if_reserved(source)
        copy = profile_service.clone_profile(
            session, source, name=name, as_template=as_template,
            created_by=None if identity.is_anonymous else identity.username,
        )
        session.commit()
    except profile_service.ProfileError as exc:
        session.rollback()
        return _redirect(_with_error(back, str(exc)))
    except Exception:
        session.rollback()
        return _redirect(_with_error(back, f"a policy named {name.strip()!r} already exists"))
    return _redirect(f"/profiles/{copy.id}?{'template=saved' if as_template else 'created=from-template'}")


def _apply_deployment(
    session: Session,
    item: Any,
    state: str,
    effective_at: str,
    back_to: str,
    request: Request | None = None,
) -> Response:
    """Shared by both routes, because the two differ only in what they look up.

    ⚠️ **The confirmation is carried back, not dropped.** The operator typed a
    local wall-clock time and the database holds an instant; a console timezone
    set wrongly puts the deployment in the middle of the night, and this echo is
    the only place that difference is ever visible.
    """
    # W296: the console's card asks for JSON so the page is not reloaded -- a
    # reload threw away unsaved edits in the editor above the card. Without
    # script the form posts normally and gets the redirect below.
    wants_json = request is not None and "application/json" in request.headers.get("accept", "")
    try:
        message = deployment.choose(session, item, state, effective_at)
    except ValueError as exc:
        # ⚠️ Insurance, not a control, and said plainly because a mutation sweep
        # would otherwise report it as dead code. Every path that raises in
        # `choose` does so *before* it writes anything — an unreadable date or an
        # unknown state both fail on the way in — so today there is nothing to
        # undo. It stays because the alternative to an unnecessary rollback is a
        # half-applied deployment redirecting to a page that reports an error,
        # which is the one outcome nobody could debug from the console.
        session.rollback()
        if wants_json:
            return JSONResponse({"error": str(exc)}, status_code=422)
        return _redirect(f"{back_to}?error={_quote(str(exc))}")
    session.commit()
    if request is not None:
        audit.describe(request, "policy.deployment", f"Deployment of '{item.name}': {message}",
                       target_type="policy", target_id=item.id)
    if wants_json:
        return JSONResponse({"message": message, "pill": _deploy_pill_html(session, item)})
    return _redirect(f"{back_to}?deployment={_quote(message)}")


def _deploy_pill_html(session: Session, item: Any) -> str:
    """The header's deployment pill, re-rendered after a change (W296).

    Through the real macro, with the console zone in context, so a scheduled
    time reads exactly as a full page render would show it.
    """
    template = _TEMPLATES.env.from_string(
        '{% from "_macros.html" import deploy_pill with context %}{{ deploy_pill(item) }}'
    )
    return template.render(item=item, tz=clock.configured(session)).strip()


@router.post("/policies/{policy_id}/delete")
def delete_policy_form(
    policy_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Destroy an archived policy and its version history permanently.

    Archiving is the normal answer (D20); this is for policies that never reached
    a device and whose history answers nothing. Refused unless already archived,
    which is what makes it two deliberate acts.
    """
    existing = session.get(Policy, policy_id)
    name = existing.name if existing else None
    try:
        policy_admin.delete(session, policy_id)
    except policy_admin.PolicyAdminError as exc:
        status_code = (
            status.HTTP_404_NOT_FOUND
            if str(exc) == "policy not found"
            else status.HTTP_409_CONFLICT
        )
        raise HTTPException(status_code, str(exc)) from exc
    session.commit()
    _describe_policy(request, session, policy_id, "policy.deleted", "Deleted '{}' permanently", name=name)
    return _redirect("/policies#tab-archived")


@router.post("/policies/clone")
def clone_policy_form(
    source_id: uuid.UUID = Form(...),
    name: str = Form(...),
    as_template: bool = Form(default=False),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
    scope: DeviceScope = Depends(get_device_scope),
    gate: Gate = Depends(get_gate),
) -> RedirectResponse:
    """Clone a policy or template. Used by the "use a template" picker in the New
    Policy modal and by "save as template" on the detail page."""
    if as_template:
        gate.require(permissions.Permission.SUPER)  # W495 B7
    # W495: a standard admin may copy only a policy they may see, or a
    # template a super admin shared with them (B8).
    if not policy_scope.policy_copyable(session, scope, source_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "policy not found")
    try:
        policy = policy_admin.clone(
            session,
            source_id,
            name=name,
            as_template=as_template,
            published_by=None if identity.is_anonymous else identity.username,
        )
        session.commit()
    except policy_admin.PolicyAdminError as exc:
        return _redirect(f"/policies?error={_quote(str(exc))}")
    except Exception:
        session.rollback()
        return _redirect(f"/policies?error={_quote(f'a policy named {name!r} already exists')}")
    return _redirect(f"/policies/{policy.id}")


@router.get("/policies/{policy_id}", response_class=HTMLResponse, response_model=None)
def policy_detail(
    policy_id: uuid.UUID,
    request: Request,
    # W370: the device to preview this policy's device variables for.
    preview_device: uuid.UUID | None = None,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
    scope: DeviceScope = Depends(get_device_scope),
) -> HTMLResponse | RedirectResponse:
    policy = session.get(Policy, policy_id)
    # W495: a device outside the scope is not previewed (it is in the query
    # string, where the URL guard does not look).
    if preview_device is not None and not scope.has_device(preview_device):
        preview_device = None
    if policy is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "policy not found")

    # A section of a composite is managed only through that composite (W21).
    if policy.profile_id is not None:
        return _redirect(f"/profiles/{policy.profile_id}")

    assignments = list(
        session.scalars(select(Assignment).where(Assignment.policy_id == policy.id))
    )
    assigned = {
        "device": {a.device_id for a in assignments if a.scope is AssignmentScope.DEVICE},
        "group": {a.group_id for a in assignments if a.scope is AssignmentScope.GROUP},
    }

    current_spec = policy.latest_version.spec if policy.latest_version else {}
    # Every device this policy reaches: both warnings and the W370 coverage.
    reaches = list(session.scalars(
        select(Device)
        .where(Device.id.in_(eff.devices_affected_by_policy(session, policy.id)))
        .order_by(Device.serial_number)
    ))
    # W373: builds pinned here that some of its devices cannot install.
    build_misfits = build_compat.misfits(session, [current_spec], reaches)
    # W519: pins that give some of its devices another model's parts.
    pin_findings = pin_check.findings(session, [current_spec], reaches)
    # W370: what one device would receive for each setting naming a variable.
    variables_used = device_variables.uses_variables(policy.policy_type, current_spec)
    previewed = session.get(Device, preview_device) if (variables_used and preview_device) else None
    # W370 C7: every device this policy reaches, for the coverage summary.
    reached = reaches if variables_used else []
    return _render(
        request,
        "policy_detail.html",
        build_misfits=build_misfits,
        pin_findings=pin_findings,
        # B8: the standard admins this template is shared with.
        shared_with=admin_scopes.shared_with(session, policy_id=policy.id) if policy.is_template else [],
        # W374: built-in kiosk tiles some of its devices reported not having.
        builtin_lacking=builtin_apps.lacking([current_spec], reaches),
        variables_used=variables_used,
        previewed=previewed,
        variable_reach=len(reached),
        variable_coverage=device_variables.coverage(session, policy.policy_type, current_spec, reached),
        variable_preview=(
            device_variables.preview(session, previewed, policy.policy_type, current_spec) if previewed else []
        ),
        identity=identity,
        policy=policy,
        pages=form_schema.sub_pages(policy.policy_type),
        current_spec=current_spec,
        managed_pages=form_schema.managed_group_slugs(policy.policy_type, current_spec),
        **_form_catalogs(session),
        # W427: the devices it is assigned to first, then the rest.
        # W495: only the admin's own devices and groups.
        devices=_assigned_first(scope.devices(session.scalars(select(Device).order_by(Device.serial_number))),
                                assigned["device"]),
        groups=scope.groups(session.scalars(select(DeviceGroup).order_by(DeviceGroup.name))),
        assigned=assigned,
        current_rank=assignments[0].rank if assignments else 0,
    )


@router.post("/policies/{policy_id}/versions")
def publish_version(
    policy_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    policy = session.get(Policy, policy_id)
    if policy is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "policy not found")

    try:
        parsed = form_parse.parse_form(policy.policy_type, _sync_form(request))
        # W365: a blank write-only secret keeps the stored one.
        parsed = policy_secrets.carry_forward(
            policy.policy_type, parsed,
            policy.latest_version.spec if policy.latest_version else None,
        )
        validated = registry.validate_spec(policy.policy_type, parsed)
    except PolicyTypeError as exc:
        return _redirect(f"/policies/{policy_id}?error={_quote(str(exc))}")

    misplaced = atak_compat.misplaced_plugins(session, validated)
    if misplaced:
        return _redirect(
            f"/policies/{policy_id}?error={_quote(atak_compat.refusal_for(misplaced))}"
        )
    plugin_tiles = atak_compat.plugin_tiles(session, validated)
    if plugin_tiles:
        return _redirect(
            f"/policies/{policy_id}?error={_quote(atak_compat.tile_refusal_for(plugin_tiles))}"
        )
    bad_variables = device_variables.save_problems(session, policy.policy_type, validated, storage)
    if bad_variables:
        return _redirect(
            f"/policies/{policy_id}?error={_quote(device_variables.refusal(bad_variables))}"
        )
    refused = app_config_bundles.list_refusal(session, policy.policy_type, validated, storage)
    if refused:
        return _redirect(f"/policies/{policy_id}?error={_quote(refused)}")
    try:
        validated = app_config_secrets.seal_spec(session, policy.policy_type, validated, storage)
    except app_config_secrets.SecretError as exc:
        return _redirect(f"/policies/{policy_id}?error={_quote(str(exc))}")

    latest = policy.latest_version
    version = (latest.version + 1) if latest else 1
    session.add(
        PolicyVersion(
            policy_id=policy.id,
            version=version,
            spec=validated,
            published_by=None if identity.is_anonymous else identity.username,
        )
    )
    session.flush()
    eff.invalidate_for_policy(session, policy.id)
    session.commit()
    audit.describe(
        request, "policy.published",
        f"Published '{policy.name}' v{version}: "
        + audit_diff.summarize(latest.spec if latest else None, validated),
        target_type="policy", target_id=policy.id,
    )
    return _redirect(f"/policies/{policy_id}?published=1")


@router.post("/policies/{policy_id}/targets")
def set_targets(
    policy_id: uuid.UUID,
    request: Request,
    rank: int = Form(default=0),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
    scope: DeviceScope = Depends(get_device_scope),
) -> RedirectResponse:
    """Bulk assignment (F2): one policy, many targets, one action."""
    policy = session.get(Policy, policy_id)
    if policy is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "policy not found")

    # ⚠️ The same refusal the API makes, from the same function. Without it this
    # form was a second door into assignment with no lock on it: a profile
    # section assigned here was written to the database, shown on the policy's
    # own page as assigned, and then refused by the group's page when anyone
    # tried to manage it there. Two paths to one table have to agree on what may
    # go in it — and restating the rule here is how they drifted in the first
    # place, so it is imported rather than repeated.
    try:
        reject_unassignable(policy)
    except HTTPException as exc:
        # A form post deserves the page back with an explanation, not a JSON 409.
        return _redirect(f"/policies/{policy_id}?error={_quote(str(exc.detail))}")

    form = _sync_form(request)
    selected = {
        AssignmentScope.DEVICE: _uuids(form.getlist("device_ids")),
        AssignmentScope.GROUP: _uuids(form.getlist("group_ids")),
    }
    # W495 decision 2: a standard admin's policy reaches only their devices.
    if not policy_scope.requested_within(
        scope, selected[AssignmentScope.DEVICE], selected[AssignmentScope.GROUP]
    ):
        return _redirect(f"/policies/{policy_id}?error={_quote(_OUT_OF_SCOPE)}")

    existing = {
        (a.scope, a.device_id or a.group_id or a.tag_id): a
        for a in session.scalars(select(Assignment).where(Assignment.policy_id == policy.id))
    }
    requested = {(scope, target) for scope, ids in selected.items() for target in ids}

    affected: set[uuid.UUID] = set()

    # Replace semantics: the form describes the policy's complete target set, so
    # unticking a box has to actually unassign.
    for key, assignment in existing.items():
        if key not in requested:
            affected |= eff.devices_targeted_by(session, assignment)
            session.delete(assignment)

    column = {
        AssignmentScope.DEVICE: "device_id",
        AssignmentScope.GROUP: "group_id",
    }
    for scope, target_id in requested:
        if (scope, target_id) in existing:
            existing[(scope, target_id)].rank = rank
            affected |= eff.devices_targeted_by(session, existing[(scope, target_id)])
            continue
        assignment = Assignment(
            policy_id=policy.id, scope=scope, rank=rank, **{column[scope]: target_id}
        )
        session.add(assignment)
        session.flush()
        affected |= eff.devices_targeted_by(session, assignment)

    session.flush()
    eff.invalidate(session, affected)
    session.commit()
    return _redirect(f"/policies/{policy_id}?assigned={len(requested)}")


# --------------------------------------------------------------------------- #
# Enrollment
# --------------------------------------------------------------------------- #


@router.get("/enrollment", response_class=HTMLResponse)
def enrollment_page(
    request: Request,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    identity: AdminIdentity = Depends(admin_required),
    scope: DeviceScope = Depends(get_device_scope),
) -> HTMLResponse:
    """The one active enrollment token, or an empty state (Chunk 14).

    No list of ad-hoc tokens here any more: the operator's model is a single
    persistent credential, retired and replaced rather than multiplied. Its raw
    secret is never on this page — only "Generate QR", which makes a QR with
    its own timer and/or use count each time it is pressed (W330).
    """
    return _render(
        request,
        "enroll.html",
        identity=identity,
        primary=get_primary_token(session),
        # W495: a standard admin enrolls only into their own groups.
        groups=scope.groups(session.scalars(select(DeviceGroup).order_by(DeviceGroup.name))),
        # ⚠️ A shelf of **live credentials**, not a history of past actions
        # (W204). `live` drops anything whose token has been retired, expired or
        # used up, because a row that enrols nothing sitting beside rows that do
        # is worse than no list at all.
        saved_qrs=_saved_qr_rows(session, scope),
        qr_ttl_seconds=settings.enrollment_qr_ttl_seconds,
        qr_form=qr_recipes.form_values(None),
        qr_timer_units=list(qr_recipes.TIMER_UNITS),
        qr_svg=None,
        payload=None,
        secret=None,
        problem=None,
    )


def _saved_qr_rows(session: Session, scope: DeviceScope) -> list[dict[str, Any]]:
    """The live QRs this console can draw again, for the Enroll page.

    Permanent ones, and (W330) limited ones until they expire or are used up.
    """
    rows: list[dict[str, Any]] = []
    now = datetime.now(timezone.utc)
    for recipe in qr_recipes.live(session):
        if not enrollment_scope.recipe_within(scope, recipe):
            continue
        group = (
            session.get(DeviceGroup, recipe.group_id)
            if recipe.group_id is not None
            else None
        )
        rows.append(
            {
                "id": recipe.id,
                "label": qr_recipes.describe(recipe, group),
                "wifi_ssid": recipe.wifi_ssid,
                "created_at": recipe.created_at,
                "last_shown_at": recipe.last_shown_at,
                "limited": recipe.limited,
                "expires_at": recipe.expires_at,
                "max_uses": recipe.max_uses,
                "uses_left": qr_recipes.state(recipe, None, now).uses_left,
            }
        )
    return rows


@router.get("/enrollment/qr/{recipe_id}/show")
def show_saved_qr_get(recipe_id: uuid.UUID) -> RedirectResponse:
    """A GET here means something turned the POST back into a navigation.

    ⚠️ **A redirect, never the QR.** The POST renders a standing credential,
    so its URL is in the address bar afterwards — a reload, a bookmark, a
    prefetch, or an expired session bounced through the identity provider all
    come back as a GET. Drawing the code for any of those would put a live
    enrollment credential on screen for a navigation nobody made on purpose.

    Answering at all is the point: without this the replay is
    `{"detail": "Method Not Allowed"}` as JSON, which is not a sentence anyone
    can act on — observed live on the sibling route.
    """
    return _redirect("/enrollment")


@router.post(
    "/enrollment/qr/{recipe_id}/show",
    response_class=HTMLResponse,
    response_model=None,
)
def show_saved_qr(
    recipe_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    storage: ArtifactStorage = Depends(get_storage),
    guard: EnrollmentQrGuard = Depends(get_enrollment_qr_guard),
    vault: TokenVault = Depends(get_token_vault),
    identity: AdminIdentity = Depends(admin_required),
    signer: BundleSigner = Depends(get_bundle_signer),
    scope: DeviceScope = Depends(get_device_scope),
) -> HTMLResponse | RedirectResponse:
    """Draw a permanent QR again, from what it was made with (W204, issue #2).

    ⚠️ **This mints nothing.** A permanent QR carries the token's own secret,
    so rendering the same options against the same token reproduces the same
    picture — which is the entire reason recall is possible without keeping a
    copy of the code anywhere.

    ⚠️ **POST, not GET.** The result is a standing credential on screen; a GET
    would put it in browser history, in a bookmark, and in any link an operator
    pasted to a colleague.
    """
    recipe = qr_recipes.get(session, recipe_id)
    if recipe is None:
        return _redirect("/enrollment?error=that+saved+QR+is+no+longer+here")

    if recipe not in qr_recipes.live(session):
        # Its token was retired, or (W330) the QR expired or was used up.
        # Drawing the picture would hand someone a code that cannot enrol
        # anything, and they would only find out after a factory reset.
        token = session.get(EnrollmentToken, recipe.token_id)
        reason = qr_recipes.state(recipe, token, datetime.now(timezone.utc)).reason
        return _redirect(
            "/enrollment?error="
            + _quote(f"that QR would no longer enroll anything: {reason or 'it stopped working'}")
        )

    options = qr_recipes.options(session, recipe, vault)
    if not options.wifi_recoverable:
        # ⚠️ Refused rather than drawn without the network. A QR missing its
        # Wi-Fi scans, looks right, and leaves the tablet unable to reach
        # anything — a failure that surfaces far from its cause.
        return _redirect(
            "/enrollment?error=the+Wi-Fi+password+for+that+QR+cannot+be+"
            "recovered+%28the+vault+key+changed%29.+Generate+it+again+to+re-save+it"
        )

    qr_recipes.mark_shown(session, recipe)
    session.commit()

    return _render_primary_qr(
        request, session, settings, storage, guard, identity,
        wifi_ssid=options.wifi_ssid,
        wifi_password=options.wifi_password,
        wifi_security=options.wifi_security or "WPA",
        group=options.group,
        vault=vault,
        recipe=recipe,
        bundle_key=signer.public_key_base64(),
        scope=scope,
    )


@router.post("/enrollment/qr/{recipe_id}/forget")
def forget_saved_qr(
    recipe_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Drop a saved QR from the shelf.

    ⚠️ **For a permanent QR this does not revoke anything.** The QR it
    described goes on working, because it carries the token's own secret — only
    "Retire & create new" stops that. The page says so next to the button,
    because an operator who believed otherwise would think they had cancelled a
    credential they had not.

    ⚠️ **For a limited QR (W330) it does revoke.** That code names this row, so
    without it the code enrols nothing; the button says Revoke.
    """
    recipe = qr_recipes.get(session, recipe_id)
    revoked = recipe is not None and recipe.limited
    if recipe is not None:
        qr_recipes.forget(session, recipe)
        session.commit()
        audit.describe(request, "enrollment.qr_revoked" if revoked else "enrollment.qr_forgotten",
                       "Revoked a limited enrollment QR" if revoked else "Removed a saved enrollment QR",
                       target_type="enrollment_qr", target_id=recipe_id)
    return _redirect("/enrollment?revoked=1" if revoked else "/enrollment?forgotten=1")


@router.post("/enrollment/primary")
def create_primary(
    request: Request,
    name: str = Form(...),
    session: Session = Depends(get_db),
    vault: TokenVault = Depends(get_token_vault),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Retire whichever primary is live and stand up its replacement.

    ⚠️ **No QR is drawn here** (W331). This used to show one straight away,
    which since W330 meant a live 15-minute credential, with no Wi-Fi and in no
    group, that nobody had asked for. It now returns to the Enroll page, where
    the operator sets the Wi-Fi, group and limits and presses Generate.
    """
    # ⚠️ **No group scoping here** (W207). Which group a device lands in is a
    # property of the QR it was enrolled with, not of the token: picking a group
    # on the QR form resolves to that group's own standing token (W121). Reading
    # `group_ids` off this form as well meant one decision could be made in two
    # places, and a primary scoped to one group with a QR scoped to another had
    # an answer nobody could guess from the page.
    #
    # Dropped rather than ignored: a direct POST carrying `group_ids` would
    # otherwise still scope the primary, and the console would show no sign of it.
    retire_and_create_primary(
        session,
        name=name,
        created_by=None if identity.is_anonymous else identity.username,
        vault=vault,
    )
    session.commit()
    audit.describe(request, "enrollment.token_replaced",
                   f"Retired the enrollment token and created '{name.strip()}' in its place",
                   target_type="enrollment_token")
    return _redirect("/enrollment?created=1#generate")


@router.post("/enrollment/retire")
def retire_primary(
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Retire the active primary with nothing to replace it.

    A deliberate "go dark" action: no enrollment can succeed — by QR or by any
    already-issued one, since verification re-checks the primary on every use —
    until a new primary is created.
    """
    primary = get_primary_token(session)
    if primary is not None:
        revoke_token(session, primary)
        session.commit()
        audit.describe(request, "enrollment.token_retired",
                       f"Retired the enrollment token '{primary.name}' with no replacement: enrollment is off",
                       target_type="enrollment_token", target_id=primary.id)
    return _redirect("/enrollment")


@router.get("/enrollment/qr")
def generate_qr_get() -> RedirectResponse:
    """A GET here means something turned the POST back into a navigation.

    ⚠️ A POST that renders a page leaves its URL in the address bar, and
    anything replaying it arrives as a GET. (W204 added a second such route,
    `/enrollment/qr/{recipe_id}/show`, which answers a GET the same way and for
    the same reason.) Observed live: an Authentik session lapsed mid-form, the edge sent the
    operator through the outpost, and they came back to a POST-only path. The
    app answered `{"detail": "Method Not Allowed"}` as JSON, which is not a
    sentence anybody can act on, in the middle of enrolling a device.

    ⚠️ **A redirect, not a fresh QR.** Minting issues a signed short-lived
    secret, and a GET that mints would hand one out to a reload, a bookmark or a
    browser prefetch. The Wi-Fi details are not carried over either: a password
    in a query string would be written to history and to every proxy log between
    here and the browser.
    """
    return _redirect("/enrollment")


@router.post("/enrollment/qr", response_class=HTMLResponse, response_model=None)
def generate_qr(
    request: Request,
    wifi_ssid: str = Form(default=""),
    wifi_password: str = Form(default=""),
    wifi_security: str = Form(default="WPA"),
    group_id: str = Form(default=""),
    persistent: bool = Form(default=False),
    limits_form: str = Form(default=""),
    timer_on: bool = Form(default=False),
    timer_amount: str = Form(default=""),
    timer_unit: str = Form(default="minutes"),
    uses_on: bool = Form(default=False),
    max_uses: str = Form(default=""),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    storage: ArtifactStorage = Depends(get_storage),
    guard: EnrollmentQrGuard = Depends(get_enrollment_qr_guard),
    vault: TokenVault = Depends(get_token_vault),
    identity: AdminIdentity = Depends(admin_required),
    signer: BundleSigner = Depends(get_bundle_signer),
    scope: DeviceScope = Depends(get_device_scope),
) -> HTMLResponse | RedirectResponse:
    """Mint a fresh QR, optionally scoped to a group (W121).

    ⚠️ **Limits (W330).** An expiration timer, a use count, both (the first
    reached ends it), or neither (permanent). `limits_form` marks a form that
    has the two boxes: an unticked box is simply absent from a submission, so
    without the marker "both unticked" would be indistinguishable from a form
    that predates them. A submission without it keeps the old meaning:
    `persistent`, or else the default fifteen-minute timer.

    Also what the Wi-Fi form on the QR page itself submits to: there is no
    per-QR row to re-render with credentials added, so embedding Wi-Fi simply
    mints a new secret with the credentials baked in. The one just displayed
    keeps working until its own 15 minutes elapse — nothing revokes it.

    ⚠️ **A group makes this resolve to a different token, not a different QR
    format.** The signed derivative carries only a token id, and the enrolment
    path already applies whatever groups that token is scoped to — so picking a
    group means issuing against the group's standing token instead of the
    primary. Nothing about the QR, the signature or enrolment changes.
    """
    group = None
    if group_id.strip():
        with suppress(ValueError):
            group = session.get(DeviceGroup, uuid.UUID(group_id.strip()))

    # W495: a standard admin's QR must place devices in one of their groups.
    # Without a group it would be issued against the primary token.
    if not enrollment_scope.groups_within(scope, [group.id] if group else []):
        return _redirect("/enrollment?error=" + _quote(
            "choose one of your device groups for this QR"))

    if limits_form:
        try:
            limits = qr_recipes.parse_limits(
                timer_on=timer_on, timer_amount=timer_amount, timer_unit=timer_unit,
                uses_on=uses_on, max_uses=max_uses,
            )
        except ValueError as exc:
            return _redirect("/enrollment?error=" + _quote(str(exc)))
    elif persistent:
        limits = qr_recipes.Limits()
    else:
        limits = None

    # ⚠️ Whether there is Wi-Fi, never the network or its password.
    audit.describe(
        request, "enrollment.qr_generated",
        "Generated an enrollment QR"
        + (f" for group '{group.name}'" if group else "")
        + (" with Wi-Fi" if wifi_ssid.strip() else ""),
        target_type="group" if group else None, target_id=group.id if group else None,
    )
    return _render_primary_qr(
        request, session, settings, storage, guard, identity,
        wifi_ssid=wifi_ssid.strip() or None,
        wifi_password=wifi_password or None,
        wifi_security=wifi_security,
        group=group,
        vault=vault,
        limits=limits,
        bundle_key=signer.public_key_base64(),
        scope=scope,
    )


def _duration_label(seconds: int) -> str:
    """How long a QR has left, as the countdown pill shows it (atlas.js agrees)."""
    if seconds >= 86400:
        return f"{seconds // 86400}d {seconds % 86400 // 3600}h"
    if seconds >= 3600:
        return f"{seconds // 3600}h {seconds % 3600 // 60}m"
    return "%d:%02d" % (seconds // 60, seconds % 60)


def _render_primary_qr(
    request: Request,
    session: Session,
    settings: Settings,
    storage: ArtifactStorage,
    guard: EnrollmentQrGuard,
    identity: AdminIdentity,
    *,
    wifi_ssid: str | None = None,
    wifi_password: str | None = None,
    wifi_security: str = "WPA",
    group: DeviceGroup | None = None,
    vault: TokenVault | None = None,
    limits: qr_recipes.Limits | None = None,
    recipe: EnrollmentQrRecipe | None = None,
    bundle_key: str,
    scope: DeviceScope,
) -> HTMLResponse:
    """Draw an enrolment QR: a new one made to `limits`, or `recipe` again.

    `limits` None means the default, a fifteen-minute timer.
    """
    if recipe is None and limits is None:
        limits = qr_recipes.Limits(
            expires_after=timedelta(seconds=settings.enrollment_qr_ttl_seconds)
        )
    persistent = (not recipe.limited) if recipe is not None else limits.permanent
    context: dict[str, Any] = {
        "primary": None,
        "wifi_ssid": wifi_ssid,
        "wifi_security": wifi_security,
        # ⚠️ Named beside the code. A QR is a picture and says nothing about
        # what it will do; one that silently enrols into the wrong group is the
        # failure this feature could most easily introduce.
        "group": group,
        "groups": scope.groups(
            session.scalars(select(DeviceGroup).order_by(DeviceGroup.name))
        ),
        "qr_svg": None,
        "adb": None,
        "agent_apk_url": None,
        "payload": None,
        "secret": None,
        "qr_expires_at": None,
        # ⚠️ Seconds remaining, not a wall-clock instant. The countdown runs in a
        # browser whose clock the server does not control, and one a few minutes
        # off would show a confidently wrong time to the person holding the
        # tablet. Counting down from a duration is immune to that; the only error
        # is the page load itself.
        "qr_expires_in": None,
        # ⚠️ Drives what the page *says*, and the page saying the wrong thing is
        # the real hazard here: a QR that outlives the room it was shown in,
        # labelled with a countdown, is how a credential leaks without anyone
        # deciding to leak it.
        "persistent": persistent,
        "qr_max_uses": None,
        "qr_uses_left": None,
        "qr_expires_label": None,
        # The QR page's own form starts as this QR was made, so adding Wi-Fi
        # to a 5-use QR makes another 5-use QR.
        "qr_form": (
            qr_recipes.form_values(recipe) if recipe is not None
            else qr_recipes.form_for(limits)
        ),
        "qr_timer_units": list(qr_recipes.TIMER_UNITS),
        "problem": None,
    }
    new_recipe_id: uuid.UUID | None = None

    try:
        if recipe is not None and recipe.limited:
            # ⚠️ The token this QR was made against, even if the group's
            # standing token has since changed: the secret names this row, and
            # the row names its token.
            primary = session.get(EnrollmentToken, recipe.token_id)
            if primary is None:
                raise EnrollmentError("this QR's enrollment token no longer exists")
        elif group is not None:
            token = token_for_group(session, group, vault=vault)
            session.commit()
            primary = token
        else:
            primary = get_primary_token(session)
            if primary is None:
                raise EnrollmentError("no active enrollment token; create one first")

        if persistent:
            # ⚠️ The token's **own** secret, not a derivative (W137). That is
            # what makes the picture outlive the fifteen-minute window, and it
            # is also why re-rendering produces an identical QR rather than
            # another credential nobody can count.
            secret = reveal_secret(primary, vault) if vault is not None else None
            if secret is None:
                raise EnrollmentError(
                    "this token's secret cannot be recovered, so a persistent QR "
                    "cannot be made for it. Retire it and create a new one, which "
                    "will be sealed and can be shown again."
                )
        elif recipe is not None:
            # A limited QR shown again (W330): the same signed reference to
            # its row, so the same picture.
            secret = guard.issue_recipe(recipe.id)
        else:
            # ⚠️ The id is chosen and signed **before** the row exists, and the
            # row is written only once the QR has drawn (below), so a QR that
            # fails to draw leaves nothing counting uses on the shelf.
            new_recipe_id = uuid.uuid4()
            secret = guard.issue_recipe(new_recipe_id)
    except EnrollmentError as exc:
        context["problem"] = str(exc)
        return _render(request, "token_qr.html", identity=identity, **context)
    context["primary"] = primary

    _agent = package_service.agent_build_facts(
        session, storage, settings.agent_package_name
    )
    try:
        payload = provisioning.qr_payload(
            settings,
            secret,
            wifi_ssid=wifi_ssid,
            wifi_password=wifi_password,
            wifi_security=wifi_security,
            declared_receivers=_agent.receivers if _agent else None,
            uploaded_checksum=_agent.signature_checksum if _agent else None,
            bundle_key=bundle_key,
        )
    except provisioning.ProvisioningError as exc:
        context["problem"] = str(exc)
        return _render(request, "token_qr.html", identity=identity, **context)

    session.commit()
    context["payload"] = payload
    context["secret"] = secret
    context["qr_svg"] = _qr_svg(json.dumps(payload))
    # W552 (#27): the same values for a bench device over USB.
    try:
        context["adb"] = provisioning.adb_commands(
            payload, _agent.sha256 if _agent else None
        )
    except provisioning.ProvisioningError:
        context["adb"] = None
    context["agent_apk_url"] = settings.agent_apk_url

    if new_recipe_id is not None:
        recipe = qr_recipes.remember_limited(
            session,
            primary,
            limits,
            group=group,
            wifi_ssid=wifi_ssid,
            wifi_security=wifi_security,
            wifi_password=wifi_password,
            vault=vault,
            created_by=getattr(identity, "subject", None),
            recipe_id=new_recipe_id,
        )
        session.commit()
    if recipe is not None and recipe.limited:
        now = datetime.now(timezone.utc)
        state = qr_recipes.state(recipe, primary, now)
        context["qr_max_uses"] = recipe.max_uses
        context["qr_uses_left"] = state.uses_left
        if recipe.expires_at is not None:
            seconds = max(int((recipe.expires_at - now).total_seconds()), 0)
            context["qr_expires_at"] = recipe.expires_at
            context["qr_expires_in"] = seconds
            context["qr_expires_label"] = _duration_label(seconds)

    if persistent and recipe is None:
        # ⚠️ **After the payload is built, not before** (W204). Everything above
        # can still refuse — an unrecoverable secret, a provisioning error — and
        # a shelf entry for a QR that was never drawn would offer a picture
        # nobody has ever seen.
        #
        # A limited QR (W330) is saved above, as its own row: each one counts
        # its own uses, so it is never folded into an existing entry.
        qr_recipes.remember(
            session,
            primary,
            group=group,
            wifi_ssid=wifi_ssid,
            wifi_security=wifi_security,
            wifi_password=wifi_password,
            vault=vault,
            created_by=getattr(identity, "subject", None),
        )
        session.commit()

    return _render(request, "token_qr.html", identity=identity, **context)


def _qr_svg(text: str) -> str:
    """Render the provisioning payload as an inline SVG.

    SVG rather than PNG so no image library is needed, and inline so the page works
    with no external requests — the console may well be used on an isolated network.
    """
    code = qrcode.QRCode(
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=8,
        border=2,
        image_factory=qrcode.image.svg.SvgPathImage,
    )
    code.add_data(text)
    code.make(fit=True)

    buffer = io.BytesIO()
    code.make_image().save(buffer)
    return buffer.getvalue().decode()


# --------------------------------------------------------------------------- #
# Apps — local packages, the ATLAS store, app groups (W5)
# --------------------------------------------------------------------------- #


@router.get("/apps/versions/{version_id}/download")
def download_app_version(
    version_id: uuid.UUID,
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> Response:
    """Hand the operator the bytes this version is made of (W128).

    ⚠️ **A version is not always one file.** A split app is several — Chrome
    arrives from Play as four — and serving only the base would hand back
    something Android refuses to install as `INSTALL_FAILED_MISSING_SPLIT`,
    while looking like a successful download. So one part is served as the APK
    it is, and several are zipped into the `.xapk` shape `inspect_bundle`
    already reads on the way back in. What comes out can be uploaded again.

    ⚠️ **Streamed from the artifact store, not read into memory.** These run to
    hundreds of megabytes; `collect_output` builds bundles in memory during an
    import because it must hash them, but a download has no such excuse.
    """
    version = session.get(AppPackageVersion, version_id)
    if version is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "version not found")

    package = session.get(AppPackage, version.package_id)
    stem = f"{package.package_name}-{version.version_code}" if package else str(version_id)
    parts = sorted(version.files, key=lambda f: (f.role is not PartRole.BASE, f.file_name))

    if not parts:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "this version has no stored files"
        )

    if len(parts) == 1:
        part = parts[0]
        if not storage.exists(part.artifact_sha256):
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, "the stored file is missing"
            )
        # ⚠️ `read_all`, not the raw handle: see `ArtifactStorage.read_all`.
        return StreamingResponse(
            storage.read_all(part.artifact_sha256),
            media_type="application/vnd.android.package-archive",
            headers={
                "Content-Disposition": f'attachment; filename="{stem}.apk"',
                "Content-Length": str(part.artifact.size_bytes)
                if part.artifact and part.artifact.size_bytes
                else "",
            },
        )

    # ⚠️ Assembled on disk, not streamed out of a BytesIO that gets truncated
    # between parts. A first version did exactly that, and `zipfile` records
    # member offsets from `fp.tell()` — resetting the buffer made every offset
    # in the central directory wrong. The archive still listed its names, so it
    # looked fine; it only failed when something tried to *read* a member back.
    # Caught by the round-trip test rather than by the one that opened it.
    #
    # ZIP_STORED because every part is already a compressed archive: deflating
    # again costs CPU over hundreds of megabytes and saves close to nothing.
    spool = tempfile.NamedTemporaryFile(suffix=".xapk", delete=False)
    try:
        with zipfile.ZipFile(spool, "w", zipfile.ZIP_STORED) as archive:
            for part in parts:
                with storage.open(part.artifact_sha256) as handle:
                    with archive.open(part.file_name, "w") as member:
                        shutil.copyfileobj(handle, member)
        spool.close()
    except Exception:
        spool.close()
        os.unlink(spool.name)
        raise

    def stream() -> Iterator[bytes]:
        try:
            with open(spool.name, "rb") as handle:
                while chunk := handle.read(1024 * 1024):
                    yield chunk
        finally:
            os.unlink(spool.name)

    return StreamingResponse(
        stream(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{stem}.xapk"',
            "Content-Length": str(os.path.getsize(spool.name)),
        },
    )


_UNINSTALL_NOTE = (
    'Devices where it is marked "Uninstall if withdrawn" will uninstall it; '
    "other devices keep it, no longer managed."
)


def _delete_confirmations(
    session: Session, packages: list[AppPackage], expanded: str | None
) -> tuple[dict, dict]:
    """What each library Delete asks before it acts (W367).

    ⚠️ This is the safety W192 used to provide by refusing to let a library
    deletion reach devices at all. The operator chose to let it (2026-10-10),
    so the question has to name every policy it changes and say plainly that
    devices may uninstall the app.
    """
    reach = library_withdrawal.index(session)
    companions = plugin_companions.library_view(session)
    apps: dict = {}
    for p in packages:
        text = f"Delete {p.package_name} and all its versions?"
        named = reach.by_package.get(p.package_name)
        if named:
            text += f" It will be removed from these policies: {', '.join(named)}. {_UNINSTALL_NOTE}"
        text += _companion_note(p, companions)
        apps[p.id] = text

    builds: dict = {}
    for p in packages:
        if str(p.id) != expanded:
            continue
        for v in p.versions:
            text = f"Delete build {v.version_code} of {p.package_name}?"
            successor = library_withdrawal.replacement(v)
            sha = library_withdrawal.base_sha(v)
            if successor is None:
                named = reach.by_package.get(p.package_name)
                if named:
                    text += (
                        f" It is the last build, so the app will be removed from these "
                        f"policies: {', '.join(named)}. {_UNINSTALL_NOTE}"
                    )
            else:
                pinned = reach.by_build.get((p.package_name, sha)) if sha else None
                if pinned:
                    text += (
                        f" These policies install it and will move to build "
                        f"{successor.version_code}: {', '.join(pinned)}."
                    )
                    if successor.version_code < v.version_code:
                        text += (
                            f" That is an older build: Android cannot install it over a "
                            f"newer one, so devices that already have {v.version_code} keep it."
                        )
            if p.package_name in companions.companion_of:
                text += _companion_note(p, companions)
            builds[v.id] = text
    return apps, builds


def _companion_note(package: AppPackage, companions) -> str:
    """W407: what deleting a plugin or its companion does to the other."""
    carriers = companions.companion_of.get(package.package_name)
    if carriers:
        return (
            f" It is the companion app of {', '.join(carriers)}. Without it ATLAS "
            "cannot install it for them, so on devices without it those plugins "
            "will ask the user to install it themselves. That needs the user to let "
            "ATAK install apps, and fails on a device that blocks unknown sources."
        )
    if any(companions.carries.get(v.id) for v in package.versions):
        return " Its companion app stays in the library."
    return ""


@router.get("/apps", response_class=HTMLResponse)
def apps_page(
    request: Request,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    vault: TokenVault = Depends(get_token_vault),
    identity: AdminIdentity = Depends(admin_required),
) -> HTMLResponse:
    # W401: by the name the operator sees, not the package name (operator:
    # "auto sort by app name as the default"). Case ignored; the package name
    # breaks a tie between two builds of the same name.
    packages = package_service.by_app_name(session.scalars(select(AppPackage)))
    groups = app_group_service.list_groups(session)
    library = app_group_service.Library.of(session)
    confirm_app, confirm_build = _delete_confirmations(
        session, packages, request.query_params.get("versions")
    )
    # W524: built only when the System apps tab is open (it reads every device's list).
    from app.services import system_app_report

    system_apps = system_app_report.panel(session) if request.query_params.get("tab") == "system" else None
    return _render(
        request,
        "apps.html",
        identity=identity,
        system_apps=system_apps,
        packages=packages,
        confirm_app=confirm_app,
        confirm_build=confirm_build,
        # ⚠️ Measured on `artifact_dir`, which is `/artifacts` in the
        # container — the filesystem the uploads actually live on. Where the
        # InfraTAK module has reserved a store (W205) that is the reservation,
        # so the meter counts against the provision rather than the box's disk.
        storage_usage=storage_usage.survey(session, settings.artifact_dir),
        storefronts=storefront_service.list_all(session),
        groups=groups,
        # What an app group's picker offers, by the name an operator knows the
        # app by (W271). A separate list because `packages` is in package-name
        # order for the library tabs, and Jinja cannot sort on an optional field.
        # (W401: `packages` is now in app-name order; the picker still sorts its own.)
        # ⚠️ One list per kind (W317): a group's picker offers only what it may
        # hold, and ATAK appears in neither.
        group_kinds=app_group_service.KINDS,
        group_choices={
            kind: [c for c in _app_choices(packages) if library.kind_of(c["package_name"]) == kind]
            for kind in app_group_service.KINDS
        },
        group_misfits={g.id: library.misfits(g) for g in groups},
        # W336: links built into apps.
        web_shortcuts=_web_shortcut_rows(session),
        # W407: which apps are a plugin's companion, and what each plugin build carries.
        companions=plugin_companions.library_view(session),
        # W454: what the update-check alerts found that the library still lacks.
        update_findings=app_update_findings.by_package(session),
        # Rows that offer no Delete (W286).
        reserved_package_names=set(reserved_packages.reserved()),
        tpc=_tpc_panel(request, session, vault),
        takwerx=_takwerx_panel(request, session),
        # W306: a library with no ATAK ATLAS supports cannot install ATAK, the
        # ATLAS plugin, or configure ATAK on any device.
        atak_status=atlas_plugin.library_atak_status(session),
        minimum_atak=atlas_plugin.MINIMUM_ATAK.removesuffix(".0"),
        # Only the sources the 3rd party bar actually searches. Google Play has
        # its own tab (W101), and listing it here would promise a search this
        # panel does not perform.
        repo_sources=[r for r in app_repos.KNOWN if r.unified],
        # Whether Google Play can be searched at all. The panel offers no search
        # box without it: the request would fail at the credential and report
        # something that reads like Play being down (W145).
        googleplay=_googleplay_panel(session),
        # W555: the Remote Assist app straight from its own server.
        remote_assist_app=_remote_assist_app_panel(session, settings),
    )


def _remote_assist_app_panel(session: Session, settings: Settings) -> dict | None:
    """W555: what the Apps page says about the Remote Assist app; None when
    Remote Assist is not set on this ATLAS."""
    from app.services import remote_assist_alerts, remote_assist_app
    from app.services.app_sources.remote_assist import bases_for

    if not bases_for(settings):
        return None
    return {
        "held": remote_assist_app.newest_in_library(session),
        "last": remote_assist_alerts.last(session),
    }


@router.post("/apps/remote-assist/fetch")
def remote_assist_app_fetch(
    request: Request,
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
    session_factory=Depends(get_session_factory),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """W555: "Get from Remote Assist" -- the newest app build its server offers.

    Through the worker when it runs, so this and its 15-minute pass never
    import at the same time.
    """
    from app.services import remote_assist_alerts, remote_assist_app
    from app.services.app_sources.remote_assist import RemoteAssistAppSource

    worker = remote_assist_app.worker() or remote_assist_app.Worker(
        session_factory, storage, RemoteAssistAppSource.from_settings(settings),
        on_outcome=remote_assist_alerts.record)
    outcome = worker.run_once(audit_import=False)
    if outcome.status == remote_assist_app.IMPORTED:
        audit.describe(request, "app.imported_from_remote_assist", outcome.message, target_type="app")
        return _redirect(f"/apps?uploaded={_quote(outcome.message + ' A policy set to Always the newest build installs it.')}")
    if outcome.status == remote_assist_app.UP_TO_DATE:
        return _redirect(f"/apps?uploaded={_quote(f'The library already has EUD Remote Assist {outcome.version_code}, the newest build the Remote Assist server offers.')}")
    return _redirect(f"/apps?error={_quote(outcome.message or 'Remote Assist is not set on this ATLAS.')}")


def _tpc_panel(request: Request, session: Session, vault: TokenVault) -> dict:
    """The TPC Plugins tab.

    The catalog is only fetched when the tab is actually asked for. Loading it on
    every visit to Apps would put a third-party network call — and a token
    refresh — in the path of unrelated work like uploading an APK.
    """
    link = tak_gov_link.get(session)
    linked = link.status is TakGovLinkStatus.LINKED
    product = request.query_params.get("product") or tak_gov.DEFAULT_PRODUCT
    if product not in tak_gov.PRODUCTS:
        product = tak_gov.DEFAULT_PRODUCT
    product_version = (request.query_params.get("product_version") or "").strip()
    if product_version not in tak_gov.PRODUCT_VERSIONS:
        product_version = tak_gov.DEFAULT_PRODUCT_VERSION

    panel = {
        "linked": linked,
        "status": link.status.value,
        "account_label": link.account_label,
        "products": tak_gov.PRODUCTS,
        "product_versions": tak_gov.PRODUCT_VERSIONS,
        "product": product,
        "product_version": product_version,
        "plugins": [],
        "error": None,
        "loaded": False,
        # (package, versionCode) -> what the library holds of it (W281).
        "library": {},
        # W570: library plugins with a newer build here; what Update all imports.
        "updates": 0,
    }
    if linked and request.query_params.get("tab") == "tpc":
        panel["loaded"] = True
        plugins, error = tak_gov_link.catalog(
            session, vault, product=product, product_version=product_version
        )
        session.commit()  # a refresh may have rotated the token
        # Sorted here rather than left to the client sorter, so the order is the
        # same before JavaScript runs and for anyone who never gets it. By what
        # the library holds (W464: updates, never held, held), then by name.
        panel["error"] = error
        panel["library"] = catalog_status.statuses(
            session, plugins, code_of=lambda p: p.revision_code, viewing_atak=product_version
        )
        panel["plugins"] = catalog_status.shelf_order(
            sorted(plugins, key=lambda x: (x.display_name or x.package_name).lower()),
            panel["library"], code_of=lambda p: p.revision_code,
        )
    return panel


def _takwerx_source(atak_version: str):
    """The TAKWERX catalog for one ATAK version (W279).

    A seam of its own so a test can hand the routes a catalog served from
    memory -- the same reason `_repo_source` exists.
    """
    from app.services.app_sources.takwerx import TakwerxSource

    return TakwerxSource(atak_version)


def _takwerx_panel(request: Request, session: Session) -> dict:
    """The TAKWERX Plugins tab (W279).

    Fetched only when the tab is asked for, as TPC is: a third-party call in
    front of every visit to Apps would slow an upload for a list nobody opened.
    """
    from app.services.app_sources.base import SourceError
    from app.services.app_sources.takwerx import FALLBACK_ATAK_VERSIONS

    panel = {
        "versions": list(FALLBACK_ATAK_VERSIONS),
        "atak_version": FALLBACK_ATAK_VERSIONS[0],
        "plugins": [],
        "error": None,
        "loaded": False,
        # (package, versionCode) -> what the library holds of it (W281).
        "library": {},
    }
    if request.query_params.get("tab") != "takwerx":
        return panel

    versions = _takwerx_source(FALLBACK_ATAK_VERSIONS[0]).available_versions()
    chosen = (request.query_params.get("atak_version") or "").strip()
    # ⚠️ Only a version the depot names. It becomes a path on the depot, and
    # the dropdown is the whole of what the operator was offered.
    atak_version = chosen if chosen in versions else versions[0]
    panel.update(versions=versions, atak_version=atak_version, loaded=True)
    try:
        plugins = _takwerx_source(atak_version).catalog()
    except SourceError as exc:
        panel["error"] = str(exc)
        return panel
    # By what the library holds (W464: updates, never held, held), then
    # takwerx's own first, then by name. Sorted here so the order holds before
    # JavaScript runs.
    panel["library"] = catalog_status.statuses(
        session, plugins, code_of=lambda p: p.version_code, viewing_atak=atak_version
    )
    panel["plugins"] = catalog_status.shelf_order(
        sorted(plugins, key=lambda p: (not p.first_party, p.label.lower())),
        panel["library"], code_of=lambda p: p.version_code,
    )
    panel["updates"] = len({package for (package, _code), st in panel["library"].items()
                            if st.kind == catalog_status.UPDATE})
    return panel


#: Declared-configuration scans, keyed by the base APK's content hash.
#:
#: ⚠️ Caches the **result**, never the APK bytes — a previous `lru_cache` over
#: bytes was removed for pinning more than a gigabyte. The result is a few
#: hundred small objects, and a build is immutable at its hash, so it cannot go
#: stale. Bounded, because an operator's library is not.
_APP_CONFIG_SCANS: OrderedDict[tuple[str, str], object] = OrderedDict()
_APP_CONFIG_SCAN_LIMIT = 32


def _declared_app_config(session: Session, storage: ArtifactStorage, package: AppPackage):
    """The managed configuration a package's newest build declares.

    Scanned from the APK rather than kept in a column, so it cannot drift from the
    build it describes — but memoised per artifact hash.

    This used to scan on every request, justified by "a full scan of a 20 MB APK
    measures ~20 ms". W54 invalidated that: `discover` now parses `resources.arsc`
    first, taking Outlook from 0.13 s to 1.40 s and ~186 MB of transient heap **per
    request** — and the package picker fires one request per arrow-key press.
    """
    version = package_service.newest(session, package)
    if version is None:
        return None
    base = next((f for f in version.files if f.role is PartRole.BASE), None)
    if base is None:
        return None

    key = (base.artifact_sha256, package.package_name)
    cached = _APP_CONFIG_SCANS.get(key)
    if cached is not None:
        _APP_CONFIG_SCANS.move_to_end(key)
        return cached

    try:
        with storage.open(base.artifact_sha256) as handle:
            data = handle.read()
    except (FileNotFoundError, OSError):
        return None

    found = app_restrictions.discover(data, package.package_name)
    _APP_CONFIG_SCANS[key] = found
    if len(_APP_CONFIG_SCANS) > _APP_CONFIG_SCAN_LIMIT:
        _APP_CONFIG_SCANS.popitem(last=False)
    return found


@router.post("/policies/image")
def upload_policy_image_form(
    file: UploadFile = File(...),
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """Take an image chosen inside a policy editor and hand back its id (W46).

    The operator picking a wallpaper is choosing a picture for *this policy*, not
    publishing an asset to the fleet's Content library — so the file is ingested
    with ``in_library=False`` and never appears there. Everything downstream is
    unchanged: it is an ordinary managed file with a content-addressed artifact,
    and the device cannot tell how it arrived.

    Returns the id rather than redirecting because the policy has not been saved
    yet; the form holds the id until the operator commits the whole policy.
    """
    try:
        data = uploads.read_capped(file.file, settings.max_upload_bytes)
    except uploads.UploadTooLarge:
        return JSONResponse(
            {"error": f"upload exceeds {settings.max_upload_bytes} bytes"}, status_code=413
        )
    if not data:
        return JSONResponse({"error": "the uploaded file is empty"}, status_code=422)

    media_type = file.content_type or ""
    if not media_type.startswith("image/"):
        # Refused here rather than on the device, where a wallpaper that is not an
        # image fails as a generic apply error with nothing to act on.
        return JSONResponse(
            {"error": f"expected an image, got {media_type or 'an unknown type'}"},
            status_code=422,
        )

    try:
        managed = file_service.ingest_file(
            session,
            storage,
            data,
            name=(file.filename or "wallpaper").rsplit(".", 1)[0][:255],
            original_filename=file.filename or "wallpaper",
            media_type=media_type,
            in_library=False,
        )
        session.commit()
    except file_service.FileError as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)

    return JSONResponse({"id": str(managed.id), "name": managed.name})


#: K2b-4: what an animation slot accepts, by extension, and the media type stored.
_ANIMATION_TYPES = {"qmg": "application/x-samsung-qmg", "ogg": "audio/ogg"}


@router.post("/policies/animation-file")
def upload_policy_animation_file(
    file: UploadFile = File(...),
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """A boot/shutdown animation (.qmg) or sound (.ogg), chosen inside a policy (K2b-4).

    Same shape as `/policies/image`: ingested out of the library, the id handed
    back for the form to hold until the policy is saved.

    ⚠️ **A `.qmg` is checked by its extension only.** The format is Samsung's
    and undocumented; refusing on a guessed header could turn away a real
    Samsung file. An OGG must start with `OggS`, which is the format's own
    standard capture pattern.
    """
    filename = file.filename or ""
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension not in _ANIMATION_TYPES:
        return JSONResponse({"error": "expected a .qmg animation or an .ogg sound"}, status_code=422)
    try:
        data = uploads.read_capped(file.file, settings.max_upload_bytes)
    except uploads.UploadTooLarge:
        return JSONResponse({"error": f"upload exceeds {settings.max_upload_bytes} bytes"}, status_code=413)
    if not data:
        return JSONResponse({"error": "the uploaded file is empty"}, status_code=422)
    if extension == "ogg" and not data.startswith(b"OggS"):
        return JSONResponse({"error": "this is not an OGG file"}, status_code=422)
    try:
        managed = file_service.ingest_file(
            session, storage, data,
            name=filename.rsplit(".", 1)[0][:255] or "animation",
            original_filename=filename,
            media_type=_ANIMATION_TYPES[extension],
            in_library=False,
        )
        session.commit()
    except file_service.FileError as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)
    return JSONResponse({"id": str(managed.id), "name": managed.name})


# --------------------------------------------------------------------------- #
# 3rd party app repo (W97)
# --------------------------------------------------------------------------- #


def _repo_source(
    name: str, settings: Settings, session=None, vault=None, *, device_profile: str = ""
):
    """The source by name, built against the on-disk cache.

    `session` and `vault` are needed only by Google Play, which cannot exist
    without a linked account; every other source ignores them. `device_profile`
    overrides the link's stored profile for this one request (W251) — safe
    because the Play source is built per request, never cached.
    """
    from app.services.app_sources import repos

    play = None
    properties = None
    label = None
    if session is not None and vault is not None:
        from app.services import google_play_link, play_profiles

        play = google_play_link.credentials(session, vault)
        # W312/W313: the Apps page's choice, a built-in name or `fleet:<MODEL>`.
        # ⚠️ **Never the account's stored profile** (operator, W313): nothing
        # chosen, or a capture that no longer exists, means the Flagship.
        chosen = play_profiles.resolve(session, device_profile) or play_profiles.resolve(
            session, play_profiles.FLAGSHIP
        )
        if play is not None:
            email, token, _stored = play
            play = (email, token, chosen.device)
            properties = chosen.properties_ini
            label = chosen.label

    return repos.build(
        name or "fdroid",
        Path(str(settings.cache_dir)),
        play=play,
        play_properties=properties,
        play_label=label,
    )


def _version_row(session: Session, version, preflight) -> dict:
    """One build, as the console needs to show it.

    ⚠️ Every compatibility fact is included even when it is *absent*, because
    "this source does not say" and "it runs anywhere" have to look different on
    the page — the same distinction the `abis` column keeps (W96).
    """
    return {
        "version_code": version.version_code,
        "version_name": version.version_name,
        # The handle the source needs to fetch this build. A versionCode for an
        # index, a version name for APKPure — the console never has to know which.
        "version_key": version.version_key,
        "display_version": version.display_version,
        "size": version.size,
        "abis": list(version.abis) if version.abis is not None else None,
        "min_sdk": version.min_sdk,
        "signer": version.signer_sha256,
        "verifiable": version.verifiable,
        "blocking": preflight.blocking,
        "warnings": preflight.warnings,
    }


@router.get("/apps/repo/search")
def repo_search(
    q: str = "",
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    vault: TokenVault = Depends(get_token_vault),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """Search every source at once (W98).

    ⚠️ **One failing source must not empty the page.** Each is caught on its own
    and reported beside the results that did arrive — a search that returns
    nothing because APKPure is unreachable, with no explanation, would send an
    operator hunting for an app that F-Droid was holding all along.
    """
    from app.services.app_sources import repos as app_repos
    from app.services.app_sources.base import SourceError

    query = (q or "").strip()
    if not query:
        return JSONResponse({"apps": [], "problems": []})

    rows: list[dict] = []
    problems: list[dict] = []

    # Google Play has its own tab (W101): it needs a linked account, and a row
    # costing a Google credential does not belong beside rows that cost nothing.
    targets = [
        (spec, _repo_source(spec.name, settings, session, vault))
        for spec in app_repos.KNOWN
        if spec.unified
    ]

    def ask(spec, client):
        """One source's answer, or the reason it had none."""
        if client is None:
            return spec, [], None
        try:
            return spec, client.search(query), None
        except SourceError as exc:
            return spec, [], str(exc)

    # ⚠️ Concurrently, because these wait on different things (W103). Serially,
    # a cold search paid the *sum* of every index parse — 11 seconds, which reads
    # as a hang. In parallel it costs the slowest one. Warm, this changes nothing;
    # it is the cold path that was unusable.
    with ThreadPoolExecutor(max_workers=max(1, len(targets))) as pool:
        answers = list(pool.map(lambda pair: ask(*pair), targets))

    for spec, found, problem in answers:
        if problem is not None:
            problems.append({"source": spec.name, "label": spec.label, "error": problem})
            continue
        for app in found:
            rows.append(
                {
                    "package_name": app.package_name,
                    "name": app.name,
                    "summary": app.summary,
                    "web_url": app.web_url,
                    "source": spec.name,
                    "source_label": spec.label,
                    "verifiable": spec.kind != "apkpure",
                    "picks_version": True,
                }
            )

    # ⚠️ Verifiable sources first — the same recommendation the catalogue's order
    # encodes. Within that, an exact package match before anything else.
    order = {spec.name: i for i, spec in enumerate(app_repos.KNOWN)}
    rows.sort(
        key=lambda r: (
            0 if r["package_name"].lower() == query.lower() else 1,
            order.get(r["source"], 99),
            r["name"].lower(),
        )
    )

    return JSONResponse({"apps": rows, "problems": problems})


@router.get("/apps/play/search")
def play_search(
    q: str = "",
    device_profile: str = "",
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    vault: TokenVault = Depends(get_token_vault),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """Search Google Play by app name, or take an exact package id (W101).

    Its own route rather than a member of the unified search: Play needs a linked
    account, so "nothing found" and "nothing linked" are different answers and the
    tab has to be able to tell them apart.
    """
    from app.services.app_sources.base import SourceError

    query = (q or "").strip()
    if not query:
        return JSONResponse({"apps": [], "problems": []})

    client = _repo_source("google-play", settings, session, vault, device_profile=device_profile)
    if client is None:
        return JSONResponse(
            {
                "apps": [],
                "problems": [
                    {
                        "source": "google-play",
                        "label": "Google Play",
                        "error": "No Google account is linked. Link one under "
                        "Admin → Google Play before searching.",
                    }
                ],
            }
        )

    try:
        apps = client.search(query)
    except SourceError as exc:
        return JSONResponse(
            {
                "apps": [],
                "problems": [
                    {"source": "google-play", "label": "Google Play", "error": str(exc)}
                ],
            }
        )

    return JSONResponse(
        {
            "apps": [
                {
                    "package_name": a.package_name,
                    "name": a.name,
                    "summary": a.summary,
                    "web_url": a.web_url,
                    "source": "google-play",
                    "source_label": "Google Play",
                    # Play publishes no digest through this path, so a download is
                    # checked by reading the file rather than by comparison.
                    "verifiable": False,
                    # ⚠️ Play cannot enumerate versions at all — the source
                    # returns one placeholder whose code and name are only known
                    # once the file is read. Offering a "Versions" button that
                    # opens a list of one blank row is worse than offering
                    # nothing, so the client imports straight from here (W125).
                    "picks_version": False,
                }
                for a in apps
            ],
            "problems": [],
        }
    )


@router.get("/apps/play/versions")
def play_versions(
    packages: str = "",
    device_profile: str = "",
    session: Session = Depends(get_db),
    vault: TokenVault = Depends(get_token_vault),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """What Play currently offers each search row, and what the library holds (W435).

    Its own call, made after the rows are drawn: a slow or failed answer from
    Play costs a "version unknown", never the search or its Import buttons.
    """
    from app.services import play_versions as versions

    names = [p for p in packages.split(",") if p.strip()]
    return JSONResponse(versions.lookup(session, vault, device_profile, names).as_json())


@router.get("/apps/repo/versions")
def repo_versions(
    package: str,
    source: str = "fdroid",
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    vault: TokenVault = Depends(get_token_vault),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    from app.services import repo_import
    from app.services.app_sources.base import SourceError

    client = _repo_source(source, settings, session, vault)
    if client is None:
        return JSONResponse({"error": f"unknown source {source!r}"}, status_code=404)

    try:
        versions = client.versions(package)
    except SourceError as exc:
        return JSONResponse({"error": str(exc)}, status_code=502)

    return JSONResponse(
        {
            "source": client.name,
            "package_name": package,
            "versions": [
                _version_row(session, v, repo_import.preflight(session, v))
                for v in versions
            ],
        }
    )


@router.post("/apps/repo/import")
def repo_import_form(
    package: str = Form(...),
    version_key: str = Form(...),
    source: str = Form(default="fdroid"),
    label: str = Form(default=""),
    device_profile: str = Form(default=""),
    session: Session = Depends(get_db),
    session_factory=Depends(get_session_factory),
    storage: ArtifactStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
    vault: TokenVault = Depends(get_token_vault),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """Start an import and hand back a job to watch.

    ⚠️ **The version is looked up again here rather than taken from the form.**
    Everything the browser holds about a build is the catalogue's word relayed
    through a page; re-reading it means the download URL and the digest come from
    the index at the moment of import, not from whatever a form field says.

    `device_profile` is honoured for Google Play only (W251): it is the one
    source that serves device-matched builds, and the choice is recorded in the
    build's provenance ("device …") so it is explicable afterwards.
    """
    from app.services import import_jobs, repo_import
    from app.services.app_sources.base import SourceError

    from app.services import fleet_download

    if source == fleet_download.PLAY_SOURCE and device_profile == fleet_download.ALL_MODELS:
        return _start_fleet_download(package, label, session, session_factory, storage, vault, identity)

    client = _repo_source(source, settings, session, vault, device_profile=device_profile)
    if client is None:
        return JSONResponse({"error": f"unknown source {source!r}"}, status_code=404)

    try:
        versions = client.versions(package)
    except SourceError as exc:
        return JSONResponse({"error": str(exc)}, status_code=502)

    chosen = next((v for v in versions if v.version_key == version_key), None)
    if chosen is None:
        return JSONResponse(
            {"error": f"version {version_key} is no longer offered for {package}"},
            status_code=404,
        )

    checks = repo_import.preflight(session, chosen)
    if not checks.ok:
        # Refused here rather than after a download: the reasons are all knowable
        # from the listing, and spending bandwidth to arrive at the same answer
        # helps nobody.
        return JSONResponse({"error": checks.blocking[0]}, status_code=422)

    job = import_jobs.start_repo(
        session_factory,
        storage,
        source=client,
        version=chosen,
        label=label.strip() or package,
    )
    return JSONResponse(job.as_dict(), status_code=status.HTTP_202_ACCEPTED)


def _start_fleet_download(package, label, session, session_factory, storage, vault, identity) -> JSONResponse:
    """W519: download one Google Play app as every model in the fleet (a C6 run)."""
    from app.services import fleet_download, google_play_link, play_runs
    from app.services.app_sources.googleplay import _PACKAGE

    package = (package or "").strip()
    if not _PACKAGE.match(package):
        return JSONResponse({"error": f"{package!r} is not a valid Android package id"}, status_code=422)
    if google_play_link.credentials(session, vault) is None:
        return JSONResponse({"error": "No Google account is linked (Admin › Google Play)."}, status_code=422)
    if not fleet_download.fleet_models(session):
        return JSONResponse({"error": "No device model has reported how Google Play sees it yet. "
                                      "Each enrolled device does at its next check-in."}, status_code=422)
    try:
        run = play_runs.start_app(session, session_factory, storage, fleet_download.default_play(vault),
                                  package_name=package, label=label.strip() or package,
                                  started_by=identity.username)
    except play_runs.AlreadyRunning as running:
        return JSONResponse({"already_running": True, **play_runs.as_json(running.run)}, status_code=409)
    return JSONResponse(play_runs.as_json(run), status_code=status.HTTP_202_ACCEPTED)


@router.post("/apps/play/update-all")
def play_update_all(
    session: Session = Depends(get_db),
    session_factory=Depends(get_session_factory),
    storage: ArtifactStorage = Depends(get_storage),
    vault: TokenVault = Depends(get_token_vault),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """W519: "Update All Play Apps": every Google Play app in the library, every model.

    C6: a background run; the Apps page follows it at `/apps/play/runs/latest`.
    """
    from app.services import fleet_download, google_play_link, play_runs

    if google_play_link.credentials(session, vault) is None:
        return JSONResponse({"error": "No Google account is linked (Admin › Google Play)."}, status_code=422)
    if not fleet_download.play_packages(session):
        return JSONResponse({"error": "The library has no app downloaded from Google Play yet."},
                            status_code=422)
    if not fleet_download.fleet_models(session):
        return JSONResponse({"error": "No device model has reported how Google Play sees it yet. "
                                      "Each enrolled device does at its next check-in."}, status_code=422)
    try:
        run = play_runs.start_update_all(session, session_factory, storage, fleet_download.default_play(vault),
                                         started_by=identity.username)
    except play_runs.AlreadyRunning as running:
        return JSONResponse({"already_running": True, **play_runs.as_json(running.run)}, status_code=409)
    return JSONResponse(play_runs.as_json(run), status_code=status.HTTP_202_ACCEPTED)


@router.post("/apps/system-apps/check")
def system_apps_check(
    session: Session = Depends(get_db),
    session_factory=Depends(get_session_factory),
    vault: TokenVault = Depends(get_token_vault),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """W524: ask Google Play, as each model, what it offers for that model's system apps."""
    from app.services import fleet_download, google_play_link, play_runs, system_app_report

    if google_play_link.credentials(session, vault) is None:
        return JSONResponse({"error": "No Google account is linked (Admin › Google Play)."}, status_code=422)
    if not system_app_report.system_packages_by_model(session):
        return JSONResponse({"error": "No device of a model ATLAS knows how Google Play sees has sent its "
                                      "package list yet. Press Refresh device lists first."}, status_code=422)
    try:
        run = play_runs.start_system_check(
            session, session_factory,
            lambda s, key, names: fleet_download.play_lookup_named(s, vault, key, names),
            started_by=identity.username)
    except play_runs.AlreadyRunning as running:
        return JSONResponse({"already_running": True, **play_runs.as_json(running.run)}, status_code=409)
    return JSONResponse(play_runs.as_json(run), status_code=status.HTTP_202_ACCEPTED)


@router.get("/apps/system-apps.csv")
def system_apps_csv(
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> Response:
    """W524: every system app on every device, and how it stands against Google Play."""
    from app.services import system_app_report

    return Response(
        system_app_report.to_csv(system_app_report.rows(session)),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="system-apps.csv"'},
    )


@router.post("/apps/system-apps/refresh-lists")
def system_apps_refresh_lists(
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """W524: ask every enrolled device for its package list (W335), once each."""
    sent = 0
    for device in session.scalars(select(Device).where(Device.enrollment_state == EnrollmentState.ENROLLED)):
        if package_reports.agent_supports(device.agent_version) is False:
            continue
        if not _has_open_request(session, device.id, CommandType.PACKAGE_REPORT):
            command_service.enqueue(session, device, command_type=CommandType.PACKAGE_REPORT)
            sent += 1
    session.commit()
    audit.describe(request, "device.package_report_requested",
                   f"Asked {sent} device(s) for their package lists (system apps report)")
    return _redirect(f"/apps?tab=system&lists_requested={sent}#tab-system")


@router.post("/apps/play/runs/{run_id}/stop")
def play_run_stop(
    run_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """W529 "Stop updates": end the running Play update run now."""
    from app.services import play_runs

    run = play_runs.stop(session, run_id, stopped_by=identity.username)
    if run is None:
        return JSONResponse({"error": "That update is not running any more.",
                             **play_runs.as_json(play_runs.latest(session))}, status_code=409)
    audit.describe(request, "apps.play_run_stopped", f"Stopped the Play update run ({run.kind})")
    return JSONResponse(play_runs.as_json(run))


@router.get("/apps/play/runs/latest")
def play_runs_latest(
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """W519 C6: the newest Play update run and each app and model's status."""
    from app.services import play_runs

    return JSONResponse(play_runs.as_json(play_runs.latest(session)))


@router.get("/apps/repo/import/{job_id}")
def repo_import_status(
    job_id: str,
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    from app.services import import_jobs

    job = import_jobs.get(job_id)
    if job is None:
        return JSONResponse(
            {"state": "failed", "error": "the import job is no longer known — "
             "the server may have restarted. Press Import again."},
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return JSONResponse(job.as_dict())


@router.post("/apps/tpc/import")
def import_tpc_plugin_form(
    identifier: str = Form(...),
    product: str = Form(default=tak_gov.DEFAULT_PRODUCT),
    product_version: str = Form(default=tak_gov.DEFAULT_PRODUCT_VERSION),
    label: str = Form(default=""),
    session_factory=Depends(get_session_factory),
    storage: ArtifactStorage = Depends(get_storage),
    vault: TokenVault = Depends(get_token_vault),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """Start an import and hand back a job to watch.

    Returns JSON rather than redirecting: a 433 MB plugin takes minutes, and a
    request held open for that long tells the operator nothing about whether it is
    working. The console opens a modal and polls the status route below.
    """
    if product not in tak_gov.PRODUCTS:
        product = tak_gov.DEFAULT_PRODUCT
    if product_version not in tak_gov.PRODUCT_VERSIONS:
        product_version = tak_gov.DEFAULT_PRODUCT_VERSION

    job = import_jobs.start(
        session_factory,
        vault,
        storage,
        identifier=identifier,
        label=label.strip() or identifier,
        product=product,
        product_version=product_version,
    )
    return JSONResponse(job.as_dict(), status_code=status.HTTP_202_ACCEPTED)


@router.post("/apps/takwerx/import")
def takwerx_import_form(
    package: str = Form(...),
    version_code: int = Form(...),
    atak_version: str = Form(...),
    label: str = Form(default=""),
    session: Session = Depends(get_db),
    session_factory=Depends(get_session_factory),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """Start a TAKWERX catalog import (W279); poll `/apps/repo/import/{id}`.

    ⚠️ **The build is looked up again here, not taken from the form** -- the
    W97 rule. The download URL and the digest it is checked against come from
    the catalog at the moment of import, never from a field a page relayed.
    """
    from app.services import import_jobs, repo_import
    from app.services.app_sources.base import SourceError
    from app.services.app_sources.takwerx import is_version

    if not is_version(atak_version):
        return JSONResponse({"error": f"{atak_version!r} is not an ATAK version"}, status_code=422)
    client = _takwerx_source(atak_version)
    try:
        versions = client.versions(package)
    except SourceError as exc:
        return JSONResponse({"error": str(exc)}, status_code=502)

    chosen = next((v for v in versions if v.version_code == version_code), None)
    if chosen is None:
        return JSONResponse(
            {"error": f"{package} {version_code} is no longer in the TAKWERX catalog "
                      f"for ATAK {atak_version}"},
            status_code=404,
        )

    checks = repo_import.preflight(session, chosen)
    if not checks.ok:
        return JSONResponse({"error": checks.blocking[0]}, status_code=422)

    job = import_jobs.start_repo(
        session_factory,
        storage,
        source=client,
        version=chosen,
        label=label.strip() or package,
    )
    return JSONResponse(job.as_dict(), status_code=status.HTTP_202_ACCEPTED)


@router.post("/apps/takwerx/update-all")
def takwerx_update_all(
    atak_version: str = Form(...),
    session_factory=Depends(get_session_factory),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """W570: import every "update" row of the TAKWERX tab; poll the run it returns."""
    from app.services import takwerx_update_all as update_all
    from app.services.app_sources.takwerx import is_version

    if not is_version(atak_version):
        return JSONResponse({"error": f"{atak_version!r} is not an ATAK version"}, status_code=422)
    try:
        run = update_all.start(session_factory, storage, _takwerx_source(atak_version),
                               atak_version=atak_version, started_by=identity.username)
    except update_all.AlreadyRunning as running:
        return JSONResponse({"already_running": True, **running.run.as_dict()}, status_code=409)
    return JSONResponse(run.as_dict(), status_code=status.HTTP_202_ACCEPTED)


@router.get("/apps/takwerx/update-all/{run_id}")
def takwerx_update_all_status(
    run_id: str,
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    from app.services import takwerx_update_all as update_all

    run = update_all.get(run_id)
    if run is None:
        return JSONResponse({"state": "failed", "items": [],
                             "error": "This Update all is no longer known; the server may have "
                                      "restarted. Reload the page to see what was imported."},
                            status_code=status.HTTP_404_NOT_FOUND)
    return JSONResponse(run.as_dict())


@router.get("/apps/tpc/import/{job_id}")
def import_tpc_plugin_status(
    job_id: str,
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    job = import_jobs.get(job_id)
    if job is None:
        # Most likely the server restarted mid-import. Say that, rather than 404ing
        # into a modal that spins forever.
        return JSONResponse(
            {"state": "failed", "error": "the import job is no longer known — "
             "the server may have restarted. Press Import again."},
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return JSONResponse(job.as_dict())


@router.post("/apps/upload")
def upload_app_form(
    request: Request,
    label: str = Form(default=""),
    file: UploadFile = File(...),
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Add a package to the library.

    ⚠️ **It does nothing to the fleet** (W139). An upload used to deploy
    fleet-wide in silence, then gained a three-way publish question to control
    that. Both are gone: a device installs the build its policy names, so a new
    upload reaches a device only when someone chooses it in a policy.
    """
    try:
        data = uploads.read_capped(file.file, settings.max_upload_bytes)
    except uploads.UploadTooLarge:
        return _redirect(f"/apps?error={_quote(f'upload exceeds {settings.max_upload_bytes} bytes')}")
    if not data:
        return _redirect("/apps?error=the+uploaded+file+is+empty")

    try:
        comparison = package_service.compare_upload(session, data, storage)
        result = package_service.ingest(
            session, storage, data, label=label.strip() or None
        )
    except package_service.PackageError as exc:
        return _redirect(f"/apps?error={_quote(str(exc))}")

    eff.invalidate_all(session)
    session.commit()
    summary = _upload_summary(comparison, result)
    audit.describe(request, "app.uploaded", f"Uploaded {result.package.package_name} "
                   f"build {result.version.version_code}. {summary}",
                   target_type="app", target_id=result.package.id)
    return _redirect(f"/apps?uploaded={_quote(summary)}")


def _upload_summary(
    comparison: package_service.VersionComparison, result: package_service.IngestResult
) -> str:
    """One sentence saying what the upload actually did.

    ⚠️ Which is: added a build to the library, and nothing else (W139). The
    sentence still names what devices are on, because "you now have two builds
    and they are running the other one" is the thing an operator wants to know
    next — but it no longer claims anything moved, because nothing did.
    """
    name = result.package.label or result.package.package_name
    code = result.version.version_code
    added = f"{name} {code} was added to the library"
    if comparison.device_count:
        plural = "" if comparison.device_count == 1 else "s"
        added += (
            f". {comparison.device_count} device{plural} follow a policy naming "
            f"{comparison.package_name} — edit it to deploy this build"
        )
    added += "."
    # W407: the apps a plugin carried, and what became of each.
    companions = plugin_companions.summary(result.companions)
    return f"{added} {companions}" if companions else added


@router.post("/apps/preview-upload")
def preview_app_upload(
    file: UploadFile = File(...),
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """What this upload would do, before it is taken.

    Nothing is stored. The console calls this to decide whether it needs to ask
    the operator anything at all — for a first upload of a package there is no
    decision to make, and a dialog with one option is just an extra click.
    """
    try:
        data = uploads.read_capped(file.file, settings.max_upload_bytes)
    except uploads.UploadTooLarge:
        return JSONResponse(
            {"error": f"upload exceeds {settings.max_upload_bytes} bytes"}, status_code=400
        )
    if not data:
        return JSONResponse({"error": "the uploaded file is empty"}, status_code=400)
    try:
        c = package_service.compare_upload(session, data, storage)
    except package_service.PackageError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)

    return JSONResponse(
        {
            "relation": c.relation,
            "package_name": c.package_name,
            "version_code": c.version_code,
            "version_name": c.version_name,
            "deployed_version_code": c.deployed_version_code,
            "deployed_version_name": c.deployed_version_name,
            "policy_names": list(c.policy_names),
            "device_count": c.device_count,
            "would_deploy": c.would_deploy,
        }
    )


# --------------------------------------------------------------------------- #
# Storefronts — versions of the ATLAS store a policy assigns (W140)
# --------------------------------------------------------------------------- #


@router.post("/storefronts")
def create_storefront_form(
    name: str = Form(...),
    description: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Create a shelf and go straight to it, where its apps are chosen.

    Empty on arrival, which is the honest state: a storefront with nothing on it
    offers nothing, and nobody has said what belongs there yet.
    """
    try:
        storefront = storefront_service.create(
            session, name=name, description=description
        )
    except storefront_service.StorefrontError as exc:
        return _redirect(f"/apps?error={_quote(str(exc))}#tab-store")
    session.commit()
    return _redirect(f"/storefronts/{storefront.id}")


@router.get("/storefronts/{storefront_id}", response_class=HTMLResponse)
def storefront_detail_page(
    storefront_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> HTMLResponse:
    storefront = storefront_service.get(session, storefront_id)
    if storefront is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "storefront not found")

    chosen = {str(item.package_id): str(item.version_id) for item in storefront.items}
    return _render(
        request,
        "storefront_detail.html",
        identity=identity,
        storefront=storefront,
        # ⚠️ ATLAS's own apps are applied by other means (W273).
        packages=[
            p
            for p in session.scalars(select(AppPackage).order_by(AppPackage.package_name))
            if not reserved_packages.is_reserved(p.package_name)
        ],
        chosen=chosen,
        # Which policies hand this shelf out, so deleting it is an informed act.
        used_by=_policies_naming_storefront(session, storefront_id),
    )


def _name_storefronts_in(session: Session, conflicts: list[dict]) -> list[dict]:
    """Swap storefront ids for their names before the device page renders them.

    ⚠️ **Otherwise the one conflict the operator asked to be warned about is the
    least readable thing on the page.** The generic renderer prints the winning
    and discarded values verbatim, which for every other field is a number or a
    package name and here is a pair of uuids — technically complete and no use
    to anyone deciding which policy to change.

    A name that no longer resolves is left as-is rather than blanked: a
    storefront deleted after the conflict was recorded is exactly when knowing
    the raw id still helps.
    """
    ids = {
        str(value)
        for conflict in conflicts
        if conflict.get("field") == "storefront_id"
        for value in [conflict.get("winning_value")]
        + [d.get("value") for d in conflict.get("discarded", [])]
        if value
    }
    if not ids:
        return conflicts

    names = {
        str(sf.id): sf.name
        for sf in session.scalars(select(Storefront).where(Storefront.id.in_(
            [uuid.UUID(i) for i in ids if _is_uuid(i)]
        )))
    }

    named = []
    for conflict in conflicts:
        if conflict.get("field") != "storefront_id":
            named.append(conflict)
            continue
        copy = dict(conflict)
        copy["winning_value"] = names.get(
            str(copy.get("winning_value")), copy.get("winning_value")
        )
        copy["discarded"] = [
            {**d, "value": names.get(str(d.get("value")), d.get("value"))}
            for d in copy.get("discarded", [])
        ]
        named.append(copy)
    return named


def _is_uuid(raw: str) -> bool:
    try:
        uuid.UUID(raw)
    except (ValueError, AttributeError, TypeError):
        return False
    return True


def _policies_naming_storefront(session: Session, storefront_id: uuid.UUID) -> list[str]:
    """Names of the policies whose current version assigns this storefront.

    ⚠️ Latest version only. An older version naming it is history, not a live
    instruction — reporting those would make a shelf look in use long after
    every policy had moved off it.
    """
    names: list[str] = []
    for policy in session.scalars(select(Policy).where(Policy.policy_type == "APP_CATALOG")):
        version = policy.latest_version
        if version is None:
            continue
        if (version.spec or {}).get("storefront_id") == str(storefront_id):
            names.append(policy.name)
    return sorted(names)


@router.post("/storefronts/{storefront_id}")
def rename_storefront_form(
    storefront_id: uuid.UUID,
    name: str = Form(...),
    description: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    storefront = storefront_service.get(session, storefront_id)
    if storefront is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "storefront not found")
    try:
        storefront_service.rename(
            session, storefront, name=name, description=description
        )
    except storefront_service.StorefrontError as exc:
        return _redirect(f"/storefronts/{storefront_id}?error={_quote(str(exc))}")
    session.commit()
    return _redirect(f"/storefronts/{storefront_id}?saved=1")


@router.post("/storefronts/{storefront_id}/items")
def set_storefront_items_form(
    storefront_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Replace the shelf with the ticked apps, each at the build chosen beside it.

    ⚠️ The version select is read only for a **ticked** app. An operator who
    changes a build and then unticks the app has said "not this one at all", and
    honouring the select would put it back on the shelf.
    """
    storefront = storefront_service.get(session, storefront_id)
    if storefront is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "storefront not found")

    form = _sync_form(request)
    version_ids: list[uuid.UUID] = []
    for package_id in form.getlist("include"):
        raw = (form.get(f"version__{package_id}") or "").strip()
        with suppress(ValueError):
            version_ids.append(uuid.UUID(raw))

    try:
        storefront_service.set_items(session, storefront, version_ids)
    except storefront_service.StorefrontError as exc:
        return _redirect(f"/storefronts/{storefront_id}?error={_quote(str(exc))}")
    session.commit()
    return _redirect(f"/storefronts/{storefront_id}?saved=1")


@router.post("/storefronts/{storefront_id}/delete")
def delete_storefront_form(
    storefront_id: uuid.UUID,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    storefront = storefront_service.get(session, storefront_id)
    if storefront is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "storefront not found")
    name = storefront.name
    storefront_service.delete(session, storefront)
    session.commit()
    return _redirect(f"/apps?deleted={_quote(name)}#tab-store")


@router.post("/apps/{package_id}/delete")
def delete_app_form(
    package_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    package = session.get(AppPackage, package_id)
    if package is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "package not found")
    name = package.package_name
    try:
        # W367: out of every policy first, in the same transaction.
        changed = library_withdrawal.delete_package(
            session, storage, package, by=None if identity.is_anonymous else identity.username
        )
    except package_service.PackageError as exc:
        # ATLAS's own agent and launcher (W286). The row offers no button; a
        # replayed or hand-made POST lands here and is told why.
        session.rollback()
        return _redirect(f"/apps?error={_quote(str(exc))}")
    except library_withdrawal.WithdrawalError as exc:
        session.rollback()
        return _redirect(f"/apps?error={_quote(f'{name} was not deleted. {exc}.')}")
    eff.invalidate_all(session)
    session.commit()
    done = f"Deleted {name}."
    if changed:
        done += f" Removed from: {', '.join(changed)}."
    audit.describe(request, "app.deleted", done, target_type="app", target_id=package_id)
    return _redirect(f"/apps?deleted={_quote(done)}#tab-local")


@router.post("/apps/versions/{version_id}/release")
def release_app_version_form(
    version_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """W523: Release now. Everyone on "Always the newest build" may get this build."""
    from app.services import effective_policy as eff
    from app.services import staged_release

    version = session.get(AppPackageVersion, version_id)
    if version is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "package version not found")
    staged_release.release(version, datetime.now(timezone.utc))
    eff.invalidate_all(session)
    session.commit()
    audit.describe(request, "package.released",
                   f"Released {version.package.package_name} {version.version_code} to every device")
    return _redirect("/apps#tab-local")


@router.post("/apps/versions/{version_id}/hold")
def hold_app_version_form(
    version_id: uuid.UUID,
    request: Request,
    held: str = Form(default="1"),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """W523: Hold (or Resume) a build that is with the test group."""
    from app.services import effective_policy as eff
    from app.services import staged_release

    version = session.get(AppPackageVersion, version_id)
    if version is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "package version not found")
    staged_release.hold(version, held == "1")
    eff.invalidate_all(session)
    session.commit()
    audit.describe(request, "package.held" if held == "1" else "package.resumed",
                   f"{'Held' if held == '1' else 'Resumed'} {version.package.package_name} {version.version_code}")
    return _redirect("/apps#tab-local")


@router.post("/apps/versions/{version_id}/delete")
def delete_app_version_form(
    version_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """One build out of the library (W367). Policies pinning it move to the
    newest build left; the last build going takes the app out of them."""
    version = session.get(AppPackageVersion, version_id)
    if version is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "package version not found")
    package_id, name, code = version.package_id, version.package.package_name, version.version_code
    back = f"/apps?versions={package_id}"
    try:
        changed = library_withdrawal.delete_version(
            session, storage, version, by=None if identity.is_anonymous else identity.username
        )
    except package_service.PackageError as exc:
        session.rollback()
        return _redirect(f"{back}&error={_quote(str(exc))}#tab-local")
    except library_withdrawal.WithdrawalError as exc:
        session.rollback()
        return _redirect(f"{back}&error={_quote(f'Build {code} of {name} was not deleted. {exc}.')}#tab-local")
    eff.invalidate_all(session)
    session.commit()
    done = f"Deleted build {code} of {name}."
    if changed:
        done += f" Updated: {', '.join(changed)}."
    audit.describe(request, "app.build_deleted", done, target_type="app", target_id=package_id)
    return _redirect(f"{back}&deleted={_quote(done)}#tab-local")


# --------------------------------------------------------------------------- #
# Web shortcuts (W336)
# --------------------------------------------------------------------------- #

#: The cropped icon the console sends. The builder checks it is a square PNG.
_MAX_ICON_BYTES = 2 * 1024 * 1024


def _web_shortcut_rows(session: Session) -> list[dict[str, Any]]:
    return [
        {
            "shortcut": s,
            "in_library": web_shortcuts.library_package(session, s) is not None,
            "uses": web_shortcuts.policies_using(session, s.package_name),
        }
        for s in web_shortcuts.list_all(session)
    ]


def _read_icon(icon: UploadFile | None, settings: Settings) -> bytes:
    """The cropped icon, or b"" when none was chosen (an edit keeping its icon).

    Capped as it is read, so a hostile upload is refused before it is held in
    memory; the builder checks the same limit again on what arrives.
    """
    if icon is None:
        return b""
    try:
        return uploads.read_capped(icon.file, _MAX_ICON_BYTES)
    except uploads.UploadTooLarge as exc:
        raise web_shortcuts.ShortcutError("the icon is larger than 2 MB") from exc


def _shortcut_or_404(session: Session, shortcut_id: uuid.UUID):
    shortcut = web_shortcuts.get(session, shortcut_id)
    if shortcut is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "web shortcut not found")
    return shortcut


@router.post("/apps/shortcuts/site-icon", response_model=None)
def web_shortcut_site_icon(
    url: str = Form(default=""),
    identity: AdminIdentity = Depends(admin_required),
) -> Response:
    """The icon a website serves for itself, for the console to draw (W337).

    204 when the site serves none we can use, which the console answers with
    the letter icon. Only fetched, never decoded: see `services.site_icon`.

    ⚠️ **POST with the form token**, not a GET: this makes the server fetch an
    address, and a GET would let any page an administrator visits make it do so.
    ⚠️ An SVG is served under a `sandbox` policy, so opened directly it cannot
    run script as this console.
    """
    try:
        shortcut_builder.validate_url(url.strip())
    except shortcut_builder.ShortcutBuildError as exc:
        return Response(str(exc), status_code=status.HTTP_400_BAD_REQUEST, media_type="text/plain")
    icon = site_icon.find(url.strip())
    if icon is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    return Response(icon.data, media_type=icon.media_type, headers={
        "Cache-Control": "no-store",
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
        "X-Content-Type-Options": "nosniff",
    })


@router.post("/apps/shortcuts")
def create_web_shortcut(
    label: str = Form(default=""),
    url: str = Form(default=""),
    icon: UploadFile | None = File(default=None),
    icon_source: str = Form(default="custom"),
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Build a link into an app and add it to the Library (W336).

    ⚠️ Deploys nothing (W139): the app reaches devices when a policy or an app
    group names it.
    """
    try:
        shortcut = web_shortcuts.create(
            session, storage, settings.pki_dir,
            label=label, url=url, icon_png=_read_icon(icon, settings),
            icon_source=icon_source,
            created_by=None if identity.is_anonymous else identity.username,
        )
    except web_shortcuts.ShortcutError as exc:
        return _redirect(f"/apps?tab=shortcuts&error={_quote(str(exc))}")
    eff.invalidate_all(session)
    session.commit()
    return _redirect(
        f"/apps?tab=shortcuts&uploaded={_quote(f'{shortcut.label} was built and added to the library. Add it to a policy or an app group to put it on devices.')}"
    )


@router.get("/apps/shortcuts/{shortcut_id}", response_class=HTMLResponse)
def web_shortcut_page(
    shortcut_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> HTMLResponse:
    shortcut = _shortcut_or_404(session, shortcut_id)
    return _render(
        request, "web_shortcut.html", identity=identity,
        shortcut=shortcut,
        in_library=web_shortcuts.library_package(session, shortcut) is not None,
        uses=web_shortcuts.policies_using(session, shortcut.package_name),
    )


@router.post("/apps/shortcuts/{shortcut_id}")
def update_web_shortcut(
    shortcut_id: uuid.UUID,
    label: str = Form(default=""),
    url: str = Form(default=""),
    icon: UploadFile | None = File(default=None),
    icon_source: str = Form(default="custom"),
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Build the next version. Policies naming the old one keep it (W139)."""
    shortcut = _shortcut_or_404(session, shortcut_id)
    before = shortcut.version_code
    try:
        web_shortcuts.update(
            session, storage, settings.pki_dir, shortcut,
            label=label, url=url, icon_png=_read_icon(icon, settings) or None,
            icon_source=icon_source,
        )
    except web_shortcuts.ShortcutError as exc:
        return _redirect(f"/apps/shortcuts/{shortcut_id}?error={_quote(str(exc))}")
    eff.invalidate_all(session)
    session.commit()
    outcome = "built" if shortcut.version_code != before else "unchanged"
    return _redirect(f"/apps/shortcuts/{shortcut_id}?{outcome}=1")


@router.post("/apps/shortcuts/{shortcut_id}/delete")
def delete_web_shortcut(
    shortcut_id: uuid.UUID,
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    shortcut = _shortcut_or_404(session, shortcut_id)
    try:
        web_shortcuts.delete(session, storage, shortcut)
    except (web_shortcuts.ShortcutError, package_service.PackageError) as exc:
        return _redirect(f"/apps/shortcuts/{shortcut_id}?error={_quote(str(exc))}")
    eff.invalidate_all(session)
    session.commit()
    return _redirect("/apps?tab=shortcuts")


@router.get("/apps/shortcuts/{shortcut_id}/icon.png")
def web_shortcut_icon(
    shortcut_id: uuid.UUID,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> Response:
    """The cropped icon, as stored. Checked to be a PNG when it was saved."""
    shortcut = _shortcut_or_404(session, shortcut_id)
    return Response(shortcut.icon_png, media_type="image/png",
                    headers={"Cache-Control": "no-cache"})


def _app_choices(packages: list[AppPackage]) -> list[dict[str, Any]]:
    """Packages as an operator names them, for the app-group picker (W271).

    ⚠️ **The label is optional**, so the package name stands in where an APK
    declared none -- an option with blank text cannot be chosen by anyone.
    Case-folded so "atak" does not sort after "Zello".
    """
    choices = [
        {
            "id": p.id,
            "name": (p.label or "").strip() or p.package_name,
            "package_name": p.package_name,
        }
        for p in packages
        # ⚠️ ATLAS's own apps are applied by other means (W273).
        if not reserved_packages.is_reserved(p.package_name)
    ]
    return sorted(choices, key=lambda c: (c["name"].casefold(), c["package_name"]))


@router.post("/app-groups")
def create_app_group_form(
    request: Request,
    name: str = Form(...),
    description: str = Form(default=""),
    kind: str = Form(default=app_group_service.APPS),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    form = _sync_form(request)
    try:
        group = app_group_service.create(
            session, name=name, description=description or None, kind=kind
        )
        app_group_service.set_members(session, group, _uuids(form.getlist("package_ids")))
        session.commit()
    except app_group_service.AppGroupError as exc:
        return _redirect(f"/apps?error={_quote(str(exc))}#tab-groups")
    except Exception:
        session.rollback()
        return _redirect(f"/apps?error={_quote(f'an app group named {name!r} already exists')}#tab-groups")
    return _redirect("/apps#tab-groups")


@router.post("/app-groups/{group_id}/members")
def set_app_group_members_form(
    group_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    group = app_group_service.get(session, group_id)
    if group is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "app group not found")
    form = _sync_form(request)
    try:
        app_group_service.set_members(session, group, _uuids(form.getlist("package_ids")))
        session.commit()
    except app_group_service.AppGroupError as exc:
        return _redirect(f"/apps?error={_quote(str(exc))}#tab-groups")
    return _redirect("/apps#tab-groups")


@router.post("/app-groups/{group_id}/delete")
def delete_app_group_form(
    group_id: uuid.UUID,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    group = app_group_service.get(session, group_id)
    if group is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "app group not found")
    app_group_service.delete(session, group)
    session.commit()
    return _redirect("/apps#tab-groups")


# --------------------------------------------------------------------------- #
# Content — managed files and where policies place them (W6)
# --------------------------------------------------------------------------- #


@router.get("/content/{file_id}/raw")
def content_raw(
    file_id: uuid.UUID,
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> StreamingResponse:
    """Serve a managed file's bytes to the console.

    Needed for the wallpaper preview: the device-facing artifact route is behind
    mTLS and unreachable from a browser. Admin-guarded like every other console
    route, and it streams rather than reading the blob into memory — a wallpaper is
    small, but nothing here enforces that.
    """
    managed = session.get(ManagedFile, file_id)
    if managed is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "file not found")
    if not storage.exists(managed.artifact_sha256):
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "the stored artifact is missing"
        )
    # ⚠️ `read_all`, not the raw handle: see `ArtifactStorage.read_all`.
    # Found by the guard in `test_artifact_streaming`, not by hand -- this is
    # the fourth site with the same shape and the one that was missed.
    return StreamingResponse(
        storage.read_all(managed.artifact_sha256),
        media_type=managed.media_type or "application/octet-stream",
        headers={"Content-Disposition": _disposition("inline", managed.original_filename)},
    )


@router.get("/content/{file_id}/download")
def content_download(
    file_id: uuid.UUID,
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> StreamingResponse:
    """W426: a Content item saved to the operator's own machine, as stored.

    Operator: "an option for each item in the contents to 'Download' to the
    local machine." The bytes ATLAS holds and sends to devices (a data package
    with any manifest rewrite applied), under the name it was uploaded with.
    """
    managed = session.get(ManagedFile, file_id)
    if managed is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "file not found")
    if not storage.exists(managed.artifact_sha256):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "the stored artifact is missing")
    return StreamingResponse(
        storage.read_all(managed.artifact_sha256),
        media_type=managed.media_type or "application/octet-stream",
        headers={"Content-Disposition": _disposition("attachment", managed.original_filename or managed.name)},
    )


def _disposition(kind: str, filename: str | None) -> str:
    """A Content-Disposition for a name an uploader chose (RFC 6266).

    ⚠️ The name is not ours: a quote ends `filename="…"` early, and a
    non-ASCII name means different things to different browsers. So an
    ASCII fallback with anything unsafe replaced, and the exact name
    percent-encoded in `filename*`, which every current browser prefers.
    """
    from urllib.parse import quote

    name = (filename or "").strip() or "download"
    fallback = "".join(c if 32 <= ord(c) < 127 and c not in '"\\' else "_" for c in name)
    return f"{kind}; filename=\"{fallback}\"; filename*=UTF-8''{quote(name, safe='')}"


@router.get("/content", response_class=HTMLResponse)
def content_page(
    request: Request,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> HTMLResponse:
    rows = content_admin.content_rows(session)
    return _render(
        request,
        "content.html",
        identity=identity,
        rows=rows,
        storage_usage=storage_usage.survey(session, settings.artifact_dir),
        # W465 K2b-5: the animation maker's card.
        animations=animation_maker.library(session),
        animation_sizes=animation_maker.device_sizes(session),
        animation_reference=animation_maker.REFERENCE,
        animation_made=request.query_params.get("animation"),
        # What each package declares, so the page can show a package as a package
        # rather than as a zip of unknown provenance. Read through a cache keyed
        # on the artifact hash; an unreadable one is simply absent.
        manifests={
            str(row.file.id): data_package_service.manifest_of(storage, row.file)
            for row in rows
            if row.file.is_data_package
        },
        # How many policies deliver each package: the visibility switch says so
        # before it makes those devices receive the package again (W349).
        package_use={
            str(row.file.id): dp_conflicts.used_by(session, row.file)
            for row in rows
            if row.file.is_data_package
        },
    )


@router.post("/content/animations")
async def make_animation_form(
    request: Request,
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Content > Boot/shutdown animations (W465 K2b-5): a zip of Samsung-named
    PNG frames, frames in order, or ready-made .qmg files, stored as
    `<name>_boot` etc.

    K2b-5d: the card's modal posts with `X-ATLAS-Submit: fetch` and gets JSON —
    what was made, or why not — so it can say so; a plain form post still
    gets the redirect.
    """
    wants_json = request.headers.get("X-ATLAS-Submit") == "fetch"
    form = await request.form()
    # W528b: every upload is read here, on the loop; everything after it,
    # which touches the database, runs in a worker thread.
    blobs: dict[str, list[tuple[str, bytes]]] = {}
    for field, value in form.multi_items():
        if hasattr(value, "read"):
            blobs.setdefault(field, []).append((getattr(value, "filename", "") or "", await value.read()))
    return await run_in_threadpool(_make_animation, request, session, storage, settings, form, blobs,
                                   wants_json)


def _make_animation(request: Request, session: Session, storage: ArtifactStorage, settings: Settings,
                    form, blobs: dict[str, list[tuple[str, bytes]]], wants_json: bool) -> Response:
    """The animation form's work, after its uploads were read (W528b)."""
    try:
        name = animation_maker.clean_name(str(form.get("name") or ""))
        kind = str(form.get("kind") or "")
        if kind not in animation_maker.PARTS:
            raise animation_maker.AnimationError("choose Bootup sequence or Shutdown sequence")
        source = str(form.get("source") or "zip")

        def read(field: str) -> bytes:
            parts = blobs.get(field) or []
            if not parts:
                return b""
            data = parts[0][1]
            if len(data) > settings.max_upload_bytes:
                raise animation_maker.AnimationError(f"upload exceeds {settings.max_upload_bytes} bytes")
            return data

        notes: list[str] = []
        if source == "qmg":
            files = {prefix: read(f"qmg_{prefix}") for prefix, _ in animation_maker.PARTS[kind]}
            for prefix, content in files.items():
                filename = ((blobs.get(f"qmg_{prefix}") or [("", b"")])[0][0])
                if content and not filename.lower().endswith(".qmg"):
                    raise animation_maker.AnimationError(f"the {prefix} file must be a .qmg")
            made = animation_maker.store_ready(session, storage, name=name, kind=kind, files=files)
        else:
            size_raw = str(form.get("size") or "")
            if size_raw == "custom":
                size_raw = str(form.get("size_custom") or "")
            size = animation_maker.size_of(size_raw)
            if source == "frames":
                frames = {prefix: [content for _name, content in blobs.get(f"frames_{prefix}") or []]
                          for prefix, _ in animation_maker.PARTS[kind]}
                frames = animation_maker.frames_from_list(frames, kind)
            else:
                data = read("zip")
                if not data:
                    raise animation_maker.AnimationError("choose a zip file")
                frames = animation_maker.frames_from_zip(data, kind)
            frames, notes = animation_maker.complete(frames, kind)
            try:
                seconds = float(form.get("shutdown_seconds") or animation_maker.DEFAULT_SHUTDOWN_SECONDS)
            except ValueError:
                seconds = animation_maker.DEFAULT_SHUTDOWN_SECONDS
            if seconds not in animation_maker.SHUTDOWN_SECONDS:
                raise animation_maker.AnimationError("choose a shutdown length of 1 to 5 seconds")
            made = animation_maker.make(session, storage, qmgc=settings.qmgc_path, name=name,
                                        kind=kind, size=size, frames=frames,
                                        turn_shutdown=form.get("turn_shutdown") == "on",
                                        shutdown_seconds=seconds)
        session.commit()
    except (animation_maker.AnimationError, file_service.FileError) as exc:
        session.rollback()
        if wants_json:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=422)
        return _redirect(f"/content?error={_quote(str(exc))}#animations")
    audit.describe(request, "content.animation_made",
                   f"Made {', '.join(m.name for m in made)}", target_type="file", target_id=made[0].file_id)
    if wants_json:
        described = {
            f.name: f.description or ""
            for f in session.scalars(select(ManagedFile).where(
                ManagedFile.id.in_([uuid.UUID(m.file_id) for m in made])))
        }
        return JSONResponse({"ok": True, "name": name, "kind": kind, "notes": notes,
                             "made": [{"name": m.name, "description": described.get(m.name, "")}
                                      for m in made]})
    return _redirect(f"/content?animation={_quote(name)}#animations")


@router.post("/content/upload")
def upload_content_form(
    name: str = Form(default=""),
    description: str = Form(default=""),
    file: UploadFile = File(...),
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    try:
        data = uploads.read_capped(file.file, settings.max_upload_bytes)
    except uploads.UploadTooLarge:
        return _redirect(f"/content?error={_quote(f'upload exceeds {settings.max_upload_bytes} bytes')}")
    if not data:
        return _redirect("/content?error=the+uploaded+file+is+empty")
    try:
        file_service.ingest_file(
            session,
            storage,
            data,
            name=name.strip() or file.filename or "unnamed",
            original_filename=file.filename or "unnamed",
            description=description or None,
            media_type=file.content_type or "application/octet-stream",
        )
        session.commit()
    except file_service.FileError as exc:
        return _redirect(f"/content?error={_quote(str(exc))}")
    return _redirect("/content")


@router.post("/policies/file/upload")
def upload_policy_file(
    file: UploadFile = File(...),
    name: str = Form(default=""),
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """Take a file chosen inside a policy editor and hand back its id (W91 B6).

    The General Files counterpart of the data-package upload: an id rather than a
    redirect, because the policy is unsaved and a redirect would take every other
    category's changes with it.

    ⚠️ **Ingested into the library**, unlike the wallpaper upload (W46). That one
    is `in_library=False` because picking an image for one policy is not
    publishing a fleet asset; a file deployed to devices is exactly that, and the
    operator asked for these to reach Content.

    ⚠️ **A zip carrying a manifest is refused here** and sent to the ATAK Data
    Packages sub-topic. Accepted as an ordinary file it would go wherever a
    hand-typed destination said — where ATAK is not watching, so **nothing would
    happen at all**: no import, no error, no trace. The steering note beside the
    control was not enough on its own, because the operator who needs it is the
    one who did not read it.
    """
    try:
        data = uploads.read_capped(file.file, settings.max_upload_bytes)
    except uploads.UploadTooLarge:
        return JSONResponse(
            {"error": f"upload exceeds {settings.max_upload_bytes} bytes"}, status_code=413
        )
    if not data:
        return JSONResponse({"error": "the uploaded file is empty"}, status_code=422)
    if dted.looks_like_dted(data):
        # Same reasoning as the package refusal: accepted here it would unpack
        # wherever the destination said, and ATAK reads terrain from one
        # directory only. It would extract successfully and show no terrain.
        return JSONResponse(
            {
                "error": (
                    "this zip is ATAK terrain data — it holds DTED cell folders "
                    "like 'w115'. Upload it under ATAK DTED instead, which checks "
                    "the layout and unpacks it into ATAK's DTED directory. Placed "
                    "as a general file it would extract wherever the destination "
                    "said, where ATAK does not read terrain."
                )
            },
            status_code=422,
        )

    if mission_package.has_manifest(data):
        # ATAK's own test — `HasManifest` is a suffix match and nothing more — so
        # a package with a *broken* manifest is refused here too. It was still
        # built as a package, and the data-package tool will say exactly what is
        # wrong with it, which this route cannot.
        return JSONResponse(
            {
                "error": (
                    "this zip is an ATAK data package — it carries "
                    "MANIFEST/manifest.xml. Upload it under ATAK Data Packages "
                    "instead, which checks the manifest and delivers it to the "
                    "directory ATAK watches. Placed as a general file it would "
                    "go wherever the destination said, where ATAK is not looking."
                )
            },
            status_code=422,
        )

    try:
        managed = file_service.ingest_file(
            session,
            storage,
            data,
            name=(name or "").strip() or (file.filename or "unnamed"),
            original_filename=file.filename or "unnamed",
            media_type=file.content_type or "application/octet-stream",
        )
        session.commit()
    except file_service.FileError as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)

    return JSONResponse(
        {
            "id": str(managed.id),
            "name": managed.name,
            # So the console can say "that looks like a data package" without
            # refusing it — the operator may have a reason.
            "is_archive": bool(managed.is_archive),
        }
    )


def _dted_repack_note(layout: dted.DtedLayout) -> str:
    """What to tell the operator about a rewrite they did not ask for.

    Saying nothing would be worse than saying too much: the archive they get back
    is not the one they uploaded, and the next person comparing checksums deserves
    to know why.
    """
    if not layout.needs_repack:
        return ""
    wrappers = ", ".join(repr(w) for w in layout.wrappers) or "a sub-folder"
    carried = (
        f" {layout.carried} other file{'' if layout.carried == 1 else 's'} kept as they were."
        if layout.carried
        else ""
    )
    return (
        f"The cells were inside {wrappers}, where ATAK would not have found them. "
        f"They have been moved to the top of the archive.{carried}"
    )


@router.post("/policies/dted/upload")
def upload_policy_dted(
    file: UploadFile = File(...),
    name: str = Form(default=""),
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """Take a DTED archive chosen inside a policy editor and hand back its id (W93).

    ⚠️ **Sorted out here because the failure is silent on the device.** ATAK
    unpacks DTED flat into one directory and looks nowhere else, so terrain buried
    a level down extracts perfectly, puts every file on disk, and shows nothing.
    No log says so afterwards.

    **W94 repacks rather than refuses.** A nested archive is what right-clicking a
    DTED folder in Windows produces, so it is the normal case, not an error. The
    cells are moved to the top here — at upload, on the server — which keeps the
    stored archive identical to what has to land on disk and leaves every fielded
    agent correct without an update.
    """
    try:
        data = uploads.read_capped(file.file, settings.max_upload_bytes)
    except uploads.UploadTooLarge:
        return JSONResponse(
            {"error": f"upload exceeds {settings.max_upload_bytes} bytes"}, status_code=413
        )
    if not data:
        return JSONResponse({"error": "the uploaded file is empty"}, status_code=422)
    try:
        layout = dted.plan(data)
    except dted.DtedError as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)

    chosen_name = (name or "").strip() or (file.filename or "DTED")
    try:
        if layout.needs_repack:
            # Streamed through a temp file: the sample inflates to 1.75 GB, and
            # holding that as bytes to hand to `ingest_file` would double it.
            with tempfile.TemporaryFile() as repacked:
                dted.repack(io.BytesIO(data), repacked, layout)
                repacked.seek(0)
                managed = file_service.ingest_stream(
                    session,
                    storage,
                    repacked,
                    name=chosen_name,
                    original_filename=file.filename or "dted.zip",
                    media_type="application/zip",
                )
        else:
            managed = file_service.ingest_file(
                session,
                storage,
                data,
                name=chosen_name,
                original_filename=file.filename or "dted.zip",
                media_type="application/zip",
            )
        session.commit()
    except file_service.FileError as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)

    return JSONResponse(
        {
            "id": str(managed.id),
            "name": managed.name,
            "summary": layout.archive.summary,
            "repacked": layout.needs_repack,
            "note": _dted_repack_note(layout),
        }
    )


@router.post("/policies/web-filter/test")
def test_web_filter(
    host: str = Form(default=""),
    allowlist: str = Form(default=""),
    blocklist: str = Form(default=""),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """What the lists on the page would do to one site (W369).

    The lists come from the form as typed, saved or not, and go through the
    same normalising and the same precedence as a saved policy, so the Test box
    can never disagree with what is stored.
    """
    def lines(text: str) -> list[str]:
        stripped = (line.strip() for line in text.splitlines())
        return [line for line in stripped if line and not line.startswith("#")]

    try:
        allow = web_filter_rules.normalize_all(lines(allowlist))
        block = web_filter_rules.normalize_all(lines(blocklist))
        name = web_filter_rules.host_of(host)
    except web_filter_rules.RuleError as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)
    verdict = web_filter_rules.evaluate(name, allow, block)
    return JSONResponse(
        {"host": name, "allowed": verdict.allowed, "rule": verdict.rule, "source": verdict.source}
    )


@router.post("/policies/tak-cert/upload")
def upload_tak_cert(
    file: UploadFile = File(...),
    kind: str = Form(...),
    password: str = Form(default=""),
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """Check and store a TAK Server certificate chosen in the policy editor (W365).

    The password comes with the file because a `.p12` cannot be checked without
    it, and a wrong one is far cheaper to hear about here than as a connection
    that never comes up. It is **not** stored by this route: the editor keeps it
    in the form, and the policy save stores it with the connection.

    Returns the digest the policy references and a description to show beside
    the control. An id-style JSON answer, like the other editor uploads, so the
    unsaved policy is not lost to a redirect.
    """
    if kind not in (tak_certs.TRUSTSTORE, tak_certs.CLIENT):
        return JSONResponse({"error": "unknown certificate kind"}, status_code=422)
    try:
        data = uploads.read_capped(file.file, tak_certs.MAX_P12_BYTES)
    except uploads.UploadTooLarge:
        return JSONResponse(
            {"error": "this file is far larger than a TAK certificate file (.p12)"},
            status_code=413,
        )
    try:
        digest, info = tak_certs.ingest(session, storage, data, password, expect=kind)
    except tak_certs.CertError as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)
    session.commit()
    return JSONResponse(
        {
            "sha256": digest,
            "kind": info.kind,
            "description": info.describe(),
            "not_after": info.not_after.isoformat(),
        }
    )


@router.post("/policies/app-config-file/upload")
def upload_app_config_file(
    file: UploadFile = File(...),
    key: str = Form(default=""),
    password: str = Form(default=""),
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """A file for an app configuration setting, such as TAK Beacon's
    `client_p12_base64` (W392).

    Returns the reference the setting holds. The device receives the file's
    base64 in its place; nothing shown to a person ever carries the bytes. The
    password is only used to check a .p12 here: the policy stores it in its
    own setting, as the app asks.
    """
    from app.services import app_config_files

    try:
        data = uploads.read_capped(file.file, app_config_files.MAX_BYTES)
    except uploads.UploadTooLarge:
        return JSONResponse(
            {"error": f"settings take files up to {app_config_files.MAX_BYTES // 1024} KB"},
            status_code=413,
        )
    try:
        stored = app_config_files.store(
            session, storage, data, name=file.filename or "file", key=key,
            # W571: the entry's stored password, when its box was left blank.
            password=app_config_secrets.secret_of(password),
        )
    except app_config_files.FileError as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)
    session.commit()
    return JSONResponse(
        {"reference": stored.reference, "name": stored.name, "description": stored.description}
    )


@router.post("/policies/data-package/upload")
def upload_policy_data_package(
    file: UploadFile = File(...),
    name: str = Form(default=""),
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """Take a package chosen inside a policy editor and hand back its id (W91).

    Returns the id rather than redirecting because the policy has not been saved
    yet — the form holds the id until the operator commits the whole thing. The
    same shape as the wallpaper upload W46 introduced, for the same reason: a
    redirect here would discard every unsaved change on a page that holds an
    entire policy.

    ⚠️ Ingested **into the library** (`in_library` left true), unlike the
    wallpaper. The operator asked for these to reach the Content section: a data
    package is fleet content someone may want to reuse or inspect, not an asset
    private to one policy.
    """
    try:
        data = uploads.read_capped(file.file, settings.max_upload_bytes)
    except uploads.UploadTooLarge:
        return JSONResponse(
            {"error": f"upload exceeds {settings.max_upload_bytes} bytes"}, status_code=413
        )
    if not data:
        return JSONResponse({"error": "the uploaded file is empty"}, status_code=422)
    original = file.filename or "package.zip"
    try:
        # ⚠️ Duplicates first (W344): an identical file is refused, the same
        # package with new contents is staged and the page asks the operator.
        _, wanted, conflict = dp_conflicts.classify(session, storage, data, name=name)
        if conflict is not None and conflict.kind == dp_conflicts.IDENTICAL:
            session.commit()  # a UID read for the check is worth keeping
            return JSONResponse({"error": dp_conflicts.identical_message(conflict),
                                 "duplicate": "identical"}, status_code=409)
        if conflict is not None:
            token = dp_conflicts.stage(settings.cache_dir, data, name=name,
                                       original_filename=original)
            session.commit()
            return JSONResponse(dp_conflicts.conflict_json(conflict, wanted, token),
                                status_code=409)
        package = data_package_service.ingest_upload(
            session,
            storage,
            data,
            name=name,
            original_filename=original,
        )
        session.commit()
    except mission_package.DataPackageError as exc:
        # The validator's own words: the operator is standing here, and "rejected"
        # on its own sends them hunting for a fault that may not be in the file.
        return JSONResponse({"error": str(exc)}, status_code=422)
    except file_service.FileError as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)

    # The manifest's own content count, so the confirmation says what was
    # accepted rather than merely that something was.
    manifest = data_package_service.manifest_of(storage, package)
    return JSONResponse(
        {
            "id": str(package.id),
            "name": package.name,
            "contents": manifest.content_count if manifest else 0,
        }
    )


@router.post("/content/data-package/resolve")
def resolve_data_package_conflict(
    token: str = Form(default=""),
    decision: str = Form(default=""),
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """The operator's answer to "this package is already in the library" (W344).

    `replace` swaps the existing entry's contents (its id, name and policies
    stay; devices on those policies receive the new version once), `keep` adds it
    as "Name (1)", `skip` adds nothing. The upload was staged when the question
    was asked, so nothing is sent twice.

    ⚠️ **The collision is looked up again**, not trusted from the question: in
    the minutes the operator took, the old package may have been deleted, or
    renamed, or an identical copy added.
    """
    if decision not in ("replace", "keep", "skip"):
        return JSONResponse({"error": "choose replace, keep or skip"}, status_code=422)
    if decision == "skip":
        dp_conflicts.discard(settings.cache_dir, token)
        return JSONResponse({"skipped": True})
    try:
        data, meta = dp_conflicts.take(settings.cache_dir, token)
    except dp_conflicts.StagedUploadGone as exc:
        return JSONResponse({"error": str(exc)}, status_code=410)
    name = meta.get("name") or ""
    original = meta.get("original_filename") or "package.zip"
    try:
        _, wanted, conflict = dp_conflicts.classify(session, storage, data, name=name)
        if conflict is not None and conflict.kind == dp_conflicts.IDENTICAL:
            return JSONResponse({"error": dp_conflicts.identical_message(conflict),
                                 "duplicate": "identical"}, status_code=409)
        replaced = False
        if decision == "replace" and conflict is not None:
            package = dp_conflicts.replace(session, storage, conflict.existing, data,
                                           original_filename=original)
            replaced = True
        else:
            package = data_package_service.ingest_upload(
                session, storage, data,
                name=conflict.suggested_name if (decision == "keep" and conflict) else name,
                original_filename=original,
            )
        session.commit()
    except mission_package.DataPackageError as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)
    except file_service.FileError as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)
    if replaced:
        # Every device on a policy naming it sees new contents for the same entry.
        eff.invalidate_all(session)
        session.commit()
    manifest = data_package_service.manifest_of(storage, package)
    return JSONResponse({
        "id": str(package.id),
        "name": package.name,
        "contents": manifest.content_count if manifest else 0,
        "replaced": replaced,
        "used_by": conflict.used_by if (replaced and conflict) else 0,
    })


@router.post("/policies/data-package/create")
async def create_policy_data_package(
    request: Request,
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
    identity: AdminIdentity = Depends(admin_required),
) -> JSONResponse:
    """Build a package from loose files, without leaving the policy editor (W91)."""
    form = await request.form()
    name = str(form.get("name") or "").strip()
    description = str(form.get("description") or "").strip()

    payloads: list[tuple[str, bytes]] = []
    total = 0
    for upload in form.getlist("files"):
        if not isinstance(upload, StarletteUploadFile):
            continue
        # ⚠️ The *remaining* budget, not the per-file cap. Ten files of
        # 300 MB each is the same denial of service as one file of 3 GB, and
        # checking each against the full cap would wave it through.
        try:
            content = await uploads.read_capped_async(
                upload, settings.max_upload_bytes - total
            )
        except uploads.UploadTooLarge:
            return JSONResponse(
                {"error": f"the package exceeds {settings.max_upload_bytes} bytes"},
                status_code=413,
            )
        if not content:
            # An empty file input is a row the operator added and left blank, not
            # an error worth refusing the whole package for.
            continue
        total += len(content)
        payloads.append((upload.filename or "file", content))

    def finish() -> JSONResponse:
        # W528b: the database work runs in a worker thread, never on the loop.
        try:
            package = data_package_service.create(
                session, storage, name=name, files=payloads, description=description or None
            )
            session.commit()
        except mission_package.DataPackageError as exc:
            return JSONResponse({"error": str(exc)}, status_code=422)
        except file_service.FileError as exc:
            return JSONResponse({"error": str(exc)}, status_code=422)

        manifest = data_package_service.manifest_of(storage, package)
        return JSONResponse(
            {
                "id": str(package.id),
                "name": package.name,
                "contents": manifest.content_count if manifest else 0,
            }
        )

    return await run_in_threadpool(finish)


@router.post("/content/data-package/upload")
def upload_data_package_form(
    name: str = Form(default=""),
    description: str = Form(default=""),
    file: list[UploadFile] = File(...),
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Take already-built ATAK data packages, each checked before it is catalogued (W91).

    ⚠️ **Validated here rather than at delivery.** A zip ATAK will not import
    fails on a tablet as nothing happening at all — no error, no import, no
    trace. The operator is standing in front of this form, so this is the only
    place the refusal can actually reach them.

    **Several at once (W343).** The page sends a bulk upload one file at a time
    through the JSON route, so each gets its own progress and verdict; this is
    the same thing for a browser running no script. Each package stands alone:
    one refused does not stop the rest, and each accepted one is committed as
    it goes. The name field is for a single package; several are each named
    from their own manifest.
    """
    files = [f for f in file if f.filename]
    if not files:
        return _redirect("/content?error=the+uploaded+file+is+empty")
    single = len(files) == 1
    added: list[str] = []
    refused: list[str] = []
    for upload in files:
        label = upload.filename or "package.zip"
        try:
            data = uploads.read_capped(upload.file, settings.max_upload_bytes)
        except uploads.UploadTooLarge:
            refused.append(f"{label}: upload exceeds {settings.max_upload_bytes} bytes")
            continue
        if not data:
            refused.append(f"{label}: the uploaded file is empty")
            continue
        try:
            # W344: with no script on the page there is nobody to ask, so a
            # duplicate is refused here with the way to do it from the page.
            _, wanted, conflict = dp_conflicts.classify(
                session, storage, data, name=name if single else "")
            if conflict is not None:
                session.commit()
                message = (dp_conflicts.identical_message(conflict)
                           if conflict.kind == dp_conflicts.IDENTICAL else
                           dp_conflicts.describe(conflict, wanted) +
                           " Upload it from this page in a browser with scripts on to "
                           "replace it or keep both, or delete the existing one first.")
                refused.append(f"{label}: {message}" if not single else message)
                continue
            package = data_package_service.ingest_upload(
                session,
                storage,
                data,
                name=name if single else "",
                original_filename=label,
                description=(description or None) if single else None,
            )
            session.commit()
            added.append(package.name)
        except (mission_package.DataPackageError, file_service.FileError) as exc:
            session.rollback()
            refused.append(f"{label}: {exc}" if not single else str(exc))

    if single:
        if refused:
            return _redirect(f"/content?error={_quote(refused[0])}")
        return _redirect(f"/content?created={_quote(added[0])}")
    if refused:
        summary = f"Added {len(added)} of {len(files)} data packages. Refused — " + "; ".join(refused)
        return _redirect(f"/content?error={_quote(summary)}")
    return _redirect(f"/content?created={_quote(', '.join(added))}")


@router.post("/content/data-package/create")
async def create_data_package_form(
    request: Request,
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Build a data package out of loose files (W91).

    Read from the raw form rather than typed parameters because the file field is
    repeated, and the count is the operator's choice.
    """
    form = await request.form()
    name = str(form.get("name") or "").strip()
    description = str(form.get("description") or "").strip()

    # ⚠️ `starlette`'s UploadFile, not FastAPI's. FastAPI's is a *subclass*, and
    # `request.form()` yields the base class — so an isinstance check against the
    # subclass silently matches nothing and the package looks empty. It fails as
    # "a data package needs at least one file" while the operator is looking at
    # the files they just attached.
    # Named `attached`, not `uploads`: `app.api.uploads` is imported at module
    # level and a local of that name shadows it, which fails as an
    # AttributeError on a list halfway through building a package.
    attached = [u for u in form.getlist("files") if isinstance(u, StarletteUploadFile)]
    payloads: list[tuple[str, bytes]] = []
    total = 0
    for upload in attached:
        # ⚠️ The *remaining* budget, not the per-file cap — see the note on the
        # JSON variant of this loop.
        try:
            content = await uploads.read_capped_async(
                upload, settings.max_upload_bytes - total
            )
        except uploads.UploadTooLarge:
            return _redirect(
                f"/content?error={_quote(f'the package exceeds {settings.max_upload_bytes} bytes')}"
            )
        if not content:
            # A file input left empty submits as a zero-byte part; it is not an
            # error, it is a row the operator did not fill in.
            continue
        total += len(content)
        payloads.append((upload.filename or "file", content))

    def finish() -> RedirectResponse:
        # W528b: the database work runs in a worker thread, never on the loop.
        try:
            package = data_package_service.create(
                session, storage, name=name, files=payloads, description=description or None
            )
            session.commit()
        except mission_package.DataPackageError as exc:
            return _redirect(f"/content?error={_quote(str(exc))}")
        except file_service.FileError as exc:
            return _redirect(f"/content?error={_quote(str(exc))}")
        return _redirect(f"/content?created={_quote(package.name)}")

    return await run_in_threadpool(finish)


@router.post("/content/{file_id}/edit")
def edit_content_form(
    file_id: uuid.UUID,
    name: str = Form(default=""),
    description: str = Form(default=""),
    default_dest_path: str = Form(default=""),
    default_persist: str = Form(default="inherit"),
    default_extract: str = Form(default=""),
    default_extract_to: str = Form(default=""),
    default_overwrite: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    managed = session.get(ManagedFile, file_id)
    if managed is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "file not found")

    if name.strip():
        managed.name = name.strip()
    managed.description = description or None
    managed.default_dest_path = default_dest_path.strip() or None
    managed.default_persist = {"yes": True, "no": False}.get(default_persist)
    managed.default_extract = True if default_extract == "true" else None
    managed.default_extract_to = default_extract_to.strip() or None
    managed.default_overwrite = default_overwrite or None
    session.commit()
    return _redirect("/content")


@router.post("/content/{file_id}/visibility")
def set_package_visibility(
    file_id: uuid.UUID,
    visible: str = Form(default=""),
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Show or hide a data package's overlays when ATAK imports it (W349).

    Rewrites `visible` on every overlay in the manifest. The library entry keeps
    its id, name and policies; its contents change, so devices on those policies
    receive it once more.
    """
    managed = session.get(ManagedFile, file_id)
    if managed is None or not managed.is_data_package:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "data package not found")
    if visible not in ("true", "false"):
        return _redirect(f"/content?error={_quote('choose show or hide')}")
    try:
        changed = data_package_service.set_visibility(
            session, storage, managed, visible == "true"
        )
    except mission_package.DataPackageError as exc:
        return _redirect(f"/content?error={_quote(f'{managed.name}: {exc}')}")
    except OSError:
        return _redirect(
            f"/content?error={_quote(f'{managed.name}: the stored package could not be read')}"
        )
    if changed:
        eff.invalidate_all(session)
    session.commit()
    return _redirect(f"/content#package-{managed.id}")


@router.post("/content/{file_id}/delete")
def delete_content_form(
    file_id: uuid.UUID,
    session: Session = Depends(get_db),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    managed = session.get(ManagedFile, file_id)
    if managed is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "file not found")

    refs = content_admin.references(session, file_id)
    if refs:
        names = ", ".join(sorted({r.policy_name for r in refs}))
        return _redirect(
            f"/content?error={_quote(f'remove it from {names} before deleting')}"
        )

    file_service.delete_file(session, storage, managed)
    eff.invalidate_all(session)
    session.commit()
    return _redirect("/content")


# --------------------------------------------------------------------------- #
# Reports (W7)
# --------------------------------------------------------------------------- #


@router.get("/reports", response_class=HTMLResponse)
def reports_page(
    request: Request,
    identity: AdminIdentity = Depends(admin_required),
    gate: Gate = Depends(get_gate),
) -> HTMLResponse:
    return _render(
        request,
        "reports.html",
        identity=identity,
        # W495: only the reports this administrator may open.
        reports=[r for r in report_service.REPORTS.values() if gate.may(r.needs)],
    )


@router.get("/reports/{key}")
def report_view(
    key: str,
    request: Request,
    format: str = "",
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
    gate: Gate = Depends(get_gate),
    scope: DeviceScope = Depends(get_device_scope),
):
    report = report_service.get(key)
    if report is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown report")
    gate.require(report.needs)

    columns, rows = report.build(session, scope)

    if format == "csv":
        return Response(
            content=report_service.to_csv(columns, rows),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{key}.csv"'},
        )

    return _render(
        request,
        "report.html",
        identity=identity,
        report=report,
        columns=columns,
        rows=rows,
    )


# --------------------------------------------------------------------------- #
# Admin — certificates, integration settings, custom attributes (W8)
# --------------------------------------------------------------------------- #


def get_ca_for_console() -> CertificateAuthority | None:
    """The CA as the console should describe it, or None if it cannot be read.

    ⚠️ Never raises. A deployment mid-ceremony — root key removed, intermediate
    not yet issued — must still render the page that explains what to do about it.
    """
    from app.config import get_settings as _settings

    try:
        s = _settings()
        return CertificateAuthority.load_or_create(
            Path(s.pki_dir),
            common_name=s.ca_common_name,
            validity_days=s.ca_validity_days,
        )
    except Exception:
        return None


def _issuing_ca_panel(ca: "CertificateAuthority | None", pki_dir) -> dict:
    """What is signing device certificates, how long it has left, and — the
    question S-2 actually turns on — whether the root key is still here.

    ⚠️ `root_key_on_server` is read from the **file**, never inferred from
    `is_split`. The two come apart in the one state that matters: an operator who
    issued the intermediate and did not delete `ca.key` has a split chain and a
    ten-year root still sitting on the box.
    """
    root_present = ca_module.root_key_on_server(pki_dir)
    if ca is None:
        return {"issuing_known": False, "root_key_on_server": root_present}

    certificate = ca.certificate
    expires = certificate.not_valid_after_utc
    days_left = (expires - datetime.now(timezone.utc)).days
    anchors = ca.trusted
    return {
        "issuing_known": True,
        "issuing_name": certificate.subject.rfc4514_string(),
        "issuing_expires": expires,
        "issuing_days_left": days_left,
        # ⚠️ Warn in months, not days. Reissuing needs the offline root fetched
        # from wherever it was put, which is not a same-afternoon task.
        "issuing_warn": days_left < 180,
        "is_split": len(anchors) > 1,
        "trust_anchors": len(anchors),
        "root_key_on_server": root_present,
    }


@router.get("/admin", response_class=HTMLResponse)
def admin_page(
    request: Request,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> HTMLResponse:
    certs = list(
        session.execute(
            select(DeviceCertificate, Device.serial_number)
            .join(Device, DeviceCertificate.device_id == Device.id)
            .order_by(DeviceCertificate.issued_at.desc())
        )
    )
    groups = [
        {
            "group": group,
            "current": settings_store.group_values(session, key),
        }
        for key, group in settings_store.GROUPS.items()
    ]
    # W399: the Agency Name box starts as the agency ATLAS was installed for,
    # and the generic agreement is previewed with whatever name it holds.
    from app.services import eula as eula_service

    for grp in groups:
        if grp["group"].key == "eula":
            grp["current"][eula_service.AGENCY_KEY] = eula_service.agency_name(session)
    eula_preview = eula_service.generic_text(eula_service.agency_name(session))
    eula_template = eula_service.generic_text("")
    bypass_pin_value = bypass_pin.get_or_create(session)
    _agent = package_service.agent_build_facts(session, storage, settings.agent_package_name)
    cert_rules = cert_policy.current(session, settings)
    env_settings = {
        "TAKMDM_SERVER_URL": settings.server_url,
        "TAKMDM_ADMIN_AUTH_MODE": settings.admin_auth_mode,
        "TAKMDM_CONSOLE_ORIGIN": settings.console_origin or "(unset)",
        "TAKMDM_AGENT_PACKAGE_NAME": settings.agent_package_name,
        # W399: the value QR codes use, not the raw variable, which is
        # normally unset because the agent build supplies it.
        "TAKMDM_AGENT_SIGNATURE_CHECKSUM": provisioning.describe_signature_checksum(
            settings, _agent.signature_checksum if _agent else None),
    }
    tak_server_cas_known = tak_server_cas.load(settings.tak_ca_file)
    return _render(
        request,
        "admin.html",
        identity=identity,
        certs=certs,
        # W419: an unrevoked certificate past its end is expired, not valid.
        now=datetime.now(timezone.utc),
        ca={
            "common_name": settings.ca_common_name,
            "ca_validity_days": settings.ca_validity_days,
            # W419: editable on this page; the environment is only the default.
            "device_cert_validity_days": cert_rules.validity_days,
            "renew_within_days": cert_rules.renew_within_days,
            "cert_policy_summary": cert_rules.describe(),
            "min_validity": cert_policy.MIN_VALIDITY,
            "max_validity": cert_policy.MAX_VALIDITY,
            # ⚠️ What is actually signing, read from the CA rather than from
            # configuration. An operator needs to see the *issuer's* expiry: when
            # it passes, every device it signed stops authenticating, and the
            # configured numbers say nothing about it (W174).
            **_issuing_ca_panel(get_ca_for_console(), settings.pki_dir),
        },
        setting_groups=groups,
        # W480: whether the Knox key is current, as the fleet reports it.
        knox_key_status=knox_key_status.status(session),
        # W482: the key management panel.
        knox_admin=_knox_admin_panel(session),
        # W483: where an operator gets a key.
        knox_license_help_url=knox_key_status.LICENSE_HELP_URL,
        eula_preview=eula_preview,
        eula_template=eula_template,
        env_settings=env_settings,
        bypass_pin=bypass_pin_value,
        # W421: who has used the console today, and the latest changes.
        audit_today=audit_log.today(session, clock.configured(session)),
        audit_recent=audit_log.search(session, audit_log.Filters(), timezone.utc, page_size=15)[0],
        audit_retention_days=audit_retention.days(session),
        audit_retention_min=audit_retention.MIN_DAYS,
        reinstate_enabled=reinstatement.enabled(session),
        bypass_attempts_max=bypass_pin.MAX_ATTEMPTS,
        agent=_agent_update_panel(session, settings),
        takgov=_takgov_panel(session),
        googleplay=_googleplay_panel(session),
        attributes=attribute_service.list_attributes(session),
        # W432: built-in entries and the operator's own.
        distrusted=distrusted_cas.entries(session),
        # W453: the TAK Server CAs devices report, and any being retired.
        # W460: only this InfraTAK's TAK Server's, once InfraTAK provides them.
        tak_cas=tak_ca_retirement.fleet_cas(session, tak_server_cas_known),
        tak_cas_scoped=tak_server_cas_known is not None,
        tak_retirements=tak_ca_retirement.progress(session, storage),
        # W458/W463: whether this server can renew certificates no policy
        # manages: InfraTAK's renewal account, its token and the revoked list.
        renewal_readiness=renewal_readiness.current(),
        today=datetime.now(timezone.utc).date(),
        breach=_breach_panel(session),
        alert_recipients=alert_service.list_recipients(session),
        alert_rules_list=alert_service.list_rules(session),
        alert_catalog={
            "events": alert_rules.EVENTS,
            "units": list(alert_rules.UNITS),
            "fields": alert_rules.FIELDS,
            "operators": alert_rules.OPERATORS,
            "describe": alert_rules.describe,
            # W422. ⚠️ The TAKWERX versions are the known lines, not a live
            # read: rendering Admin must not wait on someone else's server.
            # The box takes any version written the depot's way.
            "plugin_updates": alert_rules.PLUGIN_UPDATES,
            "takwerx_versions": takwerx_source.FALLBACK_ATAK_VERSIONS,
            "tpc_products": tak_gov.PRODUCTS,
            "tpc_versions": tak_gov.PRODUCT_VERSIONS,
            "tpc_default_product": tak_gov.DEFAULT_PRODUCT,
            "tpc_default_version": tak_gov.DEFAULT_PRODUCT_VERSION,
            # W435: the fleet devices Google Play can be asked as.
            "play_devices": play_profiles.captured(session),
            # W436: each update-check rule's schedule, read in the console's zone.
            **_alert_schedule_catalog(session),
        },
        mail=_mail_panel(session, settings),
        **_form_catalogs(session),
    )


def _alert_schedule_catalog(session: Session) -> dict:
    """What the Alerts panel needs to show and edit a rule's schedule (W436)."""
    from app.services import alert_schedule

    tz = clock.configured(session)
    now = datetime.now(timezone.utc)

    def next_check(rule) -> datetime | None:
        """The next slot; `now` itself when one has come round and not yet run."""
        if alert_schedule.is_due(rule.schedule, rule.last_scheduled_run_at, now, tz):
            return now
        return alert_schedule.next_slot(rule.schedule, now, tz)

    return {
        "scheduled_kinds": alert_rules.SCHEDULED_KINDS,
        "schedule_of": alert_schedule.of,
        "describe_schedule": alert_schedule.describe,
        "next_check": next_check,
        "min_days": alert_schedule.MIN_DAYS,
        "max_days": alert_schedule.MAX_DAYS,
        "schedule_default": alert_schedule.DEFAULT,
        # The zone's name, not "PDT": a schedule outlives a daylight-saving change.
        "zone_name": getattr(tz, "key", None) or clock.DEFAULT_TIMEZONE,
    }


#: The sections Admin → Breach mode edits, in the order they are shown.
#:
#: ⚠️ The app blocklist is **not** here. It is generated from the library and
#: shown read-only — offering it as a form would invite an operator to edit a
#: value that `breach.regenerate` overwrites the next time anyone is breached,
#: which is the worst kind of control: one that appears to work.
_BREACH_SECTIONS = (
    ("breach", "What is deleted"),
    ("password", "The passcode the device is locked with"),
    ("customizations", "What the lock screen says"),
    ("tracking_fencing", "How often it reports where it is"),
    ("wallpaper", "What is shown on screen"),
)


def _breach_panel(session: Session) -> dict:
    """Admin → Breach mode: what a breached device gets, and what it destroys.

    ⚠️ The profile is created **on first view of this tab**, not on first
    breach. An operator has to be able to read and change what the button will
    do *before* pressing it — a page that said "nothing is configured" and a
    button that silently configured itself would be the same feature with the
    review step removed.
    """
    fresh = breach_service.profile(session) is None
    profile = breach_service.ensure(session)
    if fresh:
        # ⚠️ Committed, or the profile this page just created is rolled back
        # when the request's session closes and the next view creates it again —
        # for ever, with the tab reporting nothing configured each time. Only
        # when it is actually new: an unconditional commit here would also
        # persist whatever else a request happened to have pending.
        session.commit()
    specs = {
        key: (
            section.latest_version.spec
            if (section := profile_service.section_for(profile, key))
            and section.latest_version
            else {}
        )
        for key, _ in _BREACH_SECTIONS
    }
    return {
        "profile": profile,
        # Live, so the page is never showing a library that has moved on. The
        # frozen copy is written at engage time and read only by devices.
        "blocklist": breach_service.blocklist(session),
        "sections": [
            {
                "key": key,
                "heading": heading,
                "label": creator_catalog.get(key).label,
                "fields": form_schema.form_fields(creator_catalog.get(key).policy_type),
                "spec": specs[key],
            }
            for key, heading in _BREACH_SECTIONS
        ],
    }


@router.post("/admin/breach/{category_key}")
def save_breach_section_form(
    category_key: str,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Publish one section of the reserved breach profile.

    ⚠️ Only the sections this tab owns. `category_key` arrives from the URL, so
    without the check a `POST` to `/admin/breach/app_management` would let
    somebody write the blocklist by hand — and it would appear to work until the
    next engage silently regenerated it.
    """
    allowed = {key for key, _ in _BREACH_SECTIONS}
    if category_key not in allowed:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, f"{category_key!r} is not a breach setting"
        )

    profile = breach_service.ensure(session)
    category = creator_catalog.get(category_key)
    parsed = form_parse.parse_form(category.policy_type, _sync_form(request))
    try:
        profile_service.upsert_section(
            session,
            profile,
            category_key,
            parsed,
            published_by=None if identity.is_anonymous else identity.username,
        )
    except (profile_service.ProfileError, PolicyTypeError, ValueError) as exc:
        session.rollback()
        return _redirect(f"/admin?error={_quote(str(exc))}#tab-breach")
    session.commit()
    audit.describe(request, "breach.configured", f"Changed breach mode's {category.label} settings",
                   target_type="policy", target_id=profile.id)
    return _redirect(f"/admin?saved={_quote(category.label)}#tab-breach")


def _mail_panel(session: Session, settings: Settings) -> dict:
    """What Admin -> Email needs to grey itself out honestly (W194).

    ⚠️ The template cannot work any of this out. It has the stored settings
    and nothing else — not whether the operator is inheriting, not what the
    relay's address is, and certainly not whether the relay exists.
    """
    config = mail.effective_config(session, settings)
    return {
        "inheriting": config.inherited,
        # ⚠️ Whether anything will actually be sent. `alerts.notify` discards
        # alerts outright when this is false, so the page has to say so -- a
        # box with the relay running and nothing selected looks fine otherwise.
        "configured": config.configured,
        # The InfraTAK relay handed this deployment its settings, so ticking
        # the box above would be enough. Same inference as below, inverted.
        "relay_offered": bool(settings.infratak_mail_from.strip()),
        # What the greyed boxes show. Only the values that are genuinely
        # InfraTAK's: a blank one leaves the box grey and empty, which is what
        # the operator asked for and is also the truthful rendering.
        "shown": {
            "smtp.host": config.host,
            "smtp.port": str(config.port) if config.port else "",
            "smtp.from_address": config.from_address,
        },
        # ⚠️ An **inference**, not a check. A blank from-address means the
        # module has never pushed relay settings into this deployment, which is
        # good evidence the relay was never deployed — and is also what a stale
        # `.env` looks like on a box where the relay was set up *after* ATLAS.
        # The definitive answer is whether port 25 answers, which is a socket
        # this page deliberately does not open on every render.
        "looks_unconfigured": not settings.infratak_mail_from.strip(),
    }


def _googleplay_panel(session: Session) -> dict:
    from app.services import fleet_download, gms_fetcher, google_play_link, play_runs, play_schedule, staged_release

    link = google_play_link.get(session)
    session.commit()  # the row is created lazily on first view
    # ⚠️ The token itself is never part of this. The console shows *that* one is
    # held, never its value — there is no reason to render a durable credential
    # back into a page.
    return {
        "link": link,
        # The picker's options. Grouped by architecture rather than by maker,
        # because that is the half of the choice that can silently fetch the
        # wrong binary.
        "profiles": google_play_link.profiles_by_architecture(),
        "default": google_play_link.DEFAULT_DEVICE,
        # W312: the per-download picker. The Flagship first, then every model a
        # fleet device has reported; Type -> Manufacturer -> Model in the page.
        "choices": play_profiles.choices(session),
        "captured": len(play_profiles.captured(session)),
        "flagship": play_profiles.FLAGSHIP,
        # W517: what the "Keep Google Play services updated" job last found.
        "gms": gms_fetcher.status_rows(session),
        # W519: Update All Play Apps and "All my models".
        "fleet_models": len(fleet_download.fleet_models(session)),
        "play_apps": len(fleet_download.play_packages(session)),
        "pin_notices": pin_check.policies_needing_edit(session),
        # W519 C6: the newest Play update run, shown live under the button.
        "run": play_runs.as_json(play_runs.latest(session)),
        # W523: Update All Play Apps on a schedule.
        "schedule": play_schedule.view(session, datetime.now(timezone.utc), clock.configured(session)),
        # W523 C2: the test group and its days, and every group to choose from.
        "test_group_id": play_schedule.get(session).test_group_id,
        "release_after_days": play_schedule.get(session).release_after_days or 3,
        "groups": list(session.scalars(select(DeviceGroup).order_by(DeviceGroup.name))),
        "staged": staged_release.statuses(session),
    }


# ⚠️ `/admin/google-play/device` is gone (W313). The device is chosen per
# download on Apps → Google Play; an account-wide default was a second answer
# to the same question, and it was the one searches were silently using.


@router.post("/admin/google-play/link")
def google_play_link_form(
    request: Request,
    email: str = Form(...),
    oauth_token: str = Form(...),
    session: Session = Depends(get_db),
    vault: TokenVault = Depends(get_token_vault),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Spend the one-time token for a durable one and seal it (W99)."""
    from app.services import google_play_link

    try:
        google_play_link.link_account(
            session,
            vault,
            email=email,
            oauth_token=oauth_token,
            # Not a choice any more (W313); recorded for the row's sake only.
            device_profile=google_play_link.DEFAULT_DEVICE,
            linked_by=getattr(identity, "subject", None),
        )
        session.commit()
    except google_play_link.GooglePlayLinkError as exc:
        # Committed even on failure: `last_error` is the useful part, and the
        # oauth token is spent either way, so losing the explanation would leave
        # the operator retrying a value that cannot work.
        session.commit()
        return _redirect(f"/admin?tab=googleplay&play_error={_quote(str(exc))}")

    # ⚠️ The account, never the token.
    audit.describe(request, "integration.google_play_linked", f"Linked Google Play account {email.strip()}")
    return _redirect("/admin?tab=googleplay&play_linked=1")


@router.post("/admin/google-play/unlink")
def google_play_unlink_form(
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    from app.services import google_play_link

    google_play_link.unlink(session)
    session.commit()
    audit.describe(request, "integration.google_play_unlinked", "Unlinked the Google Play account")
    return _redirect("/admin?tab=googleplay&play_unlinked=1")


@router.post("/admin/google-play/schedule")
def google_play_schedule_form(
    request: Request,
    enabled: str = Form(default=""),
    time_of_day: str = Form(default="03:00"),
    every_days: str = Form(default="1"),
    test_group_id: str = Form(default=""),
    release_after_days: str = Form(default="3"),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """W523: Update All Play Apps on a schedule (issue #16), and its test group (C2)."""
    from app.services import alert_schedule, play_schedule

    try:
        group_id = uuid.UUID(test_group_id) if test_group_id else None
        days = int(release_after_days or 3)
        if not 1 <= days <= 30:
            raise ValueError
    except ValueError:
        return _redirect("/admin?tab=googleplay&play_schedule_error="
                         + _quote("the test days must be a whole number from 1 to 30") + "#play-schedule")
    if group_id is not None and session.get(DeviceGroup, group_id) is None:
        return _redirect("/admin?tab=googleplay&play_schedule_error=" + _quote("that group no longer exists")
                         + "#play-schedule")

    tz = clock.configured(session)
    today = datetime.now(timezone.utc).astimezone(tz).date()
    try:
        row = play_schedule.save(session, enabled=bool(enabled),
                                 raw={"time": time_of_day, "every_days": every_days}, today=today)
    except alert_schedule.ScheduleError as exc:
        session.rollback()
        return _redirect("/admin?tab=googleplay&play_schedule_error=" + _quote(str(exc)) + "#play-schedule")
    row.test_group_id, row.release_after_days = group_id, days
    session.commit()
    audit.describe(request, "integration.google_play_schedule",
                   ("Scheduled Update All Play Apps: " + alert_schedule.describe(row.schedule))
                   if row.enabled else "Turned off scheduled Update All Play Apps")
    return _redirect("/admin?tab=googleplay&play_schedule_saved=1#play-schedule")


def _takgov_panel(session: Session) -> dict:
    link = tak_gov_link.get(session)
    session.commit()  # the row is created lazily on first view
    remaining = None
    if link.code_expires_at:
        remaining = max(
            0, int((link.code_expires_at - datetime.now(timezone.utc)).total_seconds())
        )
    return {"link": link, "expires_in_seconds": remaining}


@router.post("/admin/takgov/start")
def takgov_start_form(
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    try:
        tak_gov_link.start(session)
    except tak_gov.TakGovError as exc:
        return _redirect(f"/admin?error={_quote(str(exc))}#tab-takgov")
    session.commit()
    return _redirect("/admin#tab-takgov")


@router.post("/admin/takgov/poll")
def takgov_poll_form(
    session: Session = Depends(get_db),
    vault: TokenVault = Depends(get_token_vault),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """One poll, driven by the operator saying they have entered the code.

    Deliberately not a background loop. The device-code window is about three
    minutes and the operator is standing right there, so a button is honest about
    what is happening and adds no long-lived task to babysit. If they press it
    early, `authorization_pending` leaves the link exactly as it was.
    """
    tak_gov_link.poll(
        session, vault, linked_by=None if identity.is_anonymous else identity.username
    )
    session.commit()
    return _redirect("/admin#tab-takgov")


@router.post("/admin/takgov/unlink")
def takgov_unlink_form(
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    tak_gov_link.unlink(session)
    session.commit()
    audit.describe(request, "integration.takgov_unlinked", "Unlinked the tak.gov account")
    return _redirect("/admin?unbound=1#tab-takgov")


def _agent_update_panel(session: Session, settings: Settings) -> dict:
    """Everything the Agent updates tab shows.

    ``published_uploaded`` is reported rather than assumed: deleting the build a
    setting points at silently stops every offer, and that is exactly the kind of
    quiet nothing this feature must never do without saying so.
    """
    package_name = settings.agent_package_name
    builds = agent_update_service.versions(session, package_name)
    status = agent_update_service.rollout(session)
    published = next((v for v in builds if v.version_code == status.published), None)
    devices = list(
        session.scalars(
            select(Device)
            .where(Device.enrollment_state == EnrollmentState.ENROLLED)
            .order_by(Device.agent_version_code.is_(None).desc(), Device.agent_version_code)
        )
    )
    return {
        "package_name": package_name,
        "versions": builds,
        "rollout": status,
        "published_name": published.version_name if published else None,
        "published_uploaded": published is not None,
        "devices": devices,
        # ⚠️ An APK this release ships that the library refused. Until W188 the
        # only trace was a line in `docker logs`, so an operator who changed the
        # signing key saw a console calling the *old* agent current, with no
        # error anywhere and no reason to look.
        "refused": package_service.shipped_but_refused(session, settings.seed_dir),
    }


@router.post("/admin/agent/publish")
def publish_agent_build_form(
    request: Request,
    version_code: str = Form(default=""),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Aim the fleet at an agent build, or (with a blank code) at nothing."""
    raw = version_code.strip()
    if not raw:
        agent_update_service.publish(
            session, None, updated_by=None if identity.is_anonymous else identity.username
        )
        session.commit()
        audit.describe(request, "agent.unpublished", "Stopped offering an agent update to the fleet")
        return _redirect("/admin?saved=agent#tab-agent")

    try:
        wanted = int(raw)
    except ValueError:
        return _redirect(f"/admin?error={_quote('agent versionCode must be a number')}#tab-agent")

    # Refuse to publish a build that is not in the library. The offer would be
    # dropped silently at every check-in, which looks identical to a fleet that
    # is simply slow to come back.
    if not any(v.version_code == wanted for v in agent_update_service.versions(
        session, settings.agent_package_name
    )):
        detail = f"no {settings.agent_package_name} build {wanted} has been uploaded"
        return _redirect(f"/admin?error={_quote(detail)}#tab-agent")

    agent_update_service.publish(
        session, wanted, updated_by=None if identity.is_anonymous else identity.username
    )
    session.commit()
    audit.describe(request, "agent.published", f"Offered agent build {wanted} to the fleet")
    return _redirect("/admin?saved=agent#tab-agent")


@router.post("/admin/mail/probe")
def probe_mail_relay_form(
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Open a socket to the configured relay and report what answered (W194).

    ⚠️ **On a button, never on page render.** A page that opens a socket
    every time it loads is a page that hangs whenever the relay host is busy or
    silent — and Admin is the page an operator reaches for when something is
    already wrong.

    ⚠️ The wording of the result matters as much as the result. This proves
    a relay answered and greeted us as a mail server. It does not prove mail
    will arrive, and nothing in ATLAS sends any.
    """
    settings = get_settings()
    result = mail.probe(mail.effective_config(session, settings))
    key = "relay_ok" if result.reachable else "relay_bad"
    return _redirect(f"/admin?{key}={_quote(result.detail)}#tab-smtp")


@router.post("/admin/knox/deactivate")
def deactivate_knox(
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """W482: deactivate the Knox key on every device, then switch Knox off.

    Devices are told to deactivate; Knox switches off when none reports the
    key, or after 24 hours (operator-approved). The key stays saved.
    """
    if not knox_license.enabled(session) or not knox_license.configured_key(session):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Samsung Knox is not on with a key")
    knox_license.start_deactivation(session, datetime.now(timezone.utc),
                                    updated_by=None if identity.is_anonymous else identity.username)
    eff.invalidate_all(session)
    session.commit()
    audit.describe(request, "settings.knox.deactivate", "Started Knox license deactivation on every device")
    return _redirect("/admin?saved=knox#tab-knox")


@router.post("/admin/knox/use-shipped-key")
def use_shipped_knox_key(
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """W536: drop this instance's own Knox key and use the one ATLAS ships with.

    Devices activate the shipped key, then retire the dropped one (W482).
    """
    who = None if identity.is_anonymous else identity.username
    if not knox_license.use_shipped_key(session, updated_by=who):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "There is no key of your own to replace")
    eff.invalidate_all(session)
    session.commit()
    audit.describe(request, "settings.knox.use_shipped_key",
                   "Switched Samsung Knox to the license key that ships with ATLAS")
    return _redirect("/admin?saved=knox#tab-knox")


@router.post("/admin/settings/{group_key}")
def save_admin_settings_form(
    group_key: str,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    if group_key not in settings_store.GROUPS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown settings group")
    form = _sync_form(request)
    fields = settings_store.GROUPS[group_key].fields
    values = {f.key: (form.get(f.key) or "") for f in fields}
    # Checkboxes: present means "on".
    for f in fields:
        if f.kind == "bool":
            values[f.key] = "true" if form.get(f.key) else ""
    # W482: the key being replaced is remembered, so each device retires it
    # once the new key is in force there; an older key may also be named.
    knox_key_before = knox_license.configured_key(session) if group_key == knox_license.SETTINGS_GROUP else ""

    # ⚠️ **A `disabled` input submits nothing, and this group greys most of
    # itself out** (W194). While ATLAS is inheriting InfraTAK's relay the six
    # SMTP fields render disabled, so they arrive absent — and the loop above
    # turns absent into `""`, which would quietly erase the operator's own mail
    # server the first time they pressed Save on a page they had not edited.
    #
    # Those settings are precisely what ATLAS falls back to when the toggle goes
    # off again, so absent has to mean "unchanged" here.
    #
    # ⚠️ **Keyed on what was *stored*, not on what was submitted**, and the
    # difference is the whole point. The first version asked whether the
    # incoming payload was inheriting — which is false on the one submit that
    # needs these settings most: unticking the box. The fields are still
    # disabled in that page's DOM, so they arrive absent, and the operator's own
    # server would be wiped by the very click meant to return to it. Found by a
    # test that replayed what a browser actually sends.
    #
    # A field that is *present* and empty is still an operator clearing it, so
    # only absent keys are filled.
    #
    # ⚠️ The `group_key == "smtp"` test is **scoping, not the safety**, and a
    # mutation sweep proves it: removing it changes nothing, because the lookup
    # below is already the smtp group and no other group shares a key with it.
    # What would be dangerous is widening the *lookup* to `group_key` — then
    # "absent means unchanged" would apply everywhere, and an unchecked checkbox
    # is absent in every group, so no boolean setting in the console could ever
    # be turned off again.
    if group_key == "smtp" and mail.inheriting(session):
        stored = settings_store.group_values(session, "smtp")
        for f in fields:
            if f.key != mail.INHERIT_KEY and form.get(f.key) is None:
                values[f.key] = stored.get(f.key, "")

    stored_before = settings_store.group_values(session, group_key)
    settings_store.save_group(
        session, group_key, values,
        updated_by=None if identity.is_anonymous else identity.username,
    )
    # ⚠️ Names only: these groups hold SMTP passwords and licence keys.
    stored_after = settings_store.group_values(session, group_key)
    group = settings_store.GROUPS[group_key]
    changed = [f.label for f in fields if stored_before.get(f.key) != stored_after.get(f.key)]
    audit.describe(request, f"settings.{group_key}",
                   f"Changed {group.title} settings: {', '.join(changed)}" if changed
                   else f"Saved {group.title} settings with nothing changed")
    if group_key == knox_license.SETTINGS_GROUP:
        who = None if identity.is_anonymous else identity.username
        knox_key_after = knox_license.configured_key(session)
        if knox_key_before and knox_key_after and knox_key_after != knox_key_before:
            knox_license.set_previous_key(session, knox_key_before, updated_by=who)
        older = str(form.get("knox.retire_key") or "").strip()
        if older and older != knox_key_after:
            knox_license.set_previous_key(session, older, updated_by=who)
    if group_key in ("location", knox_license.SETTINGS_GROUP):
        # Both of these resolve into every device's effective policy, so changing
        # one here changes what the fleet should be doing. Without this the new
        # value would reach only the devices whose policy happened to be
        # recomputed for some other reason — an interval, or a Knox licence, in
        # force on some tablets and not others, with nothing to distinguish them.
        #
        # ⚠️ Invalidation alone is not enough for the Knox key and is not what
        # carries it: `refresh` only bumps `state_version` — which is what makes
        # the server send a bundle at all — because the licence fingerprint is in
        # its comparison. This just makes that recomputation happen now rather
        # than whenever something else disturbed the device.
        eff.invalidate_all(session)
    session.commit()
    return _redirect(f"/admin?saved={group_key}#tab-{group_key}")


@router.post("/admin/alerts/rules")
def add_alert_rule_form(
    request: Request,
    kind: str = Form(...),
    name: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Save one alert rule (W195).

    ⚠️ The config is assembled per kind from the form rather than accepted
    as JSON. A JSON textarea would be quicker to build and would make every
    validation message in `alert_rules` arrive too late to help — the operator
    would be editing a structure instead of answering a question.
    """
    form = _sync_form(request)
    config: dict[str, Any]
    if kind == "event":
        config = {"event": form.get("event")}
    elif kind == "stale":
        config = {"amount": form.get("amount"), "unit": form.get("unit")}
    elif kind == alert_rules.PLUGIN_UPDATES:
        # W422: TPC's fields are named apart so the two forms cannot cross.
        source = form.get("source") or ""
        config = {
            "source": source,
            "atak_version": form.get("tpc_atak_version" if source == "tpc" else "atak_version"),
            "product": form.get("product"),
            # W435: Google Play is asked as one fleet device.
            "device_profile": form.get("device_profile"),
            # W568: TAKWERX only; the validator drops it for the others.
            "auto_import": form.get("auto_import"),
        }
    elif kind == "custom":
        config = {
            "conditions": [
                {"field": field, "op": op, "value": value}
                for field, op, value in zip(
                    form.getlist("field"), form.getlist("op"), form.getlist("value")
                )
                if (field or "").strip()
            ]
        }
    else:
        return _redirect(
            f"/admin?error={_quote(f'{kind!r} is not a kind of alert')}#tab-general"
        )

    try:
        rule = alert_service.add_rule(
            session,
            kind=kind,
            config=config,
            name=name,
            by=None if identity.is_anonymous else identity.username,
            # W436: an update check's time and days; ignored for device kinds.
            schedule=_schedule_from(form) if kind in alert_rules.SCHEDULED_KINDS else None,
        )
        session.commit()
    except alert_service.AlertError as exc:
        session.rollback()
        return _redirect(f"/admin?error={_quote(str(exc))}#tab-general")
    audit.describe(request, "alerts.rule_added", f"Added the alert '{rule.name}'")
    return _redirect("/admin#tab-general")


def _schedule_from(form) -> dict | None:
    """A schedule as the Alerts forms post it: every X days, at a time (W437).

    None when the form sent neither, which is the default (every day at
    06:00). One sent without the other is refused, with the reason.
    """
    if form.get("schedule_time") is None and form.get("schedule_every") is None:
        return None
    return {"time": form.get("schedule_time") or "", "every_days": form.get("schedule_every") or ""}


@router.post("/admin/alerts/rules/{rule_id}/schedule")
def set_alert_rule_schedule_form(
    rule_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """W436: change when an update-check rule runs; nothing else about it."""
    from app.services import alert_schedule

    rule = session.get(AlertRule, rule_id)
    if rule is None or rule.kind not in alert_rules.SCHEDULED_KINDS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no update-check alert with that id")
    before = alert_schedule.describe(rule.schedule)
    try:
        alert_service.set_schedule(session, rule, _schedule_from(_sync_form(request)) or {})
    except alert_service.AlertError as exc:
        session.rollback()
        return _redirect(f"/admin?error={_quote(str(exc))}#tab-general")
    session.commit()
    after = alert_schedule.describe(rule.schedule)
    audit.describe(request, "alerts.rule_rescheduled",
                   f"Changed when '{rule.name}' runs: {before} → {after}")
    return _redirect("/admin#tab-general")


@router.post("/admin/alerts/rules/{rule_id}/enabled")
def set_alert_rule_enabled_form(
    rule_id: uuid.UUID,
    request: Request,
    enabled: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    rule = session.get(AlertRule, rule_id)
    if rule is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "alert not found")
    on = enabled.strip().lower() == "true"
    alert_service.set_rule_enabled(session, rule, on)
    session.commit()
    audit.describe(request, "alerts.rule_enabled" if on else "alerts.rule_disabled",
                   f"Turned {'on' if on else 'off'} the alert rule '{rule.name}'")
    return _redirect("/admin#tab-general")


@router.post("/admin/alerts/rules/{rule_id}/auto-import")
def set_alert_rule_auto_import_form(
    rule_id: uuid.UUID,
    request: Request,
    enabled: str = Form(...),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """W568: turn a TAKWERX update check's automatic import on or off."""
    rule = session.get(AlertRule, rule_id)
    if rule is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "alert not found")
    on = enabled.strip().lower() == "true"
    try:
        alert_service.set_auto_import(session, rule, on)
        session.commit()
    except alert_service.AlertError as exc:
        session.rollback()
        return _redirect(f"/admin?error={_quote(str(exc))}#tab-general")
    audit.describe(request, "alerts.rule_auto_import_on" if on else "alerts.rule_auto_import_off",
                   f"Turned {'on' if on else 'off'} automatic import for the alert '{rule.name}'")
    return _redirect("/admin#tab-general")


@router.post("/admin/alerts/rules/{rule_id}/check")
def check_alert_rule_now_form(
    rule_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    vault: TokenVault = Depends(get_token_vault),
    storage: ArtifactStorage = Depends(get_storage),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """W422: run a plugin-updates rule's daily check now. What it finds is
    emailed by the next sweep, exactly as the daily run's would be. A TAKWERX
    rule that opted in imports what it finds, as on schedule (W568)."""
    from app.services import plugin_auto_import, plugin_updates

    rule = session.get(AlertRule, rule_id)
    if rule is None or rule.kind != alert_rules.PLUGIN_UPDATES:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no plugin-updates alert with that id")
    # A saved rule always names a known catalog: `alert_rules` validated it.
    fetch = plugin_updates.default_fetchers(vault)[rule.config["source"]]
    plugin_updates.check(session, rule, fetch, importer=plugin_auto_import.importer(storage))
    session.commit()
    audit.describe(request, "alerts.rule_checked", f"Checked '{rule.name}' now: {rule.last_result}")
    return _redirect("/admin#tab-general")


@router.post("/admin/alerts/rules/{rule_id}/delete")
def delete_alert_rule_form(
    rule_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    rule = session.get(AlertRule, rule_id)
    if rule is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "alert not found")
    name = rule.name
    alert_service.remove_rule(session, rule)
    session.commit()
    audit.describe(request, "alerts.rule_deleted", f"Deleted the alert rule '{name}'")
    return _redirect("/admin#tab-general")


@router.post("/admin/alerts/recipients")
def add_alert_recipient_form(
    request: Request,
    address: str = Form(...),
    label: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Put an address on the alert list (W195)."""
    try:
        alert_service.add(
            session,
            address=address,
            label=label,
            by=None if identity.is_anonymous else identity.username,
        )
        session.commit()
    except alert_service.AlertError as exc:
        session.rollback()
        return _redirect(f"/admin?error={_quote(str(exc))}#tab-general")
    audit.describe(request, "alerts.recipient_added", f"Added {address.strip()} to the alert list")
    return _redirect("/admin#tab-general")


@router.post("/admin/alerts/recipients/{recipient_id}/enabled")
def set_alert_recipient_enabled_form(
    recipient_id: uuid.UUID,
    request: Request,
    enabled: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """Turn a recipient on or off.

    ⚠️ Separate from delete, and that is the point of having both. An
    address that is bouncing needs to stop receiving *today*; losing the record
    of who was on the list is a different and worse thing to do about it.
    """
    recipient = session.get(AlertRecipient, recipient_id)
    if recipient is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "recipient not found")
    on = enabled.strip().lower() == "true"
    alert_service.set_enabled(session, recipient, on)
    session.commit()
    audit.describe(request, "alerts.recipient_enabled" if on else "alerts.recipient_disabled",
                   f"Turned {'on' if on else 'off'} alerts to {recipient.address}")
    return _redirect("/admin#tab-general")


@router.post("/admin/alerts/recipients/{recipient_id}/delete")
def delete_alert_recipient_form(
    recipient_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    recipient = session.get(AlertRecipient, recipient_id)
    if recipient is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "recipient not found")
    address = recipient.address
    alert_service.remove(session, recipient)
    session.commit()
    audit.describe(request, "alerts.recipient_deleted", f"Removed {address} from the alert list")
    return _redirect("/admin#tab-general")


@router.post("/admin/security-code/regenerate")
def regenerate_security_code(
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """W418: replace the security code. The old one stops working at once."""
    bypass_pin.regenerate(
        session, by="anonymous" if identity.is_anonymous else identity.username
    )
    session.commit()
    # ⚠️ That it changed, never the code.
    audit.describe(request, "security_code.regenerated",
                   "Regenerated the security code; the old one stopped working")
    return _redirect("/admin#tab-environment")


@router.post("/admin/security-code/reinstate")
def set_reinstatement(
    request: Request,
    enabled: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """W419: allow, or stop, restoring expired devices with the security code."""
    on = enabled == "on"
    reinstatement.set_enabled(
        session, on,
        by="anonymous" if identity.is_anonymous else identity.username,
    )
    session.commit()
    audit.describe(request, "security_code.restore_allowed" if on else "security_code.restore_denied",
                   ("Allowed" if on else "Stopped") + " restoring expired devices with the security code")
    return _redirect("/admin#tab-environment")


@router.post("/admin/certificates/lifetime")
def set_certificate_lifetime(
    request: Request,
    validity_days: int = Form(...),
    renew_within_days: int = Form(...),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """W419: how long device certificates last, and when devices renew them."""
    try:
        cert_policy.save(
            session, validity_days, renew_within_days,
            by="anonymous" if identity.is_anonymous else identity.username,
        )
    except cert_policy.PolicyError as exc:
        return _redirect(f"/admin?error={_quote(str(exc))}#tab-certificates")
    session.commit()
    audit.describe(request, "certificates.lifetime",
                   f"Set device certificates to last {validity_days} days, "
                   f"renewed within {renew_within_days} days of expiry")
    return _redirect("/admin?saved=certificate#tab-certificates")


@router.post("/admin/attributes")
def create_attribute_form(
    name: str = Form(...),
    attr_type: str = Form(default="string"),
    description: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    try:
        attribute_service.create(
            session, name=name, attr_type=attr_type, description=description or None
        )
        session.commit()
    except attribute_service.AttributeError_ as exc:
        return _redirect(f"/admin?error={_quote(str(exc))}#tab-attributes")
    except Exception:
        session.rollback()
        return _redirect(f"/admin?error={_quote(f'an attribute named {name!r} already exists')}#tab-attributes")
    return _redirect("/admin#tab-attributes")


@router.post("/admin/attributes/{attribute_id}/delete")
def delete_attribute_form(
    attribute_id: uuid.UUID,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    attribute = session.get(CustomAttribute, attribute_id)
    if attribute is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "attribute not found")
    try:
        attribute_service.delete(session, attribute)
    except attribute_service.AttributeError_ as exc:
        session.rollback()
        return _redirect(f"/admin?error={_quote(str(exc))}#tab-attributes")
    session.commit()
    return _redirect("/admin#tab-attributes")


@router.post("/admin/distrusted-cas")
def add_distrusted_ca_form(
    request: Request,
    sha256: str = Form(default=""),
    name: str = Form(default=""),
    reason: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """W432: an operator's own entry on the distrusted-CA list."""
    try:
        row = distrusted_cas.add(
            session, sha256=sha256, name=name, reason=reason,
            added_by="anonymous" if identity.is_anonymous else identity.username,
        )
    except distrusted_cas.CaListError as exc:
        session.rollback()
        return _redirect(f"/admin?error={_quote(str(exc))}#tab-distrusted")
    # Every device's bundle carries the list, so every cache is stale.
    eff.invalidate_all(session)
    session.commit()
    audit.describe(request, "distrusted_ca.add",
                   f"Added {row.name} ({row.sha256}) to the distrusted CAs",
                   target_type="distrusted_ca", target_id=row.id)
    return _redirect("/admin?saved=distrusted+CA#tab-distrusted")


@router.post("/admin/tak-ca-retirement")
def start_tak_ca_retirement_form(
    request: Request,
    issuer: str = Form(default=""),
    retire_by: str = Form(default=""),
    accept_config: str = Form(default=""),
    accept_channels: str = Form(default=""),
    ack_new_ca: str = Form(default=""),
    ack_server_up: str = Form(default=""),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """W453: move every device off a TAK Server intermediate CA.

    No cache is invalidated: each device's enrollment marker is compared at its
    next check-in (`tak_enrollment.observe`), so only the devices on this CA
    get a new policy, and they get it then.

    W459: both profile answers are required. They hold for this rotation only.

    W462: so are both acknowledgements (a new intermediate CA is made; TAK
    Server restarted and works). The page disables its button until both are
    on; this refuses a stale page or a script that skips them.
    """
    if ack_new_ca != "yes" or ack_server_up != "yes":
        return _redirect(f"/admin?error={_quote('Turn on both switches first: a new intermediate CA has been made, and TAK Server has restarted and is working.')}#tab-takcas")
    try:
        when = date.fromisoformat(retire_by) if retire_by.strip() else None
    except ValueError:
        return _redirect(f"/admin?error={_quote('That date is not valid.')}#tab-takcas")
    answers = {"yes": True, "no": False}
    if accept_config not in answers or accept_channels not in answers:
        return _redirect(f"/admin?error={_quote('Answer both questions: accept the config pref, and accept the channels pref.')}#tab-takcas")
    try:
        row = tak_ca_retirement.start(
            session, issuer, when, "anonymous" if identity.is_anonymous else identity.username,
            accept_config=answers[accept_config], accept_channels=answers[accept_channels],
            ours=tak_server_cas.load(settings.tak_ca_file))
    except tak_ca_retirement.RetirementError as exc:
        session.rollback()
        return _redirect(f"/admin?error={_quote(str(exc))}#tab-takcas")
    session.commit()
    audit.describe(request, "tak_ca.retire",
                   f"Started moving devices off the TAK Server CA {row.issuer}"
                   + (f", to retire by {row.retire_by.isoformat()}" if row.retire_by else "")
                   + f"; accept incoming config pref: {accept_config}"
                   + f", accept incoming channels pref: {accept_channels}"
                   + "; acknowledged: new intermediate CA made, TAK Server restarted and working",
                   target_type="tak_ca_retirement", target_id=row.id)
    return _redirect("/admin?saved=TAK+Server+CA#tab-takcas")


@router.post("/admin/tak-ca-retirement/stop")
def stop_tak_ca_retirement_form(
    request: Request,
    issuer: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """W453: stop the move. Devices not yet moved stop getting the login."""
    if not tak_ca_retirement.stop(session, issuer):
        return _redirect(f"/admin?error={_quote('That CA is not being retired.')}#tab-takcas")
    session.commit()
    audit.describe(request, "tak_ca.retire_stop",
                   f"Stopped moving devices off the TAK Server CA {issuer}",
                   target_type="tak_ca_retirement")
    return _redirect("/admin?saved=TAK+Server+CA#tab-takcas")


@router.post("/admin/distrusted-cas/{entry_id}/delete")
def remove_distrusted_ca_form(
    request: Request,
    entry_id: uuid.UUID,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    try:
        row = distrusted_cas.remove(session, entry_id)
    except distrusted_cas.CaListError as exc:
        session.rollback()
        return _redirect(f"/admin?error={_quote(str(exc))}#tab-distrusted")
    eff.invalidate_all(session)
    session.commit()
    audit.describe(request, "distrusted_ca.remove",
                   f"Removed {row.name} ({row.sha256}) from the distrusted CAs",
                   target_type="distrusted_ca", target_id=entry_id)
    return _redirect("/admin?saved=distrusted+CA#tab-distrusted")


@router.post("/admin/certs/{cert_id}/revoke")
def revoke_cert_form(
    cert_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    cert = session.get(DeviceCertificate, cert_id)
    if cert is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "certificate not found")
    if cert.revoked_at is None:
        cert.revoked_at = datetime.now(timezone.utc)
        cert.revoked_reason = "revoked from the admin console"
        session.commit()
        audit.describe(request, "certificate.revoked", f"Revoked certificate {cert.serial_hex} of {audit.device_label(cert.device)}",
                       target_type="device", target_id=cert.device_id)
    return _redirect("/admin#tab-certificates")


# --------------------------------------------------------------------------- #
# Audit log (W421 C3)
# --------------------------------------------------------------------------- #


def _audit_filters(
    request: Request, identity: AdminIdentity, scope: DeviceScope
) -> audit_log.Filters:
    """The page's filters, from its query string. A bad date is ignored, not fatal.

    W495: a standard admin's limit is added here, from who they are, never from
    the query string.
    """
    query = request.query_params

    def day(key: str):
        with suppress(ValueError):
            return date.fromisoformat(query.get(key, "").strip())
        return None

    return audit_log.Filters(
        actor=query.get("actor", "").strip(),
        action=query.get("action", "").strip(),
        target_type=query.get("target_type", "").strip(),
        target_id=query.get("target_id", "").strip(),
        outcome=query.get("outcome", "").strip(),
        since=day("since"),
        until=day("until"),
        only_actor=identity.username if identity.is_standard else None,
        only_devices=scope.device_ids if identity.is_standard else frozenset(),
    )


@router.get("/admin/audit", response_class=HTMLResponse)
def audit_log_page(
    request: Request,
    page: int = 1,
    verify: bool = False,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    identity: AdminIdentity = Depends(admin_required),
    scope: DeviceScope = Depends(get_device_scope),
) -> HTMLResponse:
    """Every recorded change, newest first, filterable, with the chain check.

    W495 decision 4: a standard admin sees only what they did and what
    happened to devices in their scope, and not who else used the console.
    """
    tz = clock.configured(session)
    filters = _audit_filters(request, identity, scope)
    rows, total = audit_log.search(session, filters, tz, page=max(page, 1))
    # ⚠️ Only on request: it reads every row, which a year of history makes slow.
    check = audit.verify(session) if verify and not identity.is_standard else None
    pages = max((total + audit_log.PAGE_SIZE - 1) // audit_log.PAGE_SIZE, 1)
    query = {k: v for k, v in request.query_params.items() if k not in ("page", "verify")}
    actions = audit_log.actions(session)
    return _render(
        request,
        "audit_log.html",
        identity=identity,
        rows=rows,
        total=total,
        page=max(page, 1),
        pages=pages,
        filters=filters,
        query=query,
        query_without_target={k: v for k, v in query.items() if k not in ("target_type", "target_id")},
        actors=[identity.username] if identity.is_standard else audit_log.actors(session),
        actions=actions,
        # "device." for every device action, and so on.
        action_groups=sorted({a.split(".", 1)[0] + "." for a in actions if "." in a}),
        today=[p for p in audit_log.today(session, tz)
               if not identity.is_standard or p.actor == identity.username],
        # ⚠️ Without named proxies the address is the proxy's own (W421 C1).
        addresses_from_proxy=not admin_auth._trusted_networks(settings.trusted_proxies or ""),
        check=check,
        tz=tz,
    )


@router.post("/admin/audit/retention")
def set_audit_retention(
    request: Request,
    retention_days: int = Form(...),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    """How long the audit log is kept. The daily prune applies it."""
    try:
        audit_retention.set_days(session, retention_days,
                                 by=None if identity.is_anonymous else identity.username)
    except audit_retention.RetentionError as exc:
        return _redirect(f"/admin?error={_quote(str(exc))}#tab-audit")
    session.commit()
    audit.describe(request, "audit.retention", f"Audit log now {audit_retention.describe(retention_days)}")
    return _redirect("/admin?saved=audit+log#tab-audit")


@router.get("/admin/audit.csv")
def audit_log_csv(
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
    scope: DeviceScope = Depends(get_device_scope),
) -> Response:
    """The filtered log as CSV, every matching row. Times are UTC."""
    tz = clock.configured(session)
    body = audit_log.to_csv(audit_log.every(session, _audit_filters(request, identity, scope), tz))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%MZ")  # utc-by-design: filename, marked Z
    return Response(body, media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="atlas-audit-{stamp}.csv"'})


# --------------------------------------------------------------------------- #
# Administrators (W495): who they are, and what each standard admin may reach
# --------------------------------------------------------------------------- #


def get_roster_reader(settings: Settings = Depends(get_settings)) -> RosterReader:
    """FastAPI dependency; tests replace it with a fixed roster."""
    return AuthentikRoster(settings)


def _admin_path(username: str) -> str:
    """`/admin/administrators/<username>`, the name escaped as one path segment."""
    from urllib.parse import quote

    return "/admin/administrators/" + quote(username[:150], safe="")


def _with_error(path: str, message: str) -> str:
    """`path` with `?error=`, before any `#fragment`."""
    base, _, fragment = path.partition("#")
    return f"{base}?error={_quote(message)}" + (f"#{fragment}" if fragment else "")


def _scope_summary(scope_row: StandardAdminScope | None) -> str:
    if scope_row is None:
        return "Not set up: reaches nothing yet"
    granted = admin_scopes.granted_categories(scope_row.categories)
    labels = [label for p, (label, _) in permissions.CATEGORY_LABELS.items() if p in granted]
    parts = [", ".join(labels) or "no actions"]
    parts.append(f"{len(scope_row.groups)} group(s), {len(scope_row.devices)} device(s)")
    templates = len(scope_row.profile_templates) + len(scope_row.policy_templates)
    if templates:
        parts.append(f"{templates} template(s)")
    return " · ".join(parts)


@router.get("/admin/administrators", response_class=HTMLResponse, response_model=None)
def administrators_page(
    request: Request,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    identity: AdminIdentity = Depends(admin_required),
    roster_reader: RosterReader = Depends(get_roster_reader),
    username: str = "",
) -> HTMLResponse | RedirectResponse:
    """The agency's administrators, and each standard admin's scope (W495).

    ⚠️ The roster is shown, never trusted: it lists who Authentik says is in
    each group so the super admin can set people up in advance. Access is still
    decided per request from the groups Authentik sends.

    `?username=` is the "set up by username" box: sent on to that admin's page.
    """
    if username.strip():
        return _redirect(_admin_path(username.strip()))
    roster = roster_reader.read()
    stored = {row.username: row for row in session.scalars(
        select(StandardAdminScope).order_by(StandardAdminScope.username))}
    listed = {m.username for m in roster.standard_admins}
    return _render(
        request,
        "administrators.html",
        identity=identity,
        roster=roster,
        role_enabled=admin_auth.standard_group(settings) is not None,
        standard_group=admin_auth.standard_group(settings),
        standard_rows=[
            {"member": m, "summary": _scope_summary(stored.get(m.username))}
            for m in roster.standard_admins
        ],
        # Scopes for people the roster does not list: left the group, or the
        # roster could not be read. Kept until forgotten; they grant nothing
        # without the group.
        other_rows=[
            {"username": name, "summary": _scope_summary(row)}
            for name, row in stored.items() if name not in listed
        ],
    )


@router.get("/admin/administrators/{username}", response_class=HTMLResponse)
def administrator_page(
    username: str,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> HTMLResponse:
    """One standard admin's scope: categories, device groups and devices."""
    name = username.strip()
    if not name:
        return _redirect("/admin/administrators")
    row = admin_scopes.get(session, name)
    return _render(
        request,
        "administrator.html",
        identity=identity,
        username=name,
        row=row,
        categories=list(permissions.CATEGORY_LABELS.items()),
        granted=admin_scopes.granted_categories(row.categories) if row else frozenset(),
        groups=list(session.scalars(select(DeviceGroup).order_by(DeviceGroup.name))),
        devices=list(session.scalars(select(Device).order_by(Device.serial_number))),
        chosen_groups={g.id for g in row.groups} if row else set(),
        chosen_devices={d.id for d in row.devices} if row else set(),
        # B8: templates the super admin may share; archived ones never.
        profile_templates=profile_service.list_templates(session),
        policy_templates=policy_admin.list_tab(session, "templates"),
        chosen_profile_templates={t.id for t in row.profile_templates} if row else set(),
        chosen_policy_templates={t.id for t in row.policy_templates} if row else set(),
    )


@router.post("/admin/administrators/{username}")
def save_administrator(
    username: str,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    form = _sync_form(request)
    try:
        row = admin_scopes.save(
            session,
            username=username,
            categories=form.getlist("categories"),
            group_ids=_uuids(form.getlist("group_ids")),
            device_ids=_uuids(form.getlist("device_ids")),
            profile_template_ids=_uuids(form.getlist("profile_template_ids")),
            policy_template_ids=_uuids(form.getlist("policy_template_ids")),
            by=None if identity.is_anonymous else identity.username,
        )
    except admin_scopes.ScopeError as exc:
        return _redirect(f"{_admin_path(username)}?error={_quote(str(exc))}")
    audit.describe(
        request, "administrator.scope_saved",
        f"Set what standard admin {row.username} may reach: {_scope_summary(row)}",
    )
    return _redirect(f"/admin/administrators?saved={_quote(row.username)}")


@router.post("/admin/administrators/{username}/forget")
def forget_administrator(
    username: str,
    request: Request,
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    name = username.strip()
    if admin_scopes.delete(session, name):
        audit.describe(request, "administrator.scope_forgotten",
                       f"Forgot what standard admin {name} may reach")
    return _redirect(f"/admin/administrators?forgotten={_quote(name)}")


@router.post("/devices/{device_id}/attributes")
def set_device_attribute_form(
    device_id: uuid.UUID,
    attribute_id: uuid.UUID = Form(...),
    value: str = Form(default=""),
    session: Session = Depends(get_db),
    identity: AdminIdentity = Depends(admin_required),
) -> RedirectResponse:
    if session.get(Device, device_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")
    attribute_service.set_value(session, device_id, attribute_id, value)
    session.commit()
    return _redirect(f"/devices/{device_id}#attributes")


# --------------------------------------------------------------------------- #
# Guides — how-to, FAQ, release notes (W9)
# --------------------------------------------------------------------------- #


@router.get("/guides", response_class=HTMLResponse)
def guides_page(
    request: Request,
    identity: AdminIdentity = Depends(admin_required),
) -> HTMLResponse:
    return _render(
        request,
        "guides.html",
        identity=identity,
        howto=guide_service.list_guides("howto"),
        faq=guide_service.list_guides("faq"),
        release_notes=guide_service.release_notes_html(),
    )


@router.get("/guides/{category}/{slug}", response_class=HTMLResponse)
def guide_view(
    category: str,
    slug: str,
    request: Request,
    identity: AdminIdentity = Depends(admin_required),
) -> HTMLResponse:
    if category not in guide_service.CATEGORIES:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown guide category")
    found = guide_service.get_guide(category, slug)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "guide not found")
    title, body = found
    return _render(
        request, "guide.html", identity=identity, guide_title=title, guide_body=body
    )


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _assigned_first(devices, assigned_ids) -> list:
    """W427: "assigned devices need to be at the top of the list" (operator).

    Stable, so each half keeps the order it came in (by serial number).
    """
    return sorted(devices, key=lambda device: device.id not in assigned_ids)


def _section_label(category_key: str) -> str:
    """A composite policy's section as the editor names it, for the audit log."""
    category = creator_catalog.get(category_key)
    return category.label if category else category_key


#: W495: what a standard admin is told when a form names a device or group
#: outside their scope. Says nothing about whether it exists.
_OUT_OF_SCOPE = "one of the devices or groups chosen is not one you manage"


def _redirect(location: str) -> RedirectResponse:
    # 303 so the browser follows a POST with a GET and a refresh does not resubmit.
    return RedirectResponse(location, status_code=status.HTTP_303_SEE_OTHER)


def _editor_outcome(
    request: Request,
    *,
    redirect: str,
    error: str | None = None,
) -> Response:
    """How a policy-editor save answers (W363).

    ⚠️ **A rejection must never cost the operator their work.** The editor
    posts through `fetch` (header `X-ATLAS-Submit: fetch`) and stays on the
    page unless the save succeeded, so it gets JSON: `{"redirect": url}` on
    success, a 422 `{"error": message}` on failure. Before W363 every
    rejection was a redirect to a fresh page, and a user who forgot the name on
    a large policy watched every field go blank.

    A plain form post (no JavaScript) still gets the redirect, with the error in
    the query string, because there is no page state to keep.
    """
    if request.headers.get("x-atlas-submit") == "fetch":
        if error is not None:
            return JSONResponse({"error": error}, status_code=422)
        return JSONResponse({"redirect": redirect})
    return _redirect(redirect)


def _quote(text: str) -> str:
    from urllib.parse import quote

    return quote(text[:300])


def _uuids(values: list[str]) -> list[uuid.UUID]:
    parsed = []
    for value in values:
        try:
            parsed.append(uuid.UUID(value))
        except (ValueError, AttributeError):
            continue
    return parsed


def _sync_form(request: Request):
    """Read the submitted form from a synchronous endpoint.

    The rest of the app is sync, so these handlers run in a threadpool where there
    is no running loop to await Starlette's async form parser on.

    ⚠️ The submodule is imported **explicitly**. `import anyio` alone does not bind
    `from_thread` in anyio 4.15 — its lazy loader raises `AttributeError: module
    'anyio' has no attribute 'from_thread'` — while 4.14 resolved it happily. That
    difference took out every console form that posts through here, and no test saw
    it: the venv had 4.14 and the container 4.15, because `anyio` arrives as an
    unpinned transitive dependency and a rebuild moved it. It is pinned now, and
    this import no longer depends on the loader's behaviour either way.
    """
    from anyio import from_thread

    return from_thread.run(request.form)
