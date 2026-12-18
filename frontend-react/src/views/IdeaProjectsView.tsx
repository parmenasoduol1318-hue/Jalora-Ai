import { useCallback, useEffect, useRef, useState } from "react";
import {
  acceptProjectInvitation,
  addIdeaProjectComment,
  api,
  createIdeaProject,
  declineProjectInvitation,
  inviteIdeaProjectMember,
  listIdeaProjectHistory,
  listIdeaProjectMembers,
  listIdeaProjectTasks,
  listIdeaProjectVersions,
  listIdeaProjects,
  listProjectInvitations,
  restoreIdeaProjectVersion,
  removeIdeaProjectMember,
  setIdeaProjectArchived,
  updateIdeaProject,
  updateIdeaProjectMemberRole,
} from "../lib/api";
import { registerBackHandler } from "../lib/backNavigation";
import type {
  Conversation,
  IdeaProject,
  IdeaProjectDraft,
  IdeaProjectEvent,
  IdeaProjectInvitation,
  IdeaProjectMember,
  IdeaProjectTask,
  IdeaProjectVersion,
  Task,
} from "../lib/types";

const EMPTY_DRAFT: IdeaProjectDraft = {
  title: "",
  brief: "",
  project_type: "general",
  status: "idea",
  objective: "",
  success_criteria: [],
  resources: [],
  current_milestone: "",
  goals: "",
  next_steps: "",
  notes: "",
  milestones: [],
  task_ids: [],
  conversation_ids: [],
};

function lineItems(value: string): string[] {
  return value.split("\n").map((item) => item.trim()).filter(Boolean);
}

function projectDraft(project: IdeaProject): IdeaProjectDraft {
  return {
    title: project.title,
    brief: project.brief,
    project_type: project.project_type,
    status: project.status,
    objective: project.objective,
    success_criteria: project.success_criteria,
    resources: project.resources,
    current_milestone: project.current_milestone,
    goals: project.goals,
    next_steps: project.next_steps,
    notes: project.notes,
    milestones: project.milestones,
    task_ids: project.task_ids,
    conversation_ids: project.conversation_ids,
  };
}

function promptForProject(project: IdeaProject): string {
  const intent = project.objective || project.brief || project.goals;
  return [
    `Continue developing the Jalora project "${project.title}".`,
    intent ? `Project context: ${intent}` : "",
    project.current_milestone ? `Current milestone: ${project.current_milestone}` : "",
    "Review the project context and recent task history, propose a practical next step, then proceed with the requested work.",
  ].filter(Boolean).join("\n\n");
}

