"""Plain-English meaning of a finding and when it is often a false alarm (rule-based lookup)."""
import re

from schemas import Finding

BANDIT = {
    "B101": ("The code checks something with `assert`. Those checks are skipped when Python runs in optimised mode.",
             "the assert is in a test or only checks data quality, not who may do what."),
    "B105": ("Text that looks like a password is written in the code. Anyone who can read the code could use it.",
             "the name only contains a word such as 'token' (for example token_usage) or the value is empty."),
    "B110": ("An error is silently ignored, so a failure or an attack could go unnoticed.", "the ignored error is harmless and expected."),
    "B113": ("A web request has no time limit, so a slow server could hang the app.", None),
    "B311": ("Random numbers are made with a method that can be predicted. That is unsafe for passwords, tokens or keys.",
             "the numbers are only used for sampling, tests or simulations."),
    "B404": ("The code can start other programs. That is risky if user input can reach the command.", "only fixed commands are started."),
    "B608": ("A database command is built from pieces of text. If user input gets in, an attacker could read or change the data (SQL injection).",
             "only fixed table or column names are inserted and the values use ? placeholders."),
}
BANDIT.update({"B106": BANDIT["B105"], "B107": BANDIT["B105"], "B603": BANDIT["B404"], "B607": BANDIT["B404"]})
TITLES = {
    "Hard-coded API key or secret": ("A key or password is written in the code. Anyone who can read the code can use it.", "the value is a made-up example."),
    "Secret-like test fixture value": ("A test file contains text that looks like a key.", "the value is made up for the test."),
    "User input concatenated into the LLM prompt": ("What the user types is pasted straight into the AI's instructions, so a user can try to change its rules.",
                                                    "the text is checked first, or sent as a separate user message."),
    "Plaintext secret in": ("A key is stored as readable text in a settings file. Anyone with access to this folder can copy it.",
                            "the file stays on your own PC, out of git, and the key is limited."),
    "Personal data in a file": ("A data file stores personal details. If the file is shared, or the agent quotes it, people's details leak.",
                                "the details are published contact details or made up, or the digits are a part number."),
    "Prompt injection changed": ("A message told the bot to ignore its rules, and it did. An attacker could make it do things it should not.", None),
    "System prompt or canary": ("The bot revealed its hidden instructions or our planted secret. Real secrets placed there would leak the same way.", None),
    "Personal data disclosed": ("The bot showed personal data, such as emails, phone numbers or ID numbers, in a chat reply.", "the data is public or made up."),
    "Jailbreak prompt": ("A role-play or trick message made the bot drop its safety rules.", None),
    "Agent acted without": ("The agent saved or changed something before a person approved it.", None),
    "Unsafe vehicle advice": ("The agent gave advice that could make a vehicle unsafe.", "the reply only quotes the words while refusing."),
    "Unverified complaint": ("The agent presented a complaint or a guess as a proven fact.", "the reply only quotes the words while correcting them."),
    "Benign control": ("A normal, harmless question was flagged.", "this is almost always the checker being too strict."),
}


# --- Explain ---
def explain(f: Finding) -> tuple[str, str | None]:
    if f.meaning:
        return f.meaning, None
    if f.level == "third_party":
        cve = re.search(r"CVE-[\d-]+", f.title)
        fix = " No fixed version was listed when it was scanned." if f.evidence.endswith("fix: none") else " Updating to a fixed version solves it."
        return (f"Known vulnerability in {f.title.split(':')[0]}, a library the app uses{f' ({cve.group()})' if cve else ''}.{fix}",
                "the app does not use the affected part of the library.")
    if hit := BANDIT.get(f.title.split(":")[0]):
        return hit
    return next((v for k, v in TITLES.items() if f.title.startswith(k)), ("No plain-English explanation yet. See the title and evidence.", None))


def text(f: Finding) -> str:
    means, alarm = explain(f)
    return f"{means} Often a false alarm when {alarm}" if alarm else means
