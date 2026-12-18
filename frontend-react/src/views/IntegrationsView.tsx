import { useCallback, useEffect, useState } from "react";
import { api, healthApi } from "../lib/api";
import { registerBackHandler } from "../lib/backNavigation";
import { BrowserEvidenceGallery } from "../components/BrowserEvidenceGallery";
import { ProviderLogo } from "../components/ProviderLogos";
import type { IntegrationItem, ProviderCard, CustomIntegrationOut } from "../lib/types";

type Capabilities = {
  gmail_oauth?: boolean;
  email_provider?: string;
  twilio?: boolean;
  telnyx?: boolean;
  search_provider?: string;
  browser?: boolean;
};

type CapabilityScopeCard = {
  id: string;
  title: string;
  scope: string;
  limitations: string[];
  tests: string[];
  status: string;
  live_provider_verified: boolean;
  tools: Array<{
    name: string;
    permission_level: number;
    permission_name: string;
    approval_required_by_default: boolean;
    side_effect: string;
  }>;
};

type TaskAgentEntry = {
  name: string;
  action_type: string;
  permission_label: string;
  description: string;
  requires_internet: boolean;
  requires_approval: boolean;
  tags: string[];
};

type GmailStart = { integration_id: string; provider: string; authorization_url: string };
type ConnectResult = {
  status: string;
  provider: string;
  integration_id?: string;
  authorization_url?: string;
};
type TestResult = { ok: boolean; provider: string; status: string; detail: string };
type BrowserStatus = {
  session_open: boolean;
  url: string;
  title: string;
  can_back: boolean;
  can_forward: boolean;
  persist_across_tasks?: boolean;
};

type SavedWebsiteLogin = {
  id: string;
  domain: string;
  username: string;
  created_at: string;
  updated_at: string;
};

function failureDetail(reason: unknown): string {
  return reason instanceof Error ? reason.message : String(reason);
}

