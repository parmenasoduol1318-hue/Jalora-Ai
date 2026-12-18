"""Owner-isolated real-estate MVP API regressions."""
from __future__ import annotations

import csv
from io import StringIO


def _create_agency(client, headers, slug):
    response = client.post(
        "/api/organizations",
        headers=headers,
        json={"name": "Agency " + slug, "slug": slug, "country": "KE"},
    )
    assert response.status_code == 201
    return response.json()["organization"]


def _transition(client, headers, listing_id, status, note=""):
    return client.post(
        f"/api/real-estate/listings/{listing_id}/transition",
        headers=headers,
        json={"status": status, "note": note},
    )


def test_public_property_search_returns_only_safe_source_links(
    client, auth_headers, monkeypatch,
):
    headers = auth_headers("re-online-property-search@test.com")
    from app.services import search_service
    from app.tools import web
    from app.errors import ToolResult

    queries = []
    opened_urls = []

    async def fake_search(query, max_results, *, region=None):
        queries.append((query, max_results, region))
        city = "Mombasa" if "Mombasa" in query else "Nairobi"
        return [
            search_service.SearchResult(
                title="Three-bedroom apartment",
                url=f"https://homes.example/{city.lower()}/listing/123",
                snippet=f"Three bedrooms with parking near {city}, Kenya.",
            ),
            search_service.SearchResult(
                title="Unsafe result",
                url="http://unsafe.example/listing",
                snippet="This result must not be linked.",
            ),
        ]

    monkeypatch.setattr(search_service, "search", fake_search)

    async def fake_open_url(url):
        opened_urls.append(url)
        city = "Mombasa" if "/mombasa/" in url else "Nairobi"
        return ToolResult.ok(
            "Page opened",
            {
                "url": url,
                "title": f"Apartment for rent in {city}",
                "text": f"Three bedrooms with parking in {city}, Kenya.",
            },
        )

    monkeypatch.setattr(web, "open_url", fake_open_url)
    response = client.post(
        "/api/real-estate/discover/web-search",
        headers=headers,
        json={"query": "three bedroom apartment near Nairobi"},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["query"] == "three bedroom apartment near Nairobi"
    assert body["location"] == "Nairobi"
    assert body["country"] == "Kenya"
    assert body["total"] == 1
    assert body["opened_count"] == 1
    assert body["results"][0]["title"] == "Three-bedroom apartment"
    assert body["results"][0]["url"] == "https://homes.example/nairobi/listing/123"
    assert body["results"][0]["domain"] == "homes.example"
    assert body["results"][0]["opened"] is True
    assert body["results"][0]["page_title"] == "Apartment for rent in Nairobi"
    assert "Three bedrooms" in body["results"][0]["page_excerpt"]
    assert "not a complete registry" in body["disclaimer"]
    assert opened_urls == ["https://homes.example/nairobi/listing/123"]
    assert queries == [
        (
            "property listing real estate three bedroom apartment near Nairobi Kenya",
            20,
            "ke-en",
        ),
    ]

    get_response = client.get(
        "/api/real-estate/discover/web-search",
        headers=headers,
        params={"query": "two bedroom apartment in Mombasa"},
    )
    assert get_response.status_code == 200, get_response.text
    assert get_response.json()["total"] == 1
    assert get_response.json()["results"][0]["opened"] is True
    assert queries[-1] == (
        "property listing real estate two bedroom apartment in Mombasa Kenya",
        20,
        "ke-en",
    )


def test_public_property_search_opens_pages_and_excludes_foreign_locations(
    client, auth_headers, monkeypatch,
):
    headers = auth_headers("re-online-property-location@test.com")
    from app.services import search_service
    from app.tools import web
    from app.errors import ToolResult

    observed = {}
    opened_urls = []

    async def fake_search(query, max_results, *, region=None):
        observed.update(query=query, max_results=max_results, region=region)
        return [
            search_service.SearchResult(
                title="Nyali two-bedroom house",
                url="https://coast-homes.example/nyali",
                snippet="Two-bedroom house in Mombasa.",
            ),
            search_service.SearchResult(
                title="Two-bedroom house in Birmingham",
                url="https://uk-homes.example/birmingham",
                snippet="Two-bedroom house available in Birmingham, UK.",
            ),
        ]

    async def fake_open_url(url):
        opened_urls.append(url)
        if "nyali" in url:
            title = "Two-bedroom home in Nyali"
            text = "Available in Nyali, Mombasa, Kenya. Listed by Coast Homes."
        else:
            title = "Two-bedroom home in Birmingham"
            text = "Available in Birmingham, United Kingdom."
        return ToolResult.ok("Page opened", {"url": url, "title": title, "text": text})

    monkeypatch.setattr(search_service, "search", fake_search)
    monkeypatch.setattr(web, "open_url", fake_open_url)

    response = client.post(
        "/api/real-estate/discover/web-search",
        headers=headers,
        json={"query": "two-bedroom house in Mombasa"},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert observed == {
        "query": "property listing real estate two-bedroom house in Mombasa Kenya",
        "max_results": 20,
        "region": "ke-en",
    }
    assert opened_urls == [
        "https://coast-homes.example/nyali",
        "https://uk-homes.example/birmingham",
    ]
    assert body["location"] == "Mombasa"
    assert body["country"] == "Kenya"
    assert body["total"] == 1
    assert body["opened_count"] == 1
    assert body["results"][0]["domain"] == "coast-homes.example"
    assert body["results"][0]["page_title"] == "Two-bedroom home in Nyali"


def test_public_property_search_reports_source_pages_that_cannot_be_opened(
    client, auth_headers, monkeypatch,
):
    headers = auth_headers("re-online-property-unavailable@test.com")
    from app.services import search_service
    from app.tools import web
    from app.errors import ToolResult

    async def fake_search(query, max_results, *, region=None):
        return [
            search_service.SearchResult(
                title="Apartment in Mombasa",
                url="https://blocked-homes.example/mombasa",
                snippet="Apartment listing in Mombasa, Kenya.",
            ),
        ]

    async def fake_open_url(url):
        return ToolResult.fail("REMOTE_PAGE_UNAVAILABLE", "The page is unavailable.")

    monkeypatch.setattr(search_service, "search", fake_search)
    monkeypatch.setattr(web, "open_url", fake_open_url)
    response = client.post(
        "/api/real-estate/discover/web-search",
        headers=headers,
        json={"query": "apartment in Mombasa"},
    )

    assert response.status_code == 200, response.text
    result = response.json()["results"][0]
    assert result["opened"] is False
    assert result["open_error"] == "REMOTE_PAGE_UNAVAILABLE"
    assert result["page_excerpt"] == ""
    assert result["description"] == "Apartment listing in Mombasa, Kenya."


def _create_published_listing(client, headers, title, price):
    created = client.post(
        "/api/real-estate/listings",
        headers=headers,
        json={
            "title": title,
            "city": "Nairobi",
            "price": price,
            "jalora_transaction_authorized": True,
        },
    )
    assert created.status_code == 201
    listing = created.json()["listing"]
    assert _transition(client, headers, listing["id"], "pending_review").status_code == 200
    assert _transition(
        client,
        headers,
        listing["id"],
        "approved",
        "Listing details reviewed; ownership not verified",
    ).status_code == 200
    assert _transition(client, headers, listing["id"], "active").status_code == 200
    return listing


def test_property_detail_similar_recommendations_and_full_data(client, auth_headers):
    owner = auth_headers("re-similar-owner@test.com")
    source = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={
            "title": "Similar apartment source",
            "city": "Nairobi",
            "listing_type": "rent",
            "property_type": "residential",
            "price": 80000,
            "bedrooms": 2,
            "jalora_transaction_authorized": True,
        },
    ).json()["listing"]
    similar = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={
            "title": "Similar apartment result",
            "city": "Nairobi",
            "listing_type": "rent",
            "property_type": "residential",
            "price": 85000,
            "bedrooms": 2,
            "jalora_transaction_authorized": True,
        },
    ).json()["listing"]
    owner_id = client.get("/api/auth/me", headers=owner).json()["id"]
    from app.config import get_settings
    get_settings().real_estate_moderator_user_ids = owner_id
    for listing_id in (source["id"], similar["id"]):
        assert _transition(client, owner, listing_id, "pending_review").status_code == 200
        assert _transition(
            client,
            owner,
            listing_id,
            "approved",
            "Listing details reviewed",
        ).status_code == 200
        assert _transition(client, owner, listing_id, "active").status_code == 200

    response = client.get(
        f"/api/real-estate/listings/{source['id']}/similar",
        headers=owner,
    )
    assert response.status_code == 200
    assert similar["id"] in [row["id"] for row in response.json()["similar"]]


def test_public_discovery_and_external_enquiry_are_permissioned(client, auth_headers):
    owner = auth_headers("public-discover-owner@test.com")
    listing = client.post("/api/real-estate/listings", headers=owner, json={
        "title": "Public Nairobi apartment",
        "country": "KE",
        "currency": "KES",
        "city": "Nairobi",
        "listing_type": "rent",
        "property_type": "residential",
        "bedrooms": 2,
        "price": 90000,
        "address": "Private exact address",
        "jalora_transaction_authorized": True,
    })
    assert listing.status_code == 201
    listing_id = listing.json()["listing"]["id"]
    from app.database.session import SessionLocal
    from app.models.real_estate import PropertyListing
    with SessionLocal() as db:
        row = db.get(PropertyListing, listing_id)
        row.status = "active"
        db.commit()

    public_search = client.get(
        "/api/real-estate/public/listings",
        params={"country": "KE", "city": "Nairobi", "listing_type": "rent"},
    )
    assert public_search.status_code == 200
    assert public_search.json()["total"] == 1
    public_listing = public_search.json()["listings"][0]
    assert public_listing["title"] == "Public Nairobi apartment"
    assert "address" not in public_listing
    assert public_listing["status"] == "active"

    public_detail = client.get(f"/api/real-estate/public/listings/{listing_id}")
    assert public_detail.status_code == 200
    assert "address" not in public_detail.json()["listing"]

    source = client.post("/api/real-estate/discover/sources", headers=owner, json={
        "name": "Public Partner Fixture",
        "slug": "public-partner-fixture",
        "source_type": "partner",
        "connection_method": "rest_api",
        "country_coverage": ["KE"],
        "display_permissions": ["public"],
        "attribution_rules": "Partner-sourced fixture.",
        "jalora_transaction_authorized": True,
    })
    assert source.status_code == 201
    source_id = source.json()["source"]["id"]
    imported = client.post(
        f"/api/real-estate/discover/sources/{source_id}/import",
        headers=owner,
        json={
            "external_listing_id": "PUBLIC-FIXTURE-001",
            "external_url": "https://fixture.invalid/listing-001",
            "availability_status": "confirmed",
            "listing": {
                "title": "Partner Nairobi apartment",
                "country": "KE",
                "city": "Nairobi",
                "listing_type": "rent",
                "property_type": "residential",
                "currency": "KES",
                "bedrooms": 2,
                "price": 95000,
            },
        },
    )
    assert imported.status_code == 200
    record_id = imported.json()["record"]["id"]

    unified = client.get(
        "/api/real-estate/discover/results",
        params={"country": "KE", "city": "Nairobi"},
    )
    assert unified.status_code == 200
    assert unified.json()["internal_total"] >= 1
    assert any(row["kind"] == "external_source" for row in unified.json()["results"])

    enquiry = client.post(
        f"/api/real-estate/discover/external-results/{record_id}/enquiry",
        json={
            "name": "Public Prospect",
            "email": "prospect@example.test",
            "phone": "+254700000000",
            "message": "Please provide viewing information.",
        },
    )
    assert enquiry.status_code == 201
    assert enquiry.json()["enquiry"]["delivery"] == "not_sent"
    assert enquiry.json()["enquiry"]["external_delivery_confirmed"] is False

    replay = client.post(
        f"/api/real-estate/discover/external-results/{record_id}/enquiry",
        json={"name": "Public Prospect", "email": "prospect@example.test", "message": "Repeat"},
    )
    assert replay.status_code == 409


def test_public_jalora_listing_search_detail_and_enquiry(client, auth_headers):
    owner = auth_headers("public-internal-owner@test.com")
    created = client.post("/api/real-estate/listings", headers=owner, json={
        "title": "Public Internal Apartment",
        "description": "A publicly discoverable internal listing.",
        "listing_type": "rent",
        "property_type": "residential",
        "country": "KE",
        "currency": "KES",
        "city": "Nairobi",
        "address": "Private exact street address",
        "latitude": -1.2921,
        "longitude": 36.8219,
        "price": 120000,
        "bedrooms": 3,
        "jalora_transaction_authorized": True,
    })
    assert created.status_code == 201
    listing_id = created.json()["listing"]["id"]

    from app.database.session import SessionLocal
    from app.models.real_estate import PropertyListing
    with SessionLocal() as db:
        listing = db.get(PropertyListing, listing_id)
        listing.status = "active"
        db.commit()

    search = client.get(
        "/api/real-estate/public/listings",
        params={"country": "KE", "city": "Nairobi", "listing_type": "rent"},
    )
    assert search.status_code == 200
    assert search.json()["total"] >= 1
    public_row = next(
        row for row in search.json()["listings"] if row["id"] == listing_id
    )
    assert "address" not in public_row
    assert "latitude" not in public_row
    assert "longitude" not in public_row

    detail = client.get(f"/api/real-estate/public/listings/{listing_id}")
    assert detail.status_code == 200
    assert "address" not in detail.json()["listing"]

    enquiry = client.post(
        f"/api/real-estate/public/listings/{listing_id}/enquiries",
        json={
            "name": "Public Visitor",
            "email": "visitor@example.test",
            "phone": "+254700000000",
            "message": "I would like to enquire about this apartment.",
        },
    )
    assert enquiry.status_code == 201
    assert enquiry.json()["enquiry"]["delivery"] == "not_sent"
    assert enquiry.json()["enquiry"]["external_delivery_confirmed"] is False

    replay = client.post(
        f"/api/real-estate/public/listings/{listing_id}/enquiries",
        json={"name": "Public Visitor", "message": "Repeat"},
    )
    assert replay.status_code == 409


def test_listing_transaction_route_requires_owner_consent_or_approved_link(client, auth_headers):
    owner = auth_headers("transaction-route-owner@test.com")
    prospect = auth_headers("transaction-route-prospect@test.com")
    owner_id = client.get("/api/auth/me", headers=owner).json()["id"]
    from app.config import get_settings
    get_settings().real_estate_moderator_user_ids = owner_id
    created = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={"title": "External platform apartment", "city": "Nairobi"},
    )
    assert created.status_code == 201
    listing_id = created.json()["listing"]["id"]
    assert _transition(client, owner, listing_id, "pending_review").status_code == 200
    assert _transition(
        client, owner, listing_id, "approved", "Reviewed for route test."
    ).status_code == 200

    blocked_publish = _transition(client, owner, listing_id, "active")
    assert blocked_publish.status_code == 400
    assert blocked_publish.json()["error"]["code"] == "LISTING_TRANSACTION_ROUTE_REQUIRED"

    invalid_url = client.patch(
        f"/api/real-estate/listings/{listing_id}",
        headers=owner,
        json={"source_url": "http://unapproved.example/listing"},
    )
    assert invalid_url.status_code == 422

    approved_url = "https://owner-approved.example/listings/apartment-1"
    configured = client.patch(
        f"/api/real-estate/listings/{listing_id}",
        headers=owner,
        json={"source_url": approved_url},
    )
    assert configured.status_code == 200
    assert configured.json()["listing"]["transaction_route"] == "external"
    assert _transition(client, owner, listing_id, "active").status_code == 200

    public = client.get(f"/api/real-estate/public/listings/{listing_id}")
    assert public.status_code == 200
    assert public.json()["listing"]["external_transaction_url"] == approved_url
    assert public.json()["listing"]["jalora_transaction_authorized"] is False

    enquiry = client.post(
        f"/api/real-estate/public/listings/{listing_id}/enquiries",
        json={"name": "Prospect", "email": "prospect@example.test"},
    )
    assert enquiry.status_code == 403
    assert enquiry.json()["error"]["code"] == "JALORA_TRANSACTION_NOT_AUTHORIZED"

    lead = client.post(
        "/api/real-estate/leads",
        headers=prospect,
        json={
            "listing_id": listing_id,
            "name": "Prospect",
            "email": "prospect@example.test",
        },
    )
    assert lead.status_code == 403
    assert lead.json()["error"]["code"] == "JALORA_TRANSACTION_NOT_AUTHORIZED"
    viewing = client.post(
        "/api/real-estate/viewings",
        headers=prospect,
        json={
            "listing_id": listing_id,
            "scheduled_at": "2027-01-02T10:00:00Z",
        },
    )
    assert viewing.status_code == 403
    assert viewing.json()["error"]["code"] == "JALORA_TRANSACTION_NOT_AUTHORIZED"

    revoked = client.patch(
        f"/api/real-estate/listings/{listing_id}",
        headers=owner,
        json={"source_url": "", "jalora_transaction_authorized": False},
    )
    assert revoked.status_code == 400
    assert revoked.json()["error"]["code"] == "LISTING_TRANSACTION_ROUTE_REQUIRED"


