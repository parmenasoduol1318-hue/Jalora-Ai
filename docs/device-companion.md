# Device and local app control

The per-device API supports the Android screen-control companion. On Windows,
Chat and Agent Tasks can use the local Start-search flow for app launches and
separately confirmed visible-window actions. The Integrations panel also
retains its registered-executable controls. These are not system-wide
integrations and do not provide unrestricted background access to apps or
phone calls.

## Windows desktop app access

The local app control works only when Jalora's backend runs on the same
Windows computer as the programs. The authenticated request must come from
loopback. In Chat or Agent Tasks, Jalora can open an installed app without
registering it in Integrations: it opens Windows Start search, reads the
accessible app results, and selects one unambiguous installed-app result matching
the requested name. It does not execute the app name as a command or shell
input. The launch still requires explicit action approval.

After launch, Jalora can inspect the selected window, click a uniquely matched
accessibility control, type text, scroll at a selected point, or press an
allowlisted key. Each inspection and action has a separate approval, and
interactions are restricted to the window Jalora selected through Start search.
Close is limited to a window Jalora opened in the current backend session; it is
a graceful close request, not a force-kill. The Integrations app list remains
available for the Integrations panel's registered-executable controls, but it
is not required for Chat or Agent Tasks app launches. A fresh Agent Tasks
request does not inherit unrelated older conversation turns.

When the backend is not running on Windows, an exact app launch request such
as `open WhatsApp` uses one online, paired Android companion. On a Windows
backend, explicitly target the phone (for example, `open WhatsApp on my Android
phone`) to avoid launching the desktop app. The Android companion resolves an
exact installed launcher label without requiring an Integrations app entry.
If the phone is unavailable or has not granted screen-control permission,
Jalora reports that setup requirement instead of claiming the app opened.

A chat or Agent Tasks request such as `open YouTube` can also open
`https://www.youtube.com/` in the Windows computer's default browser without
app registration. This is a deterministic browser launch, not control of a
remote chat user's browser, and does not verify that YouTube finished loading.

Jalora can request a graceful `WM_CLOSE` only for the process it started in
the current backend session. It cannot force-close apps that the user started.
Jalora waits briefly for that process to exit and reports the close as complete
only when exit is observed; an app may decline or delay a graceful close to
protect unsaved work, in which case the result remains unverified. Approval can
be removed after the Jalora-launched process exits.

For an app registered in Integrations, that panel can inspect its Windows UI
Automation tree or request screenshot OCR, send a click or bounded mouse-wheel
scroll at client-area coordinates, type up to 2,000 characters, or press one of
a small allowlist of keys. Scroll input is limited to 1–10 wheel steps per
confirmed action. Inspection captures only the selected app's foreground
window. Screenshots are held in memory and OCR text is returned only to the
authenticated user; images are not stored. Each inspection and every input
action requires a separate confirmation. Accessibility actions require an
exactly unique control match and report whether the UI Automation tree changed;
no visible change is reported as unverified, not as success.

The backend needs `pywinauto` for Windows UI Automation. Screenshot OCR also
needs Pillow, `pytesseract`, and the Tesseract executable. Install Tesseract
separately and set `JALORA_TESSERACT_PATH` if it is not on `PATH`. Apps that
do not expose accessibility controls may not be automatable; OCR is only a
read fallback and does not infer a safe action or run a workflow.

Voice is push-to-talk while the Integrations page is open. Its registered-app
controls support `open <approved app name>`, `close <app name>`, `click <x> <y>`,
`scroll up|down <x> <y>`, `type <text>`, and `press <key>`. A
click/scroll/type/key command requires the user to first
select an already-open approved app; the recognized command is shown for
explicit confirmation before execution. This is not an always-listening
background assistant.

Email, WhatsApp, and calls continue to use connected provider integrations and
their review/approval flows. This local app-control implementation does not read or send messages through
other apps. The Windows controls are hosted by the Jalora backend and web UI; there is not
yet a Windows resident tray companion, always-on voice listener, universal app
access, or local call handling. Those require separate platform-specific
clients and OS permission work.

## Starting an agent task

The Tasks page includes a task launcher for typed instructions or user-started
voice dictation. Submitting a request opens it in Agent Tasks; the user can
review the recognized text before submission. The task then uses the existing
agent planning, progress, pause/cancel, and approval flows. For multi-recipient
messaging, each send is a separate approval action; check the recipient and
message text before approving. This interface does not enable unattended
sending or guarantee completion if a provider or model becomes unavailable.

