import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import AccountAdministration from "./AccountAdministration";

type UserProfile = {
  id: number;
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  role: string;
  can_manage_accounts: boolean;
  can_manage_system_administrators: boolean;
};

type CaseDocument = {
  id: number;
  file: string;
  original_name: string;
  category: string;
  description: string;
  created_at: string;
};

type TimelineEntry = {
  stage: string;
  status: string;
  action: string;
  actor_name: string;
  notes: string;
  created_at: string;
};

type CaseRecord = {
  id: number;
  reference: string;
  title: string;
  narrative: string;
  status: string;
  handling_lane: string;
  classification: string;
  complainant_name: string;
  advocate_name: string;
  assigned_to_name: string;
  evidence: CaseDocument[];
  stage_history: TimelineEntry[];
};

type AssistantMessage = {
  id: number;
  sender: "user" | "assistant";
  body: string;
  source_references: Array<{ type: string; id: number; name?: string; reference?: string }>;
  created_at: string;
};

type SuggestedAction = {
  id: number;
  kind: string;
  title: string;
  payload: { title?: string; description?: string; due_at?: string | null; items?: string[] };
  source_references: Array<{ type: string; id: number; name?: string }>;
  status: string;
};

type CaseTask = {
  id: number;
  complaint_reference: string;
  title: string;
  description: string;
  owner_name: string;
  due_at: string | null;
  status: string;
};

type CaseAssignment = {
  id: number;
  assignee_name: string;
  assignment_role: string;
  assigned_by_name: string;
  is_active: boolean;
  notes: string;
  assigned_at: string;
  ended_by_name: string | null;
  ended_at: string | null;
  end_reason: string;
};

type AssignableStaff = {
  id: number;
  username: string;
  first_name: string;
  last_name: string;
  role: string;
};

type Props = {
  profile: UserProfile;
  language: "en" | "sw";
  onLanguageChange: () => void;
  onLogout: () => void;
};

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ??
  (import.meta.env.DEV ? "http://127.0.0.1:8000" : "");

const assignmentRoleLabels: Record<string, string> = {
  intake: "Intake",
  investigation: "Investigation",
  reconciliation: "Reconciliation",
  legal_review: "Legal review",
  commissioner_review: "Commissioner review",
};

const assignmentUserRoles: Record<string, string> = {
  intake: "intake_officer",
  investigation: "investigating_officer",
  reconciliation: "mediator",
  legal_review: "legal_officer",
  commissioner_review: "commissioner",
};

const labels = {
  en: {
    dashboard: "Dashboard",
    cases: "Cases",
    entities: "Entities",
    tasks: "Tasks",
    activity: "Activity",
    reports: "Reports",
    settings: "Settings",
    workspace: "Case workspace",
    assistant: "Case assistant",
    documents: "Documents",
    timeline: "Timeline",
    overview: "Overview",
    send: "Send",
    placeholder: "Ask about this complaint, its documents, activity or next steps…",
    newComplaint: "Register a complaint",
    noCases: "No cases are available for this account.",
    review: "Human review required · mock assistant",
    evidence: "Supporting evidence",
    upload: "Add document",
    askFirst: "Ask a question to explore this case.",
    submit: "Submit complaint",
  },
  sw: {
    dashboard: "Dashibodi",
    cases: "Kesi",
    entities: "Wahusika",
    tasks: "Kazi",
    activity: "Shughuli",
    reports: "Ripoti",
    settings: "Mipangilio",
    workspace: "Nafasi ya kesi",
    assistant: "Msaidizi wa kesi",
    documents: "Nyaraka",
    timeline: "Ratiba",
    overview: "Muhtasari",
    send: "Tuma",
    placeholder: "Uliza kuhusu malalamiko, nyaraka, shughuli au hatua zinazofuata…",
    newComplaint: "Sajili malalamiko",
    noCases: "Hakuna kesi zinazopatikana kwa akaunti hii.",
    review: "Ukaguzi wa binadamu unahitajika · msaidizi wa majaribio",
    evidence: "Ushahidi",
    upload: "Ongeza waraka",
    askFirst: "Uliza swali ili kuchunguza kesi hii.",
    submit: "Wasilisha malalamiko",
  },
};

async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  if (!(options.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const accessToken = localStorage.getItem("haki_access");
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  const response = await fetch(`${API_BASE_URL}${path}`, { ...options, headers });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message =
      typeof data.detail === "string"
        ? data.detail
        : Object.values(data).flat().join(" ") || "Request failed";
    throw new Error(message);
  }
  return data as T;
}

