"""Owner-isolated African real-estate listings and lightweight CRM API."""
from __future__ import annotations

import asyncio
import csv
import hashlib
import logging
import re
import secrets
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from io import BytesIO, StringIO
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_current_user_for_asset, get_db
from app.config import get_settings
from app.errors import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    JaloraError,
    NotFoundError,
    ServiceUnavailableError,
)
from app.models.document import Document
from app.models.real_estate import (
    PropertyLead,
    PropertyLeadActivity,
    PropertyListing,
    PropertyListingHistory,
    PropertySavedListing,
    PropertySavedSearch,
    PropertyViewing,
    PropertyOffer,
    PropertyDeal,
    PropertyDealHistory,
    PropertyDealDocument,
    PropertyDealDocumentHistory,
    PropertyVerification,
    PropertyVerificationAudit,
    PropertyLease,
    PropertyLeaseHistory,
    PropertyLeaseRenewalOffer,
    PropertyInspection,
    PropertyRentSchedule,
    PropertyTenant,
    PropertyRentPayment,
    PropertyExpense,
    PropertyExpenseHistory,
    PropertyRentRecord,
    PropertyMaintenanceRequest,
    PropertyMaintenanceHistory,
    PropertyListingReport,
    PropertyDocument,
    PropertyConversation,
    PropertyConversationMessage,
    RealEstateAgentProfile,
    PropertyRecentlyViewed,
    PropertyOfferHistory,
    PropertySource,
    PropertySourceRecord,
    PropertySourceSyncRun,
    PropertyDevelopment,
    PropertyDevelopmentUnit,
)
from app.models.user import User, new_id, utcnow
from app.services.document_service import (
    MAX_BYTES_BY_EXTENSION,
    validate_archive_pdf_upload,
    validate_upload,
)
from app.api.organizations import (
    active_organization_id,
    membership,
    require_membership,
    MANAGEMENT_ROLES,
    MUTATION_ROLES,
    ORGANIZATION_ROLES,
)

router = APIRouter(prefix="/api/real-estate", tags=["real_estate"])
logger = logging.getLogger("jalora.real_estate")

MoneyAmount = Annotated[Decimal, Field(max_digits=14, decimal_places=2)]


def _validate_https_url(value: str | None) -> str | None:
    if value is None or not value.strip():
        return value
    try:
        parsed = urlsplit(value.strip())
        valid = (
            parsed.scheme.lower() == "https"
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
            and parsed.port != 0
        )
    except ValueError:
        valid = False
    if not valid:
        raise ValueError("Use a valid HTTPS URL approved by the property owner or provider.")
    return value.strip()


def _safe_https_url(value: str | None) -> str | None:
    try:
        return _validate_https_url(value)
    except ValueError:
        return None


class ListingCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=255)
    description: str = Field(default="", max_length=10000)
    listing_type: Literal["sale", "rent", "lease", "short_stay", "commercial_lease"] = "sale"
    property_type: Literal["residential", "commercial", "industrial", "agricultural", "land", "hospitality", "mixed_use", "development", "other"] = "residential"
    status: Literal["draft"] = "draft"
    country: str = Field(default="KE", min_length=2, max_length=2)
    currency: str = Field(default="KES", min_length=3, max_length=3)
    city: str = Field(default="", max_length=128)
    locality: str = Field(default="", max_length=128)
    address: str = Field(default="", max_length=255)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    price: MoneyAmount | None = Field(default=None, ge=0)
    rental_period: str = Field(default="", max_length=16)
    bedrooms: int | None = Field(default=None, ge=0, le=100)
    bathrooms: int | None = Field(default=None, ge=0, le=100)
    area_sqm: float | None = Field(default=None, ge=0)
    land_area_sqm: float | None = Field(default=None, ge=0)
    toilets: int | None = Field(default=None, ge=0, le=100)
    living_rooms: int | None = Field(default=None, ge=0, le=100)
    floors: int | None = Field(default=None, ge=0, le=200)
    plot_dimensions: str = Field(default="", max_length=128)
    parking_spaces: int | None = Field(default=None, ge=0, le=1000)
    year_built: int | None = Field(default=None, ge=1000, le=2100)
    construction_status: str = Field(default="", max_length=32)
    furnishing_status: str = Field(default="", max_length=32)
    property_condition: str = Field(default="", max_length=32)
    accessibility: str = Field(default="", max_length=255)
    building_materials: str = Field(default="", max_length=255)
    deposit_amount: MoneyAmount | None = Field(default=None, ge=0)
    service_charge: MoneyAmount | None = Field(default=None, ge=0)
    other_charges: MoneyAmount | None = Field(default=None, ge=0)
    payment_frequency: str = Field(default="", max_length=32)
    lease_duration: str = Field(default="", max_length=64)
    negotiable: bool = False
    availability_date: datetime | None = None
    amenities: list[str] = Field(default_factory=list, max_length=100)
    media_urls: list[str] = Field(default_factory=list, max_length=100)
    source: str = Field(default="owner", max_length=64)
    source_url: str = Field(default="", max_length=1024)
    jalora_transaction_authorized: bool = False
    organization_id: str | None = Field(default=None, max_length=32)
    assigned_agent_user_id: str | None = Field(default=None, max_length=32)

    @field_validator("source_url")
    @classmethod
    def validate_source_url(cls, value: str) -> str:
        return _validate_https_url(value) or ""


class ListingUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=10000)
    listing_type: Literal["sale", "rent", "lease", "short_stay", "commercial_lease"] | None = None
    property_type: Literal["residential", "commercial", "industrial", "agricultural", "land", "hospitality", "mixed_use", "development", "other"] | None = None
    country: str | None = Field(default=None, min_length=2, max_length=2)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    city: str | None = Field(default=None, max_length=128)
    locality: str | None = Field(default=None, max_length=128)
    address: str | None = Field(default=None, max_length=255)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    price: MoneyAmount | None = Field(default=None, ge=0)
    rental_period: str | None = Field(default=None, max_length=16)
    bedrooms: int | None = Field(default=None, ge=0, le=100)
    bathrooms: int | None = Field(default=None, ge=0, le=100)
    area_sqm: float | None = Field(default=None, ge=0)
    land_area_sqm: float | None = Field(default=None, ge=0)
    toilets: int | None = Field(default=None, ge=0, le=100)
    living_rooms: int | None = Field(default=None, ge=0, le=100)
    floors: int | None = Field(default=None, ge=0, le=200)
    plot_dimensions: str | None = Field(default=None, max_length=128)
    parking_spaces: int | None = Field(default=None, ge=0, le=1000)
    year_built: int | None = Field(default=None, ge=1000, le=2100)
    construction_status: str | None = Field(default=None, max_length=32)
    furnishing_status: str | None = Field(default=None, max_length=32)
    property_condition: str | None = Field(default=None, max_length=32)
    accessibility: str | None = Field(default=None, max_length=255)
    building_materials: str | None = Field(default=None, max_length=255)
    deposit_amount: MoneyAmount | None = Field(default=None, ge=0)
    service_charge: MoneyAmount | None = Field(default=None, ge=0)
    other_charges: MoneyAmount | None = Field(default=None, ge=0)
    payment_frequency: str | None = Field(default=None, max_length=32)
    lease_duration: str | None = Field(default=None, max_length=64)
    negotiable: bool | None = None
    availability_date: datetime | None = None
    amenities: list[str] | None = Field(default=None, max_length=100)
    media_urls: list[str] | None = Field(default=None, max_length=100)
    source_url: str | None = Field(default=None, max_length=1024)
    jalora_transaction_authorized: bool | None = None
    assigned_agent_user_id: str | None = Field(default=None, max_length=32)

    @field_validator("source_url")
    @classmethod
    def validate_source_url(cls, value: str | None) -> str | None:
        return _validate_https_url(value)


class ListingTransition(BaseModel):
    status: Literal[
        "draft", "pending_review", "approved", "active", "paused",
        "sold", "rented", "expired", "rejected", "archived",
    ]
    note: str = Field(default="", max_length=2000)


class LeadCreate(BaseModel):
    listing_id: str | None = None
    organization_id: str | None = Field(default=None, max_length=32)
    name: str = Field(min_length=1, max_length=255)
    email: str = Field(default="", max_length=255)
    phone: str = Field(default="", max_length=64)
    notes: str = Field(default="", max_length=10000)
    source: Literal["marketplace", "website", "referral", "social", "phone", "walk_in", "advertisement", "manual", "integration"] = "marketplace"
    assigned_agent_user_id: str | None = Field(default=None, max_length=32)
    follow_up_at: datetime | None = None


class LeadUpdate(BaseModel):
    stage: Literal["new", "contacted", "qualified", "viewing", "offer", "won", "lost"] | None = None
    notes: str | None = Field(default=None, max_length=10000)
    source: Literal["marketplace", "website", "referral", "social", "phone", "walk_in", "advertisement", "manual", "integration"] | None = None
    assigned_agent_user_id: str | None = Field(default=None, max_length=32)
    follow_up_at: datetime | None = None
    lost_reason: str | None = Field(default=None, max_length=255)


class LeadActivityCreate(BaseModel):
    activity_type: Literal["note", "call", "email", "meeting", "task", "status_change"] = "note"
    content: str = Field(min_length=1, max_length=10000)


class ViewingCreate(BaseModel):
    listing_id: str
    lead_id: str | None = None
    scheduled_at: datetime
    notes: str = Field(default="", max_length=10000)


class ViewingUpdate(BaseModel):
    scheduled_at: datetime | None = None
    status: Literal["requested", "confirmed", "completed", "cancelled", "no_show"] | None = None
    notes: str | None = Field(default=None, max_length=10000)


class SavedSearchCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    filters: dict = Field(default_factory=dict)
    enabled: bool = True
    organization_id: str | None = Field(default=None, max_length=32)


class SavedPropertyCreate(BaseModel):
    listing_id: str = Field(min_length=1, max_length=32)
    collection: str = Field(default="Favourites", min_length=1, max_length=100)
    note: str = Field(default="", max_length=5000)


class SavedPropertyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    collection: str | None = Field(default=None, min_length=1, max_length=100)
    note: str | None = Field(default=None, max_length=5000)


class OfferCreate(BaseModel):
    listing_id: str
    lead_id: str | None = None
    buyer_name: str = Field(min_length=1, max_length=255)
    amount: MoneyAmount = Field(gt=0)
    currency: str = Field(default="KES", min_length=3, max_length=3)
    terms: str = Field(default="", max_length=10000)


class OfferUpdate(BaseModel):
    status: Literal["draft", "submitted", "countered", "accepted", "rejected", "withdrawn"] | None = None
    amount: MoneyAmount | None = Field(default=None, gt=0)
    terms: str | None = Field(default=None, max_length=10000)


class DealCreate(BaseModel):
    listing_id: str
    offer_id: str | None = None


class DealUpdate(BaseModel):
    status: Literal["negotiation", "documents", "closing", "closed", "cancelled"] | None = None
    stage_notes: str | None = Field(default=None, max_length=10000)


class DealDocumentCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    additional_terms: str = Field(default="", max_length=5000)


class DealDocumentReview(BaseModel):
    status: Literal["approved", "rejected"]
    note: str = Field(min_length=5, max_length=2000)


class DealDocumentExecutedCopy(BaseModel):
    document_id: str = Field(min_length=1, max_length=32)


VerificationType = Literal[
    "listing_authority",
    "property_existence",
    "ownership_document_review",
    "location_verification",
    "image_authenticity",
    "duplicate_review",
    "identity_verification",
    "agent_verification",
    "agency_verification",
]


class VerificationCreate(BaseModel):
    verification_type: VerificationType
    evidence_description: str = Field(min_length=10, max_length=5000)
    evidence_document_ids: list[str] = Field(default_factory=list, max_length=10)


class VerificationResubmission(BaseModel):
    evidence_description: str = Field(min_length=10, max_length=5000)
    evidence_document_ids: list[str] = Field(default_factory=list, max_length=10)


class VerificationReview(BaseModel):
    status: Literal["IN_REVIEW", "VERIFIED", "REJECTED", "NEEDS_MORE_INFORMATION", "EXPIRED"]
    note: str = Field(min_length=5, max_length=2000)


class LeaseCreate(BaseModel):
    property_id: str
    lead_id: str | None = Field(default=None, max_length=32)
    tenant_name: str = Field(min_length=1, max_length=255)
    tenant_email: str = Field(default="", max_length=255)
    tenant_phone: str = Field(default="", max_length=64)
    start_date: datetime
    end_date: datetime
    rent_amount: MoneyAmount = Field(gt=0)
    currency: str = Field(default="KES", min_length=3, max_length=3)
    rent_due_day: int = Field(default=1, ge=1, le=28)
    deposit_amount: MoneyAmount = Field(default=Decimal("0.00"), ge=0)
    notes: str = Field(default="", max_length=10000)


class TenantLeaseClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=30, max_length=128)


class LeaseUpdate(BaseModel):
    status: Literal["active", "expired", "terminated"] | None = None
    end_date: datetime | None = None
    rent_amount: MoneyAmount | None = Field(default=None, gt=0)
    notes: str | None = Field(default=None, max_length=10000)
    amendment_note: str | None = Field(default=None, max_length=2000)


class LeaseRenewalOfferCreate(BaseModel):
    end_date: datetime
    rent_amount: MoneyAmount = Field(gt=0)
    currency: str = Field(default="KES", min_length=3, max_length=3)
    rent_due_day: int = Field(default=1, ge=1, le=28)
    deposit_amount: MoneyAmount = Field(default=Decimal("0.00"), ge=0)
    notes: str = Field(default="", max_length=10000)


class LeaseRenewalOfferResponse(BaseModel):
    status: Literal["accepted", "rejected"]
    response_note: str = Field(default="", max_length=10000)


class RentScheduleCreate(BaseModel):
    lease_id: str
    period_start: datetime
    period_end: datetime
    due_date: datetime
    amount_due: MoneyAmount = Field(gt=0)
    currency: str = Field(default="KES", min_length=3, max_length=3)
    notes: str = Field(default="", max_length=5000)


class RentScheduleUpdate(BaseModel):
    status: Literal["due", "partial", "paid", "waived", "void"] | None = None
    amount_paid: MoneyAmount | None = Field(default=None, ge=0)
    paid_at: datetime | None = None
    reference: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=5000)


class RentPaymentCreate(BaseModel):
    schedule_id: str
    amount: MoneyAmount = Field(gt=0)
    currency: str = Field(default="KES", min_length=3, max_length=3)
    payment_kind: Literal["manual_recorded", "external_confirmed"] = "manual_recorded"
    paid_at: datetime
    reference: str = Field(default="", max_length=255)
    notes: str = Field(default="", max_length=5000)


class RentPaymentCorrection(BaseModel):
    amount: MoneyAmount | None = Field(default=None, gt=0)
    paid_at: datetime | None = None
    reference: str | None = Field(default=None, max_length=255)
    notes: str = Field(min_length=5, max_length=5000)


class PropertyExpenseCreate(BaseModel):
    property_id: str = Field(min_length=1, max_length=32)
    lease_id: str | None = Field(default=None, max_length=32)
    category: Literal[
        "tax",
        "insurance",
        "utility",
        "maintenance",
        "management_fee",
        "capital_improvement",
        "other",
    ]
    amount: Decimal = Field(gt=0)
    currency: str = Field(default="KES", min_length=3, max_length=3)
    expense_date: date
    reference: str = Field(default="", max_length=255)
    notes: str = Field(default="", max_length=5000)


class PropertyExpenseVoid(BaseModel):
    reason: str = Field(min_length=5, max_length=2000)


class TenantCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    email: str = Field(default="", max_length=255)
    phone: str = Field(default="", max_length=64)
    property_id: str | None = Field(default=None, max_length=32)
    lease_id: str | None = Field(default=None, max_length=32)
    notes: str = Field(default="", max_length=5000)


class TenantUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=64)
    property_id: str | None = Field(default=None, max_length=32)
    lease_id: str | None = Field(default=None, max_length=32)
    status: Literal["active", "former", "blocked"] | None = None
    notes: str | None = Field(default=None, max_length=5000)

class RentRecordCreate(BaseModel):
    lease_id: str
    due_date: datetime
    amount_due: MoneyAmount = Field(gt=0)
    amount_received: MoneyAmount = Field(default=Decimal("0.00"), ge=0)
    status: Literal["due", "partial", "paid", "void"] = "due"
    received_at: datetime | None = None
    reference: str = Field(default="", max_length=255)


class MaintenanceCreate(BaseModel):
    property_id: str
    lease_id: str | None = None
    title: str = Field(min_length=1, max_length=255)
    description: str = Field(min_length=1, max_length=10000)
    category: Literal["general", "plumbing", "electrical", "security", "appliance", "structural", "cleaning", "other"] = "general"
    urgency: Literal["low", "normal", "high", "critical"] = "normal"
    attachment_document_ids: list[str] = Field(default_factory=list, max_length=10)


class MaintenanceUpdate(BaseModel):
    status: Literal["submitted", "acknowledged", "assigned", "in_progress", "completed", "closed", "cancelled"] | None = None
    assigned_to_user_id: str | None = None
    cost: MoneyAmount | None = Field(default=None, ge=0)
    completion_note: str | None = Field(default=None, max_length=10000)


class InspectionCreate(BaseModel):
    property_id: str
    lease_id: str | None = None
    inspection_date: datetime
    checklist: list[str] = Field(default_factory=list, max_length=100)
    findings: str = Field(default="", max_length=10000)
    follow_up_notes: str = Field(default="", max_length=10000)


class InspectionUpdate(BaseModel):
    status: Literal["scheduled", "in_progress", "completed", "cancelled"] | None = None
    checklist: list[str] | None = Field(default=None, max_length=100)
    findings: str | None = Field(default=None, max_length=10000)
    follow_up_notes: str | None = Field(default=None, max_length=10000)


class ListingReportCreate(BaseModel):
    category: Literal[
        "fake_listing",
        "stolen_photos",
        "unauthorized_agent",
        "false_ownership",
        "hidden_charges",
        "bait_and_switch",
        "inaccurate_location",
        "duplicate_listing",
        "already_unavailable",
        "misleading_description",
        "other",
    ]
    description: str = Field(min_length=10, max_length=5000)


class ListingReportResolve(BaseModel):
    status: Literal["under_review", "resolved", "dismissed", "action_required"]
    resolution_note: str = Field(min_length=5, max_length=2000)


class PropertyDocumentCreate(BaseModel):
    document_id: str = Field(min_length=1, max_length=32)
    category: Literal[
        "ownership",
        "listing_authority",
        "agency_agreement",
        "sale_agreement",
        "lease",
        "inspection",
        "valuation",
        "building_plan",
        "receipt",
        "maintenance",
        "tenant",
        "transaction",
        "other",
    ]
    listing_id: str | None = Field(default=None, max_length=32)
    expires_at: datetime | None = None
    notes: str = Field(default="", max_length=5000)


class PropertyConversationCreate(BaseModel):
    listing_id: str | None = Field(default=None, max_length=32)
    lead_id: str | None = Field(default=None, max_length=32)
    participant_user_id: str = Field(min_length=1, max_length=32)
    subject: str = Field(default="", max_length=255)


class PropertyMessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=10000)
    attachment_document_ids: list[str] = Field(default_factory=list, max_length=10)


class PropertyDocumentUpdate(BaseModel):
    status: Literal["submitted", "approved", "expired", "rejected"] | None = None
    notes: str | None = Field(default=None, max_length=5000)
    expires_at: datetime | None = None

class RealEstateAIQuery(BaseModel):
    message: str = Field(min_length=3, max_length=2000)


class NaturalLanguageSearch(BaseModel):
    message: str = Field(min_length=3, max_length=2000)


class PublicPropertySearch(BaseModel):
    query: str = Field(min_length=3, max_length=500)


REAL_ESTATE_ROLES = {
    "consumer",
    "tenant",
    "owner",
    "landlord",
    "property_manager",
    "agent",
    "agency",
    "developer",
    "investor",
}


class RealEstateRoleUpdate(BaseModel):
    roles: list[Literal[
        "consumer",
        "tenant",
        "owner",
        "landlord",
        "property_manager",
        "agent",
        "agency",
        "developer",
        "investor",
    ]] = Field(default_factory=list, max_length=9)
    preferred_role: Literal[
        "consumer",
        "tenant",
        "owner",
        "landlord",
        "property_manager",
        "agent",
        "agency",
        "developer",
        "investor",
    ] = "consumer"
    onboarding_complete: bool = True


class PropertySourceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=255)
    source_type: Literal["jalora", "owner", "agent", "agency", "developer", "partner", "portal", "csv"] = "partner"
    connection_method: Literal["direct", "rest_api", "xml_feed", "idx_feed", "csv_import", "partner_upload", "webhook"] = "csv_import"
    slug: str = Field(min_length=2, max_length=128)
    country_coverage: list[str] = Field(default_factory=lambda: ["KE"], max_length=54)
    sync_frequency: Literal["manual", "hourly", "daily", "weekly"] = "manual"
    display_permissions: list[str] = Field(default_factory=list, max_length=20)
    contact_routing: Literal["jalora", "advertiser", "partner"] = "jalora"
    jalora_transaction_authorized: bool = False
    attribution_rules: str = Field(default="", max_length=5000)
    update_policy: str = Field(default="", max_length=5000)
    deletion_policy: str = Field(default="", max_length=5000)


class PropertySourceImport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    external_listing_id: str = Field(min_length=1, max_length=255)
    external_url: str = Field(default="", max_length=1024)
    listing: dict = Field(default_factory=dict)
    availability_status: Literal["confirmed", "unconfirmed", "reserved", "sold", "rented", "withdrawn"] = "unconfirmed"

    @field_validator("external_url")
    @classmethod
    def validate_external_url(cls, value: str) -> str:
        return _validate_https_url(value) or ""


class ExternalPropertyEnquiryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=255)
    email: str = Field(default="", max_length=255)
    phone: str = Field(default="", max_length=64)
    message: str = Field(default="", max_length=5000)


class PublicPropertyEnquiryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=255)
    email: str = Field(default="", max_length=255)
    phone: str = Field(default="", max_length=64)
    message: str = Field(default="", max_length=5000)


class PropertyDevelopmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=255)
    description: str = Field(default="", max_length=10000)
    country: str = Field(default="KE", min_length=2, max_length=2)
    city: str = Field(default="", max_length=128)
    locality: str = Field(default="", max_length=128)
    status: Literal["planned", "launching", "selling", "construction", "completed", "paused"] = "planned"
    construction_status: str = Field(default="", max_length=32)
    currency: str = Field(default="KES", min_length=3, max_length=3)
    payment_plan_supported: bool = False


class PropertyDevelopmentUnitCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    unit_reference: str = Field(min_length=1, max_length=64)
    unit_type: Literal["apartment", "house", "plot", "office", "shop", "warehouse", "hotel", "mixed_use", "other"] = "apartment"
    floor: str = Field(default="", max_length=32)
    bedrooms: int | None = Field(default=None, ge=0, le=100)
    bathrooms: int | None = Field(default=None, ge=0, le=100)
    area_sqm: float | None = Field(default=None, ge=0)
    price: MoneyAmount | None = Field(default=None, ge=0)
    currency: str = Field(default="KES", min_length=3, max_length=3)
    availability_status: Literal["available", "reserved", "sold", "rented", "withdrawn"] = "available"
    specifications: dict = Field(default_factory=dict)


class GeocodeRequest(BaseModel):
    location: str = Field(min_length=2, max_length=255)


class NearbyRequest(BaseModel):
    location: str = Field(min_length=2, max_length=255)
    query: str = Field(default="", max_length=255)
    radius_km: float = Field(default=5.0, ge=0.1, le=50)


class AgentProfileUpdate(BaseModel):
    organization_id: str | None = Field(default=None, max_length=32)
    license_number: str = Field(default="", max_length=128)
    bio: str = Field(default="", max_length=5000)
    specializations: list[str] = Field(default_factory=list, max_length=50)


class MortgageEstimate(BaseModel):
    principal: MoneyAmount = Field(gt=0)
    annual_interest_rate: float = Field(ge=0, le=100)
    years: int = Field(ge=1, le=50)


class YieldEstimate(BaseModel):
    purchase_price: MoneyAmount = Field(gt=0)
    annual_rent: MoneyAmount = Field(ge=0)
    annual_expenses: MoneyAmount = Field(ge=0)

VERIFICATION_REVIEW_TRANSITIONS = {
    "PENDING": {"IN_REVIEW", "VERIFIED", "REJECTED", "NEEDS_MORE_INFORMATION"},
    "IN_REVIEW": {"VERIFIED", "REJECTED", "NEEDS_MORE_INFORMATION"},
    "NEEDS_MORE_INFORMATION": set(),
    "VERIFIED": {"EXPIRED"},
    "REJECTED": set(),
    "EXPIRED": set(),
}


LISTING_TRANSITIONS = {
    "draft": {"pending_review", "archived"},
    "pending_review": {"draft", "approved", "rejected"},
    "approved": {"active", "draft"},
    "active": {"paused", "sold", "rented", "expired"},
    "paused": {"active", "archived"},
    "rejected": {"draft", "archived"},
    "sold": {"archived"},
    "rented": {"archived"},
    "expired": {"archived"},
    "archived": set(),
}


def _is_platform_moderator(user: User) -> bool:
    configured_ids = {
        value.strip()
        for value in get_settings().real_estate_moderator_user_ids.split(",")
        if value.strip()
    }
    return user.id in configured_ids