def test_external_source_enquiry_requires_provider_opt_in(client, auth_headers):
    owner = auth_headers("source-consent-owner@test.com")
    source = client.post(
        "/api/real-estate/discover/sources",
        headers=owner,
        json={
            "name": "No Jalora handling",
            "slug": "source-consent-opt-out",
            "source_type": "partner",
            "display_permissions": ["public"],
            "contact_routing": "partner",
            "jalora_transaction_authorized": False,
        },
    )
    assert source.status_code == 201
    source_id = source.json()["source"]["id"]
    imported = client.post(
        f"/api/real-estate/discover/sources/{source_id}/import",
        headers=owner,
        json={
            "external_listing_id": "OPT-OUT-001",
            "external_url": "https://provider.example/listings/opt-out-1",
            "listing": {"title": "Provider-owned home", "country": "KE"},
        },
    )
    assert imported.status_code == 200

    result = client.get(
        "/api/real-estate/discover/external-results",
        headers=owner,
        params={"source_id": source_id},
    )
    assert result.status_code == 200
    row = result.json()["results"][0]
    assert row["source"]["jalora_transaction_authorized"] is False
    assert row["external_url"] == "https://provider.example/listings/opt-out-1"

    enquiry = client.post(
        f"/api/real-estate/discover/external-results/{row['record_id']}/enquiry",
        json={"name": "Prospect", "email": "prospect@example.test"},
    )
    assert enquiry.status_code == 403
    assert enquiry.json()["error"]["code"] == "JALORA_TRANSACTION_NOT_AUTHORIZED"


def test_controlled_csv_property_connector_normalizes_records():
    import asyncio
    from app.services.property_connectors import CsvPropertyConnector

    connector = CsvPropertyConnector(
        "external_listing_id,external_url,title,country,currency,city,listing_type,"
        "property_type,bedrooms,price,availability_status\n"
        "CSV-001,https://fixture.example/listing-001,Apartment,KE,KES,"
        "Nairobi,rent,residential,2,85000,confirmed\n"
    )
    records = asyncio.run(connector.fetch_records())
    assert len(records) == 1
    assert records[0].external_listing_id == "CSV-001"
    assert records[0].listing["bedrooms"] == 2
    assert records[0].listing["price"] == 85000
    assert records[0].availability_status == "confirmed"


def test_discover_africa_source_ingestion_and_development_units(client, auth_headers):
    user = auth_headers("discover-network@test.com")
    countries = client.get("/api/real-estate/discover/countries", headers=user)
    assert countries.status_code == 200
    country_codes = {row["country_code"] for row in countries.json()["countries"]}
    assert {"KE", "UG", "RW", "TZ", "NG", "ZA"} <= country_codes

    source = client.post("/api/real-estate/discover/sources", headers=user, json={
        "name": "Authorized Test Partner",
        "slug": "authorized-test-partner",
        "source_type": "partner",
        "connection_method": "rest_api",
        "country_coverage": ["KE", "UG"],
        "display_permissions": ["public"],
        "attribution_rules": "Preserve partner name and original listing URL.",
    })
    assert source.status_code == 201
    source_id = source.json()["source"]["id"]

    canonical = client.post("/api/real-estate/listings", headers=user, json={
        "title": "Three bedroom apartment",
        "country": "KE",
        "currency": "KES",
        "city": "Nairobi",
        "listing_type": "rent",
        "property_type": "residential",
        "bedrooms": 3,
        "price": 125000,
    })
    assert canonical.status_code == 201

    imported = client.post(
        f"/api/real-estate/discover/sources/{source_id}/import",
        headers=user,
        json={
            "external_listing_id": "PARTNER-KE-001",
            "external_url": "https://partner.example/listings/PARTNER-KE-001",
            "availability_status": "confirmed",
            "listing": {
                "title": "Three bedroom apartment",
                "country": "KE",
                "currency": "KES",
                "city": "Nairobi",
                "listing_type": "rent",
                "property_type": "residential",
                "bedrooms": 3,
                "price": 125000,
            },
        },
    )
    assert imported.status_code == 200, imported.text
    assert imported.json()["action"] == "created"
    assert imported.json()["record"]["canonical_property_id"] == canonical.json()["listing"]["id"]
    assert imported.json()["record"]["duplicate_confidence"] >= 0.85
    repeated = client.post(
        f"/api/real-estate/discover/sources/{source_id}/import",
        headers=user,
        json={
            "external_listing_id": "PARTNER-KE-001",
            "external_url": "https://partner.example/listings/PARTNER-KE-001",
            "availability_status": "confirmed",
            "listing": {
                "title": "Three bedroom apartment",
                "country": "KE",
                "currency": "KES",
                "city": "Nairobi",
                "listing_type": "rent",
                "property_type": "residential",
                "bedrooms": 3,
                "price": 125000,
            },
        },
    )
    assert repeated.status_code == 200
    assert repeated.json()["action"] == "updated"
    records = client.get(
        f"/api/real-estate/discover/sources/{source_id}/records",
        headers=user,
    )
    assert records.status_code == 200
    assert len(records.json()["records"]) == 1
    assert records.json()["records"][0]["external_listing_id"] == "PARTNER-KE-001"

    sync_runs = client.get(
        f"/api/real-estate/discover/sources/{source_id}/sync-runs",
        headers=user,
    )
    assert sync_runs.status_code == 200
    assert len(sync_runs.json()["runs"]) == 2
    assert all(row["status"] == "succeeded" for row in sync_runs.json()["runs"])

    external = client.get(
        "/api/real-estate/discover/external-results",
        headers=user,
        params={"country": "KE", "city": "Nairobi", "listing_type": "rent"},
    )
    assert external.status_code == 200
    assert external.json()["total"] == 1
    assert external.json()["results"][0]["source"]["name"] == "Authorized Test Partner"
    assert external.json()["results"][0]["listing"]["bedrooms"] == 3

    development = client.post("/api/real-estate/discover/developments", headers=user, json={
        "name": "Nairobi Test Development",
        "country": "KE",
        "city": "Nairobi",
        "currency": "KES",
    })
    assert development.status_code == 201
    development_id = development.json()["development"]["id"]
    unit = client.post(
        f"/api/real-estate/discover/developments/{development_id}/units",
        headers=user,
        json={
            "unit_reference": "A-101",
            "unit_type": "apartment",
            "bedrooms": 3,
            "bathrooms": 2,
            "area_sqm": 120,
            "price": 18000000,
            "currency": "KES",
        },
    )
    assert unit.status_code == 201
    units = client.get(
        f"/api/real-estate/discover/developments/{development_id}/units",
        headers=user,
    )
    assert units.status_code == 200
    assert [row["unit_reference"] for row in units.json()["units"]] == ["A-101"]


def test_multi_role_workspaces_and_recently_viewed_history(client, auth_headers):
    consumer = auth_headers("re-workspace-consumer@test.com")
    outsider = auth_headers("re-workspace-outsider@test.com")

    initial = client.get("/api/real-estate/account/workspaces", headers=consumer)
    assert initial.status_code == 200
    assert initial.json()["roles"] == ["consumer"]
    assert initial.json()["onboarding_complete"] is False

    updated = client.put(
        "/api/real-estate/account/workspaces",
        headers=consumer,
        json={
            "roles": [
                "consumer", "tenant", "owner", "landlord", "property_manager",
                "agent", "agency", "developer", "investor",
            ],
            "preferred_role": "tenant",
            "onboarding_complete": True,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["preferred_role"] == "tenant"
    assert set(updated.json()["roles"]) == {
        "consumer", "tenant", "owner", "landlord", "property_manager",
        "agent", "agency", "developer", "investor",
    }
    invalid_preference = client.put(
        "/api/real-estate/account/workspaces",
        headers=consumer,
        json={
            "roles": ["consumer"],
            "preferred_role": "landlord",
            "onboarding_complete": True,
        },
    )
    assert invalid_preference.status_code == 400
    assert invalid_preference.json()["error"]["code"] == "PREFERRED_REAL_ESTATE_ROLE_NOT_SELECTED"
    invalid_role = client.put(
        "/api/real-estate/account/workspaces",
        headers=consumer,
        json={
            "roles": ["consumer", "unapproved_role"],
            "preferred_role": "consumer",
            "onboarding_complete": True,
        },
    )
    assert invalid_role.status_code == 422
    assert client.get(
        "/api/real-estate/account/workspaces",
        headers=consumer,
    ).json()["preferred_role"] == "tenant"
    capabilities = client.get("/api/real-estate/capabilities", headers=consumer)
    assert "tenant-portal" in capabilities.json()["sections"]
    assert capabilities.json()["role"] == "tenant"
    assert capabilities.json()["sections"] == ["overview", "tenant-portal"]
    assert capabilities.json()["capabilities"]["can_manage_listings"] is False
    role_views = (
        (
            "consumer",
            {"discover", "saved-properties", "viewings", "leads"},
            {"property-management", "my-listings"},
        ),
        (
            "investor",
            {"discover", "saved-properties", "market-intelligence"},
            {"property-management", "my-listings", "leads"},
        ),
        (
            "landlord",
            {"property-management", "my-listings", "verification-center"},
            {"discover", "saved-properties"},
        ),
        (
            "agent",
            {"agents", "my-listings", "leads", "viewings", "transactions"},
            {"property-management", "discover"},
        ),
        (
            "developer",
            {"developments", "discover", "my-listings", "leads"},
            {"property-management", "saved-properties"},
        ),
    )
    for role, expected_sections, hidden_sections in role_views:
        client.put(
            "/api/real-estate/account/workspaces",
            headers=consumer,
            json={
                "roles": [
                    "consumer", "tenant", "owner", "landlord",
                    "property_manager", "agent", "agency", "developer",
                    "investor",
                ],
                "preferred_role": role,
                "onboarding_complete": True,
            },
        )
        role_capabilities = client.get(
            "/api/real-estate/capabilities",
            headers=consumer,
        ).json()
        sections = set(role_capabilities["sections"])
        assert expected_sections <= sections
        assert hidden_sections.isdisjoint(sections)

    listing = client.post(
        "/api/real-estate/listings",
        headers=consumer,
        json={
            "title": "Workspace viewed listing",
            "city": "Nairobi",
            "listing_type": "rent",
            "property_type": "residential",
            "price": 60000,
            "bedrooms": 2,
            "amenities": ["parking", "security"],
        },
    )
    assert listing.status_code == 201
    listing_id = listing.json()["listing"]["id"]

    detail = client.get(
        f"/api/real-estate/listings/{listing_id}",
        headers=consumer,
    )
    assert detail.status_code == 200
    recent = client.get("/api/real-estate/recently-viewed", headers=consumer)
    assert recent.status_code == 200
    assert recent.json()["recently_viewed"][0]["listing"]["id"] == listing_id

    no_view_for_outsider = client.get(
        "/api/real-estate/recently-viewed",
        headers=outsider,
    )
    assert no_view_for_outsider.status_code == 200
    assert no_view_for_outsider.json()["recently_viewed"] == []

    combined = client.get(
        "/api/real-estate/listings",
        headers=consumer,
        params={
            "q": "Workspace",
            "city": "Nairobi",
            "listing_type": "rent",
            "property_type": "residential",
            "max_price": 70000,
            "bedrooms": 2,
            "amenities": "parking,security",
            "sort": "relevance",
        },
    )
    assert combined.status_code == 200
    assert listing_id in [row["id"] for row in combined.json()["listings"]]


def test_real_estate_capabilities_are_derived_from_membership_role(client, auth_headers):
    owner = auth_headers("re-cap-owner@test.com")
    viewer = auth_headers("re-cap-viewer@test.com")

    individual = client.get("/api/real-estate/capabilities", headers=owner)
    assert individual.status_code == 200
    assert individual.json()["role"] == "individual"
    assert individual.json()["capabilities"]["can_manage_listings"] is True
    assert "leads" in individual.json()["sections"]

    organization = client.post(
        "/api/organizations",
        headers=owner,
        json={"name": "Capability Agency", "slug": "capability-agency", "country": "KE"},
    ).json()["organization"]
    agency_owner = client.get("/api/real-estate/capabilities", headers=owner)
    assert agency_owner.status_code == 200
    assert agency_owner.json()["role"] == "owner"
    assert agency_owner.json()["capabilities"]["can_manage_agency"] is True
    assert "agencies" in agency_owner.json()["sections"]

    invitation = client.post(
        f"/api/organizations/{organization['id']}/invitations",
        headers=owner,
        json={"email": "re-cap-viewer@test.com", "role": "viewer"},
    ).json()["invitation"]
    assert client.post(
        "/api/organizations/invitations/accept",
        headers=viewer,
        json={"token": invitation["token"]},
    ).status_code == 200

    read_only = client.get("/api/real-estate/capabilities", headers=viewer)
    assert read_only.status_code == 200
    body = read_only.json()
    assert body["role"] == "viewer"
    assert body["capabilities"]["can_manage_listings"] is False
    assert body["capabilities"]["can_manage_agency"] is False
    assert "leads" not in body["sections"]


def test_crm_lead_assignment_follow_up_activity_and_dashboard(client, auth_headers):
    owner = auth_headers("re-crm-expanded-owner@test.com")
    agent = auth_headers("re-crm-expanded-agent@test.com")
    outsider = auth_headers("re-crm-expanded-outsider@test.com")
    agent_id = client.get("/api/auth/me", headers=agent).json()["id"]

    created = client.post(
        "/api/real-estate/leads",
        headers=owner,
        json={
            "name": "CRM Follow-up Prospect",
            "email": "prospect@example.com",
            "source": "referral",
            "assigned_agent_user_id": agent_id,
            "follow_up_at": "2026-12-01T09:00:00Z",
        },
    )
    assert created.status_code == 201
    lead_id = created.json()["lead"]["id"]
    assert created.json()["lead"]["source"] == "referral"
    assert created.json()["lead"]["assigned_agent_user_id"] == agent_id

    activity = client.post(
        f"/api/real-estate/leads/{lead_id}/activities",
        headers=owner,
        json={"activity_type": "call", "content": "Called prospect and confirmed interest."},
    )
    assert activity.status_code == 201
    history = client.get(
        f"/api/real-estate/leads/{lead_id}/activities",
        headers=owner,
    )
    assert history.status_code == 200
    assert history.json()["activities"][0]["activity_type"] == "call"
    assert client.get(
        f"/api/real-estate/leads/{lead_id}/activities",
        headers=outsider,
    ).status_code == 403

    updated = client.patch(
        f"/api/real-estate/leads/{lead_id}",
        headers=owner,
        json={"stage": "lost", "lost_reason": "Budget not available"},
    )
    assert updated.status_code == 200
    assert updated.json()["lead"]["lost_reason"] == "Budget not available"

    dashboard = client.get("/api/real-estate/crm/dashboard", headers=owner)
    assert dashboard.status_code == 200
    summary = dashboard.json()["summary"]
    assert summary["total_leads"] == 1
    assert summary["by_stage"]["lost"] == 1
    assert summary["by_source"]["referral"] == 1
    assert summary["overdue_follow_ups"] == 0


def test_listing_lifecycle_requires_review_and_retains_history(client, auth_headers, monkeypatch):
    from app.config import get_settings

    owner = auth_headers("re-lifecycle-owner@test.com")
    moderator = auth_headers("re-lifecycle-moderator@test.com")
    outsider = auth_headers("re-lifecycle-outsider@test.com")
    created = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={
            "title": "Lifecycle listing",
            "city": "Nairobi",
            "jalora_transaction_authorized": True,
        },
    )
    assert created.status_code == 201
    listing_id = created.json()["listing"]["id"]

    direct_publish = client.patch(
        f"/api/real-estate/listings/{listing_id}",
        headers=owner,
        json={"status": "active"},
    )
    assert direct_publish.status_code == 422
    invalid_transition = _transition(client, owner, listing_id, "active")
    assert invalid_transition.status_code == 400
    assert invalid_transition.json()["error"]["code"] == "INVALID_LISTING_TRANSITION"

    assert _transition(client, owner, listing_id, "pending_review").status_code == 200
    forbidden_review = _transition(client, owner, listing_id, "approved", "Looks good")
    assert forbidden_review.status_code == 403
    assert forbidden_review.json()["error"]["code"] == "LISTING_REVIEWER_REQUIRED"
    outsider_review = _transition(client, outsider, listing_id, "approved", "Looks good")
    assert outsider_review.status_code == 403

    moderator_id = client.get("/api/auth/me", headers=moderator).json()["id"]
    monkeypatch.setattr(get_settings(), "real_estate_moderator_user_ids", moderator_id)
    review_capabilities = client.get("/api/real-estate/capabilities", headers=moderator)
    assert review_capabilities.json()["capabilities"]["can_moderate_listings"] is True
    assert "review-queue" in review_capabilities.json()["sections"]
    queue = client.get("/api/real-estate/review-queue", headers=moderator)
    assert listing_id in [row["id"] for row in queue.json()["listings"]]

    missing_note = _transition(client, moderator, listing_id, "approved")
    assert missing_note.status_code == 400
    assert missing_note.json()["error"]["code"] == "LISTING_REVIEW_NOTE_REQUIRED"
    approved = _transition(
        client,
        moderator,
        listing_id,
        "approved",
        "Listing details reviewed; ownership not verified",
    )
    assert approved.status_code == 200
    assert _transition(client, owner, listing_id, "active").json()["listing"]["status"] == "active"

    history = client.get(
        f"/api/real-estate/listings/{listing_id}/history",
        headers=owner,
    )
    assert history.status_code == 200
    assert [row["to_status"] for row in history.json()["history"]] == [
        "pending_review", "approved", "active",
    ]
    assert history.json()["history"][1]["note"] == "Listing details reviewed; ownership not verified"
    assert client.get(
        f"/api/real-estate/listings/{listing_id}/history",
        headers=outsider,
    ).status_code == 403

    retained = client.delete(f"/api/real-estate/listings/{listing_id}", headers=owner)
    assert retained.status_code == 400
    assert retained.json()["error"]["code"] == "LISTING_HISTORY_RETAINED"


def test_market_intelligence_uses_live_asking_records_and_calculators_match_formula(
    client,
    auth_headers,
):
    owner = auth_headers("re-market-owner@test.com")
    listing = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={
            "title": "Market sample",
            "listing_type": "sale",
            "property_type": "residential",
            "country": "KE",
            "city": "Nairobi",
            "price": 10000000,
            "jalora_transaction_authorized": True,
        },
    ).json()["listing"]
    owner_id = client.get("/api/auth/me", headers=owner).json()["id"]
    from app.config import get_settings
    get_settings().real_estate_moderator_user_ids = owner_id
    assert _transition(client, owner, listing["id"], "pending_review").status_code == 200
    assert _transition(
        client,
        owner,
        listing["id"],
        "approved",
        "Listing details reviewed",
    ).status_code == 200
    assert _transition(client, owner, listing["id"], "active").status_code == 200

    market = client.get(
        "/api/real-estate/market-intelligence",
        headers=owner,
        params={"country": "KE", "city": "Nairobi", "listing_type": "sale"},
    )
    assert market.status_code == 200
    data = market.json()["market"]
    assert data["observation"] == "asking_prices_not_completed_transactions"
    assert data["priced_sample_size"] == 1
    assert data["average_asking_price"] == 10000000

    mortgage = client.post(
        "/api/real-estate/calculators/mortgage",
        headers=owner,
        json={"principal": 1200000, "annual_interest_rate": 12, "years": 20},
    )
    assert mortgage.status_code == 200
    assert mortgage.json()["estimate"]["monthly_payment"] > 0
    assert mortgage.json()["estimate"]["formula"]

    yield_estimate = client.post(
        "/api/real-estate/calculators/yield",
        headers=owner,
        json={"purchase_price": 10000000, "annual_rent": 1200000, "annual_expenses": 200000},
    )
    assert yield_estimate.status_code == 200
    assert yield_estimate.json()["estimate"]["gross_yield_percent"] == 12
    assert yield_estimate.json()["estimate"]["net_yield_percent"] == 10


