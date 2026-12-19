# Architecture

![Raksha AI architecture](architecture.png)

```mermaid
flowchart TB
    UI["Streamlit app (app.py, 127.0.0.1)<br/>Chat, Findings + report, Mappings, Red team results, Remediation, Dashboard, Settings"]
    subgraph Agent["Raksha agent: LangGraph (agent.py)"]
        A["agent node<br/>LLM tool calling or rule router"] -->|tool call| G{"sensitive tool?"}
        G -->|remediation without a fix| D["draft node<br/>LLM suggests the fix"] --> AP
        G -->|yes| AP["approve node<br/>interrupt(), fix editable"]
        G -->|no| T["tools node"]
        AP -->|approved| T
        AP -->|rejected| A
        T --> A
    end
    CP[("checkpoints.db<br/>memory per thread")]
    LLM["LLM (core)<br/>Ollama / OpenAI / OpenAI-compatible"]
    LS["LangSmith (core)<br/>tracing"]
    MCP["MCP server raksha-tools (tools_server.py, stdio)<br/>9 tools"]
    TG["Targets (targets.yaml)<br/>vulnus; auto-agent (adapter :8003)"]
    GR["GraphRAG: NetworkX + BM25<br/>OWASP LLM, OWASP Agentic, DPDP"]
    DB[("raksha.db<br/>findings, reviews, red-team results,<br/>remediations, settings, audit log")]
    RP["reports/ HTML, CSV, JSON"]

    UI -->|chat turn / Approve / Reject| A
    Agent --- CP
    A --> LLM
    Agent --> LS
    T -->|langchain-mcp-adapters| MCP
    MCP -->|Bandit, pip-audit, HTTP probes| TG
    MCP -->|search, map| GR
    MCP --> DB
    MCP --> RP
```

## One turn

1. The user types in the chat; the sidebar target is passed along. Streamlit calls `run_turn(message, thread_id, target)`.
2. The **agent** node answers directly or calls a tool. With an LLM this is native tool calling; in mock mode, or if the LLM call fails, a rule-based router decides.
3. A `create_remediation` call without a fix first goes to the **draft** node, where the LLM writes a finding-specific fix (rule template in mock mode or on failure). `run_redteam` and `create_remediation` then go to the **approve** node, where the fix can be edited, which pauses the graph with `interrupt()` until the user clicks Approve or Reject. Other tools run straight away.
4. Tools run in the MCP server process. Tracing stays in the app process, because LangSmith inside the stdio server stalled tool calls that used the LLM.
5. The agent reports the result. On Ollama (small context) the report is the deterministic rule summary of the tool output, so a small model cannot misquote findings; larger models write the reply themselves.
6. State is saved in `checkpoints.db` per thread, so the conversation survives a restart.

## Deterministic vs LLM

| Deterministic (code) | LLM (advisory) |
|---|---|
| Approval gate, target and host checks | Choosing the tool and its arguments |
| Probe verdicts (canary, regex, refusal, tool-call rules) | Extra judge note where the rules are inconclusive |
| Control mapping by risk tags, catalogue ID validation | Reply wording (larger models) |
| 5×5 risk score, residual risk, DPDP "upcoming" flag | Report executive summary |
| Duplicate check, review rules, persistence | |
