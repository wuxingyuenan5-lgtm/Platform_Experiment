from __future__ import annotations

import hashlib
import hmac
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, cast
from uuid import uuid4

from fastapi import Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import JSONResponse, Response

from app.config import Settings, get_settings
from app.controlled_strategy_write_guard import (
    CONTROLLED_STRATEGY_KEYS,
    is_controlled_strategy_instance,
)
from app.database import connection
from app.user_permissions import ROLE_PERMISSIONS, are_known_roles, has_permission
from app.user_session_auth import (
    AuthenticatedBrowserSession,
    BrowserSessionError,
    authenticate_browser_session,
    validate_session_csrf,
)

PUBLIC_PATHS = {
    "/health",
    "/api/v1/auth/login",
    "/api/v1/auth/register",
    "/api/v1/auth/logout",
    "/api/v1/auth/reset-password",
}
HUMAN_SESSION_PATHS = {
    "/api/v1/auth/me",
    "/api/v1/auth/reauth",
}
HUMAN_SESSION_PREFIXES = (
    "/api/v1/research/etf-maintenance",
    "/api/v1/me",
    "/api/v1/users",
)
IDENTITY_FIELDS = {
    "actor",
    "reviewer",
    "requestedBy",
    "approvedBy",
    "revokedBy",
}
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})
CEO_TRADE_WRITE_PATHS = frozenset(
    {
        "/api/v1/trading/funding/market-command",
        "/api/v1/trading/funding/instructions",
        "/api/v1/trading/cross-spread/market-command",
        "/api/v1/trading/cross-spread/funding-transfer",
        "/api/v1/trading/cross-spread/leverage",
        "/api/v1/trading/cross-spread/lifecycle/open",
        "/api/v1/trading/cross-spread/exit-plans/evaluate",
    }
)
GENERIC_TRADE_WRITE_PATHS = frozenset(
    {
        "/api/v1/trading/commands",
        "/api/v1/trading/execution-batches",
    }
)


class AuthenticationAssurance(StrEnum):
    PUBLIC = "public"
    HUMAN_SESSION = "human_session"
    PLATFORM_READ = "platform_read"
    SIMULATION_WRITE = "simulation_write"
    LIVE_WRITE = "live_write"


@dataclass(frozen=True, slots=True)
class Principal:
    user_id: str
    roles: tuple[str, ...]
    auth_method: str
    session_id: str | None = None
    credential_id: str | None = None

    def has_permission(self, permission: str) -> bool:
        return has_permission(self.roles, permission)


