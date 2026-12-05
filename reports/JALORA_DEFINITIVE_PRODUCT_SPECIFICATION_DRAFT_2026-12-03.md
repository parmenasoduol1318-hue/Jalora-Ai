# Jalora Definitive Product Specification Draft

**Date:** 2026-12-03
**Basis:** Comprehensive audit report plus final Jalora product vision
**Status:** Specification draft for product-owner review
**Implementation mode:** Specification only; no code or tracker changes

## 1. Product definition

Jalora AI is a unified intelligent personal, professional and business platform.

It combines:

- Conversational AI.
- Multi-model reasoning and routing.
- Persistent, controlled memory.
- Autonomous and approval-gated task execution.
- Web research and browser interaction.
- Email, contacts, calendar and voice.
- Coding and project workspaces.
- Creative and document production.
- Android and Windows device automation.
- Organizations and teams.
- A complete African-focused Real Estate ecosystem.

Jalora is not a chatbot-only product. It is a central operational assistant that understands intent, plans work, chooses authorized tools, executes permitted actions, verifies outcomes and reports evidence.

## 2. Product principles

1. **Intelligence:** understand questions and complex objectives.
2. **Action:** perform only authorized, executable tasks.
3. **Personalisation:** adapt without losing privacy or consent.
4. **Memory:** retain relevant context with clear user control.
5. **Multimodality:** support text, voice, images, audio, video and documents.
6. **Connectivity:** integrate websites, accounts, applications and devices.
7. **Autonomy:** complete recoverable work with bounded retries.
8. **Reliability:** never present planned or simulated work as real-world completion.

## 3. User groups

Jalora must support:

- Ordinary individuals.
- Students and educators.
- Professionals.
- Entrepreneurs and business owners.
- Organizations and institutions.
- Property seekers and buyers.
- Renters and tenants.
- Homeowners and sellers.
- Landlords and property managers.
- Independent agents.
- Real Estate agencies.
- Developers and investors.
- Platform administrators.

The interface must adapt by role and organization membership while preserving access to the general Jalora assistant.

## 4. Unified application areas

The application must expose:

1. Home / AI Assistant.
2. Dashboard.
3. Real Estate.
4. Research and Browser.
5. Coding Workspace.
6. Creative Studio.
7. Projects.
8. Tasks and Approvals.
9. Documents and Files.
10. People and Contacts.
11. Communication and Voice.
12. Calendar and Schedules.
13. Devices and Automation.
14. Integrations.
15. Organizations and Teams.
16. Memory and History.
17. Notifications.
18. Settings and Security.

The areas must share authorized context and avoid disconnected duplicate workflows.

## 5. AI assistant requirements

### 5.1 Conversation

- Natural-language intent and follow-up handling.
- Multi-step instructions and corrections.
- Clarification for genuinely missing information.
- Selected-language consistency.
- Markdown, tables, citations, images and document outputs.
- Account and conversation-level context boundaries.

### 5.2 Reasoning

Jalora must support basic through advanced:

- Mathematics and statistics.
- Physics and chemistry.
- Biology and science.
- Engineering and computing.
- Economics and finance.
- Academic research.
- Business and Real Estate analysis.
- Legal/policy information without presenting unverified legal authority.

Deterministic calculations must be independently verified. AI output must not replace calculation evidence.

### 5.3 Multi-model routing

The router must consider:

- Task complexity.
- Required modality.
- Reasoning capability.
- Context length.
- Latency.
- Cost.
- Privacy.
- Provider health.
- User and organization policy.

The system must support provider health checks, retries, fallbacks and truthful outage reporting.

### 5.4 Current information

Live information requests require:

- Search.
- Source opening.
- Evidence extraction.
- Source title/URL/time metadata.
- Conflict reporting.
- Freshness uncertainty.
- No fabricated source or retrieved result.

## 6. Memory and personalization

Memory must be:

- User-owned.
- Explicit or clearly authorized.
- Sensitive-data protected.
- Topic and project scoped.
- Correctable.
- Exportable/deletable.
- Excluded by user preference.
- Isolated across users and organizations.

Every retained memory should have:

- Origin.
- Conversation/project context.
- Timestamp.
- Content.
- Classification.
- Retention and deletion status.

Cross-chat continuity must recover relevant project decisions, progress and blockers without leaking unrelated context.

## 7. Task execution contract

Every significant task must expose:

- Received.
- Understood.
- Planned.
- Waiting for approval.
- Waiting for user input.
- Running.
- Completed.
- Partially completed.
- Failed.
- Cancelled.

The task engine must preserve:

