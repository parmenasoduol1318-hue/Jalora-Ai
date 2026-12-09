# Jalora Deployment Reference

## What is on GitHub

The public repository's `main` branch points to
[`f232eb1`](https://github.com/parmenasoduol1318-hue/Jalora-Ai/commit/f232eb118715e18f7e08cd29d4c9ce63ab432a08).
I compared the local non-ignored Git snapshot with `origin/main`; they matched
at the time this guide was prepared. The local checkout is on the separate
`jalora-optimization` branch, so Git may show many files as changed or
untracked relative to that branch even though their contents are in the
published snapshot. Ignored local files and runtime data are not part of this
comparison.

The root `.env` is intentionally private and is not part of the published
snapshot. Put production secrets in your hosting provider's secret manager.

This guide was added after the initial publish; the deployment follow-up
includes it with the Vercel configuration and frontend lockfile.

## Project root and deployable files

```text
jalora/
├── backend/
│   ├── app/                 FastAPI application, APIs, agents, services and tools
│   ├── alembic/             Database schema migrations
│   ├── tests/               Backend tests
│   ├── requirements.txt     Python dependencies
│   └── .env.example         Configuration names and development defaults
├── frontend-react/          React/Vite application; Docker builds its static UI
├── scripts/                 Database and credential maintenance scripts
├── docs/                    Deployment, operations and project documentation
├── data/                    Local runtime data; production data must be persisted
├── Dockerfile               Builds the frontend and backend container
├── docker-compose.yml       Local single-host app + PostgreSQL + Redis deployment
├── .dockerignore            Excludes local and secret files from image builds
└── .gitignore               Excludes local secrets and generated files from Git
```

The checkout also contains `app/`, `backups/`, `config/`, `frontend/`, `jalora/`,
`lora_adapters/`, `plans/`, `reports/`, `screenshots/`, `trainer/`,
`training results/`, and `training_data/`. These are repository/workspace
directories; the current `Dockerfile` builds from `backend/`,
`frontend-react/`, and two maintenance scripts under `scripts/`. Do not assume
the other root directories are present inside the container.

The Dockerfile and Compose file describe a single-host Docker deployment with
PostgreSQL, Redis, and a persistent Jalora data volume. For the Render + Vercel
setup below, use Render-managed PostgreSQL and Redis plus a persistent disk for
uploaded and generated files; Vercel hosts the frontend separately.

## Single-host Docker Compose

The Compose stack uses PostgreSQL, Redis, and a named persistent volume for
uploads, generated files, and workspaces. Create an untracked root `.env` and
provide the following values from a secret manager or generated locally:

| Variable | Required value |
|---|---|
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Dedicated database credentials |
| `JALORA_DATABASE_URL` | PostgreSQL URL pointing to `db:5432` and the same database |
| `JALORA_JWT_SECRET` | Random secret of at least 32 characters |
| `JALORA_CREDENTIALS_ENCRYPTION_KEY` | Separate valid Fernet key |
| `JALORA_CORS_ORIGINS` | Exact public HTTPS frontend origin(s), comma-separated |
| `JALORA_PUBLIC_BASE_URL` | Public HTTPS API origin |
| `JALORA_FRONTEND_BASE_URL` | Exact frontend origin also listed in CORS |

Compose sets `JALORA_REDIS_URL` to its private Redis service. Never add public
ports for PostgreSQL or Redis. Start with `docker compose up -d --build` and
verify `docker compose ps` and `http://localhost:8000/api/health`. Put the
service behind an HTTPS reverse proxy before exposing it publicly. This
single-host configuration does not replace live database backup/restore drills
or production concurrency acceptance.

## Render: FastAPI backend

### PostgreSQL requirement

Production no longer treats SQLite as an approved multi-instance database.
Set `JALORA_DATABASE_URL` to a PostgreSQL URL. Render commonly supplies
`postgres://...`; the application accepts and normalizes it to
`postgresql+psycopg://...`. Supplied URLs such as
`postgresql://...` and `postgresql+psycopg://...` are also accepted.

The backend declares `psycopg[binary]` in `backend/requirements.txt`.
Do not add a separate PostgreSQL URL for Vercel; only the browser-facing
frontend origin belongs in `JALORA_CORS_ORIGINS`.

Create a **Web Service** in Render connected to this GitHub repository, then set:

| Render setting | Value |
|---|---|
| Runtime | Python 3 |
| Root Directory | `backend` |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Health Check Path | `/api/health` |

Render supplies `PORT`; do not hard-code it. After the first deploy, note the
backend URL, for example `https://jalora-api.onrender.com`. Replace the example
URLs below with your actual Render and Vercel project domains.

Add these in **Render → Environment** (never commit them):

```powershell
# Generate locally; put each output into its matching Render secret variable.
python -c "import secrets; print(secrets.token_urlsafe(48))"
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

| Render environment variable | Value |
|---|---|
| `JALORA_ENV` | `production` |
| `JALORA_JWT_SECRET` | First command's output; at least 32 characters |
| `JALORA_CREDENTIALS_ENCRYPTION_KEY` | Second command's output; valid Fernet key, different from JWT secret |
| `JALORA_DATABASE_URL` | Render PostgreSQL internal URL (`postgres://...` is normalized by the app) |
| `JALORA_REDIS_URL` | Render Redis internal URL; required for production startup |
| `JALORA_CORS_ORIGINS` | `https://jalora-ai.vercel.app` (frontend origin only; no path or trailing slash) |
| `JALORA_PUBLIC_BASE_URL` | `https://jalora-ai.onrender.com` (public Render backend URL; never localhost in production) |
| `JALORA_FRONTEND_BASE_URL` | `https://jalora-ai.vercel.app` (browser destination after OAuth) |
| `JALORA_GMAIL_CLIENT_ID` / `JALORA_GMAIL_CLIENT_SECRET` | Google Cloud OAuth client ID and secret; shared by Gmail, Calendar, and Drive |
| `JALORA_GMAIL_REDIRECT_URI` | Leave empty to derive from `JALORA_PUBLIC_BASE_URL`, or set `https://jalora-ai.onrender.com/api/integrations/gmail/callback` |
| One model-provider key | For example `JALORA_OPENAI_API_KEY` or `JALORA_ANTHROPIC_API_KEY` |

Keep these values distinct: CORS must allow the Vercel browser origin, while
`JALORA_PUBLIC_BASE_URL` must be the Render backend origin because OAuth
callbacks and server webhooks must reach the backend. Do not set
`JALORA_CORS_ORIGINS` to the backend URL. Register the callback URLs derived
from the Render URL with OAuth providers. If you add a custom domain, use its
exact HTTPS origin(s) instead.

For Vercel, set its API/proxy environment to the exact Render HTTPS backend
origin. Use an exact allowlist in `JALORA_CORS_ORIGINS`, for example:

```text
JALORA_CORS_ORIGINS=https://jalora-ai.vercel.app
JALORA_PUBLIC_BASE_URL=https://jalora-api.onrender.com
JALORA_FRONTEND_BASE_URL=https://jalora-ai.vercel.app
```

Do not add a path or trailing slash. Preview deployments require their exact
HTTPS origins to be added intentionally; wildcard Vercel origins are not
silently implied by the default configuration.

Set these three URL-related Render variables distinctly:

```text
JALORA_PUBLIC_BASE_URL=https://jalora-ai.onrender.com
JALORA_FRONTEND_BASE_URL=https://jalora-ai.vercel.app
JALORA_CORS_ORIGINS=https://jalora-ai.vercel.app
```

`JALORA_PUBLIC_BASE_URL` is the backend callback origin; `JALORA_FRONTEND_BASE_URL`
is where a browser lands after connecting an integration; and
`JALORA_CORS_ORIGINS` is the permitted browser origin. Do not use the old
`http://localhost:8000` Gmail callback or localhost as the production public
base. Device-pair links are generated on the frontend origin, for example
`https://jalora-ai.vercel.app/device-companion#pair_request_id=...&pair_code=...`;
the fragment contains a short-lived pairing capability and is generated per
request.

In Google Cloud Console, use an OAuth client of type **Web application** and
add both of these Authorized redirect URIs:

```text
https://jalora-ai.onrender.com/api/integrations/gmail/callback
https://jalora-ai.onrender.com/api/integrations/oauth/callback
```

The second callback is shared by Google Calendar and Drive. The application
identifies which integration to complete from the returned OAuth `state`; the
provider does not need to be added to the callback URL. No Authorized
JavaScript origin is required for this server-side OAuth flow. In the Google
OAuth consent screen, enable the Gmail, Calendar, and Drive APIs/scopes you
intend to use and add your account as a test user while the app is in Testing.
Google may require verification for some scopes before allowing general
production users.

Gmail (the mailbox integration), Calendar, and Drive all use the same Google
OAuth client credentials in Render: `JALORA_GMAIL_CLIENT_ID` and
`JALORA_GMAIL_CLIENT_SECRET`. After saving those values and the URL settings,
redeploy the Render service, then use each Connect action in JALORA and approve
the requested access in Google. Existing localhost callback entries may remain
in the Google client for local development; they are not used by production.

Other cloud providers require their own provider-app credentials in Render and
their callback URL registered with that provider:

| Integration | Render credential variables | Provider callback |
|---|---|---|
| Slack | `JALORA_SLACK_CLIENT_ID`, `JALORA_SLACK_CLIENT_SECRET` | `https://jalora-ai.onrender.com/api/integrations/oauth/callback` |
| GitHub | `JALORA_GITHUB_CLIENT_ID`, `JALORA_GITHUB_CLIENT_SECRET` | `https://jalora-ai.onrender.com/api/integrations/oauth/callback` |
| Notion | `JALORA_NOTION_CLIENT_ID`, `JALORA_NOTION_CLIENT_SECRET` | `https://jalora-ai.onrender.com/api/integrations/oauth/callback` |
| Spotify | `JALORA_SPOTIFY_CLIENT_ID`, `JALORA_SPOTIFY_CLIENT_SECRET` | `https://jalora-ai.onrender.com/api/integrations/oauth/callback` |
| Dropbox | `JALORA_DROPBOX_CLIENT_ID`, `JALORA_DROPBOX_CLIENT_SECRET` | `https://jalora-ai.onrender.com/api/integrations/oauth/callback` |
| Stripe Connect | `JALORA_STRIPE_CLIENT_ID`, `JALORA_STRIPE_CLIENT_SECRET` | `https://jalora-ai.onrender.com/api/integrations/oauth/callback` |

Only configure the providers you intend to use. Their app credentials and
provider-side scopes/permissions must also be enabled in each provider's
developer console.

### Render persistent data

Create a Render PostgreSQL database and Redis instance and use their private
internal connection URLs in `JALORA_DATABASE_URL` and `JALORA_REDIS_URL`.
Production startup rejects SQLite, missing Redis, wildcard/non-HTTPS CORS
origins, and a frontend origin not present in the exact CORS allowlist.

Render's local filesystem is not persistent across deploys unless you attach a
persistent disk. Add a disk mounted at `/var/data` for uploaded/generated files,
then set:

```text
JALORA_DATA_DIR=/var/data
JALORA_UPLOAD_DIR=/var/data/uploads
JALORA_OUTPUTS_DIR=/var/data/outputs
JALORA_WORKSPACES_DIR=/var/data/workspaces
JALORA_CREATIVE_DIR=/var/data/uploads
```

PostgreSQL data lives in the managed database, not on this disk. Without the
persistent disk and these paths, generated/uploaded files can be lost when
Render replaces the instance. Arrange provider-managed backups, encrypted
off-site copies, and restore drills separately. Keep one API process/instance
until production concurrency, scheduler failover, and worker behavior have
passed an environment-specific acceptance test; do not infer those guarantees
from the local test suite.

Also configure **at least one** model provider on Render:

| Provider | Render key variable | Default model | OpenAI-compatible base URL |
|---|---|---|---|
| Google AI Studio | `JALORA_GOOGLE_API_KEY` | `gemini-3.8-flash` | `https://generativelanguage.googleapis.com/v1beta/openai` |
| Groq | `JALORA_GROQ_API_KEY` | `openai/gpt-oss-120b` | `https://api.groq.com/openai/v1` |
| Cerebras | `JALORA_CEREBRAS_API_KEY` | `gpt-oss-120b` | `https://api.cerebras.ai/v1` |
| OpenRouter | `JALORA_OPENROUTER_API_KEY` | `openrouter/free` | `https://openrouter.ai/api/v1` |
| NVIDIA NIM | `JALORA_NVIDIA_API_KEY` | `nvidia/nemotron-3.5-super-vl-120b-a12b` | `https://integrate.api.nvidia.com/v1` |
| Mistral | `JALORA_MISTRAL_API_KEY` | `mistral-large-latest` | `https://api.mistral.ai/v1` |
| OpenAI | `JALORA_OPENAI_API_KEY` | Configured by `JALORA_OPENAI_MODEL` | `https://api.openai.com/v1` |
| Anthropic | `JALORA_ANTHROPIC_API_KEY` | Configured by `JALORA_ANTHROPIC_MODEL` | `https://api.anthropic.com` |
| DeepSeek | `JALORA_DEEPSEEK_API_KEY` | Configured by `JALORA_DEEPSEEK_MODEL` | `https://api.deepseek.com/v1` |
| Ollama | `JALORA_OLLAMA_BASE_URL`, `JALORA_OLLAMA_MODEL` | Configured by `JALORA_OLLAMA_MODEL` | Your reachable Ollama `/v1` endpoint |

Jalora supports Google, Groq, Cerebras, OpenRouter, NVIDIA NIM, and Mistral
through their OpenAI-compatible chat endpoints. Their model IDs are configurable
with the corresponding `JALORA_*_MODEL` variables; the listed defaults are
starting choices, not a guarantee of free availability. Free quotas, account
eligibility, model names, and tool-calling support can change by provider.
Configure a provider key in Render for a shared service key, or each signed-in
user can connect their own key in Jalora **Settings → Providers**. User keys
are encrypted at rest and not returned by the API.

Create provider keys in their official dashboards:

| Provider | API key page |
|---|---|
| Google AI Studio | [Get API key](https://aistudio.google.com/apikey) |
| Groq | [Groq API keys](https://console.groq.com/keys) |
| Cerebras | [Cerebras Cloud](https://cloud.cerebras.ai/) |
| OpenRouter | [OpenRouter keys](https://openrouter.ai/keys) |
| NVIDIA NIM | [NVIDIA Build](https://build.nvidia.com/) |
| Mistral | [Mistral API keys](https://console.mistral.ai/api-keys) |

Add these values as Render environment variables for a shared service key.
Alternatively, each user can paste their own key in Jalora **Settings →
Providers**; per-user keys are encrypted at rest. The application cannot create
provider accounts or keys on a user's behalf.

Automatic routing prefers Groq, Google AI Studio, Cerebras, NVIDIA NIM,
Mistral, OpenRouter, and Ollama, then the existing providers and local
alternatives.
The router can be rolled back to its legacy provider ordering with
`JALORA_ADVANCED_LLM_ROUTER_ENABLED=false`. Comma-separated alternates can be
configured with `JALORA_GROQ_FALLBACK_MODELS`,
`JALORA_CEREBRAS_FALLBACK_MODELS`, `JALORA_GOOGLE_FALLBACK_MODELS`,
`JALORA_MISTRAL_FALLBACK_MODELS`, `JALORA_NVIDIA_FALLBACK_MODELS`, and
`JALORA_OPENROUTER_FALLBACK_MODELS`.

The configured models are one model per provider by default, except OpenRouter's
`openrouter/free` router, which chooses among OpenRouter's currently available
free models. In Settings, **Use free models only** restricts routing to local
providers and explicitly `:free` OpenRouter models. It never falls back to a
paid provider; local fallback is Ollama/LM Studio/Jan. Configure only verified
free model IDs in `JALORA_OPENROUTER_FALLBACK_MODELS`. Free quotas and model
availability can change. Credit exhaustion (HTTP 402) cools down the provider;
rate limits (HTTP 429) remain model-scoped. When fallback is allowed, the
router skips cooled-down candidates and tries the other eligible providers.
Cooldowns expire so recovered providers can re-enter later routes. Malformed
requests are not retried, except for recognized context-window or unavailable
model errors. During task generation, retryable provider/model failures trigger
automatic failover through eligible candidates, even when a provider was
preferred; completed tool results are retained and are not replayed. The
**Allow fallback when a preferred provider is unavailable** setting controls
initial routing when that preference is unavailable before generation begins.
Disabled-provider, free-model-only, and local-only restrictions still apply.

Consult each provider's model catalog for current availability; the provider
may change model access or require enabling a model. A local Ollama URL such as
`http://localhost:11434` will not reach Ollama on your personal computer from
Render.

For an optional live connectivity and tool-calling check, configure the
providers you authorize and run `python scripts/verify_providers.py` from the
`backend` directory. It reports provider/model, latency, and tool-call support;
it does not execute the sample tool or print credentials or model responses.

## Vercel: React frontend

For the current deployment, the Jalora interface is at
<https://jalora-ai.vercel.app>. The Render host
<https://jalora-ai.onrender.com> is the API service; its root status JSON is
not the frontend. Direct navigation to `/chat` and the API health rewrite were
verified on 2026-11-25.

Create a Vercel project from the same GitHub repository and set:

| Vercel setting | Value |
|---|---|
| Framework Preset | Vite |
| Root Directory | `frontend-react` |
| Install Command | `npm ci` |
| Build Command | `npm run build` |
| Output Directory | `dist` |
| Development Command | Leave default/blank; not used for production builds |

The production manifest and matching npm lockfile are both in
`frontend-react/`. Use `frontend-react/package-lock.json` with
`frontend-react/package.json`; do not use the legacy `frontend/package-lock.json`
file (that folder has no production `package.json`). The
[`frontend-react/vercel.json`](../frontend-react/vercel.json) repeats the npm
install/build/output settings for Vercel. Keep the Vercel Root Directory set to
`frontend-react`.

HTTP API requests use relative paths such as `/api/auth/login` and are sent to
Render by the Vercel rewrite in `vercel.json`. No HTTP API-base variable is
needed. The live voice WebSocket connects directly to Render. Production
defaults to the current Render backend; this optional Vercel build environment
variable overrides that origin if the backend hostname changes:

| Vercel variable | Value |
|---|---|
| `VITE_API_WS_ORIGIN` | Optional override, e.g. `https://jalora-ai.onrender.com` (origin only; no `/api` suffix) |

This value is public, not a secret. If you use it, set it in Vercel's
Production (and Preview, if desired) environments and redeploy. Leave it unset
for local Vite development; the WebSocket then uses the current page origin and
the existing Vite `/api` proxy (which has WebSocket proxying enabled). Do not
set `VITE_API_PROXY_TARGET` on Vercel; that variable only configures the local
Vite development server.

The `npm warn Unknown env config "cache-dir"` message is unrelated to the
missing-lockfile failure. There is no project `.npmrc` setting for `cache-dir`
in this repository. If that warning persists in Vercel, check its project
environment variables for an obsolete `npm_config_cache_dir` setting and
remove it; do not replace the required `npm ci` command.

The checked-in [`frontend-react/vercel.json`](../frontend-react/vercel.json)
keeps the existing npm build settings and proxies every `/api/...` HTTP request
to the Render backend. The rewrite preserves the request path and query string,
so `/api/tasks?status=running` is forwarded as
`https://jalora-ai.onrender.com/api/tasks?status=running`. Authorization
headers, request bodies (including multipart uploads), and streaming responses
are sent through this HTTP rewrite. Most protected requests use bearer access
tokens; session renewal and logout also use the HttpOnly refresh cookie. The
frontend sends same-origin credentials through the Vercel rewrite.

The live voice WebSocket is **not** sent through the HTTP rewrite. The frontend
uses `VITE_API_WS_ORIGIN` to connect with `wss://jalora-ai.onrender.com/api/voice/live`.
Its JWT remains in the WebSocket query string because browser WebSocket APIs do
not allow setting an Authorization header; the backend validates that token.
The frontend repository has no WebSocket clients for the calls media endpoint
or document-progress endpoint: calls media sockets are opened by the telephony
provider, and document uploads currently use HTTP. Those backend endpoints
remain on the Render host.

In **Render → Environment**, set `JALORA_CORS_ORIGINS` to the exact Vercel origin
`https://jalora-ai.vercel.app` (and any custom Vercel domain you use), without
wildcards. The app enables credentialed CORS, so a wildcard origin is not
appropriate. The Vercel `/api` rewrite makes browser HTTP requests same-origin;
this CORS allowlist is still the correct explicit backend policy for any direct
browser-to-Render HTTP requests.

An earlier check found a failed direct CORS preflight. On 2026-11-25, a direct
preflight from `https://jalora-ai.vercel.app` to Render returned `200` with
`Access-Control-Allow-Origin: https://jalora-ai.vercel.app` and
`Access-Control-Allow-Credentials: true`. Recheck after deployment changes;
this preflight does not validate authenticated requests or cookie attributes.

After both services deploy, check the backend directly and through the Vercel
proxy:

```powershell
curl.exe --fail https://jalora-ai.onrender.com/api/health
curl.exe --fail https://jalora-ai.vercel.app/api/health
```

Then test browser registration/login, one real model request, file
upload/download, streaming chat, and voice WebSocket against the deployed
services. A successful frontend build does not prove that the Vercel rewrite or
WebSocket setting is active.

## Optional Render environment variables

- **Calls/webhooks:** set `JALORA_CALLS_BASE_URL` and
  `JALORA_VOICE_PUBLIC_URL` to the public Render backend URL when enabling
  Telnyx/Twilio; add the relevant `JALORA_TELNYX_*` or `JALORA_TWILIO_*`
  credentials.
- **Gmail/OAuth:** set `JALORA_GMAIL_CLIENT_ID`, `JALORA_GMAIL_CLIENT_SECRET`,
  `JALORA_GMAIL_PUSH_TOKEN`, and other relevant integration credentials in
  Render. Register callbacks at the Render backend URL.
- **Other provider integrations:** set only the needed
  `JALORA_SLACK_*`, `JALORA_GITHUB_*`, `JALORA_NOTION_*`, `JALORA_SPOTIFY_*`,
  `JALORA_DROPBOX_*`, `JALORA_STRIPE_*`, or `JALORA_AMADEUS_*` variables.
- **Redis/tracing/features:** `JALORA_REDIS_URL` is mandatory in production.
  Add `JALORA_TRACING_*`, voice, image, maps, scheduler, and other feature
  settings only when required. The exact supported names/defaults are listed in
  [`backend/.env.example`](../backend/.env.example); put backend variables in
  Render, not Vercel.

For the full set of optional provider and feature variables and their defaults,
see [`backend/.env.example`](../backend/.env.example). Add only the variables
for services you enable, and put all backend settings in Render.

## Before exposing the app publicly

1. Deploy the Render Web Service with the build/start commands above.
2. Add the Render persistent disk and required environment variables.
3. Configure Vercel's `frontend-react` root, build/output settings, and the
   API WebSocket override only if you use a backend hostname other than the
   production default.
4. Configure Render's production secrets, HTTPS URLs, exact Vercel CORS origin,
   persistent storage, and one model provider.
5. Test API requests, streaming/upload flows, and authenticated WebSocket
   behavior against the deployed services; confirm backup/restore.
6. Review [`OPERATIONS-RUNBOOK.md`](./OPERATIONS-RUNBOOK.md) and
   [`PRODUCTION_READINESS_ASSESSMENT.md`](./PRODUCTION_READINESS_ASSESSMENT.md).

This reference describes deployment configuration; it is not a production
certification. Provider acceptance, database operations, backups, security
review, and production-load testing remain the operator's responsibility.
