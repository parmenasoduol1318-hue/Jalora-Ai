import type {
  DocumentT, IdeaProject, IdeaProjectDraft, IdeaProjectEvent, IdeaProjectInvitation,
  IdeaProjectMember, IdeaProjectTask, IdeaProjectVersion, MediaItem, TranscribeResult, VoiceConfig,
  WorkspaceActionResponse, WorkspaceUploadOut,
} from "./types";

export class ApiError extends Error {
  code: string;
  status: number;
  constructor(code: string, details: string, status: number) {
    super(details);
    this.code = code;
    this.status = status;
  }
}

let token = localStorage.getItem("jalora_token") || "";
let unauthorized: (() => void) | null = null;
let refreshPromise: Promise<boolean> | null = null;

const AUTH_SESSION_LOCK = "jalora-auth-session";
const AUTH_ENDPOINTS_WITHOUT_REFRESH = new Set([
  "/api/auth/login",
  "/api/auth/register",
  "/api/auth/refresh",
  "/api/auth/logout",
]);

if (typeof window !== "undefined") {
  window.addEventListener("storage", (event) => {
    if (event.key === "jalora_token") token = event.newValue || "";
  });
}

export function setUnauthorizedHandler(fn: () => void) {
  unauthorized = fn;
}
export function getToken() {
  const stored = localStorage.getItem("jalora_token") || "";
  if (stored !== token) token = stored;
  return token;
}
export function setToken(value: string) {
  token = value;
  localStorage.setItem("jalora_token", value);
}
export function clearToken() {
  token = "";
  localStorage.removeItem("jalora_token");
}

function isAuthEndpoint(path: string): boolean {
  return AUTH_ENDPOINTS_WITHOUT_REFRESH.has(path.split("?")[0]);
}

function errorFromPayload(
  resp: Response,
  data: Record<string, unknown>,
): ApiError {
  const err = (data.error || {}) as { code?: string; details?: string };
  return new ApiError(
    err.code || "ERROR",
    err.details || (data.message as string) || resp.statusText,
    resp.status,
  );
}

async function errorFromResponse(resp: Response): Promise<ApiError> {
  const data = await resp.json().catch(() => ({})) as Record<string, unknown>;
  return errorFromPayload(resp, data);
}

async function requestRefresh(): Promise<boolean> {
  const observedToken = getToken();
  const refresh = async (): Promise<boolean> => {
    const response = await fetch("/api/auth/refresh", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
      credentials: "same-origin",
    });
    if (response.status === 401) return false;
    if (!response.ok) throw await errorFromResponse(response);
    const data = await response.json() as { access_token?: unknown };
    if (typeof data.access_token !== "string" || !data.access_token) {
      throw new ApiError("INVALID_REFRESH_RESPONSE", "Session refresh returned no access token.", response.status);
    }
    setToken(data.access_token);
    return true;
  };

  if (typeof navigator !== "undefined" && navigator.locks) {
    return navigator.locks.request(AUTH_SESSION_LOCK, async () => {
      const latestToken = localStorage.getItem("jalora_token") || "";
      if (latestToken && latestToken !== observedToken) {
        setToken(latestToken);
        return true;
      }
      return refresh();
    });
  }
  return refresh();
}

function getRefreshPromise(): Promise<boolean> {
  const existing = refreshPromise;
  if (existing) return existing;
  const pending = requestRefresh();
  refreshPromise = pending;
  void pending.then(
    () => {
      if (refreshPromise === pending) refreshPromise = null;
    },
    () => {
      if (refreshPromise === pending) refreshPromise = null;
    },
  );
  return pending;
}

export function restoreSession(): Promise<boolean> {
  return getRefreshPromise();
}

export async function logoutSession(): Promise<void> {
  const logout = async () => {
    const response = await fetch("/api/auth/logout", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
      credentials: "same-origin",
    });
    if (!response.ok) throw await errorFromResponse(response);
    clearToken();
  };
  if (typeof navigator !== "undefined" && navigator.locks) {
    await navigator.locks.request(AUTH_SESSION_LOCK, logout);
    return;
  }
  await logout();
}

