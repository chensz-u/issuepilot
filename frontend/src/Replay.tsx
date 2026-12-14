export type HistoricalCase = {
  id: string;
  repository: string;
  title: string;
  body: string;
  revision: string;
  run_url: string;
  language: string;
};

type Metrics = {
  mode: "command" | "manual" | "none";
  command: string[];
  working_directory: string;
  evidence_hits: number;
  evidence_total: number;
  wrong_citations: number;
  command_match: boolean;
  plan_correct: boolean;
  tool_calls: number;
  http_reads: number;
  elapsed_ms: number;
};

export type Comparison = {
  before: Metrics;
  after: Metrics;
  fix_url: string;
  success_url: string;
  note: string;
};

export function ReplayPicker({ cases, selected, onSelect }: {
  cases: HistoricalCase[];
  selected: HistoricalCase;
  onSelect: (id: string) => void;
}) {
  return (
    <>
      <label htmlFor="case">Historical case</label>
      <select id="case" value={selected.id} onChange={(event) => onSelect(event.target.value)}>
        {cases.map((item) => (
          <option key={item.id} value={item.id}>
            {item.language} · {item.repository} · {item.title}
          </option>
        ))}
      </select>
      <div className="snapshot">
        <div className="status-row">
          <span className="mode">{selected.language}</span>
          <code title={selected.revision}>{selected.revision.slice(0, 12)}</code>
        </div>
        <p className="repository">{selected.repository}</p>
        <strong>{selected.title}</strong>
        <p className="detail">{selected.body}</p>
        <a href={selected.run_url} target="_blank" rel="noreferrer">Failed run</a>
      </div>
      <p className="detail">
        Replay a saved GitHub snapshot offline. IssuePilot never executes the suggested commands.
      </p>
    </>
  );
}

const rows: [string, (metrics: Metrics) => string][] = [
  ["Proposed action", (m) => m.mode === "manual" ? "Manual review" : m.command.join(" ") || "No plan"],
  ["Working directory", (m) => m.mode === "command" ? m.working_directory : "—"],
  ["Action match", (m) => m.command_match ? "Yes" : "No"],
  ["Grounded plan", (m) => m.plan_correct ? "Yes" : "No"],
  ["Evidence hits", (m) => `${m.evidence_hits} / ${m.evidence_total}`],
  ["Wrong citations", (m) => String(m.wrong_citations)],
  ["Tool calls", (m) => String(m.tool_calls)],
  ["Snapshot reads", (m) => String(m.http_reads)],
  ["Offline time", (m) => `${Number(m.elapsed_ms.toFixed(2))} ms`],
];

export function ReplayComparison({ comparison, snapshot }: {
  comparison: Comparison;
  snapshot: HistoricalCase;
}) {
  return (
    <section className="comparison">
      <h3>Historical replay</h3>
      <p className="detail">
        Failed revision <a href={snapshot.run_url} target="_blank" rel="noreferrer">
          {snapshot.revision.slice(0, 12)}
        </a>. Both versions use the same snapshot. V4 timing was recorded with
        the baseline. V5 timing comes from this replay. Both runs are offline.
      </p>
      <table aria-label="Before and after">
        <thead>
          <tr><th scope="col">Metric</th><th scope="col">Before · V4</th><th scope="col">After · V5</th></tr>
        </thead>
        <tbody>
          {rows.map(([name, format]) => (
            <tr key={name}>
              <th scope="row">{name}</th>
              <td>{format(comparison.before)}</td>
              <td>{format(comparison.after)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="detail">{comparison.note}</p>
      <div className="links">
        <a href={comparison.fix_url} target="_blank" rel="noreferrer">Fix commit</a>
        <a href={comparison.success_url} target="_blank" rel="noreferrer">Passing run</a>
      </div>
    </section>
  );
}
