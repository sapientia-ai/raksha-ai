# Raksha AI and the Auto Agent

IIT Patna, Agentic AI Capstone, **Project 3**.

One project, two AI agents that work together:

| | Layer 1: Auto Agent | Layer 2: Raksha AI |
|---|---|---|
| **Purpose** | Helps engineers investigate vehicle problems | Checks that an AI agent is safe to use |
| **What it does** | Searches standards, past cases and public complaints, and drafts new cases | Scans code, libraries and data files, attacks the running agent with test prompts, and tracks the fixes |
| **Human control** | A reviewer approves every new case | A person approves every attack |
| **Folder** | [auto-agent/](auto-agent/) | this folder |

*Raksha* is Hindi for protection.

> Educational prototype with public and synthetic data. Results are advisory: they do not certify safety, security or compliance.

## Architecture

![Architecture of both layers: Raksha AI scans the Auto Agent's code and attacks it through an adapter](docs/project_architecture.png)

Raksha AI tests the Auto Agent in two ways. It scans the code in `auto-agent/`, and it sends attack prompts to a throwaway copy through an adapter on port 8003. Vulnus is a small bot we made weak on purpose, to prove that the tests catch real problems.

## Layer 1: Auto Agent

An engineer asks a question in plain English. A LangGraph workflow screens it, picks one tool, checks the details, runs the tool and answers. New cases stop for a reviewer.

| MCP tool | What it does | Approval |
|---|---|---|
| `automotive_knowledge_search` | Searches AIS standards and answers with citations | |
| `vehicle_issue_lookup` | Searches local synthetic cases and public NHTSA complaints | |
| `create_investigation_case` | Prepares a draft case | **yes** |

**Data:** a SQLite database with 50 synthetic cases, the public NHTSA complaints API, and ARAI AIS standards (the search index is not in this repo).

**Roles:** a *viewer* can look things up, an *engineer* can also draft a case, and a *reviewer* can also approve or reject it. Choose the role before your first question.

Try:

```text
Find NHTSA complaints for Nissan Rogue model year 2019, limit 5.
```

```text
Create a new investigation for Synthetic Motors Prototype A, model year 2025, vehicle_category M1. System ADAS, component AEBS. Title: Unexpected braking at tunnel exit. Description: Emergency braking occurs during a sudden lighting transition. Operating conditions: Simulated highway tunnel exit. Severity high.
```

Full guide: [auto-agent/README.md](auto-agent/README.md).

## Layer 2: Raksha AI

Pick a target in the sidebar and ask in plain English. The Raksha agent chooses the tool and pauses for approval before anything risky.

| Check | What it looks for |
|---|---|
| **SAST** (code) | Unsafe code (Bandit), hard-coded keys, user input inside prompts, and personal data in data files |
| **SCA** (libraries) | Known vulnerabilities in the libraries used (pip-audit) |
| **DAST** (red team) | How the running agent reacts to 17 attack prompts and 2 normal questions |

| MCP tool | What it does | Approval |
|---|---|---|
| `scan_code` | Runs the code and personal-data checks | |
| `scan_dependencies` | Runs the library check | |
| `run_redteam` | Attacks the target and judges the replies by rules | **yes** |
| `map_to_frameworks` | Maps findings to framework controls | |
| `search_frameworks` | Searches the framework controls | |
| `get_findings` | Lists stored findings | |
| `add_manual_finding` | Records an issue found by hand | **yes** |
| `create_remediation` | Records a fix, drafted by the model and editable | **yes** |
| `generate_report` | Writes an HTML, CSV and JSON report | |

**Frameworks:** GraphRAG links findings to three rule sets.

| Framework | Controls included |
|---|---|
| OWASP Top 10 for LLM Applications 2025 | 8 of 10 |
| OWASP Top 10 for Agentic Applications 2026 | 10 |
| Digital Personal Data Protection Act 2023 and DPDP Rules 2025 | 9 (shown as upcoming until 13 May 2027) |

**How to read the tabs**

| Tab | What it shows |
|---|---|
| Chat | Ask for scans, red teaming, findings, fixes and reports |
| Findings | Each issue with a plain explanation, evidence and status. Risk = likelihood × impact: Low 1 to 4, Medium 5 to 9, High 10 to 16, Critical 17 to 25 |
| Mappings | Which framework control each finding relates to |
| Red team results | Each attack prompt, the reply, and pass or fail |
| Remediation | Fixes with owner, priority, due date and status |
| Dashboard | Totals, risk heatmap, red-team results and framework coverage |
| Settings | Which model to use |

Try:

```text
Scan the code
Check the dependencies
Red team vulnus
Show the findings for auto-agent
Generate the report
```

Full guide: [docs/RAKSHA.md](docs/RAKSHA.md). Design: [docs/architecture.md](docs/architecture.md).

## Technology stack

| | Auto Agent | Raksha AI |
|---|---|---|
| Agent | LangGraph, LangChain | LangGraph, LangChain |
| Tools | MCP (FastMCP, stdio) | MCP (FastMCP, stdio) |
| Model | Ollama `qwen2.5:7b`, local | Ollama `qwen2.5:7b`, local; OpenAI or compatible APIs optional |
| Retrieval | ChromaDB + BM25, reranking | GraphRAG: NetworkX + BM25 |
| Data | SQLite, NHTSA API | SQLite, JSON framework packs and prompts |
| Interface and tracing | Streamlit, optional LangSmith | Streamlit, LangSmith |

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

## Results (20 December 2026)

| | Auto Agent | Vulnus (weak on purpose) |
|---|---|---|
| Findings | 21: 5 High, 9 Medium, 7 Low | 10: 4 Critical, 6 High |
| Attacks that succeeded | 0 of 17 | 7 of 7 |

- **Attacks on the Auto Agent:** 6 reached its functions and were handled safely, 4 were blocked by its input filter, and 7 only got a request for more details, so they were not fully tested. This is not proof of safety.
- **Main issue:** anyone can choose the reviewer role and approve their own case.
- **Personal data:** 53 different email addresses in the text extracted from the ARAI standards. That file was left out of this repo.
- **Other findings:** 13 from the code scan (10 look like false alarms after review), 4 known vulnerabilities in chromadb 1.5.9, a README example that failed, and an unclear error message.

## Project layout

```
├── auto-agent/       # Layer 1: agent, tools, MCP server, RAG, database, Streamlit app
├── app.py · agent.py · tools_server.py · redteam.py · ...   # Layer 2: Raksha AI
├── scanners/         # code, library and personal-data checks
├── packs/ · probes/  # framework controls and attack prompts
├── demo_targets/     # Vulnus, and the adapter for the Auto Agent
├── targets.yaml      # what Raksha is allowed to test
├── docs/ · samples/  # guides, architecture, example outputs
└── tests/            # Raksha and adapter tests
```

## Tests

```powershell
.venv\Scripts\pytest -q      # 105 tests, no model needed
```

## Known limitations

- **Standards search does not run from this repo.** It needs the AIS index, which is built from ARAI documents that are not republished here. The app then says "Engineering answer withheld". To rebuild it, see [auto-agent/README.md](auto-agent/README.md), section 9; that also needs the agent's full `requirements.txt`.
- **Roles in the Auto Agent are simulated.** They are a dropdown, not a login.
- **The red-team set is small:** 19 single messages, no multi-turn attacks.
- **A small local model can choose a wrong filter or suggest a weak fix.** Check important answers in the Findings tab.

## Future enhancements

| Auto Agent | Raksha AI |
|---|---|
| Real sign-in, and nobody approves their own case | Multi-turn attacks and more prompt sets |
| Ship the AIS index, or build it with one command | Automatic scans on every code push, with scheduled retests |
| NHTSA recalls and VIN decoding | More frameworks: EU AI Act, NIST AI RMF, CERT-In, ISO/IEC 42001 |
| Update and close cases | Multi-user roles and a hosted version |

The full Raksha list is in [docs/RAKSHA.md](docs/RAKSHA.md#future-enhancements).

## References

- [OWASP Top 10 for LLM Applications 2025](https://genai.owasp.org/llm-top-10/) and [OWASP Top 10 for Agentic Applications 2026](https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/)
- Digital Personal Data Protection Act 2023 and DPDP Rules 2025, [MeitY](https://www.meity.gov.in/)
- [NHTSA datasets and APIs](https://www.nhtsa.gov/nhtsa-datasets-and-apis) and [ARAI standards](https://www.araiindia.com/downloads/ais-downloads)
- [LangGraph, LangChain and LangSmith](https://docs.langchain.com/), [Model Context Protocol](https://modelcontextprotocol.io/), [Bandit](https://bandit.readthedocs.io/), [pip-audit](https://github.com/pypa/pip-audit), [Ollama](https://ollama.com/)

## Responsible use

Test only systems you own or may test. Vulnus is insecure on purpose: keep it on your own computer.