def test_real_estate_ai_query_summarizes_only_accessible_database_records(
    client,
    auth_headers,
):
    owner = auth_headers("re-ai-owner@test.com")
    outsider = auth_headers("re-ai-outsider@test.com")
    client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={
            "title": "AI Nairobi Apartment",
            "listing_type": "rent",
            "property_type": "residential",
            "country": "KE",
            "city": "Nairobi",
            "bedrooms": 2,
        },
    )
    listing = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={
            "title": "AI Mombasa Home",
            "listing_type": "sale",
            "property_type": "residential",
            "country": "KE",
            "city": "Mombasa",
            "bedrooms": 3,
            "jalora_transaction_authorized": True,
        },
    ).json()["listing"]
    owner_id = client.get("/api/auth/me", headers=owner).json()["id"]
    from app.config import get_settings
    get_settings().real_estate_moderator_user_ids = owner_id
    assert _transition(client, owner, listing["id"], "pending_review").status_code == 200
    assert _transition(
        client,
        owner,
        listing["id"],
        "approved",
        "Listing details reviewed",
    ).status_code == 200
    assert _transition(client, owner, listing["id"], "active").status_code == 200

    answer = client.post(
        "/api/real-estate/ai/query",
        headers=outsider,
        json={"message": "Find houses in Mombasa"},
    )
    assert answer.status_code == 200
    assert "property_listings" in answer.json()["data_sources"]
    assert "Nairobi" not in answer.json()["answer"]
    assert "actual application records" in answer.json()["disclaimer"]

    maintenance = client.post(
        "/api/real-estate/maintenance",
        headers=owner,
        json={
            "property_id": listing["id"],
            "title": "Door repair",
            "description": "The front door needs repair.",
        },
    )
    assert maintenance.status_code == 201
    maintenance_answer = client.post(
        "/api/real-estate/ai/query",
        headers=owner,
        json={"message": "Show maintenance requests"},
    )
    assert maintenance_answer.status_code == 200
    assert "1 open maintenance request" in maintenance_answer.json()["answer"]


def test_listing_fraud_reports_enter_moderator_review_and_resolve(
    client,
    auth_headers,
    monkeypatch,
):
    owner = auth_headers("re-report-owner@test.com")
    reporter = auth_headers("re-report-reporter@test.com")
    outsider = auth_headers("re-report-outsider@test.com")

    listing = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={
            "title": "Reported listing",
            "city": "Nairobi",
            "jalora_transaction_authorized": True,
        },
    ).json()["listing"]

    owner_id = client.get("/api/auth/me", headers=owner).json()["id"]
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "real_estate_moderator_user_ids", owner_id)
    assert _transition(client, owner, listing["id"], "pending_review").status_code == 200
    assert _transition(
        client,
        owner,
        listing["id"],
        "approved",
        "Listing details reviewed",
    ).status_code == 200
    assert _transition(client, owner, listing["id"], "active").status_code == 200

    create = client.post(
        f"/api/real-estate/listings/{listing['id']}/reports",
        headers=reporter,
        json={
            "category": "inaccurate_location",
            "description": "The map area and listed neighbourhood do not match.",
        },
    )
    assert create.status_code == 201
    report_id = create.json()["report"]["id"]
    duplicate = client.post(
        f"/api/real-estate/listings/{listing['id']}/reports",
        headers=reporter,
        json={
            "category": "fake_listing",
            "description": "A duplicate report should be prevented.",
        },
    )
    assert duplicate.status_code == 400
    assert duplicate.json()["error"]["code"] == "LISTING_REPORT_EXISTS"

    outsider_queue = client.get("/api/real-estate/listing-report-queue", headers=outsider)
    assert outsider_queue.status_code == 403
    queue = client.get("/api/real-estate/listing-report-queue", headers=owner)
    assert queue.status_code == 200
    assert report_id in [row["id"] for row in queue.json()["reports"]]

    resolved = client.patch(
        f"/api/real-estate/listing-reports/{report_id}",
        headers=owner,
        json={
            "status": "under_review",
            "resolution_note": "Human moderator will inspect the location evidence.",
        },
    )
    assert resolved.status_code == 200
    assert resolved.json()["report"]["status"] == "under_review"


def test_tenant_records_are_owner_scoped_and_validate_property_lease_link(
    client,
    auth_headers,
):
    owner = auth_headers("re-tenant-owner@test.com")
    outsider = auth_headers("re-tenant-outsider@test.com")
    listing = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={"title": "Tenant property", "listing_type": "rent", "city": "Nairobi", "price": 45000},
    ).json()["listing"]
    lease = client.post(
        "/api/real-estate/leases",
        headers=owner,
        json={
            "property_id": listing["id"],
            "tenant_name": "Placeholder",
            "tenant_email": "lease-tenant@example.test",
            "tenant_phone": "+254700222333",
            "start_date": "2026-11-01T00:00:00Z",
            "end_date": "2027-10-31T00:00:00Z",
            "rent_amount": 45000,
            "currency": "KES",
        },
    )
    assert lease.status_code == 201
    assert lease.json()["lease"]["property_id"] == listing["id"]
    assert lease.json()["lease"]["tenant_email"] == "lease-tenant@example.test"
    assert lease.json()["lease"]["tenant_phone"] == "+254700222333"
    listed_leases = client.get("/api/real-estate/leases", headers=owner)
    visible_lease = next(
        row for row in listed_leases.json()["leases"]
        if row["id"] == lease.json()["lease"]["id"]
    )
    assert visible_lease["property_id"] == listing["id"]
    assert visible_lease["tenant_email"] == "lease-tenant@example.test"

    tenant = client.post(
        "/api/real-estate/tenants",
        headers=owner,
        json={
            "name": "Amina Tenant",
            "email": "amina.tenant@example.com",
            "phone": "+254700111222",
            "property_id": listing["id"],
            "lease_id": lease.json()["lease"]["id"],
        },
    )
    assert tenant.status_code == 201
    tenant_id = tenant.json()["tenant"]["id"]
    assert tenant.json()["tenant"]["property_id"] == listing["id"]
    assert tenant.json()["tenant"]["lease_id"] == lease.json()["lease"]["id"]
    listed_tenants = client.get("/api/real-estate/tenants", headers=owner)
    assert listed_tenants.status_code == 200
    visible_tenant = next(
        row for row in listed_tenants.json()["tenants"]
        if row["id"] == tenant_id
    )
    assert visible_tenant["property_id"] == listing["id"]
    assert visible_tenant["lease_id"] == lease.json()["lease"]["id"]

    mismatch = client.post(
        "/api/real-estate/tenants",
        headers=owner,
        json={
            "name": "Mismatched Tenant",
            "property_id": "unknown-property",
            "lease_id": lease.json()["lease"]["id"],
        },
    )
    assert mismatch.status_code == 404
    assert mismatch.json()["error"]["code"] == "LISTING_NOT_FOUND"

    outsider_list = client.get("/api/real-estate/tenants", headers=outsider)
    assert outsider_list.status_code == 200
    assert outsider_list.json()["tenants"] == []

    updated = client.patch(
        f"/api/real-estate/tenants/{tenant_id}",
        headers=owner,
        json={"status": "former", "notes": "Lease ended."},
    )
    assert updated.status_code == 200
    assert updated.json()["tenant"]["status"] == "former"


def test_tenant_lease_invitation_is_one_time_and_portal_is_account_scoped(
    client,
    auth_headers,
):
    landlord = auth_headers("re-tenant-portal-landlord@test.com")
    tenant = auth_headers("re-tenant-portal-tenant@test.com")
    outsider = auth_headers("re-tenant-portal-outsider@test.com")
    listing = client.post(
        "/api/real-estate/listings",
        headers=landlord,
        json={
            "title": "Tenant portal apartment",
            "listing_type": "rent",
            "city": "Nairobi",
            "price": 45000,
        },
    ).json()["listing"]
    property_video = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2"
    uploaded_video = client.post(
        f"/api/real-estate/listings/{listing['id']}/media",
        headers=landlord,
        files={"file": ("tenant-property-tour.mp4", property_video, "video/mp4")},
    )
    assert uploaded_video.status_code == 201
    video_url = uploaded_video.json()["media_url"]
    lease_response = client.post(
        "/api/real-estate/leases",
        headers=landlord,
        json={
            "property_id": listing["id"],
            "tenant_name": "Portal Tenant",
            "tenant_email": "portal-tenant@example.test",
            "start_date": "2026-11-01T00:00:00Z",
            "end_date": "2027-10-31T00:00:00Z",
            "rent_amount": 45000,
            "currency": "KES",
        },
    )
    assert lease_response.status_code == 201
    lease_id = lease_response.json()["lease"]["id"]
    schedule_response = client.post(
        "/api/real-estate/rent-schedules",
        headers=landlord,
        json={
            "lease_id": lease_id,
            "period_start": "2026-12-01T00:00:00Z",
            "period_end": "2027-01-01T00:00:00Z",
            "due_date": "2026-12-05T00:00:00Z",
            "amount_due": 45000,
            "currency": "KES",
            "notes": "Landlord-only operational note.",
        },
    )
    assert schedule_response.status_code == 201
    schedule_id = schedule_response.json()["schedule"]["id"]
    payment_response = client.post(
        "/api/real-estate/rent-payments",
        headers=landlord,
        json={
            "schedule_id": schedule_id,
            "amount": 15000,
            "currency": "KES",
            "payment_kind": "manual_recorded",
            "paid_at": "2026-12-02T10:00:00Z",
        },
    )
    assert payment_response.status_code == 201

    unauthorized_invite = client.post(
        f"/api/real-estate/leases/{lease_id}/tenant-invitation",
        headers=outsider,
    )
    assert unauthorized_invite.status_code == 403
    invitation = client.post(
        f"/api/real-estate/leases/{lease_id}/tenant-invitation",
        headers=landlord,
    )
    assert invitation.status_code == 200
    assert invitation.json()["delivery"] == "manual"
    assert invitation.json()["expires_at"]
    token = invitation.json()["token"]

    invalid_claim = client.post(
        "/api/real-estate/tenant/claim",
        headers=outsider,
        json={"token": "not-a-valid-tenant-invitation-token"},
    )
    assert invalid_claim.status_code == 400
    assert invalid_claim.json()["error"]["code"] == "TENANT_INVITATION_INVALID"
    claimed = client.post(
        "/api/real-estate/tenant/claim",
        headers=tenant,
        json={"token": token},
    )
    assert claimed.status_code == 200
    assert claimed.json()["lease_id"] == lease_id
    tenant_media = client.get(video_url, headers=tenant)
    assert tenant_media.status_code == 200
    assert tenant_media.content == property_video

    portal = client.get("/api/real-estate/tenant/portal", headers=tenant)
    assert portal.status_code == 200
    assert portal.json()["history_truncated"] is False
    assert len(portal.json()["leases"]) == 1
    tenant_lease = portal.json()["leases"][0]
    assert tenant_lease["property"] == {
        "id": listing["id"],
        "title": "Tenant portal apartment",
        "city": "Nairobi",
        "media_urls": [video_url],
    }
    assert tenant_lease["schedules"] == [{
        "id": schedule_id,
        "period_start": "2026-12-01T00:00:00",
        "period_end": "2027-01-01T00:00:00",
        "due_date": "2026-12-05T00:00:00",
        "amount_due": 45000,
        "amount_paid": 15000,
        "balance": 30000,
        "currency": "KES",
        "status": "partial",
    }]
    assert "Landlord-only operational note." not in portal.text
    assert client.get(
        "/api/real-estate/tenant/portal",
        headers=outsider,
    ).json()["leases"] == []
    assert client.get(
        "/api/real-estate/tenant/portal",
        headers=landlord,
    ).json()["leases"] == []
    replay = client.post(
        "/api/real-estate/tenant/claim",
        headers=outsider,
        json={"token": token},
    )
    assert replay.status_code == 400
    already_linked = client.post(
        f"/api/real-estate/leases/{lease_id}/tenant-invitation",
        headers=landlord,
    )
    assert already_linked.status_code == 409
    unauthorized_unlink = client.delete(
        f"/api/real-estate/leases/{lease_id}/tenant-account",
        headers=outsider,
    )
    assert unauthorized_unlink.status_code == 403
    unlinked = client.delete(
        f"/api/real-estate/leases/{lease_id}/tenant-account",
        headers=landlord,
    )
    assert unlinked.status_code == 200
    assert client.get(
        "/api/real-estate/tenant/portal",
        headers=tenant,
    ).json()["leases"] == []
    replacement = client.post(
        f"/api/real-estate/leases/{lease_id}/tenant-invitation",
        headers=landlord,
    )
    assert replacement.status_code == 200
    relinked = client.post(
        "/api/real-estate/tenant/claim",
        headers=tenant,
        json={"token": replacement.json()["token"]},
    )
    assert relinked.status_code == 200


def test_lease_conversion_keeps_enquiry_property_and_crm_history_connected(
    client,
    auth_headers,
):
    owner = auth_headers("re-lease-conversion-owner@test.com")
    outsider = auth_headers("re-lease-conversion-outsider@test.com")
    listing = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={
            "title": "Enquiry conversion property",
            "listing_type": "rent",
            "city": "Nairobi",
        },
    ).json()["listing"]
    other_listing = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={
            "title": "Different conversion property",
            "listing_type": "rent",
            "city": "Mombasa",
        },
    ).json()["listing"]
    lead_response = client.post(
        "/api/real-estate/leads",
        headers=owner,
        json={
            "listing_id": listing["id"],
            "name": "Converted Renter",
            "email": "converted-renter@example.test",
            "phone": "+254700555111",
        },
    )
    assert lead_response.status_code == 201
    lead_id = lead_response.json()["lead"]["id"]
    lease_payload = {
        "property_id": listing["id"],
        "lead_id": lead_id,
        "tenant_name": "Converted Renter",
        "tenant_email": "converted-renter@example.test",
        "tenant_phone": "+254700555111",
        "start_date": "2026-12-01T00:00:00Z",
        "end_date": "2027-11-30T00:00:00Z",
        "rent_amount": 50000,
        "currency": "KES",
    }

    mismatched_property = client.post(
        "/api/real-estate/leases",
        headers=owner,
        json={**lease_payload, "property_id": other_listing["id"]},
    )
    assert mismatched_property.status_code == 400
    assert mismatched_property.json()["error"]["code"] == "LEASE_LEAD_PROPERTY_MISMATCH"
    assert client.get(
        f"/api/real-estate/leads/{lead_id}/activities",
        headers=outsider,
    ).status_code == 403

    converted = client.post(
        "/api/real-estate/leases",
        headers=owner,
        json=lease_payload,
    )
    assert converted.status_code == 201
    lease = converted.json()["lease"]
    assert lease["lead_id"] == lead_id
    assert lease["property_id"] == listing["id"]
    current_leads = client.get("/api/real-estate/leads", headers=owner)
    converted_lead = next(row for row in current_leads.json()["leads"] if row["id"] == lead_id)
    assert converted_lead["stage"] == "won"
    activities = client.get(
        f"/api/real-estate/leads/{lead_id}/activities",
        headers=owner,
    )
    assert activities.status_code == 200
    assert any("created from this enquiry" in row["content"] for row in activities.json()["activities"])

    duplicate_conversion = client.post(
        "/api/real-estate/leases",
        headers=owner,
        json=lease_payload,
    )
    assert duplicate_conversion.status_code == 409
    assert duplicate_conversion.json()["error"]["code"] == "LEAD_ALREADY_CONVERTED"
    outsider_conversion = client.post(
        "/api/real-estate/leases",
        headers=outsider,
        json=lease_payload,
    )
    assert outsider_conversion.status_code == 403


