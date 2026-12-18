import { useEffect, useState } from "react";
import { api, deleteAccount, exportAccountData, healthApi } from "../lib/api";
import { ProviderLogo } from "../components/ProviderLogos";
import type { Locale } from "../lib/i18n";
import type { AppSettings, VoiceSettings, ModelInfo } from "../lib/types";
import { listVoices } from "../lib/voice";
import {
  checkSupabaseConnection,
  supabaseConfigured,
} from "../lib/supabase";

type ProviderInfo = {
  model: string;
  configured: boolean;
  jalora_key_configured?: boolean;
  user_key_configured?: boolean;
  local_only?: boolean;
  keyless: boolean;
  disabled: boolean;
  usable: boolean;
};
type ProvidersResponse = { providers: Record<string, ProviderInfo> };

function failureDetail(reason: unknown): string {
  return reason instanceof Error ? reason.message : String(reason);
}

/* Providers that run locally and do not need (or accept) an API key. */
const KEYLESS_PROVIDERS = new Set(["ollama", "lmstudio", "jan"]);

/* Dashboard / credit-balance pages for every provider — used by the
   "Open dashboard" link so users can see their key status / usage / credits. */
const PROVIDER_DASHBOARD_URLS: Record<string, string> = {
  openai: "https://platform.openai.com/api-keys",
  anthropic: "https://console.anthropic.com/settings/keys",
  google: "https://aistudio.google.com/apikey",
  deepseek: "https://platform.deepseek.com/api-keys",
  groq: "https://console.groq.com/keys",
  mistral: "https://console.mistral.ai/api-keys",
  openrouter: "https://openrouter.ai/keys",
  nvidia: "https://build.nvidia.com/",
  cohere: "https://dashboard.cohere.com/api-keys",
  cerebras: "https://cloud.cerebras.ai/",
  perplexity: "https://www.perplexity.ai",
  poolside: "https://platform.poolside.ai/",
  copilot: "https://github.com/settings/tokens",
  codex: "https://platform.openai.com/api-keys",
  lmstudio: "http://localhost:1234",
  ollama: "http://localhost:11434",
  // Jan has no standard web dashboard — user configures manually.
};

/* Cloud/key-required providers whose API key the user can supply per-account. */
const KEY_REQUIRED_PROVIDERS = new Set([
  "openai", "anthropic", "google", "deepseek", "groq", "mistral",
  "openrouter", "cohere", "cerebras", "perplexity",
  "poolside", "nvidia",
  "copilot", "codex",
]);

