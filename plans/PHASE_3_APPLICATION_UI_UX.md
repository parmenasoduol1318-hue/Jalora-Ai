# Phase 3 - Application UI, UX and Scrollytelling Tracker

**Updated:** 2026-12-07
**Current status:** PARTIALLY IMPLEMENTED; APPLICATION-WIDE VISUAL ACCEPTANCE OPEN

| Surface | Status | Evidence / remaining |
|---|---|---|
| Shared navy/emerald system | IMPLEMENTED; PARTIAL VISUAL ACCEPTANCE | Shared palette, focus states and shell are exercised in real browser screenshots; a complete design audit and accessibility review remain |
| Keyboard/focus states | IMPLEMENTED | Global focus-visible outlines and disabled-control states added across controls |
| Responsive primary navigation | FULLY IMPLEMENTED AND VERIFIED | Mobile navigation exposes a named landmark and current-page state, removes closed links from keyboard access, closes on Escape and restores focus. The sidebar scrolls vertically when its content exceeds the viewport; Chromium verifies wheel scrolling reaches the lower actions. |
| Real Estate | PARTIALLY IMPLEMENTED | CRM exposes follow-up activity history/logging and a stage editor backed by the authorized API; offers link to listing-specific enquiries and viewing leads can be filtered by listing. Property Management includes date/currency filters and a CSV rent-payment download with native-currency and truncation notices. Chromium acceptance covers agency-member invite/enquiry/stage/viewing/offer/follow-up and a separate public seeker discovering a published listing, submitting an enquiry and requesting a viewing. The overview shows role-specific metrics and permission-aware links; prominent workspace cards now route consumers/property seekers, tenants/renters, owners/landlords, property managers, and agents/agencies into their tasks. Discovery explicitly says listings come from Jalora's own marketplace and that external portals/MLS feeds are not connected in this deployment. Targeted persona/source-disclosure Chromium acceptance added; broader role-by-role visual QA and approved live property-feed integration remain. |
| Chat | PARTIALLY IMPLEMENTED | Core chat shows localized guidance after 30 seconds without a reply, asking users to keep the chat open and avoid duplicate sends. Interrupted streams recover completed task results when available and show a terminal status on clean premature EOF. Direct SymPy execution emits a typed SSE event and the chat renders an accessible, localized status; the backend event regression and controlled Chromium display regression each pass. Controlled delayed-SSE and stream-recovery Chromium regressions pass 3/3. Premium conversation layout/task-result hierarchy still needs visual QA. |
| Integrations | PARTIALLY IMPLEMENTED | Provider cards and browser panel now include a source-linked table inspector plus a saved website-login list with explicit remove confirmation. Saved credentials are clearly distinguished from live connected sessions. Full website connection state, expiry, provider permissions and account-creation handoff remain incomplete. |
| Browser research inspection | PARTIALLY IMPLEMENTED | Integrations browser inspector previews structured tables and final source URLs. Extracted sources now persist as canonical task-step evidence and render as linked citations in task details; controlled multi-page Chromium/API acceptance verifies both page URLs and excerpts. The 63-test browser/research regression suite and React production build pass. Full live-model research acceptance remains. |
| Dashboard | PARTIALLY IMPLEMENTED | Role-specific summaries and permission-aware section links distinguish tenant rent/lease data, landlord/property-management summaries, agent/agency CRM counts, and seeker saved/recent activity. The command-center layout uses live APIs, renders before data requests finish, updates each section independently, and exposes loading/error states. Desktop/mobile screenshots and eight-scene project journey are browser-verified. Metric/task destination checks, performance review and full accessibility audit remain. |
| Documents/Settings/Tasks | PARTIALLY IMPLEMENTED | Working views exist; consistent visual audit remains |
| Coding Workspace editor fallback | FULLY IMPLEMENTED AND VERIFIED | An accessible, editable text editor is shown while Monaco loads and remains usable after CDN initialization times out; English/Swahili status labels are provided. Chromium regression blocks the Monaco CDN and verifies API-persisted edits. The start-coding control is separately verified against a controlled SSE reply and exact request payload, so UI acceptance does not depend on a live model. React production build passes. |
| Coding Workspace project-to-test workflow | FULLY IMPLEMENTED AND VERIFIED | Browser acceptance creates a project, demonstrates a failed pytest run, fixes the test, verifies the passing rerun and reloads project-scoped test history with both outputs intact. History includes execution metadata, safe rerun controls and owner isolation. Targeted Chromium acceptance passes; workspace project API tests pass 33/33. |
| Coding Workspace responsive layout | FULLY IMPLEMENTED AND VERIFIED | Project toolbar wraps without clipping at desktop (1280px), tablet (768px) and mobile (390px) widths; regression checks editor dimensions, toolbar control bounds and page horizontal overflow. |
| Primary workspace responsive layout | VERIFIED AT MOBILE WIDTH | All 19 destinations pass a 390px page-overflow regression; Real Estate, Creative Studio and Devices & access also have earlier desktop/tablet checks. Per-control tablet QA and complete interaction/accessibility review remain. |
| Media/visualization workspaces | IMPLEMENTED AND VERIFIED | Image, video, data visualization and 3D tabs exist; React production build passes |
| Creative Studio clarity | IMPLEMENTED | Separate Tables & Charts, 3D Data Charts and 3D Model Viewer workspaces; model upload/load/inspect/empty-state guidance and 3D chart axis explanation. Its tab strip wraps into a bounded horizontal scroller on mobile and passes the 390px overflow check. |
| Organisation workspace | IMPLEMENTED | Organisation & Teams view exposes organization selection, member list, role management and authenticated invitations |
| Organization operational controls | IMPLEMENTED AND VERIFIED | Member email search, status/role filters, 50-row pagination, invitation delivery/cancel/resend feedback, profile editing, suspension/removal/transfer and audit controls; 46 focused phase tests pass |
| Devices and automation control center | IMPLEMENTED BUT UNVERIFIED END TO END | Paired-device, heartbeat, poller, scope and command-history UI includes last-known location display; Android pairing routes `location.report` through the native companion and explains approximate-location consent. APK 0.2.3 launches on model 25078RA3EA, but notification and location runtime permissions are denied, so real reporting and persistent-service behavior remain unverified. |
| Windows companion status clarity | IMPLEMENTED BUT UNVERIFIED | Device UI continues to separate registration, heartbeat and screen-poller health; standalone Windows browser polling is not represented as native screen/application control |
| Interactive tables and 3D controls | IMPLEMENTED | Sort/search table preview, CSV download, Three.js rotate/zoom/pan, wireframe, lighting, reset-camera and mobile touch controls exist |
| Real Estate renewal interface | IMPLEMENTED AND VERIFIED | Renewal-status panel uses verified API data and 27/27 Real Estate tests plus final React production build pass |
| Real Estate maintenance controls | IMPLEMENTED AND VERIFIED | Lease-linked category controls and maintenance history workflows integrated in Property Management; 28/28 Real Estate tests and production build pass |
| Scroll-frame reliability | IMPLEMENTED | Sticky scrollytelling frames now report loading, loaded and error states with polite status announcements |
| Reusable scroll reveal | IMPLEMENTED AND VERIFIED | Added ScrollReveal with IntersectionObserver, stagger support, GPU-friendly opacity/transform transitions and reduced-motion fallback |
| Sticky scroll stage | IMPLEMENTED AND VERIFIED | Added StickyScrollStage with RAF-throttled scroll progress, sticky desktop copy, static mobile layout and reduced-motion fallback; connected to Organisation workspace |
| Organization sticky-stage scroll progress | FULLY IMPLEMENTED AND VERIFIED | The stage listens to its actual scrolling `.content` ancestor, updates progress while that panel scrolls, and honors reduced motion; Playwright verifies progress changes after creating an organization and scrolling the panel. |
| Scrollytelling | PARTIALLY IMPLEMENTED | The organization sticky stage is integrated and verified; the canvas/image-sequence component is not connected to a product section, and real assets plus broader viewport acceptance remain. |

