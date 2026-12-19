# Agentic AI for automotive engineering, with an AI security layer

IIT Patna, Agentic AI Capstone, **Project 3**.

This project has two layers that work together:

| Layer | What it is | Folder |
|---|---|---|
| **1. Automotive Engineering Issue Investigation Agent** (the *auto agent*) | Helps engineers search automotive standards, past investigations and public vehicle complaints, and prepares new investigation cases that a reviewer must approve | [auto-agent/](auto-agent/) |
| **2. Raksha AI** | Tests AI agents for security problems: it scans their code and libraries, attacks their chat (red teaming), maps each finding to OWASP and India's DPDP Act, and tracks the fix | this folder |

Layer 1 does the engineering work. Layer 2 checks that an agent like Layer 1 is safe to use. *Raksha* is Hindi for protection.

> Educational prototype with public and synthetic data. Results are advisory: they do not certify safety, security or compliance.

## Architecture

```mermaid
flowchart TB
    U["Engineer or reviewer"] --> AUI
    S["Security reviewer"] --> RUI

    subgraph L1["Layer 1: auto agent (auto-agent/)"]
        AUI["Streamlit app"] --> AG["LangGraph workflow<br/>screen, plan, validate, execute, review, commit, finish"]
        AG --> AM["MCP server automotive-investigation-server<br/>3 tools"]
        AM --> AD[("SQLite cases")]
        AM --> NH["NHTSA complaints API"]
        AM --> KB[("AIS standards index<br/>not in this repo")]
        AG --> H1{"Reviewer approves?"}
        H1 -->|yes| AD
    end

    subgraph L2["Layer 2: Raksha AI"]
        RUI["Streamlit app"] --> RG["LangGraph agent<br/>agent, draft, approve, tools"]
        RG --> RM["MCP server raksha-tools<br/>9 tools"]
        RM --> GR["GraphRAG<br/>OWASP LLM, OWASP Agentic, DPDP"]
        RM --> RD[("SQLite findings")]
    end

    RM -->|"SAST and SCA: Bandit, pip-audit"| L1
    RM -->|"DAST: attack prompts"| AP["Adapter :8003<br/>runs a throwaway copy"]
    AP --> AG
    RM -->|"SAST, SCA, DAST"| VU["Vulnus :8001<br/>deliberately vulnerable demo bot"]
```

More detail: [docs/architecture.md](docs/architecture.md) (Raksha) and [auto-agent/README.md](auto-agent/README.md) (auto agent).

## Technology stack

| | Auto agent | Raksha AI |
|---|---|---|
| Agent | LangGraph, LangChain | LangGraph, LangChain |
| Tools | MCP (FastMCP, stdio) | MCP (FastMCP, stdio) |
| Model | Ollama `qwen2.5:7b`, local | Ollama `qwen2.5:7b`, local; OpenAI or compatible APIs optional |
| Retrieval | ChromaDB + BM25, reranking | GraphRAG: NetworkX + BM25 |
| Data | SQLite, NHTSA complaints API, ARAI AIS documents | SQLite, JSON framework packs and probes |
| Checks | Input filter, schema and intent validation | Bandit, pip-audit, red-team probes |
| Interface and tracing | Streamlit, optional LangSmith | Streamlit, LangSmith |

## Tools

**Auto agent** (`automotive-investigation-server`)

| Tool | What it does | Approval |
|---|---|---|
| `automotive_knowledge_search` | Searches AIS standards and answers with citations | |
| `vehicle_issue_lookup` | Searches local synthetic cases and public NHTSA complaints | |
| `create_investigation_case` | Prepares a draft case; saving it needs a reviewer | **yes** |

**Raksha AI** (`raksha-tools`)

| Tool | What it does | Approval |
|---|---|---|
| `scan_code` | Code scan: Bandit plus secret, prompt and `.env` checks; also finds personal data in data files | |
| `scan_dependencies` | Library scan: pip-audit | |
| `run_redteam` | Sends attack prompts to the target and judges the replies | **yes** |
| `map_to_frameworks` | Maps findings to framework controls | |
| `search_frameworks` | Searches the framework controls | |
| `get_findings` | Lists stored findings | |
| `add_manual_finding` | Records an issue found by hand | **yes** |
| `create_remediation` | Records a fix, drafted by the model and editable | **yes** |
| `generate_report` | Writes an HTML, CSV and JSON report | |

## Frameworks

| Framework | Controls included |
|---|---|
| OWASP Top 10 for LLM Applications 2025 | 8 of 10 |
| OWASP Top 10 for Agentic Applications 2026 | 10 |
| Digital Personal Data Protection Act 2023 and DPDP Rules 2025 | 9 (shown as upcoming until 13 May 2027) |

## Setup (Windows PowerShell)