class AuthenticationError(Exception):
    def __init__(self, status_code: int, code: str, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.code = code
        self.detail = detail


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def load_api_credentials(settings: Settings) -> list[dict[str, object]]:
    try:
        payload = json.loads(settings.auth_credentials_json)
    except json.JSONDecodeError as exc:
        raise AuthenticationError(
            503,
            "auth_configuration_invalid",
            "Authentication credential configuration is invalid",
        ) from exc
    if not isinstance(payload, list):
        raise AuthenticationError(
            503,
            "auth_configuration_invalid",
            "Authentication credential configuration must be a list",
        )
    credentials: list[dict[str, object]] = []
    for item in payload:
        if not isinstance(item, dict):
            raise AuthenticationError(
                503,
                "auth_configuration_invalid",
                "Authentication credential entry is invalid",
            )
        required = {"credentialId", "userId", "tokenSha256", "roles", "status"}
        if not required.issubset(item):
            raise AuthenticationError(
                503,
                "auth_configuration_invalid",
                "Authentication credential entry is incomplete",
            )
        roles = item["roles"]
        if not isinstance(roles, list) or not are_known_roles(str(role) for role in roles):
            raise AuthenticationError(
                503,
                "auth_configuration_invalid",
                "Authentication credential roles are invalid",
            )
        token_digest = str(item["tokenSha256"]).lower()
        if len(token_digest) != 64 or any(
            character not in "0123456789abcdef" for character in token_digest
        ):
            raise AuthenticationError(
                503,
                "auth_configuration_invalid",
                "Authentication credential token hash is invalid",
            )
        credentials.append(item)
    return credentials


def authenticate_bearer(request: Request, settings: Settings) -> Principal:
    authorization = request.headers.get("authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise AuthenticationError(
            401,
            "bearer_required",
            "Bearer authentication is required",
        )
    supplied_hash = token_hash(token)
    for credential in load_api_credentials(settings):
        if not hmac.compare_digest(str(credential["tokenSha256"]).lower(), supplied_hash):
            continue
        if credential["status"] != "active":
            raise AuthenticationError(
                403,
                "credential_inactive",
                "Authentication credential is inactive",
            )
        credential_roles = cast(list[object], credential["roles"])
        return Principal(
            user_id=str(credential["userId"]),
            roles=tuple(str(role) for role in credential_roles),
            auth_method="api_key",
            credential_id=str(credential["credentialId"]),
        )
    raise AuthenticationError(
        401,
        "credential_invalid",
        "Authentication credential is invalid",
    )


def assurance_for_request(method: str, path: str, settings: Settings) -> AuthenticationAssurance:
    normalized_method = method.upper()
    if path in PUBLIC_PATHS:
        return AuthenticationAssurance.PUBLIC
    is_human_prefix = any(
        path == prefix or path.startswith(f"{prefix}/") for prefix in HUMAN_SESSION_PREFIXES
    )
    if path in HUMAN_SESSION_PATHS or is_human_prefix:
        return AuthenticationAssurance.HUMAN_SESSION
    if normalized_method == "POST" and path.endswith("/trading/cross-spread/preflight"):
        return AuthenticationAssurance.PLATFORM_READ
    if normalized_method in SAFE_METHODS:
        return AuthenticationAssurance.PLATFORM_READ
    if settings.environment.lower() == "live" or settings.live_trading_enabled:
        return AuthenticationAssurance.LIVE_WRITE
    return AuthenticationAssurance.SIMULATION_WRITE


def authenticate_request(request: Request, settings: Settings) -> Principal:
    authorization = request.headers.get("authorization", "")
    has_bearer = bool(authorization.strip())
    session_token = request.cookies.get(settings.session_cookie_name)
    if has_bearer and session_token:
        raise AuthenticationError(
            400,
            "ambiguous_credentials",
            "Ambiguous authentication credentials",
        )
    if has_bearer:
        return authenticate_bearer(request, settings)
    if session_token:
        try:
            browser_session = authenticate_browser_session(session_token, settings)
        except BrowserSessionError as exc:
            raise AuthenticationError(exc.status_code, exc.code, exc.detail) from exc
        request.state.browser_session = browser_session
        return Principal(
            user_id=browser_session.user_id,
            roles=(browser_session.role_code,),
            auth_method="session",
            session_id=browser_session.session_id,
        )

    mode = settings.auth_mode.lower()
    if settings.environment.lower() == "live" and mode != "api_key":
        raise AuthenticationError(
            503,
            "live_auth_mode_required",
            "Live environment requires api_key authentication mode",
        )
    if mode == "api_key":
        return authenticate_bearer(request, settings)
    if mode == "development" and settings.environment.lower() != "live":
        roles = tuple(settings.development_role_list)
        if not are_known_roles(roles):
            raise AuthenticationError(
                503,
                "development_identity_invalid",
                "Development identity roles are invalid",
            )
        return Principal(
            user_id=settings.development_user_id,
            roles=roles,
            auth_method="development",
        )
    raise AuthenticationError(
        503,
        "auth_mode_unsafe",
        "Authentication mode is not configured safely",
    )


def enforce_assurance(
    request: Request,
    principal: Principal,
    assurance: AuthenticationAssurance,
    settings: Settings,
) -> None:
    if assurance == AuthenticationAssurance.HUMAN_SESSION and principal.auth_method != "session":
        raise AuthenticationError(
            403,
            "human_session_required",
            "Human browser session authentication is required",
        )
    if assurance == AuthenticationAssurance.LIVE_WRITE and principal.auth_method not in {
        "api_key",
        "session",
    }:
        raise AuthenticationError(
            403,
            "live_authentication_required",
            "Live writes require an authenticated user session or API key",
        )
    if principal.auth_method == "session":
        browser_session = getattr(request.state, "browser_session", None)
        if not isinstance(browser_session, AuthenticatedBrowserSession):
            raise AuthenticationError(
                401,
                "invalid_session",
                "Browser session context is unavailable",
            )
        try:
            validate_session_csrf(request, browser_session, settings)
        except BrowserSessionError as exc:
            raise AuthenticationError(exc.status_code, exc.code, exc.detail) from exc


def permission_for_request(method: str, path: str) -> str:
    if path.startswith("/api/v1/me/workspace/"):
        return "profile.read_self" if method.upper() in {"GET", "HEAD"} else "profile.update_self"
    normalized_method = method.upper()
    if normalized_method == "POST" and path in {
        "/api/v1/research/strategies/scenario",
        "/api/v1/research/strategies/cross-spread/scenario",
    }:
        return "research.read"
    if normalized_method == "POST" and (
        path in {"/api/v1/research/strategies/experiments", "/api/v1/research/strategies/drafts"}
        or (
            path.startswith("/api/v1/research/strategies/experiments/") and path.endswith("/cancel")
        )
    ):
        return "research.write"
    if normalized_method == "POST" and path == "/api/v1/research/a-share/stock-pool/focus":
        return "profile.update_self"
    if (normalized_method, path) in {
        ("POST", "/api/v1/research/etf-maintenance"),
        ("POST", "/api/v1/research/a-share/refresh"),
        ("POST", "/api/v1/research/hk-share/refresh"),
        ("POST", "/api/v1/research/a-share/stock-pool/add-batch"),
        ("DELETE", "/api/v1/research/a-share/stock-pool/remove"),
    }:
        return "research.write"
    if normalized_method in {"GET", "HEAD"}:
        if path.startswith("/api/v1/research/"):
            return "research.read"
        audit_read_suffixes = (
            "/security/credential-references",
            "/security/credential-rotations",
            "/ops/audit-events",
            "/ops/production-status",
            "/ops/metrics",
            "/ops/alerts",
            "/ops/backups",
            "/ops/restore-drills",
            "/ops/controlled-operations",
        )
        if any(path.endswith(suffix) for suffix in audit_read_suffixes):
            return "audit:read"
        return "platform:read"

    # Financial-AI POSTs execute read-only analysis and connection checks.  They
    # do not mutate platform state, so browser users with platform read access
    # must not be forced through the generic admin-write fallback below.
    if normalized_method == "POST" and (
        path.endswith("/financial-ai/chat") or path.endswith("/financial-ai/test-connection")
    ):
        return "platform:read"
    if normalized_method in {"PUT", "DELETE"} and path.endswith("/financial-ai/connection"):
        return "settings.write"
    if normalized_method == "POST" and path.endswith(
        "/strategies/instances/strategy_bottom_fishing_instance_default/accounts"
    ):
        return "settings.write"

    if path.endswith("/live-trading/sessions") and normalized_method == "POST":
        return "live_session:request"
    if "/live-trading/sessions/" in path and path.endswith("/approve"):
        return "live_session:approve"
    if "/live-trading/sessions/" in path and path.endswith("/revoke"):
        return "live_session:revoke"

    if path.endswith("/trading/cross-spread/preflight"):
        return "platform:read"

    if path.startswith("/api/v1/trading/funding/instructions/") and path.endswith("/recover-close"):
        return "trading.write"

    if path.endswith("/trading/commands") or path.endswith("/trading/execution-batches"):
        return "trade:submit"
    if path.endswith("/trading/orders") and normalized_method == "POST":
        return "trade:submit"
    # Strategy market commands are browser-facing CEO actions.  They use the
    # product-level trading permission here; the middleware below then applies
    # the narrower CEO/demo-CEO authority check.  Keeping those two checks
    # separate prevents a technical lead from acquiring order authority merely
    # through the shared `trading.write` capability.
    if (
        path.endswith("/trading/funding/market-command")
        or path.endswith("/trading/funding/instructions")
        or path.endswith("/trading/cross-spread/market-command")
        or path.endswith("/trading/cross-spread/funding-transfer")
        or path.endswith("/trading/cross-spread/leverage")
    ):
        return "trading.write"
    if path.endswith("/trading/cross-spread/lifecycle/open"):
        return "trading.write"
    if normalized_method == "PATCH" and "/trading/cross-spread/exit-plans/" in path:
        return "trading.write"
    if normalized_method == "PATCH" and "/trading/funding/exit-plans/" in path:
        return "trading.write"
    if "/trading/cross-spread/exit-plans/" in path and path.endswith("/close"):
        return "trading.write"
    if path.endswith("/trading/cross-spread/exit-plans/evaluate"):
        return "trading.write"

    if "/risk/kill-switches/" in path or path.endswith("/execution-risk-policy"):
        return "risk:manage"
    if "/trading/execution-batches/" in path and path.endswith("/risk-actions"):
        return "risk:manage"

    if "/venue-reconciliation/differences/" in path and path.endswith("/resolve"):
        return "reconciliation:review"
    if (
        normalized_method == "POST"
        and path.startswith("/api/v1/trading/orders/")
        and path.endswith(("/venue-reconcile", "/reconcile"))
    ):
        # Re-read an existing order's Venue or Runtime evidence; these endpoints cannot
        # submit a replacement order or approve a missing-external exception.
        return "reconciliation:review"
    if "/eod-reconciliation/reports/" in path and path.endswith("/review"):
        return "eod:review"
    if "/ops/alerts/" in path and (path.endswith("/acknowledge") or path.endswith("/close")):
        return "reconciliation:review"

    production_write_suffixes = (
        "/ops/alerts/scan",
        "/ops/backups",
        "/ops/restore-drills",
        "/ops/controlled-operations",
    )
    if normalized_method == "POST" and any(
        path.endswith(suffix) for suffix in production_write_suffixes
    ):
        return "operations:run"

    operations_paths = (
        "/financial-facts",
        "/financials/rebuild",
        "/ops/live-economic-events/import",
        "/ops/venue-reconciliation/runs",
        "/ops/eod-reconciliation/reports",
    )
    if any(fragment in path for fragment in operations_paths):
        return "operations:run"
    if "/strategies/instances/" in path and path.endswith("/runs"):
        return "strategy:run"
    if "/strategies/" in path and path.endswith("/instructions"):
        return "strategy:run"
    return "admin:write"


def has_ceo_trade_authority(principal: Principal, settings: Settings) -> bool:
    if "ceo" in principal.roles:
        return True
    return (
        settings.environment.lower() == "development"
        and settings.auth_mode.lower() == "development"
        and not settings.live_trading_enabled
        and settings.default_trading_environment.lower() != "live"
        and "admin" in principal.roles
    )


def _record_requires_ceo_trade_authority(query: str, record_id: str) -> bool:
    with connection() as db:
        row = db.execute(
            "SELECT sd.strategy_key FROM strategy_instances si "
            "JOIN strategy_definitions sd ON sd.id=si.strategy_definition_id "
            f"WHERE si.id=({query})",
            (record_id,),
        ).fetchone()
    return row is not None and row["strategy_key"] in CONTROLLED_STRATEGY_KEYS


async def requires_ceo_trade_authority(request: Request) -> bool:
    """Classify privileged strategy writes without trusting a client route choice."""
    if request.method.upper() not in {"POST", "PATCH"}:
        return False
    if request.url.path.startswith(
        "/api/v1/trading/funding/instructions/"
    ) and request.url.path.endswith("/recover-close"):
        return True
    if request.url.path.startswith(
        "/api/v1/trading/execution-batches/"
    ) and request.url.path.endswith("/risk-actions"):
        batch_id = request.url.path.split("/")[-2]
        return await run_in_threadpool(
            _record_requires_ceo_trade_authority,
            "SELECT strategy_instance_id FROM execution_batches WHERE id=?",
            batch_id,
        )
    if request.method.upper() == "PATCH" and request.url.path.startswith(
        "/api/v1/trading/cross-spread/exit-plans/"
    ):
        return True
    if request.method.upper() == "PATCH" and request.url.path.startswith(
        "/api/v1/trading/funding/exit-plans/"
    ):
        return True
    if request.url.path in CEO_TRADE_WRITE_PATHS:
        return True
    if request.url.path.startswith(
        "/api/v1/trading/cross-spread/exit-plans/"
    ) and request.url.path.endswith("/close"):
        return True
    if request.url.path.startswith("/api/v1/strategy-instructions/") and request.url.path.endswith(
        "/execute"
    ):
        instruction_id = request.url.path.split("/")[-2]
        return await run_in_threadpool(
            _record_requires_ceo_trade_authority,
            "SELECT strategy_instance_id FROM strategy_runs WHERE id=?",
            instruction_id,
        )
    if request.url.path.startswith("/api/v1/strategies/") and request.url.path.endswith(
        "/instructions"
    ):
        instance_id = request.url.path.split("/")[4]
        return await run_in_threadpool(is_controlled_strategy_instance, instance_id)
    if request.url.path.startswith("/api/v1/strategies/instances/") and request.url.path.endswith(
        "/runs"
    ):
        instance_id = request.url.path.split("/")[-2]
        return await run_in_threadpool(is_controlled_strategy_instance, instance_id)
    if request.url.path not in GENERIC_TRADE_WRITE_PATHS:
        return False
    try:
        body = json.loads((await request.body()).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return False
    if not isinstance(body, dict):
        return False
    if (
        request.url.path.endswith("/execution-batches")
        and not body.get("strategyInstanceId")
        and body.get("strategyKey") in CONTROLLED_STRATEGY_KEYS
    ):
        return True
    if not isinstance(body.get("strategyInstanceId"), str):
        return False
    return await run_in_threadpool(is_controlled_strategy_instance, body["strategyInstanceId"])


def audit_auth_event(
    *,
    event_type: str,
    request: Request,
    principal: Principal | None,
    permission: str | None,
    result: str,
    code: str,
    detail: str,
    request_id: str,
) -> None:
    try:
        with connection() as db:
            db.execute(
                """
                INSERT INTO audit_events (
                    id, event_type, subject_type, subject_id, details_json, created_at,
                    actor_user_id, request_id, result, ip_address, auth_method
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid4()),
                    event_type,
                    "http_request",
                    request_id,
                    json.dumps(
                        {
                            "method": request.method,
                            "path": request.url.path,
                            "roles": list(principal.roles) if principal else [],
                            "credentialId": principal.credential_id if principal else None,
                            "permission": permission,
                            "code": code,
                            "detail": detail,
                        },
                        ensure_ascii=False,
                        sort_keys=True,
                    ),
                    now_iso(),
                    principal.user_id if principal else None,
                    request_id,
                    result,
                    request.client.host if request.client else None,
                    principal.auth_method if principal else None,
                ),
            )
    except Exception:
        # Authentication must not fail open because audit persistence is unavailable.
        return


async def validate_body_identity(request: Request, principal: Principal) -> None:
    content_type = request.headers.get("content-type", "")
    if "application/json" not in content_type:
        return
    body = await request.body()
    if not body:
        return
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        return
    if not isinstance(payload, dict):
        return
    for field in IDENTITY_FIELDS:
        value = payload.get(field)
        if value is not None and str(value) != principal.user_id:
            raise AuthenticationError(
                403,
                "request_identity_mismatch",
                f"Request identity field '{field}' must match the authenticated user",
            )


class AuthenticationMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.method.upper() == "OPTIONS":
            return await call_next(request)

        request_id = request.headers.get("x-request-id") or str(uuid4())
        request.state.request_id = request_id
        settings = get_settings()
        assurance = assurance_for_request(request.method, request.url.path, settings)
        if assurance == AuthenticationAssurance.PUBLIC:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            return response

        permission = (
            None
            if assurance == AuthenticationAssurance.HUMAN_SESSION
            else permission_for_request(request.method, request.url.path)
        )
        principal: Principal | None = None
        try:
            # Session lookup/touch and credential reads use synchronous storage.
            # Keep their lock and disk waits off the shared ASGI event loop.
            principal = await run_in_threadpool(authenticate_request, request, settings)
            enforce_assurance(request, principal, assurance, settings)
            if permission is not None and not principal.has_permission(permission):
                raise AuthenticationError(
                    403,
                    "permission_denied",
                    "Authenticated identity lacks required permission",
                )
            if await requires_ceo_trade_authority(request) and not has_ceo_trade_authority(
                principal, settings
            ):
                raise AuthenticationError(
                    403,
                    "ceo_trade_authority_required",
                    "Strategy trade commands require CEO trade authority",
                )
            if settings.environment.lower() == "live" or settings.auth_mode.lower() == "api_key":
                await validate_body_identity(request, principal)
        except AuthenticationError as exc:
            await run_in_threadpool(
                audit_auth_event,
                event_type="authentication_or_authorization_denied",
                request=request,
                principal=principal,
                permission=permission,
                result="denied",
                code=exc.code,
                detail=exc.detail,
                request_id=request_id,
            )
            headers = {"X-Request-ID": request_id}
            if exc.status_code == 401 and not request.cookies.get(settings.session_cookie_name):
                headers["WWW-Authenticate"] = "Bearer"
            return JSONResponse(
                status_code=exc.status_code,
                content={
                    "detail": {"code": exc.code, "message": exc.detail},
                    "requestId": request_id,
                },
                headers=headers,
            )

        request.state.principal = principal
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Authenticated-User"] = principal.user_id
        return response


def require_principal(request: Request) -> Principal:
    principal = getattr(request.state, "principal", None)
    if not isinstance(principal, Principal):
        raise HTTPException(
            status_code=401,
            detail={
                "code": "principal_unavailable",
                "message": "Authenticated principal is unavailable",
            },
        )
    return principal


def require_permission(permission: str) -> Callable[[Principal], Principal]:
    def dependency(principal: Annotated[Principal, Depends(require_principal)]) -> Principal:
        if not principal.has_permission(permission):
            raise HTTPException(
                status_code=403,
                detail={
                    "code": "permission_denied",
                    "message": "Authenticated identity lacks required permission",
                },
            )
        return principal

    return dependency


def require_human_session(
    principal: Annotated[Principal, Depends(require_principal)],
) -> Principal:
    if principal.auth_method != "session":
        raise HTTPException(
            status_code=403,
            detail={
                "code": "human_session_required",
                "message": "Human browser session authentication is required",
            },
        )
    return principal


__all__ = [
    "AuthenticationAssurance",
    "AuthenticationError",
    "AuthenticationMiddleware",
    "Principal",
    "ROLE_PERMISSIONS",
    "assurance_for_request",
    "authenticate_request",
    "has_ceo_trade_authority",
    "requires_ceo_trade_authority",
    "permission_for_request",
    "require_human_session",
    "require_permission",
    "require_principal",
    "token_hash",
]
