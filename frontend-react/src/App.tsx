import { lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";
import {
  api, ApiError, getToken, logoutSession, restoreSession, setToken, setUnauthorizedHandler,
} from "./lib/api";
import { translator, readStoredLocale, type Locale } from "./lib/i18n";
import type {
  AppSettings, Conversation, Task, User, ViewName, ThemeName, OllamaRouteEvent,
} from "./lib/types";
const ChatView = lazy(() => import("./views/ChatView").then((module) => ({ default: module.ChatView })));
const DashboardView = lazy(() => import("./views/DashboardView").then((module) => ({ default: module.DashboardView })));
const DiscoverView = lazy(() => import("./views/DiscoverView").then((module) => ({ default: module.DiscoverView })));
const TasksView = lazy(() => import("./views/TasksView").then((module) => ({ default: module.TasksView })));
const MemoryView = lazy(() => import("./views/MemoryView").then((module) => ({ default: module.MemoryView })));
const DocumentsView = lazy(() => import("./views/DocumentsView").then((module) => ({ default: module.DocumentsView })));
const SettingsView = lazy(() => import("./views/SettingsView").then((module) => ({ default: module.SettingsView })));
const WorkspaceView = lazy(() => import("./views/WorkspaceView").then((module) => ({ default: module.WorkspaceView })));
const IntegrationsView = lazy(() => import("./views/IntegrationsView").then((module) => ({ default: module.IntegrationsView })));
const RecentsView = lazy(() => import("./views/RecentsView").then((module) => ({ default: module.RecentsView })));
const SchedulesView = lazy(() => import("./views/SchedulesView").then((module) => ({ default: module.SchedulesView })));
const CalendarView = lazy(() => import("./views/CalendarView").then((module) => ({ default: module.CalendarView })));
const CreativeStudioView = lazy(() => import("./views/CreativeStudioView").then((module) => ({ default: module.CreativeStudioView })));
const PeopleView = lazy(() => import("./views/PeopleView").then((module) => ({ default: module.PeopleView })));
const RealEstateView = lazy(() => import("./views/RealEstateView").then((module) => ({ default: module.RealEstateView })));
const OrganizationsView = lazy(() => import("./views/OrganizationsView").then((module) => ({ default: module.OrganizationsView })));
const BillingView = lazy(() => import("./views/BillingView").then((module) => ({ default: module.BillingView })));
const DevicesView = lazy(() => import("./views/DevicesView").then((module) => ({ default: module.DevicesView })));
const IdeaProjectsView = lazy(() => import("./views/IdeaProjectsView").then((module) => ({ default: module.IdeaProjectsView })));

const VIEW_PREFETCHERS: Partial<Record<ViewName, () => Promise<unknown>>> = {
  dashboard: () => import("./views/DashboardView"),
  discover: () => import("./views/DiscoverView"),
  tasks: () => import("./views/TasksView"),
  memory: () => import("./views/MemoryView"),
  documents: () => import("./views/DocumentsView"),
  settings: () => import("./views/SettingsView"),
  workspace: () => import("./views/WorkspaceView"),
  integrations: () => import("./views/IntegrationsView"),
  schedules: () => import("./views/SchedulesView"),
  calendar: () => import("./views/CalendarView"),
  creative: () => import("./views/CreativeStudioView"),
  people: () => import("./views/PeopleView"),
  realEstate: () => import("./views/RealEstateView"),
  organizations: () => import("./views/OrganizationsView"),
  billing: () => import("./views/BillingView"),
  devices: () => import("./views/DevicesView"),
  ideaProjects: () => import("./views/IdeaProjectsView"),
  chat: () => import("./views/ChatView"),
  recents: () => import("./views/RecentsView"),
  history: () => import("./views/RecentsView"),
};
import { NotificationBell } from "./components/NotificationBell";
import { RightSidebar } from "./components/RightSidebar";
import { navIcons } from "./components/SidebarIcons";
import { RemoteDeviceCompanion } from "./components/RemoteDeviceCompanion";
import {
  hasBackHandler,
  runBackHandler,
  subscribeBackNavigation,
} from "./lib/backNavigation";

type NavIconKey = keyof typeof navIcons;
type AppNavigationSnapshot = {
  view: ViewName;
  active: { id: string; title: string } | null;
  taskFocusId: string | null;
  activeIdeaProjectId: string | null;
  ideaProjectFocusId: string | null;
};

const NAV: { view: ViewName; icon: NavIconKey; key: string }[] = [
  { view: "chat", icon: "chat", key: "chatNav" },
  { view: "dashboard", icon: "dashboard", key: "dashboardTitle" },
  { view: "discover", icon: "discover", key: "discoverNav" },
  { view: "tasks", icon: "tasks", key: "tasks" },
  { view: "schedules", icon: "schedules", key: "schedulesNav" },
  { view: "calendar", icon: "calendar", key: "calendarNav" },
  { view: "memory", icon: "memory", key: "notesMemory" },
  { view: "workspace", icon: "workspace", key: "workspaceNav" },
  { view: "ideaProjects", icon: "ideaProjects", key: "ideaProjectsNav" },
  { view: "documents", icon: "documents", key: "filesNav" },
  { view: "integrations", icon: "integrations", key: "integrations" },
  { view: "devices", icon: "devices", key: "devicesAccess" },
  { view: "people", icon: "people", key: "peopleTitle" },
  { view: "realEstate", icon: "realEstate", key: "realEstateTitle" },
  { view: "organizations", icon: "organizations", key: "organizationsTitle" },
  { view: "billing", icon: "billing", key: "billingTitle" },
  { view: "settings", icon: "settings", key: "settings" },
  { view: "history", icon: "history", key: "historyNav" },
  { view: "creative", icon: "creative", key: "creativeStudio" },
];

const SIDEBAR_VIEWS = new Set<ViewName>(["chat", "dashboard"]);

export default function App() {
  const [locale, setLocale] = useState<Locale>(readStoredLocale);
  const localeChangeVersion = useRef(0);
  const t = translator(locale);
  const [user, setUser] = useState<User | null>(null);
  const [booted, setBooted] = useState(false);
  const [authRestoreError, setAuthRestoreError] = useState("");
  const [view, setView] = useState<ViewName>("chat");
  const [taskFocusId, setTaskFocusId] = useState<string | null>(null);
  const [taskFocusKey, setTaskFocusKey] = useState(0);
  const [canGoBack, setCanGoBack] = useState(false);
  const navigationHistory = useRef<AppNavigationSnapshot[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [convError, setConvError] = useState(false);
  const [navOpen, setNavOpen] = useState(false);
  const [isMobileNav, setIsMobileNav] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(
    () => localStorage.getItem("jalora_sidebar_collapsed") === "true",
  );
  const [globalSearchQuery, setGlobalSearchQuery] = useState("");
  const [globalSearchOpen, setGlobalSearchOpen] = useState(false);
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const primaryNavRef = useRef<HTMLElement>(null);
  const previousNavOpen = useRef(false);
  const [rightSidebarOpen, setRightSidebarOpen] = useState(
    () => !window.matchMedia("(max-width: 1000px)").matches,
  );
  const [theme, setTheme] = useState<ThemeName>(
    (localStorage.getItem("jalora_theme") as ThemeName) || "dark"
  );
  const [ramRoute, setRamRoute] = useState<OllamaRouteEvent | null>(null);
  const [active, setActive] = useState<{ id: string; title: string } | null>(null);
  const [chatReset, setChatReset] = useState(0);
  /* chatKey only bumps on explicit user actions (sidebar click, new chat,
     start-coding). It must NOT change when a conversation is auto-created
     mid-stream — that previously caused ChatView to remount mid-request and
     silently drop the first reply (the "first message doesn't respond but
     the second does" bug). */
  const [chatKey, setChatKey] = useState(0);
  const [initialPrompt, setInitialPrompt] = useState<string | null>(null);
  const [initialChatMode, setInitialChatMode] = useState<"chat" | "agent">("chat");
  const [activeIdeaProjectId, setActiveIdeaProjectId] = useState<string | null>(null);
  const [ideaProjectFocusId, setIdeaProjectFocusId] = useState<string | null>(null);
  const [createIdeaProjectRequested, setCreateIdeaProjectRequested] = useState(false);
  const consumeIdeaProjectFocus = useCallback(
    () => setIdeaProjectFocusId(null),
    [],
  );
  const consumeCreateIdeaProjectRequest = useCallback(
    () => setCreateIdeaProjectRequested(false),
    [],
  );
  const [toastMsg, setToastMsg] = useState<{ text: string; error: boolean } | null>(null);
  const toastTimer = useRef<number | null>(null);
  const [backendDown, setBackendDown] = useState(false);

  const navigate = useCallback((next: Partial<AppNavigationSnapshot>) => {
    const current: AppNavigationSnapshot = {
      view,
      active,
      taskFocusId,
      activeIdeaProjectId,
      ideaProjectFocusId,
    };
    const target = { ...current, ...next };
    const changed = target.view !== current.view
      || target.active?.id !== current.active?.id
      || target.active?.title !== current.active?.title
      || target.taskFocusId !== current.taskFocusId
      || target.activeIdeaProjectId !== current.activeIdeaProjectId
      || target.ideaProjectFocusId !== current.ideaProjectFocusId;
    if (!changed) return;

    navigationHistory.current.push(current);
    setCanGoBack(true);
    setView(target.view);
    setActive(target.active);
    setTaskFocusId(target.taskFocusId);
    setActiveIdeaProjectId(target.activeIdeaProjectId);
    setIdeaProjectFocusId(target.ideaProjectFocusId);
    if (target.view === "tasks") setTaskFocusKey((key) => key + 1);
  }, [active, activeIdeaProjectId, ideaProjectFocusId, taskFocusId, view]);

  const goBack = useCallback(() => {
    if (runBackHandler()) return;
    const previous = navigationHistory.current.pop();
    if (!previous) {
      setCanGoBack(hasBackHandler());
      return;
    }
    setCanGoBack(
      navigationHistory.current.length > 0 || hasBackHandler(),
    );
    setView(previous.view);
    setActive(previous.active);
    setTaskFocusId(previous.taskFocusId);
    setActiveIdeaProjectId(previous.activeIdeaProjectId);
    setIdeaProjectFocusId(previous.ideaProjectFocusId);
    if (previous.view === "tasks") setTaskFocusKey((key) => key + 1);
    setNavOpen(false);
  }, []);

  useEffect(() => {
    const syncBackAvailability = () => {
      setCanGoBack(
        navigationHistory.current.length > 0 || hasBackHandler(),
      );
    };
    const unsubscribe = subscribeBackNavigation(syncBackAvailability);
    syncBackAvailability();
    return unsubscribe;
  }, []);

  const toast = useCallback((text: string, error = false) => {
    setToastMsg({ text, error });
    if (toastTimer.current) window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToastMsg(null), 3800);
  }, []);

  const clearSessionState = useCallback(() => {
    navigationHistory.current = [];
    setCanGoBack(false);
    setUser(null);
    setConversations([]);
    setActive(null);
    setView("chat");
    setTaskFocusId(null);
    setActiveIdeaProjectId(null);
    setIdeaProjectFocusId(null);
    setNavOpen(false);
  }, []);

  const logout = useCallback(async () => {
    try {
      await logoutSession();
      clearSessionState();
    } catch (err) {
      toast(`Could not log out: ${(err as Error).message}`, true);
    }
  }, [clearSessionState, toast]);

  useEffect(() => {
    setUnauthorizedHandler(clearSessionState);
    return () => setUnauthorizedHandler(() => {});
  }, [clearSessionState]);

  useEffect(() => {
    const handleStorage = (event: StorageEvent) => {
      if (event.key === "jalora_token" && !event.newValue) clearSessionState();
    };
    window.addEventListener("storage", handleStorage);
    return () => window.removeEventListener("storage", handleStorage);
  }, [clearSessionState]);

  useEffect(() => {
    const media = window.matchMedia("(max-width: 820px)");
    const updateMobileNav = () => {
      setIsMobileNav(media.matches);
      setNavOpen(false);
    };
    updateMobileNav();
    media.addEventListener("change", updateMobileNav);
    return () => media.removeEventListener("change", updateMobileNav);
  }, []);

  useEffect(() => {
    const media = window.matchMedia("(max-width: 1000px)");
    const updateContextSidebar = () => setRightSidebarOpen(!media.matches);
    updateContextSidebar();
    media.addEventListener("change", updateContextSidebar);
    return () => media.removeEventListener("change", updateContextSidebar);
  }, []);

  useEffect(() => {
    const wasOpen = previousNavOpen.current;
    previousNavOpen.current = navOpen;
    if (!isMobileNav) return;
    if (navOpen) {
      primaryNavRef.current?.querySelector("button")?.focus();
    } else if (wasOpen) {
      menuButtonRef.current?.focus();
    }
  }, [isMobileNav, navOpen]);

  useEffect(() => {
    if (!isMobileNav || !navOpen) return;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setNavOpen(false);
    };
    document.addEventListener("keydown", closeOnEscape);
    return () => document.removeEventListener("keydown", closeOnEscape);
  }, [isMobileNav, navOpen]);

  useEffect(() => {
    document.body.setAttribute("data-theme", theme);
    localStorage.setItem("jalora_theme", theme);
  }, [theme]);

  useEffect(() => {
    const content = document.querySelector(".content");
    if (!content) return;
    const revealObserver = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            revealObserver.unobserve(entry.target);
          }
        });
      },
      { root: content, threshold: 0.08 },
    );
    const prepareRevealElements = () => {
      content.querySelectorAll(
        "section, article, .panel, .re-property-card",
      ).forEach((element) => {
        if (!element.classList.contains("jalora-reveal")) {
          element.classList.add("jalora-reveal");
          revealObserver.observe(element);
        }
      });
    };
    prepareRevealElements();
    const mutationObserver = new MutationObserver(prepareRevealElements);
    mutationObserver.observe(content, { childList: true, subtree: true });
    return () => {
      mutationObserver.disconnect();
      revealObserver.disconnect();
    };
  }, [view]);

  const toggleTheme = () => {
    setTheme((prev) => (prev === "dark" ? "light" : "dark"));
  };

  const toggleSidebar = () => {
    setSidebarCollapsed((collapsed) => {
      localStorage.setItem("jalora_sidebar_collapsed", String(!collapsed));
      return !collapsed;
    });
  };

  const normalizedSearch = globalSearchQuery.trim().toLocaleLowerCase();
  const matchingViews = normalizedSearch
    ? NAV.filter(({ key }) => t(key).toLocaleLowerCase().includes(normalizedSearch)).slice(0, 4)
    : [];
  const matchingConversations = normalizedSearch
    ? conversations.filter((conversation) =>
      conversation.title.toLocaleLowerCase().includes(normalizedSearch),
    ).slice(0, 4)
    : [];
  const matchingTasks = normalizedSearch
    ? tasks.filter((task) => task.goal.toLocaleLowerCase().includes(normalizedSearch)).slice(0, 4)
    : [];
  const hasGlobalSearchResults =
    matchingViews.length + matchingConversations.length + matchingTasks.length > 0;

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        if (getToken()) {
          // authenticatedFetch refreshes an expired access token in-place,
          // avoiding a separate restore round trip before /me.
          const me = await api<User>("/api/auth/me");
          if (!cancelled) setUser(me);
        } else {
          if (!(await restoreSession())) return;
          const me = await api<User>("/api/auth/me");
          if (!cancelled) setUser(me);
        }
      } catch (err) {
        if (!cancelled) {
          setAuthRestoreError(
            err instanceof ApiError && err.status === 401
              ? err.message
              : "Could not restore your session. Check your connection and try again.",
          );
        }
      } finally {
        if (!cancelled) setBooted(true);
      }
    })();
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    const prefetch = () => {
      const priorities: ViewName[] = [
        "chat",
        "dashboard",
        "tasks",
        "discover",
        "settings",
        "realEstate",
      ];
      priorities.forEach((target, index) => {
        window.setTimeout(() => {
          if (!window.navigator?.onLine) return;
          void VIEW_PREFETCHERS[target]?.();
        }, 120 * (index + 1));
      });
    };
    const handle = window.setTimeout(prefetch, 500);
    return () => window.clearTimeout(handle);
  }, []);

  // Backend reachability probe: surface a banner + toast when the API is
  // down (e.g. dev server not started or a port-8000 conflict). One-shot on mount.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const r = await fetch("/api/ping", { cache: "no-store" });
        const health = await r.json().catch(() => null) as
          | { status?: unknown }
          | null;
        const respondsWithHealth = r.ok
          || (r.status === 503 && health?.status === "degraded");
        if (!respondsWithHealth && !cancelled) {
          setBackendDown(true);
          toast("Backend unreachable — start the dev server and refresh.", true);
        } else if (!cancelled) {
          setBackendDown(false);
        }
      } catch {
        if (!cancelled) {
          setBackendDown(true);
          toast("Backend unreachable — start the dev server and refresh.", true);
        }
      }
    })();
    return () => { cancelled = true; };
  }, []);

  // OAuth callbacks redirect back to the SPA with a status query param. Handle
  // them globally so the toast fires and the relevant view opens regardless of
  // which view was active when the user left for the provider.
  useEffect(() => {
    if (!booted) return;
    const params = new URLSearchParams(window.location.search);
    const gmail = params.get("gmail");
    const integration = params.get("integration");
    if (!gmail && !integration) return;
    const provider = params.get("provider") || "";
    if (gmail) {
      if (gmail === "connected") {
        const email = params.get("email");
        toast(email ? `${t("gmailConnected")}: ${email}` : t("gmailConnected"));
      } else {
        toast(t("gmailConnectError"), true);
      }
      navigate({ view: "integrations" });
    } else if (integration === "connected") {
      const label = provider ? provider.charAt(0).toUpperCase() + provider.slice(1) : "";
      toast(`${label} ${t("integrationConnected")}`.trim());
      navigate({ view: provider === "calendar" ? "calendar" : "integrations" });
    } else {
      toast(t("integrationConnectError"), true);
      navigate({ view: "integrations" });
    }
    window.history.replaceState({}, "", window.location.pathname);
  }, [booted, navigate, t, toast]);

  const loadConversations = useCallback(async () => {
    try {
      const convs = await api<Conversation[]>("/api/conversations");
      setConversations(convs);
      setConvError(false);
      setActive((a) => {
        if (!a) return a;
        const found = convs.find((c) => c.id === a.id);
        return found && found.title !== a.title ? { ...a, title: found.title } : a;
      });
    } catch {
      setConvError(true);
    }
  }, []);

  useEffect(() => {
    if (!user) return;
    let cancelled = false;
    const versionAtLoad = localeChangeVersion.current;
    void api<Pick<AppSettings, "locale">>("/api/settings")
      .then((settings) => {
        if (
          cancelled
          || versionAtLoad !== localeChangeVersion.current
          || (settings.locale !== "en" && settings.locale !== "sw")
        ) return;
        setLocale(settings.locale);
        localStorage.setItem("jalora_locale", settings.locale);
      })
      .catch((err) => {
        if (!cancelled) {
          toast(
            `${translator(readStoredLocale())("localeLoadFailed")} ${(err as Error).message}`,
            true,
          );
        }
      });
    return () => { cancelled = true; };
  }, [user, toast]);

  useEffect(() => {
    if (user) loadConversations();
  }, [user, loadConversations]);

  useEffect(() => {
    if (!user) return;
    let cancelled = false;
    const tick = async () => {
      try {
        const data = await api<Task[]>("/api/tasks?status=running");
        if (!cancelled) setTasks(data);
      } catch { /* keep stale */ }
    };
    tick();
    const id = window.setInterval(tick, 15000);
    return () => { cancelled = true; window.clearInterval(id); };
  }, [user]);
  const changeLocale = async (next: Locale) => {
    localeChangeVersion.current += 1;
    setLocale(next);
    localStorage.setItem("jalora_locale", next);
    if (!user) {
      toast(translator(next)("langChanged"));
      return;
    }
    try {
      await api<AppSettings>("/api/settings", {
        method: "PATCH",
        body: { locale: next },
      });
      toast(translator(next)("langChanged"));
    } catch (err) {
      toast(`${translator(next)("localeSaveFailed")} ${(err as Error).message}`, true);
    }
  };

  const stopAll = async () => {
    try {
      const data = await api<{ message: string }>("/api/agents/stop", { method: "POST" });
      toast(data.message);
    } catch (err) {
      toast((err as Error).message, true);
    }
  };

  const openConversation = (c: Conversation) => {
    navigate({
      view: "chat",
      active: { id: c.id, title: c.title },
      activeIdeaProjectId: null,
    });
    setChatKey((k) => k + 1); // fresh ChatView for the selected conversation
    setNavOpen(false);
  };

  const openConversationById = (id: string) => {
    const conversation = conversations.find((item) => item.id === id);
    navigate({
      view: "chat",
      active: { id, title: conversation?.title || t("newChat") },
      activeIdeaProjectId: null,
    });
    setChatKey((key) => key + 1);
    setNavOpen(false);
  };

  const focusTask = (taskId: string) => {
    navigate({
      view: "tasks",
      taskFocusId: taskId,
      activeIdeaProjectId: null,
    });
    setNavOpen(false);
  };

  const openRun = async (runId: string) => {
    try {
      const matches = await api<Task[]>(
        `/api/tasks?run_id=${encodeURIComponent(runId)}&limit=1`,
      );
      if (matches[0]) {
        focusTask(matches[0].id);
        return;
      }
      toast(t("notificationTargetUnavailable"), true);
    } catch (err) {
      toast((err as Error).message, true);
    }
  };

  const openNotification = async (notification: {
    task_id?: string | null;
    run_id?: string | null;
    link?: string | null;
  }) => {
    if (notification.task_id) {
      focusTask(notification.task_id);
      return;
    }
    if (notification.run_id) {
      await openRun(notification.run_id);
      return;
    }
    if (notification.link && /^[a-f0-9]{32}$/i.test(notification.link)) {
      openConversationById(notification.link);
      return;
    }
    if (notification.link?.startsWith("idea-project:")) {
      navigate({
        view: "ideaProjects",
        activeIdeaProjectId: null,
        ideaProjectFocusId: notification.link.slice("idea-project:".length),
      });
      setNavOpen(false);
      return;
    }
    toast(t("notificationTargetUnavailable"), true);
  };

  const newChat = () => {
    navigate({
      view: "chat",
      active: null,
      activeIdeaProjectId: null,
    });
    setInitialPrompt(null);
    setChatReset((n) => n + 1);
    setInitialChatMode("chat");
    setNavOpen(false);
  };

  const startAgentTask = (prompt: string) => {
    navigate({
      view: "chat",
      active: null,
      activeIdeaProjectId: null,
    });
    setInitialPrompt(prompt);
    setInitialChatMode("agent");
    setChatKey((key) => key + 1);
    setNavOpen(false);
  };

  const startIdeaProjectWork = (projectId: string, prompt: string) => {
    navigate({
      view: "chat",
      active: null,
      activeIdeaProjectId: projectId,
    });
    setInitialPrompt(prompt);
    setInitialChatMode("agent");
    setChatKey((key) => key + 1);
    setNavOpen(false);
  };

  const requestIdeaProjectCreation = () => {
    setCreateIdeaProjectRequested(true);
    navigate({ view: "ideaProjects" });
    setNavOpen(false);
  };

  const openIdeaProject = (projectId: string) => {
    navigate({
      view: "ideaProjects",
      activeIdeaProjectId: null,
      ideaProjectFocusId: projectId,
    });
    setNavOpen(false);
  };

  if (!booted) return null;

  if (window.location.pathname === "/device-companion") {
    return <RemoteDeviceCompanion onExit={() => { window.location.href = "/"; }} />;
  }

  if (!user) {
    return (
      <AuthScreen
        t={t}
        sessionError={authRestoreError}
        onLoggedIn={async (u) => {
          setAuthRestoreError("");
          setUser(u);
          setActive(null);
          setChatReset((n) => n + 1);
        }}
      />
    );
  }

  return (
    <div className={`app ${sidebarCollapsed ? "sidebar-collapsed" : ""} ${SIDEBAR_VIEWS.has(view) && rightSidebarOpen ? "with-context" : ""}`}>
      {backendDown && (
        <div className="backend-down-banner" role="alert">
          Backend unreachable — start the dev server (scripts\dev_run.bat) and refresh.
        </div>
      )}
      {isMobileNav && navOpen && (
        <button
          type="button"
          className="sidebar-backdrop"
          aria-label={t("closeMenu")}
          onClick={() => setNavOpen(false)}
        />
      )}
      <aside
        className={`sidebar ${navOpen ? "open" : ""} ${sidebarCollapsed ? "collapsed" : ""}`}
        aria-hidden={isMobileNav && !navOpen ? "true" : undefined}
        inert={isMobileNav && !navOpen}
      >
        {/* Brand — SVG logo + name + subtitle */}
        <div className="brand">
          <div className="brand-logo">
            <svg viewBox="0 0 48 48" fill="none" aria-hidden="true">
              <path d="M5 4L19 4L43 44L29 44Z" fill={theme === "dark" ? "#087CFF" : "#1677ff"} />
              <path d="M43 4L29 4L5 44L19 44Z" fill={theme === "dark" ? "#1557D5" : "#3b82f6"} />
              <path d="M17 16L31 16L36 24L22 24Z" fill={theme === "dark" ? "#2C9BFF" : "#60a5fa"} />
            </svg>
          </div>
          <div>
            <div className="brand-name">Jalora AI</div>
            <div className="brand-tagline">{t("tagline")}</div>
          </div>
          <button
            type="button"
            className="sidebar-collapse"
            aria-label={sidebarCollapsed ? t("expandNavigation") : t("collapseNavigation")}
            aria-pressed={sidebarCollapsed}
            title={sidebarCollapsed ? t("expandNavigation") : t("collapseNavigation")}
            onClick={toggleSidebar}
          >
            {sidebarCollapsed ? "›" : "‹"}
          </button>
        </div>

        {/* New chat button */}
        <button
          id="btn-new-chat"
          className="nav-item"
          title={t("newChat")}
          aria-label={t("newChat")}
          onClick={newChat}
        >
          <span className="nav-icon" aria-hidden>＋</span>
          <span className="nav-label">{t("newChat")}</span>
        </button>

        <div className="nav-divider"></div>

        {/* Navigation items */}
        <nav
          id="primary-navigation"
          className="nav-section"
          aria-label={t("primaryNavigation")}
          ref={primaryNavRef}
        >
          {NAV.map(({ view: v, icon: iconKey, key: i18nKey }) => {
            const Icon = navIcons[iconKey];
            return (
              <button
                key={v}
                className={`nav-item ${view === v ? "active" : ""}`}
                data-view={v}
                title={t(i18nKey)}
                aria-label={t(i18nKey)}
                aria-current={view === v ? "page" : undefined}
                onClick={() => {
                  navigate({
                    view: v,
                    ...(v !== "chat" ? { activeIdeaProjectId: null } : {}),
                  });
                  setNavOpen(false);
                }}
                onPointerEnter={() => {
                  void VIEW_PREFETCHERS[v]?.();
                }}
                onFocus={() => {
                  void VIEW_PREFETCHERS[v]?.();
                }}
              >
                <Icon className="nav-icon" />
                <span className="nav-label">{t(i18nKey)}</span>
              </button>
            );
          })}
        </nav>

        {/* Sidebar bottom — profile + theme toggle */}
        <div className="sidebar-bottom">
          <div className="profile">
            <div
              className="avatar"
              style={{
                background: "linear-gradient(135deg, var(--accent), var(--accent-2))",
              }}
            >
              {user?.name?.[0]?.toUpperCase() || user?.email?.[0]?.toUpperCase() || "U"}
            </div>
            <div className="profile-info">
              <div className="profile-name">{user?.name || user?.email || "User"}</div>
              <div className="profile-plan">{t("planBadge")}</div>
            </div>
          </div>

          <div className="theme-row">
            <span>{theme === "dark" ? "Dark Mode" : "Light Mode"}</span>
            <button
              id="btn-theme"
              className={`switch ${theme === "light" ? "off" : ""}`}
              title={t("themeToggle")}
              onClick={toggleTheme}
              aria-label={t("themeToggle")}
            />
          </div>

          <button id="btn-logout" className="secondary-button" onClick={logout}>
            {t("logout")}
          </button>
          <button id="btn-stop" className="secondary-button" onClick={stopAll}>
            {t("stopAll")}
          </button>
        </div>
      </aside>

      <main className="main">
        {/* Topbar — visible on desktop and mobile */}
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="top-icon top-back"
              aria-label="Back to previous page"
              title="Back to previous page"
              disabled={!canGoBack}
              onClick={goBack}
            >
              <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M19 12H5" />
                <path d="m12 19-7-7 7-7" />
              </svg>
            </button>
            <button
              className="nav-toggle mobile-menu"
              ref={menuButtonRef}
              aria-label={t("menu")}
              aria-controls="primary-navigation"
              aria-expanded={isMobileNav && navOpen}
              title={t("menu")}
              onClick={() => setNavOpen((open) => !open)}
            >
              ☰
            </button>
            <div>
              <div className="page-heading">{t(NAV.find((n) => n.view === view)?.key ?? "dashboardTitle")}</div>
              <div className="page-subheading">Your intelligent workspace</div>
            </div>
          </div>
          <div className={`search global-search ${globalSearchOpen && normalizedSearch ? "search-open" : ""}`}>
            <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <circle cx="11" cy="11" r="7" />
              <path d="M21 21l-4.35-4.35" />
            </svg>
            <input
              type="search"
              placeholder={t("globalSearchPlaceholder")}
              value={globalSearchQuery}
              role="combobox"
              aria-label={t("globalSearchLabel")}
              aria-expanded={globalSearchOpen && Boolean(normalizedSearch)}
              aria-controls="global-search-results"
              aria-autocomplete="list"
              onFocus={() => setGlobalSearchOpen(true)}
              onChange={(event) => {
                setGlobalSearchQuery(event.target.value);
                setGlobalSearchOpen(true);
              }}
              onKeyDown={(event) => {
                if (event.key === "Escape") {
                  setGlobalSearchOpen(false);
                  setGlobalSearchQuery("");
                } else if (event.key === "Enter" && normalizedSearch) {
                  const firstView = matchingViews[0];
                  const firstConversation = matchingConversations[0];
                  const firstTask = matchingTasks[0];
                  if (firstConversation) openConversation(firstConversation);
                  else if (firstTask) focusTask(firstTask.id);
                  else if (firstView) {
                    navigate({ view: firstView.view });
                    setNavOpen(false);
                  }
                  setGlobalSearchOpen(false);
                  setGlobalSearchQuery("");
                }
              }}
            />
            {globalSearchOpen && normalizedSearch && (
              <div className="global-search-results" id="global-search-results" role="listbox">
                {!hasGlobalSearchResults && (
                  <p className="global-search-empty">{t("globalSearchEmpty")}</p>
                )}
                {matchingViews.length > 0 && (
                  <div className="global-search-group">
                    <span>{t("globalSearchPages")}</span>
                    {matchingViews.map(({ view: destination, icon, key }) => {
                      const Icon = navIcons[icon];
                      return (
                        <button
                          type="button"
                          role="option"
                          aria-selected="false"
                          key={destination}
                          onClick={() => {
                            navigate({ view: destination });
                            setNavOpen(false);
                            setGlobalSearchQuery("");
                            setGlobalSearchOpen(false);
                          }}
                        >
                          <Icon aria-hidden="true" />
                          {t(key)}
                        </button>
                      );
                    })}
                  </div>
                )}
                {matchingConversations.length > 0 && (
                  <div className="global-search-group">
                    <span>{t("globalSearchConversations")}</span>
                    {matchingConversations.map((conversation) => (
                      <button
                        type="button"
                        role="option"
                        aria-selected="false"
                        key={conversation.id}
                        onClick={() => {
                          openConversation(conversation);
                          setGlobalSearchQuery("");
                          setGlobalSearchOpen(false);
                        }}
                      >
                        {conversation.title}
                      </button>
                    ))}
                  </div>
                )}
                {matchingTasks.length > 0 && (
                  <div className="global-search-group">
                    <span>{t("globalSearchTasks")}</span>
                    {matchingTasks.map((task) => (
                      <button
                        type="button"
                        role="option"
                        aria-selected="false"
                        key={task.id}
                        onClick={() => {
                          focusTask(task.id);
                          setGlobalSearchQuery("");
                          setGlobalSearchOpen(false);
                        }}
                      >
                        {task.goal}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
          <button
            className="top-icon top-new-chat"
            type="button"
            aria-label={t("newChat")}
            title={t("newChat")}
            onClick={newChat}
          >
            +
          </button>
          <NotificationBell
            t={t}
            onToast={toast}
            onOpenNotification={(notification) => void openNotification(notification)}
          />
          {SIDEBAR_VIEWS.has(view) && (
            <button
              className="top-icon"
              aria-label={t("rightSidebar")}
              aria-controls="context-sidebar"
              aria-expanded={rightSidebarOpen}
              title={t("rightSidebar")}
              onClick={() => setRightSidebarOpen((open) => !open)}
            >
              <span style={{ fontSize: 20, color: theme === "dark" ? "var(--cyan)" : "#087cff" }}>◉</span>
            </button>
          )}
        </header>

        <div className={`content view-${view}`}>
        <Suspense
          fallback={
            <section aria-label="Loading page" style={{ minHeight: 180, display: "grid", placeItems: "center", color: "var(--text-dim)" }}>
              Loading…
            </section>
          }
        >
        {view === "chat" && (
          <ChatView
            key={`chat:${chatKey}:${chatReset}`}
            t={t}
            active={active}
            user={user}
            initialMode={initialChatMode}
            initialPrompt={initialPrompt}
            initialIdeaProjectId={activeIdeaProjectId}
            onPromptConsumed={() => {
              setInitialPrompt(null);
              setInitialChatMode("chat");
            }}
            onConversation={(id) => {
              setActive({ id, title: t("newChat") });
              loadConversations();
            }}
             onToast={toast}
            onAuthError={() => logout()}
            onReloadConversations={loadConversations}
            onRamRoute={setRamRoute}
            onOpenRun={(runId) => void openRun(runId)}
          />
        )}
        {view === "dashboard" && (
          <DashboardView
            t={t}
            ramRoute={ramRoute}
            onCreateProject={requestIdeaProjectCreation}
            onStartTask={startAgentTask}
            onOpenProject={openIdeaProject}
          />
        )}
        {view === "discover" && (
          <DiscoverView t={t} onResearch={startAgentTask} />
        )}
        {view === "tasks" && (
          <TasksView
            t={t}
            onToast={toast}
            onStartTask={startAgentTask}
            focusTaskId={taskFocusId}
            focusTaskKey={taskFocusKey}
            onOpenConversation={openConversationById}
          />
        )}
        {view === "schedules" && (
          <SchedulesView
            t={t}
            onToast={toast}
            onOpenTask={focusTask}
          />
        )}
        {view === "calendar" && <CalendarView t={t} onToast={toast} />}
        {view === "memory" && <MemoryView t={t} onToast={toast} />}
        {view === "documents" && <DocumentsView t={t} onToast={toast} />}
        {view === "workspace" && (
          <WorkspaceView
            t={t}
            onToast={toast}
            onOpenRun={(runId) => void openRun(runId)}
          />
        )}
        {view === "ideaProjects" && (
          <IdeaProjectsView
            t={t}
            onToast={toast}
            onOpenConversation={openConversationById}
            onOpenTask={focusTask}
            focusProjectId={ideaProjectFocusId}
            onFocusProjectConsumed={consumeIdeaProjectFocus}
            onStartDeveloping={startIdeaProjectWork}
            createNewProject={createIdeaProjectRequested}
            onNewProjectConsumed={consumeCreateIdeaProjectRequest}
          />
        )}
        {view === "integrations" && <IntegrationsView t={t} onToast={toast} />}
        {view === "devices" && <DevicesView t={t} onToast={toast} />}
        {view === "people" && <PeopleView t={t} onToast={toast} />}
        {view === "realEstate" && <RealEstateView t={t} onToast={toast} />}
        {view === "organizations" && <OrganizationsView t={t} onToast={toast} />}
        {view === "billing" && <BillingView t={t} onToast={toast} />}
        {view === "recents" && (
          <RecentsView
            t={t}
            conversations={conversations}
            tasks={tasks}
            convError={convError}
            activeId={active?.id ?? null}
            onLoad={loadConversations}
            onOpenConversation={openConversation}
            onNewChat={newChat}
            onToast={toast}
          />
        )}
        {view === "history" && (
          <RecentsView
            t={t}
            conversations={conversations}
            tasks={tasks}
            convError={convError}
            activeId={active?.id ?? null}
            onLoad={loadConversations}
            onOpenConversation={openConversation}
            onNewChat={newChat}
            onToast={toast}
          />
        )}
        {view === "settings" && (
          <SettingsView t={t} locale={locale} onLocale={changeLocale} onToast={toast} theme={theme} toggleTheme={toggleTheme} />
        )}
        {view === "creative" && <CreativeStudioView toast={toast} />}
        </Suspense>
      </div>
      </main>

      {SIDEBAR_VIEWS.has(view) && (
        <RightSidebar
          t={t}
          ramModel={ramRoute ? { model: ramRoute.model, tier: ramRoute.tier } : null}
          open={rightSidebarOpen}
          onToggle={setRightSidebarOpen}
        />
      )}

      <div className={`toast ${toastMsg ? "" : "hidden"} ${toastMsg?.error ? "error" : ""}`}>
        {toastMsg?.text || ""}
      </div>
    </div>
  );
}

function AuthScreen({
  t, sessionError, onLoggedIn,
}: {
  t: (k: string) => string;
  sessionError?: string;
  onLoggedIn: (u: User) => Promise<void>;
}) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [mfaCode, setMfaCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [publicMode, setPublicMode] = useState(false);
  const [publicQuery, setPublicQuery] = useState("");
  const [publicListings, setPublicListings] = useState<Array<Record<string, unknown>>>([]);
  const [publicLoading, setPublicLoading] = useState(false);
  const [publicSelected, setPublicSelected] = useState<Record<string, unknown> | null>(null);
  const [publicName, setPublicName] = useState("");
  const [publicEmail, setPublicEmail] = useState("");
  const [publicPhone, setPublicPhone] = useState("");
  const [publicMessage, setPublicMessage] = useState("");
  const [publicStatus, setPublicStatus] = useState("");

  const searchPublicListings = async () => {
    setPublicLoading(true);
    setPublicStatus("");
    try {
      const params = new URLSearchParams();
      if (publicQuery.trim()) params.set("q", publicQuery.trim());
      const response = await fetch(
        `/api/real-estate/public/listings${params.size ? `?${params.toString()}` : ""}`,
      );
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error((data as { message?: string }).message || "Property search failed.");
      setPublicListings(Array.isArray(data.listings) ? data.listings : []);
      setPublicSelected(null);
    } catch (searchError) {
      setPublicStatus(searchError instanceof Error ? searchError.message : "Property search failed.");
    } finally {
      setPublicLoading(false);
    }
  };

  const submitPublicEnquiry = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!publicSelected) {
      setPublicStatus("Select a property before sending an enquiry.");
      return;
    }
    if (!publicName.trim()) {
      setPublicStatus("Enter your name.");
      return;
    }
    setPublicLoading(true);
    setPublicStatus("");
    try {
      const response = await fetch(
        `/api/real-estate/public/listings/${String(publicSelected.id)}/enquiries`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            name: publicName.trim(),
            email: publicEmail.trim(),
            phone: publicPhone.trim(),
            message: publicMessage.trim(),
          }),
        },
      );
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(
          ((data as { error?: { details?: string } }).error?.details)
          || "Could not record the enquiry.",
        );
      }
      setPublicStatus("Enquiry recorded locally. External delivery is not claimed.");
      setPublicMessage("");
    } catch (enquiryError) {
      setPublicStatus(enquiryError instanceof Error ? enquiryError.message : "Could not record the enquiry.");
    } finally {
      setPublicLoading(false);
    }
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const data = await api<{ access_token: string; user: User }>(
        `/api/auth/${mode}`,
        {
          method: "POST",
          body: mode === "register"
            ? { email, password, name }
            : { email, password, mfa_code: mfaCode || undefined },
        },
      );
      setToken(data.access_token);
      await onLoggedIn(data.user);
    } catch (err) {
      setError((err as Error).message || t("failed"));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="auth-screen">
      <div className="auth-card">
        <div className="auth-brand"><span className="auth-logo">◆</span> JALORA AI</div>
        <p className="auth-tagline">{t("tagline")}</p>
        {sessionError && <div className="auth-error" role="alert">{sessionError}</div>}
        <div style={{ display: "flex", gap: 8, marginBottom: 10 }}>
          <button type="button" className={publicMode ? "btn" : "btn primary"} onClick={() => setPublicMode(false)}>
            Account access
          </button>
          <button type="button" className={publicMode ? "btn primary" : "btn"} onClick={() => {
            setPublicMode(true);
            if (publicListings.length === 0) void searchPublicListings();
          }}>
            Explore public properties
          </button>
        </div>
        {publicMode ? (
          <section aria-label="Public property discovery" style={{ display: "grid", gap: 10 }}>
            <h3 style={{ margin: 0 }}>Discover Jalora properties</h3>
            <p style={{ color: "var(--text-dim)", fontSize: 13, margin: 0 }}>
              Public active Jalora listings only. Exact addresses and private owner details are not shown.
            </p>
            <div style={{ display: "flex", gap: 8 }}>
              <input
                aria-label="Public property search"
                placeholder="City, title or property"
                value={publicQuery}
                onChange={(event) => setPublicQuery(event.target.value)}
                style={{ flex: 1 }}
              />
              <button type="button" className="btn primary" disabled={publicLoading} onClick={() => void searchPublicListings()}>
                {publicLoading ? "Searching…" : "Search"}
              </button>
            </div>
            {publicStatus && <div role="status" style={{ color: "var(--text-dim)", fontSize: 13 }}>{publicStatus}</div>}
            <div style={{ display: "grid", gap: 8, maxHeight: 260, overflowY: "auto" }}>
              {publicListings.map((listing) => (
                <button
                  type="button"
                  key={String(listing.id)}
                  className={publicSelected?.id === listing.id ? "btn primary" : "btn"}
                  onClick={() => setPublicSelected(listing)}
                  style={{ textAlign: "left" }}
                >
                  <strong>{String(listing.title || "Property")}</strong>
                  <div style={{ fontSize: 12 }}>
                    {[listing.city, listing.locality].filter(Boolean).join(", ") || "Location not provided"}
                    {" · "}{listing.currency ? String(listing.currency) : ""} {listing.price == null ? "Price not provided" : Number(listing.price).toLocaleString()}
                  </div>
                </button>
              ))}
              {!publicLoading && publicListings.length === 0 && (
                <p style={{ color: "var(--text-dim)", fontSize: 13 }}>No public active listings match this search.</p>
              )}
            </div>
            {publicSelected && (
              <form onSubmit={submitPublicEnquiry} style={{ display: "grid", gap: 8, borderTop: "1px solid var(--border)", paddingTop: 10 }}>
                <strong>Enquire about {String(publicSelected.title || "this property")}</strong>
                <input placeholder="Your name" value={publicName} onChange={(event) => setPublicName(event.target.value)} />
                <input placeholder="Email (optional)" type="email" value={publicEmail} onChange={(event) => setPublicEmail(event.target.value)} />
                <input placeholder="Phone (optional)" value={publicPhone} onChange={(event) => setPublicPhone(event.target.value)} />
                <textarea placeholder="Your message" value={publicMessage} onChange={(event) => setPublicMessage(event.target.value)} rows={3} />
                <button type="submit" className="btn primary" disabled={publicLoading}>
                  {publicLoading ? "Recording…" : "Record enquiry"}
                </button>
              </form>
            )}
          </section>
        ) : (
        <>
        <form onSubmit={submit}>
          {mode === "register" && (
            <div className="field">
              <input
                type="text" name="name" placeholder={t("nameLabel")} autoComplete="name"
                value={name} onChange={(e) => setName(e.target.value)}
              />
            </div>
          )}
          <div className="field">
            <input
              type="email" name="email" placeholder={t("emailLabel")} required autoComplete="email"
              value={email} onChange={(e) => setEmail(e.target.value)}
            />
          </div>
          <div className="field">
            <input
              type="password" name="password" placeholder={t("passwordLabel")} required minLength={8}
              autoComplete="current-password"
              value={password} onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          {mode === "login" && (
            <div className="field">
              <input
                type="text"
                inputMode="numeric"
                name="mfa_code"
                placeholder="Authenticator code (if enabled)"
                maxLength={6}
                value={mfaCode}
                onChange={(event) => setMfaCode(event.target.value)}
              />
            </div>
          )}
          <button type="submit" className="btn primary block" disabled={busy}>
            {mode === "login" ? t("loginInstead") : t("createAccount")}
          </button>
          {error && <div className="auth-error">{error}</div>}
        </form>
        {mode === "login" && (
          <div className="auth-switch">
            <a
              href="#"
              className="link"
              onClick={async (event) => {
                event.preventDefault();
                if (!email.trim()) {
                  setError("Enter your account email first.");
                  return;
                }
                try {
                  const result = await api<{ reset_token?: string; delivery: string }>(
                    "/api/auth/forgot-password",
                    { method: "POST", body: { email: email.trim() } },
                  );
                  if (result.reset_token) {
                    const newPassword = window.prompt("Development reset token received. Enter a new password");
                    if (newPassword) {
                      await api("/api/auth/reset-password", {
                        method: "POST",
                        body: { token: result.reset_token, new_password: newPassword },
                      });
                      setError("");
                      window.alert("Password reset. Please log in again.");
                    }
                  } else {
                    setError("If an account exists, reset instructions are available.");
                  }
                } catch (err) {
                  setError((err as Error).message || "Password reset unavailable.");
                }
              }}
            >
              Forgot password
            </a>
          </div>
        )}
        <div className="auth-switch">
          <span>{mode === "login" ? t("noAccount") : t("haveAccount")}</span>
          <a
            href="#"
            className="link"
            onClick={(e) => { e.preventDefault(); setMode(mode === "login" ? "register" : "login"); setError(""); }}
          >
            {mode === "login" ? t("createAccount") : t("loginInstead")}
          </a>
        </div>
        </>
        )}
      </div>
    </div>
  );
}
