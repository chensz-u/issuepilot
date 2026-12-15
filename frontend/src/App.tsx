import { type FormEvent, Fragment, useState } from "react";

import { type Comparison, type HistoricalCase, ReplayComparison, ReplayPicker } from "./Replay";
import "./styles.css";

type EvidenceArtifact = {
  id: string;
  kind: "repository" | "issue" | "workflow" | "commit" | "source" | "error";
  title: string;
  preview: string;
  source_url: string;
  tool: string;
  failure?: { job: string; job_url: string } | null;
};

type Hypothesis = {
  id: string;
  statement: string;
  status: "proposed" | "supported" | "rejected" | "insufficient_evidence";
  evidence_ids: string[];
};

type InvestigationStep = {
  id: string;
  title: string;
  command: string[];
  mode?: "command" | "manual";
  working_directory?: string;
  rationale: string;
  evidence_ids: string[];
  status: "proposed";
};

type QualityAssessment = {
  risk_level: "low" | "medium" | "high";
  supported_evidence_count: number;
  rejected_evidence_count: number;
  tool_error_count: number;
  approval_allowed: boolean;
  checks: { id: string; passed: boolean; detail: string }[];
};

export type Investigation = {
  id: string;
  repository: { owner: string; name: string };
  title: string;
  body: string;
  status: "running" | "awaiting_approval" | "approved" | "rejected" | "insufficient_evidence";
  evidence: EvidenceArtifact[];
  hypotheses: Hypothesis[];
  plan: InvestigationStep[];
  quality: QualityAssessment | null;
  draft: string;
  publishable_comment: string | null;
  published: boolean;
};

type InvestigationEvent = {
  sequence: number;
  name: string;
  payload: Record<string, unknown>;
};

type StartInvestigation = (request: {
  repository: string;
  title: string;
  body: string;
}) => Promise<Investigation>;
type ReplayEvents = (id: string) => Promise<InvestigationEvent[]>;
type Decide = (id: string, decision: "approve" | "reject") => Promise<Investigation>;

const defaultStart: StartInvestigation = async (request) => {
  const response = await fetch("/api/investigations", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
  });
  if (!response.ok) throw new Error("Investigation request failed");
  return response.json() as Promise<Investigation>;
};

const defaultReplay: ReplayEvents = async (id) => {
  const response = await fetch(`/api/investigations/${id}/events`);
  if (!response.ok) throw new Error("Trajectory request failed");
  const text = await response.text();
  return text
    .trim()
    .split("\n\n")
    .filter(Boolean)
    .map((block) => {
      const lines = Object.fromEntries(
        block.split("\n").map((line) => {
          const [key, ...value] = line.split(": ");
          return [key, value.join(": ")];
        }),
      );
      return {
        sequence: Number(lines.id),
        name: lines.event,
        payload: JSON.parse(lines.data) as Record<string, unknown>,
      };
    });
};

const defaultDecide: Decide = async (id, decision) => {
  const response = await fetch(`/api/investigations/${id}/approval`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decision }),
  });
  if (!response.ok) throw new Error("Approval request failed");
  return response.json() as Promise<Investigation>;
};

