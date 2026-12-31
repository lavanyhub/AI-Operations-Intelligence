import { useEffect, useState } from "react";
import { flushSync } from "react-dom";
import "./App.css";
import { getJSON } from "./api.js";
import Investigate from "./Investigate.jsx";
import Live from "./Live.jsx";
import Audit from "./Audit.jsx";
import Profit from "./Profit.jsx";
import Evaluation from "./Evaluation.jsx";

const SECTIONS = [
  ["investigate", "Investigate", "Ask why cancellations moved", "Ask why cancellations moved in a month. The agent gathers evidence, writes a report and checks it.", Investigate],
  ["live", "Live monitoring", "Payments as they happen", "Simulated payments in real time. Spikes open incidents, and the agent writes up the evidence.", Live],
  ["evaluation", "Accuracy", "Measured against the answer", "The agent run on every month and scored by code against the cause planted in the data.", Evaluation],
  ["audit", "Audit trail", "What each run saw and did", "Every run's evidence, document excerpts, attempts and check results.", Audit],
  ["profit", "Profit bridge", "Why profit changed", "Split a change in profit into volume, price and cost, per product.", Profit],
];

function fromHash() {
  const h = window.location.hash.replace("#", "");
  return SECTIONS.some(([k]) => k === h) ? h : "investigate";
}

function startTheme() {
  try {
    const saved = localStorage.getItem("novaflow-theme");
    if (saved === "light" || saved === "dark") return saved;
  } catch { /* storage blocked */ }
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

// The current failure rate on every page: the one thing an operator always wants to see.
function Pulse() {
  const [d, setD] = useState(null);
  const [hist, setHist] = useState([]);
  useEffect(() => {
    let stop = false, t;
    const tick = async () => {
      try {
        const s = await getJSON("/live/status");
        if (stop) return;
        setD(s);
        setHist((s.series || []).map((p) => (p.total ? (100 * p.failed) / p.total : 0)).slice(-40));
      } catch { if (!stop) setD(null); }
      if (!stop) t = setTimeout(tick, 10000);
    };
    tick();
    return () => { stop = true; clearTimeout(t); };
  }, []);
  const rate = d && d.total ? (100 * d.failed) / d.total : null;
  const open = d && d.incidents?.some((i) => !i.resolved_at);
  const max = Math.max(10, ...hist);
  const path = hist.map((v, i) => `${i ? "L" : "M"}${((i * 200) / Math.max(1, hist.length - 1)).toFixed(1)},${(26 - (v / max) * 24).toFixed(1)}`).join("");
  return (
    <a className="pulse" href="#live" style={{ textDecoration: "none", color: "inherit" }} aria-label="Live payment failure rate">
      <div className="pulse-row">
        <span className="pulse-label">Payments failing now</span>
        <b>{rate === null ? "-" : `${rate.toFixed(1)}%`}</b>
      </div>
      <span className="pulse-state">
        <span className={`pulse-dot ${d ? (open ? "bad" : "ok") : ""}`} />
        {d ? (open ? "Incident open" : "Normal") : "Connecting"}
      </span>
      {hist.length > 1 && <svg className="spark" viewBox="0 0 200 28" preserveAspectRatio="none" aria-hidden="true"><path d={path} /></svg>}
    </a>
  );
}

export default function App() {
  const [section, setSection] = useState(fromHash);
  const [theme, setTheme] = useState(startTheme);
  const [entering, setEntering] = useState(false);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem("novaflow-theme", theme); } catch { /* storage blocked */ }
  }, [theme]);

  useEffect(() => {
    const on = () => {
      const next = fromHash();
      const swap = () => flushSync(() => setSection(next));
      const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
      if (document.startViewTransition && !reduce) document.startViewTransition(swap);
      else { swap(); setEntering(true); }
      window.scrollTo({ top: 0, behavior: reduce ? "auto" : "smooth" });
    };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);

  const [, title, , blurb, Page] = SECTIONS.find(([k]) => k === section);
  useEffect(() => { document.title = `${title} | NovaFlow operations`; }, [title]);

  return (
    <div className="shell">
      <aside className="side">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">N</span>
          <div><b>NovaFlow</b><span>Operations analyst</span></div>
        </div>
        <Pulse />
        <nav className="nav" aria-label="Sections">
          {SECTIONS.map(([k, label, hint]) => (
            <a key={k} href={`#${k}`} aria-current={k === section ? "page" : undefined}>
              <span>{label}</span><small>{hint}</small>
            </a>
          ))}
        </nav>
        <div className="side-foot">
          <div className="theme" role="group" aria-label="Colour theme">
            <button type="button" aria-pressed={theme === "light"} onClick={() => setTheme("light")}>Light</button>
            <button type="button" aria-pressed={theme === "dark"} onClick={() => setTheme("dark")}>Dark</button>
          </div>
          <a href="https://github.com/lavanyhub/AI-Operations-Intelligence">Source code on GitHub</a>
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          <div><h1>{title}</h1><p>{blurb}</p></div>
        </header>
        <main className={`page ${entering ? "enter" : ""}`} key={section} onAnimationEnd={() => setEntering(false)}>
          <Page />
        </main>
        <footer className="foot">
          NovaFlow is a made-up company with synthetic data; the Olist sample in the profit bridge is real. Numbers come
          from code. Report wording comes from a language model and is checked by rules, so read the evidence before acting on it.
        </footer>
      </div>
    </div>
  );
}
