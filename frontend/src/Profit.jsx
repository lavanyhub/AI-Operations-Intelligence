import { useState } from "react";
import { API, fmt } from "./api.js";
import Select from "./Select.jsx";

const FIELDS = [
  ["date", "Order date", /date|time|day/i],
  ["product", "Product or category", /product|item|sku|category/i],
  ["units", "Units sold", /unit|qty|quantity|count/i],
  ["price", "Selling price per unit", /price|sell|revenue/i],
  ["unit_cost", "Cost per unit", /cost|freight|cogs/i],
];
const EFFECTS = [["volume_effect", "Volume", "Selling more or fewer units"], ["price_effect", "Price", "Charging more or less per unit"],
  ["cost_effect", "Cost", "Paying more or less per unit"]];

function headers(text) {
  const line = text.split(/\r?\n/)[0] || "";
  return line.split(",").map((h) => h.trim().replace(/^"|"$/g, "")).filter(Boolean);
}
function guess(cols) {
  const used = new Set(), m = {};
  for (const [key, , re] of FIELDS) {
    const exact = cols.find((c) => c.toLowerCase() === key && !used.has(c));
    const hit = exact || cols.find((c) => re.test(c) && !used.has(c));
    if (hit) { m[key] = hit; used.add(hit); }
  }
  return m;
}
function halves(from, to) {
  const a = new Date(from), b = new Date(to), mid = new Date((a.getTime() + b.getTime()) / 2);
  const iso = (d) => d.toISOString().slice(0, 10);
  const next = new Date(mid); next.setDate(next.getDate() + 1);
  return { before_start: iso(a), before_end: iso(mid), after_start: iso(next), after_end: iso(b) };
}

function Bridge({ r }) {
  const max = Math.max(...EFFECTS.map(([k]) => Math.abs(r[k])), Math.abs(r.total_change), 1);
  const bar = (v) => (
    <span className="bar-track"><i className={v < 0 ? "neg" : "pos"} style={{ width: `${(50 * Math.abs(v)) / max}%`, [v < 0 ? "right" : "left"]: "50%" }} /></span>
  );
  return (
    <section className="card">
      <h2>Profit changed by <span className={r.total_change < 0 ? "bad-text" : "ok-text"}>{r.total_change < 0 ? "-" : "+"}{fmt(Math.abs(r.total_change), 2)}</span></h2>
      <p className="muted">Split into three effects that add up exactly to the total change.</p>
      <div className="bridge">
        {EFFECTS.map(([k, label, hint]) => (
          <div key={k} className="bridge-row"><span><b>{label}</b><small className="muted">{hint}</small></span>{bar(r[k])}<span className="num">{fmt(r[k], 2)}</span></div>
        ))}
        <div className="bridge-row total"><span><b>Total</b></span>{bar(r.total_change)}<span className="num">{fmt(r.total_change, 2)}</span></div>
      </div>
      <div className="two">
        {[["Products that lost most", r.top_losers], ["Products that gained most", r.top_gainers]].map(([title, rows]) => (
          <div key={title}><h3>{title}</h3><table><thead><tr><th>Product</th><th>Change</th><th>Volume</th><th>Price</th><th>Cost</th></tr></thead>
            <tbody>{rows.map((p) => <tr key={p.product}><td>{p.product}</td><td className="num">{fmt(p.total_change)}</td><td className="num">{fmt(p.volume_effect)}</td><td className="num">{fmt(p.price_effect)}</td><td className="num">{fmt(p.cost_effect)}</td></tr>)}</tbody></table></div>
        ))}
      </div>
    </section>
  );
}

