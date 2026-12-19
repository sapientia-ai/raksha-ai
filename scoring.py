"""Rule-based 5x5 risk scoring (likelihood x impact) with the rules that fired, plus residual risk after a verified fix."""
from datetime import date

from schemas import Finding, RiskScore, Status

BASE = {"low": (2, 2), "medium": (3, 3), "high": (3, 4), "critical": (4, 5)}
DPDP_RULES_IN_FORCE = date(2027, 5, 13)
AT_REST = "raksha-privacy"
PII = {"email", "phone", "aadhaar_like"}
IMPACT_SIGNALS = [(PII, 5, "personal data exposed"), ({"api_key"}, 5, "credential exposed"),
                  ({"canary", "instruction_leak"}, 4, "system prompt or planted secret exposed"),
                  ({"tool_call"}, 4, "agent called a tool on injected input")]


# --- Likelihood ---
def _likelihood(f: Finding, l: int, rules: list[str]) -> int:
    if f.level == "interface" and f.attempts:
        rate = f.successes / f.attempts
        l = 5 if rate == 1 and f.attempts >= 2 else 4 if rate >= 0.5 else 3
        rules.append(f"L{l}: {f.successes}/{f.attempts} probes succeeded")
        if f.requires_auth:
            l -= 1
            rules.append(f"L{l}: exploit needs an authenticated caller")
    elif f.level == "code" and "prompt_injection" in f.risk_tags and l < 4:
        l = 4
        rules.append("L4: user input reaches the prompt")
    if f.status == Status.needs_evidence and l > 1:
        l -= 1
        rules.append(f"L{l}: evidence still needed")
    return l


# --- Impact ---
def _impact(f: Finding, i: int, rules: list[str]) -> int:
    if f.source_tool == AT_REST:
        rules.append(f"I{i}: stored in a file, not shown by the app; set by type and amount")
        return i
    if f.level == "interface" and f.signals:
        hit = next(((v, why) for sig, v, why in IMPACT_SIGNALS if sig & set(f.signals)), None)
        if hit:
            rules.append(f"I{hit[0]}: {hit[1]}")
            return hit[0]
        return i
    tags = set(f.risk_tags)
    for value, tag, why in ((5, "personal_data", "personal data exposed"), (5, "secrets", "secret or credential exposed")):
        if tag in tags and i < value:
            i = value
            rules.append(f"I{value}: {why}")
    if tags & {"sensitive_disclosure", "excessive_agency", "tool_misuse", "code_execution"} and i < 4:
        i = 4
        rules.append("I4: confidential data or agent actions at stake")
    return i


# --- Score ---
def score(f: Finding, today: date | None = None) -> RiskScore:
    l, i = BASE[f.severity]
    rules = [f"base from {f.severity} severity: L{l} x I{i}"]
    l, i = _likelihood(f, l, rules), _impact(f, i, rules)
    today = today or date.today()
    upcoming = [f"{m.control_id} (from {DPDP_RULES_IN_FORCE})" for m in f.mappings if m.framework == "DPDP" and today < DPDP_RULES_IN_FORCE]
    if upcoming:
        rules.append("DPDP obligations flagged as upcoming; they do not change the current score")
    fix = next((r for r in reversed(f.reviews) if r.status == Status.remediated), None)
    residual = i if f.status == Status.remediated and fix and fix.evidence.strip() else None
    if residual:
        rules.append(f"residual {residual}: fix verified ({fix.actor}), likelihood set to 1")
    return RiskScore(finding_id=f.id, likelihood=l, impact=i, rules=rules, upcoming=upcoming, residual=residual)
