import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { registerBackHandler } from "../lib/backNavigation";
import { ScrollReveal } from "../components/ScrollReveal";
import { StickyScrollStage } from "../components/StickyScrollStage";

type Props = {
  t: (key: string) => string;
  onToast: (message: string, error?: boolean) => void;
};

interface Organization {
  id: string;
  name: string;
  slug: string;
  country: string;
  business_type: string;
  description: string;
}

interface OrganizationMember {
  id: string;
  user_id: string;
  email: string;
  role: "owner" | "admin" | "manager" | "member" | "viewer";
  status: "active" | "suspended";
  created_at: string | null;
}

export function OrganizationsView({ onToast }: Props) {
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [inviteToken, setInviteToken] = useState("");
  const [selectedOrganizationId, setSelectedOrganizationId] = useState("");
  const [members, setMembers] = useState<OrganizationMember[]>([]);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<OrganizationMember["role"]>("member");
  const [invitations, setInvitations] = useState<Array<{ id: string; email: string; role: string; status: string }>>([]);
  const [auditEvents, setAuditEvents] = useState<Array<{ id: string; action: string; details: string; created_at: string | null }>>([]);
  const [profileName, setProfileName] = useState("");
  const [profileCountry, setProfileCountry] = useState("KE");
  const [profileType, setProfileType] = useState("business");
  const [profileDescription, setProfileDescription] = useState("");
  const [memberSearch, setMemberSearch] = useState("");
  const [memberStatus, setMemberStatus] = useState("");
  const [memberRole, setMemberRole] = useState("");
  const [memberTotal, setMemberTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const organizationHistory = useRef<string[]>([]);

  const loadMembers = async (organizationId: string) => {
    if (!organizationId) {
      setMembers([]);
      return;
    }
    try {
      const params = new URLSearchParams();
      if (memberSearch.trim()) params.set("search", memberSearch.trim());
      if (memberStatus) params.set("status", memberStatus);
      if (memberRole) params.set("role", memberRole);
      params.set("limit", "50");
      const result = await api<{ members: OrganizationMember[]; total: number }>(
        `/api/organizations/${organizationId}/members${params.size ? `?${params}` : ""}`,
      );
      setMembers(result.members || []);
      setMemberTotal(result.total || 0);
    } catch (error) {
      setMembers([]);
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const loadOrganizationDetails = async (organizationId: string) => {
    await loadMembers(organizationId);
    try {
      const [invitationResult, auditResult, organizationResult] = await Promise.all([
        api<{ invitations: Array<{ id: string; email: string; role: string; status: string }> }>(`/api/organizations/${organizationId}/invitations`),
        api<{ events: Array<{ id: string; action: string; details: string; created_at: string | null }> }>(`/api/organizations/${organizationId}/audit`),
        api<{ organizations: Organization[] }>("/api/organizations"),
      ]);
      setInvitations(invitationResult.invitations || []);
      setAuditEvents(auditResult.events || []);
      const selected = organizationResult.organizations.find((organization) => organization.id === organizationId);
      if (selected) {
        setProfileName(selected.name);
        setProfileCountry(selected.country);
        setProfileType(selected.business_type || "business");
        setProfileDescription(selected.description || "");
      }
    } catch (error) {
      setInvitations([]);
      setAuditEvents([]);
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const load = async () => {
    setLoading(true);
    try {
      const result = await api<{ organizations: Organization[] }>("/api/organizations");
      setOrganizations(result.organizations || []);
      const nextSelected = selectedOrganizationId || result.organizations?.[0]?.id || "";
      if (nextSelected) {
        setSelectedOrganizationId(nextSelected);
        await loadOrganizationDetails(nextSelected);
      }
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { void load(); }, []);

  useEffect(() => registerBackHandler(() => {
    const previousOrganizationId = organizationHistory.current.pop();
    if (previousOrganizationId === undefined) return false;
    setSelectedOrganizationId(previousOrganizationId);
    if (previousOrganizationId) void loadOrganizationDetails(previousOrganizationId);
    return true;
  }, organizationHistory.current.length > 0), [loadOrganizationDetails, selectedOrganizationId]);

  const createOrganization = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!name.trim() || !slug.trim()) {
      onToast("Enter organization name and slug", true);
      return;
    }
    try {
      await api("/api/organizations", {
        method: "POST",
        body: { name: name.trim(), slug: slug.trim(), country: "KE" },
      });
      setName("");
      setSlug("");
      onToast("Organization created");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const acceptInvite = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!inviteToken.trim()) {
      onToast("Enter an organization invite token", true);
      return;
    }
    try {
      await api("/api/organizations/invitations/accept", {
        method: "POST",
        body: { token: inviteToken.trim() },
      });
      setInviteToken("");
      onToast("Organization invitation accepted");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const inviteMember = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!selectedOrganizationId || !inviteEmail.trim()) {
      onToast("Select an organization and enter an email address.", true);
      return;
    }
    try {
      await api(`/api/organizations/${selectedOrganizationId}/invitations`, {
        method: "POST",
        body: { email: inviteEmail.trim(), role: inviteRole, expires_in_days: 7 },
      });
      setInviteEmail("");
      onToast("Organization invitation created");
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const updateOrganizationProfile = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!selectedOrganizationId) return;
    try {
      await api(`/api/organizations/${selectedOrganizationId}`, {
        method: "PATCH",
        body: {
          name: profileName.trim(),
          country: profileCountry,
          business_type: profileType,
          description: profileDescription.trim(),
        },
      });
      onToast("Organization profile updated");
      await load();
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const cancelInvitation = async (invitationId: string) => {
    try {
      await api(`/api/organizations/${selectedOrganizationId}/invitations/${invitationId}/cancel`, { method: "POST" });
      onToast("Invitation cancelled");
      await loadOrganizationDetails(selectedOrganizationId);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const resendInvitation = async (invitation: { id: string; email: string; role: string }) => {
    try {
      await api(`/api/organizations/${selectedOrganizationId}/invitations/${invitation.id}/resend`, {
        method: "POST",
        body: { email: invitation.email, role: invitation.role, expires_in_days: 7 },
      });
      onToast("Invitation resent");
      await loadOrganizationDetails(selectedOrganizationId);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const transferOwnership = async (membershipId: string) => {
    if (!window.confirm("Transfer organization ownership? The previous owner will become an administrator.")) return;
    try {
      await api(`/api/organizations/${selectedOrganizationId}/ownership/transfer`, {
        method: "POST",
        body: { membership_id: membershipId, confirmation: "TRANSFER_OWNER" },
      });
      onToast("Organization ownership transferred");
      await loadOrganizationDetails(selectedOrganizationId);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const updateMemberStatus = async (membershipId: string, status: "active" | "suspended") => {
    try {
      await api(`/api/organizations/${selectedOrganizationId}/members/${membershipId}/status`, {
        method: "PATCH",
        body: { status },
      });
      onToast(status === "suspended" ? "Member suspended" : "Member activated");
      await loadOrganizationDetails(selectedOrganizationId);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const removeMember = async (membershipId: string) => {
    try {
      await api(`/api/organizations/${selectedOrganizationId}/members/${membershipId}`, { method: "DELETE" });
      onToast("Member removed; personal account retained");
      await loadOrganizationDetails(selectedOrganizationId);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  const updateMemberRole = async (membershipId: string, role: OrganizationMember["role"]) => {
    if (!selectedOrganizationId) return;
    if (role === "owner") {
      onToast("Owner role transfer is not available here.", true);
      return;
    }
    try {
      await api(`/api/organizations/${selectedOrganizationId}/members/${membershipId}`, {
        method: "PATCH",
        body: { role },
      });
      onToast("Member role updated");
      await loadOrganizationDetails(selectedOrganizationId);
    } catch (error) {
      onToast(error instanceof Error ? error.message : String(error), true);
    }
  };

  return (
    <div style={{ display: "grid", gap: 18 }}>
      <ScrollReveal>
        <h2 style={{ margin: 0 }}>Organisation &amp; Teams</h2>
        <p style={{ color: "var(--text-dim)", marginTop: 6 }}>
          Manage your business workspace, team members, roles and shared organizational activities.
        </p>
      </ScrollReveal>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 12 }}>
        <ScrollReveal><form onSubmit={createOrganization} style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14, display: "grid", gap: 8 }}>
          <h3 style={{ marginTop: 0 }}>Create Organization</h3>
          <input placeholder="Organization name" value={name} onChange={(event) => setName(event.target.value)} />
          <input placeholder="Slug" value={slug} onChange={(event) => setSlug(event.target.value)} />
          <button className="btn primary" type="submit">Create</button>
        </form></ScrollReveal>

        <ScrollReveal delayMs={80}><form onSubmit={acceptInvite} style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14, display: "grid", gap: 8 }}>
          <h3 style={{ marginTop: 0 }}>Accept Invitation</h3>
          <input placeholder="Organization invite token" value={inviteToken} onChange={(event) => setInviteToken(event.target.value)} />
          <button className="btn primary" type="submit">Accept</button>
        </form></ScrollReveal>
      </div>

      {loading ? (
        <p style={{ color: "var(--text-dim)" }}>Loading organizations...</p>
      ) : (
        <div style={{ display: "grid", gap: 12 }}>
          {organizations.length === 0 ? (
            <p style={{ color: "var(--text-dim)" }}>No organizations yet. Create or accept an organization workspace above.</p>
          ) : (
            <>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 10 }}>
                {organizations.map((organization) => (
                  <button
                    type="button"
                    key={organization.id}
                    onClick={() => {
                      if (selectedOrganizationId && selectedOrganizationId !== organization.id) {
                        organizationHistory.current.push(selectedOrganizationId);
                      }
                      setSelectedOrganizationId(organization.id);
                      void loadOrganizationDetails(organization.id);
                    }}
                    className="btn"
                    style={{ textAlign: "left", borderColor: selectedOrganizationId === organization.id ? "var(--accent)" : "var(--border)" }}
                  >
                    <strong>{organization.name}</strong>
                    <div style={{ color: "var(--text-dim)", fontSize: 12, marginTop: 4 }}>{organization.slug} · {organization.country}</div>
                  </button>
                ))}
              </div>

              {selectedOrganizationId && (
                <>
                <StickyScrollStage eyebrow="Active workspace" title="Members, roles and activity">
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 12 }}>
                  <div style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
                    <h3 style={{ marginTop: 0 }}>Business profile</h3>
                    <form onSubmit={updateOrganizationProfile} style={{ display: "grid", gap: 8 }}>
                      <input value={profileName} onChange={(event) => setProfileName(event.target.value)} placeholder="Organization name" />
                      <select value={profileCountry} onChange={(event) => setProfileCountry(event.target.value)}>
                        <option value="KE">Kenya</option>
                        <option value="UG">Uganda</option>
                        <option value="TZ">Tanzania</option>
                        <option value="RW">Rwanda</option>
                        <option value="ZA">South Africa</option>
                        <option value="NG">Nigeria</option>
                        <option value="US">United States</option>
                      </select>
                      <select value={profileType} onChange={(event) => setProfileType(event.target.value)}>
                        <option value="business">Business</option>
                        <option value="real_estate_agency">Real estate agency</option>
                        <option value="agency">Agency</option>
                        <option value="team">Team</option>
                        <option value="nonprofit">Nonprofit</option>
                      </select>
                      <textarea value={profileDescription} onChange={(event) => setProfileDescription(event.target.value)} placeholder="Business description" rows={3} />
                      <button type="submit" className="btn primary">Save profile</button>
                    </form>
                  </div>
                  <div style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
                    <h3 style={{ marginTop: 0 }}>Invite team member</h3>
                    <form onSubmit={inviteMember} style={{ display: "grid", gap: 8 }}>
                      <input type="email" placeholder="member@example.com" value={inviteEmail} onChange={(event) => setInviteEmail(event.target.value)} />
                      <select value={inviteRole} onChange={(event) => setInviteRole(event.target.value as OrganizationMember["role"])}>
                        <option value="member">Member</option>
                        <option value="manager">Manager</option>
                        <option value="admin">Admin</option>
                        <option value="viewer">Viewer</option>
                      </select>
                      <button type="submit" className="btn primary">Create invitation</button>
                    </form>
                  </div>

                  <div style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
                    <h3 style={{ marginTop: 0 }}>Members</h3>
                    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))", gap: 8, marginBottom: 10 }}>
                      <input value={memberSearch} onChange={(event) => setMemberSearch(event.target.value)} placeholder="Search member email" />
                      <select value={memberStatus} onChange={(event) => setMemberStatus(event.target.value)}>
                        <option value="">All statuses</option>
                        <option value="active">Active</option>
                        <option value="suspended">Suspended</option>
                      </select>
                      <select value={memberRole} onChange={(event) => setMemberRole(event.target.value)}>
                        <option value="">All roles</option>
                        <option value="owner">Owner</option>
                        <option value="admin">Admin</option>
                        <option value="manager">Manager</option>
                        <option value="member">Member</option>
                        <option value="viewer">Viewer</option>
                      </select>
                      <button type="button" className="btn" onClick={() => void loadMembers(selectedOrganizationId)}>Apply filters</button>
                    </div>
                    <small style={{ color: "var(--text-dim)", display: "block", marginBottom: 8 }}>{memberTotal} member(s)</small>
                    {members.length === 0 ? (
                      <p style={{ color: "var(--text-dim)" }}>No members returned.</p>
                    ) : (
                      <div style={{ display: "grid", gap: 8 }}>
                        {members.map((member) => (
                          <div key={member.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                            <div>
                              <strong style={{ fontSize: 13 }}>{member.email || member.user_id.slice(0, 12)}</strong>
                              <div style={{ color: "var(--text-dim)", fontSize: 11 }}>{member.status}</div>
                            </div>
                            {member.role === "owner" ? (
                              <strong>Owner</strong>
                            ) : (
                              <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                                <select
                                  aria-label={`Role for ${member.user_id}`}
                                  value={member.role}
                                  onChange={(event) => void updateMemberRole(member.id, event.target.value as OrganizationMember["role"])}
                                >
                                  <option value="admin">Admin</option>
                                  <option value="manager">Manager</option>
                                  <option value="member">Member</option>
                                  <option value="viewer">Viewer</option>
                                </select>
                                <button type="button" className="btn small" onClick={() => void updateMemberStatus(member.id, member.status === "suspended" ? "active" : "suspended")}>
                                  {member.status === "suspended" ? "Activate" : "Suspend"}
                                </button>
                                <button type="button" className="btn small" onClick={() => void removeMember(member.id)}>Remove</button>
                                <button type="button" className="btn small" onClick={() => void transferOwnership(member.id)}>Make owner</button>
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                  <div style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
                    <h3 style={{ marginTop: 0 }}>Invitations</h3>
                    {invitations.length === 0 ? (
                      <p style={{ color: "var(--text-dim)" }}>No invitations.</p>
                    ) : (
                      <div style={{ display: "grid", gap: 8 }}>
                        {invitations.map((invitation) => (
                          <div key={invitation.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                            <div>
                              <strong>{invitation.email}</strong>
                              <div style={{ color: "var(--text-dim)", fontSize: 12 }}>{invitation.role} · {invitation.status}</div>
                            </div>
                            {invitation.status === "pending" && (
                              <button type="button" className="btn small" onClick={() => void cancelInvitation(invitation.id)}>Cancel</button>
                            )}
                            {(invitation.status === "revoked" || invitation.status === "expired") && (
                              <button type="button" className="btn small" onClick={() => void resendInvitation(invitation)}>Resend</button>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                  <div style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14 }}>
                    <h3 style={{ marginTop: 0 }}>Activity audit</h3>
                    {auditEvents.length === 0 ? (
                      <p style={{ color: "var(--text-dim)" }}>No organization activity recorded.</p>
                    ) : (
                      <div style={{ display: "grid", gap: 7, maxHeight: 260, overflowY: "auto" }}>
                        {auditEvents.map((event) => (
                          <div key={event.id} style={{ borderBottom: "1px solid var(--border)", paddingBottom: 7 }}>
                            <strong style={{ fontSize: 12 }}>{event.action}</strong>
                            <div style={{ color: "var(--text-dim)", fontSize: 12 }}>{event.details}</div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
                </StickyScrollStage>
                <div aria-hidden="true" style={{ height: 180 }} />
                </>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
