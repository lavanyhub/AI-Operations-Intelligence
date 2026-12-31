import { useEffect, useId, useRef, useState } from "react";

// A keyboard-friendly dropdown. Each option can carry a coloured dot (tone) and a short note.
// options: [{ value, label, tone?: "saved" | "running" | "ok" | "alert", note?: string }]
export default function Select({ value, options, onChange, label, legend, placeholder = "Choose" }) {
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const root = useRef(null);
  const list = useRef(null);
  const id = useId();
  const current = options.find((o) => o.value === value);

  useEffect(() => {
    if (!open) return undefined;
    setActive(Math.max(0, options.findIndex((o) => o.value === value)));
    const away = (e) => root.current && !root.current.contains(e.target) && setOpen(false);
    document.addEventListener("mousedown", away);
    return () => document.removeEventListener("mousedown", away);
  }, [open, options, value]);

  useEffect(() => {
    if (open && list.current) list.current.children[active]?.scrollIntoView({ block: "nearest" });
  }, [active, open]);

  function choose(o) {
    onChange(o.value);
    setOpen(false);
    root.current?.querySelector("button")?.focus();
  }

  function key(e) {
    if (!open && ["ArrowDown", "ArrowUp", "Enter", " "].includes(e.key)) {
      e.preventDefault();
      setOpen(true);
      return;
    }
    if (!open) return;
    if (e.key === "Escape") { e.preventDefault(); setOpen(false); }
    else if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => Math.min(options.length - 1, a + 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(0, a - 1)); }
    else if (e.key === "Home") { e.preventDefault(); setActive(0); }
    else if (e.key === "End") { e.preventDefault(); setActive(options.length - 1); }
    else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); options[active] && choose(options[active]); }
    else if (e.key.length === 1) {
      const i = options.findIndex((o) => o.label.toLowerCase().startsWith(e.key.toLowerCase()));
      if (i >= 0) setActive(i);
    }
  }

  return (
    <div className="select" ref={root} onKeyDown={key}>
      <button type="button" className="select-btn" aria-haspopup="listbox" aria-expanded={open}
        aria-controls={`${id}-list`} aria-label={label} onClick={() => setOpen((o) => !o)}>
        {current?.tone && <span className={`opt-dot tone-${current.tone}`} aria-hidden="true" />}
        <span>{current ? current.label : placeholder}</span>
        <span className="chev" aria-hidden="true" />
      </button>
      {open && (
        <ul className="select-list" role="listbox" id={`${id}-list`} ref={list} aria-label={label}
          aria-activedescendant={`${id}-${active}`} tabIndex={-1}>
          {options.map((o, i) => (
            <li key={o.value} id={`${id}-${i}`} role="option" aria-selected={o.value === value}
              data-active={i === active} onMouseEnter={() => setActive(i)} onMouseDown={(e) => e.preventDefault()}
              onClick={() => choose(o)}>
              <span className={`opt-dot ${o.tone ? `tone-${o.tone}` : ""}`} aria-hidden="true" />
              {o.label}
              {o.note && <small>{o.note}</small>}
            </li>
          ))}
          {legend && (
            <div className="select-legend" aria-hidden="true">
              {legend.map(([tone, text]) => <span key={tone}><i className={`opt-dot tone-${tone}`} />{text}</span>)}
            </div>
          )}
        </ul>
      )}
    </div>
  );
}
