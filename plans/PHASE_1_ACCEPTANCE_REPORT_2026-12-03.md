# Phase 1 Real Estate Acceptance Report

> Historical 2026-12-03 snapshot. Current candidate evidence and release
> decision are maintained in
> [`FIRST_RELEASE_ACCEPTANCE_REPORT.md`](FIRST_RELEASE_ACCEPTANCE_REPORT.md).

**Date:** 2026-12-03
**Decision:** **NOT ACCEPTED - Phase 1 remains open**
**Phase 2:** Not included in this acceptance decision; later user scope permits Phase 2/3 implementation without accepting Phase 1

## Summary

Most locally implemented Real Estate workflows are in place and the available
backend, browser, and frontend checks pass. Phase 1 cannot be accepted because
tenant-facing maintenance evidence upload/retrieval is now implemented and
locally verified; the remaining acceptance blockers are approved
communication/payment/legal providers, a confirmed deployment database,
physical-device acceptance, and an approved environment for the blocked voice
transport tests. These gates remain explicit rather than represented as
passing.

Playwright now starts an isolated backend, frontend, and temporary database by
default; reusing existing services requires the explicit
`JALORA_E2E_REUSE_SERVERS=true` opt-in. The first run in this cycle reused a
pre-existing local service and received HTTP 405 for the tenant-invitation
request. The full Real Estate suite was then rerun against isolated services
and passed. That initial run created test records in the local development
database; its generated public listing was paused and its uploaded photo
removed. Other uniquely labeled test records remain there. No production
database was migrated and no external provider action was performed.

## Verified implementation and evidence

| Area | Result | Evidence |
|---|---|---|
| Backend regression | Pass with explicit exclusions | `pytest -q --ignore=tests/test_voice_telnyx.py --ignore=tests/test_voice_twilio.py`: 1,876 passed, 4 skipped. The prior `datetime.utcnow()` deprecation was removed. |
| Cross-role and financial-integrity regression | Pass locally | API tests cover outsider/foreign-organization access denial, suspended and removed membership, tenant-only lease/rent views, one-time invitation replay/revocation, buyer identity versus agency membership, payment correction and external-confirmation rejection, decimal expense precision/void history, currency separation, and export formula safety. |
| Jalora Discover foundation | Pass locally | 38 Real Estate API tests pass, including public active-listing search/detail with private-address protection, unified internal/external results, external-property local enquiry and duplicate replay denial, Africa/currency data, source registry and sync history, idempotent partner source import, original/normalized provenance, withdrawal/freshness state, explainable duplicate confidence, external source-result search, natural-language Lagos/Nigeria parsing, development projects and distinct unit inventory. Isolated migrations reach `v1at_discover_network (head)` and `v1au_discover_sync (head)`. Real external feeds and approved live lead delivery remain blocked. |
| Real Estate browser acceptance | Pass | Chromium Real Estate E2E spec: 8 passed against isolated services. It covers persona workspace entry points and honest marketplace-source disclosure, seller/buyer document review and executed-copy upload/download/close, public enquiry/viewing through lease and tenant claim, and owner photo upload displayed to the seeker. |
| Complete Chromium suite | Pass | Final isolated Chromium rerun: 75 passed. Calendar approval normalization, chat copy, chat media-history restoration and agent role journeys all passed. |
| Complete backend baseline | Pass with explicit exclusions | `pytest -q --ignore=tests/test_voice_telnyx.py --ignore=tests/test_voice_twilio.py`: 1881 passed, 4 skipped. Telnyx and Twilio transport modules were later run separately and passed 20/20. |
| Plan-wide local implementation audit | Pass locally | Historical plans under `plans/` were reconciled against source. Advanced document organization, metadata/tagging, duplicate detection, search and merge output were added with migration `v1av_document_metadata`; focused document/tool suite passed 14/14. Final backend baseline after this change passed 1882/1882 eligible tests with 4 skipped. |
| Public visitor discovery | Pass locally | Unauthenticated login surface exposes public property discovery and an explicit public enquiry form. API tests verify active-listing privacy, external/local enquiry status and replay denial; Chromium public-discovery acceptance passed. |
| Responsive browser acceptance | Pass | One workspace test passed at desktop, tablet, and mobile widths. |
| Frontend build | Pass with retained warnings | `npm run build` completed (TypeScript and Vite). Vite still warns about dynamic imports of `api.ts` and `three` alongside static imports, and the large main chunk; no build failure resulted. |
| Archive API and PDF validation | Pass | Focused API test passed, including malformed and oversized PDF rejection, valid PDF upload/download, and participant/outsider authorization. |
| Creative regression | Pass | `test_creative.py` and `test_phase_d_image_generation.py`: 53 passed. |
| Ollama evaluation regression | Pass | `tests/test_ollama_eval.py`: 5 passed, 1 skipped. The test patches the settings reference used by `model_router`, avoiding unintended local-tier configuration leakage. |
| Executed-copy upload failure | Fixed locally | The UI previously sent archival PDFs through general `/api/documents` ingestion, which starts document processing. It now submits to a seller-authorized, deal-scoped archival endpoint that validates and stores the parsed PDF directly, records history, and preserves participant-only download and close checks. Signature authenticity and settlement remain unverified. |
| Voice regression | Pass for transport modules | `test_voice_telnyx.py` and `test_voice_twilio.py`: 20 passed separately. Live phone/provider and hardware-call acceptance remain external. |
| Migration compatibility | Local development upgraded; production validation blocked | Pre-v1av local backup retained. `dev.db` upgraded to `v1av_document_metadata` and the backend health/database probe passed. Isolated migration rehearsals pass. The intended production database, off-site backup/restore owner and production authorization remain unidentified. |
| Playwright isolation | Hardened | Existing servers are no longer reused by default. `JALORA_E2E_REUSE_SERVERS=true` is required to opt into reuse, preventing accidental test writes to a shared local database. |
| Maintenance tenant/owner workflow | Pass | Implemented lease-linked tenant request submission with up to 10 uploaded evidence files, attachment metadata, participant-scoped download, owner/manager request listing, and property-owner summary counts. API permission regression passes; all 7 isolated Real Estate Chromium journeys pass, including upload, submission, tenant download, and landlord retrieval. |
| Focused post-change regressions | Pass | `tests/test_real_estate.py`: 35 passed; `tests/test_chat.py`: 70 passed; direct SymPy feedback Chromium test passed; agent lead/viewing and tenant/owner multi-role dashboard Chromium acceptance passed; frontend TypeScript/Vite production build passed with existing chunk/import warnings. |

