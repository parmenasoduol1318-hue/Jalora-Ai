"""Staged commercial plans, entitlements and usage metering."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.errors import BadRequestError, NotFoundError
from app.models.subscription import SubscriptionPlan, UsageLedger, UserSubscription
from app.models.user import User

router = APIRouter(prefix="/api/billing", tags=["billing"])

DEFAULT_PLANS = [
    ("free", "Free", "Sandbox chat and property workflows", 0, {"chat": True, "properties": 25, "members": 1}),
    ("professional", "Professional", "Agency listings, CRM and higher quotas", 299900, {"chat": True, "properties": 500, "members": 10}),
    ("enterprise", "Enterprise", "Organization and commercial controls", 1299900, {"chat": True, "properties": 10000, "members": 100}),
]


class SandboxSubscriptionActivate(BaseModel):
    plan_code: Literal["free", "professional", "enterprise"] = "free"


class UsageRecord(BaseModel):
    metric: str = Field(min_length=1, max_length=64)
    units: int = Field(default=1, ge=1, le=100000)
    source: str = Field(default="system", max_length=64)


def _ensure_plans(db: Session) -> list[SubscriptionPlan]:
    for code, name, description, price, entitlements in DEFAULT_PLANS:
        row = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == code))
        if row is None:
            db.add(SubscriptionPlan(
                code=code,
                name=name,
                description=description,
                monthly_price_minor=price,
                currency="KES",
                entitlements=entitlements,
                active=True,
            ))
    db.commit()
    return list(db.scalars(select(SubscriptionPlan).where(SubscriptionPlan.active.is_(True)).order_by(SubscriptionPlan.monthly_price_minor)).all())


@router.get("/plans")
def list_plans(user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    plans = _ensure_plans(db)
    return {"success": True, "billing_mode": "sandbox", "live_charges_enabled": False, "plans": [{
        "code": row.code,
        "name": row.name,
        "description": row.description,
        "monthly_price_minor": row.monthly_price_minor,
        "currency": row.currency,
        "entitlements": row.entitlements or {},
    } for row in plans]}


@router.get("/subscription")
def get_subscription(user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    row = db.scalar(select(UserSubscription).where(UserSubscription.user_id == user.id))
    if row is None:
        return {"success": True, "subscription": {
            "plan_code": "free",
            "status": "sandbox",
            "provider": "none",
            "live_charges_enabled": False,
        }}
    return {"success": True, "subscription": {
        "plan_code": row.plan_code,
        "status": row.status,
        "provider": row.provider,
        "current_period_end": row.current_period_end.isoformat() if row.current_period_end else None,
        "live_charges_enabled": False,
    }}


@router.post("/subscription/sandbox")
def activate_sandbox_subscription(payload: SandboxSubscriptionActivate,
                                  user: User = Depends(get_current_user),
                                  db: Session = Depends(get_db)):
    plan = db.scalar(select(SubscriptionPlan).where(
        SubscriptionPlan.code == payload.plan_code,
        SubscriptionPlan.active.is_(True),
    ))
    if plan is None:
        _ensure_plans(db)
        plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == payload.plan_code))
    if plan is None:
        raise NotFoundError("Plan not found.", "PLAN_NOT_FOUND")
    row = db.scalar(select(UserSubscription).where(UserSubscription.user_id == user.id))
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if row is None:
        row = UserSubscription(
            user_id=user.id,
            plan_code=plan.code,
            status="sandbox",
            provider="none",
            current_period_start=now,
            current_period_end=now + timedelta(days=30),
        )
        db.add(row)
    else:
        row.plan_code = plan.code
        row.status = "sandbox"
        row.provider = "none"
        row.current_period_start = now
        row.current_period_end = now + timedelta(days=30)
    db.commit()
    db.refresh(row)
    return {"success": True, "subscription": {
        "plan_code": row.plan_code,
        "status": row.status,
        "provider": row.provider,
        "live_charges_enabled": False,
    }}


@router.post("/usage", status_code=201)
def record_usage(payload: UsageRecord,
                 user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    row = UsageLedger(
        user_id=user.id,
        organization_id=(user.prefs or {}).get("active_organization_id"),
        metric=payload.metric,
        units=payload.units,
        source=payload.source,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"success": True, "usage_id": row.id}


@router.get("/usage")
def usage_summary(metric: str | None = None,
                  user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    stmt = select(UsageLedger.metric, func.sum(UsageLedger.units)).where(
        UsageLedger.user_id == user.id
    )
    if metric:
        stmt = stmt.where(UsageLedger.metric == metric)
    stmt = stmt.group_by(UsageLedger.metric)
    totals = [{"metric": name, "units": int(units or 0)} for name, units in db.execute(stmt).all()]
    return {"success": True, "usage": totals}