def test_lease_renewal_offer_acceptance_updates_terms_and_owner_scopes(
    client,
    auth_headers,
):
    from datetime import datetime, timedelta, timezone

    owner = auth_headers("re-renewal-offer-owner@test.com")
    outsider = auth_headers("re-renewal-offer-outsider@test.com")
    listing = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={"title": "Renewal offer property", "listing_type": "rent", "city": "Nairobi", "price": 80000},
    ).json()["listing"]
    now = datetime.now(timezone.utc)
    lease = client.post(
        "/api/real-estate/leases",
        headers=owner,
        json={
            "property_id": listing["id"],
            "tenant_name": "Renewal Offer Tenant",
            "start_date": (now - timedelta(days=300)).isoformat(),
            "end_date": (now + timedelta(days=60)).isoformat(),
            "rent_amount": 80000,
            "currency": "KES",
        },
    )
    assert lease.status_code == 201
    lease_id = lease.json()["lease"]["id"]

    offered = client.post(
        f"/api/real-estate/leases/{lease_id}/renewal-offers",
        headers=owner,
        json={
            "end_date": (now + timedelta(days=425)).isoformat(),
            "rent_amount": 85000,
            "currency": "KES",
            "rent_due_day": 5,
            "deposit_amount": 170000,
            "notes": "Renewal offered with a revised rent.",
        },
    )
    assert offered.status_code == 201
    offer_id = offered.json()["offer"]["id"]
    assert offered.json()["offer"]["status"] == "sent"

    duplicate = client.post(
        f"/api/real-estate/leases/{lease_id}/renewal-offers",
        headers=owner,
        json={
            "end_date": (now + timedelta(days=425)).isoformat(),
            "rent_amount": 85000,
        },
    )
    assert duplicate.status_code == 400
    assert duplicate.json()["error"]["code"] == "RENEWAL_OFFER_PENDING"

    outsider_list = client.get(
        f"/api/real-estate/leases/{lease_id}/renewal-offers",
        headers=outsider,
    )
    assert outsider_list.status_code == 403

    accepted = client.patch(
        f"/api/real-estate/leases/{lease_id}/renewal-offers/{offer_id}/respond",
        headers=owner,
        json={"status": "accepted", "response_note": "Tenant accepted revised terms."},
    )
    assert accepted.status_code == 200
    assert accepted.json()["offer"]["status"] == "accepted"
    assert accepted.json()["lease"]["rent_amount"] == 85000
    assert accepted.json()["lease"]["rent_due_day"] == 5
    history = client.get(
        f"/api/real-estate/leases/{lease_id}/history",
        headers=owner,
    )
    assert history.status_code == 200
    assert "Renewal offer accepted" in history.json()["history"][0]["note"]


def test_lease_renewal_window_is_calculated_and_owner_scoped(
    client,
    auth_headers,
):
    from datetime import datetime, timedelta, timezone

    owner = auth_headers("re-renewal-owner@test.com")
    outsider = auth_headers("re-renewal-outsider@test.com")
    listing = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={"title": "Renewal property", "listing_type": "rent", "city": "Nairobi", "price": 70000},
    ).json()["listing"]
    now = datetime.now(timezone.utc)
    lease = client.post(
        "/api/real-estate/leases",
        headers=owner,
        json={
            "property_id": listing["id"],
            "tenant_name": "Renewal Tenant",
            "start_date": (now - timedelta(days=335)).isoformat(),
            "end_date": (now + timedelta(days=30)).isoformat(),
            "rent_amount": 70000,
            "currency": "KES",
        },
    )
    assert lease.status_code == 201

    renewals = client.get(
        "/api/real-estate/leases/renewals?days=90",
        headers=owner,
    )
    assert renewals.status_code == 200
    assert renewals.json()["count"] == 1
    renewal = renewals.json()["renewals"][0]
    assert renewal["id"] == lease.json()["lease"]["id"]
    assert renewal["renewal_required"] is True
    assert renewal["urgency"] == "critical"
    assert 0 <= renewal["days_remaining"] <= 30

    outsider_renewals = client.get(
        "/api/real-estate/leases/renewals?days=90",
        headers=outsider,
    )
    assert outsider_renewals.status_code == 200
    assert outsider_renewals.json()["renewals"] == []


def test_lease_history_and_property_inspections_are_authorized(
    client,
    auth_headers,
):
    owner = auth_headers("re-lease-history-owner@test.com")
    outsider = auth_headers("re-lease-history-outsider@test.com")
    listing = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={"title": "Lease history property", "listing_type": "rent", "city": "Nairobi", "price": 60000},
    ).json()["listing"]
    lease = client.post(
        "/api/real-estate/leases",
        headers=owner,
        json={
            "property_id": listing["id"],
            "tenant_name": "Lease History Tenant",
            "start_date": "2026-12-01T00:00:00Z",
            "end_date": "2027-11-30T00:00:00Z",
            "rent_amount": 60000,
            "currency": "KES",
        },
    )
    assert lease.status_code == 201
    lease_id = lease.json()["lease"]["id"]

    amended = client.patch(
        f"/api/real-estate/leases/{lease_id}",
        headers=owner,
        json={"rent_amount": 65000, "amendment_note": "Rent amended after signed agreement."},
    )
    assert amended.status_code == 200
    history = client.get(
        f"/api/real-estate/leases/{lease_id}/history",
        headers=owner,
    )
    assert history.status_code == 200
    assert history.json()["history"][0]["rent_amount"] == 60000
    assert history.json()["history"][0]["note"] == "Rent amended after signed agreement."
    assert client.get(
        f"/api/real-estate/leases/{lease_id}/history",
        headers=outsider,
    ).status_code == 403

    inspection = client.post(
        "/api/real-estate/inspections",
        headers=owner,
        json={
            "property_id": listing["id"],
            "lease_id": lease_id,
            "inspection_date": "2026-12-10T10:00:00Z",
            "checklist": ["doors", "plumbing", "electrics"],
            "findings": "Minor kitchen leak observed.",
            "follow_up_notes": "Plumber follow-up required.",
        },
    )
    assert inspection.status_code == 201
    inspection_id = inspection.json()["inspection"]["id"]
    updated = client.patch(
        f"/api/real-estate/inspections/{inspection_id}",
        headers=owner,
        json={"status": "completed", "findings": "Kitchen leak documented and repaired."},
    )
    assert updated.status_code == 200
    assert updated.json()["inspection"]["status"] == "completed"
    listed = client.get(
        "/api/real-estate/inspections",
        headers=owner,
    )
    assert listed.status_code == 200
    assert inspection_id in [row["id"] for row in listed.json()["inspections"]]


def test_rent_payments_allocate_partially_and_preserve_corrections(
    client,
    auth_headers,
):
    owner = auth_headers("re-rent-payment-owner@test.com")
    outsider = auth_headers("re-rent-payment-outsider@test.com")
    listing = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={"title": "Payment allocation property", "listing_type": "rent", "city": "Nairobi"},
    ).json()["listing"]
    lease = client.post(
        "/api/real-estate/leases",
        headers=owner,
        json={
            "property_id": listing["id"],
            "tenant_name": "Payment Tenant",
            "start_date": "2026-11-01T00:00:00Z",
            "end_date": "2027-10-31T00:00:00Z",
            "rent_amount": 50000,
            "currency": "KES",
        },
    )
    assert lease.status_code == 201
    schedule = client.post(
        "/api/real-estate/rent-schedules",
        headers=owner,
        json={
            "lease_id": lease.json()["lease"]["id"],
            "period_start": "2026-12-01T00:00:00Z",
            "period_end": "2027-01-01T00:00:00Z",
            "due_date": "2026-12-05T00:00:00Z",
            "amount_due": 50000,
            "currency": "KES",
        },
    )
    assert schedule.status_code == 201
    schedule_id = schedule.json()["schedule"]["id"]

    first = client.post(
        "/api/real-estate/rent-payments",
        headers=owner,
        json={
            "schedule_id": schedule_id,
            "amount": 20000,
            "currency": "KES",
            "payment_kind": "manual_recorded",
            "paid_at": "2026-12-03T10:00:00Z",
            "reference": "=SUM(1,1)",
            "notes": "Recorded from tenant message",
        },
    )
    assert first.status_code == 201
    assert first.json()["balance"] == 30000
    assert first.json()["payment"]["payment_kind"] == "manual_recorded"
    payment_id = first.json()["payment"]["id"]

    second = client.post(
        "/api/real-estate/rent-payments",
        headers=owner,
        json={
            "schedule_id": schedule_id,
            "amount": 40000,
            "currency": "KES",
            "payment_kind": "manual_recorded",
            "paid_at": "2026-12-06T10:00:00Z",
        },
    )
    assert second.status_code == 400
    assert second.json()["error"]["code"] == "RENT_PAYMENT_ALLOCATION_EXCEEDS_BALANCE"

    external_claim = client.post(
        "/api/real-estate/rent-payments",
        headers=owner,
        json={
            "schedule_id": schedule_id,
            "amount": 10000,
            "currency": "KES",
            "payment_kind": "external_confirmed",
            "paid_at": "2026-12-07T10:00:00Z",
        },
    )
    assert external_claim.status_code == 400
    assert external_claim.json()["error"]["code"] == "EXTERNAL_PAYMENT_CONFIRMATION_REQUIRED"

    correction = client.post(
        f"/api/real-estate/rent-payments/{payment_id}/correction",
        headers=owner,
        json={
            "amount": 25000,
            "paid_at": "2026-12-03T11:00:00Z",
            "reference": "manual-reference-1-corrected",
            "notes": "Corrected allocation after landlord review.",
        },
    )
    assert correction.status_code == 201
    assert correction.json()["payment"]["original_payment_id"] == payment_id
    assert correction.json()["balance"] == 25000

    report = client.get(
        "/api/real-estate/reports/rent-payments.csv",
        headers=owner,
        params={
            "start_date": "2026-12-03",
            "end_date": "2026-12-03",
            "currency": "kes",
        },
    )
    assert report.status_code == 200
    assert report.headers["content-type"].startswith("text/csv")
    assert report.headers["x-report-truncated"] == "false"
    report_text = report.content.decode("utf-8-sig")
    assert "Payment allocation property" in report_text
    assert "'=SUM(1,1)" in report_text
    assert "manual-reference-1-corrected" in report_text

    outsider_report = client.get(
        "/api/real-estate/reports/rent-payments.csv",
        headers=outsider,
    )
    assert outsider_report.status_code == 200
    assert "Payment allocation property" not in outsider_report.text
    invalid_range = client.get(
        "/api/real-estate/reports/rent-payments.csv",
        headers=owner,
        params={"start_date": "2026-12-04", "end_date": "2026-12-03"},
    )
    assert invalid_range.status_code == 400
    assert invalid_range.json()["error"]["code"] == "INVALID_REPORT_DATE_RANGE"

    outsider_payments = client.get(
        "/api/real-estate/rent-payments",
        headers=outsider,
    )
    assert outsider_payments.status_code == 200
    assert outsider_payments.json()["payments"] == []


def test_rent_arrears_report_is_filtered_owner_scoped_and_uses_remaining_balance(
    client,
    auth_headers,
):
    owner = auth_headers("re-rent-arrears-owner@test.com")
    outsider = auth_headers("re-rent-arrears-outsider@test.com")
    listing = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={
            "title": "=Arrears report property",
            "listing_type": "rent",
            "city": "Nairobi",
        },
    ).json()["listing"]
    lease = client.post(
        "/api/real-estate/leases",
        headers=owner,
        json={
            "property_id": listing["id"],
            "tenant_name": "Arrears Report Tenant",
            "start_date": "2026-11-01T00:00:00Z",
            "end_date": "2027-10-31T00:00:00Z",
            "rent_amount": 50000,
            "currency": "KES",
        },
    )
    assert lease.status_code == 201
    lease_id = lease.json()["lease"]["id"]
    overdue = client.post(
        "/api/real-estate/rent-schedules",
        headers=owner,
        json={
            "lease_id": lease_id,
            "period_start": "2026-12-01T00:00:00Z",
            "period_end": "2027-01-01T00:00:00Z",
            "due_date": "2026-12-05T00:00:00Z",
            "amount_due": 50000,
            "currency": "KES",
        },
    )
    assert overdue.status_code == 201
    overdue_schedule_id = overdue.json()["schedule"]["id"]
    due_on_report_date = client.post(
        "/api/real-estate/rent-schedules",
        headers=owner,
        json={
            "lease_id": lease_id,
            "period_start": "2027-01-01T00:00:00Z",
            "period_end": "2027-02-01T00:00:00Z",
            "due_date": "2027-01-10T00:00:00Z",
            "amount_due": 1000,
            "currency": "KES",
        },
    )
    assert due_on_report_date.status_code == 201
    future = client.post(
        "/api/real-estate/rent-schedules",
        headers=owner,
        json={
            "lease_id": lease_id,
            "period_start": "2027-02-01T00:00:00Z",
            "period_end": "2027-03-01T00:00:00Z",
            "due_date": "2027-02-15T00:00:00Z",
            "amount_due": 50000,
            "currency": "KES",
        },
    )
    assert future.status_code == 201
    payment = client.post(
        "/api/real-estate/rent-payments",
        headers=owner,
        json={
            "schedule_id": overdue_schedule_id,
            "amount": 20000,
            "currency": "KES",
            "payment_kind": "manual_recorded",
            "paid_at": "2026-12-09T10:00:00Z",
        },
    )
    assert payment.status_code == 201

    report = client.get(
        "/api/real-estate/reports/rent-arrears.csv",
        headers=owner,
        params={"as_of_date": "2027-01-10", "currency": "kes"},
    )
    assert report.status_code == 200
    assert report.headers["content-disposition"].endswith(
        'filename="rent-arrears-report.csv"'
    )
    assert report.headers["x-report-as-of"] == "2027-01-10"
    assert report.headers["x-report-truncated"] == "false"
    rows = list(csv.DictReader(StringIO(report.content.decode("utf-8-sig"))))
    assert len(rows) == 2
    overdue_row = next(row for row in rows if row["schedule_id"] == overdue_schedule_id)
    assert overdue_row["property"] == "'=Arrears report property"
    assert overdue_row["days_overdue"] == "36"
    assert overdue_row["amount_due"] == "50000.00"
    assert overdue_row["amount_paid"] == "20000.00"
    assert overdue_row["balance"] == "30000.00"
    same_day_row = next(row for row in rows if row["due_date"].startswith("2027-01-10"))
    assert same_day_row["days_overdue"] == "0"
    assert same_day_row["balance"] == "1000.00"

    outsider_report = client.get(
        "/api/real-estate/reports/rent-arrears.csv",
        headers=outsider,
        params={"as_of_date": "2026-12-10"},
    )
    assert outsider_report.status_code == 200
    assert "Arrears report property" not in outsider_report.text
    invalid_currency = client.get(
        "/api/real-estate/reports/rent-arrears.csv",
        headers=owner,
        params={"currency": "K$S"},
    )
    assert invalid_currency.status_code == 400
    assert invalid_currency.json()["error"]["code"] == "INVALID_CURRENCY"


