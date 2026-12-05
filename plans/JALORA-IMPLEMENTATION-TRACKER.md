# Jalora AI Implementation Tracker

**Updated:** 2026-12-04
**Authority:** The stage order and architecture rules in [JALORA-MASTER-IMPLEMENTATION-ROADMAP.md](./JALORA-MASTER-IMPLEMENTATION-ROADMAP.md) remain authoritative. This file is the requirement-level execution/status ledger; it does not create another planner or execution system.
**Baseline:** `jalora-optimization` at `2146aa73d7e57bd1243c0f035b81d9e51c9eda88`, with 319 pre-existing modified/untracked paths when implementation started. Preserve all unrelated and pre-existing work. Nothing has been staged, committed, pushed, or deployed.

## Status definitions

- **FULLY IMPLEMENTED AND VERIFIED:** integrated and acceptance evidence is sufficient for the declared environment.
- **PARTIALLY IMPLEMENTED:** implementation exists but a requirement, reliability, security, UI, or acceptance gap remains.
- **NOT IMPLEMENTED:** no usable implementation was found.
- **IMPLEMENTED BUT UNVERIFIED:** code and/or tests exist, but required intended-environment operation has not been demonstrated.

For the inventory below, each numbered subsection family in the master specification is counted once; its bullets are assessed together. No nested bullet is counted as a separate family.

## Current execution tasks

