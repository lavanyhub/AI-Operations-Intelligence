# NovaFlow: an AI operations analyst

**Live:** https://novaflow-lavii.indiasouthcentral.cloudapp.azure.com

A manager asks *"Why did customer cancellations go up this month?"*. An agent collects the evidence from a database and the company's documents, writes a report, and rule-based checks reject anything it cannot back up. A second, real-time part watches payments as they happen, opens an incident on a failure spike, and writes up the evidence by itself.

NovaFlow is a made-up B2B software company with 50,000 customers. I generated its data and planted one hidden cause in it: a payment gateway problem after the October 1 release that made payments fail and pushed customers to cancel. Because the answer is known, the agent's accuracy can be measured (see [Accuracy](#accuracy)).

## What is on the site

| Tab | What it does |
|---|---|
| **Investigate** | Pick a month and watch the agent work step by step: collect data, calculate, find documents, write, check, revise. The report has Finding, Evidence, Analysis, Confidence and Recommendation. |
| **Live monitoring** | Simulated payments flow through Redis Streams into PostgreSQL. A detector compares the last minute with the normal rate and opens an incident on a spike; an investigator writes up the evidence. Shows a 30-minute chart and whether each background service is alive. |
| **Accuracy** | The agent run on every month and scored by code against the planted answer. |
| **Audit trail** | For every run: the numbers, the document excerpts the model saw, every attempt, what the checks found, and the code version. |
| **Profit bridge** | Upload sales rows and split a profit change into volume, price and cost effects per product. Comes with 110,000 real Olist e-commerce sales as a sample. |

## The main design rule: numbers never come from the AI

```mermaid
flowchart LR
    Q([Manager's question]) --> G[Gather evidence<br/>6 API endpoints]
    G --> C[Calculate<br/>code sets numbers<br/>and confidence]
    C --> D[Find documents<br/>embeddings + month filter]
    D --> W[Write<br/>language model]
    W --> K{Check<br/>numbers, wording,<br/>dates, sources}
    K -- problems --> R[Revise] --> W
    K -- clean or out of tries --> S[(Save report<br/>+ audit record)]
```

- Code computes every number and the confidence label (Low, Medium, High) from four visible rules. The model only writes the explanation.
- `validate_report.py` checks every report: each number must appear in the facts or documents, no "caused by" (the data shows association, not proof), the release and incident dates must be cited to the right source, and a "preliminary root cause" must not be stated as final. A failed check sends the report back for a rewrite.
- Document search uses local embeddings (fastembed) stored in PostgreSQL, plus a lookup of documents dated in the month, so October's incident reports don't leak into September's investigation.

## Architecture

```mermaid
flowchart TB
    subgraph Server["Azure VM (Docker Compose)"]
        Caddy[Caddy<br/>HTTPS] --> API[FastAPI<br/>API + React dashboard + agent]
        API --> PG[(PostgreSQL<br/>6 tables + document embeddings)]
        Sim[Payment simulator] --> Redis[(Redis Streams)] --> Worker[Stream worker] --> PG
        Det[Spike detector] --> PG
        Inv[Incident investigator<br/>LangGraph] --> PG
        Setup[Setup job<br/>generate + load data, index documents] --> PG
    end
    API --> LLM[Language model<br/>Ollama locally or any<br/>OpenAI-compatible API]
    Inv --> LLM
    GH[GitHub Actions<br/>tests, build, uptime check] -. green checks .-> Server
```

## Engineering

- **One AI switch** (`scripts/llm.py`): local Ollama on a laptop, or any OpenAI-compatible API (Groq, Gemini) on the server, set by environment variables. Rate limits are retried. A public site gets a daily run cap so a free quota is not used up.
- **One command to build the database** (`scripts/setup_database.py`): generates the data with a fixed seed, loads it with COPY, writes and embeds the documents. Replaces loading CSVs by hand.
- **CI** (`.github/workflows/tests.yml`), on every push:
  - unit tests;
  - integration tests of the real API against a real PostgreSQL built from scratch;
  - a dashboard build;
  - a Docker build that must start and answer.
- **Continuous deployment**, pull-based (`deploy/update.sh`). The server checks every 5 minutes and deploys a new commit only after all of its checks passed. If the new version is unhealthy, it rolls back. GitHub never needs SSH access to the server.
- **Monitoring**:
  - every background service writes a heartbeat, shown in the Live tab;
  - `/health` checks the database;
  - a GitHub Actions job checks the live site every 30 minutes and alerts by email (and Telegram if configured).
