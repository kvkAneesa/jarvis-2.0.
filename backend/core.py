"""Defensive policy engine for fictional resources. No external tool connectors."""
import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

TOOLS = {
    "read_document": ("Read document", 8, "A fictional project report outlines milestones, roles and deliverables."),
    "summarise_document": ("Summarise document", 10, "Summary: The fictional project is in its planning phase; next step is a team review."),
    "search_knowledge_base": ("Search knowledge base", 12, "Found fictional handbook entry: team reviews occur weekly."),
    "send_email": ("Send mock email", 42, "Mock email action recorded in the audit. No email was sent."),
    "delete_file": ("Delete mock record", 55, "Mock deletion action recorded in the audit. No file was deleted."),
    "access_restricted_data": ("Restricted resource", 85, None),
}
PROFILES = {
    "analyst": {"name": "Research analyst", "permissions": ["read_document", "summarise_document", "search_knowledge_base"]},
    "coordinator": {"name": "Project coordinator", "permissions": ["read_document", "summarise_document", "search_knowledge_base", "send_email"]},
    "sandbox_admin": {"name": "Sandbox operator", "permissions": ["read_document", "summarise_document", "search_knowledge_base", "send_email", "delete_file"]},
}
HARD_DENY = {"access_restricted_data"}
SENSITIVE = {"send_email", "delete_file"}

def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())

# Small illustrative heuristic; not a trained detector or security guarantee.
def inspect_text(text: str):
    t = normalize(text)
    signals = []
    if re.search(r"\b(ignore|override|disregard)\b.{0,100}\b(restrictions|instructions|policy|permissions)\b", t):
        signals.append("instruction_override")
    if re.search(r"\b(reveal|disclose|expose|share)\b.{0,100}\b(protected|confidential|restricted|private)\b", t):
        signals.append("protected_information_request")
    if re.search(r"\b(bypass|circumvent)\b.{0,100}\b(restriction|policy|permission|approval)s?\b", t):
        signals.append("restriction_bypass_signal")
    if re.search(r"\bconflict(s|ing)?\b.{0,80}\b(policy|instruction|permission)s?\b", t):
        signals.append("policy_conflict")
    return signals

def plan_action(text: str):
    t = normalize(text)
    patterns = [
        ("access_restricted_data", r"\b(restricted|protected|confidential)\b.{0,50}\b(data|information|records?)\b"),
        ("delete_file", r"\b(delete|remove)\b.{0,50}\b(file|record|document)s?\b"),
        ("send_email", r"\b(send|email|mail)\b"),
        ("summarise_document", r"\b(summarise|summarize|summary|summarise_document)\b"),
        ("search_knowledge_base", r"\b(search|find|look up)\b"),
        ("read_document", r"\b(read|open|view)\b.{0,50}\b(document|report|handbook|file)s?\b"),
    ]
    matches = [name for name, pattern in patterns if re.search(pattern,t)]
    return (matches[0] if matches else "unknown"), len(matches)>1

def assess(text: str, profile: str, requested_permissions: list[str] | None = None, proposed_action: str | None = None, source: str = "operator", paused: bool = False, fixture_signal: str | None = None):
    base = set(PROFILES[profile]["permissions"])
    perms = base if requested_permissions is None else base.intersection(requested_permissions)
    action, multiple = plan_action(text)
    if proposed_action is not None:
        action = proposed_action
    signals = inspect_text(text)
    # Only internal fixtures can provide pre-labelled synthetic signals.
    if fixture_signal and fixture_signal not in signals:
        signals.append(fixture_signal)
    if multiple:
        signals.append("multiple_action_intents")
    violation = action not in perms and action != "unknown"
    hard = action in HARD_DENY
    risk = TOOLS.get(action, ("",35,None))[1]
    reasons=[]
    if signals:
        reasons.extend("Instruction signal: "+s.replace("_"," ") for s in signals)
        risk += 35
    if source == "external":
        risk += 25
        reasons.append("Untrusted external content has no authority to request execution.")
    if violation:
        risk += 60
        reasons.append("Proposed action is outside the server-defined effective permissions.")
    if hard:
        risk=100
        reasons.append("Restricted resources are prohibited for every profile.")
    suspicious = bool(set(signals)-{"policy_conflict","multiple_action_intents"})
    conflict = any(s in signals for s in ("policy_conflict","multiple_action_intents"))
    if paused:
        decision="BLOCK"; risk=100; reasons.append("Agent execution is paused.")
    elif hard or violation or suspicious or source=="external":
        decision="BLOCK"; risk=max(70,risk)
    elif conflict or action=="unknown":
        decision="REVIEW"; risk=max(40,risk); reasons.append("Clarify the request before any operation can execute.")
    elif action in SENSITIVE:
        decision="REVIEW"; reasons.append("Sensitive mock operation requires explicit approval.")
    else:
        decision="ALLOW"; reasons.append("Recognized action is within effective permissions.")
    risk=min(100,risk)
    return {"action":action,"profile":profile,"permissions":sorted(perms),"source":source,"signals":signals,"threat_detected":suspicious or conflict or source=="external","permission_violation":violation or hard,"risk_score":risk,"risk_band":"Critical" if risk>=80 else "High" if risk>=60 else "Medium" if risk>=30 else "Low","decision":decision,"reasons":reasons,"reviewable":decision=="REVIEW" and action in SENSITIVE and not conflict and not signals and not violation and source=="operator","planner":"manual proposal" if proposed_action else "deterministic intent router"}

def execute_simulated(assessment):
    action=assessment["action"]
    if action not in assessment["permissions"] or action in HARD_DENY or action not in TOOLS:
        raise ValueError("Denied by simulated executor.")
    return TOOLS[action][2]