function dateLabel(value: string) {
  return new Date(value).toLocaleString();
}

export default function CaseWorkspace({
  profile,
  language,
  onLanguageChange,
  onLogout,
}: Props) {
  const t = labels[language];
  const [complaints, setComplaints] = useState<CaseRecord[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [selectedCase, setSelectedCase] = useState<CaseRecord | null>(null);
  const [messages, setMessages] = useState<AssistantMessage[]>([]);
  const [actions, setActions] = useState<SuggestedAction[]>([]);
  const [tasks, setTasks] = useState<CaseTask[]>([]);
  const [assignments, setAssignments] = useState<CaseAssignment[]>([]);
  const [assignableStaff, setAssignableStaff] = useState<AssignableStaff[]>([]);
  const [assignmentRole, setAssignmentRole] = useState("intake");
  const [section, setSection] = useState("cases");
  const [tab, setTab] = useState("overview");
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [editingActionId, setEditingActionId] = useState<number | null>(null);

  const canUseAssistant = [
    "acc_officer",
    "intake_officer",
    "investigating_officer",
    "mediator",
    "legal_officer",
    "commissioner",
    "secretary",
  ].includes(profile.role);
  const canManageCase = profile.role === "acc_officer";
  const canManageAssignments = ["acc_officer", "secretary"].includes(profile.role);
  const text = useMemo(() => query.trim().toLowerCase(), [query]);
  const visibleCases = complaints.filter((item) =>
    !text ||
    `${item.reference} ${item.title} ${item.advocate_name} ${item.status}`
      .toLowerCase()
      .includes(text),
  );
  const refreshCases = useCallback(async () => {
    setComplaints(await apiRequest<CaseRecord[]>("/api/complaints/"));
  }, []);

  const openCase = useCallback(async (caseId: number) => {
    setSelectedId(caseId);
    setTab("overview");
    setError("");
    try {
      const [caseRecord, conversation] = await Promise.all([
        apiRequest<CaseRecord>(`/api/complaints/${caseId}/`),
        canUseAssistant
          ? apiRequest<{
              messages: AssistantMessage[];
              proposed_actions: SuggestedAction[];
            }>(`/api/complaints/${caseId}/assistant/`)
          : Promise.resolve({ messages: [], proposed_actions: [] }),
      ]);
      setSelectedCase(caseRecord);
      setMessages(conversation.messages);
      setActions(conversation.proposed_actions);
      setAssignments(
        canManageAssignments
          ? await apiRequest<CaseAssignment[]>(`/api/complaints/${caseId}/assignments/`)
          : [],
      );
      if (canUseAssistant) {
        setTasks(await apiRequest<CaseTask[]>(`/api/tasks/?complaint=${caseId}`));
      }
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to open case");
    }
  }, [canManageAssignments, canManageCase, canUseAssistant]);

  useEffect(() => {
    refreshCases().catch((requestError: unknown) =>
      setError(requestError instanceof Error ? requestError.message : "Unable to load cases"),
    );
  }, [refreshCases]);

  useEffect(() => {
    if (section !== "tasks" || !canUseAssistant) return;
    apiRequest<CaseTask[]>("/api/tasks/")
      .then(setTasks)
      .catch((requestError: unknown) =>
        setError(requestError instanceof Error ? requestError.message : "Unable to load tasks"),
      );
  }, [canUseAssistant, section]);

  useEffect(() => {
    if (!canManageAssignments) return;
    apiRequest<AssignableStaff[]>("/api/assignable-staff/")
      .then(setAssignableStaff)
      .catch((requestError: unknown) =>
        setError(requestError instanceof Error ? requestError.message : "Unable to load case team"),
      );
  }, [canManageAssignments]);

  async function submitAssignment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedCase) return;
    const formData = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      await apiRequest(`/api/complaints/${selectedCase.id}/assignments/`, {
        method: "POST",
        body: JSON.stringify({
          assignee: Number(formData.get("assignee")),
          assignment_role: assignmentRole,
          notes: String(formData.get("notes") || ""),
        }),
      });
      setAssignments(
        await apiRequest<CaseAssignment[]>(`/api/complaints/${selectedCase.id}/assignments/`),
      );
      event.currentTarget.reset();
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to assign team member");
    } finally {
      setBusy(false);
    }
  }

  async function endAssignment(event: FormEvent<HTMLFormElement>, assignmentId: number) {
    event.preventDefault();
    if (!selectedCase) return;
    const formData = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      await apiRequest(
        `/api/complaints/${selectedCase.id}/assignments/${assignmentId}/end/`,
        {
          method: "POST",
          body: JSON.stringify({ end_reason: formData.get("end_reason") }),
        },
      );
      setAssignments(
        await apiRequest<CaseAssignment[]>(`/api/complaints/${selectedCase.id}/assignments/`),
      );
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to end assignment");
    } finally {
      setBusy(false);
    }
  }

  async function sendQuestion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedCase || !question.trim()) return;
    setBusy(true);
    setError("");
    try {
      const response = await apiRequest<{
        user_message: AssistantMessage;
        assistant_message: AssistantMessage;
        proposed_actions: SuggestedAction[];
      }>(`/api/complaints/${selectedCase.id}/assistant/`, {
        method: "POST",
        body: JSON.stringify({ message: question }),
      });
      setMessages((items) => [...items, response.user_message, response.assistant_message]);
      setActions((items) => [...items, ...response.proposed_actions]);
      setQuestion("");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Assistant request failed");
    } finally {
      setBusy(false);
    }
  }

  async function reviewAction(
    action: SuggestedAction,
    decision: "accept" | "edit" | "reject",
    editedPayload?: SuggestedAction["payload"],
  ) {
    if (!selectedCase) return;
    setBusy(true);
    setError("");
    try {
      const updated = await apiRequest<SuggestedAction>(
        `/api/complaints/${selectedCase.id}/assistant/actions/${action.id}/review/`,
        {
          method: "POST",
          body: JSON.stringify({
            decision,
            ...(editedPayload ? { payload: editedPayload } : {}),
            review_notes: decision === "edit" ? "Edited by authorised reviewer." : "",
          }),
        },
      );
      setActions((items) => items.map((item) => item.id === updated.id ? updated : item));
      setEditingActionId(null);
      if (decision === "accept" && action.kind === "task") {
        setTasks(await apiRequest<CaseTask[]>(`/api/tasks/?complaint=${selectedCase.id}`));
      }
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to update suggestion");
    } finally {
      setBusy(false);
    }
  }

  async function uploadDocument(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedCase) return;
    setBusy(true);
    setError("");
    try {
      await apiRequest(`/api/complaints/${selectedCase.id}/evidence/`, {
        method: "POST",
        body: new FormData(event.currentTarget),
      });
      event.currentTarget.reset();
      await openCase(selectedCase.id);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  }

  async function submitComplaint(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await apiRequest("/api/complaints/", {
        method: "POST",
        body: JSON.stringify(Object.fromEntries(new FormData(event.currentTarget).entries())),
      });
      event.currentTarget.reset();
      await refreshCases();
      setSection("Cases");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to submit complaint");
    } finally {
      setBusy(false);
    }
  }

  async function runCaseAction(path: string, body: Record<string, unknown>) {
    if (!selectedCase) return;
    setBusy(true);
    setError("");
    try {
      await apiRequest(path, { method: "POST", body: JSON.stringify(body) });
      await openCase(selectedCase.id);
      await refreshCases();
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Action failed");
    } finally {
      setBusy(false);
    }
  }

  const navItems = [
    { id: "dashboard", name: t.dashboard, icon: "◫" },
    { id: "cases", name: t.cases, icon: "▤" },
    { id: "entities", name: t.entities, icon: "◎" },
    ...(canUseAssistant ? [{ id: "tasks", name: t.tasks, icon: "☑" }] : []),
    { id: "activity", name: t.activity, icon: "◷" },
    { id: "reports", name: t.reports, icon: "▥" },
    { id: "settings", name: t.settings, icon: "⚙" },
  ];
  const caseTabs = [
    { id: "overview", label: t.overview },
    { id: "documents", label: t.documents },
    { id: "timeline", label: t.timeline },
    ...(canUseAssistant ? [{ id: "tasks", label: t.tasks }] : []),
    { id: "assistant", label: "AI Workspace" },
  ];

  return (
    <div className="haki-app-shell">
      <aside className="haki-sidebar">
        <div className="haki-brand">
          <div className="haki-brand-mark">H</div>
          <div><strong>HAKI</strong><small>ACC case workspace</small></div>
        </div>
        <div className="haki-nav-label">WORKSPACE</div>
        <nav className="haki-nav">
          {navItems.map((item) => (
            <button
              className={`haki-nav-item ${section === item.id ? "active" : ""}`}
              key={item.id}
              data-nav-label={item.name}
              aria-label={item.name}
              title={item.name}
              onClick={() => setSection(item.id)}
            >
              <span>{item.icon}</span>{item.name}
              {item.id === "cases" && complaints.length > 0 && (
                <small>{complaints.length}</small>
              )}
            </button>
          ))}
        </nav>
        <div className="haki-sidebar-foot">
          <div className="haki-avatar">{profile.username.slice(0, 1).toUpperCase()}</div>
          <div className="haki-user-label">
            <strong>{profile.first_name || profile.username}</strong>
            <small>{profile.role.replaceAll("_", " ")}</small>
          </div>
          <button className="haki-icon-button" title="Sign out" onClick={onLogout}>↪</button>
        </div>
      </aside>

      <main className="haki-main">
        <header className="haki-topbar">
          <div>
            <span className="haki-crumb">ACC</span>
            <span className="haki-crumb-sep">/</span>
            <strong>{section}</strong>
            {selectedCase && section === "cases" && (
              <>
                <span className="haki-crumb-sep">/</span>
                <span className="haki-current-case">{selectedCase.reference}</span>
              </>
            )}
          </div>
          <div className="haki-top-actions">
            <span className="haki-role-chip">{profile.role.replaceAll("_", " ")}</span>
            <button className="haki-text-button" onClick={onLanguageChange}>
              {language === "en" ? "EN / SW" : "SW / EN"}
            </button>
          </div>
        </header>

        {section === "cases" && (
          <div className="haki-case-layout">
            <aside className="haki-case-list">
              <div className="haki-list-heading">
                <div>
                  <span className="haki-eyebrow">CASE REGISTER</span>
                  <h1>{t.cases}</h1>
                </div>
                {profile.role === "complainant" && (
                  <button className="haki-primary-button compact" onClick={() => setSection("dashboard")}>+ New</button>
                )}
              </div>
              <label className="haki-search">
                <span>⌕</span>
                <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search reference, title…" />
              </label>
              <div className="haki-filter-row">
                <button className="selected">All cases</button>
                <button>Open</button>
                <button>Closed</button>
              </div>
              <div className="haki-case-cards">
                {visibleCases.map((item) => (
                  <button
                    className={`haki-case-card ${selectedId === item.id ? "selected" : ""}`}
                    key={item.id}
                    onClick={() => void openCase(item.id)}
                  >
                    <div className="haki-case-card-top">
                      <span>{item.reference}</span><i className={`status-dot ${item.status === "closed" ? "closed" : ""}`} />
                    </div>
                    <strong>{item.title}</strong>
                    <small>{item.advocate_name || "Advocate not linked"}</small>
                    <div className="haki-case-card-foot">
                      <span>{item.status.replaceAll("_", " ")}</span>
                      <span>{item.handling_lane?.replaceAll("_", " ") || "Unscreened"}</span>
                    </div>
                  </button>
                ))}
                {visibleCases.length === 0 && <p className="haki-empty">{t.noCases}</p>}
              </div>
            </aside>

            {selectedCase ? (
              <section className="haki-workspace">
                <div className="haki-workspace-heading">
                  <div>
                    <div className="haki-case-ref">{selectedCase.reference} <span className="haki-status-pill">{selectedCase.status}</span></div>
                    <h2>{selectedCase.title}</h2>
                    <p>{selectedCase.complainant_name} <span>·</span> {selectedCase.advocate_name || "Advocate not linked"}</p>
                  </div>
                  <div className="haki-case-actions">
                    <button className="haki-secondary-button" onClick={() => setTab("documents")}>Documents</button>
                    <button className="haki-primary-button" onClick={() => setTab("assistant")}>✦ Ask assistant</button>
                  </div>
                </div>
                <div className="haki-tabbar">
                  {caseTabs.map((item) => (
                    <button className={tab === item.id ? "active" : ""} key={item.id} onClick={() => setTab(item.id)}>{item.label}</button>
                  ))}
                </div>
                <div className={`haki-workspace-content ${tab === "assistant" ? "assistant-focus" : ""}`}>
                  <section className="haki-case-content">
                    {tab === "overview" && (
                      <>
                        <div className="haki-panel">
                          <div className="haki-panel-heading"><h3>Case overview</h3><span className="haki-muted">{selectedCase.status}</span></div>
                          <p className="haki-narrative">{selectedCase.narrative}</p>
                          <div className="haki-fact-grid">
                            <div><small>Handling lane</small><strong>{selectedCase.handling_lane?.replaceAll("_", " ") || "Pending screening"}</strong></div>
                            <div><small>Assigned officer</small><strong>{selectedCase.assigned_to_name || "Unassigned"}</strong></div>
                            <div><small>Documents</small><strong>{selectedCase.evidence.length} uploaded</strong></div>
                            <div><small>Latest activity</small><strong>{selectedCase.stage_history[0]?.action || "Complaint submitted"}</strong></div>
                          </div>
                        </div>
                        <div className="haki-panel">
                          <div className="haki-panel-heading"><h3>Parties</h3><button className="haki-link-button" onClick={() => setSection("entities")}>View entities →</button></div>
                          <div className="haki-party-row"><span className="haki-party-icon">C</span><div><strong>{selectedCase.complainant_name}</strong><small>Complainant</small></div></div>
                          <div className="haki-party-row"><span className="haki-party-icon advocate">A</span><div><strong>{selectedCase.advocate_name || "Not linked"}</strong><small>Respondent advocate</small></div></div>
                        </div>
                        {canManageAssignments && (
                          <div className="haki-panel">
                            <div className="haki-panel-heading">
                              <div><span className="haki-eyebrow">ACCOUNTABLE CASE TEAM</span><h3>Assignments</h3></div>
                              <span className="haki-muted">{assignments.filter((item) => item.is_active).length} active</span>
                            </div>
                            <form className="haki-assignment-form" onSubmit={(event) => void submitAssignment(event)}>
                              <label>Function
                                <select className="haki-input" value={assignmentRole} onChange={(event) => setAssignmentRole(event.target.value)}>
                                  {Object.entries(assignmentRoleLabels).map(([value, label]) => <option value={value} key={value}>{label}</option>)}
                                </select>
                              </label>
                              <label>Team member
                                <select className="haki-input" name="assignee" required>
                                  <option value="">Select a staff member</option>
                                  {assignableStaff.filter((staff) => staff.role === assignmentUserRoles[assignmentRole]).map((staff) => (
                                    <option value={staff.id} key={staff.id}>{staff.first_name || staff.last_name ? `${staff.first_name} ${staff.last_name}`.trim() : staff.username}</option>
                                  ))}
                                </select>
                              </label>
                              <label>Assignment note
                                <input className="haki-input" name="notes" placeholder="Optional context" />
                              </label>
                              <button className="haki-primary-button" disabled={busy}>{busy ? "Saving…" : "Assign"}</button>
                            </form>
                            <div className="haki-assignment-list">
                              {assignments.map((assignment) => (
                                <div className="haki-assignment-row" key={assignment.id}>
                                  <div>
                                    <strong>{assignmentRoleLabels[assignment.assignment_role] || assignment.assignment_role} · {assignment.assignee_name}</strong>
                                    <small>{assignment.is_active ? `Assigned by ${assignment.assigned_by_name} · ${dateLabel(assignment.assigned_at)}` : `Ended by ${assignment.ended_by_name || "staff"} · ${assignment.end_reason}`}</small>
                                  </div>
                                  {assignment.is_active && (
                                    <form className="haki-end-assignment" onSubmit={(event) => void endAssignment(event, assignment.id)}>
                                      <input className="haki-input" name="end_reason" placeholder="Reason to end assignment" required />
                                      <button className="haki-danger-button" disabled={busy}>End</button>
                                    </form>
                                  )}
                                </div>
                              ))}
                              {assignments.length === 0 && <p className="haki-empty">No case team assignments recorded.</p>}
                            </div>
                          </div>
                        )}
                        {canManageCase && (
                          <div className="haki-panel">
                            <div className="haki-panel-heading"><h3>Officer actions</h3></div>
                            <div className="haki-officer-actions">
                              <select id="lane-select" className="haki-input">
                                <option value="redirect_reject">Redirect / Reject</option>
                                <option value="quick_reconciliation">Quick Reconciliation</option>
                                <option value="money_recovery">Money Recovery</option>
                                <option value="serious_misconduct">Serious Misconduct</option>
                                <option value="non_responsive">Non-responsive Respondent</option>
                                <option value="post_decision">Post-decision</option>
                              </select>
                              <button className="haki-secondary-button" onClick={() => {
                                const lane = (document.getElementById("lane-select") as HTMLSelectElement).value;
                                void runCaseAction(`/api/complaints/${selectedCase.id}/screen/`, { handling_lane: lane });
                              }}>Screen and classify</button>
                              <button className="haki-secondary-button" onClick={() => void runCaseAction(`/api/complaints/${selectedCase.id}/assign/`, { assigned_to: profile.id })}>Assign to me</button>
                            </div>
                          </div>
                        )}
                      </>
                    )}

                    {tab === "documents" && (
                      <div className="haki-panel">
                        <div className="haki-panel-heading"><div><span className="haki-eyebrow">CASE FILE</span><h3>{t.documents}</h3></div><span className="haki-muted">{selectedCase.evidence.length} items</span></div>
                        <div className="haki-document-list">
                          {selectedCase.evidence.map((doc) => (
                            <a className="haki-document-row" href={`${API_BASE_URL}${doc.file}`} target="_blank" rel="noreferrer" key={doc.id}>
                              <span className="haki-file-icon">▤</span>
                              <span className="haki-document-name"><strong>{doc.original_name}</strong><small>{doc.category.replaceAll("_", " ")} · {doc.description || "No description"}</small></span>
                              <small>{dateLabel(doc.created_at)}</small>
                            </a>
                          ))}
                          {selectedCase.evidence.length === 0 && <p className="haki-empty">No documents uploaded yet.</p>}
                        </div>
                        <form className="haki-upload-form" onSubmit={(event) => void uploadDocument(event)}>
                          <select name="category" className="haki-input">
                            <option value="supporting_evidence">Supporting evidence</option>
                            <option value="complaint">Complaint</option>
                            <option value="advocate_response">Advocate response</option>
                            <option value="correspondence">Correspondence</option>
                            <option value="payment_record">Payment record</option>
                            <option value="agreement">Agreement</option>
                            <option value="investigation_report">Investigation report</option>
                            <option value="decision">Decision or order</option>
                            <option value="other">Other</option>
                          </select>
                          <input type="file" name="file" accept=".pdf,.jpg,.jpeg,.png,.doc,.docx" required />
                          <input className="haki-input" name="description" placeholder="Description (optional)" />
                          <button className="haki-primary-button" disabled={busy}>{t.upload}</button>
                        </form>
                      </div>
                    )}

                    {tab === "timeline" && (
                      <div className="haki-panel">
                        <div className="haki-panel-heading"><h3>{t.timeline}</h3></div>
                        <ol className="haki-timeline">
                          {[...selectedCase.stage_history].reverse().map((entry, index) => (
                            <li key={`${entry.created_at}-${index}`}>
                              <i />
                              <div><strong>{entry.action}</strong><p>{entry.notes || entry.stage}</p><small>{entry.actor_name} · {dateLabel(entry.created_at)}</small></div>
                            </li>
                          ))}
                        </ol>
                      </div>
                    )}

                    {tab === "tasks" && (
                      <div className="haki-panel">
                        <div className="haki-panel-heading"><h3>Case tasks</h3></div>
                        {tasks.length ? tasks.map((task) => (
                          <div className="haki-task-row" key={task.id}>
                            <span className={`haki-task-check ${task.status === "done" ? "done" : ""}`}>{task.status === "done" ? "✓" : ""}</span>
                            <span><strong>{task.title}</strong><small>{task.description}</small></span>
                            <span className="haki-muted">{task.due_at ? dateLabel(task.due_at) : "No deadline set"}</span>
                          </div>
                        )) : <p className="haki-empty">No tasks yet. Ask the assistant to suggest follow-up work.</p>}
                      </div>
                    )}

                    {tab === "assistant" && (
                      <div className="haki-panel haki-assistant-panel">
                        <div className="haki-panel-heading"><div><span className="haki-eyebrow">CONTEXT-AWARE CASE SUPPORT</span><h3>{t.assistant}</h3></div><span className="haki-ai-badge">✦ MOCK</span></div>
                        <p className="haki-assistant-intro">Ask about this complaint’s narrative, parties, uploaded documents, activity and recorded case history. Responses cite HAKI records and do not establish facts or legal outcomes.</p>
                        <div className="haki-chat-messages">
                          {messages.length === 0 && (
                            <div className="haki-prompt-suggestions">
                              <p>{t.askFirst}</p>
                              {[
                                "Review this complaint and tell me what information and documents are missing before we proceed.",
                                "Summarise the case and cite the records you relied on.",
                                "Prepare a chronology from the stored case activity.",
                              ].map((prompt) => <button key={prompt} onClick={() => setQuestion(prompt)}>{prompt}<span>→</span></button>)}
                            </div>
                          )}
                          {messages.map((message) => (
                            <article className={`haki-chat-message ${message.sender}`} key={message.id}>
                              <div className="haki-message-avatar">{message.sender === "assistant" ? "✦" : profile.username.slice(0, 1).toUpperCase()}</div>
                              <div className="haki-message-body"><small>{message.sender === "assistant" ? "HAKI assistant · mock" : "You"} · {dateLabel(message.created_at)}</small><p>{message.body}</p>
                                {message.source_references.length > 0 && <div className="haki-citations">Sources: {message.source_references.map((ref) => ref.type === "document" ? `${ref.name} (#${ref.id})` : `${ref.type} #${ref.id}`).join(" · ")}</div>}
                              </div>
                            </article>
                          ))}
                          {actions.map((action) => (
                            <article className="haki-proposal" key={action.id}>
                              <div className="haki-proposal-heading"><span>PROPOSED {action.kind.replaceAll("_", " ").toUpperCase()}</span><strong>{action.status}</strong></div>
                              <h4>{action.title}</h4>
                              {action.kind === "document_checklist" && (
                                <ul>{(action.payload.items || []).map((item) => <li key={item}>{item}</li>)}</ul>
                              )}
                              {action.kind === "task" && <p>{action.payload.description}</p>}
                              <small>Sources: {action.source_references.map((item) => `${item.type} #${item.id}`).join(", ")}</small>
                              {canUseAssistant && ["pending", "edited"].includes(action.status) && (
                                editingActionId === action.id ? (
                                  <form className="haki-edit-proposal" onSubmit={(event) => {
                                    event.preventDefault();
                                    const form = new FormData(event.currentTarget);
                                    void reviewAction(action, "edit", {
                                      ...action.payload,
                                      title: String(form.get("title")),
                                      description: String(form.get("description")),
                                      due_at: null,
                                    });
                                  }}>
                                    <input className="haki-input" name="title" defaultValue={action.payload.title || action.title} required />
                                    <textarea className="haki-input" name="description" defaultValue={action.payload.description || ""} />
                                    <p>No deadline is suggested. Set one only under confirmed ACC procedures.</p>
                                    <div><button className="haki-primary-button">Save edit</button><button type="button" className="haki-secondary-button" onClick={() => setEditingActionId(null)}>Cancel</button></div>
                                  </form>
                                ) : (
                                  <div className="haki-proposal-actions">
                                    <button className="haki-primary-button compact" disabled={busy} onClick={() => void reviewAction(action, "accept")}>Accept</button>
                                    <button className="haki-secondary-button compact" disabled={busy} onClick={() => setEditingActionId(action.id)}>Edit</button>
                                    <button className="haki-danger-button" disabled={busy} onClick={() => void reviewAction(action, "reject")}>Reject</button>
                                  </div>
                                )
                              )}
                            </article>
                          ))}
                        </div>
                        <form className="haki-chat-form" onSubmit={(event) => void sendQuestion(event)}>
                          <textarea value={question} onChange={(event) => setQuestion(event.target.value)} placeholder={t.placeholder} rows={2} />
                          <div><small>Case context is limited to the currently selected complaint and records visible to you.</small><button className="haki-primary-button" disabled={busy || !question.trim()}>{busy ? "Working…" : t.send} <span>↗</span></button></div>
                        </form>
                        <div className="haki-ai-disclaimer">{t.review}. No external AI provider is connected.</div>
                      </div>
                    )}
                  </section>

                  {tab !== "assistant" && canUseAssistant && (
                    <aside className="haki-assistant-rail">
                      <div className="haki-assistant-rail-title"><div className="haki-ai-orb">✦</div><div><strong>{t.assistant}</strong><small>Case-aware · Mock provider</small></div><button title="Open assistant workspace" onClick={() => setTab("assistant")}>↗</button></div>
                      <p>Ask a question about this case or open the full assistant workspace.</p>
                      <div className="haki-quick-prompts">
                        <button onClick={() => { setTab("assistant"); setQuestion("What information and documents are missing before we proceed?"); }}>Identify missing information</button>
                        <button onClick={() => { setTab("assistant"); setQuestion("Summarise this case and cite the source records."); }}>Summarise with sources</button>
                      </div>
                      <button className="haki-secondary-button full" onClick={() => setTab("assistant")}>Open case assistant →</button>
                    </aside>
                  )}
                </div>
                {error && <div className="haki-toast-error">{error}<button onClick={() => setError("")}>×</button></div>}
              </section>
            ) : (
              <section className="haki-empty-workspace">
                <div className="haki-empty-icon">▤</div>
                <h2>Select a complaint</h2>
                <p>Open a case to review its records, documents, activity and next actions.</p>
              </section>
            )}
          </div>
        )}

        {section !== "cases" && (
          <section className="haki-section-view">
            <div className="haki-section-heading"><span className="haki-eyebrow">ACC INSTITUTIONAL WORKSPACE</span><h1>{navItems.find((item) => item.id === section)?.name}</h1></div>
            {section === "dashboard" && (
              <div className="haki-dashboard-grid">
                <div className="haki-panel"><span className="haki-eyebrow">MY WORKSPACE</span><h2>{profile.first_name || profile.username}</h2><p>Role: {profile.role.replaceAll("_", " ")}</p><button className="haki-primary-button" onClick={() => setSection("cases")}>Open cases</button></div>
                <div className="haki-panel"><span className="haki-eyebrow">ACCESSIBLE CASES</span><h2>{complaints.length}</h2><p>Complaints currently visible to your account.</p></div>
                {profile.role === "complainant" && (
                  <div className="haki-panel haki-new-complaint">
                    <h3>{t.newComplaint}</h3>
                    <form onSubmit={(event) => void submitComplaint(event)}>
                      <input className="haki-input" name="title" placeholder="Complaint title" required />
                      <input className="haki-input" name="advocate_number" placeholder="Advocate number (optional)" />
                      <textarea className="haki-input" name="narrative" placeholder="Describe the complaint" required />
                      <button className="haki-primary-button" disabled={busy}>{t.submit}</button>
                    </form>
                  </div>
                )}
              </div>
            )}
            {section === "entities" && (
              <div className="haki-panel">
                <h3>Entities in accessible cases</h3>
                <div className="haki-table">
                  <div className="haki-table-head"><span>Role</span><span>Name / reference</span><span>Case</span></div>
                  {complaints.flatMap((item) => [
                    <div className="haki-table-row" key={`${item.id}-complainant`}><span>Complainant</span><strong>{item.complainant_name}</strong><span>{item.reference}</span></div>,
                    <div className="haki-table-row" key={`${item.id}-advocate`}><span>Advocate</span><strong>{item.advocate_name || "Not linked"}</strong><span>{item.reference}</span></div>,
                  ])}
                </div>
              </div>
            )}
            {section === "tasks" && (
              <div className="haki-panel">
                <h3>My case tasks</h3>
                {tasks.length ? tasks.map((task) => <div className="haki-task-row" key={task.id}><span className="haki-task-check" /><span><strong>{task.title}</strong><small>{task.complaint_reference} · {task.description}</small></span><span>{task.due_at ? dateLabel(task.due_at) : "No deadline set"}</span></div>) : <p className="haki-empty">Tasks accepted from case assistant suggestions will appear in the case workspace.</p>}
              </div>
            )}
            {section === "activity" && (
              <div className="haki-panel"><h3>Recent case activity</h3>{complaints.flatMap((item) => item.stage_history.map((entry, index) => <div className="haki-activity-row" key={`${item.id}-${index}`}><i /><div><strong>{entry.action}</strong><small>{item.reference} · {entry.actor_name} · {dateLabel(entry.created_at)}</small></div></div>))}</div>
            )}
            {section === "reports" && (
              <div className="haki-dashboard-grid"><div className="haki-panel"><span className="haki-eyebrow">ACCESSIBLE COMPLAINTS</span><h2>{complaints.length}</h2><p>Counts reflect records your role can access.</p></div><div className="haki-panel"><h3>Handling lane overview</h3>{["redirect_reject", "quick_reconciliation", "money_recovery", "serious_misconduct", "non_responsive", "post_decision"].map((lane) => <p className="haki-lane-line" key={lane}><span>{lane.replaceAll("_", " ")}</span><strong>{complaints.filter((item) => item.handling_lane === lane).length}</strong></p>)}</div></div>
            )}
            {section === "settings" && (
              <>
                <div className="haki-panel"><h3>Account settings</h3><p>{profile.email}</p><p>Language: {language === "en" ? "English" : "Kiswahili"}</p><button className="haki-secondary-button" onClick={onLanguageChange}>Switch language</button></div>
                {profile.can_manage_accounts && <AccountAdministration profile={profile} />}
              </>
            )}
          </section>
        )}
      </main>
    </div>
  );
}