export async function exportAccountData(): Promise<void> {
  const response = await authenticatedFetch("/api/auth/export", { method: "GET" });
  if (!response.ok) throw await errorFromResponse(response);
  const blob = await response.blob();
  const disposition = response.headers.get("content-disposition") || "";
  const match = disposition.match(/filename=\"([^\"]+)\"/);
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = match?.[1] || "jalora-data.json";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export async function deleteAccount(currentPassword: string): Promise<void> {
  await api<{ success: boolean }>("/api/auth/delete-account", {
    method: "POST",
    body: { current_password: currentPassword },
  });
  clearToken();
}

async function retryAfterRefresh(
  path: string,
  response: Response,
  resend: () => Promise<Response>,
): Promise<Response> {
  if (response.status !== 401 || isAuthEndpoint(path)) return response;
  const refreshed = await getRefreshPromise();
  if (refreshed) response = await resend();
  if (response.status === 401) {
    clearToken();
    unauthorized?.();
  }
  return response;
}

export async function authenticatedFetch(
  path: string,
  init: RequestInit = {},
): Promise<Response> {
  const send = () => {
    const headers = new Headers(init.headers);
    const currentToken = getToken();
    if (currentToken) headers.set("Authorization", `Bearer ${currentToken}`);
    else headers.delete("Authorization");
    return fetch(path, {
      ...init,
      headers,
      credentials: init.credentials || "same-origin",
    });
  };
  return retryAfterRefresh(path, await send(), send);
}

/* Append the Bearer token as a `?token=` query parameter to a media URL so
   that <img src> / <video src> tags (which cannot set Authorization headers)
   can fetch authenticated assets. Exported so both ChatView and
   CreativeStudioView can share the same logic. */
export function mediaUrl(base: string | undefined | null): string {
  if (!base) return "";
  if (!token) return base;
  return base + (base.includes("?") ? "&" : "?") + "token=" + encodeURIComponent(token);
}

export interface RequestOptions {
  method?: string;
  body?: unknown;
  formData?: FormData;
}

export async function api<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (opts.body) headers["Content-Type"] = "application/json";
  const resp = await authenticatedFetch(path, {
    method: opts.method || "GET",
    headers,
    body: opts.formData || (opts.body ? JSON.stringify(opts.body) : undefined),
  });
  if (resp.status === 401) {
    throw await errorFromResponse(resp);
  }
  if (resp.status === 204) return null as T;
  const data = (await resp.json().catch(() => ({}))) as Record<string, unknown>;
  if (!resp.ok) {
    throw errorFromPayload(resp, data);
  }
  return data as T;
}

export async function healthApi<T>(): Promise<T> {
  const resp = await authenticatedFetch("/api/health");
  if (resp.status === 204) return null as T;
  const data = (await resp.json().catch(() => ({}))) as Record<string, unknown>;
  if (!resp.ok && !(resp.status === 503 && data.status === "degraded")) {
    throw errorFromPayload(resp, data);
  }
  return data as T;
}

export function listIdeaProjects(
  includeArchived = false,
  search = "",
  status = "",
): Promise<IdeaProject[]> {
  const params = new URLSearchParams();
  if (includeArchived) params.set("include_archived", "true");
  if (search.trim()) params.set("search", search.trim());
  if (status) params.set("status", status);
  const encoded = params.toString();
  const query = encoded ? `?${encoded}` : "";
  return api<IdeaProject[]>(`/api/idea-projects${query}`);
}

export function createIdeaProject(
  project: IdeaProjectDraft,
): Promise<IdeaProject> {
  return api<IdeaProject>("/api/idea-projects", {
    method: "POST",
    body: project,
  });
}

export function updateIdeaProject(
  projectId: string,
  project: Partial<IdeaProjectDraft>,
  expectedRevision: number,
): Promise<IdeaProject> {
  return api<IdeaProject>(`/api/idea-projects/${encodeURIComponent(projectId)}`, {
    method: "PATCH",
    body: { ...project, expected_revision: expectedRevision },
  });
}

export function setIdeaProjectArchived(
  projectId: string,
  archived: boolean,
  expectedRevision: number,
): Promise<IdeaProject> {
  const action = archived ? "archive" : "reopen";
  return api<IdeaProject>(
    `/api/idea-projects/${encodeURIComponent(projectId)}/${action}`,
    { method: "POST", body: { expected_revision: expectedRevision } },
  );
}

export function listProjectInvitations(): Promise<IdeaProjectInvitation[]> {
  return api<IdeaProjectInvitation[]>("/api/idea-projects/invitations");
}

export function acceptProjectInvitation(invitationId: string): Promise<IdeaProject> {
  return api<IdeaProject>(
    `/api/idea-projects/invitations/${encodeURIComponent(invitationId)}/accept`,
    { method: "POST" },
  );
}

export function declineProjectInvitation(invitationId: string): Promise<{ status: string }> {
  return api<{ status: string }>(
    `/api/idea-projects/invitations/${encodeURIComponent(invitationId)}/decline`,
    { method: "POST" },
  );
}

export function listIdeaProjectMembers(projectId: string): Promise<IdeaProjectMember[]> {
  return api<IdeaProjectMember[]>(
    `/api/idea-projects/${encodeURIComponent(projectId)}/members`,
  );
}

export function updateIdeaProjectMemberRole(
  projectId: string,
  userId: string,
  role: Exclude<IdeaProjectMember["role"], "owner">,
): Promise<{ user_id: string; role: string }> {
  return api<{ user_id: string; role: string }>(
    `/api/idea-projects/${encodeURIComponent(projectId)}/members/${encodeURIComponent(userId)}`,
    { method: "PATCH", body: { role } },
  );
}

export function removeIdeaProjectMember(
  projectId: string,
  userId: string,
): Promise<{ status: string }> {
  return api<{ status: string }>(
    `/api/idea-projects/${encodeURIComponent(projectId)}/members/${encodeURIComponent(userId)}`,
    { method: "DELETE" },
  );
}

export function inviteIdeaProjectMember(
  projectId: string,
  email: string,
  role: Exclude<IdeaProjectMember["role"], "owner">,
): Promise<{ id: string; email: string; role: string; status: string }> {
  return api<{ id: string; email: string; role: string; status: string }>(
    `/api/idea-projects/${encodeURIComponent(projectId)}/invitations`,
    {
    method: "POST",
    body: { email, role },
    },
  );
}

export function listIdeaProjectTasks(projectId: string): Promise<IdeaProjectTask[]> {
  return api<IdeaProjectTask[]>(
    `/api/idea-projects/${encodeURIComponent(projectId)}/tasks`,
  );
}

export function listIdeaProjectHistory(projectId: string): Promise<IdeaProjectEvent[]> {
  return api<IdeaProjectEvent[]>(
    `/api/idea-projects/${encodeURIComponent(projectId)}/history`,
  );
}

export function addIdeaProjectComment(
  projectId: string,
  content: string,
): Promise<IdeaProjectEvent> {
  return api<IdeaProjectEvent>(
    `/api/idea-projects/${encodeURIComponent(projectId)}/comments`,
    { method: "POST", body: { content } },
  );
}

export function listIdeaProjectVersions(projectId: string): Promise<IdeaProjectVersion[]> {
  return api<IdeaProjectVersion[]>(
    `/api/idea-projects/${encodeURIComponent(projectId)}/versions`,
  );
}

export function restoreIdeaProjectVersion(
  projectId: string,
  versionId: string,
  expectedRevision: number,
): Promise<IdeaProject> {
  return api<IdeaProject>(
    `/api/idea-projects/${encodeURIComponent(projectId)}/versions/${encodeURIComponent(versionId)}/restore`,
    { method: "POST", body: { expected_revision: expectedRevision } },
  );
}

/* Phase D (§42): upload a chat attachment (image/audio/video) via /api/media. */
export async function uploadMedia(file: File): Promise<MediaItem> {
  const fd = new FormData();
  fd.append("file", file);
  return api<MediaItem>("/api/media", { method: "POST", formData: fd });
}

/** Upload an owned document so it can be selected as a real email attachment. */
export async function uploadDocument(file: File): Promise<DocumentT> {
  const fd = new FormData();
  fd.append("file", file, file.name);
  return api<DocumentT>("/api/documents", { method: "POST", formData: fd });
}

export interface EmailAttachmentUpload {
  filename: string;
  mime_type: string;
  size_bytes: number;
  url: string;
}

export async function uploadEmailAttachment(file: File): Promise<EmailAttachmentUpload> {
  const fd = new FormData();
  fd.append("file", file, file.name);
  return api<EmailAttachmentUpload>("/api/emails/attachments", {
    method: "POST",
    formData: fd,
  });
}

/* Phase H (§46-48): server-side speech-to-text fallback for browsers without
   the Web Speech API. The recorded clip is posted as multipart field `file`. */
export async function transcribeAudio(blob: Blob, filename = "clip.webm"): Promise<TranscribeResult> {
  const fd = new FormData();
  fd.append("file", new File([blob], filename, { type: blob.type || "audio/webm" }));
  return api<TranscribeResult>("/api/voice/transcribe", { method: "POST", formData: fd });
}

/* Phase H: what the server can do (STT always on via the whisper chain). */
export function fetchVoiceConfig(): Promise<VoiceConfig> {
  return api<VoiceConfig>("/api/voice/config");
}

/* Phase 1: WebSocket URL for the live in-app voice call. Browsers cannot set
   headers on WebSockets, so the JWT travels as a query parameter instead. */
export function voiceLiveUrl(
  conversationId?: string | null,
  callId?: string | null,
): string {
  const defaultBackendOrigin = import.meta.env.PROD
    ? "https://jalora-ai.onrender.com"
    : window.location.origin;
  const backendOrigin = import.meta.env.VITE_API_WS_ORIGIN || defaultBackendOrigin;
  const url = new URL(backendOrigin);
  if (url.pathname !== "/" || url.search || url.hash) {
    throw new Error("VITE_API_WS_ORIGIN must be an origin without a path or query.");
  }
  if (url.protocol === "https:") {
    url.protocol = "wss:";
  } else if (url.protocol === "http:" && window.location.protocol !== "https:") {
    url.protocol = "ws:";
  } else {
    throw new Error("The voice backend must use HTTPS when Jalora is opened over HTTPS.");
  }
  url.pathname = "/api/voice/live";
  url.searchParams.set("token", token);
  if (conversationId) url.searchParams.set("conversation_id", conversationId);
  if (callId) url.searchParams.set("call_id", callId);
  return url.toString();
}

/* Phase J (§53-54): upload one or more files into the coding workspace.
   `projectId` scopes the upload to a specific workspace project folder. */
export function uploadWorkspaceFiles(
  files: File[], projectId = "",
): Promise<WorkspaceActionResponse & Partial<WorkspaceUploadOut>> {
  const fd = new FormData();
  for (const f of files) fd.append("files", f, f.name);
  if (projectId) fd.append("project_id", projectId);
  return api<WorkspaceActionResponse & Partial<WorkspaceUploadOut>>(
    "/api/workspace/upload", { method: "POST", formData: fd },
  );
}

/* Phase J (§55): download a zip of the whole project workspace ("download my
   work") as a binary Blob, so it can be saved locally without leaving a copy
   in the browser's memory once the download anchor is revoked. */
export async function exportProject(projectId = ""): Promise<Blob> {
  const path = `/api/workspace/export?project_id=${encodeURIComponent(projectId)}`;
  const resp = await authenticatedFetch(path, { method: "GET" });
  if (resp.status === 401) {
    throw await errorFromResponse(resp);
  }
  if (!resp.ok) {
    throw await errorFromResponse(resp);
  }
  return await resp.blob();
}

export async function ensureAuthenticatedSession(): Promise<string> {
  if (!getToken() && !(await restoreSession())) {
    throw new ApiError("UNAUTHORIZED", "Your session has expired. Please log in again.", 401);
  }
  await api<{ id: string }>("/api/auth/me");
  const currentToken = getToken();
  if (!currentToken) {
    throw new ApiError("UNAUTHORIZED", "Your session has expired. Please log in again.", 401);
  }
  return currentToken;
}
