# AI Cloud Migration Discovery & 7 Rs Advisor

A demo-ready Streamlit application that turns a raw application inventory into an
executive migration portfolio: every application is classified into one of the **7 Rs**,
scored for confidence, and paired with the reasoning and migration risks a review board
will ask about.

Built for stakeholder demos: **Smart Demo Mode needs no API key**, so a shared URL works
immediately. Live AI (OpenAI / Gemini-compatible) is opt-in from the sidebar.

---

## What is included

| File | Purpose |
| --- | --- |
| `app.py` | Polished Streamlit dashboard (KPIs, Plotly chart, filters, cards, overrides, CSV export). |
| `classifier.py` | Classification engine: deterministic Smart Demo rules + Live AI JSON contract + hard guardrail. |
| `discovery_sample.csv` | 12 realistic enterprise applications covering all 7 Rs. |
| `dependency_sample.csv` | 13 dependency edges across the sample apps (includes one cycle and one blocked retirement). |
| `r_service.py` | HTTP service: two-agent classification, confidence/compliance gate, review queue, dependency graph, audit trail, reviewed CSV export. |
| `r_client.py` | CLI client for the service (`serve`, `classify`, `deps`, `pending`, `review`, `export`). |
| `r_agents.py` | Classifier agent + verifier agent over any OpenAI-compatible gateway. |
| `discovery_schema.py` | Maps common inventory/CMDB headers onto the 10-column discovery schema. |
| `dependency_map.py` | Dependency engine: direct/transitive dependents, blast radius, cycles, blocked retirements and migration order. |
| `requirements.txt` | streamlit, pandas, plotly, openai, python-dotenv, fastapi, uvicorn, httpx, python-multipart. |
| `.streamlit/config.toml` | Demo theme and headless server settings. |
| `run_demo.ps1` | One-command launcher on Windows. |

## Quick start

```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Or on Windows:

```powershell
.\run_demo.ps1
```

The app opens on <http://localhost:8501>.

## The two engines

### 1. Smart Demo Mode (default, no API key)

A deterministic architectural rule book scores each application across all seven
patterns using the OS, runtime, database, hosting platform, utilisation, compliance
scope and business context. The highest weighted pattern wins; the score margin drives
the confidence; the matched evidence is rendered as AI-style reasoning.

* Reproducible: identical input always produces identical output.
* Explainable: each card lists the signals that drove the recommendation.
* Safe: runs fully offline, so a shared URL never depends on a third-party key.

### 2. Live Online AI (optional)

Enter an API key in the sidebar and pick a provider:

* **OpenAI** - any chat model that supports JSON mode (default `gpt-4o-mini`).
* **Google Gemini** - via the OpenAI-compatible endpoint (default `gemini-2.5-flash`).
* **Custom** - any OpenAI-compatible gateway (Azure OpenAI, OpenRouter, Ollama, ...).

Every call must return strict JSON:

```json
{
  "primary_r": "Retain",
  "confidence_score": 0.94,
  "reasoning": "2-4 sentences citing the application facts.",
  "migration_risks": ["risk 1", "risk 2", "risk 3"]
}
```

Responses are validated. If the API fails, the affected application falls back to Smart
Demo Mode and the card is labelled **Demo fallback**, so a live demo never breaks.

### 3. Hard guardrail (both engines)

If `active_users_90d == 0` **and** `avg_cpu_pct <= 2`, the application is automatically
classified **Retire** with **99% confidence**. The guardrail runs before either engine, so
a zero-utilisation workload can never be recommended for a paid cloud migration.

## Discovery CSV schema

| Column | Description | Example |
| --- | --- | --- |
| `app_id` | Unique application identifier | `APP-001` |
| `app_name` | Business-facing name | `Legacy HR Portal` |
| `os` | Operating system and version | `Windows Server 2016` |
| `tech_stack` | Runtime / framework / language | `Java 11/Tomcat` |
| `database` | Database engine and version | `Oracle 19c` |
| `hosting_env` | Current hosting platform | `VMware VM` |
| `avg_cpu_pct` | Average CPU utilisation (%) | `42` |
| `active_users_90d` | Active users in the last 90 days | `320` |
| `compliance_notes` | Regulatory scope, or `None` | `PCI-DSS` |
| `business_context` | Business intent and constraints | `Stable app; cut Oracle licence costs` |

Minimum required: `app_id`, `app_name`, `avg_cpu_pct`, `active_users_90d`. Missing optional
columns are defaulted and the app tells the viewer which ones were added.

## Dashboard features

* Executive KPI cards: total applications, cloud migration candidates %, decommission
  candidates, average confidence.
* Colour-coded Plotly bar chart of the 7 Rs distribution (final decisions).
* Migration-wave sequencing and an executive watchlist.
* Built-in sample or upload your own CSV.
* Interactive results table with 7 Rs filter, free-text search, confidence slider and an
  "only overrides" toggle.
* Expandable cards with the AI reasoning, migration risks, platform facts, runner-up
  signals and a manual override dropdown.
* **Download 7 Rs Report (CSV)** with the AI recommendation, final decision, confidence,
  reasoning, risks, effort, wave and timestamps.
* Board-ready executive summary text.

## Run the R classification inside your own tool

The dashboard is a demo. If you already have a discovery tool that produces a CSV,
call the review service instead: it classifies a batch, routes uncertain or
compliance-scoped applications to a human, and exports only decided rows.

```text
CSV in -> schema mapping -> hard guardrail -> classifier agent -> verifier agent
       -> confidence/compliance gate -> human review queue -> approved CSV out
