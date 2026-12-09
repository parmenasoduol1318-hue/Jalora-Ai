"""African real-estate listing and CRM MVP models."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.user import new_id, utcnow


class PropertyListing(Base):
    __tablename__ = "property_listings"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(32), ForeignKey("users.id"), index=True)
    organization_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("organizations.id"), nullable=True, index=True)
    assigned_agent_user_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(255), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    listing_type: Mapped[str] = mapped_column(String(16), index=True, default="sale")
    property_type: Mapped[str] = mapped_column(String(32), index=True, default="residential")
    status: Mapped[str] = mapped_column(String(16), index=True, default="draft")
    verification_status: Mapped[str] = mapped_column(String(16), index=True, default="unverified")
    country: Mapped[str] = mapped_column(String(2), index=True, default="KE")
    currency: Mapped[str] = mapped_column(String(3), index=True, default="KES")
    city: Mapped[str] = mapped_column(String(128), index=True, default="")
    locality: Mapped[str] = mapped_column(String(128), index=True, default="")
    address: Mapped[str] = mapped_column(String(255), default="")
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    rental_period: Mapped[str] = mapped_column(String(16), default="")
    bedrooms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bathrooms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    area_sqm: Mapped[float | None] = mapped_column(Float, nullable=True)
    land_area_sqm: Mapped[float | None] = mapped_column(Float, nullable=True)
    toilets: Mapped[int | None] = mapped_column(Integer, nullable=True)
    living_rooms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    floors: Mapped[int | None] = mapped_column(Integer, nullable=True)
    plot_dimensions: Mapped[str] = mapped_column(String(128), default="")
    parking_spaces: Mapped[int | None] = mapped_column(Integer, nullable=True)
    year_built: Mapped[int | None] = mapped_column(Integer, nullable=True)
    construction_status: Mapped[str] = mapped_column(String(32), default="")
    furnishing_status: Mapped[str] = mapped_column(String(32), default="")
    property_condition: Mapped[str] = mapped_column(String(32), default="")
    accessibility: Mapped[str] = mapped_column(String(255), default="")
    building_materials: Mapped[str] = mapped_column(String(255), default="")
    deposit_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    service_charge: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    other_charges: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    payment_frequency: Mapped[str] = mapped_column(String(32), default="")
    lease_duration: Mapped[str] = mapped_column(String(64), default="")
    negotiable: Mapped[bool] = mapped_column(Boolean, default=False)
    availability_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    amenities: Mapped[list] = mapped_column(JSON, default=list)
    media_urls: Mapped[list] = mapped_column(JSON, default=list)
    source: Mapped[str] = mapped_column(String(64), default="owner")
    source_url: Mapped[str] = mapped_column(String(1024), default="")
    jalora_transaction_authorized: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    leads = relationship("PropertyLead", back_populates="listing", cascade="all, delete-orphan")
    viewings = relationship("PropertyViewing", back_populates="listing", cascade="all, delete-orphan")
    status_history = relationship(
        "PropertyListingHistory",
        back_populates="listing",
        cascade="all, delete-orphan",
        order_by="PropertyListingHistory.created_at",
    )


class PropertyListingHistory(Base):
    __tablename__ = "property_listing_history"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    listing_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_listings.id", ondelete="CASCADE"), index=True
    )
    actor_user_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    from_status: Mapped[str] = mapped_column(String(32))
    to_status: Mapped[str] = mapped_column(String(32), index=True)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    listing = relationship("PropertyListing", back_populates="status_history")


class PropertyLead(Base):
    __tablename__ = "property_leads"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    owner_id: Mapped[str] = mapped_column(String(32), ForeignKey("users.id"), index=True)
    organization_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("organizations.id"), nullable=True, index=True)
    listing_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("property_listings.id"), nullable=True, index=True)
    created_by_user_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("users.id"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(255), default="")
    phone: Mapped[str] = mapped_column(String(64), default="")
    stage: Mapped[str] = mapped_column(String(32), index=True, default="new")
    notes: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(32), default="marketplace")
    assigned_agent_user_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    follow_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    lost_reason: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    listing = relationship("PropertyListing", back_populates="leads")


class PropertyViewing(Base):
    __tablename__ = "property_viewings"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    owner_id: Mapped[str] = mapped_column(String(32), ForeignKey("users.id"), index=True)
    requested_by_user_id: Mapped[str | None] = mapped_column(
        String(32),
        ForeignKey(
            "users.id",
            name="fk_property_viewings_requested_by_user_id_users",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )
    organization_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("organizations.id"), nullable=True, index=True)
    listing_id: Mapped[str] = mapped_column(String(32), ForeignKey("property_listings.id"), index=True)
    lead_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("property_leads.id"), nullable=True, index=True)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(32), index=True, default="requested")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    listing = relationship("PropertyListing", back_populates="viewings")


class PropertySavedSearch(Base):
    __tablename__ = "property_saved_searches"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(32), ForeignKey("users.id"), index=True)
    organization_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("organizations.id"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    filters: Mapped[dict] = mapped_column(JSON, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PropertySavedListing(Base):
    __tablename__ = "property_saved_listings"
    __table_args__ = (
        UniqueConstraint("user_id", "listing_id", name="uq_property_saved_listings_user_listing"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    listing_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_listings.id", ondelete="CASCADE"), index=True
    )
    collection: Mapped[str] = mapped_column(String(100), default="Favourites")
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    listing = relationship("PropertyListing")


class PropertyRecentlyViewed(Base):
    __tablename__ = "property_recently_viewed"
    __table_args__ = (
        UniqueConstraint("user_id", "listing_id", name="uq_property_recently_viewed_user_listing"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    listing_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_listings.id", ondelete="CASCADE"), index=True
    )
    viewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    listing = relationship("PropertyListing")


class PropertyOffer(Base):
    __tablename__ = "property_offers"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    owner_id: Mapped[str] = mapped_column(String(32), ForeignKey("users.id"), index=True)
    organization_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("organizations.id"), nullable=True, index=True)
    listing_id: Mapped[str] = mapped_column(String(32), ForeignKey("property_listings.id"), index=True)
    lead_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("property_leads.id"), nullable=True, index=True)
    buyer_name: Mapped[str] = mapped_column(String(255))
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(String(3), default="KES")
    status: Mapped[str] = mapped_column(String(32), default="draft", index=True)
    terms: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PropertyOfferHistory(Base):
    __tablename__ = "property_offer_history"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    offer_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_offers.id", ondelete="CASCADE"), index=True
    )
    actor_user_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), index=True)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    terms: Mapped[str] = mapped_column(Text, default="")
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PropertyDeal(Base):
    __tablename__ = "property_deals"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    owner_id: Mapped[str] = mapped_column(String(32), ForeignKey("users.id"), index=True)
    organization_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("organizations.id"), nullable=True, index=True)
    listing_id: Mapped[str] = mapped_column(String(32), ForeignKey("property_listings.id"), index=True)
    offer_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("property_offers.id"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), default="negotiation", index=True)
    stage_notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PropertyDealHistory(Base):
    __tablename__ = "property_deal_history"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    deal_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_deals.id", ondelete="CASCADE"), index=True
    )
    actor_user_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), index=True)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PropertyDealDocument(Base):
    __tablename__ = "property_deal_documents"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    deal_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_deals.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(255))
    content: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="draft", index=True)
    created_by_user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    reviewed_by_user_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    review_note: Mapped[str] = mapped_column(Text, default="")
    executed_copy_document_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PropertyDealDocumentHistory(Base):
    __tablename__ = "property_deal_document_history"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    deal_document_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("property_deal_documents.id", ondelete="CASCADE"),
        index=True,
    )
    actor_user_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    action: Mapped[str] = mapped_column(String(32), index=True)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PropertyVerification(Base):
    __tablename__ = "property_verifications"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    listing_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_listings.id", ondelete="CASCADE"), index=True
    )
    organization_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    submitted_by_user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    reviewer_user_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    verification_type: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", index=True)
    evidence_description: Mapped[str] = mapped_column(Text)
    evidence_document_ids: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    decision_note: Mapped[str] = mapped_column(Text, default="")
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    audit_events = relationship(
        "PropertyVerificationAudit",
        back_populates="verification",
        cascade="all, delete-orphan",
        order_by="PropertyVerificationAudit.created_at",
    )


class PropertyVerificationAudit(Base):
    __tablename__ = "property_verification_audit"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    verification_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_verifications.id", ondelete="CASCADE"), index=True
    )
    actor_user_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), index=True)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    verification = relationship("PropertyVerification", back_populates="audit_events")


class PropertyLease(Base):
    __tablename__ = "property_leases"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    property_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_listings.id", ondelete="CASCADE"), index=True
    )
    organization_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    landlord_user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    lead_id: Mapped[str | None] = mapped_column(
        String(32),
        ForeignKey(
            "property_leads.id",
            ondelete="SET NULL",
            name="fk_property_leases_lead_id_property_leads",
        ),
        nullable=True,
        unique=True,
    )
    tenant_user_id: Mapped[str | None] = mapped_column(
        String(32),
        ForeignKey(
            "users.id",
            ondelete="SET NULL",
            name="fk_property_leases_tenant_user_id_users",
        ),
        nullable=True,
        index=True,
    )
    tenant_invitation_token_hash: Mapped[str | None] = mapped_column(
        String(64), nullable=True, unique=True
    )
    tenant_invitation_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    tenant_name: Mapped[str] = mapped_column(String(255))
    tenant_email: Mapped[str] = mapped_column(String(255), default="")
    tenant_phone: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(32), default="active", index=True)
    start_date: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_date: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    rent_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(String(3), default="KES")
    rent_due_day: Mapped[int] = mapped_column(Integer, default=1)
    deposit_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PropertyLeaseHistory(Base):
    __tablename__ = "property_lease_history"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    lease_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_leases.id", ondelete="CASCADE"), index=True
    )
    actor_user_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), index=True)
    start_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rent_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PropertyLeaseRenewalOffer(Base):
    __tablename__ = "property_lease_renewal_offers"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    lease_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_leases.id", ondelete="CASCADE"), index=True
    )
    property_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_listings.id", ondelete="CASCADE"), index=True
    )
    organization_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    offered_by_user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    tenant_name: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(32), default="sent", index=True)
    terms: Mapped[dict] = mapped_column(JSON, default=dict)
    response_note: Mapped[str] = mapped_column(Text, default="")
    offered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PropertyRentSchedule(Base):
    __tablename__ = "property_rent_schedules"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    lease_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_leases.id", ondelete="CASCADE"), index=True
    )
    organization_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    landlord_user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    due_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    amount_due: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    amount_paid: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    currency: Mapped[str] = mapped_column(String(3), default="KES")
    status: Mapped[str] = mapped_column(String(32), default="due", index=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reference: Mapped[str] = mapped_column(String(255), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PropertyTenant(Base):
    __tablename__ = "property_tenants"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    organization_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    landlord_user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    property_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("property_listings.id", ondelete="SET NULL"), nullable=True, index=True
    )
    lease_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("property_leases.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(255), index=True)
    email: Mapped[str] = mapped_column(String(255), default="")
    phone: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(32), default="active", index=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PropertyRentPayment(Base):
    __tablename__ = "property_rent_payments"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    schedule_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_rent_schedules.id", ondelete="CASCADE"), index=True
    )
    lease_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_leases.id", ondelete="CASCADE"), index=True
    )
    organization_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    landlord_user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    created_by_user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    original_payment_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("property_rent_payments.id", ondelete="SET NULL"), nullable=True, index=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(String(3), default="KES")
    payment_kind: Mapped[str] = mapped_column(String(32), default="manual_recorded", index=True)
    status: Mapped[str] = mapped_column(String(32), default="recorded", index=True)
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    reference: Mapped[str] = mapped_column(String(255), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PropertyExpense(Base):
    __tablename__ = "property_expenses"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    property_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_listings.id", ondelete="CASCADE"), index=True
    )
    lease_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("property_leases.id", ondelete="SET NULL"), nullable=True, index=True
    )
    organization_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    landlord_user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    created_by_user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    category: Mapped[str] = mapped_column(String(32), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(String(3), default="KES")
    expense_date: Mapped[date] = mapped_column(Date, index=True)
    reference: Mapped[str] = mapped_column(String(255), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="recorded", index=True)
    void_reason: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PropertyExpenseHistory(Base):
    __tablename__ = "property_expense_history"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    expense_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_expenses.id", ondelete="CASCADE"), index=True
    )
    actor_user_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    action: Mapped[str] = mapped_column(String(32), index=True)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PropertyRentRecord(Base):
    __tablename__ = "property_rent_records"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    lease_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_leases.id", ondelete="CASCADE"), index=True
    )
    organization_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    landlord_user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    due_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    amount_due: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    amount_received: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    status: Mapped[str] = mapped_column(String(32), default="due", index=True)
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reference: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PropertyInspection(Base):
    __tablename__ = "property_inspections"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    property_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_listings.id", ondelete="CASCADE"), index=True
    )
    lease_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("property_leases.id", ondelete="SET NULL"), nullable=True, index=True
    )
    organization_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    inspector_user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    inspection_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    status: Mapped[str] = mapped_column(String(32), default="scheduled", index=True)
    checklist: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    findings: Mapped[str] = mapped_column(Text, default="")
    follow_up_notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PropertyMaintenanceRequest(Base):
    __tablename__ = "property_maintenance_requests"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    property_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_listings.id", ondelete="CASCADE"), index=True
    )
    organization_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    submitted_by_user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    lease_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("property_leases.id", ondelete="SET NULL"), nullable=True, index=True
    )
    assigned_to_user_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(32), default="general", index=True)
    urgency: Mapped[str] = mapped_column(String(16), default="normal", index=True)
    status: Mapped[str] = mapped_column(String(32), default="submitted", index=True)
    cost: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    completion_note: Mapped[str] = mapped_column(Text, default="")
    attachment_document_ids: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PropertyMaintenanceHistory(Base):
    __tablename__ = "property_maintenance_history"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    maintenance_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_maintenance_requests.id", ondelete="CASCADE"), index=True
    )
    actor_user_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), index=True)
    note: Mapped[str] = mapped_column(Text, default="")
    cost: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PropertyListingReport(Base):
    __tablename__ = "property_listing_reports"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    listing_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_listings.id", ondelete="CASCADE"), index=True
    )
    reporter_user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    reviewer_user_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    category: Mapped[str] = mapped_column(String(32), index=True)
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="submitted", index=True)
    resolution_note: Mapped[str] = mapped_column(Text, default="")
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PropertyLeadActivity(Base):
    __tablename__ = "property_lead_activities"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    lead_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_leads.id", ondelete="CASCADE"), index=True
    )
    organization_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    actor_user_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    activity_type: Mapped[str] = mapped_column(String(32), index=True)
    content: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RealEstateAgentProfile(Base):
    __tablename__ = "real_estate_agent_profiles"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True
    )
    organization_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    license_number: Mapped[str] = mapped_column(String(128), default="")
    bio: Mapped[str] = mapped_column(Text, default="")
    specializations: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    verification_status: Mapped[str] = mapped_column(String(32), default="unverified", index=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PropertyDocument(Base):
    __tablename__ = "property_documents"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    listing_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("property_listings.id", ondelete="SET NULL"), nullable=True, index=True
    )
    organization_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    owner_user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    document_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    category: Mapped[str] = mapped_column(String(32), index=True)
    status: Mapped[str] = mapped_column(String(32), default="submitted", index=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PropertyConversation(Base):
    __tablename__ = "property_conversations"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    listing_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("property_listings.id", ondelete="SET NULL"), nullable=True, index=True
    )
    lead_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("property_leads.id", ondelete="SET NULL"), nullable=True, index=True
    )
    organization_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    owner_user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    participant_user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    subject: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PropertyConversationMessage(Base):
    __tablename__ = "property_conversation_messages"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    conversation_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_conversations.id", ondelete="CASCADE"), index=True
    )
    sender_user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    content: Mapped[str] = mapped_column(Text)
    attachment_document_ids: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PropertySource(Base):
    __tablename__ = "property_sources"
    __table_args__ = (
        UniqueConstraint("slug", name="uq_property_sources_slug"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    owner_user_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    organization_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    slug: Mapped[str] = mapped_column(String(128), index=True)
    name: Mapped[str] = mapped_column(String(255))
    source_type: Mapped[str] = mapped_column(String(32), index=True)
    connection_method: Mapped[str] = mapped_column(String(32), index=True)
    country_coverage: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(32), default="configured", index=True)
    sync_frequency: Mapped[str] = mapped_column(String(32), default="manual")
    listing_count: Mapped[int] = mapped_column(Integer, default=0)
    display_permissions: Mapped[list] = mapped_column(JSON, default=list)
    contact_routing: Mapped[str] = mapped_column(String(32), default="jalora")
    jalora_transaction_authorized: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    attribution_rules: Mapped[str] = mapped_column(Text, default="")
    update_policy: Mapped[str] = mapped_column(Text, default="")
    deletion_policy: Mapped[str] = mapped_column(Text, default="")
    last_successful_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_failure: Mapped[str] = mapped_column(Text, default="")
    last_failure_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PropertySourceRecord(Base):
    __tablename__ = "property_source_records"
    __table_args__ = (
        UniqueConstraint("source_id", "external_listing_id", name="uq_property_source_external_listing"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    source_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_sources.id", ondelete="CASCADE"), index=True
    )
    canonical_property_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("property_listings.id", ondelete="SET NULL"), nullable=True, index=True
    )
    external_listing_id: Mapped[str] = mapped_column(String(255), index=True)
    external_url: Mapped[str] = mapped_column(String(1024), default="")
    normalized_data: Mapped[dict] = mapped_column(JSON, default=dict)
    original_data: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(32), default="active", index=True)
    availability_status: Mapped[str] = mapped_column(String(32), default="unconfirmed", index=True)
    freshness_status: Mapped[str] = mapped_column(String(32), default="unconfirmed", index=True)
    last_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    duplicate_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    conflict_status: Mapped[str] = mapped_column(String(32), default="none", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PropertySourceSyncRun(Base):
    __tablename__ = "property_source_sync_runs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    source_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_sources.id", ondelete="CASCADE"), index=True
    )
    initiated_by_user_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(32), default="running", index=True)
    action: Mapped[str] = mapped_column(String(32), default="import")
    records_created: Mapped[int] = mapped_column(Integer, default=0)
    records_updated: Mapped[int] = mapped_column(Integer, default=0)
    records_withdrawn: Mapped[int] = mapped_column(Integer, default=0)
    error_code: Mapped[str] = mapped_column(String(64), default="")
    error_detail: Mapped[str] = mapped_column(Text, default="")
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PropertyDevelopment(Base):
    __tablename__ = "property_developments"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    owner_user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    organization_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(255), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    country: Mapped[str] = mapped_column(String(2), index=True, default="KE")
    city: Mapped[str] = mapped_column(String(128), index=True, default="")
    locality: Mapped[str] = mapped_column(String(128), default="")
    status: Mapped[str] = mapped_column(String(32), default="planned", index=True)
    construction_status: Mapped[str] = mapped_column(String(32), default="")
    currency: Mapped[str] = mapped_column(String(3), index=True, default="KES")
    payment_plan_supported: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PropertyDevelopmentUnit(Base):
    __tablename__ = "property_development_units"
    __table_args__ = (
        UniqueConstraint("development_id", "unit_reference", name="uq_property_development_unit_reference"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    development_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("property_developments.id", ondelete="CASCADE"), index=True
    )
    listing_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("property_listings.id", ondelete="SET NULL"), nullable=True, index=True
    )
    unit_reference: Mapped[str] = mapped_column(String(64), index=True)
    unit_type: Mapped[str] = mapped_column(String(32), index=True)
    floor: Mapped[str] = mapped_column(String(32), default="")
    bedrooms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bathrooms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    area_sqm: Mapped[float | None] = mapped_column(Float, nullable=True)
    price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), index=True)
    availability_status: Mapped[str] = mapped_column(String(32), default="available", index=True)
    specifications: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