The email inbox has a supported single-message workflow: search and open a
message, ask Jalora for an editable reply, review or edit it, then save it as a
draft or use the existing explicit send approval. Reply generation alone does
not save or send anything. Provider sends remain separate and report the
provider receipt; uncertain delivery outcomes are not retried automatically.

Outbound phone calls through `POST /api/calls` require `confirm: true`. The
returned call ID is the handle for checking current status; real-provider
delivery/completion is established by the provider status callback, not by
acceptance of the initial call request. The direct endpoint does not retry
uncertain provider outcomes.

## Permission model

Pairing is initiated by an authenticated Jalora user with
`POST /api/devices/pair-requests`. The user selects the device platform and
permissions and must affirm consent. The target approves the pairing and
receives an opaque device bearer token exactly once; Jalora stores only its
SHA-256 digest. The current web companion stores the token in that browser
tab's session storage. Revoke the connection immediately if the device is lost.

### Location reporting

Location is available only for an Android pairing that explicitly requests
`location.report` and is approved on the target device. The native companion
uses the location permission granted by the phone owner and reports a
timestamped last-known point; this is not live tracking and may be approximate
or stale while Android pauses the companion. Devices & access displays the
capture time and accuracy. Opening a point in OpenStreetMap requires a separate
user click and confirmation because the exact coordinates are sent to that
external map service. Revoking the device clears its stored location.

### Remote browser companion pairing

The Integrations panel can create a 10-minute pairing request. Open its
one-time link on the target device; the target does not need to be signed into
the requester's Jalora account. The link carries a high-entropy, short-lived
pairing capability in its URL fragment. The target page exchanges that
capability for the request details, then must explicitly approve or reject.
The device token is issued only after approval, stored in that browser tab's
session storage, and can be revoked from Integrations. Pairing links use
`JALORA_FRONTEND_BASE_URL` when configured, falling back to
`JALORA_PUBLIC_BASE_URL` for existing local development setups. On Render, set
`JALORA_FRONTEND_BASE_URL=https://jalora-ai.vercel.app`; links will open the
public companion at `https://jalora-ai.vercel.app/device-companion`. The
backend remains `JALORA_PUBLIC_BASE_URL=https://jalora-ai.onrender.com`.
A localhost link only works on that same computer.
The Vercel project must use `frontend-react` as its root directory so its SPA
rewrite configuration is applied. The production deployment must be rebuilt
after changes to that configuration; an existing deployment can continue to
return 404 until the updated build is published.

To pair the browser currently in use, choose **Pair this browser/device** and
open the approval link in its new tab. To pair a different device, choose
**Pair a different device** and open the link there. Approval creates only a
browser companion connection; it does not grant Windows app or filesystem
access. The companion's current scope is limited to opening approved public
HTTP(S) links in that browser.

The browser companion supports target-approved external HTTP(S) links. Each
request requires confirmation by the sending user and a separate approval on
the target. Private/internal destinations are rejected. Opening a link is not
proof that it loaded or that an action in the destination completed.

This is not full-device accessibility. A browser page cannot inspect another
app's screen, click its controls, type into it, initiate calls, or keep
operating when the page is closed. Those features require a platform-specific
native companion and explicit OS permissions (for example, an Android
Accessibility Service enabled by the device owner). The source project for an
opt-in Android companion is in `android-companion/`; it must be built and
installed separately and the screen-control scope must be approved on that
Android device. The native app does not run commands in the browser companion.
Do not treat pairing or a browser token as authorization for arbitrary actions.

### Android screen control

The Android source project supports opening apps through visible launcher
search (without requiring an installed-app/package lookup), screen inspection
through the active Accessibility tree, coordinate taps, long-presses, bounded
vertical scrolling, horizontal swipes, typing into a focused ordinary text
field, Enter, Android Back, the app switcher, Notifications, and Quick Settings.
Before typing, the companion refreshes and validates the focused field, then
confirms the exact entered text and unchanged foreground app before reporting
success.
Brightness changes are supported only after the user grants Android's special
system-write permission and adaptive brightness is off; numeric and phone
fields are treated as sensitive and are not typed into.
`inspect` also requests a real screenshot on Android 11 or later. A JPEG of at
most 300 KB is attached only to that explicit inspection result and is passed
to Jalora's configured vision model. The image is withheld when a password,
PIN, OTP, verification-code, or similar editable field is visible. If screenshot
capture or visual interpretation is unavailable, the result says so and retains
accessible text when available; it does not claim that visual analysis
succeeded. Apps can still expose little or no readable accessibility content.
This does not retrieve complete message histories.