def test_landlord_financial_reports_preserve_currency_and_audit_expenses(
    client,
    auth_headers,
):
    owner = auth_headers("re-financial-owner@test.com")
    outsider = auth_headers("re-financial-outsider@test.com")
    client.post(
        "/api/real-estate/listings",
        headers=outsider,
        json={"title": "Private financial property", "listing_type": "rent"},
    )
    listing = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={
            "title": "Financial report property",
            "listing_type": "rent",
            "currency": "KES",
            "price": 1000,
        },
    ).json()["listing"]
    lease = client.post(
        "/api/real-estate/leases",
        headers=owner,
        json={
            "property_id": listing["id"],
            "tenant_name": "Financial Report Tenant",
            "start_date": "2026-01-01T00:00:00Z",
            "end_date": "2027-01-01T00:00:00Z",
            "rent_amount": 1000,
            "currency": "KES",
        },
    )
    assert lease.status_code == 201
    lease_id = lease.json()["lease"]["id"]
    schedule = client.post(
        "/api/real-estate/rent-schedules",
        headers=owner,
        json={
            "lease_id": lease_id,
            "period_start": "2026-12-01T00:00:00Z",
            "period_end": "2027-01-01T00:00:00Z",
            "due_date": "2026-12-05T00:00:00Z",
            "amount_due": 1000,
            "currency": "KES",
        },
    )
    assert schedule.status_code == 201
    payment = client.post(
        "/api/real-estate/rent-payments",
        headers=owner,
        json={
            "schedule_id": schedule.json()["schedule"]["id"],
            "amount": 400,
            "currency": "KES",
            "paid_at": "2026-12-06T00:00:00Z",
            "reference": "partial-payment",
        },
    )
    assert payment.status_code == 201

    expense = client.post(
        "/api/real-estate/expenses",
        headers=owner,
        json={
            "property_id": listing["id"],
            "lease_id": lease_id,
            "category": "utility",
            "amount": "125.55",
            "currency": "KES",
            "expense_date": "2026-12-07",
            "reference": "=SUM(1,1)",
        },
    )
    assert expense.status_code == 201
    expense_id = expense.json()["expense"]["id"]
    foreign_currency_expense = client.post(
        "/api/real-estate/expenses",
        headers=owner,
        json={
            "property_id": listing["id"],
            "category": "insurance",
            "amount": "10.00",
            "currency": "USD",
            "expense_date": "2026-12-08",
        },
    )
    assert foreign_currency_expense.status_code == 201
    invalid_precision = client.post(
        "/api/real-estate/expenses",
        headers=owner,
        json={
            "property_id": listing["id"],
            "category": "other",
            "amount": "1.001",
            "currency": "KES",
            "expense_date": "2026-12-08",
        },
    )
    assert invalid_precision.status_code == 400
    assert invalid_precision.json()["error"]["code"] == "INVALID_EXPENSE_AMOUNT"
    negative_expense = client.post(
        "/api/real-estate/expenses",
        headers=owner,
        json={
            "property_id": listing["id"],
            "category": "other",
            "amount": "-1.00",
            "currency": "KES",
            "expense_date": "2026-12-08",
        },
    )
    assert negative_expense.status_code == 422
    unauthorized_expense = client.post(
        "/api/real-estate/expenses",
        headers=outsider,
        json={
            "property_id": listing["id"],
            "category": "other",
            "amount": "1.00",
            "currency": "KES",
            "expense_date": "2026-12-08",
        },
    )
    assert unauthorized_expense.status_code == 403
    mismatched_lease = client.post(
        "/api/real-estate/expenses",
        headers=owner,
        json={
            "property_id": listing["id"],
            "lease_id": "not-the-property-lease",
            "category": "other",
            "amount": "1.00",
            "currency": "KES",
            "expense_date": "2026-12-08",
        },
    )
    assert mismatched_lease.status_code == 400

    summary = client.get(
        "/api/real-estate/reports/financial-summary",
        headers=owner,
        params={"start_date": "2026-12-01", "end_date": "2026-12-31"},
    )
    assert summary.status_code == 200
    totals = {row["currency"]: row for row in summary.json()["totals"]}
    assert totals["KES"]["recorded_rent_income"] == "400.00"
    assert totals["KES"]["recorded_expenses"] == "125.55"
    assert totals["KES"]["net_recorded_cash_flow"] == "274.45"
    assert totals["USD"]["recorded_rent_income"] == "0.00"
    assert totals["USD"]["recorded_expenses"] == "10.00"
    assert totals["USD"]["net_recorded_cash_flow"] == "-10.00"
    assert "no cross-currency" in summary.json()["basis"]["currency"]
    invalid_period = client.get(
        "/api/real-estate/reports/financial-summary",
        headers=owner,
        params={"start_date": "2026-12-31", "end_date": "2026-12-01"},
    )
    assert invalid_period.status_code == 400
    assert invalid_period.json()["error"]["code"] == "INVALID_REPORT_DATE_RANGE"

    portfolio = client.get(
        "/api/real-estate/reports/portfolio.csv",
        headers=owner,
        params={"start_date": "2026-12-01", "end_date": "2026-12-31"},
    )
    assert portfolio.status_code == 200
    portfolio_rows = list(csv.DictReader(StringIO(portfolio.content.decode("utf-8-sig"))))
    kes_row = next(row for row in portfolio_rows if row["currency"] == "KES")
    usd_row = next(row for row in portfolio_rows if row["currency"] == "USD")
    assert kes_row["property"] == "Financial report property"
    assert kes_row["active_lease_count"] == "1"
    assert kes_row["annualized_contract_rent"] == "12000.00"
    assert kes_row["recorded_rent_income_in_period"] == "400.00"
    assert kes_row["recorded_expenses_in_period"] == "125.55"
    assert kes_row["net_recorded_cash_flow_in_period"] == "274.45"
    assert usd_row["net_recorded_cash_flow_in_period"] == "-10.00"
    assert "Private financial property" not in portfolio.text
    expense_report = client.get(
        "/api/real-estate/reports/expenses.csv",
        headers=owner,
        params={"start_date": "2026-12-01", "end_date": "2026-12-31"},
    )
    assert expense_report.status_code == 200
    expense_rows = list(csv.DictReader(StringIO(expense_report.content.decode("utf-8-sig"))))
    utility_row = next(row for row in expense_rows if row["category"] == "utility")
    assert utility_row["reference"] == "'=SUM(1,1)"
    assert "Private financial property" not in expense_report.text

    maintenance = client.post(
        "/api/real-estate/maintenance",
        headers=owner,
        json={
            "property_id": listing["id"],
            "title": "Leaking kitchen tap",
            "description": "Replace the damaged tap.",
            "category": "plumbing",
            "urgency": "normal",
        },
    )
    assert maintenance.status_code == 201
    maintenance_id = maintenance.json()["maintenance"]["id"]
    maintenance_update = client.patch(
        f"/api/real-estate/maintenance/{maintenance_id}",
        headers=owner,
        json={
            "status": "completed",
            "cost": 55.33,
            "completion_note": "Tap replaced; owner-entered cost.",
        },
    )
    assert maintenance_update.status_code == 200
    maintenance_report = client.get(
        "/api/real-estate/reports/maintenance.csv",
        headers=owner,
        params={"start_date": "2026-12-01", "end_date": "2026-12-31"},
    )
    assert maintenance_report.status_code == 200
    maintenance_rows = list(csv.DictReader(StringIO(maintenance_report.content.decode("utf-8-sig"))))
    assert maintenance_rows[0]["recorded_cost"] == "55.33"
    assert "owner-entered; not independently verified" in maintenance_rows[0]["cost_basis"]
    assert "Private financial property" not in maintenance_report.text

    outsider_expenses = client.get("/api/real-estate/expenses", headers=outsider)
    assert outsider_expenses.status_code == 200
    assert outsider_expenses.json()["expenses"] == []
    outsider_summary = client.get(
        "/api/real-estate/reports/financial-summary",
        headers=outsider,
    )
    assert outsider_summary.status_code == 200
    assert outsider_summary.json()["totals"] == []

    voided = client.post(
        f"/api/real-estate/expenses/{expense_id}/void",
        headers=outsider,
        json={"reason": "Not authorized to void"},
    )
    assert voided.status_code == 403
    voided = client.post(
        f"/api/real-estate/expenses/{expense_id}/void",
        headers=owner,
        json={"reason": "Duplicate invoice entry"},
    )
    assert voided.status_code == 200
    assert voided.json()["expense"]["status"] == "voided"
    assert client.post(
        f"/api/real-estate/expenses/{expense_id}/void",
        headers=owner,
        json={"reason": "Attempt to void it again"},
    ).status_code == 409
    expense_history = client.get(
        f"/api/real-estate/expenses/{expense_id}/history",
        headers=owner,
    )
    assert [event["action"] for event in expense_history.json()["history"]] == [
        "recorded",
        "voided",
    ]
    active_expenses = client.get("/api/real-estate/expenses", headers=owner)
    assert all(row["id"] != expense_id for row in active_expenses.json()["expenses"])
    all_expenses = client.get(
        "/api/real-estate/expenses",
        headers=owner,
        params={"include_voided": "true"},
    )
    assert any(
        row["id"] == expense_id and row["status"] == "voided"
        for row in all_expenses.json()["expenses"]
    )
    after_void_summary = client.get(
        "/api/real-estate/reports/financial-summary",
        headers=owner,
        params={"start_date": "2026-12-01", "end_date": "2026-12-31"},
    )
    after_void_totals = {
        row["currency"]: row for row in after_void_summary.json()["totals"]
    }
    assert after_void_totals["KES"]["recorded_expenses"] == "0.00"
    assert after_void_totals["KES"]["net_recorded_cash_flow"] == "400.00"

    organization = client.post(
        "/api/organizations",
        headers=owner,
        json={
            "name": "Financial report organization",
            "slug": "financial-report-organization",
            "country": "KE",
        },
    ).json()["organization"]
    organization_id = organization["id"]
    organization_member = auth_headers("re-financial-manager@test.com")
    invitation = client.post(
        f"/api/organizations/{organization_id}/invitations",
        headers=owner,
        json={"email": "re-financial-manager@test.com", "role": "manager"},
    ).json()["invitation"]
    assert client.post(
        "/api/organizations/invitations/accept",
        headers=organization_member,
        json={"token": invitation["token"]},
    ).status_code == 200
    organization_headers = {**owner, "X-Organization-ID": organization_id}
    member_headers = {**organization_member, "X-Organization-ID": organization_id}
    organization_listing = client.post(
        "/api/real-estate/listings",
        headers=organization_headers,
        json={
            "title": "Agency financial property",
            "listing_type": "sale",
            "currency": "KES",
        },
    )
    assert organization_listing.status_code == 201
    organization_listing_id = organization_listing.json()["listing"]["id"]
    organization_expense = client.post(
        "/api/real-estate/expenses",
        headers=organization_headers,
        json={
            "property_id": organization_listing_id,
            "category": "insurance",
            "amount": "22.00",
            "currency": "USD",
            "expense_date": "2026-12-09",
        },
    )
    assert organization_expense.status_code == 201
    member_expenses = client.get(
        "/api/real-estate/expenses",
        headers=member_headers,
    )
    assert member_expenses.status_code == 200
    assert [
        row["id"] for row in member_expenses.json()["expenses"]
    ] == [organization_expense.json()["expense"]["id"]]
    member_summary = client.get(
        "/api/real-estate/reports/financial-summary",
        headers=member_headers,
    )
    assert member_summary.status_code == 200
    assert member_summary.json()["totals"] == [{
        "currency": "USD",
        "recorded_rent_income": "0.00",
        "recorded_expenses": "22.00",
        "net_recorded_cash_flow": "-22.00",
    }]
    outsider_org_expenses = client.get(
        "/api/real-estate/expenses",
        headers={**outsider, "X-Organization-ID": organization_id},
    )
    assert outsider_org_expenses.status_code == 403
    outsider_org_expense = client.post(
        "/api/real-estate/expenses",
        headers={**outsider, "X-Organization-ID": organization_id},
        json={
            "property_id": organization_listing_id,
            "category": "other",
            "amount": "1.00",
            "currency": "KES",
            "expense_date": "2026-12-09",
        },
    )
    assert outsider_org_expense.status_code == 403


def test_rent_schedules_are_owner_scoped_and_validate_payment_amount(
    client,
    auth_headers,
):
    owner = auth_headers("re-rent-schedule-owner@test.com")
    outsider = auth_headers("re-rent-schedule-outsider@test.com")

    listing = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={"title": "Schedule property", "city": "Nairobi", "listing_type": "rent", "price": 50000},
    ).json()["listing"]
    lease = client.post(
        "/api/real-estate/leases",
        headers=owner,
        json={
            "property_id": listing["id"],
            "tenant_name": "Scheduled Tenant",
            "tenant_email": "scheduled@example.com",
            "start_date": "2026-11-01T00:00:00Z",
            "end_date": "2027-10-31T00:00:00Z",
            "rent_amount": 50000,
            "currency": "KES",
            "rent_due_day": 5,
        },
    )
    assert lease.status_code == 201
    lease_id = lease.json()["lease"]["id"]

    schedule = client.post(
        "/api/real-estate/rent-schedules",
        headers=owner,
        json={
            "lease_id": lease_id,
            "period_start": "2026-12-01T00:00:00Z",
            "period_end": "2027-01-01T00:00:00Z",
            "due_date": "2026-12-05T00:00:00Z",
            "amount_due": 50000,
            "currency": "KES",
        },
    )
    assert schedule.status_code == 201
    schedule_id = schedule.json()["schedule"]["id"]

    duplicate = client.post(
        "/api/real-estate/rent-schedules",
        headers=owner,
        json={
            "lease_id": lease_id,
            "period_start": "2026-12-01T00:00:00Z",
            "period_end": "2027-01-01T00:00:00Z",
            "due_date": "2026-12-05T00:00:00Z",
            "amount_due": 50000,
            "currency": "KES",
        },
    )
    assert duplicate.status_code == 400
    assert duplicate.json()["error"]["code"] == "RENT_SCHEDULE_EXISTS"

    overpaid = client.patch(
        f"/api/real-estate/rent-schedules/{schedule_id}",
        headers=owner,
        json={"amount_paid": 60000, "status": "paid", "reference": "manual-1"},
    )
    assert overpaid.status_code == 400
    assert overpaid.json()["error"]["code"] == "INVALID_RENT_PAYMENT_AMOUNT"

    partial = client.patch(
        f"/api/real-estate/rent-schedules/{schedule_id}",
        headers=owner,
        json={"amount_paid": 20000, "status": "partial", "reference": "manual-1"},
    )
    assert partial.status_code == 200
    assert partial.json()["schedule"]["status"] == "partial"

    outsider_list = client.get(
        "/api/real-estate/rent-schedules",
        headers=outsider,
    )
    assert outsider_list.status_code == 200
    assert outsider_list.json()["schedules"] == []


def test_property_management_leases_and_maintenance_are_tenant_scoped(
    client,
    auth_headers,
):
    owner = auth_headers("re-property-owner@test.com")
    tenant = auth_headers("re-property-tenant@test.com")
    outsider = auth_headers("re-property-outsider@test.com")

    listing = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={
            "title": "Managed apartment",
            "city": "Nairobi",
            "price": 90000,
            "jalora_transaction_authorized": True,
        },
    ).json()["listing"]
    assert _transition(client, owner, listing["id"], "pending_review").status_code == 200
    assert _transition(
        client,
        owner,
        listing["id"],
        "approved",
        "Listing details reviewed",
    ).status_code == 403
    owner_id = client.get("/api/auth/me", headers=owner).json()["id"]
    from app.config import get_settings
    get_settings().real_estate_moderator_user_ids = owner_id
    assert _transition(
        client,
        owner,
        listing["id"],
        "approved",
        "Listing details reviewed",
    ).status_code == 200
    assert _transition(client, owner, listing["id"], "active").status_code == 200

    lease = client.post(
        "/api/real-estate/leases",
        headers=owner,
        json={
            "property_id": listing["id"],
            "tenant_name": "Tenant One",
            "tenant_email": "tenant-one@example.com",
            "start_date": "2026-11-01T00:00:00Z",
            "end_date": "2027-10-31T00:00:00Z",
            "rent_amount": 90000,
            "currency": "KES",
        },
    )
    assert lease.status_code == 201

    invitation = client.post(
        f"/api/real-estate/leases/{lease.json()['lease']['id']}/tenant-invitation",
        headers=owner,
    )
    assert invitation.status_code == 200, invitation.text
    claimed = client.post(
        "/api/real-estate/tenant/claim",
        headers=tenant,
        json={"token": invitation.json()["token"]},
    )
    assert claimed.status_code == 200, claimed.text

    evidence_upload = client.post(
        "/api/documents",
        headers=tenant,
        files={"file": ("leak-evidence.txt", b"Photo evidence was recorded.", "text/plain")},
    )
    assert evidence_upload.status_code == 201, evidence_upload.text
    evidence_id = evidence_upload.json()["id"]

    maintenance = client.post(
        "/api/real-estate/maintenance",
        headers=tenant,
        json={
            "property_id": listing["id"],
            "lease_id": lease.json()["lease"]["id"],
            "title": "Leaking kitchen tap",
            "description": "Water leaks continuously from the kitchen tap.",
            "category": "plumbing",
            "urgency": "high",
            "attachment_document_ids": [evidence_id],
        },
    )
    assert maintenance.status_code == 201
    maintenance_id = maintenance.json()["maintenance"]["id"]
    assert maintenance.json()["maintenance"]["lease_id"] == lease.json()["lease"]["id"]
    assert maintenance.json()["maintenance"]["category"] == "plumbing"
    assert maintenance.json()["maintenance"]["attachments"] == [{
        "id": evidence_id,
        "filename": "leak-evidence.txt",
        "mime_type": "text/plain",
    }]

    tenant_evidence = client.get(
        f"/api/real-estate/maintenance/{maintenance_id}/evidence/{evidence_id}",
        headers=tenant,
    )
    assert tenant_evidence.status_code == 200
    assert tenant_evidence.content == b"Photo evidence was recorded."
    owner_evidence = client.get(
        f"/api/real-estate/maintenance/{maintenance_id}/evidence/{evidence_id}",
        headers=owner,
    )
    assert owner_evidence.status_code == 200
    assert owner_evidence.content == b"Photo evidence was recorded."
    assert client.get(
        f"/api/real-estate/maintenance/{maintenance_id}/evidence/{evidence_id}",
        headers=outsider,
    ).status_code == 403
    unauthorized_request = client.post(
        "/api/real-estate/maintenance",
        headers=outsider,
        json={
            "property_id": listing["id"],
            "title": "Unauthorized maintenance",
            "description": "Should not be able to create a request for this property.",
        },
    )
    assert unauthorized_request.status_code == 403

    outsider_list = client.get("/api/real-estate/maintenance", headers=outsider)
    assert outsider_list.status_code == 200
    assert outsider_list.json()["maintenance"] == []

    assigned = client.patch(
        f"/api/real-estate/maintenance/{maintenance_id}",
        headers=owner,
        json={"status": "in_progress", "completion_note": "Contractor assigned."},
    )
    assert assigned.status_code == 200
    assert assigned.json()["maintenance"]["status"] == "in_progress"

    history = client.get(
        f"/api/real-estate/maintenance/{maintenance_id}/history",
        headers=owner,
    )
    assert history.status_code == 200
    assert [event["to_status"] for event in history.json()["history"]] == ["submitted", "in_progress"]

    rent = client.post(
        "/api/real-estate/rent-records",
        headers=owner,
        json={
            "lease_id": lease.json()["lease"]["id"],
            "due_date": "2026-11-05T00:00:00Z",
            "amount_due": 90000,
            "amount_received": 90000,
            "status": "paid",
            "received_at": "2026-11-04T10:00:00Z",
        },
    )
    assert rent.status_code == 201
    summary = client.get("/api/real-estate/property-management/summary", headers=owner)
    assert summary.status_code == 200
    assert summary.json()["summary"]["lease_count"] == 1
    assert summary.json()["summary"]["rent_record_count"] == 1


