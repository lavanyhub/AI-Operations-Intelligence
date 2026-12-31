"""Measures how often the agent gets it right, against the answer that was planted in the data.

    python scripts/evaluate.py                    # every month that has 3 earlier months for a baseline
    python scripts/evaluate.py 2026-09 2026-10    # chosen months

The answer key comes from generate_data.py: only October 2026 has a real cause (the payment gateway
problems after the October 1 release). Every other month is calm, so a good report says the change is
small or has no clear cause, and does not invent one.

Each report is scored by code, never by another AI:
  confidence      the code-set label is High for October and Low for calm months
  finding         October's FINDING names the payment/gateway link; a calm month's FINDING does not
  numbers         every number in the report appears in the facts or the documents
  no_causal       no "caused by" / "due to" claims (the data shows association only)
  checks          the final report passed every rule in validate_report.py
  source          October cites the incident report INC-007 (calm months: not scored)
Results go to reports/evaluation_<model>.json and the dashboard's Accuracy tab.
"""
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import investigate as iv          # noqa: E402
import investigate_graph as ig    # noqa: E402
import llm                        # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STORY_MONTH = "2026-10"


def finding(report):
    m = re.search(r"\*{0,2}FINDING\*{0,2}:?(.*?)\*{0,2}EVIDENCE", report, re.S | re.I)
    return m.group(1) if m else report[:400]


# A calm month fails only if its FINDING claims a cause: a gateway or release story, or the change
# linked to payments. Mentioning that payment tickets barely moved is not a claim.
CLAIM = re.compile(r"gateway|release|(linked to|followed|driven by|due to|because of|associated with|caused by)"
                   r"[^.]{0,80}payment", re.I)


def score(month, state, seconds):
    story = month == STORY_MONTH
    report = state.get("report") or ""
    label = state["facts"]["confidence"]["label"]
    names_cause = bool(re.search(r"payment|gateway", finding(report), re.I))
    claims_cause = bool(CLAIM.search(finding(report)))
    row = {
        "month": month, "expected": "payment gateway story" if story else "calm month, no cause",
        "confidence": label, "attempts": state.get("attempt"), "seconds": round(seconds),
        "confidence_ok": label == "High" if story else label == "Low",
        "finding_ok": names_cause if story else not claims_cause,
        "numbers_ok": not iv.unverified_numbers(report, state["facts"], state.get("docs", [])),
        "no_causal_ok": not ig.vr.causal_words(report),
        "checks_ok": not state.get("problems"),
        "source_ok": ("INC-007" in report) if story else None,
        "problems": state.get("problems", []),
        "finding_text": " ".join(finding(report).split())[:400],
    }
    scored = [v for k, v in row.items() if k.endswith("_ok") and v is not None]
    row["score"] = round(100 * sum(scored) / len(scored))
    return row


def months_to_test():
    canc = sorted(r["month"] for r in iv.get("/cancellations/monthly"))
    return [m for i, m in enumerate(canc) if i >= 3]


def main():
    months = [a for a in sys.argv[1:] if re.match(r"^\d{4}-\d{2}$", a)] or months_to_test()
    app = ig.build_graph()
    rows = []
    print(f"Evaluating {len(months)} months with {llm.describe()}", flush=True)
    for m in months:
        t0 = time.time()
        try:
            state = app.invoke({"target": m})
        except Exception as exc:          # one failed month must not lose the others
            rows.append({"month": m, "error": str(exc)[:300], "score": 0})
            print(f"{m}: ERROR {exc}", flush=True)
            continue
        row = score(m, state, time.time() - t0)
        rows.append(row)
        print(f"{m}: score {row['score']}%  confidence {row['confidence']}  attempts {row['attempts']}  "
              f"{row['seconds']} s", flush=True)
    ok = [r for r in rows if "error" not in r]
    keys = ["confidence_ok", "finding_ok", "numbers_ok", "no_causal_ok", "checks_ok", "source_ok"]
    summary = {k: f"{sum(1 for r in ok if r.get(k))}/{sum(1 for r in ok if r.get(k) is not None)}" for k in keys}
    result = {
        "model": llm.describe(), "run_at": datetime.now().isoformat(timespec="seconds"),
        "commit": ig.au._git(ROOT, "rev-parse", "--short", "HEAD"),
        "overall_score": round(sum(r["score"] for r in rows) / len(rows)) if rows else 0,
        "months_correct": sum(1 for r in ok if r["confidence_ok"] and r["finding_ok"]),
        "months": len(rows), "summary": summary,
        "avg_seconds": round(sum(r["seconds"] for r in ok) / len(ok)) if ok else None,
        "avg_attempts": round(sum(r["attempts"] or 0 for r in ok) / len(ok), 1) if ok else None,
        "rows": rows,
    }
    out = ROOT / "reports" / ("evaluation_" + re.sub(r"[^A-Za-z0-9.-]+", "_", llm.model_name()) + ".json")
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"\nOverall {result['overall_score']}%. {result['months_correct']} of {len(rows)} months right. "
          f"Saved to {out}")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
