"""AI generation endpoints: capabilities, sync image/audio, async video/jobs."""
from __future__ import annotations

import time
import uuid
import csv
import io
import html
import math
import json
import httpx
from collections import defaultdict
from pathlib import Path

from fastapi import APIRouter, Depends, File, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.creative._helpers import (
    editable_project,
    owned_asset,
    persist_bytes,
    require_creative,
    serialize_asset,
    serialize_generation_job,
)
from app.api.creative._schemas import (
    AudioGenerationRequest,
    ImageGenerationRequest,
    ThreeDGenerationRequest,
    VideoGenerationRequest,
)
from app.api.deps import get_current_user
from app.config import Settings, get_settings
from app.database.session import get_db
from app.errors import BadRequestError, NotFoundError, TooManyRequestsError
from app.models.creative import GenerationJob
from app.models.user import User
from app.services.creative import CreativeEngineError, image_engine, jobs, providers, storage
from app.services.creative.trend_grounder import resolve_grounding

router = APIRouter(dependencies=[Depends(require_creative)])

# Error codes that trigger a fallback to the local engine.
# Imported from providers to keep a single source of truth.
from app.services.creative.providers import FALLBACK_CODES as _FALLBACK_CODES

# In-memory per-user rate-limit windows for image generation.
# (Production with multiple workers should back this with Redis.)
_image_rate_buckets: dict[str, list[float]] = defaultdict(list)