## Tracker reconciliation

The following statuses match the implementation and test evidence recorded in
[`PHASE_1_REAL_ESTATE.md`](./PHASE_1_REAL_ESTATE.md):

| Tracker area | Reconciled status |
|---|---|
| Listings, search, detail, and media | Implemented and locally verified, including owner upload and seeker display in Chromium |
| Multi-role onboarding and workspaces | Implemented and verified by API/browser coverage; direct consumer, tenant, owner/landlord, property manager, and agent/agency entry cards are present |
| Property marketplace source | Jalora-owned listing records and workflows verified locally; no external property portal/MLS feed is connected or claimed |
| Offers, history, and transactions | Local review-record workflow verified; legal execution, title transfer, and settlement not verified |
| Agency enquiry-to-offer and authorized follow-up | Local API/browser workflow verified; outbound communication remains open |
| Renter-to-tenant account journey | Verified through local lease, invitation, claim, and scoped portal records |
| Leases, rent schedules/payments, tenant portal, renewal reporting/offers, lease history, inspections, and work-order status history | Implemented and locally verified; external settlement and physical-device acceptance remain open |
| Maintenance evidence and tenant submission | Implemented and locally verified after tracker reconciliation; API and 7-journey Chromium suite pass |
| Organization and teams | Implemented and verified by API/browser and permission tests |
| Organization-aware background operations | Authorization paths exist; physical-device business-operation acceptance is unverified |
| Landlord reports and expenses | Local records, currency-separated totals, owner scoping, exports, and financial edge cases verified; expenses remain owner-entered |
| Voice regression | Phase F/H tests pass; Telnyx/Twilio transport collection remains blocked by Windows Application Control |
| Calendar, payment, and legal integrations | Not implemented/blocked pending approved providers, credentials, and legal requirements |

## Unresolved acceptance gates

1. Identify the intended deployment database and approve a deployment-specific
   migration plan. The isolated SQLite lifecycle rehearsal is complete, but
   production compatibility remains unverified. Because downgrading v1as drops
   Phase 1 data, define a backup/forward-fix recovery strategy rather than
   treating schema downgrade as a safe production rollback. Do not use the
   development SQLite database as a substitute for production.
2. Provide approved providers, credentials, and legal requirements before
   implementing or claiming external email/calendar delivery, payment
   confirmation/settlement, e-signature, title, or escrow behavior.
3. Execute cross-role business operations on an approved physical-device
   environment; current API/browser coverage does not prove device acceptance.
4. Run both voice modules in an environment where the native `sentencex`
   dependency is permitted by host policy.

Local invitations, owner-entered expense/rent records, and uploaded PDFs are
not evidence of external communication, money settlement, valid signatures,
or title transfer. Until the open gates are resolved and the complete required
regression is executable, Phase 1 remains **not accepted**. The latest user
scope permits Phase 2/3 implementation to proceed independently; that does not
lower or satisfy any Phase 1 acceptance gate.