def test_rent_schedule_and_payment_preserve_currency_cents(client, auth_headers):
    from datetime import datetime, timedelta, timezone
    from decimal import Decimal

    from app.database.session import SessionLocal
    from app.models.real_estate import PropertyRentSchedule

    owner = auth_headers("re-money-precision-owner@test.com")
    listing = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={"title": "Money precision rental", "listing_type": "rent"},
    ).json()["listing"]
    now = datetime.now(timezone.utc)
    lease_response = client.post(
        "/api/real-estate/leases",
        headers=owner,
        json={
            "property_id": listing["id"],
            "tenant_name": "Precision Tenant",
            "start_date": (now - timedelta(days=30)).isoformat(),
            "end_date": (now + timedelta(days=335)).isoformat(),
            "rent_amount": 100.10,
        },
    )
    assert lease_response.status_code == 201, lease_response.text
    lease_id = lease_response.json()["lease"]["id"]
    schedule_response = client.post(
        "/api/real-estate/rent-schedules",
        headers=owner,
        json={
            "lease_id": lease_id,
            "period_start": now.isoformat(),
            "period_end": (now + timedelta(days=30)).isoformat(),
            "due_date": (now + timedelta(days=5)).isoformat(),
            "amount_due": 100.10,
        },
    )
    assert schedule_response.status_code == 201, schedule_response.text
    schedule_id = schedule_response.json()["schedule"]["id"]
    payment_response = client.post(
        "/api/real-estate/rent-payments",
        headers=owner,
        json={
            "schedule_id": schedule_id,
            "amount": 100.09,
            "paid_at": now.isoformat(),
        },
    )
    assert payment_response.status_code == 201, payment_response.text
    assert payment_response.json()["balance"] == 0.01

    with SessionLocal() as db:
        schedule = db.get(PropertyRentSchedule, schedule_id)
        assert schedule is not None
        assert schedule.amount_due == Decimal("100.10")
        assert schedule.amount_paid == Decimal("100.09")

    invalid_fractional_cent = client.post(
        "/api/real-estate/rent-schedules",
        headers=owner,
        json={
            "lease_id": lease_id,
            "period_start": now.isoformat(),
            "period_end": (now + timedelta(days=60)).isoformat(),
            "due_date": (now + timedelta(days=35)).isoformat(),
            "amount_due": 100.001,
        },
    )
    assert invalid_fractional_cent.status_code == 422


def test_listing_verification_evidence_review_audit_and_public_scope(
    client,
    auth_headers,
    monkeypatch,
):
    from pathlib import Path

    from app.config import get_settings
    from app.database.session import SessionLocal
    from app.models.document import Document

    owner = auth_headers("re-verification-owner@test.com")
    outsider = auth_headers("re-verification-outsider@test.com")
    reviewer = auth_headers("re-verification-reviewer@test.com")
    owner_id = client.get("/api/auth/me", headers=owner).json()["id"]
    reviewer_id = client.get("/api/auth/me", headers=reviewer).json()["id"]

    listing = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={
            "title": "Verification subject",
            "city": "Nairobi",
            "jalora_transaction_authorized": True,
        },
    ).json()["listing"]

    evidence_path = None
    with SessionLocal() as db:
        document = Document(
            user_id=owner_id,
            filename="ownership-evidence.pdf",
            mime_type="application/pdf",
            size_bytes=9,
            status="ready",
        )
        db.add(document)
        db.commit()
        document_id = document.id
        evidence_path = get_settings().upload_dir / f"{document.id}.pdf"
        evidence_path.parent.mkdir(parents=True, exist_ok=True)
        evidence_path.write_bytes(b"test-file")

    created = client.post(
        f"/api/real-estate/listings/{listing['id']}/verifications",
        headers=owner,
        json={
            "verification_type": "ownership_document_review",
            "evidence_description": "Submitted document for scoped human review.",
            "evidence_document_ids": [document_id],
        },
    )
    assert created.status_code == 201
    verification_id = created.json()["verification"]["id"]
    assert created.json()["verification"]["status"] == "PENDING"
    assert client.post(
        f"/api/real-estate/listings/{listing['id']}/verifications",
        headers=owner,
        json={
            "verification_type": "ownership_document_review",
            "evidence_description": "Duplicate request should not be opened.",
        },
    ).json()["error"]["code"] == "VERIFICATION_REQUEST_EXISTS"

    owner_list = client.get(
        f"/api/real-estate/listings/{listing['id']}/verifications",
        headers=owner,
    )
    assert owner_list.status_code == 200
    assert owner_list.json()["verifications"][0]["evidence_document_ids"] == [document_id]
    assert client.get(
        f"/api/real-estate/listings/{listing['id']}/verifications",
        headers=outsider,
    ).status_code == 403
    assert client.get(
        "/api/real-estate/verification-queue",
        headers=reviewer,
    ).status_code == 403

    monkeypatch.setattr(get_settings(), "real_estate_moderator_user_ids", reviewer_id)
    queue = client.get("/api/real-estate/verification-queue", headers=reviewer)
    assert queue.status_code == 200
    assert queue.json()["verifications"][0]["id"] == verification_id
    reviewer_file = client.get(
        f"/api/real-estate/verifications/{verification_id}/evidence/{document_id}",
        headers=reviewer,
    )
    assert reviewer_file.status_code == 200
    assert reviewer_file.content == b"test-file"
    assert client.get(
        f"/api/real-estate/verifications/{verification_id}/evidence/{document_id}",
        headers=outsider,
    ).status_code == 404
    assert _transition(client, owner, listing["id"], "pending_review").status_code == 200
    assert _transition(
        client,
        reviewer,
        listing["id"],
        "approved",
        "Listing details reviewed; ownership not verified",
    ).status_code == 200
    assert _transition(client, owner, listing["id"], "active").status_code == 200

    needs_more = client.patch(
        f"/api/real-estate/verifications/{verification_id}",
        headers=reviewer,
        json={"status": "NEEDS_MORE_INFORMATION", "note": "Provide a clearer copy."},
    )
    assert needs_more.status_code == 200
    assert needs_more.json()["verification"]["status"] == "NEEDS_MORE_INFORMATION"
    resubmitted = client.post(
        f"/api/real-estate/verifications/{verification_id}/resubmit",
        headers=owner,
        json={
            "evidence_description": "Uploaded a clearer copy for reviewer inspection.",
            "evidence_document_ids": [document_id],
        },
    )
    assert resubmitted.status_code == 200
    assert resubmitted.json()["verification"]["status"] == "PENDING"

    assert client.patch(
        f"/api/real-estate/verifications/{verification_id}",
        headers=reviewer,
        json={"status": "IN_REVIEW", "note": "Started human review."},
    ).status_code == 200
    verified = client.patch(
        f"/api/real-estate/verifications/{verification_id}",
        headers=reviewer,
        json={"status": "VERIFIED", "note": "Document reviewed for this scope only."},
    )
    assert verified.status_code == 200
    assert verified.json()["verification"]["reviewer_user_id"] == reviewer_id
    assert client.patch(
        f"/api/real-estate/verifications/{verification_id}",
        headers=owner,
        json={"status": "REJECTED", "note": "Unauthorized decision."},
    ).status_code == 403

    history = client.get(
        f"/api/real-estate/verifications/{verification_id}/history",
        headers=owner,
    )
    assert history.status_code == 200
    assert [event["to_status"] for event in history.json()["history"]] == [
        "PENDING",
        "NEEDS_MORE_INFORMATION",
        "PENDING",
        "IN_REVIEW",
        "VERIFIED",
    ]

    public_detail = client.get(
        f"/api/real-estate/listings/{listing['id']}",
        headers=outsider,
    )
    assert public_detail.status_code == 200
    verification_check = public_detail.json()["listing"]["verification_checks"][0]
    assert verification_check["verification_type"] == "ownership_document_review"
    assert verification_check["status"] == "VERIFIED"
    assert "evidence_description" not in verification_check
    assert "reviewer_user_id" not in verification_check
    assert "ownership" in public_detail.json()["listing"]["verification_disclaimer"]
    if evidence_path is not None and evidence_path.exists():
        evidence_path.unlink()


def test_property_documents_and_conversation_messages_are_participant_scoped(
    client,
    auth_headers,
):
    owner = auth_headers("re-doc-owner@test.com")
    participant = auth_headers("re-doc-participant@test.com")
    outsider = auth_headers("re-doc-outsider@test.com")
    owner_id = client.get("/api/auth/me", headers=owner).json()["id"]
    participant_id = client.get("/api/auth/me", headers=participant).json()["id"]

    listing = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={"title": "Private document listing", "city": "Nairobi"},
    ).json()["listing"]

    from app.database.session import SessionLocal
    from app.models.document import Document
    with SessionLocal() as db:
        document = Document(
            user_id=owner_id,
            filename="lease-agreement.pdf",
            mime_type="application/pdf",
            size_bytes=12,
            status="ready",
        )
        db.add(document)
        db.commit()
        document_id = document.id

    attached = client.post(
        "/api/real-estate/documents",
        headers=owner,
        json={
            "document_id": document_id,
            "category": "lease",
            "listing_id": listing["id"],
            "notes": "Private lease record",
        },
    )
    assert attached.status_code == 201
    property_document_id = attached.json()["document"]["id"]
    assert client.get(
        "/api/real-estate/documents",
        headers=outsider,
    ).json()["documents"] == []

    conversation = client.post(
        "/api/real-estate/conversations",
        headers=owner,
        json={
            "listing_id": listing["id"],
            "participant_user_id": participant_id,
            "subject": "Lease follow-up",
        },
    )
    assert conversation.status_code == 201
    conversation_id = conversation.json()["conversation"]["id"]
    sent = client.post(
        f"/api/real-estate/conversations/{conversation_id}/messages",
        headers=owner,
        json={
            "content": "The lease document is ready for review.",
            "attachment_document_ids": [document_id],
        },
    )
    assert sent.status_code == 201
    assert sent.json()["message"]["attachment_document_ids"] == [document_id]
    participant_messages = client.get(
        f"/api/real-estate/conversations/{conversation_id}/messages",
        headers=participant,
    )
    assert participant_messages.status_code == 200
    assert len(participant_messages.json()["messages"]) == 1
    assert client.get(
        f"/api/real-estate/conversations/{conversation_id}/messages",
        headers=outsider,
    ).status_code == 403

    updated = client.patch(
        f"/api/real-estate/documents/{property_document_id}",
        headers=owner,
        json={"status": "approved", "notes": "Reviewed privately"},
    )
    assert updated.status_code == 200
    assert updated.json()["document"]["status"] == "approved"


def test_saved_properties_collections_notes_and_comparison_are_user_scoped(client, auth_headers):
    owner = auth_headers("re-saved-owner@test.com")
    buyer = auth_headers("re-saved-buyer@test.com")
    other_buyer = auth_headers("re-saved-other@test.com")
    _create_agency(client, owner, "saved-property-agency")

    first = _create_published_listing(client, owner, "Apartment One", 8500000)
    second = _create_published_listing(client, owner, "Apartment Two", 9100000)
    hidden = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={"title": "Unpublished listing", "city": "Nairobi"},
    ).json()["listing"]
    assert client.post(
        "/api/real-estate/saved-properties",
        headers=buyer,
        json={"listing_id": hidden["id"]},
    ).status_code == 404

    saved_first = client.post(
        "/api/real-estate/saved-properties",
        headers=buyer,
        json={
            "listing_id": first["id"],
            "collection": "Shortlist",
            "note": "Near my workplace",
        },
    )
    assert saved_first.status_code == 201
    assert "address" not in saved_first.json()["saved_property"]["listing"]
    assert client.post(
        "/api/real-estate/saved-properties",
        headers=buyer,
        json={"listing_id": first["id"]},
    ).json()["error"]["code"] == "PROPERTY_ALREADY_SAVED"
    saved_second = client.post(
        "/api/real-estate/saved-properties",
        headers=buyer,
        json={"listing_id": second["id"]},
    )
    assert saved_second.status_code == 201

    saved_list = client.get("/api/real-estate/saved-properties", headers=buyer)
    assert saved_list.status_code == 200
    assert len(saved_list.json()["saved_properties"]) == 2
    assert client.get(
        "/api/real-estate/saved-properties",
        headers=other_buyer,
    ).json()["saved_properties"] == []

    updated = client.patch(
        f"/api/real-estate/saved-properties/{first['id']}",
        headers=buyer,
        json={"collection": "Weekend visits", "note": "Check parking availability"},
    )
    assert updated.status_code == 200
    assert updated.json()["saved_property"]["collection"] == "Weekend visits"
    assert updated.json()["saved_property"]["note"] == "Check parking availability"
    assert client.patch(
        f"/api/real-estate/saved-properties/{first['id']}",
        headers=other_buyer,
        json={"note": "Unauthorized"},
    ).status_code == 404

    comparison = client.get(
        "/api/real-estate/compare",
        headers=buyer,
        params={"listing_ids": f"{first['id']},{second['id']}"},
    )
    assert comparison.status_code == 200
    compared = comparison.json()["listings"]
    assert [row["id"] for row in compared] == [first["id"], second["id"]]
    assert [row["price"] for row in compared] == [8500000, 9100000]
    assert all("address" not in row for row in compared)
    assert client.get(
        "/api/real-estate/compare",
        headers=buyer,
        params={"listing_ids": first["id"]},
    ).json()["error"]["code"] == "INVALID_COMPARISON_SET"
    assert client.get(
        "/api/real-estate/compare",
        headers=buyer,
        params={"listing_ids": f"{first['id']},{hidden['id']}"},
    ).status_code == 404

    removed = client.delete(
        f"/api/real-estate/saved-properties/{first['id']}",
        headers=buyer,
    )
    assert removed.status_code == 200
    assert len(client.get(
        "/api/real-estate/saved-properties",
        headers=buyer,
    ).json()["saved_properties"]) == 1


def test_map_geocode_nearby_and_listing_markers(client, auth_headers):
    owner = auth_headers("re-map-owner@test.com")
    listing = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={
            "title": "Map Listing",
            "city": "Nairobi",
            "latitude": -1.286389,
            "longitude": 36.817223,
            "jalora_transaction_authorized": True,
        },
    ).json()["listing"]
    owner_id = client.get("/api/auth/me", headers=owner).json()["id"]
    from app.config import get_settings
    get_settings().real_estate_moderator_user_ids = owner_id
    get_settings().maps_provider = "mock"
    assert _transition(client, owner, listing["id"], "pending_review").status_code == 200
    assert _transition(
        client,
        owner,
        listing["id"],
        "approved",
        "Listing details reviewed",
    ).status_code == 200
    assert _transition(client, owner, listing["id"], "active").status_code == 200

    geocoded = client.post(
        "/api/real-estate/location/geocode",
        headers=owner,
        json={"location": "Nairobi"},
    )
    assert geocoded.status_code == 200
    assert geocoded.json()["location"]["provider"] == "mock"
    assert "lat" in geocoded.json()["location"]
    assert "lon" in geocoded.json()["location"]

    nearby = client.post(
        "/api/real-estate/location/nearby",
        headers=owner,
        json={"location": "Nairobi", "query": "school", "radius_km": 5},
    )
    assert nearby.status_code == 200
    assert nearby.json()["nearby"]["provider"] == "mock"
    assert len(nearby.json()["nearby"]["results"]) >= 1

    markers = client.get(
        "/api/real-estate/map/listings",
        headers=owner,
    )
    assert markers.status_code == 200
    assert listing["id"] in [row["id"] for row in markers.json()["markers"]]
    marker = next(row for row in markers.json()["markers"] if row["id"] == listing["id"])
    assert marker["latitude"] == -1.286389
    assert marker["longitude"] == 36.817223


def test_agent_profile_assignment_and_agency_inventory(client, auth_headers):
    owner = auth_headers("re-agent-owner@test.com")
    agent = auth_headers("re-agent-member@test.com")
    outsider = auth_headers("re-agent-outsider@test.com")
    organization = _create_agency(client, owner, "agent-inventory-agency")
    agent_id = client.get("/api/auth/me", headers=agent).json()["id"]
    invitation = client.post(
        f"/api/organizations/{organization['id']}/invitations",
        headers=owner,
        json={"email": "re-agent-member@test.com", "role": "member"},
    )
    assert invitation.status_code == 201
    token = invitation.json()["invitation"]["token"]
    assert client.post(
        "/api/organizations/invitations/accept",
        headers=agent,
        json={"token": token},
    ).status_code == 200

    profile = client.put(
        "/api/real-estate/agents/me/profile",
        headers=agent,
        json={
            "organization_id": organization["id"],
            "license_number": "KE-REA-123",
            "bio": "Residential property agent",
            "specializations": ["residential", "rentals"],
        },
    )
    assert profile.status_code == 200
    assert profile.json()["profile"]["verification_status"] == "unverified"
    assert profile.json()["profile"]["license_number"] == "KE-REA-123"

    listing = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={
            "title": "Assigned Agent Listing",
            "city": "Nairobi",
            "organization_id": organization["id"],
            "assigned_agent_user_id": agent_id,
        },
    )
    assert listing.status_code == 201
    assert listing.json()["listing"]["assigned_agent_user_id"] == agent_id

    inventory = client.get(
        "/api/real-estate/agency/inventory",
        headers=owner,
    )
    assert inventory.status_code == 200
    assert inventory.json()["inventory"]["total_listings"] == 1
    assert inventory.json()["inventory"]["agent_profile_count"] == 1
    assert client.get(
        "/api/real-estate/agents/me/profile",
        headers=outsider,
    ).status_code == 200
    assert client.get(
        "/api/real-estate/agency/inventory",
        headers=outsider,
    ).status_code == 403


def test_complete_listing_specs_and_disclosed_financial_fields(client, auth_headers):
    owner = auth_headers("re-complete-specs@test.com")
    created = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={
            "title": "Complete Spec Apartment",
            "listing_type": "rent",
            "property_type": "residential",
            "country": "KE",
            "city": "Nairobi",
            "price": 85000,
            "bedrooms": 3,
            "bathrooms": 2,
            "toilets": 2,
            "living_rooms": 1,
            "floors": 2,
            "area_sqm": 120,
            "land_area_sqm": 180,
            "parking_spaces": 2,
            "year_built": 2024,
            "furnishing_status": "furnished",
            "property_condition": "excellent",
            "deposit_amount": 170000,
            "service_charge": 5000,
            "payment_frequency": "monthly",
            "lease_duration": "12 months",
            "availability_date": "2026-12-01T00:00:00Z",
        },
    )
    assert created.status_code == 201
    listing = created.json()["listing"]
    assert listing["bedrooms"] == 3
    assert listing["toilets"] == 2
    assert listing["land_area_sqm"] == 180
    assert listing["deposit_amount"] == 170000
    assert listing["availability_date"] == "2026-12-01T00:00:00"

    filtered = client.get(
        "/api/real-estate/listings",
        headers=owner,
        params={
            "listing_type": "rent",
            "furnishing_status": "furnished",
            "min_land_area_sqm": 150,
        },
    )
    assert filtered.status_code == 200
    assert listing["id"] in [row["id"] for row in filtered.json()["listings"]]


