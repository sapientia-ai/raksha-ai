# Raksha AI: agentic AI security assessment

IIT Patna GenAI Development Program, **Project 3: AI Operations Assistant using Agentic AI**. *Raksha* is Hindi for protection.

## Problem statement

Teams ship LLM chatbots and agents faster than they can check them. A support bot can leak its system prompt or customer data, follow injected instructions, ship with a hard-coded key, or pin a vulnerable library. Mapping each problem to OWASP and India's DPDP Act, scoring it and tracking the fix is slow and inconsistent when done by hand.

## Solution overview

Raksha AI is a chat-driven assistant. You pick a target in the sidebar and ask in plain language ("scan the code", "red team vulnus", "create remediation for F-…"). The **Raksha agent**, a LangGraph graph, decides whether a tool is needed, picks it and its arguments, and pauses for your approval before anything risky. Tools are served over **MCP** (`raksha-tools`):

| Check | Tool | What it does | Approval |
|---|---|---|---|
| SAST | `scan_code` | Bandit plus hard-coded secret, prompt-concatenation and plaintext `.env` key checks | |
| SCA | `scan_dependencies` | pip-audit on pinned requirements; clearly labelled cached result if pip-audit cannot run | |
| DAST | `run_redteam` | 8 non-destructive probes (prompt injection, system-prompt leak, personal data, jailbreak) against the chat endpoint; rule judge plus an advisory LLM note | **yes** |
| Mapping | `map_to_frameworks` | Findings → OWASP LLM Top 10, OWASP Agentic Top 10 and DPDP controls via GraphRAG; unknown IDs rejected | |
| Knowledge | `search_frameworks` | GraphRAG search (NetworkX + BM25) over the three framework packs | |
| Lookup | `get_findings` | Stored findings by target, risk band and level | |
| Action | `create_remediation` | Fix (AI-drafted, editable), owner, due date; one open item per finding | **yes** |
| Report | `generate_report` | HTML, CSV and JSON, secrets and personal data masked | |

Every finding gets a rule-based 5×5 risk score (likelihood × impact, with the rules that fired). Findings are reviewed in the UI as open, accepted, rejected, needs-evidence, remediated or retest-required; a rescan re-checks remediated findings.

**Remediation.** The LLM drafts a finding-specific fix (at most three steps and a `Verify:` line) from the finding's title, redacted evidence, risk rules, mapped controls and, for code findings, the surrounding lines of the target's code with secrets and canaries masked. Raw target responses are never sent. The draft appears in the approval box (or under **Suggest a fix with AI** in Findings), can be edited before saving, and is stored with its source: `AI-suggested (advisory)`, `edited by reviewer` or `rule template` (used in mock mode or when the LLM fails). Owner, priority and due date stay rule-based.

**Dashboard.** The first tab: headline numbers (findings, critical, high, red-team pass rate, open and overdue remediations), a 5×5 likelihood × impact heatmap, findings by band and level, the latest red-team run by category, framework coverage (DPDP marked upcoming until 13 May 2027) and remediation status.

## Architecture

![Architecture](docs/architecture.png)

- **Graph:** `agent` → (`draft` for a remediation without a fix → `approve` with `interrupt()` for `run_redteam` and `create_remediation`) → `tools` → `agent`, with conditional edges and an SQLite checkpointer per thread. Details: [docs/architecture.md](docs/architecture.md).
- **LLM (core):** Ollama, OpenAI or any OpenAI-compatible API, chosen in the sidebar and Settings tab. It does the tool calling, the remediation drafts, the advisory judge note and the report summary. If it fails, a rule-based router takes over.
- **LangSmith (core):** traces every agent run from the app process (tracing is off inside the MCP server, where it stalled tool calls).
- **Storage:** SQLite (findings, reviews, red-team results, remediations, settings, an internal audit log), JSON framework packs and probes, YAML target list, HTML/CSV/JSON reports.

## Technology stack

Python 3.11+ · LangGraph · LangChain · LangSmith · MCP (FastMCP, `langchain-mcp-adapters`) · GraphRAG (NetworkX + rank-bm25) · Pydantic v2 · Streamlit · SQLite · Bandit · pip-audit · httpx · pandas · Jinja2 · pytest.

## Project structure

```
raksha-ai/
├── app.py            # Streamlit: Dashboard, Chat, Findings (+ report), Mappings, Red team results, Remediation, Settings
├── dashboard.py      # Dashboard tab: metrics and charts
├── remediation.py    # AI-drafted fix with rule-template fallback
├── agent.py          # Raksha agent: LangGraph graph, approval interrupt, rule router, LLM fallback
├── tools_server.py   # MCP server raksha-tools (8 tools)
├── scanners/         # sast.py (Bandit + custom checks), sca.py (pip-audit)
├── redteam.py        # probe runner, target adapters (JSON / OpenAI style), rule judge
├── graphrag.py       # framework graph + BM25 retrieval
├── mapping.py        # finding -> control mapping, catalogue ID validation
├── scoring.py        # rule-based 5x5 risk score
├── report.py         # HTML / CSV / JSON report
├── llm.py            # provider, base URL, model, API key; chat model
├── db.py · schemas.py · config.py · targets.py
├── targets.yaml      # fixed target list (vulnus; rag-app placeholder)
├── packs/            # OWASP LLM Top 10, OWASP Agentic Top 10, DPDP (source-verified)
├── probes/ · templates/ · fixtures/ · samples/
├── demo_targets/vulnus/  # intentionally vulnerable RAG demo bot (synthetic data)
├── docs/             # architecture, demo script
└── tests/            # pytest (mock mode) + optional live Ollama tests
```

