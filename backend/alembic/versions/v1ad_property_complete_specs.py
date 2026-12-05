"""Add complete property specifications and disclosed financial fields.

Revision ID: v1ad_property_complete_specs
Revises: v1ac_property_documents_messages
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "v1ad_property_complete_specs"
down_revision = "v1ac_property_documents_messages"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("property_listings") as batch:
        batch.add_column(sa.Column("land_area_sqm", sa.Float(), nullable=True))
        batch.add_column(sa.Column("toilets", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("living_rooms", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("floors", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("plot_dimensions", sa.String(128), nullable=False, server_default=""))
        batch.add_column(sa.Column("parking_spaces", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("year_built", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("construction_status", sa.String(32), nullable=False, server_default=""))
        batch.add_column(sa.Column("furnishing_status", sa.String(32), nullable=False, server_default=""))
        batch.add_column(sa.Column("property_condition", sa.String(32), nullable=False, server_default=""))
        batch.add_column(sa.Column("accessibility", sa.String(255), nullable=False, server_default=""))
        batch.add_column(sa.Column("building_materials", sa.String(255), nullable=False, server_default=""))
        batch.add_column(sa.Column("deposit_amount", sa.Float(), nullable=True))
        batch.add_column(sa.Column("service_charge", sa.Float(), nullable=True))
        batch.add_column(sa.Column("other_charges", sa.Float(), nullable=True))
        batch.add_column(sa.Column("payment_frequency", sa.String(32), nullable=False, server_default=""))
        batch.add_column(sa.Column("lease_duration", sa.String(64), nullable=False, server_default=""))
        batch.add_column(sa.Column("negotiable", sa.Boolean(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("availability_date", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("property_listings") as batch:
        batch.drop_column("availability_date")
        batch.drop_column("negotiable")
        batch.drop_column("lease_duration")
        batch.drop_column("payment_frequency")
        batch.drop_column("other_charges")
        batch.drop_column("service_charge")
        batch.drop_column("deposit_amount")
        batch.drop_column("building_materials")
        batch.drop_column("accessibility")
        batch.drop_column("property_condition")
        batch.drop_column("furnishing_status")
        batch.drop_column("construction_status")
        batch.drop_column("year_built")
        batch.drop_column("parking_spaces")
        batch.drop_column("plot_dimensions")
        batch.drop_column("floors")
        batch.drop_column("living_rooms")
        batch.drop_column("toilets")
        batch.drop_column("land_area_sqm")
