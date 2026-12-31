import { useEffect, useState } from "react";
import { getJSON, monthLabel, when } from "./api.js";

function Run({ id, onBack }) {
  const [r, setR] = useState(null);
  const [err, setErr] = useState(null);
  useEffect(() => { getJSON(`/audit/runs/${id}`).then(setR).catch((e) => setErr(e.message)); }, [id]);
  if (err) return <p role="alert" className="notice bad">{err}</p>;
  if (!r) return <p className="muted">Loading...</p>;
  const f = r.final || {};
  return (
    <div>
      <button className="link" onClick={onBack}>&larr; All runs</button>
      <h2>{monthLabel(r.month)} &middot; {when(r.saved_at)}</h2>
      <p className="muted">
        Model {r.model}. Code version {r.code_version?.git_commit || "unknown"}
        {r.code_version?.uncommitted_changes ? " (with uncommitted changes)" : ""}. Confidence set by code:{" "}
        <span className={`badge badge-${String(r.confidence?.label).toLowerCase()}`}>{r.confidence?.label}</span>
      </p>

      <section className="card">
        <h3>Every attempt and what the checks found</h3>
        <ol className="trail">
          {(r.attempts || []).map((a) => (
            <li key={a.attempt} className={`step ${a.problems?.length ? "failed" : "done"}`}>
              <span className="dot" aria-hidden="true" />
              <div>
                <p className="step-name">Attempt {a.attempt}: {a.problems?.length ? `${a.problems.length} problem(s)` : "clean"}</p>
                {(a.problems || []).map((p, i) => <p key={i} className="step-detail">{p}</p>)}
                <details><summary className="small">Report from this attempt</summary><pre className="report-text">{a.report}</pre></details>
              </div>
            </li>
          ))}
        </ol>
        <p className={`verdict-line ${f.passed_all_checks ? "ok" : "warn"}`}>
          {f.passed_all_checks ? "Final report passed every check." : `Saved with ${f.remaining_problems?.length || 0} problem(s) still open.`}
        </p>
      </section>

      <section className="card">
        <h3>Document excerpts the model was given ({(r.excerpts_given_to_model || []).length})</h3>
        {(r.excerpts_given_to_model || []).map((e, i) => (
          <details key={i}><summary>{e.document}</summary><pre className="report-text">{e.text}</pre></details>
        ))}
      </section>

      <section className="card">
        <h3>Numbers calculated by code</h3>
        <ul className="facts">{(r.facts?.key_statements || []).map((k, i) => <li key={i}>{k}</li>)}</ul>
      </section>
    </div>
  );
}

export default function Audit() {
  const [runs, setRuns] = useState(null);
  const [err, setErr] = useState(null);
  const [open, setOpen] = useState(null);
  useEffect(() => { getJSON("/audit/runs").then(setRuns).catch((e) => setErr(e.message)); }, []);
  if (open) return <Run id={open} onBack={() => setOpen(null)} />;
  return (
    <div>
      <p className="muted">
        Every investigation saves a record: the numbers, the document excerpts the model saw, every attempt, what the
        checks found and the code version. So anyone can ask later why a report says what it says.
      </p>
      {err && <p role="alert" className="notice bad">{err}</p>}
      {runs && runs.length === 0 && <p className="muted">No runs recorded yet.</p>}
      {runs && runs.length > 0 && (
        <div className="table-wrap card">
          <table>
            <thead><tr><th>Month</th><th>Saved</th><th>Model</th><th>Confidence</th><th>Attempts</th><th>Checks</th><th>Excerpts</th><th>Code</th></tr></thead>
            <tbody>
              {runs.map((r) => (
                <tr key={r.run_id} tabIndex={0} onClick={() => setOpen(r.run_id)} onKeyDown={(e) => e.key === "Enter" && setOpen(r.run_id)}>
                  <td><b>{monthLabel(r.month)}</b></td><td>{when(r.saved_at)}</td><td>{r.model}</td>
                  <td><span className={`badge badge-${String(r.confidence).toLowerCase()}`}>{r.confidence}</span></td>
                  <td>{r.attempts}</td>
                  <td><span className={`status ${r.passed ? "status-done" : "status-running"}`}>{r.passed ? "passed" : "open problems"}</span></td>
                  <td>{r.excerpts}</td><td><code>{r.commit || "-"}</code></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
