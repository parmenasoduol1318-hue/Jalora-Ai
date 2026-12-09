# Phase 2 - General Jalora AI and Autonomy Tracker

**Updated:** 2026-12-04
**Current status:** LOCALLY VERIFIED WITH EXTERNAL BLOCKERS
**Shared localhost chat acceptance (2026-12-04):** Sent `Reply with exactly:
JALORA-LOCAL-OK.` through the existing authenticated Jalora UI at
`http://localhost:8000/`; the same conversation displayed the reply
`JALORA-LOCAL-OK` and returned to an idle send state. This confirms one local
chat round-trip only; it does not certify external delivery or other workflows.
**Current delivery-cycle note:** Browser research now carries extracted page evidence into canonical TaskStep history; prompts direct multi-page comparison and honest reporting of missing or conflicting data. Controlled multi-page Chromium/API acceptance and browser regressions pass. The supplied-rate loan flow was also retried through the localhost chat UI and reached `completed`; the generated 36-month DOCX was downloaded and structurally verified. A full live-model natural-language research journey remains unverified.

**Visual continuation (2026-12-07):** Dashboard project/task/activity
summaries use existing authenticated data and quick prompts enter the
established agent/chat flow; project creation opens the existing persistent
Idea Projects form. Added a general Discover destination that submits a
source/citation-conscious research request through the existing task/chat
pipeline. The product views and server workflows are not replaced with sample
records. The Discover screen does not imply live research results before a
real task has run. See `PHASE_3_APPLICATION_UI_UX.md` for the
surface-by-surface visual implementation and remaining acceptance.