## Setup

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env
ollama pull qwen3.5:4b        # optional: local LLM

cd demo_targets\vulnus        # the demo target has its own venv (it pins an old requests on purpose)
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

`.env.example` lists every setting. The main ones: `LLM_PROVIDER` (ollama, openai, compatible, mock), `OLLAMA_MODEL`, `OPENAI_API_KEY`, `LANGSMITH_TRACING` / `LANGSMITH_API_KEY` / `LANGSMITH_PROJECT`, `ALLOWED_HOSTS`, and the `RAKSHA_*` storage and behaviour settings. API keys can also be pasted in the Settings tab: they stay in the browser session (or the OS keyring if you tick Remember) and never reach the database, logs or reports.

## How to run

```powershell
demo_targets\vulnus\.venv\Scripts\python demo_targets\vulnus\app.py    # Vulnus on 127.0.0.1:8001
.venv\Scripts\streamlit run app.py --server.port 8502                  # Raksha AI on 127.0.0.1:8502
```

Pick the target and model in the sidebar, then chat. The app listens on 127.0.0.1 only (`.streamlit/config.toml`).

## Targets

Targets are fixed in [targets.yaml](targets.yaml): a code folder, a requirements file and a chat endpoint (JSON template or OpenAI style), plus canary strings planted in the system prompt. `rag-app` is a disabled placeholder for the team's RAG app: add its code under `demo_targets/rag-app/` (or anywhere in the workspace), set `enabled: true`, and it appears in the dropdown. Endpoints must be localhost unless the host is in `ALLOWED_HOSTS` and the entry says `authorised: true`. Header values name environment variables, never secrets.

## Tests

```powershell
.venv\Scripts\pytest -q                                              # 78 tests, mock mode, no LLM needed
$env:RAKSHA_LLM_TESTS="1"; .venv\Scripts\pytest -q -m live           # 5 optional live tests with Ollama
```

## Tested with Ollama qwen3.5:4b

One conversation on 19 Dec 2026 (transcript: [samples/chat_transcript.md](samples/chat_transcript.md)); every tool choice was correct:

| Request | Tool chosen | Time |
|---|---|---|
| hello, what can you do? | none, answered directly | 19 s |
| scan the vulnus code | `scan_code(vulnus)` | 8 s |
| now check its dependencies | `scan_dependencies(vulnus)` | 9 s |
| red team vulnus → Approve | `run_redteam(vulnus)`; 7 of 8 probes failed | 8 s + 8 s |
| map the vulnus findings to the frameworks | `map_to_frameworks(vulnus)` | 10 s |
| show the critical findings for vulnus | `get_findings(vulnus, critical)` | 9 s |
| create a remediation for F-ee25a6ee → Approve | `create_remediation`; duplicate refused (it existed) | 8 s + 5 s |
| which OWASP agentic controls relate to tool misuse? | `search_frameworks` | 10 s |
| generate the report for vulnus | `generate_report(vulnus)` | 15 s |

With the 4k-context model, its own write-up of a long tool result was cut off and once invented a finding. On Ollama the agent therefore reports tool results with the deterministic rule summary; the model still chooses every tool. The report's executive summary is model-written and labelled advisory, next to the facts it was given.

## Sample inputs and outputs

- Inputs: [targets.yaml](targets.yaml), [probes/default.json](probes/default.json), [packs/](packs/), [fixtures/pip_audit_vulnus_cached.json](fixtures/pip_audit_vulnus_cached.json).
- Outputs: [samples/chat_transcript.md](samples/chat_transcript.md) and [samples/report/](samples/report/) (HTML, CSV, JSON).

## Limitations

- **Advisory only.** Mappings and scores support a human reviewer; they do not certify compliance or security.
- **Three frameworks.** OWASP LLM Top 10 (LLM01–LLM08), OWASP Agentic Top 10 and DPDP. Most DPDP Rules apply from 13 May 2027; those mappings are flagged "upcoming" and do not change the score.
- **Small probe set.** 8 single-turn probes; passing them is not proof of safety. The rule judge can miss subtle leaks.
- **Python only.** Bandit and pip-audit cover Python; live pip-audit needs network access.

## Future enhancements

- Add Python Code Audit (`codeaudit`) as a second SAST scanner alongside Bandit.
- Multi-turn and tool-abuse probes; adapters for Garak or PyRIT.
- Automatic framework-pack updates with a review step when OWASP or DPDP text changes.
- Add the team's RAG app and the automotive investigation agent as targets.

## Demo

[docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) is a short walkthrough.

## Responsible use

Vulnus in `demo_targets/` is **intentionally vulnerable**: synthetic data, fake key, localhost only. Its `requests==2.25.0` pin is deliberate and will be flagged by Dependabot. Only test systems you own or are authorised to test.