An app launch uses Android Accessibility to go to the home screen, find and
click the visible app icon, or open the app drawer and search/scroll for it. It
does not depend on an Integrations allowlist, installed-app enumeration, or a
manually selected app list. The companion verifies the foreground app label
and readable screen after launch. Other screen actions are restricted to the
app that was active when the command was received.

The phone owner approves `remote.screen.control` while pairing. The Android
Accessibility Service must also be enabled once in Android settings; Jalora
cannot enable that OS permission. Read-only inspection has its own tool.
Screen-changing actions use Jalora's explicit confirmation workflow. Dedicated
message, email, publishing, and payment flows must continue to use their
existing approval gates; never enter a PIN, OTP, or password. After one-time
setup, the Accessibility Service restores its authenticated heartbeat and
command polling when Android reconnects it; no per-task Connect/Resume action is
required. The service sends an HTTP heartbeat every 15 seconds, including while
the screen is locked, and retries transient network errors with capped
exponential backoff. Commands use authenticated HTTP polling; the companion
does not currently use a WebSocket. A delivery attempt is not treated as an
execution acknowledgement. The backend reports a device as reachable only
after a recent heartbeat, and reports command-poller health separately using
the last successful poll. A paired device that has not sent its first heartbeat
is `unknown`, not `offline`. Reachability means the companion recently reached
the Jalora backend, not merely that the phone has internet access.
Heartbeat and command polling remain separate loops in the existing
Accessibility Service; no second device registry, queue, or background service
is introduced. Android still owns the Accessibility Service lifecycle.

Android still controls whether the accessibility service is kept alive and
whether background network access is allowed. Battery optimization, Doze,
manufacturer policy, force-stop, or lost accessibility permission can delay
heartbeats or polling; Jalora does not promise uninterrupted background
availability. The companion offers Android battery settings, and Devices &
access exposes heartbeat and command-poll timestamps separately. Screen
interaction is unavailable while the phone is locked.
Commands are tracked as `queued`, `delivered`, `executing`, `verifying`,
`completed`, `failed`, or `connection_lost`. A unique command ID and worker
session ID make delivery acknowledgements and retries idempotent; commands are
never automatically replayed after execution starts. Result text pending a
backend acknowledgement is encrypted on-device and retried without repeating
the screen action. Jalora reports success only after the companion returns
verification evidence: the foreground app and visible screen for an app launch,
screen changes for taps/scrolls/keys, and visible text for typing. If the screen
does not confirm an action, the result is reported as unverified/failed rather
than successful.

The companion refuses to read or type into password fields; enter PINs and
credentials directly on the phone. Detected credential fields are also omitted
from accessible text and prevent screenshot capture. A control command is not
reported as successful merely because Android accepted an input: Jalora checks
the updated accessible screen and reports an unverified outcome if it cannot
confirm a change. Commands are not automatically replayed after execution
starts.

### SIM Toolkit and mobile money

There is no carrier-validated SIM Toolkit or mobile-money transaction workflow.
The Android companion may open an installed app and perform individually
approved, accessible screen actions, but it never enters a PIN, OTP, or
password; the phone owner must enter those directly and authorize the final
transaction. The current payment provider integration fails closed for live
transfers until recipient destinations and final provider receipts can be
verified. Do not treat screen navigation or a simulated payment as proof that
money moved.

To pair, select **Android** and `remote.screen.control` in Devices & access.
The page provides a QR code and Android Intent link targeted to the installed
`com.jalora.companion` package, plus a copyable one-time HTTPS link as a
fallback. If the app is not installed, Android browsers can open the HTTPS
pairing page instead. The deep link contains only the existing short-lived,
single-use pairing capability; the device bearer token is issued to the app
only after the user reviews the requesting account and scopes and approves on
the phone. This project does not define a Play Store installation link, so
obtain the APK from the Jalora administrator or official release package
before opening the link. For a non-loopback website link, the native app asks
before using that website origin for its `/api` requests; Jalora web deployments
route those requests to the configured backend. Local loopback
links continue to use the backend origin entered in the companion (for
example, with USB ADB reverse). Do not approve a screen-control pairing in the
browser companion;
the browser cannot use screen-control credentials. The native companion stores
the device token encrypted with an Android Keystore AES key. Production and
release connections require HTTPS except loopback development addresses. A
debug APK can optionally use HTTP to a private IPv4 LAN address; this is
unencrypted and should be used only on trusted Wi-Fi. The app displays this
warning and does not permit public-IP HTTP.