| Task ID | Priority | Status | Dependencies | Files / systems | Tests and acceptance |
|---|---|---|---|---|---|
| BASE-01 — Reconcile implementation baseline | P0 | In progress; isolated candidate preserved | None | Git branch and existing roadmap, migration graph, dirty files | Release candidate is isolated on `jalora-release-candidate-20261204` at base `e0e398eb3733af8b45b88372ce8d0acb86449637`. The separate worktree's 592 deletions were not restored or imported. No commit, push, merge, or deployment; final scoped diff review remains. |
| DATA-01 — Verify production persistence and restore | P0 | Local configuration/tests advanced; live rehearsal blocked | BASE-01; authorized deployment DB and backup target | `backend/app/config.py`, `backend/app/database/session.py`, Alembic, Docker/Compose, operations runbook | Production now requires PostgreSQL, reachable Redis, exact public HTTPS CORS/frontend origins, and persistent file paths; Compose defines PostgreSQL/Redis/data volumes and readiness checks. `psycopg[binary]==3.3.2` imports, Render PostgreSQL URLs normalize, PostgreSQL offline SQL generation passes, and restore tests reject the configured source/non-empty target without `--clean`. Docker CLI and local PostgreSQL are unavailable, and no authorized deployment database was supplied; live migration, restore, uploaded-byte recovery, and hosting restart rehearsal remain open. |
| AUTH-01 — Complete account recovery and session policy | P0 | Partially implemented; mail delivery blocked | BASE-01; transactional email provider/domain | `backend/app/api/auth.py`, `backend/app/auth/security.py`, auth models/migrations, React auth UI | Generic forgot-password, hashed 30-minute single-use reset tokens, password update and all-session revocation pass 25 auth/MFA/migration tests. Production reset email/sender verification remains blocked. |
| AUTH-03 — Bind access tokens to revocable sessions | P0 | Implemented but unverified | BASE-01 | `backend/app/auth/security.py`, `backend/app/api/auth.py`, `backend/app/api/deps.py`, voice and creative-file auth | Local auth/media/WebSocket tests prove logout revokes the current session, password change revokes all sessions, refresh rotation preserves the session ID, and optional TOTP MFA setup/login/disable passes 20 focused auth tests. Production rollout and legacy-client acceptance remain pending. |
| PRIVACY-01 — Account export, account deletion and memory clearing | P0 | Implemented but unverified | AUTH-03 | `backend/app/api/auth.py`, `backend/app/api/memory.py`, `backend/app/services/privacy.py`, React Settings privacy controls | Owner-scoped JSON export, password-confirmed account deletion, session invalidation, memory clearing and user-isolation tests passed locally; object-store/credential deletion and real-deployment acceptance remain unverified. |
| AUTH-02 — Close owner isolation and shared abuse controls | P0 | In progress | BASE-01 | API dependencies, every user-scoped API/model, rate limiter | Existing owner-isolation regressions and structured audit redaction remain verified. Production now fails closed if shared Redis rate limiting/run state is unavailable; development fallback behavior remains covered. Cross-account coverage for every API and live multi-worker abuse testing remain open. |
| PRIV-01 — Strict local-only model routing | P0 | **Implemented but unverified** | None | `backend/app/services/model_router.py`, `backend/app/tools/email_tools.py`, `backend/app/tools/device_tools.py`, related tests | 123 focused tests passed; Pylance syntax/signature checks passed. User-facing privacy mode is implemented under PRIV-02; live local inference and runtime availability remain unverified. |
| PRIV-02 — Expose local-only privacy preference | P1 | Implemented and locally verified | PRIV-01; settings/API ownership review | `backend/app/api/settings.py`, user preferences, chat/voice fallback paths, `frontend-react/src/views/SettingsView.tsx` | Per-user strict model-only preference is implemented across chat/resume/fallback, voice, document Q&A, image analysis, AI edits, and model-backed email drafting. Two strict-routing chat regressions pass, and a live authenticated Ollama `qwen2.5:1.5b` chat completed successfully with a cloud override supplied. Remote STT/TTS/tools and provider/device/production boundaries remain external gates. |
| EXEC-01 — Converge entrypoints on canonical task lifecycle | P1 | Partially implemented; acceptance incomplete | BASE-01 | `chat_service.py`, `agents/graph.py`, `task_engine.py`, workflow, scheduler, voice | Canonical task/run/step/approval lifecycle and local chat/task workflows exist. A shared localhost text round-trip completed on 2026-12-04. Cross-entrypoint contract coverage for voice/workflow/schedules and production restart/recovery receipts remain open. |
| EXEC-02 — Durable dispatch and safe recovery | P1 | Partially implemented; multiworker/restart acceptance open | EXEC-01; DATA-01 | Existing Task/TaskStep/AgentRun/Approval, scheduler and run control | Persistence, run control, scheduler leases, Redis coordination and idempotency records exist. Production Redis failures now surface instead of silently switching to process-local state. Fault-injection across process restart, duplicate dispatch and outcome-unknown reconciliation remains incomplete. |
| MODEL-01 — Verify provider health, capabilities and failover | P1 | Partially implemented and locally verified | PRIV-01; provider sandbox credentials when live checks are required | `model_router.py`, `provider_extensions.py`, provider health and tests | 55 router tests pass, including strict local routing and truthful cloud-health semantics. Cloud health reports key-present/live-probe-unverified; live Ollama tags probe is implemented; live cloud generation/failover sandboxes remain blocked. |
| MEM-01 — Complete memory controls and lifecycle | P1 | Implemented and locally verified | AUTH-02; tenant design for organization scope | memory service/API, capture, preferences, vector index | Owner isolation, sensitive-data filtering, disable, correction, export/delete/clear, retention and normalized duplicate/conflict reconciliation pass 24 focused tests; cross-entrypoint freshness and organization memory remain open. |
| INT-01 — Verify communication integrations | P1 | Pending | AUTH-02; provider OAuth accounts and callbacks | integrations, Gmail/email, Calendar, contacts/Drive adapters | Sandbox OAuth/read/search/draft/approval/send/revoke/refresh tests; mocks/local stores explicitly identified. |
| DEVICE-01 — Build and verify Android companion | P1 | Pending; hardware gate | AUTH-02; Android SDK/JDK and authorized test device | `android-companion/`, `backend/app/api/devices.py`, device tools/UI | Build + emulator + physical-device pairing, poller/heartbeat, screen action, device-side verification and receipt. |
| DEVICE-02 — Verify Android recovery and revoke UX | P1 | Pending; hardware gate | DEVICE-01 | Android service, device API/UI, liveness/lease | Network loss, process death, force-stop, Doze, reboot, token revoke, duplicate/expired command tests. |
| WEB-01 — Verify browser automation safely | P1 | Pending; authorized test accounts | AUTH-02; EXEC-01 | `browser_driver.py`, browser tools, approvals/UI | Isolated real-site navigation/form/upload/download/session/cancel and post-action verification; no bypass of access controls. |
| DOC-01 — Secure durable documents and research | P1 | Pending | DATA-01, AUTH-02 | document/artifact APIs, document service/tools, storage | Format/size/malware/path/ACL/backup tests, document extraction and citation quality, generated file formatting and download restore. |
| TENANT-01 — Establish organization and role model | P1 | Implemented and locally verified | AUTH-02; BASE-01 | organization models/API, v1r migration, real-estate tenant scoping, React Organizations view | Owner/admin/manager/member/viewer roles, invitations, active organization, cross-org denial and real-estate member scoping pass 9 focused organization/migration tests plus live organization/MFA smoke. Full cross-application tenant isolation and org backfill policy remain open. |
| RE-01 — Property/listing and search MVP | P1 | Partially implemented and locally verified | TENANT-01; initial market/data decision | `backend/app/models/real_estate.py`, `api/real_estate.py`, v1q/v1v/v1w/v1x migrations, React RealEstate view | Existing CRUD/search and prior live shared-localhost listing/search smoke remain verified. Role-derived capability API and internal navigation cover overview, discovery, listings, saved properties/searches, CRM, viewings, transactions, teams and listing review. Listing state changes are validated/audited; public responses omit exact address, coordinates, owner/org IDs and source URL. User-private saved-property collections/notes and comparison APIs/UI pass. Listing detail now loads authorized detail data, media and core facts, and offers property-linked enquiry and viewing requests; viewing ownership/cancel permissions and SQLite-compatible requester migration are tested. Discovery now supports basic city, purpose, category, budget, bedroom, sort and offset-pagination controls with backend filter validation/counts. Latest Real Estate/migration suite: 12 passed; React build passes (existing mixed-import and large-chunk warnings remain). Country/region/locality and other full filters, map experiences, launch-market validation, duplicate handling, valuations and external data remain incomplete. |
| RE-02 — Real-estate CRM and deal workflows | P1 | Implemented and locally verified | RE-01; TENANT-01 | real-estate lead/viewing/offer/deal models, APIs, React CRM controls | Lead/viewing and offer/deal workflows are tenant-scoped; 10 real-estate/organization/migration tests pass and React build passes. Assignment automation, communications, official documents and external transaction acceptance remain open. |
| RE-03 — Rentals, analytics and African localization | P2 | Partially implemented; local money integrity verified | RE-01/02; jurisdiction and data-provider research | Real-estate domain, reporting, locale config | Persisted Real Estate money fields now use `NUMERIC(14,2)`; Decimal API validation, exact-cent payment allocation, and a preflight that blocks fractional-cent/out-of-range legacy values pass focused tests. Jurisdiction review, external market data, localization breadth, tax/legal rules and deployment-database migration remain open. |
| MEDIA-01 — Verify voice and multimodal workflows | P2 | Pending; providers/devices | EXEC-01; configured providers | voice/creative/media APIs and UI | Permission, provider, interruption, quality, size/format and context-continuity tests with real acceptance where claimed. |
| WIN-01 — Decide/build remote Windows companion | P2 | Pending decision | AUTH-02, EXEC-01, threat model | Existing local Windows control; new signed companion only if approved | Separate Windows host acceptance, consent, scoped actions, foreground status, revoke/reconnect, no inbound listener or covert operation. |
| COM-01 — SaaS plans, entitlements and billing | P2 | Implemented in sandbox; live billing blocked | TENANT-01; usage metering | subscription/usage models, v1t migration, `/api/billing`, React Billing view | Free/professional/enterprise sandbox plans, entitlements, usage ledger and live-charge false guarantee pass 11 billing/real-estate/tenant/migration tests plus frontend build. Signed Stripe/payment-provider lifecycle and invoices/refunds remain external authorization gates. |
| QA-01 — Release acceptance and evidence | P0/P1 | In progress; one browser flake and external gates remain | All claimed-feature tasks | CI, tests, migration/security/perf/device gates, docs | Backend: 2006 passed, 4 skipped before two final focused-test additions; final production/config/Redis/health/restore/migration/Real Estate subset: 92 passed, 1 skipped. React build passed. Fresh 80-test Chromium run: 74 passed, 6 failed before auth-test corrections. Auth persistence now passes 3/3 with HttpOnly-cookie/token-rotation assertions; auth UI 5/5 passed in the combined run; the three timed-out chat cases pass in isolation. Final full Chromium CI-retry suite exited 0 with 79 passed, 1 flaky (math-copy timed out once then passed on retry). Real Estate agency (including market-data 503), public seeker, and Idea Projects browser journeys pass. Shared localhost text/reply completed. Live PostgreSQL, provider/device/legal and production security/load gates remain blocked. |
| PLAN-AUDIT — Reconcile every plan under plans/ | P0 | In progress; release gates reconciled, full scope open | Existing tracked work | `plans/`, backend, frontend, migrations, tests | Historical plan audit and current Phase 1/2/3 trackers identify locally implemented work separately from provider, device, legal, security, performance and deployment gates. This cycle adds current PostgreSQL/Redis/storage readiness, safe restore, exact-money migration, and shared-chat evidence. Plan-defined external providers, physical-device/legal acceptance, broad accessibility/performance work and live production database rehearsals remain explicitly open; no plan is marked complete from mocks or configuration alone. |

### PRIV-01 implementation record — 2026-11-26

- **Finding:** `prefer_private` only changes route ordering. Normal routing could fall back outside the private pool; `route_chain` also appended all cloud priorities. Router/provider selection therefore did not guarantee private processing.
- **Change:** Added a separate `require_private` contract to `route`, `route_chain`, and `stream_with_fallback`. Strict mode accepts only known local runtimes configured on loopback; a cloud override is rejected and no eligible loopback runtime returns `LOCAL_MODEL_UNAVAILABLE`. Existing `prefer_private` behavior remains best-effort.
- **Transport:** Loopback model requests use HTTPX clients with `trust_env=False`, avoiding environment proxies for local model traffic.
- **Sensitive call sites:** inbox email reply drafting and paired-device message summarization/drafting now request strict local-only routing; their prompt content will not be sent to a cloud model through router fallback.
- **Validation:** `python -m pytest -q tests\test_model_router.py tests\test_device_tools.py tests\test_phase_e_email.py` from `backend` — **123 passed**. Pylance found no syntax errors in `model_router.py`; its signature compatibility check found all 44 `route` call sites compatible; no diagnostics in modified email tool. No live local inference was attempted, so real endpoint availability and generated quality remain unverified.
- **Files modified by this implementation slice:** `backend/app/services/model_router.py`, `backend/app/tools/email_tools.py`, `backend/app/tools/device_tools.py`, `backend/tests/test_model_router.py`, and `backend/tests/test_phase_e_email.py`. These files already contained unrelated dirty work; only the described local-only routing changes were made in this slice.
- **Remaining:** local runtime live acceptance and provider health/capability verification (MODEL-01); the user-facing setting and strict-mode propagation are recorded under PRIV-02 below.