## Final pre-deployment reconciliation

- Historical isolated Chromium result: 76 passed. A fresh 80-test rerun
  completed with 74 passed and 6 failed. Auth failures were stale E2E
  expectations for localStorage refresh tokens, while the implementation
  correctly uses HttpOnly cookies and rotates access tokens. The browser
  tests now exercise cookie refresh/revocation and pass in isolation. Three
  chat cases timed out during suite setup but pass together in isolation.
  Final full Chromium run with CI retries exited 0: 79 passed, 1 flaky. A
  math-copy test timed out once and passed on retry; fully stable UI acceptance
  remains open. The math-copy test passed 3/3 additional isolated repeats.
- Public property discovery, role workspaces, responsive primary navigation,
  organization scroll progress and Monaco fallback are included in browser evidence.
- React production build passed with existing dynamic-import and bundle-size warnings.
- Broader visual design QA, real image/video scrollytelling assets, performance
  measurement and independent accessibility review remain before Phase 3 acceptance.

Current UI acceptance: React production build passes. Follow-up testing found the agent profile save invalidated an in-flight Real Estate load without starting a replacement, leaving capabilities/navigation unset. Saving the profile now reloads the workspace. The agency lead/viewing/offer/follow-up workflow passes while market intelligence is forced to HTTP 503; public-seeker discovery/enquiry/viewing passes separately. Idea Projects archive/reopen passes after its request-order fix. Auth persistence passes 3/3 with HttpOnly-cookie assertions; the three chat cases that timed out during the earlier full suite pass together in isolation. The final full suite with CI retries exited 0 with 79 passed and 1 flaky; the math-copy test also passed 3/3 isolated repeats. Visual QA, performance measurement and independent accessibility review remain before Phase 3 acceptance.

