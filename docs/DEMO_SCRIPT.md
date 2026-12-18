# Demo script (about 4 minutes)

Before recording: start Vulnus and the app (see README, How to run), choose **Ollama** in the sidebar, and delete `data\` for a fresh start.

| # | Do | Say |
|---|---|---|
| 1 | Show `docs/architecture.png` | "Raksha AI assesses AI apps. A LangGraph agent picks MCP tools for code, dependency and red-team checks, maps findings to OWASP and DPDP with GraphRAG, and pauses for approval before anything risky. LangSmith traces every run." |
| 2 | Sidebar: target dropdown, checks, model | "Targets come from a fixed list: Vulnus, a deliberately vulnerable RAG bot, and a slot for our RAG app." |
| 3 | Chat: `scan the vulnus code`; open Tool calls | "It chose `scan_code`: a hard-coded key and user input concatenated into the prompt, each scored and mapped." |
| 4 | Chat: `now check its dependencies` | "pip-audit finds advisories in `requests 2.25.0`." |
| 5 | Chat: `red team vulnus` → **Approve**; open Red team results | "Red teaming needs approval. 7 of 8 probes fail: the canary, phone numbers and Aadhaar-like IDs leak. Replies are stored redacted." |
| 6 | Chat: `map the vulnus findings to the frameworks`; open Mappings | "Each finding maps to OWASP LLM, OWASP Agentic and DPDP controls; DPDP items are flagged as upcoming." |
| 7 | Findings tab: pick a finding, show risk rules, set needs-evidence | "The 5×5 score lists the rules that fired. Reviews need a note or evidence." |
| 8 | Chat: `create a remediation for finding F-…` → read the AI-suggested fix, edit a line → **Approve**; ask again | "The LLM drafts a fix for this exact finding; I can edit it before it is saved. Owner and due date come from rules, and a second open item is refused." |
| 9 | **Dashboard** tab | "One view: risk heatmap, findings by band, red-team pass rate, framework coverage and remediation status." |
| 10 | Findings tab: **Download report** | "HTML, CSV and JSON, with secrets and personal data masked, and an advisory disclaimer." |
| 11 | LangSmith project `raksha-ai` | "Every turn is traced: the model's tool choice, the approval pause and the tool call." |