| Workstream | Status | Evidence / blocker |
|---|---|---|
| Browser lifecycle | FULLY IMPLEMENTED AND VERIFIED | Open/navigate/back/forward/close/status/inspect/scroll API and 63-test suite |
| Chromium suite reliability | IMPLEMENTED AND VERIFIED | The timezone regression no longer reuses a route-fetched APIResponse after consuming its body; it fetches stored settings via the test request fixture and fulfills deterministic JSON. The Workspace start-coding UI test now uses controlled SSE and verifies its request payload rather than invoking a real local model. Timezone alone and beside its Chat neighbor passed; the auth file passed 4/4 and the two-tab refresh test passed 5/5 repeats; full Chromium suite passed 61/61 twice with no skips. |
| Browser credential/auth | PARTIALLY IMPLEMENTED | Login values are encrypted at rest and injected only into the authenticated user's browser after approval; saved-login metadata is now owner-scoped and revocable in Integrations without returning secrets. `test_browser_phase_c.py` passes 36 tests, including cross-user listing/deletion denial and explicit missing-information/verification-required states. Saved credentials do not imply an active external session, and removing one cannot revoke a remote session. Website account creation, OAuth-backed website connections, refresh/revocation with providers, MFA/CAPTCHA handoff and audit history remain incomplete. |
| DOM/page understanding | PARTIALLY IMPLEMENTED | Browser extraction returns visible structured tables (caption, headers, bounded rows and truncation metadata), final redirected URLs, and concise source evidence. Task history links extracted pages and shows evidence summaries. Real Chromium regressions confirm evidence from two linked local pages persists as separate canonical task-step evidence and `browser_download` saves a controlled PDF as a retrievable owner-scoped artifact; the focused test verifies the owner can retrieve it and a different user receives 403. Browser automation + web research suites pass 64/64; broader real-site acceptance remains. |
| Website research and sources | FULLY IMPLEMENTED AND VERIFIED | Research guidance directs Jalora to follow relevant links, extract each useful page, cite exact URLs, compare independent sources, and state missing or conflicting evidence without guessing. Navigation alone is not treated as verified evidence; extracted page content is attached to canonical TaskStep history. For explicit multi-URL read requests, the graph now uses a deterministic extractive synthesis for the 0.5B survival model, requires exact URL citations, and returns `partial` rather than `completed` for empty or unusable synthesis. A live 2026-12-03 run read `https://docs.python.org/3/library/venv.html` and `https://packaging.python.org/en/latest/guides/installing-using-pip-and-virtual-environments/`, completed all plan steps, retained both sources, and returned both exact citations. 224 focused agent/router/routing regressions pass. Pagination recovery and broader public-site/account-creation acceptance remain. |
| Android device | PARTIALLY IMPLEMENTED | Backend/companion code exists; Android 0.2.3 was installed and launched on the Xiaomi 25078RA3EA (Android 16). Physical location acceptance remains blocked on the device owner's runtime permissions. |
| Device last-known location | PARTIALLY IMPLEMENTED | Additive migration has one head; Android-only pairing requires explicit `location.report` scope and a separate Android approximate-location permission. The native foreground companion requests network-provider updates at a conservative interval, reports capture time/accuracy, stops reporting on revoked authorization, and the owner UI shows the last point. Backend tests pass 28/28; targeted device browser acceptance passes 4/4, including denial of browser-only approval; APK 0.2.3 builds and launches on the paired Android 16 phone. The phone's notification and location permissions are denied, so no real location report was captured; physical consent/flow remains unverified. |
| Android foreground companion | IMPLEMENTED BUT UNVERIFIED END TO END | APK 0.2.3/versionCode 5 builds and is installed on the Xiaomi 25078RA3EA (Android 16). Physical launch revealed and fixed an accessibility-service instantiation crash; the service is now enabled/bound without a new crash. Android notification permission is currently denied on-device, so the foreground service did not start; notification grant, backend heartbeat, background polling, screen tasks, messaging and recovery still require owner-approved device verification. |
| Coding Workspace editor availability | FULLY IMPLEMENTED AND VERIFIED | Monaco CDN failure previously left the editor loading forever because the wrapper logs initialization rejection without settling its loading state. An editable text fallback now remains available and takes over after an 8-second load timeout; a Chromium regression blocks the CDN, edits a file, and verifies saved API content. The Workspace start-coding UI contract uses controlled SSE and asserts the exact request, avoiding external-model dependence. A separate project-to-test browser acceptance persists a passing pytest file, runs the workspace `pytest -q` action, and verifies the visible `1 passed` result; workspace project API suite passes 32/32. React production build and targeted/full Playwright regressions pass. |
| Coding Workspace persisted test history | IMPLEMENTED AND VERIFIED | Project-scoped `/api/workspace/test-runs` exposes bounded pytest results from canonical `TaskStep` records, including failed and passing output, exit code, duration, timeout and truncation metadata. The browser shows/reloads prior runs and allows safe pytest reruns; regression covers fail→fix→pass, refresh persistence and cross-user isolation. Workspace project API tests pass 33/33; targeted Chromium acceptance passes. |
| Windows desktop companion | PARTIALLY IMPLEMENTED | Standalone Python polling companion handles only the existing `remote.browser.open_url` queue with processed-command state and reconnection retry. Its backend regression tests pass in the 98-test device/generation batch, but it is not a native screen/UI automation agent; browser-closed, screen-reading, typing, recovery and duplicate-action acceptance remain unverified. |
| Local Jalora chat round-trip | FULLY IMPLEMENTED AND VERIFIED | Authenticated browser-origin request reached the isolated localhost API and local Ollama; qwen2.5:7b returned the requested confirmation with HTTP 200 and status `completed`, and the request/reply were persisted. On 2026-12-03, a fresh localhost UI send on `ollama:qwen2.5:0.5b` returned the exact `JALORA-LOCAL-OK.` after about two minutes; the UI left its send control idle. A new 30-second waiting hint tells users to keep the chat open and not resend. Clean SSE EOF now checks persisted task outcome or shows an explicit unverified result rather than leaving a spinner; controlled wait/EOF recovery regressions pass 3/3. The current acceptance used the `Local Verification` account, not the user's original account; these local smoke tests do not verify physical devices or external communication. |
| Supplied-rate loan calculation and DOCX | IMPLEMENTED AND VERIFIED FOR THE SPECIFIED FLOW | Retried through the localhost chat UI with principal KES 5,000,000, annual rate 14.4%, and 36 monthly periods. The task completed and produced a downloadable `Loan_Amortization_Schedule.docx` (HTTP 200; 38 table rows including header and totals). The document has all 36 monthly entries, a zero final balance, total paid KES 6,187,000.95 and total interest KES 1,187,000.95. The deterministic finance path avoids the malformed model-generated equation for this supplied-rate loan case. Math engine regressions: 166 passed. This does not claim that every symbolic-equation input is fixed. |
| Messaging | PARTIALLY IMPLEMENTED | Gmail/SMS/device foundations; live send/provider acceptance blocked |
| Financial autonomy | NOT IMPLEMENTED | No provider-backed account/transfer execution |
| Image generation | PARTIALLY IMPLEMENTED | Provider-independent image job and chat-image regression modules pass in the 98-test device/generation batch; no real provider credentials or billable provider request were used, so real generation remains unverified. |
| Video generation | PARTIALLY IMPLEMENTED | Async job/storyboard/UI architecture and controlled generation tests pass within the 98-test batch; real provider generation remains unverified. |
| Tables and charts | IMPLEMENTED AND VERIFIED | Supplied-data CSV/SVG visualization APIs and interactive frontend preview pass Creative tests |
| Data analysis | IMPLEMENTED AND VERIFIED | Authenticated CSV upload persists the source asset, validates UTF-8/size/row/column limits, identifies numeric/text columns and missing values, calculates real min/max/mean/median and distinct/text summaries, and populates the interactive table/chart workspace; 13/13 Creative tests pass and live analysis returned 3 rows with real Income statistics |
| 3D generation/viewing | IMPLEMENTED WITHOUT PROVIDER GENERATION | Owner-scoped GLB/glTF/OBJ/STL validation, asset picker, Three.js orbit/zoom/pan, wireframe, lighting and reset-camera controls exist; text/image-to-3D provider remains unavailable |
| True 3D data charts | IMPLEMENTED AND VERIFIED | Three.js 3D line, scatter and surface projections use actual X labels/Y values; Z uses categorical series positions without fabricated Z values; JSON underlying-data export and full-screen control; 41/41 focused tests pass |
| Scrollytelling | IMPLEMENTED BUT UNVERIFIED | Sticky RAF/canvas architecture exists; real assets and viewport acceptance remain |