- Plan.
- Step dependencies.
- Tool/capability.
- Arguments.
- Evidence.
- Verification status.
- Approval state.
- Error code.
- Completed/remaining work.

The engine must not mark a task complete merely because:

- A file was created.
- A database row was saved.
- A browser page opened.
- A provider returned a request ID.
- A mock result was returned.
- A model emitted prose.

## 8. Approval policy

The system must require approval for:

- External sending.
- Payments and purchases.
- Publishing or public submission.
- Sensitive account changes.
- Deleting important data.
- Consequential device actions.
- Signing or submitting regulated documents.
- External file or account modification.

Approval previews must show:

- Exact recipient/action.
- Data or amount.
- Destination.
- Reversible/non-reversible consequence.
- Scope and authorization.

Approvals must be logged and revocable before execution.

## 9. Real Estate ecosystem

### 9.1 Discovery

Required:

- Natural-language search.
- Location, budget and property filters.
- Listing detail and media.
- Comparisons and similar properties.
- Saved searches and favourites.
- Nearby amenities.
- Recently viewed records.

### 9.2 Seeker and buyer workflows

Required:

- Enquiry.
- Viewing.
- Follow-up.
- Offer.
- Counteroffer.
- Negotiation history.
- Buyer decision tracking.

### 9.3 Landlord and property management

Required:

- Properties and portfolios.
- Tenants.
- Leases.
- Rent schedules.
- Payment and correction records.
- Partial/overpayment handling.
- Arrears.
- Renewal and termination.
- Maintenance.
- Inspections.
- Expenses.
- Property and landlord reports.

Real payment settlement must be clearly separate from internal payment records.

### 9.4 Agency workflows

Required:

- Agency profile.
- Staff and invitations.
- Roles and permissions.
- Listing assignment.
- Lead and enquiry management.
- Viewing coordination.
- Offers and deals.
- Commission/fees where approved.
- Staff and agency reporting.

### 9.5 Transactions

External integration is required for:

- Identity verification.
- Ownership/title verification.
- Valuation.
- Contract and document signing.
- Escrow/payment settlement.
- Legal completion.

Jalora must label internal workflow records as unverified until authoritative evidence exists.

## 10. Browser and website agent

The browser agent must support:

- Open/navigate/back/forward.
- Read and inspect DOM/content.
- Click/type/select/scroll.
- Follow links and pagination.
- Download permitted files.
- OCR/screenshot.
- Table/document extraction.
- Redirect/error recovery.
- Evidence and source citations.

Authenticated actions require:

- Explicit connection.
- Secure credential handling.
- OTP/MFA/CAPTCHA user handoff.
- Session verification.
- Approved sensitive action.
- Revoke/disconnect support.

The browser must not claim account connection based only on saved credentials.

## 11. Communication

### Email

- Inbox/search/read/thread.
- Summaries and drafts.
- Attachments.
- Separate recipient approval.
- Send receipts and reconciliation.

### Messaging

- Supported official integrations only.
- Recipient resolution.
- Conversation access.
- Draft/preview/approval.
- Provider confirmation.

### Calendar

- Timezone-aware event CRUD.
- Availability.
- Meeting preparation.
- Reminders and conflicts.

### Voice

- Microphone/STT.
- Live in-app voice.
- TTS.
- Turn-taking and interruption.
- Approval through voice or UI.
- External call providers where configured.

Call recording is excluded until consent/storage/retention/legal controls are implemented.

## 12. Coding Workspace

The Coding Workspace must provide:

- Projects and file tree.
- Editor and syntax highlighting.
- Search and diagnostics.
- Diff previews.
- Terminal/build/test execution.
- Debugging support.
- Test history.
- Sandboxed file operations.
- Git workflows.
- External coding-agent preview and approved apply.
- Project milestone and task tracking.
- Evidence for applied/rejected changes.

A project is complete only after tested against its requirements.

## 13. Creative Studio

### Images

- Text-to-image.
- Upload/edit/variation.
- Provider selection.
- Quality validation.
- Preview/download/export.

### Video

- Text/image-to-video where supported.
- Timeline/trimming/transitions.
- Captions/audio/overlays.
- Progress/render/export.

### Audio

- Speech synthesis.
- Transcription.
- Audio processing.
- Voiceover assets.

### Data

- CSV/spreadsheet ingestion.
- Real data summaries.
- Tables and 2D/3D charts.
- Honest 3D axis semantics.
- Export.

### 3D assets

- Upload/view/rotate/zoom/pan.
- Lighting/wireframe.
- Asset library.
- Supported generation/export workflows.