class VisualizationSeries(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    values: list[float]


class VisualizationRequest(BaseModel):
    chart_type: str = Field(pattern="^(table|bar|line|pie|scatter|area|3d_line|3d_scatter|3d_surface)$")
    title: str = Field(default="Untitled visualization", max_length=255)
    labels: list[str] = Field(default_factory=list, max_length=500)
    series: list[VisualizationSeries] = Field(default_factory=list, max_length=20)
    project_id: str | None = Field(default=None, max_length=36)



@router.get("/capabilities")
def capabilities(settings: Settings = Depends(get_settings)):
    registry = providers.capability_registry(settings)
    defaults = {
        "image": providers.resolve_provider("image", None, settings).name,
        "video": providers.resolve_provider("video", None, settings).name,
        "audio": providers.resolve_provider("audio", None, settings).name,
    }
    return {
        "success": True,
        "enabled": settings.creative_enabled,
        "providers": registry,
        "defaults": defaults,
        "limits": {
            "max_upload_mb": settings.creative_max_upload_mb,
            "max_render_seconds": settings.creative_max_render_seconds,
            "jobs_concurrency": settings.creative_jobs_concurrency,
            "stt_model": settings.creative_stt_model,
            "image_rate_limit_per_min": settings.image_rate_limit_per_min,
            "image_cost_cap_usd": settings.image_cost_cap_usd,
        },
        "filters": image_engine.list_filters(),
    }


@router.post("/trends/resolve")
async def resolve_trend(payload: dict, user: User = Depends(get_current_user)):
    prompt = str(payload.get("prompt") or "").strip()
    if not prompt:
        raise BadRequestError("prompt is required.", "TREND_PROMPT_REQUIRED")
    return {"success": True, "grounding": await resolve_grounding(prompt)}


@router.get("/stock/search")
def search_stock_media(
    query: str,
    kind: str = "image",
    per_page: int = 12,
    settings: Settings = Depends(get_settings),
):
    """Search Pexels or Pixabay for royalty-free media without storing provider keys."""
    query = query.strip()
    if not query:
        raise BadRequestError("query is required.", "STOCK_QUERY_REQUIRED")
    per_page = max(1, min(per_page, 40))
    kind = kind.lower()
    if kind not in {"image", "video"}:
        raise BadRequestError("kind must be image or video.", "STOCK_KIND_INVALID")

    provider = None
    items: list[dict] = []
    if settings.pexels_api_key:
        provider = "pexels"
        headers = {"Authorization": settings.pexels_api_key}
        if kind == "image":
            url = "https://api.pexels.com/v1/search"
            response = httpx.get(
                url, headers=headers,
                params={"query": query, "per_page": per_page},
                timeout=20,
            )
            if response.status_code == 200:
                items = [
                    {
                        "id": str(photo["id"]),
                        "type": "image",
                        "title": photo.get("alt") or "Pexels image",
                        "thumbnail": (photo.get("src") or {}).get("medium"),
                        "url": (photo.get("src") or {}).get("original"),
                        "provider": "pexels",
                        "license": "Pexels license",
                    }
                    for photo in (response.json().get("photos") or [])
                ]
        else:
            response = httpx.get(
                "https://api.pexels.com/videos/search",
                headers=headers,
                params={"query": query, "per_page": per_page},
                timeout=20,
            )
            if response.status_code == 200:
                items = []
                for video in response.json().get("videos") or []:
                    files = video.get("video_files") or []
                    playable = next(
                        (item.get("link") for item in files if item.get("link")),
                        None,
                    )
                    image = video.get("image")
                    items.append({
                        "id": str(video["id"]),
                        "type": "video",
                        "title": f"Pexels video {video['id']}",
                        "thumbnail": image,
                        "url": playable,
                        "provider": "pexels",
                        "license": "Pexels license",
                    })
    if not items and settings.pixabay_api_key:
        provider = "pixabay"
        params = {
            "key": settings.pixabay_api_key,
            "q": query,
            "per_page": per_page,
            "safesearch": "true",
        }
        endpoint = "https://pixabay.com/api/videos/" if kind == "video" else "https://pixabay.com/api/"
        response = httpx.get(endpoint, params=params, timeout=20)
        if response.status_code == 200:
            raw_items = response.json().get("hits") or []
            items = []
            for item in raw_items:
                if kind == "video":
                    video_files = item.get("videos") or {}
                    playable = next(
                        (data.get("url") for data in video_files.values()
                         if isinstance(data, dict) and data.get("url")),
                        None,
                    )
                    thumbnail = item.get("picture_id")
                    thumbnail_url = (
                        f"https://i.vimeocdn.com/video/{thumbnail}_640x360.jpg"
                        if thumbnail else None
                    )
                else:
                    playable = item.get("largeImageURL")
                    thumbnail_url = item.get("previewURL")
                items.append({
                    "id": str(item["id"]),
                    "type": kind,
                    "title": item.get("tags") or f"Pixabay {kind}",
                    "thumbnail": thumbnail_url,
                    "url": playable,
                    "provider": "pixabay",
                    "license": "Pixabay license",
                })
    if not items:
        raise BadRequestError(
            "No stock provider is configured or returned media.",
            "STOCK_PROVIDER_UNAVAILABLE",
        )
    return {"success": True, "provider": provider, "items": items}


@router.post("/generate/3d", status_code=status.HTTP_202_ACCEPTED)
def queue_3d_generation(
    req: ThreeDGenerationRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    if req.project_id:
        editable_project(db, user, req.project_id)
    if not settings.meshy_api_key:
        raise BadRequestError(
            "No 3D provider key is configured. Add JALORA_MESHY_API_KEY "
            "or JALORA_TRIPO_API_KEY, then retry.",
            "THREE_D_PROVIDER_NOT_CONFIGURED",
        )
    ref = _resolve_ref(db, user, req.reference_asset_id)
    job = GenerationJob(
        id=uuid.uuid4().hex,
        user_id=user.id,
        project_id=req.project_id,
        kind="3d",
        provider="meshy",
        model="meshy-text-to-3d",
        prompt=str(req.prompt),
        negative_prompt=str(req.negative_prompt) if req.negative_prompt else None,
        params_json={"style": req.style, "reference_asset": ref},
        status="queued",
        progress_pct=0.0,
        message="Waiting for 3D generation.",
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    jobs.submit_3d_generation(job.id, {
        "provider": "meshy",
        "style": req.style,
        "reference_asset": ref,
    })
    return {"success": True, "job": serialize_generation_job(job)}


def _resolve_ref(db, user, asset_id):
    if not asset_id:
        return None
    asset = owned_asset(db, user, asset_id)
    return storage.resolve(user.id, asset.file_path)


def _coerce_seed(seed_val) -> int | None:
    """Convert a seed from the API (str/int/None) to a proper int or None."""
    if seed_val is None:
        return None
    try:
        s = int(seed_val)
        if s == 0:
            return None  # 0 means "random" in most UIs
        return s
    except (ValueError, TypeError):
        return None


def _build_extra(req) -> dict:
    """Build the GenRequest.extra dict from schema fields not in GenRequest."""
    extra: dict = {}
    strength = getattr(req, "strength", None)
    if strength is not None:
        try:
            extra["strength"] = float(strength)
        except (ValueError, TypeError):
            pass
    image_type = getattr(req, "image_type", None)
    if image_type:
        extra["image_type"] = image_type
    if getattr(req, "remove_background", False):
        extra["remove_background"] = True
    for key in ("generation_mode", "resolution", "fps", "include_audio"):
        value = getattr(req, key, None)
        if value is not None:
            extra[key] = value
    return extra


def _sync_generate(kind: str, req, db, user, settings, *, project_id, reference=None, mask=None):
    """Run a provider synchronously with an honest local fallback on cloud errors."""
    gen_request = providers.GenRequest(
        kind=kind, prompt=str(getattr(req, "prompt") or ""),
        negative_prompt=str(getattr(req, "negative_prompt") or "") if getattr(req, "negative_prompt") else None,
        aspect_ratio=str(getattr(req, "aspect_ratio") or "16:9"),
        duration=float(getattr(req, "duration") or 5.0) if kind in ("video", "audio") else 5.0,
        seed=_coerce_seed(getattr(req, "seed", None)),
        num_variations=int(getattr(req, "num_variations") or 1),
        reference_image=reference, mask_image=mask, voice=getattr(req, "voice", None),
        model=getattr(req, "model", None),
        extra=_build_extra(req),
    )
    if kind == "image":
        try:
            outputs, provider, fallback = providers.generate_ai_image(
                gen_request, getattr(req, "provider", "auto"), settings
            )
        except CreativeEngineError as exc:
            if exc.code != "AI_IMAGE_GENERATION_UNAVAILABLE":
                from app.api.creative._helpers import raise_http
                raise_http(exc)
            provider = providers.resolve_provider("image", "local", settings)
            outputs = provider.generate(gen_request)
            fallback = {
                "reason": exc.code,
                "message": str(exc),
                "to": "local-procedural",
            }
    else:
        provider = providers.resolve_provider(
            kind, getattr(req, "provider", "auto"), settings
        )
        fallback = None
        try:
            outputs = provider.generate(gen_request)
        except CreativeEngineError as exc:
            if exc.code not in _FALLBACK_CODES:
                from app.api.creative._helpers import raise_http
                raise_http(exc)
            local = providers.resolve_provider(kind, "local", settings)
            outputs = local.generate(gen_request)
            provider = local
            fallback = {
                "reason": exc.code,
                "message": str(exc),
                "from": exc.provider,
            }

    # Post-process: background removal if requested
    if kind == "image" and getattr(req, "remove_background", False):
        from app.services.creative import model_registry
        if model_registry.can_load_rembg():
            local_prov = providers.LocalImageProvider()
            for i, out in enumerate(outputs):
                removed = local_prov.remove_background(out.data)
                if removed is not None:
                    outputs[i] = providers.GenOutput(
                        removed, ".png", "image/png",
                        dict(out.meta, transparent_bg=True),
                    )

    assets = []
    for i, out in enumerate(outputs):
        meta = dict(out.meta)
        meta["generation"] = gen_request.extra
        meta["ai_generated"] = meta.get("ai") is True
        meta["synthetic_content"] = True
        if fallback:
            meta["fallback"] = fallback
        asset = persist_bytes(
            db, user.id, out.data,
            f"gen_{kind}_{uuid.uuid4().hex[:8]}_{i}{out.extension}",
            file_type="image" if kind == "image" else ("video" if kind == "video" else "audio"),
            source="generated", subdir="generated", project_id=project_id, metadata=meta,
        )
        assets.append(serialize_asset(asset))
    return {"success": True, "provider": provider.name, "ai": provider.ai,
            "fallback": fallback, "assets": assets, "asset": assets[0] if assets else None}


def _check_image_rate_limit(user: User, settings: Settings):
    """Throttle image-generation calls per user to prevent abuse.

    Uses a simple sliding-window counter. Production deployments with
    multiple workers should replace this with a Redis-backed limiter.
    """
    if settings.image_rate_limit_per_min <= 0:
        return
    now = time.time()
    window = 60.0
    user_id = user.email or user.id or "unknown"
    bucket = _image_rate_buckets[user_id]
    # Prune timestamps older than the window
    cutoff = now - window
    bucket[:] = [ts for ts in bucket if ts > cutoff]
    if len(bucket) >= settings.image_rate_limit_per_min:
        raise TooManyRequestsError(
            f"Rate limit exceeded: {settings.image_rate_limit_per_min} image "
            f"generations per minute. Please reduce the number of variations "
            f"or try again later.",
            "RATE_LIMITED",
        )
    bucket.append(now)


@router.post("/generate/image")
def generate_image(req: ImageGenerationRequest, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user),
                   settings: Settings = Depends(get_settings)):
    _check_image_rate_limit(user, settings)
    if req.project_id:
        editable_project(db, user, req.project_id)
    ref = _resolve_ref(db, user, req.reference_asset_id)
    mask = _resolve_ref(db, user, req.mask_asset_id)
    return _sync_generate("image", req, db, user, settings,
                          project_id=req.project_id, reference=ref, mask=mask)


@router.post("/generate/image/jobs", status_code=status.HTTP_202_ACCEPTED)
def queue_image_generation(
    req: ImageGenerationRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    """Queue potentially slow image inference and return a pollable job."""
    _check_image_rate_limit(user, settings)
    if req.project_id:
        editable_project(db, user, req.project_id)
    ref = _resolve_ref(db, user, req.reference_asset_id)
    mask = _resolve_ref(db, user, req.mask_asset_id)
    job = GenerationJob(
        id=uuid.uuid4().hex,
        user_id=user.id,
        project_id=req.project_id,
        kind="image",
        provider=req.provider,
        model=req.model,
        prompt=str(req.prompt),
        negative_prompt=str(req.negative_prompt) if req.negative_prompt else None,
        params_json={
            "aspect_ratio": str(req.aspect_ratio or "16:9"),
            "num_variations": int(req.num_variations or 1),
            "seed": _coerce_seed(req.seed),
            "reference_asset_id": req.reference_asset_id,
            "mask_asset_id": req.mask_asset_id,
            "generation_mode": req.generation_mode,
            "resolution": req.resolution,
        },
        status="queued",
        progress_pct=0.0,
        message="Waiting for an image-generation worker.",
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    jobs.submit_generation(job.id, {
        "aspect_ratio": str(req.aspect_ratio or "16:9"),
        "num_variations": int(req.num_variations or 1),
        "seed": _coerce_seed(req.seed),
        "provider": req.provider,
        "model": req.model,
        "reference_image": ref,
        "mask_image": mask,
        "extra": {
            "generation_mode": req.generation_mode,
            "resolution": req.resolution,
            "strength": req.strength,
            "image_type": req.image_type,
            "remove_background": req.remove_background,
        },
    })
    return {"success": True, "job": serialize_generation_job(job)}


@router.post("/generate/audio")
def generate_audio(req: AudioGenerationRequest, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user),
                   settings: Settings = Depends(get_settings)):
    if req.project_id:
        editable_project(db, user, req.project_id)
    return _sync_generate("audio", req, db, user, settings, project_id=req.project_id)


@router.post("/generate/video", status_code=status.HTTP_202_ACCEPTED)
def generate_video(req: VideoGenerationRequest, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user),
                   settings: Settings = Depends(get_settings)):
    if req.project_id:
        editable_project(db, user, req.project_id)
    ref = _resolve_ref(db, user, req.reference_asset_id)
    provider = providers.resolve_provider("video", req.provider, settings)
    gen_request = providers.GenRequest(
        kind="video", prompt=req.prompt, negative_prompt=req.negative_prompt,
        aspect_ratio=req.aspect_ratio, duration=req.duration, seed=req.seed,
        reference_image=ref, model=req.model,
        extra={
            "generation_mode": req.generation_mode,
            "resolution": req.resolution,
            "fps": req.fps,
            "include_audio": req.include_audio,
        },
    )
    cost = None
    try:
        cost = provider.estimate_cost(gen_request)
    except Exception:
        pass
    job = GenerationJob(
        id=uuid.uuid4().hex, user_id=user.id, project_id=req.project_id, kind="video",
        provider=provider.name, model=req.model, prompt=req.prompt,
        negative_prompt=req.negative_prompt,
        params_json={"aspect_ratio": req.aspect_ratio, "duration": req.duration,
                     "seed": req.seed, "reference_asset_id": req.reference_asset_id,
                     "generation_mode": req.generation_mode,
                     "resolution": req.resolution, "fps": req.fps,
                     "include_audio": req.include_audio},
        cost_estimate_usd=cost, status="queued",
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    jobs.submit_generation(job.id, {
        "aspect_ratio": req.aspect_ratio, "duration": req.duration, "seed": req.seed,
        "provider": req.provider, "model": req.model, "reference_image": ref,
        "extra": gen_request.extra,
    })
    return {"success": True, "job": serialize_generation_job(job)}


@router.post("/visualize/csv")
async def visualize_csv(
    file: UploadFile = File(...),
    project_id: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise BadRequestError("Upload a CSV file.", "VISUALIZATION_CSV_REQUIRED")
    content = await file.read()
    max_bytes = max(1, settings.creative_max_upload_mb) * 1024 * 1024
    if len(content) > max_bytes:
        raise BadRequestError("CSV upload exceeds the configured size limit.", "VISUALIZATION_CSV_TOO_LARGE")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise BadRequestError("CSV must be UTF-8 encoded.", "VISUALIZATION_CSV_ENCODING") from exc

    try:
        rows = list(csv.reader(io.StringIO(text)))
    except csv.Error as exc:
        raise BadRequestError("The uploaded CSV could not be parsed.", "VISUALIZATION_CSV_PARSE") from exc
    if not rows or not rows[0]:
        raise BadRequestError("CSV has no header row.", "VISUALIZATION_CSV_HEADER")
    if len(rows) > 1001:
        raise BadRequestError("CSV supports at most 1000 data rows per visualization.", "VISUALIZATION_CSV_ROWS")
    if len(rows[0]) > 500:
        raise BadRequestError("CSV supports at most 500 columns.", "VISUALIZATION_CSV_COLUMNS")
    if project_id:
        editable_project(db, user, project_id)

    headers = [str(value).strip() or f"Column {index + 1}" for index, value in enumerate(rows[0])]
    data_rows = rows[1:]
    columns = []
    for column_index, header in enumerate(headers):
        values = [row[column_index].strip() if column_index < len(row) else "" for row in data_rows]
        non_empty = [value for value in values if value]
        numeric_values = []
        for value in non_empty:
            try:
                numeric_values.append(float(value))
            except ValueError:
                pass
        numeric = bool(non_empty) and len(numeric_values) == len(non_empty)
        missing = sum(1 for value in values if not value)
        columns.append({
            "name": header,
            "type": "number" if numeric else "text",
            "missing": missing,
            "numeric_count": len(numeric_values),
        })

    labels = [row[0].strip() if row else "" for row in data_rows]
    asset = persist_bytes(
        db,
        user.id,
        content,
        f"data_{uuid.uuid4().hex[:8]}_{Path(file.filename).stem[:80]}.csv",
        file_type="text",
        source="uploaded",
        subdir="uploads",
        project_id=project_id,
        metadata={
            "kind": "table",
            "source": "uploaded_csv",
            "original_filename": file.filename,
            "row_count": len(data_rows),
            "column_count": len(headers),
            "columns": columns,
        },
    )
    return {
        "success": True,
        "asset": serialize_asset(asset),
        "labels": labels[:500],
        "columns": columns,
        "row_count": len(data_rows),
        "column_count": len(headers),
        "preview": [row[:500] for row in data_rows[:10]],
    }


@router.post("/visualize/analyze")
def analyze_visualization_asset(
    payload: dict,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    asset_id = str(payload.get("asset_id") or "").strip()
    if not asset_id:
        raise BadRequestError("asset_id is required.", "VISUALIZATION_ASSET_REQUIRED")
    asset = owned_asset(db, user, asset_id)
    path = storage.resolve(user.id, asset.file_path)
    if not path.exists():
        raise NotFoundError("Uploaded CSV file is missing.", "VISUALIZATION_FILE_MISSING")
    if path.suffix.lower() != ".csv":
        raise BadRequestError("The asset is not a CSV file.", "VISUALIZATION_NOT_CSV")

    try:
        text = path.read_text(encoding="utf-8-sig")
        rows = list(csv.reader(io.StringIO(text)))
    except (UnicodeDecodeError, csv.Error, OSError) as exc:
        raise BadRequestError("The uploaded CSV could not be analyzed.", "VISUALIZATION_ANALYSIS_FAILED") from exc
    if not rows or not rows[0]:
        raise BadRequestError("CSV has no header row.", "VISUALIZATION_CSV_HEADER")

    headers = [str(value).strip() or f"Column {index + 1}" for index, value in enumerate(rows[0])]
    data_rows = rows[1:]
    summaries = []
    for column_index, header in enumerate(headers):
        raw_values = [row[column_index].strip() if column_index < len(row) else "" for row in data_rows]
        missing = sum(1 for value in raw_values if not value)
        numeric_values = []
        for value in raw_values:
            if not value:
                continue
            try:
                numeric_values.append(float(value))
            except ValueError:
                break
        else:
            if numeric_values:
                ordered = sorted(numeric_values)
                midpoint = len(ordered) // 2
                median = (
                    ordered[midpoint]
                    if len(ordered) % 2
                    else (ordered[midpoint - 1] + ordered[midpoint]) / 2
                )
                summaries.append({
                    "name": header,
                    "type": "number",
                    "count": len(numeric_values),
                    "missing": missing,
                    "minimum": ordered[0],
                    "maximum": ordered[-1],
                    "mean": sum(numeric_values) / len(numeric_values),
                    "median": median,
                })
                continue
        text_count = sum(1 for value in raw_values if value)
        summaries.append({
            "name": header,
            "type": "text",
            "count": text_count,
            "missing": missing,
            "distinct": len(set(value for value in raw_values if value)),
        })

    return {
        "success": True,
        "asset_id": asset.id,
        "row_count": len(data_rows),
        "column_count": len(headers),
        "summaries": summaries,
    }


def _escape_svg_text(value: str) -> str:
    return html.escape(str(value), quote=True)


@router.post("/visualize")
def create_visualization(
    req: VisualizationRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if req.project_id:
        editable_project(db, user, req.project_id)
    if not req.series:
        raise BadRequestError("Provide at least one data series.", "VISUALIZATION_SERIES_REQUIRED")
    longest = max((len(series.values) for series in req.series), default=0)
    if longest == 0:
        raise BadRequestError("Provide at least one data value.", "VISUALIZATION_VALUES_REQUIRED")
    labels = list(req.labels)
    if len(labels) < longest:
        labels += [str(index + 1) for index in range(len(labels), longest)]
    labels = labels[:longest]

    if req.chart_type.startswith("3d_"):
        payload = {
            "kind": req.chart_type,
            "title": req.title,
            "axes": {
                "x": "Period / label",
                "y": "Value",
                "z": "Series",
            },
            "labels": labels,
            "series": [
                {"name": series.name, "values": list(series.values[:longest])}
                for series in req.series
            ],
            "source": "actual_user_data",
            "z_mapping": "Categorical series position; no Z values are fabricated",
        }
        data = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        asset = persist_bytes(
            db,
            user.id,
            data,
            f"chart_{req.chart_type}_{uuid.uuid4().hex[:8]}_data.json",
            file_type="text",
            source="generated",
            subdir="generated",
            project_id=req.project_id,
            metadata={
                "kind": req.chart_type,
                "title": req.title,
                "source": "actual_user_data",
                "z_mapping": "Categorical series position",
            },
        )
        return {"success": True, "kind": req.chart_type, "asset": serialize_asset(asset)}

    if req.chart_type == "table":
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["Label", *[series.name for series in req.series]])
        for index, label in enumerate(labels):
            writer.writerow([label, *[
                series.values[index] if index < len(series.values) else ""
                for series in req.series
            ]])
        data = buffer.getvalue().encode("utf-8")
        asset = persist_bytes(
            db,
            user.id,
            data,
            f"table_{uuid.uuid4().hex[:8]}.csv",
            file_type="text",
            source="generated",
            subdir="generated",
            project_id=req.project_id,
            metadata={"kind": "table", "title": req.title, "source": "user_data"},
        )
        return {"success": True, "kind": "table", "asset": serialize_asset(asset)}

    width, height = 960, 540
    left, right, top, bottom = 90, 40, 60, 90
    plot_width = width - left - right
    plot_height = height - top - bottom
    all_values = [value for series in req.series for value in series.values[:longest]]
    min_value = min([*all_values, 0.0])
    max_value = max([*all_values, 1.0])
    span = max_value - min_value or 1.0
    palette = ["#20c997", "#087cff", "#f59f00", "#845ef7", "#fa5252", "#15aabf"]

    def x_pos(index: int) -> float:
        if longest <= 1:
            return left + plot_width / 2
        return left + (plot_width * index / (longest - 1))

    def y_pos(value: float) -> float:
        return top + plot_height - ((value - min_value) / span * plot_height)

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#07111f"/>',
        f'<text x="{left}" y="34" fill="#edf5ff" font-family="Segoe UI,Arial" font-size="22" font-weight="700">{_escape_svg_text(req.title)}</text>',
    ]
    for tick in range(5):
        value = min_value + span * tick / 4
        y = top + plot_height - plot_height * tick / 4
        svg.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#25384f" stroke-width="1"/>')
        svg.append(f'<text x="{left-12}" y="{y+5:.1f}" text-anchor="end" fill="#91a5bf" font-family="Segoe UI,Arial" font-size="12">{value:.1f}</text>')

    if req.chart_type == "pie":
        cx, cy, radius = 480, 290, 180
        positive_total = sum(max(value, 0.0) for series in req.series for value in series.values[:longest])
        offset = -math.pi / 2
        for series_index, series in enumerate(req.series):
            value = sum(max(value, 0.0) for value in series.values[:longest])
            angle = (value / positive_total * math.tau) if positive_total else 0
            x1, y1 = cx + radius * math.cos(offset), cy + radius * math.sin(offset)
            x2, y2 = cx + radius * math.cos(offset + angle), cy + radius * math.sin(offset + angle)
            large = 1 if angle > math.pi else 0
            color = palette[series_index % len(palette)]
            svg.append(f'<path d="M {cx} {cy} L {x1:.1f} {y1:.1f} A {radius} {radius} 0 {large} 1 {x2:.1f} {y2:.1f} Z" fill="{color}" opacity="0.92"/>')
            offset += angle
    else:
        bar_width = plot_width / max(longest * max(len(req.series), 1), 1) * 0.62
        for series_index, series in enumerate(req.series):
            color = palette[series_index % len(palette)]
            points = []
            for index, value in enumerate(series.values[:longest]):
                x = x_pos(index)
                y = y_pos(value)
                points.append(f"{x:.1f},{y:.1f}")
                if req.chart_type in ("bar", "area"):
                    group_width = bar_width * len(req.series)
                    bar_x = left + (plot_width * index / longest) + series_index * bar_width + (plot_width / longest - group_width) / 2
                    bar_y = y
                    bar_height = top + plot_height - y
                    svg.append(f'<rect x="{bar_x:.1f}" y="{bar_y:.1f}" width="{bar_width*0.82:.1f}" height="{bar_height:.1f}" rx="3" fill="{color}" opacity="0.88"/>')
                elif req.chart_type in ("line", "scatter"):
                    svg.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="{color}"/>')
            if req.chart_type in ("line", "area") and len(points) > 1:
                svg.append(f'<polyline points="{" ".join(points)}" fill="{color if req.chart_type == "area" else "none"}" stroke="{color}" stroke-width="4" fill-opacity="0.28"/>')

    for index, label in enumerate(labels):
        x = x_pos(index)
        svg.append(f'<text x="{x:.1f}" y="{height-bottom+32}" text-anchor="middle" fill="#91a5bf" font-family="Segoe UI,Arial" font-size="12">{_escape_svg_text(label)}</text>')
    legend_y = 44
    for series_index, series in enumerate(req.series):
        legend_x = left + series_index * 150
        color = palette[series_index % len(palette)]
        svg.append(f'<rect x="{legend_x}" y="{legend_y-10}" width="12" height="12" rx="2" fill="{color}"/>')
        svg.append(f'<text x="{legend_x+18}" y="{legend_y}" fill="#c9d7ea" font-family="Segoe UI,Arial" font-size="12">{_escape_svg_text(series.name)}</text>')
    svg.append("</svg>")
    data = "\n".join(svg).encode("utf-8")
    asset = persist_bytes(
        db,
        user.id,
        data,
        f"chart_{req.chart_type}_{uuid.uuid4().hex[:8]}.svg",
        file_type="image",
        source="generated",
        subdir="generated",
        project_id=req.project_id,
        metadata={"kind": "chart", "chart_type": req.chart_type, "title": req.title, "source": "actual_user_data"},
    )
    return {"success": True, "kind": req.chart_type, "asset": serialize_asset(asset)}


@router.post("/3d/validate")
def validate_3d_asset(
    payload: dict,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    asset_id = str(payload.get("asset_id") or "").strip()
    if not asset_id:
        raise BadRequestError("asset_id is required.", "THREE_D_ASSET_REQUIRED")
    asset = owned_asset(db, user, asset_id)
    suffix = Path(asset.filename).suffix.lower()
    supported = suffix in {".glb", ".gltf", ".obj", ".stl"}
    if not supported:
        raise BadRequestError(
            "The asset format is not supported by the 3D viewer.",
            "THREE_D_FORMAT_UNSUPPORTED",
        )
    path = storage.resolve(user.id, asset.file_path)
    if not path.is_file():
        raise NotFoundError("3D asset file not found.", "THREE_D_ASSET_FILE_NOT_FOUND")
    if suffix == ".glb" and path.stat().st_size < 20:
        raise BadRequestError("The GLB file is too small or invalid.", "THREE_D_ASSET_INVALID")
    return {
        "success": True,
        "asset": serialize_asset(asset),
        "supported": supported,
        "format": suffix.lstrip("."),
        "generation_available": bool(settings.meshy_api_key),
        "disclaimer": (
            "Text-to-3D generation is available through Meshy when "
            "JALORA_MESHY_API_KEY is configured."
            if settings.meshy_api_key
            else "Uploaded 3D assets are supported; provider-backed generation is not configured."
        ),
    }


@router.post("/generate/estimate")
def estimate(payload: dict, settings: Settings = Depends(get_settings)):
    kind = payload.get("kind", "image")
    gen_request = providers.GenRequest(
        kind=kind, prompt=payload.get("prompt", ""),
        aspect_ratio=payload.get("aspect_ratio", "16:9"),
        duration=float(payload.get("duration", 5.0)),
        num_variations=int(payload.get("num_variations", 1)),
    )
    provider = providers.resolve_provider(kind, payload.get("provider", "auto"), settings)
    try:
        cost = provider.estimate_cost(gen_request)
    except Exception:
        cost = None
    return {"success": True, "provider": provider.name, "ai": provider.ai,
            "cost_estimate_usd": cost}


@router.get("/generation-jobs")
def list_generation_jobs(db: Session = Depends(get_db), user: User = Depends(get_current_user),
                         project_id: str | None = None, limit: int = 100):
    query = db.query(GenerationJob).filter(GenerationJob.user_id == user.id)
    if project_id:
        query = query.filter(GenerationJob.project_id == project_id)
    job_rows = query.order_by(GenerationJob.created_at.desc()).limit(min(limit, 500)).all()
    return {"success": True, "jobs": [serialize_generation_job(j) for j in job_rows]}


@router.get("/generation-jobs/{job_id}")
def get_generation_job(job_id: str, db: Session = Depends(get_db),
                       user: User = Depends(get_current_user)):
    job = db.get(GenerationJob, job_id)
    if job is None or job.user_id != user.id:
        raise NotFoundError("Generation job not found.", "JOB_NOT_FOUND")
    return {"success": True, "job": serialize_generation_job(job)}


@router.post("/generation-jobs/{job_id}/cancel")
def cancel_generation_job(job_id: str, db: Session = Depends(get_db),
                          user: User = Depends(get_current_user)):
    job = db.get(GenerationJob, job_id)
    if job is None or job.user_id != user.id:
        raise NotFoundError("Generation job not found.", "JOB_NOT_FOUND")
    cancelled = jobs.cancel(job_id)
    if job.status in ("queued", "running"):
        job.status = "cancelled"
        job.message = "Cancellation requested."
        db.commit()
    return {"success": True, "cancelled": cancelled, "status": job.status}
