"""Organization creation, membership, invitations and role checks."""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.errors import BadRequestError, ForbiddenError, NotFoundError
from app.models.organization import (
    Organization,
    OrganizationAuditEvent,
    OrganizationInvitation,
    OrganizationMember,
)
from app.models.user import User
from app.services.email import EmailError, send_email

router = APIRouter(prefix="/api/organizations", tags=["organizations"])

ORGANIZATION_ROLES = {"owner", "admin", "manager", "member", "viewer"}
MANAGEMENT_ROLES = {"owner", "admin"}
MUTATION_ROLES = {"owner", "admin", "manager", "member"}


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    slug: str = Field(min_length=2, max_length=128)
    country: str = Field(default="KE", min_length=2, max_length=2)


class InvitationCreate(BaseModel):
    email: EmailStr
    role: Literal["admin", "manager", "member", "viewer"] = "member"
    expires_in_days: int = Field(default=7, ge=1, le=30)


class InvitationAccept(BaseModel):
    token: str = Field(min_length=16, max_length=128)


class MembershipUpdate(BaseModel):
    role: Literal["admin", "manager", "member", "viewer"]


class OrganizationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=255)
    country: str | None = Field(default=None, min_length=2, max_length=2)
    business_type: Literal["business", "real_estate_agency", "agency", "team", "nonprofit"] = "business"
    description: str = Field(default="", max_length=2000)


class MembershipStatusUpdate(BaseModel):
    status: Literal["active", "suspended"]


class OwnershipTransfer(BaseModel):
    membership_id: str = Field(min_length=16, max_length=32)
    confirmation: Literal["TRANSFER_OWNER"] = "TRANSFER_OWNER"


def _slug(value: str) -> str:
    return "-".join(value.strip().lower().replace("_", "-").split())


def membership(db: Session, organization_id: str, user_id: str) -> OrganizationMember | None:
    return db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == organization_id,
            OrganizationMember.user_id == user_id,
        )
    )


def require_membership(
    db: Session,
    organization_id: str,
    user: User,
    *,
    roles: set[str],
) -> OrganizationMember:
    row = membership(db, organization_id, user.id)
    if row is None:
        raise ForbiddenError("You are not a member of this organization.", "NOT_ORGANIZATION_MEMBER")
    if getattr(row, "status", "active") != "active":
        raise ForbiddenError("Your organization membership is suspended.", "ORGANIZATION_MEMBERSHIP_SUSPENDED")
    if row.role not in roles:
        raise ForbiddenError("Your organization role does not allow this action.", "INSUFFICIENT_ORGANIZATION_ROLE")
    return row


def active_organization_id(request, user: User) -> str | None:
    supplied = request.headers.get("X-Organization-ID")
    if supplied:
        return supplied.strip()[:32]
    prefs = user.prefs or {}
    value = prefs.get("active_organization_id")
    return str(value)[:32] if isinstance(value, str) and value else None


def _org_out(row: Organization) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "slug": row.slug,
        "country": row.country,
        "business_type": row.business_type,
        "description": row.description,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def _audit(
    db: Session,
    organization_id: str,
    actor_user_id: str | None,
    action: str,
    target_type: str = "",
    target_id: str = "",
    details: str = "",
) -> None:
    db.add(OrganizationAuditEvent(
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        details=details,
    ))


@router.get("")
def list_organizations(user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Organization)
        .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
        .where(OrganizationMember.user_id == user.id)
        .order_by(Organization.name)
    ).all()
    return {"success": True, "organizations": [_org_out(row) for row in rows]}