Procedural, mock and provider-generated outputs must remain clearly labeled.

## 14. Android companion

The Android companion must provide:

- Consent-based pairing.
- Secure device identity/token.
- Heartbeat and poller status.
- App inventory.
- Screen/Accessibility/OCR.
- Launch/click/type/scroll/swipe.
- Notifications and supported settings.
- Command acknowledgement and evidence.
- Reconnection and revocation.
- Foreground status.

A heartbeat is not command verification.

## 15. Windows companion

The Windows companion must eventually provide:

- Pairing and secure authentication.
- Window/app inventory.
- Screen capture and OCR.
- Keyboard/mouse control.
- Browser interaction.
- File operations.
- Desktop app automation.
- Command polling/status/evidence.
- Reconnection and revocation.

The current browser URL polling utility is only a partial precursor and must not be described as native desktop automation.

## 16. Lost-device protection

Where OS permissions permit:

- Registered device status.
- Last-known location and timestamp.
- Live location where explicitly authorized.
- Remote alarm.
- Reconnect alerts.
- Device revocation.
- Offline and power-state limitations.

No feature may promise covert tracking or unconditional alarm behavior.

## 17. Device/OS restrictions

Implementation must account for:

- Android background and manufacturer restrictions.
- Android notification and accessibility permissions.
- Windows security and integrity levels.
- iOS/macOS support as separate platform requirements.
- Network, offline and replay protection.

## 18. Organizations

Organizations require:

- Profiles and invitations.
- Roles and permissions.
- Teams and departments.
- Shared projects/files/tasks.
- Activity and audit history.
- Ownership transfer.
- Real Estate agency integration.
- Organization-scoped billing/reporting.

## 19. UI and accessibility

Required:

- Navy/emerald visual system.
- Responsive desktop/tablet/mobile layouts.
- Consistent cards/tables/forms/dialogs.
- Loading/empty/error/success states.
- Keyboard navigation.
- Screen-reader semantics.
- Contrast.
- Reduced motion.
- Role-aware navigation.
- Genuine scrollytelling only where assets and behavior exist.

The main bundle and heavy visualization dependencies must be performance-optimized.

## 20. Infrastructure

Required for production:

- PostgreSQL or another durable production database.
- Redis/multi-worker scheduling and rate limiting where scaled.
- Durable background task queues.
- Durable file/media storage.
- Provider health and usage monitoring.
- Structured audit logs.
- Metrics and tracing.
- Backup/restore.
- Migration verification.
- Secret rotation.
- Deployment health checks.
- Production-safe JWT/CORS/cookie configuration.

## 21. Delivery phases

### Phase 1 — Real Estate

Complete discovery, agencies, tenants, leases, rent, maintenance, reporting, transactions and public role workflows.

### Phase 2 — General AI and autonomy

Complete providers, browser, communication, voice, coding, Creative Studio, projects, devices and organizations.

### Phase 3 — Product experience

Complete unified navigation, responsive and accessible UI, role-aware dashboards, visual polish and scrollytelling.

All phases must be integrated and verified together.

## 22. Verification requirements

No requirement is complete unless evidence exists at the appropriate level:

1. Code exists.
2. Unit test passes.
3. API integration passes.
4. UI browser acceptance passes.
5. End-to-end workflow passes.
6. Live external provider passes.
7. Physical device passes.
8. Production operation passes.

Mock and controlled acceptance must not be presented as live external verification.

## 23. Release criteria

A major capability is ready only when:

- Frontend, backend and database are connected.
- Permissions and approval are enforced.
- Evidence is persisted.
- Failure and recovery are implemented.
- Live/provider/device constraints are disclosed.
- Representative tests pass.
- Product documentation and status are accurate.
- The result is accessible in the real application.

## 24. Open decisions

- Provider priority and fallback defaults.
- Mandatory PostgreSQL/Redis production choices.
- Live external account scope and browser security policy.
- Real Estate transaction/settlement provider strategy.
- Android versus Windows platform priority.
- Call recording jurisdiction policy.
- Creative provider and model selection.
- Supported language/locale matrix.
- Notification and voice delivery behavior.
- Production deployment target and region.

## 25. Final specification outcome

Jalora should become one connected AI operating environment that combines:

- AI reasoning.
- Persistent memory.
- Task and approval execution.
- Research and browser interaction.
- Communication and voice.
- Property and business operations.
- Coding and projects.
- Creative production.
- Device automation.
- Organization collaboration.

The final specification preserves the complete product vision and makes verification and honest implementation status a core product requirement.