### PRIV-02 implementation record — 2026-11-27

- **Finding:** strict local-only routing existed in the router and a few sensitive tools, but users could not enable it from account settings. Chat and voice could still select cloud preferences or include cloud candidates in fallback routes.
- **Change:** added the owner-scoped `local_model_only` preference to `/api/settings` and the English/Kiswahili Settings UI. When enabled, chat and resumed runs ignore cloud provider/model overrides, require loopback local routing, and limit fallback candidates to local runtimes. Voice-session routing does the same and suppresses latency-driven cloud downgrades. The preference is also respected by document Q&A, image analysis, Creative Studio AI edits, model-backed email drafting, and math explanations. Provider status now identifies Jan as a local runtime.
- **Failure/UI behavior:** strict router failures use `LOCAL_MODEL_UNAVAILABLE` without cloud retry; some paths instead use their existing explicit heuristic/deterministic non-model fallback. Settings warn when no local provider is configured/enabled. The UI explicitly limits the promise: external tools/integrations and voice STT/TTS may still use remote services; users can turn the preference off to return to their saved provider behavior.
- **Voice freshness:** the independent voice streaming route reloads the preference before each model route, so enabling local-only during an active call is honored before another model request.
- **Validation:** focused settings/chat/voice/provider/document/media/creative/model-router run — **82 passed**; follow-up local-only email and voice tests — **2 passed**; React production build passed; changed Python compile check and scoped `git diff --check` passed. The first combined run exposed an incorrect expectation in the new settings test; the assertion was corrected and the three direct preference regressions then passed (**3 passed**). Strict local-only chat regressions — **2 passed**. Live authenticated shared-localhost test — Ollama `qwen2.5:1.5b` completed a text turn with status `completed` and conversation ID `43879e1900ff41d795ad34a44aed2469` while local-only mode and a loopback Ollama override were active. The live result proves local chat routing in this environment, not remote STT/TTS or external tool/provider acceptance.
- **Changed files:** `backend/app/api/settings.py`, `system.py`, `documents.py`, `creative/media.py`, `backend/app/schemas/__init__.py`, `backend/app/services/chat_service.py`, `creative/ai_editor.py`, `email.py`, `provider_state.py`, `science_explain.py`, `voice_session.py`, `backend/app/tools/media_tools.py`; tests `test_chat.py`, `test_creative.py`, `test_documents.py`, `test_phase_d_media.py`, `test_phase_k_preferences.py`, `test_provider_disconnect.py`, and `test_voice_live.py`; frontend `src/lib/i18n.ts`, `src/lib/types.ts`, and `src/views/SettingsView.tsx`.
- **Remaining:** local provider quality and voice/document/device/provider boundaries remain acceptance items; the full backend suite was not rerun after this final strict-Ollama override fix. PRIV-02 is locally verified for chat; broader external and production acceptance remain blocked.

### AUTH-03 implementation record — 2026-11-26

- **Finding:** access JWTs did not carry a session identifier, and authenticated API, creative-file, and voice-WebSocket paths did not consult refresh-session revocation. Logout revoked only the refresh secret; password change revoked refresh rows but left issued access JWTs usable until expiry.
- **Change:** each new access JWT now requires the ID of its active `RefreshToken` session row. Standard API dependencies, creative-file query-token authentication, and live voice WebSocket authentication verify that the row exists, belongs to the JWT subject, is not revoked, and has not expired. Missing/legacy session IDs fail closed with `SESSION_REVOKED`; the frontend's ordinary API 401 refresh-and-retry path was confirmed in `frontend-react/src/lib/api.ts`.
- **Refresh rotation:** refresh secret hashes rotate in place using a conditional SQL update, preserving one stable session ID and preventing two concurrent rotations from both succeeding. Logout revokes that session's access and refresh tokens; password change revokes all user sessions. Each login still creates an independent session.
- **Developer validation script:** `backend/tmp_verify_video.py` now uses an existing active session and reports that login is needed when none exists instead of minting an unbound access JWT.
- **Validation:** `python -m pytest -q tests\test_auth.py tests\test_auth_phase_l.py tests\test_creative.py tests\test_documents.py tests\test_voice_live.py` from `backend` — **53 passed**; a follow-up `python -m pytest -q tests\test_auth_phase_l.py tests\test_voice_live.py` after adding refresh-reuse assertions — **41 passed**. The complete backend suite then passed: **1,804 passed, 4 skipped**. Python compile check and `git diff --check` passed. Pylance confirmed all 3 `create_access_token` callers are compatible. No real deployment, concurrent multi-process refresh stress test, or cross-browser legacy-session acceptance was run.
- **Files modified in this slice:** `backend/app/auth/security.py`, `backend/app/api/auth.py`, `backend/app/api/deps.py`, `backend/app/api/creative/files.py`, `backend/app/api/voice.py`, `backend/app/models/refresh_token.py`, `backend/tests/test_auth_phase_l.py`, `backend/tests/test_voice_live.py`, and `backend/tmp_verify_video.py`.
- **Remaining:** run the complete backend suite, verify browser behavior through deployment/staging, and determine whether any external/manual clients depend on access tokens without session IDs. Password-reset/email verification remains blocked by AUTH-01's email-provider prerequisite.

### PRIVACY-01 implementation record — 2026-11-26

- **Finding:** the Settings privacy section showed export/delete controls but did not implement them; memory supported item deletion but no owner-scoped clear-all operation.
- **Change:** added `GET /api/auth/export` for downloadable owner-scoped JSON export, `POST /api/auth/delete-account` with password confirmation and refresh-cookie revocation, direct and known-child SQL record deletion, and `DELETE /api/memory` for clearing only the current user's memories and vector entries.
- **Frontend:** Settings now downloads account data, clears memories with confirmation, and password-confirms account deletion before reload.
- **Validation:** `python -m pytest -q tests\test_auth_phase_l.py tests\test_memory.py tests\test_memory_v2.py` — **36 passed**. React `npm run build` passed. Python compile checks and scoped `git diff --check` passed.
- **Validation update:** local uploads, generated outputs, and workspace roots are now removed by confirmed account deletion; the privacy regression also proves unrelated-user files remain intact. Remaining: credential/provider-object-store deletion where external services are involved, complete foreign-key/cascade coverage, and deployment/browser acceptance.

### AUTH-02 Creative Studio ownership follow-up — 2026-11-27

