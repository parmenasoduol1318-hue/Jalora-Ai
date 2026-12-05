"""Organization membership and tenant isolation regressions."""
from __future__ import annotations


def test_create_invite_accept_and_cross_org_denial(client, auth_headers):
    owner = auth_headers("org-owner@test.com")
    member = auth_headers("org-member@test.com")
    outsider = auth_headers("org-outsider@test.com")

    created = client.post(
        "/api/organizations",
        headers=owner,
        json={"name": "Nairobi Properties", "slug": "Nairobi_Properties", "country": "KE"},
    )
    assert created.status_code == 201
    organization = created.json()["organization"]
    assert organization["slug"] == "nairobi-properties"

    listed = client.get("/api/organizations", headers=owner)
    assert listed.status_code == 200
    assert organization["id"] in [row["id"] for row in listed.json()["organizations"]]

    invitation = client.post(
        f"/api/organizations/{organization['id']}/invitations",
        headers=owner,
        json={"email": "org-member@test.com", "role": "manager", "expires_in_days": 7},
    )
    assert invitation.status_code == 201
    token = invitation.json()["invitation"]["token"]

    accepted = client.post(
        "/api/organizations/invitations/accept",
        headers=member,
        json={"token": token},
    )
    assert accepted.status_code == 200
    assert accepted.json()["organization_id"] == organization["id"]

    members = client.get(
        f"/api/organizations/{organization['id']}/members",
        headers=member,
    )
    assert members.status_code == 200
    assert len(members.json()["members"]) == 2

    outsider_listing = client.post(
        "/api/real-estate/listings",
        headers={**outsider, "X-Organization-ID": organization["id"]},
        json={"title": "Forbidden tenant listing", "country": "KE"},
    )
    assert outsider_listing.status_code == 403
    assert outsider_listing.json()["error"]["code"] == "NOT_ORGANIZATION_MEMBER"


def test_owner_can_limit_member_role_but_owner_role_is_protected(client, auth_headers):
    owner = auth_headers("role-owner@test.com")
    member = auth_headers("role-member@test.com")

    organization = client.post(
        "/api/organizations",
        headers=owner,
        json={"name": "Role Agency", "slug": "role-agency", "country": "KE"},
    ).json()["organization"]
    invitation = client.post(
        f"/api/organizations/{organization['id']}/invitations",
        headers=owner,
        json={"email": "role-member@test.com", "role": "member"},
    ).json()["invitation"]
    assert client.post(
        "/api/organizations/invitations/accept",
        headers=member,
        json={"token": invitation["token"]},
    ).status_code == 200

    members = client.get(
        f"/api/organizations/{organization['id']}/members",
        headers=owner,
    ).json()["members"]
    member_row = next(row for row in members if row["user_id"] != client.get("/api/auth/me", headers=owner).json()["id"])
    protected = client.patch(
        f"/api/organizations/{organization['id']}/members/{member_row['id']}",
        headers=member,
        json={"role": "admin"},
    )
    assert protected.status_code == 403

    demoted = client.patch(
        f"/api/organizations/{organization['id']}/members/{member_row['id']}",
        headers=owner,
        json={"role": "viewer"},
    )
    assert demoted.status_code == 200
    assert demoted.json()["membership"]["role"] == "viewer"


def test_organization_profile_invitations_status_removal_and_audit(client, auth_headers):
    owner = auth_headers("org-lifecycle-owner@test.com")
    member = auth_headers("org-lifecycle-member@test.com")

    organization = client.post(
        "/api/organizations",
        headers=owner,
        json={"name": "Agency Lifecycle", "slug": "agency-lifecycle", "country": "KE"},
    ).json()["organization"]
    organization_id = organization["id"]

    profile = client.patch(
        f"/api/organizations/{organization_id}",
        headers=owner,
        json={
            "name": "Agency Lifecycle Holdings",
            "country": "KE",
            "business_type": "real_estate_agency",
            "description": "Authorized property management and agency services.",
        },
    )
    assert profile.status_code == 200
    assert profile.json()["organization"]["business_type"] == "real_estate_agency"

    invitation = client.post(
        f"/api/organizations/{organization_id}/invitations",
        headers=owner,
        json={"email": "org-lifecycle-member@test.com", "role": "member", "expires_in_days": 7},
    )
    assert invitation.status_code == 201
    invitation_id = invitation.json()["invitation"]["id"]

    listed = client.get(
        f"/api/organizations/{organization_id}/invitations",
        headers=owner,
    )
    assert listed.status_code == 200
    assert listed.json()["invitations"][0]["status"] == "pending"

    cancelled = client.post(
        f"/api/organizations/{organization_id}/invitations/{invitation_id}/cancel",
        headers=owner,
    )
    assert cancelled.status_code == 200

    resent = client.post(
        f"/api/organizations/{organization_id}/invitations/{invitation_id}/resend",
        headers=owner,
        json={"email": "org-lifecycle-member@test.com", "role": "manager", "expires_in_days": 7},
    )
    assert resent.status_code == 200
    token = resent.json()["invitation"]["token"]

    accepted = client.post(
        "/api/organizations/invitations/accept",
        headers=member,
        json={"token": token},
    )
    assert accepted.status_code == 200

    members = client.get(
        f"/api/organizations/{organization_id}/members",
        headers=owner,
    ).json()["members"]
    member_row = next(row for row in members if row["user_id"] != client.get("/api/auth/me", headers=owner).json()["id"])

    suspended = client.patch(
        f"/api/organizations/{organization_id}/members/{member_row['id']}/status",
        headers=owner,
        json={"status": "suspended"},
    )
    assert suspended.status_code == 200
    assert suspended.json()["membership"]["status"] == "suspended"

    removed = client.delete(
        f"/api/organizations/{organization_id}/members/{member_row['id']}",
        headers=owner,
    )
    assert removed.status_code == 200
    assert removed.json()["removed_membership_id"] == member_row["id"]

    removed_access = client.post(
        "/api/real-estate/listings",
        headers={**member, "X-Organization-ID": organization_id},
        json={"title": "Removed member must not create listing", "listing_type": "rent", "city": "Nairobi"},
    )
    assert removed_access.status_code == 403
    assert removed_access.json()["error"]["code"] == "NOT_ORGANIZATION_MEMBER"

    audit = client.get(
        f"/api/organizations/{organization_id}/audit",
        headers=owner,
    )
    assert audit.status_code == 200
    actions = {event["action"] for event in audit.json()["events"]}
    assert "organization.profile.updated" in actions
    assert "organization.member.status.updated" in actions
    assert "organization.member.removed" in actions


