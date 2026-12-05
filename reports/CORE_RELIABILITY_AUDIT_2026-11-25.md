# Jalora Core Reliability and Account Persistence Audit

**Date:** 2026-11-25
**Scope:** Feature execution, account authentication, conversation persistence, project/memory continuity, and deployment storage. Payments are excluded from this milestone.

## Status inventory

| Feature | Status | Execution evidence and limitation |
|---|---|---|
| Signup, duplicate-email handling, login, invalid-password handling | COMPLETE (local) | Backend tests and browser signup/login/error flows passed. Registration currently activates the account immediately; email verification is not implemented or required by the current flow. |
| Access-token renewal and session restoration | COMPLETE (local) | Expired access-token renewal, browser reload, HttpOnly refresh-cookie handling, and concurrent two-tab recovery passed in Chromium against an isolated backend/database. |
| Logout and session revocation | COMPLETE (local) | Logout revokes the refresh token and clears the cookie; a reload in either tab remains signed out. Conversation records are unchanged. |
| Conversation list, message persistence, search/archive/delete, and owner isolation | PARTIAL | Owner-scoped APIs, management operations, and save/restore across logout/login passed. A separate-process local SQLite restart acceptance also passed. Production storage remains unverified. |
| Database migrations | COMPLETE (local) | Empty-database upgrade, legacy adoption, schema guard, and downgrade/upgrade tests passed. |
| Workspace project CRUD and file scoping | PARTIAL | Local project CRUD, ownership, folder isolation, editing, export, and agent staging tests passed. A project and file survived a separate local backend-process restart; cross-deploy persistence depends on the unverified production volume. |
| Long-term and project memory | PARTIAL | 22 memory tests passed. Existing project-scoped capture/retrieval is present; automatic topic extraction and broader decision reconciliation remain limited. |
| Natural-language orchestration, tool selection, dependencies, and recovery | PARTIAL | 15 targeted workflow tests passed, including failure recovery and preventing unexecuted steps from being reported complete. Tests use controlled model/tool doubles; live provider acceptance was not performed. |
| Integrations and provider-backed actions | BLOCKED | Real provider execution requires configured per-user authorization and provider credentials. Mock/test results do not prove live delivery. |
| Chat execution UI and complete feature UX | PARTIAL | The auth flow is browser-tested. Feature-wide end-to-end execution and result rendering were not exhaustively tested in this milestone. |
| Android companion actions | BLOCKED | No physical-device acceptance was available; emulator/mock results are not treated as real-device verification. |
| Production SPA and API routing | COMPLETE (serving) | `https://jalora-ai.vercel.app/` returns the Jalora login UI, direct `/chat` navigation loads the SPA, and `/api/health` is proxied to Render. The Render root's JSON is the API service-status route, matching the published `main` routing; it is not the intended frontend URL. |
| Production authentication acceptance | BLOCKED | The production login UI and API route are reachable, and direct CORS preflight currently returns 200 with the exact Vercel origin and credentials enabled. No approved production test account was available. Public health reports `env=development`; the reviewed auth code sets the refresh cookie's `Secure` flag only in production mode, so Render must be corrected and cookie attributes rechecked before accepting production auth. |
| Password reset | MISSING | No password-reset endpoint or frontend flow was found. Gmail OAuth is per-user; the current `auto` email provider falls back to a mock without a connected user Gmail integration. A verified service-level transactional email sender/provider is required before secure recovery can be implemented and tested. |
| Production database and filesystem durability | BLOCKED | Render and Vercel health both report `database=ok`, but the public response reveals neither database type/URL nor filesystem mount. The Render environment and disk could not be inspected. The code defaults to SQLite and local data directories; without the documented `/var/data` persistent disk configuration, database and file storage may be ephemeral. |

## Confirmed causes and fixes

- The frontend persisted the access token but did not call the existing refresh endpoint. After expiry, the structured `401` response was thrown without a renewal attempt, so reloads could strand the user at authentication despite a valid refresh token.
- The frontend ignored the refresh token returned at login and manual logout only cleared local state, leaving the server refresh token active.
- The browser now stores the refresh token in an HttpOnly, SameSite=Lax cookie; refresh rotation is atomic with revocation, and logout/password change expire the cookie.
- The API client now renews once on authorization failures and retries the original request. The shared authenticated fetch path covers chat and workspace SSE, downloads, and other API calls. Live-call startup verifies/renews the session before opening its WebSocket.
- A browser-wide Web Lock serializes refresh/logout across tabs, and storage events synchronize access-token/logout state.
- Conversation history is already stored in the owner-scoped database and logout does not delete it. The unresolved persistence risk is deployment storage configuration, not the logout path.

## Production deployment findings