- **MCP server** with 8 tools, so Claude Desktop can query the same data (`docs/mcp-setup.md`).

## Accuracy

`python scripts/evaluate.py` runs the agent on every month that has a three-month baseline (April to October 2026) and scores each report by code, against the answer planted in the data. Only October has a real cause.

| Test | What it checks | Result (gpt-oss-120b via Groq) |
|---|---|---|
| Confidence | the code-set label is High for October, Low for calm months | 7/7 |
| Finding | October names the payment gateway link; calm months claim no cause | 7/7 |
| Numbers | every number in the report appears in the facts or documents | 7/7 |
| No overclaiming | no "caused by" or "due to" | 7/7 |
| Rule checks | the final report passed every rule in `validate_report.py` | 7/7 |
| Source | October cites incident report INC-007 | 1/1 |

**7 of 7 months right, about 16 seconds and 1.1 attempts per month** (run on the live server, commit `2316e13`). The local llama3.1:8b on a laptop takes about 10 minutes per month.

How to read this honestly:
- It is 7 months of one synthetic scenario that I designed. It shows the method works here, not that the agent is reliable on real data.
- The first run scored 86% (6 of 7). The failures were in my checks, not in the reports:
  - a fall written as "0.6% lower" was rejected because the check wanted "-0.6";
  - a calm month that only mentioned that payment tickets barely moved was counted as inventing a cause.

  I fixed both rules and added tests for those exact cases. I changed no rule that had caught a real mistake.
- Running the agent also found a real problem: the hosted model writes look-alike characters (a non-breaking hyphen in "INC-007", a thin space in "October 1"). They made correct reports fail the rules until they were turned into plain text.

## Run it

**Everything at once with Docker:**

```bash
cp deploy/env.example deploy/.env      # set DB_PASSWORD; for local use set SITE_ADDRESS=:80 and LLM_PROVIDER=ollama
cd deploy && docker compose up -d --build
```

The first start generates and loads the data (about a minute), then the site is on port 80.

**Development on a laptop** (Python 3.12, Node 20, PostgreSQL, [Ollama](https://ollama.com)):

```powershell
python -m venv venv; .\venv\Scripts\Activate.ps1; pip install -r requirements.txt
copy .env.example .env                 # fill in the database settings
python scripts/setup_database.py       # data, tables, documents, embeddings
ollama pull llama3.1:8b
uvicorn backend.main:app --reload      # API on :8000
cd frontend; npm install; npm run dev  # dashboard on :5173
```

Tests: `pytest` (unit). With a database, `INTEGRATION=1 pytest tests/integration` runs the integration tests.

### Settings

| Variable | Meaning |
|---|---|
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | PostgreSQL |
| `LLM_PROVIDER` | `ollama` (default) or `openai` for any OpenAI-compatible API |
| `OLLAMA_URL`, `OLLAMA_MODEL` | local model, default `llama3.1:8b` |
| `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` | hosted model. Keep the key in `.env`, never in code |
| `LIVE_RUNS`, `MAX_RUNS_PER_DAY` | turn new investigations off, or cap them per day |
| `SITE_ADDRESS`, `CORS_ORIGINS` | public address for HTTPS |

## Known limitations

- **The data is synthetic.** The method works on data built to test it; that says nothing about messy real company data.
- **A small local model is slow and writes less well.** That is why code does the numbers and rules check the wording.
- **The rule checks catch common mistakes, not every one.** A report can be fluent and still miss something, so the dashboard shows the evidence next to it.
- **Association, not proof.** The agent says "linked to", never "caused by".

## Folders

- `backend/`: FastAPI: data endpoints, document search, investigations, live status, audit trail, accuracy, uploads.
- `scripts/`: the data generators, database setup, document indexing, agent (`investigate_graph.py`), checks, AI switch, evaluation and profit bridge.
- `worker/`, `simulator/`: the real-time pipeline.
- `frontend/`: the React dashboard.
- `deploy/`: Docker Compose, server settings template, auto-deploy script.
- `tests/`: unit tests, and `tests/integration` against a real database.
- `mcp_server/`: the MCP server.
- `reports/`: saved reports, audit records, accuracy results.
