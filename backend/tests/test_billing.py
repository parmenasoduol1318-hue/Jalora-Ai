"""Sandbox commercial plan and usage metering regressions."""
from __future__ import annotations


def test_plans_subscription_and_usage_are_sandbox_only(client, auth_headers):
    headers = auth_headers("billing@test.com")

    plans = client.get("/api/billing/plans", headers=headers)
    assert plans.status_code == 200
    assert plans.json()["billing_mode"] == "sandbox"
    assert plans.json()["live_charges_enabled"] is False
    codes = {row["code"] for row in plans.json()["plans"]}
    assert {"free", "professional", "enterprise"} <= codes

    activated = client.post(
        "/api/billing/subscription/sandbox",
        headers=headers,
        json={"plan_code": "professional"},
    )
    assert activated.status_code == 200
    assert activated.json()["subscription"]["plan_code"] == "professional"
    assert activated.json()["subscription"]["live_charges_enabled"] is False

    recorded = client.post(
        "/api/billing/usage",
        headers=headers,
        json={"metric": "ai_requests", "units": 3, "source": "chat"},
    )
    assert recorded.status_code == 201

    summary = client.get("/api/billing/usage?metric=ai_requests", headers=headers)
    assert summary.status_code == 200
    row = next(item for item in summary.json()["usage"] if item["metric"] == "ai_requests")
    assert row["units"] == 3