- **Finding:** shared-project authorization treated every active share as writable and ignored share expiry. Bulk timeline replacement also accepted foreign track/asset references. Project/template creation could bind another user's brand kit or media asset.
- **Change:** project reads require an active, unexpired share; mutations require owner or active editor access. Share roles and expiry are constrained. Timeline replacement validates submitted tracks, clip references, and asset ownership before replacing rows. Project create/update validate brand-kit ownership; custom template creation/application validate referenced media ownership. UTC-naive expiry values are derived explicitly from UTC-aware timestamps to match existing naive SQLAlchemy `DateTime` columns.
- **Regression coverage:** viewer and expired-share denial, active editor mutation, share-role validation, foreign track/asset rejection, foreign brand-kit rejection on create/update, and foreign template-asset rejection.
- **Frontend:** the Creative Studio share dialog now offers only supported `viewer`/`editor` roles and labels records as pending invites; it explicitly says email delivery/recipient acceptance are unavailable and that saving does not grant access.
- **Validation:** initial ownership suite — **8 passed**; expanded ownership and invitation suite — **10 passed**. Live account-to-account shared-localhost smoke: invitation pre-bound to the recipient, acceptance returned success, and the recipient could read the shared project. React `npm run build` passed. Python compile checks and scoped `git diff --check` passed. The full diff check also reports unrelated pre-existing trailing whitespace in `backend/app/services/notifications.py`; that file was not changed in this slice.
- **Changed files:** `backend/app/api/creative/_helpers.py`, `_schemas.py`, `assets.py`, `files.py`, `generate.py`, `media.py`, `projects.py`, `render.py`, `templates.py`, `timeline.py`, `backend/tests/test_creative.py`, and `frontend-react/src/views/CreativeStudioView.tsx`. The scoped changes are integrated with existing dirty work; nothing was staged or committed.
- **Remaining:** email delivery still requires an authorized mail channel. Cross-account authorization across the rest of the user-scoped API surface, shared multi-worker abuse controls, and privacy-safe logging remain open under AUTH-02.

## Requirement-family inventory

`P` = partially implemented; `N` = not implemented; `U` = implemented but unverified; `F` = fully implemented and verified. Current total: **0 F / 85 P / 23 N / 7 U of 115 families**. The router improvement above advances one privacy behavior but does not make the entire multi-model family fully accepted.

| ID | Requirement family | Status | Task |
|---|---|---:|---|
| 1.1 | Conversational intelligence | P | EXEC-01 |
| 1.2 | Advanced reasoning | P | EXEC-01, QA-01 |
| 1.3 | Planning and orchestration | P | EXEC-01, EXEC-02 |
| 1.4 | Agent architecture | P | EXEC-01 |
| 1.5 | Tool execution | P | EXEC-01, EXEC-02 |
| 1.6 | Response quality and verified receipts | P | EXEC-02, QA-01 |
| 2.1 | AI providers | U | MODEL-01 |
| 2.2 | Provider architecture and health | P | MODEL-01 |
| 2.3 | Intelligent model selection | P | MODEL-01, PRIV-01, PRIV-02 |
| 2.4 | Automatic failover | P | MODEL-01, EXEC-02 |
| 2.5 | Local AI | P | PRIV-01, PRIV-02, MODEL-01 |
| 2.6 | Model management | P | MODEL-01 |
| 3.1 | Memory categories | P | MEM-01 |
| 3.2 | Memory operations | P | MEM-01 |
| 3.3 | Memory intelligence | P | MEM-01 |
| 3.4 | Memory interfaces | P | MEM-01, QA-01 |
| 3.5 | Memory security | P | MEM-01, AUTH-02, TENANT-01 |
| 4.1 | Companion application and pairing | P | DEVICE-01 |
| 4.2 | Background execution and lifecycle | P | DEVICE-02 |
| 4.3 | Screen understanding | P | DEVICE-01 |
| 4.4 | App discovery and launching | P | DEVICE-01 |
| 4.5 | Phone interaction | P | DEVICE-01 |
| 4.6 | Application automation | P | DEVICE-01 |
| 4.7 | WhatsApp workflows | P | DEVICE-01, DEVICE-02 |
| 4.8 | Other phone communication workflows | N | DEVICE-01 |
| 4.9 | Device command protocol | P | DEVICE-01, DEVICE-02, EXEC-02 |
| 4.10 | Phone security | P | DEVICE-02, AUTH-02 |
| 5.1 | Browser automation | U | WEB-01 |
| 5.2 | Website task execution | P | WEB-01, EXEC-02 |
| 5.3 | Windows automation | P | WIN-01 |
| 5.4 | Computer-use reliability | P | WEB-01, WIN-01, EXEC-02 |
| 5.5 | Cross-platform computer automation | P | EXEC-01, WIN-01 |
| 6.1 | Gmail | P | INT-01 |
| 6.2 | Google Calendar | P | INT-01 |
| 6.3 | WhatsApp | P | DEVICE-01, INT-01 |
| 6.4 | Additional communication channels | P | INT-01 |
| 6.5 | Unified inbox | N | INT-01 |
| 6.6 | Communication intelligence | P | EXEC-01, INT-01 |
| 6.7 | Integration management | P | INT-01, AUTH-02 |
| 7.1 | File management | P | DATA-02, DOC-01 |
| 7.2 | Supported formats | P | DOC-01 |
| 7.3 | Document intelligence | P | DOC-01 |
| 7.4 | Document production | P | DOC-01 |
| 7.5 | Research engine | P | DOC-01, MODEL-01 |
| 7.6 | Knowledge management | P | DOC-01, MEM-01, TENANT-01 |
| 8.1 | Voice input | P | MEDIA-01 |
| 8.2 | Voice output | P | MEDIA-01 |
| 8.3 | Continuous voice interaction | P | EXEC-01, MEDIA-01 |
| 8.4 | Image understanding | U | MEDIA-01, MODEL-01 |
| 8.5 | Image generation and editing | U | MEDIA-01 |
| 8.6 | Audio and video | P | MEDIA-01 |
| 8.7 | Multimodal continuity | P | EXEC-01, MEDIA-01 |
| 9.1 | Background tasks | P | EXEC-02 |
| 9.2 | Scheduled automation | P | EXEC-02 |
| 9.3 | Event-triggered automation | N | EXEC-02 |
| 9.4 | Proactive assistance | P | EXEC-02 |
| 9.5 | Long-running workflows | P | EXEC-01, EXEC-02 |
| 9.6 | Personal productivity | P | EXEC-01 |
| 9.7 | Autonomous safety | P | AUTH-02, EXEC-02 |
| 9.8 | Approval policy | P | EXEC-01, EXEC-02 |
| 10.1 | Real-estate onboarding | N | TENANT-01, RE-01 |
| 10.2 | Property management | N | RE-01 |
| 10.3 | Property search and discovery | N | RE-01 |
| 10.4 | Real-estate CRM | N | RE-02 |
| 10.5 | Buyer and tenant assistance | N | RE-02 |
| 10.6 | Seller and landlord assistance | N | RE-02 |
| 10.7 | Valuation and market intelligence | N | RE-03 |
| 10.8 | Transactions and deal management | N | RE-02, RE-03 |
| 10.9 | Rental and tenancy management | N | RE-03 |
| 10.10 | Real-estate marketing | P | RE-02, RE-03 |
| 10.11 | Real-estate communication | P | RE-02, INT-01 |
| 10.12 | Real-estate analytics | N | RE-03 |
| 10.13 | African market specialization | P | RE-01, RE-03 |
| 10.14 | Real-estate AI assistant | N | RE-01, RE-02 |
| 10.15 | Real-estate multitenancy | N | TENANT-01, RE-01 |
| 11.1 | Authentication | P | AUTH-01, AUTH-03 |
| 11.2 | Authorization | P | AUTH-02 |
| 11.3 | Enterprise management | N | TENANT-01 |
| 11.4 | Multi-tenancy | N | TENANT-01 |
| 11.5 | Data security | P | DATA-01, DATA-02, AUTH-02 |
| 11.6 | AI and agent security | P | PRIV-01, EXEC-02 |
| 11.7 | Privacy and user control | P | PRIV-02, MEM-01, AUTH-02 |
| 11.8 | Audit and compliance | U | QA-01, TENANT-01 |
| 12.1 | Backend infrastructure | P | BASE-01, QA-01 |
| 12.2 | Database | P | DATA-01 |
| 12.3 | File storage | P | DATA-02 |
| 12.4 | Task infrastructure | P | EXEC-02 |
| 12.5 | Deployment | P | BASE-01, DATA-01, QA-01 |
| 12.6 | Hosting | U | DATA-01 |
| 12.7 | Monitoring and observability | P | QA-01 |
| 12.8 | Reliability and recovery | P | EXEC-02, DATA-01 |
| 12.9 | Production security | P | AUTH-01, AUTH-02, DATA-01 |
| 13.1 | Main interface | P | QA-01 |
| 13.2 | User workspace | P | TENANT-01, DOC-01 |
| 13.3 | Settings | P | PRIV-02, QA-01 |
| 13.4 | Device management interface | P | DEVICE-01, DEVICE-02 |
| 13.5 | Real-time experience | P | EXEC-01, EXEC-02 |
| 13.6 | Android experience | P | DEVICE-01, DEVICE-02 |
| 13.7 | Windows experience | N | WIN-01 |
| 13.8 | Cross-device continuity | P | EXEC-01, DEVICE-02 |
| 13.9 | Accessibility and localization | P | QA-01, RE-03 |
| 14.1 | User plans | N | COM-01 |
| 14.2 | SaaS billing | N | COM-01 |
| 14.3 | Usage management | P | MODEL-01, COM-01 |
| 14.4 | Administration | N | TENANT-01, COM-01 |
| 14.5 | Commercial analytics | N | COM-01 |
| 14.6 | Customer support | P | QA-01 |
| 15.1 | Backend testing | P | QA-01 |
| 15.2 | Frontend testing | P | QA-01 |
| 15.3 | Android testing | N | DEVICE-01, DEVICE-02 |
| 15.4 | Windows testing | P | WIN-01, QA-01 |
| 15.5 | Security testing | P | AUTH-02, QA-01 |
| 15.6 | Performance testing | P | QA-01 |
| 15.7 | Real-world acceptance testing | U | QA-01 and each provider/device task |
| 15.8 | Regression protection | P | QA-01 |

