import { useEffect, useRef, useState } from "react";
import "./App.css";
import { getJSON } from "./api.js";
import Investigate from "./Investigate.jsx";
import Live from "./Live.jsx";
import Audit from "./Audit.jsx";
import Profit from "./Profit.jsx";
import Evaluation from "./Evaluation.jsx";

// One long page: every section is stacked, the sidebar scrolls to it, and the current one is highlighted.
// Each section has its own accent colour so you always know where you are.
const SECTIONS = [
  ["investigate", "Investigate", "Ask why cancellations moved", "Ask why cancellations moved in a month. The agent gathers evidence, writes a report and checks it.", Investigate, "blue"],
  ["live", "Live monitoring", "Payments as they happen", "Simulated payments in real time. Spikes open incidents, and the agent writes up the evidence.", Live, "teal"],
  ["evaluation", "Accuracy", "Measured against the answer", "The agent run on every month and scored by code against the cause planted in the data.", Evaluation, "violet"],
  ["audit", "Audit trail", "What each run saw and did", "Every run's evidence, document excerpts, attempts and check results.", Audit, "amber"],
  ["profit", "Profit bridge", "Why profit changed", "Split a change in profit into volume, price and cost, per product.", Profit, "rose"],
];

function startTheme() {
  try {
    const saved = localStorage.getItem("novaflow-theme");
    if (saved === "light" || saved === "dark") return saved;
  } catch { /* storage blocked */ }
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

// The current failure rate on every screen: the one number an operator always wants to see.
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
    <a className="pulse" href="#live" aria-label="Live payment failure rate">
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
  const [theme, setTheme] = useState(startTheme);
  const [current, setCurrent] = useState(SECTIONS[0][0]);
  const [progress, setProgress] = useState(0);
  const main = useRef(null);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem("novaflow-theme", theme); } catch { /* storage blocked */ }
  }, [theme]);

  // open at the section in the link, e.g. .../#live
  useEffect(() => {
    const id = window.location.hash.replace("#", "");
    if (id) requestAnimationFrame(() => document.getElementById(id)?.scrollIntoView({ behavior: "auto" }));
  }, []);

  // which section is on screen, and slide each section in the first time it appears
  useEffect(() => {
    const secs = [...main.current.querySelectorAll(".sec")];
    const reveal = new IntersectionObserver((entries) => {
      entries.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("in"); reveal.unobserve(e.target); } });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.02 });
    secs.forEach((s) => reveal.observe(s));

    const onScroll = () => {
      const line = window.innerHeight * 0.35;
      let id = secs[0].id;
      for (const s of secs) if (s.getBoundingClientRect().top <= line) id = s.id;
      if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4) id = secs[secs.length - 1].id;
      setCurrent((c) => {
        if (c !== id) history.replaceState(null, "", `#${id}`);
        return id;
      });
      const max = document.documentElement.scrollHeight - window.innerHeight;
      setProgress(max > 0 ? window.scrollY / max : 0);
    };
    let raf = 0;
    const tick = () => { cancelAnimationFrame(raf); raf = requestAnimationFrame(onScroll); };
    window.addEventListener("scroll", tick, { passive: true });
    window.addEventListener("resize", tick);
    onScroll();
    return () => { reveal.disconnect(); window.removeEventListener("scroll", tick); window.removeEventListener("resize", tick); };
  }, []);

  const go = (id) => (e) => {
    e.preventDefault();
    document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  return (
    <div className="shell">
      <div className="progress" style={{ transform: `scaleX(${progress})` }} aria-hidden="true" />
      <aside className="side">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">N</span>
          <div><b>NovaFlow</b><span>Operations analyst</span></div>
        </div>
        <Pulse />
        <nav className="nav" aria-label="Sections">
          {SECTIONS.map(([k, label, hint, , , tone]) => (
            <a key={k} href={`#${k}`} className={`tone-${tone}`} onClick={go(k)} aria-current={k === current ? "true" : undefined}>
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

      <div className="main" ref={main}>
        <header className="hero">
          <h1>Why did the numbers move, and can you trust the answer?</h1>
          <p>
            NovaFlow is an AI operations analyst for a subscription business. It investigates cancellations, watches
            payments live, and every report it writes is checked by code before you see it. Scroll down to go through each part.
          </p>
          <div className="hero-links">
            {SECTIONS.map(([k, label, , , , tone]) => (
              <a key={k} href={`#${k}`} onClick={go(k)} className={`chip tone-${tone}`}>{label}</a>
            ))}
          </div>
        </header>

        {SECTIONS.map(([k, title, , blurb, Page, tone], i) => (
          <section key={k} id={k} className={`sec tone-${tone}`} aria-labelledby={`${k}-h`}>
            <div className="sec-head">
              <div>
                <h2 id={`${k}-h`}>{title}</h2>
                <p>{blurb}</p>
              </div>
              {i < SECTIONS.length - 1 && (
                <a className="next" href={`#${SECTIONS[i + 1][0]}`} onClick={go(SECTIONS[i + 1][0])}>
                  Next: {SECTIONS[i + 1][1]} <span aria-hidden="true">&#8595;</span>
                </a>
              )}
            </div>
            <div className="sec-body"><Page /></div>
          </section>
        ))}

        <footer className="foot">
          NovaFlow is a made-up company with synthetic data; the Olist sample in the profit bridge is real. Numbers come
          from code. Report wording comes from a language model and is checked by rules, so read the evidence before acting on it.
        </footer>
      </div>
    </div>
  );
}
