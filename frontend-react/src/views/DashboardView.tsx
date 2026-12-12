import { useEffect, useState } from "react";
import { api, healthApi, listIdeaProjects } from "../lib/api";
import { ProviderLogo } from "../components/ProviderLogos";
import { JaloraScrollExperience } from "../components/JaloraScrollExperience";
import type {
  HealthResponse, IdeaProject, OllamaMemorySnapshot, Task, ActivityEntry,
  ProviderStatus, OllamaRouteEvent, CalendarEventT,
} from "../lib/types";

interface Props {
  t: (k: string) => string;
  ramRoute: OllamaRouteEvent | null;
  onCreateProject: () => void;
  onStartTask: (prompt: string) => void;
  onOpenProject: (projectId: string) => void;
}

type DashboardData<T> =
  | { status: "loading" }
  | { status: "ready"; value: T }
  | { status: "error" };

const PROJECT_STATUS_KEY: Record<IdeaProject["status"], string> = {
  idea: "ideaStatusIdea",
  planning: "ideaStatusPlanning",
  in_progress: "ideaStatusInProgress",
  blocked: "ideaStatusBlocked",
  completed: "ideaStatusCompleted",
  on_hold: "ideaStatusOnHold",
};

export function DashboardView({
  t, ramRoute, onCreateProject, onStartTask, onOpenProject,
}: Props) {
  const [health, setHealth] = useState<DashboardData<HealthResponse>>({ status: "loading" });
  const [ollama, setOllama] = useState<DashboardData<OllamaMemorySnapshot>>({ status: "loading" });
  const [tasks, setTasks] = useState<DashboardData<Task[]>>({ status: "loading" });
  const [activity, setActivity] = useState<DashboardData<ActivityEntry[]>>({ status: "loading" });
  const [providers, setProviders] = useState<DashboardData<Record<string, ProviderStatus>>>({
    status: "loading",
  });
  const [todayEvents, setTodayEvents] = useState<DashboardData<CalendarEventT[]>>({
    status: "loading",
  });
  const [projects, setProjects] = useState<DashboardData<IdeaProject[]>>({ status: "loading" });
  const [quickPrompt, setQuickPrompt] = useState("");

  useEffect(() => {
    let cancelled = false;
    const loadData = <T,>(
      request: Promise<T>,
      setData: (data: DashboardData<T>) => void,
      source: string,
    ) => {
      void request.then(
        (value) => {
          if (!cancelled) setData({ status: "ready", value });
        },
        (error: unknown) => {
          if (cancelled) return;
          console.error(`Dashboard ${source} request failed`, error);
          setData({ status: "error" });
        },
      );
    };
    const load = () => {
      loadData(healthApi<HealthResponse>(), setHealth, "health");
      loadData(api<OllamaMemorySnapshot>("/api/ollama/memory"), setOllama, "memory");
      loadData(api<Task[]>("/api/tasks?status=running"), setTasks, "tasks");
      loadData(api<ActivityEntry[]>("/api/activity?limit=20"), setActivity, "activity");
      loadData(
        api<{ providers: Record<string, ProviderStatus> }>("/api/providers")
          .then((result) => result.providers || {}),
        setProviders,
        "providers",
      );
      loadData(
        api<{ events: CalendarEventT[] }>("/api/calendar/today")
          .then((result) => result.events || []),
        setTodayEvents,
        "calendar",
      );
      loadData(listIdeaProjects(), setProjects, "projects");
    };
    load();
    const id = setInterval(load, 30000);
    return () => { cancelled = true; clearInterval(id); };
  }, []);

  const submitQuickPrompt = (event: React.FormEvent) => {
    event.preventDefault();
    const prompt = quickPrompt.trim();
    if (!prompt) return;
    onStartTask(prompt);
    setQuickPrompt("");
  };

  const ramModel = ramRoute ? { model: ramRoute.model, tier: ramRoute.tier } : null;
  const activeTasks = tasks.status === "ready"
    ? tasks.value.filter((tk) => tk.status === "running" || tk.status === "queued")
    : [];
  const projectRows = projects.status === "ready" ? projects.value : [];
  const activityRows = activity.status === "ready" ? activity.value : [];
  const eventRows = todayEvents.status === "ready" ? todayEvents.value : [];
  const providerRows = providers.status === "ready" ? providers.value : {};
  const ollamaFreeGb = ollama.status === "ready"
    && ollama.value.enabled
    && typeof ollama.value.free_gb === "number"
    && Number.isFinite(ollama.value.free_gb)
    ? ollama.value.free_gb
    : null;
  const dataReady = [health, ollama, tasks, activity, providers, todayEvents, projects]
    .every((data) => data.status !== "loading");

  const providerLogoMap: Record<string, string> = {
    openai: "openai", anthropic: "anthropic", google: "google",
    groq: "groq", deepseek: "deepseek", mistral: "mistral",
    openrouter: "openrouter", ollama: "ollama",
    lmstudio: "lmstudio", jan: "jan",
    cohere: "cohere", cerebras: "cerebras", perplexity: "perplexity",
    nvidia: "nvidia",
  };

  return (
    <div className="dashboard" data-data-ready={dataReady ? "true" : "false"}>
      <div className="dashboard-scroll">
        <section className="dashboard-command">
          <div className="dashboard-command-copy">
            <span className="eyebrow">{t("dashboardEyebrow")}</span>
            <h1>{t("dashboardWelcome")}</h1>
            <p>{t("dashboardWelcomeDescription")}</p>
          </div>
          <form className="dashboard-prompt" onSubmit={submitQuickPrompt}>
            <label htmlFor="dashboard-prompt-input">{t("dashboardPromptLabel")}</label>
            <textarea
              id="dashboard-prompt-input"
              rows={2}
              value={quickPrompt}
              onChange={(event) => setQuickPrompt(event.target.value)}
              placeholder={t("dashboardPromptPlaceholder")}
            />
            <div className="dashboard-prompt-actions">
              <span>{t("dashboardPromptHint")}</span>
              <button type="submit" className="btn primary" disabled={!quickPrompt.trim()}>
                {t("dashboardAskJalora")}
              </button>
            </div>
          </form>
          <div className="dashboard-quick-links" aria-label={t("dashboardQuickActions")}>
            <button type="button" onClick={onCreateProject}>{t("dashboardStartProject")}</button>
            <button type="button" onClick={() => onStartTask(t("dashboardResearchPrompt"))}>
              {t("dashboardResearch")}
            </button>
            <button type="button" onClick={() => onStartTask(t("dashboardCreatePrompt"))}>
              {t("dashboardCreate")}
            </button>
          </div>
        </section>

        <section className="dashboard-metrics" aria-label={t("dashboardSnapshot")}>
          <article className="dashboard-metric metric-projects">
            <span className="dashboard-metric-icon" aria-hidden="true">◇</span>
            <div><span>{t("dashboardActiveProjects")}</span><strong>{projects.status === "ready" ? projectRows.filter((project) => !project.archived && project.status !== "completed").length : "—"}</strong></div>
          </article>
          <article className="dashboard-metric metric-tasks">
            <span className="dashboard-metric-icon" aria-hidden="true">✓</span>
            <div><span>{t("dashboardActiveTasks")}</span><strong>{tasks.status === "ready" ? activeTasks.length : "—"}</strong></div>
          </article>
          <article className="dashboard-metric metric-activity">
            <span className="dashboard-metric-icon" aria-hidden="true">✦</span>
            <div><span>{t("dashboardRecentActivity")}</span><strong>{activity.status === "ready" ? activityRows.length : "—"}</strong></div>
          </article>
          <article className="dashboard-metric metric-agenda">
            <span className="dashboard-metric-icon" aria-hidden="true">◷</span>
            <div><span>{t("dashboardToday")}</span><strong>{todayEvents.status === "ready" ? eventRows.length : "—"}</strong></div>
          </article>
        </section>

        <div className="dashboard-grid dashboard-columns">
          <div className="left-column">
            <section className="dashboard-card dashboard-projects-card">
              <div className="dc-title">
                <span>{t("dashboardProjects")}</span>
                <button type="button" className="dashboard-inline-action" onClick={onCreateProject}>
                  {t("dashboardStartProject")}
                </button>
              </div>
              <div className="dc-content">
                {projects.status === "loading" ? (
                  <div className="dc-label">{t("refresh")}…</div>
                ) : projects.status === "error" ? (
                  <div className="dc-label">{t("dashboardUnavailable")}</div>
                ) : projectRows.filter((project) => !project.archived).length === 0 ? (
                  <div className="dashboard-empty-projects">
                    <span>{t("dashboardNoProjects")}</span>
                    <button type="button" className="btn small" onClick={onCreateProject}>
                      {t("dashboardCreateProject")}
                    </button>
                  </div>
                ) : (
                  projectRows.filter((project) => !project.archived).slice(0, 4).map((project) => (
                    <button
                      type="button"
                      className="dashboard-project-row"
                      key={project.id}
                      onClick={() => onOpenProject(project.id)}
                    >
                      <span className="dashboard-project-mark" aria-hidden="true">◇</span>
                      <span className="dashboard-project-copy">
                        <strong>{project.title}</strong>
                        <small>{project.current_milestone || project.brief || t("ideaNoBrief")}</small>
                      </span>
                      <span className={`dashboard-project-status status-${project.status}`}>
                        {t(PROJECT_STATUS_KEY[project.status])}
                      </span>
                    </button>
                  ))
                )}
              </div>
            </section>
          </div>

          <div className="right-column dashboard-center-column">
            <div className="dashboard-card">
              <div className="dc-title">{t("dashboardTasks")}</div>
              <div className="dc-content">
                {tasks.status === "loading" ? (
                  <div className="dc-label">{t("refresh")}…</div>
                ) : tasks.status === "error" ? (
                  <div className="dc-label">{t("dashboardUnavailable")}</div>
                ) : activeTasks.length === 0 ? (
                  <div className="dc-label">{t("dashboardNoActiveTasks")}</div>
                ) : activeTasks.slice(0, 4).map((tk) => (
                  <div className="rs-provider-row" key={tk.id}>
                    <span className="rs-provider-name">{tk.goal || `#${tk.id.slice(0, 6)}`}</span>
                    <span className="rs-provider-status" style={{
                      color: tk.status === "running" ? "var(--accent)" : "var(--warn)",
                    }}>{tk.status}</span>
                  </div>
                ))}
              </div>
            </div>

            <div className="dashboard-card">
              <div className="dc-title">{t("dashboardToday")}</div>
              <div className="dc-content">
                {todayEvents.status === "loading" ? (
                  <div className="dc-label">{t("refresh")}…</div>
                ) : todayEvents.status === "error" ? (
                  <div className="dc-label">{t("dashboardUnavailable")}</div>
                ) : eventRows.length === 0 ? (
                  <div className="dc-label">{t("dashboardNoEvents")}</div>
                ) : eventRows.slice(0, 4).map((ev) => (
                  <div className="rs-provider-row" key={ev.id}>
                    <span className="rs-provider-name">
                      <ProviderLogo id="calendar" className="dc-logo" />
                      {ev.title || "Untitled event"}
                    </span>
                    <span className="rs-provider-status" style={{ color: "var(--accent)" }}>
                      {ev.start
                        ? new Date(ev.start).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
                        : "—"}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="right-column dashboard-activity-column">
            <div className="dashboard-card dashboard-activity-card">
              <div className="dc-title">{t("dashboardActivity")}</div>
              <div className="dc-content">
                {activity.status === "loading" ? (
                  <div className="dc-label">{t("refresh")}…</div>
                ) : activity.status === "error" ? (
                  <div className="dc-label">{t("dashboardUnavailable")}</div>
                ) : activityRows.length === 0 ? (
                  <div className="dc-label">{t("dashboardEmpty")}</div>
                ) : activityRows.slice(0, 7).map((entry) => (
                  <div className="dashboard-activity-row" key={entry.id || entry.created_at}>
                    <span className={`act-icon ${entry.success === false ? "failed" : ""}`}>
                      {entry.success === false ? "!" : "✓"}
                    </span>
                    <span className="dashboard-activity-copy">
                      <strong>{entry.result_summary || entry.tool || t("jalora")}</strong>
                      <small>{new Date(entry.created_at).toLocaleString()}</small>
                    </span>
                  </div>
                ))}
              </div>
            </div>

            <div className="dashboard-card">
              <div className="dc-title">{t("dashboardSystem")}</div>
              <div className="dc-content">
                <div className="dc-value">
                  <span className={`rs-status-dot ${health.status === "ready" && health.value.status === "ok" ? "ok" : "warn"}`}></span>
                  {health.status === "loading"
                    ? `${t("refresh")}…`
                    : health.status === "error"
                      ? t("dashboardUnavailable")
                      : health.value.status === "ok" ? t("dashboardHealthy") : health.value.status}
                </div>
                <div className="dc-label" style={{ marginTop: 6 }}>
                  {health.status === "ready"
                    ? health.value.database === "ok" ? t("dashboardDbOk") : t("dashboardDbError")
                    : health.status === "loading" ? `${t("refresh")}…` : t("dashboardUnavailable")}
                </div>
                {ollama.status === "ready" && (
                  <div className="dc-label" style={{ marginTop: 6 }}>
                    {ollamaFreeGb !== null
                      ? t("ramIndicator").replace("{free}", ollamaFreeGb.toFixed(2))
                      : ollama.status === "ready" && !ollama.value.enabled
                        ? t("localModelMemoryDisabled")
                        : t("dashboardUnavailable")}
                    {ollamaFreeGb !== null && ramModel
                      && ` · ${t("ramTier").replace("{tier}", ramModel.tier)}`}
                  </div>
                )}
                {ollama.status === "error" && (
                  <div className="dc-label" style={{ marginTop: 6 }}>{t("dashboardUnavailable")}</div>
                )}
              </div>
            </div>

            <div className="dashboard-card">
              <div className="dc-title">{t("dashboardProviders")}</div>
              <div className="dc-content">
                {providers.status === "loading" ? (
                  <div className="dc-label">{t("refresh")}…</div>
                ) : providers.status === "error" ? (
                  <div className="dc-label">{t("dashboardUnavailable")}</div>
                ) : Object.entries(providerRows).slice(0, 5).map(([name, provider]) => (
                  <div className="rs-provider-row" key={name}>
                    <span className="rs-provider-name">
                      <ProviderLogo id={providerLogoMap[name] ?? name} className="dc-logo" />
                      {name}
                    </span>
                    <span className="rs-provider-status" style={{
                      color: provider.disabled ? "var(--warn)" : provider.usable ? "var(--ok)" : "var(--text-dim)",
                    }}>
                      {provider.disabled ? "disabled" : provider.usable ? "ready" : "not configured"}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
        <JaloraScrollExperience t={t} onCreateProject={onCreateProject} />
      </div>
    </div>
  );
}