### RE-01 role-aware workspace follow-up — 2026-11-28

- **Change:** added `GET /api/real-estate/capabilities`, deriving the current role and mutation/visibility capabilities from the authenticated user and active organization membership. The React Real Estate view now persists the selected internal section and shows/hides CRM and agency/team navigation based on that response; owner/admin team membership is read from the organization API. Read-only roles do not see mutation forms.
- **Trust/UI accuracy:** overview counts are from the existing API records and are labelled as loaded counts; saved searches are labelled accurately rather than implying saved-property collections. Verification and legal ownership are not asserted by this UI.
- **Validation:** `python -m pytest tests/test_real_estate.py -q` from `backend` — **5 passed**. `npm run build` from `frontend-react` passed (existing mixed-import and large-chunk warnings remain). Pylance reported no diagnostics in `tests/test_real_estate.py` and no syntax errors in `api/real_estate.py`; existing unrelated warnings in `api/real_estate.py` are an unused `BadRequestError` import and unused `request` parameter. A local `git diff --check` reported no whitespace errors for the touched files.
- **Remaining:** the expanded specification is still far from complete; this does not add the property-detail/listing-moderation lifecycle, saved-property collections/comparison, verification/fraud review, maps, full CRM/messaging, property management, financial/market analytics, AI workflows, or the 30 end-to-end acceptance journeys. These remain unverified/incomplete in RE-01/02/03 and QA-01.

### RE-01 listing lifecycle and location privacy follow-up — 2026-11-28

- **Change:** added migration `v1v_property_listing_lifecycle` and an append-only status history. Creating listings starts in `draft`; direct status assignment is rejected. Authorized owners submit drafts, agency owners/admins or configured platform reviewers make explained approval/rejection decisions, and valid publish/pause/sold/rented/archive transitions are enforced by the API. Listings with history must be archived rather than deleted. Set `JALORA_REAL_ESTATE_MODERATOR_USER_IDS` to a comma-separated list of trusted Jalora user IDs to configure platform reviewers; empty by default.
- **Privacy and enquiry behavior:** public listing search/detail responses omit exact address, coordinates, owner/org IDs and source URL; owners, organization members and configured moderators retain authorized access. Public enquiries on published organization listings no longer require a buyer to join that organization; viewer members remain unable to create internal CRM records.
- **Validation:** `python -m pytest tests/test_real_estate.py tests/test_migrations.py -q` — **10 passed**. React production build passed. Alembic reports `v1v_property_listing_lifecycle` as the sole head. An optional offline `alembic upgrade --sql` attempt is blocked by pre-existing revision `m1a_schema_reconcile`, which calls live database inspection and cannot run against Alembic's mock connection; the migration test suite exercises upgrade behavior.
- **Remaining:** review approval is a listing-publication decision only; no ownership/title verification is implied. Evidence upload/review, centralized reviewer provisioning, rejection appeals, full listing edit wizard, search pagination, saved-property collections/comparison, and the broader acceptance suite remain outstanding.

### RE-01 saved-property workflow follow-up — 2026-11-28

- **Change:** added migration `v1w_saved_properties`, a user-owned saved-listing table with unique `(user_id, listing_id)` enforcement, collection and private-note fields, and owner-isolated save/update/remove/list APIs. Added a comparison API for 2–5 distinct accessible listings. The React workspace now saves/removes properties from discovery, edits saved collections/notes, and compares actual listing facts side-by-side while showing missing values explicitly.
- **Privacy:** favorite records remain private to the authenticated user; comparison and saved-property payloads use the same private-field policy as listing detail, so public buyers do not receive exact addresses, coordinates, owner IDs or source URLs.
- **Validation:** `python -m pytest tests/test_real_estate.py tests/test_migrations.py -q` — **11 passed**. React production build passed. Model/table creation, API ownership, unpublished-listing denial, note/collection updates, duplicate saves, deletion and comparison ordering are covered.
- **Remaining:** detailed listing page/media interactions, richer marketplace filters/pagination/sorting, search alerts, comparison-cost estimates, and full 30-journey acceptance remain open.

