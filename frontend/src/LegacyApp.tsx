import { useEffect, useState, FormEvent } from "react";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ??
  (import.meta.env.DEV ? "http://127.0.0.1:8000" : "");

type Profile = {
  id: number;
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  role: string;
};

type Evidence = {
  id: number;
  original_name: string;
  description: string;
  created_at: string;
  file: string;
};

type StageHistory = {
  stage: string;
  status: string;
  action: string;
  actor_name: string;
  notes: string;
  created_at: string;
};

type AIOutput = {
  id: number;
  output_type: string;
  status: string;
  provider: string;
  content: {
    integration: string;
    human_review_required: boolean;
  };
  source_references: Array<{ type: string; id: number; reference?: string }>;
  review_notes: string;
  generated_at: string;
};

type InstitutionalDashboard = {
  open_complaints: number;
  unassigned_complaints: number;
  total_complaints: number;
  pending_ai_reviews: number;
  repeat_offender_indicator: {
    count: number;
    meaning: string;
    human_review_required: boolean;
    does_not_establish_guilt: boolean;
  };
};

type Complaint = {
  id: number;
  reference: string;
  complainant_name: string;
  advocate_name: string;
  title: string;
  narrative: string;
  status: string;
  handling_lane: string;
  classification: string;
  assigned_to_name: string;
  created_at: string;
  evidence: Evidence[];
  stage_history: StageHistory[];
};

async function apiRequest(path: string, options: RequestInit = {}) {
  const access = localStorage.getItem("haki_access");
  const headers = new Headers(options.headers);
  if (!(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (access) headers.set("Authorization", `Bearer ${access}`);

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : Object.values(data).flat().join(" ") || "Request failed",
    );
  }
  return data;
}