Latest continuation verification: React production build passes; isolated agency workflow with simulated market-data failure and public-seeker workflow pass (2 Real Estate scenarios); Idea Projects archive/reopen passes; auth persistence passes 3/3; the three chat tests that timed out in the earlier full run pass in isolation; and the math-copy test passes 3/3 isolated repeats. The final full CI-retry suite exited 0 with 79 passed and 1 flaky. The 0.2.3 Android app is installed and starts without the prior accessibility-service crash. Location display, scoped pairing and native collection are implemented; owner-approved runtime permissions and real physical location reporting remain unverified.

## Owner-supplied dashboard visual references - 2026-12-07

The ten supplied Jalora concept images have been preserved under
`reports/design-references/`. They are visual references, not shipped product
art; no screenshots or static mockups are substituted for functional screens.

### Current implementation comparison

| Surface | Existing implementation / features retained | Current visual work | Remaining acceptance |
|---|---|---|---|
| Global shell/navigation | Existing route names, auth, notifications, mobile drawer, keyboard close/focus behavior, context sidebar | Shared navy/emerald tokens, 248px/76px persistent collapsible desktop navigation, active state, contextual top bar, real search over pages/conversations/active tasks, compact mobile layout | Keyboard-only full-route walkthrough, tablet screenshot review, persistent collapsed state and assistive-technology audit |
| Dashboard | Real provider/health, active task, calendar, activity and project APIs; actual project creation/open | Command-center hero with existing chat handoff, factual metrics, real project cards, task/agenda column, activity feed, provider/health column, eight-scene project journey | Validate every metric and task-link destination; full viewport/contrast/performance review |
| Discover | No general research page or source cards existed; Real Estate Discover APIs remain separate and unchanged | Topic selection and research prompt hand off to existing task/chat flow; copy explicitly avoids fabricated stories and sources | Live research/provider acceptance, source save-to-project UX and citation audit |
| Chat | Existing chat, tools, approvals, streaming, voice, citations, files and artifacts | Shared application theme only | Three-pane conversation history/context composition and tab-specific responsive/keyboard QA |
| Real Estate | Existing listing, verification, CRM, lease, tenant, finance and organization-authorized workflows | Shared tokens and restrained property-card styling only | Premium search/map/gallery/detail and role-workspace redesign; current feature-preserving E2E rerun |
| Idea Projects | Existing persistence, collaboration, role authorization, revision history, comments, tasks and chat handoff | Shared project/teal accent and responsive baseline retained | Roadmap/work-area visual hierarchy and member/task-flow review |
| Coding Workspace | Existing file explorer/editor/terminal/tests/agent/approval workflow | Shared editor/cyan accent; workflow and backend unchanged | Full IDE layout review at tablet/mobile, terminal and agent panel controls |
| Creative Studio | Existing generation, asset library, editing, timeline, charts and 3D tools | Shared creative/violet accent only | Creative-specific canvas/inspector and real generation-state visual review |
| Tasks/Automations | Existing canonical task history, approvals, calls and status actions | Shared task accent and dashboard real task list | Explicit list/board/calendar/timeline and automation-builder audit |
| Organizations/Teams | Existing membership roles, invitations, audit and permissions | Shared enterprise shell | Role-specific navigation and data-privacy browser walkthrough |
| Calendar/Schedules | Existing persisted event and schedule APIs | Shared schedule/navigation shell | Week/day/agenda visual audit, real integration and keyboard acceptance |
| Settings/Integrations | Existing provider-key storage, model routing, OAuth, health, account/security and integration workflows | Shared settings structure/theme only; provider cards/actions preserved | Provider-by-provider connection-state audit and configuration workflow visuals |
| Documents, Memory, People, Devices, Billing, History | Existing dedicated views and APIs preserved | Shared system and route-specific restrained accent hooks | Per-view loading/empty/error states, responsive screenshots, interaction and authorization QA |