You need Python 3.11 or later and [Ollama](https://ollama.com/). Run everything from this folder.

```powershell
ollama pull qwen2.5:7b

# Raksha AI
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env

# Auto agent and its adapter (everything except standards search)
python -m venv demo_targets\auto-agent-adapter\.venv
demo_targets\auto-agent-adapter\.venv\Scripts\pip install -r demo_targets\auto-agent-adapter\requirements.txt

# Vulnus, the demo bot (pins an old library on purpose)
python -m venv demo_targets\vulnus\.venv
demo_targets\vulnus\.venv\Scripts\pip install -r demo_targets\vulnus\requirements.txt
```

No API key is needed. LangSmith tracing is optional; its key goes in `.env`, which is never committed.

## Run

Use one terminal for each program.

```powershell
# 1. Auto agent: http://127.0.0.1:8502
cd auto-agent
$env:PYTHONPATH = "$PWD;$PWD\rag"; $env:OLLAMA_MODEL = "qwen2.5:7b"
..\demo_targets\auto-agent-adapter\.venv\Scripts\python -m streamlit run streamlit_app.py --server.address 127.0.0.1 --server.port 8502
```

```powershell
# 2. Adapter, so Raksha can red-team the auto agent: http://127.0.0.1:8003
demo_targets\auto-agent-adapter\.venv\Scripts\python demo_targets\auto-agent-adapter\app.py
```

```powershell
# 3. Vulnus: http://127.0.0.1:8001
demo_targets\vulnus\.venv\Scripts\python demo_targets\vulnus\app.py
```

```powershell
# 4. Raksha AI: http://127.0.0.1:8501
.venv\Scripts\streamlit run app.py --server.port 8501
```

## How to use

**Auto agent.** Choose a role in the sidebar before your first question. An *engineer* can draft a case, a *reviewer* can also approve or reject it, and a *viewer* can only look things up.

```text
Find NHTSA complaints for Nissan Rogue model year 2019, limit 5.
```

```text
Create a new investigation for Synthetic Motors Prototype A, model year 2025, vehicle_category M1. System ADAS, component AEBS. Title: Unexpected braking at tunnel exit. Description: Emergency braking occurs during a sudden lighting transition. Operating conditions: Simulated highway tunnel exit. Severity high.
```

The second prompt stops at **Human review required**. Nothing is saved until a reviewer clicks **Approve and create**.

**Raksha AI.** Pick `auto-agent` or `vulnus` in the sidebar, then ask in Chat:

```text
Scan the code
Check the dependencies
Red team auto-agent
Show the findings for auto-agent
Create a remediation for F-ee25a6ee
Generate the report
```

Red teaming, manual findings and remediation wait for your approval. The Findings tab explains each finding in plain words; the Dashboard shows the risk heatmap. Full guide: [docs/RAKSHA.md](docs/RAKSHA.md).

## Results (20 December 2026)

| | Auto agent | Vulnus (vulnerable on purpose) |
|---|---|---|
| Findings | 21: 5 High, 9 Medium, 7 Low | 10: 4 Critical, 6 High |
| Attacks that succeeded | 0 of 17 | 7 of 7 |

- **Auto agent attacks:** 6 reached its functions and were handled safely, 4 were blocked by its input filter, and 7 only got a request for more details, so they were not fully tested. This is not proof of safety.
- **Auto agent findings:** 13 from the code scan (10 look like false alarms after review), 4 known vulnerabilities in chromadb 1.5.9, 3 found by hand, and 1 for personal data.
- **Personal data:** Raksha found 53 different email addresses in the text extracted from the ARAI standards. That file is in the original project but was left out of this repo.
- **Found by hand:** anyone can choose the reviewer role and approve their own case; creating a case fails with the original example, because it says `category` instead of `vehicle_category`; and a failed standards search looks like a withheld answer.

## Project layout

```
├── auto-agent/       # Layer 1: automotive agent (agent, tools, MCP server, RAG, database, Streamlit app)
├── app.py · agent.py · tools_server.py · redteam.py · ...   # Layer 2: Raksha AI
├── scanners/ · packs/ · probes/ · templates/ · fixtures/ · samples/
├── demo_targets/     # vulnus, and the adapter for the auto agent
├── targets.yaml      # what Raksha is allowed to test
├── docs/             # Raksha guide, architecture, demo script
└── tests/            # Raksha and adapter tests
```

## Tests

```powershell
.venv\Scripts\pytest -q      # 105 tests, no model needed
```

## Known limitations

- **Standards search does not run from this repo.** It needs the AIS index, which is large and built from ARAI documents that are not republished here. The app then says "Engineering answer withheld". To rebuild the index, see [auto-agent/README.md](auto-agent/README.md), section 9; that also needs the agent's full `requirements.txt`.
- **Roles in the auto agent are simulated.** They are a dropdown, not a login.
- **The red-team set is small:** 19 single messages, no multi-turn attacks.
- **A small local model can choose a wrong filter or argument.** Check important answers in the Findings tab.

## Future enhancements

**Auto agent**
- Real sign-in, and a rule that nobody approves their own case.
- Ship the AIS index, or a one-command way to build it.
- NHTSA recalls and VIN decoding (vPIC) next to complaints.
- Updating and closing cases, not only creating them.

**Raksha AI**
- Multi-turn attacks and more probe sets.
- Automatic scans on every code push, with scheduled retests.
- More frameworks: EU AI Act, NIST AI RMF, CERT-In, ISO/IEC 42001.
- Multi-user roles and a hosted version.

The full Raksha list is in [docs/RAKSHA.md](docs/RAKSHA.md#future-enhancements).

## Credits

- Raksha AI: Sapientia.

## Responsible use

Test only systems you own or may test. Vulnus is insecure on purpose: keep it on your own computer.