```

### Start the service

```powershell
python -m pip install -r requirements.txt
python r_client.py serve            # http://127.0.0.1:8000, review UI at /review
```

### Submit a discovery file

```powershell
python r_client.py classify inventory.csv --threshold 0.9
```

If your export uses CMDB-style headers, map them without changing the file:

```powershell
python r_client.py classify export.csv `
  --map app_id="CI Number" --map app_name="Service Name" `
  --map avg_cpu_pct="CPU %" --map active_users_90d="Active Users"
```

Demo mode (no key) is the default and runs the deterministic rule book plus the
human-review gate. For the agent engine, set a provider key on the service and use
`--engine live`:

```powershell
$env:R_LLM_API_KEY = "sk-..."
$env:R_LLM_BASE_URL = "https://your-gateway/v1"   # optional; empty = api.openai.com
$env:R_LLM_MODEL = "gpt-4o-mini"
python r_client.py classify inventory.csv --engine live
```

### Review and export

```powershell
python r_client.py pending run_abc123
python r_client.py review run_abc123 APP-014 --decision Rehost `
  --reviewer "A. Architect" --comment "Validated against CMDB"
python r_client.py export run_abc123 --out approved.csv
```

The web review queue at `/review/{run_id}` shows the row facts, the AI reasoning and
risks, the verifier's opinion, and why the row needs a human. Every decision is
recorded in an audit table with reviewer, comment and timestamp. Exports default to
decided rows only.

### Dependency mapping

Attach an edge list to a run to sequence the migration and expose hidden coupling.
Direction: the **source depends on the target**, so the target must be available
(and normally migrated) first.

```powershell
# attach edges at classification time
python r_client.py classify inventory.csv --edges dependency_sample.csv

# or add/replace them on an existing run
python r_client.py deps run_abc123 --edges dependency_sample.csv

# show the current graph without changing it
python r_client.py deps run_abc123

# download the per-app report and the interactive graph
python r_client.py deps-export run_abc123 --out dependency_report.csv
python r_client.py deps-map run_abc123 --out dependency_map.html
```

The graph engine reports:

* **Dependency-safe sequence** — targets before the applications that call them.
* **Blast radius** — every application that transitively depends on each app.
* **Cycles** — strongly connected groups that must be cut over together.
* **Blocked retirements** — a `Retire` decision that still has active dependents.
* **Hubs** — the most depended-on applications, i.e. the real sequencing anchors.

`dependency_sample.csv` is built for the 12-app sample and deliberately contains a
three-app cycle (inventory ↔ ERP ↔ analytics) and a blocked retirement: the dead
training portal (`APP-010`) is still read by HR (`APP-001`) and helpdesk (`APP-008`).
The core ledger (`APP-002`) is the hub with seven transitive dependents.

Edges are also uploaded from the review page, which then renders the sequence,
hubs and blocked retirements alongside the decision queue. The report is recomputed
from the latest decisions, so overriding an application immediately changes the
sequence and retirement warnings.

### Gate rules

| Condition | Result |
| --- | --- |
| `active_users_90d == 0` and `avg_cpu_pct <= 2` | Retire, 99%, guardrail (no API call) |
| Confidence below `R_CONFIDENCE_THRESHOLD` (default 0.9) | Human review |
| Compliance notes present | Human review |
| Verifier disagrees or is below 60% confident | Human review |
| Live call fails | Deterministic fallback, labelled, sent to human review |

### API directly

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/v1/runs/csv` | Classify a raw CSV body (`engine`, `threshold`, `review_all`) |
| `POST` | `/v1/runs` | Classify a JSON batch |
| `GET` | `/v1/runs/{run}/apps?status=pending_review` | List rows and gate reasons |
| `POST` | `/v1/runs/{run}/apps/{id}/review` | Approve or override with reviewer and comment |
| `POST` | `/v1/runs/{run}/dependencies` | Upload/replace edges as CSV or JSON |
| `GET` | `/v1/runs/{run}/dependencies` | Sequence, hubs, cycles, blocked retirements |
| `GET` | `/v1/runs/{run}/dependencies/export` | Per-application dependency report CSV |
| `GET` | `/v1/runs/{run}/dependencies/map` | Interactive dependency graph (HTML) |
| `GET` | `/v1/runs/{run}/export` | Reviewed CSV (`include_pending=true` to include all) |
| `GET` | `/review/{run}` | Browser review queue |

Set `R_API_KEY` to require `X-API-Key` on `/v1/*` calls, and `R_SERVICE_DB` to move
the SQLite audit database. The browser routes under `/review/*` (queue, reviewed CSV,
dependency report, graph) are not key-protected, so expose the service only inside
your network or behind SSO/reverse proxy.

## Deploy a live URL (Streamlit Community Cloud)

1. Push this folder to a GitHub repository. Do **not** commit `.env` or API keys.
2. Go to <https://share.streamlit.io> and choose **New app**.
3. Point it at the repo and `app.py`, then deploy.
4. Streamlit installs `requirements.txt` automatically and gives you a public URL.

Keep **Smart Demo Mode** as the default so stakeholders can test immediately without a key.
Viewers who want Live AI enter their own key in the sidebar; it is held only in the browser
session and never written to disk.

For an internal demo, run locally and share through your usual tunnel (ngrok, Cloudflare
Tunnel, or a reverse proxy):

```powershell
python -m streamlit run app.py --server.port 8501 --server.address 0.0.0.0
```

## Notes

* The sample data is fictional and exists only to demonstrate all seven patterns.
* The Streamlit dashboard stores uploads and overrides in the session only; nothing is persisted.
* The dashboard needs no database. The optional review service stores runs, decisions,
  dependency edges and the audit trail in a local SQLite file (`R_SERVICE_DB`, default
  `./r_service.db`).
* The review UI has no built-in login. Run the service inside your network, or put it
  behind your SSO/reverse proxy before exposing it. `/v1/*` API calls can require
  `X-API-Key` via `R_API_KEY`.
