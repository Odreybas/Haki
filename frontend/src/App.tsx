import { FormEvent, useEffect, useState } from "react";
import CaseWorkspace from "./CaseWorkspace";

type Profile = {
  id: number;
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  role: string;
  can_manage_accounts: boolean;
  can_manage_system_administrators: boolean;
};

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ??
  (import.meta.env.DEV ? "http://127.0.0.1:8000" : "");

async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("Content-Type", "application/json");
  const response = await fetch(`${API_BASE_URL}${path}`, { ...options, headers });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : Object.values(data).flat().join(" ") || "Request failed",
    );
  }
  return data as T;
}

export default function App() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [mode, setMode] = useState<"login" | "register">("login");
  const [language, setLanguage] = useState<"en" | "sw">("en");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [invitationToken, setInvitationToken] = useState(() => {
    if (window.location.pathname !== "/accept-invitation") return "";
    const token = new URLSearchParams(window.location.hash.slice(1)).get("token") || "";
    window.history.replaceState(null, "", "/accept-invitation");
    return token;
  });
  const [invitationStatus, setInvitationStatus] = useState("");

  useEffect(() => {
    if (!localStorage.getItem("haki_access")) return;
    apiRequest<Profile>("/api/auth/me/", {
      headers: { Authorization: `Bearer ${localStorage.getItem("haki_access")}` },
    })
      .then(setProfile)
      .catch(() => {
        localStorage.removeItem("haki_access");
        localStorage.removeItem("haki_refresh");
      });
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    const form = Object.fromEntries(new FormData(event.currentTarget).entries());
    try {
      if (mode === "register") {
        await apiRequest<Record<string, unknown>>("/api/auth/register/", {
          method: "POST",
          body: JSON.stringify(form),
        });
      }
      const tokens = await apiRequest<{ access: string; refresh: string }>("/api/auth/token/", {
        method: "POST",
        body: JSON.stringify({ username: form.username, password: form.password }),
      });
      localStorage.setItem("haki_access", tokens.access);
      localStorage.setItem("haki_refresh", tokens.refresh);
      const authenticated = await apiRequest<Profile>("/api/auth/me/", {
        headers: { Authorization: `Bearer ${tokens.access}` },
      });
      setProfile(authenticated);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Authentication failed");
    } finally {
      setBusy(false);
    }
  }

  async function acceptInvitation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!invitationToken) {
      setError("This invitation link is missing its token. Ask your administrator for a new link.");
      return;
    }
    setBusy(true);
    setError("");
    const form = Object.fromEntries(new FormData(event.currentTarget).entries());
    try {
      const result = await apiRequest<{ detail: string }>(
        "/api/auth/invitations/accept/",
        {
          method: "POST",
          body: JSON.stringify({ ...form, token: invitationToken }),
        },
      );
      setInvitationStatus(result.detail);
      setInvitationToken("");
      window.history.replaceState(null, "", "/");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to activate account");
    } finally {
      setBusy(false);
    }
  }

  function logout() {
    const refresh = localStorage.getItem("haki_refresh");
    if (refresh) {
      apiRequest<Record<string, unknown>>("/api/auth/logout/", {
        method: "POST",
        headers: { Authorization: `Bearer ${localStorage.getItem("haki_access")}` },
        body: JSON.stringify({ refresh }),
      }).catch(() => undefined);
    }
    localStorage.removeItem("haki_access");
    localStorage.removeItem("haki_refresh");
    setProfile(null);
  }

  if (invitationToken || window.location.pathname === "/accept-invitation") {
    return (
      <main className="haki-auth-page">
        <div className="haki-auth-top">
          <div className="haki-brand"><div className="haki-brand-mark">H</div><div><strong>HAKI</strong><small>Account activation</small></div></div>
        </div>
        <section className="haki-auth-card haki-invitation-accept">
          <span className="haki-eyebrow">SECURE ACCOUNT SETUP</span>
          <h2>Activate your HAKI account</h2>
          <p className="haki-muted">Choose a username and password. This invitation can only be used once.</p>
          {invitationStatus ? (
            <div className="haki-admin-notice">
              <p>{invitationStatus}</p>
              <button className="haki-primary-button" onClick={() => window.location.assign("/")}>Go to sign in</button>
            </div>
          ) : (
            <form className="haki-auth-form" onSubmit={(event) => void acceptInvitation(event)}>
              <label>Username<input name="username" autoComplete="username" required /></label>
              <label>Password<input name="password" type="password" autoComplete="new-password" minLength={8} required /></label>
              {error && <p className="haki-auth-error">{error}</p>}
              <button className="haki-primary-button full" disabled={busy}>{busy ? "Activating…" : "Activate account"}</button>
            </form>
          )}
        </section>
      </main>
    );
  }

  if (profile) {
    return (
      <CaseWorkspace
        profile={profile}
        language={language}
        onLanguageChange={() => setLanguage((current) => current === "en" ? "sw" : "en")}
        onLogout={logout}
      />
    );
  }

  return (
    <main className="haki-auth-page">
      <div className="haki-auth-top">
        <div className="haki-brand">
          <div className="haki-brand-mark">H</div>
          <div><strong>HAKI</strong><small>ACC case workspace</small></div>
        </div>
        <button className="haki-text-button" onClick={() => setLanguage((current) => current === "en" ? "sw" : "en")}>
          {language === "en" ? "English / Kiswahili" : "Kiswahili / English"}
        </button>
      </div>
      <div className="haki-auth-grid">
        <section className="haki-auth-intro">
          <span className="haki-eyebrow">ADVOCATES COMPLAINTS COMMISSION · KENYA</span>
          <h1>Every complaint, with a clear path to resolution.</h1>
          <p>Securely manage complaints, evidence, case activity and accountable next steps in one workspace.</p>
          <div className="haki-auth-points"><span>✓ Role-based case access</span><span>✓ Traceable case activity</span><span>✓ Human-reviewed AI assistance</span></div>
        </section>
        <section className="haki-auth-card">
          <div className="haki-auth-tabs">
            <button className={mode === "login" ? "active" : ""} onClick={() => setMode("login")}>Sign in</button>
            <button className={mode === "register" ? "active" : ""} onClick={() => setMode("register")}>Create complainant account</button>
          </div>
          <h2>{mode === "login" ? "Welcome back" : "Register a complainant account"}</h2>
          <p className="haki-muted">Use your HAKI account credentials to continue.</p>
          <form className="haki-auth-form" onSubmit={(event) => void submit(event)}>
            {mode === "register" && (
              <>
                <label>First name<input name="first_name" autoComplete="given-name" /></label>
                <label>Last name<input name="last_name" autoComplete="family-name" /></label>
                <label>Email<input name="email" type="email" autoComplete="email" required /></label>
              </>
            )}
            <label>Username<input name="username" autoComplete="username" required /></label>
            <label>Password<input name="password" type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} required /></label>
            {error && <p className="haki-auth-error">{error}</p>}
            <button className="haki-primary-button full" disabled={busy}>{busy ? "Please wait…" : mode === "login" ? "Sign in securely" : "Create account"}</button>
          </form>
          <p className="haki-auth-foot">Public registration creates complainant accounts only. Staff roles are provisioned by ACC administrators.</p>
          {invitationStatus && <p className="haki-admin-notice">{invitationStatus}</p>}
        </section>
      </div>
    </main>
  );
}