export function SettingsView({
  t, locale, onLocale, onToast, theme, toggleTheme,
}: {
  t: (k: string) => string;
  locale: Locale;
  onLocale: (l: Locale) => void;
  onToast: (m: string, e?: boolean) => void;
  theme: "dark" | "light";
  toggleTheme: () => void;
}) {
  const [providers, setProviders] = useState<Record<string, ProviderInfo>>({});
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [healthData, setHealthData] = useState<Record<string, unknown> | null>(null);
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>(listVoices);
  const [providerKeys, setProviderKeys] = useState<Set<string>>(new Set());
  const [mfaEnabled, setMfaEnabled] = useState(false);
  const [mfaProvisionUri, setMfaProvisionUri] = useState("");
  const [mfaCode, setMfaCode] = useState("");
  const [supabaseStatus, setSupabaseStatus] = useState<
    "checking" | "connected" | "not_configured" | "error"
  >(supabaseConfigured ? "checking" : "not_configured");
  const [supabaseStatusDetail, setSupabaseStatusDetail] = useState("");

  /* Which provider is currently being connected via the modal dialog. */
  const [connectProvider, setConnectProvider] = useState<string | null>(null);
  const [connectMode, setConnectMode] = useState<"choose" | "personal">("choose");
  const [apiKeyInput, setApiKeyInput] = useState("");
  const hasConfiguredLocalProvider = ["ollama", "lmstudio", "jan"].some(
    (name) => providers[name]?.usable,
  );

  useEffect(() => {
    const synth = typeof window !== "undefined" && "speechSynthesis" in window
      ? window.speechSynthesis
      : null;
    if (!synth) return;
    const refresh = () => setVoices(synth.getVoices());
    refresh();
    synth.addEventListener?.("voiceschanged", refresh);
    return () => synth.removeEventListener?.("voiceschanged", refresh);
  }, []);

  const load = async () => {
    const [prov, prefs, health, mfa] = await Promise.allSettled([
      api<ProvidersResponse>("/api/providers"),
      api<AppSettings>("/api/settings"),
      healthApi<Record<string, unknown>>(),
      api<{ enabled: boolean }>("/api/auth/mfa"),
    ]);
    const errors: string[] = [];
    if (prov.status === "fulfilled") setProviders(prov.value.providers);
    else errors.push(`AI providers: ${failureDetail(prov.reason)}`);
    if (prefs.status === "fulfilled") {
      setSettings(prefs.value);
      setProviderKeys(new Set(prefs.value.provider_keys ?? []));
    } else {
      errors.push(`Settings: ${failureDetail(prefs.reason)}`);
    }
    if (health.status === "fulfilled") setHealthData(health.value);
    else errors.push(`System health: ${failureDetail(health.reason)}`);
    if (mfa.status === "fulfilled") setMfaEnabled(mfa.value.enabled);
    else errors.push(`MFA status: ${failureDetail(mfa.reason)}`);
    if (errors.length) onToast(`Some settings could not be loaded. ${errors.join("; ")}`, true);
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react/hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!supabaseConfigured) return;
    void checkSupabaseConnection().then((result) => {
      setSupabaseStatus(result.ok ? "connected" : "error");
      setSupabaseStatusDetail(
        result.ok
          ? `Project reachable (HTTP ${result.status ?? "unknown"})`
          : result.error || `Project returned HTTP ${result.status ?? "unknown"}`,
      );
    });
  }, []);

  const patchSettings = async (body: Record<string, unknown>, okMsg?: string) => {
    try {
      const next = await api<AppSettings>("/api/settings", { method: "PATCH", body });
      setSettings(next);
      if (okMsg) onToast(okMsg);
      return true;
    } catch (err) {
      onToast((err as Error).message, true);
      return false;
    }
  };

  const setupMfa = async () => {
    try {
      const result = await api<{ provision_uri: string }>("/api/auth/mfa/setup", { method: "POST" });
      setMfaProvisionUri(result.provision_uri);
      onToast("Authenticator setup started");
    } catch (err) {
      onToast((err as Error).message || "MFA setup failed", true);
    }
  };

  const verifyMfa = async () => {
    try {
      await api("/api/auth/mfa/verify", { method: "POST", body: { code: mfaCode } });
      setMfaEnabled(true);
      setMfaProvisionUri("");
      setMfaCode("");
      onToast("Authenticator enabled");
    } catch (err) {
      onToast((err as Error).message || "MFA verification failed", true);
    }
  };

  const disableMfa = async () => {
    const password = window.prompt("Enter your current password to disable MFA");
    if (!password) return;
    const code = window.prompt("Enter your authenticator code");
    if (!code) return;
    try {
      await api("/api/auth/mfa/disable", {
        method: "POST",
        body: { current_password: password, code },
      });
      setMfaEnabled(false);
      onToast("Authenticator disabled");
    } catch (err) {
      onToast((err as Error).message || "MFA disable failed", true);
    }
  };

  const savePolicies = async () => {
    if (!settings) return;
    const policies: Record<string, string> = {};
    document.querySelectorAll<HTMLSelectElement>("#policy-list select").forEach((sel) => {
      if (sel.value && sel.dataset.tool) policies[sel.dataset.tool] = sel.value;
    });
    await patchSettings({ tool_policies: policies }, t("policiesSaved"));
  };

  /* Phase H (§46-48): persist voice preferences server-side. */
  const setVoice = (changes: Partial<VoiceSettings>) => {
    if (!settings) return;
    void patchSettings({ voice: { ...settings.voice, ...changes } });
  };

  /* Disconnect/reconnect an AI provider for this account. Keys stay in the
     server environment; the router simply stops using the provider. */
  const toggleProvider = async (name: string, disable: boolean) => {
    if (!settings) return;
    const current = settings.disabled_providers ?? [];
    const next = disable
      ? Array.from(new Set([...current, name]))
      : current.filter((n) => n !== name);
    const ok = await patchSettings(
      { disabled_providers: next },
      disable ? t("providerDisconnected") : t("providerReconnected"),
    );
    if (ok) await load();
  };

  const toggleOllama = async (enabled: boolean) => {
    const saved = await patchSettings(
      {
        ollama_enabled: enabled,
        disabled_providers: enabled
          ? (settings?.disabled_providers ?? []).filter((name) => name !== "ollama")
          : Array.from(new Set([...(settings?.disabled_providers ?? []), "ollama"])),
        ...(!enabled && settings?.preferred_provider === "ollama"
          ? { preferred_provider: "auto" as const, model_name: null }
          : {}),
      },
      enabled ? t("providerReconnected") : t("providerDisconnected"),
    );
    if (saved) await load();
  };

  const ollamaConnected = Boolean(
    !providers.ollama?.disabled
      && (settings?.ollama_enabled || providers.ollama?.configured),
  );

  /* Save a per-user API key via the encrypted store. */
  const connectProviderKey = async (provider: string) => {
    const key = apiKeyInput.trim();
    if (!key) {
      onToast(t("apiKeyRequired"), true);
      return;
    }
    try {
      await api("/api/settings/provider-key", {
        method: "POST",
        body: { provider, api_key: key },
      });
      const newKeys = new Set(providerKeys);
      newKeys.add(provider);
      setProviderKeys(newKeys);
      setSettings((prev) => prev ? { ...prev, provider_keys: [...newKeys] } : prev);
      onToast(t("apiKeySaved"));
      setConnectProvider(null);
      setApiKeyInput("");
      await load();
    } catch (err) {
      onToast((err as Error).message, true);
    }
  };

  const openProviderKeyDialog = (provider: string) => {
    setConnectProvider(provider);
    setConnectMode(
      hasJaloraProviderKey(provider) || providerKeys.has(provider) ? "choose" : "personal",
    );
    setApiKeyInput("");
  };

  const hasJaloraProviderKey = (provider: string) => {
    const info = providers[provider];
    return info?.jalora_key_configured
      ?? Boolean(info?.configured && !info.user_key_configured && !providerKeys.has(provider));
  };

  const useSavedPersonalKey = async (provider: string) => {
    if (!settings || !providerKeys.has(provider)) return;
    try {
      const disabled = (settings.disabled_providers ?? []).filter((name) => name !== provider);
      const updated = await api<AppSettings>("/api/settings", {
        method: "PATCH",
        body: { disabled_providers: disabled },
      });
      setSettings(updated);
      setConnectProvider(null);
      onToast(t("personalKeyEnabled"));
      await load();
    } catch (err) {
      onToast((err as Error).message, true);
    }
  };

  const useJaloraProviderKey = async (provider: string) => {
    if (!hasJaloraProviderKey(provider) || !settings) {
      onToast(t("jaloraKeyUnavailable"), true);
      return;
    }

    try {
      if (providerKeys.has(provider)) {
        await api(`/api/settings/provider-key/${provider}`, { method: "DELETE" });
      }
      const disabled = (settings.disabled_providers ?? []).filter((name) => name !== provider);
      const updated = await api<AppSettings>("/api/settings", {
        method: "PATCH",
        body: { disabled_providers: disabled },
      });
      setSettings(updated);
      setConnectProvider(null);
      setApiKeyInput("");
      onToast(t("jaloraKeyEnabled"));
      await load();
    } catch (err) {
      onToast((err as Error).message, true);
    }
  };

  /* Remove a per-user API key, reverting to env-var / disconnect behaviour. */
  const removeProviderKey = async (provider: string) => {
    try {
      await api(`/api/settings/provider-key/${provider}`, { method: "DELETE" });
      const newKeys = new Set(providerKeys);
      newKeys.delete(provider);
      setProviderKeys(newKeys);
      setSettings((prev) => prev ? { ...prev, provider_keys: [...newKeys] } : prev);
      onToast(t("apiKeyRemoved"));
      await load();
    } catch (err) {
      onToast((err as Error).message, true);
    }
  };

  /* Open a provider's dashboard / usage page in a new tab. */
  const openDashboard = (provider: string) => {
    const url = PROVIDER_DASHBOARD_URLS[provider];
    if (url) window.open(url, "_blank", "noopener,noreferrer");
  };

  /* ── LM Studio configuration (spec §lmstudio-models) ── */
  const [lmstudioModels, setLmstudioModels] = useState<ModelInfo[]>([]);
  const [lmstudioStatus, setLmstudioStatus] = useState<"idle" | "loading" | "ok" | "error">(
    settings?.lmstudio_base_url ? "loading" : "idle"
  );

  const testLmstudioConnection = async () => {
    if (!settings?.lmstudio_base_url) return;
    setLmstudioStatus("loading");
    try {
      const resp = await api<{ models: ModelInfo[]; available: boolean; error?: string }>(
        "/api/settings/lmstudio/models",
      );
      setLmstudioModels(resp.models || []);
      setLmstudioStatus(resp.available ? "ok" : "error");
      if (resp.error) onToast(resp.error, true);
    } catch (err) {
      setLmstudioStatus("error");
      onToast((err as Error).message, true);
    }
  };

  const reloadLmstudioModels = async () => {
    if (!settings?.lmstudio_base_url) return;
    await testLmstudioConnection();
  };

  // Auto-test connection on mount if LM Studio is configured
  useEffect(() => {
    if (settings?.lmstudio_base_url) {
      void testLmstudioConnection();
    }
    // eslint-disable-next-line react/hooks/exhaustive-deps
  }, [settings?.lmstudio_base_url]);

  return (
    <>
      <div className="view-header">
        <h2>{t("settingsTitle")}</h2>
      </div>
      <div className="settings-layout">
        <nav className="settings-nav" aria-label={t("settingsSections")}>
          <a href="#settings-providers">{t("providers")}</a>
          <a href="#settings-autonomy">{t("autonomy")}</a>
          <a href="#settings-tools">{t("toolsTitle")}</a>
          <a href="#settings-voice">{t("voiceTitle")}</a>
          <a href="#settings-language">{t("language")}</a>
          <a href="#settings-preferences">{t("preferencesTitle")}</a>
          <a href="#settings-appearance">{t("appearanceTitle")}</a>
          <a href="#settings-notifications">{t("notificationsSettings")}</a>
          <a href="#settings-privacy">{t("privacyTitle")}</a>
        </nav>
        <div className="settings-main">
        <div className="panel settings-panel">
        <h3 id="settings-providers">{t("providers")}</h3>
        <div className="provider-row">
          <div>
            <div className="name">Supabase</div>
            <div className="model">
              {supabaseStatusDetail
                || (supabaseStatus === "checking"
                  ? "Checking project connectivity..."
                  : "Project URL and publishable key are not configured")}
            </div>
          </div>
          <span className={`badge ${supabaseStatus === "connected" ? "ok" : supabaseStatus === "checking" ? "warn" : ""}`}>
            {supabaseStatus === "connected"
              ? "Connected"
              : supabaseStatus === "checking"
                ? "Checking"
                : supabaseStatus === "not_configured"
                  ? "Not configured"
                  : "Error"}
          </span>
          {supabaseConfigured ? (
            <a
              className="btn small"
              href="https://supabase.com/dashboard/project/opvmqqcxgrmjuovluyfd"
              target="_blank"
              rel="noopener noreferrer"
            >
              Open Supabase
            </a>
          ) : null}
        </div>
        <div className="provider-list">
          {Object.entries(providers).map(([name, info]) => (
            <div key={name} className="provider-row">
              <div>
                <div className="name">
                  <ProviderLogo id={name} className="provider-logo" />
                  {name}
                </div>
                <div className="model">{info.model}</div>
              </div>
              {(() => {
                const hasKey = providerKeys.has(name);
                const usable = !info.disabled && (info.usable || hasKey);
                const localOnly = info.local_only || name === "ollama" || name === "lmstudio";
                return (
                  <span className={`badge ${usable ? "ok" : info.disabled ? "warn" : ""}`}>
                    {localOnly && usable
                      ? t("localOnly")
                      : usable
                      ? t("configured")
                      : info.disabled
                        ? t("disabled")
                        : t("notConfigured")}
                  </span>
                );
              })()}

              {/* Ollama and LM Studio are local runtimes, not account connections. */}
              {info.keyless && KEYLESS_PROVIDERS.has(name) && name === "jan" ? (
                <button className="btn small" onClick={() => openDashboard(name)}>
                  {t("openDashboard")}
                </button>
              ) : null}

              {name === "ollama" ? (
                <button
                  className={`btn small ${ollamaConnected ? "danger" : "primary"}`}
                  onClick={() => void toggleOllama(!ollamaConnected)}
                >
                  {ollamaConnected
                    ? t("disconnectProvider")
                    : t("connectProvider")}
                </button>
              ) : null}

              {/* User has stored a per-user key: allow removal */}
              {providerKeys.has(name) ? (
                <button className="btn small danger" onClick={() => removeProviderKey(name)}>
                  {t("disconnectProvider")}
                </button>
              ) : null}

              {/* Cloud providers can use a Jalora key or the user's own key. */}
              {KEY_REQUIRED_PROVIDERS.has(name) && !info.local_only ? (
                <button
                  className="btn small primary"
                  onClick={() => openProviderKeyDialog(name)}
                >
                  {providerKeys.has(name) || info.jalora_key_configured || info.configured
                    ? t("manageProviderKey")
                    : t("connectProvider")}
                </button>
              ) : null}

              {/* Disconnect only changes this account's routing preference. */}
              {!info.local_only && (info.configured || providerKeys.has(name)) ? (
                info.disabled ? (
                  <button className="btn small" onClick={() => toggleProvider(name, false)}>
                    {t("reconnectProvider")}
                  </button>
                ) : (
                  <button className="btn small danger" onClick={() => toggleProvider(name, true)}>
                    {t("disconnectProvider")}
                  </button>
                )
              ) : null}
            </div>
          ))}
        </div>

        {/* LM Studio local provider configuration */}
        <h3>{t("lmstudioConfig")}</h3>
        <div className="pref-field">
          <label>{t("lmstudioBaseUrl")}</label>
          <input
            type="text"
            value={settings?.lmstudio_base_url ?? "http://localhost:1234/v1"}
            onChange={(e) => patchSettings(
              { lmstudio_base_url: e.target.value },
              undefined,
            ).then(() => setLmstudioStatus("idle"))}
            placeholder="http://localhost:1234/v1"
          />
        </div>
        <div className="pref-field">
          <label>{t("lmstudioModel")}</label>
          <select
            value={settings?.lmstudio_model ?? ""}
            onChange={(e) => patchSettings(
              { lmstudio_model: e.target.value },
              undefined,
            )}
            disabled={lmstudioModels.length === 0 || lmstudioStatus !== "ok"}
          >
            {lmstudioModels.length > 0 ? (
              lmstudioModels.map((m) => (
                <option key={m.id} value={m.id}>{m.name || m.id}</option>
              ))
            ) : (
              <option value="" disabled>
                {settings?.lmstudio_model || "No models loaded"}
              </option>
            )}
          </select>
        </div>
        <div className="pref-field">
          <label>&nbsp;</label>
          <div className="row gap">
            <button
              className={`btn small ${lmstudioStatus === "ok" ? "primary" : ""}`}
              onClick={reloadLmstudioModels}
              disabled={lmstudioStatus === "loading"}
            >
              {lmstudioStatus === "loading"
                ? "..."
                : lmstudioStatus === "ok"
                  ? t("lmstudioConnected")
                  : t("lmstudioTestConn")}
            </button>
            {lmstudioStatus === "error" ? (
              <span className="status-error">{t("lmstudioNotRunning")}</span>
            ) : null}
            {PROVIDER_DASHBOARD_URLS.lmstudio ? (
              <button className="btn small" onClick={() => openDashboard("lmstudio")}>
                {t("openDashboard")}
              </button>
            ) : null}
          </div>
        </div>

        <h3 id="settings-autonomy">{t("autonomy")}</h3>
        <div className="field">
          <select
            id="autonomy-select"
            value={settings ? String(settings.autonomy) : ""}
            onChange={(e) => patchSettings({ autonomy: Number(e.target.value) }, t("autonomyUpdated"))}
          >
            <option value="0">{t("auto0")}</option>
            <option value="1">{t("auto1")}</option>
            <option value="2">{t("auto2")}</option>
            <option value="3">{t("auto3")}</option>
            <option value="4">{t("auto4")}</option>
          </select>
        </div>

        <h3>{t("toolPolicies")}</h3>
        <div id="policy-list" className="provider-list">
          {settings?.tools
            .filter((tool) => tool.permission >= 1 && tool.name !== "update_plan")
            .map((tool) => (
              <div key={tool.name} className="provider-row">
                <div>
                  <div className="name">{tool.name}</div>
                  <div className="model">{tool.description.slice(0, 90)}</div>
                </div>
                <select
                  data-tool={tool.name}
                  defaultValue={settings.tool_policies[tool.name] || ""}
                  onChange={savePolicies}
                >
                  <option value="">{t("polDefault")}</option>
                  <option value="automatic">{t("polAutomatic")}</option>
                  <option value="approval">{t("polApproval")}</option>
                  <option value="denied">{t("polDenied")}</option>
                </select>
              </div>
            ))}
        </div>

        <h3 id="settings-tools">{t("toolsTitle")}</h3>
        <div className="tool-list">
          {settings?.tools.map((tool) => (
            <span
              key={tool.name}
              className={`tool-pill ${tool.permission >= 3 ? "p3" : ""}`}
              title={tool.description}
            >
              {tool.name} · L{tool.permission}
            </span>
          ))}
        </div>

        <h3 id="settings-voice">{t("voiceTitle")}</h3>
        <div className="provider-list">
          <div className="provider-row">
            <div>
              <div className="name">{t("voiceEnable")}</div>
              <div className="model">{t("voiceHint")}</div>
            </div>
            <button
              className={`btn small ${settings?.voice.enabled ? "primary" : ""}`}
              onClick={() => setVoice({ enabled: !settings?.voice.enabled })}
            >
              {settings?.voice.enabled ? t("configured") : t("notConfigured")}
            </button>
          </div>
          <div className="provider-row">
            <div><div className="name">{t("voiceAutoSpeak")}</div></div>
            <button
              className={`btn small ${settings?.voice.auto_speak ? "primary" : ""}`}
              onClick={() => setVoice({ auto_speak: !settings?.voice.auto_speak })}
            >
              {settings?.voice.auto_speak ? t("configured") : t("notConfigured")}
            </button>
          </div>
          <div className="provider-row">
            <div><div className="name">{t("voiceContinuous")}</div></div>
            <button
              className={`btn small ${settings?.voice.continuous ? "primary" : ""}`}
              onClick={() => setVoice({ continuous: !settings?.voice.continuous })}
            >
              {settings?.voice.continuous ? t("configured") : t("notConfigured")}
            </button>
          </div>
          <div className="provider-row">
            <div><div className="name">{t("voicePick")}</div></div>
            <select
              value={settings?.voice.voice || ""}
              onChange={(e) => setVoice({ voice: e.target.value })}
            >
              <option value="">{t("voiceDefault")}</option>
              {voices.map((v) => (
                <option key={v.name} value={v.name}>{v.name}</option>
              ))}
            </select>
          </div>
        </div>

        <h3 id="settings-language">{t("language")}</h3>
        <div className="row gap">
          <button
            className={`btn small ${locale === "en" ? "primary" : ""}`}
            onClick={() => onLocale("en")}
          >
            English
          </button>
          <button
            className={`btn small ${locale === "sw" ? "primary" : ""}`}
            onClick={() => onLocale("sw")}
          >
            Kiswahili
          </button>
        </div>

        {/* Phase K (§27, §72): preference fields */}
        <h3 id="settings-preferences">{t("preferencesTitle")}</h3>
        <div className="pref-field">
          <label>{t("prefLength")}</label>
          <select
            value={settings ? settings.response_length : ""}
            onChange={(e) => patchSettings({ response_length: e.target.value }, "Preferences saved")}
          >
            <option value="balanced">{t("prefBalanced")}</option>
            <option value="concise">{t("prefConcise")}</option>
            <option value="detailed">{t("prefDetailed")}</option>
          </select>
        </div>
        <div className="pref-field">
          <label>{t("prefTone")}</label>
          <select
            value={settings ? settings.tone : ""}
            onChange={(e) => patchSettings({ tone: e.target.value }, "Preferences saved")}
          >
            <option value="professional">{t("prefProfessional")}</option>
            <option value="friendly">{t("prefFriendly")}</option>
            <option value="casual">{t("prefCasual")}</option>
            <option value="formal">{t("prefFormal")}</option>
          </select>
        </div>
        <div className="pref-field">
          <label>{t("prefTimezone")}</label>
          <input
            type="text"
            value={settings ? settings.timezone : ""}
            onChange={(e) => patchSettings({ timezone: e.target.value }, "Preferences saved")}
            placeholder="e.g. America/New_York"
          />
        </div>
        <div className="pref-field">
          <label>{t("prefProvider")}</label>
          <select
            value={settings ? settings.preferred_provider : ""}
            onChange={(e) => patchSettings({ preferred_provider: e.target.value }, "Preferences saved")}
          >
            <option value="auto">{t("prefAuto")}</option>
            <option value="openai">OpenAI</option>
            <option value="anthropic">Anthropic</option>
            <option value="groq">Groq</option>
            <option value="google">Google</option>
            <option value="deepseek">DeepSeek</option>
            <option value="mistral">Mistral</option>
            <option value="openrouter">OpenRouter</option>
            <option value="nvidia">NVIDIA NIM</option>
            <option value="lmstudio">LMStudio</option>
            <option value="jan">Jan.ai</option>
            <option value="cohere">Cohere</option>
            <option value="cerebras">Cerebras</option>
            <option value="perplexity">Perplexity</option>
            <option value="ollama" disabled={!ollamaConnected}>Ollama</option>
          </select>
        </div>
        <p className="muted small">{t("cloudFirstRoutingHint")}</p>
        <div className="pref-field">
          <label>{t("prefModel")}</label>
          <input
            type="text"
            value={settings?.model_name ?? ""}
            placeholder="e.g. openai/gpt-oss-120b"
            onChange={(e) => {
              const value = e.target.value;
              setSettings((current) => current
                ? { ...current, model_name: value || null }
                : current);
            }}
            onBlur={(e) => {
              void patchSettings({ model_name: e.target.value.trim() || null });
            }}
          />
        </div>
        <div className="pref-field">
          <label>
            <input
              type="checkbox"
              checked={Boolean(settings?.free_models_only)}
              onChange={(e) => patchSettings({ free_models_only: e.target.checked })}
            />
            {t("prefFreeOnly")}
          </label>
        </div>
        <div className="pref-field">
          <label>
            <input
              type="checkbox"
              checked={Boolean(settings?.manual_fallback)}
              onChange={(e) => patchSettings({ manual_fallback: e.target.checked })}
            />
            {t("prefManualFallback")}
          </label>
        </div>
        <div className="pref-field">
          <label>
            <input
              type="checkbox"
              checked={Boolean(settings?.local_model_only)}
              onChange={(e) => patchSettings({
                local_model_only: e.target.checked,
              }, "Preferences saved")}
            />
            {t("localModelOnly")}
          </label>
          <small>{t("localModelOnlyHelp")}</small>
          {settings?.local_model_only && !hasConfiguredLocalProvider && (
            <small role="alert">{t("localModelUnavailable")}</small>
          )}
        </div>
      {/* Appearance — theme toggle (spec §settings-audit) */}
        <h3 id="settings-appearance">{t("appearanceTitle")}</h3>
        <div className="provider-list">
          <div className="provider-row">
            <div>
              <div className="name">{t("appearanceTheme")}</div>
              <div className="model">{t("themeToggle")}</div>
            </div>
            <button
              className={`btn small ${theme === "dark" ? "primary" : ""}`}
              onClick={toggleTheme}
            >
              {theme === "dark" ? t("themeDark") : t("themeLight")}
            </button>
          </div>
        </div>

        {/* RAM & Resources — system health info from /api/health */}
        <h3>{t("ramResourcesTitle")}</h3>
        <div className="provider-list">
          {healthData ? (
            (() => {
              const ram = (healthData.ram_info as Record<string, unknown> | undefined) ?? {};
              const free = ram.free_gb as number | undefined;
              const total = ram.total_gb as number | undefined;
              return (
                <>
                  <div className="provider-row">
                    <div>
                      <div className="name">
                        {free !== undefined && total !== undefined
                          ? t("ramStatus").replace("{free}", String(free)).replace("{total}", String(total))
                          : t("ramIndicator")}
                      </div>
                      <div className="model">
                        {ram.low_ram ? t("ramWarning") : ""}
                      </div>
                    </div>
                    <span className={`badge ${ram.low_ram ? "warn" : "ok"}`}>
                      {ram.low_ram ? "low" : "ok"}
                    </span>
                  </div>
                  {ram.tier !== undefined ? (
                    <div className="provider-row">
                      <div>
                        <div className="name">{t("ramTier").replace("{tier}", String(ram.tier))}</div>
                        <div className="model">{t("ramThresholdHint")}</div>
                      </div>
                    </div>
                  ) : null}
                </>
              );
            })()
          ) : (
            <div className="provider-row">
              <div><div className="name">{t("ramIndicator")}</div></div>
            </div>
          )}
        </div>

        {/* Notifications — spec §settings-audit */}
        <h3 id="settings-notifications">{t("notificationsSettings")}</h3>
        <div className="pref-field">
          <label>{t("notifDesktop")}</label>
          <select
            value={settings?.notifications_enabled ? "on" : "off"}
            onChange={(e) => patchSettings({ notifications_enabled: e.target.value === "on" }, "Preferences saved")}
          >
            <option value="on">{t("enabled")}</option>
            <option value="off">{t("disabled")}</option>
          </select>
        </div>
        <div className="pref-field">
          <label>{t("notifSound")}</label>
          <select
            value={settings?.notification_sound ? "on" : "off"}
            onChange={(e) => patchSettings({ notification_sound: e.target.value === "on" }, "Preferences saved")}
          >
            <option value="on">{t("enabled")}</option>
            <option value="off">{t("disabled")}</option>
          </select>
        </div>
        <div className="pref-field">
          <label>{t("notifSchedule")}</label>
          <select
            value={settings?.schedule_alerts ? "on" : "off"}
            onChange={(e) => patchSettings({ schedule_alerts: e.target.value === "on" }, "Preferences saved")}
          >
            <option value="on">{t("enabled")}</option>
            <option value="off">{t("disabled")}</option>
          </select>
        </div>
        <div className="pref-field">
          <label>{t("notifApproval")}</label>
          <select
            value={settings?.approval_alerts ? "on" : "off"}
            onChange={(e) => patchSettings({ approval_alerts: e.target.value === "on" }, "Preferences saved")}
          >
            <option value="on">{t("enabled")}</option>
            <option value="off">{t("disabled")}</option>
          </select>
        </div>

        {/* Privacy — spec §settings-audit */}
        <h3 id="settings-privacy">{t("privacyTitle")}</h3>
        <div className="provider-list">
          <div className="provider-row">
            <div>
              <div className="name">Two-factor authentication</div>
              <div className="model">{mfaEnabled ? "Enabled" : "Disabled"}</div>
              {mfaProvisionUri && (
                <div className="model" style={{ maxWidth: 420, wordBreak: "break-all" }}>
                  Add this setup URI to an authenticator app: {mfaProvisionUri}
                </div>
              )}
            </div>
            {mfaEnabled ? (
              <button className="btn small danger" onClick={disableMfa}>Disable</button>
            ) : mfaProvisionUri ? (
              <div style={{ display: "flex", gap: 8 }}>
                <input
                  type="text"
                  inputMode="numeric"
                  maxLength={6}
                  placeholder="6-digit code"
                  value={mfaCode}
                  onChange={(event) => setMfaCode(event.target.value)}
                />
                <button className="btn small" onClick={verifyMfa}>Verify</button>
              </div>
            ) : (
              <button className="btn small" onClick={setupMfa}>Set up</button>
            )}
          </div>
          <div className="provider-row">
            <div>
              <div className="name">{t("privacyDataExport")}</div>
              <div className="model">{t("privacyKeyStorage")}</div>
            </div>
            <button
              className="btn small"
              onClick={async () => {
                try {
                  await exportAccountData();
                  onToast(t("exportData"));
                } catch (err) {
                  onToast((err as Error).message || t("somethingWrong"), true);
                }
              }}
            >
              {t("exportData")}
            </button>
          </div>
          <div className="provider-row">
            <div>
              <div className="name">{t("prefMemory")}</div>
              <div className="model">{t("prefMemoryPersist")}</div>
            </div>
            <button
              className="btn small"
              onClick={async () => {
                if (!window.confirm(t("clearAction"))) return;
                try {
                  await api<{ success: boolean; deleted: number }>("/api/memory", { method: "DELETE" });
                  onToast(t("clearAction"));
                } catch (err) {
                  onToast((err as Error).message || t("somethingWrong"), true);
                }
              }}
            >
              {t("clearAction")}
            </button>
          </div>
          <div className="provider-row">
            <div>
              <div className="name">{t("privacyDelete")}</div>
              <div className="model">{t("privacyKeyStorage")}</div>
            </div>
            <button
              className="btn small danger"
              onClick={async () => {
                if (!window.confirm(t("privacyDelete"))) return;
                const password = window.prompt(t("privacyDelete"));
                if (!password) return;
                try {
                  await deleteAccount(password);
                  window.location.reload();
                } catch (err) {
                  onToast((err as Error).message || t("somethingWrong"), true);
                }
              }}
            >
              {t("privacyDelete")}
            </button>
          </div>
        </div>
      </div>
        </div>
      </div>

      {/* Select the provider-key source, or enter a personal key. */}
      {connectProvider && (
        <div className="modal-backdrop" onClick={() => setConnectProvider(null)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <h3>{t("connectToProvider").replace("{provider}", connectProvider)}</h3>
            {connectMode === "choose" ? (
              <>
                <p>{t("chooseProviderKeySource")}</p>
                <div className="row gap">
                  {hasJaloraProviderKey(connectProvider) ? (
                    <button
                      className="btn primary"
                      onClick={() => useJaloraProviderKey(connectProvider)}
                    >
                      {t("useJaloraKey")}
                    </button>
                  ) : null}
                  {providerKeys.has(connectProvider) ? (
                    <button className="btn primary" onClick={() => useSavedPersonalKey(connectProvider)}>
                      {t("useSavedPersonalKey")}
                    </button>
                  ) : null}
                  <button className="btn" onClick={() => setConnectMode("personal")}>
                    {providerKeys.has(connectProvider) ? t("replacePersonalKey") : t("usePersonalKey")}
                  </button>
                  <button className="btn" onClick={() => setConnectProvider(null)}>
                    {t("cancel")}
                  </button>
                </div>
              </>
            ) : (
              <>
                <p>{t("apiKeyRequired")}</p>
                {PROVIDER_DASHBOARD_URLS[connectProvider] ? (
                  <p>
                    <a
                      href={PROVIDER_DASHBOARD_URLS[connectProvider]}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      {t("getApiKey")}
                    </a>
                  </p>
                ) : null}
                <input
                  type="password"
                  value={apiKeyInput}
                  onChange={(e) => setApiKeyInput(e.target.value)}
                  placeholder={t("apiKeyPlaceholder")}
                  className="api-key-input"
                />
                <p className="hint">{t("keyStored")}</p>
                <div className="row gap">
                  {hasJaloraProviderKey(connectProvider) ? (
                    <button className="btn" onClick={() => setConnectMode("choose")}>
                      {t("back")}
                    </button>
                  ) : null}
                  <button className="btn" onClick={() => setConnectProvider(null)}>
                    {t("cancel")}
                  </button>
                  <button
                    className="btn primary"
                    onClick={() => connectProviderKey(connectProvider)}
                  >
                    {t("save")}
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </>
  );
}