def test_natural_language_property_search_reports_explicit_and_unresolved_filters(client, auth_headers):
    owner = auth_headers("re-nl-search@test.com")
    interpreted = client.post(
        "/api/real-estate/search/interpret",
        headers=owner,
        json={"message": "Find a two-bedroom apartment in Nairobi below KSh 50,000 per month with parking"},
    )
    assert interpreted.status_code == 200
    filters = interpreted.json()["filters"]
    assert filters["city"] == "Nairobi"
    assert filters["listing_type"] == "rent"
    assert filters["property_type"] == "residential"
    assert filters["bedrooms"] == 2
    assert filters["max_price"] == 50000
    assert "parking" in filters["amenities"]

    unresolved = client.post(
        "/api/real-estate/search/interpret",
        headers=owner,
        json={"message": "Find houses near hospitals"},
    )
    assert unresolved.status_code == 200
    assert unresolved.json()["unresolved_requirements"]

    africa = client.post(
        "/api/real-estate/search/interpret",
        headers=owner,
        json={"message": "Show a warehouse near Lagos below NGN 500,000 per month"},
    )
    assert africa.status_code == 200
    africa_filters = africa.json()["filters"]
    assert africa_filters["city"] == "Lagos"
    assert africa_filters["country"] == "NG"
    assert africa_filters["currency"] == "NGN"
    assert africa_filters["property_type"] == "industrial"
    assert africa_filters["listing_type"] == "rent"


def test_listing_media_upload_serving_reordering_and_owner_isolation(client, auth_headers):
    owner = auth_headers("re-media-owner@test.com")
    outsider = auth_headers("re-media-outsider@test.com")
    from io import BytesIO
    from PIL import Image
    image_buffer = BytesIO()
    Image.new("RGB", (64, 64), color=(20, 120, 90)).save(image_buffer, format="JPEG")
    valid_jpeg = image_buffer.getvalue()
    listing = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={"title": "Photograph listing", "city": "Nairobi"},
    ).json()["listing"]
    listing_id = listing["id"]

    uploaded = client.post(
        f"/api/real-estate/listings/{listing_id}/media",
        headers=owner,
        files={"file": ("living-room.jpg", valid_jpeg, "image/jpeg")},
    )
    assert uploaded.status_code == 201
    media_url = uploaded.json()["media_url"]
    assert media_url.startswith(f"/api/real-estate/listings/{listing_id}/media/")
    assert uploaded.json()["media_urls"] == [media_url]
    served = client.get(media_url, headers=owner)
    assert served.status_code == 200
    assert served.content == valid_jpeg
    valid_mp4 = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2"
    uploaded_video = client.post(
        f"/api/real-estate/listings/{listing_id}/media",
        headers=owner,
        files={"file": ("property-tour.mp4", valid_mp4, "video/mp4")},
    )
    assert uploaded_video.status_code == 201
    video_url = uploaded_video.json()["media_url"]
    served_video = client.get(video_url, headers=owner)
    assert served_video.status_code == 200
    assert served_video.headers["content-type"] == "video/mp4"
    assert served_video.content == valid_mp4
    hidden_video = client.get(video_url, headers=outsider)
    assert hidden_video.status_code == 404

    invalid_content = client.post(
        f"/api/real-estate/listings/{listing_id}/media",
        headers=owner,
        files={"file": ("not-an-image.jpg", b"not-image-content", "image/jpeg")},
    )
    assert invalid_content.status_code == 400
    assert invalid_content.json()["error"]["code"] == "INVALID_PROPERTY_MEDIA_CONTENT"
    mismatched_content = client.post(
        f"/api/real-estate/listings/{listing_id}/media",
        headers=owner,
        files={"file": ("declared-png.jpg", valid_jpeg, "image/png")},
    )
    assert mismatched_content.status_code == 400
    assert mismatched_content.json()["error"]["code"] == "PROPERTY_MEDIA_FORMAT_MISMATCH"
    invalid_video = client.post(
        f"/api/real-estate/listings/{listing_id}/media",
        headers=owner,
        files={"file": ("not-a-video.mp4", b"not-an-mp4-file", "video/mp4")},
    )
    assert invalid_video.status_code == 400
    assert invalid_video.json()["error"]["code"] == "INVALID_PROPERTY_MEDIA_CONTENT"

    listed = client.get(
        f"/api/real-estate/listings/{listing_id}",
        headers=owner,
    )
    assert listed.status_code == 200
    assert listed.json()["listing"]["media_urls"] == [media_url, video_url]

    outsider_upload = client.post(
        f"/api/real-estate/listings/{listing_id}/media",
        headers=outsider,
        files={"file": ("unauthorized.jpg", b"fake-jpeg-content", "image/jpeg")},
    )
    assert outsider_upload.status_code == 403

    reordered = client.patch(
        f"/api/real-estate/listings/{listing_id}",
        headers=owner,
        json={"media_urls": [media_url, video_url]},
    )
    assert reordered.status_code == 200

    filename = media_url.rsplit("/", 1)[1]
    deleted = client.delete(
        f"/api/real-estate/listings/{listing_id}/media/{filename}",
        headers=owner,
    )
    assert deleted.status_code == 200
    assert deleted.json()["media_urls"] == [video_url]
    deleted_video = client.delete(
        f"/api/real-estate/listings/{listing_id}/media/{video_url.rsplit('/', 1)[1]}",
        headers=owner,
    )
    assert deleted_video.status_code == 200
    assert deleted_video.json()["media_urls"] == []

    deleted_again = client.delete(
        f"/api/real-estate/listings/{listing_id}/media/{filename}",
        headers=owner,
    )
    assert deleted_again.status_code == 404


def test_listing_crud_search_and_owner_isolation(client, auth_headers):
    owner = auth_headers("re-owner@test.com")
    other = auth_headers("re-other@test.com")
    _create_agency(client, owner, "real-estate-owner-agency")

    created = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={
            "title": "Westlands Apartment",
            "listing_type": "rent",
            "property_type": "residential",
            "country": "ke",
            "currency": "kes",
            "city": "Nairobi",
            "locality": "Westlands",
            "address": "Private viewing address",
            "latitude": -1.267,
            "longitude": 36.811,
            "source_url": "https://private.example/listing",
            "price": 85000,
            "bedrooms": 2,
            "bathrooms": 2,
            "area_sqm": 70,
        },
    )
    assert created.status_code == 201
    listing = created.json()["listing"]
    assert listing["country"] == "KE"
    assert listing["currency"] == "KES"
    assert listing["status"] == "draft"

    assert _transition(client, owner, listing["id"], "pending_review").status_code == 200
    assert _transition(
        client,
        owner,
        listing["id"],
        "approved",
        "Listing details reviewed; ownership not verified",
    ).status_code == 200
    published = _transition(client, owner, listing["id"], "active")
    assert published.status_code == 200
    assert published.json()["listing"]["status"] == "active"

    search = client.get(
        "/api/real-estate/listings",
        headers=other,
        params={"country": "KE", "city": "Nairobi", "listing_type": "rent", "bedrooms": 2},
    )
    assert search.status_code == 200
    public_result = next(row for row in search.json()["listings"] if row["id"] == listing["id"])
    filtered_page = client.get(
        "/api/real-estate/listings",
        headers=other,
        params={
            "country": "KE",
            "city": "Nairobi",
            "locality": "Westlands",
            "listing_type": "rent",
            "property_type": "residential",
            "min_price": 80000,
            "max_price": 90000,
            "bedrooms": 2,
            "bathrooms": 2,
            "min_area_sqm": 60,
            "max_area_sqm": 80,
            "sort": "price_asc",
            "limit": 1,
        },
    )
    assert filtered_page.status_code == 200
    assert filtered_page.json()["total"] == 1
    assert filtered_page.json()["has_more"] is False
    assert [row["id"] for row in filtered_page.json()["listings"]] == [listing["id"]]
    empty_page = client.get(
        "/api/real-estate/listings",
        headers=other,
        params={"city": "Nairobi", "limit": 1, "offset": 1},
    )
    assert empty_page.status_code == 200
    assert empty_page.json()["total"] == 1
    assert empty_page.json()["listings"] == []

    invalid_range = client.get(
        "/api/real-estate/listings",
        headers=other,
        params={"min_price": 90000, "max_price": 80000},
    )
    assert invalid_range.status_code == 400
    assert invalid_range.json()["error"]["code"] == "INVALID_PRICE_RANGE"
    invalid_area_range = client.get(
        "/api/real-estate/listings",
        headers=other,
        params={"min_area_sqm": 100, "max_area_sqm": 50},
    )
    assert invalid_area_range.status_code == 400
    assert invalid_area_range.json()["error"]["code"] == "INVALID_AREA_RANGE"

    assert "address" not in public_result
    assert "latitude" not in public_result
    assert "longitude" not in public_result
    assert "user_id" not in public_result
    assert "source_url" not in public_result

    owner_detail = client.get(
        f"/api/real-estate/listings/{listing['id']}",
        headers=owner,
    )
    assert owner_detail.status_code == 200
    assert owner_detail.json()["listing"]["address"] == "Private viewing address"

    public_detail = client.get(
        f"/api/real-estate/listings/{listing['id']}",
        headers=other,
    )
    assert public_detail.status_code == 200
    assert "address" not in public_detail.json()["listing"]

    foreign_update = client.patch(
        f"/api/real-estate/listings/{listing['id']}",
        headers=other,
        json={"title": "Hijacked"},
    )
    assert foreign_update.status_code == 403
    assert foreign_update.json()["error"]["code"] == "NOT_ORGANIZATION_MEMBER"


def test_leads_viewings_and_saved_searches_are_owner_scoped(client, auth_headers):
    owner = auth_headers("re-crm-owner@test.com")
    prospect = auth_headers("re-prospect@test.com")
    _create_agency(client, owner, "real-estate-crm-agency")

    listing = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={
            "title": "Kilimani Townhouse",
            "listing_type": "sale",
            "property_type": "residential",
            "country": "KE",
            "currency": "KES",
            "city": "Nairobi",
            "price": 15000000,
            "jalora_transaction_authorized": True,
        },
    ).json()["listing"]
    assert _transition(client, owner, listing["id"], "pending_review").status_code == 200
    assert _transition(client, owner, listing["id"], "approved", "Agency review complete").status_code == 200
    assert _transition(client, owner, listing["id"], "active").status_code == 200

    missing_contact = client.post(
        "/api/real-estate/leads",
        headers=prospect,
        json={"listing_id": listing["id"], "name": "Amina Njeri"},
    )
    assert missing_contact.status_code == 400
    assert missing_contact.json()["error"]["code"] == "ENQUIRY_CONTACT_REQUIRED"

    lead = client.post(
        "/api/real-estate/leads",
        headers=prospect,
        json={
            "listing_id": listing["id"],
            "name": "Amina Njeri",
            "email": "amina@example.com",
            "phone": "+254700000000",
        },
    )
    assert lead.status_code == 201
    lead_id = lead.json()["lead"]["id"]

    viewing = client.post(
        "/api/real-estate/viewings",
        headers=prospect,
        json={
            "listing_id": listing["id"],
            "lead_id": lead_id,
            "scheduled_at": "2026-12-01T10:30:00Z",
            "notes": "Morning visit",
        },
    )
    assert viewing.status_code == 201
    viewing_id = viewing.json()["viewing"]["id"]
    assert viewing.json()["viewing"]["requested_by_user_id"]

    conflict = client.post(
        "/api/real-estate/viewings",
        headers=prospect,
        json={
            "listing_id": listing["id"],
            "lead_id": lead_id,
            "scheduled_at": "2026-12-01T11:00:00Z",
        },
    )
    assert conflict.status_code == 400
    assert conflict.json()["error"]["code"] == "VIEWING_CONFLICT"

    owner_viewings = client.get("/api/real-estate/viewings", headers=owner)
    assert owner_viewings.status_code == 200
    assert viewing_id in [row["id"] for row in owner_viewings.json()["viewings"]]
    prospect_viewings = client.get("/api/real-estate/viewings", headers=prospect)
    assert prospect_viewings.status_code == 200
    assert viewing_id in [row["id"] for row in prospect_viewings.json()["viewings"]]
    owner_confirm = client.patch(
        f"/api/real-estate/viewings/{viewing_id}",
        headers=owner,
        json={"status": "confirmed"},
    )
    assert owner_confirm.status_code == 200
    buyer_cancel = client.patch(
        f"/api/real-estate/viewings/{viewing_id}",
        headers=prospect,
        json={"status": "cancelled"},
    )
    assert buyer_cancel.status_code == 200
    assert buyer_cancel.json()["viewing"]["status"] == "cancelled"

    foreign_leads = client.get("/api/real-estate/leads", headers=prospect)
    assert foreign_leads.status_code == 200
    assert foreign_leads.json()["leads"] == []

    saved = client.post(
        "/api/real-estate/saved-searches",
        headers=prospect,
        json={
            "name": "Nairobi apartments",
            "filters": {"city": "Nairobi", "bedrooms": 2},
        },
    )
    assert saved.status_code == 201
    searches = client.get("/api/real-estate/saved-searches", headers=prospect)
    assert searches.status_code == 200
    assert searches.json()["searches"][0]["name"] == "Nairobi apartments"


def test_agency_staff_can_schedule_internal_viewing_for_draft_listing(client, auth_headers):
    owner = auth_headers("re-draft-viewing-owner@test.com")
    agent = auth_headers("re-draft-viewing-agent@test.com")
    outsider = auth_headers("re-draft-viewing-outsider@test.com")
    organization = _create_agency(client, owner, "draft-viewing-agency")
    invitation = client.post(
        f"/api/organizations/{organization['id']}/invitations",
        headers=owner,
        json={"email": "re-draft-viewing-agent@test.com", "role": "member"},
    )
    assert invitation.status_code == 201
    accepted = client.post(
        "/api/organizations/invitations/accept",
        headers=agent,
        json={"token": invitation.json()["invitation"]["token"]},
    )
    assert accepted.status_code == 200

    listing = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={"title": "Agency-only draft viewing", "city": "Nairobi"},
    )
    assert listing.status_code == 201
    listing_id = listing.json()["listing"]["id"]
    scheduled = client.post(
        "/api/real-estate/viewings",
        headers=agent,
        json={
            "listing_id": listing_id,
            "scheduled_at": "2027-01-03T10:00:00Z",
            "notes": "Internal agency viewing plan.",
        },
    )
    assert scheduled.status_code == 201

    outsider_attempt = client.post(
        "/api/real-estate/viewings",
        headers=outsider,
        json={
            "listing_id": listing_id,
            "scheduled_at": "2027-01-04T10:00:00Z",
        },
    )
    assert outsider_attempt.status_code == 403
    assert outsider_attempt.json()["error"]["code"] == "LISTING_NOT_PUBLIC"


