import { useEffect, useState } from "react";
import "./App.css";
import Investigate from "./Investigate.jsx";
import Live from "./Live.jsx";
import Audit from "./Audit.jsx";
import Profit from "./Profit.jsx";
import Evaluation from "./Evaluation.jsx";

const TABS = [
  ["investigate", "Investigate", "Ask why cancellations moved in a month", Investigate],
  ["live", "Live monitoring", "Payments as they happen, incidents and service health", Live],
  ["evaluation", "Accuracy", "How often the agent gets it right, measured", Evaluation],
  ["audit", "Audit trail", "Everything each run saw and did", Audit],
  ["profit", "Profit bridge", "Why profit changed between two periods", Profit],
];

function current() {
  const h = window.location.hash.replace("#", "");
  return TABS.some(([k]) => k === h) ? h : "investigate";
}

export default function App() {
  const [tab, setTab] = useState(current);
  useEffect(() => {
    const on = () => setTab(current());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  const [, , blurb, Page] = TABS.find(([k]) => k === tab);
  return (
    <div className="app">
      <header className="top">
        <h1>NovaFlow operations</h1>
        <p className="muted">
          An AI operations analyst for a made-up software company with 50,000 customers. Code does the numbers, the
          model writes, rules check every report.
        </p>
        <nav className="tabs" aria-label="Sections">
          {TABS.map(([k, label]) => (
            <a key={k} href={`#${k}`} aria-current={k === tab ? "page" : undefined}>{label}</a>
          ))}
        </nav>
      </header>
      <p className="tab-blurb">{blurb}</p>
      <Page />
      <footer className="foot">
        All data is synthetic, except the Olist sample in the profit bridge. Numbers come from code; report wording comes
        from a language model and is checked by rules, so read the evidence before acting on it.{" "}
        <a href="https://github.com/lavanyhub/AI-Operations-Intelligence">Source code on GitHub</a>
      </footer>
    </div>
  );
}
