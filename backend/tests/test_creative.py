"""Tests for Jalora Creative Studio backend APIs."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


def test_visualization_generates_owned_csv_or_svg_assets(client, auth_headers):
    headers = auth_headers("creative-viz@test.com")
    table = client.post(
        "/api/creative/visualize",
        headers=headers,
        json={
            "chart_type": "table",
            "title": "Rental comparison",
            "labels": ["Nairobi", "Mombasa"],
            "series": [
                {"name": "Rent", "values": [50000, 45000]},
                {"name": "Deposit", "values": [100000, 90000]},
            ],
        },
    )
    assert table.status_code == 200
    assert table.json()["kind"] == "table"
    asset = table.json()["asset"]
    assert asset["file_type"] == "text"
    assert asset["filename"].endswith(".csv")

    chart = client.post(
        "/api/creative/visualize",
        headers=headers,
        json={
            "chart_type": "bar",
            "title": "Monthly income",
            "labels": ["Jan", "Feb"],
            "series": [{"name": "Income", "values": [120000, 150000]}],
        },
    )
    assert chart.status_code == 200
    assert chart.json()["kind"] == "bar"
    assert chart.json()["asset"]["file_type"] == "image"
    assert chart.json()["asset"]["filename"].endswith(".svg")

    chart3d = client.post(
        "/api/creative/visualize",
        headers=headers,
        json={
            "chart_type": "3d_line",
            "title": "3D actual-data projection",
            "labels": ["Q1", "Q2", "Q3", "Q4"],
            "series": [
                {"name": "Income", "values": [120, 150, 140, 180]},
                {"name": "Expenses", "values": [80, 95, 110, 100]},
            ],
        },
    )
    assert chart3d.status_code == 200
    assert chart3d.json()["kind"] == "3d_line"
    assert chart3d.json()["asset"]["file_type"] == "text"
    assert chart3d.json()["asset"]["filename"].endswith("_data.json")


def test_csv_visualization_ingestion_preserves_columns_missing_and_owner(
    client,
    auth_headers,
):
    headers = auth_headers("creative-csv@test.com")
    uploaded = client.post(
        "/api/creative/visualize/csv",
        headers=headers,
        files={"file": (
            "sales.csv",
            b"Month,Income,Expenses\nJan,120,80\nFeb,150,\nMar,140,110",
            "text/csv",
        )},
    )
    assert uploaded.status_code == 200
    data = uploaded.json()
    assert data["row_count"] == 3
    assert data["column_count"] == 3
    assert data["labels"] == ["Jan", "Feb", "Mar"]
    assert data["columns"][1]["type"] == "number"
    assert data["columns"][2]["missing"] == 1
    assert data["asset"]["file_type"] == "text"
    assert data["asset"]["filename"].endswith(".csv")

    analyzed = client.post(
        "/api/creative/visualize/analyze",
        headers=headers,
        json={"asset_id": data["asset"]["id"]},
    )
    assert analyzed.status_code == 200
    analysis = analyzed.json()
    assert analysis["row_count"] == 3
    income = next(column for column in analysis["summaries"] if column["name"] == "Income")
    assert income["minimum"] == 120
    assert income["maximum"] == 150
    assert income["mean"] == 136.66666666666666


def test_stock_search_reports_missing_provider_honestly(client, auth_headers):
    headers = auth_headers("creative-stock-missing@test.com")
    response = client.get(
        "/api/creative/stock/search",
        headers=headers,
        params={"query": "sunset over Nairobi", "kind": "image", "per_page": 12},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "STOCK_PROVIDER_UNAVAILABLE"


@pytest.mark.asyncio
async def test_trend_grounder_resolves_kenya_president_without_claiming_live_certainty(monkeypatch):
    from app.services.creative.trend_grounder import resolve_grounding

    async def fake_search(_query, max_results=5):
        from app.services.search_service import SearchResult
        return [SearchResult(
            title="President of Kenya",
            url="https://www.president.go.ke/",
            snippet="Official government source",
        )]

    monkeypatch.setattr(
        "app.services.creative.trend_grounder.search",
        fake_search,
    )
    result = await resolve_grounding(
        "Create a synthetic image of the current President of Kenya dancing",
    )
    assert result["grounded"] is True
    assert result["entity"] == "William Ruto"
    assert result["source"] == "https://www.president.go.ke/"
    assert "synthetic" in result["policy"].lower()


def test_3d_generation_reports_missing_provider_without_claiming_success(client, auth_headers):
    headers = auth_headers("creative-3d-missing-provider@test.com")
    response = client.post(
        "/api/creative/generate/3d",
        headers=headers,
        json={"prompt": "A low-poly matatu", "style": "stylized"},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "THREE_D_PROVIDER_NOT_CONFIGURED"


def test_3d_asset_validation_is_format_and_owner_scoped(client, auth_headers):
    owner = auth_headers("creative-3d-owner@test.com")
    other = auth_headers("creative-3d-other@test.com")
    project = client.post(
        "/api/creative/projects",
        headers=owner,
        json={"title": "3D test project", "project_type": "mixed"},
    )
    assert project.status_code == 201
    project_id = project.json()["project"]["id"]
    upload = client.post(
        f"/api/creative/projects/{project_id}/assets",
        headers=owner,
        files={"file": ("model.glb", b"glTF-small-valid-looking-content", "model/gltf-binary")},
        data={"filename": "model.glb"},
    )
    assert upload.status_code in {200, 201}
    asset_id = upload.json()["asset"]["id"]
    valid = client.post(
        "/api/creative/3d/validate",
        headers=owner,
        json={"asset_id": asset_id},
    )
    assert valid.status_code == 200
    assert valid.json()["format"] == "glb"
    assert valid.json()["generation_available"] is False
    denied = client.post(
        "/api/creative/3d/validate",
        headers=other,
        json={"asset_id": asset_id},
    )
    assert denied.status_code == 403


def test_creative_projects_flow(client: TestClient, auth_headers, monkeypatch):
    headers = auth_headers()
    planner_options = []

    async def fake_plan_edits(instruction: str, **kwargs):
        planner_options.append(kwargs)
        return {
            "ops": [],
            "planner": "test",
            "errors": [],
            "explanation": "Deterministic test plan.",
        }

    def no_image_provider(*_args, **_kwargs):
        from app.services.creative import CreativeEngineError

        raise CreativeEngineError(
            "No AI image provider is configured.",
            "AI_IMAGE_GENERATION_UNAVAILABLE",
        )

    from app.services.creative import ai_editor, providers

    monkeypatch.setattr(ai_editor, "plan_edits", fake_plan_edits)
    monkeypatch.setattr(providers, "generate_ai_image", no_image_provider)

    # 1. List projects (initially empty)
    res = client.get("/api/creative/projects", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    assert isinstance(data["projects"], list)

    # 2. Create project
    res = client.post("/api/creative/projects", json={
        "title": "Test Cinematic Project",
        "description": "Automated test project",
        "project_type": "video",
    }, headers=headers)
    assert res.status_code == 201
    proj_data = res.json()
    assert proj_data["success"] is True
    proj_id = proj_data["project"]["id"]
    assert proj_id is not None

    # 3. Get project detail
    res = client.get(f"/api/creative/projects/{proj_id}", headers=headers)
    assert res.status_code == 200
    detail = res.json()
    assert detail["success"] is True
    assert detail["project"]["title"] == "Test Cinematic Project"
    assert len(detail["project"]["tracks"]) >= 3

    # 4. Without a configured AI provider, return an explicitly labeled local
    #    fallback rather than leaving Creative Studio without an asset.
    from app.services.creative import providers
    from app.services.creative.providers import GenOutput

    def local_fallback(_self, _request):
        from PIL import Image
        import io
        import numpy as np

        values = np.indices((64, 64)).sum(axis=0).astype("uint8") * 2
        image = Image.fromarray(
            np.stack([values, values // 2, 255 - values], axis=-1)
        )
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return [GenOutput(
            buffer.getvalue(), ".png", "image/png",
            {"ai": False, "provider": "local", "model": "procedural-test"},
        )]

    monkeypatch.setattr(providers.LocalImageProvider, "generate", local_fallback)
    res = client.post("/api/creative/generate/image", json={
        "prompt": "Futuristic cityscape at night",
        "aspect_ratio": "16:9",
    }, headers=headers)
    assert res.status_code == 200
    assert res.json()["asset"]["file_type"] == "image"
    assert res.json()["asset"]["metadata"]["ai"] is False
    assert res.json()["fallback"]["to"] == "local-procedural"

    # 5. AI Edit action respects local-model-only preference
    saved_settings = client.patch(
        "/api/settings", headers=headers, json={"local_model_only": True},
    )
    assert saved_settings.status_code == 200
    res = client.post("/api/creative/ai-edit", json={
        "project_id": proj_id,
        "instruction": "Add animated captions",
    }, headers=headers)
    assert res.status_code == 200
    ai_data = res.json()
    assert ai_data["success"] is True
    assert planner_options[-1]["require_private"] is True

    # 6. Templates
    res = client.get("/api/creative/templates", headers=headers)
    assert res.status_code == 200
    tpl_data = res.json()
    assert tpl_data["success"] is True
    assert len(tpl_data["templates"]) > 0


def test_image_generation_runs_as_job_and_returns_owned_media_url(
    client, auth_headers, monkeypatch,
):
    import io
    import time

    import numpy as np
    from PIL import Image

    from app.services.creative import CreativeEngineError, providers
    from app.services.creative.providers import GenOutput

    headers = auth_headers("creative-image-job@test.com")

    def unavailable(*_args, **_kwargs):
        raise CreativeEngineError(
            "No configured AI image provider is available.",
            "AI_IMAGE_GENERATION_UNAVAILABLE",
        )

    def local_fallback(_self, _request):
        pixels = np.indices((64, 64)).sum(axis=0).astype("uint8") * 2
        image = Image.fromarray(
            np.stack([pixels, pixels // 2, 255 - pixels], axis=-1)
        )
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return [GenOutput(
            buffer.getvalue(), ".png", "image/png",
            {"ai": False, "provider": "local", "model": "procedural-test"},
        )]

    monkeypatch.setattr(providers, "generate_ai_image", unavailable)
    monkeypatch.setattr(providers.LocalImageProvider, "generate", local_fallback)
    queued = client.post(
        "/api/creative/generate/image/jobs",
        headers=headers,
        json={
            "prompt": "A test landscape",
            "generation_mode": "stylized_3d",
            "resolution": "2k",
        },
    )
    assert queued.status_code == 202
    job_id = queued.json()["job"]["id"]

    deadline = time.monotonic() + 5
    job = queued.json()["job"]
    while time.monotonic() < deadline and job["status"] not in {"completed", "failed"}:
        time.sleep(0.025)
        response = client.get(
            f"/api/creative/generation-jobs/{job_id}", headers=headers,
        )
        assert response.status_code == 200
        job = response.json()["job"]

    assert job["status"] == "completed", job.get("error_message")
    output = job["outputs"][0]
    assert output["url"].startswith("/api/creative/files/")
    assert output["meta"]["ai"] is False
    assert output["meta"]["generation"]["generation_mode"] == "stylized_3d"
    media = client.get(output["url"], headers=headers)
    assert media.status_code == 200
    assert media.content.startswith(b"\x89PNG")


def test_local_video_fallback_generates_mp4(monkeypatch):
    import io

    from PIL import Image

    from app.services.creative.providers import (
        GenOutput,
        GenRequest,
        LocalImageProvider,
        LocalVideoProvider,
    )

    def fake_local_image(_self, _request):
        image = Image.new("RGB", (32, 32), color=(32, 96, 144))
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return [GenOutput(buffer.getvalue(), ".png", "image/png", {"ai": False})]

    monkeypatch.setattr(LocalImageProvider, "generate", fake_local_image)
    outputs = LocalVideoProvider().generate(
        GenRequest(
            kind="video",
            prompt="A short ocean scene",
            aspect_ratio="4:5",
            duration=0.1,
        )
    )

    assert len(outputs) == 1
    assert outputs[0].extension == ".mp4"
    assert outputs[0].data[4:8] == b"ftyp"
    assert outputs[0].meta["ai"] is False


def test_video_generation_runs_as_job_and_returns_owned_media_url(
    client, auth_headers, monkeypatch,
):
    import time

    from app.services.creative import providers
    from app.services.creative.providers import GenOutput

    headers = auth_headers("creative-video-job@test.com")

    def fake_local_video(_self, _request, progress=None):
        if progress:
            progress(0.5)
        return [GenOutput(
            b"small-test-video",
            ".mp4",
            "video/mp4",
            {"ai": False, "provider": "local-motion", "model": "test"},
        )]

    monkeypatch.setattr(providers.LocalVideoProvider, "generate", fake_local_video)
    queued = client.post(
        "/api/creative/generate/video",
        headers=headers,
        json={
            "prompt": "A calm ocean scene",
            "generation_mode": "stylized_3d",
            "resolution": "2k",
            "fps": 24,
            "include_audio": False,
        },
    )
    assert queued.status_code == 202
    job_id = queued.json()["job"]["id"]

    deadline = time.monotonic() + 5
    job = queued.json()["job"]
    while time.monotonic() < deadline and job["status"] not in {"completed", "failed"}:
        time.sleep(0.025)
        response = client.get(
            f"/api/creative/generation-jobs/{job_id}", headers=headers,
        )
        assert response.status_code == 200
        job = response.json()["job"]

    assert job["status"] == "completed", job.get("error_message")
    output = job["outputs"][0]
    assert output["url"].startswith("/api/creative/files/")
    assert output["meta"]["generation"]["generation_mode"] == "stylized_3d"
    media = client.get(output["url"], headers=headers)
    assert media.status_code == 200
    assert media.content == b"small-test-video"


def test_auto_local_image_uses_fast_fallback_on_cpu_only(monkeypatch):
    from types import SimpleNamespace

    from app.services.creative import model_registry, providers
    from app.services.creative.providers import GenOutput, GenRequest, LocalImageProvider

    expected = GenOutput(b"procedural-image", ".png", "image/png", {"ai": False})
    monkeypatch.setattr(providers, "get_settings", lambda: SimpleNamespace(
        image_local_device="auto",
    ))
    monkeypatch.setattr(model_registry, "can_load_torch", lambda: True)
    monkeypatch.setattr(model_registry, "can_load_diffusers", lambda: True)
    monkeypatch.setattr(model_registry, "get_device_torch", lambda *_args: "cpu")
    monkeypatch.setattr(
        LocalImageProvider, "_procedural_generate", lambda _self, _request: [expected],
    )

    result = LocalImageProvider().generate(
        GenRequest(kind="image", prompt="A sample scene"),
    )

    assert result == [expected]


def test_shared_project_viewer_cannot_mutate_project_or_timeline(client, auth_headers):
    owner_headers = auth_headers("creative-owner@test.com")
    viewer_headers = auth_headers("creative-viewer@test.com")
    owner_id = client.get("/api/auth/me", headers=owner_headers).json()["id"]
    viewer_id = client.get("/api/auth/me", headers=viewer_headers).json()["id"]
    project_response = client.post(
        "/api/creative/projects",
        headers=owner_headers,
        json={"title": "Shared but read-only"},
    )
    assert project_response.status_code == 201
    project_id = project_response.json()["project"]["id"]

    from app.database.session import SessionLocal
    from app.models.creative import CreativeProjectShare
    import uuid

    with SessionLocal() as db:
        db.add(CreativeProjectShare(
            id=uuid.uuid4().hex,
            project_id=project_id,
            owner_id=owner_id,
            shared_with_user_id=viewer_id,
            shared_with_email="creative-viewer@test.com",
            role="viewer",
            token=None,
        ))
        db.commit()

    viewed = client.get(
        f"/api/creative/projects/{project_id}",
        headers=viewer_headers,
    )
    assert viewed.status_code == 200
    changed = client.patch(
        f"/api/creative/projects/{project_id}",
        headers=viewer_headers,
        json={"title": "Unauthorized edit"},
    )
    assert changed.status_code == 403
    assert changed.json()["error"]["code"] == "PROJECT_EDIT_FORBIDDEN"
    added_track = client.post(
        f"/api/creative/projects/{project_id}/tracks",
        headers=viewer_headers,
        json={"track_index": 9, "track_type": "video"},
    )
    assert added_track.status_code == 403

    owner_project = client.get(
        f"/api/creative/projects/{project_id}",
        headers=owner_headers,
    ).json()["project"]
    assert owner_project["title"] == "Shared but read-only"
    assert len(owner_project["tracks"]) == len(viewed.json()["project"]["tracks"])


def test_active_editor_share_can_update_project(client, auth_headers):
    owner_headers = auth_headers("creative-editor-owner@test.com")
    editor_headers = auth_headers("creative-editor@test.com")
    owner_id = client.get("/api/auth/me", headers=owner_headers).json()["id"]
    editor_id = client.get("/api/auth/me", headers=editor_headers).json()["id"]
    project_response = client.post(
        "/api/creative/projects",
        headers=owner_headers,
        json={"title": "Editable shared project"},
    )
    project_id = project_response.json()["project"]["id"]

    from app.database.session import SessionLocal
    from app.models.creative import CreativeProjectShare
    import uuid

    with SessionLocal() as db:
        db.add(CreativeProjectShare(
            id=uuid.uuid4().hex,
            project_id=project_id,
            owner_id=owner_id,
            shared_with_user_id=editor_id,
            shared_with_email="creative-editor@test.com",
            role="editor",
            token=None,
        ))
        db.commit()

    updated = client.patch(
        f"/api/creative/projects/{project_id}",
        headers=editor_headers,
        json={"title": "Editor update"},
    )
    assert updated.status_code == 200
    assert updated.json()["project"]["title"] == "Editor update"


def test_expired_creative_share_is_not_authorized(client, auth_headers):
    owner_headers = auth_headers("expired-share-owner@test.com")
    recipient_headers = auth_headers("expired-share-recipient@test.com")
    owner_id = client.get("/api/auth/me", headers=owner_headers).json()["id"]
    recipient_id = client.get("/api/auth/me", headers=recipient_headers).json()["id"]
    project_response = client.post(
        "/api/creative/projects",
        headers=owner_headers,
        json={"title": "Expired share"},
    )
    project_id = project_response.json()["project"]["id"]

    from datetime import datetime, timedelta, timezone
    from app.database.session import SessionLocal
    from app.models.creative import CreativeProjectShare
    import uuid

    with SessionLocal() as db:
        db.add(CreativeProjectShare(
            id=uuid.uuid4().hex,
            project_id=project_id,
            owner_id=owner_id,
            shared_with_user_id=recipient_id,
            shared_with_email="expired-share-recipient@test.com",
            role="editor",
            token=None,
            expires_at=datetime.now(timezone.utc).replace(tzinfo=None)
            - timedelta(seconds=1),
        ))
        db.commit()

    response = client.get(
        f"/api/creative/projects/{project_id}",
        headers=recipient_headers,
    )
    assert response.status_code == 404


def test_project_cannot_reference_another_users_brand_kit(client, auth_headers):
    owner_headers = auth_headers("brand-owner@test.com")
    other_headers = auth_headers("brand-other@test.com")
    other_user_id = client.get("/api/auth/me", headers=other_headers).json()["id"]

    from app.database.session import SessionLocal
    from app.models.creative import BrandKit
    import uuid

    brand_kit_id = uuid.uuid4().hex
    with SessionLocal() as db:
        db.add(BrandKit(
            id=brand_kit_id,
            user_id=other_user_id,
            name="Private brand",
        ))
        db.commit()

    created = client.post(
        "/api/creative/projects",
        headers=owner_headers,
        json={"title": "Attempted cross-user brand", "brand_kit_id": brand_kit_id},
    )
    assert created.status_code == 404
    assert created.json()["error"]["code"] == "BRAND_KIT_NOT_FOUND"

    project_id = client.post(
        "/api/creative/projects",
        headers=owner_headers,
        json={"title": "Owned project"},
    ).json()["project"]["id"]
    updated = client.patch(
        f"/api/creative/projects/{project_id}",
        headers=owner_headers,
        json={"brand_kit_id": brand_kit_id},
    )
    assert updated.status_code == 404
    assert updated.json()["error"]["code"] == "BRAND_KIT_NOT_FOUND"


def test_template_cannot_reference_another_users_asset(client, auth_headers):
    owner_headers = auth_headers("template-owner@test.com")
    other_headers = auth_headers("template-asset-owner@test.com")
    other_user_id = client.get("/api/auth/me", headers=other_headers).json()["id"]

    from app.database.session import SessionLocal
    from app.models.creative import MediaAsset
    import uuid

    asset_id = uuid.uuid4().hex
    with SessionLocal() as db:
        db.add(MediaAsset(
            id=asset_id,
            user_id=other_user_id,
            filename="private.png",
            file_path="creative/private.png",
            file_type="image",
            source="upload",
            size_bytes=1,
        ))
        db.commit()

    response = client.post(
        "/api/creative/templates",
        headers=owner_headers,
        json={
            "title": "Foreign asset template",
            "template_data": {
                "tracks": [{
                    "track_type": "video",
                    "name": "Video",
                    "clips": [{"asset_id": asset_id}],
                }],
            },
        },
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "NOT_OWNER"


def test_creative_share_role_is_restricted_to_viewer_or_editor(client, auth_headers):
    owner_headers = auth_headers("share-role@test.com")
    project_response = client.post(
        "/api/creative/projects",
        headers=owner_headers,
        json={"title": "Role validation"},
    )
    project_id = project_response.json()["project"]["id"]
    response = client.post(
        f"/api/creative/projects/{project_id}/shares",
        headers=owner_headers,
        json={"shared_with_email": "recipient@example.com", "role": "owner"},
    )
    assert response.status_code == 422


def test_creative_share_acceptance_binds_existing_recipient(client, auth_headers):
    owner_headers = auth_headers("share-owner@test.com")
    recipient_headers = auth_headers("share-recipient@test.com")
    recipient_id = client.get("/api/auth/me", headers=recipient_headers).json()["id"]
    project = client.post(
        "/api/creative/projects",
        headers=owner_headers,
        json={"title": "Accepted share"},
    ).json()["project"]

    invitation = client.post(
        f"/api/creative/projects/{project['id']}/shares",
        headers=owner_headers,
        json={"shared_with_email": "share-recipient@test.com", "role": "editor"},
    )
    assert invitation.status_code == 201
    share = invitation.json()["share"]
    assert share["shared_with_user_id"] == recipient_id

    accepted = client.post(
        "/api/creative/shares/accept",
        headers=recipient_headers,
        json={"token": share["token"]},
    )
    assert accepted.status_code == 200
    assert accepted.json()["project"]["id"] == project["id"]
    readable = client.get(
        f"/api/creative/projects/{project['id']}",
        headers=recipient_headers,
    )
    assert readable.status_code == 200


def test_creative_share_acceptance_rejects_wrong_account(client, auth_headers):
    owner_headers = auth_headers("share-owner-wrong@test.com")
    recipient_headers = auth_headers("share-recipient-wrong@test.com")
    project = client.post(
        "/api/creative/projects",
        headers=owner_headers,
        json={"title": "Private share"},
    ).json()["project"]
    invitation = client.post(
        f"/api/creative/projects/{project['id']}/shares",
        headers=owner_headers,
        json={"shared_with_email": "somebody-else@test.com", "role": "viewer"},
    )
    assert invitation.status_code == 201

    accepted = client.post(
        "/api/creative/shares/accept",
        headers=recipient_headers,
        json={"token": invitation.json()["share"]["token"]},
    )
    assert accepted.status_code == 400
    assert accepted.json()["error"]["code"] == "SHARE_FORBIDDEN"


def test_timeline_save_rejects_foreign_track_and_asset_references(client, auth_headers):
    owner_headers = auth_headers("timeline-owner@test.com")
    other_headers = auth_headers("timeline-other@test.com")
    other_user_id = client.get("/api/auth/me", headers=other_headers).json()["id"]
    own_project = client.post(
        "/api/creative/projects",
        headers=owner_headers,
        json={"title": "Owner timeline"},
    ).json()["project"]
    other_project = client.post(
        "/api/creative/projects",
        headers=other_headers,
        json={"title": "Other timeline"},
    ).json()["project"]
    foreign_track_id = other_project["tracks"][0]["id"]

    from app.database.session import SessionLocal
    from app.models.creative import MediaAsset
    import uuid

    foreign_asset_id = uuid.uuid4().hex
    with SessionLocal() as db:
        db.add(MediaAsset(
            id=foreign_asset_id,
            user_id=other_user_id,
            project_id=other_project["id"],
            filename="private.png",
            file_path="creative/private.png",
            file_type="image",
            source="upload",
            size_bytes=1,
        ))
        db.commit()

    foreign_track = client.put(
        f"/api/creative/projects/{own_project['id']}/timeline",
        headers=owner_headers,
        json={
            "tracks": [{"id": "local-track", "track_index": 0, "track_type": "video"}],
            "clips": [{"track_id": foreign_track_id}],
        },
    )
    assert foreign_track.status_code == 400
    assert foreign_track.json()["error"]["code"] == "INVALID_TRACK"

    foreign_asset = client.put(
        f"/api/creative/projects/{own_project['id']}/timeline",
        headers=owner_headers,
        json={
            "tracks": [{
                "id": "local-track",
                "track_index": 0,
                "track_type": "video",
                "clips": [{"asset_id": foreign_asset_id}],
            }],
            "clips": [],
        },
    )
    assert foreign_asset.status_code == 403
    assert foreign_asset.json()["error"]["code"] == "NOT_OWNER"

    owner_project = client.get(
        f"/api/creative/projects/{own_project['id']}",
        headers=owner_headers,
    ).json()["project"]
    assert len(owner_project["tracks"]) == len(own_project["tracks"])