export default function App() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [mode, setMode] = useState<"login" | "register">("login");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [complaints, setComplaints] = useState<Complaint[]>([]);
  const [selectedComplaint, setSelectedComplaint] = useState<Complaint | null>(null);
  const [language, setLanguage] = useState<"en" | "sw">("en");
  const [aiOutputs, setAiOutputs] = useState<AIOutput[]>([]);
  const [institutionalDashboard, setInstitutionalDashboard] =
    useState<InstitutionalDashboard | null>(null);

  useEffect(() => {
    if (!localStorage.getItem("haki_access")) return;
    apiRequest("/api/auth/me/")
      .then(setProfile)
      .catch(() => localStorage.removeItem("haki_access"));
  }, []);

  useEffect(() => {
    if (!profile) return;
    apiRequest("/api/complaints/")
      .then(setComplaints)
      .catch((requestError) =>
        setError(requestError instanceof Error ? requestError.message : "Unable to load complaints"),
      );
    if (["acc_officer", "commissioner", "secretary"].includes(profile.role)) {
      apiRequest("/api/institutional/dashboard/")
        .then(setInstitutionalDashboard)
        .catch(() => setInstitutionalDashboard(null));
    }
  }, [profile]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setLoading(true);
    const form = new FormData(event.currentTarget);
    const payload = Object.fromEntries(form.entries());

    try {
      if (mode === "register") {
        await apiRequest("/api/auth/register/", {
          method: "POST",
          body: JSON.stringify(payload),
        });
      }

      const tokens = await apiRequest("/api/auth/token/", {
        method: "POST",
        body: JSON.stringify({
          username: payload.username,
          password: payload.password,
        }),
      });
      localStorage.setItem("haki_access", tokens.access);
      localStorage.setItem("haki_refresh", tokens.refresh);
      setProfile(await apiRequest("/api/auth/me/"));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Request failed");
    } finally {
      setLoading(false);
    }
  }

  function logout() {
    const refresh = localStorage.getItem("haki_refresh");
    if (refresh) {
      apiRequest("/api/auth/logout/", {
        method: "POST",
        body: JSON.stringify({ refresh }),
      }).catch(() => undefined);
    }
    localStorage.removeItem("haki_access");
    localStorage.removeItem("haki_refresh");
    setProfile(null);
    setComplaints([]);
    setSelectedComplaint(null);
  }

  async function submitComplaint(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setLoading(true);
    const form = new FormData(event.currentTarget);
    const payload = Object.fromEntries(form.entries());

    try {
      await apiRequest("/api/complaints/", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      event.currentTarget.reset();
      setComplaints(await apiRequest("/api/complaints/"));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Request failed");
    } finally {
      setLoading(false);
    }
  }

  async function openComplaint(id: number) {
    setSelectedComplaint(await apiRequest(`/api/complaints/${id}/`));
    if (profile && ["acc_officer", "commissioner", "secretary"].includes(profile.role)) {
      setAiOutputs(await apiRequest(`/api/complaints/${id}/ai-outputs/`).catch(() => []));
    }
  }

  async function uploadEvidence(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedComplaint) return;
    setLoading(true);
    setError("");
    const form = new FormData(event.currentTarget);

    try {
      await apiRequest(`/api/complaints/${selectedComplaint.id}/evidence/`, {
        method: "POST",
        body: form,
      });
      event.currentTarget.reset();
      setSelectedComplaint(await apiRequest(`/api/complaints/${selectedComplaint.id}/`));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Upload failed");
    } finally {
      setLoading(false);
    }
  }

  async function screenComplaint(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedComplaint) return;
    setLoading(true);
    setError("");
    const form = new FormData(event.currentTarget);
    try {
      await apiRequest(`/api/complaints/${selectedComplaint.id}/screen/`, {
        method: "POST",
        body: JSON.stringify(Object.fromEntries(form.entries())),
      });
      setSelectedComplaint(await apiRequest(`/api/complaints/${selectedComplaint.id}/`));
      setComplaints(await apiRequest("/api/complaints/"));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Screening failed");
    } finally {
      setLoading(false);
    }
  }

  async function assignComplaint() {
    if (!selectedComplaint) return;
    setLoading(true);
    setError("");
    try {
      await apiRequest(`/api/complaints/${selectedComplaint.id}/assign/`, {
        method: "POST",
        body: JSON.stringify({ assigned_to: profile?.id }),
      });
      setSelectedComplaint(await apiRequest(`/api/complaints/${selectedComplaint.id}/`));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Assignment failed");
    } finally {
      setLoading(false);
    }
  }

  async function updateInvestigation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedComplaint) return;
    setLoading(true);
    setError("");
    const form = new FormData(event.currentTarget);
    try {
      await apiRequest(`/api/complaints/${selectedComplaint.id}/investigation/`, {
        method: "PATCH",
        body: JSON.stringify(Object.fromEntries(form.entries())),
      });
      setSelectedComplaint(await apiRequest(`/api/complaints/${selectedComplaint.id}/`));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Investigation update failed");
    } finally {
      setLoading(false);
    }
  }

  async function submitOffer(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedComplaint) return;
    setLoading(true);
    setError("");
    const form = new FormData(event.currentTarget);
    try {
      await apiRequest(`/api/complaints/${selectedComplaint.id}/offers/`, {
        method: "POST",
        body: JSON.stringify(Object.fromEntries(form.entries())),
      });
      setSelectedComplaint(await apiRequest(`/api/complaints/${selectedComplaint.id}/`));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Offer submission failed");
    } finally {
      setLoading(false);
    }
  }

  async function submitDecision(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedComplaint) return;
    setLoading(true);
    setError("");
    const form = new FormData(event.currentTarget);
    try {
      await apiRequest(`/api/complaints/${selectedComplaint.id}/decision/`, {
        method: "POST",
        body: JSON.stringify(Object.fromEntries(form.entries())),
      });
      setSelectedComplaint(await apiRequest(`/api/complaints/${selectedComplaint.id}/`));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Decision submission failed");
    } finally {
      setLoading(false);
    }
  }

  async function generateAIOutput(outputType: "summary" | "classification" | "timeline") {
    if (!selectedComplaint) return;
    setLoading(true);
    setError("");
    try {
      const created = await apiRequest(`/api/complaints/${selectedComplaint.id}/ai-outputs/`, {
        method: "POST",
        body: JSON.stringify({ output_type: outputType }),
      });
      setAiOutputs((current) => [created, ...current]);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "AI review generation failed");
    } finally {
      setLoading(false);
    }
  }

  async function reviewAIOutput(outputId: number, decision: "approved" | "rejected", reviewNotes: string) {
    if (!selectedComplaint) return;
    setLoading(true);
    setError("");
    try {
      const reviewed = await apiRequest(
        `/api/complaints/${selectedComplaint.id}/ai-outputs/${outputId}/review/`,
        {
          method: "POST",
          body: JSON.stringify({ decision, review_notes: reviewNotes }),
        },
      );
      setAiOutputs((current) =>
        current.map((output) => (output.id === outputId ? reviewed : output)),
      );
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "AI review failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="min-h-screen">
      <header className="border-b border-slate-200 bg-white px-6 py-4">
        <div className="mx-auto flex max-w-5xl items-center justify-between">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.25em] text-teal-700">ACC</p>
            <h1 className="text-xl font-bold text-slate-900">HAKI Case Management</h1>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              className="rounded border border-slate-300 px-2 py-1 text-xs"
              onClick={() => setLanguage((current) => (current === "en" ? "sw" : "en"))}
            >
              {language === "en" ? "English" : "Kiswahili"}
            </button>
            {profile && (
              <button className="rounded border border-slate-300 px-3 py-2 text-sm" onClick={logout}>
                {language === "en" ? "Sign out" : "Ondoka"}
              </button>
            )}
          </div>
        </div>
      </header>

      {profile ? (
        <section className="mx-auto max-w-6xl px-6 py-8">
          <div className="mb-6 flex items-end justify-between gap-4">
            <div>
              <p className="text-sm text-slate-500">{profile.role.replaceAll("_", " ")}</p>
              <h2 className="text-2xl font-bold text-slate-900">
                {profile.first_name || profile.username}&apos;s cases
              </h2>
            </div>
            <span className="text-sm text-slate-500">{complaints.length} accessible complaint(s)</span>
          </div>

          {institutionalDashboard && (
            <div className="mb-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {[
                ["Open cases", institutionalDashboard.open_complaints],
                ["Unassigned", institutionalDashboard.unassigned_complaints],
                ["Pending AI reviews", institutionalDashboard.pending_ai_reviews],
                ["Repeat-offender indicator", institutionalDashboard.repeat_offender_indicator.count],
              ].map(([label, value]) => (
                <div key={String(label)} className="rounded-lg border border-slate-200 bg-white p-4">
                  <p className="text-xs text-slate-500">{label}</p>
                  <p className="mt-1 text-2xl font-bold text-slate-900">{value}</p>
                </div>
              ))}
            </div>
          )}

          <div className="grid gap-6 lg:grid-cols-[380px_1fr]">
            <div className="space-y-6">
              {profile.role === "complainant" && (
                <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                  <h3 className="font-bold text-slate-900">Submit a complaint</h3>
                  <form className="mt-4 space-y-3" onSubmit={submitComplaint}>
                    <label className="block text-sm font-medium">
                      Title
                      <input className="mt-1 w-full rounded border border-slate-300 px-3 py-2" name="title" required />
                    </label>
                    <label className="block text-sm font-medium">
                      Advocate number <span className="font-normal text-slate-500">(optional)</span>
                      <input className="mt-1 w-full rounded border border-slate-300 px-3 py-2" name="advocate_number" />
                    </label>
                    <label className="block text-sm font-medium">
                      Description
                      <textarea className="mt-1 min-h-32 w-full rounded border border-slate-300 px-3 py-2" name="narrative" required />
                    </label>
                    {error && <p className="rounded bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
                    <button className="w-full rounded bg-teal-700 px-4 py-2.5 font-semibold text-white disabled:opacity-60" disabled={loading}>
                      {loading ? "Submitting…" : "Submit complaint"}
                    </button>
                  </form>
                </div>
              )}

              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                <h3 className="mb-3 font-bold text-slate-900">Accessible complaints</h3>
                {complaints.length === 0 ? (
                  <p className="text-sm text-slate-500">No complaints are currently accessible.</p>
                ) : (
                  <div className="space-y-2">
                    {complaints.map((complaint) => (
                      <button
                        key={complaint.id}
                        type="button"
                        className="w-full rounded-lg border border-slate-200 p-3 text-left hover:border-teal-600"
                        onClick={() => openComplaint(complaint.id)}
                      >
                        <p className="text-xs font-semibold text-teal-700">{complaint.reference}</p>
                        <p className="mt-1 font-medium text-slate-900">{complaint.title}</p>
                        <p className="mt-1 text-xs capitalize text-slate-500">{complaint.status}</p>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              {selectedComplaint ? (
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wider text-teal-700">{selectedComplaint.reference}</p>
                  <h3 className="mt-1 text-xl font-bold text-slate-900">{selectedComplaint.title}</h3>
                  <p className="mt-3 text-sm text-slate-600">{selectedComplaint.narrative}</p>
                  <dl className="mt-5 grid gap-3 text-sm sm:grid-cols-2">
                    <div>
                      <dt className="text-slate-500">Status</dt>
                      <dd className="font-semibold capitalize">{selectedComplaint.status}</dd>
                    </div>
                    <div>
                      <dt className="text-slate-500">Handling lane</dt>
                      <dd className="font-semibold">{selectedComplaint.handling_lane || "Not yet screened"}</dd>
                    </div>
                    <div>
                      <dt className="text-slate-500">Assigned officer</dt>
                      <dd className="font-semibold">{selectedComplaint.assigned_to_name || "Unassigned"}</dd>
                    </div>
                    <div>
                      <dt className="text-slate-500">Advocate</dt>
                      <dd className="font-semibold">{selectedComplaint.advocate_name || "Not provided"}</dd>
                    </div>
                  </dl>

                  <div className="mt-6">
                    <h4 className="font-bold">Evidence</h4>
                    {selectedComplaint.evidence.length === 0 ? (
                      <p className="mt-2 text-sm text-slate-500">No evidence uploaded.</p>
                    ) : (
                      <ul className="mt-2 space-y-2">
                        {selectedComplaint.evidence.map((item) => (
                          <li key={item.id} className="rounded border border-slate-200 px-3 py-2 text-sm">
                            <a className="font-medium text-teal-700 underline" href={`${API_BASE_URL}${item.file}`} target="_blank" rel="noreferrer">
                              {item.original_name}
                            </a>
                            {item.description && <span className="ml-2 text-slate-500">{item.description}</span>}
                          </li>
                        ))}
                      </ul>
                    )}
                    <form className="mt-4 flex flex-col gap-2 sm:flex-row" onSubmit={uploadEvidence}>
                      <input className="text-sm" name="file" type="file" accept=".pdf,.jpg,.jpeg,.png,.doc,.docx" required />
                      <input className="min-w-0 flex-1 rounded border border-slate-300 px-3 py-2 text-sm" name="description" placeholder="Description" />
                      <button className="rounded bg-slate-800 px-3 py-2 text-sm font-semibold text-white" disabled={loading}>Upload</button>
                    </form>
                  </div>

                  <div className="mt-6">
                    <h4 className="font-bold">Stage history</h4>
                    {selectedComplaint.stage_history.length === 0 ? (
                      <p className="mt-2 text-sm text-slate-500">No stage history.</p>
                    ) : (
                      <ol className="mt-2 space-y-2">
                        {selectedComplaint.stage_history.map((item, index) => (
                          <li key={`${item.created_at}-${index}`} className="border-l-2 border-teal-600 pl-3">
                            <p className="text-sm font-semibold">{item.action}</p>
                            <p className="text-xs text-slate-500">{item.actor_name} · {new Date(item.created_at).toLocaleString()}</p>
                          </li>
                        ))}
                      </ol>
                    )}
                  </div>

                  {profile.role === "acc_officer" && (
                    <div className="mt-6 grid gap-4 border-t border-slate-200 pt-5 sm:grid-cols-2">
                      <form className="space-y-2" onSubmit={screenComplaint}>
                        <h4 className="font-bold">Screen complaint</h4>
                        <select className="w-full rounded border border-slate-300 px-3 py-2 text-sm" name="handling_lane" required>
                          <option value="redirect_reject">Redirect / Reject</option>
                          <option value="quick_reconciliation">Quick Reconciliation</option>
                          <option value="money_recovery">Money Recovery</option>
                          <option value="serious_misconduct">Serious Misconduct</option>
                          <option value="non_responsive">Non-responsive Respondent</option>
                          <option value="post_decision">Post-decision</option>
                        </select>
                        <input className="w-full rounded border border-slate-300 px-3 py-2 text-sm" name="classification" placeholder="Classification" />
                        <textarea className="w-full rounded border border-slate-300 px-3 py-2 text-sm" name="notes" placeholder="Screening notes" />
                        <button className="w-full rounded bg-teal-700 px-3 py-2 text-sm font-semibold text-white" disabled={loading}>Screen</button>
                      </form>
                      <div className="space-y-2">
                        <h4 className="font-bold">Assignment</h4>
                        <button className="w-full rounded border border-slate-300 px-3 py-2 text-sm font-semibold" onClick={assignComplaint} disabled={loading}>
                          Assign to me
                        </button>
                        <form className="mt-3 space-y-2" onSubmit={updateInvestigation}>
                          <h4 className="font-bold">Investigation</h4>
                          <textarea className="w-full rounded border border-slate-300 px-3 py-2 text-sm" name="summary" placeholder="Investigation summary" />
                          <textarea className="w-full rounded border border-slate-300 px-3 py-2 text-sm" name="findings" placeholder="Findings" />
                          <button className="w-full rounded bg-slate-800 px-3 py-2 text-sm font-semibold text-white" disabled={loading}>Update investigation</button>
                        </form>
                      </div>
                    </div>
                  )}

                  {profile.role === "advocate" && (
                    <form className="mt-6 space-y-2 border-t border-slate-200 pt-5" onSubmit={submitOffer}>
                      <h4 className="font-bold">Submit reconciliation offer</h4>
                      <input className="w-full rounded border border-slate-300 px-3 py-2 text-sm" name="amount" type="number" min="0" step="0.01" placeholder="Amount" />
                      <textarea className="w-full rounded border border-slate-300 px-3 py-2 text-sm" name="terms" placeholder="Terms" required />
                      <button className="rounded bg-teal-700 px-4 py-2 text-sm font-semibold text-white" disabled={loading}>Submit offer</button>
                    </form>
                  )}

                  {profile.role === "commissioner" && (
                    <form className="mt-6 space-y-2 border-t border-slate-200 pt-5" onSubmit={submitDecision}>
                      <h4 className="font-bold">Record commissioner decision</h4>
                      <select className="w-full rounded border border-slate-300 px-3 py-2 text-sm" name="decision_type" required>
                        <option value="dismiss">Dismiss</option>
                        <option value="direct_settlement">Direct settlement</option>
                        <option value="order_compliance">Order compliance</option>
                        <option value="refer">Refer</option>
                        <option value="other">Other</option>
                      </select>
                      <textarea className="w-full rounded border border-slate-300 px-3 py-2 text-sm" name="reasons" placeholder="Decision reasons" required />
                      <label className="flex items-center gap-2 text-sm">
                        <input type="checkbox" name="is_final" value="true" />
                        Mark as final
                      </label>
                      <button className="rounded bg-teal-700 px-4 py-2 text-sm font-semibold text-white" disabled={loading}>Approve decision</button>
                    </form>
                  )}

                  {["acc_officer", "commissioner", "secretary"].includes(profile.role) && (
                    <div className="mt-6 border-t border-slate-200 pt-5">
                      <h4 className="font-bold">Mock AI assistance</h4>
                      <p className="mt-1 text-xs text-slate-500">
                        Deterministic mock integration only. AI outputs never determine guilt or liability and require human review.
                      </p>
                      <div className="mt-3 flex flex-wrap gap-2">
                        {(["summary", "classification", "timeline"] as const).map((outputType) => (
                          <button
                            key={outputType}
                            type="button"
                            className="rounded border border-slate-300 px-3 py-2 text-xs font-semibold capitalize"
                            onClick={() => generateAIOutput(outputType)}
                            disabled={loading}
                          >
                            Generate {outputType}
                          </button>
                        ))}
                      </div>
                      {aiOutputs.length > 0 && (
                        <div className="mt-3 space-y-3">
                          {aiOutputs.map((output) => (
                            <div key={output.id} className="rounded border border-slate-200 p-3">
                              <div className="flex items-center justify-between gap-3">
                                <p className="text-sm font-semibold capitalize">{output.output_type}</p>
                                <span className="text-xs text-slate-500">{output.status}</span>
                              </div>
                              <p className="mt-1 text-xs text-slate-500">
                                {output.provider} · {output.source_references.length} source reference(s)
                              </p>
                              {output.status === "pending" && (
                                <div className="mt-3 flex gap-2">
                                  <button
                                    type="button"
                                    className="rounded bg-teal-700 px-3 py-1.5 text-xs font-semibold text-white"
                                    onClick={() => reviewAIOutput(output.id, "approved", "Reviewed and approved")}
                                  >
                                    Approve
                                  </button>
                                  <button
                                    type="button"
                                    className="rounded border border-red-300 px-3 py-1.5 text-xs font-semibold text-red-700"
                                    onClick={() => reviewAIOutput(output.id, "rejected", "Rejected after human review")}
                                  >
                                    Reject
                                  </button>
                                </div>
                              )}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  {error && <p className="mt-4 rounded bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
                </div>
              ) : (
                <p className="text-sm text-slate-500">Select a complaint to view its status, evidence, and history.</p>
              )}
            </div>
          </div>
        </section>
      ) : (
        <section className="mx-auto grid max-w-5xl gap-8 px-6 py-12 md:grid-cols-[1fr_420px]">
          <div className="hidden md:block">
            <p className="text-sm font-semibold uppercase tracking-widest text-teal-700">Secure case access</p>
            <h2 className="mt-3 max-w-md text-4xl font-bold leading-tight text-slate-900">
              Clear ownership. Visible progress. Accountable resolution.
            </h2>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
            <>
              <div className="mb-6 flex rounded-lg bg-slate-100 p-1">
                {(["login", "register"] as const).map((item) => (
                  <button
                    key={item}
                    type="button"
                    className={`flex-1 rounded-md px-3 py-2 text-sm font-medium ${
                      mode === item ? "bg-white shadow-sm" : "text-slate-600"
                    }`}
                    onClick={() => setMode(item)}
                  >
                    {item === "login" ? "Sign in" : "Register"}
                  </button>
                ))}
              </div>
              <form className="space-y-4" onSubmit={submit}>
                {mode === "register" && (
                  <div className="grid grid-cols-2 gap-3">
                    <label className="text-sm font-medium">
                      First name
                      <input className="mt-1 w-full rounded border border-slate-300 px-3 py-2" name="first_name" />
                    </label>
                    <label className="text-sm font-medium">
                      Last name
                      <input className="mt-1 w-full rounded border border-slate-300 px-3 py-2" name="last_name" />
                    </label>
                  </div>
                )}
                <label className="block text-sm font-medium">
                  Username
                  <input className="mt-1 w-full rounded border border-slate-300 px-3 py-2" name="username" required />
                </label>
                {mode === "register" && (
                  <label className="block text-sm font-medium">
                    Email
                    <input className="mt-1 w-full rounded border border-slate-300 px-3 py-2" name="email" type="email" required />
                  </label>
                )}
                <label className="block text-sm font-medium">
                  Password
                  <input className="mt-1 w-full rounded border border-slate-300 px-3 py-2" name="password" type="password" required />
                </label>
                {error && <p className="rounded bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
                <button className="w-full rounded bg-teal-700 px-4 py-2.5 font-semibold text-white disabled:opacity-60" disabled={loading}>
                  {loading ? "Please wait…" : mode === "login" ? "Sign in" : "Create account"}
                </button>
              </form>
            </>
          </div>
        </section>
      )}
    </main>
  );
}