export function IntegrationsView({
  t,
  onToast,
}: {
  t: (k: string) => string;
  onToast: (m: string, e?: boolean) => void;
}) {
  const [integrations, setIntegrations] = useState<IntegrationItem[]>([]);
  const [providerCards, setProviderCards] = useState<ProviderCard[]>([]);
  const [caps, setCaps] = useState<Capabilities>({});
  const [capabilityScopes, setCapabilityScopes] = useState<CapabilityScopeCard[]>([]);
  const [taskAgents, setTaskAgents] = useState<TaskAgentEntry[]>([]);
  const [busy, setBusy] = useState(false);
  const [customIntegrations, setCustomIntegrations] = useState<CustomIntegrationOut[]>([]);
  const [browserStatus, setBrowserStatus] = useState<BrowserStatus | null>(null);
  const [browserUrl, setBrowserUrl] = useState("");
  const [savedWebsiteLogins, setSavedWebsiteLogins] = useState<SavedWebsiteLogin[]>([]);
  const [savedLoginsLoading, setSavedLoginsLoading] = useState(false);
  const [removingLogin, setRemovingLogin] = useState("");
  const [websiteLoginDraft, setWebsiteLoginDraft] = useState({
    domain: "",
    username: "",
    secret: "",
  });
  const [savingWebsiteLogin, setSavingWebsiteLogin] = useState(false);
  const [browserActionBusy, setBrowserActionBusy] = useState(false);
  const [challengeSelector, setChallengeSelector] = useState("");
  const [challengeValue, setChallengeValue] = useState("");
  const [evidenceRefreshKey, setEvidenceRefreshKey] = useState(0);
  const [browserInspection, setBrowserInspection] = useState<{
    text: string;
    links: Array<[string, string]>;
    inputs: Array<Record<string, unknown>>;
    buttons: Array<Record<string, unknown>>;
    human_handoff: {
      required: boolean;
      challenge_types: string[];
      instruction: string;
    };
    tables: Array<{
      caption: string;
      headers: string[];
      rows: string[][];
      row_count: number;
      truncated: boolean;
    }>;
  } | null>(null);
  const [showCustomForm, setShowCustomForm] = useState(false);
  const [customForm, setCustomForm] = useState({
    name: "", auth_url: "", token_url: "", client_id: "",
    client_secret: "", redirect_uri: "", scopes: "",
    token_auth_style: "body", userinfo_url: "", extra_auth_params: "",
  });

  useEffect(() => registerBackHandler(() => {
    if (browserInspection) {
      setBrowserInspection(null);
      return true;
    }
    if (showCustomForm) {
      setShowCustomForm(false);
      return true;
    }
    return false;
  }, Boolean(browserInspection) || showCustomForm), [browserInspection, showCustomForm]);

  const load = useCallback(async () => {
    const [items, health, registry, customs, scopeCatalog, browser] = await Promise.allSettled([
      api<IntegrationItem[]>("/api/integrations"),
      healthApi<{ capabilities: Capabilities }>(),
      api<{ providers: ProviderCard[] }>("/api/integrations/providers"),
      api<CustomIntegrationOut[]>("/api/integrations/custom"),
      api<{ capabilities: CapabilityScopeCard[]; agents: TaskAgentEntry[] }>("/api/capabilities"),
      api<{ browser: BrowserStatus | null }>("/api/browser/status"),
    ]);
    const errors: string[] = [];
    if (items.status === "fulfilled") setIntegrations(items.value);
    else errors.push(`Connected integrations: ${failureDetail(items.reason)}`);
    if (health.status === "fulfilled") setCaps(health.value.capabilities || {});
    else errors.push(`System health: ${failureDetail(health.reason)}`);
    if (registry.status === "fulfilled") setProviderCards(registry.value.providers || []);
    else errors.push(`Integration providers: ${failureDetail(registry.reason)}`);
    if (customs.status === "fulfilled") setCustomIntegrations(customs.value || []);
    else errors.push(`Custom integrations: ${failureDetail(customs.reason)}`);
    if (scopeCatalog.status === "fulfilled") {
      setCapabilityScopes(scopeCatalog.value.capabilities || []);
      setTaskAgents(scopeCatalog.value.agents || []);
    }
    else errors.push(`Capability catalog: ${failureDetail(scopeCatalog.reason)}`);
    if (browser.status === "fulfilled") setBrowserStatus(browser.value.browser);
    else errors.push(`Browser status: ${failureDetail(browser.reason)}`);
    if (errors.length) onToast(`Some integrations could not be loaded. ${errors.join("; ")}`, true);
  }, [onToast]);

  useEffect(() => {
    load();
  }, [load]);

  const loadSavedWebsiteLogins = useCallback(async () => {
    setSavedLoginsLoading(true);
    try {
      setSavedWebsiteLogins(
        await api<SavedWebsiteLogin[]>("/api/browser/credentials"),
      );
    } catch (err) {
      onToast((err as Error).message, true);
    } finally {
      setSavedLoginsLoading(false);
    }
  }, [onToast]);

  useEffect(() => {
    void loadSavedWebsiteLogins();
  }, [loadSavedWebsiteLogins]);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const status = params.get("gmail");
    if (!status) return;
    if (status === "connected") {
      const email = params.get("email");
      onToast(email ? `${t("gmailConnected")}: ${email}` : t("gmailConnected"));
    } else {
      onToast(t("gmailConnectError"), true);
    }
    window.history.replaceState({}, "", window.location.pathname);
  }, [onToast, t]);

  // Handle custom integration OAuth callback redirect
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const integration = params.get("integration");
    if (integration === "connected") {
      const name = params.get("name") || "";
      onToast(name ? `${t("integrationConnected")}: ${name}` : t("integrationConnected"));
      const url = new URL(window.location.href);
      url.searchParams.delete("integration");
      url.searchParams.delete("custom");
      url.searchParams.delete("name");
      url.searchParams.delete("provider");
      url.searchParams.delete("reason");
      window.history.replaceState({}, "", url.toString());
    } else if (integration === "error") {
      const reason = params.get("reason") || t("integrationError");
      onToast(reason, true);
      const url = new URL(window.location.href);
      url.searchParams.delete("integration");
      url.searchParams.delete("custom");
      url.searchParams.delete("name");
      url.searchParams.delete("provider");
      url.searchParams.delete("reason");
      window.history.replaceState({}, "", url.toString());
    }
  }, [onToast, t]);

  const gmail = integrations.find((i) => i.provider === "gmail");
  const mock = integrations.find((i) => i.provider === "email_mock");

  const connectGmail = async () => {
    setBusy(true);
    try {
      const start = await api<GmailStart>("/api/integrations/gmail/start", { method: "POST" });
      window.location.href = start.authorization_url;
    } catch (err) {
      onToast((err as Error).message, true);
    } finally {
      setBusy(false);
    }
  };

  const connectDemo = async () => {
    setBusy(true);
    try {
      await api("/api/integrations", {
        method: "POST",
        body: { provider: "email_mock", config: {} },
      });
      onToast(t("testSuccess"));
      load();
    } catch (err) {
      onToast((err as Error).message, true);
    } finally {
      setBusy(false);
    }
  };

  const disconnect = async (id: string) => {
    try {
      await api(`/api/integrations/${id}`, { method: "DELETE" });
      load();
    } catch (err) {
      onToast((err as Error).message, true);
    }
  };

  const runTest = async (id: string) => {
    try {
      const res = await api<TestResult>(`/api/integrations/${id}/test`, { method: "POST" });
      onToast(res.ok ? t("testSuccess") : res.detail || t("testFailed"), !res.ok);
    } catch (err) {
      onToast((err as Error).message, true);
    }
  };

  const openBrowserSession = async () => {
    if (!browserUrl.trim()) {
      onToast("Enter a website URL.", true);
      return;
    }
    try {
      const result = await api<{ browser: BrowserStatus }>("/api/browser/open", {
        method: "POST",
        body: { url: browserUrl.trim() },
      });
      setBrowserStatus(result.browser);
      onToast("Browser session opened");
    } catch (err) {
      onToast((err as Error).message, true);
    }
  };

  const navigateBrowser = async () => {
    if (!browserUrl.trim()) {
      onToast("Enter a website URL.", true);
      return;
    }
    try {
      const result = await api<{ browser: BrowserStatus }>("/api/browser/navigate", {
        method: "POST",
        body: { url: browserUrl.trim() },
      });
      setBrowserStatus(result.browser);
    } catch (err) {
      onToast((err as Error).message, true);
    }
  };

  const moveBrowser = async (direction: "back" | "forward") => {
    try {
      const result = await api<{ browser: BrowserStatus }>(`/api/browser/${direction}`, {
        method: "POST",
      });
      setBrowserStatus(result.browser);
    } catch (err) {
      onToast((err as Error).message, true);
    }
  };

  const closeBrowser = async () => {
    try {
      const result = await api<{ browser: BrowserStatus }>("/api/browser/close", {
        method: "POST",
      });
      setBrowserStatus(result.browser);
      onToast("Browser session closed");
    } catch (err) {
      onToast((err as Error).message, true);
    }
  };

  const inspectBrowser = async () => {
    try {
      const result = await api<{
        text: string;
        links: Array<[string, string]>;
        inputs: Array<Record<string, unknown>>;
        buttons: Array<Record<string, unknown>>;
        human_handoff: {
          required: boolean;
          challenge_types: string[];
          instruction: string;
        };
        tables: Array<{
          caption: string;
          headers: string[];
          rows: string[][];
          row_count: number;
          truncated: boolean;
        }>;
        browser: BrowserStatus;
      }>("/api/browser/inspect");
      setBrowserStatus(result.browser);
      setBrowserInspection({
        text: result.text.slice(0, 3000),
        links: result.links,
        inputs: result.inputs,
        buttons: result.buttons,
        human_handoff: result.human_handoff,
        tables: result.tables,
      });
    } catch (err) {
      onToast((err as Error).message, true);
    }
  };

  const saveWebsiteLogin = async () => {
    setSavingWebsiteLogin(true);
    try {
      await api("/api/browser/credentials", {
        method: "POST",
        body: websiteLoginDraft,
      });
      setWebsiteLoginDraft({ domain: "", username: "", secret: "" });
      onToast("Website login saved in the encrypted credential vault.");
      await loadSavedWebsiteLogins();
    } catch (err) {
      onToast((err as Error).message, true);
    } finally {
      setSavingWebsiteLogin(false);
    }
  };

  const toggleBrowserPersistence = async (enabled: boolean) => {
    try {
      await api("/api/browser/session-persistence", {
        method: "POST",
        body: { enabled },
      });
      setBrowserStatus((current) => current
        ? { ...current, persist_across_tasks: enabled }
        : current);
      onToast(enabled
        ? "Encrypted browser session persistence enabled."
        : "Saved browser session state cleared.");
    } catch (err) {
      onToast((err as Error).message, true);
      await load();
    }
  };

  const captureBrowserScreenshot = async () => {
    try {
      await api("/api/browser/screenshot", {
        method: "POST",
        body: { full_page: true },
      });
      setEvidenceRefreshKey((current) => current + 1);
      onToast("Genuine full-page screenshot saved as browser evidence.");
    } catch (err) {
      onToast((err as Error).message, true);
    }
  };

  const fillChallengeField = async () => {
    if (!challengeSelector || !challengeValue) {
      onToast("Select a page field and enter the one-time value.", true);
      return;
    }
    setBrowserActionBusy(true);
    try {
      await api("/api/browser/interact", {
        method: "POST",
        body: {
          action: "fill",
          selector: challengeSelector,
          text: challengeValue,
        },
      });
      setChallengeValue("");
      onToast("Entered the value in the selected page field. Inspect and submit it yourself.");
      await inspectBrowser();
    } catch (err) {
      onToast((err as Error).message, true);
    } finally {
      setChallengeValue("");
      setBrowserActionBusy(false);
    }
  };

  const clickChallengeControl = async (control: Record<string, unknown>) => {
    const selector = String(control.selector || "");
    const label = String(control.label || selector);
    if (!selector || !window.confirm(
      `Click "${label}" on ${browserStatus?.url || "this website"}? This may submit information or change your account.`,
    )) return;
    setBrowserActionBusy(true);
    try {
      await api("/api/browser/interact", {
        method: "POST",
        body: { action: "click", selector, confirm_action: true },
      });
      onToast("Website control clicked. Inspect the page to verify the result.");
      await inspectBrowser();
    } catch (err) {
      onToast((err as Error).message, true);
    } finally {
      setBrowserActionBusy(false);
    }
  };

  const removeSavedWebsiteLogin = async (login: SavedWebsiteLogin) => {
    const confirmation = t("savedLoginRemoveConfirm")
      .replace("{domain}", login.domain)
      .replace("{username}", login.username);
    if (!window.confirm(confirmation)) return;
    setRemovingLogin(login.id);
    try {
      await api(`/api/browser/credentials/${encodeURIComponent(login.id)}`, {
        method: "DELETE",
      });
      onToast(t("savedLoginRemoved"));
      await loadSavedWebsiteLogins();
    } catch (err) {
      onToast((err as Error).message, true);
    } finally {
      setRemovingLogin("");
    }
  };

  const scrollBrowser = async (direction: "up" | "down" | "top" | "bottom") => {
    try {
      const result = await api<{ browser: BrowserStatus }>("/api/browser/scroll", {
        method: "POST",
        body: { direction, amount: 600 },
      });
      setBrowserStatus(result.browser);
    } catch (err) {
      onToast((err as Error).message, true);
    }
  };

  const connectProvider = async (card: ProviderCard) => {
    if (!card.configured) {
      onToast(t("addCredentialsHint"), true);
      return;
    }
    setBusy(true);
    try {
      const res = await api<ConnectResult>(
        `/api/integrations/${card.name}/connect`,
        { method: "POST" },
      );
      if (res.status === "redirect" && res.authorization_url) {
        window.location.href = res.authorization_url;
        return;
      }
      onToast(t("integrationConnected"));
      load();
    } catch (err) {
      onToast((err as Error).message, true);
    } finally {
      setBusy(false);
    }
  };

  const connectCustom = async (integration: CustomIntegrationOut) => {
    setBusy(true);
    try {
      const res = await api<ConnectResult>(
        `/api/integrations/custom/${integration.id}/connect`,
        { method: "POST" },
      );
      if (res.status === "redirect" && res.authorization_url) {
        window.location.href = res.authorization_url;
        return;
      }
      onToast(t("integrationConnected"));
      load();
    } catch (err) {
      onToast((err as Error).message, true);
    } finally {
      setBusy(false);
    }
  };

  const saveCustomIntegration = async () => {
    if (!customForm.name || !customForm.auth_url || !customForm.token_url ||
        !customForm.client_id || !customForm.client_secret) {
      onToast(t("customSaveError"), true);
      return;
    }
    setBusy(true);
    try {
      const scopes = customForm.scopes
        ? customForm.scopes.split(",").map((s) => s.trim()).filter(Boolean)
        : [];
      const extraParams: Record<string, string> = {};
      if (customForm.extra_auth_params) {
        customForm.extra_auth_params.split(",").forEach((pair) => {
          const [k, v] = pair.split("=").map((s) => s.trim());
          if (k && v) extraParams[k] = v;
        });
      }
      await api("/api/integrations/custom", {
        method: "POST",
        body: {
          name: customForm.name,
          auth_url: customForm.auth_url,
          token_url: customForm.token_url,
          client_id: customForm.client_id,
          client_secret: customForm.client_secret,
          redirect_uri: customForm.redirect_uri,
          scopes: scopes,
          token_auth_style: customForm.token_auth_style,
          userinfo_url: customForm.userinfo_url || undefined,
          extra_auth_params: Object.keys(extraParams).length > 0 ? extraParams : undefined,
        },
      });
      onToast(t("customSaved"));
      setShowCustomForm(false);
      setCustomForm({
        name: "", auth_url: "", token_url: "", client_id: "",
        client_secret: "", redirect_uri: "", scopes: "",
        token_auth_style: "body", userinfo_url: "", extra_auth_params: "",
      });
      load();
    } catch (err) {
      onToast(t("customSaveError"), true);
    } finally {
      setBusy(false);
    }
  };

  const disconnectCustom = async (integration: CustomIntegrationOut) => {
    try {
      await api(`/api/integrations/custom/${integration.id}`, { method: "DELETE" });
      load();
    } catch (err) {
      onToast((err as Error).message, true);
    }
  };

  const testCustom = async (integration: CustomIntegrationOut) => {
    try {
      const res = await api<TestResult>(
        `/api/integrations/custom/${integration.id}/test`,
        { method: "POST" },
      );
      onToast(res.ok ? t("testSuccess") : (res.detail || t("testFailed")), !res.ok);
    } catch (err) {
      onToast((err as Error).message, true);
    }
  };

  const providerLabel = (name: string) => {
    const key = `provider${name.charAt(0).toUpperCase()}${name.slice(1)}`;
    const val = t(key);
    // If the translator returns the raw key (no translation), use a readable fallback
    return val === key ? name.charAt(0).toUpperCase() + name.slice(1) : val;
  };

  const capLabel = (key: string) => {
    const labels: Record<string, string> = {
      gmail_oauth: t("gmailLabel"),
      email_provider: t("email"),
      twilio: t("providerTwilio"),
      telnyx: t("providerTelnyx"),
      voice: t("voiceTitle"),
      search_provider: t("providerSearch"),
      browser: t("capBrowser"),
      calendar_provider: t("providerCalendar"),
      drive_provider: t("providerDrive"),
      contacts: t("providerContacts"),
      maps_provider: t("providerMaps"),
      weather_provider: t("providerWeather"),
      translate_provider: t("providerTranslate"),
    };
    return labels[key] ?? key;
  };

  // Render every capability the backend reports — never a hardcoded list.
  const capRows = Object.entries(caps).map(([key, value]) => ({
    key,
    label: capLabel(key),
    active: value !== false && value !== "none" && value !== "" && value != null,
  }));

  return (
    <>
      <div className="view-header">
        <h2>{t("integrationsTitle")}</h2>
        <p>{t("integrationsHint")}</p>
      </div>

      <div className="panel">
        <h3>Browser automation</h3>
        <p className="muted small">
          Open and navigate a permitted website through Jalora's persistent authenticated browser session.
        </p>
        <div className="notice" style={{ marginBottom: 10 }}>
          Website credentials are only filled after approval. Filling a login form does not verify
          authentication or create an account; complete registration and any verification directly
          with the provider, then confirm success from its page.
        </div>
        {browserStatus && (
          <div className="notice" style={{ marginBottom: 10 }}>
            <strong>{browserStatus.session_open ? "Session open" : "Session closed"}</strong>
            {browserStatus.title ? ` · ${browserStatus.title}` : ""}
            {browserStatus.url ? ` · ${browserStatus.url}` : ""}
          </div>
        )}
        <label className="row gap browser-session-persistence">
          <input
            type="checkbox"
            checked={Boolean(browserStatus?.persist_across_tasks)}
            onChange={(event) => void toggleBrowserPersistence(event.target.checked)}
          />
          <span>
            <strong>Remember this browser login between tasks</strong>
            <span className="muted small">
              Session cookies and local storage are encrypted at rest. Turning this off or closing the browser clears saved session state.
            </span>
          </span>
        </label>
        <div className="row gap" style={{ flexWrap: "wrap" }}>
          <input
            aria-label="Website URL"
            placeholder="https://example.com"
            value={browserUrl}
            onChange={(event) => setBrowserUrl(event.target.value)}
            style={{ flex: "1 1 260px" }}
          />
          <button type="button" className="btn primary" onClick={() => void openBrowserSession()} disabled={!browserUrl.trim()}>
            Open
          </button>
          <button type="button" className="btn" onClick={() => void navigateBrowser()} disabled={!browserStatus?.session_open || !browserUrl.trim()}>
            Navigate
          </button>
          <button type="button" className="btn" onClick={() => void moveBrowser("back")} disabled={!browserStatus?.can_back}>
            Back
          </button>
          <button type="button" className="btn" onClick={() => void moveBrowser("forward")} disabled={!browserStatus?.can_forward}>
            Forward
          </button>
          <button type="button" className="btn" onClick={() => void inspectBrowser()} disabled={!browserStatus?.session_open}>
            Inspect
          </button>
          <button type="button" className="btn" onClick={() => void captureBrowserScreenshot()} disabled={!browserStatus?.session_open}>
            Capture full-page screenshot
          </button>
          <button type="button" className="btn" onClick={() => void scrollBrowser("down")} disabled={!browserStatus?.session_open}>
            Scroll down
          </button>
          <button type="button" className="btn danger" onClick={() => void closeBrowser()} disabled={!browserStatus?.session_open}>
            Close
          </button>
        </div>
        {browserInspection && (
          <div style={{ display: "grid", gap: 8, marginTop: 12 }}>
            {browserInspection.human_handoff.required && (
              <div className="notice warn browser-human-handoff">
                <strong>Human verification required: {browserInspection.human_handoff.challenge_types.join(", ")}</strong>
                <p>{browserInspection.human_handoff.instruction}</p>
                <p className="small">
                  Jalora will not solve or bypass security checks. Enter one-time codes only here, not in chat. If the challenge is inside an unsupported frame, stop and use the website's own recovery/help flow.
                </p>
                {browserInspection.inputs.length > 0 && (
                  <div className="row gap browser-handoff-controls">
                    <select
                      aria-label="Security challenge field"
                      value={challengeSelector}
                      onChange={(event) => setChallengeSelector(event.target.value)}
                    >
                      <option value="">Select a page field</option>
                      {browserInspection.inputs.map((input, index) => {
                        const selector = String(input.selector || "");
                        return (
                          <option key={`${selector}-${index}`} value={selector}>
                            {String(input.label || input.name || input.placeholder || selector)}
                          </option>
                        );
                      })}
                    </select>
                    <input
                      type="password"
                      autoComplete="one-time-code"
                      aria-label="One-time verification value"
                      placeholder="One-time code (not saved)"
                      value={challengeValue}
                      onChange={(event) => setChallengeValue(event.target.value)}
                    />
                    <button
                      type="button"
                      className="btn"
                      disabled={browserActionBusy || !challengeValue}
                      onClick={() => void fillChallengeField()}
                    >
                      Enter code
                    </button>
                  </div>
                )}
                {browserInspection.buttons.length > 0 && (
                  <div className="browser-handoff-buttons">
                    <strong>Page controls</strong>
                    <div className="row gap">
                      {browserInspection.buttons.slice(0, 12).map((control, index) => (
                        <button
                          key={`${String(control.selector)}-${index}`}
                          type="button"
                          className="btn"
                          disabled={browserActionBusy || Boolean(control.disabled)}
                          onClick={() => void clickChallengeControl(control)}
                        >
                          {String(control.label || "Unnamed control")}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
                <button type="button" className="btn" onClick={() => void inspectBrowser()}>
                  Re-inspect page after verification
                </button>
              </div>
            )}
            {browserStatus?.url && (
              <div className="notice">
                <strong>{t("browserSource")}</strong>{" "}
                <a href={browserStatus.url} target="_blank" rel="noreferrer">
                  {browserStatus.url}
                </a>
              </div>
            )}
            <div className="notice">
              <strong>Visible page text</strong>
              <div style={{ maxHeight: 160, overflow: "auto", marginTop: 6, whiteSpace: "pre-wrap" }}>
                {browserInspection.text || "No visible text extracted."}
              </div>
            </div>
            {browserInspection.links.length > 0 && (
              <div className="notice">
                <strong>Links</strong>
                <div style={{ display: "grid", gap: 4, marginTop: 6 }}>
                  {browserInspection.links.slice(0, 20).map(([label, url], index) => (
                    <a key={`${url}-${index}`} href={url} target="_blank" rel="noreferrer">
                      {label || url}
                    </a>
                  ))}
                </div>
              </div>
            )}
            {browserInspection.inputs.length > 0 && (
              <div className="notice">
                <strong>Interactive fields</strong>
                <div style={{ marginTop: 6 }}>
                  {browserInspection.inputs.slice(0, 20).map((input, index) => (
                    <div key={index} style={{ color: "var(--text-dim)", fontSize: 12 }}>
                      {String(input.label || input.name || input.placeholder || input.selector)}
                      {input.type ? ` · ${String(input.type)}` : ""}
                    </div>
                  ))}
                </div>
              </div>
            )}
            {browserInspection.tables.length > 0 && (
              <div className="notice">
                <strong>{t("browserTables")}</strong>
                <div style={{ display: "grid", gap: 10, marginTop: 6 }}>
                  {browserInspection.tables.map((table, tableIndex) => (
                    <div key={`${table.caption}-${tableIndex}`}>
                      {table.caption && <strong>{table.caption}</strong>}
                      <div style={{ overflowX: "auto", marginTop: 4 }}>
                        <table>
                          {table.headers.length > 0 && (
                            <thead><tr>{table.headers.map((header, index) => (
                              <th key={`${header}-${index}`}>{header}</th>
                            ))}</tr></thead>
                          )}
                          <tbody>{table.rows.map((row, rowIndex) => (
                            <tr key={rowIndex}>{row.map((cell, cellIndex) => (
                              <td key={cellIndex}>{cell}</td>
                            ))}</tr>
                          ))}</tbody>
                        </table>
                      </div>
                      {table.truncated && (
                        <small>{t("browserTableTruncated").replace(
                          "{count}", String(table.row_count),
                        )}</small>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      <div className="panel">
        <h3>Connect a website login</h3>
        <p className="muted small">
          Add only an account you are authorized to use. The password is encrypted before storage and is never returned by the API or shown to the agent.
        </p>
        <div className="browser-credential-form">
          <input
            aria-label="Website domain"
            autoComplete="url"
            placeholder="example.com"
            value={websiteLoginDraft.domain}
            onChange={(event) => setWebsiteLoginDraft((current) => ({ ...current, domain: event.target.value }))}
          />
          <input
            aria-label="Website username"
            autoComplete="username"
            placeholder="Username or email"
            value={websiteLoginDraft.username}
            onChange={(event) => setWebsiteLoginDraft((current) => ({ ...current, username: event.target.value }))}
          />
          <input
            aria-label="Website password"
            type="password"
            autoComplete="new-password"
            placeholder="Password"
            value={websiteLoginDraft.secret}
            onChange={(event) => setWebsiteLoginDraft((current) => ({ ...current, secret: event.target.value }))}
          />
          <button
            type="button"
            className="btn primary"
            disabled={savingWebsiteLogin || !websiteLoginDraft.domain.trim() || !websiteLoginDraft.username.trim() || !websiteLoginDraft.secret}
            onClick={() => void saveWebsiteLogin()}
          >
            {savingWebsiteLogin ? "Saving securely…" : "Save encrypted login"}
          </button>
        </div>
      </div>

      <div className="panel">
        <h3>{t("savedWebsiteLogins")}</h3>
        <p className="muted small">{t("savedWebsiteLoginsHint")}</p>
        {savedLoginsLoading ? (
          <div className="notice">{t("savedWebsiteLoginsLoading")}</div>
        ) : savedWebsiteLogins.length === 0 ? (
          <div className="notice">{t("savedWebsiteLoginsEmpty")}</div>
        ) : (
          <div className="saved-website-logins">
            {savedWebsiteLogins.map((login) => (
              <div className="saved-website-login" key={login.id}>
                <div>
                  <strong>{login.domain}</strong>
                  <div className="muted small">{login.username}</div>
                  <div className="muted small">
                    {t("savedLoginUpdated").replace(
                      "{date}", new Date(login.updated_at).toLocaleString(),
                    )}
                  </div>
                </div>
                <button
                  type="button"
                  className="btn danger"
                  disabled={removingLogin === login.id}
                  onClick={() => void removeSavedWebsiteLogin(login)}
                >
                  {t(removingLogin === login.id ? "savedLoginRemoving" : "savedLoginRemove")}
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      <div key={evidenceRefreshKey}>
        <BrowserEvidenceGallery onToast={onToast} />
      </div>

      <div className="panel">
        <h3>{t("gmailLabel")}</h3>
        {caps.gmail_oauth === false && (
          <div className="notice warn">{t("gmailNotConfigured")}</div>
        )}

        <div className="provider-row">
          <div>
            <div className="name">
              <ProviderLogo id="gmail" className="provider-logo" />
              {t("gmailLabel")}
            </div>
            <div className="model">
              {gmail
                ? gmail.status === "connected"
                  ? `${t("statusConnected")} · ${(gmail.config.email_address as string) || ""}`
                  : gmail.status === "error"
                    ? t("statusError")
                    : t("statusDisabled")
                : t("notConfigured")}
            </div>
          </div>
          <div className="row gap">
            <button
              className="btn small primary"
              onClick={connectGmail}
              disabled={busy || caps.gmail_oauth === false}
            >
              {gmail ? t("reconnectGmail") : t("connectGmail")}
            </button>
            {gmail && (
              <>
                <button className="btn small" onClick={() => runTest(gmail.id)}>
                  {t("testConnection")}
                </button>
                <button className="btn small danger" onClick={() => disconnect(gmail.id)}>
                  {t("disconnect")}
                </button>
              </>
            )}
          </div>
        </div>
        {gmail && (gmail.error || gmail.status === "error") && (
          <div className="notice warn">{gmail.error || t("integrationError")}</div>
        )}
        {gmail && gmail.status === "error" &&
          /403|access blocked|access_denied/i.test(gmail.error || "") && (
            <div className="notice warn">{t("gmail403Hint")}</div>
          )}
        <p className="muted small">{t("oauthHint")}</p>

        <h3>{t("mockEmailLabel")}</h3>
        <div className="provider-row">
          <div>
            <div className="name">
              <ProviderLogo id="email" className="provider-logo" />
              {t("mockEmailLabel")}
            </div>
            <div className="model">
              {mock
                ? mock.status === "connected"
                  ? t("statusConnected")
                  : mock.status === "error"
                    ? t("statusError")
                    : t("statusDisabled")
                : t("notConfigured")}
            </div>
          </div>
          <div className="row gap">
            {mock ? (
              <>
                <button className="btn small" onClick={() => runTest(mock.id)}>
                  {t("testConnection")}
                </button>
                <button className="btn small danger" onClick={() => disconnect(mock.id)}>
                  {t("disconnect")}
                </button>
              </>
            ) : (
              <button className="btn small primary" onClick={connectDemo} disabled={busy}>
                {t("connectAccount")}
              </button>
            )}
          </div>
        </div>
        <p className="muted small">{t("mockEmailHint")}</p>
        {mock && (mock.error || mock.status === "error") && (
          <div className="notice warn">{mock.error || t("integrationError")}</div>
        )}
      </div>

      <div className="panel">
        <h3>{t("assistantIntegrations")}</h3>
        <p className="muted small">{t("providersHint")}</p>
        {providerCards
          .filter((c) => c.name !== "gmail")
          .map((card) => {
            const row = integrations.find((i) => i.provider === card.name);
            // Prefer the live per-user Integration row; fall back to the
            // registry's configuration state when no row has been created.
            const stateLabel = row
              ? row.status === "connected"
                ? t("statusConnected")
                : row.status === "error"
                  ? t("statusError")
                  : row.status === "pending"
                    ? t("statusPending")
                    : t("statusDisabled")
              : card.connected
                ? card.keyless
                  ? t("statusKeyless")
                  : t("statusConnected")
                : card.configured
                  ? t("statusAvailable")
                  : t("statusUnconfigured");
            return (
              <div className="provider-row" key={card.name}>
                <div>
                  <div className="name">
                    <ProviderLogo id={card.logo ?? card.name} className="provider-logo" />
                    {providerLabel(card.name)}
                  </div>
                  <div className="model">
                    {card.description} · {stateLabel}
                    {row?.status === "error" && row.error ? ` — ${row.error}` : ""}
                  </div>
                </div>
                <div className="row gap">
                  {row ? (
                    <>
                      <button className="btn small" onClick={() => runTest(row.id)}>
                        {t("testConnection")}
                      </button>
                      <button className="btn small danger" onClick={() => disconnect(row.id)}>
                        {t("disconnect")}
                      </button>
                    </>
                  ) : card.connectable ? (
                    <button
                      className={`btn small${card.configured ? " primary" : ""}`}
                      onClick={() => connectProvider(card)}
                      disabled={busy || !card.configured}
                      title={!card.configured ? t("addCredentialsHint") : undefined}
                    >
                      {card.configured ? t("connectProvider") : t("addCredentials")}
                    </button>
                  ) : (
                    <span className={`tool-pill ${card.connected ? "p3" : ""}`}>
                      {stateLabel}
                    </span>
                  )}
                </div>
              </div>
            );
          })}
      </div>

      <div className="panel">
          <h3>{t("capabilityScopeTitle")}</h3>
          <p className="muted small">{t("capabilityScopeHint")}</p>
          <div className="notice warn">{t("capabilityOutcomeNotice")}</div>
          <h4>{t("taskAgentsTitle")}</h4>
          <p className="muted small">{t("taskAgentsHint")}</p>
          <div className="provider-list">
            {taskAgents.map((agent) => (
              <div className="provider-row" key={agent.action_type}>
                <div>
                  <div className="name">{agent.name}</div>
                  <div className="model">
                    {agent.description} · {agent.action_type}
                    {agent.requires_internet ? ` · ${t("internetRequired")}` : ""}
                  </div>
                </div>
                <span className="tool-pill">
                  {agent.requires_approval ? t("approvalRequired") : agent.permission_label}
                </span>
              </div>
            ))}
          </div>
          {capabilityScopes.map((card) => (
            <details className="capability-scope" key={card.id}>
              <summary>
                <strong>{card.title}</strong>
                <span className="tool-pill">{t("capabilityRegistered")}</span>
              </summary>
              <p>{card.scope}</p>
              <p className="muted small">
                {t("liveProviderNotVerified")}
              </p>
              <div className="row gap" aria-label={t("capabilityTools")}>
                {card.tools.map((tool) => (
                  <span className="tool-pill" key={tool.name} title={`${tool.side_effect}; permission ${tool.permission_name}`}>
                    {tool.name} · {tool.approval_required_by_default ? t("approvalRequired") : tool.permission_name}
                  </span>
                ))}
              </div>
              <h4>{t("capabilityLimitations")}</h4>
              <ul>
                {card.limitations.map((limitation) => <li key={limitation}>{limitation}</li>)}
              </ul>
              <p className="muted small">
                {t("capabilityTestEvidence")}: {card.tests.join(", ")}
              </p>
            </details>
          ))}
      </div>

      <div className="panel">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <h3>{t("addCustomIntegration")}</h3>
          <button
            className="btn small"
            onClick={() => setShowCustomForm(!showCustomForm)}
          >
            {showCustomForm ? "−" : "+"}
          </button>
        </div>
        <p className="muted small">{t("addCustomHint")}</p>

        {showCustomForm && (
          <div className="custom-integration-form">
            <div className="field-row">
              <label>{t("customName")}</label>
              <input
                type="text"
                placeholder={t("customName")}
                value={customForm.name}
                onChange={(e) => setCustomForm({ ...customForm, name: e.target.value })}
              />
            </div>
            <div className="field-row">
              <label>{t("customAuthUrl")}</label>
              <input
                type="url"
                placeholder="https://example.com/oauth/authorize"
                value={customForm.auth_url}
                onChange={(e) => setCustomForm({ ...customForm, auth_url: e.target.value })}
              />
            </div>
            <div className="field-row">
              <label>{t("customTokenUrl")}</label>
              <input
                type="url"
                placeholder="https://example.com/oauth/token"
                value={customForm.token_url}
                onChange={(e) => setCustomForm({ ...customForm, token_url: e.target.value })}
              />
            </div>
            <div className="field-row">
              <label>{t("customClientId")}</label>
              <input
                type="text"
                placeholder={t("customName")}
                value={customForm.client_id}
                onChange={(e) => setCustomForm({ ...customForm, client_id: e.target.value })}
              />
            </div>
            <div className="field-row">
              <label>{t("customClientSecret")}</label>
              <input
                type="password"
                placeholder="••••••••"
                value={customForm.client_secret}
                onChange={(e) => setCustomForm({ ...customForm, client_secret: e.target.value })}
              />
            </div>
            <div className="field-row">
              <label>{t("customRedirectUrl")}</label>
              <input
                type="text"
                placeholder="http://localhost:5173/api/integrations/custom/callback"
                value={customForm.redirect_uri}
                onChange={(e) => setCustomForm({ ...customForm, redirect_uri: e.target.value })}
              />
              <p className="muted small">{t("customRedirectHint")}</p>
            </div>
            <div className="field-row">
              <label>{t("customScopes")}</label>
              <input
                type="text"
                placeholder="read,write,profile"
                value={customForm.scopes}
                onChange={(e) => setCustomForm({ ...customForm, scopes: e.target.value })}
              />
            </div>
            <div className="field-row">
              <label>{t("customAuthStyle")}</label>
              <select
                value={customForm.token_auth_style}
                onChange={(e) => setCustomForm({ ...customForm, token_auth_style: e.target.value })}
              >
                <option value="body">Body (client_id/client_secret in POST body)</option>
                <option value="basic">Basic (HTTP Basic Auth header)</option>
              </select>
            </div>
            <button
              className="btn small primary"
              onClick={saveCustomIntegration}
              disabled={busy}
            >
              {t("customSave")}
            </button>
          </div>
        )}

        {customIntegrations.length > 0 && (
          <div style={{ marginTop: "12px" }}>
            {customIntegrations.map((ci) => (
              <div className="provider-row" key={ci.id}>
                <div>
                  <div className="name">
                    <ProviderLogo id="oauth" className="provider-logo" />
                    {ci.name}
                  </div>
                  <div className="model">
                    {ci.provider} · {ci.status === "connected"
                      ? t("statusConnected")
                      : ci.status === "error"
                        ? t("statusError")
                        : ci.status === "pending"
                          ? t("statusPending")
                          : t("statusDisabled")}
                    {ci.error ? ` — ${ci.error}` : ""}
                  </div>
                </div>
                <div className="row gap">
                  {ci.status === "connected" ? (
                    <>
                      <button className="btn small" onClick={() => testCustom(ci)}>
                        {t("testConnection")}
                      </button>
                      <button className="btn small" onClick={() => connectCustom(ci)}>
                        {t("reconnectGmail")}
                      </button>
                      <button className="btn small danger" onClick={() => disconnectCustom(ci)}>
                        {t("disconnect")}
                      </button>
                    </>
                  ) : ci.status === "pending" ? (
                    <button className="btn small" onClick={() => connectCustom(ci)}>
                      {t("testConnection")}
                    </button>
                  ) : (
                    <button className="btn small primary" onClick={() => connectCustom(ci)} disabled={busy}>
                      {t("connectProvider")}
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="panel">
        <h3>{t("capabilities")}</h3>
        <div className="tool-list">
          {capRows.map((c) => {
            const iconId = c.key.replace("_", "").replace("_provider", "").replace("_oauth", "");
            return (
              <span
                key={c.key}
                className={`tool-pill ${c.active ? "p3" : ""}`}
                title={c.key}
              >
                <ProviderLogo id={iconId} className="tool-logo" />
                {c.label}
              </span>
            );
          })}
        </div>
      </div>
    </>
  );
}