@router.get("/account/workspaces")
def get_real_estate_workspaces(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prefs = dict(user.prefs or {})
    stored_roles = prefs.get("real_estate_roles")
    selected_roles = (
        [role for role in stored_roles if role in REAL_ESTATE_ROLES]
        if isinstance(stored_roles, list)
        else []
    )
    if not selected_roles:
        selected_roles = ["consumer"]
    preferred_role = prefs.get("real_estate_preferred_role")
    if preferred_role not in selected_roles:
        preferred_role = selected_roles[0]

    organization_id = active_organization_id(request, user)
    authorized_workspaces = list(selected_roles)
    if organization_id:
        member = membership(db, organization_id, user.id)
        if member and member.role in {"owner", "admin"}:
            for role in ("agency", "agent"):
                if role not in authorized_workspaces:
                    authorized_workspaces.append(role)

    return {
        "success": True,
        "roles": authorized_workspaces,
        "preferred_role": preferred_role,
        "active_role": preferred_role,
        "onboarding_complete": bool(prefs.get("real_estate_onboarding_complete", False)),
        "organization_id": organization_id,
    }


@router.put("/account/workspaces")
def update_real_estate_workspaces(
    payload: RealEstateRoleUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    roles = list(dict.fromkeys(["consumer" if role == "consumer" else role for role in payload.roles]))
    if not roles:
        roles = ["consumer"]
    if payload.preferred_role not in roles:
        raise BadRequestError(
            "The preferred workspace must be included in selected workspaces.",
            "PREFERRED_REAL_ESTATE_ROLE_NOT_SELECTED",
        )
    prefs = dict(user.prefs or {})
    prefs["real_estate_roles"] = roles
    prefs["real_estate_preferred_role"] = payload.preferred_role
    prefs["real_estate_onboarding_complete"] = bool(payload.onboarding_complete)
    user.prefs = prefs
    db.commit()
    db.refresh(user)
    return {
        "success": True,
        "roles": roles,
        "preferred_role": payload.preferred_role,
        "active_role": payload.preferred_role,
        "onboarding_complete": bool(payload.onboarding_complete),
    }


def _require_listing_management(db: Session, listing: PropertyListing, user: User) -> None:
    if _is_platform_moderator(user) or listing.user_id == user.id:
        return
    if listing.organization_id:
        require_membership(db, listing.organization_id, user, roles=MUTATION_ROLES)
        return
    raise ForbiddenError("Only the listing owner can manage verification requests.", "NOT_LISTING_OWNER")


def _validate_verification_documents(
    db: Session,
    document_ids: list[str],
    user: User,
) -> list[str]:
    if len(set(document_ids)) != len(document_ids):
        raise BadRequestError("Evidence document IDs must be unique.", "DUPLICATE_EVIDENCE_DOCUMENT")
    if not document_ids:
        return []
    documents = db.scalars(select(Document).where(Document.id.in_(document_ids))).all()
    if len(documents) != len(document_ids) or any(
        document.user_id != user.id or document.status != "ready"
        for document in documents
    ):
        raise NotFoundError(
            "One or more evidence documents are unavailable.",
            "EVIDENCE_DOCUMENT_NOT_FOUND",
        )
    return document_ids


def _verification_out(
    row: PropertyVerification,
    *,
    include_document_ids: bool,
) -> dict:
    result = {
        "id": row.id,
        "listing_id": row.listing_id,
        "organization_id": row.organization_id,
        "submitted_by_user_id": row.submitted_by_user_id,
        "reviewer_user_id": row.reviewer_user_id,
        "verification_type": row.verification_type,
        "status": row.status,
        "evidence_description": row.evidence_description,
        "decision_note": row.decision_note,
        "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }
    if include_document_ids:
        result["evidence_document_ids"] = row.evidence_document_ids or []
    return result


def _record_verification_audit(
    db: Session,
    verification: PropertyVerification,
    *,
    actor_user_id: str | None,
    from_status: str | None,
    to_status: str,
    note: str,
) -> None:
    db.add(PropertyVerificationAudit(
        verification_id=verification.id,
        actor_user_id=actor_user_id,
        from_status=from_status,
        to_status=to_status,
        note=note,
    ))


def _public_verification_checks(db: Session, listing_id: str) -> list[dict]:
    rows = db.scalars(
        select(PropertyVerification)
        .where(PropertyVerification.listing_id == listing_id)
        .order_by(PropertyVerification.created_at.desc())
        .limit(50)
    ).all()
    return [{
        "verification_type": row.verification_type,
        "status": row.status,
        "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
    } for row in rows]


@router.get("/capabilities")
def get_capabilities(request: Request, user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    organization_id = active_organization_id(request, user)
    tenant_workspace = (user.prefs or {}).get("real_estate_preferred_role") == "tenant"
    preferred_role = (user.prefs or {}).get("real_estate_preferred_role") or "consumer"
    if organization_id:
        member = require_membership(
            db, organization_id, user,
            roles={"owner", "admin", "manager", "member", "viewer"},
        )
        role = member.role
        can_mutate = role in MUTATION_ROLES
        can_manage_agency = role in {"owner", "admin"}
    else:
        role = "individual"
        can_mutate = True
        can_manage_agency = False

    if tenant_workspace:
        role = "tenant"
        can_mutate = False
        can_manage_agency = False
    elif preferred_role in {
        "owner", "landlord", "property_manager", "developer", "agent",
        "agency", "investor",
    }:
        role = preferred_role

    can_moderate_listings = can_manage_agency or _is_platform_moderator(user)
    can_review_verifications = _is_platform_moderator(user)
    capabilities = {
        "can_manage_listings": can_mutate,
        "can_view_crm": (
            role == "individual"
            or role in MUTATION_ROLES
            or preferred_role in {
                "owner", "landlord", "property_manager", "developer", "agent",
                "agency",
            }
        ),
        "can_manage_crm": can_mutate or preferred_role in {
            "agent", "agency", "developer",
        },
        "can_manage_viewings": can_mutate,
        "can_manage_transactions": can_mutate,
        "can_manage_agency": can_manage_agency,
        "can_moderate_listings": can_moderate_listings,
        "can_submit_verification": can_mutate,
        "can_review_verifications": can_review_verifications,
    }
    if tenant_workspace:
        sections = ["overview", "tenant-portal"]
    elif preferred_role in {"owner", "landlord", "property_manager"}:
        sections = [
            "overview", "my-listings", "property-management", "leads",
            "viewings", "transactions", "messages", "documents",
            "market-intelligence", "agents",
        ]
        if preferred_role in {"owner", "landlord"}:
            sections.append("verification-center")
    elif preferred_role == "developer":
        sections = [
            "overview", "discover", "my-listings", "developments",
            "leads", "viewings", "transactions", "messages",
            "documents", "market-intelligence", "agents",
        ]
    elif preferred_role in {"agent", "agency"}:
        sections = [
            "overview", "agents", "my-listings", "leads", "viewings",
            "transactions", "messages", "documents", "market-intelligence",
        ]
        if preferred_role == "agency" and can_manage_agency:
            sections.insert(1, "agencies")
    elif preferred_role == "investor":
        sections = [
            "overview", "discover", "saved-properties", "saved-searches",
            "transactions", "market-intelligence", "ai-assistant", "messages",
        ]
    else:
        sections = [
            "overview", "discover", "saved-properties", "saved-searches",
            "viewings", "transactions", "ai-assistant", "messages",
            "market-intelligence", "agents",
        ]
        if capabilities["can_view_crm"]:
            sections.append("leads")
    if can_manage_agency and "agencies" not in sections:
        sections.insert(1, "agencies")
    if can_moderate_listings and "review-queue" not in sections:
        sections.append("review-queue")
    if can_review_verifications and "verification-center" not in sections:
        sections.append("verification-center")
    return {
        "success": True,
        "user_id": user.id,
        "role": role,
        "organization_id": organization_id,
        "capabilities": capabilities,
        "sections": sections,
    }


@router.get("/discover/countries")
def discover_african_countries():
    countries = [
        ("DZ","DZD","Algeria"), ("AO","AOA","Angola"), ("BJ","XOF","Benin"),
        ("BW","BWP","Botswana"), ("BF","XOF","Burkina Faso"), ("BI","BIF","Burundi"),
        ("CV","CVE","Cabo Verde"), ("CM","XAF","Cameroon"), ("CF","XAF","Central African Republic"),
        ("TD","XAF","Chad"), ("KM","KMF","Comoros"), ("CG","XAF","Republic of the Congo"),
        ("CD","CDF","Democratic Republic of the Congo"), ("CI","XOF","Côte d’Ivoire"),
        ("DJ","DJF","Djibouti"), ("EG","EGP","Egypt"), ("GQ","XAF","Equatorial Guinea"),
        ("ER","ERN","Eritrea"), ("SZ","SZL","Eswatini"), ("ET","ETB","Ethiopia"),
        ("GA","XAF","Gabon"), ("GM","GMD","Gambia"), ("GH","GHS","Ghana"),
        ("GN","GNF","Guinea"), ("GW","XOF","Guinea-Bissau"), ("KE","KES","Kenya"),
        ("LS","LSL","Lesotho"), ("LR","LRD","Liberia"), ("LY","LYD","Libya"),
        ("MG","MGA","Madagascar"), ("MW","MWK","Malawi"), ("ML","XOF","Mali"),
        ("MR","MRU","Mauritania"), ("MU","MUR","Mauritius"), ("MA","MAD","Morocco"),
        ("MZ","MZN","Mozambique"), ("NA","NAD","Namibia"), ("NE","XOF","Niger"),
        ("NG","NGN","Nigeria"), ("RW","RWF","Rwanda"), ("ST","STN","São Tomé and Príncipe"),
        ("SN","XOF","Senegal"), ("SC","SCR","Seychelles"), ("SL","SLL","Sierra Leone"),
        ("SO","SOS","Somalia"), ("ZA","ZAR","South Africa"), ("SS","SSP","South Sudan"),
        ("TZ","TZS","Tanzania"), ("TG","XOF","Togo"), ("TN","TND","Tunisia"),
        ("UG","UGX","Uganda"), ("ZM","ZMW","Zambia"), ("ZW","ZWL","Zimbabwe"),
    ]
    return {
        "success": True,
        "countries": [
            {"country_code": code, "currency": currency, "name": name}
            for code, currency, name in countries
        ],
    }


@router.get("/public/listings")
def public_search_listings(
    q: str | None = Query(default=None, max_length=255),
    country: str | None = Query(default=None, min_length=2, max_length=2),
    city: str | None = Query(default=None, max_length=128),
    listing_type: Literal["sale", "rent", "lease", "short_stay", "commercial_lease"] | None = None,
    property_type: Literal["residential", "commercial", "industrial", "agricultural", "land", "hospitality", "mixed_use", "development", "other"] | None = None,
    currency: str | None = Query(default=None, min_length=3, max_length=3),
    min_price: MoneyAmount | None = Query(default=None, ge=0),
    max_price: MoneyAmount | None = Query(default=None, ge=0),
    bedrooms: int | None = Query(default=None, ge=0),
    bathrooms: int | None = Query(default=None, ge=0),
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    stmt = select(PropertyListing).where(
        PropertyListing.status == "active",
        or_(
            PropertyListing.jalora_transaction_authorized.is_(True),
            PropertyListing.source_url != "",
        ),
    )
    if q:
        term = f"%{q.strip()}%"
        stmt = stmt.where(or_(PropertyListing.title.ilike(term), PropertyListing.description.ilike(term),
                              PropertyListing.city.ilike(term), PropertyListing.locality.ilike(term)))
    if country:
        stmt = stmt.where(PropertyListing.country == country.upper())
    if city:
        stmt = stmt.where(PropertyListing.city.ilike(f"%{city.strip()}%"))
    if listing_type:
        stmt = stmt.where(PropertyListing.listing_type == listing_type)
    if property_type:
        stmt = stmt.where(PropertyListing.property_type == property_type)
    if currency:
        stmt = stmt.where(PropertyListing.currency == currency.upper())
    if min_price is not None:
        stmt = stmt.where(PropertyListing.price >= min_price)
    if max_price is not None:
        stmt = stmt.where(PropertyListing.price <= max_price)
    if bedrooms is not None:
        stmt = stmt.where(PropertyListing.bedrooms >= bedrooms)
    if bathrooms is not None:
        stmt = stmt.where(PropertyListing.bathrooms >= bathrooms)
    total = db.scalar(stmt.with_only_columns(func.count(PropertyListing.id)).order_by(None)) or 0
    rows = db.scalars(stmt.order_by(PropertyListing.updated_at.desc()).offset(offset).limit(limit)).all()
    return {
        "success": True,
        "listings": [_listing_out(row, include_private=False) for row in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
        "source": "jalora",
    }


@router.get("/public/listings/{listing_id}")
def public_get_listing(listing_id: str, db: Session = Depends(get_db)):
    row = db.get(PropertyListing, listing_id)
    if (
        not row
        or row.status != "active"
        or (
            not row.jalora_transaction_authorized
            and not row.source_url
        )
    ):
        raise NotFoundError("This public listing is unavailable.", "PUBLIC_LISTING_NOT_FOUND")
    return {"success": True, "listing": _listing_out(row, include_private=False)}


@router.post("/public/listings/{listing_id}/enquiries", status_code=201)
def public_create_listing_enquiry(
    listing_id: str,
    payload: PublicPropertyEnquiryCreate,
    db: Session = Depends(get_db),
):
    listing = db.get(PropertyListing, listing_id)
    if not listing or listing.status != "active":
        raise NotFoundError("This public listing is unavailable.", "PUBLIC_LISTING_NOT_FOUND")
    if not listing.jalora_transaction_authorized:
        raise ForbiddenError(
            "The owner has not authorized Jalora to record enquiries for this listing. Use the owner's approved external listing link.",
            "JALORA_TRANSACTION_NOT_AUTHORIZED",
        )
    marker = f"[public-listing:{listing_id}]"
    existing = db.scalar(
        select(PropertyLead).where(
            PropertyLead.owner_id == listing.user_id,
            PropertyLead.listing_id == listing_id,
            PropertyLead.source == "public_website",
            PropertyLead.notes.ilike(f"%{marker}%"),
        )
    )
    if existing:
        raise ConflictError(
            "An enquiry for this property has already been recorded.",
            "DUPLICATE_PUBLIC_ENQUIRY",
        )
    if not payload.email.strip() and not payload.phone.strip():
        raise BadRequestError(
            "Provide an email address or phone number so the listing owner can respond.",
            "ENQUIRY_CONTACT_REQUIRED",
        )
    lead = PropertyLead(
        owner_id=listing.user_id,
        organization_id=listing.organization_id,
        listing_id=listing_id,
        created_by_user_id=None,
        name=payload.name.strip(),
        email=payload.email.strip(),
        phone=payload.phone.strip(),
        stage="new",
        source="public_website",
        notes=f"{marker} {payload.message.strip()}",
    )
    db.add(lead)
    db.commit()
    db.refresh(lead)
    return {
        "success": True,
        "enquiry": {
            "id": lead.id,
            "status": "recorded",
            "delivery": "not_sent",
            "external_delivery_confirmed": False,
            "listing_id": listing_id,
        },
    }


@router.get("/discover/results")
def discover_unified_results(
    country: str | None = Query(default=None, min_length=2, max_length=2),
    city: str | None = Query(default=None, max_length=128),
    listing_type: Literal["sale", "rent", "lease", "short_stay", "commercial_lease"] | None = None,
    property_type: Literal["residential", "commercial", "industrial", "agricultural", "land", "hospitality", "mixed_use", "development", "other"] | None = None,
    currency: str | None = Query(default=None, min_length=3, max_length=3),
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    public = public_search_listings(
        q=None,
        country=country,
        city=city,
        listing_type=listing_type,
        property_type=property_type,
        currency=currency,
        min_price=None,
        max_price=None,
        bedrooms=None,
        bathrooms=None,
        limit=limit,
        offset=offset,
        db=db,
    )
    source_stmt = (
        select(PropertySourceRecord)
        .join(PropertySource, PropertySourceRecord.source_id == PropertySource.id)
        .where(
            PropertySourceRecord.status == "active",
            PropertySourceRecord.availability_status != "withdrawn",
        )
    )
    if country:
        source_stmt = source_stmt.where(PropertySourceRecord.normalized_data["country"].as_string() == country.upper())
    if city:
        source_stmt = source_stmt.where(PropertySourceRecord.normalized_data["city"].as_string().ilike(f"%{city.strip()}%"))
    if listing_type:
        source_stmt = source_stmt.where(PropertySourceRecord.normalized_data["listing_type"].as_string() == listing_type)
    if property_type:
        source_stmt = source_stmt.where(PropertySourceRecord.normalized_data["property_type"].as_string() == property_type)
    if currency:
        source_stmt = source_stmt.where(PropertySourceRecord.normalized_data["currency"].as_string() == currency.upper())
    source_rows = db.scalars(source_stmt.order_by(PropertySourceRecord.updated_at.desc()).offset(offset).limit(limit)).all()
    external = []
    for row in source_rows:
        source = db.get(PropertySource, row.source_id)
        if not source or "public" not in {str(item).lower() for item in (source.display_permissions or [])}:
            continue
        external.append({
            "kind": "external_source",
            "record_id": row.id,
            "external_listing_id": row.external_listing_id,
            "external_url": (
                _safe_https_url(row.external_url)
                if source.contact_routing in {"advertiser", "partner"}
                else None
            ),
            "source": {
                "id": source.id,
                "name": source.name,
                "attribution": source.attribution_rules,
                "contact_routing": source.contact_routing,
                "jalora_transaction_authorized": bool(
                    source.owner_user_id
                    and source.contact_routing == "jalora"
                    and source.jalora_transaction_authorized
                ),
            },
            "listing": dict(row.normalized_data or {}),
            "availability_status": row.availability_status,
            "freshness_status": row.freshness_status,
            "last_confirmed_at": row.last_confirmed_at.isoformat() if row.last_confirmed_at else None,
            "last_synced_at": row.last_synced_at.isoformat(),
        })
    internal = [
        {"kind": "jalora", "listing": listing}
        for listing in public["listings"]
    ]
    return {
        "success": True,
        "results": internal + external,
        "internal_total": public["total"],
        "external_total": len(external),
        "limit": limit,
        "offset": offset,
    }


@router.get("/discover/sources")
def list_property_sources(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_id = active_organization_id(request, user)
    stmt = select(PropertySource).where(PropertySource.owner_user_id == user.id)
    if org_id:
        if membership(db, org_id, user.id):
            stmt = select(PropertySource).where(
                or_(PropertySource.owner_user_id == user.id,
                    PropertySource.organization_id == org_id)
            )
    rows = db.scalars(stmt.order_by(PropertySource.updated_at.desc())).all()
    return {"success": True, "sources": [{
        "id": row.id,
        "slug": row.slug,
        "name": row.name,
        "source_type": row.source_type,
        "connection_method": row.connection_method,
        "country_coverage": row.country_coverage,
        "status": row.status,
        "sync_frequency": row.sync_frequency,
        "listing_count": row.listing_count,
        "last_successful_sync_at": row.last_successful_sync_at.isoformat() if row.last_successful_sync_at else None,
        "last_failure": row.last_failure,
        "attribution_rules": row.attribution_rules,
        "contact_routing": row.contact_routing,
        "jalora_transaction_authorized": row.jalora_transaction_authorized,
    } for row in rows]}


@router.post("/discover/sources", status_code=201)
def create_property_source(
    payload: PropertySourceCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_id = active_organization_id(request, user)
    if org_id:
        require_membership(db, org_id, user, roles=MUTATION_ROLES)
        if (
            payload.jalora_transaction_authorized
            or payload.contact_routing in {"advertiser", "partner"}
        ):
            require_membership(db, org_id, user, roles=MANAGEMENT_ROLES)
    slug = payload.slug.strip().lower()
    if db.scalar(select(PropertySource).where(PropertySource.slug == slug)):
        raise ConflictError("A property source with this slug already exists.", "PROPERTY_SOURCE_SLUG_EXISTS")
    row = PropertySource(
        owner_user_id=user.id,
        organization_id=org_id,
        slug=slug,
        name=payload.name.strip(),
        source_type=payload.source_type,
        connection_method=payload.connection_method,
        country_coverage=[code.upper() for code in payload.country_coverage],
        sync_frequency=payload.sync_frequency,
        display_permissions=payload.display_permissions,
        contact_routing=payload.contact_routing,
        jalora_transaction_authorized=payload.jalora_transaction_authorized,
        attribution_rules=payload.attribution_rules,
        update_policy=payload.update_policy,
        deletion_policy=payload.deletion_policy,
        status="configured",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"success": True, "source": {
        "id": row.id, "slug": row.slug, "name": row.name,
        "source_type": row.source_type, "connection_method": row.connection_method,
        "country_coverage": row.country_coverage, "status": row.status,
        "listing_count": row.listing_count,
        "contact_routing": row.contact_routing,
        "jalora_transaction_authorized": row.jalora_transaction_authorized,
    }}


def _text_match_score(left: object, right: object) -> float:
    left_text = str(left or "").strip().lower()
    right_text = str(right or "").strip().lower()
    if not left_text or not right_text:
        return 0.0
    if left_text == right_text:
        return 1.0
    left_tokens = set(left_text.replace("-", " ").split())
    right_tokens = set(right_text.replace("-", " ").split())
    if not left_tokens or not right_tokens:
        return 0.0
    return len(left_tokens & right_tokens) / max(len(left_tokens), len(right_tokens))


def _source_duplicate_match(normalized: dict, listing: PropertyListing) -> tuple[float, dict]:
    signals: dict[str, float] = {}
    signals["country"] = 1.0 if str(normalized.get("country", "")).upper() == listing.country else 0.0
    signals["city"] = _text_match_score(normalized.get("city"), listing.city)
    signals["property_type"] = 1.0 if str(normalized.get("property_type", "")).lower() == listing.property_type else 0.0
    signals["bedrooms"] = 1.0 if normalized.get("bedrooms") is not None and normalized.get("bedrooms") == listing.bedrooms else 0.0
    signals["title"] = _text_match_score(normalized.get("title"), listing.title)
    price = normalized.get("price")
    if price is not None and listing.price:
        try:
            ratio = float(price) / float(listing.price)
            signals["price"] = 1.0 if 0.9 <= ratio <= 1.1 else max(0.0, 1.0 - abs(1.0 - ratio))
        except (TypeError, ValueError, ZeroDivisionError):
            signals["price"] = 0.0
    else:
        signals["price"] = 0.0
    score = (
        signals["country"] * 0.18
        + signals["city"] * 0.18
        + signals["property_type"] * 0.18
        + signals["bedrooms"] * 0.12
        + signals["title"] * 0.22
        + signals["price"] * 0.12
    )
    return round(score, 3), signals


@router.post("/discover/external-results/{record_id}/enquiry", status_code=201)
def create_external_property_enquiry(
    record_id: str,
    payload: ExternalPropertyEnquiryCreate,
    db: Session = Depends(get_db),
):
    record = db.get(PropertySourceRecord, record_id)
    if not record or record.status != "active":
        raise NotFoundError("This external property result is unavailable.", "EXTERNAL_PROPERTY_NOT_FOUND")
    source = db.get(PropertySource, record.source_id)
    if not source or "public" not in {str(item).lower() for item in (source.display_permissions or [])}:
        raise ForbiddenError("This source does not authorize public enquiries.", "EXTERNAL_ENQUIRY_NOT_AUTHORIZED")
    if source.contact_routing != "jalora" or not source.jalora_transaction_authorized:
        raise ForbiddenError(
            "The provider has not authorized Jalora to record enquiries for this listing. Use the provider's approved listing link.",
            "JALORA_TRANSACTION_NOT_AUTHORIZED",
        )
    if not source.owner_user_id:
        raise ConflictError("This external source has no responsible Jalora owner.", "EXTERNAL_SOURCE_OWNER_MISSING")
    if not payload.email.strip() and not payload.phone.strip():
        raise BadRequestError(
            "Provide an email address or phone number so the provider can respond.",
            "ENQUIRY_CONTACT_REQUIRED",
        )
    marker = f"[external-record:{record_id}]"
    existing = db.scalar(
        select(PropertyLead).where(
            PropertyLead.owner_id == source.owner_user_id,
            PropertyLead.source == "discover_external",
            PropertyLead.notes.ilike(f"%{marker}%"),
        )
    )
    if existing:
        raise ConflictError("An enquiry for this external property has already been recorded.", "DUPLICATE_EXTERNAL_ENQUIRY")
    lead = PropertyLead(
        owner_id=source.owner_user_id,
        organization_id=source.organization_id,
        listing_id=None,
        created_by_user_id=None,
        name=payload.name.strip(),
        email=payload.email.strip(),
        phone=payload.phone.strip(),
        stage="new",
        source="discover_external",
        notes=f"{marker} {payload.message.strip()}",
    )
    db.add(lead)
    db.commit()
    db.refresh(lead)
    return {
        "success": True,
        "enquiry": {
            "id": lead.id,
            "status": "recorded",
            "delivery": "not_sent",
            "external_delivery_confirmed": False,
            "source_id": source.id,
            "source_name": source.name,
            "message": "Recorded in the provider's Jalora workspace; no external message was sent.",
        },
    }


@router.get("/discover/external-results")
def discover_external_results(
    country: str | None = Query(default=None, min_length=2, max_length=2),
    city: str | None = Query(default=None, max_length=128),
    property_type: str | None = Query(default=None, max_length=32),
    listing_type: str | None = Query(default=None, max_length=32),
    source_id: str | None = Query(default=None, max_length=32),
    availability: str | None = Query(default=None, max_length=32),
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(PropertySourceRecord).join(
        PropertySource, PropertySourceRecord.source_id == PropertySource.id
    ).where(
        PropertySourceRecord.status == "active",
        PropertySourceRecord.availability_status != "withdrawn",
    )
    if source_id:
        stmt = stmt.where(PropertySourceRecord.source_id == source_id)
    if country:
        stmt = stmt.where(PropertySourceRecord.normalized_data["country"].as_string() == country.upper())
    if city:
        stmt = stmt.where(PropertySourceRecord.normalized_data["city"].as_string().ilike(f"%{city.strip()}%"))
    if property_type:
        stmt = stmt.where(PropertySourceRecord.normalized_data["property_type"].as_string() == property_type)
    if listing_type:
        stmt = stmt.where(PropertySourceRecord.normalized_data["listing_type"].as_string() == listing_type)
    if availability:
        stmt = stmt.where(PropertySourceRecord.availability_status == availability)
    rows = db.scalars(stmt.order_by(PropertySourceRecord.updated_at.desc()).offset(offset).limit(limit)).all()
    results = []
    for row in rows:
        source = db.get(PropertySource, row.source_id)
        normalized = dict(row.normalized_data or {})
        results.append({
            "record_id": row.id,
            "external_listing_id": row.external_listing_id,
            "external_url": (
                _safe_https_url(row.external_url)
                if source and source.contact_routing in {"advertiser", "partner"}
                else None
            ),
            "source": {
                "id": source.id if source else row.source_id,
                "name": source.name if source else "Unknown source",
                "attribution": source.attribution_rules if source else "",
                "contact_routing": source.contact_routing if source else "jalora",
                "jalora_transaction_authorized": bool(
                    source
                    and source.owner_user_id
                    and source.contact_routing == "jalora"
                    and source.jalora_transaction_authorized
                ),
            },
            "listing": normalized,
            "availability_status": row.availability_status,
            "freshness_status": row.freshness_status,
            "last_confirmed_at": row.last_confirmed_at.isoformat() if row.last_confirmed_at else None,
            "last_synced_at": row.last_synced_at.isoformat(),
            "duplicate_confidence": row.duplicate_confidence,
            "conflict_status": row.conflict_status,
        })
    total = db.scalar(stmt.with_only_columns(func.count(PropertySourceRecord.id)).order_by(None)) or 0
    return {"success": True, "results": results, "total": total, "limit": limit, "offset": offset}


@router.post("/discover/web-search")
async def search_public_property_pages(
    payload: PublicPropertySearch,
    _user: User = Depends(get_current_user),
):
    """Compatibility endpoint for clients that submit a JSON search request."""
    return await _search_public_property_pages(payload.query)


@router.get("/discover/web-search")
async def search_public_property_pages_get(
    query: str = Query(min_length=3, max_length=500),
    _user: User = Depends(get_current_user),
):
    """Search public web pages for property listings; results remain external."""
    return await _search_public_property_pages(query)


_PROPERTY_COUNTRY_NAMES = {
    "KE": "Kenya",
    "UG": "Uganda",
    "RW": "Rwanda",
    "TZ": "Tanzania",
    "NG": "Nigeria",
    "GH": "Ghana",
    "ZM": "Zambia",
    "ZW": "Zimbabwe",
    "ZA": "South Africa",
    "ET": "Ethiopia",
    "EG": "Egypt",
    "MA": "Morocco",
}
_PROPERTY_LOCATION_ALIASES = {
    "mombasa": ("mombasa", "nyali", "bamburi", "kizingo", "likoni"),
}
_PROPERTY_PAGE_OPEN_LIMIT = 6
_PROPERTY_PAGE_OPEN_TIMEOUT_SECONDS = 12


def _property_page_matches_location(
    text: str,
    *,
    city: str | None,
    country_name: str | None,
) -> bool:
    lowered = text.casefold()
    if city:
        aliases = _PROPERTY_LOCATION_ALIASES.get(city.casefold(), (city,))
        return any(
            re.search(rf"(?<!\w){re.escape(alias.casefold())}(?!\w)", lowered)
            for alias in aliases
        )
    if country_name:
        return country_name.casefold() in lowered
    return True


async def _search_public_property_pages(query: str) -> dict:
    query = " ".join(query.split())
    if not query:
        raise BadRequestError("Enter a property description to search online.", "EMPTY_QUERY")
    from app.services import search_service
    from app.tools.web import open_url

    interpretation = interpret_property_search(
        NaturalLanguageSearch(message=query),
    )
    filters = interpretation["filters"]
    city = str(filters.get("city") or "").strip() or None
    country_code = str(filters.get("country") or "").strip().upper() or None
    country_name = _PROPERTY_COUNTRY_NAMES.get(country_code or "")
    search_query = f"property listing real estate {query}"
    if city and city.casefold() not in query.casefold():
        search_query += f" {city}"
    if country_name and country_name.casefold() not in query.casefold():
        search_query += f" {country_name}"
    search_region = f"{country_code.lower()}-en" if country_code else None

    try:
        matches = await search_service.search(
            search_query,
            max_results=20,
            region=search_region,
        )
    except search_service.SearchError as exc:
        logger.warning("public property search failed (%s)", exc.code)
        raise ServiceUnavailableError(
            "Online property search is temporarily unavailable. Try again later.",
            "PROPERTY_WEB_SEARCH_UNAVAILABLE",
        ) from exc

    semaphore = asyncio.Semaphore(_PROPERTY_PAGE_OPEN_LIMIT)

    async def open_match(match) -> dict | None:
        url = _safe_https_url(
            match.url if isinstance(match.url, str) else None,
        )
        if not url:
            return None

        page_title = ""
        page_text = ""
        opened = False
        open_error = None
        try:
            async with semaphore:
                page = await asyncio.wait_for(
                    open_url(url),
                    timeout=_PROPERTY_PAGE_OPEN_TIMEOUT_SECONDS,
                )
            if page.success:
                page_title = str(page.data.get("title") or "").strip()[:500]
                page_text = str(page.data.get("text") or "").strip()
                opened = bool(page_title or page_text)
            else:
                open_error = (
                    page.error.code if page.error else "PAGE_UNAVAILABLE"
                )
        except asyncio.TimeoutError:
            open_error = "PAGE_OPEN_TIMEOUT"
        except Exception as exc:  # noqa: BLE001 - report per-source open failures
            logger.warning(
                "property source page could not be opened (%s): %s",
                url,
                type(exc).__name__,
                exc_info=True,
            )
            open_error = "PAGE_UNAVAILABLE"

        title = match.title.strip()[:500] or "Property search result"
        snippet = match.snippet.strip()[:4000]
        location_evidence = (
            f"{page_title}\n{page_text}"
            if opened
            else f"{title}\n{snippet}\n{url}"
        )
        if not _property_page_matches_location(
            location_evidence,
            city=city,
            country_name=country_name,
        ):
            return None

        hostname = (urlsplit(url).hostname or "").lower()
        return {
            "title": title,
            "url": url,
            "domain": hostname.removeprefix("www."),
            "description": snippet,
            "opened": opened,
            "open_error": open_error,
            "page_title": page_title or None,
            "page_excerpt": page_text[:1600] if opened else "",
        }

    results = [
        result
        for result in await asyncio.gather(
            *(open_match(match) for match in matches)
        )
        if result is not None
    ]
    return {
        "success": True,
        "query": query,
        "location": city,
        "country": country_name,
        "results": results,
        "total": len(results),
        "opened_count": sum(result["opened"] for result in results),
        "source": "public_web_search",
        "disclaimer": (
            "These are publicly indexed property pages matching the requested area, "
            "not a complete registry of every property owner. Jalora opened each "
            "returned source where accessible; pages that could not be opened are "
            "marked. Verify availability, ownership, price, and terms on the source website."
        ),
    }


@router.get("/discover/sources/{source_id}/sync-runs")
def list_property_source_sync_runs(
    source_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    source = db.get(PropertySource, source_id)
    if not source or source.owner_user_id != user.id:
        raise ForbiddenError("Only the source owner can view synchronization history.", "NOT_SOURCE_OWNER")
    rows = db.scalars(
        select(PropertySourceSyncRun)
        .where(PropertySourceSyncRun.source_id == source_id)
        .order_by(PropertySourceSyncRun.started_at.desc())
        .limit(limit)
    ).all()
    return {"success": True, "runs": [{
        "id": row.id,
        "status": row.status,
        "action": row.action,
        "records_created": row.records_created,
        "records_updated": row.records_updated,
        "records_withdrawn": row.records_withdrawn,
        "error_code": row.error_code,
        "error_detail": row.error_detail,
        "retry_count": row.retry_count,
        "started_at": row.started_at.isoformat(),
        "finished_at": row.finished_at.isoformat() if row.finished_at else None,
    } for row in rows]}


@router.post("/discover/sources/{source_id}/import", status_code=200)
def import_property_source_record(
    source_id: str,
    payload: PropertySourceImport,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    source = db.get(PropertySource, source_id)
    if not source:
        raise NotFoundError("Property source was not found.", "PROPERTY_SOURCE_NOT_FOUND")
    org_id = active_organization_id(request, user)
    if source.owner_user_id != user.id and not (
        org_id and source.organization_id == org_id and membership(db, org_id, user.id)
    ):
        raise ForbiddenError("Only the source owner or authorized organization member can import records.", "NOT_SOURCE_OWNER")
    normalized = dict(payload.listing)
    if not normalized.get("title") or not normalized.get("country"):
        run = PropertySourceSyncRun(
            source_id=source_id,
            initiated_by_user_id=user.id,
            status="failed",
            action="import",
            error_code="INVALID_SOURCE_RECORD",
            error_detail="Imported listings require title and country.",
            finished_at=utcnow(),
        )
        db.add(run)
        source.last_failure = "Imported listings require title and country."
        source.last_failure_at=utcnow()
        db.commit()
        raise BadRequestError("Imported listings require title and country.", "INVALID_SOURCE_RECORD")
    sync_run = PropertySourceSyncRun(
        source_id=source_id,
        initiated_by_user_id=user.id,
        status="running",
        action="import",
    )
    db.add(sync_run)
    db.flush()
    external_id = payload.external_listing_id.strip()
    record = db.scalar(
        select(PropertySourceRecord).where(
            PropertySourceRecord.source_id == source_id,
            PropertySourceRecord.external_listing_id == external_id,
        )
    )
    now = utcnow()
    if record:
        record.original_data = dict(payload.listing)
        record.normalized_data = normalized
        record.external_url = payload.external_url.strip()
        record.availability_status = payload.availability_status
        record.status = "withdrawn" if payload.availability_status == "withdrawn" else "active"
        record.freshness_status = "recently_confirmed" if payload.availability_status != "unconfirmed" else "unconfirmed"
        record.last_confirmed_at = now if payload.availability_status != "unconfirmed" else record.last_confirmed_at
        record.last_synced_at = now
        record.updated_at = now
        action = "updated"
    else:
        record = PropertySourceRecord(
            source_id=source_id,
            external_listing_id=external_id,
            external_url=payload.external_url.strip(),
            normalized_data=normalized,
            original_data=dict(payload.listing),
            status="withdrawn" if payload.availability_status == "withdrawn" else "active",
            availability_status=payload.availability_status,
            freshness_status="recently_confirmed" if payload.availability_status != "unconfirmed" else "unconfirmed",
            last_confirmed_at=now if payload.availability_status != "unconfirmed" else None,
            last_synced_at=now,
        )
        db.add(record)
        action = "created"

    best_score = 0.0
    best_listing_id: str | None = None
    listings = db.scalars(select(PropertyListing).where(
        PropertyListing.status != "archived",
    ).limit(500)).all()
    for listing in listings:
        score, _signals = _source_duplicate_match(normalized, listing)
        if score > best_score:
            best_score = score
            best_listing_id = listing.id
    record.duplicate_confidence = best_score
    if best_score >= 0.85 and best_listing_id:
        record.canonical_property_id = best_listing_id
        record.conflict_status = "none"
    elif best_score >= 0.55:
        record.conflict_status = "needs_review"
    else:
        record.conflict_status = "none"

    db.flush()
    if action == "created":
        sync_run.records_created = 1
    else:
        sync_run.records_updated = 1
    sync_run.status = "succeeded"
    sync_run.finished_at = utcnow()
    sync_run.records_withdrawn = 1 if record.status == "withdrawn" else 0
    source.listing_count = db.scalar(
        select(func.count(PropertySourceRecord.id)).where(
            PropertySourceRecord.source_id == source_id,
            PropertySourceRecord.status == "active",
        )
    ) or 0
    source.status = "connected"
    source.last_successful_sync_at = now
    source.last_failure = ""
    db.commit()
    db.refresh(record)
    return {"success": True, "action": action, "record": {
        "id": record.id,
        "external_listing_id": record.external_listing_id,
        "external_url": record.external_url,
        "status": record.status,
        "availability_status": record.availability_status,
        "freshness_status": record.freshness_status,
        "source_id": source_id,
        "canonical_property_id": record.canonical_property_id,
        "duplicate_confidence": record.duplicate_confidence,
        "conflict_status": record.conflict_status,
    }}


@router.get("/discover/sources/{source_id}/records")
def list_property_source_records(
    source_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    source = db.get(PropertySource, source_id)
    if not source or (source.owner_user_id != user.id and source.organization_id is None):
        raise ForbiddenError("This property source is not available to your account.", "SOURCE_NOT_AUTHORIZED")
    rows = db.scalars(
        select(PropertySourceRecord)
        .where(PropertySourceRecord.source_id == source_id)
        .order_by(PropertySourceRecord.updated_at.desc())
        .limit(500)
    ).all()
    return {"success": True, "records": [{
        "id": row.id,
        "external_listing_id": row.external_listing_id,
        "external_url": row.external_url,
        "normalized_data": row.normalized_data,
        "status": row.status,
        "availability_status": row.availability_status,
        "freshness_status": row.freshness_status,
        "last_confirmed_at": row.last_confirmed_at.isoformat() if row.last_confirmed_at else None,
        "last_synced_at": row.last_synced_at.isoformat(),
    } for row in rows]}


@router.get("/discover/developments")
def list_property_developments(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(PropertyDevelopment)
        .where(PropertyDevelopment.owner_user_id == user.id)
        .order_by(PropertyDevelopment.updated_at.desc())
    ).all()
    return {"success": True, "developments": [{
        "id": row.id, "name": row.name, "description": row.description,
        "country": row.country, "city": row.city, "locality": row.locality,
        "status": row.status, "construction_status": row.construction_status,
        "currency": row.currency, "payment_plan_supported": row.payment_plan_supported,
    } for row in rows]}


@router.post("/discover/developments", status_code=201)
def create_property_development(
    payload: PropertyDevelopmentCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_id = active_organization_id(request, user)
    if org_id:
        require_membership(db, org_id, user, roles=MUTATION_ROLES)
    row = PropertyDevelopment(
        owner_user_id=user.id,
        organization_id=org_id,
        name=payload.name.strip(),
        description=payload.description,
        country=payload.country.upper(),
        city=payload.city,
        locality=payload.locality,
        status=payload.status,
        construction_status=payload.construction_status,
        currency=payload.currency.upper(),
        payment_plan_supported=payload.payment_plan_supported,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"success": True, "development": {
        "id": row.id, "name": row.name, "country": row.country,
        "city": row.city, "status": row.status, "currency": row.currency,
    }}


@router.post("/discover/developments/{development_id}/units", status_code=201)
def create_property_development_unit(
    development_id: str,
    payload: PropertyDevelopmentUnitCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    development = db.get(PropertyDevelopment, development_id)
    if not development or development.owner_user_id != user.id:
        raise ForbiddenError("Only the development owner can add units.", "NOT_DEVELOPMENT_OWNER")
    existing = db.scalar(
        select(PropertyDevelopmentUnit).where(
            PropertyDevelopmentUnit.development_id == development_id,
            PropertyDevelopmentUnit.unit_reference == payload.unit_reference,
        )
    )
    if existing:
        raise ConflictError("A unit with this reference already exists in the development.", "DUPLICATE_DEVELOPMENT_UNIT")
    row = PropertyDevelopmentUnit(
        development_id=development_id,
        unit_reference=payload.unit_reference,
        unit_type=payload.unit_type,
        floor=payload.floor,
        bedrooms=payload.bedrooms,
        bathrooms=payload.bathrooms,
        area_sqm=payload.area_sqm,
        price=payload.price,
        currency=payload.currency.upper(),
        availability_status=payload.availability_status,
        specifications=payload.specifications,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"success": True, "unit": {
        "id": row.id, "unit_reference": row.unit_reference, "unit_type": row.unit_type,
        "floor": row.floor, "bedrooms": row.bedrooms, "bathrooms": row.bathrooms,
        "area_sqm": row.area_sqm, "price": row.price, "currency": row.currency,
        "availability_status": row.availability_status,
    }}


@router.get("/discover/developments/{development_id}/units")
def list_property_development_units(
    development_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    development = db.get(PropertyDevelopment, development_id)
    if not development or development.owner_user_id != user.id:
        raise ForbiddenError("Only the development owner can view these units.", "NOT_DEVELOPMENT_OWNER")
    rows = db.scalars(
        select(PropertyDevelopmentUnit)
        .where(PropertyDevelopmentUnit.development_id == development_id)
        .order_by(PropertyDevelopmentUnit.unit_reference.asc())
    ).all()
    return {"success": True, "units": [{
        "id": row.id, "unit_reference": row.unit_reference, "unit_type": row.unit_type,
        "floor": row.floor, "bedrooms": row.bedrooms, "bathrooms": row.bathrooms,
        "area_sqm": row.area_sqm, "price": row.price, "currency": row.currency,
        "availability_status": row.availability_status, "specifications": row.specifications,
    } for row in rows]}


def _listing_out(row: PropertyListing, *, include_private: bool = True) -> dict:
    approved_external_url = _safe_https_url(row.source_url)
    result = {
        "id": row.id,
        "title": row.title,
        "description": row.description,
        "listing_type": row.listing_type,
        "property_type": row.property_type,
        "status": row.status,
        "verification_status": row.verification_status,
        "country": row.country.upper(),
        "currency": row.currency.upper(),
        "city": row.city,
        "locality": row.locality,
        "price": row.price,
        "rental_period": row.rental_period,
        "bedrooms": row.bedrooms,
        "bathrooms": row.bathrooms,
        "area_sqm": row.area_sqm,
        "land_area_sqm": row.land_area_sqm,
        "toilets": row.toilets,
        "living_rooms": row.living_rooms,
        "floors": row.floors,
        "plot_dimensions": row.plot_dimensions,
        "parking_spaces": row.parking_spaces,
        "year_built": row.year_built,
        "construction_status": row.construction_status,
        "furnishing_status": row.furnishing_status,
        "property_condition": row.property_condition,
        "accessibility": row.accessibility,
        "building_materials": row.building_materials,
        "deposit_amount": row.deposit_amount,
        "service_charge": row.service_charge,
        "other_charges": row.other_charges,
        "payment_frequency": row.payment_frequency,
        "lease_duration": row.lease_duration,
        "negotiable": row.negotiable,
        "availability_date": row.availability_date.isoformat() if row.availability_date else None,
        "amenities": row.amenities or [],
        "media_urls": row.media_urls or [],
        "source": row.source,
        "jalora_transaction_authorized": row.jalora_transaction_authorized,
        "transaction_route": (
            "jalora"
            if row.jalora_transaction_authorized
            else "external"
            if approved_external_url
            else "unavailable"
        ),
        "assigned_agent_user_id": row.assigned_agent_user_id,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }
    if not row.jalora_transaction_authorized and approved_external_url:
        result["external_transaction_url"] = approved_external_url
    if include_private:
        result.update({
            "user_id": row.user_id,
            "organization_id": row.organization_id,
            "address": row.address,
            "latitude": row.latitude,
            "longitude": row.longitude,
            "source_url": approved_external_url or "",
        })
    return result


@router.post("/search/interpret")
def interpret_property_search(payload: NaturalLanguageSearch):
    import re

    text = payload.message.strip()
    lower = text.lower()
    filters: dict[str, object] = {}
    unresolved: list[str] = []

    city_match = re.search(
        r"\b(?:in|near|around)\s+(nairobi|mombasa|kisumu|nakuru|eldoret|thika|kampala|kigali|dar es salaam|dodoma|lagos|accra|abuja|lusaka|harare|cape town|johannesburg|addis ababa|zanzibar)\b",
        lower,
    )
    if city_match:
        filters["city"] = city_match.group(1).title()

    for property_name, property_type in (
        ("warehouse", "industrial"),
        ("factory", "industrial"),
        ("industrial", "industrial"),
        ("apartment", "residential"),
        ("flat", "residential"),
        ("house", "residential"),
        ("villa", "residential"),
        ("office", "commercial"),
        ("shop", "commercial"),
        ("retail", "commercial"),
        ("farm", "agricultural"),
        ("agricultural", "agricultural"),
        ("land", "land"),
        ("plot", "land"),
        ("hotel", "hospitality"),
        ("hospitality", "hospitality"),
        ("beach house", "hospitality"),
        ("mixed use", "mixed_use"),
        ("mixed-use", "mixed_use"),
        ("off-plan", "development"),
        ("development", "development"),
    ):
        if property_name in lower:
            filters["property_type"] = property_type
            if property_name != "apartment":
                break

    if any(word in lower for word in ("rent", "rental", "monthly", "per month")):
        filters["listing_type"] = "rent"
    elif any(word in lower for word in ("short stay", "short-stay", "hotel", "night")):
        filters["listing_type"] = "short_stay"
    elif "commercial lease" in lower:
        filters["listing_type"] = "commercial_lease"
    elif "for sale" in lower or "buy" in lower:
        filters["listing_type"] = "sale"

    country_map = {
        "kenya": "KE", "uganda": "UG", "rwanda": "RW", "tanzania": "TZ",
        "nigeria": "NG", "ghana": "GH", "zambia": "ZM", "zimbabwe": "ZW",
        "south africa": "ZA", "ethiopia": "ET", "egypt": "EG", "morocco": "MA",
    }
    for country_name, country_code in country_map.items():
        if re.search(rf"\b{re.escape(country_name)}\b", lower):
            filters["country"] = country_code
            break
    if "country" not in filters:
        city_country_map = {
            "lagos": "NG", "abuja": "NG",
            "nairobi": "KE", "mombasa": "KE", "kisumu": "KE", "nakuru": "KE", "eldoret": "KE", "thika": "KE",
            "kampala": "UG", "kigali": "RW", "dar es salaam": "TZ", "dodoma": "TZ", "zanzibar": "TZ",
            "accra": "GH", "lusaka": "ZM", "harare": "ZW", "cape town": "ZA", "johannesburg": "ZA",
            "addis ababa": "ET",
        }
        for city_name, country_code in city_country_map.items():
            if re.search(rf"\b{re.escape(city_name)}\b", lower):
                filters["country"] = country_code
                break

    currency_map = {
        "ksh": "KES", "kes": "KES", "ugx": "UGX", "ush": "UGX",
        "tzs": "TZS", "tsh": "TZS", "rwf": "RWF", "ngn": "NGN",
        "naira": "NGN", "ghs": "GHS", "cedi": "GHS", "zar": "ZAR",
        "usd": "USD", "euros": "EUR", "euro": "EUR",
    }
    for marker, currency_code in currency_map.items():
        if re.search(rf"\b{re.escape(marker)}\b", lower):
            filters["currency"] = currency_code
            break

    number_words = {
        "one": 1,
        "two": 2,
        "three": 3,
        "four": 4,
        "five": 5,
    }
    bedroom_match = re.search(r"\b([1-9][0-9]*)[- ]?(?:bed(?:room)?s?|br)\b", lower)
    if bedroom_match:
        filters["bedrooms"] = int(bedroom_match.group(1))
    else:
        written_bedroom_match = re.search(
            r"\b(one|two|three|four|five)[- ]?(?:bed(?:room)?s?|br)\b",
            lower,
        )
        if written_bedroom_match:
            filters["bedrooms"] = number_words[written_bedroom_match.group(1)]

    bathroom_match = re.search(r"\b([1-9][0-9]*)[- ]?bath(?:room)?s?\b", lower)
    if bathroom_match:
        filters["bathrooms"] = int(bathroom_match.group(1))

    price_match = re.search(
        r"(?:below|under|maximum|max|less than)\s*(?:ksh\.?|kes\.?|kshs\.?|sh\.?)?\s*([0-9][0-9,]*(?:\.[0-9]+)?(?:\s*(?:million|m|k))?)",
        lower,
    )
    if price_match:
        raw = price_match.group(1).replace(",", "").strip()
        parts = raw.split()
        try:
            value = Decimal(parts[0])
            if "million" in raw or raw.endswith("m"):
                value *= Decimal("1000000")
            elif raw.endswith("k"):
                value *= Decimal("1000")
            filters["max_price"] = value
        except (ValueError, ArithmeticError):
            unresolved.append("The maximum budget could not be parsed.")

    amenity_terms = ("parking", "security", "furnished", "furnishing", "water", "electricity", "internet")
    detected_amenities = [term for term in amenity_terms if term in lower]
    if detected_amenities:
        filters["amenities"] = detected_amenities

    if "near schools" in lower or "near hospitals" in lower:
        unresolved.append("Nearby facility proximity requires location/POI data.")

    return {
        "success": True,
        "filters": filters,
        "unresolved_requirements": unresolved,
        "disclaimer": "The search parser only populates explicit requirements; missing or ambiguous requirements are reported.",
    }


@router.post("/location/geocode")
async def geocode_real_estate_location(
    payload: GeocodeRequest,
    user: User = Depends(get_current_user),
):
    from app.services.maps import MapsError, find_place
    try:
        place = await find_place(query=payload.location)
    except MapsError as exc:
        if exc.code in {"PLACE_NOT_FOUND", "INVALID_PLACE"}:
            raise NotFoundError(exc.detail, exc.code)
        raise BadRequestError(exc.detail, exc.code)
    return {"success": True, "location": place}


@router.post("/location/nearby")
async def find_real_estate_nearby(
    payload: NearbyRequest,
    user: User = Depends(get_current_user),
):
    from app.services.maps import MapsError, find_nearby
    try:
        nearby = await find_nearby(
            location=payload.location,
            query=payload.query,
            radius_km=payload.radius_km,
            limit=10,
        )
    except MapsError as exc:
        raise BadRequestError(exc.detail, exc.code)
    return {"success": True, "nearby": nearby}


@router.get("/map/listings")
def real_estate_map_listings(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    organization_id = active_organization_id(request, user)
    stmt = select(PropertyListing).where(
        PropertyListing.status == "active",
        PropertyListing.latitude.is_not(None),
        PropertyListing.longitude.is_not(None),
    )
    if organization_id:
        require_membership(db, organization_id, user, roles=ORGANIZATION_ROLES)
    rows = db.scalars(stmt.limit(500)).all()
    return {"success": True, "markers": [{
        "id": row.id,
        "title": row.title,
        "latitude": row.latitude,
        "longitude": row.longitude,
        "price": row.price,
        "currency": row.currency,
        "listing_type": row.listing_type,
        "coordinate_source": "owner_or_verified_location",
    } for row in rows]}


def _saved_property_out(row: PropertySavedListing, *, include_private: bool) -> dict:
    return {
        "id": row.id,
        "listing_id": row.listing_id,
        "collection": row.collection,
        "note": row.note,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "listing": _listing_out(row.listing, include_private=include_private),
    }


@router.get("/listings")
def search_listings(
    request: Request,
    q: str | None = Query(default=None, max_length=255),
    country: str | None = Query(default=None, min_length=2, max_length=2),
    city: str | None = Query(default=None, max_length=128),
    locality: str | None = Query(default=None, max_length=128),
    currency: str | None = Query(default=None, min_length=3, max_length=3),
    listing_type: Literal["sale", "rent", "lease", "short_stay", "commercial_lease"] | None = None,
    property_type: Literal["residential", "commercial", "industrial", "agricultural", "land", "hospitality", "mixed_use", "development", "other"] | None = None,
    min_price: MoneyAmount | None = Query(default=None, ge=0),
    max_price: MoneyAmount | None = Query(default=None, ge=0),
    bedrooms: int | None = Query(default=None, ge=0),
    bathrooms: int | None = Query(default=None, ge=0),
    min_area_sqm: float | None = Query(default=None, ge=0),
    max_area_sqm: float | None = Query(default=None, ge=0),
    min_land_area_sqm: float | None = Query(default=None, ge=0),
    max_land_area_sqm: float | None = Query(default=None, ge=0),
    furnishing_status: str | None = Query(default=None, max_length=32),
    verification_status: str | None = Query(default=None, max_length=32),
    amenities: str | None = Query(default=None, max_length=500),
    agent_id: str | None = Query(default=None, max_length=32),
    agency_id: str | None = Query(default=None, max_length=32),
    listed_after: datetime | None = None,
    listed_before: datetime | None = None,
    sort: Literal["relevance", "recent", "price_asc", "price_desc"] = "recent",
    limit: int = Query(default=200, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if min_price is not None and max_price is not None and min_price > max_price:
        raise BadRequestError("Minimum price cannot exceed maximum price.", "INVALID_PRICE_RANGE")
    if min_area_sqm is not None and max_area_sqm is not None and min_area_sqm > max_area_sqm:
        raise BadRequestError("Minimum area cannot exceed maximum area.", "INVALID_AREA_RANGE")
    stmt = select(PropertyListing)
    organization_id = active_organization_id(request, user)
    if organization_id:
        require_membership(db, organization_id, user, roles={"owner", "admin", "manager", "member", "viewer"})
        stmt = stmt.where(
            or_(
                PropertyListing.organization_id == organization_id,
                and_(
                    PropertyListing.organization_id.is_(None),
                    or_(PropertyListing.status == "active", PropertyListing.user_id == user.id),
                ),
            )
        )
    else:
        stmt = stmt.where(
            or_(PropertyListing.status == "active", PropertyListing.user_id == user.id)
        )
    if q:
        term = f"%{q.strip()}%"
        stmt = stmt.where(or_(
            PropertyListing.title.ilike(term),
            PropertyListing.description.ilike(term),
            PropertyListing.city.ilike(term),
            PropertyListing.locality.ilike(term),
            PropertyListing.address.ilike(term),
        ))
    if country:
        stmt = stmt.where(PropertyListing.country == country.upper())
    if currency:
        stmt = stmt.where(PropertyListing.currency == currency.upper())
    if city:
        stmt = stmt.where(PropertyListing.city.ilike(f"%{city.strip()}%"))
    if locality:
        stmt = stmt.where(PropertyListing.locality.ilike(f"%{locality.strip()}%"))
    if listing_type:
        stmt = stmt.where(PropertyListing.listing_type == listing_type)
    if property_type:
        stmt = stmt.where(PropertyListing.property_type == property_type)
    if min_price is not None:
        stmt = stmt.where(PropertyListing.price >= min_price)
    if max_price is not None:
        stmt = stmt.where(PropertyListing.price <= max_price)
    if bedrooms is not None:
        stmt = stmt.where(PropertyListing.bedrooms >= bedrooms)
    if bathrooms is not None:
        stmt = stmt.where(PropertyListing.bathrooms >= bathrooms)
    if min_area_sqm is not None:
        stmt = stmt.where(PropertyListing.area_sqm >= min_area_sqm)
    if max_area_sqm is not None:
        stmt = stmt.where(PropertyListing.area_sqm <= max_area_sqm)
    if min_land_area_sqm is not None:
        stmt = stmt.where(PropertyListing.land_area_sqm >= min_land_area_sqm)
    if max_land_area_sqm is not None:
        stmt = stmt.where(PropertyListing.land_area_sqm <= max_land_area_sqm)
    if furnishing_status:
        stmt = stmt.where(PropertyListing.furnishing_status.ilike(f"%{furnishing_status.strip()}%"))
    if verification_status:
        stmt = stmt.where(PropertyListing.verification_status == verification_status)
    if agent_id:
        stmt = stmt.where(PropertyListing.assigned_agent_user_id == agent_id)
    if agency_id:
        stmt = stmt.where(PropertyListing.organization_id == agency_id)
    if listed_after:
        stmt = stmt.where(PropertyListing.created_at >= listed_after)
    if listed_before:
        stmt = stmt.where(PropertyListing.created_at <= listed_before)
    if amenities:
        requested = {
            value.strip().lower()
            for value in amenities.split(",")
            if value.strip()
        }
        rows_for_amenities = db.scalars(stmt).all()
        matching_ids = [
            row.id for row in rows_for_amenities
            if requested.issubset({
                str(value).strip().lower()
                for value in (row.amenities or [])
            })
        ]
        if not matching_ids:
            stmt = stmt.where(PropertyListing.id == "__no_matching_listing__")
        else:
            stmt = stmt.where(PropertyListing.id.in_(matching_ids))
    total = db.scalar(stmt.with_only_columns(func.count(PropertyListing.id)).order_by(None)) or 0
    ordering = {
        "relevance": (PropertyListing.updated_at.desc(), PropertyListing.id.asc()),
        "recent": (PropertyListing.updated_at.desc(), PropertyListing.id.asc()),
        "price_asc": (PropertyListing.price.asc(), PropertyListing.id.asc()),
        "price_desc": (PropertyListing.price.desc(), PropertyListing.id.asc()),
    }[sort]
    rows = db.scalars(stmt.order_by(*ordering).offset(offset).limit(limit)).all()
    return {"success": True, "listings": [
        _listing_out(
            row,
            include_private=(
                row.user_id == user.id
                or bool(organization_id and row.organization_id == organization_id)
                or _is_platform_moderator(user)
            ),
        )
        for row in rows
    ], "total": total, "limit": limit, "offset": offset, "has_more": offset + len(rows) < total}


@router.post("/listings", status_code=201)
def create_listing(payload: ListingCreate, request: Request,
                   user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    data = payload.model_dump()
    organization_id = data.pop("organization_id", None) or active_organization_id(request, user)
    if organization_id:
        require_membership(db, organization_id, user, roles=MUTATION_ROLES)
        if data.get("jalora_transaction_authorized") or data.get("source_url"):
            require_membership(db, organization_id, user, roles=MANAGEMENT_ROLES)
    assigned_agent_id = data.get("assigned_agent_user_id")
    if organization_id and assigned_agent_id:
        if membership(db, organization_id, assigned_agent_id) is None:
            raise ForbiddenError("The assigned agent must be an organization member.", "AGENT_NOT_ORGANIZATION_MEMBER")
    row = PropertyListing(user_id=user.id, organization_id=organization_id, **data)
    row.country = row.country.upper()
    row.currency = row.currency.upper()
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"success": True, "listing": _listing_out(row)}


@router.get("/listings/{listing_id}")
def get_listing(listing_id: str, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    row = db.get(PropertyListing, listing_id)
    if row is None:
        raise NotFoundError("Listing not found.", "LISTING_NOT_FOUND")
    member = membership(db, row.organization_id, user.id) if row.organization_id else None
    platform_moderator = _is_platform_moderator(user)
    if row.user_id != user.id and row.status != "active" and not member and not platform_moderator:
        raise ForbiddenError("This listing is not publicly available.", "LISTING_NOT_PUBLIC")
    include_private = row.user_id == user.id or bool(member) or platform_moderator
    listing_data = _listing_out(row, include_private=include_private)
    listing_data["verification_checks"] = _public_verification_checks(db, row.id)
    listing_data["verification_disclaimer"] = (
        "Each result applies only to its named review scope. It does not confirm legal ownership, "
        "document authenticity, registry status, or a completed transaction."
    )
    recent = db.scalar(
        select(PropertyRecentlyViewed).where(
            PropertyRecentlyViewed.user_id == user.id,
            PropertyRecentlyViewed.listing_id == row.id,
        )
    )
    now = utcnow()
    if recent:
        recent.viewed_at = now
    else:
        db.add(PropertyRecentlyViewed(
            user_id=user.id,
            listing_id=row.id,
            viewed_at=now,
        ))
    db.commit()
    return {"success": True, "listing": listing_data}


@router.get("/listings/{listing_id}/similar")
def similar_listings(
    listing_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    source = db.get(PropertyListing, listing_id)
    if source is None:
        raise NotFoundError("Listing not found.", "LISTING_NOT_FOUND")
    stmt = select(PropertyListing).where(
        PropertyListing.status == "active",
        PropertyListing.id != source.id,
        PropertyListing.property_type == source.property_type,
        PropertyListing.listing_type == source.listing_type,
    )
    if source.city:
        stmt = stmt.where(PropertyListing.city.ilike(f"%{source.city}%"))
    rows = db.scalars(stmt.limit(12)).all()
    if len(rows) < 6:
        fallback = db.scalars(
            select(PropertyListing).where(
                PropertyListing.status == "active",
                PropertyListing.id != source.id,
                PropertyListing.property_type == source.property_type,
            ).limit(12)
        ).all()
        seen = {row.id for row in rows}
        rows.extend(row for row in fallback if row.id not in seen)
    return {"success": True, "similar": [
        _listing_out(
            row,
            include_private=(row.user_id == user.id or _is_platform_moderator(user)),
        )
        for row in rows[:6]
    ]}


@router.post("/listings/{listing_id}/media", status_code=201)
async def upload_listing_media(
    listing_id: str,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    listing = db.get(PropertyListing, listing_id)
    if listing is None:
        raise NotFoundError("Listing not found.", "LISTING_NOT_FOUND")
    _require_listing_management(db, listing, user)
    content_type = (file.content_type or "").lower()
    media_types = {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
        "video/mp4": ".mp4",
        "video/webm": ".webm",
    }
    if content_type not in media_types:
        raise BadRequestError(
            "Supported property media: JPEG, PNG, WebP, MP4, or WebM.",
            "UNSUPPORTED_PROPERTY_MEDIA",
        )
    is_video = content_type.startswith("video/")
    max_size = 50 * 1024 * 1024 if is_video else 10 * 1024 * 1024
    content = await file.read(max_size + 1)
    if not content:
        raise BadRequestError("The uploaded media file is empty.", "EMPTY_PROPERTY_MEDIA")
    if len(content) > max_size:
        raise BadRequestError(
            "Property videos must be 50 MB or smaller."
            if is_video else "Property photographs must be 10 MB or smaller.",
            "PROPERTY_MEDIA_TOO_LARGE",
        )
    if is_video:
        is_mp4 = (
            content_type == "video/mp4"
            and len(content) >= 12
            and content[4:8] == b"ftyp"
        )
        is_webm = (
            content_type == "video/webm"
            and content.startswith(b"\x1a\x45\xdf\xa3")
        )
        if not (is_mp4 or is_webm):
            raise BadRequestError(
                "The uploaded file is not a supported MP4 or WebM video.",
                "INVALID_PROPERTY_MEDIA_CONTENT",
            )
    else:
        try:
            from PIL import Image
            with Image.open(BytesIO(content)) as image:
                image.verify()
            with Image.open(BytesIO(content)) as image:
                if image.format not in {"JPEG", "PNG", "WEBP"}:
                    raise BadRequestError(
                        "The uploaded file is not a supported actual image.",
                        "INVALID_PROPERTY_MEDIA_CONTENT",
                    )
                declared_format = {
                    "image/jpeg": "JPEG",
                    "image/png": "PNG",
                    "image/webp": "WEBP",
                }[content_type]
                if image.format != declared_format:
                    raise BadRequestError(
                        "The file content does not match the declared image type.",
                        "PROPERTY_MEDIA_FORMAT_MISMATCH",
                    )
                if image.width < 32 or image.height < 32:
                    raise BadRequestError(
                        "Property photographs must be at least 32 x 32 pixels.",
                        "PROPERTY_MEDIA_TOO_SMALL",
                    )
                if image.width * image.height > 50_000_000:
                    raise BadRequestError(
                        "Property photographs exceed the supported pixel limit.",
                        "PROPERTY_MEDIA_TOO_LARGE",
                    )
        except BadRequestError:
            raise
        except Exception as exc:
            raise BadRequestError(
                "The uploaded file is not a valid JPEG, PNG or WebP image.",
                "INVALID_PROPERTY_MEDIA_CONTENT",
            ) from exc
    extension = media_types[content_type]
    media_dir = get_settings().upload_dir / "property-media" / listing.id
    media_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid4().hex}{extension}"
    path = media_dir / filename
    try:
        path.write_bytes(content)
        media_url = f"/api/real-estate/listings/{listing.id}/media/{filename}"
        listing.media_urls = [*(listing.media_urls or []), media_url]
        db.commit()
        db.refresh(listing)
    except Exception:
        db.rollback()
        if path.is_file():
            path.unlink(missing_ok=True)
        raise
    return {
        "success": True,
        "media_url": media_url,
        "media_urls": listing.media_urls or [],
    }


@router.get("/listings/{listing_id}/media/{filename}")
def get_listing_media(
    listing_id: str,
    filename: str,
    user: User = Depends(get_current_user_for_asset),
    db: Session = Depends(get_db),
):
    listing = db.get(PropertyListing, listing_id)
    if listing is None:
        raise NotFoundError("Listing not found.", "LISTING_NOT_FOUND")
    member = membership(db, listing.organization_id, user.id) if listing.organization_id else None
    tenant_lease = db.scalar(
        select(PropertyLease.id).where(
            PropertyLease.property_id == listing.id,
            PropertyLease.tenant_user_id == user.id,
            PropertyLease.status == "active",
        ).limit(1)
    )
    if (
        listing.status != "active"
        and listing.user_id != user.id
        and not member
        and not tenant_lease
        and not _is_platform_moderator(user)
    ):
        raise NotFoundError("Property media not found.", "PROPERTY_MEDIA_NOT_FOUND")
    if not filename or Path(filename).name != filename:
        raise NotFoundError("Property media not found.", "PROPERTY_MEDIA_NOT_FOUND")
    path = get_settings().upload_dir / "property-media" / listing.id / filename
    if not path.is_file():
        raise NotFoundError("Property media not found.", "PROPERTY_MEDIA_NOT_FOUND")
    media_types = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".mp4": "video/mp4",
        ".webm": "video/webm",
    }
    media_type = media_types.get(path.suffix.lower(), "application/octet-stream")
    return FileResponse(path, media_type=media_type, filename=filename)


@router.delete("/listings/{listing_id}/media/{filename}")
def delete_listing_media(
    listing_id: str,
    filename: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    listing = db.get(PropertyListing, listing_id)
    if listing is None:
        raise NotFoundError("Listing not found.", "LISTING_NOT_FOUND")
    _require_listing_management(db, listing, user)
    if not filename or Path(filename).name != filename:
        raise NotFoundError("Property media not found.", "PROPERTY_MEDIA_NOT_FOUND")
    media_url = f"/api/real-estate/listings/{listing.id}/media/{filename}"
    if media_url not in (listing.media_urls or []):
        raise NotFoundError("Property media not found.", "PROPERTY_MEDIA_NOT_FOUND")
    listing.media_urls = [url for url in (listing.media_urls or []) if url != media_url]
    path = get_settings().upload_dir / "property-media" / listing.id / filename
    if path.is_file():
        path.unlink()
    db.commit()
    db.refresh(listing)
    return {"success": True, "media_urls": listing.media_urls or []}


@router.post("/listings/{listing_id}/transition")
def transition_listing(
    listing_id: str,
    payload: ListingTransition,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(PropertyListing, listing_id)
    if row is None:
        raise NotFoundError("Listing not found.", "LISTING_NOT_FOUND")

    next_status = payload.status
    if next_status not in LISTING_TRANSITIONS.get(row.status, set()):
        raise BadRequestError(
            f"Listing cannot transition from {row.status} to {next_status}.",
            "INVALID_LISTING_TRANSITION",
        )
    if (
        next_status == "active"
        and not row.jalora_transaction_authorized
        and not row.source_url
    ):
        raise BadRequestError(
            "Before publishing, either authorize Jalora to handle enquiries, viewings and offers, or provide the owner's approved HTTPS listing URL.",
            "LISTING_TRANSACTION_ROUTE_REQUIRED",
        )

    is_review_decision = row.status == "pending_review" and next_status in {"approved", "rejected"}
    platform_moderator = _is_platform_moderator(user)
    if is_review_decision:
        if not payload.note.strip():
            raise BadRequestError(
                "Provide an explanation for the review decision.",
                "LISTING_REVIEW_NOTE_REQUIRED",
            )
        if not platform_moderator:
            if row.organization_id:
                require_membership(db, row.organization_id, user, roles=MANAGEMENT_ROLES)
            else:
                raise ForbiddenError(
                    "A designated listing moderator must review this listing.",
                    "LISTING_REVIEWER_REQUIRED",
                )
    elif row.organization_id:
        require_membership(db, row.organization_id, user, roles=MUTATION_ROLES)
    elif row.user_id != user.id and not platform_moderator:
        raise ForbiddenError("Only the listing owner can change its status.", "NOT_LISTING_OWNER")

    previous_status = row.status
    row.status = next_status
    db.add(PropertyListingHistory(
        listing_id=row.id,
        actor_user_id=user.id,
        from_status=previous_status,
        to_status=next_status,
        note=payload.note.strip(),
    ))
    db.commit()
    db.refresh(row)
    return {"success": True, "listing": _listing_out(row)}


@router.get("/listings/{listing_id}/history")
def listing_status_history(
    listing_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(PropertyListing, listing_id)
    if row is None:
        raise NotFoundError("Listing not found.", "LISTING_NOT_FOUND")
    if row.organization_id and not _is_platform_moderator(user):
        require_membership(db, row.organization_id, user, roles=ORGANIZATION_ROLES)
    elif row.user_id != user.id and not _is_platform_moderator(user):
        raise ForbiddenError("Only the listing owner can view its status history.", "NOT_LISTING_OWNER")
    history = db.scalars(
        select(PropertyListingHistory)
        .where(PropertyListingHistory.listing_id == row.id)
        .order_by(PropertyListingHistory.created_at, PropertyListingHistory.id)
    ).all()
    return {"success": True, "history": [{
        "id": item.id,
        "actor_user_id": item.actor_user_id,
        "from_status": item.from_status,
        "to_status": item.to_status,
        "note": item.note,
        "created_at": item.created_at.isoformat() if item.created_at else None,
    } for item in history]}


@router.get("/agents/me/profile")
def get_my_agent_profile(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.scalar(select(RealEstateAgentProfile).where(RealEstateAgentProfile.user_id == user.id))
    if row is None:
        return {"success": True, "profile": None}
    return {"success": True, "profile": _agent_profile_out(row)}


@router.put("/agents/me/profile")
def upsert_my_agent_profile(
    payload: AgentProfileUpdate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    organization_id = payload.organization_id or active_organization_id(request, user)
    if organization_id:
        require_membership(db, organization_id, user, roles={"owner", "admin", "manager", "member"})
    row = db.scalar(select(RealEstateAgentProfile).where(RealEstateAgentProfile.user_id == user.id))
    if row is None:
        row = RealEstateAgentProfile(
            user_id=user.id,
            organization_id=organization_id,
            license_number=payload.license_number.strip(),
            bio=payload.bio.strip(),
            specializations=sorted(set(payload.specializations)),
        )
        db.add(row)
    else:
        row.organization_id = organization_id
        row.license_number = payload.license_number.strip()
        row.bio = payload.bio.strip()
        row.specializations = sorted(set(payload.specializations))
    db.commit()
    db.refresh(row)
    return {"success": True, "profile": _agent_profile_out(row)}


def _agent_profile_out(row: RealEstateAgentProfile) -> dict:
    return {
        "id": row.id,
        "user_id": row.user_id,
        "organization_id": row.organization_id,
        "license_number": row.license_number,
        "bio": row.bio,
        "specializations": row.specializations or [],
        "verification_status": row.verification_status,
        "verified_at": row.verified_at.isoformat() if row.verified_at else None,
    }


@router.get("/agents/{agent_user_id}/profile")
def get_agent_profile(
    agent_user_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.scalar(
        select(RealEstateAgentProfile).where(RealEstateAgentProfile.user_id == agent_user_id)
    )
    if row is None:
        raise NotFoundError("Agent profile not found.", "AGENT_PROFILE_NOT_FOUND")
    if row.organization_id:
        require_membership(db, row.organization_id, user, roles=ORGANIZATION_ROLES)
    elif row.user_id != user.id:
        raise ForbiddenError("Agent profile access is restricted.", "AGENT_PROFILE_FORBIDDEN")
    return {"success": True, "profile": _agent_profile_out(row)}


@router.get("/agency/inventory")
def agency_inventory(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    organization_id = active_organization_id(request, user)
    if not organization_id:
        raise ForbiddenError("Select an organization to view agency inventory.", "ORGANIZATION_REQUIRED")
    require_membership(db, organization_id, user, roles=ORGANIZATION_ROLES)
    listings = db.scalars(
        select(PropertyListing).where(PropertyListing.organization_id == organization_id)
    ).all()
    leads = db.scalars(
        select(PropertyLead).where(PropertyLead.organization_id == organization_id)
    ).all()
    viewings = db.scalars(
        select(PropertyViewing).where(PropertyViewing.organization_id == organization_id)
    ).all()
    agent_profiles = db.scalars(
        select(RealEstateAgentProfile).where(RealEstateAgentProfile.organization_id == organization_id)
    ).all()
    statuses: dict[str, int] = {}
    for listing in listings:
        statuses[listing.status] = statuses.get(listing.status, 0) + 1
    return {"success": True, "inventory": {
        "total_listings": len(listings),
        "by_status": statuses,
        "total_leads": len(leads),
        "upcoming_viewings": sum(
            viewing.status in {"requested", "confirmed"} for viewing in viewings
        ),
        "agent_profile_count": len(agent_profiles),
    }}


@router.get("/review-queue")
def listing_review_queue(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    organization_id = active_organization_id(request, user)
    if _is_platform_moderator(user):
        stmt = select(PropertyListing).where(PropertyListing.status == "pending_review")
    elif organization_id:
        require_membership(db, organization_id, user, roles=MANAGEMENT_ROLES)
        stmt = select(PropertyListing).where(
            PropertyListing.organization_id == organization_id,
            PropertyListing.status == "pending_review",
        )
    else:
        raise ForbiddenError("Listing review access is restricted.", "LISTING_REVIEW_FORBIDDEN")
    rows = db.scalars(stmt.order_by(PropertyListing.updated_at.asc()).limit(200)).all()
    return {"success": True, "listings": [_listing_out(row) for row in rows]}


@router.post("/listings/{listing_id}/verifications", status_code=201)
def create_listing_verification(
    listing_id: str,
    payload: VerificationCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    listing = db.get(PropertyListing, listing_id)
    if listing is None:
        raise NotFoundError("Listing not found.", "LISTING_NOT_FOUND")
    _require_listing_management(db, listing, user)
    existing = db.scalar(
        select(PropertyVerification.id).where(
            PropertyVerification.listing_id == listing.id,
            PropertyVerification.verification_type == payload.verification_type,
            PropertyVerification.status.in_(("PENDING", "IN_REVIEW", "NEEDS_MORE_INFORMATION")),
        )
    )
    if existing:
        raise BadRequestError(
            "An open request of this type already exists. Resubmit it if more information was requested.",
            "VERIFICATION_REQUEST_EXISTS",
        )
    document_ids = _validate_verification_documents(db, payload.evidence_document_ids, user)
    row = PropertyVerification(
        listing_id=listing.id,
        organization_id=listing.organization_id,
        submitted_by_user_id=user.id,
        verification_type=payload.verification_type,
        status="PENDING",
        evidence_description=payload.evidence_description.strip(),
        evidence_document_ids=document_ids,
    )
    db.add(row)
    db.flush()
    _record_verification_audit(
        db,
        row,
        actor_user_id=user.id,
        from_status=None,
        to_status="PENDING",
        note="Verification request submitted.",
    )
    db.commit()
    db.refresh(row)
    return {"success": True, "verification": _verification_out(row, include_document_ids=True)}


@router.get("/listings/{listing_id}/verifications")
def list_listing_verifications(
    listing_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    listing = db.get(PropertyListing, listing_id)
    if listing is None:
        raise NotFoundError("Listing not found.", "LISTING_NOT_FOUND")
    _require_listing_management(db, listing, user)
    rows = db.scalars(
        select(PropertyVerification)
        .where(PropertyVerification.listing_id == listing.id)
        .order_by(PropertyVerification.created_at.desc())
        .limit(100)
    ).all()
    return {
        "success": True,
        "verifications": [
            _verification_out(
                row,
                include_document_ids=(
                    row.submitted_by_user_id == user.id or _is_platform_moderator(user)
                ),
            )
            for row in rows
        ],
    }


@router.get("/verification-queue")
def verification_review_queue(
    status: Literal["PENDING", "IN_REVIEW"] | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not _is_platform_moderator(user):
        raise ForbiddenError(
            "Property verification decisions are restricted to designated platform reviewers.",
            "VERIFICATION_REVIEWER_REQUIRED",
        )
    statuses = (status,) if status else ("PENDING", "IN_REVIEW")
    rows = db.scalars(
        select(PropertyVerification)
        .where(PropertyVerification.status.in_(statuses))
        .order_by(PropertyVerification.created_at.asc())
        .limit(200)
    ).all()
    return {
        "success": True,
        "verifications": [
            _verification_out(row, include_document_ids=True)
            for row in rows
        ],
    }


@router.patch("/verifications/{verification_id}")
def review_property_verification(
    verification_id: str,
    payload: VerificationReview,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not _is_platform_moderator(user):
        raise ForbiddenError(
            "Property verification decisions are restricted to designated platform reviewers.",
            "VERIFICATION_REVIEWER_REQUIRED",
        )
    row = db.get(PropertyVerification, verification_id)
    if row is None:
        raise NotFoundError("Verification request not found.", "VERIFICATION_NOT_FOUND")
    note = payload.note.strip()
    if len(note) < 5:
        raise BadRequestError("Add a concise explanation for the review action.", "VERIFICATION_REVIEW_NOTE_REQUIRED")
    if payload.status not in VERIFICATION_REVIEW_TRANSITIONS.get(row.status, set()):
        raise BadRequestError(
            f"Cannot move verification from {row.status} to {payload.status}.",
            "INVALID_VERIFICATION_TRANSITION",
        )
    previous_status = row.status
    row.status = payload.status
    row.reviewer_user_id = user.id
    row.decision_note = note
    row.reviewed_at = utcnow()
    _record_verification_audit(
        db,
        row,
        actor_user_id=user.id,
        from_status=previous_status,
        to_status=row.status,
        note=note,
    )
    db.commit()
    db.refresh(row)
    return {"success": True, "verification": _verification_out(row, include_document_ids=True)}


@router.post("/verifications/{verification_id}/resubmit")
def resubmit_property_verification(
    verification_id: str,
    payload: VerificationResubmission,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(PropertyVerification, verification_id)
    if row is None:
        raise NotFoundError("Verification request not found.", "VERIFICATION_NOT_FOUND")
    listing = db.get(PropertyListing, row.listing_id)
    if listing is None:
        raise NotFoundError("Listing not found.", "LISTING_NOT_FOUND")
    _require_listing_management(db, listing, user)
    if row.submitted_by_user_id != user.id:
        raise ForbiddenError(
            "Only the original submitter can provide requested evidence.",
            "VERIFICATION_SUBMITTER_REQUIRED",
        )
    if row.status != "NEEDS_MORE_INFORMATION":
        raise BadRequestError(
            "Only requests marked as needing more information can be resubmitted.",
            "VERIFICATION_NOT_AWAITING_EVIDENCE",
        )
    document_ids = _validate_verification_documents(db, payload.evidence_document_ids, user)
    previous_status = row.status
    row.status = "PENDING"
    row.evidence_description = payload.evidence_description.strip()
    row.evidence_document_ids = document_ids
    row.reviewer_user_id = None
    row.decision_note = ""
    row.reviewed_at = None
    _record_verification_audit(
        db,
        row,
        actor_user_id=user.id,
        from_status=previous_status,
        to_status="PENDING",
        note="Additional evidence submitted.",
    )
    db.commit()
    db.refresh(row)
    return {"success": True, "verification": _verification_out(row, include_document_ids=True)}


@router.get("/verifications/{verification_id}/history")
def property_verification_history(
    verification_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(PropertyVerification, verification_id)
    if row is None:
        raise NotFoundError("Verification request not found.", "VERIFICATION_NOT_FOUND")
    listing = db.get(PropertyListing, row.listing_id)
    if listing is None:
        raise NotFoundError("Listing not found.", "LISTING_NOT_FOUND")
    _require_listing_management(db, listing, user)
    events = db.scalars(
        select(PropertyVerificationAudit)
        .where(PropertyVerificationAudit.verification_id == row.id)
        .order_by(PropertyVerificationAudit.created_at, PropertyVerificationAudit.id)
    ).all()
    return {"success": True, "history": [{
        "id": event.id,
        "actor_user_id": event.actor_user_id,
        "from_status": event.from_status,
        "to_status": event.to_status,
        "note": event.note,
        "created_at": event.created_at.isoformat() if event.created_at else None,
    } for event in events]}


@router.get("/verifications/{verification_id}/evidence/{document_id}")
def get_verification_evidence_document(
    verification_id: str,
    document_id: str,
    user: User = Depends(get_current_user_for_asset),
    db: Session = Depends(get_db),
):
    row = db.get(PropertyVerification, verification_id)
    if (
        row is None
        or document_id not in (row.evidence_document_ids or [])
        or (
            row.submitted_by_user_id != user.id
            and not _is_platform_moderator(user)
        )
    ):
        raise NotFoundError("Verification evidence not found.", "EVIDENCE_DOCUMENT_NOT_FOUND")
    document = db.get(Document, document_id)
    if (
        document is None
        or document.user_id != row.submitted_by_user_id
        or document.status != "ready"
    ):
        raise NotFoundError("Verification evidence not found.", "EVIDENCE_DOCUMENT_NOT_FOUND")
    path = get_settings().upload_dir / f"{document.id}{validate_upload(document.filename)}"
    if not path.is_file():
        raise NotFoundError("Verification evidence file not found.", "EVIDENCE_FILE_NOT_FOUND")
    return FileResponse(
        path,
        media_type=document.mime_type,
        filename=document.filename,
        content_disposition_type="attachment",
    )


def _require_property_management(
    db: Session,
    property_row: PropertyListing,
    user: User,
) -> None:
    if property_row.user_id == user.id or _is_platform_moderator(user):
        return
    if property_row.organization_id:
        require_membership(db, property_row.organization_id, user, roles=MUTATION_ROLES)
        return
    raise ForbiddenError("Only the property owner or authorized manager can manage it.", "NOT_PROPERTY_MANAGER")


@router.get("/property-management/summary")
def property_management_summary(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    organization_id = active_organization_id(request, user)
    if organization_id:
        require_membership(db, organization_id, user, roles={"owner", "admin", "manager", "member", "viewer"})
        leases = db.scalars(select(PropertyLease).where(PropertyLease.organization_id == organization_id)).all()
        rent_records = db.scalars(select(PropertyRentRecord).where(PropertyRentRecord.organization_id == organization_id)).all()
        maintenance = db.scalars(select(PropertyMaintenanceRequest).where(PropertyMaintenanceRequest.organization_id == organization_id)).all()
    else:
        leases = db.scalars(select(PropertyLease).where(PropertyLease.landlord_user_id == user.id)).all()
        rent_records = db.scalars(select(PropertyRentRecord).where(PropertyRentRecord.landlord_user_id == user.id)).all()
        maintenance = db.scalars(
            select(PropertyMaintenanceRequest)
            .join(PropertyListing, PropertyListing.id == PropertyMaintenanceRequest.property_id)
            .where(or_(
                PropertyMaintenanceRequest.submitted_by_user_id == user.id,
                PropertyListing.user_id == user.id,
            ))
        ).all()
    now = datetime.now(leases[0].start_date.tzinfo if leases and leases[0].start_date.tzinfo else None)
    active_leases = sum(lease.status == "active" for lease in leases)
    overdue_rent = sum(record.status in {"due", "partial"} and record.due_date < now for record in rent_records)
    open_maintenance = sum(request_row.status not in {"completed", "closed", "cancelled"} for request_row in maintenance)
    return {
        "success": True,
        "summary": {
            "active_leases": active_leases,
            "overdue_rent_records": overdue_rent,
            "open_maintenance_requests": open_maintenance,
            "lease_count": len(leases),
            "rent_record_count": len(rent_records),
        },
    }


def _csv_safe_text(value: object) -> str:
    text = str(value or "")
    if text.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + text
    return text


@router.get("/reports/rent-payments.csv")
def export_rent_payment_report(
    request: Request,
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    currency: str | None = Query(default=None, min_length=3, max_length=3),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Export an owner-scoped rent-payment ledger; amounts remain in native currencies."""
    if start_date and end_date and start_date > end_date:
        raise BadRequestError(
            "start_date must be on or before end_date.",
            "INVALID_REPORT_DATE_RANGE",
        )
    normalized_currency = currency.upper() if currency else None
    if normalized_currency and (
        not normalized_currency.isascii() or not normalized_currency.isalpha()
    ):
        raise BadRequestError("currency must be a three-letter code.", "INVALID_CURRENCY")

    organization_id = active_organization_id(request, user)
    statement = (
        select(PropertyRentPayment, PropertyLease, PropertyListing)
        .join(PropertyLease, PropertyLease.id == PropertyRentPayment.lease_id)
        .join(PropertyListing, PropertyListing.id == PropertyLease.property_id)
    )
    if organization_id:
        require_membership(
            db, organization_id, user,
            roles={"owner", "admin", "manager", "member", "viewer"},
        )
        statement = statement.where(
            PropertyRentPayment.organization_id == organization_id
        )
    else:
        statement = statement.where(
            PropertyRentPayment.landlord_user_id == user.id
        )
    if start_date:
        start = datetime.combine(start_date, time.min, tzinfo=timezone.utc)
        statement = statement.where(PropertyRentPayment.paid_at >= start)
    if end_date:
        end_exclusive = datetime.combine(
            end_date + timedelta(days=1), time.min, tzinfo=timezone.utc,
        )
        statement = statement.where(PropertyRentPayment.paid_at < end_exclusive)
    if normalized_currency:
        statement = statement.where(
            PropertyRentPayment.currency == normalized_currency
        )

    rows = db.execute(
        statement.order_by(
            PropertyRentPayment.paid_at.asc(),
            PropertyRentPayment.created_at.asc(),
        ).limit(5001)
    ).all()
    truncated = len(rows) > 5000
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow([
        "payment_id", "paid_at", "property", "tenant", "currency", "amount",
        "status", "payment_kind", "reference", "lease_id",
        "original_payment_id",
    ])
    for payment, lease, listing in rows[:5000]:
        writer.writerow([
            _csv_safe_text(payment.id),
            payment.paid_at.isoformat() if payment.paid_at else "",
            _csv_safe_text(listing.title),
            _csv_safe_text(lease.tenant_name),
            _csv_safe_text(payment.currency),
            format(payment.amount, ".2f"),
            _csv_safe_text(payment.status),
            _csv_safe_text(payment.payment_kind),
            _csv_safe_text(payment.reference),
            _csv_safe_text(payment.lease_id),
            _csv_safe_text(payment.original_payment_id),
        ])
    headers = {
        "Content-Disposition": 'attachment; filename="rent-payment-report.csv"',
        "X-Report-Truncated": str(truncated).lower(),
    }
    return StreamingResponse(
        iter([output.getvalue().encode("utf-8-sig")]),
        media_type="text/csv; charset=utf-8",
        headers=headers,
    )


@router.get("/reports/rent-arrears.csv")
def export_rent_arrears_report(
    request: Request,
    as_of_date: date | None = Query(default=None),
    currency: str | None = Query(default=None, min_length=3, max_length=3),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Export rent still unpaid by the end of the selected UTC report date."""
    report_date = as_of_date or datetime.now(timezone.utc).date()
    normalized_currency = currency.upper() if currency else None
    if normalized_currency and (
        not normalized_currency.isascii() or not normalized_currency.isalpha()
    ):
        raise BadRequestError("currency must be a three-letter code.", "INVALID_CURRENCY")

    due_before = datetime.combine(
        report_date + timedelta(days=1), time.min, tzinfo=timezone.utc,
    )
    organization_id = active_organization_id(request, user)
    statement = (
        select(PropertyRentSchedule, PropertyLease, PropertyListing)
        .join(PropertyLease, PropertyLease.id == PropertyRentSchedule.lease_id)
        .join(PropertyListing, PropertyListing.id == PropertyLease.property_id)
        .where(
            PropertyRentSchedule.due_date < due_before,
            PropertyRentSchedule.amount_due > PropertyRentSchedule.amount_paid,
            PropertyRentSchedule.status.in_(("due", "partial")),
        )
    )
    if organization_id:
        require_membership(
            db, organization_id, user,
            roles={"owner", "admin", "manager", "member", "viewer"},
        )
        statement = statement.where(
            PropertyRentSchedule.organization_id == organization_id
        )
    else:
        statement = statement.where(
            PropertyRentSchedule.landlord_user_id == user.id
        )
    if normalized_currency:
        statement = statement.where(
            PropertyRentSchedule.currency == normalized_currency
        )

    rows = db.execute(
        statement.order_by(
            PropertyRentSchedule.due_date.asc(),
            PropertyRentSchedule.created_at.asc(),
        ).limit(5001)
    ).all()
    truncated = len(rows) > 5000
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow([
        "schedule_id", "property", "tenant", "lease_id", "period_start",
        "period_end", "due_date", "days_overdue", "currency", "amount_due",
        "amount_paid", "balance", "status",
    ])
    for schedule, lease, listing in rows[:5000]:
        due_date = schedule.due_date.date()
        balance = round(schedule.amount_due - schedule.amount_paid, 2)
        writer.writerow([
            _csv_safe_text(schedule.id),
            _csv_safe_text(listing.title),
            _csv_safe_text(lease.tenant_name),
            _csv_safe_text(lease.id),
            schedule.period_start.isoformat(),
            schedule.period_end.isoformat(),
            schedule.due_date.isoformat(),
            (report_date - due_date).days,
            _csv_safe_text(schedule.currency),
            format(schedule.amount_due, ".2f"),
            format(schedule.amount_paid, ".2f"),
            format(balance, ".2f"),
            _csv_safe_text(schedule.status),
        ])
    headers = {
        "Content-Disposition": 'attachment; filename="rent-arrears-report.csv"',
        "X-Report-Truncated": str(truncated).lower(),
        "X-Report-As-Of": report_date.isoformat(),
    }
    return StreamingResponse(
        iter([output.getvalue().encode("utf-8-sig")]),
        media_type="text/csv; charset=utf-8",
        headers=headers,
    )


def _report_organization_id(request: Request, user: User, db: Session) -> str | None:
    organization_id = active_organization_id(request, user)
    if organization_id:
        require_membership(
            db,
            organization_id,
            user,
            roles={"owner", "admin", "manager", "member", "viewer"},
        )
    return organization_id


def _validate_report_range(start_date: date | None, end_date: date | None) -> None:
    if start_date and end_date and start_date > end_date:
        raise BadRequestError(
            "start_date must be on or before end_date.",
            "INVALID_REPORT_DATE_RANGE",
        )


def _validate_report_currency(currency: str | None) -> str | None:
    normalized = currency.upper() if currency else None
    if normalized and (not normalized.isascii() or not normalized.isalpha()):
        raise BadRequestError("currency must be a three-letter code.", "INVALID_CURRENCY")
    return normalized


def _property_expense_out(row: PropertyExpense) -> dict:
    return {
        "id": row.id,
        "property_id": row.property_id,
        "lease_id": row.lease_id,
        "category": row.category,
        "amount": str(row.amount),
        "currency": row.currency,
        "expense_date": row.expense_date.isoformat(),
        "reference": row.reference,
        "notes": row.notes,
        "status": row.status,
        "void_reason": row.void_reason,
        "created_by_user_id": row.created_by_user_id,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.post("/expenses", status_code=201)
def create_property_expense(
    payload: PropertyExpenseCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    property_row = db.get(PropertyListing, payload.property_id)
    if property_row is None:
        raise NotFoundError("Property not found.", "LISTING_NOT_FOUND")
    _require_property_management(db, property_row, user)
    if payload.lease_id:
        lease = db.get(PropertyLease, payload.lease_id)
        if lease is None or lease.property_id != property_row.id:
            raise BadRequestError(
                "The lease must belong to the selected property.",
                "EXPENSE_LEASE_PROPERTY_MISMATCH",
            )
        if lease.organization_id != property_row.organization_id:
            raise BadRequestError(
                "The lease and property must share the same organization.",
                "EXPENSE_LEASE_ORGANIZATION_MISMATCH",
            )
    amount = payload.amount
    if (
        amount > Decimal("999999999999.99")
        or amount.quantize(Decimal("0.01")) != amount
    ):
        raise BadRequestError(
            "Expense amount must be positive and have no more than two decimal places.",
            "INVALID_EXPENSE_AMOUNT",
        )
    currency = payload.currency.upper()
    if not currency.isascii() or not currency.isalpha():
        raise BadRequestError("currency must be a three-letter code.", "INVALID_CURRENCY")
    row = PropertyExpense(
        property_id=property_row.id,
        lease_id=payload.lease_id,
        organization_id=property_row.organization_id,
        landlord_user_id=property_row.user_id,
        created_by_user_id=user.id,
        category=payload.category,
        amount=amount,
        currency=currency,
        expense_date=payload.expense_date,
        reference=payload.reference.strip(),
        notes=payload.notes.strip(),
        status="recorded",
    )
    db.add(row)
    db.flush()
    db.add(PropertyExpenseHistory(
        expense_id=row.id,
        actor_user_id=user.id,
        action="recorded",
        note="Owner-entered expense record; not independently verified.",
    ))
    db.commit()
    db.refresh(row)
    return {"success": True, "expense": _property_expense_out(row)}


@router.get("/expenses")
def list_property_expenses(
    request: Request,
    property_id: str | None = None,
    include_voided: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    organization_id = _report_organization_id(request, user, db)
    statement = select(PropertyExpense)
    if organization_id:
        statement = statement.where(PropertyExpense.organization_id == organization_id)
    else:
        statement = statement.where(PropertyExpense.landlord_user_id == user.id)
    if property_id:
        statement = statement.where(PropertyExpense.property_id == property_id)
    if not include_voided:
        statement = statement.where(PropertyExpense.status == "recorded")
    rows = db.scalars(
        statement.order_by(PropertyExpense.expense_date.desc(), PropertyExpense.created_at.desc())
        .limit(5000)
    ).all()
    return {"success": True, "expenses": [_property_expense_out(row) for row in rows]}


@router.post("/expenses/{expense_id}/void")
def void_property_expense(
    expense_id: str,
    payload: PropertyExpenseVoid,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(PropertyExpense, expense_id)
    if row is None:
        raise NotFoundError("Expense record not found.", "EXPENSE_NOT_FOUND")
    property_row = db.get(PropertyListing, row.property_id)
    if property_row is None:
        raise NotFoundError("Expense record not found.", "EXPENSE_NOT_FOUND")
    _require_property_management(db, property_row, user)
    if row.status != "recorded":
        raise ConflictError(
            "Only a recorded expense can be voided.",
            "EXPENSE_ALREADY_VOIDED",
        )
    row.status = "voided"
    row.void_reason = payload.reason.strip()
    db.add(PropertyExpenseHistory(
        expense_id=row.id,
        actor_user_id=user.id,
        action="voided",
        note=row.void_reason,
    ))
    db.commit()
    db.refresh(row)
    return {"success": True, "expense": _property_expense_out(row)}


@router.get("/expenses/{expense_id}/history")
def list_property_expense_history(
    expense_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(PropertyExpense, expense_id)
    if row is None:
        raise NotFoundError("Expense record not found.", "EXPENSE_NOT_FOUND")
    organization_id = _report_organization_id(request, user, db)
    if organization_id:
        if row.organization_id != organization_id:
            raise NotFoundError("Expense record not found.", "EXPENSE_NOT_FOUND")
    elif row.landlord_user_id != user.id:
        raise NotFoundError("Expense record not found.", "EXPENSE_NOT_FOUND")
    events = db.scalars(
        select(PropertyExpenseHistory)
        .where(PropertyExpenseHistory.expense_id == row.id)
        .order_by(PropertyExpenseHistory.created_at, PropertyExpenseHistory.id)
    ).all()
    return {"success": True, "history": [{
        "id": event.id,
        "actor_user_id": event.actor_user_id,
        "action": event.action,
        "note": event.note,
        "created_at": event.created_at.isoformat() if event.created_at else None,
    } for event in events]}


@router.get("/reports/financial-summary")
def get_landlord_financial_summary(
    request: Request,
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _validate_report_range(start_date, end_date)
    organization_id = _report_organization_id(request, user, db)
    income_statement = select(
        PropertyRentPayment.amount,
        PropertyRentPayment.currency,
    ).where(
        PropertyRentPayment.status == "recorded",
        PropertyRentPayment.payment_kind == "manual_recorded",
    )
    expense_statement = select(
        PropertyExpense.amount,
        PropertyExpense.currency,
    ).where(PropertyExpense.status == "recorded")
    if organization_id:
        income_statement = income_statement.where(
            PropertyRentPayment.organization_id == organization_id
        )
        expense_statement = expense_statement.where(
            PropertyExpense.organization_id == organization_id
        )
    else:
        income_statement = income_statement.where(
            PropertyRentPayment.landlord_user_id == user.id
        )
        expense_statement = expense_statement.where(
            PropertyExpense.landlord_user_id == user.id
        )
    if start_date:
        start = datetime.combine(start_date, time.min, tzinfo=timezone.utc)
        income_statement = income_statement.where(PropertyRentPayment.paid_at >= start)
        expense_statement = expense_statement.where(PropertyExpense.expense_date >= start_date)
    if end_date:
        end_exclusive = datetime.combine(
            end_date + timedelta(days=1), time.min, tzinfo=timezone.utc,
        )
        income_statement = income_statement.where(PropertyRentPayment.paid_at < end_exclusive)
        expense_statement = expense_statement.where(PropertyExpense.expense_date <= end_date)
    incomes: dict[str, Decimal] = {}
    expenses: dict[str, Decimal] = {}
    for amount, currency in db.execute(income_statement).all():
        incomes[currency] = incomes.get(currency, Decimal("0.00")) + Decimal(str(amount))
    for amount, currency in db.execute(expense_statement).all():
        expenses[currency] = expenses.get(currency, Decimal("0.00")) + Decimal(str(amount))
    return {
        "success": True,
        "basis": {
            "income": "recorded rent allocations only; manually recorded and not independently verified",
            "expenses": "owner-entered expense records only; voided records excluded",
            "currency": "Amounts remain in native currencies; no cross-currency conversion or netting.",
            "maintenance": "Maintenance work-order costs are reported separately and are not included in expenses to avoid double counting.",
        },
        "totals": [{
            "currency": currency,
            "recorded_rent_income": format(incomes.get(currency, Decimal("0.00")), ".2f"),
            "recorded_expenses": format(expenses.get(currency, Decimal("0.00")), ".2f"),
            "net_recorded_cash_flow": format(
                incomes.get(currency, Decimal("0.00")) - expenses.get(currency, Decimal("0.00")),
                ".2f",
            ),
        } for currency in sorted(set(incomes) | set(expenses))],
    }


@router.get("/reports/expenses.csv")
def export_property_expense_report(
    request: Request,
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    currency: str | None = Query(default=None, min_length=3, max_length=3),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _validate_report_range(start_date, end_date)
    normalized_currency = _validate_report_currency(currency)
    organization_id = _report_organization_id(request, user, db)
    statement = (
        select(PropertyExpense, PropertyListing)
        .join(PropertyListing, PropertyListing.id == PropertyExpense.property_id)
    )
    if organization_id:
        statement = statement.where(PropertyExpense.organization_id == organization_id)
    else:
        statement = statement.where(PropertyExpense.landlord_user_id == user.id)
    if start_date:
        statement = statement.where(PropertyExpense.expense_date >= start_date)
    if end_date:
        statement = statement.where(PropertyExpense.expense_date <= end_date)
    if normalized_currency:
        statement = statement.where(PropertyExpense.currency == normalized_currency)
    rows = db.execute(
        statement.order_by(PropertyExpense.expense_date, PropertyExpense.created_at)
        .limit(5001)
    ).all()
    truncated = len(rows) > 5000
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow([
        "expense_id", "expense_date", "property", "category", "currency",
        "amount", "status", "reference", "lease_id", "void_reason",
    ])
    for expense, listing in rows[:5000]:
        writer.writerow([
            _csv_safe_text(expense.id),
            expense.expense_date.isoformat(),
            _csv_safe_text(listing.title),
            _csv_safe_text(expense.category),
            _csv_safe_text(expense.currency),
            format(expense.amount, ".2f"),
            _csv_safe_text(expense.status),
            _csv_safe_text(expense.reference),
            _csv_safe_text(expense.lease_id or ""),
            _csv_safe_text(expense.void_reason),
        ])
    return StreamingResponse(
        iter([output.getvalue().encode("utf-8-sig")]),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="property-expenses.csv"',
            "X-Report-Truncated": str(truncated).lower(),
        },
    )


@router.get("/reports/portfolio.csv")
def export_landlord_portfolio_report(
    request: Request,
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _validate_report_range(start_date, end_date)
    organization_id = _report_organization_id(request, user, db)
    listings_statement = select(PropertyListing)
    if organization_id:
        listings_statement = listings_statement.where(
            PropertyListing.organization_id == organization_id
        )
    else:
        listings_statement = listings_statement.where(PropertyListing.user_id == user.id)
    listings = db.scalars(
        listings_statement.order_by(PropertyListing.created_at, PropertyListing.id)
        .limit(5001)
    ).all()
    truncated = len(listings) > 5000
    listings = listings[:5000]
    listing_ids = [listing.id for listing in listings]
    leases = db.scalars(
        select(PropertyLease).where(
            PropertyLease.property_id.in_(listing_ids or [""]),
            PropertyLease.status == "active",
        )
    ).all()
    rent_income_statement = (
        select(PropertyRentPayment, PropertyLease)
        .join(PropertyLease, PropertyLease.id == PropertyRentPayment.lease_id)
        .where(
            PropertyLease.property_id.in_(listing_ids or [""]),
            PropertyRentPayment.status == "recorded",
            PropertyRentPayment.payment_kind == "manual_recorded",
        )
    )
    expense_statement = select(PropertyExpense).where(
        PropertyExpense.property_id.in_(listing_ids or [""]),
        PropertyExpense.status == "recorded",
    )
    if start_date:
        start = datetime.combine(start_date, time.min, tzinfo=timezone.utc)
        rent_income_statement = rent_income_statement.where(PropertyRentPayment.paid_at >= start)
        expense_statement = expense_statement.where(PropertyExpense.expense_date >= start_date)
    if end_date:
        end_exclusive = datetime.combine(
            end_date + timedelta(days=1), time.min, tzinfo=timezone.utc,
        )
        rent_income_statement = rent_income_statement.where(PropertyRentPayment.paid_at < end_exclusive)
        expense_statement = expense_statement.where(PropertyExpense.expense_date <= end_date)
    income_rows = db.execute(rent_income_statement).all()
    expense_rows = db.scalars(expense_statement).all()
    income_totals: dict[tuple[str, str], Decimal] = {}
    expense_totals: dict[tuple[str, str], Decimal] = {}
    for payment, lease in income_rows:
        key = (lease.property_id, payment.currency)
        income_totals[key] = income_totals.get(key, Decimal("0.00")) + Decimal(str(payment.amount))
    for expense in expense_rows:
        key = (expense.property_id, expense.currency)
        expense_totals[key] = expense_totals.get(key, Decimal("0.00")) + Decimal(str(expense.amount))
    contracted_rent: dict[tuple[str, str], Decimal] = {}
    active_lease_counts: dict[str, int] = {}
    currencies_by_listing: dict[str, set[str]] = {
        listing.id: {listing.currency} for listing in listings
    }
    for lease in leases:
        key = (lease.property_id, lease.currency)
        currencies_by_listing.setdefault(lease.property_id, set()).add(lease.currency)
        contracted_rent[key] = contracted_rent.get(key, Decimal("0.00")) + Decimal(str(lease.rent_amount)) * 12
        active_lease_counts[lease.property_id] = active_lease_counts.get(lease.property_id, 0) + 1
    for property_id, currency in (*income_totals.keys(), *expense_totals.keys()):
        currencies_by_listing.setdefault(property_id, set()).add(currency)
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow([
        "property_id", "property", "listing_type", "listing_status", "currency",
        "active_lease_count", "annualized_contract_rent",
        "recorded_rent_income_in_period", "recorded_expenses_in_period",
        "net_recorded_cash_flow_in_period",
    ])
    for listing in listings:
        for currency in sorted(currencies_by_listing[listing.id]):
            key = (listing.id, currency)
            income = income_totals.get(key, Decimal("0.00"))
            expenses = expense_totals.get(key, Decimal("0.00"))
            writer.writerow([
                _csv_safe_text(listing.id),
                _csv_safe_text(listing.title),
                _csv_safe_text(listing.listing_type),
                _csv_safe_text(listing.status),
                _csv_safe_text(currency),
                active_lease_counts.get(listing.id, 0),
                format(contracted_rent.get(key, Decimal("0.00")), ".2f"),
                format(income, ".2f"),
                format(expenses, ".2f"),
                format(income - expenses, ".2f"),
            ])
    return StreamingResponse(
        iter([output.getvalue().encode("utf-8-sig")]),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="landlord-portfolio.csv"',
            "X-Report-Truncated": str(truncated).lower(),
            "X-Report-Range": f"{start_date or 'all-time'}..{end_date or 'all-time'}",
        },
    )


@router.get("/reports/maintenance.csv")
def export_landlord_maintenance_report(
    request: Request,
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _validate_report_range(start_date, end_date)
    organization_id = _report_organization_id(request, user, db)
    statement = (
        select(PropertyMaintenanceRequest, PropertyListing)
        .join(PropertyListing, PropertyListing.id == PropertyMaintenanceRequest.property_id)
    )
    if organization_id:
        statement = statement.where(PropertyListing.organization_id == organization_id)
    else:
        statement = statement.where(PropertyListing.user_id == user.id)
    if start_date:
        statement = statement.where(
            PropertyMaintenanceRequest.created_at
            >= datetime.combine(start_date, time.min, tzinfo=timezone.utc)
        )
    if end_date:
        statement = statement.where(
            PropertyMaintenanceRequest.created_at
            < datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=timezone.utc)
        )
    rows = db.execute(
        statement.order_by(PropertyMaintenanceRequest.created_at, PropertyMaintenanceRequest.id)
        .limit(5001)
    ).all()
    truncated = len(rows) > 5000
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow([
        "request_id", "created_at", "property", "title", "category", "urgency",
        "status", "assigned_to_user_id", "recorded_cost", "property_currency",
        "completion_note", "cost_basis",
    ])
    for request_row, listing in rows[:5000]:
        writer.writerow([
            _csv_safe_text(request_row.id),
            request_row.created_at.isoformat() if request_row.created_at else "",
            _csv_safe_text(listing.title),
            _csv_safe_text(request_row.title),
            _csv_safe_text(request_row.category),
            _csv_safe_text(request_row.urgency),
            _csv_safe_text(request_row.status),
            _csv_safe_text(request_row.assigned_to_user_id or ""),
            format(Decimal(str(request_row.cost or 0)), ".2f"),
            _csv_safe_text(listing.currency),
            _csv_safe_text(request_row.completion_note),
            "owner-entered; not independently verified",
        ])
    return StreamingResponse(
        iter([output.getvalue().encode("utf-8-sig")]),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="maintenance-work-orders.csv"',
            "X-Report-Truncated": str(truncated).lower(),
            "X-Report-Notice": "Recorded maintenance costs are owner-entered and not independently verified.",
        },
    )


@router.post("/leases", status_code=201)
def create_property_lease(
    payload: LeaseCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    property_row = db.get(PropertyListing, payload.property_id)
    if property_row is None:
        raise NotFoundError("Property not found.", "LISTING_NOT_FOUND")
    _require_property_management(db, property_row, user)
    if payload.end_date <= payload.start_date:
        raise BadRequestError("Lease end date must be after its start date.", "INVALID_LEASE_DATES")
    lead = None
    if payload.lead_id:
        lead = db.get(PropertyLead, payload.lead_id)
        if lead is None:
            raise NotFoundError("Enquiry not found.", "LEAD_NOT_FOUND")
        if lead.listing_id != property_row.id:
            raise BadRequestError(
                "The enquiry must belong to the same property as the lease.",
                "LEASE_LEAD_PROPERTY_MISMATCH",
            )
        if lead.organization_id != property_row.organization_id:
            raise BadRequestError(
                "The enquiry and lease property must belong to the same workspace.",
                "LEASE_LEAD_SCOPE_MISMATCH",
            )
        if lead.organization_id:
            require_membership(db, lead.organization_id, user, roles=MUTATION_ROLES)
        elif lead.owner_id != user.id:
            raise ForbiddenError(
                "Only the property owner can convert this enquiry into a lease.",
                "NOT_PROPERTY_MANAGER",
            )
        if lead.stage == "lost":
            raise BadRequestError(
                "A lost enquiry cannot be converted into a lease.",
                "LEASE_LEAD_LOST",
            )
        if db.scalar(
            select(PropertyLease.id).where(PropertyLease.lead_id == lead.id)
        ):
            raise ConflictError(
                "This enquiry has already been converted into a lease.",
                "LEAD_ALREADY_CONVERTED",
            )
    organization_id = property_row.organization_id or active_organization_id(request, user)
    row = PropertyLease(
        property_id=property_row.id,
        organization_id=organization_id,
        landlord_user_id=user.id,
        lead_id=lead.id if lead else None,
        tenant_name=payload.tenant_name,
        tenant_email=payload.tenant_email,
        tenant_phone=payload.tenant_phone,
        start_date=payload.start_date,
        end_date=payload.end_date,
        rent_amount=payload.rent_amount,
        currency=payload.currency.upper(),
        rent_due_day=payload.rent_due_day,
        deposit_amount=payload.deposit_amount,
        notes=payload.notes,
    )
    db.add(row)
    if lead:
        lead.stage = "won"
        db.add(PropertyLeadActivity(
            lead_id=lead.id,
            organization_id=lead.organization_id,
            actor_user_id=user.id,
            activity_type="status_change",
            content=f"Lease {row.id} created from this enquiry.",
        ))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if lead and db.scalar(
            select(PropertyLease.id).where(PropertyLease.lead_id == lead.id)
        ):
            raise ConflictError(
                "This enquiry has already been converted into a lease.",
                "LEAD_ALREADY_CONVERTED",
            ) from exc
        raise
    db.refresh(row)
    return {"success": True, "lease": _lease_out(row)}


def _lease_out(row: PropertyLease) -> dict:
    return {
        "id": row.id,
        "property_id": row.property_id,
        "lead_id": row.lead_id,
        "tenant_name": row.tenant_name,
        "tenant_email": row.tenant_email,
        "tenant_phone": row.tenant_phone,
        "tenant_account_linked": row.tenant_user_id is not None,
        "status": row.status,
        "start_date": row.start_date.isoformat(),
        "end_date": row.end_date.isoformat(),
        "rent_amount": row.rent_amount,
        "currency": row.currency,
        "rent_due_day": row.rent_due_day,
        "deposit_amount": row.deposit_amount,
        "notes": row.notes,
    }


@router.get("/leases")
def list_property_leases(
    request: Request,
    status: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    organization_id = active_organization_id(request, user)
    stmt = select(PropertyLease).where(PropertyLease.landlord_user_id == user.id)
    if organization_id:
        require_membership(db, organization_id, user, roles={"owner", "admin", "manager", "member", "viewer"})
        stmt = select(PropertyLease).where(PropertyLease.organization_id == organization_id)
    if status:
        stmt = stmt.where(PropertyLease.status == status)
    rows = db.scalars(stmt.order_by(PropertyLease.end_date.asc()).limit(200)).all()
    return {"success": True, "leases": [_lease_out(row) for row in rows]}


@router.post("/leases/{lease_id}/tenant-invitation")
def create_tenant_lease_invitation(
    lease_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lease = db.get(PropertyLease, lease_id)
    if lease is None:
        raise NotFoundError("Lease not found.", "LEASE_NOT_FOUND")
    if lease.organization_id:
        require_membership(db, lease.organization_id, user, roles=MUTATION_ROLES)
    elif lease.landlord_user_id != user.id:
        raise ForbiddenError(
            "Only the landlord or authorized manager can invite a tenant.",
            "NOT_PROPERTY_MANAGER",
        )
    if lease.tenant_user_id:
        raise ConflictError(
            "This lease is already linked to a tenant account.",
            "LEASE_TENANT_ALREADY_LINKED",
        )

    token = secrets.token_urlsafe(32)
    lease.tenant_invitation_token_hash = hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()
    lease.tenant_invitation_expires_at = utcnow() + timedelta(days=7)
    db.commit()
    db.refresh(lease)
    return {
        "success": True,
        "token": token,
        "expires_at": lease.tenant_invitation_expires_at.isoformat(),
        "delivery": "manual",
    }


@router.delete("/leases/{lease_id}/tenant-account")
def unlink_tenant_lease_account(
    lease_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lease = db.get(PropertyLease, lease_id)
    if lease is None:
        raise NotFoundError("Lease not found.", "LEASE_NOT_FOUND")
    if lease.organization_id:
        require_membership(db, lease.organization_id, user, roles=MUTATION_ROLES)
    elif lease.landlord_user_id != user.id:
        raise ForbiddenError(
            "Only the landlord or authorized manager can unlink a tenant account.",
            "NOT_PROPERTY_MANAGER",
        )
    if lease.tenant_user_id is None:
        raise ConflictError(
            "This lease has no linked tenant account.",
            "LEASE_TENANT_NOT_LINKED",
        )

    lease.tenant_user_id = None
    lease.tenant_invitation_token_hash = None
    lease.tenant_invitation_expires_at = None
    db.add(PropertyLeaseHistory(
        lease_id=lease.id,
        actor_user_id=user.id,
        from_status=lease.status,
        to_status=lease.status,
        start_date=lease.start_date,
        end_date=lease.end_date,
        rent_amount=lease.rent_amount,
        note="Tenant account link revoked by an authorized property manager.",
    ))
    db.commit()
    return {"success": True, "lease_id": lease.id}


@router.post("/tenant/claim")
def claim_tenant_lease(
    payload: TenantLeaseClaim,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    token_hash = hashlib.sha256(payload.token.strip().encode("utf-8")).hexdigest()
    now = utcnow()
    lease = db.scalar(
        select(PropertyLease).where(
            PropertyLease.tenant_invitation_token_hash == token_hash,
            PropertyLease.tenant_invitation_expires_at > now,
            PropertyLease.tenant_user_id.is_(None),
            PropertyLease.landlord_user_id != user.id,
        )
    )
    if lease is None:
        raise BadRequestError(
            "Tenant invitation is invalid, expired or already used.",
            "TENANT_INVITATION_INVALID",
        )

    claimed = db.execute(
        update(PropertyLease)
        .where(
            PropertyLease.id == lease.id,
            PropertyLease.tenant_invitation_token_hash == token_hash,
            PropertyLease.tenant_invitation_expires_at > now,
            PropertyLease.tenant_user_id.is_(None),
            PropertyLease.landlord_user_id != user.id,
        )
        .values(
            tenant_user_id=user.id,
            tenant_invitation_token_hash=None,
            tenant_invitation_expires_at=None,
        )
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:
        db.rollback()
        raise BadRequestError(
            "Tenant invitation is invalid, expired or already used.",
            "TENANT_INVITATION_INVALID",
        )

    db.add(PropertyLeaseHistory(
        lease_id=lease.id,
        actor_user_id=user.id,
        from_status=lease.status,
        to_status=lease.status,
        start_date=lease.start_date,
        end_date=lease.end_date,
        rent_amount=lease.rent_amount,
        note="Tenant account linked through a one-time invitation.",
    ))
    db.commit()
    return {"success": True, "lease_id": lease.id}


@router.get("/tenant/portal")
def get_tenant_portal(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lease_rows = db.execute(
        select(PropertyLease, PropertyListing)
        .join(PropertyListing, PropertyListing.id == PropertyLease.property_id)
        .where(PropertyLease.tenant_user_id == user.id)
        .order_by(PropertyLease.end_date.desc())
        .limit(201)
    ).all()
    leases_truncated = len(lease_rows) > 200
    lease_rows = lease_rows[:200]
    lease_ids = [lease.id for lease, _ in lease_rows]
    schedules_by_lease: dict[str, list[dict]] = {lease_id: [] for lease_id in lease_ids}
    schedule_history_truncated = False
    if lease_ids:
        schedules = db.scalars(
            select(PropertyRentSchedule)
            .where(PropertyRentSchedule.lease_id.in_(lease_ids))
            .order_by(PropertyRentSchedule.due_date.desc())
            .limit(1001)
        ).all()
        schedule_history_truncated = len(schedules) > 1000
        for schedule in schedules[:1000]:
            schedules_by_lease[schedule.lease_id].append({
                "id": schedule.id,
                "period_start": schedule.period_start.isoformat(),
                "period_end": schedule.period_end.isoformat(),
                "due_date": schedule.due_date.isoformat(),
                "amount_due": schedule.amount_due,
                "amount_paid": schedule.amount_paid,
                "balance": max(0, round(schedule.amount_due - schedule.amount_paid, 2)),
                "currency": schedule.currency,
                "status": schedule.status,
            })

    return {
        "success": True,
        "history_truncated": leases_truncated or schedule_history_truncated,
        "leases": [
            {
                "id": lease.id,
                "property": {
                    "id": listing.id,
                    "title": listing.title,
                    "city": listing.city,
                    "media_urls": listing.media_urls or [],
                },
                "status": lease.status,
                "start_date": lease.start_date.isoformat(),
                "end_date": lease.end_date.isoformat(),
                "rent_amount": lease.rent_amount,
                "currency": lease.currency,
                "rent_due_day": lease.rent_due_day,
                "deposit_amount": lease.deposit_amount,
                "schedules": schedules_by_lease[lease.id],
            }
            for lease, listing in lease_rows
        ],
    }


@router.get("/leases/renewals")
def list_lease_renewals(
    request: Request,
    days: int = Query(default=90, ge=1, le=365),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    organization_id = active_organization_id(request, user)
    stmt = select(PropertyLease).where(
        PropertyLease.status == "active",
    )
    if organization_id:
        require_membership(
            db,
            organization_id,
            user,
            roles={"owner", "admin", "manager", "member", "viewer"},
        )
        stmt = stmt.where(PropertyLease.organization_id == organization_id)
    else:
        stmt = stmt.where(PropertyLease.landlord_user_id == user.id)

    now = utcnow().replace(tzinfo=None)
    horizon = now + timedelta(days=days)
    rows = db.scalars(
        stmt.where(
            PropertyLease.end_date >= now,
            PropertyLease.end_date <= horizon,
        ).order_by(PropertyLease.end_date.asc()).limit(500)
    ).all()

    renewals = []
    for row in rows:
        end_date = row.end_date.replace(tzinfo=None) if row.end_date.tzinfo else row.end_date
        remaining = (end_date - now).days
        urgency = "critical" if remaining <= 30 else "soon" if remaining <= 60 else "planned"
        renewals.append({
            **_lease_out(row),
            "days_remaining": max(remaining, 0),
            "urgency": urgency,
            "renewal_required": True,
        })
    return {
        "success": True,
        "window_days": days,
        "renewals": renewals,
        "count": len(renewals),
    }


@router.get("/renewal-offers")
def list_lease_renewal_offers_global(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    organization_id = active_organization_id(request, user)
    stmt = select(PropertyLeaseRenewalOffer).where(
        PropertyLeaseRenewalOffer.offered_by_user_id == user.id
    )
    if organization_id:
        require_membership(
            db,
            organization_id,
            user,
            roles={"owner", "admin", "manager", "member", "viewer"},
        )
        stmt = select(PropertyLeaseRenewalOffer).where(
            PropertyLeaseRenewalOffer.organization_id == organization_id
        )
    rows = db.scalars(
        stmt.order_by(PropertyLeaseRenewalOffer.created_at.desc()).limit(500)
    ).all()
    return {"success": True, "offers": [_renewal_offer_out(row) for row in rows]}


def _renewal_offer_out(row: PropertyLeaseRenewalOffer) -> dict:
    terms = dict(row.terms or {})
    for key in ("rent_amount", "deposit_amount"):
        if terms.get(key) is not None:
            terms[key] = Decimal(str(terms[key]))
    return {
        "id": row.id,
        "lease_id": row.lease_id,
        "property_id": row.property_id,
        "tenant_name": row.tenant_name,
        "status": row.status,
        "terms": terms,
        "response_note": row.response_note,
        "offered_at": row.offered_at.isoformat() if row.offered_at else None,
        "responded_at": row.responded_at.isoformat() if row.responded_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.post("/leases/{lease_id}/renewal-offers", status_code=201)
def create_lease_renewal_offer(
    lease_id: str,
    payload: LeaseRenewalOfferCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lease = db.get(PropertyLease, lease_id)
    if lease is None:
        raise NotFoundError("Lease not found.", "LEASE_NOT_FOUND")
    if lease.organization_id:
        require_membership(db, lease.organization_id, user, roles=MUTATION_ROLES)
    elif lease.landlord_user_id != user.id:
        raise ForbiddenError("Only the landlord or authorized manager can offer renewals.", "NOT_PROPERTY_MANAGER")
    if lease.status != "active":
        raise BadRequestError("Renewal offers require an active lease.", "LEASE_NOT_ACTIVE")
    previous_end = lease.end_date.replace(tzinfo=None) if lease.end_date.tzinfo else lease.end_date
    proposed_end = payload.end_date.replace(tzinfo=None) if payload.end_date.tzinfo else payload.end_date
    if proposed_end <= previous_end:
        raise BadRequestError("Renewal end date must extend the current lease.", "INVALID_RENEWAL_END_DATE")

    sent_offer = db.scalar(
        select(PropertyLeaseRenewalOffer).where(
            PropertyLeaseRenewalOffer.lease_id == lease.id,
            PropertyLeaseRenewalOffer.status == "sent",
        )
    )
    if sent_offer is not None:
        raise BadRequestError("A renewal offer is already awaiting a response.", "RENEWAL_OFFER_PENDING")

    terms = {
        "start_date": lease.end_date.isoformat(),
        "end_date": payload.end_date.isoformat(),
        "rent_amount": str(payload.rent_amount),
        "currency": payload.currency.upper(),
        "rent_due_day": payload.rent_due_day,
        "deposit_amount": str(payload.deposit_amount),
        "notes": payload.notes,
    }
    row = PropertyLeaseRenewalOffer(
        lease_id=lease.id,
        property_id=lease.property_id,
        organization_id=lease.organization_id,
        offered_by_user_id=user.id,
        tenant_name=lease.tenant_name,
        status="sent",
        terms=terms,
        offered_at=utcnow(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"success": True, "offer": _renewal_offer_out(row)}


@router.get("/leases/{lease_id}/renewal-offers")
def list_lease_renewal_offers(
    lease_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lease = db.get(PropertyLease, lease_id)
    if lease is None:
        raise NotFoundError("Lease not found.", "LEASE_NOT_FOUND")
    if lease.organization_id:
        require_membership(db, lease.organization_id, user, roles={"owner", "admin", "manager", "member", "viewer"})
    elif lease.landlord_user_id != user.id:
        raise ForbiddenError("Only the landlord or authorized manager can view renewal offers.", "NOT_PROPERTY_MANAGER")
    rows = db.scalars(
        select(PropertyLeaseRenewalOffer)
        .where(PropertyLeaseRenewalOffer.lease_id == lease.id)
        .order_by(PropertyLeaseRenewalOffer.created_at.desc())
        .limit(100)
    ).all()
    return {"success": True, "offers": [_renewal_offer_out(row) for row in rows]}


@router.patch("/leases/{lease_id}/renewal-offers/{offer_id}/respond")
def respond_to_lease_renewal_offer(
    lease_id: str,
    offer_id: str,
    payload: LeaseRenewalOfferResponse,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lease = db.get(PropertyLease, lease_id)
    if lease is None:
        raise NotFoundError("Lease not found.", "LEASE_NOT_FOUND")
    if lease.organization_id:
        require_membership(db, lease.organization_id, user, roles=MUTATION_ROLES)
    elif lease.landlord_user_id != user.id:
        raise ForbiddenError("Only the landlord or authorized manager can record a renewal response.", "NOT_PROPERTY_MANAGER")
    offer = db.get(PropertyLeaseRenewalOffer, offer_id)
    if offer is None or offer.lease_id != lease.id:
        raise NotFoundError("Renewal offer not found.", "RENEWAL_OFFER_NOT_FOUND")
    if offer.status != "sent":
        raise BadRequestError("This renewal offer has already received a response.", "RENEWAL_OFFER_ALREADY_RESPONDED")

    terms = dict(offer.terms or {})
    previous_end = lease.end_date
    previous_rent = lease.rent_amount
    offer.status = payload.status
    offer.response_note = payload.response_note
    offer.responded_at = utcnow()
    if payload.status == "accepted":
        try:
            end_date = datetime.fromisoformat(str(terms["end_date"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise BadRequestError("Renewal offer contains an invalid end date.", "INVALID_RENEWAL_TERMS") from exc
        lease.end_date = end_date
        lease.rent_amount = Decimal(str(terms["rent_amount"]))
        lease.currency = str(terms["currency"]).upper()
        lease.rent_due_day = int(terms["rent_due_day"])
        lease.deposit_amount = Decimal(str(terms["deposit_amount"]))
        lease.notes = str(terms["notes"] or "")
        db.flush()
        db.add(PropertyLeaseHistory(
            lease_id=lease.id,
            actor_user_id=user.id,
            from_status="active",
            to_status="active",
            start_date=lease.start_date,
            end_date=previous_end,
            rent_amount=previous_rent,
            note=f"Renewal offer accepted. Revised end date and terms applied. {payload.response_note}".strip(),
        ))
    db.commit()
    db.refresh(offer)
    db.refresh(lease)
    return {"success": True, "offer": _renewal_offer_out(offer), "lease": _lease_out(lease)}


@router.patch("/leases/{lease_id}")
def update_property_lease(
    lease_id: str,
    payload: LeaseUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(PropertyLease, lease_id)
    if row is None:
        raise NotFoundError("Lease not found.", "LEASE_NOT_FOUND")
    if row.organization_id:
        require_membership(db, row.organization_id, user, roles=MUTATION_ROLES)
    elif row.landlord_user_id != user.id:
        raise ForbiddenError("Only the landlord or authorized manager can update this lease.", "NOT_PROPERTY_MANAGER")
    changes = payload.model_dump(exclude_unset=True)
    end_date = changes.get("end_date", row.end_date)
    if end_date <= row.start_date:
        raise BadRequestError("Lease end date must be after its start date.", "INVALID_LEASE_DATES")
    from_status = row.status
    previous_start = row.start_date
    previous_end = row.end_date
    previous_rent = row.rent_amount
    for key, value in changes.items():
        if key == "amendment_note":
            continue
        setattr(row, key, value)
    db.flush()
    db.add(PropertyLeaseHistory(
        lease_id=row.id,
        actor_user_id=user.id,
        from_status=from_status,
        to_status=row.status,
        start_date=previous_start,
        end_date=previous_end,
        rent_amount=previous_rent,
        note=changes.get("amendment_note") or "Lease amended.",
    ))
    db.commit()
    db.refresh(row)
    return {"success": True, "lease": _lease_out(row)}


@router.post("/rent-schedules", status_code=201)
def create_rent_schedule(
    payload: RentScheduleCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lease = db.get(PropertyLease, payload.lease_id)
    if lease is None:
        raise NotFoundError("Lease not found.", "LEASE_NOT_FOUND")
    if lease.organization_id:
        require_membership(db, lease.organization_id, user, roles=MUTATION_ROLES)
    elif lease.landlord_user_id != user.id:
        raise ForbiddenError("Only the landlord or authorized manager can schedule rent.", "NOT_PROPERTY_MANAGER")
    if payload.period_end <= payload.period_start:
        raise BadRequestError("Rent period end must be after period start.", "INVALID_RENT_PERIOD")
    existing = db.scalar(
        select(PropertyRentSchedule.id).where(
            PropertyRentSchedule.lease_id == lease.id,
            PropertyRentSchedule.period_start == payload.period_start,
            PropertyRentSchedule.period_end == payload.period_end,
        )
    )
    if existing:
        raise BadRequestError("A rent schedule already exists for this period.", "RENT_SCHEDULE_EXISTS")
    row = PropertyRentSchedule(
        lease_id=lease.id,
        organization_id=lease.organization_id,
        landlord_user_id=lease.landlord_user_id,
        period_start=payload.period_start,
        period_end=payload.period_end,
        due_date=payload.due_date,
        amount_due=payload.amount_due,
        currency=payload.currency.upper(),
        notes=payload.notes,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"success": True, "schedule": _rent_schedule_out(row)}


def _rent_schedule_out(row: PropertyRentSchedule) -> dict:
    return {
        "id": row.id,
        "lease_id": row.lease_id,
        "period_start": row.period_start.isoformat(),
        "period_end": row.period_end.isoformat(),
        "due_date": row.due_date.isoformat(),
        "amount_due": row.amount_due,
        "amount_paid": row.amount_paid,
        "currency": row.currency,
        "status": row.status,
        "paid_at": row.paid_at.isoformat() if row.paid_at else None,
        "reference": row.reference,
        "notes": row.notes,
    }


@router.get("/rent-schedules")
def list_rent_schedules(
    request: Request,
    lease_id: str | None = None,
    status: str | None = None,
    overdue: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    organization_id = active_organization_id(request, user)
    stmt = select(PropertyRentSchedule).where(PropertyRentSchedule.landlord_user_id == user.id)
    if organization_id:
        require_membership(db, organization_id, user, roles={"owner", "admin", "manager", "member", "viewer"})
        stmt = select(PropertyRentSchedule).where(PropertyRentSchedule.organization_id == organization_id)
    if lease_id:
        stmt = stmt.where(PropertyRentSchedule.lease_id == lease_id)
    if status:
        stmt = stmt.where(PropertyRentSchedule.status == status)
    if overdue:
        stmt = stmt.where(
            PropertyRentSchedule.due_date < utcnow(),
            PropertyRentSchedule.status.in_(("due", "partial")),
        )
    rows = db.scalars(stmt.order_by(PropertyRentSchedule.due_date.asc()).limit(500)).all()
    return {"success": True, "schedules": [_rent_schedule_out(row) for row in rows]}


@router.patch("/rent-schedules/{schedule_id}")
def update_rent_schedule(
    schedule_id: str,
    payload: RentScheduleUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(PropertyRentSchedule, schedule_id)
    if row is None:
        raise NotFoundError("Rent schedule not found.", "RENT_SCHEDULE_NOT_FOUND")
    if row.organization_id:
        require_membership(db, row.organization_id, user, roles=MUTATION_ROLES)
    elif row.landlord_user_id != user.id:
        raise ForbiddenError("Only the landlord or authorized manager can update rent schedules.", "NOT_PROPERTY_MANAGER")
    changes = payload.model_dump(exclude_unset=True)
    if "amount_paid" in changes:
        amount_paid = changes["amount_paid"]
        if amount_paid is not None and amount_paid > row.amount_due:
            raise BadRequestError("Amount paid cannot exceed amount due.", "INVALID_RENT_PAYMENT_AMOUNT")
    for key, value in changes.items():
        setattr(row, key, value)
    if row.amount_paid > 0 and row.amount_paid < row.amount_due and row.status != "waived":
        row.status = "partial"
    elif row.amount_paid >= row.amount_due and row.status != "waived":
        row.status = "paid"
    db.commit()
    db.refresh(row)
    return {"success": True, "schedule": _rent_schedule_out(row)}


def _rent_payment_out(row: PropertyRentPayment) -> dict:
    return {
        "id": row.id,
        "schedule_id": row.schedule_id,
        "lease_id": row.lease_id,
        "organization_id": row.organization_id,
        "amount": row.amount,
        "currency": row.currency,
        "payment_kind": row.payment_kind,
        "status": row.status,
        "paid_at": row.paid_at.isoformat(),
        "reference": row.reference,
        "notes": row.notes,
        "original_payment_id": row.original_payment_id,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.post("/rent-payments", status_code=201)
def create_rent_payment(
    payload: RentPaymentCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    schedule = db.get(PropertyRentSchedule, payload.schedule_id)
    if schedule is None:
        raise NotFoundError("Rent schedule not found.", "RENT_SCHEDULE_NOT_FOUND")
    if schedule.organization_id:
        require_membership(db, schedule.organization_id, user, roles=MUTATION_ROLES)
    elif schedule.landlord_user_id != user.id:
        raise ForbiddenError("Only the landlord or authorized manager can record rent payments.", "NOT_PROPERTY_MANAGER")
    if schedule.currency != payload.currency.upper():
        raise BadRequestError("Payment currency must match the rent schedule.", "RENT_CURRENCY_MISMATCH")
    if payload.payment_kind == "external_confirmed":
        raise BadRequestError(
            "External confirmed payments require a verified payment-provider confirmation.",
            "EXTERNAL_PAYMENT_CONFIRMATION_REQUIRED",
        )
    allocated = sum(
        payment.amount
        for payment in db.scalars(
            select(PropertyRentPayment).where(
                PropertyRentPayment.schedule_id == schedule.id,
                PropertyRentPayment.status == "recorded",
            )
        ).all()
    )
    if allocated + payload.amount > schedule.amount_due:
        raise BadRequestError(
            "Payment allocation would exceed the rent balance.",
            "RENT_PAYMENT_ALLOCATION_EXCEEDS_BALANCE",
        )
    row = PropertyRentPayment(
        schedule_id=schedule.id,
        lease_id=schedule.lease_id,
        organization_id=schedule.organization_id,
        landlord_user_id=schedule.landlord_user_id,
        created_by_user_id=user.id,
        amount=payload.amount,
        currency=payload.currency.upper(),
        payment_kind="manual_recorded",
        status="recorded",
        paid_at=payload.paid_at,
        reference=payload.reference,
        notes=payload.notes,
    )
    db.add(row)
    db.flush()
    schedule.amount_paid = allocated + payload.amount
    if schedule.amount_paid >= schedule.amount_due:
        schedule.status = "paid"
    else:
        schedule.status = "partial"
    db.commit()
    db.refresh(row)
    return {"success": True, "payment": _rent_payment_out(row), "balance": schedule.amount_due - schedule.amount_paid}


@router.get("/rent-payments")
def list_rent_payments(
    request: Request,
    schedule_id: str | None = None,
    lease_id: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    organization_id = active_organization_id(request, user)
    stmt = select(PropertyRentPayment).where(PropertyRentPayment.landlord_user_id == user.id)
    if organization_id:
        require_membership(db, organization_id, user, roles={"owner", "admin", "manager", "member", "viewer"})
        stmt = select(PropertyRentPayment).where(PropertyRentPayment.organization_id == organization_id)
    if schedule_id:
        stmt = stmt.where(PropertyRentPayment.schedule_id == schedule_id)
    if lease_id:
        stmt = stmt.where(PropertyRentPayment.lease_id == lease_id)
    rows = db.scalars(stmt.order_by(PropertyRentPayment.paid_at.desc(), PropertyRentPayment.created_at.desc()).limit(500)).all()
    return {"success": True, "payments": [_rent_payment_out(row) for row in rows]}


@router.post("/rent-payments/{payment_id}/correction", status_code=201)
def correct_rent_payment(
    payment_id: str,
    payload: RentPaymentCorrection,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    original = db.get(PropertyRentPayment, payment_id)
    if original is None:
        raise NotFoundError("Rent payment not found.", "RENT_PAYMENT_NOT_FOUND")
    if original.original_payment_id is not None:
        raise BadRequestError("Correct the original payment rather than an adjustment record.", "RENT_PAYMENT_CORRECTION_CHAIN")
    if original.status == "corrected":
        raise BadRequestError("This payment is already corrected.", "RENT_PAYMENT_ALREADY_CORRECTED")
    if original.organization_id:
        require_membership(db, original.organization_id, user, roles=MUTATION_ROLES)
    elif original.landlord_user_id != user.id:
        raise ForbiddenError("Only the landlord or authorized manager can correct payments.", "NOT_PROPERTY_MANAGER")
    schedule = db.get(PropertyRentSchedule, original.schedule_id)
    if schedule is None:
        raise NotFoundError("Rent schedule not found.", "RENT_SCHEDULE_NOT_FOUND")
    corrected_amount = payload.amount if payload.amount is not None else original.amount
    other_allocations = sum(
        payment.amount
        for payment in db.scalars(
            select(PropertyRentPayment).where(
                PropertyRentPayment.schedule_id == schedule.id,
                PropertyRentPayment.status == "recorded",
                PropertyRentPayment.id != original.id,
            )
        ).all()
    )
    if corrected_amount + other_allocations > schedule.amount_due:
        raise BadRequestError("Corrected allocation would exceed the rent balance.", "RENT_PAYMENT_ALLOCATION_EXCEEDS_BALANCE")
    original.status = "corrected"
    adjustment = PropertyRentPayment(
        schedule_id=original.schedule_id,
        lease_id=original.lease_id,
        organization_id=original.organization_id,
        landlord_user_id=original.landlord_user_id,
        created_by_user_id=user.id,
        original_payment_id=original.id,
        amount=corrected_amount,
        currency=original.currency,
        payment_kind="manual_recorded",
        status="recorded",
        paid_at=payload.paid_at or original.paid_at,
        reference=payload.reference if payload.reference is not None else original.reference,
        notes=payload.notes,
    )
    db.add(adjustment)
    db.flush()
    schedule.amount_paid = corrected_amount + other_allocations
    schedule.status = "paid" if schedule.amount_paid >= schedule.amount_due else ("partial" if schedule.amount_paid > 0 else "due")
    db.commit()
    db.refresh(adjustment)
    return {
        "success": True,
        "payment": _rent_payment_out(adjustment),
        "balance": schedule.amount_due - schedule.amount_paid,
        "original_status": "corrected",
    }


def _tenant_out(row: PropertyTenant) -> dict:
    return {
        "id": row.id,
        "organization_id": row.organization_id,
        "property_id": row.property_id,
        "lease_id": row.lease_id,
        "name": row.name,
        "email": row.email,
        "phone": row.phone,
        "status": row.status,
        "notes": row.notes,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


@router.post("/tenants", status_code=201)
def create_property_tenant(
    payload: TenantCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    organization_id = active_organization_id(request, user)
    if payload.property_id:
        property_row = db.get(PropertyListing, payload.property_id)
        if property_row is None:
            raise NotFoundError("Property not found.", "LISTING_NOT_FOUND")
        _require_property_management(db, property_row, user)
        organization_id = property_row.organization_id or organization_id
    if payload.lease_id:
        lease = db.get(PropertyLease, payload.lease_id)
        if lease is None:
            raise NotFoundError("Lease not found.", "LEASE_NOT_FOUND")
        if lease.organization_id:
            require_membership(db, lease.organization_id, user, roles=MUTATION_ROLES)
            organization_id = lease.organization_id
        elif lease.landlord_user_id != user.id:
            raise ForbiddenError("Only the landlord or authorized manager can link tenants.", "NOT_PROPERTY_MANAGER")
        if payload.property_id and lease.property_id != payload.property_id:
            raise BadRequestError("Tenant property and lease property do not match.", "TENANT_LEASE_PROPERTY_MISMATCH")
    row = PropertyTenant(
        organization_id=organization_id,
        landlord_user_id=user.id,
        property_id=payload.property_id,
        lease_id=payload.lease_id,
        name=payload.name.strip(),
        email=payload.email.strip(),
        phone=payload.phone.strip(),
        notes=payload.notes.strip(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"success": True, "tenant": _tenant_out(row)}


@router.get("/tenants")
def list_property_tenants(
    request: Request,
    status: str | None = None,
    property_id: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    organization_id = active_organization_id(request, user)
    stmt = select(PropertyTenant).where(PropertyTenant.landlord_user_id == user.id)
    if organization_id:
        require_membership(db, organization_id, user, roles={"owner", "admin", "manager", "member", "viewer"})
        stmt = select(PropertyTenant).where(PropertyTenant.organization_id == organization_id)
    if status:
        stmt = stmt.where(PropertyTenant.status == status)
    if property_id:
        stmt = stmt.where(PropertyTenant.property_id == property_id)
    rows = db.scalars(stmt.order_by(PropertyTenant.updated_at.desc()).limit(500)).all()
    return {"success": True, "tenants": [_tenant_out(row) for row in rows]}


@router.patch("/tenants/{tenant_id}")
def update_property_tenant(
    tenant_id: str,
    payload: TenantUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(PropertyTenant, tenant_id)
    if row is None:
        raise NotFoundError("Tenant not found.", "TENANT_NOT_FOUND")
    if row.organization_id:
        require_membership(db, row.organization_id, user, roles=MUTATION_ROLES)
    elif row.landlord_user_id != user.id:
        raise ForbiddenError("Only the landlord or authorized manager can update tenants.", "NOT_PROPERTY_MANAGER")
    changes = payload.model_dump(exclude_unset=True)
    for key, value in changes.items():
        if value is not None:
            setattr(row, key, value.strip() if isinstance(value, str) and key in {"name", "email", "phone", "notes"} else value)
    db.commit()
    db.refresh(row)
    return {"success": True, "tenant": _tenant_out(row)}


@router.get("/leases/{lease_id}/history")
def list_lease_history(
    lease_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lease = db.get(PropertyLease, lease_id)
    if lease is None:
        raise NotFoundError("Lease not found.", "LEASE_NOT_FOUND")
    if lease.organization_id:
        require_membership(db, lease.organization_id, user, roles=ORGANIZATION_ROLES)
    elif lease.landlord_user_id != user.id:
        raise ForbiddenError("Only the landlord or authorized manager can view lease history.", "NOT_PROPERTY_MANAGER")
    rows = db.scalars(
        select(PropertyLeaseHistory)
        .where(PropertyLeaseHistory.lease_id == lease.id)
        .order_by(PropertyLeaseHistory.created_at, PropertyLeaseHistory.id)
    ).all()
    return {"success": True, "history": [{
        "id": row.id,
        "actor_user_id": row.actor_user_id,
        "from_status": row.from_status,
        "to_status": row.to_status,
        "start_date": row.start_date.isoformat() if row.start_date else None,
        "end_date": row.end_date.isoformat() if row.end_date else None,
        "rent_amount": row.rent_amount,
        "note": row.note,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    } for row in rows]}


@router.post("/inspections", status_code=201)
def create_property_inspection(
    payload: InspectionCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    property_row = db.get(PropertyListing, payload.property_id)
    if property_row is None:
        raise NotFoundError("Property not found.", "LISTING_NOT_FOUND")
    _require_property_management(db, property_row, user)
    lease = db.get(PropertyLease, payload.lease_id) if payload.lease_id else None
    if payload.lease_id and (lease is None or lease.property_id != property_row.id):
        raise BadRequestError("Inspection lease must belong to the selected property.", "INSPECTION_LEASE_MISMATCH")
    row = PropertyInspection(
        property_id=property_row.id,
        lease_id=lease.id if lease else None,
        organization_id=property_row.organization_id,
        inspector_user_id=user.id,
        inspection_date=payload.inspection_date,
        checklist=payload.checklist,
        findings=payload.findings.strip(),
        follow_up_notes=payload.follow_up_notes.strip(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"success": True, "inspection": _inspection_out(row)}


def _inspection_out(row: PropertyInspection) -> dict:
    return {
        "id": row.id,
        "property_id": row.property_id,
        "lease_id": row.lease_id,
        "organization_id": row.organization_id,
        "inspector_user_id": row.inspector_user_id,
        "inspection_date": row.inspection_date.isoformat(),
        "status": row.status,
        "checklist": row.checklist or [],
        "findings": row.findings,
        "follow_up_notes": row.follow_up_notes,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


@router.get("/inspections")
def list_property_inspections(
    request: Request,
    property_id: str | None = None,
    status: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    organization_id = active_organization_id(request, user)
    stmt = select(PropertyInspection).where(PropertyInspection.inspector_user_id == user.id)
    if organization_id:
        require_membership(db, organization_id, user, roles={"owner", "admin", "manager", "member", "viewer"})
        stmt = select(PropertyInspection).where(PropertyInspection.organization_id == organization_id)
    if property_id:
        stmt = stmt.where(PropertyInspection.property_id == property_id)
    if status:
        stmt = stmt.where(PropertyInspection.status == status)
    rows = db.scalars(stmt.order_by(PropertyInspection.inspection_date.desc()).limit(500)).all()
    return {"success": True, "inspections": [_inspection_out(row) for row in rows]}


@router.patch("/inspections/{inspection_id}")
def update_property_inspection(
    inspection_id: str,
    payload: InspectionUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(PropertyInspection, inspection_id)
    if row is None:
        raise NotFoundError("Inspection not found.", "INSPECTION_NOT_FOUND")
    if row.organization_id:
        require_membership(db, row.organization_id, user, roles=MUTATION_ROLES)
    elif row.inspector_user_id != user.id:
        raise ForbiddenError("Only the inspector or authorized manager can update inspections.", "NOT_INSPECTOR")
    for key, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(row, key, value.strip() if isinstance(value, str) and key in {"findings", "follow_up_notes"} else value)
    db.commit()
    db.refresh(row)
    return {"success": True, "inspection": _inspection_out(row)}


@router.post("/rent-records", status_code=201)
def create_property_rent_record(
    payload: RentRecordCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lease = db.get(PropertyLease, payload.lease_id)
    if lease is None:
        raise NotFoundError("Lease not found.", "LEASE_NOT_FOUND")
    if lease.organization_id:
        require_membership(db, lease.organization_id, user, roles=MUTATION_ROLES)
    elif lease.landlord_user_id != user.id:
        raise ForbiddenError("Only the landlord or authorized manager can record rent.", "NOT_PROPERTY_MANAGER")
    if payload.status == "paid" and payload.amount_received <= 0:
        raise BadRequestError("Paid rent records require a received amount.", "INVALID_RENT_PAYMENT")
    row = PropertyRentRecord(
        lease_id=lease.id,
        organization_id=lease.organization_id,
        landlord_user_id=lease.landlord_user_id,
        due_date=payload.due_date,
        amount_due=payload.amount_due,
        amount_received=payload.amount_received,
        status=payload.status,
        received_at=payload.received_at,
        reference=payload.reference,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"success": True, "rent_record": {
        "id": row.id, "lease_id": row.lease_id, "due_date": row.due_date.isoformat(),
        "amount_due": row.amount_due, "amount_received": row.amount_received,
        "status": row.status, "received_at": row.received_at.isoformat() if row.received_at else None,
        "reference": row.reference,
    }}


@router.get("/rent-records")
def list_property_rent_records(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    organization_id = active_organization_id(request, user)
    stmt = select(PropertyRentRecord).where(PropertyRentRecord.landlord_user_id == user.id)
    if organization_id:
        require_membership(db, organization_id, user, roles={"owner", "admin", "manager", "member", "viewer"})
        stmt = select(PropertyRentRecord).where(PropertyRentRecord.organization_id == organization_id)
    rows = db.scalars(stmt.order_by(PropertyRentRecord.due_date.asc()).limit(500)).all()
    return {"success": True, "rent_records": [{
        "id": row.id, "lease_id": row.lease_id, "due_date": row.due_date.isoformat(),
        "amount_due": row.amount_due, "amount_received": row.amount_received,
        "status": row.status, "received_at": row.received_at.isoformat() if row.received_at else None,
        "reference": row.reference,
    } for row in rows]}


@router.post("/maintenance", status_code=201)
def create_maintenance_request(
    payload: MaintenanceCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    property_row = db.get(PropertyListing, payload.property_id)
    if property_row is None:
        raise NotFoundError("Property not found.", "LISTING_NOT_FOUND")
    member = membership(db, property_row.organization_id, user.id) if property_row.organization_id else None
    can_manage = property_row.user_id == user.id or bool(
        member and member.role in MUTATION_ROLES
    )
    lease_id = None
    lease = None
    if payload.lease_id:
        lease = db.get(PropertyLease, payload.lease_id)
        if lease is None:
            raise NotFoundError("Lease not found.", "LEASE_NOT_FOUND")
        if lease.property_id != property_row.id:
            raise BadRequestError("Lease and property do not match.", "MAINTENANCE_LEASE_PROPERTY_MISMATCH")
        lease_id = lease.id
    if not can_manage and (lease is None or lease.tenant_user_id != user.id):
        raise ForbiddenError(
            "Only the property owner, an authorized manager, or the linked tenant can submit maintenance requests.",
            "NOT_MAINTENANCE_PARTICIPANT",
        )
    attachment_ids = _validate_verification_documents(db, payload.attachment_document_ids, user)
    organization_id = property_row.organization_id
    row = PropertyMaintenanceRequest(
        property_id=property_row.id,
        organization_id=organization_id,
        submitted_by_user_id=user.id,
        lease_id=lease_id,
        title=payload.title,
        description=payload.description,
        category=payload.category,
        urgency=payload.urgency,
        attachment_document_ids=attachment_ids,
    )
    db.add(row)
    db.flush()
    db.add(PropertyMaintenanceHistory(
        maintenance_id=row.id,
        actor_user_id=user.id,
        from_status=None,
        to_status="submitted",
        note="Maintenance request submitted.",
    ))
    db.commit()
    db.refresh(row)
    return {"success": True, "maintenance": _maintenance_out(row, db)}


def _maintenance_out(row: PropertyMaintenanceRequest, db: Session) -> dict:
    attachments = []
    for document_id in row.attachment_document_ids or []:
        document = db.get(Document, document_id)
        if document is not None and document.status == "ready":
            attachments.append({
                "id": document.id,
                "filename": document.filename,
                "mime_type": document.mime_type,
            })
    return {
        "id": row.id,
        "property_id": row.property_id,
        "lease_id": row.lease_id,
        "submitted_by_user_id": row.submitted_by_user_id,
        "assigned_to_user_id": row.assigned_to_user_id,
        "title": row.title,
        "description": row.description,
        "category": row.category,
        "urgency": row.urgency,
        "status": row.status,
        "cost": row.cost,
        "completion_note": row.completion_note,
        "attachment_document_ids": row.attachment_document_ids or [],
        "attachments": attachments,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def _require_maintenance_read_access(
    row: PropertyMaintenanceRequest,
    user: User,
    db: Session,
) -> None:
    if row.submitted_by_user_id == user.id:
        return
    if row.organization_id:
        member = membership(db, row.organization_id, user.id)
        if member and member.role in ORGANIZATION_ROLES:
            return
    property_row = db.get(PropertyListing, row.property_id)
    if property_row is not None and property_row.user_id == user.id:
        return
    lease = db.get(PropertyLease, row.lease_id) if row.lease_id else None
    if lease is not None and lease.tenant_user_id == user.id:
        return
    raise ForbiddenError(
        "You cannot view this maintenance record.",
        "NOT_MAINTENANCE_PARTICIPANT",
    )


@router.get("/maintenance")
def list_maintenance_requests(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    organization_id = active_organization_id(request, user)
    stmt = select(PropertyMaintenanceRequest).where(
        PropertyMaintenanceRequest.submitted_by_user_id == user.id
    )
    if organization_id:
        require_membership(db, organization_id, user, roles={"owner", "admin", "manager", "member", "viewer"})
        stmt = select(PropertyMaintenanceRequest).where(PropertyMaintenanceRequest.organization_id == organization_id)
    else:
        stmt = (
            select(PropertyMaintenanceRequest)
            .join(PropertyListing, PropertyListing.id == PropertyMaintenanceRequest.property_id)
            .where(or_(
                PropertyMaintenanceRequest.submitted_by_user_id == user.id,
                PropertyListing.user_id == user.id,
            ))
        )
    rows = db.scalars(stmt.order_by(PropertyMaintenanceRequest.created_at.desc()).limit(200)).all()
    return {"success": True, "maintenance": [_maintenance_out(row, db) for row in rows]}


@router.get("/maintenance/{maintenance_id}/evidence/{document_id}")
def download_maintenance_evidence(
    maintenance_id: str,
    document_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(PropertyMaintenanceRequest, maintenance_id)
    if row is None or document_id not in (row.attachment_document_ids or []):
        raise NotFoundError("Maintenance evidence not found.", "MAINTENANCE_EVIDENCE_NOT_FOUND")
    _require_maintenance_read_access(row, user, db)
    document = db.get(Document, document_id)
    if document is None or document.status != "ready":
        raise NotFoundError("Maintenance evidence is unavailable.", "MAINTENANCE_EVIDENCE_NOT_FOUND")
    path = get_settings().upload_dir / f"{document.id}{validate_upload(document.filename)}"
    if not path.is_file():
        raise NotFoundError("Maintenance evidence file not found.", "MAINTENANCE_EVIDENCE_FILE_NOT_FOUND")
    return FileResponse(
        path,
        media_type=document.mime_type,
        filename=document.filename,
        content_disposition_type="attachment",
    )


@router.get("/maintenance/{maintenance_id}/history")
def list_maintenance_history(
    maintenance_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(PropertyMaintenanceRequest, maintenance_id)
    if row is None:
        raise NotFoundError("Maintenance request not found.", "MAINTENANCE_NOT_FOUND")
    _require_maintenance_read_access(row, user, db)
    history = db.scalars(
        select(PropertyMaintenanceHistory)
        .where(PropertyMaintenanceHistory.maintenance_id == row.id)
        .order_by(PropertyMaintenanceHistory.created_at.asc(), PropertyMaintenanceHistory.id.asc())
    ).all()
    return {"success": True, "history": [{
        "id": event.id,
        "actor_user_id": event.actor_user_id,
        "from_status": event.from_status,
        "to_status": event.to_status,
        "note": event.note,
        "cost": event.cost,
        "created_at": event.created_at.isoformat() if event.created_at else None,
    } for event in history]}


@router.patch("/maintenance/{maintenance_id}")
def update_maintenance_request(
    maintenance_id: str,
    payload: MaintenanceUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(PropertyMaintenanceRequest, maintenance_id)
    if row is None:
        raise NotFoundError("Maintenance request not found.", "MAINTENANCE_NOT_FOUND")
    if row.organization_id:
        require_membership(db, row.organization_id, user, roles=MUTATION_ROLES)
    else:
        property_row = db.get(PropertyListing, row.property_id)
        if property_row is None or property_row.user_id != user.id:
            raise ForbiddenError("Only the property owner or authorized manager can update maintenance.", "NOT_PROPERTY_MANAGER")
    from_status = row.status
    changes = payload.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(row, key, value)
    db.flush()
    db.add(PropertyMaintenanceHistory(
        maintenance_id=row.id,
        actor_user_id=user.id,
        from_status=from_status,
        to_status=row.status,
        note=payload.completion_note or "Maintenance status updated.",
        cost=row.cost,
    ))
    db.commit()
    db.refresh(row)
    return {"success": True, "maintenance": _maintenance_out(row, db)}


@router.post("/listings/{listing_id}/reports", status_code=201)
def create_listing_report(
    listing_id: str,
    payload: ListingReportCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    listing = db.get(PropertyListing, listing_id)
    if listing is None:
        raise NotFoundError("Listing not found.", "LISTING_NOT_FOUND")
    if listing.status != "active" and listing.user_id != user.id:
        raise ForbiddenError("This listing cannot receive public reports.", "LISTING_NOT_PUBLIC")
    existing = db.scalar(
        select(PropertyListingReport.id).where(
            PropertyListingReport.listing_id == listing.id,
            PropertyListingReport.reporter_user_id == user.id,
            PropertyListingReport.status.in_(("submitted", "under_review")),
        )
    )
    if existing:
        raise BadRequestError(
            "You already have an open report for this listing.",
            "LISTING_REPORT_EXISTS",
        )
    row = PropertyListingReport(
        listing_id=listing.id,
        reporter_user_id=user.id,
        category=payload.category,
        description=payload.description.strip(),
        status="submitted",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"success": True, "report": _listing_report_out(row)}


def _listing_report_out(row: PropertyListingReport) -> dict:
    return {
        "id": row.id,
        "listing_id": row.listing_id,
        "category": row.category,
        "description": row.description,
        "status": row.status,
        "reviewer_user_id": row.reviewer_user_id,
        "resolution_note": row.resolution_note,
        "resolved_at": row.resolved_at.isoformat() if row.resolved_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.get("/listing-report-queue")
def listing_report_queue(
    status: Literal["submitted", "under_review"] | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not _is_platform_moderator(user):
        raise ForbiddenError("Listing report review is restricted.", "LISTING_REPORT_REVIEWER_REQUIRED")
    statuses = (status,) if status else ("submitted", "under_review")
    rows = db.scalars(
        select(PropertyListingReport)
        .where(PropertyListingReport.status.in_(statuses))
        .order_by(PropertyListingReport.created_at.asc())
        .limit(200)
    ).all()
    return {"success": True, "reports": [_listing_report_out(row) for row in rows]}


@router.patch("/listing-reports/{report_id}")
def resolve_listing_report(
    report_id: str,
    payload: ListingReportResolve,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not _is_platform_moderator(user):
        raise ForbiddenError("Listing report review is restricted.", "LISTING_REPORT_REVIEWER_REQUIRED")
    row = db.get(PropertyListingReport, report_id)
    if row is None:
        raise NotFoundError("Listing report not found.", "LISTING_REPORT_NOT_FOUND")
    row.status = payload.status
    row.reviewer_user_id = user.id
    row.resolution_note = payload.resolution_note.strip()
    row.resolved_at = utcnow() if payload.status in {"resolved", "dismissed", "action_required"} else None
    db.commit()
    db.refresh(row)
    return {"success": True, "report": _listing_report_out(row)}


@router.post("/documents", status_code=201)
def attach_property_document(
    payload: PropertyDocumentCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    document = db.get(Document, payload.document_id)
    if document is None or document.user_id != user.id or document.status != "ready":
        raise NotFoundError("Private document not found or not ready.", "PROPERTY_DOCUMENT_NOT_FOUND")
    listing = db.get(PropertyListing, payload.listing_id) if payload.listing_id else None
    if payload.listing_id and listing is None:
        raise NotFoundError("Listing not found.", "LISTING_NOT_FOUND")
    organization_id = active_organization_id(request, user)
    if listing and listing.organization_id:
        require_membership(db, listing.organization_id, user, roles=MUTATION_ROLES)
        organization_id = listing.organization_id
    elif listing and listing.user_id != user.id:
        raise ForbiddenError("Only the listing owner can attach a listing document.", "NOT_LISTING_OWNER")
    row = PropertyDocument(
        listing_id=listing.id if listing else None,
        organization_id=organization_id,
        owner_user_id=user.id,
        document_id=document.id,
        category=payload.category,
        expires_at=payload.expires_at,
        notes=payload.notes.strip(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"success": True, "document": _property_document_out(row, document)}


def _property_document_out(row: PropertyDocument, document: Document) -> dict:
    return {
        "id": row.id,
        "listing_id": row.listing_id,
        "organization_id": row.organization_id,
        "owner_user_id": row.owner_user_id,
        "document_id": row.document_id,
        "filename": document.filename,
        "mime_type": document.mime_type,
        "category": row.category,
        "status": row.status,
        "expires_at": row.expires_at.isoformat() if row.expires_at else None,
        "notes": row.notes,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.get("/documents")
def list_property_documents(
    request: Request,
    listing_id: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    organization_id = active_organization_id(request, user)
    if organization_id:
        require_membership(db, organization_id, user, roles=ORGANIZATION_ROLES)
        stmt = select(PropertyDocument).where(PropertyDocument.organization_id == organization_id)
    else:
        stmt = select(PropertyDocument).where(PropertyDocument.owner_user_id == user.id)
    if listing_id:
        stmt = stmt.where(PropertyDocument.listing_id == listing_id)
    rows = db.scalars(stmt.order_by(PropertyDocument.created_at.desc()).limit(200)).all()
    result = []
    for row in rows:
        document = db.get(Document, row.document_id)
        if document:
            result.append(_property_document_out(row, document))
    return {"success": True, "documents": result}


@router.patch("/documents/{property_document_id}")
def update_property_document(
    property_document_id: str,
    payload: PropertyDocumentUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(PropertyDocument, property_document_id)
    if row is None:
        raise NotFoundError("Property document not found.", "PROPERTY_DOCUMENT_NOT_FOUND")
    if row.organization_id:
        require_membership(db, row.organization_id, user, roles=MUTATION_ROLES)
    elif row.owner_user_id != user.id:
        raise ForbiddenError("Only the document owner or authorized manager can update it.", "NOT_DOCUMENT_OWNER")
    changes = payload.model_dump(exclude_unset=True)
    if "status" in changes and changes["status"] is not None:
        row.status = changes["status"]
    if "notes" in changes and changes["notes"] is not None:
        row.notes = changes["notes"].strip()
    if "expires_at" in changes:
        row.expires_at = changes["expires_at"]
    db.commit()
    db.refresh(row)
    document = db.get(Document, row.document_id)
    if document is None:
        raise NotFoundError("Private document not found.", "PROPERTY_DOCUMENT_NOT_FOUND")
    return {"success": True, "document": _property_document_out(row, document)}


@router.post("/conversations", status_code=201)
def create_property_conversation(
    payload: PropertyConversationCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.participant_user_id == user.id:
        raise BadRequestError("Choose another user as the conversation participant.", "INVALID_CONVERSATION_PARTICIPANT")
    listing = db.get(PropertyListing, payload.listing_id) if payload.listing_id else None
    if payload.listing_id and listing is None:
        raise NotFoundError("Listing not found.", "LISTING_NOT_FOUND")
    lead = db.get(PropertyLead, payload.lead_id) if payload.lead_id else None
    if payload.lead_id and lead is None:
        raise NotFoundError("Lead not found.", "LEAD_NOT_FOUND")
    organization_id = active_organization_id(request, user)
    if listing and listing.organization_id:
        organization_id = listing.organization_id
    elif lead and lead.organization_id:
        organization_id = lead.organization_id
    row = PropertyConversation(
        listing_id=listing.id if listing else None,
        lead_id=lead.id if lead else None,
        organization_id=organization_id,
        owner_user_id=user.id,
        participant_user_id=payload.participant_user_id,
        subject=payload.subject.strip(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"success": True, "conversation": _property_conversation_out(row)}


def _property_conversation_out(row: PropertyConversation) -> dict:
    return {
        "id": row.id,
        "listing_id": row.listing_id,
        "lead_id": row.lead_id,
        "organization_id": row.organization_id,
        "owner_user_id": row.owner_user_id,
        "participant_user_id": row.participant_user_id,
        "subject": row.subject,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


@router.get("/conversations")
def list_property_conversations(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(PropertyConversation).where(
            or_(
                PropertyConversation.owner_user_id == user.id,
                PropertyConversation.participant_user_id == user.id,
            )
        ).order_by(PropertyConversation.updated_at.desc()).limit(200)
    ).all()
    return {"success": True, "conversations": [_property_conversation_out(row) for row in rows]}


@router.post("/conversations/{conversation_id}/messages", status_code=201)
def send_property_message(
    conversation_id: str,
    payload: PropertyMessageCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversation = db.get(PropertyConversation, conversation_id)
    if conversation is None:
        raise NotFoundError("Conversation not found.", "PROPERTY_CONVERSATION_NOT_FOUND")
    if user.id not in {conversation.owner_user_id, conversation.participant_user_id}:
        raise ForbiddenError("Only conversation participants can send messages.", "NOT_CONVERSATION_PARTICIPANT")
    if len(set(payload.attachment_document_ids)) != len(payload.attachment_document_ids):
        raise BadRequestError("Attachment document IDs must be unique.", "DUPLICATE_MESSAGE_ATTACHMENT")
    if payload.attachment_document_ids:
        attachments = db.scalars(
            select(Document).where(Document.id.in_(payload.attachment_document_ids))
        ).all()
        if len(attachments) != len(payload.attachment_document_ids) or any(
            attachment.user_id != user.id or attachment.status != "ready"
            for attachment in attachments
        ):
            raise NotFoundError("One or more message attachments are unavailable.", "MESSAGE_ATTACHMENT_NOT_FOUND")
    row = PropertyConversationMessage(
        conversation_id=conversation.id,
        sender_user_id=user.id,
        content=payload.content.strip(),
        attachment_document_ids=payload.attachment_document_ids,
    )
    db.add(row)
    conversation.updated_at = utcnow()
    db.commit()
    db.refresh(row)
    return {"success": True, "message": _property_message_out(row)}


def _property_message_out(row: PropertyConversationMessage) -> dict:
    return {
        "id": row.id,
        "conversation_id": row.conversation_id,
        "sender_user_id": row.sender_user_id,
        "content": row.content,
        "attachment_document_ids": row.attachment_document_ids or [],
        "read_at": row.read_at.isoformat() if row.read_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.get("/conversations/{conversation_id}/messages")
def list_property_messages(
    conversation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversation = db.get(PropertyConversation, conversation_id)
    if conversation is None:
        raise NotFoundError("Conversation not found.", "PROPERTY_CONVERSATION_NOT_FOUND")
    if user.id not in {conversation.owner_user_id, conversation.participant_user_id}:
        raise ForbiddenError("Only conversation participants can read messages.", "NOT_CONVERSATION_PARTICIPANT")
    rows = db.scalars(
        select(PropertyConversationMessage)
        .where(PropertyConversationMessage.conversation_id == conversation.id)
        .order_by(PropertyConversationMessage.created_at.asc())
        .limit(500)
    ).all()
    now = utcnow()
    for row in rows:
        if row.sender_user_id != user.id and row.read_at is None:
            row.read_at = now
    db.commit()
    return {"success": True, "messages": [_property_message_out(row) for row in rows]}


@router.post("/ai/query")
def real_estate_ai_query(
    payload: RealEstateAIQuery,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    message = payload.message.strip()
    lower = message.lower()
    organization_id = active_organization_id(request, user)
    data_sources: list[str] = []

    listing_stmt = select(PropertyListing)
    if organization_id:
        require_membership(db, organization_id, user, roles=ORGANIZATION_ROLES)
        listing_stmt = listing_stmt.where(
            or_(
                PropertyListing.organization_id == organization_id,
                and_(PropertyListing.organization_id.is_(None), PropertyListing.status == "active"),
            )
        )
    else:
        listing_stmt = listing_stmt.where(
            or_(PropertyListing.status == "active", PropertyListing.user_id == user.id)
        )
    listing_rows = db.scalars(listing_stmt.order_by(PropertyListing.updated_at.desc()).limit(100)).all()
    data_sources.append("property_listings")

    for country_code in ("kenya", "nairobi", "mombasa", "kisumu", "nakuru"):
        if country_code in lower:
            city = "Nairobi" if country_code == "nairobi" else "Mombasa" if country_code == "mombasa" else "Kisumu" if country_code == "kisumu" else "Nakuru" if country_code == "nakuru" else ""
            if city:
                listing_rows = [row for row in listing_rows if row.city.lower() == city.lower()]

    bedrooms_match = __import__("re").search(r"\b([1-9][0-9]*)[- ]?bed(?:room)?s?\b", lower)
    if bedrooms_match:
        required_bedrooms = int(bedrooms_match.group(1))
        listing_rows = [row for row in listing_rows if row.bedrooms is not None and row.bedrooms >= required_bedrooms]
    elif "studio" in lower or "bedsitter" in lower:
        listing_rows = [row for row in listing_rows if row.bedrooms == 0]

    intent = "sale"
    if any(word in lower for word in ("rent", "rental", "lease")):
        intent = "rent"
    listing_rows = [row for row in listing_rows if row.listing_type in {intent, "lease"}] if intent == "rent" else [row for row in listing_rows if row.listing_type == "sale"]

    if any(word in lower for word in ("listing", "property", "house", "apartment", "land")):
        matches = listing_rows[:10]
        answer = (
            f"I found {len(listing_rows)} currently accessible listing record(s)"
            + (" matching the stated intent." if listing_rows else " matching the stated intent.")
        )
        if matches:
            answer += " The closest records are: " + "; ".join(
                f"{row.title} in {row.city or 'location not provided'}"
                for row in matches
            ) + "."
    else:
        matches = []
        answer = "I could identify the real-estate record category, but the request did not specify a supported property question."

    if organization_id:
        lead_rows = db.scalars(
            select(PropertyLead).where(PropertyLead.organization_id == organization_id).limit(100)
        ).all()
        viewing_rows = db.scalars(
            select(PropertyViewing).where(PropertyViewing.organization_id == organization_id).limit(100)
        ).all()
    else:
        lead_rows = db.scalars(select(PropertyLead).where(PropertyLead.owner_id == user.id).limit(100)).all()
        viewing_rows = db.scalars(
            select(PropertyViewing).where(
                or_(PropertyViewing.owner_id == user.id, PropertyViewing.requested_by_user_id == user.id)
            ).limit(100)
        ).all()

    if any(word in lower for word in ("lead", "enquir", "follow-up", "crm")):
        data_sources.append("property_leads")
        answer = f"You have {len(lead_rows)} accessible lead or enquiry record(s)."
        if lead_rows:
            answer += " Stages represented: " + ", ".join(sorted({row.stage for row in lead_rows})) + "."
    if any(word in lower for word in ("viewing", "appointment", "visit")):
        data_sources.append("property_viewings")
        answer = f"You have {len(viewing_rows)} accessible viewing or appointment record(s)."
        if viewing_rows:
            answer += " Statuses represented: " + ", ".join(sorted({row.status for row in viewing_rows})) + "."

    if "maintenance" in lower:
        if organization_id:
            maintenance_rows = db.scalars(
                select(PropertyMaintenanceRequest).where(PropertyMaintenanceRequest.organization_id == organization_id).limit(100)
            ).all()
        else:
            maintenance_rows = db.scalars(
                select(PropertyMaintenanceRequest).where(
                    or_(
                        PropertyMaintenanceRequest.submitted_by_user_id == user.id,
                        PropertyMaintenanceRequest.assigned_to_user_id == user.id,
                    )
                ).limit(100)
            ).all()
        data_sources.append("property_maintenance_requests")
        open_rows = [row for row in maintenance_rows if row.status not in {"completed", "closed", "cancelled"}]
        answer = f"There are {len(open_rows)} open maintenance request(s) and {len(maintenance_rows)} total accessible request(s)."

    return {
        "success": True,
        "answer": answer,
        "data_sources": sorted(set(data_sources)),
        "confidence": "deterministic_database_summary",
        "disclaimer": "This response summarizes actual application records and does not infer market statistics or legal conclusions.",
    }


@router.get("/compare")
def compare_listings(
    listing_ids: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    requested_ids = [value.strip() for value in listing_ids.split(",") if value.strip()]
    if len(requested_ids) < 2 or len(requested_ids) > 5 or len(set(requested_ids)) != len(requested_ids):
        raise BadRequestError(
            "Compare between two and five distinct listings.",
            "INVALID_COMPARISON_SET",
        )
    rows = db.scalars(
        select(PropertyListing).where(PropertyListing.id.in_(requested_ids))
    ).all()
    by_id = {row.id: row for row in rows}
    if len(by_id) != len(requested_ids):
        raise NotFoundError("One or more listings are unavailable.", "LISTING_NOT_FOUND")

    result = []
    for listing_id in requested_ids:
        row = by_id[listing_id]
        member = membership(db, row.organization_id, user.id) if row.organization_id else None
        is_private = row.user_id == user.id or bool(member) or _is_platform_moderator(user)
        if row.status != "active" and not is_private:
            raise NotFoundError("One or more listings are unavailable.", "LISTING_NOT_FOUND")
        result.append(_listing_out(row, include_private=is_private))
    return {"success": True, "listings": result}


@router.get("/recently-viewed")
def list_recently_viewed_properties(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(PropertyRecentlyViewed)
        .where(PropertyRecentlyViewed.user_id == user.id)
        .order_by(PropertyRecentlyViewed.viewed_at.desc())
        .limit(50)
    ).all()
    listings = []
    for row in rows:
        listing = row.listing
        if listing is None:
            continue
        member = membership(db, listing.organization_id, user.id) if listing.organization_id else None
        include_private = listing.user_id == user.id or bool(member) or _is_platform_moderator(user)
        if listing.status != "active" and not include_private:
            continue
        listings.append({
            "listing": _listing_out(listing, include_private=include_private),
            "viewed_at": row.viewed_at.isoformat() if row.viewed_at else None,
        })
    return {"success": True, "recently_viewed": listings}


@router.get("/saved-properties")
def list_saved_properties(user: User = Depends(get_current_user),
                          db: Session = Depends(get_db)):
    rows = db.scalars(
        select(PropertySavedListing)
        .where(PropertySavedListing.user_id == user.id)
        .order_by(PropertySavedListing.updated_at.desc())
        .limit(200)
    ).all()
    return {"success": True, "saved_properties": [
        _saved_property_out(
            row,
            include_private=(
                row.listing.user_id == user.id
                or bool(row.listing.organization_id and membership(
                    db, row.listing.organization_id, user.id
                ))
                or _is_platform_moderator(user)
            ),
        )
        for row in rows
    ]}


@router.post("/saved-properties", status_code=201)
def save_property(payload: SavedPropertyCreate,
                  user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    listing = db.get(PropertyListing, payload.listing_id)
    if listing is None:
        raise NotFoundError("Listing not found.", "LISTING_NOT_FOUND")
    member = membership(db, listing.organization_id, user.id) if listing.organization_id else None
    if listing.status != "active" and listing.user_id != user.id and member is None:
        raise NotFoundError("Listing not found.", "LISTING_NOT_FOUND")
    collection = payload.collection.strip()
    if not collection:
        raise BadRequestError("Collection name cannot be empty.", "INVALID_COLLECTION")
    existing = db.scalar(
        select(PropertySavedListing).where(
            PropertySavedListing.user_id == user.id,
            PropertySavedListing.listing_id == listing.id,
        )
    )
    if existing:
        raise BadRequestError("This property is already saved.", "PROPERTY_ALREADY_SAVED")
    row = PropertySavedListing(
        user_id=user.id,
        listing_id=listing.id,
        collection=collection,
        note=payload.note.strip(),
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise BadRequestError("This property is already saved.", "PROPERTY_ALREADY_SAVED")
    db.refresh(row)
    return {"success": True, "saved_property": _saved_property_out(
        row,
        include_private=(
            listing.user_id == user.id
            or bool(member)
            or _is_platform_moderator(user)
        ),
    )}


@router.patch("/saved-properties/{listing_id}")
def update_saved_property(listing_id: str,
                          payload: SavedPropertyUpdate,
                          user: User = Depends(get_current_user),
                          db: Session = Depends(get_db)):
    row = db.scalar(
        select(PropertySavedListing).where(
            PropertySavedListing.user_id == user.id,
            PropertySavedListing.listing_id == listing_id,
        )
    )
    if row is None:
        raise NotFoundError("Saved property not found.", "SAVED_PROPERTY_NOT_FOUND")
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise BadRequestError("Provide a collection or note to update.", "EMPTY_SAVED_PROPERTY_UPDATE")
    if "collection" in updates:
        value = updates["collection"]
        if value is None or not value.strip():
            raise BadRequestError("Collection name cannot be empty.", "INVALID_COLLECTION")
        row.collection = value.strip()
    if "note" in updates:
        row.note = (updates["note"] or "").strip()
    db.commit()
    db.refresh(row)
    member = membership(db, row.listing.organization_id, user.id) if row.listing.organization_id else None
    return {"success": True, "saved_property": _saved_property_out(
        row,
        include_private=(
            row.listing.user_id == user.id or bool(member) or _is_platform_moderator(user)
        ),
    )}


@router.delete("/saved-properties/{listing_id}")
def remove_saved_property(listing_id: str,
                          user: User = Depends(get_current_user),
                          db: Session = Depends(get_db)):
    row = db.scalar(
        select(PropertySavedListing).where(
            PropertySavedListing.user_id == user.id,
            PropertySavedListing.listing_id == listing_id,
        )
    )
    if row is None:
        raise NotFoundError("Saved property not found.", "SAVED_PROPERTY_NOT_FOUND")
    db.delete(row)
    db.commit()
    return {"success": True, "removed_listing_id": listing_id}


@router.patch("/listings/{listing_id}")
def update_listing(listing_id: str, payload: ListingUpdate,
                   user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    row = db.get(PropertyListing, listing_id)
    if row is None:
        raise NotFoundError("Listing not found.", "LISTING_NOT_FOUND")
    if row.organization_id:
        require_membership(db, row.organization_id, user, roles=MUTATION_ROLES)
    elif row.user_id != user.id:
        raise ForbiddenError("Only the listing owner can update it.", "NOT_LISTING_OWNER")
    updates = payload.model_dump(exclude_unset=True)
    if row.organization_id and (
        "jalora_transaction_authorized" in updates or "source_url" in updates
    ):
        require_membership(db, row.organization_id, user, roles=MANAGEMENT_ROLES)
    if row.status == "active":
        authorized = updates.get(
            "jalora_transaction_authorized", row.jalora_transaction_authorized
        )
        approved_url = updates.get("source_url", row.source_url)
        if not authorized and not approved_url:
            raise BadRequestError(
                "An active listing must keep Jalora authorization enabled or have an owner's approved HTTPS listing URL.",
                "LISTING_TRANSACTION_ROUTE_REQUIRED",
            )
    assigned_agent_id = payload.assigned_agent_user_id
    if row.organization_id and assigned_agent_id:
        if membership(db, row.organization_id, assigned_agent_id) is None:
            raise ForbiddenError("The assigned agent must be an organization member.", "AGENT_NOT_ORGANIZATION_MEMBER")
    for key, value in updates.items():
        setattr(row, key, value.upper() if key in {"country", "currency"} and value else value)
    db.commit()
    db.refresh(row)
    return {"success": True, "listing": _listing_out(row)}


@router.delete("/listings/{listing_id}")
def delete_listing(listing_id: str, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    row = db.get(PropertyListing, listing_id)
    if row is None:
        raise NotFoundError("Listing not found.", "LISTING_NOT_FOUND")
    if row.organization_id:
        require_membership(db, row.organization_id, user, roles=MUTATION_ROLES)
    elif row.user_id != user.id:
        raise ForbiddenError("Only the listing owner can delete it.", "NOT_LISTING_OWNER")
    if db.scalar(
        select(PropertyListingHistory.id)
        .where(PropertyListingHistory.listing_id == row.id)
        .limit(1)
    ):
        raise BadRequestError(
            "Listings with lifecycle history must be archived instead of deleted.",
            "LISTING_HISTORY_RETAINED",
        )
    db.delete(row)
    db.commit()
    return {"success": True, "deleted": listing_id}


@router.post("/leads", status_code=201)
def create_lead(payload: LeadCreate, request: Request,
                user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    owner_id = user.id
    organization_id = payload.organization_id or active_organization_id(request, user)
    public_enquiry = False
    if payload.listing_id:
        listing = db.get(PropertyListing, payload.listing_id)
        if listing is None:
            raise NotFoundError("Listing not found.", "LISTING_NOT_FOUND")
        listing_member = (
            membership(db, listing.organization_id, user.id)
            if listing.organization_id
            else None
        )
        public_enquiry = (
            listing.status == "active"
            and listing.user_id != user.id
            and listing_member is None
        )
        if public_enquiry and not listing.jalora_transaction_authorized:
            raise ForbiddenError(
                "The owner has not authorized Jalora to record enquiries for this listing. Use the owner's approved external listing link.",
                "JALORA_TRANSACTION_NOT_AUTHORIZED",
            )
        if listing.status != "active" and listing.user_id != user.id and listing_member is None:
            raise ForbiddenError("This listing is not publicly available.", "LISTING_NOT_PUBLIC")
        owner_id = listing.user_id
        organization_id = listing.organization_id
    if public_enquiry and not payload.email.strip() and not payload.phone.strip():
        raise BadRequestError(
            "Provide an email address or phone number so the listing owner can respond.",
            "ENQUIRY_CONTACT_REQUIRED",
        )
    if organization_id and not public_enquiry:
        require_membership(db, organization_id, user, roles=MUTATION_ROLES)
    row = PropertyLead(
        owner_id=owner_id,
        organization_id=organization_id,
        listing_id=payload.listing_id,
        created_by_user_id=user.id,
        name=payload.name,
        email=payload.email,
        phone=payload.phone,
        notes=payload.notes,
        source=payload.source,
        assigned_agent_user_id=payload.assigned_agent_user_id,
        follow_up_at=payload.follow_up_at,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"success": True, "lead": {
        "id": row.id, "listing_id": row.listing_id, "name": row.name,
        "email": row.email, "phone": row.phone, "stage": row.stage, "notes": row.notes,
        "source": row.source,
        "assigned_agent_user_id": row.assigned_agent_user_id,
        "follow_up_at": row.follow_up_at.isoformat() if row.follow_up_at else None,
        "lost_reason": row.lost_reason,
    }}


@router.get("/leads")
def list_leads(request: Request, stage: str | None = None, user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    stmt = select(PropertyLead).where(PropertyLead.owner_id == user.id)
    organization_id = active_organization_id(request, user)
    if organization_id:
        require_membership(db, organization_id, user, roles={"owner","admin","manager","member","viewer"})
        stmt = select(PropertyLead).where(PropertyLead.organization_id == organization_id)
    if stage:
        stmt = stmt.where(PropertyLead.stage == stage)
    rows = db.scalars(stmt.order_by(PropertyLead.updated_at.desc()).limit(200)).all()
    return {"success": True, "leads": [{
        "id": row.id, "listing_id": row.listing_id, "name": row.name,
        "email": row.email, "phone": row.phone, "stage": row.stage, "notes": row.notes,
        "source": row.source,
        "assigned_agent_user_id": row.assigned_agent_user_id,
        "follow_up_at": row.follow_up_at.isoformat() if row.follow_up_at else None,
        "lost_reason": row.lost_reason,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    } for row in rows]}


@router.patch("/leads/{lead_id}")
def update_lead(lead_id: str, payload: LeadUpdate,
                user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    row = db.get(PropertyLead, lead_id)
    if row is None:
        raise NotFoundError("Lead not found.", "LEAD_NOT_FOUND")
    if row.organization_id:
        require_membership(db, row.organization_id, user, roles=MUTATION_ROLES)
    elif row.owner_id != user.id:
        raise ForbiddenError("Only the listing owner can update this lead.", "NOT_LEAD_OWNER")
    for key, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(row, key, value)
    db.commit()
    db.refresh(row)
    return {"success": True, "lead": {
        "id": row.id, "listing_id": row.listing_id, "name": row.name,
        "stage": row.stage, "notes": row.notes,
        "source": row.source,
        "assigned_agent_user_id": row.assigned_agent_user_id,
        "follow_up_at": row.follow_up_at.isoformat() if row.follow_up_at else None,
        "lost_reason": row.lost_reason,
    }}


@router.post("/leads/{lead_id}/activities", status_code=201)
def add_lead_activity(
    lead_id: str,
    payload: LeadActivityCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(PropertyLead, lead_id)
    if row is None:
        raise NotFoundError("Lead not found.", "LEAD_NOT_FOUND")
    if row.organization_id:
        require_membership(db, row.organization_id, user, roles=MUTATION_ROLES)
    elif row.owner_id != user.id:
        raise ForbiddenError("Only the listing owner can update this lead.", "NOT_LEAD_OWNER")
    activity = PropertyLeadActivity(
        lead_id=row.id,
        organization_id=row.organization_id,
        actor_user_id=user.id,
        activity_type=payload.activity_type,
        content=payload.content.strip(),
    )
    db.add(activity)
    db.commit()
    db.refresh(activity)
    return {"success": True, "activity": {
        "id": activity.id,
        "lead_id": activity.lead_id,
        "activity_type": activity.activity_type,
        "content": activity.content,
        "actor_user_id": activity.actor_user_id,
        "created_at": activity.created_at.isoformat() if activity.created_at else None,
    }}


@router.get("/leads/{lead_id}/activities")
def list_lead_activities(
    lead_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lead = db.get(PropertyLead, lead_id)
    if lead is None:
        raise NotFoundError("Lead not found.", "LEAD_NOT_FOUND")
    if lead.organization_id:
        require_membership(db, lead.organization_id, user, roles=ORGANIZATION_ROLES)
    elif lead.owner_id != user.id:
        raise ForbiddenError("Only the listing owner can view this lead.", "NOT_LEAD_OWNER")
    rows = db.scalars(
        select(PropertyLeadActivity)
        .where(PropertyLeadActivity.lead_id == lead.id)
        .order_by(PropertyLeadActivity.created_at.desc())
        .limit(200)
    ).all()
    return {"success": True, "activities": [{
        "id": row.id,
        "activity_type": row.activity_type,
        "content": row.content,
        "actor_user_id": row.actor_user_id,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    } for row in rows]}


@router.get("/crm/dashboard")
def crm_dashboard(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    organization_id = active_organization_id(request, user)
    if organization_id:
        require_membership(db, organization_id, user, roles={"owner", "admin", "manager", "member", "viewer"})
        stmt = select(PropertyLead).where(PropertyLead.organization_id == organization_id)
        viewing_stmt = select(PropertyViewing).where(PropertyViewing.organization_id == organization_id)
    else:
        stmt = select(PropertyLead).where(PropertyLead.owner_id == user.id)
        viewing_stmt = select(PropertyViewing).where(
            or_(PropertyViewing.owner_id == user.id, PropertyViewing.requested_by_user_id == user.id)
        )
    leads = db.scalars(stmt).all()
    viewings = db.scalars(viewing_stmt).all()
    now = datetime.now(viewings[0].scheduled_at.tzinfo if viewings and viewings[0].scheduled_at.tzinfo else None)
    stages: dict[str, int] = {}
    sources: dict[str, int] = {}
    for lead in leads:
        stages[lead.stage] = stages.get(lead.stage, 0) + 1
        sources[lead.source] = sources.get(lead.source, 0) + 1
    overdue = sum(
        lead.follow_up_at is not None
        and lead.follow_up_at < now
        and lead.stage not in {"won", "lost"}
        for lead in leads
    )
    upcoming = sum(
        viewing.scheduled_at is not None
        and viewing.scheduled_at >= now
        and viewing.status in {"requested", "confirmed"}
        for viewing in viewings
    )
    conversion = (stages.get("won", 0) / len(leads) * 100) if leads else 0
    return {"success": True, "summary": {
        "total_leads": len(leads),
        "by_stage": stages,
        "by_source": sources,
        "overdue_follow_ups": overdue,
        "upcoming_viewings": upcoming,
        "conversion_rate_percent": round(conversion, 2),
    }}


@router.get("/market-intelligence")
def real_estate_market_intelligence(
    request: Request,
    country: str | None = Query(default=None, min_length=2, max_length=2),
    city: str | None = Query(default=None, max_length=128),
    listing_type: Literal["sale", "rent", "lease"] | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(PropertyListing).where(PropertyListing.status == "active")
    organization_id = active_organization_id(request, user)
    if organization_id:
        require_membership(db, organization_id, user, roles=ORGANIZATION_ROLES)
    if country:
        stmt = stmt.where(PropertyListing.country == country.upper())
    if city:
        stmt = stmt.where(PropertyListing.city.ilike(f"%{city.strip()}%"))
    if listing_type:
        stmt = stmt.where(PropertyListing.listing_type == listing_type)
    rows = db.scalars(stmt.limit(10000)).all()
    prices = [row.price for row in rows if row.price is not None and row.price >= 0]
    by_property_type: dict[str, int] = {}
    by_listing_type: dict[str, int] = {}
    for row in rows:
        by_property_type[row.property_type] = by_property_type.get(row.property_type, 0) + 1
        by_listing_type[row.listing_type] = by_listing_type.get(row.listing_type, 0) + 1
    average = sum(prices) / len(prices) if prices else None
    return {
        "success": True,
        "market": {
            "source": "active Jalora listing records",
            "scope": {
                "country": country.upper() if country else None,
                "city": city or None,
                "listing_type": listing_type,
            },
            "observation": "asking_prices_not_completed_transactions",
            "sample_size": len(rows),
            "priced_sample_size": len(prices),
            "average_asking_price": round(average, 2) if average is not None else None,
            "minimum_asking_price": min(prices) if prices else None,
            "maximum_asking_price": max(prices) if prices else None,
            "by_property_type": by_property_type,
            "by_listing_type": by_listing_type,
            "limitations": [
                "Values are asking prices, not verified completed transaction prices.",
                "Coverage depends on listings currently accessible to the user.",
                "No market trend or time-on-market data is inferred.",
            ],
        },
    }


@router.post("/calculators/mortgage")
def mortgage_estimate(payload: MortgageEstimate):
    principal = float(payload.principal)
    monthly_rate = payload.annual_interest_rate / 100 / 12
    months = payload.years * 12
    if monthly_rate == 0:
        monthly_payment = principal / months
    else:
        monthly_payment = principal * (
            monthly_rate * (1 + monthly_rate) ** months
            / ((1 + monthly_rate) ** months - 1)
        )
    total_paid = monthly_payment * months
    return {
        "success": True,
        "estimate": {
            "monthly_payment": round(monthly_payment, 2),
            "total_paid": round(total_paid, 2),
            "total_interest": round(total_paid - principal, 2),
            "formula": "P * r(1+r)^n / ((1+r)^n - 1)",
            "assumptions": [
                "Fixed nominal annual rate.",
                "Monthly payments.",
                "No fees, insurance, taxes or balloon payment.",
            ],
            "disclaimer": "Estimate only; not a loan offer or financial advice.",
        },
    }


@router.post("/calculators/yield")
def rental_yield_estimate(payload: YieldEstimate):
    gross_yield = (payload.annual_rent / payload.purchase_price) * 100
    net_income = payload.annual_rent - payload.annual_expenses
    net_yield = (net_income / payload.purchase_price) * 100
    return {
        "success": True,
        "estimate": {
            "gross_yield_percent": round(gross_yield, 2),
            "net_yield_percent": round(net_yield, 2),
            "annual_net_income": round(net_income, 2),
            "formulas": {
                "gross_yield": "(annual rent / purchase price) * 100",
                "net_yield": "((annual rent - annual expenses) / purchase price) * 100",
            },
            "limitations": [
                "Does not include vacancy, tax, financing, purchase costs or appreciation.",
                "Returns are estimates, not guaranteed outcomes.",
            ],
        },
    }


@router.post("/viewings", status_code=201)
def create_viewing(payload: ViewingCreate, request: Request,
                   user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    listing = db.get(PropertyListing, payload.listing_id)
    if listing is None:
        raise NotFoundError("Listing not found.", "LISTING_NOT_FOUND")
    if listing.status != "active" and listing.user_id != user.id:
        if listing.organization_id:
            if membership(db, listing.organization_id, user.id) is None:
                raise ForbiddenError("This listing is not publicly available.", "LISTING_NOT_PUBLIC")
            require_membership(db, listing.organization_id, user, roles=MUTATION_ROLES)
        else:
            raise ForbiddenError("This listing is not publicly available.", "LISTING_NOT_PUBLIC")
    listing_member = (
        membership(db, listing.organization_id, user.id)
        if listing.organization_id
        else None
    )
    if (
        listing.status == "active"
        and listing.user_id != user.id
        and listing_member is None
        and not listing.jalora_transaction_authorized
    ):
        raise ForbiddenError(
            "The owner has not authorized Jalora to record viewing requests for this listing. Use the owner's approved external listing link.",
            "JALORA_TRANSACTION_NOT_AUTHORIZED",
        )
    lead: PropertyLead | None = None
    if payload.lead_id:
        lead = db.get(PropertyLead, payload.lead_id)
        if (
            lead is None
            or lead.owner_id != listing.user_id
            or lead.listing_id != listing.id
            or lead.organization_id != listing.organization_id
        ):
            raise NotFoundError("Lead not found.", "LEAD_NOT_FOUND")
        if lead.created_by_user_id != user.id and user.id != listing.user_id:
            if listing.organization_id:
                require_membership(db, listing.organization_id, user, roles=MUTATION_ROLES)
            else:
                raise NotFoundError("Lead not found.", "LEAD_NOT_FOUND")
    conflict = db.scalar(
        select(PropertyViewing.id).where(
            PropertyViewing.listing_id == listing.id,
            PropertyViewing.status.in_(("requested", "confirmed")),
            PropertyViewing.scheduled_at >= payload.scheduled_at - timedelta(minutes=60),
            PropertyViewing.scheduled_at <= payload.scheduled_at + timedelta(minutes=60),
        )
    )
    if conflict:
        raise BadRequestError(
            "This listing already has a requested or confirmed viewing within one hour.",
            "VIEWING_CONFLICT",
        )
    row = PropertyViewing(
        owner_id=listing.user_id,
        requested_by_user_id=user.id,
        organization_id=listing.organization_id,
        listing_id=listing.id,
        lead_id=payload.lead_id,
        scheduled_at=payload.scheduled_at,
        notes=payload.notes,
    )
    db.add(row)
    if lead and lead.stage in {"new", "contacted", "qualified"}:
        lead.stage = "viewing"
    db.commit()
    db.refresh(row)
    return {"success": True, "viewing": {
        "id": row.id, "listing_id": row.listing_id, "lead_id": row.lead_id,
        "requested_by_user_id": row.requested_by_user_id,
        "scheduled_at": row.scheduled_at.isoformat(), "status": row.status, "notes": row.notes,
    }}


@router.get("/viewings")
def list_viewings(request: Request, status: str | None = None, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    stmt = select(PropertyViewing).where(
        or_(
            PropertyViewing.owner_id == user.id,
            PropertyViewing.requested_by_user_id == user.id,
        )
    )
    organization_id = active_organization_id(request, user)
    if organization_id:
        require_membership(db, organization_id, user, roles={"owner","admin","manager","member","viewer"})
        stmt = select(PropertyViewing).where(
            or_(
                PropertyViewing.organization_id == organization_id,
                PropertyViewing.requested_by_user_id == user.id,
                and_(
                    PropertyViewing.organization_id.is_(None),
                    PropertyViewing.owner_id == user.id,
                ),
            )
        )
    if status:
        stmt = stmt.where(PropertyViewing.status == status)
    rows = db.scalars(stmt.order_by(PropertyViewing.scheduled_at.asc()).limit(200)).all()
    return {"success": True, "viewings": [{
        "id": row.id, "listing_id": row.listing_id, "lead_id": row.lead_id,
        "requested_by_user_id": row.requested_by_user_id,
        "scheduled_at": row.scheduled_at.isoformat() if row.scheduled_at else None,
        "status": row.status, "notes": row.notes,
    } for row in rows]}


@router.patch("/viewings/{viewing_id}")
def update_viewing(viewing_id: str, payload: ViewingUpdate,
                   user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    row = db.get(PropertyViewing, viewing_id)
    if row is None:
        raise NotFoundError("Viewing not found.", "VIEWING_NOT_FOUND")
    updates = payload.model_dump(exclude_unset=True)
    requester_cancel = (
        row.requested_by_user_id == user.id
        and updates == {"status": "cancelled"}
    )
    if row.owner_id != user.id and not requester_cancel:
        if row.organization_id:
            require_membership(db, row.organization_id, user, roles=MUTATION_ROLES)
        else:
            raise ForbiddenError("Only the listing owner or viewing requester can update this viewing.", "NOT_VIEWING_OWNER")
    proposed_time = updates.get("scheduled_at")
    if proposed_time is not None:
        conflict = db.scalar(
            select(PropertyViewing.id).where(
                PropertyViewing.id != row.id,
                PropertyViewing.listing_id == row.listing_id,
                PropertyViewing.status.in_(("requested", "confirmed")),
                PropertyViewing.scheduled_at >= proposed_time - timedelta(minutes=60),
                PropertyViewing.scheduled_at <= proposed_time + timedelta(minutes=60),
            )
        )
        if conflict:
            raise BadRequestError(
                "This listing already has a requested or confirmed viewing within one hour.",
                "VIEWING_CONFLICT",
            )
    for key, value in updates.items():
        if value is not None:
            setattr(row, key, value)
    db.commit()
    db.refresh(row)
    return {"success": True, "viewing": {
        "id": row.id, "listing_id": row.listing_id, "lead_id": row.lead_id,
        "requested_by_user_id": row.requested_by_user_id,
        "scheduled_at": row.scheduled_at.isoformat() if row.scheduled_at else None,
        "status": row.status, "notes": row.notes,
    }}


@router.post("/offers", status_code=201)
def create_offer(payload: OfferCreate, request: Request,
                 user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    listing = db.get(PropertyListing, payload.listing_id)
    if listing is None:
        raise NotFoundError("Listing not found.", "LISTING_NOT_FOUND")
    organization_id = listing.organization_id or active_organization_id(request, user)
    if listing.organization_id:
        require_membership(db, listing.organization_id, user, roles=MUTATION_ROLES)
    elif listing.user_id != user.id:
        raise ForbiddenError("Only the listing owner can record offers.", "NOT_LISTING_OWNER")
    lead: PropertyLead | None = None
    if payload.lead_id:
        lead = db.get(PropertyLead, payload.lead_id)
        if (
            lead is None
            or lead.owner_id != listing.user_id
            or lead.listing_id != listing.id
            or lead.organization_id != listing.organization_id
        ):
            raise NotFoundError("Lead not found.", "LEAD_NOT_FOUND")
    row = PropertyOffer(
        owner_id=listing.user_id,
        organization_id=organization_id,
        listing_id=listing.id,
        lead_id=payload.lead_id,
        buyer_name=payload.buyer_name,
        amount=payload.amount,
        currency=payload.currency.upper(),
        terms=payload.terms,
    )
    db.add(row)
    if payload.lead_id and lead.stage not in {"won", "lost"}:
        lead.stage = "offer"
    db.flush()
    db.add(PropertyOfferHistory(
        offer_id=row.id,
        actor_user_id=user.id,
        from_status=None,
        to_status=row.status,
        amount=row.amount,
        terms=row.terms,
        note="Offer submitted.",
    ))
    db.commit()
    db.refresh(row)
    return {"success": True, "offer": {
        "id": row.id, "listing_id": row.listing_id, "lead_id": row.lead_id,
        "buyer_name": row.buyer_name, "amount": row.amount, "currency": row.currency,
        "status": row.status, "terms": row.terms,
    }}


@router.get("/offers")
def list_offers(request: Request, status: str | None = None,
                user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    stmt = select(PropertyOffer).where(PropertyOffer.owner_id == user.id)
    organization_id = active_organization_id(request, user)
    if organization_id:
        require_membership(db, organization_id, user, roles={"owner","admin","manager","member","viewer"})
        stmt = select(PropertyOffer).where(PropertyOffer.organization_id == organization_id)
    if status:
        stmt = stmt.where(PropertyOffer.status == status)
    rows = db.scalars(stmt.order_by(PropertyOffer.updated_at.desc()).limit(200)).all()
    return {"success": True, "offers": [{
        "id": row.id, "listing_id": row.listing_id, "lead_id": row.lead_id,
        "buyer_name": row.buyer_name, "amount": row.amount, "currency": row.currency,
        "status": row.status, "terms": row.terms,
    } for row in rows]}


@router.patch("/offers/{offer_id}")
def update_offer(offer_id: str, payload: OfferUpdate,
                 user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    row = db.get(PropertyOffer, offer_id)
    if row is None:
        raise NotFoundError("Offer not found.", "OFFER_NOT_FOUND")
    if row.organization_id:
        require_membership(db, row.organization_id, user, roles=MUTATION_ROLES)
    elif row.owner_id != user.id:
        raise ForbiddenError("Only the listing owner can update this offer.", "NOT_OFFER_OWNER")
    previous_status = row.status
    previous_amount = row.amount
    previous_terms = row.terms
    for key, value in payload.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(row, key, value)
    db.flush()
    if (
        row.status != previous_status
        or row.amount != previous_amount
        or row.terms != previous_terms
    ):
        db.add(PropertyOfferHistory(
            offer_id=row.id,
            actor_user_id=user.id,
            from_status=previous_status,
            to_status=row.status,
            amount=row.amount,
            terms=row.terms,
            note="Offer updated.",
        ))
    db.commit()
    db.refresh(row)
    return {"success": True, "offer": {
        "id": row.id, "listing_id": row.listing_id, "lead_id": row.lead_id,
        "buyer_name": row.buyer_name, "amount": row.amount, "currency": row.currency,
        "status": row.status, "terms": row.terms,
    }}


@router.get("/offers/{offer_id}/history")
def list_offer_history(
    offer_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = db.get(PropertyOffer, offer_id)
    if row is None:
        raise NotFoundError("Offer not found.", "OFFER_NOT_FOUND")
    if row.organization_id:
        require_membership(db, row.organization_id, user, roles=ORGANIZATION_ROLES)
    elif row.owner_id != user.id:
        raise ForbiddenError("Only the listing owner can view offer history.", "NOT_OFFER_OWNER")
    events = db.scalars(
        select(PropertyOfferHistory)
        .where(PropertyOfferHistory.offer_id == row.id)
        .order_by(PropertyOfferHistory.created_at, PropertyOfferHistory.id)
    ).all()
    return {"success": True, "history": [{
        "id": event.id,
        "actor_user_id": event.actor_user_id,
        "from_status": event.from_status,
        "to_status": event.to_status,
        "amount": event.amount,
        "terms": event.terms,
        "note": event.note,
        "created_at": event.created_at.isoformat() if event.created_at else None,
    } for event in events]}


@router.post("/deals", status_code=201)
def create_deal(payload: DealCreate, request: Request,
                user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    listing = db.get(PropertyListing, payload.listing_id)
    if listing is None:
        raise NotFoundError("Listing not found.", "LISTING_NOT_FOUND")
    organization_id = listing.organization_id or active_organization_id(request, user)
    if listing.organization_id:
        require_membership(db, listing.organization_id, user, roles=MUTATION_ROLES)
    elif listing.user_id != user.id:
        raise ForbiddenError("Only the listing owner can create deals.", "NOT_LISTING_OWNER")
    if payload.offer_id:
        offer = db.get(PropertyOffer, payload.offer_id)
        if (
            offer is None
            or offer.listing_id != listing.id
            or offer.owner_id != listing.user_id
            or offer.organization_id != listing.organization_id
        ):
            raise NotFoundError("Offer not found.", "OFFER_NOT_FOUND")
    row = PropertyDeal(
        owner_id=listing.user_id,
        organization_id=organization_id,
        listing_id=listing.id,
        offer_id=payload.offer_id,
    )
    db.add(row)
    db.flush()
    db.add(PropertyDealHistory(
        deal_id=row.id,
        actor_user_id=user.id,
        from_status=None,
        to_status=row.status,
        note="Deal created.",
    ))
    db.commit()
    db.refresh(row)
    return {"success": True, "deal": {
        "id": row.id, "listing_id": row.listing_id, "offer_id": row.offer_id,
        "status": row.status, "stage_notes": row.stage_notes,
    }}


@router.get("/deals")
def list_deals(request: Request, status: str | None = None,
               user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    stmt = select(PropertyDeal).where(PropertyDeal.owner_id == user.id)
    organization_id = active_organization_id(request, user)
    if organization_id:
        require_membership(db, organization_id, user, roles={"owner","admin","manager","member","viewer"})
        stmt = select(PropertyDeal).where(PropertyDeal.organization_id == organization_id)
    if status:
        stmt = stmt.where(PropertyDeal.status == status)
    rows_by_id = {
        row.id: row
        for row in db.scalars(stmt.order_by(PropertyDeal.updated_at.desc()).limit(200)).all()
    }
    buyer_stmt = (
        select(PropertyDeal)
        .join(PropertyOffer, PropertyDeal.offer_id == PropertyOffer.id)
        .join(PropertyLead, PropertyOffer.lead_id == PropertyLead.id)
        .where(
            PropertyLead.created_by_user_id == user.id,
            PropertyDeal.owner_id != user.id,
            PropertyDeal.listing_id == PropertyOffer.listing_id,
            PropertyLead.listing_id == PropertyDeal.listing_id,
        )
    )
    if status:
        buyer_stmt = buyer_stmt.where(PropertyDeal.status == status)
    for row in db.scalars(
        buyer_stmt.order_by(PropertyDeal.updated_at.desc()).limit(200)
    ).all():
        rows_by_id.setdefault(row.id, row)
    rows = sorted(rows_by_id.values(), key=lambda deal: deal.updated_at, reverse=True)[:200]
    return {"success": True, "deals": [{
        "id": row.id, "listing_id": row.listing_id, "offer_id": row.offer_id,
        "status": row.status, "stage_notes": row.stage_notes,
        "participant_role": _deal_participant(row, user, db),
        "listing_title": (
            db.get(PropertyListing, row.listing_id).title
            if db.get(PropertyListing, row.listing_id)
            else ""
        ),
        "history": [{
            "from_status": event.from_status,
            "to_status": event.to_status,
            "note": event.note,
            "created_at": event.created_at.isoformat() if event.created_at else None,
        } for event in db.scalars(
            select(PropertyDealHistory)
            .where(PropertyDealHistory.deal_id == row.id)
            .order_by(PropertyDealHistory.created_at, PropertyDealHistory.id)
        ).all()],
    } for row in rows]}


def _deal_participant(
    deal: PropertyDeal,
    user: User,
    db: Session,
    *,
    mutation: bool = False,
) -> Literal["seller", "buyer"] | None:
    if deal.owner_id == user.id:
        return "seller"
    if deal.offer_id:
        offer = db.get(PropertyOffer, deal.offer_id)
        lead = db.get(PropertyLead, offer.lead_id) if offer and offer.lead_id else None
        if (
            offer
            and offer.listing_id == deal.listing_id
            and lead
            and lead.listing_id == deal.listing_id
            and lead.created_by_user_id == user.id
        ):
            return "buyer"
    if deal.organization_id:
        member = membership(db, deal.organization_id, user.id)
        if member:
            if not mutation or member.role in MUTATION_ROLES:
                return "seller"
    return None


def _require_deal_participant(
    deal: PropertyDeal,
    user: User,
    db: Session,
    *,
    mutation: bool = False,
) -> Literal["seller", "buyer"]:
    participant = _deal_participant(deal, user, db, mutation=mutation)
    if participant is None:
        raise NotFoundError("Deal not found.", "DEAL_NOT_FOUND")
    return participant


def _deal_document_out(row: PropertyDealDocument) -> dict:
    return {
        "id": row.id,
        "deal_id": row.deal_id,
        "title": row.title,
        "content": row.content,
        "status": row.status,
        "created_by_user_id": row.created_by_user_id,
        "reviewed_by_user_id": row.reviewed_by_user_id,
        "review_note": row.review_note,
        "executed_copy_document_id": row.executed_copy_document_id,
        "submitted_at": row.submitted_at.isoformat() if row.submitted_at else None,
        "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


@router.get("/deals/{deal_id}/history")
def list_deal_history(
    deal_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    deal = db.get(PropertyDeal, deal_id)
    if deal is None:
        raise NotFoundError("Deal not found.", "DEAL_NOT_FOUND")
    _require_deal_participant(deal, user, db)
    rows = db.scalars(
        select(PropertyDealHistory)
        .where(PropertyDealHistory.deal_id == deal.id)
        .order_by(PropertyDealHistory.created_at, PropertyDealHistory.id)
    ).all()
    return {"success": True, "history": [{
        "id": row.id,
        "actor_user_id": row.actor_user_id,
        "from_status": row.from_status,
        "to_status": row.to_status,
        "note": row.note,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    } for row in rows]}


@router.post("/deals/{deal_id}/documents", status_code=201)
def create_deal_document(
    deal_id: str,
    payload: DealDocumentCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    deal = db.get(PropertyDeal, deal_id)
    if deal is None:
        raise NotFoundError("Deal not found.", "DEAL_NOT_FOUND")
    participant = _require_deal_participant(deal, user, db, mutation=True)
    listing = db.get(PropertyListing, deal.listing_id)
    offer = db.get(PropertyOffer, deal.offer_id) if deal.offer_id else None
    lead = db.get(PropertyLead, offer.lead_id) if offer and offer.lead_id else None
    if (
        participant != "seller"
        or listing is None
        or listing.listing_type != "sale"
        or offer is None
        or offer.status != "accepted"
        or lead is None
        or lead.created_by_user_id is None
        or deal.status not in {"negotiation", "documents"}
    ):
        raise ConflictError(
            "A sale document requires a sale listing, an accepted lead-linked offer, and an open deal.",
            "SALE_DOCUMENT_PREREQUISITES_NOT_MET",
        )
    title = payload.title.strip()
    terms = payload.additional_terms.strip()
    content = "\n".join([
        "SALE AGREEMENT WORKING DRAFT — NOT LEGAL ADVICE",
        f"Property: {listing.title}",
        f"Listing reference: {listing.id}",
        f"Seller account: {deal.owner_id}",
        f"Buyer: {offer.buyer_name}",
        f"Accepted offer: {offer.currency} {offer.amount:.2f}",
        f"Offer terms: {offer.terms.strip() or 'None recorded'}",
        f"Additional draft terms: {terms or 'None recorded'}",
        "Completion, title, taxes, identity, escrow and legal requirements must be independently verified by the parties and their qualified advisers.",
        "This draft is not signed, does not transfer ownership, and does not confirm payment or settlement.",
    ])
    row = PropertyDealDocument(
        deal_id=deal.id,
        title=title,
        content=content,
        status="draft",
        created_by_user_id=user.id,
    )
    db.add(row)
    db.flush()
    db.add(PropertyDealDocumentHistory(
        deal_document_id=row.id,
        actor_user_id=user.id,
        action="draft_created",
        note="Sale agreement working draft created.",
    ))
    db.commit()
    db.refresh(row)
    return {"success": True, "document": _deal_document_out(row)}


@router.get("/deals/{deal_id}/documents")
def list_deal_documents(
    deal_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    deal = db.get(PropertyDeal, deal_id)
    if deal is None:
        raise NotFoundError("Deal not found.", "DEAL_NOT_FOUND")
    _require_deal_participant(deal, user, db)
    rows = db.scalars(
        select(PropertyDealDocument)
        .where(PropertyDealDocument.deal_id == deal.id)
        .order_by(PropertyDealDocument.created_at, PropertyDealDocument.id)
    ).all()
    return {"success": True, "documents": [_deal_document_out(row) for row in rows]}


@router.post("/deals/{deal_id}/documents/{deal_document_id}/submit")
def submit_deal_document(
    deal_id: str,
    deal_document_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    deal = db.get(PropertyDeal, deal_id)
    if deal is None:
        raise NotFoundError("Deal not found.", "DEAL_NOT_FOUND")
    participant = _require_deal_participant(deal, user, db, mutation=True)
    row = db.get(PropertyDealDocument, deal_document_id)
    if row is None or row.deal_id != deal.id:
        raise NotFoundError("Deal document not found.", "DEAL_DOCUMENT_NOT_FOUND")
    if participant != "seller" or row.status != "draft" or deal.status not in {"negotiation", "documents"}:
        raise ConflictError(
            "Only the seller can submit an open draft document for counterparty review.",
            "DEAL_DOCUMENT_CANNOT_BE_SUBMITTED",
        )
    row.status = "submitted"
    row.submitted_at = utcnow()
    if deal.status == "negotiation":
        previous = deal.status
        deal.status = "documents"
        db.add(PropertyDealHistory(
            deal_id=deal.id,
            actor_user_id=user.id,
            from_status=previous,
            to_status=deal.status,
            note="Sale document submitted for counterparty review.",
        ))
    db.add(PropertyDealDocumentHistory(
        deal_document_id=row.id,
        actor_user_id=user.id,
        action="submitted",
        note="Submitted for counterparty review.",
    ))
    db.commit()
    db.refresh(row)
    return {"success": True, "document": _deal_document_out(row)}


@router.post("/deals/{deal_id}/documents/{deal_document_id}/review")
def review_deal_document(
    deal_id: str,
    deal_document_id: str,
    payload: DealDocumentReview,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    deal = db.get(PropertyDeal, deal_id)
    if deal is None:
        raise NotFoundError("Deal not found.", "DEAL_NOT_FOUND")
    participant = _require_deal_participant(deal, user, db, mutation=True)
    row = db.get(PropertyDealDocument, deal_document_id)
    if row is None or row.deal_id != deal.id:
        raise NotFoundError("Deal document not found.", "DEAL_DOCUMENT_NOT_FOUND")
    if participant == "buyer":
        if row.status != "submitted":
            raise ConflictError(
                "Only a submitted document can be reviewed by the buyer.",
                "DEAL_DOCUMENT_NOT_REVIEWABLE",
            )
        next_status = "counterparty_approved" if payload.status == "approved" else "rejected"
        action = "counterparty_approved" if payload.status == "approved" else "counterparty_rejected"
    else:
        if row.status != "counterparty_approved":
            raise ConflictError(
                "The seller can approve only after the buyer has approved the submitted document.",
                "DEAL_DOCUMENT_COUNTERPARTY_APPROVAL_REQUIRED",
            )
        next_status = "approved" if payload.status == "approved" else "rejected"
        action = "seller_approved" if payload.status == "approved" else "seller_rejected"
    row.status = next_status
    row.reviewed_by_user_id = user.id
    row.review_note = payload.note.strip()
    row.reviewed_at = utcnow()
    db.add(PropertyDealDocumentHistory(
        deal_document_id=row.id,
        actor_user_id=user.id,
        action=action,
        note=row.review_note,
    ))
    db.commit()
    db.refresh(row)
    return {"success": True, "document": _deal_document_out(row)}


@router.post("/deals/{deal_id}/documents/{deal_document_id}/executed-copy")
def attach_executed_deal_document_copy(
    deal_id: str,
    deal_document_id: str,
    payload: DealDocumentExecutedCopy,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, row = _executed_copy_target(
        deal_id, deal_document_id, user=user, db=db
    )
    document = db.get(Document, payload.document_id)
    if document is None or document.user_id != user.id or document.status != "ready":
        raise NotFoundError("Private executed document not found or not ready.", "EXECUTED_COPY_NOT_FOUND")
    if document.mime_type != "application/pdf":
        raise BadRequestError(
            "The executed agreement copy must be a PDF.",
            "EXECUTED_COPY_MUST_BE_PDF",
        )
    return _record_executed_copy_attachment(row, document, user=user, db=db)


def _executed_copy_target(
    deal_id: str,
    deal_document_id: str,
    *,
    user: User,
    db: Session,
) -> tuple[PropertyDeal, PropertyDealDocument]:
    deal = db.get(PropertyDeal, deal_id)
    if deal is None:
        raise NotFoundError("Deal not found.", "DEAL_NOT_FOUND")
    participant = _require_deal_participant(deal, user, db, mutation=True)
    row = db.get(PropertyDealDocument, deal_document_id)
    if row is None or row.deal_id != deal.id:
        raise NotFoundError("Deal document not found.", "DEAL_DOCUMENT_NOT_FOUND")
    if participant != "seller" or row.status != "approved" or deal.status != "closing":
        raise ConflictError(
            "An executed copy can be attached only by the seller after document approval and while closing.",
            "EXECUTED_COPY_NOT_ALLOWED",
        )
    return deal, row


def _record_executed_copy_attachment(
    row: PropertyDealDocument,
    document: Document,
    *,
    user: User,
    db: Session,
) -> dict:
    row.executed_copy_document_id = document.id
    db.add(PropertyDealDocumentHistory(
        deal_document_id=row.id,
        actor_user_id=user.id,
        action="executed_copy_attached",
        note="Seller attached a private PDF marked as the executed copy; signature authenticity is not verified.",
    ))
    db.commit()
    db.refresh(row)
    return {"success": True, "document": _deal_document_out(row)}


@router.post("/deals/{deal_id}/documents/{deal_document_id}/executed-copy/upload")
async def upload_executed_deal_document_copy(
    deal_id: str,
    deal_document_id: str,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, row = _executed_copy_target(
        deal_id, deal_document_id, user=user, db=db
    )
    content = await file.read(MAX_BYTES_BY_EXTENSION[".pdf"] + 1)
    filename = Path(file.filename or "executed-agreement.pdf").name[:512]
    extension = validate_archive_pdf_upload(filename, content)
    settings = get_settings()
    document = Document(
        id=new_id(),
        user_id=user.id,
        filename=filename,
        mime_type="application/pdf",
        size_bytes=len(content),
        status="ready",
        progress=100,
    )
    path = settings.upload_dir / f"{document.id}{extension}"
    try:
        settings.upload_dir.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    except OSError as exc:
        raise JaloraError(
            500,
            "EXECUTED_COPY_STORAGE_FAILED",
            "The private executed-copy PDF could not be stored.",
        ) from exc
    try:
        db.add(document)
        result = _record_executed_copy_attachment(row, document, user=user, db=db)
    except Exception:
        db.rollback()
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            logger.exception(
                "Could not remove orphan executed-copy file after database failure"
            )
        raise
    return result


@router.get("/deals/{deal_id}/documents/{deal_document_id}/executed-copy")
def download_executed_deal_document_copy(
    deal_id: str,
    deal_document_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    deal = db.get(PropertyDeal, deal_id)
    if deal is None:
        raise NotFoundError("Deal not found.", "DEAL_NOT_FOUND")
    _require_deal_participant(deal, user, db)
    row = db.get(PropertyDealDocument, deal_document_id)
    if row is None or row.deal_id != deal.id or not row.executed_copy_document_id:
        raise NotFoundError("Executed agreement copy not found.", "EXECUTED_COPY_NOT_FOUND")
    document = db.get(Document, row.executed_copy_document_id)
    if document is None or document.status != "ready":
        raise NotFoundError("Executed agreement copy not found.", "EXECUTED_COPY_NOT_FOUND")
    path = get_settings().upload_dir / f"{document.id}{validate_upload(document.filename)}"
    if not path.is_file():
        raise NotFoundError("Executed agreement file not found.", "EXECUTED_COPY_FILE_NOT_FOUND")
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=document.filename,
        content_disposition_type="attachment",
    )


@router.patch("/deals/{deal_id}")
def update_deal(deal_id: str, payload: DealUpdate,
                user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    row = db.get(PropertyDeal, deal_id)
    if row is None:
        raise NotFoundError("Deal not found.", "DEAL_NOT_FOUND")
    if row.organization_id:
        require_membership(db, row.organization_id, user, roles=MUTATION_ROLES)
    elif row.owner_id != user.id:
        raise ForbiddenError("Only the listing owner can update this deal.", "NOT_DEAL_OWNER")
    previous_status = row.status
    next_status = payload.status or row.status
    allowed_next_statuses = {
        "negotiation": {"documents", "cancelled"},
        "documents": {"closing", "cancelled"},
        "closing": {"closed", "cancelled"},
        "closed": set(),
        "cancelled": set(),
    }
    if next_status != previous_status and next_status not in allowed_next_statuses[previous_status]:
        raise ConflictError(
            f"A deal cannot transition from {previous_status} to {next_status}.",
            "INVALID_DEAL_STATUS_TRANSITION",
        )
    if next_status == "documents":
        submitted = db.scalar(
            select(PropertyDealDocument.id).where(
                PropertyDealDocument.deal_id == row.id,
                PropertyDealDocument.status.in_(("submitted", "counterparty_approved", "approved")),
            ).limit(1)
        )
        if not submitted:
            raise ConflictError(
                "Submit a sale document before moving the deal to document review.",
                "SALE_DOCUMENT_REQUIRED",
            )
    if next_status == "closing":
        approved = db.scalar(
            select(PropertyDealDocument.id).where(
                PropertyDealDocument.deal_id == row.id,
                PropertyDealDocument.status == "approved",
            ).limit(1)
        )
        if not approved:
            raise ConflictError(
                "At least one sale document must be approved before closing.",
                "APPROVED_SALE_DOCUMENT_REQUIRED",
            )
    if next_status == "closed":
        executed_copy = db.scalar(
            select(PropertyDealDocument.id).where(
                PropertyDealDocument.deal_id == row.id,
                PropertyDealDocument.status == "approved",
                PropertyDealDocument.executed_copy_document_id.is_not(None),
            ).limit(1)
        )
        if not executed_copy:
            raise ConflictError(
                "Attach an executed agreement copy before closing the deal.",
                "EXECUTED_SALE_DOCUMENT_REQUIRED",
            )
    row.status = next_status
    if payload.stage_notes is not None:
        row.stage_notes = payload.stage_notes.strip()
    if previous_status != row.status:
        db.add(PropertyDealHistory(
            deal_id=row.id,
            actor_user_id=user.id,
            from_status=previous_status,
            to_status=row.status,
            note=row.stage_notes,
        ))
    db.commit()
    db.refresh(row)
    return {"success": True, "deal": {
        "id": row.id, "listing_id": row.listing_id, "offer_id": row.offer_id,
        "status": row.status, "stage_notes": row.stage_notes,
        "completion_notice": (
            "The deal record and executed-copy attachment are administrative records only; "
            "signature authenticity, title transfer, and payment settlement are not verified."
            if row.status == "closed"
            else None
        ),
    }}


@router.get("/saved-searches")
def list_saved_searches(request: Request, user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    stmt = select(PropertySavedSearch).where(PropertySavedSearch.user_id == user.id)
    organization_id = active_organization_id(request, user)
    if organization_id:
        require_membership(db, organization_id, user, roles={"owner","admin","manager","member","viewer"})
        stmt = select(PropertySavedSearch).where(PropertySavedSearch.organization_id == organization_id)
    rows = db.scalars(stmt.order_by(PropertySavedSearch.updated_at.desc()).limit(100)).all()
    return {"success": True, "searches": [{
        "id": row.id, "name": row.name, "filters": row.filters or {},
        "enabled": row.enabled,
    } for row in rows]}


@router.post("/saved-searches", status_code=201)
def create_saved_search(payload: SavedSearchCreate, request: Request,
                       user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    organization_id = payload.organization_id or active_organization_id(request, user)
    if organization_id:
        require_membership(db, organization_id, user, roles=MUTATION_ROLES)
    row = PropertySavedSearch(
        user_id=user.id, name=payload.name,
        organization_id=organization_id,
        filters=dict(payload.filters), enabled=payload.enabled,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"success": True, "search": {
        "id": row.id, "name": row.name, "filters": row.filters or {},
        "enabled": row.enabled,
    }}