## Final pre-deployment reconciliation

- Historical backend baseline before the current deployment hardening:
  1882 passed, 4 skipped.
- Telnyx/Twilio: 20 passed separately.
- Historical isolated Chromium result: 76 passed; the fresh 80-test rerun
  completed with 74 passed and 6 failed. Auth persistence and three chat
  cases subsequently passed in isolation after updating refresh-cookie
  assertions and isolating browser setup. A full rerun with CI retries is in
  progress; current full browser acceptance remains incomplete.
- React production build passed.
- Public visitor discovery, public/internal enquiry, file metadata organization
  and live development backend health are locally verified.
- Live provider delivery, native Android/Windows execution, real phone calls,
  production database and independent security acceptance remain blocked.

## Current local verification

- Complete backend baseline before the final two focused test additions:
  2006 passed, 4 skipped. Final deployment/money-focused regression:
  92 passed, 1 skipped.
- Telnyx/Twilio transport modules: 20 passed separately.
- Fresh 80-test isolated Chromium rerun: 74 passed, 6 failed before auth-test
  corrections. Auth persistence: 3/3 passed after updating tests to the
  HttpOnly cookie/token-rotation contract. Three chat cases timed out during
  suite setup but passed in isolation. Final full CI-retry suite exited 0 with
  79 passed and 1 flaky; the math-copy test passed on retry.
- React frontend production build passed.
- Voice transport collection/environment blocker was resolved locally in the current environment; live provider calls still require approved phone accounts and legal permissions.

## Persistent Idea Projects continuation - 2026-12-07

**Status:** Implemented and locally verified as a scoped project workspace; this
does not certify general-purpose human-level autonomy or external account/device
automation.

- Added project objectives, type/status, success criteria, resources, current
  milestone and optimistic revision numbers. Project edits use an atomic
  revision compare-and-swap; conflicts return a structured HTTP 409.
- Added append-only project activity, comments, content versions and
  revision-checked restore. Version snapshots exclude private conversation IDs
  and task links.
- Added registered-user invitations with expiry, accept/decline, owner/admin
  team controls, editor/reviewer/viewer roles, and membership revocation.
- Tagged project tasks relationally. Members can list project-owned tasks and
  Jalora context reads only linked project tasks from active members; it does
  not import collaborators' unrelated tasks or their private chat history.
- The project UI supports search/status/archive filters, objective and
  milestone editing, team roles, invitations, discussion, task history,
  versions and restore. "Start developing" enters the existing chat flow with
  `idea_project_id`; the resulting task is associated with that project.
- Briefs/objectives are user-entered; the Start action passes them to the
  existing model flow. Automatic natural-language field extraction and
  external-provider account login are not claimed.

Validation on the local worktree:

| Check | Result |
|---|---|
| Idea Project API/collaboration regressions | 9 passed |
| Idea Project plus Alembic migration regressions | 16 passed |
| Chat service regression module | 70 passed |
| Chromium Idea Projects/dashboard journey | 4 passed, including project-linked chat request, eight scenes, scroll progress, mobile width and reduced motion |
| React production build | Passed with existing Vite chunk/dynamic-import warnings |
| Ruff selected `F821`, `I001`, and `F401` checks for the changed project files | Passed |

No live external provider, third-party account, public production site,
Windows/Android human-like control, or video-frame asset was exercised. The
work remains local and undeployed; Phase 2's broad autonomy and external
acceptance gates remain open.