- The active UI is `https://jalora-ai.vercel.app`; its root displays the login form and a direct request to `/chat` loads the SPA. Vercel's `/api` rewrite reaches `https://jalora-ai.onrender.com/api/...`.
- The Render root returns a service-status JSON response. This is consistent with the published `origin/main` API root behavior and the documented split deployment; the Render URL is not the application UI URL. No frontend-serving code change was needed.
- Direct `OPTIONS` preflight to Render from the Vercel origin returned `200`, with the exact `Access-Control-Allow-Origin` and credentialed CORS headers. The Vercel rewrite is same-origin for browser HTTP API calls.
- The live `/api/health` response reports `env=development` and `database=ok`. It does not expose the database backend, connection URL, filesystem mount, or backup status. The repository has no Render manifest, so the actual environment variables and persistent disk must be verified in the Render dashboard.
- Production must report `JALORA_ENV=production`. The refresh cookie is HttpOnly, SameSite=Lax, and scoped to `/api/auth`; its `Secure` attribute depends on the production-mode setting. No production login was attempted, so the cookie header itself remains unverified. CORS is not a CSRF token; the browser flow also relies on the Lax cookie and bearer access tokens.
- Refresh rotation revokes the previous token, and revoked tokens are rejected. The refresh-token table has no token-family linkage, so family-wide revocation on reuse is not implemented.
- A controlled **local-only** restart test ran the backend application in two separate Python processes against one temporary SQLite database. It verified two conversations, user and assistant chat messages, workspace project metadata and a project file after restart, logout/login history preservation, and cross-account isolation. The temporary database and files were removed after the test. This is not evidence about the Render instance.
- Production authentication, multi-device behavior, and deployed history/project persistence were not tested: no authorized test-account credentials or Render restart access were available, and no production records were created.

## Validation

- Frontend production build: passed. Vite still reports existing bundle-size and mixed dynamic/static-import warnings.
- Browser authentication E2E: **4 passed**, including expired-token recovery in two tabs and logout persistence after reload.
- Backend auth/chat/workspace/migration regression set: **54 passed**.
- Current focused auth/migration/history/workspace regressions: **16 passed**.
- Local two-process persistence acceptance: passed for conversations/messages, workspace project/file, logout/login, and account isolation.
- Production Vercel browser check: login screen and direct `/chat` SPA route loaded; Vercel API health proxy and Render API health returned 200. This did not authenticate or create production data.
- Production CORS preflight: **200**, with the exact Vercel origin and credentialed CORS headers.
- Memory suite: **22 passed**.
- Orchestration/recovery subset: **15 passed**.
- Pylance diagnostics for `backend/app/api/auth.py`: none.
- Payment-related implementation and tests were not touched or run.

## Remaining work / acceptance blockers

1. In Render, verify the actual database URL/type and attached persistent disk. Set `JALORA_ENV=production` and confirm `JALORA_DATA_DIR`, `JALORA_UPLOAD_DIR`, `JALORA_OUTPUTS_DIR`, `JALORA_CREATIVE_DIR`, and the database path all point under `/var/data`; preserve and back up existing data before any migration or path change.
2. With an approved production test account and controlled restart window, validate login/logout, actual refresh-cookie attributes, renewal/rotation/reuse, password change, multi-tab/device behavior, history/project survival, and account isolation. Do not run these acceptance writes against an ordinary user account.
3. Configure a verified service-level transactional email sender and credentials in Render before implementing and testing password reset. The current per-user Gmail integration is not a recovery delivery service.
4. Complete live-provider, physical Android, and feature-wide UI acceptance separately; current mocks and unit tests are not real-world acceptance.

## Follow-up verification (2026-11-25)

- The full backend run from the repository root reported 1,793 passed, 4 skipped, and 4 failures. All four failures were restart-test subprocesses using the caller's working directory and failing with `ModuleNotFoundError: app`. Those subprocesses now use the backend directory derived from the test file; the four affected tests passed when rerun from the repository root.
- The workspace project API suite passed: 32 tests.
- The initial full React browser run reported 53 passed and 3 failed. The failures were a model-dependent email approval test, an obsolete Android browser-companion copy assertion, and a workspace test that did not wait for the asynchronous approval response. The email test now supplies a deterministic approval stream; the copy assertion matches the current UI; the workspace test waits for HTTP 202 and approves the action. All three affected browser tests passed in isolation.
- The React/TypeScript production build passed. Existing bundle-size and mixed-import warnings remain.
- Full backend and browser suites were not rerun after these focused fixes; do not treat the combined results as a clean full-suite pass.
- The worktree remains heavily dirty on `jalora-optimization`, with broad pre-existing changes. No commit or push was made: pushing an aggregate to `main` could include unreviewed changes and the branch is not aligned with `origin/main`.

This follow-up does not clear the production storage, real-provider, password-reset delivery, or physical Android acceptance blockers listed above.