def test_agency_public_enquiry_to_offer_and_authorized_follow_up(
    client,
    auth_headers,
    monkeypatch,
):
    from app.config import get_settings

    owner = auth_headers("re-agency-workflow-owner@test.com")
    agent = auth_headers("re-agency-workflow-agent@test.com")
    prospect = auth_headers("re-agency-workflow-prospect@test.com")
    outsider = auth_headers("re-agency-workflow-outsider@test.com")
    organization = _create_agency(client, owner, "agency-public-workflow")
    invitation = client.post(
        f"/api/organizations/{organization['id']}/invitations",
        headers=owner,
        json={"email": "re-agency-workflow-agent@test.com", "role": "member"},
    )
    assert invitation.status_code == 201
    assert client.post(
        "/api/organizations/invitations/accept",
        headers=agent,
        json={"token": invitation.json()["invitation"]["token"]},
    ).status_code == 200
    owner_id = client.get("/api/auth/me", headers=owner).json()["id"]
    agent_id = client.get("/api/auth/me", headers=agent).json()["id"]
    monkeypatch.setattr(get_settings(), "real_estate_moderator_user_ids", owner_id)

    created = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={
            "title": "Agency public workflow property",
            "city": "Nairobi",
            "listing_type": "sale",
            "price": 8500000,
            "jalora_transaction_authorized": True,
        },
    )
    assert created.status_code == 201
    listing_id = created.json()["listing"]["id"]
    assert _transition(client, owner, listing_id, "pending_review").status_code == 200
    assert _transition(
        client,
        owner,
        listing_id,
        "approved",
        "Controlled test moderation.",
    ).status_code == 200
    assert _transition(client, owner, listing_id, "active").status_code == 200

    enquiry = client.post(
        "/api/real-estate/leads",
        headers=prospect,
        json={
            "listing_id": listing_id,
            "name": "Public Workflow Buyer",
            "email": "public-buyer@example.test",
            "phone": "+254700000001",
        },
    )
    assert enquiry.status_code == 201
    lead_id = enquiry.json()["lead"]["id"]

    viewing = client.post(
        "/api/real-estate/viewings",
        headers=prospect,
        json={
            "listing_id": listing_id,
            "lead_id": lead_id,
            "scheduled_at": "2027-01-05T10:00:00Z",
            "notes": "Buyer requested a morning viewing.",
        },
    )
    assert viewing.status_code == 201
    viewing_id = viewing.json()["viewing"]["id"]
    owner_leads = client.get("/api/real-estate/leads", headers=owner)
    assert next(row for row in owner_leads.json()["leads"] if row["id"] == lead_id)["stage"] == "viewing"
    confirmed = client.patch(
        f"/api/real-estate/viewings/{viewing_id}",
        headers=agent,
        json={"status": "confirmed"},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["viewing"]["status"] == "confirmed"

    offer = client.post(
        "/api/real-estate/offers",
        headers=agent,
        json={
            "listing_id": listing_id,
            "lead_id": lead_id,
            "buyer_name": "Public Workflow Buyer",
            "amount": 8200000,
            "currency": "KES",
            "terms": "Subject to buyer review.",
        },
    )
    assert offer.status_code == 201
    assert offer.json()["offer"]["lead_id"] == lead_id
    owner_leads = client.get("/api/real-estate/leads", headers=owner)
    assert next(row for row in owner_leads.json()["leads"] if row["id"] == lead_id)["stage"] == "offer"

    follow_up = client.post(
        f"/api/real-estate/leads/{lead_id}/activities",
        headers=agent,
        json={
            "activity_type": "call",
            "content": "Confirmed the buyer is ready to review the offer.",
        },
    )
    assert follow_up.status_code == 201
    activities = client.get(
        f"/api/real-estate/leads/{lead_id}/activities",
        headers=owner,
    )
    assert activities.status_code == 200
    assert activities.json()["activities"][0]["actor_user_id"] == agent_id
    assert activities.json()["activities"][0]["content"] == follow_up.json()["activity"]["content"]
    assert client.post(
        f"/api/real-estate/leads/{lead_id}/activities",
        headers=outsider,
        json={"activity_type": "email", "content": "Unauthorized follow-up."},
    ).status_code == 403


def test_viewing_cannot_be_linked_to_another_users_lead(client, auth_headers, monkeypatch):
    from app.config import get_settings

    owner = auth_headers("re-viewing-listing-owner@test.com")
    prospect = auth_headers("re-viewing-lead-owner@test.com")
    outsider = auth_headers("re-viewing-outsider@test.com")
    owner_id = client.get("/api/auth/me", headers=owner).json()["id"]
    monkeypatch.setattr(get_settings(), "real_estate_moderator_user_ids", owner_id)

    listing = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={
            "title": "Standalone listing",
            "city": "Nairobi",
            "jalora_transaction_authorized": True,
        },
    ).json()["listing"]
    assert _transition(client, owner, listing["id"], "pending_review").status_code == 200
    assert _transition(
        client,
        owner,
        listing["id"],
        "approved",
        "Listing details reviewed",
    ).status_code == 200
    assert _transition(client, owner, listing["id"], "active").status_code == 200

    lead = client.post(
        "/api/real-estate/leads",
        headers=prospect,
        json={
            "listing_id": listing["id"],
            "name": "Prospect",
            "email": "prospect@example.com",
        },
    )
    assert lead.status_code == 201
    response = client.post(
        "/api/real-estate/viewings",
        headers=outsider,
        json={
            "listing_id": listing["id"],
            "lead_id": lead.json()["lead"]["id"],
            "scheduled_at": "2026-12-01T10:30:00Z",
        },
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "LEAD_NOT_FOUND"


def test_organization_listing_is_mutable_only_by_org_member(client, auth_headers):
    owner = auth_headers("re-org-owner@test.com")
    member = auth_headers("re-org-member@test.com")
    outsider = auth_headers("re-org-outsider@test.com")

    organization = client.post(
        "/api/organizations",
        headers=owner,
        json={"name": "Tenant Agency", "slug": "tenant-agency", "country": "KE"},
    ).json()["organization"]
    invitation = client.post(
        f"/api/organizations/{organization['id']}/invitations",
        headers=owner,
        json={"email": "re-org-member@test.com", "role": "manager"},
    ).json()["invitation"]
    assert client.post(
        "/api/organizations/invitations/accept",
        headers=member,
        json={"token": invitation["token"]},
    ).status_code == 200

    listing = client.post(
        "/api/real-estate/listings",
        headers={**owner, "X-Organization-ID": organization["id"]},
        json={
            "title": "Organization listing",
            "country": "KE",
            "currency": "KES",
            "city": "Mombasa",
            "jalora_transaction_authorized": True,
        },
    )
    assert listing.status_code == 201
    listing_id = listing.json()["listing"]["id"]
    assert _transition(
        client,
        {**owner, "X-Organization-ID": organization["id"]},
        listing_id,
        "pending_review",
    ).status_code == 200
    member_review = _transition(
        client,
        {**member, "X-Organization-ID": organization["id"]},
        listing_id,
        "approved",
        "Manager review attempt",
    )
    assert member_review.status_code == 403
    assert member_review.json()["error"]["code"] == "INSUFFICIENT_ORGANIZATION_ROLE"
    assert _transition(
        client,
        {**owner, "X-Organization-ID": organization["id"]},
        listing_id,
        "approved",
        "Agency owner approval",
    ).status_code == 200
    assert _transition(
        client,
        {**owner, "X-Organization-ID": organization["id"]},
        listing_id,
        "active",
    ).status_code == 200

    member_update = client.patch(
        f"/api/real-estate/listings/{listing_id}",
        headers={**member, "X-Organization-ID": organization["id"]},
        json={"title": "Manager update"},
    )
    assert member_update.status_code == 200

    member_consent_update = client.patch(
        f"/api/real-estate/listings/{listing_id}",
        headers={**member, "X-Organization-ID": organization["id"]},
        json={"jalora_transaction_authorized": False},
    )
    assert member_consent_update.status_code == 403
    assert member_consent_update.json()["error"]["code"] == "INSUFFICIENT_ORGANIZATION_ROLE"

    outsider_update = client.patch(
        f"/api/real-estate/listings/{listing_id}",
        headers={**outsider, "X-Organization-ID": organization["id"]},
        json={"title": "Unauthorized update"},
    )
    assert outsider_update.status_code == 403


def test_offers_and_deals_follow_owner_and_tenant_policy(client, auth_headers):
    owner = auth_headers("re-offer-owner@test.com")
    outsider = auth_headers("re-offer-outsider@test.com")
    listing = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={
            "title": "Offer listing",
            "country": "KE",
            "currency": "KES",
            "price": 9000000,
        },
    ).json()["listing"]
    unrelated_listing = client.post(
        "/api/real-estate/listings",
        headers=owner,
        json={"title": "Unrelated offer lead listing", "price": 1000000},
    ).json()["listing"]
    unrelated_lead = client.post(
        "/api/real-estate/leads",
        headers=owner,
        json={
            "listing_id": unrelated_listing["id"],
            "name": "Unrelated buyer",
            "email": "unrelated-buyer@example.com",
        },
    ).json()["lead"]
    mismatched_offer = client.post(
        "/api/real-estate/offers",
        headers=owner,
        json={
            "listing_id": listing["id"],
            "lead_id": unrelated_lead["id"],
            "buyer_name": "Unrelated buyer",
            "amount": 8500000,
            "currency": "KES",
        },
    )
    assert mismatched_offer.status_code == 404
    assert mismatched_offer.json()["error"]["code"] == "LEAD_NOT_FOUND"

    offer = client.post(
        "/api/real-estate/offers",
        headers=owner,
        json={
            "listing_id": listing["id"],
            "buyer_name": "Buyer One",
            "amount": 8500000,
            "currency": "KES",
            "terms": "Subject to title verification",
        },
    )
    assert offer.status_code == 201
    offer_id = offer.json()["offer"]["id"]

    foreign_offer = client.patch(
        f"/api/real-estate/offers/{offer_id}",
        headers=outsider,
        json={"status": "accepted"},
    )
    assert foreign_offer.status_code == 403

    accepted = client.patch(
        f"/api/real-estate/offers/{offer_id}",
        headers=owner,
        json={"status": "accepted"},
    )
    assert accepted.status_code == 200

    history = client.get(
        f"/api/real-estate/offers/{offer_id}/history",
        headers=owner,
    )
    assert history.status_code == 200
    assert [event["to_status"] for event in history.json()["history"]] == [
        "draft",
        "accepted",
    ]
    assert client.get(
        f"/api/real-estate/offers/{offer_id}/history",
        headers=outsider,
    ).status_code == 403

    deal = client.post(
        "/api/real-estate/deals",
        headers=owner,
        json={"listing_id": listing["id"], "offer_id": offer_id},
    )
    assert deal.status_code == 201
    deal_id = deal.json()["deal"]["id"]

    closing = client.patch(
        f"/api/real-estate/deals/{deal_id}",
        headers=owner,
        json={"status": "closing", "stage_notes": "Prepare transfer documents"},
    )
    assert closing.status_code == 409
    assert closing.json()["error"]["code"] == "INVALID_DEAL_STATUS_TRANSITION"
    history = client.get(
        f"/api/real-estate/deals/{deal_id}/history",
        headers=owner,
    )
    assert history.status_code == 200
    assert [event["to_status"] for event in history.json()["history"]] == ["negotiation"]


def test_sale_deal_document_requires_bilateral_review_and_executed_copy(
    client,
    auth_headers,
    monkeypatch,
):
    from io import BytesIO

    from app.config import get_settings
    from app.database.session import SessionLocal
    from app.models.document import Document
    from app.services.document_service import MAX_BYTES_BY_EXTENSION
    from pypdf import PdfWriter

    seller = auth_headers("re-sale-doc-seller@test.com")
    buyer = auth_headers("re-sale-doc-buyer@test.com")
    outsider = auth_headers("re-sale-doc-outsider@test.com")
    seller_id = client.get("/api/auth/me", headers=seller).json()["id"]
    monkeypatch.setattr(get_settings(), "real_estate_moderator_user_ids", seller_id)
    listing = _create_published_listing(
        client,
        seller,
        "Bilateral sale document property",
        9000000,
    )
    lead = client.post(
        "/api/real-estate/leads",
        headers=buyer,
        json={
            "listing_id": listing["id"],
            "name": "E2E Sale Buyer",
            "email": "re-sale-doc-buyer@test.com",
        },
    )
    assert lead.status_code == 201
    lead_id = lead.json()["lead"]["id"]
    offer = client.post(
        "/api/real-estate/offers",
        headers=seller,
        json={
            "listing_id": listing["id"],
            "lead_id": lead_id,
            "buyer_name": "E2E Sale Buyer",
            "amount": 8750000,
            "currency": "KES",
            "terms": "Subject to independent title review",
        },
    )
    assert offer.status_code == 201
    offer_id = offer.json()["offer"]["id"]
    deal = client.post(
        "/api/real-estate/deals",
        headers=seller,
        json={"listing_id": listing["id"], "offer_id": offer_id},
    )
    assert deal.status_code == 201
    deal_id = deal.json()["deal"]["id"]

    assert client.get("/api/real-estate/deals", headers=buyer).json()["deals"][0]["id"] == deal_id
    assert client.get(
        f"/api/real-estate/deals/{deal_id}/documents",
        headers=outsider,
    ).status_code == 404
    premature_draft = client.post(
        f"/api/real-estate/deals/{deal_id}/documents",
        headers=seller,
        json={"title": "Agreement"},
    )
    assert premature_draft.status_code == 409
    assert premature_draft.json()["error"]["code"] == "SALE_DOCUMENT_PREREQUISITES_NOT_MET"

    accepted = client.patch(
        f"/api/real-estate/offers/{offer_id}",
        headers=seller,
        json={"status": "accepted"},
    )
    assert accepted.status_code == 200
    draft = client.post(
        f"/api/real-estate/deals/{deal_id}/documents",
        headers=seller,
        json={
            "title": "Sale Agreement Draft",
            "additional_terms": "Completion date to be agreed by the parties",
        },
    )
    assert draft.status_code == 201
    document_id = draft.json()["document"]["id"]
    draft_content = draft.json()["document"]["content"]
    assert "KES 8750000.00" in draft_content
    assert "NOT LEGAL ADVICE" in draft_content
    assert "does not confirm payment or settlement" in draft_content
    assert client.post(
        f"/api/real-estate/deals/{deal_id}/documents/{document_id}/review",
        headers=buyer,
        json={"status": "approved", "note": "Review before submission"},
    ).status_code == 409
    assert client.post(
        f"/api/real-estate/deals/{deal_id}/documents/{document_id}/submit",
        headers=outsider,
    ).status_code == 404
    submitted = client.post(
        f"/api/real-estate/deals/{deal_id}/documents/{document_id}/submit",
        headers=seller,
    )
    assert submitted.status_code == 200
    assert submitted.json()["document"]["status"] == "submitted"
    assert client.patch(
        f"/api/real-estate/deals/{deal_id}",
        headers=seller,
        json={"status": "closing"},
    ).status_code == 409
    assert client.post(
        f"/api/real-estate/deals/{deal_id}/documents/{document_id}/review",
        headers=seller,
        json={"status": "approved", "note": "Seller cannot bypass buyer review"},
    ).status_code == 409

    buyer_review = client.post(
        f"/api/real-estate/deals/{deal_id}/documents/{document_id}/review",
        headers=buyer,
        json={"status": "approved", "note": "Buyer reviewed the draft"},
    )
    assert buyer_review.status_code == 200
    assert buyer_review.json()["document"]["status"] == "counterparty_approved"
    seller_review = client.post(
        f"/api/real-estate/deals/{deal_id}/documents/{document_id}/review",
        headers=seller,
        json={"status": "approved", "note": "Seller approves the reviewed draft"},
    )
    assert seller_review.status_code == 200
    assert seller_review.json()["document"]["status"] == "approved"
    closing = client.patch(
        f"/api/real-estate/deals/{deal_id}",
        headers=seller,
        json={"status": "closing", "stage_notes": "Independent closing steps pending"},
    )
    assert closing.status_code == 200
    assert client.patch(
        f"/api/real-estate/deals/{deal_id}",
        headers=outsider,
        json={"stage_notes": "Unauthorized"},
    ).status_code == 403
    assert client.patch(
        f"/api/real-estate/deals/{deal_id}",
        headers=seller,
        json={"status": "closed"},
    ).status_code == 409
    wrong_mime_document_id = None
    with SessionLocal() as db:
        wrong_mime = Document(
            user_id=seller_id,
            filename="not-a-pdf.txt",
            mime_type="text/plain",
            size_bytes=4,
            status="ready",
        )
        db.add(wrong_mime)
        db.commit()
        wrong_mime_document_id = wrong_mime.id
    wrong_file = client.post(
        f"/api/real-estate/deals/{deal_id}/documents/{document_id}/executed-copy",
        headers=seller,
        json={"document_id": wrong_mime_document_id},
    )
    assert wrong_file.status_code == 400
    assert wrong_file.json()["error"]["code"] == "EXECUTED_COPY_MUST_BE_PDF"
    invalid_upload = client.post(
        f"/api/real-estate/deals/{deal_id}/documents/{document_id}/executed-copy/upload",
        headers=seller,
        files={"file": ("executed-copy.txt", b"not a PDF", "text/plain")},
    )
    assert invalid_upload.status_code == 400
    assert invalid_upload.json()["error"]["code"] == "EXECUTED_COPY_MUST_BE_PDF"
    malformed_pdf = client.post(
        f"/api/real-estate/deals/{deal_id}/documents/{document_id}/executed-copy/upload",
        headers=seller,
        files={"file": ("malformed.pdf", b"%PDF-1.4 test", "application/pdf")},
    )
    assert malformed_pdf.status_code == 400
    assert malformed_pdf.json()["error"]["code"] == "INVALID_PDF"
    unauthorized_upload = client.post(
        f"/api/real-estate/deals/{deal_id}/documents/{document_id}/executed-copy/upload",
        headers=outsider,
        files={
            "file": (
                "executed-sale-agreement.pdf",
                b"%PDF-1.4 test",
                "application/pdf",
            ),
        },
    )
    assert unauthorized_upload.status_code == 404
    pdf_buffer = BytesIO()
    pdf_writer = PdfWriter()
    pdf_writer.add_blank_page(width=612, height=792)
    pdf_writer.write(pdf_buffer)
    pdf_content = pdf_buffer.getvalue()
    with monkeypatch.context() as patch:
        patch.setitem(MAX_BYTES_BY_EXTENSION, ".pdf", len(pdf_content) - 1)
        oversized_upload = client.post(
            f"/api/real-estate/deals/{deal_id}/documents/{document_id}/executed-copy/upload",
            headers=seller,
            files={
                "file": (
                    "executed-sale-agreement.pdf",
                    pdf_content,
                    "application/pdf",
                ),
            },
        )
    assert oversized_upload.status_code == 400
    assert oversized_upload.json()["error"]["code"] == "FILE_TOO_LARGE"
    attached = client.post(
        f"/api/real-estate/deals/{deal_id}/documents/{document_id}/executed-copy/upload",
        headers=seller,
        files={
            "file": (
                "executed-sale-agreement.pdf",
                pdf_content,
                "application/pdf",
            ),
        },
    )
    assert attached.status_code == 200
    executed_document_id = attached.json()["document"]["executed_copy_document_id"]
    assert executed_document_id
    assert client.get(
        f"/api/real-estate/deals/{deal_id}/documents/{document_id}/executed-copy",
        headers=buyer,
    ).content == pdf_content
    assert client.get(
        f"/api/real-estate/deals/{deal_id}/documents/{document_id}/executed-copy",
        headers=outsider,
    ).status_code == 404
    closed = client.patch(
        f"/api/real-estate/deals/{deal_id}",
        headers=seller,
        json={"status": "closed"},
    )
    assert closed.status_code == 200
    assert "not verified" in closed.json()["deal"]["completion_notice"]
    deal_history = client.get(
        f"/api/real-estate/deals/{deal_id}/history",
        headers=buyer,
    )
    assert [event["to_status"] for event in deal_history.json()["history"]] == [
        "negotiation",
        "documents",
        "closing",
        "closed",
    ]
    assert closing.json()["deal"]["status"] == "closing"