@router.post("", status_code=201)
def create_organization(payload: OrganizationCreate,
                        user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    slug = _slug(payload.slug)
    if db.scalar(select(Organization).where(Organization.slug == slug)):
        raise BadRequestError("An organization with this slug already exists.", "ORGANIZATION_SLUG_TAKEN")
    row = Organization(
        name=payload.name.strip(),
        slug=slug,
        country=payload.country.upper(),
        created_by_user_id=user.id,
    )
    db.add(row)
    db.flush()
    db.add(OrganizationMember(
        organization_id=row.id,
        user_id=user.id,
        role="owner",
        invited_by_user_id=user.id,
    ))
    _audit(db, row.id, user.id, "organization.created", "organization", row.id, "Organization workspace created.")
    prefs = dict(user.prefs or {})
    prefs["active_organization_id"] = row.id
    user.prefs = prefs
    db.commit()
    db.refresh(row)
    return {"success": True, "organization": _org_out(row)}


@router.patch("/{organization_id}")
def update_organization(
    organization_id: str,
    payload: OrganizationUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(Organization, organization_id)
    if row is None:
        raise NotFoundError("Organization not found.", "ORGANIZATION_NOT_FOUND")
    require_membership(db, organization_id, user, roles=MANAGEMENT_ROLES)
    if payload.name is not None:
        row.name = payload.name.strip()
    if payload.country is not None:
        row.country = payload.country.upper()
    row.business_type = payload.business_type
    row.description = payload.description.strip()
    _audit(db, organization_id, user.id, "organization.profile.updated", "organization", organization_id, "Organization profile updated.")
    db.commit()
    db.refresh(row)
    return {"success": True, "organization": _org_out(row)}


@router.post("/{organization_id}/invitations", status_code=201)
async def invite_member(organization_id: str, payload: InvitationCreate,
                        user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    require_membership(db, organization_id, user, roles=MANAGEMENT_ROLES)
    email = str(payload.email).strip().lower()
    existing = db.scalar(
        select(User).where(User.email == email)
    )
    if existing:
        existing_member = membership(db, organization_id, existing.id)
        if existing_member:
            raise BadRequestError("This user is already a member.", "ALREADY_MEMBER")
    pending = db.scalar(
        select(OrganizationInvitation).where(
            OrganizationInvitation.organization_id == organization_id,
            OrganizationInvitation.email == email,
            OrganizationInvitation.accepted_at.is_(None),
            OrganizationInvitation.revoked_at.is_(None),
        )
    )
    if pending is not None:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        if pending.expires_at > now:
            raise BadRequestError("A pending invitation already exists for this account.", "INVITATION_PENDING")
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    invitation = OrganizationInvitation(
        organization_id=organization_id,
        email=email,
        role=payload.role,
        token_hash=token_hash,
        invited_by_user_id=user.id,
        expires_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=payload.expires_in_days),
    )
    db.add(invitation)
    _audit(db, organization_id, user.id, "organization.invitation.created", "invitation", "", f"Invitation created for {email}.")
    db.commit()
    db.refresh(invitation)
    organization = db.get(Organization, organization_id)
    subject = f"Invitation to join {organization.name if organization else 'a Jalora organization'}"
    body = (
        f"You were invited to join {organization.name if organization else 'a Jalora organization'} "
        f"as {payload.role}.\n\n"
        f"Enter this invitation token in Jalora: {token}\n"
        f"This invitation expires in {payload.expires_in_days} day(s)."
    )
    try:
        receipt = await send_email(
            user_id=user.id,
            recipient=email,
            subject=subject,
            body=body,
        )
        if receipt.provider == "gmail":
            invitation.delivery_status = "delivered"
        else:
            invitation.delivery_status = "not_delivered_mock"
        invitation.delivery_provider = receipt.provider
        invitation.delivery_message_id = receipt.message_id
        invitation.delivery_error = ""
        invitation.delivered_at = datetime.now(timezone.utc).replace(tzinfo=None) if receipt.provider == "gmail" else None
    except EmailError as exc:
        invitation.delivery_status = "failed"
        invitation.delivery_provider = ""
        invitation.delivery_error = exc.detail
    db.commit()
    db.refresh(invitation)
    return {
        "success": True,
        "invitation": {
            "id": invitation.id,
            "email": invitation.email,
            "role": invitation.role,
            "expires_at": invitation.expires_at.isoformat(),
            "token": token,
            "delivery_status": invitation.delivery_status,
            "delivery_provider": invitation.delivery_provider,
            "delivery_error": invitation.delivery_error,
        },
    }


@router.post("/invitations/accept")
def accept_invitation(payload: InvitationAccept,
                      user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    token_hash = hashlib.sha256(payload.token.encode("utf-8")).hexdigest()
    invitation = db.scalar(
        select(OrganizationInvitation).where(
            OrganizationInvitation.token_hash == token_hash,
        )
    )
    if invitation is None:
        raise NotFoundError("Invitation not found.", "INVITATION_NOT_FOUND")
    if invitation.accepted_at or invitation.revoked_at:
        raise BadRequestError("This invitation is no longer active.", "INVITATION_INACTIVE")
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if invitation.expires_at <= now:
        raise BadRequestError("This invitation has expired.", "INVITATION_EXPIRED")
    if invitation.email.lower() != user.email.lower():
        raise ForbiddenError("This invitation belongs to another account.", "INVITATION_FORBIDDEN")
    existing = membership(db, invitation.organization_id, user.id)
    if existing:
        raise BadRequestError("You are already a member.", "ALREADY_MEMBER")
    db.add(OrganizationMember(
        organization_id=invitation.organization_id,
        user_id=user.id,
        role=invitation.role,
        invited_by_user_id=invitation.invited_by_user_id,
    ))
    invitation.accepted_at = now
    prefs = dict(user.prefs or {})
    prefs["active_organization_id"] = invitation.organization_id
    user.prefs = prefs
    _audit(db, invitation.organization_id, user.id, "organization.invitation.accepted", "invitation", invitation.id, "Invitation accepted.")
    db.commit()
    return {"success": True, "organization_id": invitation.organization_id}


@router.get("/{organization_id}/invitations")
def list_invitations(
    organization_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_membership(db, organization_id, user, roles=ORGANIZATION_ROLES)
    rows = db.scalars(
        select(OrganizationInvitation)
        .where(OrganizationInvitation.organization_id == organization_id)
        .order_by(OrganizationInvitation.created_at.desc())
        .limit(100)
    ).all()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    return {"success": True, "invitations": [{
        "id": row.id,
        "email": row.email,
        "role": row.role,
        "expires_at": row.expires_at.isoformat(),
        "accepted_at": row.accepted_at.isoformat() if row.accepted_at else None,
        "revoked_at": row.revoked_at.isoformat() if row.revoked_at else None,
        "status": "accepted" if row.accepted_at else "revoked" if row.revoked_at else "expired" if row.expires_at <= now else "pending",
        "delivery_status": row.delivery_status,
        "delivery_provider": row.delivery_provider,
        "delivery_error": row.delivery_error,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    } for row in rows]}


@router.post("/{organization_id}/invitations/{invitation_id}/cancel")
def cancel_invitation(
    organization_id: str,
    invitation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_membership(db, organization_id, user, roles=MANAGEMENT_ROLES)
    invitation = db.get(OrganizationInvitation, invitation_id)
    if invitation is None or invitation.organization_id != organization_id:
        raise NotFoundError("Invitation not found.", "INVITATION_NOT_FOUND")
    if invitation.accepted_at:
        raise BadRequestError("An accepted invitation cannot be cancelled.", "INVITATION_ALREADY_ACCEPTED")
    if invitation.revoked_at:
        raise BadRequestError("This invitation is already revoked.", "INVITATION_ALREADY_REVOKED")
    invitation.revoked_at = datetime.now(timezone.utc).replace(tzinfo=None)
    _audit(db, organization_id, user.id, "organization.invitation.cancelled", "invitation", invitation.id, "Invitation cancelled.")
    db.commit()
    return {"success": True, "invitation_id": invitation.id}


@router.post("/{organization_id}/invitations/{invitation_id}/resend")
async def resend_invitation(
    organization_id: str,
    invitation_id: str,
    payload: InvitationCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_membership(db, organization_id, user, roles=MANAGEMENT_ROLES)
    old = db.get(OrganizationInvitation, invitation_id)
    if old is None or old.organization_id != organization_id:
        raise NotFoundError("Invitation not found.", "INVITATION_NOT_FOUND")
    if old.accepted_at:
        raise BadRequestError("An accepted invitation cannot be resent.", "INVITATION_ALREADY_ACCEPTED")
    old.revoked_at = datetime.now(timezone.utc).replace(tzinfo=None)
    email = str(payload.email).strip().lower() or old.email.lower()
    token = secrets.token_urlsafe(32)
    new = OrganizationInvitation(
        organization_id=organization_id,
        email=email,
        role=payload.role,
        token_hash=hashlib.sha256(token.encode("utf-8")).hexdigest(),
        invited_by_user_id=user.id,
        expires_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=payload.expires_in_days),
    )
    db.add(new)
    _audit(db, organization_id, user.id, "organization.invitation.resend", "invitation", "", f"Invitation resent for {email}.")
    db.commit()
    db.refresh(new)
    organization = db.get(Organization, organization_id)
    try:
        receipt = await send_email(
            user_id=user.id,
            recipient=email,
            subject=f"Invitation to join {organization.name if organization else 'a Jalora organization'}",
            body=f"You were invited as {payload.role}. Enter this invitation token in Jalora: {token}",
        )
        new.delivery_status = "delivered" if receipt.provider == "gmail" else "not_delivered_mock"
        new.delivery_provider = receipt.provider
        new.delivery_message_id = receipt.message_id
        new.delivery_error = ""
        new.delivered_at = datetime.now(timezone.utc).replace(tzinfo=None) if receipt.provider == "gmail" else None
    except EmailError as exc:
        new.delivery_status = "failed"
        new.delivery_provider = ""
        new.delivery_error = exc.detail
    db.commit()
    db.refresh(new)
    return {"success": True, "invitation": {
        "id": new.id,
        "email": new.email,
        "role": new.role,
        "expires_at": new.expires_at.isoformat(),
        "token": token,
        "delivery_status": new.delivery_status,
        "delivery_provider": new.delivery_provider,
        "delivery_error": new.delivery_error,
    }}


@router.get("/{organization_id}/members")
def list_members(organization_id: str,
                 user: User = Depends(get_current_user),
                 db: Session = Depends(get_db),
                 search: str | None = Query(default=None, max_length=255),
                 role: str | None = Query(default=None, max_length=32),
                 status: str | None = Query(default=None, max_length=32),
                 limit: int = Query(default=50, ge=1, le=200),
                 offset: int = Query(default=0, ge=0)):
    require_membership(db, organization_id, user, roles=ORGANIZATION_ROLES)
    stmt = (
        select(OrganizationMember)
        .join(User, User.id == OrganizationMember.user_id)
        .where(OrganizationMember.organization_id == organization_id)
    )
    if search:
        stmt = stmt.where(User.email.ilike(f"%{search.strip()}%"))
    if role:
        stmt = stmt.where(OrganizationMember.role == role)
    if status:
        stmt = stmt.where(OrganizationMember.status == status)
    count_stmt = stmt.with_only_columns(func.count()).order_by(None)
    total = int(db.scalar(count_stmt) or 0)
    rows = db.scalars(
        stmt.order_by(OrganizationMember.created_at)
        .limit(limit)
        .offset(offset)
    ).all()
    member_ids = {row.user_id: row for row in rows}
    users = db.scalars(select(User).where(User.id.in_(member_ids))).all()
    user_by_id = {item.id: item for item in users}
    return {"success": True, "total": total, "limit": limit, "offset": offset, "members": [{
        "id": row.id,
        "user_id": row.user_id,
        "email": user_by_id[row.user_id].email if row.user_id in user_by_id else "",
        "role": row.role,
        "status": getattr(row, "status", "active"),
        "created_at": row.created_at.isoformat() if row.created_at else None,
    } for row in rows]}


@router.patch("/{organization_id}/members/{membership_id}")
def update_member(organization_id: str, membership_id: str, payload: MembershipUpdate,
                  user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    require_membership(db, organization_id, user, roles=MANAGEMENT_ROLES)
    row = db.get(OrganizationMember, membership_id)
    if row is None or row.organization_id != organization_id:
        raise NotFoundError("Membership not found.", "MEMBERSHIP_NOT_FOUND")
    if row.role == "owner":
        raise BadRequestError("The owner role cannot be changed here.", "OWNER_ROLE_PROTECTED")
    if payload.role == "owner":
        raise BadRequestError("Owner role must be transferred through a dedicated flow.", "OWNER_ROLE_PROTECTED")
    row.role = payload.role
    _audit(db, organization_id, user.id, "organization.member.role.updated", "member", row.id, f"Member role changed to {payload.role}.")
    db.commit()
    return {"success": True, "membership": {
        "id": row.id, "user_id": row.user_id, "role": row.role,
    }}


@router.patch("/{organization_id}/members/{membership_id}/status")
def update_member_status(
    organization_id: str,
    membership_id: str,
    payload: MembershipStatusUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_membership(db, organization_id, user, roles=MANAGEMENT_ROLES)
    row = db.get(OrganizationMember, membership_id)
    if row is None or row.organization_id != organization_id:
        raise NotFoundError("Membership not found.", "MEMBERSHIP_NOT_FOUND")
    if row.role == "owner":
        raise BadRequestError("The owner membership status cannot be changed here.", "OWNER_MEMBERSHIP_PROTECTED")
    row.status = payload.status
    _audit(db, organization_id, user.id, "organization.member.status.updated", "member", row.id, f"Member status changed to {payload.status}.")
    db.commit()
    return {"success": True, "membership": {
        "id": row.id,
        "user_id": row.user_id,
        "role": row.role,
        "status": row.status,
    }}


@router.delete("/{organization_id}/members/{membership_id}")
def remove_member(
    organization_id: str,
    membership_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_membership(db, organization_id, user, roles=MANAGEMENT_ROLES)
    row = db.get(OrganizationMember, membership_id)
    if row is None or row.organization_id != organization_id:
        raise NotFoundError("Membership not found.", "MEMBERSHIP_NOT_FOUND")
    if row.role == "owner":
        raise BadRequestError("The owner membership cannot be removed here.", "OWNER_MEMBERSHIP_PROTECTED")
    removed_user_id = row.user_id
    db.delete(row)
    _audit(db, organization_id, user.id, "organization.member.removed", "member", membership_id, f"Member {removed_user_id} removed; personal account retained.")
    db.commit()
    return {"success": True, "removed_membership_id": membership_id}


@router.post("/{organization_id}/ownership/transfer")
def transfer_organization_ownership(
    organization_id: str,
    payload: OwnershipTransfer,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_membership(db, organization_id, user, roles={"owner"})
    current_owner = membership(db, organization_id, user.id)
    if current_owner is None:
        raise ForbiddenError("Only the owner can transfer ownership.", "NOT_ORGANIZATION_OWNER")
    target = db.get(OrganizationMember, payload.membership_id)
    if target is None or target.organization_id != organization_id:
        raise NotFoundError("Target membership not found.", "MEMBERSHIP_NOT_FOUND")
    if target.user_id == user.id:
        raise BadRequestError("The current owner cannot transfer ownership to themselves.", "INVALID_OWNER_TRANSFER")
    if getattr(target, "status", "active") != "active":
        raise BadRequestError("Ownership can only be transferred to an active member.", "OWNER_TARGET_INACTIVE")
    target.role = "owner"
    current_owner.role = "admin"
    _audit(
        db,
        organization_id,
        user.id,
        "organization.owner.transferred",
        "member",
        target.id,
        "Organization ownership transferred; previous owner changed to administrator.",
    )
    db.commit()
    return {
        "success": True,
        "new_owner_user_id": target.user_id,
        "previous_owner_role": "admin",
    }


@router.get("/{organization_id}/audit")
def list_organization_audit(
    organization_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_membership(db, organization_id, user, roles=ORGANIZATION_ROLES)
    rows = db.scalars(
        select(OrganizationAuditEvent)
        .where(OrganizationAuditEvent.organization_id == organization_id)
        .order_by(OrganizationAuditEvent.created_at.desc())
        .limit(500)
    ).all()
    return {"success": True, "events": [{
        "id": row.id,
        "actor_user_id": row.actor_user_id,
        "action": row.action,
        "target_type": row.target_type,
        "target_id": row.target_id,
        "details": row.details,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    } for row in rows]}