export function IdeaProjectsView({
  t,
  onToast,
  onOpenConversation,
  onOpenTask,
  focusProjectId,
  onFocusProjectConsumed,
  onStartDeveloping,
  createNewProject,
  onNewProjectConsumed,
}: {
  t: (key: string) => string;
  onToast: (message: string, error?: boolean) => void;
  onOpenConversation: (id: string) => void;
  onOpenTask: (id: string) => void;
  focusProjectId: string | null;
  onFocusProjectConsumed: () => void;
  onStartDeveloping: (projectId: string, prompt: string) => void;
  createNewProject: boolean;
  onNewProjectConsumed: () => void;
}) {
  const [includeArchived, setIncludeArchived] = useState(false);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [projects, setProjects] = useState<IdeaProject[]>([]);
  const [draft, setDraft] = useState<IdeaProjectDraft | null>(null);
  const [projectId, setProjectId] = useState<string | null>(null);
  const [projectRole, setProjectRole] = useState<IdeaProject["role"]>("owner");
  const [revision, setRevision] = useState(1);
  const [selectedArchived, setSelectedArchived] = useState(false);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [projectTasks, setProjectTasks] = useState<IdeaProjectTask[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [members, setMembers] = useState<IdeaProjectMember[]>([]);
  const [history, setHistory] = useState<IdeaProjectEvent[]>([]);
  const [versions, setVersions] = useState<IdeaProjectVersion[]>([]);
  const [invitations, setInvitations] = useState<IdeaProjectInvitation[]>([]);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<Exclude<IdeaProjectMember["role"], "owner">>("editor");
  const [comment, setComment] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const projectLoadVersion = useRef(0);

  useEffect(() => registerBackHandler(() => {
    if (!draft) return false;
    const savedProject = projectId
      ? projects.find((project) => project.id === projectId)
      : null;
    const baseline = savedProject ? projectDraft(savedProject) : EMPTY_DRAFT;
    if (
      JSON.stringify(draft) !== JSON.stringify(baseline)
      && !window.confirm("Discard unsaved project changes?")
    ) {
      return true;
    }
    setProjectId(null);
    setDraft(null);
    return true;
  }, Boolean(draft)), [draft, projectId, projects]);

  const loadProjects = useCallback(async () => {
    const version = ++projectLoadVersion.current;
    setLoading(true);
    try {
      const loaded = await listIdeaProjects(includeArchived, search, statusFilter);
      if (version === projectLoadVersion.current) setProjects(loaded);
    } catch (error) {
      if (version === projectLoadVersion.current) {
        onToast((error as Error).message || "Couldn't load idea projects.", true);
      }
    } finally {
      if (version === projectLoadVersion.current) setLoading(false);
    }
  }, [includeArchived, onToast, search, statusFilter]);

  const loadInvitations = useCallback(async () => {
    try {
      setInvitations(await listProjectInvitations());
    } catch (error) {
      onToast((error as Error).message || "Couldn't load project invitations.", true);
    }
  }, [onToast]);

  const loadProjectDetails = useCallback(async (id: string) => {
    const [teamRows, taskRows, eventRows, versionRows] = await Promise.all([
      listIdeaProjectMembers(id),
      listIdeaProjectTasks(id),
      listIdeaProjectHistory(id),
      listIdeaProjectVersions(id),
    ]);
    setMembers(teamRows);
    setProjectTasks(taskRows);
    setHistory(eventRows);
    setVersions(versionRows);
  }, []);

  const openProject = useCallback(async (id: string) => {
    try {
      const project = await api<IdeaProject>(`/api/idea-projects/${encodeURIComponent(id)}`);
      setProjectId(project.id);
      setProjectRole(project.role);
      setRevision(project.revision);
      setSelectedArchived(project.archived);
      setDraft(projectDraft(project));
      await loadProjectDetails(project.id);
    } catch (error) {
      onToast((error as Error).message || "Couldn't load this project.", true);
    }
  }, [loadProjectDetails, onToast]);

  useEffect(() => { void loadProjects(); }, [loadProjects]);
  useEffect(() => { void loadInvitations(); }, [loadInvitations]);

  useEffect(() => {
    void Promise.all([
      api<Task[]>("/api/tasks?limit=100"),
      api<Conversation[]>("/api/conversations?include_archived=true"),
    ]).then(([taskRows, conversationRows]) => {
      setTasks(taskRows);
      setConversations(conversationRows);
    }).catch((error: unknown) => {
      onToast(
        error instanceof Error ? error.message : "Couldn't load related tasks or chats.",
        true,
      );
    });
  }, [onToast]);

  useEffect(() => {
    if (!focusProjectId) return;
    void openProject(focusProjectId);
    onFocusProjectConsumed();
  }, [focusProjectId, onFocusProjectConsumed, openProject]);

  useEffect(() => {
    if (!createNewProject) return;
    setProjectId(null);
    setProjectRole("owner");
    setRevision(1);
    setSelectedArchived(false);
    setDraft({ ...EMPTY_DRAFT });
    onNewProjectConsumed();
  }, [createNewProject, onNewProjectConsumed]);

  const save = async (): Promise<IdeaProject | null> => {
    if (!draft) return null;
    setSaving(true);
    try {
      const saved = projectId
        ? await updateIdeaProject(projectId, draft, revision)
        : await createIdeaProject(draft);
      setProjectId(saved.id);
      setProjectRole(saved.role);
      setRevision(saved.revision);
      setSelectedArchived(saved.archived);
      setDraft(projectDraft(saved));
      await Promise.all([loadProjects(), loadProjectDetails(saved.id)]);
      onToast(t(projectId ? "ideaSaved" : "ideaCreated"));
      return saved;
    } catch (error) {
      onToast((error as Error).message, true);
      return null;
    } finally {
      setSaving(false);
    }
  };

  const toggleArchive = async () => {
    if (!projectId || !draft) return;
    setSaving(true);
    try {
      const updated = await setIdeaProjectArchived(projectId, !selectedArchived, revision);
      setSelectedArchived(updated.archived);
      setRevision(updated.revision);
      setDraft(projectDraft(updated));
      await loadProjects();
      onToast(t(updated.archived ? "ideaArchived" : "ideaReopened"));
    } catch (error) {
      onToast((error as Error).message, true);
    } finally {
      setSaving(false);
    }
  };

  const setField = <K extends keyof IdeaProjectDraft>(key: K, value: IdeaProjectDraft[K]) => {
    setDraft((current) => current ? { ...current, [key]: value } : current);
  };

  const acceptInvitation = async (invitation: IdeaProjectInvitation) => {
    try {
      const project = await acceptProjectInvitation(invitation.id);
      setProjectId(project.id);
      setProjectRole(project.role);
      setRevision(project.revision);
      setSelectedArchived(project.archived);
      setDraft(projectDraft(project));
      await Promise.all([loadInvitations(), loadProjects(), loadProjectDetails(project.id)]);
      onToast(t("ideaJoined").replace("{name}", project.title));
    } catch (error) {
      onToast((error as Error).message, true);
    }
  };

  const declineInvitation = async (invitation: IdeaProjectInvitation) => {
    try {
      await declineProjectInvitation(invitation.id);
      await loadInvitations();
      onToast(t("ideaInvitationDeclined"));
    } catch (error) {
      onToast((error as Error).message, true);
    }
  };

  const inviteMember = async () => {
    if (!projectId || !inviteEmail.trim()) return;
    setSaving(true);
    try {
      await inviteIdeaProjectMember(projectId, inviteEmail, inviteRole);
      setInviteEmail("");
      await Promise.all([loadProjectDetails(projectId), loadProjects()]);
      onToast(t("ideaInviteSent"));
    } catch (error) {
      onToast((error as Error).message, true);
    } finally {
      setSaving(false);
    }
  };

  const changeMemberRole = async (
    member: IdeaProjectMember,
    role: Exclude<IdeaProjectMember["role"], "owner">,
  ) => {
    if (!projectId) return;
    setSaving(true);
    try {
      await updateIdeaProjectMemberRole(projectId, member.user_id, role);
      await loadProjectDetails(projectId);
      onToast(t("ideaMemberRoleChanged"));
    } catch (error) {
      onToast((error as Error).message, true);
    } finally {
      setSaving(false);
    }
  };

  const removeMember = async (member: IdeaProjectMember) => {
    if (!projectId) return;
    setSaving(true);
    try {
      await removeIdeaProjectMember(projectId, member.user_id);
      await loadProjectDetails(projectId);
      onToast(t("ideaMemberRemoved"));
    } catch (error) {
      onToast((error as Error).message, true);
    } finally {
      setSaving(false);
    }
  };

  const postComment = async () => {
    if (!projectId || !comment.trim()) return;
    setSaving(true);
    try {
      await addIdeaProjectComment(projectId, comment);
      setComment("");
      await loadProjectDetails(projectId);
    } catch (error) {
      onToast((error as Error).message, true);
    } finally {
      setSaving(false);
    }
  };

  const restoreVersion = async (version: IdeaProjectVersion) => {
    if (!projectId) return;
    setSaving(true);
    try {
      const restored = await restoreIdeaProjectVersion(projectId, version.id, revision);
      setDraft(projectDraft(restored));
      setRevision(restored.revision);
      setProjectRole(restored.role);
      await Promise.all([loadProjects(), loadProjectDetails(projectId)]);
      onToast(t("ideaRestored").replace("{number}", String(version.revision)));
    } catch (error) {
      onToast((error as Error).message, true);
    } finally {
      setSaving(false);
    }
  };

  const canEdit = projectRole === "owner" || projectRole === "admin" || projectRole === "editor";
  const canManageTeam = projectRole === "owner" || projectRole === "admin";
  const canComment = projectRole !== "viewer";
  const projectStatuses: Record<IdeaProjectDraft["status"], string> = {
    idea: t("ideaStatusIdea"),
    planning: t("ideaStatusPlanning"),
    in_progress: t("ideaStatusInProgress"),
    blocked: t("ideaStatusBlocked"),
    completed: t("ideaStatusCompleted"),
    on_hold: t("ideaStatusOnHold"),
  };

  return (
    <section className="idea-projects">
      <header className="idea-projects-header">
        <div>
          <h1>{t("ideaHubTitle")}</h1>
          <p>{t("ideaIntro")}</p>
        </div>
        <div className="idea-projects-actions">
          <button
            className="btn"
            type="button"
            aria-pressed={includeArchived}
            onClick={() => setIncludeArchived((current) => !current)}
          >
            {t(includeArchived ? "ideaHideArchived" : "ideaShowArchived")}
          </button>
          <button
            className="btn primary"
            type="button"
            onClick={() => {
              setProjectId(null);
              setProjectRole("owner");
              setRevision(1);
              setSelectedArchived(false);
              setDraft({ ...EMPTY_DRAFT });
            }}
          >
            {t("ideaNew")}
          </button>
        </div>
      </header>

      {invitations.length > 0 && (
        <section className="idea-panel" aria-label={t("ideaInvitations")}>
          <h2>{t("ideaInvitations")}</h2>
          {invitations.map((invitation) => (
            <div className="idea-history-row" key={invitation.id}>
              <span>
                <strong>{invitation.project_title}</strong> — {invitation.invited_by} invited you as {invitation.role}.
              </span>
              <button className="btn small primary" type="button" onClick={() => void acceptInvitation(invitation)}>
                {t("ideaAccept")}
              </button>
              <button className="btn small" type="button" onClick={() => void declineInvitation(invitation)}>
                {t("ideaDecline")}
              </button>
            </div>
          ))}
        </section>
      )}

      <div className="idea-projects-layout">
        <aside className="idea-project-list" aria-label={t("ideaHubTitle")}>
          <input
            className="idea-search"
            type="search"
            value={search}
            placeholder={t("ideaSearch")}
            aria-label={t("ideaSearch")}
            onChange={(event) => setSearch(event.target.value)}
          />
          <select
            className="idea-search"
            value={statusFilter}
            aria-label={t("ideaAllStatuses")}
            onChange={(event) => setStatusFilter(event.target.value)}
          >
            <option value="">{t("ideaAllStatuses")}</option>
            <option value="idea">{t("ideaStatusIdea")}</option>
            <option value="planning">{t("ideaStatusPlanning")}</option>
            <option value="in_progress">{t("ideaStatusInProgress")}</option>
            <option value="blocked">{t("ideaStatusBlocked")}</option>
            <option value="completed">{t("ideaStatusCompleted")}</option>
            <option value="on_hold">{t("ideaStatusOnHold")}</option>
          </select>
          {loading && <p className="idea-muted">{t("ideaLoading")}</p>}
          {!loading && projects.length === 0 && (
            <p className="idea-muted">{t("ideaEmpty")}</p>
          )}
          {projects.map((project) => (
            <button
              key={project.id}
              type="button"
              className={`idea-project-row ${project.id === projectId ? "selected" : ""}`}
              onClick={() => void openProject(project.id)}
            >
              <strong>{project.title}</strong>
              <span>{project.brief || t("ideaNoBrief")}</span>
              <small>{projectStatuses[project.status]} · {project.role}</small>
              {project.archived && <small>{t("ideaArchivedLabel")}</small>}
            </button>
          ))}
        </aside>

        {draft ? (
          <div className="idea-editor">
            <div className="idea-editor-actions">
              <button
                className="btn primary"
                type="button"
                disabled={saving || !canEdit}
                onClick={() => void save()}
              >
                {saving ? t("ideaSaving") : t("ideaSave")}
              </button>
              {canEdit && (
                <button
                  className="btn"
                  type="button"
                  disabled={saving || !draft.title.trim()}
                  onClick={async () => {
                    const saved = await save();
                    if (saved) onStartDeveloping(saved.id, promptForProject(saved));
                  }}
                >
                  {t("ideaStartDeveloping")}
                </button>
              )}
              {projectId && canManageTeam && (
                <button
                  className="btn"
                  type="button"
                  disabled={saving}
                  onClick={() => void toggleArchive()}
                >
                  {selectedArchived ? t("ideaReopen") : t("ideaArchive")}
                </button>
              )}
              <button
                className="btn"
                type="button"
                onClick={() => {
                  setProjectId(null);
                  setDraft(null);
                }}
              >
                {t("ideaClose")}
              </button>
            </div>

            <label className="idea-field">
              <span>{t("ideaTitle")}</span>
              <input
                data-testid="idea-title"
                value={draft.title}
                maxLength={255}
                disabled={!canEdit}
                onChange={(event) => setField("title", event.target.value)}
              />
            </label>
            <label className="idea-field">
              <span>{t("ideaBrief")}</span>
              <textarea
                data-testid="idea-brief"
                value={draft.brief}
                disabled={!canEdit}
                onChange={(event) => setField("brief", event.target.value)}
              />
            </label>
            <div className="idea-related">
              <label className="idea-field">
                <span>{t("ideaProjectStatus")}</span>
                <select
                  value={draft.status}
                  disabled={!canEdit}
                  onChange={(event) => setField(
                    "status",
                    event.target.value as IdeaProjectDraft["status"],
                  )}
                >
                  <option value="idea">{t("ideaStatusIdea")}</option>
                  <option value="planning">{t("ideaStatusPlanning")}</option>
                  <option value="in_progress">{t("ideaStatusInProgress")}</option>
                  <option value="blocked">{t("ideaStatusBlocked")}</option>
                  <option value="completed">{t("ideaStatusCompleted")}</option>
                  <option value="on_hold">{t("ideaStatusOnHold")}</option>
                </select>
              </label>
              <label className="idea-field">
                <span>{t("ideaProjectType")}</span>
                <input
                  value={draft.project_type}
                  maxLength={32}
                  disabled={!canEdit}
                  onChange={(event) => setField("project_type", event.target.value)}
                />
              </label>
            </div>
            <label className="idea-field">
              <span>{t("ideaObjective")}</span>
              <textarea
                value={draft.objective}
                disabled={!canEdit}
                onChange={(event) => setField("objective", event.target.value)}
              />
            </label>
            <label className="idea-field">
              <span>{t("ideaSuccessCriteria")}</span>
              <textarea
                value={draft.success_criteria.join("\n")}
                disabled={!canEdit}
                onChange={(event) => setField("success_criteria", lineItems(event.target.value))}
              />
            </label>
            <label className="idea-field">
              <span>{t("ideaCurrentMilestone")}</span>
              <input
                value={draft.current_milestone}
                maxLength={1000}
                disabled={!canEdit}
                onChange={(event) => setField("current_milestone", event.target.value)}
              />
            </label>
            <label className="idea-field">
              <span>Goals</span>
              <textarea
                value={draft.goals}
                disabled={!canEdit}
                onChange={(event) => setField("goals", event.target.value)}
              />
            </label>
            <label className="idea-field">
              <span>Next steps</span>
              <textarea
                value={draft.next_steps}
                disabled={!canEdit}
                onChange={(event) => setField("next_steps", event.target.value)}
              />
            </label>
            <label className="idea-field">
              <span>Milestones (one per line)</span>
              <textarea
                value={draft.milestones.join("\n")}
                disabled={!canEdit}
                onChange={(event) => setField("milestones", lineItems(event.target.value))}
              />
            </label>
            <label className="idea-field">
              <span>{t("ideaResources")}</span>
              <textarea
                value={draft.resources.join("\n")}
                disabled={!canEdit}
                onChange={(event) => setField("resources", lineItems(event.target.value))}
              />
            </label>
            <label className="idea-field">
              <span>{t("ideaNotes")}</span>
              <textarea
                value={draft.notes}
                disabled={!canEdit}
                onChange={(event) => setField("notes", event.target.value)}
              />
            </label>

            {projectRole === "owner" && (
              <div className="idea-related">
                <label className="idea-field">
                  <span>{t("ideaRelatedTasks")}</span>
                  <select
                    multiple
                    value={draft.task_ids}
                    onChange={(event) => setField(
                      "task_ids",
                      Array.from(event.currentTarget.selectedOptions, (option) => option.value),
                    )}
                  >
                    {tasks.map((task) => (
                      <option key={task.id} value={task.id}>{task.goal || task.id}</option>
                    ))}
                  </select>
                </label>
                <label className="idea-field">
                  <span>{t("ideaRelatedChats")}</span>
                  <select
                    multiple
                    value={draft.conversation_ids}
                    onChange={(event) => setField(
                      "conversation_ids",
                      Array.from(event.currentTarget.selectedOptions, (option) => option.value),
                    )}
                  >
                    {conversations.map((conversation) => (
                      <option key={conversation.id} value={conversation.id}>
                        {conversation.title || conversation.id}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
            )}
            {projectRole === "owner" && (
              <div className="idea-linked-open">
                {draft.task_ids.map((id) => {
                  const task = tasks.find((item) => item.id === id);
                  return (
                    <button className="btn small" type="button" key={id} onClick={() => onOpenTask(id)}>
                      {t("ideaOpenTask")}: {task?.goal || id}
                    </button>
                  );
                })}
                {draft.conversation_ids.map((id) => {
                  const conversation = conversations.find((item) => item.id === id);
                  return (
                    <button
                      className="btn small"
                      type="button"
                      key={id}
                      onClick={() => onOpenConversation(id)}
                    >
                      {t("ideaOpenChat")}: {conversation?.title || id}
                    </button>
                  );
                })}
              </div>
            )}

            {projectId && (
              <>
                <section className="idea-panel">
                  <h2>{t("ideaTeam")}</h2>
                  {members.map((member) => (
                    <div className="idea-history-row" key={member.user_id}>
                      <strong>{member.name}</strong><span>{member.role}</span>
                      {canManageTeam && !member.is_owner
                        && !(projectRole === "admin" && member.role === "admin") && (
                        <>
                          <label>
                            <span className="sr-only">{t("ideaChangeRole")} {member.name}</span>
                            <select
                              value={member.role}
                              disabled={saving}
                              onChange={(event) => void changeMemberRole(
                                member,
                                event.target.value as Exclude<IdeaProjectMember["role"], "owner">,
                              )}
                            >
                              {projectRole === "owner" && (
                                <option value="admin">{t("ideaRoleAdmin")}</option>
                              )}
                              <option value="editor">{t("ideaRoleEditor")}</option>
                              <option value="reviewer">{t("ideaRoleReviewer")}</option>
                              <option value="viewer">{t("ideaRoleViewer")}</option>
                            </select>
                          </label>
                          <button
                            className="btn small"
                            type="button"
                            disabled={saving}
                            aria-label={`${t("ideaRemoveMember")} ${member.name}`}
                            onClick={() => void removeMember(member)}
                          >
                            {t("ideaRemoveMember")}
                          </button>
                        </>
                      )}
                    </div>
                  ))}
                  {canManageTeam && (
                    <div className="idea-invite-form">
                      <input
                        type="email"
                        value={inviteEmail}
                        placeholder={t("ideaInviteEmail")}
                        aria-label={t("ideaInviteEmail")}
                        onChange={(event) => setInviteEmail(event.target.value)}
                      />
                      <select
                        value={inviteRole}
                        aria-label={t("ideaInviteRole")}
                        onChange={(event) => setInviteRole(
                          event.target.value as Exclude<IdeaProjectMember["role"], "owner">,
                        )}
                      >
                        {projectRole === "owner" && <option value="admin">{t("ideaRoleAdmin")}</option>}
                        <option value="editor">{t("ideaRoleEditor")}</option>
                        <option value="reviewer">{t("ideaRoleReviewer")}</option>
                        <option value="viewer">{t("ideaRoleViewer")}</option>
                      </select>
                      <button
                        className="btn small"
                        type="button"
                        disabled={saving || !inviteEmail.trim()}
                        onClick={() => void inviteMember()}
                      >
                        {t("ideaInvite")}
                      </button>
                    </div>
                  )}
                </section>

                <section className="idea-panel">
                  <h2>{t("ideaProjectTasks")}</h2>
                  {projectTasks.length === 0 && <p className="idea-muted">{t("ideaNoProjectTasks")}</p>}
                  {projectTasks.map((task) => (
                    <article className="idea-task-row" key={task.id}>
                      <div className="idea-history-row">
                        <strong>{task.goal || task.id}</strong>
                        <span>{task.status} · {task.progress}% · {task.owner}</span>
                        {task.is_mine && (
                          <button className="btn small" type="button" onClick={() => onOpenTask(task.id)}>
                            {t("ideaOpenTask")}
                          </button>
                        )}
                      </div>
                      {task.result && <p>{task.result}</p>}
                    </article>
                  ))}
                </section>

                <section className="idea-panel">
                  <h2>{t("ideaTeamDiscussion")}</h2>
                  {history.filter((event) => event.kind === "comment").map((event) => (
                    <article className="idea-task-row" key={event.id}>
                      <div className="idea-history-row">
                        <strong>{event.actor}</strong>
                        <time>{new Date(event.created_at).toLocaleString()}</time>
                      </div>
                      <p>{String(event.payload.content || "")}</p>
                    </article>
                  ))}
                  {canComment && (
                    <div className="idea-invite-form">
                      <textarea
                        value={comment}
                        maxLength={20_000}
                        placeholder={t("ideaAddComment")}
                        aria-label={t("ideaAddComment")}
                        onChange={(event) => setComment(event.target.value)}
                      />
                      <button
                        className="btn small"
                        type="button"
                        disabled={saving || !comment.trim()}
                        onClick={() => void postComment()}
                      >
                        {t("ideaComment")}
                      </button>
                    </div>
                  )}
                </section>

                <section className="idea-panel">
                  <h2>{t("ideaVersions")}</h2>
                  {versions.map((version) => (
                    <div className="idea-history-row" key={version.id}>
                      <span>
                        {t("ideaRevision").replace("{number}", String(version.revision))} · {version.label || version.actor}
                      </span>
                      {canEdit && (
                        <button
                          className="btn small"
                          type="button"
                          disabled={saving || version.revision === revision}
                          onClick={() => void restoreVersion(version)}
                        >
                          {t("ideaRestore")}
                        </button>
                      )}
                    </div>
                  ))}
                </section>

                <section className="idea-panel">
                  <h2>{t("ideaActivity")}</h2>
                  {history.map((event) => (
                    <div className="idea-history-row" key={event.id}>
                      <span><strong>{event.actor}</strong> · {event.kind.replaceAll("_", " ")}</span>
                      <time>{new Date(event.created_at).toLocaleString()}</time>
                    </div>
                  ))}
                </section>
              </>
            )}
          </div>
        ) : (
          <div className="idea-editor idea-empty-selection">
            <p>{t("ideaSelectHint")}</p>
          </div>
        )}
      </div>
    </section>
  );
}
