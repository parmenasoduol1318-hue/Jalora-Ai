"""Alembic migration lifecycle: upgrade, legacy adoption (stamp), round-trip."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Float, Numeric, inspect, text

from alembic import command
from app.database.base import Base
from app.database.session import SessionLocal, engine, init_db
from app.models.real_estate import PropertyListing, PropertyOffer
from app.models.user import User, new_id, utcnow

CFG = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
MODEL_TABLES = {
    "users",
    "conversations",
    "messages",
    "memories",
    "documents",
    "idea_projects",
    "idea_project_members",
    "idea_project_invitations",
    "idea_project_events",
    "idea_project_versions",
    "document_chunks",
    "agent_runs",
    "approvals",
    "activity_logs",
    "refresh_tokens",
    "feedback",
    "workflow_patterns",
    "tasks",
    "task_steps",
    "task_step_attempts",
    "approval_revisions",
    "schedule_occurrences",
    "scheduler_leases",
    "property_deals",
    "property_deal_history",
    "property_deal_documents",
    "property_deal_document_history",
    "property_expenses",
    "property_expense_history",
}


def _tables() -> set[str]:
    with engine.connect() as conn:
        return set(inspect(conn).get_table_names())


def _reset() -> None:
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
    Base.metadata.drop_all(bind=engine)


def test_upgrade_on_empty_db_creates_full_schema():
    _reset()
    assert not _tables()
    init_db()
    tables = _tables()
    assert MODEL_TABLES <= tables, tables
    assert "alembic_version" in tables
    project_columns = {
        column["name"] for column in inspect(engine).get_columns("idea_projects")
    }
    assert {
        "project_type",
        "status",
        "objective",
        "success_criteria",
        "resources",
        "current_milestone",
        "revision",
    } <= project_columns
    assert "idea_project_id" in {
        column["name"] for column in inspect(engine).get_columns("tasks")
    }
    columns = {
        table: {
            column["name"]: column["type"]
            for column in inspect(engine).get_columns(table)
        }
        for table in (
            "property_listings",
            "property_offers",
            "property_leases",
            "property_rent_schedules",
            "property_rent_payments",
            "property_rent_records",
            "property_maintenance_requests",
            "property_development_units",
            "property_sources",
        )
    }
    for table, column in (
        ("property_listings", "price"),
        ("property_offers", "amount"),
        ("property_leases", "rent_amount"),
        ("property_rent_schedules", "amount_due"),
        ("property_rent_payments", "amount"),
        ("property_rent_records", "amount_due"),
        ("property_maintenance_requests", "cost"),
        ("property_development_units", "price"),
    ):
        assert isinstance(columns[table][column], Numeric)
        assert columns[table][column].precision == 14
        assert columns[table][column].scale == 2
    assert "jalora_transaction_authorized" in columns["property_listings"]
    assert "jalora_transaction_authorized" in columns["property_sources"]


def test_idea_project_migration_preserves_existing_task_foreign_keys():
    _reset()
    command.upgrade(CFG, "v1ax_real_estate_money_decimal")
    try:
        with SessionLocal() as db:
            owner = User(email="existing-task@test.invalid", password_hash="unused")
            db.add(owner)
            db.flush()
            task_id = new_id()
            step_id = new_id()
            now = utcnow().isoformat()
            db.execute(
                text(
                    "INSERT INTO tasks "
                    "(id, user_id, goal, status, contract_version, input_data, "
                    "current_step, progress, trigger_data, created_at, started_at, "
                    "updated_at) VALUES (:id, :user_id, :goal, :status, :version, "
                    "'{}', 0, 0, '{}', :created_at, :started_at, :updated_at)"
                ),
                {
                    "id": task_id,
                    "user_id": owner.id,
                    "goal": "Existing task",
                    "status": "completed",
                    "version": "0",
                    "created_at": now,
                    "started_at": now,
                    "updated_at": now,
                },
            )
            db.execute(
                text(
                    "INSERT INTO task_steps "
                    "(id, task_id, idx, description, status, updated_at) "
                    "VALUES (:id, :task_id, 0, 'Existing step', 'done', :updated_at)"
                ),
                {"id": step_id, "task_id": task_id, "updated_at": now},
            )
            db.commit()

        command.upgrade(CFG, "head")

        with engine.connect() as conn:
            assert conn.execute(
                text("SELECT task_id FROM task_steps WHERE id = :id"),
                {"id": step_id},
            ).scalar_one() == task_id
            assert conn.execute(
                text("SELECT idea_project_id FROM tasks WHERE id = :id"),
                {"id": task_id},
            ).scalar_one() is None
            assert not conn.exec_driver_sql("PRAGMA foreign_key_check").all()
            version = conn.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()
        assert version == ScriptDirectory.from_config(CFG).get_current_head()
    finally:
        _reset()
        init_db()


def test_migration_graph_has_one_head():
    assert len(ScriptDirectory.from_config(CFG).get_heads()) == 1


def test_legacy_create_all_db_is_stamped_head():
    _reset()
    Base.metadata.create_all(bind=engine)  # pre-Alembic legacy database
    assert "alembic_version" not in _tables()

    init_db()  # must stamp, not re-run DDL against existing tables

    head = ScriptDirectory.from_config(CFG).get_current_head()
    with engine.connect() as conn:
        version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    assert version == head


def test_older_unversioned_schema_is_not_stamped_as_head():
    _reset()
    command.upgrade(CFG, "v1f_approval_plan_step")
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE alembic_version"))

    try:
        init_db()
    except RuntimeError as exc:
        assert "tasks.contract_version" in str(exc)
    else:
        raise AssertionError("an older schema must not be stamped as current")

    assert "alembic_version" not in _tables()


def test_downgrade_base_then_upgrade_roundtrip():
    _reset()
    init_db()
    command.downgrade(CFG, "base")
    tables = _tables()
    assert not (MODEL_TABLES & tables), tables

    init_db()  # empty again -> upgrade
    assert MODEL_TABLES <= _tables()


def test_money_migration_refuses_values_that_would_round():
    _reset()
    command.upgrade(CFG, "v1aw_merge_doc_device")
    try:
        with SessionLocal() as db:
            owner = User(email="money-migration@test.invalid", password_hash="unused")
            db.add(owner)
            db.flush()
            now = utcnow()
            db.execute(
                text(
                    "INSERT INTO property_listings "
                    "(id, user_id, title, price, created_at, updated_at) "
                    "VALUES (:id, :user_id, :title, :price, :created_at, :updated_at)"
                ),
                {
                    "id": new_id(),
                    "user_id": owner.id,
                    "title": "Legacy fractional-cent listing",
                    "price": 1.234,
                    "created_at": now,
                    "updated_at": now,
                },
            )
            db.commit()

        try:
            command.upgrade(CFG, "head")
        except RuntimeError as exc:
            assert "cannot be represented losslessly" in str(exc)
            assert "property_listings.price" in str(exc)
        else:
            raise AssertionError("fractional-cent legacy values must block migration")

        with engine.connect() as conn:
            version = conn.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar()
            price_type = {
                column["name"]: column["type"]
                for column in inspect(conn).get_columns("property_listings")
            }["price"]
        assert version == "v1aw_merge_doc_device"
        assert isinstance(price_type, Float)
    finally:
        _reset()
        init_db()


def test_money_migration_preserves_populated_listing_and_offer_rows():
    _reset()
    command.upgrade(CFG, "v1aw_merge_doc_device")
    try:
        with SessionLocal() as db:
            owner = User(email="money-success@test.invalid", password_hash="unused")
            db.add(owner)
            db.flush()
            listing_id = new_id()
            now = utcnow()
            db.execute(
                text(
                    "INSERT INTO property_listings "
                    "(id, user_id, title, price, created_at, updated_at) "
                    "VALUES (:id, :user_id, :title, :price, :created_at, :updated_at)"
                ),
                {
                    "id": listing_id,
                    "user_id": owner.id,
                    "title": "Legacy exact-cent listing",
                    "price": 1234.56,
                    "created_at": now,
                    "updated_at": now,
                },
            )
            offer = PropertyOffer(
                owner_id=owner.id,
                listing_id=listing_id,
                buyer_name="Test Buyer",
                amount=Decimal("1200.01"),
            )
            db.add(offer)
            db.commit()
            offer_id = offer.id

        command.upgrade(CFG, "head")

        with SessionLocal() as db:
            listing = db.get(PropertyListing, listing_id)
            offer = db.get(PropertyOffer, offer_id)
            assert listing is not None
            assert offer is not None
            assert listing.price == Decimal("1234.56")
            assert offer.amount == Decimal("1200.01")
        with engine.connect() as conn:
            assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
            assert not conn.exec_driver_sql("PRAGMA foreign_key_check").all()

        command.downgrade(CFG, "v1aw_merge_doc_device")
        command.upgrade(CFG, "head")
        with SessionLocal() as db:
            assert db.get(PropertyListing, listing_id).price == Decimal("1234.56")
            assert db.get(PropertyOffer, offer_id).amount == Decimal("1200.01")
    finally:
        _reset()
        init_db()
