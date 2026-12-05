# Phase 1 - Jalora Discover Tracker

**Updated:** 2026-12-04
**Status:** Phase 1 active
**Scope:** Africa-ready marketplace architecture and locally verifiable internal workflows
**Current code migration head:** `v1ax_real_estate_money_decimal` (the Discover-specific migration nodes remain `v1at_discover_network` and `v1au_discover_sync`). Overall phase acceptance and current blockers are recorded in [`FIRST_RELEASE_ACCEPTANCE_REPORT.md`](FIRST_RELEASE_ACCEPTANCE_REPORT.md).

## Delivery status

| Workstream | Status | Evidence / remaining dependency |
|---|---|---|
| Source registry | IMPLEMENTED AND VERIFIED LOCALLY | The backend stores named sources, source type, connection method, country coverage, sync cadence, contact routing, attribution/update/deletion policies and sync status. API tests cover create/list and owner scoping. |
| External listing ingestion | IMPLEMENTED AND VERIFIED LOCALLY | Partner REST/CSV-style source records support idempotent import by `(source_id, external_listing_id)`, original and normalized data, source URL, active/withdrawn status and freshness confirmation. Synthetic partner import is repeated as update rather than duplicate. Sync-run history and failure state are persisted. A reusable CSV/fixture connector is implemented and tested; no real portal feed was claimed. |
| Canonical source/listing separation | IMPLEMENTED | External source records are separate from Jalora-managed listing records and preserve canonical-property linkage as an optional future/authorized mapping. No source record becomes a landlord-managed asset automatically. |
| Africa country configuration | IMPLEMENTED AND VERIFIED LOCALLY | API returns African country codes and native currency codes for Algeria through Zimbabwe. Natural-language parsing recognizes major African countries/cities and country/currency markers. |
| Categories and transaction types | IMPLEMENTED AND VERIFIED LOCALLY | API/search supports residential, commercial, industrial, agricultural, land, hospitality, mixed-use, development and other categories plus sale, rent, lease, short-stay and commercial lease types. |
| Natural-language search | PARTIALLY IMPLEMENTED | Typed backend parsing extracts city, country, currency, category, listing type, bedrooms, bathrooms, budget and amenities. Regression coverage includes Kenya and Nigeria examples. LLM-generated SQL is not used. Geospatial/scalable ranking, exchange-rate conversion and a dedicated search index remain future work. |
| Map discovery | PARTIALLY IMPLEMENTED | Existing OpenStreetMap and geocoding/listing-marker flows remain. External source records are not yet projected into canonical map search. |
| Public discovery and unified results | IMPLEMENTED AND VERIFIED LOCALLY | Public active-listing search/detail endpoints hide private address data. A unified Discover result endpoint combines Jalora listings with permissioned external source records while preserving source attribution and availability/freshness labels. API coverage verifies public detail/search and mixed internal/external results. |
| External property enquiry | IMPLEMENTED AND VERIFIED LOCALLY | Permissioned external source records accept enquiries and create participant-scoped local leads. Replay is denied by a duplicate marker. The API explicitly returns `delivery: not_sent` and `external_delivery_confirmed: false`; no external delivery is claimed. |
| Duplicate resolution | IMPLEMENTED WITH HUMAN REVIEW | Import calculates explainable confidence from country, city, property type, bedrooms, title and price. High-confidence matches link the source record to a Jalora listing; ambiguous matches remain `needs_review`; no source record is silently merged or converted into a managed asset. |
| Availability freshness | IMPLEMENTED LOCALLY | Source records retain confirmed/unconfirmed availability, active/withdrawn state, last-confirmed time and last-sync time. Real availability confirmation is external dependency-dependent. |
| Development inventory | IMPLEMENTED AND VERIFIED LOCALLY | Authorized users can create developments and distinct development units with unit reference, type, size, price/currency and availability. The React developer form and unit list pass browser acceptance. |
| Lead routing | PARTIALLY IMPLEMENTED | Existing listing leads, CRM, organization membership and viewing workflows remain integrated for Jalora listings. External source contact routing is stored architecturally but live partner routing requires agreements. |
| Saved search and alerts | PARTIALLY IMPLEMENTED | Saved-property and saved-search APIs/UI exist for authenticated Jalora users. Listing-change alert delivery based on synchronized source changes is not complete. |
| Property intelligence | PARTIALLY IMPLEMENTED | Existing local asking-price, mortgage and yield calculations exist. Production-grade source/sample/period intelligence is not complete. |
| Role-specific Real Estate UI | IMPLEMENTED AND LOCALLY VERIFIED | Prominent cards route consumers, tenants, owners/landlords, property managers, agents/agencies and developers to role-specific sections. Full role-shell visual acceptance remains in the browser suite. |
| Trust and moderation | PARTIALLY IMPLEMENTED | Existing verification, reports and moderation workflows remain. Source-specific verification expiry and investigation/appeal evidence requirements need further implementation. |
| External partner approvals | BLOCKED - EXTERNAL DEPENDENCY | No real portal, MLS or partner feed credentials, redistribution rights or data-sharing agreements are approved. No external scrape or redistribution is attempted. |
| Live lead/contact routing | BLOCKED - EXTERNAL DEPENDENCY | Partner-specific contact routing, consent and delivery require approved agreements and providers. |

## Verified evidence

- Isolated migration rehearsals reached `v1at_discover_network (head)` and `v1au_discover_sync (head)`.
- `tests/test_real_estate.py`: 38 passed after public discovery, external enquiry, source sync history, duplicate resolution, external result search and development-unit additions.
- React production build passed; existing dynamic-import and bundle-size warnings remain.
- Full isolated Real Estate Chromium suite: 8 passed in a fresh temporary database, including consumer/owner role switching, source disclosure and developer workspace navigation.

## Open implementation sequence

1. Execute real partner synchronization jobs with approved credentials and provider-specific retry schedules.
2. Preserve canonical physical-property review in a moderator workflow for ambiguous matches.
3. Add partner synchronization schedulers and proven recovery for live providers.
4. Add real geospatial radius/search index and cross-currency conversion with dated sources.
5. Add search-change alerts and explicit contact-routing rules.
6. Extend developer unit UI with unit creation/editing and unit-level discovery cards.
7. Complete public visitor discovery before authentication while protecting exact location and advertiser contact data.
