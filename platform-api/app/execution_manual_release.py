"""Close a manual-intervention batch that provably carries no exposure.

A batch in ``manual_intervention`` holds a global lease, so it blocks every later
batch on the same account/instrument and keeps its balance reservation. Before
this module the only way out was editing the database by hand, which left the
lease tables unreleased and the status outside the response schema.

The release is gated on positive evidence, never on the operator's assertion:

* the stored exposure snapshot must be complete (every order identity resolved)
  and flat, allowing only a sub-step rounding remainder;
* no order may still be working and no spot release may still be pending;
* the venue must report the perpetual position as flat, or the caller must
  explicitly acknowledge that the venue could not be reached.

Every release appends an ``execution_batch_manual_released`` audit event with the
full evidence, so the decision stays reviewable after the lease is gone.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import uuid4

from fastapi import HTTPException

from app import runtime_transport
from app.config import get_settings
from app.database import connection
from app.execution_exposure import exposure_evidence
from app.execution_risk_repository import (
    release_claims_for_owner,
    release_reservations_for_owner,
)

LOGGER = logging.getLogger(__name__)

RELEASABLE_BATCH_STATUS = "manual_intervention"
RELEASED_BATCH_STATUS = "canceled"
FINAL_ORDER_STATUSES = ("filled", "canceled", "rejected", "failed")
WORKING_COMMAND_STATUSES = ("processing", "result_unknown", "accepted", "acknowledged")
FINAL_RELEASE_STATUSES = ("filled", "canceled", "rejected", "failed")


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _decimal(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return parsed if parsed.is_finite() else None


def _batch_row(db, batch_id: str):
    return db.execute(
        """
        SELECT id, status, strategy_key, strategy_instance_id,
               strategy_instruction_id, account_id, failure_reason,
               requires_manual_intervention
        FROM execution_batches WHERE id = ?
        """,
        (batch_id,),
    ).fetchone()


def _working_orders(db, batch_id: str) -> list[dict[str, Any]]:
    """Orders that could still change the position.

    A leg row keeps only the latest order of a chase, so the attempt and release
    tables are folded in; otherwise a working attempt could be missed.
    """

    rows = db.execute(
        """
        SELECT o.id AS order_id, o.status AS order_status, o.side, o.symbol,
               tc.status AS command_status
        FROM orders AS o
        JOIN trade_commands AS tc ON tc.id = o.command_id
        WHERE o.id IN (
            SELECT order_id FROM execution_batch_legs
             WHERE batch_id = ? AND order_id IS NOT NULL
            UNION
            SELECT order_id FROM funding_perpetual_attempts
             WHERE batch_id = ? AND order_id IS NOT NULL
            UNION
            SELECT order_id FROM funding_spot_release_commands
             WHERE batch_id = ? AND order_id IS NOT NULL
        )
        """,
        (batch_id, batch_id, batch_id),
    ).fetchall()
    working = []
    for row in rows:
        order_status = str(row["order_status"] or "").lower()
        command_status = str(row["command_status"] or "").lower()
        if order_status in FINAL_ORDER_STATUSES and command_status not in WORKING_COMMAND_STATUSES:
            continue
        working.append(
            {
                "orderId": str(row["order_id"]),
                "orderStatus": order_status or None,
                "commandStatus": command_status or None,
                "side": row["side"],
                "symbol": row["symbol"],
            }
        )
    return working


def _pending_releases(db, batch_id: str) -> list[dict[str, Any]]:
    rows = db.execute(
        """
        SELECT child_id, status, release_quantity
        FROM funding_spot_release_commands WHERE batch_id = ?
        """,
        (batch_id,),
    ).fetchall()
    pending = []
    for row in rows:
        status = str(row["status"] or "").lower()
        if status in FINAL_RELEASE_STATUSES:
            continue
        pending.append(
            {
                "releaseId": str(row["child_id"]),
                "status": status or None,
                "releaseQuantity": str(row["release_quantity"]),
            }
        )
    return pending


def _step_remainder_tolerance(db, batch_id: str) -> Decimal:
    """Value of one quantity step per leg, at that leg's own fill price.

    Buying gross and selling gross leaves the spot fee as a sub-step quantity
    gap, which shows up as a few cents of "exposure". Treating that as a live
    position would make every correctly closed pair un-releasable.
    """

    rows = db.execute(
        """
        SELECT leg.instrument_id,
               (
                   SELECT cs.quantity_step FROM contract_specifications AS cs
                   WHERE cs.instrument_id = leg.instrument_id
                   ORDER BY cs.effective_from DESC LIMIT 1
               ) AS quantity_step
        FROM execution_batch_legs AS leg
        WHERE leg.batch_id = ?
        """,
        (batch_id,),
    ).fetchall()
    total = Decimal(0)
    for row in rows:
        step = _decimal(row["quantity_step"])
        if step is None or step <= 0:
            continue
        price_row = db.execute(
            """
            SELECT f.price FROM fills AS f
            WHERE f.instrument_id = ?
              AND f.order_id IN (
                  SELECT order_id FROM execution_batch_legs
                   WHERE batch_id = ? AND order_id IS NOT NULL
                  UNION
                  SELECT order_id FROM funding_perpetual_attempts
                   WHERE batch_id = ? AND order_id IS NOT NULL
                  UNION
                  SELECT order_id FROM funding_spot_release_commands
                   WHERE batch_id = ? AND order_id IS NOT NULL
              )
            ORDER BY f.occurred_at DESC LIMIT 1
            """,
            (row["instrument_id"], batch_id, batch_id, batch_id),
        ).fetchone()
        price = _decimal(price_row["price"]) if price_row is not None else None
        if price is None or price <= 0:
            continue
        total += step * price
    return total


def _venue_perpetual_flat(db, batch_id: str) -> tuple[bool | None, str | None, list[str]]:
    """Ask the venue whether the perpetual leg is still open.

    Returns ``(flat, error, instrumentIds)``. ``flat`` is ``None`` when the venue
    could not be reached, which the caller must handle explicitly rather than
    silently treating as flat.
    """

    rows = db.execute(
        """
        SELECT DISTINCT leg.account_id, leg.instrument_id, instrument.instrument_type
        FROM execution_batch_legs AS leg
        LEFT JOIN instruments AS instrument ON instrument.id = leg.instrument_id
        WHERE leg.batch_id = ?
        """,
        (batch_id,),
    ).fetchall()
    account_ids = sorted({str(row["account_id"]) for row in rows if row["account_id"]})
    perpetual_ids = [
        str(row["instrument_id"])
        for row in rows
        if str(row["instrument_type"] or "") in {"crypto_perp", "perp", "perpetual", "swap"}
    ]
    if not account_ids:
        return None, "批次没有可用账户，无法核对场馆持仓", []
    settings = get_settings()
    positions: list[dict[str, Any]] = []
    try:
        for account_id in account_ids:
            response = runtime_transport.get(
                f"{settings.runtime_base_url}/venue/positions",
                params={"accountId": account_id},
            )
            response.raise_for_status()
            payload = response.json()
            if isinstance(payload, list):
                positions.extend(item for item in payload if isinstance(item, dict))
    except Exception as exc:  # noqa: BLE001 - the caller decides how to degrade
        LOGGER.warning("manual release could not read venue positions: %s", exc)
        return None, f"场馆持仓不可读：{exc}", perpetual_ids
    if not perpetual_ids:
        return True, None, perpetual_ids
    for position in positions:
        instrument_id = str(position.get("instrumentId") or "")
        if instrument_id not in perpetual_ids:
            continue
        net = _decimal(position.get("netQuantity"))
        if net is None:
            return None, f"场馆未给出 {instrument_id} 的净持仓", perpetual_ids
        if net != 0:
            return False, f"场馆仍有 {instrument_id} 净持仓 {net}", perpetual_ids
    return True, None, perpetual_ids


def _build_evidence(db, batch_id: str, *, check_venue: bool) -> dict[str, Any]:
    residual, currency, quality, proof = exposure_evidence(db, batch_id)
    tolerance = _step_remainder_tolerance(db, batch_id)
    working = _working_orders(db, batch_id)
    pending = _pending_releases(db, batch_id)
    venue_flat: bool | None = None
    venue_error: str | None = None
    perpetual_ids: list[str] = []
    if check_venue:
        venue_flat, venue_error, perpetual_ids = _venue_perpetual_flat(db, batch_id)
    return {
        "residualExposure": str(residual),
        "residualCurrency": currency,
        "exposureQuality": quality,
        "stepRemainderTolerance": str(tolerance),
        "withinStepRemainder": residual <= tolerance if tolerance > 0 else residual == 0,
        "workingOrders": working,
        "pendingReleases": pending,
        "venueChecked": check_venue,
        "venuePerpetualFlat": venue_flat,
        "venueError": venue_error,
        "perpetualInstrumentIds": perpetual_ids,
        "orders": proof,
    }


def _blockers(evidence: dict[str, Any], *, acknowledge_venue_unavailable: bool) -> list[str]:
    if evidence["exposureQuality"] != "complete":
        return ["exposure_unverified"]
    problems: list[str] = []
    if not evidence["withinStepRemainder"]:
        problems.append("exposure_not_flat")
    if evidence["workingOrders"]:
        problems.append("orders_still_working")
    if evidence["pendingReleases"]:
        problems.append("spot_release_pending")
    if not evidence["venueChecked"]:
        return problems
    venue_flat = evidence["venuePerpetualFlat"]
    if venue_flat is False:
        problems.append("venue_position_open")
    elif venue_flat is None and not acknowledge_venue_unavailable:
        problems.append("venue_unverified")
    return problems


def release_manual_batch(
    *,
    batch_id: str,
    reason: str,
    actor: str | None = None,
    acknowledge_venue_unavailable: bool = False,
    check_venue: bool = True,
) -> dict[str, Any]:
    """Release one batch's lease and reservations after proving it is flat.

    Raises ``HTTPException`` with a machine-readable ``code`` when the evidence
    does not support the release, so a caller cannot turn an open position into a
    "canceled" record by retrying.
    """

    if not str(batch_id or "").strip():
        raise HTTPException(status_code=422, detail="batchId 不能为空")
    clean_reason = str(reason or "").strip()
    if len(clean_reason) < 4:
        raise HTTPException(status_code=422, detail="必须填写解除原因（至少 4 个字符）")

    with connection() as db:
        batch = _batch_row(db, batch_id)
        if batch is None:
            raise HTTPException(status_code=404, detail="执行批次不存在")
        previous_status = str(batch["status"])
        if previous_status == RELEASED_BATCH_STATUS:
            released = db.execute(
                """
                SELECT COUNT(*) AS total FROM execution_resource_claims
                WHERE owner_type = 'batch' AND owner_id = ? AND status = 'active'
                """,
                (batch_id,),
            ).fetchone()["total"]
            if released == 0:
                return {
                    "batchId": batch_id,
                    "released": False,
                    "alreadyReleased": True,
                    "previousStatus": previous_status,
                    "status": previous_status,
                    "evidence": None,
                    "releasedClaims": 0,
                    "releasedReservations": 0,
                }
        if previous_status != RELEASABLE_BATCH_STATUS:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "status_not_releasable",
                    "message": f"批次状态 {previous_status} 不在人工处置中，无需解除",
                    "status": previous_status,
                },
            )

        evidence = _build_evidence(db, batch_id, check_venue=check_venue)
        problems = _blockers(evidence, acknowledge_venue_unavailable=acknowledge_venue_unavailable)
        if problems:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "exposure_not_releasable",
                    "message": "存在敞口或证据不足，拒绝解除",
                    "problems": problems,
                    "evidence": evidence,
                },
            )

        at = _now()
        note = f"；人工解除（{actor or 'unknown'}）：{clean_reason}"
        previous_reason = batch["failure_reason"] or ""
        db.execute(
            "UPDATE execution_batches SET status = ?, failure_reason = ?, updated_at = ? "
            "WHERE id = ?",
            (RELEASED_BATCH_STATUS, previous_reason + note, at, batch_id),
        )
        instruction_id = batch["strategy_instruction_id"]
        if instruction_id:
            db.execute(
                "UPDATE strategy_runs SET status = 'failed', failure_reason = ?, "
                "updated_at = ? WHERE id = ? AND status = ?",
                (previous_reason + note, at, instruction_id, RELEASABLE_BATCH_STATUS),
            )
        claims_before = db.execute(
            "SELECT COUNT(*) AS total FROM execution_resource_claims "
            "WHERE owner_type = 'batch' AND owner_id = ? AND status = 'active'",
            (batch_id,),
        ).fetchone()["total"]
        reservations_before = db.execute(
            "SELECT COUNT(*) AS total FROM execution_balance_reservations "
            "WHERE owner_type = 'batch' AND owner_id = ? AND status = 'active'",
            (batch_id,),
        ).fetchone()["total"]
        release_claims_for_owner("batch", batch_id, db=db)
        release_reservations_for_owner("batch", batch_id, db=db)
        db.execute(
            "INSERT INTO audit_events (id, event_type, subject_type, subject_id, "
            "details_json, created_at) VALUES (?,?,?,?,?,?)",
            (
                str(uuid4()),
                "execution_batch_manual_released",
                "execution_batch",
                batch_id,
                json.dumps(
                    {
                        "actor": actor,
                        "reason": clean_reason,
                        "previousStatus": previous_status,
                        "status": RELEASED_BATCH_STATUS,
                        "acknowledgeVenueUnavailable": acknowledge_venue_unavailable,
                        "evidence": evidence,
                        "releasedClaims": claims_before,
                        "releasedReservations": reservations_before,
                    },
                    ensure_ascii=False,
                    sort_keys=True,
                ),
                at,
            ),
        )

    # Projection is best effort: the lease is already gone and a projection
    # failure must never make the caller think the release did not happen.
    try:
        from app.execution_records import sync_execution_record

        sync_execution_record(batch_id)
    except Exception:  # noqa: BLE001
        LOGGER.exception("manual release could not refresh execution record %s", batch_id)

    return {
        "batchId": batch_id,
        "released": True,
        "alreadyReleased": False,
        "previousStatus": previous_status,
        "status": RELEASED_BATCH_STATUS,
        "strategyInstructionStatus": "failed" if batch["strategy_instruction_id"] else None,
        "releasedClaims": claims_before,
        "releasedReservations": reservations_before,
        "evidence": evidence,
    }


def list_releasable_batches() -> list[dict[str, Any]]:
    """Manual-intervention batches with their current release blockers.

    Lets the UI show *why* a batch cannot be released instead of making the
    operator guess, without requiring one request per batch.
    """

    with connection() as db:
        rows = db.execute(
            """
            SELECT id, strategy_key, account_id, failure_reason, created_at, updated_at
            FROM execution_batches
            WHERE status = ?
            ORDER BY created_at DESC
            """,
            (RELEASABLE_BATCH_STATUS,),
        ).fetchall()
        items = []
        for row in rows:
            evidence = _build_evidence(db, str(row["id"]), check_venue=False)
            items.append(
                {
                    "batchId": str(row["id"]),
                    "strategyKey": row["strategy_key"],
                    "accountId": row["account_id"],
                    "failureReason": row["failure_reason"],
                    "createdAt": row["created_at"],
                    "updatedAt": row["updated_at"],
                    "blockers": _blockers(evidence, acknowledge_venue_unavailable=False),
                    "evidence": evidence,
                }
            )
    return items
