# Phase 3 Implementation Plan for Jalora AI

## Overview

This plan covers the remaining Phase 3 improvements to make Jalora more robust and production-ready:

1. **Job Persistence** - Implemented via SQLAlchemyJobStore
2. **Document Progress Tracking** - WebSocket endpoint exists; browser/client acceptance and lifecycle coverage remain
3. **Math Fast-Path Feedback** - Implemented as a typed SSE event with accessible localized chat feedback

---

## Status Summary

### ✅ Already Implemented

1. **Job Persistence** (`scheduler.py`)
   - APScheduler uses `SQLAlchemyJobStore` which persists jobs to `apscheduler_jobs` table
   - Jobs survive server restarts automatically
   - `sync_schedules()` function mirrors enabled Schedule rows into APScheduler jobs

2. **Circuit Breaker Pattern** (`model_router.py`)
   - Functions: `record_provider_failure()`, `is_provider_blacklisted()`, `reset_provider_failures()`, `get_provider_failure_count()`
   - `MAX_FAILURES = 3`, `BACKOFF_SECONDS = 300` (5 minutes)

3. **SSE Terminal Events** (`chat_service.py`)
   - `TERMINAL_EVENTS = {"done", "error"}` ensures proper stream completion

4. **Enhanced Error Responses** (`errors.py`)
   - Error responses include `retry_after_seconds` and `error_code` fields
   - `LowMemoryError` class for memory-related failures

5. **Health Endpoint** (`system.py`)
   - `/api/health` includes `ram_available_gb`, `ram_health` ("healthy"/"low"/"critical")
   - Includes `cpu_cores`, `gpu`, `disk_free_gb`

6. **Token Refresh** (`auth.py`)
   - `/api/auth/refresh` endpoint already implemented
7. **Document Progress Endpoint** (`documents.py`)
   - `/api/documents/progress/{document_id}` streams persisted document progress to an authenticated WebSocket client
8. **Math Fast-Path Feedback** (`chat_service.py`, `ChatView.tsx`)
   - Direct SymPy execution emits `math_fast_path`; the chat displays localized accessible status
   - Backend event and controlled Chromium display regressions pass

### 🚧 Remaining Acceptance Work

1. **Document Progress Tracking** - Verify authenticated WebSocket progress updates, terminal states, disconnects, and browser consumption against real document processing
2. **Job Persistence** - Verify schedule reload behavior across a controlled restart

---

## Implementation Details

### 1. Document Progress Tracking (WebSocket Endpoint)

**Current state**: The endpoint is already present in `backend/app/api/documents.py`. Remaining work is to test authorization, progress changes, terminal states, disconnects, and a user-facing browser consumer against actual processing.


---

## Testing Strategy

1. **Document Progress**: Test authorization, progress updates, terminal states, disconnects, and browser consumption with actual document processing
2. **Math Fast-Path**: Backend SSE regression and controlled Chromium feedback regression pass
3. **Job Persistence**: Restart server in an isolated test environment and verify persisted schedules reload