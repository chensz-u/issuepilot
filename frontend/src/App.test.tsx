// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { App, type Investigation } from "./App";
import { ReplayComparison } from "./Replay";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const awaiting: Investigation = {
  id: "investigation-1",
  repository: { owner: "acme", name: "widget" },
  title: "Cache failure",
  body: "CI package cache is locked",
  status: "awaiting_approval",
  evidence: [
    {
      id: "issue-7",
      kind: "issue",
      title: "Cache repair",
      preview: "Stop the worker and clear only its cache.",
      source_url: "https://github.com/acme/widget/issues/7",
      tool: "search_issues",
    },
  ],
  hypotheses: [
    {
      id: "hypothesis-1",
      statement: "The worker may hold the package cache lock.",
      status: "supported",
      evidence_ids: ["issue-7"],
    },
  ],
  plan: [
    {
      id: "verify-supported-evidence",
      title: "Reproduce the supported repository evidence",
      command: ["python", "-m", "pytest", "-q"],
      rationale: "Run the repository test suite before changing code.",
      evidence_ids: ["issue-7"],
      status: "proposed",
    },
  ],
  quality: {
    risk_level: "medium",
    supported_evidence_count: 1,
    rejected_evidence_count: 0,
    tool_error_count: 0,
    approval_allowed: true,
    checks: [
      { id: "grounded_evidence", passed: true, detail: "1 supported evidence artifact(s)" },
      { id: "multiple_sources", passed: false, detail: "Single-source risk remains." },
      { id: "tool_health", passed: true, detail: "0 tool error artifact(s)" },
    ],
  },
  draft: "Investigate the worker cache lock [issue-7].",
  publishable_comment: null,
  published: false,
};

