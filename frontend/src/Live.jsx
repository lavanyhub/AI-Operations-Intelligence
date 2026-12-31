import { useEffect, useRef, useState } from "react";
import { getJSON, when, fmt } from "./api.js";

function Chart({ series }) {
  if (!series.length) return <p className="muted">No payments in the last 30 minutes.</p>;
  const pts = series.map((s) => ({ t: new Date(s.t), rate: s.total ? (100 * s.failed) / s.total : 0, n: s.total }));
  const max = Math.max(10, ...pts.map((p) => p.rate)) * 1.15;
  const W = 640, H = 170, L = 34, B = 22, T = 8;
  const x = (i) => L + (i * (W - L - 6)) / Math.max(1, pts.length - 1);
  const y = (v) => T + (H - T - B) * (1 - v / max);
  const line = pts.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.rate).toFixed(1)}`).join("");
  const sorted = pts.map((p) => p.rate).sort((a, b) => a - b);
  const median = sorted[Math.floor(sorted.length / 2)];
  const ticks = [0, max / 2, max].map((v) => Math.round(v));
  return (
    <svg className="chart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Payment failure rate, every 30 seconds, last 30 minutes">
      {ticks.map((v) => (
        <g key={v}>
          <line x1={L} x2={W - 6} y1={y(v)} y2={y(v)} className="grid-line" />
          <text x={L - 6} y={y(v) + 4} textAnchor="end" className="axis">{v}%</text>
        </g>
      ))}
      <line x1={L} x2={W - 6} y1={y(median)} y2={y(median)} className="median-line" />
      <text x={W - 8} y={y(median) - 5} textAnchor="end" className="axis">typical {median.toFixed(1)}%</text>
      <path d={`${line}L${x(pts.length - 1)},${H - B}L${x(0)},${H - B}Z`} className="area" />
      <path d={line} className="series" />
      {pts.map((p, i) =>
        i % Math.ceil(pts.length / 6) === 0 ? (
          <text key={i} x={x(i)} y={H - 6} textAnchor="middle" className="axis">
            {p.t.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}
          </text>
        ) : null
      )}
      {pts.map((p, i) => (
        <circle key={`c${i}`} cx={x(i)} cy={y(p.rate)} r="7" className="hit">
          <title>{`${p.t.toLocaleTimeString()}: ${p.rate.toFixed(1)}% of ${p.n} payments failed`}</title>
        </circle>
      ))}
    </svg>
  );
}

export default function Live() {
  const [d, setD] = useState(null);
  const [err, setErr] = useState(null);
  const open = useRef(new Set());

  useEffect(() => {
    let stop = false, timer;
    async function tick() {
      try {
        const data = await getJSON("/live/status");
        if (!stop) { setD(data); setErr(null); }
      } catch (e) {
        if (!stop) setErr(e.message);
      }
      if (!stop) timer = setTimeout(tick, 5000);
    }
    tick();
    return () => { stop = true; clearTimeout(timer); };
  }, []);

  if (err && !d) return <p role="alert" className="notice bad">Live data is not available: {err}</p>;
  if (!d) return <p className="muted">Loading live data...</p>;

  const rate = d.total ? (100 * d.failed) / d.total : 0;
  const openIncident = d.incidents.find((i) => !i.resolved_at);
  const state = openIncident ? ["bad", "Incident open"] : d.total ? ["ok", "Normal"] : ["", "No traffic"];
  return (
    <div className="live">
      <div className={`band ${state[0] || "idle"}`}>
        <div>
          <b>{openIncident ? `Incident ${openIncident.id} is open` : d.total ? "All payments flowing normally" : "No traffic yet"}</b>
          <p>
            Payments stream through Redis into PostgreSQL. A detector compares the last minute with the normal rate and
            opens an incident on a spike; the agent then writes up the evidence. A short outage is simulated every 30 minutes.
          </p>
        </div>
        <span className={`pill ${state[0]}`}>{state[1]}</span>
      </div>
      {err && <p role="alert" className="notice bad">Lost connection, retrying: {err}</p>}

      <div className="kpis">
        <div className="kpi"><span>Failure rate, last 60 s</span><b className={openIncident ? "bad-text" : ""}>{d.total ? rate.toFixed(1) + "%" : "-"}</b></div>
        <div className="kpi"><span>Payments, last 60 s</span><b>{fmt(d.total)}</b></div>
        <div className="kpi"><span>Failed, last 60 s</span><b>{fmt(d.failed)}</b></div>
        <div className="kpi"><span>Incidents so far</span><b>{fmt(d.incident_count)}</b></div>
      </div>

      <div className="two">
        <section className="card">
          <h2>Failure rate, every 30 seconds</h2>
          <Chart series={d.series} />
        </section>
        <section className="card">
          <h2>Services</h2>
          <ul className="services">
            {d.services.map((s) => (
              <li key={s.service}>
                <span className={`light ${s.ok ? "on" : "off"}`} aria-hidden="true" />
                <div>
                  <b>{s.service}</b> <span className="muted">{s.ok ? "running" : "not reporting"}</span>
                  {s.note && <p className="muted small">{s.note}</p>}
                </div>
              </li>
            ))}
          </ul>
        </section>
      </div>

      <section className="card">
        <h2>Recent incidents</h2>
        {d.incidents.length === 0 && <p className="muted">No incidents yet.</p>}
        {d.incidents.map((i, n) => {
          const mins = i.resolved_at ? (new Date(i.resolved_at) - new Date(i.started_at)) / 60000 : null;
          return (
            <details key={i.id} className="incident" open={n === 0 || open.current.has(i.id)}
              onToggle={(e) => (e.target.open ? open.current.add(i.id) : open.current.delete(i.id))}>
              <summary>
                <span className={`status ${i.resolved_at ? "status-done" : "status-failed"}`}>{i.resolved_at ? "resolved" : "open"}</span>
                <b>Incident {i.id}</b>
                <span className="muted">
                  {when(i.started_at)}, {(100 * i.failure_rate).toFixed(1)}% failing against a normal {(100 * i.baseline_rate).toFixed(1)}%
                  {mins !== null ? `, lasted ${mins.toFixed(1)} min` : ""}
                </span>
              </summary>
              <pre className="report-text">{i.report || "The agent has not written the report yet."}</pre>
            </details>
          );
        })}
      </section>
    </div>
  );
}