This is a progressive redesign, not a declaration that all tabs are now
redesigned. The initial local change delivers the design foundation and
functional Dashboard/Discover layouts; existing specialized views are retained
and inventoried rather than replaced with decorative mockups. Only the exact
desktop/mobile screenshot and regression evidence listed in the latest
acceptance report should be treated as completed verification.

## Eight-scene project journey continuation - 2026-12-07

The Dashboard now presents eight scroll-revealed, scroll-progress-linked
workflow scenes: intent, context, planning, creation, authorized action,
verification, collaboration and continuation. The final CTA opens the actual
Idea Project creation form; the scenes do not present invented live task
progress. Existing `StickyScrollStage` and `ScrollReveal` primitives are reused.

The scene experience honors reduced-motion preferences and adapts to narrow
viewports. Chromium verification covers all eight scene nodes, progress changes
when the app's scroll container moves, the final CTA, mobile horizontal
overflow, and reduced-motion behavior. The full Idea Projects browser file
passes 4/4. The React production build passes with the repository's existing
Vite bundle/dynamic-import warnings.

This is a CSS/HTML product journey, not a generated video or photographic
sequence. No real video frames/assets, other-tab animation study, performance
profiling, or independent accessibility review has been completed; Phase 3
remains partially verified.

## Dashboard and mobile-shell continuation - 2026-12-08

The Dashboard no longer blocks its command-center layout behind the health
request and a single `Promise.allSettled` over all data sources. Health,
memory, tasks, activity, providers, calendar and Idea Projects now update
independently, with localized loading and unavailable states. The Context
sidebar follows the 1000px responsive breakpoint and closes when a desktop
session is resized to mobile. Creative Studio's section tabs use a bounded
horizontal scroller at narrow widths.

The visual E2E captures now include the full application shell and are taken
after Dashboard data has resolved. The 19 desktop and 19 mobile PNGs in
`reports/screenshots/` are local evidence only; all 10 owner-supplied reference
images remain unchanged in `reports/design-references/`.

| Final local acceptance | Result |
|---|---|
| Idea Projects, Dashboard/Discover, Navigation, Settings and Real Estate Chromium E2E | 27 passed |
| Mobile horizontal overflow | All 19 destinations passed at 390px |
| React TypeScript + production build | Passed; existing mixed dynamic/static-import and large-chunk warnings remain |
| Dashboard/Discover + all-destination visual captures | 38 full-page screenshots generated; Dashboard, Chat, Creative Studio, Real Estate and Settings captures reviewed |

This closes the focused responsive and browser-regression follow-up only; it
does not complete the application-wide redesign, external service acceptance,
performance/accessibility review or production release gates.
