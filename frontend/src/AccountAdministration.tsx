import { FormEvent, useEffect, useState } from "react";

type UserProfile = {
  id: number;
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  role: string;
  can_manage_system_administrators: boolean;
};

type ManagedUser = {
  id: number;
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  role: string;
  is_active: boolean;
  is_superuser: boolean;
  date_joined: string;
};

type Invitation = {
  id: number;
  email: string;
  role: string;
  invited_by_name: string;
  created_at: string;
  expires_at: string;
  accepted_at: string | null;
  revoked_at: string | null;
  status: string;
  accept_url?: string;
  delivery?: string;
};

type Props = {
  profile: UserProfile;
};

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ??
  (import.meta.env.DEV ? "http://127.0.0.1:8000" : "");

const roleLabels: Record<string, string> = {
  complainant: "Complainant",
  advocate: "Advocate",
  acc_officer: "ACC Officer",
  intake_officer: "Intake Officer",
  investigating_officer: "Investigating Officer",
  mediator: "Mediator / Reconciliation Officer",
  legal_officer: "Legal / Prosecuting Officer",
  commissioner: "Commissioner",
  secretary: "Secretary / ACC Administrator",
  system_administrator: "System Administrator",
  oversight_reader: "Oversight Reader",
};

async function adminRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("Content-Type", "application/json");
  const token = localStorage.getItem("haki_access");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(`${API_BASE_URL}${path}`, { ...options, headers });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message = typeof data.detail === "string"
      ? data.detail
      : Object.values(data).flat().join(" ") || "Request failed";
    throw new Error(message);
  }
  return data as T;
}

function dateLabel(value: string) {
  return new Date(value).toLocaleString();
}

