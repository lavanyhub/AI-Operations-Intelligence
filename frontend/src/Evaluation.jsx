import { useEffect, useState } from "react";
import { getJSON, monthLabel, when } from "./api.js";

const COLS = [
  ["confidence_ok", "Confidence", "Code-set label: High for October, Low for calm months"],
  ["finding_ok", "Finding", "October names the payment gateway link; calm months do not invent one"],
  ["numbers_ok", "Numbers", "Every number appears in the facts or documents"],
  ["no_causal_ok", "No overclaiming", "No 'caused by' or 'due to'"],
  ["checks_ok", "Rule checks", "Final report passed every rule"],
  ["source_ok", "Source", "October cites incident report INC-007"],
];

function Cell({ v }) {
  if (v === null || v === undefined) return <td className="na">n/a</td>;
  return <td className={v ? "cell-ok" : "cell-bad"}><span>{v ? "Pass" : "Fail"}</span></td>;
}

export default function Evaluation() {
  const [data, setData] = useState(null);
  const [err, setErr] = useState(null);
  useEffect(() => { getJSON("/evaluation").then(setData).catch((e) => setErr(e.message)); }, []);
  if (err) return <p role="alert" className="notice bad">{err}</p>;
  if (!data) return <p className="muted">Loading...</p>;
  if (!data.length) return <p className="muted">No evaluation has been run yet. Run <code>python scripts/evaluate.py</code>.</p>;
  return (
    <div>
      <p className="muted">
        The agent was run on every month that has a baseline, and each report was scored by code against the answer
        planted in the data: only October 2026 has a real cause. A good agent finds it there and stays calm everywhere
        else, without inventing a story.
      </p>
      {data.map((e) => (
        <section className="card" key={e.model + e.run_at}>
          <div className="scorehead">
            <div><div className="score">{e.months_correct}/{e.months}</div><span className="muted small">months right</span></div>
            <div>
              <h2 style={{ margin: 0 }}>{e.model}</h2>
              <p className="muted small">Overall {e.overall_score}%. Run {when(e.run_at)}{e.commit ? `, code version ${e.commit}` : ""}; about {e.avg_seconds} s and {e.avg_attempts} attempts per month.</p>
            </div>
          </div>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Month</th><th>Expected</th>{COLS.map(([k, l, h]) => <th key={k} title={h}>{l}</th>)}<th>Attempts</th><th>Score</th></tr></thead>
              <tbody>
                {e.rows.map((r) => (
                  <tr key={r.month} title={r.finding_text || r.error || ""}>
                    <td><b>{monthLabel(r.month)}</b></td><td className="small">{r.error ? "run failed" : r.expected}</td>
                    {COLS.map(([k]) => <Cell key={k} v={r.error ? false : r[k]} />)}
                    <td>{r.attempts ?? "-"}</td><td><b>{r.score}%</b></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted small">Hover a row to read the report's finding. Column headers explain each test.</p>
        </section>
      ))}
    </div>
  );
}