describe("IssuePilot investigation console", () => {
  it("renders repository evidence trajectory and human approval", async () => {
    const start = vi.fn().mockResolvedValue(awaiting);
    const replay = vi.fn().mockResolvedValue([
      { sequence: 1, name: "validate", payload: { status: "running" } },
      { sequence: 2, name: "tools", payload: {} },
      { sequence: 3, name: "awaiting_approval", payload: {} },
    ]);
    const decide = vi.fn().mockResolvedValue({
      ...awaiting,
      status: "approved",
      publishable_comment: awaiting.draft,
    });
    render(<App startInvestigation={start} replayEvents={replay} decide={decide} />);

    expect(screen.getByLabelText("Repository")).toHaveValue("chensz-u/issuepilot");
    fireEvent.change(screen.getByLabelText("Repository"), { target: { value: "acme/widget" } });
    fireEvent.click(screen.getByRole("button", { name: "Start investigation" }));

    expect(await screen.findByText("Awaiting human approval")).toBeInTheDocument();
    expect(screen.getByText("The worker may hold the package cache lock.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Cache repair" })).toHaveAttribute(
      "href",
      "https://github.com/acme/widget/issues/7",
    );
    expect(screen.getByText("search_issues")).toBeInTheDocument();
    expect(screen.getByText("python -m pytest -q")).toBeInTheDocument();
    expect(screen.getByText("MEDIUM RISK")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Download audit bundle" })).toHaveAttribute(
      "href",
      "/api/investigations/investigation-1/audit.zip",
    );
    expect(screen.getByText("02 · tools")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Approve evidence draft" }));
    expect(await screen.findByText("Human approved")).toBeInTheDocument();
    expect(decide).toHaveBeenCalledWith("investigation-1", "approve");
  });

  it("hides approval but keeps rejection when quality policy blocks it", async () => {
    render(
      <App
        startInvestigation={vi.fn().mockResolvedValue({
          ...awaiting,
          quality: { ...awaiting.quality!, approval_allowed: false },
        })}
        replayEvents={vi.fn().mockResolvedValue([])}
        decide={vi.fn()}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Start investigation" }));

    expect(await screen.findByText("Awaiting human approval")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve evidence draft" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reject draft" })).toBeInTheDocument();
  });

  it("replays the selected snapshot, compares verification and keeps the replay linked through approval", async () => {
    const snapshot = {
      id: "widget-build", title: "Widget CI failed", body: "A test failed in a nested project.",
      language: "TypeScript", repository: "acme/widget", revision: "abc123456789",
      run_url: "https://github.com/acme/widget/actions/runs/10",
    };
    const result: Investigation = {
      ...awaiting,
      title: snapshot.title,
      evidence: [
        ...awaiting.evidence,
        {
          id: "workflow-10", kind: "workflow", title: "CI", preview: "Client failed",
          tool: "inspect_failed_workflows", source_url: snapshot.run_url,
          failure: { job: "Client", job_url: `${snapshot.run_url}/job/42` },
        },
      ],
      plan: [{
        ...awaiting.plan[0], command: ["npm", "test"], mode: "command", working_directory: "client",
        evidence_ids: ["workflow-10", "issue-7"],
      }],
    };
    const before = {
      mode: "command", command: ["pytest"], working_directory: ".", command_match: false,
      plan_correct: false, evidence_hits: 1,
      evidence_total: 2, wrong_citations: 1, tool_calls: 5, http_reads: 6, elapsed_ms: 12.5,
    };
    const comparison = {
      before,
      after: { ...before, command: ["npm", "test"], working_directory: "client", command_match: true, plan_correct: true,
        evidence_hits: 2, wrong_citations: 0, http_reads: 8, elapsed_ms: 14.25 },
      fix_url: "https://github.com/acme/widget/commit/123",
      success_url: "https://github.com/acme/widget/actions/runs/11",
      note: "A follow-up commit restored the build.",
    };
    const request = vi.fn()
      .mockResolvedValueOnce(Response.json([{...snapshot, id: "other", title: "Another case"}, snapshot]))
      .mockResolvedValueOnce(Response.json({ investigation: result, comparison }));
    vi.stubGlobal("fetch", request);
    const replay = vi.fn().mockResolvedValue([{ sequence: 1, name: "tools", payload: {} }]);
    const decide = vi.fn().mockResolvedValue({ ...result, status: "approved" });
    const start = vi.fn().mockResolvedValue(awaiting);
    render(<App startInvestigation={start} replayEvents={replay} decide={decide} />);

    fireEvent.click(screen.getByRole("button", { name: "Historical replay" }));
    fireEvent.change(await screen.findByLabelText("Historical case"), { target: { value: snapshot.id } });
    expect(screen.getByText(snapshot.body)).toBeVisible();
    expect(screen.getByRole("link", { name: "Failed run" })).toHaveAttribute("href", snapshot.run_url);
    fireEvent.click(screen.getByRole("button", { name: "Replay case" }));
    const table = await screen.findByRole("table", { name: "Before and after" });
    expect(request).toHaveBeenCalledWith("/api/replays");
    expect(request).toHaveBeenCalledWith("/api/replays/widget-build", {method: "POST"});
    expect(start).not.toHaveBeenCalled();
    expect(replay).toHaveBeenCalledWith(result.id);
    expect(within(table).getByText("pytest")).toBeVisible();
    expect(within(table).getByText("npm test")).toBeVisible();
    expect(within(table).getByText("2 / 2")).toBeVisible();
    expect(within(table).getByText("14.25 ms")).toBeVisible();
    expect(within(table).getByRole("row", { name: "Action match No Yes" })).toBeVisible();
    expect(within(table).getByRole("row", { name: "Grounded plan No Yes" })).toBeVisible();
    expect(screen.getByText(/V4 timing was recorded .*V5 timing comes from this replay/)).toBeVisible();
    expect(screen.getByRole("link", { name: "Fix commit" })).toHaveAttribute("href", comparison.fix_url);
    expect(screen.getByRole("link", { name: "Passing run" })).toHaveAttribute("href", comparison.success_url);
    expect(screen.getByRole("link", { name: "Source: Cache repair" })).toHaveAttribute("href", awaiting.evidence[0].source_url);
    expect(screen.getByRole("link", { name: "Source: CI" })).toHaveAttribute("href", snapshot.run_url);
    expect(screen.getByRole("link", { name: "Failed job: Client" })).toHaveAttribute(
      "href", `${snapshot.run_url}/job/42`,
    );
    expect(screen.getByText("Working directory: client")).toBeVisible();

    fireEvent.click(screen.getByRole("button", {name: "Approve evidence draft"}));
    expect(await screen.findByText("Human approved")).toBeVisible();
    expect(table).toBeVisible();
    expect(screen.getByRole("link", { name: "Download audit bundle" })).toHaveAttribute(
      "href", "/api/investigations/investigation-1/audit.zip");
    fireEvent.click(screen.getByRole("button", {name: "Live investigation"}));
    fireEvent.click(screen.getByRole("button", {name: "Start investigation"}));
    expect(await screen.findByText("Awaiting human approval")).toBeVisible();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("distinguishes manual review from a missing plan and action matches from grounded plans", () => {
    const snapshot = {
      id: "runner", title: "Environment failed", body: "Runner setup failed", language: "TypeScript",
      repository: "acme/widget", revision: "abc123456789", run_url: "https://github.com/acme/widget/actions/runs/10",
    };
    const before = {
      mode: "none" as const, command: [], working_directory: ".", command_match: false, plan_correct: false,
      evidence_hits: 1, evidence_total: 2, wrong_citations: 0, tool_calls: 3, http_reads: 4, elapsed_ms: 11,
    };
    render(<ReplayComparison snapshot={snapshot} comparison={{
      before, after: { ...before, mode: "manual", command_match: true },
      fix_url: "https://github.com/acme/widget/commit/123",
      success_url: "https://github.com/acme/widget/actions/runs/11",
      note: "Verify the runner environment.",
    }} />);
    expect(screen.getByRole("row", { name: "Proposed action No plan Manual review" })).toBeVisible();
    expect(screen.getByRole("row", { name: "Working directory — —" })).toBeVisible();
    expect(screen.getByRole("row", { name: "Action match No Yes" })).toBeVisible();
    expect(screen.getByRole("row", { name: "Grounded plan No No" })).toBeVisible();
  });

  it("requests manual confirmation when no command is supported", async () => {
    const manual: Investigation = {
      ...awaiting,
      plan: [{ ...awaiting.plan[0], mode: "manual", command: [], rationale: "Confirm the project directory." }],
    };
    render(<App startInvestigation={async () => manual} replayEvents={async () => []} />);
    fireEvent.click(screen.getByRole("button", {name: "Start investigation"}));
    expect(await screen.findByText("Manual confirmation required")).toBeVisible();
    expect(screen.getByText("Confirm the project directory.")).toBeVisible();
    expect(screen.queryByText("python -m pytest -q")).not.toBeInTheDocument();
  });

  it("keeps live investigation available if the historical catalog fails", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("", {status: 503})));
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Historical replay" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load historical cases");
    fireEvent.click(screen.getByRole("button", {name: "Live investigation"}));
    expect(screen.getByRole("button", { name: "Start investigation" })).toBeEnabled();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