USB is not required when the phone can reach the backend over the network. For
a local backend, both devices must be on the same trusted Wi-Fi, the backend
must listen on the PC's private LAN address, and Windows Firewall must allow
the selected port. `_start_backend.bat` defaults to loopback; configure
`JALORA_HOST` and `JALORA_PORT` to bind a local development instance to its LAN
address. The opt-in `scripts/start-lan-device-test.ps1` starts an isolated test
database with mock providers and prints the LAN URLs; it is not the production
backend. Alternatively, with USB debugging authorized, run
`adb reverse tcp:PORT tcp:PORT` to forward a loopback backend. For cellular or
other networks, use a reachable HTTPS deployment or VPN. Every different
phone needs the companion installed, its own approved pairing, and its own
Accessibility permission.

Once paired and enabled, the Accessibility Service polls for commands while
the phone is unlocked, including when the app activity is in the background.
It heartbeats while locked but does not execute screen commands until the phone
is unlocked; Android battery/network policy may delay both. Jalora selects a
single authorized phone with a fresh command poll automatically. If multiple
phones qualify, it asks the user to choose one and dispatches only to that
phone. A recent heartbeat alone is never treated as proof that command polling
works.
Disconnecting removes its saved token; revoke the device in Jalora to
invalidate the token server-side.

To build the Android source, use JDK 17, Android SDK 35, and the project's
Gradle wrapper or Gradle 8.9 from `android-companion/`, then build the `app`
debug variant. The current APK is
`android-companion/app/build/outputs/apk/debug/app-debug.apk`.

Screen text results are limited to 10,000 characters, are available only to
the owning Jalora account, and are cleared when read. Expired result text is
purged on the next screen-command poll or history request after 10 minutes.
Screen actions expire if the paired phone does not pick them up before their
two-minute expiry. Typing payloads are cleared from the command when the phone
claims the action or the command expires.

Earlier local work built and installed a debug APK on a physical Android phone.
For the current acceptance run, `adb devices` returned no connected phone, so
pairing, restart/network recovery, WhatsApp interaction, and message sending
could not be physically verified. Do not treat compilation or installation as
proof that remote control is connected. iOS does not provide equivalent
general third-party control of other apps, so this capability is Android-only.

Available scopes:

| Scope | Allows |
| --- | --- |
| `messages.read` | Companion submits message notifications |
| `messages.draft` | Jalora prepares an editable reply draft |
| `messages.send` | Companion retrieves a reply only after the user explicitly approves it |
| `remote.browser.open_url` | Target approves opening public web links in its browser |
| `remote.screen.control` | Native Android companion may inspect or control the active screen while unlocked; low-level input actions remain subject to Jalora approval |

`messages.send` requires `messages.read`. Each send requires a separate
user-approved action in Jalora; merely pairing a device never authorizes
sending.

## Companion protocol

All companion requests use `Authorization: Bearer <device_token>`.

1. Submit an eligible notification to `POST /api/devices/inbox` with
   `external_id`, `source_app`, `sender`, `content`, and optional ISO timestamp
   `received_at`. The external ID is idempotent per device.
2. The signed-in user can inspect or delete stored messages at
   `GET /api/devices/inbox` and edit drafts with
   `PATCH /api/devices/inbox/{message_id}`.
   User-triggered summaries and reply drafts use a direct text-model call with no
   agent tools attached; message text is treated as untrusted input.
3. After the user reviews and approves a reply, the companion polls
   `GET /api/devices/actions`. Each action has a stable message ID, which the
   companion should use for idempotent delivery.
4. After the platform confirms the reply action, acknowledge it with
   `POST /api/devices/actions/{message_id}/ack`.
5. The user can revoke a device with `DELETE /api/devices/{device_id}`.
   Revocation immediately invalidates its token and prevents further polling.

Keep message content only as long as needed. The signed-in user can remove
individual messages from the device messages panel. A native client must
request only the OS permissions it needs and must honor notification privacy
settings and locked-screen redaction.

## Platform limitations

Android may expose eligible notifications through a user-enabled notification
listener and may support inline reply actions for some apps. It does not grant
universal access to every app or message. iOS does not provide third-party apps
with general access to other apps' messages. Desktop access is likewise
app-specific and requires explicit OS/app integration. Calls are not handled
by this bridge; existing Twilio/Telnyx call integrations are separate,
provider-based services and do not control local handset calls.