def test_duplicate_expired_wrong_account_and_owner_transfer_safeguards(client, auth_headers):
    owner = auth_headers("org-transfer-owner@test.com")
    target = auth_headers("org-transfer-target@test.com")
    wrong = auth_headers("org-transfer-wrong@test.com")

    organization = client.post(
        "/api/organizations",
        headers=owner,
        json={"name": "Transfer Agency", "slug": "transfer-agency", "country": "KE"},
    ).json()["organization"]
    organization_id = organization["id"]

    first = client.post(
        f"/api/organizations/{organization_id}/invitations",
        headers=owner,
        json={"email": "org-transfer-target@test.com", "role": "member", "expires_in_days": 7},
    )
    assert first.status_code == 201
    token = first.json()["invitation"]["token"]

    duplicate = client.post(
        f"/api/organizations/{organization_id}/invitations",
        headers=owner,
        json={"email": "org-transfer-target@test.com", "role": "member", "expires_in_days": 7},
    )
    assert duplicate.status_code == 400
    assert duplicate.json()["error"]["code"] == "INVITATION_PENDING"

    wrong_accept = client.post(
        "/api/organizations/invitations/accept",
        headers=wrong,
        json={"token": token},
    )
    assert wrong_accept.status_code == 403
    assert wrong_accept.json()["error"]["code"] == "INVITATION_FORBIDDEN"

    accepted = client.post(
        "/api/organizations/invitations/accept",
        headers=target,
        json={"token": token},
    )
    assert accepted.status_code == 200

    repeat = client.post(
        "/api/organizations/invitations/accept",
        headers=target,
        json={"token": token},
    )
    assert repeat.status_code == 400
    assert repeat.json()["error"]["code"] == "INVITATION_INACTIVE"

    members = client.get(
        f"/api/organizations/{organization_id}/members",
        headers=owner,
    ).json()["members"]
    owner_row = next(row for row in members if row["role"] == "owner")
    target_row = next(row for row in members if row["user_id"] != owner_row["user_id"])

    suspended = client.patch(
        f"/api/organizations/{organization_id}/members/{target_row['id']}/status",
        headers=owner,
        json={"status": "suspended"},
    )
    assert suspended.status_code == 200

    blocked_transfer = client.post(
        f"/api/organizations/{organization_id}/ownership/transfer",
        headers=owner,
        json={"membership_id": target_row["id"], "confirmation": "TRANSFER_OWNER"},
    )
    assert blocked_transfer.status_code == 400
    assert blocked_transfer.json()["error"]["code"] == "OWNER_TARGET_INACTIVE"

    reinstated = client.patch(
        f"/api/organizations/{organization_id}/members/{target_row['id']}/status",
        headers=owner,
        json={"status": "active"},
    )
    assert reinstated.status_code == 200

    transferred = client.post(
        f"/api/organizations/{organization_id}/ownership/transfer",
        headers=owner,
        json={"membership_id": target_row["id"], "confirmation": "TRANSFER_OWNER"},
    )
    assert transferred.status_code == 200
    assert transferred.json()["new_owner_user_id"] == target_row["user_id"]
    assert transferred.json()["previous_owner_role"] == "admin"


def test_invitation_delivery_status_and_member_search_pagination(client, auth_headers):
    owner = auth_headers("org-pagination-owner@test.com")
    member = auth_headers("org-pagination-member@test.com")

    organization = client.post(
        "/api/organizations",
        headers=owner,
        json={"name": "Pagination Agency", "slug": "pagination-agency", "country": "KE"},
    ).json()["organization"]
    organization_id = organization["id"]

    invitation = client.post(
        f"/api/organizations/{organization_id}/invitations",
        headers=owner,
        json={"email": "org-pagination-member@test.com", "role": "manager", "expires_in_days": 7},
    )
    assert invitation.status_code == 201
    delivery = invitation.json()["invitation"]
    assert delivery["delivery_status"] in {"delivered", "not_delivered_mock", "failed"}

    listed = client.get(
        f"/api/organizations/{organization_id}/invitations",
        headers=owner,
    )
    assert listed.status_code == 200
    assert listed.json()["invitations"][0]["delivery_status"] == delivery["delivery_status"]

    accepted = client.post(
        "/api/organizations/invitations/accept",
        headers=member,
        json={"token": delivery["token"]},
    )
    assert accepted.status_code == 200

    paged = client.get(
        f"/api/organizations/{organization_id}/members?search=pagination-member&status=active&role=manager&limit=1&offset=0",
        headers=owner,
    )
    assert paged.status_code == 200
    assert paged.json()["total"] == 1
    assert paged.json()["limit"] == 1
    assert paged.json()["members"][0]["email"] == "org-pagination-member@test.com"