### RE-01 listing-detail and viewing-request follow-up — 2026-11-28

- **Change:** added a property-detail modal with authorized listing detail loading, image browsing, core property facts, property-linked enquiry and viewing-request forms. Requester identity is stored on viewing records; requesters can list and cancel their own requests while listing owners retain appointment management. A viewing cannot be linked to another user's lead. Migration `v1x_viewing_requesters` adds the nullable user reference using SQLite-compatible batch operations and an explicitly named foreign key.
- **Validation:** `python -m pytest tests/test_real_estate.py tests/test_migrations.py -q` — **12 passed**, including a standalone cross-user lead-link denial, owner confirmation, requester visibility/cancellation, full migration upgrade and downgrade round-trip. `alembic heads` reports `v1x_viewing_requesters` as the sole head. `npm run build` passed; existing mixed-import and large-chunk warnings remain.
- **Remaining:** this is not the full listing wizard or full detail-page specification. Floorplans/videos/virtual tours, verification evidence and history, reporting, share/compare interactions from detail, richer search/filter/pagination/map experiences, notification/calendar integration, full slot availability/conflict prevention, and the complete 30-journey acceptance remain open.

### RE-01 marketplace search and pagination follow-up — 2026-11-28

- **Change:** listing search now filters by locality, purpose, category, price range, bedroom/bathroom minimums and floor-area range; supports deterministic recent/price sorting and bounded offset pagination with total/has-more metadata. Invalid price/area ranges return explicit validation errors. The discovery view exposes city, purpose, category, budget, bedrooms and sort controls plus previous/next pagination; saved searches retain the active basic filters.
- **Validation:** search regressions cover locality/category/purpose/price/bedroom/bathroom filters, sort selection, total count, offset page behavior and invalid ranges. Latest `python -m pytest tests/test_real_estate.py tests/test_migrations.py -q` — **12 passed**. React production build passed with existing mixed-import and large-chunk warnings.
- **Remaining:** add the rest of the specified search dimensions and property-specific category fields, map/list synchronization, saved-search reapplication/alerts, broader test matrices, and full 30-journey acceptance.

### RE-01 verification workflow follow-up — 2026-11-29

- **Change:** added migration `v1y_property_verification_workflow` for `property_verifications` and append-only `property_verification_audit` records. Added private evidence submission, evidence-document ownership/status checks, open-request duplicate prevention, reviewer-only queue and decisions, needs-more-information resubmission, explicit status transitions and audit history. Listing detail now exposes only named verification checks and a scope disclaimer, never legal-ownership proof. The React Verification Centre supports submission, private-document selection, human review decisions and evidence downloads.
- **Safeguards:** identity verification is not treated as ownership verification; title/registry authenticity and legal ownership require consequential human review and are not inferred or fabricated. Verification evidence remains restricted to the submitter and designated platform reviewers.
- **Validation:** `python -m pytest tests/test_real_estate.py tests/test_migrations.py -q` — **13 passed**. `alembic heads` reports `v1y_property_verification_workflow` as the sole head. React production build passed. Live shared-localhost backend and frontend started successfully at `127.0.0.1:8000` and `127.0.0.1:5173`; a live listing and verification request were created through authenticated APIs, and a status text was successfully sent to a new authenticated Jalora chat conversation. Existing bundle-size and mixed-import warnings remain.
- **Remaining:** verification UI does not upload documents directly, agency/agent/identity-provider integrations remain external dependencies, fraud-report queues and duplicate/risk signals are not implemented, and no registry or legal-ownership integration is claimed.

### RE-03 property-management follow-up — 2026-11-29

- **Change:** added migration `v1z_property_management_workflow` for leases, rent records and maintenance requests. Added tenant-isolated lease/rent/maintenance APIs, lease date validation, recorded-payment versus due-record separation, maintenance assignment/status updates and database-derived property-management summary counts. The React workspace now exposes a Property Management section with lease, maintenance, lease-list and maintenance-list views.
- **Validation:** `python -m pytest tests/test_real_estate.py tests/test_migrations.py -q` — **14 passed**. React production build passed. `alembic heads` reports `v1z_property_management_workflow` as the sole head. Live backend was restarted and migration `v1z` applied successfully. Authenticated localhost smoke created a lease, submitted maintenance and returned summary counts: 1 active lease and 1 open maintenance request. A live status text was sent and completed in a shared Jalora conversation.
- **Remaining:** rent schedules, confirmed-payment provider workflows, tenant identity records, units/buildings, expenses, receipts, contractors, inspections and lease document workflows remain open. The implemented maintenance and lease records are local application records, not legal documents or confirmed payment/provider transactions.

### RE-trust listing-report follow-up — 2026-11-29

- **Change:** added migration `v1aa_property_listing_reports` for moderator-reviewable listing reports. Reports support named fraud/trust categories, duplicate-open-report prevention, designated-reviewer queue and resolution status/notes. Listing detail now provides a report-concern form with explicit human-review text.
- **Validation:** `python -m pytest tests/test_real_estate.py tests/test_migrations.py -q` — **15 passed**. React production build passed. `alembic heads` reports `v1aa_property_listing_reports` as the sole head. Live backend applied `v1aa`, accepted an authenticated active-listing report, and sent a completed status text to an authenticated Jalora conversation. Reports do not accuse users or alter listing status automatically; AI risk/scoring and image/duplicate automation remain open.

### RE-16 Real Estate AI data-summary follow-up — 2026-11-29

- **Change:** added a permission-aware `POST /api/real-estate/ai/query` endpoint that parses supported listing, lead, viewing and maintenance intents and summarizes only authorized database records. It returns named data sources and a fact/estimate disclaimer; it does not invent listings, appointments or financial facts. Added an AI Real Estate Assistant internal navigation view.
- **Validation:** `python -m pytest tests/test_real_estate.py tests/test_migrations.py -q` — **16 passed**. React production build passed. Live backend returned an actual maintenance summary, named `property_listings` and `property_maintenance_requests` as sources, and a final status text completed in an authenticated shared Jalora conversation.
- **Remaining:** the AI assistant is deterministic database summarization, not the complete central-model real-estate assistant. Natural-language search parsing, action preparation/approval, full conversation context, generated listing copy, market analysis and consequential tool verification remain open.

### RE-02 CRM follow-up — 2026-11-29

- **Change:** migration `v1ab_property_lead_crm_fields` adds CRM source, assigned-agent, follow-up date and lost-reason fields plus immutable property-lead activity records. Lead create/update/list, activity add/list and tenant-scoped CRM dashboard APIs are implemented. Dashboard counts come from live leads and viewings, including stage/source distribution, overdue follow-ups, upcoming viewings and conversion rate.
- **Validation:** `python -m pytest tests/test_real_estate.py tests/test_migrations.py -q` — **17 passed**. React production build passed. `alembic heads` reports `v1ab_property_lead_crm_fields` as the sole head. Live backend applied `v1ab`; authenticated smoke created a referral lead, recorded a call activity and returned CRM dashboard totals. A status text completed in an authenticated Jalora conversation.
- **Remaining:** configurable pipeline stages, lead reassignment UI, contact consent/preferences, external-source integrations, lead tasks, lost-lead workflow detail and full CRM communications remain open.