export function App({
  startInvestigation = defaultStart,
  replayEvents = defaultReplay,
  decide = defaultDecide,
}: {
  startInvestigation?: StartInvestigation;
  replayEvents?: ReplayEvents;
  decide?: Decide;
}) {
  const [repository, setRepository] = useState("chensz-u/issuepilot");
  const [title, setTitle] = useState("Cache failure on Windows CI");
  const [body, setBody] = useState("The package cache is locked during the install job.");
  const [mode, setMode] = useState<"live" | "replay">("live");
  const [cases, setCases] = useState<HistoricalCase[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const selected = cases.find((item) => item.id === selectedId);
  const [result, setResult] = useState<Investigation | null>(null);
  const [report, setReport] = useState<{ snapshot: HistoricalCase; comparison: Comparison } | null>(null);
  const [events, setEvents] = useState<InvestigationEvent[]>([]);
  const [error, setError] = useState("");
  const [pending, setPending] = useState<"catalog" | "investigate" | "decide" | null>(null);
  const loading = pending !== null;

  async function browseCases() {
    setMode("replay");
    setError("");
    if (cases.length) return;
    setPending("catalog");
    try {
      const response = await fetch("/api/replays");
      if (!response.ok) throw new Error();
      const catalog: HistoricalCase[] = await response.json();
      if (!catalog.length) throw new Error();
      setCases(catalog);
      setSelectedId(catalog[0].id);
    } catch {
      setError("Could not load historical cases. Retry or start a live investigation.");
    } finally {
      setPending(null);
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (loading || (mode === "replay" && !selected)) return;
    setPending("investigate");
    setError("");
    setResult(null);
    setReport(null);
    setEvents([]);
    try {
      let investigation: Investigation;
      if (mode === "replay" && selected) {
        const response = await fetch(`/api/replays/${encodeURIComponent(selected.id)}`, { method: "POST" });
        if (!response.ok) throw new Error("Historical replay failed. Try again.");
        const data: { investigation: Investigation; comparison: Comparison } = await response.json();
        setReport({ snapshot: selected, comparison: data.comparison });
        investigation = data.investigation;
      } else {
        investigation = await startInvestigation({ repository, title, body });
      }
      setResult(investigation);
      setEvents(await replayEvents(investigation.id));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Investigation request failed");
    } finally {
      setPending(null);
    }
  }

  async function decideInvestigation(decision: "approve" | "reject") {
    if (!result) return;
    setPending("decide");
    setError("");
    try {
      setResult(await decide(result.id, decision));
      setEvents(await replayEvents(result.id));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Approval request failed");
    } finally {
      setPending(null);
    }
  }

  return (
    <main>
      <header className="hero">
        <p className="eyebrow">V5 · GITHUB INVESTIGATION AGENT</p>
        <h1>IssuePilot</h1>
        <p className="lede">
          Investigate a repository failure or replay a past CI run. Follow the evidence,
          review a verification plan, and decide whether to approve the draft.
        </p>
      </header>

      <section className="workspace">
        <form className="panel form-panel" onSubmit={submit}>
          <div className="panel-heading"><span>01</span><h2>Investigation source</h2></div>
          <div className="switcher" role="group" aria-label="Investigation source">
            <button type="button" disabled={loading} aria-pressed={mode === "live"}
              onClick={() => { setError(""); setMode("live"); }}>Live investigation</button>
            <button type="button" disabled={loading} aria-pressed={mode === "replay"}
              onClick={browseCases}>Historical replay</button>
          </div>
          <fieldset disabled={loading}>
            {mode === "live" ? (
              <>
                <label htmlFor="repository">Repository</label>
                <input id="repository" value={repository} onChange={(event) => setRepository(event.target.value)} required />
                <label htmlFor="issue-title">Issue title</label>
                <input id="issue-title" value={title} onChange={(event) => setTitle(event.target.value)} minLength={3} required />
                <label htmlFor="issue-body">Failure details</label>
                <textarea id="issue-body" value={body} onChange={(event) => setBody(event.target.value)} minLength={3} rows={6} required />
                <button>{pending === "investigate" ? "Investigating…" : "Start investigation"}</button>
              </>
            ) : selected ? (
              <>
                <ReplayPicker cases={cases} selected={selected} onSelect={setSelectedId} />
                <button>{pending === "investigate" ? "Replaying…" : "Replay case"}</button>
              </>
            ) : pending === "catalog" ? (
              <p role="status">Loading historical cases…</p>
            ) : <button type="button" onClick={browseCases}>Retry loading cases</button>}
          </fieldset>
          {error ? <p className="error" role="alert">{error}</p> : null}
        </form>

        <section className="panel evidence-panel" aria-live="polite">
          <div className="panel-heading"><span>02</span><h2>Investigation trajectory</h2></div>
          {result ? (
            <InvestigationView result={result} report={report} events={events} loading={loading} onDecide={decideInvestigation} />
          ) : (
            <div className="empty">
              <div className="signal" />
              {pending === "investigate" ? <p>Collecting evidence and preparing a plan…</p> : mode === "replay" ? (
                <p>Replay the selected case to compare V4 and V5 against a historical CI failure.</p>
              ) : (
                <>
                  <p>Enter a failure report, or try a historical replay to compare two versions on the same CI failure.</p>
                  <button className="secondary" type="button" disabled={loading} onClick={browseCases}>Browse historical cases</button>
                </>
              )}
            </div>
          )}
        </section>
      </section>
    </main>
  );
}

const STATUS_LABELS: Record<Investigation["status"], string> = {
  running: "Investigation running",
  awaiting_approval: "Awaiting human approval",
  approved: "Human approved",
  rejected: "Human rejected",
  insufficient_evidence: "Approval blocked: insufficient evidence",
};

function VerificationPlan({ result }: { result: Investigation }) {
  return (
    <section>
      <h3>Verification plan</h3>
      {result.plan.length ? (
        <ol className="plan">
          {result.plan.map((step) => (
            <li key={step.id}>
              <strong>{step.title}</strong>
              {step.mode === "manual" || !step.command.length ? (
                <p className="manual">Manual confirmation required</p>
              ) : (
                <>
                  <code className="command">{step.command.join(" ")}</code>
                  <p className="directory">Working directory: {step.working_directory || "."}</p>
                </>
              )}
              <p className="detail">{step.rationale}</p>
              <div className="links">
                {step.evidence_ids.map((id) => {
                  const source = result.evidence.find((item) => item.id === id);
                  if (!source) return <span key={id}>{id}</span>;
                  const { failure } = source;
                  return (
                    <Fragment key={id}>
                      <a href={source.source_url} target="_blank" rel="noreferrer">
                        Source: {source.title}
                      </a>
                      {failure && failure.job_url !== source.source_url && (
                        <a href={failure.job_url} target="_blank" rel="noreferrer">
                          Failed job: {failure.job}
                        </a>
                      )}
                    </Fragment>
                  );
                })}
              </div>
            </li>
          ))}
        </ol>
      ) : <p className="detail">No supported verification steps. Check the evidence before proceeding.</p>}
      <p className="detail">Approval records a decision only. IssuePilot never runs commands or posts to GitHub.</p>
    </section>
  );
}

function InvestigationView({ result, report, events, loading, onDecide }: {
  result: Investigation;
  report: { snapshot: HistoricalCase; comparison: Comparison } | null;
  events: InvestigationEvent[];
  loading: boolean;
  onDecide: (decision: "approve" | "reject") => void;
}) {
  return (
    <div className="evidence-stack">
      <div>
        <div className="status-row"><span className="mode">{result.repository.owner}/{result.repository.name}</span><span className="approval">{STATUS_LABELS[result.status]}</span></div>
        <p className="result-title">{result.title}</p>
      </div>
      {report ? <ReplayComparison {...report} /> : null}
      <VerificationPlan result={result} />
      <section><h3>Hypotheses</h3><ol className="hypotheses">{result.hypotheses.map((item) => <li key={item.id}><strong>{item.status}</strong><span>{item.statement}</span></li>)}</ol></section>
      <section><h3>GitHub evidence</h3><ol className="citations">{result.evidence.map((item) => (
        <li key={item.id}>
          <a href={item.source_url} target="_blank" rel="noreferrer">{item.title}</a>
          <div className="evidence-meta"><code>{item.id}</code><code>{item.tool}</code></div>
          <p>{item.preview}</p>
        </li>
      ))}</ol></section>
      {result.quality ? <section><h3>Quality policy</h3><p className="approval">{result.quality.risk_level.toUpperCase()} RISK</p><ol className="trace-spans">{result.quality.checks.map((check) => <li key={check.id}>{check.passed ? "PASS" : "REVIEW"} · {check.detail}</li>)}</ol></section> : null}
      <article className="draft"><h3>Cited draft</h3><pre>{result.draft}</pre></article>
      <section><h3>Replayable trajectory</h3><ol className="trace-spans">{events.map((event) => <li key={event.sequence}>{String(event.sequence).padStart(2, "0")} · {event.name}</li>)}</ol></section>
      {result.status === "awaiting_approval" ? <div className="decision-row">{result.quality?.approval_allowed !== false ? <button type="button" disabled={loading} onClick={() => onDecide("approve")}>Approve evidence draft</button> : null}<button className="secondary" type="button" disabled={loading} onClick={() => onDecide("reject")}>Reject draft</button></div> : null}
      <a className="secondary" href={`/api/investigations/${result.id}/audit.zip`} download>Download audit bundle</a>
      <p className="trace-id">THREAD / {result.id} · PUBLISHED / {String(result.published)}</p>
    </div>
  );
}
