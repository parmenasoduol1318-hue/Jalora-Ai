"""Use fixed-point NUMERIC for persisted real-estate monetary values."""

from decimal import Decimal, InvalidOperation
from typing import Sequence

import sqlalchemy as sa
from alembic import context, op


revision = "v1ax_real_estate_money_decimal"
down_revision: str | Sequence[str] | None = "v1aw_merge_doc_device"
branch_labels = None
depends_on = None

MONEY_COLUMNS = (
    ("property_listings", "price"),
    ("property_listings", "deposit_amount"),
    ("property_listings", "service_charge"),
    ("property_listings", "other_charges"),
    ("property_offers", "amount"),
    ("property_offer_history", "amount"),
    ("property_leases", "rent_amount"),
    ("property_leases", "deposit_amount"),
    ("property_lease_history", "rent_amount"),
    ("property_rent_schedules", "amount_due"),
    ("property_rent_schedules", "amount_paid"),
    ("property_rent_payments", "amount"),
    ("property_rent_records", "amount_due"),
    ("property_rent_records", "amount_received"),
    ("property_maintenance_requests", "cost"),
    ("property_maintenance_history", "cost"),
    ("property_development_units", "price"),
)

CENT = Decimal("0.01")
MAX_MONEY = Decimal("999999999999.99")


def _preflight_existing_values() -> None:
    if context.is_offline_mode():
        return

    connection = op.get_bind()
    inspector = sa.inspect(connection)
    tables = set(inspector.get_table_names())
    problems: list[str] = []
    for table_name, column_name in MONEY_COLUMNS:
        if table_name not in tables:
            raise RuntimeError(
                f"Cannot migrate monetary data: required table {table_name!r} is missing."
            )
        columns = {column["name"] for column in inspector.get_columns(table_name)}
        if column_name not in columns:
            raise RuntimeError(
                f"Cannot migrate monetary data: required column "
                f"{table_name}.{column_name} is missing."
            )
        rows = connection.execute(
            sa.text(
                f'SELECT id, "{column_name}" FROM "{table_name}" '
                f'WHERE "{column_name}" IS NOT NULL'
            )
        )
        for row_id, value in rows:
            try:
                amount = Decimal(str(value))
                cents = amount.quantize(CENT)
                valid = amount.is_finite() and amount == cents and abs(amount) <= MAX_MONEY
            except (InvalidOperation, ValueError):
                valid = False
            if not valid:
                problems.append(
                    f"{table_name}.{column_name} id={row_id} value={value!r}"
                )
                if len(problems) == 20:
                    break
        if len(problems) == 20:
            break
    if problems:
        raise RuntimeError(
            "Real-estate monetary migration stopped without changing the schema. "
            "These legacy values cannot be represented losslessly as NUMERIC(14,2); "
            "review and correct them under an approved financial policy: "
            + "; ".join(problems)
        )


def _alter_postgresql_column(
    table_name: str, column_name: str, to_numeric: bool
) -> None:
    target_type = sa.Numeric(14, 2) if to_numeric else sa.Float()
    existing_type = sa.Float() if to_numeric else sa.Numeric(14, 2)
    if op.get_bind().dialect.name != "postgresql":
        raise RuntimeError(
            f"Real-estate monetary migration does not support dialect "
            f"{op.get_bind().dialect.name!r}."
        )
    cast_type = "numeric(14,2)" if to_numeric else "double precision"
    op.alter_column(
        table_name,
        column_name,
        existing_type=existing_type,
        type_=target_type,
        postgresql_using=f'"{column_name}"::{cast_type}',
    )


def _alter_sqlite_columns(
    columns: Sequence[tuple[str, str]], to_numeric: bool
) -> None:
    connection = op.get_bind()
    grouped: dict[str, list[str]] = {}
    for table_name, column_name in columns:
        grouped.setdefault(table_name, []).append(column_name)

    def alter_tables() -> None:
        target_type = sa.Numeric(14, 2) if to_numeric else sa.Float()
        existing_type = sa.Float() if to_numeric else sa.Numeric(14, 2)
        for table_name, column_names in grouped.items():
            with op.batch_alter_table(table_name, recreate="always") as batch:
                for column_name in column_names:
                    batch.alter_column(
                        column_name,
                        existing_type=existing_type,
                        type_=target_type,
                    )

    # SQLite only permits changing foreign-key enforcement outside a transaction.
    try:
        with context.get_context().autocommit_block():
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
            alter_tables()
    finally:
        with context.get_context().autocommit_block():
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")


def upgrade() -> None:
    _preflight_existing_values()
    if op.get_bind().dialect.name == "sqlite":
        _alter_sqlite_columns(MONEY_COLUMNS, to_numeric=True)
        return
    for table_name, column_name in MONEY_COLUMNS:
        _alter_postgresql_column(table_name, column_name, to_numeric=True)


def downgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        _alter_sqlite_columns(tuple(reversed(MONEY_COLUMNS)), to_numeric=False)
        return
    for table_name, column_name in reversed(MONEY_COLUMNS):
        _alter_postgresql_column(table_name, column_name, to_numeric=False)