### RE-03 market-intelligence follow-up — 2026-11-29

- **Change:** added live asking-price market summary APIs and UI, plus fixed-rate mortgage and gross/net rental-yield calculators. Market responses identify the Jalora listing source, scope, sample size and explicitly state that asking prices are not completed transactions. Calculators show formulas, assumptions and limitations.
- **Validation:** `python -m pytest tests/test_real_estate.py tests/test_migrations.py -q` — **18 passed**. React production build passed. Live smoke returned 2 accessible listing records, a mortgage monthly payment and 12% gross yield. Final status text completed in an authenticated Jalora conversation.
- **Remaining:** trend history, completed-transaction data, regional confidence/sample metadata and external provider adapters are unavailable until verified market data sources are configured.

### RE-02/13 viewing and transaction follow-up — 2026-11-29

- **Change:** viewing creation and rescheduling now reject requested/confirmed overlaps on the same listing within a one-hour buffer. Existing CRM, viewing, offer and deal APIs retain permission isolation and requester/owner authorization.
- **Validation:** `python -m pytest tests/test_real_estate.py tests/test_migrations.py -q` — **18 passed**. React production build passed. Backend and frontend remained live on localhost. Final authenticated Jalora conversation status completed successfully.
- **Remaining:** external calendar availability, real-time reminders, offer expiry/counteroffer history and legally binding transaction milestones require provider/legal integrations and remain explicitly unclaimed.

### RE-11/17 property communications and documents follow-up — 2026-11-29

- **Change:** added migration `v1ac_property_documents_messages` for private property document records, property conversations and property conversation messages. Added document category/status/expiry APIs, private-document attachment validation, participant-only conversation creation/read/send APIs, read timestamps and ready-document attachment checks. The React workspace now exposes Documents and Messages sections.
- **Validation:** `python -m pytest tests/test_real_estate.py tests/test_migrations.py -q` — **19 passed** after correcting property-document status updates to use the JSON body contract. React production build passed. `alembic heads` reports `v1ac_property_documents_messages` as the sole head. Live backend health remained healthy after applying the migration, and an authenticated live smoke created a property conversation, sent a message and read it as the second participant.
- **Remaining:** direct property-document upload UI, OCR/search/version/retention workflows, external WhatsApp/SMS/email sending and real AI reply drafting require provider or document-service configuration. Existing general document upload APIs remain separate and no external message delivery is claimed.

### RE-04 natural-language discovery follow-up — 2026-11-29

- **Change:** added `POST /api/real-estate/search/interpret` to convert explicit natural-language requirements into existing structured discovery filters. It recognizes Kenyan city, property category, sale/rent intent, written/numeric bedrooms, bathrooms, budget, and stated amenities; explicitly reported unresolved nearby-facility requirements instead of silently discarding them. The Discover Properties UI now includes a natural-language search field that applies parsed filters to the existing marketplace endpoint.
- **Validation:** `python -m pytest tests/test_real_estate.py tests/test_migrations.py -q` — **20 passed**. React production build passed. Live parser smoke produced Nairobi, residential, rent, 2 bedrooms, 50,000 maximum budget and parking with no unresolved requirements. A status text completed in an authenticated Jalora conversation.
- **Remaining:** full model-backed NL interpretation, country/county/town parsing, amenity-to-category validation, nearby facility/POI providers and map synchronization remain external or later implementation work.

### RE-visual property-media redesign follow-up — 2026-11-29

- **Change:** redesigned the shared frontend palette toward an emerald/trust-accent light/dark system and added cross-tab IntersectionObserver reveal behavior with reduced-motion handling. Property cards now display the first actual uploaded photograph and a clear “Photographs unavailable” placeholder. Listing owners can upload JPEG/PNG/WebP photographs and remove authorized images; detail galleries use responsive local/remote image URLs and owner-only remove controls.
- **Backend:** added authenticated listing-media upload, 10 MB validation, local property-media storage, authorized media serving/deletion and owner/organization authorization. Existing `media_urls` JSON remains the reorderable listing-media source.
- **Validation:** `python -m pytest tests/test_real_estate.py tests/test_migrations.py -q` — **21 passed**, including uploaded-media serving, unauthorized upload denial and deletion. React production build passed. Live authenticated smoke uploaded a real JPEG to a live listing, linked it in `media_urls`, and sent a completed status text to an authenticated Jalora conversation.
- **Remaining:** full responsive listing wizard, image captions/provenance, cover/reorder UI, video/floor-plan upload, map tiles and provider-backed external POI displays remain later implementation work. The system does not fabricate listing photographs and explicit unavailable placeholders are used.

### RE-agent-map milestone — 2026-11-29

- **Media verification:** property photographs are stored under `upload_dir/property-media/{listing_id}`, associated with both listing `media_urls` and listing owner/organization authorization. Upload validates declared MIME and decoded PIL JPEG/PNG/WEBP content, dimensions and pixel limits; database and file write failures roll back the listing/media record. Unauthorized upload/delete and private retrieval restrictions are tested. A real live JPEG upload, unauthorized denial and deletion regressions passed.
- **Complete specifications:** listing model/API/UI now carry land area, toilets, living rooms, floors, plot dimensions, parking, year built, furnishing/condition/construction, accessibility, materials, deposit, service charge, other fees, frequency, lease duration, negotiability and availability. Migration `v1ad_property_complete_specs` and tests pass.
- **Agents and agencies:** migration `v1ae_real_estate_agents` adds listing assignment and user-scoped agent profiles. APIs verify organization membership before assignment/profile mutation. Agency inventory summarizes active database records. Migration `v1ae` passed 23 focused tests after replacing a destructive SQLite batch recreation with additive column/index operations.
- **Maps:** existing OSM/Nominatim/OSRM provider is exposed through Real Estate geocode, nearby-place and active-coordinate marker APIs. Discovery UI embeds OpenStreetMap and shows actual listing coordinates only when present. Live smoke geocoded Nairobi through OSM and returned nearby school results; external Google Maps key/provider remains optional and unclaimed.
- **Validation:** final Real Estate/migration suite — **24 passed**. React production build passed. Live backend health/database passed. Migration head: `v1ae_real_estate_agents`. Live status text completed in an authenticated Jalora conversation.
- **Official status:** media, listing specifications, agents and provider-backed geocoding/markers are **FULLY IMPLEMENTED AND VERIFIED** within the independent software/provider scope. External legal title/registry, real calendar providers, payment, OCR, video/floorplan storage and Google Maps credentials remain **PARTIALLY IMPLEMENTED or external blockers**.

### RE-multi-role discovery milestone — 2026-11-30

- **Change:** added a durable Real Estate account workspace model using existing `User.prefs` and organization memberships, plus onboarding/workspace-switch API and React controls. Added `PropertyRecentlyViewed` migration `v1af_property_recently_viewed`, automatic detail-view recording and a private recent-history API/UI. Expanded discovery with text/name/description/location search, currency, bathroom, land-area, amenity, agent, agency and listing-date filters, and combined SQL/amenity filtering with relevance/recent/price sorting. Added grid/list switching.
- **Validation:** migration head is `v1af_property_recently_viewed`. Focused suite — **25 passed** after a frontend duplicate-state fix and final build. React production build passed. Live smoke selected consumer/owner/investor workspaces, persisted an owner preference, recorded a recently viewed listing and returned one listing through combined search filters.
- **Official status:** multi-role preferences/workspace switching, onboarding, combined discovery search and durable recently viewed history are **FULLY IMPLEMENTED AND VERIFIED** for independent account/preferences scope. Role authorization still derives real organization membership/server permissions; role selection does not grant professional access. External professional verification, map/facility data providers and consequential communications remain separate blockers where applicable.