export default function AccountAdministration({ profile }: Props) {
  const [users, setUsers] = useState<ManagedUser[]>([]);
  const [invitations, setInvitations] = useState<Invitation[]>([]);
  const [acceptUrl, setAcceptUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const refresh = async () => {
    const [userRows, invitationRows] = await Promise.all([
      adminRequest<ManagedUser[]>("/api/auth/admin/users/"),
      adminRequest<Invitation[]>("/api/auth/admin/invitations/"),
    ]);
    setUsers(userRows);
    setInvitations(invitationRows);
  };

  useEffect(() => {
    refresh().catch((requestError: unknown) =>
      setError(requestError instanceof Error ? requestError.message : "Unable to load accounts"),
    );
  }, []);

  async function createInvitation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const payload = Object.fromEntries(new FormData(form).entries());
    setBusy(true);
    setError("");
    setNotice("");
    setAcceptUrl("");
    try {
      const invitation = await adminRequest<Invitation>("/api/auth/admin/invitations/", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setAcceptUrl(invitation.accept_url || "");
      setNotice("Invitation created. Copy and share the link securely; HAKI has not emailed it.");
      form.reset();
      await refresh();
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to create invitation");
    } finally {
      setBusy(false);
    }
  }

  async function changeRole(user: ManagedUser, role: string) {
    const notes = window.prompt(`Reason for changing ${user.username}'s role:`);
    if (notes === null) return;
    if (!notes.trim()) {
      setError("Enter a reason to change an account role.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await adminRequest(`/api/auth/admin/users/${user.id}/role/`, {
        method: "POST",
        body: JSON.stringify({ role, notes }),
      });
      await refresh();
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to change role");
    } finally {
      setBusy(false);
    }
  }

  async function changeActive(user: ManagedUser) {
    const nextActive = !user.is_active;
    const notes = window.prompt(
      nextActive ? "Reason for reactivating this account:" : "Reason for suspending this account:",
    );
    if (notes === null) return;
    if (!notes.trim()) {
      setError("Enter a reason to change account status.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await adminRequest(`/api/auth/admin/users/${user.id}/active/`, {
        method: "POST",
        body: JSON.stringify({ is_active: nextActive, notes }),
      });
      await refresh();
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to update account status");
    } finally {
      setBusy(false);
    }
  }

  async function revokeInvitation(invitation: Invitation) {
    setBusy(true);
    setError("");
    try {
      await adminRequest(`/api/auth/admin/invitations/${invitation.id}/revoke/`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      await refresh();
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to revoke invitation");
    } finally {
      setBusy(false);
    }
  }

  async function copyInvitationLink() {
    try {
      await navigator.clipboard.writeText(acceptUrl);
      setNotice("Invitation link copied.");
    } catch {
      setError("Could not copy the link. Select and copy it manually.");
    }
  }

  const invitationRoles = Object.entries(roleLabels).filter(
    ([role]) => role !== "system_administrator" || profile.can_manage_system_administrators,
  );
  const assignableRoles = Object.entries(roleLabels).filter(
    ([role]) => role !== "system_administrator" || profile.can_manage_system_administrators,
  );

  return (
    <div className="haki-account-admin">
      <section className="haki-panel">
        <div className="haki-panel-heading">
          <div><span className="haki-eyebrow">ACCOUNT PROVISIONING</span><h3>Invite a user</h3></div>
          <span className="haki-muted">Expiry follows system configuration</span>
        </div>
        <form className="haki-invitation-form" onSubmit={(event) => void createInvitation(event)}>
          <label>Email<input className="haki-input" name="email" type="email" required /></label>
          <label>Role
            <select className="haki-input" name="role" required defaultValue="advocate">
              {invitationRoles.map(([value, label]) => <option value={value} key={value}>{label}</option>)}
            </select>
          </label>
          <label>First name<input className="haki-input" name="first_name" /></label>
          <label>Last name<input className="haki-input" name="last_name" /></label>
          <button className="haki-primary-button" disabled={busy}>{busy ? "Creating…" : "Create invitation"}</button>
        </form>
        {acceptUrl && (
          <div className="haki-invitation-link">
            <label>One-time activation link<input className="haki-input" readOnly value={acceptUrl} /></label>
            <button className="haki-secondary-button" onClick={() => void copyInvitationLink()}>Copy link</button>
          </div>
        )}
      </section>

      <section className="haki-panel">
        <div className="haki-panel-heading"><h3>Accounts</h3><span className="haki-muted">{users.length} total</span></div>
        <div className="haki-admin-table-wrap">
          <table className="haki-admin-table">
            <thead><tr><th>User</th><th>Email</th><th>Role</th><th>Status</th><th>Account action</th></tr></thead>
            <tbody>{users.map((user) => (
              <tr key={user.id}>
                <td>{user.first_name || user.last_name ? `${user.first_name} ${user.last_name}`.trim() : user.username}</td>
                <td>{user.email}</td>
                <td>
                  {user.id === profile.id || (user.role === "system_administrator" && !profile.can_manage_system_administrators) ? (
                    roleLabels[user.role] || user.role
                  ) : (
                    <select
                      className="haki-input"
                      value={user.role}
                      disabled={busy}
                      aria-label={`Role for ${user.username}`}
                      onChange={(event) => void changeRole(user, event.target.value)}
                    >
                      {assignableRoles.map(([value, label]) => <option value={value} key={value}>{label}</option>)}
                    </select>
                  )}
                  {user.is_superuser && <small className="haki-admin-flag">Django superuser</small>}
                </td>
                <td><span className={`haki-account-status ${user.is_active ? "active" : "inactive"}`}>{user.is_active ? "Active" : "Suspended"}</span></td>
                <td>
                  {user.id === profile.id || (user.is_superuser && !profile.can_manage_system_administrators) ? (
                    <span className="haki-muted">Protected</span>
                  ) : (
                    <button className={user.is_active ? "haki-danger-button" : "haki-secondary-button"} disabled={busy} onClick={() => void changeActive(user)}>
                      {user.is_active ? "Suspend" : "Reactivate"}
                    </button>
                  )}
                </td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      </section>

      <section className="haki-panel">
        <div className="haki-panel-heading"><h3>Invitations</h3><span className="haki-muted">{invitations.length} total</span></div>
        <div className="haki-admin-table-wrap">
          <table className="haki-admin-table">
            <thead><tr><th>Email</th><th>Role</th><th>Invited by</th><th>Created</th><th>Expires</th><th>Status</th><th /></tr></thead>
            <tbody>{invitations.map((invitation) => (
              <tr key={invitation.id}>
                <td>{invitation.email}</td>
                <td>{roleLabels[invitation.role] || invitation.role}</td>
                <td>{invitation.invited_by_name}</td>
                <td>{dateLabel(invitation.created_at)}</td>
                <td>{dateLabel(invitation.expires_at)}</td>
                <td>{invitation.status}</td>
                <td>{invitation.status === "pending" && (
                  <button className="haki-danger-button" disabled={busy} onClick={() => void revokeInvitation(invitation)}>Revoke</button>
                )}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      </section>

      {error && <div className="haki-toast-error">{error}<button onClick={() => setError("")}>×</button></div>}
      {notice && <p className="haki-admin-notice">{notice}</p>}
    </div>
  );
}