export default function Profit() {
  const [file, setFile] = useState(null);
  const [cols, setCols] = useState([]);
  const [map, setMap] = useState({});
  const [ds, setDs] = useState(null);
  const [period, setPeriod] = useState(null);
  const [res, setRes] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);

  async function pick(f) {
    setErr(null); setDs(null); setRes(null); setFile(f);
    const c = headers(await f.slice(0, 4000).text());
    setCols(c); setMap(guess(c));
  }
  async function call(fn) {
    setBusy(true); setErr(null);
    try { await fn(); } catch (e) { setErr(e.message); } finally { setBusy(false); }
  }
  async function json(r) {
    const body = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof body.detail === "string" ? body.detail : `The API answered ${r.status}`);
    return body;
  }
  const loaded = (d, p) => { setDs(d); setPeriod(p || halves(d.date_from, d.date_to)); setRes(null); };
  const upload = () => call(async () => {
    const fd = new FormData(); fd.append("file", file); fd.append("mapping", JSON.stringify(map));
    loaded(await json(await fetch(`${API}/datasets`, { method: "POST", body: fd })));
  });
  const sample = () => call(async () => {
    loaded(await json(await fetch(`${API}/datasets/sample`, { method: "POST" })),
      { before_start: "2017-07-01", before_end: "2017-12-31", after_start: "2018-01-01", after_end: "2018-06-30" });
  });
  const run = () => call(async () => {
    setRes(await json(await fetch(`${API}/datasets/${ds.dataset_id}/profit-bridge?${new URLSearchParams(period)}`)));
  });

  return (
    <div>
      <p className="muted">
        Why did profit change between two periods? Upload sales rows (one row per sale) and the profit change is split
        into volume, price and cost effects, per product. Plain arithmetic, no AI.
      </p>
      <div className="steps2">
      <section className="card step-card">
        <h2><span className="step-no">1</span>Your data</h2>
        <div className="row-gap">
          <input type="file" accept=".csv" aria-label="Sales CSV file" onChange={(e) => e.target.files[0] && pick(e.target.files[0])} />
          <span className="muted">or</span>
          <button className="ghost" onClick={sample} disabled={busy}>Use the Olist sample (110,000 real Brazilian e-commerce sales)</button>
        </div>
        {cols.length > 0 && !ds && (
          <>
            <p className="muted">Match your columns. Guesses are filled in.</p>
            <div className="map">
              {FIELDS.map(([k, label]) => (
                <label key={k}>{label}
                  <Select label={label} value={map[k] || ""} placeholder="Choose a column"
                    onChange={(v) => setMap({ ...map, [k]: v })}
                    options={cols.map((c) => ({ value: c, label: c, tone: map[k] === c ? "ok" : undefined,
                      note: Object.entries(map).some(([f, v]) => v === c && f !== k) ? "used" : undefined }))} />
                </label>
              ))}
            </div>
            <button className="run" onClick={upload} disabled={busy || FIELDS.some(([k]) => !map[k])}>Upload</button>
          </>
        )}
        {ds && <p className="hint">{fmt(ds.rows_used)} rows ready ({fmt(ds.rows_dropped)} unusable rows dropped), {ds.products} products, {ds.date_from} to {ds.date_to}.</p>}
      </section>

      <section className={`card step-card ${ds && period ? "" : "off"}`}>
        <h2><span className="step-no">2</span>Compare two periods</h2>
        {!(ds && period) && <p className="muted">Load data in step 1 first.</p>}
      {ds && period && (
        <>
          <div className="map">
            {[["before_start", "Before: from"], ["before_end", "Before: to"], ["after_start", "After: from"], ["after_end", "After: to"]].map(([k, l]) => (
              <label key={k}>{l}<input type="date" value={period[k]} min={ds.date_from} max={ds.date_to} onChange={(e) => setPeriod({ ...period, [k]: e.target.value })} /></label>
            ))}
          </div>
          <button className="run" onClick={run} disabled={busy}>Explain the change</button>
        </>
      )}
      </section>
      </div>
      {err && <p role="alert" className="notice bad">{err}</p>}
      {res && <Bridge r={res} />}
    </div>
  );
}