### RE-detail-customer-journey follow-up — 2026-11-30

- **Change:** completed detail-data retrieval and related-property recommendation APIs; the property modal now includes share, full-screen gallery, recently viewed persistence, saved-property, enquiry, viewing, report and similar-property actions. Added multi-role onboarding/workspace controls and combined discovery controls for text, city, purpose, category, budget, currency, bedrooms, bathrooms, land area, amenities, agent, agency and listing date. `PropertyRecentlyViewed` migration `v1af_property_recently_viewed` is the current head.
- **Validation:** `python -m pytest tests/test_real_estate.py tests/test_migrations.py -q` — **26 passed**. React production build passed. Live smoke returned a source detail with 2 bedrooms and 2 similar listings; live workspace smoke selected owner preference, persisted recent view and returned 1 combined-filter search result.
- **Official status:** role preferences/onboarding, workspace switching, recently viewed history, combined discovery filtering, list/grid controls and similar-property recommendations are **FULLY IMPLEMENTED AND VERIFIED** within the independent application scope. Professional role authorization still uses organization memberships and server permissions. External communications and map/provider credentials remain separate blockers.

### RE-agent-document-customer-detail follow-up — 2026-11-30

- **Change:** replaced the agent-profile placeholder with a persisted create/update form, preserving professional-verification disclaimers. Added direct property-document upload-and-link UI using the existing uploaded-document API and private property-document linkage. Added share, full-screen gallery and live similar-property actions to the property detail modal. Added durable recently viewed history and combined discovery filters, multi-role onboarding/workspace switching and a role-aware header.
- **Validation:** `python -m pytest tests/test_real_estate.py tests/test_migrations.py -q` — **26 passed**. React production build passed. Live detail smoke returned 2 similar listings and live workspace smoke passed role preference, recent-view and combined-search behavior. Migration head: `v1af_property_recently_viewed`.
- **Remaining:** property-specific offer expiry/counteroffer history, transaction document attachment UI, rental receipting/provider confirmation, developer projects and the full 30-journey browser acceptance remain open. External legal/payment/calendar/registry workflows are not claimed.

### RE-offer-negotiation-history follow-up — 2026-11-30

- **Change:** added migration `v1ag_property_offer_history` and append-only offer history events for submission and subsequent status/amount/terms updates. Added authorized history read API and Transactions UI history viewer. Counteroffer amount updates are supported through the existing offer update route.
- **Validation:** `python -m pytest tests/test_real_estate.py tests/test_migrations.py -q` — **26 passed**. React production build passed. Migration head: `v1ag_property_offer_history`. Live backend applied `v1ag`, accepted an offer and returned 2 history events. Status text completed in an authenticated Jalora conversation.
- **Official status:** local offer negotiation history is **FULLY IMPLEMENTED AND VERIFIED** within the application. Offer expiry, external payment, legally binding completion and provider-backed transaction workflows remain unimplemented and explicitly unclaimed.

### RE-two-phase continuity follow-up — 2026-11-30

- **Status:** Real Estate continuation remains active alongside General Jalora AI. The latest verified independent Real Estate milestone is append-only offer negotiation history; browser/session and scrollytelling milestones are recorded in `JALORA-GENERAL-AI-AUTONOMY-TRACKER.md`.
- **Validation:** browser + Real Estate + migration suites — **60 passed**. React production build passed. Live browser open/status/close smoke passed; live offer acceptance returned 2 history events. Migration head remains `v1ag_property_offer_history`.
- **Remaining:** developer projects, real rental receipting, legal/registry/title, external calendar/payment, OCR/video/floorplans and live provider acceptance remain explicit blockers. Continue from the next independent task in both trackers.

### RE-rent-schedule milestone — 2026-11-30

- **Change:** added migration `v1ah_property_rent_schedules` and a `PropertyRentSchedule` model/API/UI for period, due date, amount due/paid, currency, status, reference and notes. Added duplicate-period prevention and overpayment validation.
- **Validation:** combined browser/Real Estate/migration suite — **61 passed**. React production build passed. Migration head: `v1ah_property_rent_schedules`. Live smoke created a lease and a `due` rent schedule; browser status was correctly closed. Sticky scrollytelling stage and rent-schedule controls build successfully.
- **Official status:** manual rent schedules and arrears filters are **FULLY IMPLEMENTED AND VERIFIED** as internal records. External provider receipts, confirmed bank/mobile-money payments and provider reversals remain **NOT IMPLEMENTED / BLOCKED**.

### RE-rental-accounting-and-tenants milestone — 2026-11-30

- **Change:** added append-only rent payments and payment corrections (migration `v1ai_property_rent_payments`) with manual-recorded versus external-confirmed distinction, allocation limits, balances and correction chains. Added tenant records (migration `v1aj_property_tenants`) with owner/organization isolation and property/lease linkage validation. Added Tenant UI and manual payment UI under Property Management.
- **Validation:** combined browser/rent/tenant/migration suite — **63 passed**. React production build passed. Migration head: `v1aj_property_tenants`. Live smoke created active tenant, active lease, due rent schedule and an inspected browser page. No external payment was claimed.
- **Official status:** tenant records, lease linkage, rent schedule accounting and manual payment/correction records are **FULLY IMPLEMENTED AND VERIFIED** for internal records. Confirmed external payments and provider reversals remain **NOT IMPLEMENTED / BLOCKED**.

### RE-lease-inspection milestone — 2026-12-01

- **Change:** added migration `v1ak_property_lease_inspection_history` with append-only lease amendment snapshots and authorized property inspections/checklists/findings/follow-up records.
- **Validation:** combined Real Estate/browser/migration suite — **64 passed**. Live smoke amended a lease rent and created an inspection. Migration head: `v1ak_property_lease_inspection_history`.
- **Status:** lease history and inspection workflows are **IMPLEMENTED BUT UNVERIFIED** for real document/photo/legal review until UI acceptance and evidence uploads are expanded. External registry/legal-document approval remains blocked.

## Next execution order

1. Complete BASE-01 using a read-only inventory and non-destructive migration review; retain all dirty work.
2. Continue the independent P0 development/security tasks while production access remains blocked; do not expose secrets or mutate production.
3. Obtain verified mail delivery credentials for AUTH-01 and live provider/OAuth sandbox accounts for INT-01/MODEL-01.
4. Continue AUTH-02 across remaining user-scoped APIs and shared-worker abuse controls.
5. Obtain authorized Android/Windows hardware and build toolchains for DEVICE-01/02 and WIN-01.
6. Obtain production deployment access for DATA-01 and rollback/load/security acceptance.
7. Keep each row updated with changed files, exact tests/results, environment, acceptance evidence, and remaining blockers. Do not mark a family fully verified from mocks or code presence.
